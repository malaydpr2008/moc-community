"""Spec 012: bracket templates and draws (place entries into slots, then lock into matches)."""

from __future__ import annotations

import math
import secrets
from datetime import UTC, datetime
from typing import Any

from django.db import transaction
from django.db.models import Q, QuerySet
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
READY_KINDS = set(BracketTemplate.Kind)
LETTERS = "ABCDEFGHIJKLMNOP"
DONE = [Match.Status.COMPLETED, Match.Status.WALKOVER]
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
        out["places"] = groups * math.ceil(max(entries, 1) / groups)
        out["matches"] = (
            sum(n * (n - 1) // 2 for n in sizes)
            + knockout
            - 1
            + (1 if s.get("third_place") and knockout >= 4 else 0)
        )
        if min(sizes) < max(advance, 2):
            out.update(fits=False, reason="too_few", value=groups * max(advance + 1, 2))
    if entries < low:
        out.update(fits=False, reason="too_few", value=low)
    elif entries > high:
        out.update(fits=False, reason="too_many", value=high)
    return out


def group_size(draw: Draw) -> int:
    groups = int((draw.structure or {}).get("groups") or 2)
    return max(1, draw.places // groups)


def group_members(draw: Draw) -> dict[str, list[str]]:
    """Group letter → entry ids, from the draw's slots (each group is a run of slots)."""
    if draw.kind != BracketTemplate.Kind.GROUPS_KNOCKOUT:
        return {}
    size = group_size(draw)
    groups = int((draw.structure or {}).get("groups") or 2)
    return {
        LETTERS[g]: [x for x in draw.slots[g * size : (g + 1) * size] if x and x != BYE]
        for g in range(groups)
    }


def _snake(groups: int, size: int) -> list[int]:
    """Slot order for filling groups evenly: A B C D, then D C B A, ..."""
    order: list[int] = []
    for row in range(size):
        cols = range(groups) if row % 2 == 0 else range(groups - 1, -1, -1)
        order.extend(g * size + row for g in cols)
    return order


# --- entries and slots -----------------------------------------------------------------------


def active_entries(category: EventCategory) -> list[EventRegistration]:
    return list(
        EventRegistration.objects.filter(category=category, status__in=ACTIVE, needs_partner=False)
        .select_related("member", "team")
        .order_by("seed_number", "created_at")
    )


def unpaired_count(category: EventCategory) -> int:
    """Spec 023: count active DOUBLES entries waiting for a partner (excluded from draws)."""
    return EventRegistration.objects.filter(
        category=category, status__in=ACTIVE, needs_partner=True
    ).count()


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


def begun(matches: QuerySet[Match]) -> QuerySet[Match]:
    """Those that somebody began to play. A bye is over from the start, and nobody played it."""
    return matches.filter(status__in=STARTED).exclude(score_payload__has_key="bye")


def _started(category: EventCategory) -> bool:
    return begun(Match.objects.filter(category=category)).exists()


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
    elif draw.kind == BracketTemplate.Kind.GROUPS_KNOCKOUT:
        groups = int((draw.structure or {}).get("groups") or 2)
        empty = [i for i in _snake(groups, group_size(draw)) if slots[i] is None]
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


def _make_tree(draw: Draw, places: int) -> dict[int, list[Match]]:
    """The knockout's empty matches, linked onward, with round names; plus the 3rd-place match."""
    category, s = draw.category, draw.structure or {}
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
    return by_round


def _lock_knockout(draw: Draw, regs: dict[str, EventRegistration]) -> None:
    """Two BYEs may meet: nobody comes out of that match. Whoever would have played against them
    goes on without a match, and if that is still being played, its winner goes one round further.
    """
    by_round = _make_tree(draw, draw.places)
    # Who comes to each side of a round: an entry, the match that decides it, or nobody.
    coming: list[EventRegistration | Match | None] = [regs.get(s or "") for s in draw.slots]
    for number in sorted(by_round):
        after: list[EventRegistration | Match | None] = []
        for index, match in enumerate(by_round[number]):
            sides = coming[index * 2 : index * 2 + 2]
            there = [side for side in sides if side is not None]
            if len(there) == 2:
                match.side_a_registration = _known(sides[0])
                match.side_b_registration = _known(sides[1])
                match.save()
                after.append(match)
                continue
            if match.next_match_id is None:
                raise DrawError("empty_half")
            only = there[0] if there else None
            match.status = Match.Status.COMPLETED
            match.score_payload = {"bye": True, "summary": "BYE"}
            if isinstance(only, EventRegistration):
                match.side_a_registration = match.winner_registration = only
                match.winner_side = Match.Side.A
            else:
                if only is not None:
                    only.next_match = match.next_match
                    only.next_match_slot = match.next_match_slot
                    only.save(update_fields=["next_match", "next_match_slot", "updated_at"])
                match.next_match, match.next_match_slot = None, Match.Side.NONE
            match.save()
            after.append(only)
        coming = after
    last = by_round[max(by_round)][0]
    if last.previous_matches.exclude(score_payload__has_key="bye").count() < 2:
        # Somebody is in the final without a semi-final, so only one side is left for 3rd place.
        Match.objects.filter(draw=draw, stage="THIRD").delete()
    draw.category.format = EventCategory.Format.KNOCKOUT


def _known(side: EventRegistration | Match | None) -> EventRegistration | None:
    return side if isinstance(side, EventRegistration) else None


def _lock_league(draw: Draw, regs: dict[str, EventRegistration]) -> None:
    _round_robin(draw, [regs[s] for s in draw.slots if s in regs])
    draw.category.format = EventCategory.Format.ROUND_ROBIN


def _round_robin(draw: Draw, players: list[EventRegistration], group: str = "") -> None:
    category = draw.category
    order: list[EventRegistration | None] = list(players)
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
                stage="GROUP" if group else "",
                group_label=group,
                round_label=f"Group {group} · Round {r}" if group else f"Round {r}",
                round_label_hi=f"समूह {group} · राउंड {r}" if group else f"राउंड {r}",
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


def _lock_groups(draw: Draw, regs: dict[str, EventRegistration]) -> None:
    s = draw.structure or {}
    advance = int(s.get("advance") or 2)
    members = group_members(draw)
    for ids in members.values():
        if len(ids) < max(advance, 2):
            raise DrawError("group_too_small", value=max(advance, 2))
    for letter, ids in members.items():
        _round_robin(draw, [regs[i] for i in ids if i in regs], letter)
    crossover = s.get("crossover") or []
    by_round = _make_tree(draw, len(crossover) * 2)
    for match, (code_a, code_b) in zip(by_round[1], crossover, strict=False):
        if code_a == BYE and code_b == BYE:
            raise DrawError("two_byes", value=match.bracket_position)
        is_bye_pair = (code_a == BYE) != (code_b == BYE)
        if code_a == BYE and code_b != BYE:
            code_a, code_b = code_b, code_a
        match.side_a_label = code_a
        match.side_b_label = code_b
        update_fields = ["side_a_label", "side_b_label", "updated_at"]
        if is_bye_pair:
            match.status = Match.Status.COMPLETED
            match.score_payload = {"bye": True, "summary": "BYE"}
            match.winner_side = Match.Side.A
            update_fields.extend(["status", "score_payload", "winner_side"])
        match.save(update_fields=update_fields)
    draw.category.format = EventCategory.Format.GROUPS_KNOCKOUT


@transaction.atomic
def lock_draw(draw: Draw, actor: Any) -> Draw:
    if draw.state == Draw.State.LOCKED:
        raise DrawError("locked")
    entries = active_entries(draw.category)
    slots = check_slots(draw, list(draw.slots), entries)
    groups = draw.kind == BracketTemplate.Kind.GROUPS_KNOCKOUT
    if not groups and any(s is None for s in slots):
        raise DrawError("empty_slots", value=slots.count(None))
    regs = {str(e.pk): e for e in entries}
    if draw.kind not in READY_KINDS:
        raise DrawError("coming_soon")
    if sum(1 for s in slots if s in regs) < 2:
        raise DrawError("too_few", value=2)
    draw.slots = slots
    _clear_matches(draw.category)
    if draw.kind == BracketTemplate.Kind.KNOCKOUT:
        _lock_knockout(draw, regs)
    elif groups:
        _lock_groups(draw, regs)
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
    draw.structure = {k: v for k, v in (draw.structure or {}).items() if k != "lots"}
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


# --- groups, then knockout ---


def group_tables(draw: Draw) -> dict[str, list[dict[str, Any]]]:
    from events.services.standings import compute_category_standings

    lots = (draw.structure or {}).get("lots") or {}
    return {
        letter: compute_category_standings(
            draw.category, group=letter, members=ids, lots=lots.get(letter) or ()
        )
        for letter, ids in group_members(draw).items()
    }


def groups_progress(draw: Draw | None) -> dict[str, bool]:
    if draw is None or draw.kind != BracketTemplate.Kind.GROUPS_KNOCKOUT:
        return {"groups_done": False, "knockout_filled": False}
    if draw.state != Draw.State.LOCKED:
        return {"groups_done": False, "knockout_filled": False}
    group = Match.objects.filter(draw=draw, stage="GROUP")
    done = (
        group.exists()
        and not group.exclude(status__in=DONE).exists()
        and not group.filter(score_payload__has_key="result_later").exists()
    )
    first = Match.objects.filter(draw=draw, stage="KNOCKOUT", round_number=1)
    filled = first.exists() and not first.filter(side_a_registration=None).exists()
    return {"groups_done": done, "knockout_filled": filled}


def _knockout_begun(draw: Draw) -> bool:
    return (
        Match.objects.filter(draw=draw, stage="KNOCKOUT")
        .exclude(status=Match.Status.SCHEDULED)
        .exclude(score_payload__has_key="bye")
        .exists()
    )


def level_sides(draw: Draw | None) -> list[dict[str, Any]]:
    """Spec 081: who is level on everything, where it counts for the knockout. The table has them
    by name, and a name must not decide who goes on. `chosen` are those whom the organizers put
    ahead, in this order, `open` the others; `asks` while it still matters who of them is next."""
    if draw is None or not groups_progress(draw)["groups_done"] or _knockout_begun(draw):
        return []
    through = int((draw.structure or {}).get("advance") or 0)
    out: list[dict[str, Any]] = []
    for letter, rows in group_tables(draw).items():
        start = 0
        while start < min(through, len(rows)):
            end = start
            while end < len(rows) - 1 and rows[end]["tie_break"] in ("lot", "name"):
                end += 1
            level = rows[start : end + 1]
            chosen = [row for row in level if row["tie_break"] == "lot"]
            if len(level) > 1:
                out.append(
                    {
                        "letter": letter,
                        "chosen": chosen,
                        "open": level[len(chosen) :],
                        "asks": len(level) - len(chosen) > 1 and start + len(chosen) < through,
                    }
                )
            start = end + 1
    return out


@transaction.atomic
def put_ahead(draw: Draw, letter: str, entry: str | None, shown: list[str], actor: Any) -> Draw:
    """The organizers drew lots, or the level sides played once more: this one is ahead of the
    others, after those in `shown`. Without an entry they decide this group again."""
    draw = Draw.objects.select_for_update(of=("self",)).get(pk=draw.pk)
    if _knockout_begun(draw):
        raise DrawError("started")
    here = [part for part in level_sides(draw) if part["letter"] == letter]
    lots = []
    names: list[str] = []
    for part in here if entry else []:
        chosen = [row["registration_id"] for row in part["chosen"]]
        rest = {row["registration_id"]: row["display_name"] for row in part["open"]}
        if entry in chosen:
            return draw  # Sent twice, saved once.
        if entry in rest:
            if shown != chosen:
                raise DrawError("stale")
            names = [*(row["display_name"] for row in part["chosen"]), rest[entry]]
        if entry in rest or chosen:
            ahead = [*chosen, entry] if entry in rest else chosen
            lots.append({"level": [*chosen, *rest], "ahead": ahead})
    if not here or (entry and not names):
        raise DrawError("not_level")
    structure = draw.structure or {}
    before = structure.get("lots") or {}
    if not entry and not before.get(letter):
        return draw
    draw.structure = {**structure, "lots": {**before, letter: lots}}
    draw.version += 1
    draw.save(update_fields=["structure", "version", "updated_at"])
    said = {"group": letter, "ahead": names}
    record(actor, "draw.ahead", "draw", draw.pk, str(draw.category), said)
    # The knockout keeps those who are in it until the group is decided again.
    asks = any(part["asks"] for part in level_sides(draw) if part["letter"] == letter)
    if not asks and groups_progress(draw)["knockout_filled"]:
        draw = advance_groups(draw, actor)
    return draw


def who_goes_on(
    draw: Draw,
) -> list[tuple[Match, EventRegistration | None, EventRegistration | None]]:
    """The first knockout round as the tables of the groups say it now."""
    first = list(
        Match.objects.select_for_update()
        .filter(draw=draw, stage="KNOCKOUT", round_number=1)
        .order_by("bracket_position")
    )
    tables = group_tables(draw)

    def pick(code: str) -> str | None:
        if not code or code == BYE:
            return None
        letter, rank_str = code[:1], code[1:]
        if rank_str and not rank_str.isdigit():
            return None
        rank = int(rank_str or 1)
        rows = tables.get(letter) or []
        return rows[rank - 1]["registration_id"] if len(rows) >= rank else None

    pairs = [(pick(a), pick(b)) for a, b in (draw.structure or {}).get("crossover") or []]
    wanted = [w for pair in pairs for w in pair if w]
    regs = {str(r.pk): r for r in EventRegistration.objects.filter(pk__in=wanted)}
    out = []
    for match, (a, b) in zip(first, pairs, strict=False):
        reg_a, reg_b = regs.get(a or ""), regs.get(b or "")
        if reg_a is None and (match.score_payload or {}).get("bye"):
            reg_a, reg_b = reg_b, None
        out.append((match, reg_a, reg_b))
    return out


@transaction.atomic
def advance_groups(draw: Draw, actor: Any) -> Draw:
    """FR-005: when every group match is done, the Organizer confirms; the top go through."""
    if draw.kind != BracketTemplate.Kind.GROUPS_KNOCKOUT or draw.state != Draw.State.LOCKED:
        raise DrawError("not_locked")
    if not groups_progress(draw)["groups_done"]:
        raise DrawError("groups_not_done")
    first = who_goes_on(draw)
    if any(
        m.status != Match.Status.SCHEDULED and not (m.score_payload or {}).get("bye")
        for m, _, _ in first
    ):
        raise DrawError("started")

    from events.services.brackets import advance_knockout_winner

    now = _now_iso()
    through: dict[str, str] = {}
    crossover = (draw.structure or {}).get("crossover") or []
    for (match, reg_a, reg_b), codes in zip(first, crossover, strict=False):
        is_bye_pair = (codes[0] == BYE) != (codes[1] == BYE)
        shown = [c for c in codes if c != BYE] if is_bye_pair else codes
        for code, reg in zip(shown, (reg_a, reg_b), strict=False):
            if reg is not None:
                through[code] = reg.display_name
        match.side_a_registration = reg_a
        match.side_b_registration = reg_b
        stamps = dict(match.field_updated_at or {})
        stamps.update(side_a_registration=now, side_b_registration=now)
        if is_bye_pair and reg_a is not None and reg_b is None:
            match.status = Match.Status.COMPLETED
            match.score_payload = {"bye": True, "summary": "BYE"}
            match.winner_registration = reg_a
            match.winner_side = Match.Side.A
            stamps.update(status=now, winner_registration=now, winner_side=now)
        match.field_updated_at = stamps
        match.version += 1
        match.save()
        if is_bye_pair and reg_a is not None and reg_b is None:
            advance_knockout_winner(match)
    draw.version += 1
    draw.save(update_fields=["version", "updated_at"])
    record(actor, "draw.advance", "draw", draw.pk, str(draw.category), {"through": through})
    return draw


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
    third.save(update_fields=[field, "field_updated_at", "version", "updated_at"])


@transaction.atomic
def remove_registration(registration: EventRegistration, actor: Any = None) -> None:
    """Spec 022 US2/FR-004: remove an entry from a list, protecting locked brackets.

    If a locked draw or any match references this registration, raises
    `DrawError("bracket_locked", match_ids=[...])`.
    """
    reg_id = str(registration.pk)
    match_ids = [
        str(mid)
        for mid in Match.objects.filter(category_id=registration.category_id)
        .filter(
            Q(side_a_registration_id=registration.pk)
            | Q(side_b_registration_id=registration.pk)
            | Q(winner_registration_id=registration.pk)
        )
        .values_list("id", flat=True)
    ]
    draw = Draw.objects.select_for_update().filter(category_id=registration.category_id).first()
    in_locked_draw = (
        draw is not None and draw.state == Draw.State.LOCKED and reg_id in (draw.slots or [])
    )
    if match_ids or in_locked_draw:
        raise DrawError("bracket_locked", match_ids=match_ids)

    if draw is not None and draw.state == Draw.State.DRAFT and reg_id in (draw.slots or []):
        draw.slots = [None if s == reg_id else s for s in draw.slots]
        draw.version += 1
        draw.save(update_fields=["slots", "version", "updated_at"])

    team = registration.team
    label = registration.display_name
    cat_id = registration.category_id
    registration.delete()
    if team is not None and not EventRegistration.objects.filter(team=team).exists():
        team.delete()
    if actor is not None:
        record(actor, "event.registration.remove", "category", cat_id, label)
