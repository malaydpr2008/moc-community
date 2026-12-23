"""The first download of a phone must not ask the database again for every person or entry.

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


def _add_people(category: EventCategory, first: int, count: int) -> None:
    for n in range(first, first + count):
        member = MemberProfile.objects.create(
            full_name=f"Made Up {n}", email=f"p{n}@example.com", is_guest_profile=True
        )
        entry = EventRegistration.objects.create(
            category=category, member=member, status=EventRegistration.Status.REGISTERED
        )
        PerformanceEntry.objects.create(category=category, registration=entry, order_number=n)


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
