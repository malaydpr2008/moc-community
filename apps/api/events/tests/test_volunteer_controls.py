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
    phone, ravi = volunteer(event, "Ravi", ("SCORER", "MEDIA", "STAGE"))
    switch(owner[0], ravi, ["TRUSTED_WRITER", "STAGE"])
    phone.put("/api/v1/festivals/fair/volunteer/", {"tasks": ["SCORER", "STAGE"]}, format="json")
    left = RoleAssignment.everything.filter(member=ravi)
    assert set(left.values_list("role", flat=True)) == {"STAGE"}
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
    for role in ("ADMIN", "EVENT_ADMIN", "JUDGE", "ORGANIZER", "EDITOR"):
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
    game = make_game(event)
    games = make_knockout(game)
    singer = stage(event)[0]
    _, other = volunteer(event, "Other", ("MEDIA",))
    expected = {
        "JOURNALIST": (True, False, False, False),
        "TRUSTED_WRITER": (True, False, False, False),
        "STAGE": (False, False, True, True),
        "MATCH_STARTER": (False, True, True, True),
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


def test_the_stage_list_fills_itself_from_the_entries(event, boss) -> None:  # noqa: ANN001
    game = make_game(event, "Songs", template_type="JUDGE_RUBRIC")
    group = m.EventCategory.objects.create(module=game, name="Solo")
    asha, bela, chand = make_entries(group, 3)
    queue = f"/api/v1/categories/{group.pk}/calling-queue/"
    phone, meera = volunteer(event, "Meera", ("STAGE",))
    assert phone.post(queue).status_code == 403
    switch(boss[0], meera, ["STAGE"])

    def fill(client: Any) -> tuple[int, int, set[str]]:
        body = client.post(queue).json()
        return body["added"], body["waiting"], {p["registration_id"] for p in body["performances"]}

    everybody = {str(r.pk) for r in (asha, bela, chand)}
    assert fill(phone) == (3, 0, everybody)
    assert fill(phone) == (0, 0, everybody)
    filled = HistoryEntry.objects.filter(action="event.stage_list.filled")
    assert [h.changes for h in filled] == [{"added": 3, "taken_off": 0}]
    # Who took their name off leaves the list, but not once they were on stage.
    m.EventRegistration.objects.filter(pk__in=[bela.pk, chand.pk]).update(status="WITHDRAWN")
    m.PerformanceEntry.objects.filter(registration=chand).update(status="COMPLETED")
    assert fill(phone) == (0, 0, {str(asha.pk), str(chand.pk)})
    # A locked order stays as it is and says who is waiting.
    m.EventCategory.objects.filter(pk=group.pk).update(calling_queue_locked=True)
    make_entries(group, 1)
    added, waiting, listed = fill(phone)
    assert (added, waiting, len(listed)) == (0, 1, 2)


# ---- The marks of the judges (spec 061) ------------------------------------------------------


def test_an_event_admin_types_in_the_marks_of_the_judges(event, boss, owner) -> None:  # noqa: ANN001
    first, second = stage(event, 2)
    game = first.category.module
    m.ActivityModule.objects.filter(pk=game.pk).update(
        live_status="LIVE",
        template_config={"criteria": [{"key": "voice", "label": "Voice", "max_score": 10}]},
    )
    chief, _ = make_admin(event, "Om")
    keeper, meera = volunteer(event, "Meera", ("STAGE",))
    switch(boss[0], meera, ["STAGE"])

    def write(client: Any, entry: m.PerformanceEntry, marks: float, **more: Any) -> Any:
        body = {"criterion_scores": {"voice": marks}, "is_submitted": True, **more}
        return client.put(f"/api/v1/performances/{entry.pk}/judge-score/", body, format="json")

    def place() -> dict[str, Any]:
        board = chief.get(f"/api/v1/festivals/{event.slug}/control/").json()
        return next(p for p in board["places"] if p["category_id"] == str(first.category_id))

    assert place()["takes_marks"] is True
    assert write(keeper, first, 7).status_code == 403  # The stage list gives no marks.
    assert write(chief, first, 7.33).status_code == 200  # The average of three judges.
    first.refresh_from_db()
    assert str(first.computed_total_score) == "7.33"
    # Paper comes late: after the game is over a confirmation is enough, and it is written down.
    m.ActivityModule.objects.filter(pk=game.pk).update(live_status="COMPLETED")
    asked = write(chief, second, 9)
    assert (asked.status_code, asked.json()["code"]) == (409, "activity_not_live_confirm_override")
    assert write(chief, second, 9, override_not_live=True).status_code == 200
    assert HistoryEntry.objects.filter(action="module.not_live_override").exists()
    # Before the event days an event admin has no marks to write.
    m.Festival.objects.filter(pk=event.pk).update(
        start_date=event.start_date + timedelta(days=3), end_date=event.start_date + timedelta(3)
    )
    assert write(chief, first, 8, override_not_live=True).status_code == 403
    assert write(owner[0], first, 8, override_not_live=True).status_code == 200
