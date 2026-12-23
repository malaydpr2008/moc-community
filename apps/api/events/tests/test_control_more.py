"""Spec 046, the rest: own limits, two places at once, the end of the day, the number everywhere."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events import models as m
from events.services.control_board import ITEMS
from events.tests.control_client import (
    act,
    make_admin,
    make_entries,
    make_event,
    make_game,
    make_knockout,
)

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role
BASE = "/api/v1/festivals/fair/"


@pytest.fixture(autouse=True)
def _clean_cache():  # noqa: ANN202
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def boss():  # noqa: ANN201
    return _person("org@example.test", "Org", Role.ORGANIZER)[0]


@pytest.fixture
def event() -> m.Festival:
    return make_event(0)


@pytest.fixture
def games(event) -> dict[str, m.Match]:  # noqa: ANN001
    return make_knockout(make_game(event))


def _board(client: Any) -> dict[str, Any]:
    cache.clear()
    return client.get(f"{BASE}control/").json()


def _item(board: dict[str, Any], match: m.Match) -> dict[str, Any]:
    return next(i for p in board["places"] for i in p["items"] if i["id"] == str(match.pk))


def _kinds(client: Any) -> set[str]:
    return {n["kind"] for n in _board(client)["needs"]}


def test_the_organizer_sets_when_something_is_late_or_too_long(event, games, boss) -> None:  # noqa: ANN001
    now = timezone.now()
    m.Match.objects.filter(pk=games["one"].pk).update(scheduled_at=now - timedelta(minutes=8))
    m.Match.objects.filter(pk=games["two"].pk).update(
        status="IN_PROGRESS", started_at=now - timedelta(minutes=42)
    )
    assert _kinds(boss) == set()  # Shown quietly on the match; it asks nobody (spec 057).
    first = _item(_board(boss), games["one"])
    assert (first["late_after"], first["long_after"]) == (5, 40)
    url = f"{BASE}control/limits/"
    res = boss.put(url, {"late_minutes": 10, "long_percent": 50}, format="json")
    assert res.status_code == 200, res.content
    board = _board(boss)
    assert (board["limits"], board["needs"]) == ({"late_minutes": 10, "long_percent": 50}, [])
    assert _item(board, games["one"])["long_after"] == 45
    entry = HistoryEntry.objects.get(action="control.limits")
    assert entry.changes == {"late_minutes": [5, 10], "long_percent": [33, 50]}
    for wrong in ({"late_minutes": 0, "long_percent": 50}, {"late_minutes": 5}):
        assert boss.put(url, wrong, format="json").status_code == 400
    helper, _ = make_admin(event)
    for client in (helper, APIClient()):
        answer = client.put(url, {"late_minutes": 5, "long_percent": 33}, format="json")
        assert answer.status_code in (401, 403)


def test_a_player_who_is_live_elsewhere_is_named(event, games, boss) -> None:  # noqa: ANN001
    """Once alone and once as part of a team in another game."""
    busy = games["one"].side_a_registration.member
    other = make_game(event, "Rope", name_hi="रस्सी")
    group = m.EventCategory.objects.create(module=other, name="Teams", entry_type="TEAM")
    regs = []
    for name in ("Reds", "Blues"):
        team = m.Team.objects.create(category=group, name=name)
        regs.append(m.EventRegistration.objects.create(category=group, team=team))
    m.TeamMember.objects.create(team=regs[0].team, member=busy)
    m.TeamMember.objects.create(team=regs[1].team, guest_name="Somebody")
    rope = m.Match.objects.create(
        category=group, side_a_registration=regs[0], side_b_registration=regs[1]
    )
    assert _item(_board(boss), rope)["also_playing"] == []
    act(boss, "START", games["one"])
    board = _board(boss)
    [who] = _item(board, rope)["also_playing"]
    assert (who["name"], who["place"]) == (busy.full_name, "Net game · Court 1")
    assert _item(board, games["one"])["also_playing"] == []
    assert _item(board, games["two"])["also_playing"] == []
    # It is only a warning.
    assert act(boss, "START", rope)["status"] == "APPLIED"
    board = _board(boss)
    assert _item(board, games["one"])["also_playing"][0]["place_hi"] == "रस्सी"


def test_a_long_list_still_gives_the_end_of_the_day(event, boss) -> None:  # noqa: ANN001
    group = m.EventCategory.objects.create(module=make_game(event), name="Open")
    a, b = make_entries(group, 2)
    noon = timezone.now().replace(hour=6, minute=30, second=0, microsecond=0)
    for n in range(ITEMS + 3):
        m.Match.objects.create(
            category=group,
            side_a_registration=a,
            side_b_registration=b,
            court_or_table="1",
            stage="GROUP",
            scheduled_at=noon + timedelta(minutes=10 * n),
        )
    m.Match.objects.create(
        category=group, court_or_table="1", stage="GROUP", scheduled_at=noon + timedelta(days=2)
    )
    [place] = _board(boss)["places"]
    more = place["more_today"]
    assert (len(place["items"]), more["count"], more["finals"]) == (ITEMS, 3, 0)
    last = noon + timedelta(minutes=10 * (ITEMS + 2) + 30)
    assert more["ends_at"] == last.isoformat().replace("+00:00", "Z")


def test_the_number_is_the_one_of_the_first_tab_and_only_for_staff(event, games, boss) -> None:  # noqa: ANN001
    m.Match.objects.filter(pk=games["one"].pk).update(
        scheduled_at=timezone.now() - timedelta(minutes=8)
    )
    asks = MemberProfile.objects.create(full_name="Wants to help")
    m.VolunteerRequest.objects.create(festival=event, member=asks, asked_at=timezone.now())
    url = f"{BASE}control/count/"
    in_games, _ = make_admin(event, "Kavya", "GAMES")
    on_stage, _ = make_admin(event, "Om", "STAGE")
    starter, person = _person("start@example.test", "Star")
    module = games["one"].category.module
    RoleAssignment.objects.create(member=person, role=Role.MATCH_STARTER, scope_module_id=module.pk)
    for client, count in ((boss, 1), (in_games, 0), (on_stage, 0), (starter, 0)):
        res = client.get(url)
        assert (res.status_code, res.json()) == (200, {"count": count})
        assert "no-store" in res["Cache-Control"]
    member, _ = _person("one@example.test", "One")
    assert member.get(url).status_code == 403
    assert APIClient().get(url).status_code in (401, 403)


def test_the_owner_calls_an_event_admin(event) -> None:  # noqa: ANN001
    owner, _ = _person("owner@example.test", "Owner", Role.ADMIN)
    organizer, _ = _person("org2@example.test", "Organizer", Role.ORGANIZER)
    helper, person = make_admin(event)
    MemberProfile.objects.filter(pk=person.pk).update(phone="+919876500001")
    body = owner.get(f"{BASE}event-admins/")
    [row] = body.json()["people"]
    assert row["can_call"] is True and "98765" not in json.dumps(body.json())
    url = f"{BASE}event-admins/{row['id']}/call/"
    for client in (helper, organizer, APIClient()):
        assert client.post(url).status_code in (401, 403)
    assert owner.post(url).json() == {"phone": "+919876500001"}
    entry = HistoryEntry.objects.get(action="event_admin.call")
    assert "98765" not in json.dumps(entry.changes)
    MemberProfile.objects.filter(pk=person.pk).update(phone="")
    assert owner.post(url).json()["code"] == "no_number"
