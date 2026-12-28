"""Spec 012 Part C: groups, then knockout (T014)."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.roles import assign_role
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events.models import BracketTemplate, Draw, Match
from events.services import draws as svc
from events.services.current import today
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


def _a_circle_in_group_a(draw: Draw) -> list[str]:
    """In group A the first three win against the fourth and in a circle against each other, all
    2-0: level on everything. In group B the one placed higher wins."""
    members = svc.group_members(draw)
    place = {pid: i for ids in members.values() for i, pid in enumerate(ids)}
    for match in Match.objects.filter(draw=draw, stage="GROUP"):
        a, b = place[str(match.side_a_registration_id)], place[str(match.side_b_registration_id)]
        a_wins = b == (a + 1) % 3 if match.group_label == "A" and 3 not in (a, b) else a < b
        _score(match, 2 if a_wins else 0, 0 if a_wins else 2)
    return members["A"]


def _level(draw: Draw) -> list[tuple[str, list[str], set[str], bool]]:
    return [
        (
            part["letter"],
            [row["registration_id"] for row in part["chosen"]],
            {row["registration_id"] for row in part["open"]},
            part["asks"],
        )
        for part in svc.level_sides(draw)
    ]


def _first_round(draw: Draw) -> list[tuple[str, str]]:
    games = Match.objects.filter(draw=draw, stage="KNOCKOUT", round_number=1)
    return [
        (str(m.side_a_registration_id), str(m.side_b_registration_id))
        for m in games.order_by("bracket_position")
    ]


@pytest.mark.django_db
def test_the_organizers_say_who_is_ahead_when_a_group_is_level_on_everything():
    _, _, _, draw, actor = _locked_groups()
    assert svc.level_sides(draw) == []  # The groups still play.
    one, two, three, four = _a_circle_in_group_a(draw)
    assert _level(draw) == [("A", [], {one, two, three}, True)]
    with pytest.raises(svc.DrawError) as other:
        svc.put_ahead(draw, "A", four, [], actor)
    assert other.value.code == "not_level"
    with pytest.raises(svc.DrawError) as clear:
        svc.put_ahead(draw, "B", svc.group_members(draw)["B"][0], [], actor)
    assert clear.value.code == "not_level"

    first = svc.put_ahead(draw, "A", three, [], actor)
    assert _level(first) == [("A", [three], {one, two}, True)]
    # The answer was lost and the phone sends it again: nothing changes.
    assert svc.put_ahead(draw, "A", three, [], actor).version == first.version
    # Somebody else still sees the question who is first.
    with pytest.raises(svc.DrawError) as old:
        svc.put_ahead(draw, "A", two, [], actor)
    assert old.value.code == "stale"
    draw = svc.put_ahead(draw, "A", two, [three], actor)
    assert _level(draw) == [("A", [three, two], {one}, False)]
    rows = svc.group_tables(draw)["A"]
    assert [(r["registration_id"], r["tie_break"]) for r in rows] == [
        (three, "lot"),
        (two, "lot"),
        (one, ""),
        (four, ""),
    ]
    draw = svc.advance_groups(draw, actor)
    (a1, _), (_, a2) = _first_round(draw)
    assert (a1, a2) == (three, two)
    assert HistoryEntry.objects.filter(action="draw.ahead").count() == 2


@pytest.mark.django_db
def test_a_group_is_decided_again_until_the_knockout_begins():
    _, _, _, draw, actor = _locked_groups()
    one, two, three, _ = _a_circle_in_group_a(draw)
    svc.put_ahead(draw, "A", three, [], actor)
    draw = svc.put_ahead(draw, "A", two, [three], actor)
    draw = svc.advance_groups(draw, actor)
    before = _first_round(draw)
    draw = svc.put_ahead(draw, "A", None, [], actor)
    assert _level(draw) == [("A", [], {one, two, three}, True)]
    draw = svc.put_ahead(draw, "A", one, [], actor)
    # No name decides meanwhile: the knockout stays as it is until the group is decided.
    assert _first_round(draw) == before
    draw = svc.put_ahead(draw, "A", three, [one], actor)
    (a1, _), (_, a2) = _first_round(draw)
    assert (a1, a2) == (one, three)

    semi = Match.objects.filter(draw=draw, stage="KNOCKOUT", round_number=1).first()
    assert semi is not None
    _win(semi)
    assert svc.level_sides(draw) == []
    with pytest.raises(svc.DrawError) as late:
        svc.put_ahead(draw, "A", None, [], actor)
    assert late.value.code == "started"


@pytest.mark.django_db
def test_event_admins_say_who_is_ahead_and_nobody_else():
    fest, group, _, draw, _ = _locked_groups()
    fest.start_date = fest.end_date = today()
    fest.save(update_fields=["start_date", "end_date"])
    one, two, three, _ = _a_circle_in_group_a(draw)
    boss, boss_profile = _person("boss@samaj.test", "Boss")
    assign_role(boss_profile, RoleAssignment.Role.EVENT_ADMIN, scope_festival_id=fest.id)
    scorer, scorer_profile = _person("scorer@samaj.test", "Scorer")
    assign_role(scorer_profile, RoleAssignment.Role.MATCH_SCORER, scope_festival_id=fest.id)
    base = f"/api/v1/categories/{group.id}/draw/"
    said = {"letter": "A", "registration_id": three, "shown": []}
    assert scorer.post(base + "ahead/", said, format="json").status_code == 403
    assert APIClient().post(base + "ahead/", said, format="json").status_code in (401, 403)
    assert boss.post(base + "ahead/", {"letter": "A"}, format="json").status_code == 400
    res = boss.post(base + "ahead/", said, format="json")
    assert res.status_code == 200
    (part,) = res.json()["level"]
    assert [row["registration_id"] for row in part["chosen"]] == [three]
    assert {row["registration_id"] for row in part["open"]} == {one, two} and part["asks"]
    # Names only: nothing else of a person is in it.
    assert set(part["open"][0]) == {"registration_id", "display_name"}
    again = boss.post(base + "ahead/", {**said, "registration_id": two}, format="json")
    assert (again.status_code, again.json()["code"]) == (409, "stale")
    # Control asks for it too, where the event admins look on the day.
    board = boss.get(f"/api/v1/festivals/{fest.slug}/control/").json()
    (need,) = [n for n in board["needs"] if n["kind"] == "GROUPS"]
    assert need["level"] == res.json()["level"]
    # Everybody sees in the table that the organizers decided.
    public = APIClient().get(f"/api/v1/categories/{group.id}/").json()["group_standings"]
    assert public[0]["rows"][0]["tie_break"] == "lot"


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
    assign_role(org_profile, RoleAssignment.Role.ADMIN)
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
