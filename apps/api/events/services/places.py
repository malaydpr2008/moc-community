"""Spec 081: games that nobody counts end with a first, second and third place. Somebody taps the
names, and the site shows them at once: races, fun games, and a stage programme if its organizers
give places."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.db import transaction
from django.utils import timezone

from accounts.models import MemberProfile
from accounts.role_time import acting_time
from events.models import ActivityModule, EventCategory
from events.permissions import (
    CORRECT,
    can_enter_places,
    can_manage_festival,
    event_admin_phase,
)
from events.services import stage, volunteer_work
from events.services.caps import ACTIVE_STATUSES
from events.services.control_board import forget
from events.services.event_days import event_days
from events.services.live_guard import set_module_live_status
from events.services.winners import (
    PodiumError,
    category_podium,
    category_podium_snapshot,
    clear_quick_podium,
    save_quick_podium,
)

Live = ActivityModule.LiveStatus


def refusal(member: MemberProfile | None, group: EventCategory) -> str:
    """Why this person may not enter the places now; empty when they may. The rules of Control."""
    festival = group.module.festival
    if can_manage_festival(member, festival.pk):
        return ""
    if member is None or not can_enter_places(member, group):
        return "forbidden"
    days, now = event_days(festival), acting_time()
    if days is None or now < days.live_from:
        return "not_yet"
    late = now >= days.live_until and event_admin_phase(member, festival.pk) != CORRECT
    return "event_over" if late else ""


def _order(places: Iterable[dict[str, Any]]) -> list[tuple[int, str]]:
    return sorted((int(p["rank"]), str(p["registration_id"])) for p in places)


def _lock(group: EventCategory) -> EventCategory:
    return (
        EventCategory.objects.select_for_update(of=("self",))
        .select_related("module__festival")
        .get(pk=group.pk)
    )


def enter(
    group: EventCategory,
    rows: list[dict[str, Any]],
    actor: MemberProfile,
    *,
    shown: list[dict[str, Any]] | None = None,
    request: Any = None,
) -> tuple[EventCategory, list[dict[str, Any]]]:
    """Whoever is first has won, so the group is over with it. Nobody has to press Start before.
    `shown`: the places the person saw when they began."""
    if not any(int(row["rank"]) == 1 for row in rows):
        raise PodiumError("podium_no_first", "Somebody has to be first.")
    group, places = _enter(group, rows, actor, shown, request)
    forget(group.module.festival_id)
    return group, places


@transaction.atomic
def _enter(
    group: EventCategory,
    rows: list[dict[str, Any]],
    actor: MemberProfile,
    shown: list[dict[str, Any]] | None,
    request: Any,
) -> tuple[EventCategory, list[dict[str, Any]]]:
    group = _lock(group)
    if shown is not None:
        kept = _order(category_podium_snapshot(group)["podium_places"] or category_podium(group))
        # The same places again are no clash: only the answer got lost on the way.
        if kept not in (_order(shown), _order(rows)):
            raise PodiumError("changed_meanwhile", "Somebody changed these places meanwhile.")
    places = save_quick_podium(group, rows, publish=True, actor=actor, request=request)
    if group.is_stage:
        stage.end(group, actor, timezone.now())
    volunteer_work.race_done(actor, group)
    settle(group.module, actor)
    return group, places


def clear(group: EventCategory, actor: MemberProfile) -> None:
    """The names were wrong. A stage programme stays over: it is opened again on its own page."""
    with transaction.atomic():
        group = _lock(group)
        clear_quick_podium(group, actor=actor)
        volunteer_work.undone("race", group.pk, (volunteer_work.Work.RESULT,))
        settle(group.module, actor)
    forget(group.module.festival_id)


def settle(module: ActivityModule, actor: MemberProfile) -> None:
    """A game without matches is over when each of its groups has its places or has left the stage.
    It goes on while one has and another has not."""
    module.refresh_from_db()
    if module.categories.filter(matches__isnull=False).exists():
        return
    groups = module.categories.filter(registrations__status__in=ACTIVE_STATUSES).distinct()
    left = groups.filter(winners_published=False, stage_over_at__isnull=True).count()
    begun = left < groups.count() or groups.filter(stage_started_at__isnull=False).exists()
    state = Live.UPCOMING if not begun else Live.LIVE if left else Live.COMPLETED
    if module.live_status != state:
        set_module_live_status(module, state, actor=actor)
