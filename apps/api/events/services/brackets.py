"""Knockout bracket generator (BYEs + auto-advance) & Round-Robin circle schedule generator."""

from __future__ import annotations

import math
import random
from datetime import UTC, datetime
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from events.models import EventCategory, EventRegistration, Match


class RegenerationBlockedError(Exception):
    """Raised when started/completed matches prevent automatic fixture regeneration."""


class RegenerationConfirmationRequiredError(Exception):
    """Raised when unstarted matches already exist and confirm_replace=False."""


class NextMatchDecidedError(Exception):
    """Spec 022 U1: raised when clearing a match result whose next knockout round is decided."""


def _round_label(round_number: int, total_rounds: int) -> str:
    remaining = total_rounds - round_number
    if remaining == 0:
        return "Final"
    if remaining == 1:
        return "Semi-Final"
    if remaining == 2:
        return "Quarter-Final"
    return f"Round {round_number}"


def _standard_seed_order(bracket_size: int) -> list[int]:
    """Return 1-indexed seed slot order so top seeds meet as late as possible and get BYEs first."""
    order = [1, 2]
    while len(order) < bracket_size:
        next_size = len(order) * 2
        expanded: list[int] = []
        for seed in order:
            expanded.append(seed)
            expanded.append(next_size + 1 - seed)
        order = expanded
    return order


def _eligible_registrations(
    category: EventCategory, *, checked_in_only: bool = False
) -> list[EventRegistration]:
    statuses = (
        [EventRegistration.Status.CHECKED_IN]
        if checked_in_only
        else [EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN]
    )
    regs = list(
        EventRegistration.objects.filter(
            category=category, status__in=statuses, needs_partner=False
        )
        .select_related("member", "team")
        .order_by("seed_number", "created_at")
    )
    seeded = [r for r in regs if r.seed_number is not None]
    unseeded = [r for r in regs if r.seed_number is None]
    seeded.sort(key=lambda r: (r.seed_number or 999999, r.created_at))
    random.shuffle(unseeded)
    return seeded + unseeded


def _check_regeneration_guard(category: EventCategory, *, confirm_replace: bool) -> None:
    existing = list(Match.objects.filter(category=category))
    if not existing:
        return

    # Any non-BYE match that has started/completed/walkover blocks regeneration
    started = [
        m
        for m in existing
        if m.status in {Match.Status.IN_PROGRESS, Match.Status.COMPLETED, Match.Status.WALKOVER}
        and not (m.score_payload or {}).get("bye")
    ]
    if started:
        raise RegenerationBlockedError(
            "Cannot regenerate fixtures once one or more matches have started or completed."
        )
    if not confirm_replace:
        raise RegenerationConfirmationRequiredError(
            "Unstarted matches already exist for this category. Confirm replacement to regenerate."
        )


@transaction.atomic
def generate_knockout_bracket(
    category: EventCategory,
    *,
    checked_in_only: bool = False,
    confirm_replace: bool = False,
) -> list[Match]:
    if category.format != EventCategory.Format.KNOCKOUT:
        raise ValidationError("Category format must be KNOCKOUT to generate a Knockout bracket.")

    _check_regeneration_guard(category, confirm_replace=confirm_replace)

    participants = _eligible_registrations(category, checked_in_only=checked_in_only)
    n = len(participants)
    if n < 2:
        raise ValidationError("At least 2 eligible entries are required to generate a bracket.")
    if n > 64:
        raise ValidationError("Knockout bracket supports up to 64 participants per category.")

    # Clear unstarted fixtures before creating new tree
    Match.objects.filter(category=category).delete()

    total_rounds = math.ceil(math.log2(n))
    bracket_size = 2**total_rounds
    seed_slots = _standard_seed_order(bracket_size)

    # Map 1-indexed seed slot -> registration or None (BYE)
    slot_to_reg: dict[int, EventRegistration | None] = {
        idx + 1: participants[idx] if idx < n else None for idx in range(bracket_size)
    }

    now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")

    # Create rounds top-down (Final first) so next_match FK is known immediately
    rounds_matches: dict[int, list[Match]] = {}
    for r in range(total_rounds, 0, -1):
        matches_in_round = 2 ** (total_rounds - r)
        label = _round_label(r, total_rounds)
        round_list: list[Match] = []
        for pos in range(1, matches_in_round + 1):
            next_match = None
            next_slot = Match.Side.NONE
            if r < total_rounds:
                parent_index = (pos - 1) // 2
                next_match = rounds_matches[r + 1][parent_index]
                next_slot = Match.Side.A if pos % 2 == 1 else Match.Side.B

            m = Match.objects.create(
                category=category,
                round_label=label,
                round_number=r,
                bracket_position=pos,
                next_match=next_match,
                next_match_slot=next_slot,
                status=Match.Status.SCHEDULED,
                version=1,
                field_updated_at={"status": now_iso},
            )
            round_list.append(m)
        rounds_matches[r] = round_list

    # Populate Round 1 pairings and auto-advance BYEs
    r1_matches = rounds_matches[1]
    for idx, match in enumerate(r1_matches):
        seed_a = seed_slots[idx * 2]
        seed_b = seed_slots[idx * 2 + 1]
        reg_a = slot_to_reg.get(seed_a)
        reg_b = slot_to_reg.get(seed_b)

        # Ensure non-null participant is always on side A for a BYE match
        if reg_a is None and reg_b is not None:
            reg_a, reg_b = reg_b, None

        match.side_a_registration = reg_a
        match.side_b_registration = reg_b

        if reg_a is not None and reg_b is None:
            match.status = Match.Status.COMPLETED
            match.score_payload = {"bye": True, "summary": "BYE"}
            match.winner_registration = reg_a
            match.winner_side = Match.Side.A
            match.is_draw = False
            match.save()
            advance_knockout_winner(match)
        else:
            match.save()

    return list(
        Match.objects.filter(category=category)
        .select_related(
            "side_a_registration__member",
            "side_a_registration__team",
            "side_b_registration__member",
            "side_b_registration__team",
            "winner_registration__member",
            "winner_registration__team",
        )
        .order_by("round_number", "bracket_position")
    )


def needs_winner(match: Match) -> bool:
    """A knockout match cannot end level; a group match (spec 012) can."""
    fmt = match.category.format
    if fmt == EventCategory.Format.GROUPS_KNOCKOUT:
        return match.stage != "GROUP"
    return fmt == EventCategory.Format.KNOCKOUT


def advance_knockout_winner(match: Match) -> Match | None:
    """The winner goes into the next round, and what follows from it there."""
    following = _send_winner(match)
    settle_after(match)
    return following


def _send_winner(match: Match) -> Match | None:
    """Propagate winner of a COMPLETED/WALKOVER Knockout match into next_match."""
    from events.services.draws import send_loser_to_third

    send_loser_to_third(match)  # spec 012: a semi-final's loser plays for 3rd place
    if match.next_match_id is None:
        return None
    if match.status not in {Match.Status.COMPLETED, Match.Status.WALKOVER}:
        return None

    winner_reg = match.winner_registration
    if winner_reg is None:
        if match.winner_side == Match.Side.A:
            winner_reg = match.side_a_registration
        elif match.winner_side == Match.Side.B:
            winner_reg = match.side_b_registration
    if winner_reg is None:
        return None

    next_m = Match.objects.select_for_update().get(pk=match.next_match_id)
    now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    timestamps = dict(next_m.field_updated_at or {})

    changed = False
    if match.next_match_slot == Match.Side.A:
        if next_m.side_a_registration_id != winner_reg.id:
            next_m.side_a_registration = winner_reg
            timestamps["side_a_registration"] = now_iso
            changed = True
    elif match.next_match_slot == Match.Side.B:
        if next_m.side_b_registration_id != winner_reg.id:
            next_m.side_b_registration = winner_reg
            timestamps["side_b_registration"] = now_iso
            changed = True

    if changed:
        next_m.version += 1
        next_m.field_updated_at = timestamps
        next_m.save(
            update_fields=[
                "side_a_registration",
                "side_b_registration",
                "version",
                "field_updated_at",
                "updated_at",
            ]
        )
    return next_m


@transaction.atomic
def generate_round_robin_schedule(
    category: EventCategory,
    *,
    checked_in_only: bool = False,
    confirm_replace: bool = False,
) -> list[Match]:
    if category.format != EventCategory.Format.ROUND_ROBIN:
        raise ValidationError(
            "Category format must be ROUND_ROBIN to generate a Round-Robin schedule."
        )

    _check_regeneration_guard(category, confirm_replace=confirm_replace)

    participants = _eligible_registrations(category, checked_in_only=checked_in_only)
    if len(participants) < 2:
        raise ValidationError(
            "At least 2 eligible entries are required to generate a Round-Robin schedule."
        )

    Match.objects.filter(category=category).delete()

    # Standard circle method (insert None dummy if odd count)
    slots: list[EventRegistration | None] = list(participants)
    if len(slots) % 2 == 1:
        slots.append(None)

    num_rounds = len(slots) - 1
    half = len(slots) // 2
    now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")

    created: list[Match] = []
    for r in range(1, num_rounds + 1):
        pos = 1
        for i in range(half):
            side_a = slots[i]
            side_b = slots[len(slots) - 1 - i]
            if side_a is None or side_b is None:
                continue
            m = Match.objects.create(
                category=category,
                round_label=f"Round {r}",
                round_number=r,
                bracket_position=pos,
                side_a_registration=side_a,
                side_b_registration=side_b,
                status=Match.Status.SCHEDULED,
                version=1,
                field_updated_at={"status": now_iso},
            )
            created.append(m)
            pos += 1
        # Rotate all elements except index 0
        slots = [slots[0], slots[-1], *slots[1:-1]]

    return created


def assert_can_clear_match_result(match: Match) -> None:
    """Raise NextMatchDecidedError if the downstream knockout match has already started/finished."""
    if begun_after(match) is not None:
        raise NextMatchDecidedError("The next round match is already decided.")


def matches_after(match: Match) -> list[Match]:
    """The next round, and the match for the third place when a semi-final sends its loser there."""
    if not match.next_match_id:
        return []
    following = Match.objects.filter(pk=match.next_match_id).first()
    if following is None:
        return []
    out = [following]
    if match.draw_id and match.stage == "KNOCKOUT" and following.next_match_id is None:
        out += list(Match.objects.filter(draw_id=match.draw_id, stage="THIRD"))
    return out


def begun_after(match: Match) -> Match | None:
    """A match that already uses this result: then the result cannot be taken back."""
    begun = {Match.Status.IN_PROGRESS, Match.Status.COMPLETED, Match.Status.WALKOVER}
    return next((m for m in played_after(match) if m.status in begun), None)


# ---- Neither side came -----------------------------------------------------------------------
# Such a match is closed without a winner. Whoever would have met its winner goes on without one:
# the site closes that one as a bye, and opens it again when the reason for it is gone.


NOBODY = "nobody_came"


def nobody_came(match: Match) -> bool:
    return bool((match.score_payload or {}).get(NOBODY))


def closed_by_itself(match: Match) -> bool:
    return nobody_came(match) and bool((match.score_payload or {}).get("bye"))


def played_after(match: Match) -> list[Match]:
    """`matches_after`, but through matches that the site closed: no person decided those."""
    out: list[Match] = []
    for following in matches_after(match):
        out += played_after(following) if closed_by_itself(following) else [following]
    return out


def settle_after(match: Match) -> None:
    """Close or open again what follows from this match. It looks only at what is saved."""
    for following in matches_after(match):
        _settle(following.pk)


def _feeders(match: Match, slot: str) -> QuerySet[Match]:
    if match.stage == "THIRD":
        return Match.objects.filter(
            draw_id=match.draw_id,
            stage="KNOCKOUT",
            next_match__isnull=False,
            next_match__next_match=None,
            next_match_slot=slot,
        )
    return match.previous_matches.filter(next_match_slot=slot)


def _nobody_comes(match: Match, slot: str) -> bool:
    """The match before is over and sends nobody to this side."""
    before = _feeders(match, slot).first()
    if before is None or before.status not in {Match.Status.COMPLETED, Match.Status.WALKOVER}:
        return False
    if match.stage == "THIRD":  # A bye has no loser.
        return nobody_came(before) or bool((before.score_payload or {}).get("bye"))
    return nobody_came(before) and before.winner_registration_id is None


def _settle(match_id: Any) -> None:
    match = Match.objects.select_for_update().filter(pk=match_id).first()
    if match is None:
        return
    closed = closed_by_itself(match)
    if not closed and match.status != Match.Status.SCHEDULED:
        return
    sides = {Match.Side.A: match.side_a_registration_id, Match.Side.B: match.side_b_registration_id}
    there = [side for side, entry in sides.items() if entry]
    gone = [side for side, entry in sides.items() if not entry and _nobody_comes(match, side)]
    close = bool(gone) and len(there) + len(gone) == 2
    winner = there[0] if close and there else ""
    if close == closed and match.winner_registration_id == (sides[winner] if winner else None):
        return
    if closed:
        clear_knockout_advance(match)
    match.status = Match.Status.COMPLETED if close else Match.Status.SCHEDULED
    match.score_payload = {"bye": True, NOBODY: True, "summary": "BYE"} if close else {}
    match.winner_side = winner
    match.winner_registration_id = sides[winner] if winner else None
    match.is_draw = False
    match.ended_at = timezone.now() if close else None
    match.aside_at = match.ready_at = match.soon_at = None
    match.version += 1
    fields = (
        *("status", "score_payload", "winner_side", "winner_registration", "is_draw"),
        *("ended_at", "aside_at", "ready_at", "soon_at"),
    )
    now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    match.field_updated_at = {**(match.field_updated_at or {}), **dict.fromkeys(fields, now)}
    match._push_quiet = True  # type: ignore[attr-defined]
    match.save(update_fields=[*fields, "version", "field_updated_at", "updated_at"])
    if close:
        advance_knockout_winner(match)
    else:
        settle_after(match)


def clear_knockout_advance(match: Match) -> None:
    """Take the winner out of the next round, and the loser out of the match for third place."""
    if match.next_match_slot not in (Match.Side.A, Match.Side.B):
        return
    for following in matches_after(match):
        _clear_slot(following.pk, match.next_match_slot)


def _clear_slot(match_id: Any, slot: str) -> None:
    next_match = Match.objects.select_for_update().filter(pk=match_id).first()
    if next_match is None:
        return
    field = "side_a_registration" if slot == Match.Side.A else "side_b_registration"
    if getattr(next_match, f"{field}_id") is None:
        return
    setattr(next_match, field, None)
    stamps = dict(next_match.field_updated_at or {})
    stamps[field] = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    next_match.field_updated_at = stamps
    next_match.version += 1
    next_match.save(update_fields=[field, "field_updated_at", "version", "updated_at"])
