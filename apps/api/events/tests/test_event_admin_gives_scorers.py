"""Spec 071: event admins give scorer jobs at once, and start no game before the event days."""

from __future__ import annotations

from datetime import timedelta
from importlib import import_module

import pytest
from django.apps import apps
from django.utils import timezone

from accounts.models import RoleAssignment
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events.permissions import event_admin_phase, scores_item
from events.services.event_admins import did, stop, team
from events.tests.control_client import act, make_admin, make_event, make_game, make_knockout

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role


def test_weeks_before_the_event_they_find_anybody_and_give_a_match() -> None:
    event = make_event(20)
    match = make_knockout(make_game(event))["one"]
    client, _ = make_admin(event)
    _, ravi = _person("ravi@example.test", "Ravi Testwala")
    found = client.get(f"/api/v1/festivals/{event.slug}/access/?q=ravi")
    assert [p["name"] for p in found.json()["people"]] == ["Ravi Testwala"]
    assert "ravi@example.test" not in found.content.decode()
    given = client.post(
        f"/api/v1/festivals/{event.slug}/scoring/{match.pk}/",
        {"member_id": str(ravi.pk), "instead_of": None, "appoint": True},
        format="json",
    )
    assert given.status_code == 200
    assert scores_item(ravi, match.pk)
    # Nobody makes the event live by a tap before its first day.
    assert "not_yet" in str(act(client, "START", match))
    match.refresh_from_db()
    assert match.status == "SCHEDULED"


def test_those_who_were_chosen_before_begin_too_and_a_stop_still_holds() -> None:
    event = make_event(20)
    _, kavya = make_admin(event)
    owner = _person("owner@example.test", "Owner", Role.ADMIN)[1]
    team(event).update(starts_at=timezone.now() + timedelta(days=15))
    assert event_admin_phase(kavya, event.pk) == ""
    begin = import_module("accounts.migrations.0021_event_admins_begin_at_once").begin
    begin(apps, None)
    assert event_admin_phase(kavya, event.pk) == "PREPARE"
    stop(event, True, owner)
    begin(apps, None)
    assert event_admin_phase(kavya, event.pk) == ""


def test_what_they_did_begins_when_they_were_chosen() -> None:
    event = make_event(20)
    _, kavya = make_admin(event)
    old = HistoryEntry.objects.create(action="a.b", target_type="x", target_id="1", actor=kavya)
    new = HistoryEntry.objects.create(action="a.c", target_type="x", target_id="1", actor=kavya)
    chosen = team(event).get().created_at
    HistoryEntry.objects.filter(pk=old.pk).update(created_at=chosen - timedelta(days=1))
    assert [r.pk for r in did(event)] == [new.pk]
