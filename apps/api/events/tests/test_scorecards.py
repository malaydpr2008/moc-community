"""Spec 018 Part A: full scorecards, checks, result and one Scorer at a time (T001-T004)."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from accounts.models import RoleAssignment
from accounts.tests.test_member_register import _person
from events.models import Match, MatchLineup
from events.services.innings import (
    ScorecardError,
    balls,
    derive_result,
    lineups_of,
    normalize,
)
from events.tests.match_saving import save_match
from events.tests.test_lineups import _setup

RUNS = [30, 22, 15, 12, 9, 6, 4, 2, 1, 0, 0]  # 101 off the bat


def _admin() -> APIClient:
    client, profile = _person("score-admin@samaj.test", "Admin")
    RoleAssignment.objects.create(member=profile, role=RoleAssignment.Role.ADMIN)
    return client


def _with_lineups():  # noqa: ANN202
    fest, match, *_rest, ids_a, ids_b = _setup()
    MatchLineup.objects.create(match=match, side="A", players=ids_a[:11])
    MatchLineup.objects.create(match=match, side="B", players=ids_b[:11])
    return match, ids_a[:11], ids_b[:11]


def _innings(side: str, bat: list[str], bowl: list[str], total: int | None = None) -> dict:
    """10 overs; 11 batters (8 out to bowlers, 1 run out, 2 not out); 5 bowlers x 2 overs;
    extras 8 (2 byes, 1 leg-bye, 4 wides, 1 no-ball)."""
    batting = []
    for i, member in enumerate(bat):
        if i < 8:
            how, bowler, fielder = (
                ("caught", bowl[i % 5], bowl[0]) if i % 2 else ("bowled", bowl[i % 5], "")
            )
        elif i == 8:
            how, bowler, fielder = "run_out", "", bowl[1]
        else:
            how, bowler, fielder = "not_out", "", ""
        batting.append(
            {
                "member_id": member,
                "runs": RUNS[i],
                "balls": RUNS[i] + 3,
                "fours": RUNS[i] // 10,
                "sixes": 0,
                "how_out": how,
                "bowler_id": bowler,
                "fielder_id": fielder,
            }
        )
    bowling = [
        {"member_id": b, "overs": "2.0", "maidens": 0, "runs": 20, "wickets": 2 if i < 3 else 1}
        for i, b in enumerate(bowl[:5])
    ]
    bowling[4]["wickets"] = 0
    return {
        "side": side,
        "runs": 109 if total is None else total,
        "wickets": 9,
        "overs": "10.0",
        "batting": batting,
        "bowling": bowling,
        "extras": {"byes": 2, "leg_byes": 1, "wides": 4, "no_balls": 1, "penalties": 0},
        "fall_of_wickets": [{"score": 12, "over": "1.4", "batter_id": bat[0]}],
    }


def _problems(match: Match, payload: dict, status: str = "IN_PROGRESS") -> list[dict]:
    """What exactly does not add up. The page works this out by itself, with the same rules."""
    with pytest.raises(ScorecardError) as found:
        normalize(
            payload,
            config=match.category.module.template_config or {},
            side_a_name=match.side_a_name,
            side_b_name=match.side_b_name,
            status=status,
            lineups=lineups_of(match),
        )
    return found.value.problems


def _patch(client: APIClient, match: Match, payload: dict, status: str = "COMPLETED"):  # noqa: ANN202
    return save_match(client, match.id, {"status": status, "score_payload": payload})


@pytest.mark.django_db
def test_a_full_ten_over_innings_adds_up_and_a_three_run_mismatch_is_named():
    """US1 independent test."""
    match, bat, bowl = _with_lineups()
    admin = _admin()
    good = _innings("A", bat, bowl)
    res = _patch(admin, match, {"mode": "FULL", "innings": [good]}, status="IN_PROGRESS")
    assert res.status_code == 200, res.json()
    saved = Match.objects.get(pk=match.pk).score_payload
    assert saved["mode"] == "FULL" and len(saved["innings"][0]["batting"]) == 11

    bad = _innings("A", bat, bowl, total=112)
    res = _patch(admin, match, {"mode": "FULL", "innings": [bad]}, status="IN_PROGRESS")
    assert res.status_code == 400
    assert res.json()["detail"] == "scorecard_problems"
    assert {"code": "total_mismatch", "side": "A", "card": 109, "total": 112} in _problems(
        match, {"mode": "FULL", "innings": [bad]}
    )


@pytest.mark.django_db
def test_other_checks_wickets_bowlers_overs_and_lineup():
    match, bat, bowl = _with_lineups()
    admin = _admin()
    inn = _innings("A", bat, bowl)
    inn["wickets"] = 8  # 9 batters are out
    inn["bowling"][4]["wickets"] = 3  # 11 wickets to bowlers, only 8 count for them
    inn["bowling"][4]["overs"] = "1.0"  # bowlers bowled 9 overs, innings says 10
    inn["batting"][10]["member_id"] = bowl[6]  # a fielding-side player batting
    payload = {"mode": "FULL", "innings": [inn]}
    res = _patch(admin, match, payload, status="IN_PROGRESS")
    assert (res.status_code, res.json()["detail"]) == (400, "scorecard_problems")
    codes = {p["code"] for p in _problems(match, payload)}
    assert {"wickets_mismatch", "bowler_wickets", "bowling_overs", "not_in_lineup"} <= codes

    inn = _innings("A", bat, bowl)
    inn["overs"] = "12.0"
    payload = {"mode": "FULL", "innings": [inn]}
    res = _patch(admin, match, payload, status="IN_PROGRESS")
    assert (res.status_code, res.json()["detail"]) == (400, "scorecard_problems")
    assert "overs_limit" in {p["code"] for p in _problems(match, payload)}

    MatchLineup.objects.filter(match=match).delete()
    match.refresh_from_db()
    payload = {"mode": "FULL", "innings": [_innings("A", bat, bowl)]}
    res = _patch(admin, match, payload)
    assert (res.status_code, res.json()["detail"]) == (400, "scorecard_problems")
    assert "no_lineup" in {p["code"] for p in _problems(match, payload, "COMPLETED")}


@pytest.mark.django_db
def test_result_from_the_scorecard_and_quick_result_still_works():
    """Acceptance 2: quick totals stay; the result line follows the innings."""
    match, bat, bowl = _with_lineups()
    admin = _admin()
    first = _innings("A", bat, bowl)
    second = _innings("B", bowl, bat, total=95)
    second["batting"][0]["runs"] -= 14  # 87 off the bat + 8 extras = 95
    res = _patch(admin, match, {"mode": "FULL", "innings": [first, second]})
    assert res.status_code == 200, res.json()
    match.refresh_from_db()
    assert match.winner_side == "A"
    assert match.score_payload["result_text"].endswith("won by 14 runs")

    quick = {
        "innings": [
            {"side": "A", "runs": 80, "wickets": 6, "overs": "10.0"},
            {"side": "B", "runs": 81, "wickets": 3, "overs": "8.2"},
        ]
    }
    res = _patch(admin, match, quick)
    assert res.status_code == 200
    match.refresh_from_db()
    assert match.score_payload["mode"] == "QUICK" and match.winner_side == "B"
    assert match.score_payload["result_text"].endswith("won by 7 wickets")


@pytest.mark.django_db
def test_rain_reduced_overs_and_target():
    """Acceptance 3: reduced overs and a target set by the Scorer."""
    match, *_ = _with_lineups()
    admin = _admin()
    payload = {
        "reduced_overs": 8,
        "target": 70,
        "innings": [
            {"side": "A", "runs": 80, "wickets": 4, "overs": "10.0"},
            {"side": "B", "runs": 66, "wickets": 5, "overs": "8.0"},
        ],
    }
    res = _patch(admin, match, payload)
    assert res.status_code == 200, res.json()
    match.refresh_from_db()
    assert match.winner_side == "A"
    assert match.score_payload["result_text"].endswith("won by 3 runs")
    assert match.score_payload["reduced_overs"] == 8 and match.score_payload["target"] == 70

    names = {"A": "A", "B": "B"}
    out = {"A": 10, "B": 10}
    tied = [{"side": "A", "runs": 50, "wickets": 2}, {"side": "B", "runs": 50, "wickets": 9}]
    assert derive_result(
        tied, names=names, all_out=out, target=None, no_result=False, status="COMPLETED"
    ) == ("", True, "Match tied")
    assert derive_result(
        tied, names=names, all_out=out, target=None, no_result=True, status="COMPLETED"
    ) == ("", False, "No result")
    assert balls("3.4") == 22


@pytest.mark.django_db
def test_one_scorer_at_a_time_with_take_over():
    match, *_ = _with_lineups()
    first = _admin()
    second, profile = _person("second@samaj.test", "Second Scorer")
    RoleAssignment.objects.create(member=profile, role=RoleAssignment.Role.ADMIN)
    url = f"/api/v1/matches/{match.id}/scoring/"
    assert first.post(url, {}, format="json").json()["ok"] is True
    res = second.post(url, {}, format="json")
    assert (
        res.status_code == 200
        and res.json()["ok"] is False
        and res.json()["holder_name"] == "Admin"
    )
    assert (
        second.post(url, {"take_over": True}, format="json").json()["holder_name"]
        == "Second Scorer"
    )
    assert second.delete(url).status_code == 204
    assert first.post(url, {}, format="json").status_code == 200
    stranger, _ = _person("x@samaj.test", "Stranger")
    assert stranger.post(url, {}, format="json").status_code == 403


@pytest.mark.django_db
def test_public_scorecard_has_names_only_and_respects_hidden_events():
    """Part C (US3): anyone can read a published match's scorecard; names, no contact details."""
    fest, match, (ravi, _), _, ids_a, ids_b = _setup()
    match.score_payload = {"mode": "FULL", "innings": [{"side": "A", "runs": 10, "wickets": 0}]}
    match.save()
    res = APIClient().get(f"/api/v1/matches/{match.id}/scorecard/")
    assert res.status_code == 200
    data = res.json()
    assert data["players"][ids_a[0]].startswith("Bhatt XI") and ids_b[0] in data["players"]
    assert data["match"]["score_payload"]["innings"][0]["runs"] == 10
    assert "@" not in res.content.decode()
    fest.is_published = False
    fest.save()
    assert APIClient().get(f"/api/v1/matches/{match.id}/scorecard/").status_code == 404
