"""Spec 032 Release B: team sheets, set sheets, day schedule, and winners sheet.
Made-up people only."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, time
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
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


def _url(fest: Festival, tail: str) -> str:
    return f"/api/v1/festivals/{fest.slug}/{tail}"


def _pack(client: APIClient, fest: Festival, doc_type: str, **params: Any) -> dict[str, Any]:
    res = client.get(_url(fest, "paperwork-pack/"), {"doc_type": doc_type, **params})
    assert res.status_code == 200, res.content
    return res.json()


def _groups(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["name"]: c for m in data["modules"] for c in m["categories"]}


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
    staff, _ = _client("Desk Person", RoleAssignment.Role.ADMIN)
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
    staff, _ = _client("Desk Person", RoleAssignment.Role.ADMIN)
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
        ("Main court", "Red", ""),
    ]
    assert datetime.fromisoformat(matches[0]["starts_at"]) == at
    assert matches[1]["starts_at"] is not None
    sheet = _groups(_pack(staff, fest, "brackets"))["Net TEAM"]["matches"]
    byes = {m["match_number"] for m in sheet if m["is_bye"]}
    assert {r["match_number"] for r in matches} == {1, 2, 3} - byes
    assert [r["title"] for r in rows if r["kind"] == "SESSION"] == ["Opening"]


def test_an_open_side_names_the_match_that_decides_it(fest: Festival) -> None:
    """A draw on paper has to say who goes where, also while nobody has played yet."""
    staff, _ = _client("Desk Person", RoleAssignment.Role.ADMIN)
    cat = _game(fest, "Net")[SOLO]
    final = Match.objects.create(category=cat, round_label="Final", round_number=2)
    third = Match.objects.create(
        category=cat, round_label="Third place", round_number=2, stage="THIRD", bracket_position=9
    )
    for place, slot in ((1, "A"), (2, "B")):
        _enter(cat, f"Player {place}")
        Match.objects.create(
            category=cat,
            round_label="Semi-final",
            round_number=1,
            bracket_position=place,
            side_a_registration=_side(cat, f"Player {place}"),
            next_match=final,
            next_match_slot=slot,
        )

    sheet = _groups(_pack(staff, fest, "brackets"))["Net SOLO"]["matches"]
    from_of = {
        m["round_label"]: (m["side_a_name"], m["side_a_from"], m["side_b_name"], m["side_b_from"])
        for m in sheet
        if m["round_number"] == 2
    }
    # Winners go to the final, and the losers play for the third place.
    assert from_of == {"Final": ("", 1, "", 2), "Third place": ("", 1, "", 2)}
    assert {m["stage"] for m in sheet} == {"", "THIRD"}
    rows = _pack(staff, fest, "schedule")["schedule"]
    assert [(r["side_a_from"], r["side_b_from"], r["stage"]) for r in rows if r["side_a_from"]] == [
        (1, 2, third.stage if r["round_label"] == "Third place" else "")
        for r in rows
        if r["side_a_from"]
    ]
    assert len([r for r in rows if r["side_a_from"]]) == 2


def test_a_draw_printed_during_the_event_shows_what_was_played(fest: Festival) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.ADMIN)
    cat = _game(fest, "Net")[SOLO]
    state = Match.Status
    for number, (status, payload, side) in enumerate(
        (
            (state.COMPLETED, {"summary": "2–0 (21-9, 21-15)"}, "A"),
            (state.WALKOVER, {}, "B"),
            # Still running: what stands there is not the end.
            (state.IN_PROGRESS, {"summary": "1–0 (21-9, 3-2)"}, ""),
            (state.SCHEDULED, {}, ""),
        ),
        start=1,
    ):
        Match.objects.create(
            category=cat,
            round_number=1,
            bracket_position=number,
            status=status,
            score_payload=payload,
            winner_side=side,
        )
    sheet = _groups(_pack(staff, fest, "brackets"))["Net SOLO"]["matches"]
    assert [(m["winner_side"], m["score"]) for m in sheet] == [
        ("A", "2–0 (21-9, 21-15)"),
        ("B", ""),
        ("", ""),
        ("", ""),
    ]


def test_the_winners_sheet_fills_in_only_published_places(fest: Festival) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.ADMIN)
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


def _played(fest: Festival, name: str) -> None:
    cat = _game(fest, name, template=SETS)[SOLO]
    EventCategory.objects.filter(pk=cat.pk).update(format=EventCategory.Format.KNOCKOUT)
    for who in ("one", "two"):
        _enter(cat, f"{name} {who}")
    one, two = EventRegistration.objects.filter(category=cat).order_by("created_at")
    Match.objects.create(
        category=cat,
        side_a_registration=one,
        side_b_registration=two,
        status=Match.Status.COMPLETED,
        winner_side="A",
        winner_registration=one,
    )


@pytest.mark.parametrize("doc_type", VALID_DOC_TYPES)
def test_more_groups_do_not_ask_the_database_more_often(fest: Festival, doc_type: str) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.ADMIN)
    _played(fest, "Net")
    _pack(staff, fest, doc_type)

    def questions() -> int:
        with CaptureQueriesContext(connection) as seen:
            _pack(staff, fest, doc_type)
        return len(seen)

    with_one = questions()
    for n in range(4):
        _played(fest, f"Game {n}")
    assert questions() == with_one


def test_the_winners_of_every_group_are_on_the_sheet(fest: Festival) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.ADMIN)
    _played(fest, "Net")
    _played(fest, "Table")
    sheet = _groups(_pack(staff, fest, "winners"))
    assert {name: [p["display_name"] for p in g["winners"]] for name, g in sheet.items()} == {
        "Net SOLO": ["Net one", "Net two"],
        "Table SOLO": ["Table one", "Table two"],
    }


def test_hidden_groups_nobody_joined_are_not_printed(fest: Festival) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.ADMIN)
    game = _game(fest, "Net", types=(SOLO, PAIR))
    EventCategory.objects.filter(pk=game[PAIR].pk).update(registration_open=False)
    assert set(_groups(_pack(staff, fest, "winners"))) == {"Net SOLO"}


@pytest.mark.parametrize("doc_type", VALID_DOC_TYPES)
def test_no_ground_paper_shows_private_details(fest: Festival, doc_type: str) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.ADMIN)
    net = _game(fest, "Net", types=(TEAM,), template=SETS)[TEAM]
    red, blue = _side(net, "Red"), _side(net, "Blue")
    Match.objects.create(
        category=net, side_a_registration=red, side_b_registration=blue, notes="staff words"
    )
    CategoryPodium.objects.create(category=net, registration=red, rank=1)
    EventCategory.objects.filter(pk=net.pk).update(winners_published=True)
    data = _pack(staff, fest, doc_type)
    assert not _keys(data) & FORBIDDEN_PII_KEYS
    text = json.dumps(data, ensure_ascii=False)
    for secret in ("9876512345", "Hidden Parent", "1991-02-03", "staff words"):
        assert secret not in text


def test_the_first_visit_makes_one_casual_bucket() -> None:
    first = get_or_create_casual_festival()
    assert get_or_create_casual_festival().pk == first.pk
    assert Festival.objects.filter(is_casual_bucket=True).count() == 1
