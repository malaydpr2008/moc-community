"""Spec 038: "Who are you registering?" Me, my linked child, or somebody else."""

from __future__ import annotations

from datetime import date

import pytest
from rest_framework.test import APIClient

from accounts.models import GuardianLink, MemberProfile, RoleAssignment
from events.models import EventCategory, EventRegistration, Festival, ScheduleBlock, ScheduleTrack
from events.tests.test_registration_release_a import SOLO, _client, _game, _send, fest  # noqa: F401

pytestmark = pytest.mark.django_db


def _child(guardian: MemberProfile, **extra: object) -> MemberProfile:
    child = MemberProfile.objects.create(
        full_name="Rohan Testwala",
        date_of_birth=date(2015, 6, 1),
        phone="9800000555",
        **extra,
    )
    GuardianLink.objects.create(guardian=guardian, child=child)
    return child


def _people(client: APIClient, fest: Festival) -> list[dict]:  # noqa: F811
    res = client.get(f"/api/v1/festivals/{fest.slug}/intake/people/")
    assert res.status_code == 200
    assert res["Cache-Control"] == "private, no-store"
    return res.json()


def test_people_are_me_and_my_children_without_private_details(fest: Festival) -> None:  # noqa: F811
    client, me = _client("Plain Member", village_unit="My Village", phone="9800000444")
    child = _child(me, village_unit="My Village")
    _client("Stranger")
    people = _people(client, fest)
    assert [(p["full_name"], p["is_me"]) for p in people] == [
        ("Plain Member", True),
        ("Rohan Testwala", False),
    ]
    assert "father_or_spouse_name" in people[1]["missing"]
    assert "age" not in people[1]["missing"] and people[1]["age"] in (10, 11)
    text = str(people)
    for private in ("9800000444", "9800000555", "2015", "example"):
        assert private not in text
    assert child.pk != me.pk
    assert APIClient().get(f"/api/v1/festivals/{fest.slug}/intake/people/").status_code in (
        401,
        403,
    )


def test_myself_links_the_entry_to_my_account(fest: Festival) -> None:  # noqa: F811
    client, me = _client("Plain Member", village_unit="My Village")
    cat = _game(fest, "Alpha")[SOLO]
    assert _send(fest, cat, client=client, for_self=True).status_code == 201
    assert EventRegistration.objects.get().member_id == me.pk
    assert _people(client, fest)[0]["entered_category_ids"] == [str(cat.id)]


def test_somebody_else_is_not_linked_to_my_account(fest: Festival) -> None:  # noqa: F811
    client, me = _client("Plain Member", village_unit="My Village")
    cat = _game(fest, "Alpha")[SOLO]
    sent = _send(fest, cat, client=client, full_name="Kiran Testwala", phone="9800000777")
    assert sent.status_code == 201
    entry = EventRegistration.objects.get()
    assert entry.member_id != me.pk
    # Free for "It's me": a card without an account.
    assert entry.member.user_id is None and entry.member.is_guest_profile
    assert _people(client, fest)[0]["entered_category_ids"] == []


def test_a_linked_child_is_entered_on_their_own_card(fest: Festival) -> None:  # noqa: F811
    client, me = _client("Plain Member", village_unit="My Village")
    child = _child(me, village_unit="My Village")
    cat = _game(fest, "Alpha")[SOLO]
    sent = _send(fest, cat, client=client, for_member_id=str(child.pk), full_name="Typed")
    assert sent.json()["status"] == "AUTO_ADDED", sent.content
    assert sent.json()["full_name"] == "Rohan Testwala"
    assert EventRegistration.objects.get().member_id == child.pk
    child.refresh_from_db()
    assert child.father_or_spouse_name  # The missing detail is kept for next time.
    assert child.phone == "9800000555"


def test_nobody_can_enter_a_child_that_is_not_theirs(fest: Festival) -> None:  # noqa: F811
    _, parent = _client("Plain Member", village_unit="My Village")
    child = _child(parent)
    cat = _game(fest, "Alpha")[SOLO]
    stranger, _ = _client("Stranger")
    for client in (stranger, APIClient()):
        sent = _send(fest, cat, client=client, for_member_id=str(child.pk))
        assert (sent.status_code, sent.json()["code"]) == (403, "not_your_person")
    assert not EventRegistration.objects.exists()


def test_the_schedule_is_offered_only_when_it_is_filled_in(fest: Festival) -> None:  # noqa: F811
    url = f"/api/v1/festivals/{fest.slug}/sections/"
    track = ScheduleTrack.objects.create(festival=fest, title="Court 1")
    assert APIClient().get(url).json()["schedule"] is False
    ScheduleBlock.objects.create(track=track, title="First match")
    assert APIClient().get(url).json()["schedule"] is True


def test_visitors_hear_only_of_groups_that_are_played(fest: Festival) -> None:  # noqa: F811
    cat = _game(fest, "Alpha")[SOLO]
    EventCategory.objects.create(module=cat.module, name="Closed one", registration_open=False)
    module = APIClient().get(f"/api/v1/festivals/{fest.slug}/").json()["modules"][0]
    assert module["open_categories_count"] == module["categories_count"] - 1
    assert module["only_open_category"] == {
        "name": cat.name,
        "name_hi": cat.name_hi,
        "entry_type": cat.entry_type,
    }

    EventCategory.objects.create(module=cat.module, name="Second open one")
    module = APIClient().get(f"/api/v1/festivals/{fest.slug}/").json()["modules"][0]
    assert module["open_categories_count"] == 2
    assert module["only_open_category"] is None


def test_only_staff_can_try_the_form_of_an_unpublished_event(fest: Festival) -> None:  # noqa: F811
    Festival.objects.filter(pk=fest.pk).update(is_published=False)
    cat = _game(fest, "Alpha")[SOLO]
    base = f"/api/v1/festivals/{fest.slug}/intake"
    member, _ = _client("Plain Member", village_unit="My Village")
    for client in (APIClient(), member):
        assert client.get(f"{base}/options/").status_code == 404
        assert _send(fest, cat, client=client).status_code == 404
        assert client.get(f"{base}/status/REG-ABCDEF/").status_code == 404
    assert member.get(f"{base}/people/").status_code == 404
    assert not EventRegistration.objects.exists()

    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER, village_unit="My Village")
    options = staff.get(f"{base}/options/")
    assert options.status_code == 200
    assert options.json()["modules"][0]["intake_state"] == "OPEN"
    assert _send(fest, cat, client=staff, for_self=True).status_code == 201
    assert EventRegistration.objects.count() == 1
