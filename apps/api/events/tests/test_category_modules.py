"""Spec 022 US1: modular category building blocks & one-step combination builder tests."""

from __future__ import annotations

from datetime import date

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from events.models import ActivityModule, CategoryModule, EventCategory, Festival
from events.services import eligibility

pytestmark = pytest.mark.django_db
User = get_user_model()


def _client_with_role(email: str, role: str | None = None, festival: Festival | None = None):
    user = User.objects.create_user(email=email, password="pw")
    profile, _ = MemberProfile.objects.get_or_create(
        user=user, defaults={"full_name": email.split("@")[0]}
    )
    if role:
        RoleAssignment.objects.create(
            member=profile,
            role=role,
            scope_festival_id=festival.id if festival else None,
        )
    client = APIClient()
    client.force_authenticate(user=user)
    return client, profile


def test_starter_category_modules_seeded_and_filterable():
    client = APIClient()
    res = client.get("/api/v1/library/category-modules/")
    assert res.status_code == 200
    all_mods = res.json()
    assert len(all_mods) >= 10
    assert {m["dimension"] for m in all_mods} == {"FORMAT", "GROUP", "AGE_TIER"}

    fmt_res = client.get("/api/v1/library/category-modules/?dimension=FORMAT")
    assert fmt_res.status_code == 200
    assert all(m["dimension"] == "FORMAT" for m in fmt_res.json())


def test_admin_crud_and_in_use_delete_guard():
    admin, _ = _client_with_role("admin@example.com", RoleAssignment.Role.ADMIN)
    member, _ = _client_with_role("member@example.com")

    # Non-admin refused
    r = member.post(
        "/api/v1/library/category-modules/",
        {"dimension": "AGE_TIER", "name": "30+", "name_hi": "30+", "age_min": 30},
        format="json",
    )
    assert r.status_code == 403

    # Bad ages refused
    r = admin.post(
        "/api/v1/library/category-modules/",
        {"dimension": "AGE_TIER", "name": "Bad", "age_min": 40, "age_max": 20},
        format="json",
    )
    assert r.status_code == 400
    assert r.json()["detail"] == "bad_ages"

    # Format without entry_type refused
    r = admin.post(
        "/api/v1/library/category-modules/",
        {"dimension": "FORMAT", "name": "Trio"},
        format="json",
    )
    assert r.status_code == 400
    assert r.json()["detail"] == "entry_type_needed"

    # Valid custom module
    r = admin.post(
        "/api/v1/library/category-modules/",
        {
            "dimension": "AGE_TIER",
            "name": "Senior 35+",
            "name_hi": "35 वर्ष से ऊपर",
            "age_min": 35,
        },
        format="json",
    )
    assert r.status_code == 201
    mod_id = r.json()["id"]

    # Starter endpoint is idempotent
    s1 = admin.post("/api/v1/library/starter/")
    assert s1.status_code == 200
    assert s1.json()["category_modules"] == 0

    # Unused module can be deleted
    d = admin.delete(f"/api/v1/library/category-modules/{mod_id}/")
    assert d.status_code == 204


def test_combine_categories_dedupes_snapshots_and_protects_used_modules():
    admin, _ = _client_with_role("admin@example.com", RoleAssignment.Role.ADMIN)
    fest = Festival.objects.create(
        title="Annual Meet",
        start_date=date(2027, 1, 2),
        is_published=True,
    )
    module = ActivityModule.objects.create(
        festival=fest,
        name="Shuttle",
        name_hi="शटल",
        template_type=ActivityModule.TemplateType.SETS_POINTS,
    )

    singles = CategoryModule.objects.get(dimension="FORMAT", slug="singles")
    doubles = CategoryModule.objects.get(dimension="FORMAT", slug="doubles")
    men = CategoryModule.objects.get(dimension="GROUP", slug="men")
    women = CategoryModule.objects.get(dimension="GROUP", slug="women")
    all_ages = CategoryModule.objects.get(dimension="AGE_TIER", slug="all-ages")
    u16 = CategoryModule.objects.get(dimension="AGE_TIER", slug="under-16")

    # Combine 4 combos: Men Singles, Women Singles, Men Doubles, Under-16 Women Singles
    payload = {
        "combinations": [
            {
                "format_id": str(singles.id),
                "group_id": str(men.id),
                "age_tier_id": str(all_ages.id),
            },
            {
                "format_id": str(singles.id),
                "group_id": str(women.id),
                "age_tier_id": str(all_ages.id),
            },
            {
                "format_id": str(doubles.id),
                "group_id": str(men.id),
                "age_tier_id": str(all_ages.id),
            },
            {"format_id": str(singles.id), "group_id": str(women.id), "age_tier_id": str(u16.id)},
        ]
    }
    res = admin.post(
        f"/api/v1/modules/{module.id}/combine-categories/",
        payload,
        format="json",
    )
    assert res.status_code == 200
    body = res.json()
    assert len(body["created"]) == 4
    assert body["skipped"] == 0

    names = [c["name"] for c in body["created"]]
    # Neutral "All Ages" omitted when combined with other parts
    assert "Men Singles" in names
    assert "Women Singles" in names
    assert "Men Doubles" in names
    assert "Under 16 Women Singles" in names

    doubles_cat = EventCategory.objects.get(module=module, name="Men Doubles")
    assert doubles_cat.entry_type == EventCategory.EntryType.DOUBLES
    assert doubles_cat.gender_filter == "MALE"

    u16_cat = EventCategory.objects.get(module=module, name="Under 16 Women Singles")
    assert u16_cat.age_max == 15
    assert u16_cat.gender_filter == "FEMALE"

    # Re-running the same combinations skips all 4 without duplicates
    res2 = admin.post(
        f"/api/v1/modules/{module.id}/combine-categories/",
        payload,
        format="json",
    )
    assert res2.status_code == 200
    assert res2.json()["created"] == []
    assert res2.json()["skipped"] == 4

    # Used module cannot be deleted -> 409 {"detail": "in_use"}
    del_res = admin.delete(f"/api/v1/library/category-modules/{u16.id}/")
    assert del_res.status_code == 409
    assert del_res.json()["detail"] == "in_use"

    # Snapshot isolation: editing library module later does NOT alter existing event category
    patch_res = admin.patch(
        f"/api/v1/library/category-modules/{u16.id}/",
        {"name": "Under 17", "age_max": 16, "active": False},
        format="json",
    )
    assert patch_res.status_code == 200
    u16_cat.refresh_from_db()
    assert u16_cat.name == "Under 16 Women Singles"
    assert u16_cat.age_max == 15

    # Eligibility uses the snapshotted age_max (15) & gender (FEMALE)
    girl_14 = MemberProfile.objects.create(
        full_name="Asha", gender=MemberProfile.Gender.FEMALE, date_of_birth=date(2012, 6, 1)
    )
    girl_16 = MemberProfile.objects.create(
        full_name="Neha", gender=MemberProfile.Gender.FEMALE, date_of_birth=date(2010, 6, 1)
    )
    boy_14 = MemberProfile.objects.create(
        full_name="Rohan", gender=MemberProfile.Gender.MALE, date_of_birth=date(2012, 6, 1)
    )
    assert eligibility.fits(girl_14, u16_cat).ok
    assert "age" in eligibility.fits(girl_16, u16_cat).problems
    assert "gender" in eligibility.fits(boy_14, u16_cat).problems
