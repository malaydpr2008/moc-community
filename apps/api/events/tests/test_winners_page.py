"""Spec 011 Part C: the Winners page, medals on profiles, event type on the events list (T013)."""

from __future__ import annotations

import pytest

from accounts.models import RoleAssignment
from events.models import ActivityType, Division, EventCategory, EventType, Festival, Match
from events.tests.test_site_layout import _client, _knockout_with_results, _member, _no_private


def _setup():  # noqa: ANN202
    admin_user, admin_profile = _member(
        "w-admin@samaj.test", "Win Admin", RoleAssignment.Role.ADMIN
    )
    festival = _knockout_with_results(admin_user, admin_profile)
    cat = EventCategory.objects.get(module__festival=festival)
    cat.division = Division.objects.get(slug="open")
    cat.save()
    module = cat.module
    module.activity_type = ActivityType.objects.get(slug="badminton")
    module.save()
    final = Match.objects.get(category=cat, round_number=2)
    return admin_user, festival, final.winner_registration.member


@pytest.mark.django_db
def test_winners_page_lists_published_events_with_filters():
    _, festival, _ = _setup()
    draft = Festival.objects.create(title="Draft", is_published=False)
    res = _client().get("/api/v1/winners/")
    assert res.status_code == 200
    data = res.json()
    assert [w["festival_slug"] for w in data["items"]] == [festival.slug]
    assert draft.slug not in str(data)
    assert data["years"] == [festival.start_date.year]
    assert [a["slug"] for a in data["activities"]] == ["badminton"]
    assert [g["slug"] for g in data["groups"]] == ["open"]
    _no_private(data)

    assert _client().get("/api/v1/winners/?activity=chess").json()["items"] == []
    assert len(_client().get("/api/v1/winners/?activity=badminton&group=open").json()["items"]) == 1
    assert _client().get("/api/v1/winners/?year=1999").json()["items"] == []
    assert _client().get("/api/v1/winners/?year=abc").status_code == 200


@pytest.mark.django_db
def test_medals_show_only_public_fields_to_members():
    _, festival, champion = _setup()
    champion.directory_opt_in = True
    champion.phone = "+919800000001"
    champion.save()
    url = f"/api/v1/members/{champion.pk}/medals/"

    assert _client().get(url).status_code in (401, 403)
    viewer, _ = _member("viewer@samaj.test", "Viewer")
    res = _client(viewer).get(url)
    assert res.status_code == 200
    data = res.json()
    assert set(data) == {"id", "full_name", "avatar_url", "medals"}
    assert [m["rank"] for m in data["medals"]] == [1]
    assert data["medals"][0]["festival_slug"] == festival.slug
    assert "+9198" not in str(data)
    _no_private(data)

    # Not in the directory: hidden from others, but the member sees their own.
    champion.directory_opt_in = False
    champion.save()
    assert _client(viewer).get(url).status_code == 404
    assert _client(champion.user).get(url).status_code == 200


@pytest.mark.django_db
def test_event_type_is_shown_and_set_on_events():
    admin_user, festival, _ = _setup()
    meet = EventType.objects.get(slug="sports-meet")
    res = _client(admin_user).patch(
        f"/api/v1/festivals/{festival.slug}/", {"event_type_id": str(meet.pk)}, format="json"
    )
    assert res.status_code == 200, res.json()
    row = next(f for f in _client().get("/api/v1/festivals/").json() if f["slug"] == festival.slug)
    assert row["event_type"]["slug"] == "sports-meet" and row["event_type"]["icon"]
