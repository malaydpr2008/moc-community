"""The first download of a phone must not ask the database again for every person, entry or game.

A save made meanwhile waits for it, so on match day a slow one holds up every scorer's new phone.
"""

from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    PerformanceEntry,
    RegistrationRequest,
)
from sync_engine import views


def _add_people(category: EventCategory, first: int, count: int) -> None:
    for n in range(first, first + count):
        member = MemberProfile.objects.create(
            full_name=f"Made Up {n}", email=f"p{n}@example.com", is_guest_profile=True
        )
        entry = EventRegistration.objects.create(
            category=category, member=member, status=EventRegistration.Status.REGISTERED
        )
        PerformanceEntry.objects.create(category=category, registration=entry, order_number=n)


def _add_games(festival: Festival, count: int) -> None:
    start = festival.modules.count()
    for n in range(start, start + count):
        game = ActivityModule.objects.create(festival=festival, name=f"Game {n}", slug=f"g{n}")
        for m in range(2):
            group = EventCategory.objects.create(module=game, name=f"Group {m}")
            _add_people(group, 1000 + n * 100 + m * 10, 2)


@pytest.mark.django_db
def test_the_first_download_asks_the_same_number_of_questions() -> None:
    owner = get_user_model().objects.create_user(email="owner@example.com")
    profile, _ = MemberProfile.objects.get_or_create(user=owner, defaults={"full_name": "Owner"})
    RoleAssignment.objects.create(member=profile, role=RoleAssignment.Role.ADMIN)
    festival = Festival.objects.create(
        title="Event",
        slug="event",
        start_date=date(2027, 1, 2),
        end_date=date(2027, 1, 3),
        is_published=True,
    )
    module = ActivityModule.objects.create(festival=festival, name="Songs", slug="songs")
    category = EventCategory.objects.create(module=module, name="Open")
    RegistrationRequest.objects.create(festival=festival, full_name="Made Up", phone="")
    client = APIClient()
    client.force_authenticate(owner)

    def questions() -> int:
        with CaptureQueriesContext(connection) as asked:
            answer = client.get("/api/v1/sync/pull/")
        assert answer.status_code == 200
        return len(asked)

    _add_people(category, 1, 3)
    questions()  # The first call also makes the default groups.
    few = questions()
    _add_people(category, 10, 20)
    assert questions() == few
    _add_games(festival, 6)
    assert questions() == few


@pytest.mark.django_db
@pytest.mark.parametrize("address", ["", "offline-bundle/"])
def test_an_event_with_many_games_asks_the_same_number_of_questions(address: str) -> None:
    festival = Festival.objects.create(
        title="Event", slug="event", start_date=date(2027, 1, 2), is_published=True
    )
    client = APIClient()

    def questions() -> int:
        with CaptureQueriesContext(connection) as asked:
            answer = client.get(f"/api/v1/festivals/event/{address}")
        assert answer.status_code == 200
        return len(asked)

    _add_games(festival, 1)
    few = questions()
    _add_games(festival, 6)
    assert questions() == few


@pytest.mark.django_db
def test_the_numbers_counted_together_are_right() -> None:
    festival = Festival.objects.create(
        title="Event", slug="event", start_date=date(2027, 1, 2), is_published=True
    )
    _add_games(festival, 2)
    game = festival.modules.order_by("name").first()
    assert game is not None
    group = game.categories.order_by("name").first()
    assert group is not None
    entry = group.registrations.first()
    assert entry is not None
    entry.status = EventRegistration.Status.WITHDRAWN
    entry.save(update_fields=["status"])

    games = APIClient().get("/api/v1/festivals/event/").json()["modules"]
    shown = next(g for g in games if g["id"] == str(game.pk))
    assert shown["categories_count"] == 2
    assert shown["registrations_count"] == 3  # Two in each group, one of them withdrawn.
    numbers = {g["id"]: g["registrations_count"] for g in shown["categories"]}
    assert numbers[str(group.pk)] == 1


@pytest.mark.django_db
def test_only_one_first_download_at_a_time() -> None:
    user = get_user_model().objects.create_user(email="member@example.com")
    MemberProfile.objects.get_or_create(user=user, defaults={"full_name": "Made Up"})
    client = APIClient()
    client.force_authenticate(user)
    first = client.get("/api/v1/sync/pull/")
    assert first.status_code == 200

    with views._one_first_download:  # Another phone is downloading everything.
        busy = client.get("/api/v1/sync/pull/")
        assert (busy.status_code, busy.json()["code"]) == (503, "busy")
        # Whoever has it already only asks what is new, and never waits.
        since = {"since": first.json()["next_cursor"]}
        assert client.get("/api/v1/sync/pull/", since).status_code == 200
    assert client.get("/api/v1/sync/pull/").status_code == 200
