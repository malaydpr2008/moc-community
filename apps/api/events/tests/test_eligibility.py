"""Spec 011 Part B: who can join a group (T007-T010)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.roles import assign_role
from events.models import (
    ActivityModule,
    Division,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
)
from events.services.eligibility import fits
from events.tests.test_templates_and_fixtures import _make_member

DAY = date(2027, 1, 2)


def _client(user) -> APIClient:  # noqa: ANN001
    c = APIClient()
    c.force_authenticate(user=user)
    return c


def _group(division: Division | None = None, **kw) -> EventCategory:  # noqa: ANN003
    fest = Festival.objects.create(
        title="Meet",
        is_published=True,
        start_date=DAY,
        who_can_join=Festival.WhoCanJoin.MEMBERS,
    )
    mod = ActivityModule.objects.create(festival=fest, name="Race")
    return EventCategory.objects.create(module=mod, name="G", division=division, **kw)


def _member(email: str, dob: date | None = None, gender: str = "") -> tuple:
    user, profile = _make_member(email, email.split("@")[0])
    profile.date_of_birth = dob
    profile.gender = gender
    profile.save()
    return user, profile


@pytest.mark.django_db
def test_ladies_35_plus_counts_age_on_the_event_day():
    """US2 independent test: a woman aged 40 joins; a man and a woman aged 30 cannot."""
    ladies = Division.objects.create(
        name="Ladies 35+", slug="ladies-35", age_min=35, gender="FEMALE"
    )
    group = _group(ladies)
    url = f"/api/v1/categories/{group.id}/registrations/"

    woman40, _ = _member("w40@samaj.test", date(1986, 6, 1), "FEMALE")
    assert _client(woman40).get(f"/api/v1/categories/{group.id}/join/").json()["state"] == "open"
    assert _client(woman40).post(url, {}, format="json").status_code == 201

    man, _ = _member("man@samaj.test", date(1980, 1, 1), "MALE")
    res = _client(man).post(url, {}, format="json")
    assert res.status_code == 400
    assert res.json() == {"detail": "not_fit", "problems": ["gender"]}

    woman30, _ = _member("w30@samaj.test", date(1996, 1, 1), "FEMALE")
    check = _client(woman30).get(f"/api/v1/categories/{group.id}/join/").json()
    assert check["state"] == "not_fit" and check["problems"] == ["age"]

    # 35 on the event's first day (born 2 January 1992) fits; a day younger does not.
    _, on_day = _member("d1@samaj.test", date(1992, 1, 2), "FEMALE")
    _, day_late = _member("d2@samaj.test", date(1992, 1, 3), "FEMALE")
    assert fits(on_day, group).ok and not fits(day_late, group).ok


@pytest.mark.django_db
def test_age_not_known_may_join_with_a_note():
    """Acceptance 1: a member without a date of birth may join an age group."""
    u16 = Division.objects.create(name="Under 16", slug="u16x", age_max=15)
    group = _group(u16)
    user, _ = _member("nodob@samaj.test")
    check = _client(user).get(f"/api/v1/categories/{group.id}/join/").json()
    assert check["state"] == "open" and check["unknown"] == ["age"]
    assert (
        _client(user).post(f"/api/v1/categories/{group.id}/registrations/", {}).status_code == 201
    )
    again = _client(user).get(f"/api/v1/categories/{group.id}/join/").json()
    assert again["state"] == "joined" and again["can_withdraw"] is True


@pytest.mark.django_db
def test_staff_entries_only_warn():
    """Acceptance 2: staff may enter someone who does not fit; Enter many says how many."""
    u12 = Division.objects.create(name="Under 12", slug="u12x", age_max=11)
    group = _group(u12)
    org, org_profile = _make_member("org@samaj.test", "Org")
    assign_role(
        org_profile, RoleAssignment.Role.ORGANIZER, scope_festival_id=group.module.festival_id
    )
    _, adult = _member("adult@samaj.test", date(1990, 1, 1))
    _, kid = _member("kid@samaj.test", date(2018, 1, 1))
    res = _client(org).post(
        f"/api/v1/categories/{group.id}/registrations/bulk/",
        {"member_ids": [str(adult.pk), str(kid.pk)]},
        format="json",
    )
    assert res.json() == {"added": 2, "misfits": 1, "already": 0, "skipped": 0}


@pytest.mark.django_db
def test_entries_open_and_close_and_staff_only():
    group = _group()
    fest = group.module.festival
    user, _ = _member("m@samaj.test")
    c = _client(user)
    url = f"/api/v1/categories/{group.id}/registrations/"

    fest.entries_open_at = timezone.now() + timedelta(days=1)
    fest.save()
    assert c.post(url, {}).json()["detail"] == "not_yet"
    fest.entries_open_at = None
    fest.entries_close_at = timezone.now() - timedelta(hours=1)
    fest.save()
    assert c.post(url, {}).json()["detail"] == "closed"
    fest.entries_close_at = None
    fest.who_can_join = Festival.WhoCanJoin.STAFF
    fest.save()
    assert c.get(f"/api/v1/categories/{group.id}/join/").json()["state"] == "staff_only"
    assert c.post(url, {}).status_code == 400
    assert APIClient().get(f"/api/v1/categories/{group.id}/join/").json()["state"] == "staff_only"
    fest.who_can_join = Festival.WhoCanJoin.MEMBERS
    fest.save()
    assert APIClient().get(f"/api/v1/categories/{group.id}/join/").json()["state"] == "sign_in"

    # The close date cannot be before the open date.
    admin, _ = _make_member("a@samaj.test", "Admin", RoleAssignment.Role.ADMIN)
    res = _client(admin).patch(
        f"/api/v1/festivals/{fest.slug}/",
        {"entries_open_at": "2026-12-25T10:00:00Z", "entries_close_at": "2026-12-24T10:00:00Z"},
        format="json",
    )
    assert res.status_code == 400


@pytest.mark.django_db
def test_withdraw_before_the_draw_and_my_entries():
    group = _group()
    user, profile = _member("me@samaj.test")
    c = _client(user)
    reg = c.post(f"/api/v1/categories/{group.id}/registrations/", {}).json()
    mine = c.get("/api/v1/me/entries/").json()
    assert [e["category_id"] for e in mine] == [str(group.id)]
    assert mine[0]["can_withdraw"] is True

    # After the draw a member cannot withdraw themselves.
    other = MemberProfile.objects.create(full_name="Other")
    r2 = EventRegistration.objects.create(category=group, member=other)
    Match.objects.create(
        category=group,
        side_a_registration_id=reg["id"],
        side_b_registration=r2,
    )
    assert c.get("/api/v1/me/entries/").json()[0]["can_withdraw"] is False
    res = c.patch(f"/api/v1/registrations/{reg['id']}/", {"status": "WITHDRAWN"}, format="json")
    assert res.json()["detail"] == "draw_made"

    Match.objects.filter(category=group).delete()
    res = c.patch(f"/api/v1/registrations/{reg['id']}/", {"status": "WITHDRAWN"}, format="json")
    assert res.status_code == 200
    assert c.get("/api/v1/me/entries/").json() == []
    assert profile.event_registrations.get().status == "WITHDRAWN"


@pytest.mark.django_db
def test_old_filters_still_work_without_a_library_group():
    group = _group(age_group_filter="UNDER_16", gender_filter="FEMALE")
    _, girl = _member("g@samaj.test", date(2013, 1, 1), "FEMALE")
    _, boy = _member("b@samaj.test", date(2013, 1, 1), "MALE")
    _, old = _member("o@samaj.test", date(1990, 1, 1), "FEMALE")
    assert fits(girl, group).ok
    assert fits(boy, group).problems == ["gender"]
    assert fits(old, group).problems == ["age"]


@pytest.mark.django_db
def test_a_group_can_pick_a_library_group():
    group = _group()
    admin, _ = _make_member("a@samaj.test", "Admin", RoleAssignment.Role.ADMIN)
    women = Division.objects.get(slug="women")
    res = _client(admin).patch(
        f"/api/v1/categories/{group.id}/", {"division_id": str(women.pk)}, format="json"
    )
    assert res.status_code == 200, res.json()
    assert res.json()["division"]["gender"] == "FEMALE"
    assert res.json()["age_on"] == "2027-01-02"
    group.refresh_from_db()
    assert group.division_id == women.pk
