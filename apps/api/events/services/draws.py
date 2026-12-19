"""Spec 012: bracket templates and draws (place entries into slots, then lock into matches)."""

from __future__ import annotations

import math
import secrets
from datetime import UTC, datetime
from typing import Any

from django.db import transaction
from django.utils import timezone

from core.history import record
from events.models import (
    BracketTemplate,
    Draw,
    EventCategory,
    EventRegistration,
    Match,
)

BYE = "BYE"
ACTIVE = [EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN]
STARTED = [Match.Status.IN_PROGRESS, Match.Status.COMPLETED, Match.Status.WALKOVER]
THIRD_NAME = {"en": "3rd place match", "hi": "तीसरे स्थान का मुकाबला"}
# Kinds the draw editor can make today (groups come in Part C).
READY_KINDS = {BracketTemplate.Kind.KNOCKOUT, BracketTemplate.Kind.LEAGUE}
NO_BRACKET_TEMPLATES = {"JUDGE_RUBRIC", "PARTICIPATION"}


class DrawError(Exception):
    """A plain reason code (and values) the web shows in the reader's language."""

    def __init__(self, code: str, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.params = params


# --- numbers ---------------------------------------------------------------------------------


def knockout_places(entries: int, structure: dict[str, Any]) -> int:
    fixed = structure.get("places")
    if fixed:
        return int(fixed)
    return max(2, 2 ** math.ceil(math.log2(max(entries, 2))))


def standard_seed_order(places: int) -> list[int]:
    """Seed number at each slot (1-based seeds), so top seeds meet as late as possible."""
    order = [1, 2]
    while len(order) < places:
        size = len(order) * 2
        order = [x for seed in order for x in (seed, size + 1 - seed)]
    return order[:places]


def round_name(from_final: int, structure: dict[str, Any]) -> dict[str, str]:
    """Round name by distance from the final (0 = final), from the template, else "Round N"."""
    names = structure.get("round_names") or []
    if from_final < len(names) and (names[from_final].get("en") or names[from_final].get("hi")):
        return {"en": names[from_final].get("en", ""), "hi": names[from_final].get("hi", "")}
    return {"en": "", "hi": ""}


def template_fit(template: BracketTemplate, entries: int) -> dict[str, Any]:
    s = template.structure or {}
    low, high = int(s.get("min_entries") or 2), int(s.get("max_entries") or 64)
    out: dict[str, Any] = {"fits": True, "reason": "", "places": 0, "byes": 0, "matches": 0}
    if template.kind == BracketTemplate.Kind.KNOCKOUT:
        places = knockout_places(entries, s)
        out["places"] = places
        out["byes"] = max(0, places - entries)
        out["matches"] = places - 1 + (1 if s.get("third_place") and places >= 4 else 0)
        if s.get("places") and entries * 2 <= places:
            out.update(fits=False, reason="too_few_for_places", value=places // 2 + 1)
    elif template.kind == BracketTemplate.Kind.LEAGUE:
        out["places"] = entries
        out["matches"] = entries * (entries - 1) // 2
    else:
        groups, advance = int(s.get("groups") or 2), int(s.get("advance") or 2)
        sizes = [entries // groups + (1 if i < entries % groups else 0) for i in range(groups)]
        knockout = groups * advance
        out["places"] = entries
        out["matches"] = sum(n * (n - 1) // 2 for n in sizes) + knockout - 1
        if template.kind not in READY_KINDS:
            out.update(fits=False, reason="coming_soon")
    if entries < low:
        out.update(fits=False, reason="too_few", value=low)
    elif entries > high:
        out.update(fits=False, reason="too_many", value=high)
    return out


# --- entries and slots -----------------------------------------------------------------------


def active_entries(category: EventCategory) -> list[EventRegistration]:
    return list(
        EventRegistration.objects.filter(category=category, status__in=ACTIVE)
        .select_related("member", "team")
        .order_by("seed_number", "created_at")
    )


def _seed_sorted(entries: list[EventRegistration]) -> list[EventRegistration]:
    seeded = sorted(
        (e for e in entries if e.seed_number is not None),
        key=lambda e: (e.seed_number, e.created_at),
    )
    rest = [e for e in entries if e.seed_number is None]
    secrets.SystemRandom().shuffle(rest)
    return seeded + rest


def check_slots(draw: Draw, slots: list[Any], entries: list[EventRegistration]) -> list[Any]:
    if not isinstance(slots, list) or len(slots) != draw.places:
        raise DrawError("wrong_slots", value=draw.places)
    known = {str(e.pk) for e in entries}
    seen: set[str] = set()
    clean: list[Any] = []
    for value in slots:
        if value in (None, ""):
            clean.append(None)
            continue
        value = str(value)
        if value == BYE:
            if draw.kind != BracketTemplate.Kind.KNOCKOUT:
                raise DrawError("bye_only_knockout")
            clean.append(BYE)
            continue
        if value not in known:
            raise DrawError("not_an_entry")
        if value in seen:
            raise DrawError("placed_twice")
        seen.add(value)
        clean.append(value)
    return clean


def _actor_name(actor: Any) -> str:
    return getattr(actor, "full_name", "") or ""


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _started(category: EventCategory) -> bool:
    return (
        Match.objects.filter(category=category, status__in=STARTED)
        .exclude(score_payload__has_key="bye")
        .exists()
    )


# --- draft -----------------------------------------------------------------------------------


@transaction.atomic
def start_draw(category: EventCategory, template: BracketTemplate, actor: Any) -> Draw:
    if category.module.template_type in NO_BRACKET_TEMPLATES:
        raise DrawError("no_bracket")
    existing = Draw.objects.filter(category=category).first()
    if existing is not None and existing.state == Draw.State.LOCKED:
        raise DrawError("locked")
    entries = active_entries(category)
    fit = template_fit(template, len(entries))
    if not fit["fits"]:
        raise DrawError(fit["reason"], value=fit.get("value"))
    draw = existing or Draw(category=category)
    draw.template = template
    draw.kind = template.kind
    draw.template_name = template.name
    draw.template_name_hi = template.name_hi
    draw.structure = dict(template.structure or {})
    draw.places = fit["places"]
    draw.slots = [None] * draw.places
    draw.groups = {}
    draw.fills = []
    draw.state = Draw.State.DRAFT
    draw.version = (draw.version or 0) + 1 if existing else 1
    draw.save()
    return draw


@transaction.atomic
def save_slots(draw: Draw, slots: list[Any], version: int | None) -> Draw:
    if draw.state == Draw.State.LOCKED:
        raise DrawError("locked")
    if version is not None and int(version) != draw.version:
        raise DrawError("stale")
    draw.slots = check_slots(draw, slots, active_entries(draw.category))
    draw.version += 1
    draw.save(update_fields=["slots", "version", "updated_at"])
    return draw


def _bye_targets(draw: Draw, entries: int) -> list[int]:
    """Slots for BYEs: the ones facing the top seeds, so two BYEs never meet."""
    order = standard_seed_order(draw.places)
    return [i for i, seed in enumerate(order) if seed > entries]


@transaction.atomic
def fill_draw(draw: Draw, how: str, actor: Any) -> Draw:
    if draw.state == Draw.State.LOCKED:
        raise DrawError("locked")
    if how not in {"seeding", "lots"}:
        raise DrawError("bad_fill")
    entries = active_entries(draw.category)
    slots = check_slots(draw, list(draw.slots), entries)
    placed = {s for s in slots if s and s != BYE}
    waiting = [e for e in entries if str(e.pk) not in placed]
    if how == "lots":
        secrets.SystemRandom().shuffle(waiting)
    else:
        waiting = _seed_sorted(waiting)

    if draw.kind == BracketTemplate.Kind.KNOCKOUT:
        byes_needed = draw.places - len(entries) - slots.count(BYE)
        for index in _bye_targets(draw, len(entries)):
            if byes_needed <= 0:
                break
            partner = index ^ 1
            if slots[index] is None and slots[partner] != BYE:
                slots[index] = BYE
                byes_needed -= 1
        for index in range(draw.places):
            if byes_needed <= 0:
                break
            if slots[index] is None and slots[index ^ 1] not in (None, BYE):
                slots[index] = BYE
                byes_needed -= 1
        empty = [i for i, s in enumerate(slots) if s is None]
        if how == "seeding":
            order = standard_seed_order(draw.places)
            empty.sort(key=lambda i: order[i])
    else:
        empty = [i for i, s in enumerate(slots) if s is None]

    used: list[str] = []
    for index, entry in zip(empty, waiting, strict=False):
        slots[index] = str(entry.pk)
        used.append(str(entry.pk))
    draw.slots = slots
    draw.fills = [
        *(draw.fills or []),
        {"how": how, "by": _actor_name(actor), "at": _now_iso(), "order": used},
    ]
    draw.version += 1
    draw.save(update_fields=["slots", "fills", "version", "updated_at"])
    return draw


# --- lock ------------------------------------------------------------------------------------


def _clear_matches(category: EventCategory) -> None:
    if _started(category):
        raise DrawError("started")
    Match.objects.filter(category=category).delete()


def _lock_knockout(draw: Draw, regs: dict[str, EventRegistration]) -> None:
    category, s = draw.category, draw.structure or {}
    places = draw.places
    rounds = int(math.log2(places))
    now = _now_iso()
    by_round: dict[int, list[Match]] = {}
    for r in range(rounds, 0, -1):
        name = round_name(rounds - r, s)
        made: list[Match] = []
        for pos in range(1, 2 ** (rounds - r) + 1):
            nxt, slot = None, Match.Side.NONE
            if r < rounds:
                nxt = by_round[r + 1][(pos - 1) // 2]
                slot = Match.Side.A if pos % 2 == 1 else Match.Side.B
            made.append(
                Match.objects.create(
                    category=category,
                    draw=draw,
                    stage="KNOCKOUT",
                    round_label=name["en"] or f"Round {r}",
                    round_label_hi=name["hi"] or f"राउंड {r}",
                    round_number=r,
                    bracket_position=pos,
                    next_match=nxt,
                    next_match_slot=slot,
                    status=Match.Status.SCHEDULED,
                    version=1,
                    field_updated_at={"status": now},
                )
            )
        by_round[r] = made
    if s.get("third_place") and rounds >= 2:
        Match.objects.create(
            category=category,
            draw=draw,
            stage="THIRD",
            round_label=THIRD_NAME["en"],
            round_label_hi=THIRD_NAME["hi"],
            round_number=rounds,
            bracket_position=2,
            status=Match.Status.SCHEDULED,
            version=1,
            field_updated_at={"status": now},
        )

    from events.services.brackets import advance_knockout_winner

    for index, match in enumerate(by_round[1]):
        a, b = draw.slots[index * 2], draw.slots[index * 2 + 1]
        reg_a = regs.get(a) if a not in (None, BYE) else None
        reg_b = regs.get(b) if b not in (None, BYE) else None
        if reg_a is None and reg_b is not None:
            reg_a, reg_b = reg_b, None
        match.side_a_registration = reg_a
        match.side_b_registration = reg_b
        if reg_a is not None and reg_b is None:
            match.status = Match.Status.COMPLETED
            match.score_payload = {"bye": True, "summary": "BYE"}
            match.winner_registration = reg_a
            match.winner_side = Match.Side.A
            match.save()
            advance_knockout_winner(match)
        else:
            match.save()
    category.format = EventCategory.Format.KNOCKOUT


def _lock_league(draw: Draw, regs: dict[str, EventRegistration]) -> None:
    category = draw.category
    order: list[EventRegistration | None] = [regs[s] for s in draw.slots if s in regs]
    if len(order) % 2 == 1:
        order.append(None)
    now = _now_iso()
    half = len(order) // 2
    for r in range(1, len(order)):
        pos = 1
        for i in range(half):
            a, b = order[i], order[len(order) - 1 - i]
            if a is None or b is None:
                continue
            Match.objects.create(
                category=category,
                draw=draw,
                round_label=f"Round {r}",
                round_label_hi=f"राउंड {r}",
                round_number=r,
                bracket_position=pos,
                side_a_registration=a,
                side_b_registration=b,
                status=Match.Status.SCHEDULED,
                version=1,
                field_updated_at={"status": now},
            )
            pos += 1
        order = [order[0], order[-1], *order[1:-1]]
    category.format = EventCategory.Format.ROUND_ROBIN


@transaction.atomic
def lock_draw(draw: Draw, actor: Any) -> Draw:
    if draw.state == Draw.State.LOCKED:
        raise DrawError("locked")
    entries = active_entries(draw.category)
    slots = check_slots(draw, list(draw.slots), entries)
    if any(s is None for s in slots):
        raise DrawError("empty_slots", value=slots.count(None))
    regs = {str(e.pk): e for e in entries}
    if draw.kind == BracketTemplate.Kind.KNOCKOUT:
        for i in range(0, len(slots), 2):
            if slots[i] == BYE and slots[i + 1] == BYE:
                raise DrawError("two_byes", value=i // 2 + 1)
    elif draw.kind not in READY_KINDS:
        raise DrawError("coming_soon")
    if sum(1 for s in slots if s in regs) < 2:
        raise DrawError("too_few", value=2)
    draw.slots = slots
    _clear_matches(draw.category)
    if draw.kind == BracketTemplate.Kind.KNOCKOUT:
        _lock_knockout(draw, regs)
    else:
        _lock_league(draw, regs)
    draw.category.save(update_fields=["format", "updated_at"])
    draw.state = Draw.State.LOCKED
    draw.locked_by = actor
    draw.locked_at = timezone.now()
    draw.version += 1
    draw.save()
    record(
        actor, "draw.lock", "draw", draw.pk, str(draw.category), {"template": draw.template_name}
    )
    return draw


@transaction.atomic
def unlock_draw(draw: Draw, actor: Any) -> Draw:
    if draw.state != Draw.State.LOCKED:
        raise DrawError("not_locked")
    _clear_matches(draw.category)
    draw.state = Draw.State.DRAFT
    draw.locked_by = None
    draw.locked_at = None
    draw.version += 1
    draw.save()
    record(actor, "draw.unlock", "draw", draw.pk, str(draw.category))
    return draw


@transaction.atomic
def swap_locked(draw: Draw, a: int, b: int, actor: Any) -> Draw:
    """Swap two first-round entries whose matches have not started (FR-006)."""
    if draw.state != Draw.State.LOCKED or draw.kind != BracketTemplate.Kind.KNOCKOUT:
        raise DrawError("not_locked")
    if not (0 <= a < draw.places and 0 <= b < draw.places) or a == b:
        raise DrawError("wrong_slots", value=draw.places)
    slots = list(draw.slots)
    if BYE in (slots[a], slots[b]) or None in (slots[a], slots[b]):
        raise DrawError("swap_bye")
    first = {
        m.bracket_position: m
        for m in Match.objects.select_for_update().filter(
            draw=draw, stage="KNOCKOUT", round_number=1
        )
    }
    match_a, match_b = first.get(a // 2 + 1), first.get(b // 2 + 1)
    if match_a is None or match_b is None:
        raise DrawError("wrong_slots", value=draw.places)
    if any(m.status != Match.Status.SCHEDULED for m in (match_a, match_b)):
        raise DrawError("swap_started")
    slots[a], slots[b] = slots[b], slots[a]
    touched = {match_a.pk: match_a, match_b.pk: match_b}.values()
    wanted = [slots[(m.bracket_position - 1) * 2 + k] for m in touched for k in (0, 1)]
    regs = {str(r.pk): r for r in EventRegistration.objects.filter(pk__in=wanted)}
    now = _now_iso()
    for match in touched:
        index = (match.bracket_position - 1) * 2
        match.side_a_registration = regs[slots[index]]
        match.side_b_registration = regs[slots[index + 1]]
        match.version += 1
        stamps = dict(match.field_updated_at or {})
        stamps.update(side_a_registration=now, side_b_registration=now)
        match.field_updated_at = stamps
        match.save()
    draw.slots = slots
    draw.version += 1
    draw.save(update_fields=["slots", "version", "updated_at"])
    names = [regs[slots[a]].display_name, regs[slots[b]].display_name]
    record(actor, "draw.swap", "draw", draw.pk, str(draw.category), {"swapped": names})
    return draw


@transaction.atomic
def quick_draw(category: EventCategory, actor: Any) -> Draw:
    """FR-008: the plain template, filled by seeding, locked."""
    kind = (
        BracketTemplate.Kind.LEAGUE
        if category.format == EventCategory.Format.ROUND_ROBIN
        else BracketTemplate.Kind.KNOCKOUT
    )
    template = (
        BracketTemplate.objects.filter(is_starter=True, kind=kind, active=True)
        .order_by("display_order")
        .first()
    )
    if template is None:
        raise DrawError("no_template")
    existing = Draw.objects.filter(category=category).first()
    if existing is not None and existing.state == Draw.State.LOCKED:
        unlock_draw(existing, actor)
    draw = start_draw(category, template, actor)
    draw = fill_draw(draw, "seeding", actor)
    return lock_draw(draw, actor)


# --- 3rd place -------------------------------------------------------------------------------


def send_loser_to_third(match: Match) -> None:
    """A finished semi-final sends its loser to the draw's 3rd-place match (side by position)."""
    if match.draw_id is None or match.stage != "KNOCKOUT" or match.next_match_id is None:
        return
    if match.status not in {Match.Status.COMPLETED, Match.Status.WALKOVER}:
        return
    final = Match.objects.filter(pk=match.next_match_id).first()
    if final is None or final.next_match_id is not None:
        return
    third = Match.objects.select_for_update().filter(draw_id=match.draw_id, stage="THIRD").first()
    if third is None:
        return
    winner = match.winner_registration_id or (
        match.side_a_registration_id
        if match.winner_side == Match.Side.A
        else match.side_b_registration_id
        if match.winner_side == Match.Side.B
        else None
    )
    if winner is None:
        return
    loser_id = (
        match.side_b_registration_id
        if winner == match.side_a_registration_id
        else match.side_a_registration_id
    )
    field = (
        "side_a_registration_id"
        if match.next_match_slot == Match.Side.A
        else ("side_b_registration_id")
    )
    if getattr(third, field) == loser_id:
        return
    setattr(third, field, loser_id)
    stamps = dict(third.field_updated_at or {})
    stamps[field.removesuffix("_id")] = _now_iso()
    third.field_updated_at = stamps
    third.version += 1
    third.save()
