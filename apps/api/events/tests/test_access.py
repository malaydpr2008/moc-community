"""Spec 056: a site admin gives and takes every right in one place. Nobody else can."""

from __future__ import annotations

from typing import Any

import pytest
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events import models as m
from events.services.access import RIGHTS
from events.tests.control_client import make_admin, make_event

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


def test_only_a_site_admin(event, owner) -> None:  # noqa: ANN001
    boss, _ = make_admin(event)
    organizer, _ = _person("o@example.test", "Organizer", Role.ORGANIZER)
    _, person = _person("p@example.test", "Person")
    for client in (boss, organizer):
        assert client.get(URL).status_code == 403
        for right, _ in RIGHTS:
            assert switch(client, person, right).status_code == 403
    assert not RoleAssignment.everything.filter(member=person).exists()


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


def test_organizer_is_for_this_event_only(event, owner) -> None:  # noqa: ANN001
    _, person = _person("p@example.test", "Person")
    switch(owner[0], person, "ORGANIZER")
    assert RoleAssignment.objects.get(member=person).scope_festival_id == event.pk
    person.user.refresh_from_db()
    assert not person.user.is_staff


def test_event_admin_with_an_area_and_at_most_so_many(event, owner) -> None:  # noqa: ANN001
    _, person = _person("p@example.test", "Person")
    first = switch(owner[0], person, "EVENT_ADMIN", area="STAGE").json()["rights"]
    assert first == [{"right": "EVENT_ADMIN", "lasting": False, "area": "STAGE"}]
    again = switch(owner[0], person, "EVENT_ADMIN", area="PEOPLE").json()["rights"]
    assert again[0]["area"] == "PEOPLE"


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
    assert "919876500000" not in res.content.decode() and "example.test" not in res.content.decode()
    found = owner[0].get(URL, {"q": "nob"}).json()
    assert [p["name"] for p in found["people"]] == ["Nobody"] and found["waiting"] == []
