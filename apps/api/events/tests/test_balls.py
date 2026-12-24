"""Spec 031 Part B: ball-by-ball cricket. The scripted matches are counted by hand; the web runs
the same file (`lib/balls.test.ts`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from django.core.exceptions import ValidationError

from accounts.models import RoleAssignment
from accounts.tests.test_member_register import _person
from events.models import EventCategory, Match
from events.services.balls import clean_balls, clean_setup, replay
from events.tests.test_scorecards import _admin, _patch, _problems, _with_lineups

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
    assert [_compact(c) for c in out["super_over"]] == script["expect"].get("super_over", [])
    assert out["live"] == script["expect"]["live"]


@pytest.mark.parametrize(
    "bad",
    [
        {"striker": "a1", "non_striker": "a1"},
        {"extra": "wide", "runs": 2},
        {"out": "a9", "how": "bowled"},
        {"out": "a1", "how": "not_out"},
        {"inn": 5},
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
    problems = _problems(match, {**payload, "balls": [stranger]})
    assert any(p["code"] == "not_in_lineup" for p in problems)

    # Undo is the same list without the last ball.
    undone = _patch(admin, match, {**payload, "balls": payload["balls"][:-1]}, status="IN_PROGRESS")
    assert undone.status_code == 200
    second = Match.objects.get(pk=match.pk).score_payload["innings"][1]
    assert (second["runs"], second["overs"]) == (22, "1.4")


def _knockout(match: Match) -> None:
    EventCategory.objects.filter(pk=match.category_id).update(format=EventCategory.Format.KNOCKOUT)


@pytest.mark.django_db
def test_a_tied_knockout_is_won_in_the_super_over() -> None:
    """US4: the super over decides; it is not in the innings, so no player figures change."""
    match, bat, bowl = _with_lineups()
    _knockout(match)
    script = next(s for s in SCRIPTS if s["setup"].get("super_over"))
    payload = {
        "balls": _real_ids(script["balls"], bat, bowl),
        "ball_setup": script["setup"],
        "reduced_overs": script["over_limit"],
    }
    res = _patch(_admin(), match, payload, status="COMPLETED")
    assert res.status_code == 200, res.json()
    saved = Match.objects.get(pk=match.pk)
    p = saved.score_payload
    assert len(p["innings"]) == 2 and [i["runs"] for i in p["super_over"]] == [6, 7]
    assert p["decided_by"] == "SUPER_OVER"
    assert saved.winner_side == "A" and "super over" in p["result_text"]


@pytest.mark.django_db
def test_the_toss_is_kept_with_the_balls_and_nonsense_is_dropped() -> None:
    match, bat, bowl = _with_lineups()
    admin = _admin()
    script = SCRIPTS[0]
    payload = {
        "balls": _real_ids(script["balls"], bat, bowl)[:3],
        "ball_setup": script["setup"],
        "reduced_overs": script["over_limit"],
        "toss_winner": "B",
        "toss_decision": "BOWL",
    }
    res = _patch(admin, match, payload, status="IN_PROGRESS")
    assert res.status_code == 200, res.json()
    saved = Match.objects.get(pk=match.pk).score_payload
    assert (saved["toss_winner"], saved["toss_decision"]) == ("B", "BOWL")

    odd = {**payload, "toss_winner": "somebody", "toss_decision": {"x": 1}}
    assert _patch(admin, match, odd, status="IN_PROGRESS").status_code == 200
    saved = Match.objects.get(pk=match.pk).score_payload
    assert (saved["toss_winner"], saved["toss_decision"]) == ("", "")


def _tie() -> dict[str, Any]:
    return {
        "innings": [
            {"side": "A", "runs": 50, "wickets": 3, "overs": "6.0"},
            {"side": "B", "runs": 50, "wickets": 5, "overs": "6.0"},
        ]
    }


@pytest.mark.django_db
def test_a_tied_knockout_needs_a_winner_and_only_an_organizer_decides_it() -> None:
    match, *_ = _with_lineups()
    _knockout(match)
    scorer, profile = _person("scorer-031@samaj.test", "Scorer")
    RoleAssignment.objects.create(
        member=profile,
        role=RoleAssignment.Role.MATCH_SCORER,
        scope_festival_id=match.category.module.festival_id,
        scope_item_id=match.pk,
    )
    assert _patch(scorer, match, _tie(), status="COMPLETED").status_code == 400

    decided = {**_tie(), "decided_by": "BOWL_OUT", "decided_winner": "B"}
    refused = _patch(scorer, match, decided, status="COMPLETED")
    assert refused.status_code == 403
    assert refused.json()["code"] == "organizer_decision_only"

    res = _patch(_admin(), match, decided, status="COMPLETED")
    assert res.status_code == 200, res.json()
    saved = Match.objects.get(pk=match.pk)
    assert saved.winner_side == "B" and not saved.is_draw
    assert saved.score_payload["decided_by"] == "BOWL_OUT"
    assert "bowl-out" in saved.score_payload["result_text"]

    # The result ended the job of the scorer (ADR 0021).
    kept = {**decided, "result_text": ""}
    assert _patch(scorer, match, kept, status="COMPLETED").status_code == 403


@pytest.mark.django_db
def test_a_tied_semi_final_decided_by_an_organizer_puts_the_winner_in_the_final() -> None:
    semi, *_ = _with_lineups()
    admin = _admin()
    _knockout(semi)
    final = Match.objects.create(category=semi.category, round_label="Final", round_number=2)
    Match.objects.filter(pk=semi.pk).update(
        round_label="Semi-final", round_number=1, next_match=final, next_match_slot="B"
    )
    # A tie alone sends nobody on.
    assert _patch(admin, semi, _tie(), status="COMPLETED").status_code == 400
    final.refresh_from_db()
    assert final.side_a_registration_id is None and final.side_b_registration_id is None

    decided = {
        **_tie(),
        "decided_by": "ORGANIZER",
        "decided_winner": "B",
        "decided_reason": "More boundaries",
    }
    res = _patch(admin, semi, decided, status="COMPLETED")
    assert res.status_code == 200, res.json()
    semi.refresh_from_db()
    final.refresh_from_db()
    assert final.side_b_registration_id == semi.side_b_registration_id
    assert final.side_a_registration_id is None


@pytest.mark.django_db
def test_an_unfinished_knockout_can_be_sent_through_by_an_organizer() -> None:
    match, *_ = _with_lineups()
    _knockout(match)
    payload = {
        "innings": [{"side": "A", "runs": 40, "wickets": 2, "overs": "4.0"}],
        "decided_by": "ORGANIZER",
        "decided_winner": "A",
        "decided_reason": "Rain, no time left",
    }
    res = _patch(_admin(), match, payload, status="COMPLETED")
    assert res.status_code == 200, res.json()
    saved = Match.objects.get(pk=match.pk)
    assert saved.winner_side == "A"
    assert "Rain, no time left" in saved.score_payload["result_text"]


@pytest.mark.django_db
def test_match_lists_leave_the_balls_out_and_a_short_copy_cannot_be_saved() -> None:
    """Spec 031 T040: lists and the live feed are small; detail and the sync pull stay full."""
    from django.utils import timezone

    from events.serializers import MatchPublicSerializer
    from events.services.live import match_item

    match, bat, bowl = _with_lineups()
    admin = _admin()
    script = SCRIPTS[0]
    full = {
        "balls": _real_ids(script["balls"], bat, bowl),
        "ball_setup": script["setup"],
        "reduced_overs": script["over_limit"],
    }
    assert _patch(admin, match, full, status="IN_PROGRESS").status_code == 200
    match.refresh_from_db()
    count = len(script["balls"])

    listed = MatchPublicSerializer([match], many=True).data[0]["score_payload"]
    assert "balls" not in listed and listed["balls_omitted"] == count
    assert listed["live"] and listed["innings"]
    assert len(MatchPublicSerializer(match).data["score_payload"]["balls"]) == count
    pulled = MatchPublicSerializer([match], many=True, context={"full_score": True}).data[0]
    assert len(pulled["score_payload"]["balls"]) == count
    assert "balls" not in match_item(match, timezone.now())["score_payload"]

    refused = _patch(admin, match, dict(listed), status="IN_PROGRESS")
    assert refused.status_code == 400 and refused.json()["detail"] == "balls_left_out"
    match.refresh_from_db()
    assert len(match.score_payload["balls"]) == count


@pytest.mark.django_db
def test_an_organizer_can_finish_a_ball_by_ball_match_on_paper() -> None:
    """Spec 031 T012: the card worked out from the balls becomes the hand card."""
    match, bat, bowl = _with_lineups()
    admin = _admin()
    script = SCRIPTS[0]
    full = {
        "balls": _real_ids(script["balls"], bat, bowl),
        "ball_setup": script["setup"],
        "reduced_overs": script["over_limit"],
    }
    assert _patch(admin, match, full, status="IN_PROGRESS").status_code == 200
    match.refresh_from_db()
    paper = {
        k: v for k, v in match.score_payload.items() if k not in ("balls", "ball_setup", "live")
    }
    res = _patch(admin, match, paper, status="COMPLETED")
    assert res.status_code == 200, res.json()
    saved = Match.objects.get(pk=match.pk)
    assert "balls" not in saved.score_payload and saved.winner_side == "B"
    assert [i["runs"] for i in saved.score_payload["innings"]] == [25, 26]
