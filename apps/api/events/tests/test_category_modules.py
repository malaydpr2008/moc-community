"""Spec 022 US1: modular category building blocks & one-step combination builder tests."""

from __future__ import annotations

from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from events.models import ActivityModule, CategoryModule, EventCategory, Festival
from events.services import category_modules, eligibility
from events.services.library import (
    SUPERSEDED_STARTER_CATEGORY_MODULES,
    sync_starter_category_modules,
)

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
    assert len(all_mods) == 11
    by_dim = {
        dim: {m["slug"] for m in all_mods if m["dimension"] == dim}
        for dim in ("FORMAT", "GROUP", "AGE_TIER")
    }
    assert by_dim == {
        "FORMAT": {"singles", "doubles", "team"},
        "GROUP": {"mix", "men", "women"},
        "AGE_TIER": {"open", "under-18", "45-plus", "60-plus", "75-plus"},
    }
    active_keys = {(m["dimension"], m["slug"]) for m in all_mods}
    assert active_keys.isdisjoint(SUPERSEDED_STARTER_CATEGORY_MODULES)

    groups = {m["slug"]: m for m in all_mods if m["dimension"] == "GROUP"}
    assert groups["mix"]["doubles_name"] == "Mixed"
    assert groups["mix"]["doubles_name_hi"] == "मिश्रित"
    assert groups["men"]["youth_name"] == "Boys"
    assert groups["men"]["youth_name_hi"] == "बालक"
    assert groups["women"]["youth_name"] == "Girls"
    assert groups["women"]["youth_name_hi"] == "बालिकाएँ"

    fmt_res = client.get("/api/v1/library/category-modules/?dimension=FORMAT")
    assert fmt_res.status_code == 200
    assert len(fmt_res.json()) == 3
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
    open_tier = CategoryModule.objects.get(dimension="AGE_TIER", slug="open")
    u18 = CategoryModule.objects.get(dimension="AGE_TIER", slug="under-18")

    # Combine 4 combos: Men Singles, Women Singles, Men Doubles, Girls Under 18 Singles
    payload = {
        "combinations": [
            {
                "format_id": str(singles.id),
                "group_id": str(men.id),
                "age_tier_id": str(open_tier.id),
            },
            {
                "format_id": str(singles.id),
                "group_id": str(women.id),
                "age_tier_id": str(open_tier.id),
            },
            {
                "format_id": str(doubles.id),
                "group_id": str(men.id),
                "age_tier_id": str(open_tier.id),
            },
            {"format_id": str(singles.id), "group_id": str(women.id), "age_tier_id": str(u18.id)},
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
    # Neutral "Open" omitted when combined with other parts; youth label applied for Under 18
    assert "Men Singles" in names
    assert "Women Singles" in names
    assert "Men Doubles" in names
    assert "Girls Under 18 Singles" in names

    doubles_cat = EventCategory.objects.get(module=module, name="Men Doubles")
    assert doubles_cat.entry_type == EventCategory.EntryType.DOUBLES
    assert doubles_cat.gender_filter == "MALE"

    u18_cat = EventCategory.objects.get(module=module, name="Girls Under 18 Singles")
    assert u18_cat.name_hi == "बालिकाएँ 18 वर्ष से कम एकल"
    assert u18_cat.age_max == 17
    assert u18_cat.gender_filter == "FEMALE"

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
    del_res = admin.delete(f"/api/v1/library/category-modules/{u18.id}/")
    assert del_res.status_code == 409
    assert del_res.json()["detail"] == "in_use"

    # Snapshot isolation: editing library module later does NOT alter existing event category
    patch_res = admin.patch(
        f"/api/v1/library/category-modules/{u18.id}/",
        {"name": "Under 19", "age_max": 18, "active": False},
        format="json",
    )
    assert patch_res.status_code == 200
    u18_cat.refresh_from_db()
    assert u18_cat.name == "Girls Under 18 Singles"
    assert u18_cat.age_max == 17

    # Eligibility uses the snapshotted age_max (17) & gender (FEMALE)
    girl_17 = MemberProfile.objects.create(
        full_name="Asha", gender=MemberProfile.Gender.FEMALE, date_of_birth=date(2010, 1, 2)
    )
    girl_18 = MemberProfile.objects.create(
        full_name="Neha", gender=MemberProfile.Gender.FEMALE, date_of_birth=date(2009, 1, 2)
    )
    boy_17 = MemberProfile.objects.create(
        full_name="Rohan", gender=MemberProfile.Gender.MALE, date_of_birth=date(2010, 1, 2)
    )
    assert eligibility.fits(girl_17, u18_cat).ok
    assert "age" in eligibility.fits(girl_18, u18_cat).problems
    assert "gender" in eligibility.fits(boy_17, u18_cat).problems


@pytest.mark.parametrize(
    "label_field",
    ["youth_name", "youth_name_hi", "doubles_name", "doubles_name_hi"],
)
@pytest.mark.parametrize("dimension", ["FORMAT", "AGE_TIER"])
def test_category_module_clean_rejects_override_labels_on_non_group(
    dimension: str, label_field: str
):
    """Spec 025 data-model: youth/doubles label overrides are GROUP-only."""
    kwargs = {
        "dimension": dimension,
        "slug": f"test-{dimension.lower()}-{label_field}",
        "name": "Test",
        "entry_type": "SOLO" if dimension == "FORMAT" else "",
        label_field: "Custom",
    }
    mod = CategoryModule(**kwargs)
    with pytest.raises(ValidationError):
        mod.clean()


def test_category_module_clean_accepts_override_labels_on_group():
    mod = CategoryModule(
        dimension="GROUP",
        slug="custom-group-clean",
        name="Custom",
        name_hi="कस्टम",
        youth_name="Juniors",
        youth_name_hi="किशोर",
        doubles_name="Pair",
        doubles_name_hi="जोड़ी",
    )
    mod.clean()


@pytest.mark.parametrize(
    ("format_slug", "group_slug", "age_slug", "expected_en", "expected_hi"),
    [
        ("singles", "men", "open", "Men Singles", "पुरुष एकल"),
        ("doubles", "women", "open", "Women Doubles", "महिलाएँ युगल"),
        ("doubles", "mix", "open", "Mixed Doubles", "मिश्रित युगल"),
        ("singles", "mix", "open", "Mix Singles", "मिश्रित एकल"),
        ("singles", "men", "under-18", "Boys Under 18 Singles", "बालक 18 वर्ष से कम एकल"),
        (
            "doubles",
            "women",
            "under-18",
            "Girls Under 18 Doubles",
            "बालिकाएँ 18 वर्ष से कम युगल",
        ),
        ("singles", "men", "45-plus", "Men 45+ Singles", "पुरुष 45 वर्ष और ऊपर एकल"),
        ("singles", "women", "60-plus", "Women 60+ Singles", "महिलाएँ 60 वर्ष और ऊपर एकल"),
        ("singles", "mix", "75-plus", "Mix 75+ Singles", "मिश्रित 75 वर्ष और ऊपर एकल"),
        ("team", "mix", "open", "Mix Team", "मिश्रित टीम"),
        (None, None, "open", "Open", "सभी के लिए"),
    ],
)
def test_combine_names_all_starter_combinations_bilingual(
    format_slug: str | None,
    group_slug: str | None,
    age_slug: str | None,
    expected_en: str,
    expected_hi: str,
):
    """Spec 025 US1 / FR-004: [Group] [Age tier] [Play format] auto-naming in EN & HI."""
    fmt_mod = (
        CategoryModule.objects.get(dimension="FORMAT", slug=format_slug) if format_slug else None
    )
    grp_mod = CategoryModule.objects.get(dimension="GROUP", slug=group_slug) if group_slug else None
    age_mod = CategoryModule.objects.get(dimension="AGE_TIER", slug=age_slug) if age_slug else None
    en, hi = category_modules.combine_names(fmt_mod, grp_mod, age_mod)
    assert en == expected_en
    assert hi == expected_hi


def test_combine_names_youth_priority_and_doubles_fallback():
    doubles = CategoryModule.objects.get(dimension="FORMAT", slug="doubles")
    men = CategoryModule.objects.get(dimension="GROUP", slug="men")
    mix = CategoryModule.objects.get(dimension="GROUP", slug="mix")
    u18 = CategoryModule.objects.get(dimension="AGE_TIER", slug="under-18")

    # Men has youth_name ("Boys") -> youth label wins even for Doubles
    assert category_modules.combine_names(doubles, men, u18) == (
        "Boys Under 18 Doubles",
        "बालक 18 वर्ष से कम युगल",
    )
    # Mix has no youth_name -> falls through to doubles_name ("Mixed")
    assert category_modules.combine_names(doubles, mix, u18) == (
        "Mixed Under 18 Doubles",
        "मिश्रित 18 वर्ष से कम युगल",
    )


def test_custom_admin_label_overrides_via_api_and_validation():
    admin, _ = _client_with_role("admin-labels@example.com", RoleAssignment.Role.ADMIN)

    # FORMAT and AGE_TIER reject non-empty youth/doubles overrides via POST
    for dim, extra in (("FORMAT", {"entry_type": "SOLO"}), ("AGE_TIER", {"age_max": 17})):
        r = admin.post(
            "/api/v1/library/category-modules/",
            {"dimension": dim, "name": "Bad Override", "youth_name": "Nope", **extra},
            format="json",
        )
        assert r.status_code == 400
        assert r.json()["detail"] == "bad_fields"

    # PATCH on existing FORMAT rejects non-empty doubles_name
    singles = CategoryModule.objects.get(dimension="FORMAT", slug="singles")
    p_bad = admin.patch(
        f"/api/v1/library/category-modules/{singles.id}/",
        {"doubles_name": "Invalid"},
        format="json",
    )
    assert p_bad.status_code == 400
    assert p_bad.json()["detail"] == "bad_fields"

    # POST GROUP with custom youth/doubles labels succeeds
    r_grp = admin.post(
        "/api/v1/library/category-modules/",
        {
            "dimension": "GROUP",
            "name": "All Members",
            "name_hi": "सभी सदस्य",
            "youth_name": "Juniors",
            "youth_name_hi": "किशोर",
            "doubles_name": "Coed",
            "doubles_name_hi": "सह-युगल",
        },
        format="json",
    )
    assert r_grp.status_code == 201
    grp_data = r_grp.json()
    assert grp_data["youth_name"] == "Juniors"
    assert grp_data["youth_name_hi"] == "किशोर"
    assert grp_data["doubles_name"] == "Coed"
    assert grp_data["doubles_name_hi"] == "सह-युगल"

    grp = CategoryModule.objects.get(pk=grp_data["id"])
    doubles = CategoryModule.objects.get(dimension="FORMAT", slug="doubles")
    u18 = CategoryModule.objects.get(dimension="AGE_TIER", slug="under-18")
    open_tier = CategoryModule.objects.get(dimension="AGE_TIER", slug="open")

    assert category_modules.combine_names(singles, grp, u18) == (
        "Juniors Under 18 Singles",
        "किशोर 18 वर्ष से कम एकल",
    )
    assert category_modules.combine_names(doubles, grp, open_tier) == (
        "Coed Doubles",
        "सह-युगल युगल",
    )

    # PATCH GROUP updates custom labels and reflects in subsequent combine_names()
    p_ok = admin.patch(
        f"/api/v1/library/category-modules/{grp.id}/",
        {"youth_name": "Rising Stars", "doubles_name": "Mixed Pair"},
        format="json",
    )
    assert p_ok.status_code == 200
    grp.refresh_from_db()
    assert category_modules.combine_names(singles, grp, u18)[0] == "Rising Stars Under 18 Singles"
    assert category_modules.combine_names(doubles, grp, open_tier)[0] == "Mixed Pair Doubles"

    # Snapshot isolation: existing EventCategory keeps its saved name after PATCH
    fest = Festival.objects.create(title="Override Fest", start_date=date(2027, 1, 2))
    mod = ActivityModule.objects.create(festival=fest, name="Carrom")
    [cat], _ = category_modules.combine_categories(
        mod, [{"format_id": doubles.id, "group_id": grp.id, "age_tier_id": open_tier.id}]
    )
    assert cat.name == "Mixed Pair Doubles"
    admin.patch(
        f"/api/v1/library/category-modules/{grp.id}/",
        {"doubles_name": "Unified"},
        format="json",
    )
    cat.refresh_from_db()
    assert cat.name == "Mixed Pair Doubles"


def test_sync_starter_category_modules_deactivates_legacy_preserves_custom_and_links():
    """Spec 025 FR-007: deactivate 9 superseded blocks, activate 11, preserve edits & links."""
    # Ensure a legacy superseded row is active and linked to an existing EventCategory
    legacy_mod, _ = CategoryModule.objects.update_or_create(
        dimension="AGE_TIER",
        slug="under-16",
        defaults={"name": "Under 16", "name_hi": "16 वर्ष से कम", "age_max": 15, "active": True},
    )
    legacy_fmt, _ = CategoryModule.objects.update_or_create(
        dimension="FORMAT",
        slug="mixed-doubles",
        defaults={
            "name": "Mixed Doubles",
            "name_hi": "मिश्रित युगल",
            "entry_type": "DOUBLES",
            "active": True,
        },
    )
    for dim, slug in SUPERSEDED_STARTER_CATEGORY_MODULES:
        CategoryModule.objects.update_or_create(
            dimension=dim,
            slug=slug,
            defaults={"name": slug, "name_hi": slug, "active": True},
        )

    fest = Festival.objects.create(title="Legacy Fest", start_date=date(2027, 1, 2))
    activity = ActivityModule.objects.create(festival=fest, name="Badminton")
    existing_cat = EventCategory.objects.create(
        module=activity,
        name="Under 16 Mixed Doubles",
        entry_type=EventCategory.EntryType.DOUBLES,
        age_max=15,
        module_signature="age:under-16|format:mixed-doubles",
    )
    existing_cat.source_modules.set([legacy_mod, legacy_fmt])

    # Customize men (keep custom name + youth_name, blank youth_name_hi) and hide open tier
    men = CategoryModule.objects.get(dimension="GROUP", slug="men")
    men.name = "Gentlemen"
    men.youth_name = "Lads"
    men.youth_name_hi = ""
    men.save()

    mix = CategoryModule.objects.get(dimension="GROUP", slug="mix")
    mix.doubles_name = ""
    mix.doubles_name_hi = ""
    mix.save()

    open_tier = CategoryModule.objects.get(dimension="AGE_TIER", slug="open")
    open_tier.active = False
    open_tier.save()

    created_count = sync_starter_category_modules(reactivate_current=True)
    assert created_count == 0

    # All 9 superseded starter modules are deactivated, never deleted
    for dim, slug in SUPERSEDED_STARTER_CATEGORY_MODULES:
        assert CategoryModule.objects.get(dimension=dim, slug=slug).active is False

    # All 11 clean starter modules are active
    assert CategoryModule.objects.filter(active=True).count() == 11
    open_tier.refresh_from_db()
    assert open_tier.active is True

    # Blank labels filled without overwriting custom edits
    men.refresh_from_db()
    assert men.name == "Gentlemen"
    assert men.youth_name == "Lads"
    assert men.youth_name_hi == "बालक"
    mix.refresh_from_db()
    assert mix.doubles_name == "Mixed"
    assert mix.doubles_name_hi == "मिश्रित"

    # Existing EventCategory and source_modules links are untouched
    existing_cat.refresh_from_db()
    assert set(existing_cat.source_modules.values_list("id", flat=True)) == {
        legacy_mod.id,
        legacy_fmt.id,
    }

    # Re-running is idempotent
    assert sync_starter_category_modules(reactivate_current=True) == 0


def test_combine_categories_dedupes_en_and_hi_names_even_with_signature():
    """Spec 025 T042: skip duplicate EN or HI names even when module_signature differs."""
    fest = Festival.objects.create(title="Name Dedupe Meet", start_date=date(2027, 1, 2))
    mod = ActivityModule.objects.create(festival=fest, name="Badminton")
    singles = CategoryModule.objects.get(dimension="FORMAT", slug="singles")
    doubles = CategoryModule.objects.get(dimension="FORMAT", slug="doubles")
    men = CategoryModule.objects.get(dimension="GROUP", slug="men")
    women = CategoryModule.objects.get(dimension="GROUP", slug="women")
    mix = CategoryModule.objects.get(dimension="GROUP", slug="mix")
    open_tier = CategoryModule.objects.get(dimension="AGE_TIER", slug="open")

    # Pre-existing manual category (no signature) collides on EN or HI independently
    EventCategory.objects.create(
        module=mod,
        name="Special Event",
        name_hi="विशेष श्रेणी",
        entry_type=EventCategory.EntryType.SOLO,
    )

    created, skipped = category_modules.combine_categories(
        mod,
        [
            # Collides on existing EN name (different case/spaces), has valid signature
            {
                "format_id": singles.id,
                "group_id": men.id,
                "age_tier_id": open_tier.id,
                "name": "  special event ",
                "name_hi": "अलग हिंदी नाम",
            },
            # Collides on existing HI name, has unique EN name & valid signature
            {
                "format_id": singles.id,
                "group_id": women.id,
                "age_tier_id": open_tier.id,
                "name": "Completely Different EN",
                "name_hi": "विशेष श्रेणी",
            },
            # First unique batch item succeeds
            {
                "format_id": doubles.id,
                "group_id": men.id,
                "age_tier_id": open_tier.id,
                "name": "Batch Alpha",
                "name_hi": "बैच अल्फा",
            },
            # Collides within same batch on EN name despite different signature
            {
                "format_id": doubles.id,
                "group_id": women.id,
                "age_tier_id": open_tier.id,
                "name": "batch alpha",
                "name_hi": "अलग बैच",
            },
            # Collides within same batch on HI name despite different EN name & signature
            {
                "format_id": doubles.id,
                "group_id": mix.id,
                "age_tier_id": open_tier.id,
                "name": "Batch Beta",
                "name_hi": "बैच अल्फा",
            },
        ],
    )
    assert [c.name for c in created] == ["Batch Alpha"]
    assert skipped == 4


@pytest.mark.parametrize("dimension", ["FORMAT", "GROUP"])
def test_is_default_neutral_rejected_on_non_age_tier(dimension: str):
    """Spec 025 T063: is_default_neutral=True is AGE_TIER-only in clean() and API _clean()."""
    mod = CategoryModule(
        dimension=dimension,
        slug=f"neutral-{dimension.lower()}",
        name="Neutral Bad",
        entry_type="SOLO" if dimension == "FORMAT" else "",
        is_default_neutral=True,
    )
    with pytest.raises(ValidationError) as exc_info:
        mod.clean()
    assert "is_default_neutral" in exc_info.value.message_dict

    admin, _ = _client_with_role(
        f"admin-neutral-{dimension.lower()}@example.com", RoleAssignment.Role.ADMIN
    )
    payload = {
        "dimension": dimension,
        "name": f"Bad Neutral {dimension}",
        "is_default_neutral": True,
        **({"entry_type": "SOLO"} if dimension == "FORMAT" else {}),
    }
    post_res = admin.post("/api/v1/library/category-modules/", payload, format="json")
    assert post_res.status_code == 400
    assert post_res.json()["detail"] == "bad_fields"

    target_slug = "singles" if dimension == "FORMAT" else "men"
    target = CategoryModule.objects.get(dimension=dimension, slug=target_slug)
    patch_res = admin.patch(
        f"/api/v1/library/category-modules/{target.id}/",
        {"is_default_neutral": True},
        format="json",
    )
    assert patch_res.status_code == 400
    assert patch_res.json()["detail"] == "bad_fields"


def test_is_default_neutral_allowed_on_age_tier():
    mod = CategoryModule(
        dimension="AGE_TIER",
        slug="neutral-age-ok",
        name="Neutral Tier",
        is_default_neutral=True,
    )
    mod.clean()


def test_combine_categories_dedupes_cross_column_en_hi_names():
    """Spec 025 T087: catch collisions across name and name_hi columns."""
    fest = Festival.objects.create(title="Cross Column Meet", start_date=date(2027, 1, 2))
    mod = ActivityModule.objects.create(festival=fest, name="Carrom")
    singles = CategoryModule.objects.get(dimension="FORMAT", slug="singles")
    doubles = CategoryModule.objects.get(dimension="FORMAT", slug="doubles")
    men = CategoryModule.objects.get(dimension="GROUP", slug="men")
    women = CategoryModule.objects.get(dimension="GROUP", slug="women")
    mix = CategoryModule.objects.get(dimension="GROUP", slug="mix")
    open_tier = CategoryModule.objects.get(dimension="AGE_TIER", slug="open")

    # Pre-existing category stored Hindi in `name` with blank `name_hi`, and another with `name_hi`.
    EventCategory.objects.create(
        module=mod,
        name="हिंदी श्रेणी",
        name_hi="",
        entry_type=EventCategory.EntryType.SOLO,
    )
    EventCategory.objects.create(
        module=mod,
        name="Existing EN",
        name_hi="ओपन एकल",
        entry_type=EventCategory.EntryType.SOLO,
    )

    created, skipped = category_modules.combine_categories(
        mod,
        [
            # Incoming name_hi collides with existing name
            {
                "format_id": singles.id,
                "group_id": men.id,
                "age_tier_id": open_tier.id,
                "name": "Hindi Category",
                "name_hi": "हिंदी श्रेणी",
            },
            # Incoming name collides with existing name_hi
            {
                "format_id": singles.id,
                "group_id": women.id,
                "age_tier_id": open_tier.id,
                "name": "ओपन एकल",
                "name_hi": "अलग हिंदी",
            },
            # Unique first batch item with Hindi in `name` and blank `name_hi`
            {
                "format_id": doubles.id,
                "group_id": men.id,
                "age_tier_id": open_tier.id,
                "name": "बैच गामा",
                "name_hi": "",
            },
            # Within-batch cross-column collision: incoming name_hi matches batch item's name
            {
                "format_id": doubles.id,
                "group_id": mix.id,
                "age_tier_id": open_tier.id,
                "name": "Batch Gamma",
                "name_hi": "बैच गामा",
            },
        ],
    )
    assert [c.name for c in created] == ["बैच गामा"]
    assert skipped == 3


def test_delete_event_category_guards_and_success():
    from core.models import HistoryEntry
    from events.models import (
        BracketTemplate,
        Draw,
        EventRegistration,
        Match,
        PerformanceEntry,
        RegistrationRequest,
    )

    fest = Festival.objects.create(title="Cleanup Meet", slug="cleanup-meet")
    other_fest = Festival.objects.create(title="Other Meet", slug="other-meet")
    mod = ActivityModule.objects.create(
        festival=fest,
        name="Badminton",
        template_type=ActivityModule.TemplateType.SETS_POINTS,
    )
    cat_empty = EventCategory.objects.create(
        module=mod, name="Mix Singles", entry_type=EventCategory.EntryType.SOLO
    )
    cat_withdrawn = EventCategory.objects.create(
        module=mod, name="Withdrawn Only", entry_type=EventCategory.EntryType.SOLO
    )
    cat_active = EventCategory.objects.create(
        module=mod, name="Men Singles", entry_type=EventCategory.EntryType.SOLO
    )
    cat_draw = EventCategory.objects.create(
        module=mod, name="Locked Draw Cat", entry_type=EventCategory.EntryType.SOLO
    )
    cat_match = EventCategory.objects.create(
        module=mod, name="Match Cat", entry_type=EventCategory.EntryType.SOLO
    )
    cat_perf = EventCategory.objects.create(
        module=mod, name="Perf Cat", entry_type=EventCategory.EntryType.SOLO
    )
    cat_waiting = EventCategory.objects.create(
        module=mod, name="Waiting Cat", entry_type=EventCategory.EntryType.SOLO
    )

    player = MemberProfile.objects.create(full_name="Test Player", is_guest_profile=True)
    EventRegistration.objects.create(
        category=cat_withdrawn, member=player, status=EventRegistration.Status.WITHDRAWN
    )
    EventRegistration.objects.create(
        category=cat_active, member=player, status=EventRegistration.Status.REGISTERED
    )
    Draw.objects.create(
        category=cat_draw,
        kind=BracketTemplate.Kind.KNOCKOUT,
        state=Draw.State.LOCKED,
    )
    Match.objects.create(category=cat_match, round_label="R1", round_number=1)
    reg_perf = EventRegistration.objects.create(
        category=cat_perf, member=player, status=EventRegistration.Status.WITHDRAWN
    )
    PerformanceEntry.objects.create(category=cat_perf, registration=reg_perf)
    RegistrationRequest.objects.create(
        festival=fest,
        full_name="Pending Person",
        status=RegistrationRequest.Status.WAITING,
        items=[{"category_id": str(cat_waiting.id)}],
    )

    # 1. Anonymous -> 401; non-manager & other-festival organizer -> 403.
    anon = APIClient()
    assert anon.delete(f"/api/v1/categories/{cat_empty.id}/").status_code == 401

    scorer_client, _ = _client_with_role(
        "scorer@cleanup.test", RoleAssignment.Role.EVENT_ADMIN, fest
    )
    assert scorer_client.delete(f"/api/v1/categories/{cat_empty.id}/").status_code == 403

    other_org, _ = _client_with_role(
        "other-org@cleanup.test", RoleAssignment.Role.EVENT_ADMIN, other_fest
    )
    assert other_org.delete(f"/api/v1/categories/{cat_empty.id}/").status_code == 403

    org_client, _ = _client_with_role("org@cleanup.test", RoleAssignment.Role.ADMIN)

    # 2. Guards return 409 with specific error codes.
    res_entries = org_client.delete(f"/api/v1/categories/{cat_active.id}/")
    assert res_entries.status_code == 409
    assert res_entries.json()["code"] == "has_entries"

    res_draw = org_client.delete(f"/api/v1/categories/{cat_draw.id}/")
    assert res_draw.status_code == 409
    assert res_draw.json()["code"] == "has_matches"

    res_match = org_client.delete(f"/api/v1/categories/{cat_match.id}/")
    assert res_match.status_code == 409
    assert res_match.json()["code"] == "has_matches"

    res_perf = org_client.delete(f"/api/v1/categories/{cat_perf.id}/")
    assert res_perf.status_code == 409
    assert res_perf.json()["code"] == "has_performances"

    res_waiting = org_client.delete(f"/api/v1/categories/{cat_waiting.id}/")
    assert res_waiting.status_code == 409
    assert res_waiting.json()["code"] == "has_waiting_requests"

    # 3. LIVE activity blocks deleting even an empty category.
    mod.live_status = ActivityModule.LiveStatus.LIVE
    mod.save(update_fields=["live_status"])
    res_live = org_client.delete(f"/api/v1/categories/{cat_empty.id}/")
    assert res_live.status_code == 409
    assert res_live.json()["code"] == "activity_live_locked"

    mod.live_status = ActivityModule.LiveStatus.UPCOMING
    mod.save(update_fields=["live_status"])

    # 4. Empty category and withdrawn-only category delete cleanly with audit log.
    res_ok = org_client.delete(f"/api/v1/categories/{cat_empty.id}/")
    assert res_ok.status_code == 204
    assert not EventCategory.objects.filter(pk=cat_empty.id).exists()
    assert HistoryEntry.objects.filter(action="event.category.deleted").exists()

    res_withdrawn_ok = org_client.delete(f"/api/v1/categories/{cat_withdrawn.id}/")
    assert res_withdrawn_ok.status_code == 204
    assert not EventCategory.objects.filter(pk=cat_withdrawn.id).exists()
