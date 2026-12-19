"""Spec 012 Part C: groups, then knockout (T014)."""

from __future__ import annotations

import pytest

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.roles import assign_role
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events.models import BracketTemplate, Draw, Match
from events.services import draws as svc
from events.services.winners import category_podium
from events.tests.test_draws import _group, _starter, _win

TWO_GROUPS = "2 groups, then semi-finals and final"


def _score(match: Match, sets_a: int, sets_b: int) -> None:
    match.refresh_from_db()
    match.status = Match.Status.COMPLETED
    match.winner_side = "A" if sets_a > sets_b else "B"
    match.winner_registration = (
        match.side_a_registration if sets_a > sets_b else match.side_b_registration
    )
    match.score_payload = {"sets_won_a": sets_a, "sets_won_b": sets_b}
    match.save()


def _locked_groups(n: int = 8):  # noqa: ANN202
    fest, group, regs = _group(n)
    actor = MemberProfile.objects.create(full_name="Org")
    draw = svc.start_draw(group, _starter(TWO_GROUPS), actor)
    svc.fill_draw(draw, "seeding", actor)
    svc.lock_draw(draw, actor)
    draw.refresh_from_db()
    return fest, group, regs, draw, actor


@pytest.mark.django_db
def test_eight_players_in_two_groups_make_twelve_group_matches_and_an_empty_knockout():
    _, group, regs, draw, _ = _locked_groups()
    members = svc.group_members(draw)
    assert [len(v) for v in members.values()] == [4, 4]
    # Snake order keeps the seeds apart: seed 1 in A, seed 2 in B, seed 3 in B, seed 4 in A.
    assert str(regs[0].pk) in members["A"] and str(regs[3].pk) in members["A"]
    assert str(regs[1].pk) in members["B"] and str(regs[2].pk) in members["B"]
    group.refresh_from_db()
    assert group.format == "GROUPS_KNOCKOUT"
    games = Match.objects.filter(draw=draw, stage="GROUP")
    assert games.count() == 12
    assert set(games.values_list("group_label", flat=True)) == {"A", "B"}
    assert games.first().round_label.startswith("Group ")
    semis = Match.objects.filter(draw=draw, stage="KNOCKOUT", round_number=1).order_by(
        "bracket_position"
    )
    assert [(m.side_a_label, m.side_b_label) for m in semis] == [("A1", "B2"), ("B1", "A2")]
    assert all(m.side_a_registration_id is None for m in semis)
    assert Match.objects.filter(draw=draw, stage="KNOCKOUT").count() == 3


@pytest.mark.django_db
def test_after_the_groups_the_semi_finals_get_the_right_players_and_a_tie_is_shown():
    _, group, _, draw, actor = _locked_groups()
    with pytest.raises(svc.DrawError) as early:
        svc.advance_groups(draw, actor)
    assert early.value.code == "groups_not_done"

    members = svc.group_members(draw)
    rank = {pid: i for ids in members.values() for i, pid in enumerate(ids)}
    # The player placed higher wins, except in group A the last beats the 2nd:
    # then the 2nd, 3rd and 4th of A all end on one win, level on points.
    for match in Match.objects.filter(draw=draw, stage="GROUP"):
        a, b = str(match.side_a_registration_id), str(match.side_b_registration_id)
        a_better = rank[a] < rank[b]
        if match.group_label == "A" and {rank[a], rank[b]} == {1, 3}:
            a_better = rank[a] == 3
        _score(match, 2 if a_better else 0, 0 if a_better else 2)

    tables = svc.group_tables(draw)
    a_rows = tables["A"]
    assert a_rows[0]["registration_id"] == members["A"][0]
    assert a_rows[0]["tie_break"] == ""
    # The tie on points is broken and shown on the table.
    level = [r for r in a_rows if r["tie_break"]]
    assert level and level[0]["tie_break"] in {"score_diff", "won", "name"}

    svc.advance_groups(draw, actor)
    semis = list(
        Match.objects.filter(draw=draw, stage="KNOCKOUT", round_number=1).order_by(
            "bracket_position"
        )
    )
    b_rows = tables["B"]
    assert str(semis[0].side_a_registration_id) == a_rows[0]["registration_id"]
    assert str(semis[0].side_b_registration_id) == b_rows[1]["registration_id"]
    assert str(semis[1].side_a_registration_id) == b_rows[0]["registration_id"]
    assert str(semis[1].side_b_registration_id) == a_rows[1]["registration_id"]
    assert HistoryEntry.objects.filter(action="draw.advance").exists()

    _win(semis[0])
    _win(semis[1])
    final = Match.objects.get(draw=draw, stage="KNOCKOUT", round_number=2)
    _win(final)
    podium = category_podium(group)
    assert podium and podium[0]["registration_id"] == a_rows[0]["registration_id"]

    with pytest.raises(svc.DrawError) as again:
        svc.advance_groups(draw, actor)
    assert again.value.code == "started"


@pytest.mark.django_db
def test_groups_fit_uneven_numbers_and_refuse_small_groups():
    template = _starter(TWO_GROUPS)
    fit = svc.template_fit(template, 7)
    assert fit["fits"] and fit["places"] == 8 and fit["matches"] == 6 + 3 + 3
    assert not svc.template_fit(template, 5)["fits"]
    _, group, regs = _group(7)
    actor = MemberProfile.objects.create(full_name="Org")
    draw = svc.start_draw(group, template, actor)
    svc.fill_draw(draw, "lots", actor)
    draw.refresh_from_db()
    assert draw.slots.count(None) == 1
    svc.lock_draw(draw, actor)  # an empty place in a group is fine
    assert Match.objects.filter(draw=draw, stage="GROUP").count() == 6 + 3
    with pytest.raises(svc.DrawError):
        svc.check_slots(draw, [svc.BYE] + [None] * 7, regs)


@pytest.mark.django_db
def test_advance_api_and_group_tables_on_the_public_page():
    fest, group, _, draw, _ = _locked_groups()
    org, org_profile = _person("org@samaj.test", "Org")
    assign_role(org_profile, RoleAssignment.Role.ORGANIZER, scope_festival_id=fest.id)
    base = f"/api/v1/categories/{group.id}/draw/"
    state = org.get(base).json()
    assert state["group_size"] == 4 and state["groups_done"] is False
    res = org.post(base + "advance/")
    assert res.status_code == 409 and res.json()["code"] == "groups_not_done"
    for match in Match.objects.filter(draw=draw, stage="GROUP"):
        _score(match, 2, 1)
    assert org.get(base).json()["groups_done"] is True
    done = org.post(base + "advance/").json()
    assert done["knockout_filled"] is True
    public = org.get(f"/api/v1/categories/{group.id}/").json()
    assert [g["label"] for g in public["group_standings"]] == ["A", "B"]
    assert len(public["group_standings"][0]["rows"]) == 4
    assert BracketTemplate.objects.filter(kind="GROUPS_KNOCKOUT").count() == 2
    assert Draw.objects.get(category=group).state == "LOCKED"
