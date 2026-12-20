"""Spec 018 Part D: player figures, leaders and awards (T009-T011)."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from events.models import EventAward, Match, MatchLineup
from events.services import innings_stats
from events.tests.test_lineups import _setup


def _bat(pid, runs, balls, how="not_out", bowler="", fielder="", fours=0, sixes=0):  # noqa: ANN001, ANN202
    return {
        "member_id": pid,
        "runs": runs,
        "balls": balls,
        "fours": fours,
        "sixes": sixes,
        "how_out": how,
        "bowler_id": bowler,
        "fielder_id": fielder,
    }


def _bowl(pid, overs, runs, wickets):  # noqa: ANN001, ANN202
    return {"member_id": pid, "overs": overs, "runs": runs, "wickets": wickets, "maidens": 0}


def _three_matches():  # noqa: ANN202
    fest, match, ravi, sita, a, b = _setup()
    matches = [match] + [
        Match.objects.create(
            category=match.category,
            side_a_registration=match.side_a_registration,
            side_b_registration=match.side_b_registration,
            round_label=f"Match {n}",
        )
        for n in (2, 3)
    ]
    cards = [
        (
            [
                _bat(a[0], 50, 40, "caught", b[0], b[2], fours=5, sixes=1),
                _bat(a[1], 20, 15),
            ],
            [_bowl(b[0], "4.0", 30, 1)],
            [_bat(b[0], 10, 12, "bowled", a[5]), _bat(b[1], 30, 20)],
            [_bowl(a[5], "2.0", 12, 1)],
        ),
        (
            [
                _bat(a[0], 70, 45, fours=8, sixes=2),
                _bat(a[1], 5, 6, "run_out", fielder=b[2]),
            ],
            [_bowl(b[1], "3.0", 25, 0)],
            [_bat(b[0], 0, 2, "stumped", a[5], a[1])],
            [_bowl(a[5], "3.0", 20, 1)],
        ),
        (
            [_bat(a[0], 3, 5, "lbw", b[0]), _bat(a[2], 9, 7, "bowled", b[0])],
            [_bowl(b[0], "3.0", 18, 2)],
            [_bat(b[1], 40, 30)],
            [],
        ),
    ]
    for m, (bat_a, bowl_b, bat_b, bowl_a) in zip(matches, cards, strict=True):
        m.status = Match.Status.COMPLETED
        m.score_payload = {
            "mode": "FULL",
            "innings": [
                {
                    "side": "A",
                    "runs": 0,
                    "wickets": 0,
                    "overs": "0.0",
                    "batting": bat_a,
                    "bowling": bowl_b,
                },
                {
                    "side": "B",
                    "runs": 0,
                    "wickets": 0,
                    "overs": "0.0",
                    "batting": bat_b,
                    "bowling": bowl_a,
                },
            ],
        }
        m.save()
        MatchLineup.objects.create(match=m, side="A", players=a[:11])
        MatchLineup.objects.create(match=m, side="B", players=b[:11])
    return fest, ravi, a, b


@pytest.mark.django_db
def test_three_matches_figures_match_a_hand_count():
    """US4 independent test."""
    fest, _, a, b = _three_matches()
    rows = {r["member_id"]: r for r in innings_stats.all_figures(fest)}
    top = rows[a[0]]
    assert (top["matches"], top["innings"], top["not_outs"]) == (3, 3, 1)
    assert (top["runs"], top["balls"], top["highest"]) == (123, 90, "70*")
    assert (top["average"], top["strike_rate"], top["fifties"]) == (61.5, 136.7, 2)
    assert (top["fours"], top["sixes"]) == (13, 3)
    bowler = rows[b[0]]
    assert (bowler["overs"], bowler["runs_conceded"], bowler["wickets"]) == ("7.0", 48, 3)
    assert (bowler["best_bowling"], bowler["economy"], bowler["bowling_average"]) == (
        "2/18",
        6.86,
        16.0,
    )
    assert (rows[b[2]]["catches"], rows[b[2]]["run_outs"]) == (1, 1)
    assert rows[a[1]]["stumpings"] == 1
    # A player who only sat in the lineup still played the matches.
    assert rows[a[9]]["matches"] == 3 and rows[a[9]]["innings"] == 0

    page = APIClient().get(f"/api/v1/innings-stats/?event={fest.slug}").json()
    leaders = page["leaders"]
    assert leaders["most_runs"][0]["member_id"] == a[0]
    assert leaders["most_runs"][0]["value"] == "123"
    assert leaders["most_wickets"][0] == {
        "member_id": b[0],
        "name": leaders["most_wickets"][0]["name"],
        "value": "3",
    }
    assert leaders["highest_score"][0]["value"] == "70*"
    assert leaders["best_bowling"][0]["value"] == "2/18"
    # b[1]: 70 off 50 balls (140.0) beats a[0]'s 123 off 90 (136.7).
    assert [(x["member_id"], x["value"]) for x in leaders["best_strike_rate"][:2]] == [
        (b[1], "140.0"),
        (a[0], "136.7"),
    ]
    assert page["events"][0]["slug"] == fest.slug


@pytest.mark.django_db
def test_member_figures_follow_the_directory_rules():
    _, (ravi, _), a, _ = _three_matches()
    url = f"/api/v1/members/{a[0]}/innings-figures/"
    assert ravi.get(url).status_code == 404  # not in the directory
    MemberProfile.objects.filter(pk=a[0]).update(directory_opt_in=True)
    res = ravi.get(url)
    assert res.status_code == 200 and res.json()["runs"] == 123
    MemberProfile.objects.filter(pk=a[9]).update(directory_opt_in=True)
    nobody, _ = _person("nobody@samaj.test", "Nobody")
    nobody_p = MemberProfile.objects.get(full_name="Nobody")
    nobody_p.directory_opt_in = True
    nobody_p.save()
    assert ravi.get(f"/api/v1/members/{nobody_p.pk}/innings-figures/").status_code == 204


@pytest.mark.django_db
def test_awards_suggested_chosen_and_published():
    """US5 / FR-007."""
    fest, (ravi, _), a, b = _three_matches()
    url = f"/api/v1/festivals/{fest.slug}/awards/"
    org, org_p = _person("org@samaj.test", "Organizer")
    RoleAssignment.objects.create(member=org_p, role="ORGANIZER", scope_festival_id=fest.id)

    page = org.get(url).json()
    assert page["can_edit"] is True
    picks = {s["code"]: s["member_id"] for s in page["suggestions"]}
    assert picks["best_batter"] == a[0] and picks["best_bowler"] == b[0]
    assert picks["best_fielder"] == b[2]

    res = org.post(url, {"title": "Best batter", "member_id": a[0]}, format="json")
    assert res.status_code == 201, res.json()
    award = res.json()
    assert award["winner_name"].startswith("Bhatt XI") and award["published"] is False
    assert org.post(url, {"title": "Best fielder"}, format="json").status_code == 400
    assert ravi.post(url, {"title": "x", "name": "y"}, format="json").status_code == 403

    # Not shown to everyone until published.
    assert APIClient().get(url).json() == {
        "awards": [],
        "can_edit": False,
        "suggestions": [],
        "players": [],
    }
    assert len(page["players"]) == 22
    res = org.patch(f"/api/v1/awards/{award['id']}/", {"published": True}, format="json")
    assert res.status_code == 200
    public = APIClient().get(url).json()["awards"]
    assert [x["title"] for x in public] == ["Best batter"]
    assert ravi.delete(f"/api/v1/awards/{award['id']}/").status_code == 403
    assert org.delete(f"/api/v1/awards/{award['id']}/").status_code == 204
    assert not EventAward.objects.exists()
