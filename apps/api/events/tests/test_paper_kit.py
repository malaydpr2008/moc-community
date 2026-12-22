"""Spec 032 Release B: team sheets, set sheets, day schedule, winners sheet and cash sheet.
Made-up people only."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, time
from typing import Any

import pytest
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from events.models import (
    ActivityModule,
    CategoryPodium,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    ScheduleBlock,
    ScheduleTrack,
    Team,
    TeamMember,
)
from events.services.casual import get_or_create_casual_festival
from events.services.paperwork import VALID_DOC_TYPES
from events.tests.test_cricket_paperwork import _keys
from events.tests.test_offline_paperwork_podium_stage import FORBIDDEN_PII_KEYS
from events.tests.test_registration_release_a import PAIR, SOLO, TEAM, _client, _game, fest

pytestmark = pytest.mark.django_db
__all__ = ["fest"]

SETS = ActivityModule.TemplateType.SETS_POINTS


def _enter(cat: EventCategory, name: str) -> MemberProfile:
    member = MemberProfile.objects.create(
        full_name=name, village_unit="North", phone="9876512345", father_or_spouse_name="Hidden"
    )
    EventRegistration.objects.create(category=cat, member=member)
    return member


def _team(cat: EventCategory, *people: MemberProfile | str) -> EventRegistration:
    team = Team.objects.create(category=cat, name="Side")
    for p in people:
        if isinstance(p, str):
            TeamMember.objects.create(team=team, guest_name=p)
        else:
            TeamMember.objects.create(team=team, member=p)
            if team.captain_member is None:
                team.captain_member = p
                team.save()
    return EventRegistration.objects.create(category=cat, team=team)


def _url(fest: Festival, tail: str) -> str:
    return f"/api/v1/festivals/{fest.slug}/{tail}"


def _pack(client: APIClient, fest: Festival, doc_type: str, **params: Any) -> dict[str, Any]:
    res = client.get(_url(fest, "paperwork-pack/"), {"doc_type": doc_type, **params})
    assert res.status_code == 200, res.content
    return res.json()


def _groups(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["name"]: c for m in data["modules"] for c in m["categories"]}


def _values(node: Any) -> list[Any]:
    if isinstance(node, dict | list):
        inner = node.values() if isinstance(node, dict) else node
        return [v for child in inner for v in _values(child)]
    return [node]


def _side(cat: EventCategory, name: str) -> EventRegistration:
    captain = MemberProfile.objects.create(
        full_name=f"{name} Captain",
        village_unit="North",
        phone="9876512345",
        father_or_spouse_name="Hidden Parent",
        date_of_birth=date(1991, 2, 3),
    )
    team = Team.objects.create(category=cat, name=name, captain_member=captain)
    TeamMember.objects.create(team=team, member=captain)
    TeamMember.objects.create(team=team, guest_name=f"{name} Guest")
    return EventRegistration.objects.create(category=cat, team=team, notes="staff words")


def test_team_and_set_sheets_carry_only_their_games(fest: Festival) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.ORGANIZER)
    net = _game(fest, "Net", types=(TEAM, SOLO), template=SETS)
    _game(fest, "Board", types=(SOLO,))
    _side(net[TEAM], "Red")
    teams = _groups(_pack(staff, fest, "team_sheets"))
    assert set(teams) == {"Net TEAM"}
    players = teams["Net TEAM"]["participants"][0]["team_players"]
    assert {p["name"]: p["is_captain"] for p in players} == {
        "Red Captain": True,
        "Red Guest": False,
    }
    assert set(_groups(_pack(staff, fest, "set_points"))) == {"Net TEAM", "Net SOLO"}


def test_the_schedule_has_every_match_once_with_its_place_and_time(fest: Festival) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.ORGANIZER)
    net = _game(fest, "Net", types=(TEAM,), template=SETS)[TEAM]
    red, blue = _side(net, "Red"), _side(net, "Blue")
    at = datetime(2027, 1, 2, 4, 30, tzinfo=UTC)
    fixed = Match.objects.create(
        category=net,
        side_a_registration=red,
        side_b_registration=blue,
        scheduled_at=at,
        court_or_table="Ground 2",
        round_number=1,
    )
    planned = Match.objects.create(category=net, side_a_registration=red, round_number=2)
    Match.objects.create(
        category=net, side_a_registration=red, round_number=1, score_payload={"bye": True}
    )
    track = ScheduleTrack.objects.create(
        festival=fest, activity_module=net.module, title="Main court", planned_start_time=time(9)
    )
    ScheduleBlock.objects.create(track=track, match=fixed, order_index=0, duration_minutes=30)
    ScheduleBlock.objects.create(track=track, match=planned, order_index=1, duration_minutes=30)
    ScheduleTrack.objects.create(festival=fest, title="Opening", planned_start_time=time(8))

    rows = _pack(staff, fest, "schedule")["schedule"]
    matches = [r for r in rows if r["kind"] == "MATCH"]
    assert [(r["place"], r["side_a"], r["side_b"]) for r in matches] == [
        ("Ground 2", "Red", "Blue"),
        ("Main court", "Red", "TBD"),
    ]
    assert datetime.fromisoformat(matches[0]["starts_at"]) == at
    assert matches[1]["starts_at"] is not None
    sheet = _groups(_pack(staff, fest, "brackets"))["Net TEAM"]["matches"]
    byes = {m["match_number"] for m in sheet if m["is_bye"]}
    assert {r["match_number"] for r in matches} == {1, 2, 3} - byes
    assert [r["title"] for r in rows if r["kind"] == "SESSION"] == ["Opening"]

    # A scorer of one game gets that game only, not the event's own lines.
    scorer, member = _client("Score Person")
    RoleAssignment.objects.create(
        member=member, role="SCORER", scope_festival_id=fest.id, scope_module_id=net.module_id
    )
    rows = _pack(scorer, fest, "schedule")["schedule"]
    assert {r["kind"] for r in rows} == {"MATCH"}


def test_the_winners_sheet_fills_in_only_published_places(fest: Festival) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.ORGANIZER)
    cat = _game(fest, "Run")[SOLO]
    _enter(cat, "Asha")
    reg = EventRegistration.objects.get(category=cat)
    CategoryPodium.objects.create(category=cat, registration=reg, rank=1, result_note="12 s")
    assert _groups(_pack(staff, fest, "winners"))["Run SOLO"]["winners"] == []
    cat.winners_published = True
    cat.save()
    places = _groups(_pack(staff, fest, "winners"))["Run SOLO"]["winners"]
    assert [(p["rank"], p["display_name"], p["village_unit"]) for p in places] == [
        (1, "Asha", "North")
    ]


def test_hidden_groups_nobody_joined_are_not_printed(fest: Festival) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.ORGANIZER)
    game = _game(fest, "Net", types=(SOLO, PAIR))
    EventCategory.objects.filter(pk=game[PAIR].pk).update(registration_open=False)
    assert set(_groups(_pack(staff, fest, "winners"))) == {"Net SOLO"}


@pytest.mark.parametrize("doc_type", VALID_DOC_TYPES)
def test_no_ground_paper_shows_private_or_payment_details(fest: Festival, doc_type: str) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.ORGANIZER)
    net = _game(fest, "Net", fee=731, types=(TEAM,), template=SETS)[TEAM]
    red, blue = _side(net, "Red"), _side(net, "Blue")
    Match.objects.create(
        category=net, side_a_registration=red, side_b_registration=blue, notes="staff words"
    )
    CategoryPodium.objects.create(category=net, registration=red, rank=1)
    EventCategory.objects.filter(pk=net.pk).update(winners_published=True)
    data = _pack(staff, fest, doc_type)
    assert not _keys(data) & (FORBIDDEN_PII_KEYS | {"amount", "fee", "entry_fee_amount"})
    text = json.dumps(data, ensure_ascii=False)
    for secret in ("9876512345", "Hidden Parent", "1991-02-03", "staff words"):
        assert secret not in text
    assert not {731, "731"} & set(_values(data))


def test_the_cash_sheet_has_a_line_for_everyone_with_a_fee(fest: Festival) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.ORGANIZER)
    alpha = _game(fest, "Alpha", types=(SOLO, TEAM))
    beta = _game(fest, "Beta", types=(SOLO,))
    asha = _enter(alpha[SOLO], "Asha")
    EventRegistration.objects.create(category=beta[SOLO], member=asha)
    _team(alpha[TEAM], asha, "Only Name")
    _enter(_game(fest, "Free", fee=0)[SOLO], "No Fee")

    res = staff.get(_url(fest, "cash-sheet/"))
    assert res["Cache-Control"] == "private, no-store"
    sheet = res.json()
    lines = {r["name"]: (r["amount"], [g["name"] for g in r["games"]]) for r in sheet["rows"]}
    assert lines == {"Asha": (200, ["Alpha", "Beta"]), "Only Name": (100, ["Alpha"])}
    assert all(r["number"] for r in sheet["rows"])
    assert sheet["total"] == 300
    assert "9876512345" not in res.content.decode()
    assert "Hidden" not in res.content.decode()

    one = staff.get(_url(fest, f"cash-sheet/?module_id={beta[SOLO].module_id}")).json()
    assert [(r["name"], r["amount"]) for r in one["rows"]] == [("Asha", 100)]
    assert staff.get(_url(fest, "cash-sheet/?module_id=x")).status_code == 400


def test_the_cash_sheet_is_for_money_staff_only(
    fest: Festival, django_assert_max_num_queries: Any
) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.ORGANIZER)
    scorer, _ = _client("Score Person", RoleAssignment.Role.SCORER)
    cat = _game(fest, "Alpha")[SOLO]
    for i in range(30):
        _enter(cat, f"P{i}")
    assert scorer.get(_url(fest, "cash-sheet/")).status_code == 403
    assert APIClient().get(_url(fest, "cash-sheet/")).status_code in (401, 403)
    staff.get(_url(fest, "invoices/"))  # Old entries get their invoice numbers once.
    with django_assert_max_num_queries(20):
        assert staff.get(_url(fest, "cash-sheet/")).json()["total"] == 3000


def test_the_first_visit_makes_one_casual_bucket() -> None:
    first = get_or_create_casual_festival()
    assert get_or_create_casual_festival().pk == first.pk
    assert Festival.objects.filter(is_casual_bucket=True).count() == 1
