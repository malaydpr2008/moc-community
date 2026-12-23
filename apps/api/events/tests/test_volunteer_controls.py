"""Spec 055, story 3: each control opens what its row says, and only the owner gives the trusted."""

from __future__ import annotations

import uuid
from datetime import timedelta
from importlib import import_module
from typing import Any

import pytest
from django.apps import apps
from django.utils import timezone

from accounts.models import RoleAssignment, VolunteerWork
from accounts.services.roles import assign_role
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events import models as m
from events.permissions import (
    can_edit_event_info,
    can_post_notice,
    can_send_news,
    can_start_module,
)
from events.services import event_admins, volunteer_controls
from events.tests.control_client import (
    act,
    code_of,
    make_admin,
    make_entries,
    make_event,
    make_game,
    make_knockout,
)
from events.tests.test_scoring_jobs import open_jobs, volunteer

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role
URL = "/api/v1/festivals/fair/volunteers/controls/"
SCORING = "/api/v1/festivals/fair/scoring/"


@pytest.fixture
def event() -> m.Festival:
    return make_event(0)


@pytest.fixture
def boss(event: m.Festival) -> Any:
    return make_admin(event)


@pytest.fixture
def owner() -> Any:
    return _person("owner@example.test", "The owner", Role.ADMIN)


def switch(client: Any, person: Any, on: Any = (), off: Any = ()) -> Any:
    row = m.VolunteerRequest.objects.get(member=person)
    return client.post(URL, {"id": str(row.pk), "on": list(on), "off": list(off)}, format="json")


def shown(res: Any, name: str) -> dict[str, bool]:
    person = next(p for p in res.json()["people"] if p["name"] == name)
    return {c["control"]: c["lasting"] for c in person["controls"]}


def stage(event: m.Festival, count: int = 3) -> list[m.PerformanceEntry]:
    game = make_game(event, "Songs", template_type="JUDGE_RUBRIC")
    group = m.EventCategory.objects.create(module=game, name="Solo")
    return [
        m.PerformanceEntry.objects.create(category=group, registration=r, order_number=n)
        for n, r in enumerate(make_entries(group, count), 1)
    ]


# ---- Giving and taking -----------------------------------------------------------------------


def test_an_event_admin_switches_until_the_event_ends(event, boss) -> None:  # noqa: ANN001
    _, ravi = volunteer(event, "Ravi", ("MEDIA",))
    res = switch(boss[0], ravi, ["JOURNALIST", "STAGE"])
    assert shown(res, "Ravi") == {"JOURNALIST": False, "STAGE": False}
    assert next(p for p in res.json()["people"])["given"] == []
    rows = RoleAssignment.everything.filter(member=ravi)
    assert {r.ends_at for r in rows} == {event_admins._days_of(event).ends_at}
    # The same tap again, or another admin at the same time, changes nothing.
    switch(make_admin(event, "Om")[0], ravi, ["JOURNALIST"])
    assert rows.count() == 2
    assert shown(switch(boss[0], ravi, off=["JOURNALIST"]), "Ravi") == {"STAGE": False}
    changes = [h.changes for h in HistoryEntry.objects.filter(action="volunteer.controls")]
    assert {tuple(c["on"]) for c in changes} == {("JOURNALIST", "STAGE"), ()}


def test_a_waiting_person_is_approved_with_it_and_undo_takes_all_back(event, boss) -> None:  # noqa: ANN001
    _, ravi = volunteer(event, "Ravi", ("PLACE",))
    row = m.VolunteerRequest.objects.get(member=ravi)
    row.status, row.approved_tasks = "WAITING", []
    row.save()
    assert shown(switch(boss[0], ravi, ["MATCH_STARTER"]), "Ravi") == {"MATCH_STARTER": False}
    row.refresh_from_db()
    assert (row.status, row.approved_tasks) == ("APPROVED", ["PLACE"])
    boss[0].post(
        "/api/v1/festivals/fair/volunteers/decide/",
        {"ids": [str(row.pk)], "decision": "UNDO"},
        format="json",
    )
    assert not RoleAssignment.everything.filter(member=ravi).exists()


def test_what_the_owner_gives_stays_and_only_they_give_trust(event, boss, owner) -> None:  # noqa: ANN001
    _, ravi = volunteer(event, "Ravi", ("SCORER", "MEDIA"))
    for control in ("TRUSTED_WRITER", "TRUSTED_SCORER"):
        res = switch(boss[0], ravi, [control])
        assert (res.status_code, res.json()["code"]) == (403, "only_owner")
    res = switch(owner[0], ravi, ["TRUSTED_WRITER", "TRUSTED_SCORER"])
    on = {"JOURNALIST": True, "TRUSTED_WRITER": True, "TRUSTED_SCORER": True}
    assert shown(res, "Ravi") == on
    assert res.json()["is_owner"] and res.json()["lasting"]
    listed = boss[0].get("/api/v1/festivals/fair/volunteers/")
    assert not listed.json()["is_owner"] and shown(listed, "Ravi") == on
    for control in on:
        assert switch(boss[0], ravi, off=[control]).json()["code"] == "only_owner"
    # They hold at the next event too, and end with the switch of the journalist.
    later = m.Festival.objects.create(title="Later", slug="later", is_published=True)
    assert can_send_news(ravi, later.pk)
    assert shown(switch(owner[0], ravi, off=["JOURNALIST"]), "Ravi") == {"TRUSTED_SCORER": True}
    assert not can_send_news(ravi, later.pk)


def test_in_the_practice_event_nothing_stays(event, owner) -> None:  # noqa: ANN001
    m.Festival.objects.filter(pk=event.pk).update(is_practice=True, is_published=False)
    _, ravi = volunteer(event, "Ravi", ("MEDIA",))
    res = switch(owner[0], ravi, ["TRUSTED_WRITER"])
    assert shown(res, "Ravi") == {"JOURNALIST": False, "TRUSTED_WRITER": False}
    assert not res.json()["lasting"]
    other = m.Festival.objects.create(title="Real", slug="real", is_published=True)
    assert not can_send_news(ravi, other.pk)


def test_who_leaves_the_team_or_a_task_loses_the_controls(event, boss, owner) -> None:  # noqa: ANN001
    phone, ravi = volunteer(event, "Ravi", ("SCORER", "MEDIA", "STAGE"))
    switch(owner[0], ravi, ["TRUSTED_WRITER", "TRUSTED_SCORER", "STAGE"])
    phone.put("/api/v1/festivals/fair/volunteer/", {"tasks": ["SCORER", "STAGE"]}, format="json")
    left = RoleAssignment.everything.filter(member=ravi)
    assert set(left.values_list("role", flat=True)) == {"TRUSTED_SCORER", "STAGE"}
    # Also an event admin can stop a person at once, by taking them out of the team.
    row = m.VolunteerRequest.objects.get(member=ravi)
    boss[0].post(
        "/api/v1/festivals/fair/volunteers/decide/",
        {"ids": [str(row.pk)], "decision": "DECLINE"},
        format="json",
    )
    assert not left.exists()


def test_who_may_not_switch(event, boss) -> None:  # noqa: ANN001
    phone, ravi = volunteer(event, "Ravi", ("MEDIA",))
    assert switch(phone, ravi, ["JOURNALIST"]).status_code == 403
    m.VolunteerRequest.objects.create(
        festival=event, member=boss[1], tasks=["MEDIA"], asked_at=timezone.now()
    )
    assert switch(boss[0], boss[1], ["JOURNALIST"]).json()["code"] == "not_yourself"
    unknown = boss[0].post(URL, {"id": str(uuid.uuid4()), "on": ["STAGE"]}, format="json")
    assert unknown.status_code == 404
    row = m.VolunteerRequest.objects.get(member=ravi)
    for role in ("ADMIN", "ORGANIZER", "EVENT_ADMIN", "SCORER", "EDITOR"):
        body = {"id": str(row.pk), "on": [role]}
        assert boss[0].post(URL, body, format="json").status_code == 400
    admin, _ = _person("site@example.test", "Site", Role.ADMIN)
    for role in volunteer_controls.CONTROLS:
        body = {"member_id": str(ravi.pk), "role": role}
        assert admin.post("/api/v1/admin/roles/", body, format="json").status_code == 400
    assert not RoleAssignment.everything.filter(member=ravi).exists()


def test_a_task_from_before_becomes_the_new_role(event) -> None:  # noqa: ANN001
    _, ravi = volunteer(event, "Ravi")
    task = RoleAssignment.everything.create(
        member=ravi,
        role=Role.EDITOR,
        scope_festival_id=event.pk,
        half_day="1M",
        ends_at=timezone.now() + timedelta(hours=1),
    )
    _, mohan = volunteer(event, "Mohan")
    named = assign_role(mohan, Role.EDITOR, scope_festival_id=event.pk)
    import_module("accounts.migrations.0015_permanent_controls").journalists(apps, None)
    task.refresh_from_db()
    named.refresh_from_db()
    assert (task.role, named.role) == ("JOURNALIST", "EDITOR")
    assert [t.pk for t in event_admins.tasks(event)] == [task.pk]


# ---- What each one opens ---------------------------------------------------------------------


def test_each_control_opens_only_its_own_work(event, owner) -> None:  # noqa: ANN001
    game = make_game(event)
    games = make_knockout(game)
    singer = stage(event)[0]
    _, other = volunteer(event, "Other", ("MEDIA",))
    expected = {
        "JOURNALIST": (True, False, False, False),
        "TRUSTED_WRITER": (True, False, False, False),
        "STAGE": (False, False, True, True),
        "MATCH_STARTER": (False, True, True, True),
        "TRUSTED_SCORER": (False, False, False, False),
    }
    for n, (control, (news, starts, on_stage, page)) in enumerate(expected.items()):
        phone, person = volunteer(event, f"Person{n}", ("SCORER",))
        assert switch(owner[0], person, [control]).status_code == 200
        assert can_send_news(person, event.pk) is news
        assert can_start_module(person, game) is starts
        assert not can_post_notice(person, event.pk) and not can_post_notice(person, None)
        assert not can_edit_event_info(person, event.pk)
        assert (phone.get("/api/v1/festivals/fair/control/").status_code == 200) is page
        m.PerformanceEntry.objects.filter(pk=singer.pk).update(status="SCHEDULED")
        done = act(phone, "START", singer)
        assert (code_of(done) == "APPLIED") is on_stage, control
        if not starts:
            assert code_of(act(phone, "START", games["one"])) == "forbidden"
            assert code_of(act(phone, "RESULT", games["one"], winner="A")) == "forbidden"
        assert code_of(act(phone, "SHIFT", minutes=10)) == "forbidden"
        assert code_of(act(phone, "PUBLISH", singer.category)) == "forbidden"
        for url in ("volunteers/", "scoring/"):
            res = phone.get(f"/api/v1/festivals/fair/{url}")
            assert res.status_code == (403 if url == "volunteers/" else 200)
        assert switch(phone, other, ["JOURNALIST"]).status_code == 403


def test_the_stage_list_shows_only_the_stage_and_takes_a_new_order(event, boss) -> None:  # noqa: ANN001
    make_knockout(make_game(event))
    one, two, three = stage(event)
    phone, meera = volunteer(event, "Meera", ("STAGE",))
    queue = f"/api/v1/categories/{one.category_id}/calling-queue/"
    order = {"ordered_entry_ids": [str(e.pk) for e in (three, one, two)]}
    assert phone.put(queue, order, format="json").status_code == 403
    switch(boss[0], meera, ["STAGE"])
    board = phone.get("/api/v1/festivals/fair/control/").json()
    assert {p["module_name"] for p in board["places"]} == {"Songs"}
    assert board["rights"]["start"] and not board["rights"]["people"]
    listed = f"/api/v1/categories/{one.category_id}/performances/"
    assert phone.get(listed).status_code == 200
    assert phone.put(queue, order, format="json").status_code == 200
    three.refresh_from_db()
    assert three.order_number == 1
    # Times, the lock and the name of the stage are not theirs, also not together with an order.
    for more in ({"calling_queue_locked": True}, {"calling_slot_duration_minutes": 5}):
        assert phone.put(queue, more, format="json").status_code == 403
        assert phone.put(queue, {**order, **more}, format="json").status_code == 403
    assert code_of(act(phone, "START", three)) == "APPLIED"
    assert VolunteerWork.objects.get(member=meera).work == "PERFORMANCE"
    # An event admin orders the stage too, and nothing else of the queue.
    chief, _ = make_admin(event, "Om")
    assert chief.get(listed).status_code == 200
    assert chief.put(queue, order, format="json").status_code == 200
    assert chief.put(queue, {"calling_queue_locked": True}, format="json").status_code == 403


def test_a_trusted_scorer_takes_a_free_match_but_never_a_taken_one(event, boss, owner) -> None:  # noqa: ANN001
    games = make_knockout(make_game(event))
    phone, ravi = volunteer(event, "Ravi")
    _, sita = volunteer(event, "Sita")
    take = {"take": True}
    assert phone.post(f"{SCORING}{games['one'].pk}/ask/", take, format="json").status_code == 403
    switch(owner[0], ravi, ["TRUSTED_SCORER"])
    body = phone.post(f"{SCORING}{games['one'].pk}/ask/", take, format="json").json()
    assert body["may_take"] and [x["id"] for x in body["mine"]] == [str(games["one"].pk)]
    assert [r.member_id for r in open_jobs(games["one"])] == [ravi.pk]
    boss[0].post(f"{SCORING}{games['two'].pk}/", {"member_id": str(sita.pk)}, format="json")
    res = phone.post(f"{SCORING}{games['two'].pk}/ask/", {**take, "sure": True}, format="json")
    assert (res.status_code, res.json()) == (
        409,
        {"code": "already_given", "detail": "already_given"},
    )
    assert "Sita" not in res.content.decode()
    # Without the OK for scoring the trust alone opens nothing.
    m.VolunteerRequest.objects.filter(member=ravi).update(approved_tasks=[])
    m.Match.objects.filter(pk=games["two"].pk).update(court_or_table="Court 9")
    res = phone.post(f"{SCORING}{games['two'].pk}/ask/", take, format="json")
    assert res.status_code == 403


def test_trust_in_scoring_needs_a_scorer(event, owner) -> None:  # noqa: ANN001
    _, ravi = volunteer(event, "Ravi", ("MEDIA",))
    assert switch(owner[0], ravi, ["TRUSTED_SCORER"]).json()["code"] == "not_a_scorer"
    assert not RoleAssignment.everything.filter(member=ravi).exists()
