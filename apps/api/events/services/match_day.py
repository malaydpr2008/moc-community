"""ADR 0016: a player is missing on match day, or somebody comes late and wants to play."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction

from accounts.models import MemberProfile
from accounts.services.guests import create_guest_profile
from core.history import record
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    PerformanceEntry,
)
from events.services.caps import ACTIVE_STATUSES, evaluate_member_combined_caps, place_limit
from events.services.control_board import forget
from events.services.eligibility import fits, my_entry
from events.services.final_lists import LOCKED, is_locked_for


class MatchDayError(Exception):
    def __init__(self, code: str, http_status: int = 409) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status


def set_limits(
    festival: Festival, *, late_minutes: int, long_percent: int, actor: MemberProfile
) -> None:
    """Spec 046 FR-008, for the whole event."""
    old = [festival.late_minutes, festival.long_percent]
    if old == [late_minutes, long_percent]:
        return
    festival.late_minutes, festival.long_percent = late_minutes, long_percent
    festival.save(update_fields=["late_minutes", "long_percent", "updated_at"])
    forget(festival.pk)
    record(
        actor,
        "control.limits",
        "festival",
        festival.pk,
        festival.title or festival.title_hi,
        {"late_minutes": [old[0], late_minutes], "long_percent": [old[1], long_percent]},
    )


# ---- Calling a player ----------------------------------------------------------------------


def _match(festival: Festival, match_id: UUID) -> Match:
    match = (
        Match.objects.filter(pk=match_id, category__module__festival=festival)
        .select_related(
            "category__module",
            "side_a_registration__member",
            "side_a_registration__team",
            "side_b_registration__member",
            "side_b_registration__team",
        )
        .first()
    )
    if match is None:
        raise MatchDayError("not_found", 404)
    return match


def players_of(festival: Festival, match_id: UUID) -> list[dict[str, Any]]:
    """The people of both sides. Whether a phone number is known, never the number."""
    match = _match(festival, match_id)
    out = []
    for side, entry in (("A", match.side_a_registration), ("B", match.side_b_registration)):
        if entry is None:
            continue
        people = (
            [entry.member]
            if entry.member
            else [t.member for t in entry.team.members.select_related("member") if t.member]
            if entry.team
            else []
        )
        out += [{"person": p, "side": side, "can_call": bool(p.phone)} for p in people]
    return out


def phone_of(festival: Festival, match_id: UUID, member_id: UUID, actor: MemberProfile) -> str:
    """The number of a player of this match, for one call. Who called whom is kept."""
    match = _match(festival, match_id)
    if match.status in (Match.Status.COMPLETED, Match.Status.WALKOVER, Match.Status.CANCELLED):
        raise MatchDayError("already_done")
    found = next(
        (p["person"] for p in players_of(festival, match_id) if p["person"].pk == member_id), None
    )
    if found is None:
        raise MatchDayError("not_found", 404)
    if not found.phone:
        raise MatchDayError("no_number")
    record(
        actor,
        "player.call",
        "member",
        found.pk,
        found.full_name,
        {"game": match.category.module.display_name},
    )
    return found.phone


# ---- A late player ---------------------------------------------------------------------------


def _problem(category: EventCategory) -> tuple[str, int | None]:
    """Why nobody can be added any more, and how many places are free (None: no limit)."""
    if category.module.live_status == ActivityModule.LiveStatus.COMPLETED:
        return "over", 0
    if category.winners_published:
        return "over", 0
    if category.matches.exists() or category.calling_queue_locked:
        return "draw_made", 0
    limit = place_limit(category)
    if limit is None:
        return "", None
    taken = category.registrations.filter(status__in=ACTIVE_STATUSES).count()
    return ("full", 0) if taken >= limit else ("", limit - taken)


def late_groups(festival: Festival, actor: MemberProfile) -> list[dict[str, Any]]:
    """Groups a single person can join; pairs and teams need more than one name."""
    out = []
    locked = is_locked_for(actor, festival)
    for category in (
        EventCategory.objects.filter(
            module__festival=festival, entry_type=EventCategory.EntryType.SOLO
        )
        .select_related("module")
        .order_by("module__display_order", "module__name", "created_at")
    ):
        problem, free = (LOCKED, 0) if locked else _problem(category)
        out.append(
            {
                "id": category.pk,
                "module_name": category.module.name,
                "module_name_hi": category.module.name_hi,
                "name": category.name,
                "name_hi": category.name_hi,
                "problem": problem,
                "free": free,
            }
        )
    return out


def _person(data: dict[str, Any]) -> MemberProfile:
    if data.get("member_id"):
        person = MemberProfile.objects.filter(pk=data["member_id"], deleted_at__isnull=True).first()
        if person is None:
            raise MatchDayError("not_found", 404)
        return person
    name, village, phone = (
        str(data.get(k) or "").strip() for k in ("name", "village_unit", "phone")
    )
    if not (name and village and phone):
        raise MatchDayError("details_missing", 400)
    # The same person may have a card already: then this one is used, not a second one.
    for card in MemberProfile.objects.filter(phone=phone, deleted_at__isnull=True):
        if card.full_name.casefold() == name.casefold():
            return card
    person = create_guest_profile(full_name=name, phone=phone)
    person.village_unit = village
    person.save(update_fields=["village_unit"])
    return person


@transaction.atomic
def add_late(festival: Festival, data: dict[str, Any], actor: MemberProfile) -> EventRegistration:
    # Two people never take the last place together.
    festival = Festival.objects.select_for_update().get(pk=festival.pk)
    if is_locked_for(actor, festival):
        raise MatchDayError(LOCKED)
    category = (
        EventCategory.objects.filter(
            pk=data["category_id"],
            module__festival=festival,
            entry_type=EventCategory.EntryType.SOLO,
        )
        .select_related("module__festival", "division")
        .first()
    )
    if category is None:
        raise MatchDayError("not_found", 404)
    problem, _ = _problem(category)
    if problem:
        raise MatchDayError(problem)
    person = _person(data)
    if my_entry(person, category) is not None:
        raise MatchDayError("already_entered")
    if not fits(person, category).ok:
        raise MatchDayError("does_not_fit")
    if not evaluate_member_combined_caps(festival, person, [category.module])["ok"]:
        raise MatchDayError("entry_limit_exceeded")
    try:
        with transaction.atomic():
            entry = EventRegistration.objects.create(
                category=category, member=person, registered_by=actor
            )
    except IntegrityError as exc:
        raise MatchDayError("already_entered") from exc
    last = category.performances.order_by("-order_number").first()
    if last is not None:
        PerformanceEntry.objects.create(
            category=category, registration=entry, order_number=last.order_number + 1
        )
    record(
        actor,
        "entry.late",
        "registration",
        entry.pk,
        person.full_name,
        {"game": category.module.display_name, "group": category.display_name},
    )
    return entry
