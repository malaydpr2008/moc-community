"""Who plays when and where, so that nobody is needed in two places (specs 041 and 052).

All times are whole minutes since midnight before the first day.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

Span = tuple[int, int]


@dataclass(frozen=True)
class Need:
    """A match, race or performance that needs a place, minutes and people."""

    id: str
    places: tuple[str, ...]
    minutes: int
    rest: int
    windows: tuple[Span, ...]  # When its game may be played, in order. The last one may run over.
    people: frozenset[Any] = frozenset()
    after: tuple[str, ...] = ()  # What must be over first.
    order: tuple[int, ...] = ()


@dataclass(frozen=True)
class Placed:
    id: str
    place: str
    start: int
    end: int
    over: int  # Minutes after the end of the last window.


@dataclass(frozen=True)
class Seat:
    """Something that has its time already."""

    id: str
    start: int
    end: int
    rest: int
    people: frozenset[Any] = frozenset()
    maybe: frozenset[Any] = frozenset()  # Who may reach it.
    family: str = ""  # One draw: who may reach a round always comes from the one before.


@dataclass(frozen=True)
class Clash:
    person: Any
    first: str
    second: str
    gap: int  # Minutes between them; below zero they overlap.
    sure: bool


def plan(needs: Sequence[Need], closed: Iterable[Span] = ()) -> list[Placed]:
    """Again and again, whatever can start first goes to a free place. The same needs in the same
    order always give the same plan."""
    shut = sorted(closed)
    by_id = {n.id: n for n in needs}
    load: dict[Any, int] = defaultdict(int)
    for need in needs:
        for person in need.people:
            load[person] += 1
    free: dict[str, int] = defaultdict(int)
    busy: dict[Any, list[tuple[int, int, int]]] = defaultdict(list)
    done: dict[str, Placed] = {}
    waiting = {n.id: i for i, n in enumerate(needs)}
    best: dict[str, tuple[int, str]] = {}

    def earliest(need: Need) -> tuple[int, str]:
        ready = 0
        for other in need.after:
            if other in done:
                rest = max(need.rest, by_id[other].rest)
                ready = max(ready, done[other].end + rest)
        found = [
            (_first_start(need, max(ready, free[p]), shut, busy), i)
            for i, p in enumerate(need.places)
        ]
        at, i = min(found)
        return at, need.places[i]

    while waiting:
        open_now = [
            pk for pk in waiting if not any(a in waiting for a in by_id[pk].after if a != pk)
        ]
        if not open_now:  # Two matches wait for each other: broken draws must not hang the plan.
            open_now = list(waiting)
        for pk in open_now:
            if pk not in best:
                best[pk] = earliest(by_id[pk])
        chosen = min(
            open_now,
            key=lambda pk: (
                best[pk][0],
                by_id[pk].order,
                -max((load[p] for p in by_id[pk].people), default=0),
                waiting[pk],
            ),
        )
        need, (start, place) = by_id[chosen], best[chosen]
        end = start + need.minutes
        done[chosen] = Placed(chosen, place, start, end, max(0, end - need.windows[-1][1]))
        del waiting[chosen]
        free[place] = end
        for person in need.people:
            busy[person].append((start, end, need.rest))
        for pk in list(best):
            other = by_id[pk]
            if pk == chosen or place in other.places or need.people & other.people:
                del best[pk]
    return sorted(done.values(), key=lambda p: (p.start, p.place, p.id))


def _first_start(
    need: Need, at: int, shut: list[Span], busy: dict[Any, list[tuple[int, int, int]]]
) -> int:
    """The first minute from `at` on that breaks no rule."""
    last = len(need.windows) - 1
    while True:
        before = at
        for i, (opens, closes) in enumerate(need.windows):
            if at + need.minutes <= closes or i == last:
                at = max(at, opens)
                if at + need.minutes <= closes or i == last:
                    break
        for opens, closes in shut:
            if at < closes and at + need.minutes > opens:
                at = closes
        for person in need.people:
            for start, end, rest in busy[person]:
                gap = max(rest, need.rest)
                if at < end + gap and at + need.minutes + gap > start:
                    at = end + gap
        if at == before:
            return at


def clashes(seats: Iterable[Seat]) -> list[Clash]:
    """Everybody who is needed twice at once, or has less rest than was set."""
    by_person: dict[Any, list[tuple[Seat, bool]]] = defaultdict(list)
    for seat in seats:
        for person in seat.people:
            by_person[person].append((seat, True))
        for person in seat.maybe - seat.people:
            by_person[person].append((seat, False))
    out: list[Clash] = []
    for person, rows in by_person.items():
        rows.sort(key=lambda r: (r[0].start, r[0].end, r[0].id))
        for i, (one, sure_one) in enumerate(rows):
            for two, sure_two in rows[i + 1 :]:
                gap = two.start - one.end
                if gap >= max(one.rest, two.rest):
                    continue
                sure = sure_one and sure_two
                if not sure and one.family and one.family == two.family:
                    continue
                out.append(Clash(person, one.id, two.id, gap, sure))
    return sorted(out, key=lambda c: (not c.sure, c.gap, c.first, c.second, str(c.person)))
