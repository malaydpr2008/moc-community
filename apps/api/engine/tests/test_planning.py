"""Spec 041: the calculation alone, without a database."""

from __future__ import annotations

import ast
import random
import time
from pathlib import Path

import engine
from engine.planning import Need, Seat, clashes, plan

DAY = ((540, 1080), (1980, 2520))  # 9:00 to 18:00 on both days.


def need(pk: str, people: str = "", **more) -> Need:  # noqa: ANN003
    values = {"places": ("c1", "c2"), "minutes": 20, "rest": 10, "windows": DAY, **more}
    return Need(id=pk, people=frozenset(people), **values)


def seats(needs: list[Need], placed) -> list[Seat]:  # noqa: ANN001
    by_id = {n.id: n for n in needs}
    return [Seat(p.id, p.start, p.end, by_id[p.id].rest, by_id[p.id].people) for p in placed]


def test_two_places_are_filled_side_by_side() -> None:
    placed = plan([need("a", "12"), need("b", "34"), need("c", "56")])
    assert [(p.id, p.place, p.start) for p in placed] == [
        ("a", "c1", 540),
        ("b", "c2", 540),
        ("c", "c1", 560),
    ]


def test_a_person_in_two_games_gets_rest_and_the_court_does_not_wait() -> None:
    needs = [
        need("a", "12", places=("c1",)),
        need("b", "13", places=("t1",), rest=15),
        need("c", "45", places=("t1",)),
    ]
    at = {p.id: p.start for p in plan(needs)}
    assert (at["a"], at["c"]) == (540, 540)
    assert at["b"] == 575  # After 9:20 and the longer rest of the two.


def test_the_final_waits_for_both_semi_finals() -> None:
    needs = [need("s1", "12"), need("s2", "34"), need("f", after=("s1", "s2"), order=(2,))]
    assert {p.id: p.start for p in plan(needs)}["f"] == 570


def test_nothing_runs_into_lunch_or_the_night() -> None:
    needs = [need(str(i), minutes=50, places=("c1",)) for i in range(12)]
    lunch = (780, 840)
    placed = plan(needs, [lunch])
    assert all(p.end <= lunch[0] or p.start >= lunch[1] for p in placed)
    assert all(any(a <= p.start and p.end <= b for a, b in DAY) for p in placed)
    assert max(p.start for p in placed) >= DAY[1][0]


def test_what_does_not_fit_says_by_how_much() -> None:
    placed = plan([need(str(i), minutes=60, places=("c1",), windows=(DAY[0],)) for i in range(10)])
    assert [p.over for p in placed] == [0] * 9 + [60]


def test_a_draw_that_waits_for_itself_does_not_hang() -> None:
    assert len(plan([need("a", after=("b",)), need("b", after=("a",))])) == 2


def test_clashes_sure_and_possible() -> None:
    rows = [
        Seat("a", 0, 20, 10, frozenset("12")),
        Seat("b", 10, 30, 10, frozenset("13")),
        Seat("c", 35, 50, 10, frozenset("3"), family="x"),
        Seat("d", 15, 30, 10, frozenset(), frozenset("2")),
        Seat("e", 45, 60, 10, frozenset(), frozenset("3"), family="x"),
    ]
    found = [(c.person, c.first, c.second, c.gap, c.sure) for c in clashes(rows)]
    assert found == [
        ("1", "a", "b", -10, True),
        ("3", "b", "c", 5, True),
        ("2", "a", "d", -5, False),
    ]


def test_a_large_event_has_no_clash_is_quick_and_always_the_same() -> None:
    rnd = random.Random(4)
    needs = []
    for g in range(6):
        for i in range(50):
            both = rnd.sample(range(250), 2)
            needs.append(
                Need(
                    f"{g}-{i}",
                    tuple(f"g{g}c{c}" for c in range(3)),
                    20,
                    15,
                    DAY,
                    frozenset(both),
                    order=(1,),
                )
            )
    begin = time.perf_counter()
    placed = plan(needs, [(780, 840)])
    assert time.perf_counter() - begin < 10
    assert clashes(seats(needs, placed)) == []
    assert placed == plan(needs, [(780, 840)])
    assert not any(p.over for p in placed)


def test_the_engine_knows_nothing_of_the_site() -> None:
    for path in Path(engine.__file__).parent.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else []
            )
            for name in names:
                assert name.split(".")[0] not in {
                    "django",
                    "rest_framework",
                    "events",
                    "accounts",
                    "core",
                    "sync_engine",
                    "config",
                }
