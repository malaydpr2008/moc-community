"""Spec 055, story 3: each control opens what its row says, and only the owner gives the trusted."""

from __future__ import annotations

import uuid
from datetime import timedelta
from importlib import import_module
from typing import Any

import pytest
from django.apps import apps
from django.utils import timezone

from accounts.models import RoleAssignment
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events import models as m
from events.permissions import (
    can_edit_event_info,
    can_post_notice,
    can_send_news,
)
from events.services import event_admins, volunteer_controls, volunteers
from events.tests.control_client import (
    act,
    code_of,
    make_admin,
    make_event,
    make_game,
    make_knockout,
)
from events.tests.test_scoring_jobs import volunteer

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


# ---- Giving and taking -----------------------------------------------------------------------


def test_an_event_admin_switches_until_the_event_ends(event, boss) -> None:  # noqa: ANN001
    _, ravi = volunteer(event, "Ravi", ("MEDIA",))
    res = switch(boss[0], ravi, ["JOURNALIST"])
    assert shown(res, "Ravi") == {"JOURNALIST": False}
    rows = RoleAssignment.everything.filter(member=ravi)
    assert {r.ends_at for r in rows} == {event_admins._days_of(event).ends_at}
    # The same tap again, or another admin at the same time, changes nothing.
    switch(make_admin(event, "Om")[0], ravi, ["JOURNALIST"])
    assert rows.count() == 1
    assert shown(switch(boss[0], ravi, off=["JOURNALIST"]), "Ravi") == {}
    changes = [h.changes for h in HistoryEntry.objects.filter(action="volunteer.controls")]
    assert {tuple(c["on"]) for c in changes} == {("JOURNALIST",), ()}


def test_a_waiting_person_is_approved_with_it_and_undo_takes_all_back(event, boss) -> None:  # noqa: ANN001
    _, ravi = volunteer(event, "Ravi", ("MEDIA",))
    row = m.VolunteerRequest.objects.get(member=ravi)
    row.status, row.approved_tasks = "WAITING", []
    row.save()
    assert shown(switch(boss[0], ravi, ["JOURNALIST"]), "Ravi") == {"JOURNALIST": False}
    row.refresh_from_db()
    assert (row.status, row.approved_tasks) == ("APPROVED", ["MEDIA"])
    boss[0].post(
        "/api/v1/festivals/fair/volunteers/decide/",
        {"ids": [str(row.pk)], "decision": "UNDO"},
        format="json",
    )
    assert not RoleAssignment.everything.filter(member=ravi).exists()


def test_what_the_owner_gives_stays_and_only_they_give_trust(event, boss, owner) -> None:  # noqa: ANN001
    _, ravi = volunteer(event, "Ravi", ("SCORER", "MEDIA"))
    res = switch(boss[0], ravi, ["TRUSTED_WRITER"])
    assert (res.status_code, res.json()["code"]) == (403, "only_owner")
    res = switch(owner[0], ravi, ["TRUSTED_WRITER"])
    on = {"JOURNALIST": True, "TRUSTED_WRITER": True}
    assert shown(res, "Ravi") == on
    assert res.json()["is_owner"] and res.json()["lasting"]
    listed = boss[0].get("/api/v1/festivals/fair/volunteers/")
    assert not listed.json()["is_owner"] and shown(listed, "Ravi") == on
    for control in on:
        assert switch(boss[0], ravi, off=[control]).json()["code"] == "only_owner"
    # They hold at the next event too, and end with the switch of the journalist.
    later = m.Festival.objects.create(title="Later", slug="later", is_published=True)
    assert can_send_news(ravi, later.pk)
    assert shown(switch(owner[0], ravi, off=["JOURNALIST"]), "Ravi") == {}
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
    phone, ravi = volunteer(event, "Ravi", ("SCORER", "MEDIA"))
    switch(owner[0], ravi, ["TRUSTED_WRITER"])
    phone.put("/api/v1/festivals/fair/volunteer/", {"tasks": ["SCORER"]}, format="json")
    left = RoleAssignment.everything.filter(member=ravi)
    assert not left.exists()
    phone.put("/api/v1/festivals/fair/volunteer/", {"tasks": ["SCORER", "MEDIA"]}, format="json")
    switch(boss[0], ravi, ["JOURNALIST"])
    assert left.count() == 1
    # Also an event admin can stop a person at once, by taking them out of the team.
    row = m.VolunteerRequest.objects.get(member=ravi)
    boss[0].post(
        "/api/v1/festivals/fair/volunteers/decide/",
        {"ids": [str(row.pk)], "decision": "DECLINE"},
        format="json",
    )
    assert not left.exists()


def test_what_holds_for_every_event_is_not_ended_by_one_event(event, boss, owner) -> None:  # noqa: ANN001
    phone, ravi = volunteer(event, "Ravi", ("MEDIA",))
    switch(owner[0], ravi, ["TRUSTED_WRITER"])
    left = RoleAssignment.everything.filter(member=ravi)
    given = set(left.values_list("role", flat=True))
    row = m.VolunteerRequest.objects.get(member=ravi)

    def decide(client: Any, decision: str) -> None:
        body = {"ids": [str(row.pk)], "decision": decision}
        url = "/api/v1/festivals/fair/volunteers/decide/"
        assert client.post(url, body, format="json").status_code == 200

    decide(boss[0], "DECLINE")
    row.refresh_from_db()
    assert row.status == "DECLINED"
    assert set(left.values_list("role", flat=True)) == given == {"JOURNALIST", "TRUSTED_WRITER"}

    # The practice event is only for trying, whoever tries it.
    practice = m.Festival.objects.create(title="Try", slug="try", is_practice=True)
    trial = m.VolunteerRequest.objects.create(
        festival=practice, member=ravi, tasks=["MEDIA"], asked_at=timezone.now()
    )
    volunteers.decide(practice, [trial.pk], "APPROVE", owner[1])
    volunteers.decide(practice, [trial.pk], "UNDO", owner[1])
    volunteers.offer(practice, ravi, [], [])
    assert left.count() == 2

    # The site admin who gave it can always end it, also this way.
    decide(owner[0], "UNDO")
    assert left.count() == 2
    decide(owner[0], "DECLINE")
    assert not left.exists()


def test_who_may_not_switch(event, boss) -> None:  # noqa: ANN001
    phone, ravi = volunteer(event, "Ravi", ("MEDIA",))
    assert switch(phone, ravi, ["JOURNALIST"]).status_code == 403
    m.VolunteerRequest.objects.create(
        festival=event, member=boss[1], tasks=["MEDIA"], asked_at=timezone.now()
    )
    assert switch(boss[0], boss[1], ["JOURNALIST"]).json()["code"] == "not_yourself"
    unknown = boss[0].post(URL, {"id": str(uuid.uuid4()), "on": ["JOURNALIST"]}, format="json")
    assert unknown.status_code == 404
    row = m.VolunteerRequest.objects.get(member=ravi)
    for role in ("ADMIN", "EVENT_ADMIN", "JUDGE", "ORGANIZER", "EDITOR", "STAGE", "MATCH_STARTER"):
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
        role="EDITOR",
        scope_festival_id=event.pk,
        half_day="1M",
        ends_at=timezone.now() + timedelta(hours=1),
    )
    _, mohan = volunteer(event, "Mohan")
    named = RoleAssignment.everything.create(
        member=mohan, role="EDITOR", scope_festival_id=event.pk
    )
    import_module("accounts.migrations.0015_permanent_controls").journalists(apps, None)
    task.refresh_from_db()
    named.refresh_from_db()
    assert (task.role, named.role) == ("JOURNALIST", "EDITOR")


# ---- What each one opens ---------------------------------------------------------------------


def test_each_control_opens_only_its_own_work(event, owner) -> None:  # noqa: ANN001
    games = make_knockout(make_game(event))
    _, other = volunteer(event, "Other", ("MEDIA",))
    for n, control in enumerate(volunteer_controls.CONTROLS):
        phone, person = volunteer(event, f"Person{n}", ("SCORER",))
        assert switch(owner[0], person, [control]).status_code == 200
        assert can_send_news(person, event.pk)
        assert not can_post_notice(person, event.pk) and not can_post_notice(person, None)
        assert not can_edit_event_info(person, event.pk)
        assert phone.get("/api/v1/festivals/fair/control/").status_code == 403
        assert code_of(act(phone, "START", games["one"])) == "forbidden"
        assert code_of(act(phone, "RESULT", games["one"], winner="A")) == "forbidden"
        assert phone.get("/api/v1/festivals/fair/volunteers/").status_code == 403
        assert phone.get("/api/v1/festivals/fair/scoring/").status_code == 200
        assert switch(phone, other, ["JOURNALIST"]).status_code == 403
