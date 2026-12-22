"""Spec 031 Part B: ball-by-ball cricket. The scripted matches are counted by hand; the web runs
the same file (`lib/balls.test.ts`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from django.core.exceptions import ValidationError

from events.models import Match
from events.services.balls import clean_balls, clean_setup, replay
from events.tests.test_scorecards import _admin, _patch, _with_lineups

SCRIPTS = json.loads(
    (Path(__file__).parent / "fixtures" / "cricket_scripts.json").read_text(encoding="utf-8")
)["scripts"]


def _compact(card: dict[str, Any]) -> dict[str, Any]:
    return {
        "side": card["side"],
        "runs": card["runs"],
        "wickets": card["wickets"],
        "overs": card["overs"],
        "extras": card["extras"],
        "batting": [
            [
                b["member_id"],
                b["runs"],
                b["balls"],
                b["fours"],
                b["sixes"],
                b["how_out"],
                b["fielder_id"],
                b["bowler_id"],
            ]
            for b in card["batting"]
        ],
        "bowling": [
            [
                b["member_id"],
                b["overs"],
                b["maidens"],
                b["runs"],
                b["wickets"],
                b["wides"],
                b["no_balls"],
            ]
            for b in card["bowling"]
        ],
        "falls": [[f["score"], f["over"], f["batter_id"]] for f in card["fall_of_wickets"]],
    }


@pytest.mark.parametrize("script", SCRIPTS, ids=[s["name"] for s in SCRIPTS])
def test_scripted_match_equals_the_hand_count(script: dict[str, Any]) -> None:
    """SC-002."""
    out = replay(
        clean_balls(script["balls"]),
        clean_setup(script["setup"]),
        over_limit=script["over_limit"],
        all_out=script["all_out"],
    )
    assert [_compact(c) for c in out["innings"]] == script["expect"]["innings"]
    assert out["live"] == script["expect"]["live"]


@pytest.mark.parametrize(
    "bad",
    [
        {"striker": "a1", "non_striker": "a1"},
        {"extra": "wide", "runs": 2},
        {"out": "a9", "how": "bowled"},
        {"out": "a1", "how": "not_out"},
        {"inn": 3},
        {"extra": "dead_ball"},
        {"runs": 9},
        {"kind": "retire", "out": "a1", "how": "bowled"},
    ],
)
def test_a_wrong_ball_is_refused(bad: dict[str, Any]) -> None:
    ball = {"id": "x1", "inn": 1, "striker": "a1", "non_striker": "a2", "bowler": "b1", **bad}
    with pytest.raises(ValidationError):
        clean_balls([ball])


def test_the_same_ball_twice_is_refused() -> None:
    ball = {"id": "x1", "inn": 1, "striker": "a1", "non_striker": "a2", "bowler": "b1"}
    with pytest.raises(ValidationError):
        clean_balls([ball, dict(ball)])


def _real_ids(balls: list[dict[str, Any]], bat: list[str], bowl: list[str]) -> list[dict]:
    def real(value: str) -> str:
        if not value:
            return value
        pool = bat if value[0] == "a" else bowl
        return pool[int(value[1:]) - 1]

    keys = ("striker", "non_striker", "bowler", "out", "fielder")
    return [{**b, **{k: real(b[k]) for k in keys}} for b in balls]


@pytest.mark.django_db
def test_balls_saved_on_the_match_make_the_scorecard_and_the_result() -> None:
    match, bat, bowl = _with_lineups()
    admin = _admin()
    script = SCRIPTS[0]
    payload = {
        "balls": _real_ids(script["balls"], bat, bowl),
        "ball_setup": script["setup"],
        "reduced_overs": script["over_limit"],
    }
    res = _patch(admin, match, payload, status="IN_PROGRESS")
    assert res.status_code == 200, res.json()
    saved = Match.objects.get(pk=match.pk)
    p = saved.score_payload
    assert p["mode"] == "FULL"
    assert [(i["side"], i["runs"], i["wickets"], i["overs"]) for i in p["innings"]] == [
        ("A", 25, 3, "2.0"),
        ("B", 26, 0, "1.5"),
    ]
    assert len(p["balls"]) == len(script["balls"])
    assert p["live"]["match_over"] is True and p["live"]["need_runs"] == 0
    assert saved.winner_side == "B"

    # A batter from outside the playing XI is named, not saved.
    stranger = {**payload["balls"][0], "id": "x99", "striker": bowl[3], "inn": 1}
    bad = _patch(admin, match, {**payload, "balls": [stranger]}, status="IN_PROGRESS")
    assert bad.status_code == 400
    assert any(p["code"] == "not_in_lineup" for p in bad.json()["problems"])

    # Undo is the same list without the last ball.
    undone = _patch(admin, match, {**payload, "balls": payload["balls"][:-1]}, status="IN_PROGRESS")
    assert undone.status_code == 200
    second = Match.objects.get(pk=match.pk).score_payload["innings"][1]
    assert (second["runs"], second["overs"]) == (22, "1.4")
