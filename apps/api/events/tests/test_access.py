"""A site admin gives and takes every right in one place; event admins only those of volunteers."""

from __future__ import annotations

from datetime import datetime
from importlib import import_module
from typing import Any

import pytest
from django.apps import apps
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events import models as m
from events.permissions import can_judge_module
from events.services.access import FOR_VOLUNTEERS, RIGHTS
from events.services.event_days import event_days
from events.tests.control_client import make_admin, make_event, make_game

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role
URL = "/api/v1/festivals/fair/access/"


@pytest.fixture
def event() -> m.Festival:
    return make_event(0)


@pytest.fixture
def owner() -> Any:
    return _person("owner@example.test", "The owner", Role.ADMIN)


def switch(client: Any, person: Any, right: str, on: bool = True, **more: Any) -> Any:
    return client.post(f"{URL}{person.pk}/", {"right": right, "on": on, **more}, format="json")


def rights(res: Any) -> list[str]:
    assert res.status_code == 200, res.content
    return [r["right"] for r in res.json()["rights"]]


def judged(event: m.Festival, name: str = "Songs") -> m.ActivityModule:
    return make_game(event, name, template_type="JUDGE_RUBRIC")


def codes(res: Any) -> tuple[int, str]:
    return res.status_code, res.json().get("code", "")


def test_event_admins_and_organizers_give_only_what_volunteers_need(event, owner) -> None:  # noqa: ANN001
    boss = make_admin(event)
    organizer = _person("o@example.test", "Organizer", Role.ORGANIZER)
    _, person = _person("p@example.test", "Person")
    for client, me in (boss, organizer):
        assert client.get(URL).json()["may_give"] == list(FOR_VOLUNTEERS)
        for right, _ in RIGHTS:
            if right in FOR_VOLUNTEERS:
                assert right in rights(switch(client, person, right))
                assert right not in rights(switch(client, person, right, on=False))
                assert codes(switch(client, me, right)) == (403, "not_yourself")
            else:
                assert codes(switch(client, person, right)) == (403, "only_owner")
                assert codes(switch(client, person, right, on=False)) == (403, "only_owner")
    assert not RoleAssignment.everything.filter(member=person).exists()
    # They do not see who runs the site.
    names = [p["name"] for p in boss[0].get(URL).json()["people"]]
    assert boss[1].full_name in names and "The owner" not in names
    found = boss[0].get(URL, {"q": "The owner"}).json()["people"]
    assert found[0]["rights"] == []


def test_nobody_else_sees_or_gives_anything(event, owner) -> None:  # noqa: ANN001
    _, person = _person("p@example.test", "Person")
    helper, helps = _person("h@example.test", "Helper")
    for right in FOR_VOLUNTEERS:
        switch(owner[0], helps, right)
    for client in (helper, APIClient()):
        assert client.get(URL).status_code in (401, 403)
        assert switch(client, person, "STAGE").status_code in (401, 403)
    assert not RoleAssignment.everything.filter(member=person).exists()


def test_a_judge_of_some_games_or_of_all_until_the_event_ends(event, owner) -> None:  # noqa: ANN001
    boss, _ = make_admin(event)
    songs, dance = judged(event), judged(event, "Dance")
    sport = make_game(event)
    _, person = _person("p@example.test", "Person")

    def games_of(res: Any) -> list[str]:
        return next(r["games"] for r in res.json()["rights"] if r["right"] == "JUDGE")

    assert [g["name"] for g in boss.get(URL).json()["games"]] == ["Dance", "Songs"]
    assert games_of(switch(boss, person, "JUDGE", games=[str(songs.pk)])) == [str(songs.pk)]
    assert can_judge_module(person, songs) and not can_judge_module(person, dance)
    # Marks are waited for from every judge of a game, so an old game must not stay.
    assert games_of(switch(boss, person, "JUDGE", games=[str(dance.pk)])) == [str(dance.pk)]
    assert not can_judge_module(person, songs)
    assert games_of(switch(boss, person, "JUDGE")) == []
    row = RoleAssignment.everything.get(member=person)
    assert (row.scope_festival_id, row.half_day) == (event.pk, "ALL") and row.ends_at is not None
    assert codes(switch(boss, person, "JUDGE", games=[str(sport.pk)]))[1] == "bad_task"
    # What a site admin gave without an end is theirs to take away.
    RoleAssignment.everything.filter(pk=row.pk).update(ends_at=None, half_day="")
    assert codes(switch(boss, person, "JUDGE", on=False)) == (403, "only_owner")
    assert "JUDGE" not in rights(switch(owner[0], person, "JUDGE", on=False))
    assert HistoryEntry.objects.filter(action="task.give", target_id=str(person.pk)).count() == 3


def test_an_editor_of_before_is_written_down_and_loses_only_the_role(event) -> None:  # noqa: ANN001
    _, person = _person("p@example.test", "Person")
    RoleAssignment.everything.create(member=person, role="EDITOR", scope_festival_id=event.pk)
    import_module("accounts.migrations.0018_no_editor").remove(apps, None)
    assert not RoleAssignment.everything.filter(member=person).exists()
    entry = HistoryEntry.objects.get(action="role.remove", target_id=str(person.pk))
    assert entry.changes == {"role": "EDITOR", "event": str(event.pk)}
    assert MemberProfile.objects.filter(pk=person.pk, deleted_at=None).exists()


def test_every_right_goes_on_and_off_and_is_written_down(event, owner) -> None:  # noqa: ANN001
    _, person = _person("p@example.test", "Person")
    for right, _ in RIGHTS:
        assert right in rights(switch(owner[0], person, right))
        # A second tap of the same changes nothing.
        before = RoleAssignment.everything.filter(member=person).count()
        assert right in rights(switch(owner[0], person, right))
        assert RoleAssignment.everything.filter(member=person).count() == before
        assert right not in rights(switch(owner[0], person, right, on=False))
        RoleAssignment.everything.filter(member=person).delete()
    assert HistoryEntry.objects.filter(target_id=str(person.pk)).count() >= 2 * len(RIGHTS)


def test_an_organizer_is_named_but_not_given_here(event, owner) -> None:  # noqa: ANN001
    _, person = _person("p@example.test", "Person", Role.ORGANIZER)
    assert switch(owner[0], person, "ORGANIZER").status_code == 400
    listed = owner[0].get(URL).json()["people"]
    assert next(p["others"] for p in listed if p["name"] == "Person") == ["ORGANIZER"]


def test_event_admin_with_an_area_and_at_most_so_many(event, owner) -> None:  # noqa: ANN001
    _, person = _person("p@example.test", "Person")
    first = switch(owner[0], person, "EVENT_ADMIN", area="STAGE").json()["rights"]
    held = {"right": "EVENT_ADMIN", "lasting": False, "area": "STAGE", "games": []}
    assert first == [{**held, "begins_at": None}]
    again = switch(owner[0], person, "EVENT_ADMIN", area="PEOPLE").json()["rights"]
    assert again[0]["area"] == "PEOPLE"


def test_a_role_given_early_says_when_it_begins(owner) -> None:  # noqa: ANN001
    event = make_event(20)
    judged(event)
    client, person = _person("p@example.test", "Person")
    for right in ("EVENT_ADMIN", "JUDGE"):
        held = switch(owner[0], person, right).json()["rights"]
        begins = next(r["begins_at"] for r in held if r["right"] == right)
        assert datetime.fromisoformat(begins) == event_days(event).prepare_from
    # What a site admin gives for every event is there at once.
    held = switch(owner[0], person, "STAGE").json()["rights"]
    assert next(r["begins_at"] for r in held if r["right"] == "STAGE") is None
    assert client.get(URL).status_code == 403


def test_what_is_refused(event, owner) -> None:  # noqa: ANN001
    guest = MemberProfile.objects.create(full_name="Never signed in")
    assert switch(owner[0], guest, "STAGE").json()["code"] == "must_sign_in_first"
    assert switch(owner[0], owner[1], "ADMIN", on=False).json()["code"] == "not_yourself"
    assert RoleAssignment.objects.filter(member=owner[1], role=Role.ADMIN).exists()
    assert switch(owner[0], guest, "SCORER").status_code == 400


def test_the_list_has_who_waits_and_who_has_rights(event, owner) -> None:  # noqa: ANN001
    _, asks = _person("a@example.test", "Asha")
    _, scores = _person("s@example.test", "Sita")
    _, helps = _person("h@example.test", "Hari")
    _person("n@example.test", "Nobody")
    MemberProfile.objects.filter(pk=asks.pk).update(phone="+919876500000")
    now = timezone.now()
    for person, tasks in ((asks, ["MEDIA", "SCORER"]), (scores, ["SCORER"])):
        m.VolunteerRequest.objects.create(festival=event, member=person, tasks=tasks, asked_at=now)
    switch(owner[0], helps, "STAGE")
    res = owner[0].get(URL)
    body = res.json()
    # Who only wants to score is answered match by match.
    assert [(p["name"], p["wants"]) for p in body["waiting"]] == [("Asha", ["MEDIA"])]
    assert [p["name"] for p in body["people"]] == ["Hari", "The owner"]
    m.VolunteerRequest.objects.filter(member=scores).update(
        status="APPROVED", approved_tasks=["SCORER"]
    )
    team = owner[0].get(URL).json()["people"]
    assert [(p["name"], p["in_team"]) for p in team if p["name"] == "Sita"] == [("Sita", True)]
    assert "919876500000" not in res.content.decode() and "example.test" not in res.content.decode()
    found = owner[0].get(URL, {"q": "nob"}).json()
    assert [p["name"] for p in found["people"]] == ["Nobody"] and found["waiting"] == []
