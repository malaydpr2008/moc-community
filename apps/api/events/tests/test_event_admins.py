"""ADR 0016: event admins get exactly the rights on the list, for their event and their days."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any
from unittest import mock

import pytest
from django.core.cache import cache
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from accounts.role_time import acting_at
from accounts.services.roles import assign_role, member_has_workspace_access
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events import models as m
from events.permissions import (
    can_edit_event_info,
    can_enter_people,
    can_judge_module,
    can_manage_festival,
    can_post_notice,
    can_print_paperwork_module,
    can_score_module,
    event_admin_phase,
)
from events.services.event_days import event_days
from events.tests.control_client import (
    act,
    began_yesterday,
    code_of,
    local,
    make_admin,
    make_event,
    make_game,
    make_knockout,
)

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role


@pytest.fixture(autouse=True)
def _clean_cache():  # noqa: ANN202
    cache.clear()
    yield
    cache.clear()


def at(moment):  # noqa: ANN001, ANN201
    return mock.patch("django.utils.timezone.now", return_value=moment)


@pytest.fixture
def owner():  # noqa: ANN201
    return _person("owner@example.test", "Owner", Role.ADMIN)


def _offer(event: m.Festival, name: str = "Nirali", **more: Any):  # noqa: ANN202
    client, person = _person(f"{name.lower()}@example.test", name)
    row = m.VolunteerRequest.objects.create(
        festival=event, member=person, tasks=["SCORER"], asked_at=timezone.now(), **more
    )
    return client, person, row


# ---- The days --------------------------------------------------------------------------------


def test_the_rights_open_in_steps_and_close_by_themselves() -> None:
    event = make_event(30)
    game = make_game(event)
    first, last = event.start_date, event.end_date
    with at(local(first - timedelta(days=20), 12)):
        client, kavya = make_admin(event)
    steps = [
        (local(first - timedelta(days=6), 12), ""),
        (local(first - timedelta(days=5), 0, 1), "PREPARE"),
        (local(first - timedelta(days=1), 23, 59), "PREPARE"),
        (local(first, 0, 1), "LIVE"),
        (local(last + timedelta(days=1), 3, 59), "LIVE"),
        (local(last + timedelta(days=1), 4, 1), "CORRECT"),
        (local(last + timedelta(days=1), 19, 59), "CORRECT"),
        (local(last + timedelta(days=1), 20, 1), ""),
    ]
    for moment, phase in steps:
        with at(moment):
            assert event_admin_phase(kavya, event.pk) == phase, moment
            assert can_score_module(kavya, game) is (phase in ("LIVE", "CORRECT"))
            assert member_has_workspace_access(kavya) is bool(phase)


def test_the_rights_follow_new_dates() -> None:
    event = make_event(0)
    _, kavya = make_admin(event)
    assert event_admin_phase(kavya, event.pk) == "LIVE"
    event.start_date += timedelta(days=40)
    event.end_date += timedelta(days=40)
    event.save()
    assert event_admin_phase(kavya, event.pk) == ""
    row = RoleAssignment.everything.get(role=Role.EVENT_ADMIN)
    assert (row.starts_at, row.ends_at) == (
        event_days(event).prepare_from,
        event_days(event).ends_at,
    )


def test_what_the_role_never_opens() -> None:
    event = make_event(0)
    other = m.Festival.objects.create(
        title="Other", slug="other", start_date=event.start_date, end_date=event.end_date
    )
    game = make_game(event)
    group = m.EventCategory.objects.create(module=game, name="Open")
    client, kavya = make_admin(event)
    victim = MemberProfile.objects.create(full_name="Somebody", phone="+919876500000")
    assert not can_manage_festival(kavya, event.pk)
    assert not can_enter_people(kavya, game)
    assert not can_print_paperwork_module(kavya, game)
    assert not can_judge_module(kavya, game)
    assert not can_edit_event_info(kavya, event.pk)
    assert can_post_notice(kavya, event.pk)
    assert not can_post_notice(kavya, None)
    assert not can_post_notice(kavya, other.pk)
    assert not can_score_module(kavya, make_game(other))

    refused = [
        ("post", "/api/v1/festivals/", {"title": "Mine"}),
        ("patch", "/api/v1/festivals/fair/", {"title": "Mine"}),
        ("post", "/api/v1/festivals/fair/modules/", {"name": "Mine"}),
        ("patch", f"/api/v1/modules/{game.pk}/", {"name": "Mine"}),
        ("delete", f"/api/v1/modules/{game.pk}/", None),
        ("post", f"/api/v1/categories/{group.pk}/draw/quick/", {}),
        ("post", f"/api/v1/categories/{group.pk}/registrations/bulk/", {"member_ids": []}),
        ("put", "/api/v1/festivals/fair/volunteers/tasks/", {"tasks_off": []}),
        ("put", "/api/v1/festivals/fair/volunteers/group/", {"link": ""}),
        ("get", "/api/v1/festivals/fair/event-admins/", None),
        ("post", "/api/v1/festivals/fair/event-admins/", {"member_id": str(kavya.pk)}),
        ("put", "/api/v1/festivals/fair/event-admins/", {"stopped": False}),
        ("get", "/api/v1/admin/members/", None),
        ("get", f"/api/v1/admin/members/{victim.pk}/", None),
        ("delete", f"/api/v1/admin/members/{victim.pk}/", None),
        ("post", "/api/v1/admin/roles/", {"member_id": str(kavya.pk), "role": "ADMIN"}),
        ("get", "/api/v1/festivals/other/control/", None),
        ("get", "/api/v1/festivals/other/volunteers/", None),
    ]
    for method, url, body in refused:
        res = (
            getattr(client, method)(url, body, format="json")
            if body is not None
            else getattr(client, method)(url)
        )
        assert res.status_code in (403, 404, 405), (method, url, res.status_code)
        if res.status_code != 403:
            # A wrong address would prove nothing: the same call must reach a view.
            boss, _ = _person(
                f"b{HistoryEntry.objects.count()}{abs(hash(url + method))}@example.test",
                "Boss",
                Role.ADMIN,
            )
            again = (
                getattr(boss, method)(url, body, format="json")
                if body is not None
                else getattr(boss, method)(url)
            )
            assert again.status_code not in (404, 405), (method, url, again.status_code)
    victim.refresh_from_db()
    assert victim.deleted_at is None
    kavya.user.refresh_from_db()
    assert not kavya.user.is_staff


def test_the_pull_for_the_phone_has_no_private_details() -> None:
    event = make_event(0)
    make_knockout(make_game(event))
    client, _ = make_admin(event)
    body = client.get("/api/v1/sync/pull/").content.decode()
    assert "+9198765" not in body


def test_a_role_that_is_over_or_stopped_opens_nothing(owner) -> None:  # noqa: ANN001
    boss, _ = owner
    event = make_event(0)
    matches = make_knockout(make_game(event))
    client, kavya = make_admin(event)
    assert client.get("/api/v1/festivals/fair/control/").status_code == 200
    res = boss.put("/api/v1/festivals/fair/event-admins/", {"stopped": True}, format="json")
    assert res.json()["stopped"] is True
    assert client.get("/api/v1/festivals/fair/control/").status_code == 403
    assert client.get("/api/v1/festivals/fair/volunteers/").status_code == 403
    # Also a change that the phone made before the stop and sends now.
    late = act(client, "START", matches["one"], at=timezone.now() - timedelta(hours=1))
    assert code_of(late) == "forbidden"
    assert client.get("/api/v1/auth/session/").json()["has_workspace_access"] is False
    boss.put("/api/v1/festivals/fair/event-admins/", {"stopped": False}, format="json")
    assert client.get("/api/v1/festivals/fair/control/").status_code == 200
    assert list(
        HistoryEntry.objects.filter(action__startswith="event_admin.s").values_list(
            "action", flat=True
        )
    ) == ["event_admin.stop"]
    RoleAssignment.everything.update(ends_at=timezone.now())
    assert client.get("/api/v1/festivals/fair/control/").status_code == 403


def test_a_late_change_counts_by_the_time_it_was_made() -> None:
    event = make_event(0)
    began_yesterday(event)
    matches = make_knockout(make_game(event))
    client, person = _person("star@example.test", "Star")
    now = timezone.now()
    RoleAssignment.everything.create(
        member=person,
        role=Role.MATCH_STARTER,
        scope_module_id=matches["one"].category.module_id,
        starts_at=now - timedelta(hours=5),
        ends_at=now - timedelta(minutes=30),
    )
    assert code_of(act(client, "START", matches["one"])) == "forbidden"
    done = act(client, "START", matches["one"], at=now - timedelta(minutes=45))
    assert done["status"] == "APPLIED"
    # A false clock helps for twelve hours at most.
    RoleAssignment.everything.update(ends_at=now - timedelta(hours=13))
    with acting_at(now - timedelta(days=3)):
        assert not RoleAssignment.objects.filter(member=person).exists()


# ---- The owner's page -------------------------------------------------------------------------


def test_the_owner_chooses_changes_and_removes(owner) -> None:  # noqa: ANN001
    boss, _ = owner
    make_event(20)
    client, kavya = _person("kavya@example.test", "Kavya")
    url = "/api/v1/festivals/fair/event-admins/"
    card = MemberProfile.objects.create(full_name="Kavya Card")
    people = boss.get(f"{url}people/?q=kav").json()
    assert [p["name"] for p in people] == ["Kavya"]  # Only who has signed in can be chosen.
    res = boss.post(url, {"member_id": str(card.pk), "area": "GAMES"}, format="json")
    assert (res.status_code, res.json()["code"]) == (409, "must_sign_in_first")
    boss.post(url, {"member_id": str(kavya.pk), "area": "GAMES"}, format="json")
    res = boss.post(url, {"member_id": str(kavya.pk), "area": "STAGE"}, format="json")
    assert [(p["name"], p["area"]) for p in res.json()["people"]] == [("Kavya", "STAGE")]
    assert RoleAssignment.everything.filter(role=Role.EVENT_ADMIN).count() == 1
    role_id = res.json()["people"][0]["id"]
    assert boss.delete(f"{url}{role_id}/").json()["people"] == []
    assert not RoleAssignment.everything.filter(role=Role.EVENT_ADMIN).exists()


def test_an_organizer_cannot_name_event_admins() -> None:
    make_event(0)
    client, _ = _person("org@example.test", "Org", Role.ORGANIZER)
    assert client.get("/api/v1/festivals/fair/event-admins/").status_code == 403


def test_timed_roles_are_not_given_on_the_people_page(owner) -> None:  # noqa: ANN001
    boss, me = owner
    for role in ("EVENT_ADMIN", "MATCH_STARTER"):
        res = boss.post(
            "/api/v1/admin/roles/", {"member_id": str(me.pk), "role": role}, format="json"
        )
        assert res.status_code == 400


# ---- Volunteers and tasks ---------------------------------------------------------------------

LIST = "/api/v1/festivals/fair/volunteers/"


def _give(client: Any, row: Any, role: str = "JUDGE", **more: Any) -> Any:
    body = {"id": str(row.pk), "role": role, "half_day": "ALL", **more}
    return client.post(f"{LIST}give-task/", body, format="json")


def test_approve_and_give_a_task_in_one_step() -> None:
    event = make_event(0)
    game, other = make_game(event), make_game(event, "Board game")
    event.volunteer_group_link = "https://chat.whatsapp.com/abcdefghijklmnopqrstuv"
    event.save()
    client, _ = make_admin(event, area="PEOPLE")
    _, nirali, row = _offer(event)
    listed = client.get(LIST).json()
    assert (listed["manages"], listed["group_link"]) == (False, "")
    assert {g["name"] for g in listed["games"]} == {"Net game", "Board game"}
    res = _give(client, row, module_id=str(game.pk))
    assert res.status_code == 200
    person = res.json()["people"][0]
    assert person["status"] == "APPROVED"
    assert [(g["role"], g["place"], g["half_day"]) for g in person["given"]] == [
        ("JUDGE", "Net game", "ALL")
    ]
    assert can_judge_module(nirali, game) and not can_judge_module(nirali, other)
    task = RoleAssignment.everything.get(member=nirali)
    assert task.ends_at == event_days(event).ends_at
    # The same again changes nothing; taking it back ends it, and the person stays in the team.
    _give(client, row, module_id=str(game.pk))
    assert RoleAssignment.everything.filter(member=nirali).count() == 1
    res = client.delete(f"{LIST}given-tasks/{task.pk}/")
    assert (res.json()["people"][0]["given"], res.json()["people"][0]["status"]) == ([], "APPROVED")
    assert not can_judge_module(nirali, game)


def test_a_half_day_is_only_that_half_day() -> None:
    event = make_event(10)
    game = make_game(event)
    boss, _ = _person("org@example.test", "Org", Role.ORGANIZER)
    _, nirali, row = _offer(event)
    assert _give(boss, row, module_id=str(game.pk), half_day="1M").status_code == 200
    for hour, holds in ((3, False), (9, True), (14, True), (16, False)):
        with at(local(event.start_date, hour)):
            assert can_judge_module(nirali, game) is holds, hour
    assert _give(boss, row, half_day="3M").json()["code"] == "bad_task"


def test_nobody_gives_a_task_to_themselves_or_more_than_a_task() -> None:
    event = make_event(0)
    client, kavya = make_admin(event)
    own = m.VolunteerRequest.objects.create(
        festival=event, member=kavya, tasks=["SCORER"], asked_at=timezone.now()
    )
    assert _give(client, own).json()["code"] == "not_yourself"
    _, _, row = _offer(event)
    for role in ("ADMIN", "ORGANIZER", "EVENT_ADMIN", "MEMBER_MANAGER", "MATCH_SCORER"):
        assert _give(client, row, role).status_code == 400
    # These are switches now, without an end of their own (test_volunteer_controls.py).
    for role in ("MATCH_STARTER", "JOURNALIST", "SCORER"):
        assert _give(client, row, role).status_code == 400
    assert not RoleAssignment.everything.exclude(role=Role.EVENT_ADMIN).exists()


def test_declining_or_leaving_ends_the_task() -> None:
    event = make_event(0)
    client, _ = make_admin(event)
    helper, nirali, row = _offer(event)
    _give(client, row)
    body = {"ids": [str(row.pk)], "decision": "DECLINE"}
    client.post(f"{LIST}decide/", body, format="json")
    assert not RoleAssignment.everything.filter(member=nirali).exists()
    client.post(f"{LIST}decide/", {**body, "decision": "APPROVE"}, format="json")
    _give(client, row)
    helper.put("/api/v1/festivals/fair/volunteer/", {"tasks": []}, format="json")
    assert not RoleAssignment.everything.filter(member=nirali).exists()


def test_a_role_an_admin_gives_has_no_end() -> None:
    event = make_event(0)
    client, _ = make_admin(event)
    _, nirali, row = _offer(event)
    _give(client, row, "JUDGE")
    role = assign_role(nirali, Role.JUDGE, scope_festival_id=event.pk)
    role.refresh_from_db()
    assert (role.starts_at, role.ends_at, role.half_day) == (None, None, "")
    # Giving it as a task later does not shorten it.
    _give(client, row, "JUDGE")
    assert RoleAssignment.everything.filter(member=nirali).count() == 1


# ---- Calling and late players ----------------------------------------------------------------


def test_calling_a_player_shows_one_number_and_is_kept() -> None:
    event = make_event(0)
    matches = make_knockout(make_game(event))
    client, _ = make_admin(event)
    url = f"/api/v1/festivals/fair/control/matches/{matches['one'].pk}/players/"
    listed = client.get(url)
    assert [p["side"] for p in listed.json()] == ["A", "B"]
    assert "+91" not in listed.content.decode()
    player = matches["one"].side_a_registration.member
    body = {"match_id": str(matches["one"].pk), "member_id": str(player.pk)}
    res = client.post("/api/v1/festivals/fair/control/call/", body, format="json")
    assert res.json() == {"phone": player.phone}
    assert "no-store" in res["Cache-Control"]
    entry = HistoryEntry.objects.get(action="player.call")
    assert player.phone not in json.dumps(entry.changes) + entry.target_label
    # Not somebody who does not play in this match, and not a match that is over.
    stranger = matches["two"].side_a_registration.member
    wrong = {**body, "member_id": str(stranger.pk)}
    assert (
        client.post("/api/v1/festivals/fair/control/call/", wrong, format="json").status_code == 404
    )
    m.Match.objects.filter(pk=matches["one"].pk).update(status="COMPLETED")
    assert (
        client.post("/api/v1/festivals/fair/control/call/", body, format="json").status_code == 409
    )


def test_nobody_calls_players_before_the_event_or_without_the_right() -> None:
    event = make_event(3)
    matches = make_knockout(make_game(event))
    client, _ = make_admin(event)
    helper, person = _person("scorer@example.test", "Scorer")
    assign_role(person, Role.SCORER, scope_festival_id=event.pk)
    body = {
        "match_id": str(matches["one"].pk),
        "member_id": str(matches["one"].side_a_registration.member_id),
    }
    for who in (client, helper):
        assert (
            who.post("/api/v1/festivals/fair/control/call/", body, format="json").status_code == 403
        )
        assert who.get("/api/v1/festivals/fair/control/late/").status_code == 403
        assert who.get("/api/v1/festivals/fair/control/people/?q=player").status_code == 403


def test_a_late_player_only_while_a_place_is_free() -> None:
    event = make_event(0)
    make_knockout(make_game(event))
    fun = make_game(event, "Race", kind="GAME", template_type="GENERIC_SCORE")
    group = m.EventCategory.objects.create(
        module=fun, name="Kids", format="DIRECT_PODIUM", max_participants=2
    )
    drawn = m.EventCategory.objects.get(name="Open")
    client, _ = make_admin(event)
    url = "/api/v1/festivals/fair/control/late/"
    assert {(g["name"], g["problem"], g["free"]) for g in client.get(url).json()} == {
        ("Open", "draw_made", 0),
        ("Kids", "", 2),
    }
    new = {"name": "Vivek", "village_unit": "Devgarh", "phone": "+919876512345"}
    missing = client.post(url, {"category_id": str(group.pk), "name": "Vivek"}, format="json")
    assert missing.json()["code"] == "details_missing"
    assert client.post(url, {"category_id": str(group.pk), **new}, format="json").status_code == 201
    again = client.post(url, {"category_id": str(group.pk), **new}, format="json")
    assert again.json()["code"] == "already_entered"
    assert MemberProfile.objects.filter(full_name="Vivek").count() == 1
    found = client.get("/api/v1/festivals/fair/control/people/?q=vivek")
    assert found.json()[0]["village_unit"] == "Devgarh"
    assert "+91" not in found.content.decode()
    other = MemberProfile.objects.create(full_name="Isha")
    body = {"category_id": str(group.pk), "member_id": str(other.pk)}
    assert client.post(url, body, format="json").status_code == 201
    third = MemberProfile.objects.create(full_name="Om")
    body["member_id"] = str(third.pk)
    assert client.post(url, body, format="json").json()["code"] == "full"
    body["category_id"] = str(drawn.pk)
    assert client.post(url, body, format="json").json()["code"] == "draw_made"


def test_the_owner_sees_what_they_did(owner) -> None:  # noqa: ANN001
    boss, _ = owner
    event = make_event(0)
    matches = make_knockout(make_game(event))
    client, _ = make_admin(event)
    _, _, row = _offer(event)
    _give(client, row)
    done = act(client, "START", matches["one"])
    did = boss.get("/api/v1/festivals/fair/event-admins/").json()["did"]
    by_action = {d["action"]: d for d in did}
    assert by_action["control.start"]["undo_control"] == done["entity_id"]
    assert by_action["task.give"]["undo_task"]
    assert {d["who"] for d in did} == {"Kavya"}
    assert "module.live_status_changed" not in by_action  # The start already says it.
    assert act(boss, "RESULT", matches["one"], winner="A")["status"] == "APPLIED"
    assert "control.result" not in {
        d["action"] for d in boss.get("/api/v1/festivals/fair/event-admins/").json()["did"]
    }
