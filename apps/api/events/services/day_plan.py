"""Specs 041 and 052: plan both days from courts, minutes and hours. Nothing is saved until an
organizer takes the plan, and the plan never starts or ends anything."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from accounts.models import MemberProfile
from core.history import record
from engine.planning import Clash, Need, Placed, Seat, Span, clashes, plan
from events.models import (
    ActivityModule,
    Festival,
    Match,
    ScheduleBlock,
    ScheduleTrack,
)
from events.services import control_board
from events.services.event_days import day_count
from events.services.plan_facts import GUESS, MATCH, RACE, STAGE, Fact, Facts, collect
from events.services.schedule import project_festival_schedule

DAY = 24 * 60
MOST_PLACES = 12
SMALL_GAP = 15  # A shorter wait belongs to the match before it, a longer one is a line of its own.
MOST_MAYBE = 30
PLACES = {
    "COURT": ("Court", "कोर्ट"),
    "TABLE": ("Table", "टेबल"),
    "BOARD": ("Board", "बोर्ड"),
    "GROUND": ("Ground", "मैदान"),
    "STAGE": ("Stage", "मंच"),
}
Template = ActivityModule.TemplateType
USUAL = {  # Kind of place, minutes for one, rest.
    Template.SETS_POINTS: ("COURT", 25, 15),
    Template.WIN_DRAW_LOSS: ("BOARD", 30, 10),
    Template.CRICKET_INNINGS: ("GROUND", 90, 30),
    Template.JUDGE_RUBRIC: ("STAGE", 5, 10),
}


class PlanError(Exception):
    def __init__(self, code: str, http_status: int = 409) -> None:
        super().__init__(code)
        self.code, self.http_status = code, http_status


# ---- Settings ----------------------------------------------------------------------------------


def settings_of(festival: Festival, modules: list[ActivityModule]) -> dict[str, Any]:
    """What was set last, with usual values for the rest."""
    old = festival.plan_settings or {}
    days = list(old.get("days") or [])[: day_count(festival)]
    days += [{"start": "09:00", "end": "18:00"}] * (day_count(festival) - len(days))
    known = {str(m.pk) for m in modules}
    games = []
    for module in modules:
        place, minutes, rest = USUAL.get(module.template_type, ("GROUND", 20, 10))
        game = {
            "id": str(module.pk),
            "place": place,
            "count": 1,
            "minutes": minutes,
            "rest": rest,
            "days": list(range(1, len(days) + 1)),
            "start": None,
            "same_as": None,
            **(old.get("games") or {}).get(str(module.pk), {}),
        }
        game["days"] = [d for d in game["days"] if d <= len(days)] or [1]
        if game["same_as"] not in known:
            game["same_as"] = None
        games.append(game)
    lunch = old["lunch"] if "lunch" in old else {"start": "13:00", "end": "14:00"}
    return {"days": days, "lunch": lunch, "games": games}


def _minute(text: str) -> int:
    hour, minute = str(text).split(":")[:2]
    return int(hour) * 60 + int(minute)


def _span(day: int, start: str, end: str) -> Span:
    base = (day - 1) * DAY
    first, last = _minute(start), _minute(end)
    return base + first, base + (last if last > first else last + DAY)  # Past midnight.


def _check(chosen: dict[str, Any], modules: list[ActivityModule]) -> None:
    ids = {str(m.pk) for m in modules}
    games = {str(g["id"]): g for g in chosen["games"]}
    if set(games) != ids:
        raise PlanError("games_changed")
    for game in games.values():
        other = str(game["same_as"]) if game["same_as"] else None
        if other and (other == str(game["id"]) or other not in ids or games[other]["same_as"]):
            raise PlanError("bad_place", 400)


# ---- The plan ----------------------------------------------------------------------------------


class _Draft:
    def __init__(self, facts: Facts, chosen: dict[str, Any]) -> None:
        self.facts = facts
        self.days = chosen["days"]
        self.games = {str(g["id"]): g for g in chosen["games"]}
        self.items = {f.id: f for f in facts.items}
        lunch = chosen.get("lunch")
        self.closed = (
            [_span(d, lunch["start"], lunch["end"]) for d in range(1, len(self.days) + 1)]
            if lunch
            else []
        )
        needs = [self.need(f) for f in facts.items]
        self.rest = {n.id: n.rest for n in needs}
        self.placed = plan(needs, self.closed)

    def places(self, module_id: UUID) -> list[str]:
        game = self.games[str(module_id)]
        owner = str(game["same_as"] or game["id"])
        return [f"{owner}:{n}" for n in range(1, self.games[owner]["count"] + 1)]

    def windows(self, module_id: UUID) -> tuple[Span, ...]:
        game = self.games[str(module_id)]
        out = []
        for day in sorted(set(game["days"])):
            opens, closes = _span(day, self.days[day - 1]["start"], self.days[day - 1]["end"])
            if game["start"] and not out:
                later = (day - 1) * DAY + _minute(game["start"])
                opens = later if opens < later < closes else opens
            out.append((opens, closes))
        return tuple(out)

    def need(self, fact: Fact) -> Need:
        game = self.games[str(fact.module_id)]
        return Need(
            id=fact.id,
            places=tuple(self.places(fact.module_id)),
            minutes=game["minutes"] * fact.times,
            rest=game["rest"],
            windows=self.windows(fact.module_id),
            people=fact.people,
            after=fact.after,
            order=fact.order,
        )

    def clashes(self) -> list[Clash]:
        return clashes(
            Seat(
                p.id,
                p.start,
                p.end,
                self.rest[p.id],
                self.items[p.id].people,
                self.items[p.id].maybe,
                str(self.items[p.id].category.pk),
            )
            for p in self.placed
        )

    def place_name(self, key: str) -> tuple[str, str]:
        owner, number = key.rsplit(":", 1)
        en, hi = PLACES[self.games[owner]["place"]]
        many = self.games[owner]["count"] > 1
        return (f"{en} {number}", f"{hi} {number}") if many else (en, hi)


def propose(festival: Festival, chosen: dict[str, Any] | None = None) -> dict[str, Any]:
    """The plan these settings give, and what is wrong with the schedule as it is saved."""
    if festival.start_date is None:
        raise PlanError("event_needs_date")
    facts = collect(festival)
    if chosen is None:
        chosen = settings_of(festival, facts.modules)
        _check(chosen, facts.modules)
    else:
        # Hours and courts are known before the draws: what was entered must not be lost.
        _check(chosen, facts.modules)
        _remember(festival, chosen)
    return _answer(festival, _Draft(facts, chosen), chosen)


def _answer(festival: Festival, draft: _Draft, chosen: dict[str, Any]) -> dict[str, Any]:
    facts = draft.facts
    zero = _midnight(festival)
    by_game: dict[str, list[Placed]] = defaultdict(list)
    for placed in draft.placed:
        by_game[str(draft.items[placed.id].module_id)].append(placed)
    games = []
    for module in facts.modules:
        rows = by_game[str(module.pk)]
        kinds = [draft.items[p.id].kind for p in rows]
        ends: dict[int, int] = {}
        for p in rows:
            day = p.start // DAY + 1
            ends[day] = max(ends.get(day, 0), p.end)
        games.append(
            {
                "id": str(module.pk),
                "name": module.name,
                "name_hi": module.name_hi or "",
                "items": sum(draft.items[p.id].times for p in rows),
                "guessed": kinds.count(GUESS),
                "on_stage": STAGE in kinds,
                "ends": [{"day": d, "at": _at(zero, m)} for d, m in sorted(ends.items())],
                "over": max((p.over for p in rows), default=0),
                "late": sum(1 for p in rows if p.over),
            }
        )
    sure, maybe = _lines(draft.clashes(), {p.id: p.start for p in draft.placed}, facts, zero)
    now_sure, now_maybe = saved_clashes(festival, draft)
    return {
        "settings": chosen,
        "first_day": festival.start_date,
        "can_save": not facts.begun and any(f.kind != GUESS for f in facts.items),
        "begun": facts.begun,
        "games": games,
        "days": [_day(draft, d, zero) for d in range(1, len(draft.days) + 1)],
        "clashes": sure,
        "maybe": maybe[:MOST_MAYBE],
        "maybe_count": len(maybe),
        "saved": ScheduleBlock.objects.filter(track__festival=festival).exists(),
        "saved_clashes": now_sure,
        "saved_maybe_count": len(now_maybe),
    }


def _day(draft: _Draft, day: int, zero: datetime) -> dict[str, Any]:
    """What each place does on this day, in order."""
    rows: dict[str, list[Placed]] = defaultdict(list)
    for p in draft.placed:
        if p.start // DAY + 1 == day:
            rows[p.place].append(p)
    order = {str(m.pk): i for i, m in enumerate(draft.facts.modules)}
    places = []
    for key in sorted(rows, key=lambda k: (order[k.rsplit(":", 1)[0]], int(k.rsplit(":", 1)[1]))):
        name, name_hi = draft.place_name(key)
        places.append(
            {
                "key": key,
                "name": name,
                "name_hi": name_hi,
                "items": [
                    {
                        **_what(draft.items[p.id]),
                        "start": _at(zero, p.start),
                        "end": _at(zero, p.end),
                        "over": p.over > 0,
                    }
                    for p in rows[key]
                ],
            }
        )
    return {"day": day, "places": places}


def _what(fact: Fact) -> dict[str, Any]:
    module, match = fact.category.module, fact.match
    return {
        "id": fact.id,
        "kind": fact.kind,
        "game": module.name,
        "game_hi": module.name_hi or "",
        "group": fact.category.name,
        "group_hi": fact.category.name_hi or "",
        "round": match.round_label if match else "",
        "round_hi": match.round_label_hi if match else "",
        "side_a": match.side_a_name if match and match.side_a_registration_id else "",
        "side_b": match.side_b_name if match and match.side_b_registration_id else "",
    }


def _lines(
    found: list[Clash], starts: dict[str, int], facts: Facts, zero: datetime
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    items = {f.id: f for f in facts.items}
    for fact in facts.items:
        for entry in fact.performances:
            items[str(entry.pk)] = fact
    out: tuple[list[dict[str, Any]], list[dict[str, Any]]] = ([], [])
    for clash in found:
        person = facts.names.get(clash.person)
        if person is None:
            continue
        out[0 if clash.sure else 1].append(
            {
                "name": person.full_name,
                "name_hi": person.full_name_hi or "",
                "village_unit": person.village_unit,
                "village_unit_hi": person.village_unit_hi or "",
                "gap": clash.gap,
                "first": {**_what(items[clash.first]), "start": _at(zero, starts[clash.first])},
                "second": {**_what(items[clash.second]), "start": _at(zero, starts[clash.second])},
            }
        )
    return out


def saved_clashes(
    festival: Festival, draft: _Draft
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The same look at the schedule as it stands now, also after moves by hand."""
    facts, zero, items = draft.facts, _midnight(festival), draft.items
    planned = set(
        ScheduleTrack.objects.filter(festival=festival, from_plan=True).values_list("pk", flat=True)
    )
    seats, starts = [], {}
    for track in project_festival_schedule(festival)["tracks"]:
        for block in track["blocks"]:
            begins, ends = block["projected_start_at"], block["projected_end_at"]
            if block["state"] != ScheduleBlock.State.QUEUED or begins is None or ends is None:
                continue
            key = str(block["match_id"] or block["performance_id"] or block["category_id"] or "")
            fact = items.get(key) or items.get(str(block["category_id"]))
            if fact is None or fact.kind == GUESS:
                continue
            alone = facts.performers.get(block["performance_id"])
            starts[key] = _minutes(zero, begins)
            over = _minutes(zero, ends)
            if track["id"] in planned and fact.kind in (MATCH, RACE):
                # A short wait of the court was saved with the match before it: that is rest.
                usual = starts[key] + draft.games[str(fact.module_id)]["minutes"]
                over = usual if usual < over <= usual + SMALL_GAP else over
            seats.append(
                Seat(
                    key,
                    starts[key],
                    over,
                    draft.rest.get(fact.id, 0),
                    fact.people if alone is None else alone,
                    fact.maybe,
                    str(fact.category.pk),
                )
            )
    # Somebody with two performances in one group goes on twice, in the order of the stage.
    group = {str(e.pk): f.id for f in facts.items for e in f.performances}
    found = [
        c
        for c in clashes(seats)
        if not (c.first in group and group[c.first] == group.get(c.second))
    ]
    return _lines(found, starts, facts, zero)


# ---- Saving ------------------------------------------------------------------------------------


@transaction.atomic
def save(festival: Festival, chosen: dict[str, Any], actor: MemberProfile) -> dict[str, Any]:
    """The plan becomes the schedule. Lines made by hand stay, without the matches planned here."""
    Festival.objects.select_for_update().get(pk=festival.pk)
    if festival.start_date is None:
        raise PlanError("event_needs_date")
    facts = collect(festival)
    _check(chosen, facts.modules)
    if (
        facts.begun
        or ScheduleTrack.objects.filter(festival=festival, anchor_started_at__isnull=False).exists()
    ):
        raise PlanError("already_begun")
    draft = _Draft(facts, chosen)
    real = [p for p in draft.placed if draft.items[p.id].kind != GUESS]
    if not real:
        raise PlanError("nothing_to_plan")

    _clear(festival, [draft.items[p.id] for p in real])
    zero = _midnight(festival)
    lanes: dict[tuple[int, str], list[Placed]] = defaultdict(list)
    for placed in real:
        lanes[(placed.start // DAY + 1, placed.place)].append(placed)
    order = {str(m.pk): i for i, m in enumerate(facts.modules)}
    lane_order = sorted(
        lanes, key=lambda k: (k[0], order[k[1].rsplit(":", 1)[0]], int(k[1].rsplit(":", 1)[1]))
    )
    changed: list[Match] = []
    for position, (day, key) in enumerate(lane_order):
        rows = sorted(lanes[(day, key)], key=lambda p: p.start)
        name, name_hi = draft.place_name(key)
        modules = {draft.items[p.id].module_id for p in rows}
        first = rows[0].start % DAY
        track = ScheduleTrack.objects.create(
            festival=festival,
            activity_module_id=next(iter(modules)) if len(modules) == 1 else None,
            title=name,
            title_hi=name_hi,
            day_number=day,
            default_item_minutes=min(360, draft.games[str(next(iter(modules)))]["minutes"]),
            planned_start_time=time(first // 60, first % 60),
            display_order=position,
            from_plan=True,
        )
        blocks: list[ScheduleBlock] = []
        for p, following in zip(rows, [*rows[1:], None], strict=True):
            fact = draft.items[p.id]
            wait = following.start - p.end if following else 0
            new = _blocks(track, fact, p, wait if wait <= SMALL_GAP else 0)
            blocks += new
            if wait > SMALL_GAP and following:
                blocks += _waits(track, p.end, following.start, draft.closed)
            if fact.match is not None:
                fact.match.scheduled_at = _at(zero, p.start)
                fact.match.court_or_table = name
                changed.append(fact.match)
        for index, block in enumerate(blocks):
            block.order_index = index
        ScheduleBlock.objects.bulk_create(blocks)
    stamp = timezone.now().isoformat()
    for match in changed:
        match.version += 1
        match.field_updated_at = {
            **(match.field_updated_at or {}),
            "scheduled_at": stamp,
            "court_or_table": stamp,
        }
        match.updated_at = timezone.now()
    Match.objects.bulk_update(
        changed, ["scheduled_at", "court_or_table", "version", "field_updated_at", "updated_at"]
    )
    _remember(festival, chosen)
    record(
        actor,
        "schedule.planned",
        "festival",
        festival.pk,
        festival.display_title,
        {"items": len(real), "places": len(lanes)},
    )
    transaction.on_commit(lambda: control_board.forget(festival.pk))
    return _answer(festival, draft, chosen)


def _remember(festival: Festival, chosen: dict[str, Any]) -> None:
    festival.plan_settings = {
        "days": chosen["days"],
        "lunch": chosen["lunch"],
        "games": {
            str(g["id"]): {k: _plain(v) for k, v in g.items() if k != "id"} for g in chosen["games"]
        },
    }
    festival.save(update_fields=["plan_settings"])


def _plain(value: Any) -> Any:
    return str(value) if isinstance(value, UUID) else value


def _clear(festival: Festival, planned: list[Fact]) -> None:
    """Take out the last plan, and what is planned now from the lines made by hand."""
    ScheduleTrack.objects.filter(festival=festival, from_plan=True).delete()
    hand = ScheduleBlock.objects.filter(track__festival=festival)
    touched = set()
    for rows in (
        hand.filter(match__in=[f.match.pk for f in planned if f.match]),
        hand.filter(performance__in=[e.pk for f in planned for e in f.performances]),
        hand.filter(
            category__in=[f.category.pk for f in planned if f.kind in (RACE, STAGE)],
            match__isnull=True,
            performance__isnull=True,
        ),
    ):
        touched |= set(rows.values_list("track_id", flat=True))
        rows.delete()
    ScheduleTrack.objects.filter(pk__in=touched, blocks__isnull=True).delete()


def _blocks(track: ScheduleTrack, fact: Fact, placed: Placed, wait: int) -> list[ScheduleBlock]:
    minutes = placed.end - placed.start
    if fact.kind == MATCH:
        return [_block(track, minutes + wait, match=fact.match, category=fact.category)]
    if fact.performances:
        each = minutes // len(fact.performances)
        return [
            _block(track, each, performance=entry, category=fact.category)
            for entry in fact.performances
        ]
    return _cut(track, minutes + wait, category=fact.category)


def _waits(track: ScheduleTrack, start: int, end: int, closed: list[Span]) -> list[ScheduleBlock]:
    lunch = any(start < b and end > a for a, b in closed)
    title, title_hi = ("Lunch", "भोजन") if lunch else ("Break", "विराम")
    return _cut(track, end - start, title=title, title_hi=title_hi)


def _cut(track: ScheduleTrack, minutes: int, **what: Any) -> list[ScheduleBlock]:
    """A block has six hours at most."""
    out = []
    while minutes > 0:
        out.append(_block(track, min(360, minutes), **what))
        minutes -= 360
    return out


def _block(track: ScheduleTrack, minutes: int, **what: Any) -> ScheduleBlock:
    return ScheduleBlock(track=track, duration_minutes=max(1, min(360, minutes)), **what)


# ---- Time --------------------------------------------------------------------------------------


def _midnight(festival: Festival) -> datetime:
    zone = ZoneInfo(settings.COMMUNITY_TIME_ZONE)
    return datetime.combine(festival.start_date, time(0), tzinfo=zone)


def _at(zero: datetime, minute: int) -> datetime:
    return zero + timedelta(minutes=minute)


def _minutes(zero: datetime, at: datetime) -> int:
    return round((at - zero).total_seconds() / 60)
