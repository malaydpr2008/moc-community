"""Spec 018 Part B: the points table of innings games, with net run rate (T005/T006)."""

from __future__ import annotations

import pytest

from accounts.models import MemberProfile
from events.models import ActivityModule, EventCategory, EventRegistration, Festival, Match
from events.services.draws import _tie_reason
from events.services.standings import compute_category_standings


def _league(names: list[str]):  # noqa: ANN202
    fest = Festival.objects.create(title="Summer League", is_published=True)
    game = ActivityModule.objects.create(
        festival=fest, name="Innings game", template_type="CRICKET_INNINGS"
    )
    group = EventCategory.objects.create(module=game, name="Open", format="ROUND_ROBIN")
    regs = {}
    for name in names:
        person = MemberProfile.objects.create(full_name=name, age_group="OPEN")
        regs[name] = EventRegistration.objects.create(category=group, member=person)
    return group, regs


def _play(group, regs, a, b, inn_a, inn_b, winner="", **extra):  # noqa: ANN001, ANN202
    payload = {
        "innings": [
            {"side": "A", "runs": inn_a[0], "wickets": inn_a[1], "overs": inn_a[2]},
            {"side": "B", "runs": inn_b[0], "wickets": inn_b[1], "overs": inn_b[2]},
        ],
        **extra,
    }
    Match.objects.create(
        category=group,
        side_a_registration=regs[a],
        side_b_registration=regs[b],
        status=Match.Status.COMPLETED,
        winner_side=winner,
        score_payload=payload,
    )


@pytest.mark.django_db
def test_four_teams_six_matches_match_the_hand_calculation():
    """US2 independent test. 10 overs a side, 11 players (all out at 10 wickets).

    By hand (balls in brackets; a side bowled out counts the full 60):
      S: for 81(36)+140(60)+101(48) = 322 in 24 overs; against 80(60)+150(60)+100(60) = 330 in 30
         NRR = 13.4167 - 11.0 = 2.417
      Q: for 100+150+130 = 380 in 30; against 120+140+111 = 371 in 30 -> 0.300
      P: for 120+90+100 = 310 in 30; against 100+91(54)+101(48) = 292 in 27 -> -0.481
      R: for 80(60)+91(54)+111(60) = 282 in 29; against 81(36)+90+130 = 301 in 26 -> -1.853
    S and Q are level on 4 points, P and R on 2: net run rate orders them.
    """
    group, regs = _league(["P", "Q", "R", "S"])
    _play(group, regs, "P", "Q", (120, 5, "10.0"), (100, 8, "10.0"), "A")
    _play(group, regs, "R", "S", (80, 10, "8.0"), (81, 2, "6.0"), "B")
    _play(group, regs, "P", "R", (90, 9, "10.0"), (91, 4, "9.0"), "B")
    _play(group, regs, "Q", "S", (150, 3, "10.0"), (140, 7, "10.0"), "A")
    _play(group, regs, "P", "S", (100, 7, "10.0"), (101, 3, "8.0"), "B")
    _play(group, regs, "Q", "R", (130, 6, "10.0"), (111, 10, "9.3"), "A")

    rows = compute_category_standings(group)
    table = [(r["display_name"], r["points"], r["won"], r["lost"], r["nrr"]) for r in rows]
    assert table == [
        ("S", 4.0, 2, 1, 2.417),
        ("Q", 4.0, 2, 1, 0.3),
        ("P", 2.0, 1, 2, -0.481),
        ("R", 2.0, 1, 2, -1.853),
    ]
    r = rows[3]
    assert (r["overs_faced"], r["overs_bowled"]) == ("29.0", "26.0")
    # Group tables say why S is above Q.
    assert _tie_reason(rows[0], rows[1], ("nrr", "won")) == "nrr"


@pytest.mark.django_db
def test_no_result_gives_each_side_a_point_and_no_run_rate():
    group, regs = _league(["P", "Q"])
    _play(group, regs, "P", "Q", (40, 1, "4.0"), (0, 0, "0.0"), no_result=True)
    rows = compute_category_standings(group)
    for row in rows:
        assert (row["played"], row["no_result"], row["points"], row["nrr"]) == (1, 1, 1.0, None)
    # A tie is a draw; other result styles are unchanged (no run rate).
    group.module.template_type = "GENERIC_SCORE"
    group.module.save()
    assert compute_category_standings(group)[0]["nrr"] is None
