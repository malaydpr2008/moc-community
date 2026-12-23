"""Spec 056, story 7: the code of a match. Scan, sign in, ask; an admin allows it."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from accounts.models import RoleAssignment
from accounts.tests.test_member_register import _person
from events import models as m
from events.tests.control_client import make_admin, make_event, make_game, make_knockout
from events.tests.test_scoring_jobs import BASE, give, open_jobs

pytestmark = pytest.mark.django_db


@pytest.fixture
def event() -> m.Festival:
    return make_event(0)


@pytest.fixture
def match(event: m.Festival) -> m.Match:
    return make_knockout(make_game(event))["one"]


def url(match: m.Match) -> str:
    return f"/api/v1/scoring/{match.pk}/"


def state(client: APIClient, match: m.Match) -> str:
    return client.get(url(match)).json()["state"]


def test_from_the_scan_to_the_match(event, match) -> None:  # noqa: ANN001
    boss, _ = make_admin(event)
    phone, asha = _person("asha@example.test", "Asha")
    assert state(phone, match) == "FREE"
    assert phone.post(url(match)).json()["state"] == "ASKED"
    assert phone.post(url(match)).json()["state"] == "ASKED"  # A second tap changes nothing.
    row = m.VolunteerRequest.objects.get(member=asha)
    assert (row.tasks, row.status, row.approved_tasks) == (["SCORER"], "WAITING", [])
    assert not RoleAssignment.everything.filter(member=asha).exists()  # Asking gives no right.

    people = boss.get(f"{BASE}{match.pk}/").json()["people"]
    assert [(p["name"], p["asked"]) for p in people] == [("Asha", True)]
    assert give(boss, match, asha).status_code == 200
    assert state(phone, match) == "YOURS"
    assert [r.member_id for r in open_jobs(match)] == [asha.pk]


def test_a_visitor_sees_the_match_but_cannot_ask(event, match) -> None:  # noqa: ANN001
    visitor = APIClient()
    body = visitor.get(url(match)).json()
    assert (body["event"], body["state"], body["is_match"]) == ("fair", "FREE", True)
    assert body["side_a"] == match.side_a_name
    assert visitor.post(url(match)).status_code in (401, 403)
    assert not m.ScoringRequest.objects.exists()


def test_nobody_reads_who_has_the_match(event, match) -> None:  # noqa: ANN001
    boss, _ = make_admin(event)
    phone, asha = _person("asha@example.test", "Ashalata")
    phone.post(url(match))
    give(boss, match, asha)
    other, late = _person("late@example.test", "Late")
    for client in (other, APIClient()):
        answer = client.get(url(match))
        assert answer.json()["state"] == "TAKEN"
        assert "Ashalata" not in answer.content.decode()
        assert "no-store" in answer["Cache-Control"]
    assert other.post(url(match)).json()["state"] == "TAKEN"
    assert not m.ScoringRequest.objects.filter(member=late).exists()


def test_the_other_offers_stay(event, match) -> None:  # noqa: ANN001
    phone, asha = _person("asha@example.test", "Asha")
    m.VolunteerRequest.objects.create(
        festival=event,
        member=asha,
        tasks=["MEDIA"],
        approved_tasks=["MEDIA"],
        status="APPROVED",
        asked_at=event.created_at,
    )
    phone.post(url(match))
    row = m.VolunteerRequest.objects.get(member=asha)
    assert set(row.tasks) == {"MEDIA", "SCORER"}
    assert row.approved_tasks == ["MEDIA"]


def test_the_code_counts_when_no_more_scorers_are_looked_for(event, match) -> None:  # noqa: ANN001
    m.Festival.objects.filter(pk=event.pk).update(volunteer_tasks_off=["SCORER"])
    phone, _ = _person("asha@example.test", "Asha")
    assert phone.post(url(match)).json()["state"] == "ASKED"


def test_who_was_told_no_stays_out(event, match) -> None:  # noqa: ANN001
    phone, asha = _person("asha@example.test", "Asha")
    m.VolunteerRequest.objects.create(
        festival=event,
        member=asha,
        tasks=["SCORER"],
        status="DECLINED",
        asked_at=event.created_at,
    )
    answer = phone.post(url(match))
    assert (answer.status_code, answer.json()["code"]) == (409, "already_answered")
    assert not m.ScoringRequest.objects.exists()


def test_a_match_that_is_over(event, match) -> None:  # noqa: ANN001
    m.Match.objects.filter(pk=match.pk).update(status="COMPLETED")
    phone, asha = _person("asha@example.test", "Asha")
    assert phone.post(url(match)).json()["state"] == "OVER"
    assert not m.VolunteerRequest.objects.filter(member=asha).exists()


def test_a_hidden_event_stays_hidden_but_practice_opens(event, match) -> None:  # noqa: ANN001
    phone, _ = _person("asha@example.test", "Asha")
    m.Festival.objects.filter(pk=event.pk).update(is_published=False)
    assert phone.get(url(match)).status_code == 404
    assert phone.post(url(match)).status_code == 404
    m.Festival.objects.filter(pk=event.pk).update(is_practice=True)
    assert phone.get(url(match)).json()["practice"] is True
    assert phone.post(url(match)).json()["state"] == "ASKED"


def test_an_unknown_code(event) -> None:  # noqa: ANN001
    assert APIClient().get(f"/api/v1/scoring/{event.pk}/").status_code == 404


def test_the_code_of_a_race(event) -> None:  # noqa: ANN001
    race = m.EventCategory.objects.create(
        module=make_game(event, "Running game"), name="Women", format="DIRECT_PODIUM"
    )
    phone, _ = _person("asha@example.test", "Asha")
    body = phone.post(f"/api/v1/scoring/{race.pk}/").json()
    assert (body["is_match"], body["place"], body["state"]) == (False, "Women", "ASKED")
