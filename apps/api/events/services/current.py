"""The current event (spec 015 FR-001) and an event's phase and sections."""

from __future__ import annotations

from datetime import date
from typing import Any

from django.core.cache import cache
from django.db import transaction
from django.db.models import Q
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone

from events.models import (
    ActivityModule,
    EventAward,
    EventCategory,
    EventNotice,
    EventRegistration,
    Festival,
    Match,
    NewsPost,
    PerformanceEntry,
    ScheduleBlock,
    TeamMember,
)
from events.services.caps import ACTIVE_STATUSES
from events.services.event_days import day_of
from events.services.rally import live_scored

CURRENT_CACHE_KEY = "moc_community:current_festival_id"
CURRENT_CACHE_SECONDS = 60


def today() -> date:
    """The event day it is now, in the samaj's own time zone (the server runs in UTC). Until 4 in
    the morning it is still the evening before: nothing calls an evening over while it goes on."""
    return day_of(timezone.now())


def _public_festivals():  # noqa: ANN202
    return Festival.objects.filter(is_published=True, is_casual_bucket=False)


def phase_of(festival: Festival, on: date | None = None) -> str:
    """'before', 'during' or 'after' the event's dates; 'undated' without a start date."""
    on = on or today()
    if festival.start_date is None:
        return "undated"
    end = festival.end_date or festival.start_date
    if on < festival.start_date:
        return "before"
    if on > end:
        return "after"
    return "during"


def is_over(festival: Festival) -> bool:
    return festival.status in (
        Festival.Status.COMPLETED,
        Festival.Status.ARCHIVED,
    ) or (phase_of(festival) == "after")


def _resolve_current() -> Festival | None:
    qs = _public_festivals()
    flagged = qs.filter(is_current=True).first()
    if flagged is not None:
        return flagged
    on = today()
    live = (
        qs.filter(start_date__lte=on)
        .filter(Q(end_date__gte=on) | Q(end_date__isnull=True, start_date=on))
        .order_by("start_date", "created_at")
        .first()
    )
    if live is not None:
        return live
    return qs.filter(start_date__gt=on).order_by("start_date", "created_at").first()


def current_festival() -> Festival | None:
    """Flagged published event, else the one live today, else the next upcoming one, else None."""
    cached = cache.get(CURRENT_CACHE_KEY)
    if cached == "none":
        return None
    if cached:
        found = _public_festivals().filter(id=cached).first()
        if found is not None:
            return found
    festival = _resolve_current()
    cache.set(CURRENT_CACHE_KEY, str(festival.id) if festival else "none", CURRENT_CACHE_SECONDS)
    return festival


@transaction.atomic
def set_current(festival: Festival, is_current: bool) -> Festival:
    """Flag one event as current (unflagging the others) or remove the flag."""
    if is_current:
        Festival.objects.filter(is_current=True).exclude(pk=festival.pk).update(is_current=False)
    festival.is_current = is_current
    festival.save(update_fields=["is_current", "updated_at"])
    cache.delete(CURRENT_CACHE_KEY)
    return festival


def people_count(festival: Festival) -> int:
    """How many people take part, each counted once however many games they play (spec 038)."""
    entries = EventRegistration.objects.filter(
        category__module__festival=festival, status__in=ACTIVE_STATUSES
    )
    alone = entries.filter(member__isnull=False).values_list("member_id", flat=True)
    in_teams = TeamMember.objects.filter(team__registrations__in=entries)
    linked = in_teams.filter(member__isnull=False).values_list("member_id", flat=True)
    # A typed name without a profile has no number to recognize it by.
    unlinked = in_teams.filter(member__isnull=True).distinct().count()
    return len({*alone, *linked}) + unlinked


def sections_of(festival: Festival) -> dict[str, Any]:
    """Which of the event mini-site's sub-pages have something to show (spec 015 FR-002)."""
    categories = EventCategory.objects.filter(module__festival=festival)
    matches = Match.objects.filter(category__module__festival=festival).exclude(
        score_payload__has_key="bye"
    )
    performances = PerformanceEntry.objects.filter(category__module__festival=festival)
    done = [Match.Status.COMPLETED, Match.Status.WALKOVER]
    has_results = (
        matches.filter(status__in=done).exists()
        or performances.filter(status=PerformanceEntry.Status.COMPLETED).exists()
    )
    from events.services.winners import festival_has_winners

    has_winners = (
        festival_has_winners(festival)
        or EventAward.objects.filter(festival=festival, published=True).exists()
    )
    # Games with a live score: innings, or sets scored point by point (spec 032).
    has_innings = festival.modules.filter(
        Q(template_type=ActivityModule.TemplateType.CRICKET_INNINGS)
        | Q(
            template_type=ActivityModule.TemplateType.SETS_POINTS,
            template_config__rally_scoring=True,
        )
    ).exists()

    return {
        "games": True,
        "has_innings": has_innings,
        "activities": festival.modules.exists(),
        # Spec 069 FR-001: a match without a place and time in the plan is on that page too.
        "schedule": matches.exists()
        or ScheduleBlock.objects.filter(track__festival=festival).exists(),
        "draws": categories.filter(
            format__in=[
                EventCategory.Format.KNOCKOUT,
                EventCategory.Format.ROUND_ROBIN,
                EventCategory.Format.GROUPS_KNOCKOUT,
            ]
        ).exists()
        and matches.exists(),
        "results": has_results,
        "winners": has_winners,
        "photos": False,  # spec 014
        "news": festival.news.filter(state=NewsPost.State.POSTED).exists(),
        "info": _has_info(festival),
        "people_count": people_count(festival),
    }


def _has_info(festival: Festival) -> bool:
    from events.models import EventInfo

    info = EventInfo.objects.filter(festival=festival).first()
    if info and info.has_content:
        return True
    return EventNotice.objects.filter(festival=festival, is_removed=False).exists()


def live_counts(festival: Festival) -> dict[str, Any]:
    """Spec 022 FR-007: count only live innings-style (single-ground) matches, and since spec 032
    those scored point by point."""
    matches = Match.objects.filter(
        live_scored() | Q(started_at__isnull=False), category__module__festival=festival
    )
    return {
        "matches_live": matches.filter(status=Match.Status.IN_PROGRESS).count(),
        "performances_live": PerformanceEntry.objects.filter(
            category__module__festival=festival, status=PerformanceEntry.Status.PERFORMING
        ).count(),
    }


@receiver(post_save, sender=Festival)
@receiver(post_delete, sender=Festival)
def _forget_current(**_kwargs: object) -> None:
    cache.delete(CURRENT_CACHE_KEY)
