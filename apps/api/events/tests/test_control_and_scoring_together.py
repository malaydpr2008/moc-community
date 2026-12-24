"""An admin taps in Control in the same moment in which a scorer saves. Neither may undo the other.
Only PostgreSQL has the row locks this is about. Made-up people only."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from typing import Any

import pytest
from django.db import connection, connections

from events import models as m
from events.services import control, match_steps
from events.tests.control_client import make_admin, make_event, make_game, make_knockout, undo
from events.tests.match_saving import save_match
from events.tests.test_quick_control import act, code_of

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(connection.vendor != "postgresql", reason="SQLite has no row locks"),
]
SETUP = {"points_to": 21, "win_by": 2, "best_of": 3, "serves": ["A"]}


def _points(count: int) -> dict[str, Any]:
    points = [{"id": f"p{n}", "side": "A"} for n in range(count)]
    return {
        "status": "IN_PROGRESS",
        "winner_side": "",
        "is_draw": False,
        "score_payload": {"points": points, "rally_setup": SETUP},
    }


def _alone(work: Callable[[], Any]) -> Any:
    try:
        return work()
    finally:
        connections.close_all()


def _game(event: m.Festival, n: int) -> m.ActivityModule:
    by_points = {"rally_scoring": True}
    return make_game(event, f"Game {n}", live_status="LIVE", template_config=by_points)


def _event(games: int = 1) -> tuple[Any, Any, list[m.Match]]:
    event = make_event(status="LIVE")
    matches = [make_knockout(_game(event, n))["one"] for n in range(games)]
    admin, scorer = (make_admin(event, name)[0] for name in ("Kavya", "Mohan"))
    return admin, scorer, matches


def test_a_tap_that_has_read_the_match_makes_the_score_wait(monkeypatch: Any) -> None:
    admin, scorer, (match,) = _event()
    has_read, score_done = Event(), Event()
    look, held = match_steps.look, []

    def slow_look(row: m.Match) -> Any:
        if not held:  # The tap comes first. It stops here, with the match already read.
            held.append(1)
            has_read.set()
            score_done.wait(2)
        return look(row)

    monkeypatch.setattr(match_steps, "look", slow_look)

    def score() -> Any:
        has_read.wait(10)
        try:
            return save_match(scorer, match.pk, _points(3))
        finally:
            score_done.set()

    with ThreadPoolExecutor(2) as pool:
        tap = pool.submit(_alone, lambda: act(admin, "START", match))
        saved = pool.submit(_alone, score)
        assert code_of(tap.result(30)) == "APPLIED"
        assert saved.result(30).status_code == 200
    match.refresh_from_db()
    assert len(match.score_payload.get("points") or []) == 3


def test_an_undone_start_that_has_seen_no_points_makes_the_first_points_wait(
    monkeypatch: Any,
) -> None:
    admin, scorer, (match,) = _event()
    start = act(admin, "START", match)
    has_read, score_done = Event(), Event()
    has_points = control.has_points

    def slow_has_points(row: m.Match) -> bool:
        found = has_points(row)
        has_read.set()
        score_done.wait(2)
        return found

    monkeypatch.setattr(control, "has_points", slow_has_points)

    def score() -> Any:
        has_read.wait(10)
        try:
            return save_match(scorer, match.pk, _points(3), seen=_points(0) | {"score_payload": {}})
        finally:
            score_done.set()

    with ThreadPoolExecutor(2) as pool:
        back = pool.submit(_alone, lambda: undo(admin, start))
        saved = pool.submit(_alone, score)
        assert code_of(back.result(30)) == "APPLIED"
        answer = saved.result(30)
    match.refresh_from_db()
    # The scorer saw a running match, but it is not running any more: nothing is saved.
    assert (answer.status_code, answer.data["code"]) == (400, "changed_meanwhile")
    assert match.status == "SCHEDULED" and not match.score_payload.get("points")


def test_starts_and_first_points_at_once_all_get_an_answer() -> None:
    admin, scorer, matches = _event(6)
    for match in matches:
        ready = Barrier(2)

        def start(ready: Barrier = ready, match: m.Match = match) -> Any:
            ready.wait(10)
            return act(admin, "START", match)

        def score(ready: Barrier = ready, match: m.Match = match) -> Any:
            ready.wait(10)
            return save_match(scorer, match.pk, _points(3))

        with ThreadPoolExecutor(2) as pool:
            tap, saved = pool.submit(_alone, start), pool.submit(_alone, score)
            assert code_of(tap.result(30)) in ("APPLIED", "already_done")
            assert saved.result(30).status_code == 200
        match.refresh_from_db()
        assert match.status == "IN_PROGRESS" and len(match.score_payload["points"]) == 3


def test_a_result_and_a_last_point_do_not_mix() -> None:
    admin, scorer, (match,) = _event()
    assert code_of(act(admin, "START", match)) == "APPLIED"
    assert save_match(scorer, match.pk, _points(2)).status_code == 200
    ready = Barrier(2)

    def result() -> Any:
        ready.wait(10)
        return act(admin, "NOT_HERE", match, side="B")

    def score() -> Any:
        ready.wait(10)
        return save_match(scorer, match.pk, _points(3), seen=_points(2))

    with ThreadPoolExecutor(2) as pool:
        first, second = pool.submit(_alone, result), pool.submit(_alone, score)
        assert code_of(first.result(30)) == "APPLIED"
        point = second.result(30)
    match.refresh_from_db()
    # Whoever came first: the match is over, and a point that was confirmed is still there.
    assert (match.status, match.winner_side) == ("WALKOVER", "A")
    assert len(match.score_payload["points"]) == (3 if point.status_code == 200 else 2)
