"""Spec 025 (Wave 2): registration Excel import/export, template, privacy & round-trip tests."""

from __future__ import annotations

import io
import json
from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook, load_workbook
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.guests import create_guest_profile
from events.models import (
    ActivityModule,
    CategoryModule,
    EventCategory,
    EventRegistration,
    Festival,
    Team,
    TeamMember,
)
from events.serializers import EventRegistrationPublicSerializer
from events.services.category_modules import build_signature, combine_names
from events.services.excel_io import (
    BILINGUAL_PUBLIC_REGISTRATION_HEADERS,
    CANONICAL_PUBLIC_REGISTRATION_HEADERS,
    CANONICAL_REGISTRATION_HEADERS,
    CANONICAL_STAFF_EXTRA_HEADERS,
    PUBLIC_NUMBER_HEADER,
    TRANSLATION_HEADERS,
)
from events.services.library import sync_starter_category_modules
from events.services.registration_excel import TEMPLATE_REGISTRATION_HEADERS

pytestmark = pytest.mark.django_db
User = get_user_model()


@pytest.fixture(autouse=True)
def _clear_throttle_cache():
    cache.clear()
    yield
    cache.clear()


def _user_client(
    email: str,
    name: str,
    role: str | None = None,
    scope_festival_id=None,
    **profile_kwargs,
) -> tuple[APIClient, MemberProfile]:
    user = User.objects.create_user(email=email, password="pw")
    profile, _ = MemberProfile.objects.get_or_create(
        user=user,
        defaults={"full_name": name, **profile_kwargs},
    )
    if role:
        RoleAssignment.objects.create(
            member=profile,
            role=role,
            scope_festival_id=scope_festival_id,
        )
    client = APIClient()
    client.force_authenticate(user=user)
    return client, profile


def _xlsx_bytes(rows: list[list], sheet_title: str = "Registrations") -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = sheet_title
    for row in rows:
        sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _upload(content: bytes, name: str = "sheet.xlsx") -> SimpleUploadedFile:
    return SimpleUploadedFile(
        name,
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def _starter_blocks() -> dict[tuple[str, str], CategoryModule]:
    sync_starter_category_modules(reactivate_current=True)
    return {(m.dimension, m.slug): m for m in CategoryModule.objects.filter(active=True)}


def _make_modular_category(
    module: ActivityModule,
    blocks: dict[tuple[str, str], CategoryModule],
    format_slug: str,
    group_slug: str,
    age_slug: str,
) -> EventCategory:
    fmt = blocks[("FORMAT", format_slug)]
    grp = blocks[("GROUP", group_slug)]
    age = blocks[("AGE_TIER", age_slug)]
    name, name_hi = combine_names(fmt, grp, age)
    cat = EventCategory.objects.create(
        module=module,
        name=name,
        name_hi=name_hi,
        entry_type=fmt.entry_type,
        gender_filter=grp.gender,
        age_min=age.age_min,
        age_max=age.age_max,
        module_signature=build_signature(fmt, grp, age),
    )
    cat.source_modules.set([fmt, grp, age])
    return cat


def _setup_excel_festival(
    *,
    slug: str = "excel-meet",
    status: str = Festival.Status.OPEN_FOR_REGISTRATION,
    intake_open: bool = True,
):
    blocks = _starter_blocks()
    fest = Festival.objects.create(
        title="Annual Community Meet",
        slug=slug,
        start_date=date(2027, 1, 15),
        is_published=True,
        public_intake_open=intake_open,
        status=status,
        max_sports_per_person=2,
        max_cultural_per_person=1,
    )
    badminton = ActivityModule.objects.create(
        festival=fest,
        name="Badminton",
        kind=ActivityModule.Kind.GAME,
        template_type=ActivityModule.TemplateType.SETS_POINTS,
        display_order=1,
    )
    chess = ActivityModule.objects.create(
        festival=fest,
        name="Chess",
        kind=ActivityModule.Kind.GAME,
        template_type=ActivityModule.TemplateType.WIN_DRAW_LOSS,
        display_order=2,
    )
    carrom = ActivityModule.objects.create(
        festival=fest,
        name="Carrom",
        kind=ActivityModule.Kind.GAME,
        template_type=ActivityModule.TemplateType.SETS_POINTS,
        display_order=3,
    )
    recitation = ActivityModule.objects.create(
        festival=fest,
        name="Recitation",
        kind=ActivityModule.Kind.CULTURAL,
        template_type=ActivityModule.TemplateType.JUDGE_RUBRIC,
        display_order=4,
    )

    cats = {
        "b_men_open_s": _make_modular_category(badminton, blocks, "singles", "men", "open"),
        "b_men_open_d": _make_modular_category(badminton, blocks, "doubles", "men", "open"),
        "b_mix_open_s": _make_modular_category(badminton, blocks, "singles", "mix", "open"),
        "b_mix_open_d": _make_modular_category(badminton, blocks, "doubles", "mix", "open"),
        "b_men_45_s": _make_modular_category(badminton, blocks, "singles", "men", "45-plus"),
        "b_men_60_s": _make_modular_category(badminton, blocks, "singles", "men", "60-plus"),
        "b_boys_u18_s": _make_modular_category(badminton, blocks, "singles", "men", "under-18"),
        "c_mix_open_s": _make_modular_category(chess, blocks, "singles", "mix", "open"),
        "c_men_open_s": _make_modular_category(chess, blocks, "singles", "men", "open"),
        "ca_mix_open_s": _make_modular_category(carrom, blocks, "singles", "mix", "open"),
        "r_mix_open_s": _make_modular_category(recitation, blocks, "singles", "mix", "open"),
    }
    return {
        "festival": fest,
        "blocks": blocks,
        "badminton": badminton,
        "chess": chess,
        "carrom": carrom,
        "recitation": recitation,
        "cats": cats,
    }


def test_30_row_messy_community_workbook_preview_and_commit():
    env = _setup_excel_festival(slug="messy-30")
    fest = env["festival"]
    org_client, _ = _user_client(
        "messy-org@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )

    # Existing profile that a combined `A + B` row should reuse cleanly (same unit).
    reused_player = create_guest_profile(
        full_name="Deepak Dixit",
        phone="+919876500099",
        gender=MemberProfile.Gender.MALE,
    )
    reused_player.village_unit = "Central Unit"
    reused_player.save(update_fields=["village_unit"])

    headers = [
        "Game / Activity",
        "Play Format",
        "Group",
        "Age Tier",
        "Singles",
        "Doubles",
        "Player Name",
        "Partner / Team",
        "Village / Unit",
        "Gender",
        "Age / DOB",
        "Father's / Husband's Name",
        "Mobile No.",
        "Notes",
        "Aadhaar",
        "PAN",
    ]
    # Exactly 30 realistic data rows modeled on handwritten/unit lists.
    data_rows = [
        # 1-2: Minimal rows (only name, game, format, group; #2 omits group & age tier)
        [
            "Badminton",
            "Singles",
            "Men",
            "",
            "",
            "",
            "Minimal One",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
        ],
        ["Chess", "Singles", "", "", "", "", "Minimal Two", "", "", "", "", "", "", "", "", ""],
        # 3-7: Family of 5 sharing one mobile number (zero same_phone errors)
        [
            "Badminton",
            "Singles",
            "Men",
            "45+",
            "",
            "",
            "Ramesh Sharma",
            "",
            "North Unit",
            "Male",
            "50+",
            "Harish Sharma",
            "9876500001",
            "Family head",
            "1234-5678-9012",
            "ABCDE1234F",
        ],
        [
            "Badminton",
            "Singles",
            "Men",
            "Under 18",
            "",
            "",
            "Aman Sharma",
            "",
            "North Unit",
            "Male",
            "12 वर्ष",
            "Ramesh Sharma",
            "9876500001",
            "Son",
            "",
            "",
        ],
        [
            "Chess",
            "Singles",
            "Mix",
            "Open",
            "",
            "",
            "Kavita Sharma",
            "",
            "North Unit",
            "Female",
            "DOB: 1-7-88",
            "Ramesh Sharma",
            "9876500001",
            "Sibling 1",
            "",
            "",
        ],
        [
            "Carrom",
            "Singles",
            "Mix",
            "Open",
            "",
            "",
            "Pooja Sharma",
            "",
            "North Unit",
            "Female",
            "26 [7-7-01]",
            "Ramesh Sharma",
            "9876500001",
            "Sibling 2",
            "",
            "",
        ],
        [
            "Recitation",
            "Singles",
            "Mix",
            "Open",
            "",
            "",
            "Nitin Sharma",
            "",
            "North Unit",
            "Male",
            "14",
            "Ramesh Sharma",
            "9876500001",
            "Sibling 3",
            "",
            "",
        ],
        # 8-9: Namesake possible_duplicate warning (same name, blank/differing secondary details)
        [
            "Badminton",
            "Singles",
            "Men",
            "Open",
            "",
            "",
            "Mohan Joshi",
            "",
            "East Unit",
            "",
            "",
            "",
            "",
            "First Mohan",
            "",
            "",
        ],
        [
            "Chess",
            "Singles",
            "Mix",
            "Open",
            "",
            "",
            "Mohan Joshi",
            "",
            "",
            "",
            "",
            "",
            "",
            "Second Mohan",
            "",
            "",
        ],
        # 10-11: Dynamic tick-column expansion (Singles + Doubles in one row -> 2 entries!)
        [
            "Badminton",
            "",
            "Men",
            "Open",
            "✓",
            "Yes",
            "Tick Player One",
            "",
            "West Unit",
            "Male",
            "29",
            "",
            "",
            "Ticked both",
            "",
            "",
        ],
        [
            "Badminton",
            "",
            "Mix",
            "Open",
            "Y",
            "1",
            "Tick Player Two",
            "",
            "West Unit",
            "Female",
            "27",
            "",
            "",
            "Ticked Y/1",
            "",
            "",
        ],
        # 12-14: Unpaired doubles (`Prabhat+`, blank, `TBD`) -> needs_partner=True
        [
            "Badminton",
            "Doubles",
            "Men",
            "Open",
            "",
            "",
            "Prabhat+",
            "",
            "South Unit",
            "Male",
            "31",
            "",
            "",
            "Trailing plus",
            "",
            "",
        ],
        [
            "Badminton",
            "Doubles",
            "Men",
            "Open",
            "",
            "",
            "Solo Partnerless",
            "",
            "South Unit",
            "Male",
            "33",
            "",
            "",
            "Blank partner",
            "",
            "",
        ],
        [
            "Badminton",
            "Doubles",
            "Mix",
            "Open",
            "",
            "",
            "Waiting Pair",
            "TBD",
            "South Unit",
            "Female",
            "30",
            "",
            "",
            "TBD partner",
            "",
            "",
        ],
        # 15: Combined pair row `Jay + Deepak Dixit` -> splits + carries surname + reuses Deepak
        [
            "Badminton",
            "Doubles",
            "Men",
            "Open",
            "",
            "",
            "Jay + Deepak Dixit",
            "",
            "Central Unit",
            "Male",
            "28",
            "",
            "",
            "Combined pair",
            "",
            "",
        ],
        # 16-17: Mutual Partner / Team auto-linking into 1 Team + 1 EventRegistration
        [
            "Badminton",
            "Doubles",
            "Men",
            "Open",
            "",
            "",
            "Vikram Verma",
            "Suresh Patel",
            "Central Unit",
            "Male",
            "32",
            "",
            "",
            "Pair A",
            "",
            "",
        ],
        [
            "Badminton",
            "Doubles",
            "Men",
            "Open",
            "",
            "",
            "Suresh Patel",
            "Vikram Verma",
            "Central Unit",
            "Male",
            "34",
            "",
            "",
            "Pair B",
            "",
            "",
        ],
        # 18-19: Informal Age / DOB (`60+` and uncertain `?`)
        [
            "Badminton",
            "Singles",
            "Men",
            "60+",
            "",
            "",
            "Senior Sixty",
            "",
            "Old Town",
            "Male",
            "60+",
            "",
            "",
            "Senior entry",
            "",
            "",
        ],
        [
            "Chess",
            "Singles",
            "Mix",
            "Open",
            "",
            "",
            "Uncertain Age",
            "",
            "Old Town",
            "",
            "?",
            "",
            "",
            "Uncertain DOB",
            "",
            "",
        ],
        # 20: Missing category (Men 60+ Doubles does not exist yet!)
        [
            "Badminton",
            "Doubles",
            "Men",
            "60+",
            "",
            "",
            "Missing Cat Solo",
            "",
            "Old Town",
            "Male",
            "62",
            "",
            "",
            "Needs new cat",
            "",
            "",
        ],
        # 21-22: Non-blocking eligibility_age (34 in 45+) and eligibility_gender (Female in Men)
        [
            "Badminton",
            "Singles",
            "Men",
            "45+",
            "",
            "",
            "Young In Senior",
            "",
            "Unit B",
            "Male",
            "34",
            "",
            "",
            "Age mismatch",
            "",
            "",
        ],
        [
            "Badminton",
            "Singles",
            "Men",
            "Open",
            "",
            "",
            "Woman In Men",
            "",
            "Unit B",
            "Female",
            "28",
            "",
            "",
            "Gender mismatch",
            "",
            "",
        ],
        # 23-24: Non-blocking mixed_doubles_same_gender (two Males paired in Mix Doubles)
        [
            "Badminton",
            "Doubles",
            "Mix",
            "Open",
            "",
            "",
            "SameGen Alpha",
            "SameGen Beta",
            "Unit C",
            "Male",
            "25",
            "",
            "",
            "Coed same gender 1",
            "",
            "",
        ],
        [
            "Badminton",
            "Doubles",
            "Mix",
            "Open",
            "",
            "",
            "SameGen Beta",
            "SameGen Alpha",
            "Unit C",
            "Male",
            "26",
            "",
            "",
            "Coed same gender 2",
            "",
            "",
        ],
        # 25-27: 2 Games + 1 Event cap exceeded (3 distinct Games for Cap Breaker)
        [
            "Badminton",
            "Singles",
            "Men",
            "Open",
            "",
            "",
            "Cap Breaker",
            "",
            "Unit D",
            "Male",
            "29",
            "",
            "9876500077",
            "Game 1",
            "",
            "",
        ],
        [
            "Chess",
            "Singles",
            "Mix",
            "Open",
            "",
            "",
            "Cap Breaker",
            "",
            "Unit D",
            "Male",
            "29",
            "",
            "9876500077",
            "Game 2",
            "",
            "",
        ],
        [
            "Carrom",
            "Singles",
            "Mix",
            "Open",
            "",
            "",
            "Cap Breaker",
            "",
            "Unit D",
            "Male",
            "29",
            "",
            "9876500077",
            "Game 3 exceeds cap",
            "",
            "",
        ],
        # 28-30: Extra minimal/valid community rows to total 30 rows
        [
            "Chess",
            "Singles",
            "Mix",
            "Open",
            "",
            "",
            "Community One",
            "",
            "Unit E",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
        ],
        [
            "Carrom",
            "Singles",
            "Mix",
            "Open",
            "",
            "",
            "Community Two",
            "",
            "Unit E",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
        ],
        [
            "Recitation",
            "Singles",
            "Mix",
            "Open",
            "",
            "",
            "Community Three",
            "",
            "Unit E",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
        ],
    ]
    assert len(data_rows) == 30
    workbook = _xlsx_bytes([headers, *data_rows])

    preview_url = f"/api/v1/festivals/{fest.slug}/registrations/import/preview/"
    commit_url = f"/api/v1/festivals/{fest.slug}/registrations/import/commit/"

    prev = org_client.post(
        preview_url, {"file": _upload(workbook, "messy30.xlsx")}, format="multipart"
    )
    assert prev.status_code == 200, prev.content
    pdata = prev.json()

    # Sensitive government ID columns stripped and reported
    ignored_lower = {c.lower() for c in pdata["columns"]["ignored_sensitive"]}
    assert "aadhaar" in ignored_lower
    assert "pan" in ignored_lower

    # Dynamic tick columns detected and expanded (30 source rows -> >30 expanded entries)
    tick_fmts = {t.lower() for t in pdata["columns"]["tick_formats"]}
    assert "singles" in tick_fmts
    assert "doubles" in tick_fmts
    assert pdata["counts"]["source_rows"] == 30
    assert pdata["counts"]["expanded_entries"] >= 32

    # Missing category surfaced
    assert any(
        "60+" in mc["proposed_name"] and "Doubles" in mc["proposed_name"]
        for mc in pdata["missing_categories"]
    )

    rows = pdata["rows"]
    all_problems = [p for r in rows for p in r["problems"]]
    assert not any(p["code"] == "same_phone" for p in all_problems)
    assert pdata["counts"]["problems"] == 0, all_problems

    # Verify informal Age/DOB parsing
    by_name: dict[str, list[dict]] = {}
    for r in rows:
        by_name.setdefault(r["player_name"], []).append(r)

    assert by_name["Ramesh Sharma"][0]["parsed_age"] == 50
    assert by_name["Aman Sharma"][0]["parsed_age"] == 12
    assert by_name["Kavita Sharma"][0]["parsed_dob"] == "1988-07-01"
    assert by_name["Pooja Sharma"][0]["parsed_dob"] == "2001-07-07"
    assert by_name["Senior Sixty"][0]["parsed_age"] == 60
    assert any(w["code"] == "uncertain_age_dob" for w in by_name["Uncertain Age"][0]["warnings"])

    # Verify namesake warning and grab row_key to skip
    mohan_rows = by_name["Mohan Joshi"]
    assert len(mohan_rows) == 2
    assert any(w["code"] == "possible_duplicate" for r in mohan_rows for w in r["warnings"])
    skip_mohan_key = next(
        r["row_key"]
        for r in mohan_rows
        if any(w["code"] == "possible_duplicate" for w in r["warnings"])
    )

    # Verify split combined row `Jay + Deepak Dixit`
    assert any(
        r.get("split_from") and "Jay" in r["split_from"] and "Deepak" in r["split_from"]
        for r in rows
    )

    # Verify non-blocking eligibility, mixed doubles same-gender & cap warnings
    assert any(w["code"] == "eligibility_age" for w in by_name["Young In Senior"][0]["warnings"])
    assert any(w["code"] == "eligibility_gender" for w in by_name["Woman In Men"][0]["warnings"])
    assert any(
        w["code"] == "mixed_doubles_same_gender"
        for r in by_name["SameGen Alpha"] + by_name["SameGen Beta"]
        for w in r["warnings"]
    )
    assert any(w["code"] == "cap_exceeded" for r in by_name["Cap Breaker"] for w in r["warnings"])

    # Commit fails with 400 when missing categories aren't confirmed
    unconfirmed = org_client.post(
        commit_url,
        {
            "file": _upload(workbook, "messy30.xlsx"),
            "create_missing_categories": "false",
            "override_cap": "true",
            "skip_row_keys": json.dumps([skip_mohan_key]),
        },
        format="multipart",
    )
    assert unconfirmed.status_code == 400
    assert unconfirmed.json()["code"] == "missing_categories_not_confirmed"

    # Commit fails with 400 when cap exceeded isn't overridden
    no_override = org_client.post(
        commit_url,
        {
            "file": _upload(workbook, "messy30.xlsx"),
            "create_missing_categories": "true",
            "override_cap": "false",
            "skip_row_keys": json.dumps([skip_mohan_key]),
        },
        format="multipart",
    )
    assert no_override.status_code == 400
    assert no_override.json()["code"] == "cap_exceeded_not_overridden"

    # Commit succeeds with create_missing_categories=True, override_cap=True, and skip_row_keys
    committed = org_client.post(
        commit_url,
        {
            "file": _upload(workbook, "messy30.xlsx"),
            "create_missing_categories": "true",
            "override_cap": "true",
            "skip_row_keys": json.dumps([skip_mohan_key]),
        },
        format="multipart",
    )
    assert committed.status_code == 200, committed.content
    cdata = committed.json()
    assert cdata["saved"] is True
    assert len(cdata["created_categories"]) == 1

    # Verify family members sharing one mobile number are 5 distinct MemberProfiles
    assert MemberProfile.objects.filter(phone="+919876500001").count() == 5

    # Skipped namesake row did NOT create a Chess registration for Mohan Joshi
    assert (
        EventRegistration.objects.filter(
            category=env["cats"]["b_men_open_s"], member__full_name="Mohan Joshi"
        ).count()
        == 1
    )
    assert (
        EventRegistration.objects.filter(
            category=env["cats"]["c_mix_open_s"], member__full_name="Mohan Joshi"
        ).count()
        == 0
    )

    # Tick-column expansion created BOTH Singles and Doubles entries for Tick Player One
    tick1 = MemberProfile.objects.get(full_name="Tick Player One")
    assert EventRegistration.objects.filter(
        category=env["cats"]["b_men_open_s"], member=tick1
    ).exists()
    assert EventRegistration.objects.filter(
        category=env["cats"]["b_men_open_d"], member=tick1
    ).exists()

    # Unpaired doubles (`Prabhat+` stripped + blank + TBD) marked needs_partner=True
    assert not MemberProfile.objects.filter(full_name="Prabhat+").exists()
    prabhat = MemberProfile.objects.get(full_name="Prabhat")
    assert (
        EventRegistration.objects.get(
            category=env["cats"]["b_men_open_d"], member=prabhat
        ).needs_partner
        is True
    )
    assert (
        EventRegistration.objects.get(
            category=env["cats"]["b_men_open_d"], member__full_name="Solo Partnerless"
        ).needs_partner
        is True
    )
    assert (
        EventRegistration.objects.get(
            category=env["cats"]["b_mix_open_d"], member__full_name="Waiting Pair"
        ).needs_partner
        is True
    )

    # Combined `Jay + Deepak Dixit` split with surname carryover & reused existing Deepak Dixit
    assert MemberProfile.objects.filter(full_name="Deepak Dixit").count() == 1
    jay = MemberProfile.objects.get(full_name="Jay Dixit")
    dixit_regs = EventRegistration.objects.filter(
        category=env["cats"]["b_men_open_d"], team__members__member=reused_player
    ).distinct()
    assert dixit_regs.count() == 1
    dixit_member_ids = set(dixit_regs[0].team.members.values_list("member_id", flat=True))
    assert dixit_member_ids == {jay.id, reused_player.id}

    # Mutual Partner / Team auto-linked into 1 Team + 1 EventRegistration
    vikram = MemberProfile.objects.get(full_name="Vikram Verma")
    suresh = MemberProfile.objects.get(full_name="Suresh Patel")
    vs_regs = EventRegistration.objects.filter(
        category=env["cats"]["b_men_open_d"], team__members__member=vikram
    ).distinct()
    assert vs_regs.count() == 1
    assert set(vs_regs[0].team.members.values_list("member_id", flat=True)) == {
        vikram.id,
        suresh.id,
    }

    # Cap breaker got all 3 game registrations under override_cap=True
    cap_breaker = MemberProfile.objects.get(full_name="Cap Breaker")
    assert EventRegistration.objects.filter(member=cap_breaker).count() == 3

    # Sensitive Aadhaar / PAN values never persisted anywhere on MemberProfile or EventRegistration
    all_notes = " ".join(EventRegistration.objects.values_list("notes", flat=True))
    assert "1234-5678-9012" not in all_notes
    assert "ABCDE1234F" not in all_notes


def test_single_activity_module_id_scoping_when_activity_column_omitted():
    env = _setup_excel_festival(slug="scoped-module")
    fest = env["festival"]
    org_client, _ = _user_client(
        "scope-org@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    workbook = _xlsx_bytes(
        [
            ["Player Name", "Play Format", "Group"],
            ["Scoped One", "Singles", "Men"],
            ["Scoped Two", "Singles", "Mix"],
        ]
    )
    prev = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
        {"file": _upload(workbook), "module_id": str(env["badminton"].id)},
        format="multipart",
    )
    assert prev.status_code == 200, prev.content
    assert prev.json()["counts"]["problems"] == 0
    assert all(r["activity_name"] == "Badminton" for r in prev.json()["rows"])

    commit = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/commit/",
        {"file": _upload(workbook), "module_id": str(env["badminton"].id)},
        format="multipart",
    )
    assert commit.status_code == 200, commit.content
    assert EventRegistration.objects.filter(category__module=env["badminton"]).count() == 2


def test_lifecycle_closed_allows_import_and_live_or_completed_activity_locks_new_entries():
    env = _setup_excel_festival(
        slug="life-lock-excel",
        status=Festival.Status.REGISTRATION_CLOSED,
        intake_open=False,
    )
    fest = env["festival"]
    org_client, _ = _user_client(
        "lock-org@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    # Closed festival still allows staff import on UPCOMING activity.
    open_wb = _xlsx_bytes(
        [
            ["Game / Activity", "Play Format", "Group", "Player Name"],
            ["Badminton", "Singles", "Men", "Closed Import Player"],
        ]
    )
    res_closed = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/commit/",
        {"file": _upload(open_wb)},
        format="multipart",
    )
    assert res_closed.status_code == 200, res_closed.content
    assert EventRegistration.objects.filter(member__full_name="Closed Import Player").exists()

    # Mark Chess LIVE and Carrom COMPLETED -> new entries/categories flagged activity_live_locked.
    env["chess"].live_status = ActivityModule.LiveStatus.LIVE
    env["chess"].save(update_fields=["live_status"])
    env["carrom"].live_status = ActivityModule.LiveStatus.COMPLETED
    env["carrom"].save(update_fields=["live_status"])

    locked_wb = _xlsx_bytes(
        [
            ["Game / Activity", "Play Format", "Group", "Age Tier", "Player Name"],
            ["Badminton", "Singles", "Men", "Open", "Allowed Upcoming"],
            ["Chess", "Singles", "Mix", "Open", "Blocked Live"],
            ["Carrom", "Doubles", "Women", "75+", "Blocked Completed New Cat"],
        ]
    )
    prev = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
        {"file": _upload(locked_wb)},
        format="multipart",
    )
    assert prev.status_code == 200, prev.content
    by_name = {r["player_name"]: r for r in prev.json()["rows"]}
    assert any(p["code"] == "activity_live_locked" for p in by_name["Blocked Live"]["problems"])
    assert any(
        p["code"] == "activity_live_locked"
        for p in by_name["Blocked Completed New Cat"]["problems"]
    )
    assert by_name["Allowed Upcoming"]["problems"] == []

    # Commit returns 409 when locked rows aren't skipped.
    c409 = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/commit/",
        {"file": _upload(locked_wb), "create_missing_categories": "true"},
        format="multipart",
    )
    assert c409.status_code == 409
    assert c409.json()["code"] == "activity_live_locked"

    # Skipping the locked rows lets the UPCOMING activity row commit cleanly.
    skip_keys = [
        by_name["Blocked Live"]["row_key"],
        by_name["Blocked Completed New Cat"]["row_key"],
    ]
    c200 = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/commit/",
        {
            "file": _upload(locked_wb),
            "create_missing_categories": "true",
            "skip_row_keys": json.dumps(skip_keys),
        },
        format="multipart",
    )
    assert c200.status_code == 200, c200.content
    assert EventRegistration.objects.filter(member__full_name="Allowed Upcoming").exists()
    assert not EventRegistration.objects.filter(member__full_name="Blocked Live").exists()
    assert not EventRegistration.objects.filter(
        member__full_name="Blocked Completed New Cat"
    ).exists()


def test_privacy_notes_sync_pull_and_rbac():
    env = _setup_excel_festival(slug="privacy-notes")
    fest = env["festival"]
    other_fest = Festival.objects.create(title="Other Fest", slug="other-priv", is_published=True)

    org_client, _ = _user_client(
        "pn-org@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    cross_org, _ = _user_client(
        "pn-cross@samaj.test",
        "Cross Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=other_fest.id,
    )
    scorer_client, _ = _user_client(
        "pn-scorer@samaj.test",
        "Scorer",
        RoleAssignment.Role.JUDGE,
        scope_festival_id=fest.id,
    )
    member_client, _ = _user_client("pn-mem@samaj.test", "Member", RoleAssignment.Role.MEMBER)
    writer_client, _ = _user_client("pn-ed@samaj.test", "Writer", RoleAssignment.Role.JOURNALIST)

    player = create_guest_profile(full_name="Notes Player", phone="+919876540001")
    secret_note = "Staff-only confidential medical clearance note"
    reg = EventRegistration.objects.create(
        category=env["cats"]["b_men_open_s"],
        member=player,
        notes=secret_note,
    )

    # Public serializer NEVER includes `notes`
    serialized = EventRegistrationPublicSerializer(reg).data
    assert "notes" not in serialized
    assert secret_note not in str(serialized)

    # Public endpoints NEVER leak `notes`
    for client in (APIClient(), member_client):
        for endpoint in (
            f"/api/v1/categories/{env['cats']['b_men_open_s'].id}/",
            f"/api/v1/categories/{env['cats']['b_men_open_s'].id}/registrations/",
            f"/api/v1/festivals/{fest.slug}/offline-bundle/",
        ):
            r = client.get(endpoint)
            assert r.status_code == 200, (endpoint, r.status_code)
            assert secret_note not in str(r.json())
            assert '"notes"' not in json.dumps(r.json())

    # Authorized staff GET DOES see `notes`
    staff_regs = org_client.get(
        f"/api/v1/categories/{env['cats']['b_men_open_s'].id}/registrations/"
    )
    assert staff_regs.status_code == 200
    assert any(item.get("notes") == secret_note for item in staff_regs.json())

    # Sync pull delta: non-staff omits `notes`; authorized staff includes `notes`
    mem_pull = member_client.get("/api/v1/sync/pull/")
    assert mem_pull.status_code == 200
    mem_regs = [
        item for item in mem_pull.json().get("registrations", []) if item.get("id") == str(reg.id)
    ]
    assert mem_regs == [] or all("notes" not in item for item in mem_regs)
    assert secret_note not in json.dumps(mem_pull.json())

    staff_pull = org_client.get("/api/v1/sync/pull/")
    assert staff_pull.status_code == 200
    staff_pull_regs = [
        item for item in staff_pull.json().get("registrations", []) if item.get("id") == str(reg.id)
    ]
    assert len(staff_pull_regs) == 1
    assert staff_pull_regs[0]["notes"] == secret_note

    # RBAC: non-staff cannot download Staff export, template, or preview/commit
    tiny_wb = _xlsx_bytes([["Player Name"], ["X"]])
    for denied in (cross_org, scorer_client, member_client, writer_client):
        assert (
            denied.get(
                f"/api/v1/festivals/{fest.slug}/exports/registrations.xlsx?mode=staff"
            ).status_code
            == 403
        )
        assert (
            denied.get(f"/api/v1/festivals/{fest.slug}/registrations/template.xlsx").status_code
            == 403
        )
        assert (
            denied.post(
                f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
                {"file": _upload(tiny_wb)},
                format="multipart",
            ).status_code
            == 403
        )
        assert (
            denied.post(
                f"/api/v1/festivals/{fest.slug}/registrations/import/commit/",
                {"file": _upload(tiny_wb)},
                format="multipart",
            ).status_code
            == 403
        )


def test_registration_template_xlsx_sheets_headers_validations_and_reference():
    env = _setup_excel_festival(slug="tmpl-meet")
    fest = env["festival"]
    org_client, _ = _user_client(
        "tmpl-org@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    res = org_client.get(
        f"/api/v1/festivals/{fest.slug}/registrations/template.xlsx?module={env['badminton'].id}"
    )
    assert res.status_code == 200
    assert (
        res["Content-Type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    book = load_workbook(io.BytesIO(res.content))
    assert book.sheetnames == ["Entries", "Reference", "Games and groups"]

    reg_ws = book["Entries"]
    headers = [str(cell.value or "").rstrip("* ").strip() for cell in reg_ws[1]]
    assert headers == TEMPLATE_REGISTRATION_HEADERS
    assert "Player Name (HI)" in headers
    assert "Village / Unit (HI)" in headers
    raw_headers = [str(cell.value or "") for cell in reg_ws[1]]
    assert any("*" in h for h in raw_headers)  # required markers present
    assert reg_ws.freeze_panes == "A2"
    assert reg_ws.max_row >= 4  # header + at least 3 example rows

    validations = list(reg_ws.data_validations.dataValidation)
    assert len(validations) >= 4
    assert all("Reference!" in str(dv.formula1 or "") for dv in validations)
    sqrefs = " ".join(str(dv.sqref or "") for dv in validations)
    assert "K2:K500" in sqrefs  # Status shifted after HI columns
    assert "L2:L500" in sqrefs  # Gender shifted after HI columns

    ref_ws = book["Reference"]
    ref_flat = "\n".join(
        str(cell or "") for row in ref_ws.iter_rows(values_only=True) for cell in row
    )
    assert "Bilingual Import Guide (EN)" in ref_flat
    assert "mode=translation" in ref_flat
    assert "mode=enrich" in ref_flat
    for token in (
        "Badminton",
        "Chess",
        "Singles",
        "Doubles",
        "Team",
        "Mix",
        "Men",
        "Women",
        "Open",
        "Under 18",
        "45+",
        "60+",
        "75+",
        "Male",
        "Female",
        "Digitized",
        "Withdrawn",
    ):
        assert token in ref_flat


def test_public_export_exact_9_columns_zero_pii_and_module_filter():
    env = _setup_excel_festival(slug="pub-exp-meet")
    fest = env["festival"]
    org_client, _ = _user_client(
        "pe-org@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    p = create_guest_profile(
        full_name="Private Player",
        phone="+919876512345",
        gender=MemberProfile.Gender.FEMALE,
    )
    p.email = "priv@example.com"
    p.date_of_birth = date(1990, 2, 3)
    p.approx_age = 36
    p.father_or_spouse_name = "Private Father"
    p.village_unit = "Public Village"
    p.district = "Private District"
    p.save()

    EventRegistration.objects.create(
        category=env["cats"]["b_mix_open_s"], member=p, notes="Private Note"
    )
    EventRegistration.objects.create(
        category=env["cats"]["c_mix_open_s"], member=p, notes="Chess Private Note"
    )

    # Full public export: exact 9 canonical columns, zero PII
    res = org_client.get(f"/api/v1/festivals/{fest.slug}/exports/registrations.xlsx?mode=public")
    assert res.status_code == 200
    rows = list(load_workbook(io.BytesIO(res.content)).active.iter_rows(values_only=True))
    assert list(rows[0]) == [*CANONICAL_PUBLIC_REGISTRATION_HEADERS, PUBLIC_NUMBER_HEADER]
    assert len(rows) == 3
    flat = "\n".join(str(cell or "") for row in rows for cell in row)
    assert "Private Player" in flat
    assert "Public Village" in flat
    for secret in (
        "9876512345",
        "priv@example.com",
        "1990-02-03",
        "36",
        "Private Father",
        "Private District",
        "Private Note",
        p.claim_code,
    ):
        assert secret not in flat

    # module filter restricts rows to Badminton only
    mod_res = org_client.get(
        f"/api/v1/festivals/{fest.slug}/exports/registrations.xlsx"
        f"?mode=public&module={env['badminton'].id}"
    )
    assert mod_res.status_code == 200
    mod_rows = list(load_workbook(io.BytesIO(mod_res.content)).active.iter_rows(values_only=True))
    assert len(mod_rows) == 2
    assert mod_rows[1][0] == "Badminton"


def test_staff_export_100_percent_round_trip_edit_withdraw_and_add():
    env = _setup_excel_festival(slug="round-trip")
    fest = env["festival"]
    org_client, _ = _user_client(
        "rt-org@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )

    solo = create_guest_profile(
        full_name="Asha Nair",
        phone="+919876520001",
        gender=MemberProfile.Gender.FEMALE,
    )
    solo.father_or_spouse_name = "Ravi Nair"
    solo.village_unit = "Old Village"
    solo.district = "District One"
    solo.email = "asha@example.com"
    solo.date_of_birth = date(1994, 4, 10)
    solo.save()

    p1 = create_guest_profile(full_name="Pair One", phone="+919876520002", gender="MALE")
    p2 = create_guest_profile(full_name="Pair Two", phone="+919876520003", gender="MALE")
    team = Team.objects.create(category=env["cats"]["b_men_open_d"], name="Pair One / Pair Two")
    TeamMember.objects.create(team=team, member=p1)
    TeamMember.objects.create(team=team, member=p2)

    reg_solo = EventRegistration.objects.create(
        category=env["cats"]["b_mix_open_s"], member=solo, notes="Initial note"
    )
    reg_withdraw = EventRegistration.objects.create(
        category=env["cats"]["c_mix_open_s"], member=solo, notes="Keep track"
    )
    EventRegistration.objects.create(
        category=env["cats"]["b_men_open_d"], team=team, notes="Seeded pair"
    )

    before_members = MemberProfile.objects.count()
    before_regs = EventRegistration.objects.count()

    # Export Staff .xlsx
    exp = org_client.get(f"/api/v1/festivals/{fest.slug}/exports/registrations.xlsx?mode=staff")
    assert exp.status_code == 200
    book = load_workbook(io.BytesIO(exp.content))
    ws = book.active
    headers = [cell.value for cell in ws[1]]
    assert headers == CANONICAL_REGISTRATION_HEADERS
    col = {name: idx + 1 for idx, name in enumerate(headers)}

    # Edit spelling, village, and notes on Badminton row; withdraw Chess row
    for r_idx in range(2, ws.max_row + 1):
        act = ws.cell(r_idx, col["Game / Activity"]).value
        player = ws.cell(r_idx, col["Player Name"]).value
        if player == "Asha Nair" and act == "Badminton":
            ws.cell(r_idx, col["Player Name"]).value = "Asha R. Nair"
            ws.cell(r_idx, col["Village / Unit"]).value = "New Village"
            ws.cell(r_idx, col["Notes"]).value = "Updated desk note"
        elif player == "Asha Nair" and act == "Chess":
            ws.cell(r_idx, col["Status"]).value = "Withdrawn"

    # Append 1 new player row
    new_row = [""] * len(headers)
    new_row[col["Game / Activity"] - 1] = "Carrom"
    new_row[col["Play Format"] - 1] = "Singles"
    new_row[col["Group"] - 1] = "Mix"
    new_row[col["Age Tier"] - 1] = "Open"
    new_row[col["Player Name"] - 1] = "Brand New Entry"
    new_row[col["Notes"] - 1] = "Added offline"
    ws.append(new_row)

    out = io.BytesIO()
    book.save(out)
    edited_bytes = out.getvalue()

    res = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/commit/",
        {"file": _upload(edited_bytes, "edited-staff.xlsx")},
        format="multipart",
    )
    assert res.status_code == 200, res.content

    # Only 1 brand-new member and 1 brand-new registration added -> ZERO duplicates
    assert MemberProfile.objects.count() == before_members + 1
    assert EventRegistration.objects.count() == before_regs + 1

    solo.refresh_from_db()
    reg_solo.refresh_from_db()
    reg_withdraw.refresh_from_db()
    assert solo.full_name == "Asha R. Nair"
    assert solo.village_unit == "New Village"
    assert reg_solo.notes == "Updated desk note"
    assert reg_withdraw.status == EventRegistration.Status.WITHDRAWN
    assert EventRegistration.objects.filter(
        category=env["cats"]["ca_mix_open_s"],
        member__full_name="Brand New Entry",
        notes="Added offline",
    ).exists()


def test_partial_unit_upload_never_deletes_or_withdraws_absent_registrations():
    env = _setup_excel_festival(slug="partial-unit")
    fest = env["festival"]
    org_client, _ = _user_client(
        "pu-org@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    existing = []
    for i in range(5):
        m = create_guest_profile(full_name=f"Existing {i}", phone=f"+91987653000{i}")
        existing.append(
            EventRegistration.objects.create(category=env["cats"]["b_mix_open_s"], member=m)
        )

    partial_wb = _xlsx_bytes(
        [
            ["Game / Activity", "Play Format", "Group", "Player Name", "Mobile No."],
            ["Badminton", "Singles", "Mix", "Existing 0", "9876530000"],
            ["Badminton", "Singles", "Mix", "Existing 1", "9876530001"],
            ["Badminton", "Singles", "Mix", "Unit Newcomer", "9876530099"],
        ]
    )
    res = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/commit/",
        {"file": _upload(partial_wb, "partial.xlsx")},
        format="multipart",
    )
    assert res.status_code == 200, res.content
    assert EventRegistration.objects.filter(category=env["cats"]["b_mix_open_s"]).count() == 6
    for reg in existing[2:]:
        reg.refresh_from_db()
        assert reg.status == EventRegistration.Status.REGISTERED


def test_formula_injection_neutralized_on_export():
    env = _setup_excel_festival(slug="formula-safe")
    fest = env["festival"]
    org_client, _ = _user_client(
        "fi-org@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    payloads = [
        ('=HYPERLINK("http://evil.test")', "=1+1"),
        ("+SUM(1,2)", "+cmd"),
        ("-danger", "-note"),
        ("@mention", "@macro"),
    ]
    for idx, (name, note) in enumerate(payloads):
        m = create_guest_profile(full_name=name, phone=f"+91987654001{idx}")
        EventRegistration.objects.create(category=env["cats"]["b_mix_open_s"], member=m, notes=note)

    for mode in ("public", "staff"):
        res = org_client.get(
            f"/api/v1/festivals/{fest.slug}/exports/registrations.xlsx?mode={mode}"
        )
        assert res.status_code == 200
        rows = list(load_workbook(io.BytesIO(res.content)).active.iter_rows(values_only=True))
        headers = list(rows[0])
        name_idx = headers.index("Player Name")
        exported_names = [row[name_idx] for row in rows[1:]]
        for raw_name, _ in payloads:
            assert f"'{raw_name}" in exported_names
            assert raw_name not in exported_names
        if mode == "staff":
            notes_idx = headers.index("Notes")
            exported_notes = [row[notes_idx] for row in rows[1:]]
            for _, raw_note in payloads:
                assert f"'{raw_note}" in exported_notes
                assert raw_note not in exported_notes


# ---------------------------------------------------------------------------
# Phase 8 convergence regression tests (T045-T048, T051-T056, T069-T071)
# ---------------------------------------------------------------------------


def test_t045_skipped_split_half_and_self_pair_never_create_full_doubles_solo():
    env = _setup_excel_festival(slug="t045-split")
    fest = env["festival"]
    org_client, _ = _user_client(
        "t045@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    wb = _xlsx_bytes(
        [
            ["Game / Activity", "Play Format", "Group", "Age Tier", "Player Name", "Mobile No."],
            ["Badminton", "Doubles", "Men", "Open", "Arjun + Karan Mehta", "9876600001"],
            ["Badminton", "Doubles", "Men", "Open", "Ram + Ram Kumar", "9876600002"],
        ]
    )
    preview_url = f"/api/v1/festivals/{fest.slug}/registrations/import/preview/"
    commit_url = f"/api/v1/festivals/{fest.slug}/registrations/import/commit/"

    prev1 = org_client.post(preview_url, {"file": _upload(wb)}, format="multipart")
    assert prev1.status_code == 200, prev1.content
    rows1 = prev1.json()["rows"]
    arjun_row = next(r for r in rows1 if r["player_name"] == "Arjun Mehta")
    ram_rows = [r for r in rows1 if r["player_name"] == "Ram Kumar"]
    assert len(ram_rows) == 2
    assert any(w["code"] == "incomplete_pair" for r in ram_rows for w in r["warnings"])
    # Self-pair must not be counted in pairs_linked (only Arjun + Karan is a valid pair).
    assert prev1.json()["counts"]["pairs_linked"] == 1

    # Skip Arjun's half -> Karan must become looking_for_partner with incomplete_pair warning.
    from events.services.registration_excel import preview_festival_registration_import

    prev2 = preview_festival_registration_import(
        fest,
        ("split.xlsx", wb),
        skip_row_keys={arjun_row["row_key"]},
    )
    assert prev2["counts"]["pairs_linked"] == 0
    karan_prev = next(r for r in prev2["rows"] if r["player_name"] == "Karan Mehta")
    assert karan_prev["registration_action"] == "looking_for_partner"
    assert any(w["code"] == "incomplete_pair" for w in karan_prev["warnings"])

    skip_keys = json.dumps([arjun_row["row_key"]])
    committed = org_client.post(
        commit_url,
        {"file": _upload(wb), "skip_row_keys": skip_keys},
        format="multipart",
    )
    assert committed.status_code == 200, committed.content

    assert not EventRegistration.objects.filter(
        category=env["cats"]["b_men_open_d"], member__full_name="Arjun Mehta"
    ).exists()
    karan_reg = EventRegistration.objects.get(
        category=env["cats"]["b_men_open_d"], member__full_name="Karan Mehta"
    )
    assert karan_reg.needs_partner is True
    assert karan_reg.team_id is None

    ram_regs = EventRegistration.objects.filter(
        category=env["cats"]["b_men_open_d"], member__full_name="Ram Kumar"
    )
    assert ram_regs.count() == 1
    assert ram_regs[0].needs_partner is True
    assert not EventRegistration.objects.filter(
        category=env["cats"]["b_men_open_d"], team__isnull=False
    ).exists()


def test_t046_doubles_pair_already_registered_and_in_sheet_conflicts():
    env = _setup_excel_festival(slug="t046-pair-conflicts")
    fest = env["festival"]
    cat = env["cats"]["b_men_open_d"]
    org_client, _ = _user_client(
        "t046@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    # Existing active pair (Alpha, Gamma).
    alpha = create_guest_profile(full_name="Alpha One", phone="+919876601001", gender="MALE")
    gamma = create_guest_profile(full_name="Gamma Three", phone="+919876601003", gender="MALE")
    existing_team = Team.objects.create(category=cat, name="Alpha One & Gamma Three")
    TeamMember.objects.create(team=existing_team, member=alpha)
    TeamMember.objects.create(team=existing_team, member=gamma)
    EventRegistration.objects.create(category=cat, team=existing_team)

    # Existing active solo unpaired player (Solo Wait).
    solo_wait = create_guest_profile(full_name="Solo Wait", phone="+919876601004", gender="MALE")
    solo_reg = EventRegistration.objects.create(category=cat, member=solo_wait, needs_partner=True)

    # Pre-existing member Beta (not yet in category).
    create_guest_profile(full_name="Beta Two", phone="+919876601002", gender="MALE")
    create_guest_profile(full_name="Partner New", phone="+919876601005", gender="MALE")

    wb = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Age Tier",
                "Player Name",
                "Partner / Team",
                "Mobile No.",
                "Village / Unit",
            ],
            # Already paired Alpha + Beta -> must warn & skip!
            ["Badminton", "Doubles", "Men", "Open", "Alpha One + Beta Two", "", "9876601001", ""],
            # Existing exact pair (Alpha, Gamma) -> same, no warning!
            ["Badminton", "Doubles", "Men", "Open", "Alpha One", "Gamma Three", "9876601001", ""],
            ["Badminton", "Doubles", "Men", "Open", "Gamma Three", "Alpha One", "9876601003", ""],
            # Solo Wait + Partner New -> warns already_registered_solo, withdraws solo, creates pair
            ["Badminton", "Doubles", "Men", "Open", "Solo Wait", "Partner New", "9876601004", ""],
            ["Badminton", "Doubles", "Men", "Open", "Partner New", "Solo Wait", "9876601005", ""],
            # In-sheet duplicate & conflicting pair: Fresh A + Fresh B, then B + A, A + C, A solo
            ["Badminton", "Doubles", "Men", "Open", "Fresh A + Fresh B", "", "", "Unit F"],
            ["Badminton", "Doubles", "Men", "Open", "Fresh B + Fresh A", "", "", "Unit F"],
            ["Badminton", "Doubles", "Men", "Open", "Fresh A + Fresh C", "", "", "Unit F"],
            ["Badminton", "Doubles", "Men", "Open", "Fresh A", "", "", "Unit F"],
            # Solo before pair: Early Solo + Early Partner
            ["Badminton", "Doubles", "Men", "Open", "Early Solo", "", "", "Unit E"],
            ["Badminton", "Doubles", "Men", "Open", "Early Solo + Early Partner", "", "", "Unit E"],
        ]
    )
    prev = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
        {"file": _upload(wb)},
        format="multipart",
    )
    assert prev.status_code == 200, prev.content
    rows = prev.json()["rows"]

    beta_rows = [r for r in rows if r["player_name"] == "Beta Two"]
    assert beta_rows[0]["registration_action"] == "skip"
    assert any(
        w["code"] == "possible_duplicate"
        and w.get("meta", {}).get("reason") == "already_paired_in_category"
        for w in beta_rows[0]["warnings"]
    )

    solo_wait_row = next(r for r in rows if r["player_name"] == "Solo Wait")
    assert any(
        w["code"] == "possible_duplicate"
        and w.get("meta", {}).get("reason") == "already_registered_solo"
        for w in solo_wait_row["warnings"]
    )

    fresh_c_row = next(r for r in rows if r["player_name"] == "Fresh C")
    assert fresh_c_row["registration_action"] == "skip"
    assert any(
        w["code"] == "possible_duplicate"
        and w.get("meta", {}).get("reason") == "already_paired_in_sheet"
        for w in fresh_c_row["warnings"]
    )

    # Exact duplicate pair B+A, Solo Wait+Partner New, Fresh A+B, Early Solo+Partner => 3 new pairs.
    assert prev.json()["counts"]["pairs_linked"] == 3

    committed = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/commit/",
        {"file": _upload(wb)},
        format="multipart",
    )
    assert committed.status_code == 200, committed.content

    # Alpha stays in exactly 1 active pair (with Gamma), never paired with Beta.
    alpha_active_teams = EventRegistration.objects.filter(
        category=cat, team__members__member=alpha, status=EventRegistration.Status.REGISTERED
    ).distinct()
    assert alpha_active_teams.count() == 1
    assert alpha_active_teams[0].team_id == existing_team.id
    assert not EventRegistration.objects.filter(category=cat, member__full_name="Beta Two").exists()

    # Solo Wait's old solo reg withdrawn and replaced by pair with Partner New.
    solo_reg.refresh_from_db()
    assert solo_reg.status == EventRegistration.Status.WITHDRAWN
    assert (
        EventRegistration.objects.filter(
            category=cat,
            team__members__member=solo_wait,
            status=EventRegistration.Status.REGISTERED,
        )
        .distinct()
        .count()
        == 1
    )

    # Fresh A is in exactly 1 active pair (Fresh A + Fresh B), no solo dup, no Fresh C pair.
    assert (
        EventRegistration.objects.filter(
            category=cat,
            team__members__member__full_name="Fresh A",
            status=EventRegistration.Status.REGISTERED,
        )
        .distinct()
        .count()
        == 1
    )
    assert not EventRegistration.objects.filter(category=cat, member__full_name="Fresh A").exists()
    assert not EventRegistration.objects.filter(
        category=cat, team__members__member__full_name="Fresh C"
    ).exists()

    # Early Solo is in 1 active pair (Early Solo + Early Partner) and NO duplicate solo reg.
    assert (
        EventRegistration.objects.filter(
            category=cat,
            team__members__member__full_name="Early Solo",
            status=EventRegistration.Status.REGISTERED,
        )
        .distinct()
        .count()
        == 1
    )
    assert not EventRegistration.objects.filter(
        category=cat, member__full_name="Early Solo"
    ).exists()


def test_t047_team_tick_column_precedes_partner_alias():
    env = _setup_excel_festival(slug="t047-team-tick")
    fest = env["festival"]
    org_client, _ = _user_client(
        "t047@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    wb = _xlsx_bytes(
        [
            ["Game / Activity", "Group", "Age Tier", "Singles", "Doubles", "Team", "Player Name"],
            ["Badminton", "Men", "Open", "✓", "", "Yes", "Tick Team Player"],
        ]
    )
    prev = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
        {"file": _upload(wb)},
        format="multipart",
    )
    assert prev.status_code == 200, prev.content
    pdata = prev.json()
    assert "team" in pdata["columns"]["tick_formats"]
    assert "partner" not in pdata["columns"]["matched"]
    assert pdata["counts"]["expanded_entries"] == 2
    assert any("Team" in r["category_name"] for r in pdata["rows"])

    # Hindi bare "टीम" header also expands as tick column when active FORMAT block matches.
    wb_hi = _xlsx_bytes(
        [
            ["Game / Activity", "Group", "टीम", "Player Name"],
            ["Badminton", "Men", "हाँ", "Hindi Tick Player"],
        ]
    )
    prev_hi = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
        {"file": _upload(wb_hi)},
        format="multipart",
    )
    assert prev_hi.status_code == 200, prev_hi.content
    assert "team" in prev_hi.json()["columns"]["tick_formats"]
    assert "partner" not in prev_hi.json()["columns"]["matched"]

    # "Partner / Team", "Team Name", and "टीम का नाम" still map to partner.
    for hdr in ("Partner / Team", "Team Name", "टीम का नाम"):
        wb_p = _xlsx_bytes(
            [
                ["Game / Activity", "Play Format", "Group", "Player Name", hdr],
                ["Badminton", "Doubles", "Men", "Player X", "Alpha Partner"],
            ]
        )
        res = org_client.post(
            f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
            {"file": _upload(wb_p)},
            format="multipart",
        )
        assert res.status_code == 200, res.content
        assert "partner" in res.json()["columns"]["matched"]
        assert "team" not in res.json()["columns"]["tick_formats"]


def test_t048_unrecognized_and_deactivated_category_tokens_emit_warnings():
    env = _setup_excel_festival(slug="t048-tokens")
    fest = env["festival"]
    # Add a single-format activity so blank Play Format falls back and triggers Category warning.
    quiz = ActivityModule.objects.create(
        festival=fest,
        name="Quiz",
        kind=ActivityModule.Kind.CULTURAL,
        template_type=ActivityModule.TemplateType.JUDGE_RUBRIC,
        display_order=5,
    )
    _make_modular_category(quiz, env["blocks"], "singles", "mix", "open")
    # Ensure a deactivated starter block exists for Under 16 & Open group detection.
    CategoryModule.objects.get_or_create(
        dimension=CategoryModule.Dimension.AGE_TIER,
        slug="under-16",
        defaults={"name": "Under 16", "age_max": 15, "active": False},
    )
    CategoryModule.objects.get_or_create(
        dimension=CategoryModule.Dimension.GROUP,
        slug="open",
        defaults={"name": "Open", "gender": "", "active": False},
    )
    org_client, _ = _user_client(
        "t048@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    wb = _xlsx_bytes(
        [
            ["Game / Activity", "Play Format", "Group", "Age Tier", "Category", "Player Name"],
            ["Badminton", "Singles", "Open", "Under 16", "", "Deactivated Token"],
            ["Badminton", "Singles", "Mystery Group", "99+", "", "Unknown Token"],
            ["Quiz", "", "", "", "Veterans Special", "Dropped Raw Category"],
        ]
    )
    prev = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
        {"file": _upload(wb)},
        format="multipart",
    )
    assert prev.status_code == 200, prev.content
    by_name = {r["player_name"]: r for r in prev.json()["rows"]}

    deact_warns = [
        w
        for w in by_name["Deactivated Token"]["warnings"]
        if w["code"] == "unrecognized_category_token"
    ]
    assert {w["meta"]["field"] for w in deact_warns} == {"group", "age_tier"}
    assert all(w["meta"]["deactivated"] is True for w in deact_warns)

    unk_warns = [
        w
        for w in by_name["Unknown Token"]["warnings"]
        if w["code"] == "unrecognized_category_token"
    ]
    assert {w["meta"]["field"] for w in unk_warns} == {"group", "age_tier"}
    assert all(w["meta"]["deactivated"] is False for w in unk_warns)

    cat_warns = [
        w
        for w in by_name["Dropped Raw Category"]["warnings"]
        if w["code"] == "unrecognized_category_token"
    ]
    assert len(cat_warns) == 1
    assert cat_warns[0]["meta"]["field"] == "category"


def test_t051_invalid_phone_warning_code_and_preserved_on_split_rows():
    env = _setup_excel_festival(slug="t051-phone")
    fest = env["festival"]
    org_client, _ = _user_client(
        "t051@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    wb = _xlsx_bytes(
        [
            ["Game / Activity", "Play Format", "Group", "Player Name", "Mobile No."],
            ["Badminton", "Doubles", "Men", "Split One + Split Two", "not-a-phone"],
        ]
    )
    prev = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
        {"file": _upload(wb)},
        format="multipart",
    )
    assert prev.status_code == 200, prev.content
    rows = prev.json()["rows"]
    assert len(rows) == 2
    for row in rows:
        codes = [w["code"] for w in row["warnings"]]
        assert "invalid_phone" in codes
        assert "uncertain_age_dob" not in codes


def test_t052_phone_conflict_preserves_saved_phone_on_email_and_identity_matches():
    env = _setup_excel_festival(slug="t052-conflict")
    fest = env["festival"]
    org_client, _ = _user_client(
        "t052@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    email_member = create_guest_profile(full_name="Email Matched", phone="+919876602001")
    email_member.email = "email.match@example.com"
    email_member.save(update_fields=["email"])

    id_member = create_guest_profile(full_name="Identity Matched", phone="+919876602002")
    id_member.father_or_spouse_name = "Mohan Lal"
    id_member.village_unit = "West Village"
    id_member.save(update_fields=["father_or_spouse_name", "village_unit"])

    wb = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Player Name",
                "Email",
                "Father's / Husband's Name",
                "Village / Unit",
                "Mobile No.",
            ],
            [
                "Badminton",
                "Singles",
                "Men",
                "Email Matched",
                "email.match@example.com",
                "",
                "",
                "9999900011",
            ],
            [
                "Chess",
                "Singles",
                "Mix",
                "Identity Matched",
                "",
                "Mohan Lal",
                "West Village",
                "9999900022",
            ],
        ]
    )
    prev = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
        {"file": _upload(wb)},
        format="multipart",
    )
    assert prev.status_code == 200, prev.content
    by_name = {r["player_name"]: r for r in prev.json()["rows"]}
    for nm in ("Email Matched", "Identity Matched"):
        assert any(w["code"] == "phone_conflict" for w in by_name[nm]["warnings"])
        assert by_name[nm]["member_action"] == "same"

    committed = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/commit/",
        {"file": _upload(wb)},
        format="multipart",
    )
    assert committed.status_code == 200, committed.content
    email_member.refresh_from_db()
    id_member.refresh_from_db()
    assert email_member.phone == "+919876602001"
    assert id_member.phone == "+919876602002"


def test_t053_cap_check_includes_waiting_registration_requests():
    from events.models import RegistrationRequest

    env = _setup_excel_festival(slug="t053-waiting-cap")
    fest = env["festival"]
    org_client, _ = _user_client(
        "t053@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    matched_p = create_guest_profile(full_name="Wait Matched", phone="+919876603001")
    EventRegistration.objects.create(category=env["cats"]["b_men_open_s"], member=matched_p)
    RegistrationRequest.objects.create(
        festival=fest,
        reference_code="WAIT-REQ-1",
        matched_member=matched_p,
        full_name="Wait Matched",
        phone="+919876603001",
        status=RegistrationRequest.Status.WAITING,
        items=[{"category_id": str(env["cats"]["c_mix_open_s"].id)}],
    )
    # Also an unmatched WAITING request for a new player (2 waiting sports -> 3rd triggers cap).
    RegistrationRequest.objects.create(
        festival=fest,
        reference_code="WAIT-REQ-2",
        full_name="Wait Unmatched",
        father_or_spouse_name="Ramesh",
        village_unit="North",
        phone="+919876603002",
        status=RegistrationRequest.Status.WAITING,
        items=[
            {"category_id": str(env["cats"]["b_men_open_s"].id)},
            {"category_id": str(env["cats"]["c_mix_open_s"].id)},
        ],
    )

    wb = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Player Name",
                "Father's / Husband's Name",
                "Village / Unit",
                "Mobile No.",
            ],
            ["Carrom", "Singles", "Mix", "Wait Matched", "", "", "9876603001"],
            ["Carrom", "Singles", "Mix", "Wait Unmatched", "Ramesh", "North", "9876603002"],
        ]
    )
    prev = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
        {"file": _upload(wb)},
        format="multipart",
    )
    assert prev.status_code == 200, prev.content
    by_name = {r["player_name"]: r for r in prev.json()["rows"]}
    assert any(w["code"] == "cap_exceeded" for w in by_name["Wait Matched"]["warnings"])
    assert any(w["code"] == "cap_exceeded" for w in by_name["Wait Unmatched"]["warnings"])


def test_t054_commit_and_preview_query_counts_stay_batched(django_assert_num_queries):
    from events.services.registration_excel import (
        commit_festival_registration_import,
        preview_festival_registration_import,
    )

    env = _setup_excel_festival(slug="t054-batch")
    fest = env["festival"]
    # Seed 10 existing solo players + 2 pairs so commit exercises lookups without per-row SELECTs.
    for i in range(10):
        m = create_guest_profile(full_name=f"Seed Solo {i}", phone=f"+9198766040{i:02d}")
        EventRegistration.objects.create(category=env["cats"]["b_mix_open_s"], member=m)
    rows = [
        ["Game / Activity", "Play Format", "Group", "Player Name", "Mobile No.", "Notes"],
        *[
            ["Badminton", "Singles", "Mix", f"Seed Solo {i}", f"98766040{i:02d}", ""]
            for i in range(10)
        ],
    ]
    wb = _xlsx_bytes(rows)

    # Preview runs constant queries (categories w/ module__festival, blocks, members, regs, etc.).
    with django_assert_num_queries(7):
        prev = preview_festival_registration_import(fest, ("batch.xlsx", wb))
    assert prev["counts"]["registrations_same"] == 10
    assert prev["counts"]["registrations_update"] == 0

    # Commit for 10 unchanged rows performs zero per-row SELECTs (bounded <= 16 total).
    with django_assert_num_queries(16, exact=False):
        res = commit_festival_registration_import(fest, ("batch.xlsx", wb), actor=None)
    assert res["saved"] is True


def test_t055_existing_team_updates_do_not_live_lock_and_deduplicate_new_teams():
    env = _setup_excel_festival(slug="t055-teams")
    fest = env["festival"]
    team_cat = _make_modular_category(env["badminton"], env["blocks"], "team", "men", "open")
    org_client, _ = _user_client(
        "t055@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    m1 = create_guest_profile(full_name="Tiger One", phone="+919876605001")
    m2 = create_guest_profile(full_name="Tiger Two", phone="+919876605002")
    existing_team = Team.objects.create(category=team_cat, name="Alpha Tigers", captain_member=m1)
    TeamMember.objects.create(team=existing_team, member=m1)
    TeamMember.objects.create(team=existing_team, member=m2)
    team_reg = EventRegistration.objects.create(
        category=team_cat, team=existing_team, notes="Old note"
    )
    # Mark Badminton LIVE -> updates to existing team MUST succeed, brand-new teams lock.
    env["badminton"].live_status = ActivityModule.LiveStatus.LIVE
    env["badminton"].save(update_fields=["live_status"])

    unchanged_wb = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Player Name",
                "Partner / Team",
                "Mobile No.",
            ],
            ["Badminton", "Team", "Men", "Tiger One", "Alpha Tigers", "9876605001"],
            ["Badminton", "Team", "Men", "Tiger Two", "Alpha Tigers", "9876605002"],
        ]
    )
    prev_same = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
        {"file": _upload(unchanged_wb)},
        format="multipart",
    )
    assert prev_same.status_code == 200, prev_same.content
    assert prev_same.json()["counts"]["problems"] == 0
    assert prev_same.json()["counts"]["registrations_new"] == 0
    assert prev_same.json()["counts"]["registrations_same"] == 2

    # Adding a 3rd player + updated note on the existing LIVE team reports update & commits cleanly!
    update_wb = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Player Name",
                "Partner / Team",
                "Mobile No.",
                "Notes",
            ],
            ["Badminton", "Team", "Men", "Tiger One", "Alpha Tigers", "9876605001", "Roster v2"],
            ["Badminton", "Team", "Men", "Tiger Two", "Alpha Tigers", "9876605002", "Captain"],
            ["Badminton", "Team", "Men", "Tiger Three", "Alpha Tigers", "9876605003", ""],
        ]
    )
    prev_upd = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
        {"file": _upload(update_wb)},
        format="multipart",
    )
    assert prev_upd.status_code == 200, prev_upd.content
    assert prev_upd.json()["counts"]["problems"] == 0
    assert prev_upd.json()["counts"]["registrations_update"] == 1
    commit_upd = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/commit/",
        {"file": _upload(update_wb)},
        format="multipart",
    )
    assert commit_upd.status_code == 200, commit_upd.content
    team_reg.refresh_from_db()
    # T070 & T071: version bumped and distinct notes joined with "; ".
    assert team_reg.version >= 2
    assert team_reg.notes == "Roster v2; Captain"
    assert existing_team.members.count() == 3

    # Brand-new 3-row team on UPCOMING activity counts registrations_new == 1 (deduped).
    chess_team_cat = _make_modular_category(env["chess"], env["blocks"], "team", "mix", "open")
    assert chess_team_cat is not None
    new_team_wb = _xlsx_bytes(
        [
            ["Game / Activity", "Play Format", "Group", "Player Name", "Partner / Team"],
            ["Chess", "Team", "Mix", "Rook A", "Checkmate Club"],
            ["Chess", "Team", "Mix", "Rook B", "Checkmate Club"],
            ["Chess", "Team", "Mix", "Rook C", "Checkmate Club"],
        ]
    )
    prev_new = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
        {"file": _upload(new_team_wb)},
        format="multipart",
    )
    assert prev_new.status_code == 200, prev_new.content
    assert prev_new.json()["counts"]["registrations_new"] == 1
    assert prev_new.json()["counts"]["registrations_same"] == 2


def test_t056_broken_mutual_withdrawal_reconciles_team_and_unchanged_reports_same():
    env = _setup_excel_festival(slug="t056-withdraw-reconcile")
    fest = env["festival"]
    cat = env["cats"]["b_men_open_d"]
    org_client, _ = _user_client(
        "t056@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    alice = create_guest_profile(full_name="Alice Pair", phone="+919876606001")
    bob = create_guest_profile(full_name="Bob Pair", phone="+919876606002")
    pair_team = Team.objects.create(category=cat, name="Alice Pair & Bob Pair")
    TeamMember.objects.create(team=pair_team, member=alice)
    TeamMember.objects.create(team=pair_team, member=bob)
    pair_reg = EventRegistration.objects.create(category=cat, team=pair_team)

    # Row 1 withdraws pair_reg with broken partner spelling; Row 2 says Registered -> NO solo dup!
    broken_wb = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Player Name",
                "Partner / Team",
                "Status",
                "Mobile No.",
            ],
            ["Badminton", "Doubles", "Men", "Alice Pair", "Bobb Typo", "Withdrawn", "9876606001"],
            ["Badminton", "Doubles", "Men", "Bob Pair", "Alice Typo", "Registered", "9876606002"],
        ]
    )
    res = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/commit/",
        {"file": _upload(broken_wb)},
        format="multipart",
    )
    assert res.status_code == 200, res.content
    pair_reg.refresh_from_db()
    assert pair_reg.status == EventRegistration.Status.WITHDRAWN
    assert EventRegistration.objects.filter(category=cat).count() == 1

    # Re-importing already-WITHDRAWN broken pair rows with Status=Withdrawn -> still 0 solo dups!
    already_withdrawn_wb = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Player Name",
                "Partner / Team",
                "Status",
                "Mobile No.",
            ],
            ["Badminton", "Doubles", "Men", "Alice Pair", "Bobb Typo", "Withdrawn", "9876606001"],
            ["Badminton", "Doubles", "Men", "Bob Pair", "Alice Typo", "Withdrawn", "9876606002"],
        ]
    )
    res2 = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/commit/",
        {"file": _upload(already_withdrawn_wb)},
        format="multipart",
    )
    assert res2.status_code == 200, res2.content
    assert EventRegistration.objects.filter(category=cat).count() == 1

    # Unchanged solo registration reports "same" in preview, not "update".
    solo = create_guest_profile(full_name="Unchanged Solo", phone="+919876606003")
    EventRegistration.objects.create(
        category=env["cats"]["c_mix_open_s"],
        member=solo,
        status=EventRegistration.Status.REGISTERED,
        notes="Steady note",
    )
    same_wb = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Player Name",
                "Mobile No.",
                "Status",
                "Notes",
            ],
            [
                "Chess",
                "Singles",
                "Mix",
                "Unchanged Solo",
                "9876606003",
                "Registered",
                "Steady note",
            ],
        ]
    )
    prev_same = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
        {"file": _upload(same_wb)},
        format="multipart",
    )
    assert prev_same.status_code == 200, prev_same.content
    assert prev_same.json()["counts"]["registrations_same"] == 1
    assert prev_same.json()["counts"]["registrations_update"] == 0


def test_t069_t070_t071_serial_date_age_group_template_demographics_and_notes():
    env = _setup_excel_festival(slug="t069-71")
    fest = env["festival"]
    org_client, _ = _user_client(
        "t069@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )

    # T070: existing member with blank age_group gets derived age_group saved when DOB is added.
    no_dob = create_guest_profile(full_name="Blank AgeGroup", phone="+919876607001")
    assert no_dob.age_group == ""

    long_note = "N" * 520
    wb = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Player Name",
                "Gender",
                "Date of Birth",
                "Mobile No.",
                "Notes",
                "Partner / Team",
                "Village / Unit",
            ],
            # T069: Excel serial date 25 (1900-01-24, >125 yrs) must NOT parse as DOB;
            # serial date 200 (1900-07-18, >125 yrs and >120 age) must warn uncertain_age_dob!
            ["Chess", "Singles", "Mix", "Serial Date 25", "", 25, "", "", "", ""],
            ["Chess", "Singles", "Mix", "Serial Date Bad", "", 200, "", "", "", ""],
            # T070: set DOB on existing member with blank age_group
            [
                "Chess",
                "Singles",
                "Mix",
                "Blank AgeGroup",
                "Male",
                "1990-06-15",
                "9876607001",
                "",
                "",
                "",
            ],
            # T071: >500-char notes emit notes_truncated warning
            ["Carrom", "Singles", "Mix", "Long Note Player", "", "", "", long_note, "", ""],
            # T071: demographics merged across rows (shared village) -> split Mix Doubles warns!
            ["Chess", "Singles", "Mix", "Demo Alpha", "Male", "", "9876607011", "", "", "Club A"],
            ["Chess", "Singles", "Mix", "Demo Beta", "Male", "", "9876607012", "", "", "Club A"],
            ["Badminton", "Doubles", "Mix", "Demo Alpha + Demo Beta", "", "", "", "", "", "Club A"],
            # T071: paired distinct notes joined with "; "
            [
                "Badminton",
                "Doubles",
                "Men",
                "Note A",
                "Male",
                "",
                "9876607021",
                "Prefers morning",
                "Note B",
                "",
            ],
            [
                "Badminton",
                "Doubles",
                "Men",
                "Note B",
                "Male",
                "",
                "9876607022",
                "Needs shuttle",
                "Note A",
                "",
            ],
        ]
    )
    wb_bytes = wb

    prev = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
        {"file": _upload(wb_bytes)},
        format="multipart",
    )
    assert prev.status_code == 200, prev.content
    rows = prev.json()["rows"]

    from events.services.registration_excel import _try_parse_date

    assert _try_parse_date(25, date(2027, 1, 15)) == (None, True)
    serial25_row = next(r for r in rows if r["player_name"] == "Serial Date 25")
    assert serial25_row["parsed_dob"] is None
    assert serial25_row["parsed_age"] == 25

    serial_row = next(r for r in rows if r["player_name"] == "Serial Date Bad")
    assert serial_row["parsed_dob"] is None
    assert any(w["code"] == "uncertain_age_dob" for w in serial_row["warnings"])

    long_row = next(r for r in rows if r["player_name"] == "Long Note Player")
    assert any(w["code"] == "notes_truncated" for w in long_row["warnings"])

    demo_split = [r for r in rows if r.get("split_from") == "Demo Alpha + Demo Beta"]
    assert len(demo_split) == 2
    assert all(
        any(w["code"] == "mixed_doubles_same_gender" for w in r["warnings"]) for r in demo_split
    )

    committed = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/commit/",
        {"file": _upload(wb_bytes)},
        format="multipart",
    )
    assert committed.status_code == 200, committed.content

    no_dob.refresh_from_db()
    assert no_dob.date_of_birth == date(1990, 6, 15)
    assert no_dob.age_group != ""

    note_pair_reg = EventRegistration.objects.get(
        category=env["cats"]["b_men_open_d"], team__members__member__full_name="Note A"
    )
    assert note_pair_reg.notes == "Prefers morning; Needs shuttle"

    # T071: template.xlsx leaves Group optional (no "*").
    tmpl_res = org_client.get(f"/api/v1/festivals/{fest.slug}/registrations/template.xlsx")
    assert tmpl_res.status_code == 200
    tmpl_ws = load_workbook(io.BytesIO(tmpl_res.content))["Entries"]
    raw_headers = [str(c.value or "") for c in tmpl_ws[1]]
    assert "Group" in raw_headers
    assert "Group *" not in raw_headers
    assert "Game / Activity *" in raw_headers
    assert "Play Format *" in raw_headers
    assert "Player Name *" in raw_headers


def test_t070_adding_team_member_bumps_registration_version_and_updated_at():
    env = _setup_excel_festival(slug="t070-team-ver")
    fest = env["festival"]
    team_cat = _make_modular_category(env["badminton"], env["blocks"], "team", "men", "open")
    org_client, _ = _user_client(
        "t070@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    m1 = create_guest_profile(full_name="Squad One", phone="+919876608001")
    team = Team.objects.create(category=team_cat, name="Squad FC", captain_member=m1)
    TeamMember.objects.create(team=team, member=m1)
    reg = EventRegistration.objects.create(category=team_cat, team=team)
    old_version = reg.version
    old_updated_at = reg.updated_at

    wb = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Player Name",
                "Partner / Team",
                "Mobile No.",
            ],
            ["Badminton", "Team", "Men", "Squad One", "Squad FC", "9876608001"],
            ["Badminton", "Team", "Men", "Squad Two", "Squad FC", "9876608002"],
        ]
    )
    res = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/commit/",
        {"file": _upload(wb)},
        format="multipart",
    )
    assert res.status_code == 200, res.content
    reg.refresh_from_db()
    assert team.members.count() == 2
    assert reg.version == old_version + 1
    assert reg.updated_at >= old_updated_at


# ---------------------------------------------------------------------------
# Phase 9 convergence regression tests (T074, T075, T078, T079, T084-T086)
# ---------------------------------------------------------------------------


def test_t074_team_header_distinguishes_tick_column_from_team_names():
    env = _setup_excel_festival(slug="t074-team-hdr")
    fest = env["festival"]
    _make_modular_category(env["badminton"], env["blocks"], "team", "men", "open")
    org_client, _ = _user_client(
        "t074@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    preview_url = f"/api/v1/festivals/{fest.slug}/registrations/import/preview/"
    commit_url = f"/api/v1/festivals/{fest.slug}/registrations/import/commit/"

    # (a) Singles | Doubles | Team with ✓ ticks expands all 3 formats.
    wb_ticks = _xlsx_bytes(
        [
            ["Game / Activity", "Group", "Age Tier", "Singles", "Doubles", "Team", "Player Name"],
            ["Badminton", "Men", "Open", "✓", "✓", "✓", "All Three Tick"],
        ]
    )
    prev_ticks = org_client.post(
        preview_url, {"file": _upload(wb_ticks, "ticks.xlsx")}, format="multipart"
    )
    assert prev_ticks.status_code == 200, prev_ticks.content
    pdata_ticks = prev_ticks.json()
    assert set(pdata_ticks["columns"]["tick_formats"]) == {"singles", "doubles", "team"}
    assert pdata_ticks["counts"]["expanded_entries"] == 3

    # (b) Team column containing real team names routes to partner, tick_formats == [].
    wb_names = _xlsx_bytes(
        [
            ["Player Name", "Game / Activity", "Play Format", "Team"],
            ["Tiger Captain", "Badminton", "Team", "Sagwara Tigers"],
            ["Tiger Wing", "Badminton", "Team", "Sagwara Tigers"],
        ]
    )
    prev_names = org_client.post(
        preview_url, {"file": _upload(wb_names, "names.xlsx")}, format="multipart"
    )
    assert prev_names.status_code == 200, prev_names.content
    pdata_names = prev_names.json()
    assert pdata_names["columns"]["tick_formats"] == []
    assert "partner" in pdata_names["columns"]["matched"]
    assert pdata_names["counts"]["problems"] == 0

    commit_names = org_client.post(
        commit_url,
        {"file": _upload(wb_names, "names.xlsx"), "create_missing_categories": "true"},
        format="multipart",
    )
    assert commit_names.status_code == 200, commit_names.content
    created_team = Team.objects.get(name="Sagwara Tigers")
    assert created_team.members.count() == 2

    # Slash compound "Club / Team" with team names and all-blank "Team" also route to partner.
    for hdr, val in (("Club / Team", "Sagwara Lions"), ("Team", ""), ("टीम", "सगवाड़ा टीम")):
        wb_other = _xlsx_bytes(
            [
                ["Player Name", "Game / Activity", "Play Format", hdr],
                ["Other Player", "Badminton", "Team", val],
            ]
        )
        res = org_client.post(
            preview_url, {"file": _upload(wb_other, "other.xlsx")}, format="multipart"
        )
        assert res.status_code == 200, res.content
        assert res.json()["columns"]["tick_formats"] == []
        assert "partner" in res.json()["columns"]["matched"]

    # Blank Singles/Doubles tick columns stay recognized as tick columns (not partner).
    wb_empty_sd = _xlsx_bytes(
        [
            ["Player Name", "Game / Activity", "Play Format", "Singles", "Doubles"],
            ["Empty Tick", "Badminton", "Singles", "", "—"],
        ]
    )
    res_sd = org_client.post(
        preview_url, {"file": _upload(wb_empty_sd, "sd.xlsx")}, format="multipart"
    )
    assert res_sd.status_code == 200, res_sd.content
    assert set(res_sd.json()["columns"]["tick_formats"]) == {"singles", "doubles"}


def test_t075_reactivation_conflict_and_active_pair_index_priority():
    from datetime import timedelta

    from django.utils import timezone

    env = _setup_excel_festival(slug="t075-reactivate")
    fest = env["festival"]
    cat = env["cats"]["b_men_open_d"]
    org_client, _ = _user_client(
        "t075@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    preview_url = f"/api/v1/festivals/{fest.slug}/registrations/import/preview/"
    commit_url = f"/api/v1/festivals/{fest.slug}/registrations/import/commit/"

    a = create_guest_profile(full_name="Player A", phone="+919876701001", gender="MALE")
    b = create_guest_profile(full_name="Player B", phone="+919876701002", gender="MALE")
    c = create_guest_profile(full_name="Player C", phone="+919876701003", gender="MALE")

    # WITHDRAWN (A, B) + active (A, C) in same category.
    team_ab = Team.objects.create(category=cat, name="Player A & Player B")
    TeamMember.objects.create(team=team_ab, member=a)
    TeamMember.objects.create(team=team_ab, member=b)
    reg_ab_withdrawn = EventRegistration.objects.create(
        category=cat, team=team_ab, status=EventRegistration.Status.WITHDRAWN
    )

    team_ac = Team.objects.create(category=cat, name="Player A & Player C")
    TeamMember.objects.create(team=team_ac, member=a)
    TeamMember.objects.create(team=team_ac, member=c)
    reg_ac_active = EventRegistration.objects.create(
        category=cat, team=team_ac, status=EventRegistration.Status.REGISTERED
    )

    # Import A + B with Status=Registered -> MUST skip reactivation in both preview and commit!
    wb_reactivate = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Age Tier",
                "Player Name",
                "Partner / Team",
                "Status",
                "Mobile No.",
            ],
            [
                "Badminton",
                "Doubles",
                "Men",
                "Open",
                "Player A",
                "Player B",
                "Registered",
                "9876701001",
            ],
            [
                "Badminton",
                "Doubles",
                "Men",
                "Open",
                "Player B",
                "Player A",
                "Registered",
                "9876701002",
            ],
        ]
    )
    prev = org_client.post(preview_url, {"file": _upload(wb_reactivate)}, format="multipart")
    assert prev.status_code == 200, prev.content
    rows = prev.json()["rows"]
    assert all(r["registration_action"] == "skip" for r in rows)
    assert all(
        any(
            w["code"] == "possible_duplicate"
            and w.get("meta", {}).get("reason") == "already_paired_in_category"
            for w in r["warnings"]
        )
        for r in rows
    )
    assert prev.json()["counts"]["pairs_linked"] == 0

    committed = org_client.post(commit_url, {"file": _upload(wb_reactivate)}, format="multipart")
    assert committed.status_code == 200, committed.content
    reg_ab_withdrawn.refresh_from_db()
    reg_ac_active.refresh_from_db()
    assert reg_ab_withdrawn.status == EventRegistration.Status.WITHDRAWN
    assert reg_ac_active.status == EventRegistration.Status.REGISTERED
    assert (
        EventRegistration.objects.filter(
            category=cat,
            team__members__member=a,
            status=EventRegistration.Status.REGISTERED,
        )
        .distinct()
        .count()
        == 1
    )

    # Active-first indexing: newer WITHDRAWN duplicate (A, C) must NOT shadow older active (A, C).
    team_ac_dup = Team.objects.create(category=cat, name="Player A & Player C Dup")
    TeamMember.objects.create(team=team_ac_dup, member=a)
    TeamMember.objects.create(team=team_ac_dup, member=c)
    reg_ac_withdrawn_newer = EventRegistration.objects.create(
        category=cat, team=team_ac_dup, status=EventRegistration.Status.WITHDRAWN
    )
    EventRegistration.objects.filter(pk=reg_ac_active.pk).update(
        updated_at=timezone.now() - timedelta(days=2)
    )
    EventRegistration.objects.filter(pk=reg_ac_withdrawn_newer.pk).update(updated_at=timezone.now())

    wb_ac = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Age Tier",
                "Player Name",
                "Partner / Team",
                "Status",
                "Mobile No.",
            ],
            [
                "Badminton",
                "Doubles",
                "Men",
                "Open",
                "Player A",
                "Player C",
                "Registered",
                "9876701001",
            ],
            [
                "Badminton",
                "Doubles",
                "Men",
                "Open",
                "Player C",
                "Player A",
                "Registered",
                "9876701003",
            ],
        ]
    )
    prev_ac = org_client.post(preview_url, {"file": _upload(wb_ac)}, format="multipart")
    assert prev_ac.status_code == 200, prev_ac.content
    assert all(r["registration_action"] == "same" for r in prev_ac.json()["rows"])
    assert prev_ac.json()["counts"]["registrations_update"] == 0

    commit_ac = org_client.post(commit_url, {"file": _upload(wb_ac)}, format="multipart")
    assert commit_ac.status_code == 200, commit_ac.content
    reg_ac_active.refresh_from_db()
    reg_ac_withdrawn_newer.refresh_from_db()
    assert reg_ac_active.status == EventRegistration.Status.REGISTERED
    assert reg_ac_withdrawn_newer.status == EventRegistration.Status.WITHDRAWN


def test_t078_http_preview_forwards_skip_row_keys():
    env = _setup_excel_festival(slug="t078-preview-skip")
    fest = env["festival"]
    org_client, _ = _user_client(
        "t078@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    preview_url = f"/api/v1/festivals/{fest.slug}/registrations/import/preview/"
    wb = _xlsx_bytes(
        [
            ["Game / Activity", "Play Format", "Group", "Age Tier", "Player Name", "Mobile No."],
            ["Badminton", "Doubles", "Men", "Open", "Split A + Split B", "9876702001"],
        ]
    )
    first = org_client.post(preview_url, {"file": _upload(wb)}, format="multipart")
    assert first.status_code == 200, first.content
    assert first.json()["counts"]["pairs_linked"] == 1
    half_a_key = next(r["row_key"] for r in first.json()["rows"] if r["player_name"] == "Split A")

    second = org_client.post(
        preview_url,
        {"file": _upload(wb), "skip_row_keys": json.dumps([half_a_key])},
        format="multipart",
    )
    assert second.status_code == 200, second.content
    sdata = second.json()
    assert sdata["counts"]["pairs_linked"] == 0
    assert sdata["counts"]["looking_for_partner"] == 1
    survivor = next(r for r in sdata["rows"] if r["player_name"] == "Split B")
    assert survivor["registration_action"] == "looking_for_partner"
    assert any(w["code"] == "incomplete_pair" for w in survivor["warnings"])

    bad = org_client.post(
        preview_url,
        {"file": _upload(wb), "skip_row_keys": "{not-json"},
        format="multipart",
    )
    assert bad.status_code == 400


def test_t079_preview_matches_already_withdrawn_team_on_broken_mutual_withdrawal():
    env = _setup_excel_festival(slug="t079-withdrawn-team")
    fest = env["festival"]
    cat = env["cats"]["b_men_open_d"]
    org_client, _ = _user_client(
        "t079@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    alice = create_guest_profile(full_name="W Alice", phone="+919876703001")
    bob = create_guest_profile(full_name="W Bob", phone="+919876703002")
    pair_team = Team.objects.create(category=cat, name="W Alice & W Bob")
    TeamMember.objects.create(team=pair_team, member=alice)
    TeamMember.objects.create(team=pair_team, member=bob)
    EventRegistration.objects.create(
        category=cat, team=pair_team, status=EventRegistration.Status.WITHDRAWN
    )
    # Mark Badminton LIVE so any false "new" detection would trip activity_live_locked.
    env["badminton"].live_status = ActivityModule.LiveStatus.LIVE
    env["badminton"].save(update_fields=["live_status"])

    wb = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Player Name",
                "Partner / Team",
                "Status",
                "Mobile No.",
            ],
            ["Badminton", "Doubles", "Men", "W Alice", "W Bobb Typo", "Withdrawn", "9876703001"],
            ["Badminton", "Doubles", "Men", "W Bob", "W Alice Typo", "Withdrawn", "9876703002"],
        ]
    )
    prev = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
        {"file": _upload(wb)},
        format="multipart",
    )
    assert prev.status_code == 200, prev.content
    pdata = prev.json()
    assert pdata["counts"]["problems"] == 0
    assert pdata["counts"]["registrations_new"] == 0
    assert pdata["counts"]["registrations_same"] == 2

    commit = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/commit/",
        {"file": _upload(wb)},
        format="multipart",
    )
    assert commit.status_code == 200, commit.content
    assert EventRegistration.objects.filter(category=cat).count() == 1


def test_t084_pair_conflict_only_drafts_skip_guest_member_creation():
    env = _setup_excel_festival(slug="t084-skip-guest")
    fest = env["festival"]
    org_client, _ = _user_client(
        "t084@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    existing_only = create_guest_profile(full_name="Conflict Existing", phone="+919876704009")
    existing_only.village_unit = "Old Unit"
    existing_only.save(update_fields=["village_unit"])

    # Seed existing active pair (Anchor A, Partner B) so Conflict Existing / New Ghost conflict.
    anchor_a = create_guest_profile(full_name="Anchor A", phone="+919876704001")
    partner_b = create_guest_profile(full_name="Partner B", phone="+919876704002")
    t = Team.objects.create(category=env["cats"]["b_men_open_d"], name="Anchor A & Partner B")
    TeamMember.objects.create(team=t, member=anchor_a)
    TeamMember.objects.create(team=t, member=partner_b)
    EventRegistration.objects.create(category=env["cats"]["b_men_open_d"], team=t)

    wb = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Player Name",
                "Partner / Team",
                "Mobile No.",
                "Village / Unit",
            ],
            ["Badminton", "Doubles", "Men", "Anchor A", "Ghost Guest", "9876704001", ""],
            ["Badminton", "Doubles", "Men", "Ghost Guest", "Anchor A", "9876704008", "Ghost Unit"],
            [
                "Badminton",
                "Doubles",
                "Men",
                "Anchor A + Conflict Existing",
                "",
                "9876704001",
                "New Unit",
            ],
            # Player with BOTH a conflict draft and a valid Chess row IS created.
            ["Badminton", "Doubles", "Men", "Anchor A + Dual Player", "", "9876704001", ""],
            ["Chess", "Singles", "Mix", "Dual Player", "", "9876704010", "Chess Unit"],
        ]
    )
    prev = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
        {"file": _upload(wb)},
        format="multipart",
    )
    assert prev.status_code == 200, prev.content
    assert prev.json()["counts"]["members_new"] == 1  # Dual Player only (not Ghost Guest)

    commit = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/commit/",
        {"file": _upload(wb)},
        format="multipart",
    )
    assert commit.status_code == 200, commit.content
    assert not MemberProfile.objects.filter(full_name="Ghost Guest").exists()
    assert MemberProfile.objects.filter(full_name="Dual Player").exists()
    existing_only.refresh_from_db()
    assert existing_only.village_unit == "Old Unit"


def test_t085_team_by_cat_name_active_first_and_unique_team_update_count():
    from datetime import timedelta

    from django.utils import timezone

    env = _setup_excel_festival(slug="t085-team-update")
    fest = env["festival"]
    team_cat = _make_modular_category(env["badminton"], env["blocks"], "team", "men", "open")
    org_client, _ = _user_client(
        "t085@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    players = [
        create_guest_profile(full_name=f"Five Player {i}", phone=f"+91987670500{i}")
        for i in range(1, 6)
    ]
    active_team = Team.objects.create(
        category=team_cat, name="Unity Five", captain_member=players[0]
    )
    for p in players:
        TeamMember.objects.create(team=active_team, member=p)
    active_reg = EventRegistration.objects.create(
        category=team_cat, team=active_team, status=EventRegistration.Status.REGISTERED
    )
    EventRegistration.objects.filter(pk=active_reg.pk).update(
        updated_at=timezone.now() - timedelta(days=2)
    )

    # Newer WITHDRAWN duplicate team with the exact same name must NOT shadow active_team!
    dup_team = Team.objects.create(category=team_cat, name="Unity Five")
    dup_reg = EventRegistration.objects.create(
        category=team_cat, team=dup_team, status=EventRegistration.Status.WITHDRAWN
    )
    EventRegistration.objects.filter(pk=dup_reg.pk).update(updated_at=timezone.now())

    wb = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Player Name",
                "Partner / Team",
                "Mobile No.",
                "Notes",
            ],
            *[
                [
                    "Badminton",
                    "Team",
                    "Men",
                    p.full_name,
                    "Unity Five",
                    f"987670500{i}",
                    "Updated roster note",
                ]
                for i, p in enumerate(players, start=1)
            ],
        ]
    )
    prev = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/preview/",
        {"file": _upload(wb)},
        format="multipart",
    )
    assert prev.status_code == 200, prev.content
    assert prev.json()["counts"]["registrations_update"] == 1

    commit = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registrations/import/commit/",
        {"file": _upload(wb)},
        format="multipart",
    )
    assert commit.status_code == 200, commit.content
    active_reg.refresh_from_db()
    dup_reg.refresh_from_db()
    assert active_reg.notes == "Updated roster note"
    assert dup_reg.notes == ""


def test_t086_minor_excel_edge_cases():
    from datetime import datetime

    from events.services.registration_excel import _try_parse_date

    # (d) 125-year guard applies to Python date and datetime objects.
    eval_day = date(2027, 1, 15)
    assert _try_parse_date(date(1890, 1, 1), eval_day) == (None, True)
    assert _try_parse_date(datetime(1890, 1, 1, 12, 0), eval_day) == (None, True)
    assert _try_parse_date(date(1990, 6, 15), eval_day) == (date(1990, 6, 15), False)
    assert _try_parse_date(datetime(1990, 6, 15, 9, 30), eval_day) == (date(1990, 6, 15), False)

    env = _setup_excel_festival(slug="t086-edges")
    fest = env["festival"]
    org_client, _ = _user_client(
        "t086@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    preview_url = f"/api/v1/festivals/{fest.slug}/registrations/import/preview/"
    commit_url = f"/api/v1/festivals/{fest.slug}/registrations/import/commit/"

    # (a) unrecognized_category_token wording references matched explicit Category, not "Mix".
    wb_cat = _xlsx_bytes(
        [
            ["Game / Activity", "Play Format", "Group", "Age Tier", "Category", "Player Name"],
            [
                "Badminton",
                "Singles",
                "MysteryGroup",
                "MysteryAge",
                env["cats"]["b_men_open_s"].name,
                "Explicit Cat Player",
            ],
        ]
    )
    prev_cat = org_client.post(preview_url, {"file": _upload(wb_cat)}, format="multipart")
    assert prev_cat.status_code == 200, prev_cat.content
    tok_warns = [
        w
        for w in prev_cat.json()["rows"][0]["warnings"]
        if w["code"] == "unrecognized_category_token"
    ]
    assert len(tok_warns) == 2
    for w in tok_warns:
        assert "defaulted to 'Mix'" not in w["detail"]
        assert "defaulted to 'Open'" not in w["detail"]
        assert env["cats"]["b_men_open_s"].display_name in w["detail"]

    # (b) withdrawn_in_commit joins distinct non-empty notes instead of overwriting.
    cat_d = env["cats"]["b_men_open_d"]
    p1 = create_guest_profile(full_name="NoteW One", phone="+919876706001")
    p2 = create_guest_profile(full_name="NoteW Two", phone="+919876706002")
    t_w = Team.objects.create(category=cat_d, name="NoteW One & NoteW Two")
    TeamMember.objects.create(team=t_w, member=p1)
    TeamMember.objects.create(team=t_w, member=p2)
    reg_w = EventRegistration.objects.create(category=cat_d, team=t_w)

    wb_withdraw = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Player Name",
                "Partner / Team",
                "Status",
                "Notes",
                "Mobile No.",
            ],
            [
                "Badminton",
                "Doubles",
                "Men",
                "NoteW One",
                "NoteW Two Typo",
                "Withdrawn",
                "First withdrew",
                "9876706001",
            ],
            [
                "Badminton",
                "Doubles",
                "Men",
                "NoteW Two",
                "NoteW One Typo",
                "Registered",
                "Second note",
                "9876706002",
            ],
        ]
    )
    res_w = org_client.post(commit_url, {"file": _upload(wb_withdraw)}, format="multipart")
    assert res_w.status_code == 200, res_w.content
    reg_w.refresh_from_db()
    assert reg_w.status == EventRegistration.Status.WITHDRAWN
    assert reg_w.notes == "First withdrew; Second note"

    # (c) Joined paired and team notes > 500 chars emit notes_truncated warning.
    team_cat = _make_modular_category(env["badminton"], env["blocks"], "team", "men", "open")
    assert team_cat is not None
    wb_trunc = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Player Name",
                "Partner / Team",
                "Notes",
            ],
            ["Badminton", "Doubles", "Men", "Long Pair A", "Long Pair B", "A" * 300],
            ["Badminton", "Doubles", "Men", "Long Pair B", "Long Pair A", "B" * 300],
            ["Badminton", "Team", "Men", "Long Team A", "Long Team", "C" * 300],
            ["Badminton", "Team", "Men", "Long Team B", "Long Team", "D" * 300],
        ]
    )
    prev_trunc = org_client.post(preview_url, {"file": _upload(wb_trunc)}, format="multipart")
    assert prev_trunc.status_code == 200, prev_trunc.content
    for row in prev_trunc.json()["rows"]:
        assert any(w["code"] == "notes_truncated" for w in row["warnings"]), row


# ---------------------------------------------------------------------------
# Phase 10 convergence regression tests (T092, T094, T095, T096, T098)
# ---------------------------------------------------------------------------


def test_t092_override_cap_requires_can_manage_festival():
    env = _setup_excel_festival(slug="t092-override-cap")
    fest = env["festival"]
    fest.max_sports_per_person = 1
    fest.save(update_fields=["max_sports_per_person"])

    mm_client, _ = _user_client(
        "t092-mm@samaj.test",
        "Member Manager",
        RoleAssignment.Role.MEMBER_MANAGER,
        scope_festival_id=None,
    )
    org_client, _ = _user_client(
        "t092-org@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    commit_url = f"/api/v1/festivals/{fest.slug}/registrations/import/commit/"

    wb_no_cap = _xlsx_bytes(
        [
            ["Game / Activity", "Play Format", "Group", "Age Tier", "Player Name", "Mobile No."],
            ["Badminton", "Singles", "Men", "Open", "Clean Player", "9876801001"],
        ]
    )
    # Global MEMBER_MANAGER gets 403 override_cap_forbidden even with zero cap violations.
    res_mm_clean = mm_client.post(
        commit_url,
        {"file": _upload(wb_no_cap), "override_cap": "true"},
        format="multipart",
    )
    assert res_mm_clean.status_code == 403, res_mm_clean.content
    assert res_mm_clean.json()["code"] == "override_cap_forbidden"
    assert EventRegistration.objects.filter(category=env["cats"]["b_men_open_s"]).count() == 0

    # Global MEMBER_MANAGER also gets 403 when an actual cap violation exists.
    wb_cap = _xlsx_bytes(
        [
            ["Game / Activity", "Play Format", "Group", "Age Tier", "Player Name", "Mobile No."],
            ["Badminton", "Singles", "Men", "Open", "Cap Player", "9876801002"],
            ["Chess", "Singles", "Mix", "Open", "Cap Player", "9876801002"],
        ]
    )
    res_mm_cap = mm_client.post(
        commit_url,
        {"file": _upload(wb_cap), "override_cap": "true"},
        format="multipart",
    )
    assert res_mm_cap.status_code == 403, res_mm_cap.content
    assert res_mm_cap.json()["code"] == "override_cap_forbidden"

    # Festival ORGANIZER succeeds with override_cap=true.
    res_org = org_client.post(
        commit_url,
        {"file": _upload(wb_cap), "override_cap": "true"},
        format="multipart",
    )
    assert res_org.status_code == 200, res_org.content
    assert res_org.json()["saved"] is True
    assert EventRegistration.objects.filter(category=env["cats"]["b_men_open_s"]).count() == 1
    assert EventRegistration.objects.filter(category=env["cats"]["c_mix_open_s"]).count() == 1


@pytest.mark.parametrize("header", ["Team", "टीम", "Club / Team"])
@pytest.mark.parametrize("neg_token", ["No", "n", "0", "false", "नहीं", "नही", "—"])
def test_t094_negative_tick_tokens_under_team_header_never_auto_pair(header: str, neg_token: str):
    h_idx = ["Team", "टीम", "Club / Team"].index(header)
    t_idx = ["No", "n", "0", "false", "नहीं", "नही", "—"].index(neg_token)
    slug_tag = f"{h_idx}-{t_idx}"
    env = _setup_excel_festival(slug=f"t094-{slug_tag}")
    fest = env["festival"]
    _make_modular_category(env["badminton"], env["blocks"], "team", "men", "open")
    org_client, _ = _user_client(
        f"t094-{slug_tag}@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    preview_url = f"/api/v1/festivals/{fest.slug}/registrations/import/preview/"

    wb = _xlsx_bytes(
        [
            ["Game / Activity", "Play Format", "Group", "Age Tier", "Player Name", header],
            ["Badminton", "Doubles", "Men", "Open", "Unpaired Alpha", neg_token],
            ["Badminton", "Doubles", "Men", "Open", "Unpaired Beta", neg_token],
        ]
    )
    res = org_client.post(preview_url, {"file": _upload(wb)}, format="multipart")
    assert res.status_code == 200, res.content
    data = res.json()
    assert data["counts"]["pairs_linked"] == 0
    assert data["counts"]["looking_for_partner"] == 2
    assert data["counts"]["problems"] == 0
    for row in data["rows"]:
        assert row["registration_action"] == "looking_for_partner"
        assert row["partner_name"] == "Looking for a partner"


def test_t094_mixed_team_names_and_negative_tokens_do_not_pair_and_preserve_team_name():
    env = _setup_excel_festival(slug="t094-mixed")
    fest = env["festival"]
    _make_modular_category(env["badminton"], env["blocks"], "team", "men", "open")
    org_client, _ = _user_client(
        "t094-mixed@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    preview_url = f"/api/v1/festivals/{fest.slug}/registrations/import/preview/"

    # Real team name alongside negative tokens under "Club / Team" routes to partner
    # without auto-pairing the two "No" Doubles rows or turning "No" into a partner name.
    wb_mixed = _xlsx_bytes(
        [
            ["Game / Activity", "Play Format", "Group", "Age Tier", "Player Name", "Club / Team"],
            ["Badminton", "Team", "Men", "Open", "Tiger Lead", "Sagwara Tigers"],
            ["Badminton", "Doubles", "Men", "Open", "Solo Wait One", "No"],
            ["Badminton", "Doubles", "Men", "Open", "Solo Wait Two", "No"],
        ]
    )
    res_mixed = org_client.post(preview_url, {"file": _upload(wb_mixed)}, format="multipart")
    assert res_mixed.status_code == 200, res_mixed.content
    mdata = res_mixed.json()
    assert mdata["columns"]["tick_formats"] == []
    assert "partner" in mdata["columns"]["matched"]
    assert mdata["counts"]["pairs_linked"] == 0
    assert mdata["counts"]["looking_for_partner"] == 2
    tiger_row = next(r for r in mdata["rows"] if r["player_name"] == "Tiger Lead")
    assert tiger_row["partner_name"] == "Sagwara Tigers"
    for name in ("Solo Wait One", "Solo Wait Two"):
        r = next(row for row in mdata["rows"] if row["player_name"] == name)
        assert r["partner_name"] == "Looking for a partner"

    # Negative tokens under explicit "Partner / Team" also never auto-pair in Pass 2.
    wb_partner = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Age Tier",
                "Player Name",
                "Partner / Team",
            ],
            ["Badminton", "Doubles", "Men", "Open", "Partner Neg A", "नहीं"],
            ["Badminton", "Doubles", "Men", "Open", "Partner Neg B", "नहीं"],
        ]
    )
    res_partner = org_client.post(preview_url, {"file": _upload(wb_partner)}, format="multipart")
    assert res_partner.status_code == 200, res_partner.content
    assert res_partner.json()["counts"]["pairs_linked"] == 0
    assert res_partner.json()["counts"]["looking_for_partner"] == 2


def test_t095_non_reactivating_withdrawn_exact_pair_skips_cap_exceeded():
    env = _setup_excel_festival(slug="t095-withdrawn-cap")
    fest = env["festival"]
    fest.max_sports_per_person = 1
    fest.save(update_fields=["max_sports_per_person"])
    cat_d = env["cats"]["b_men_open_d"]
    cat_chess = env["cats"]["c_mix_open_s"]
    org_client, _ = _user_client(
        "t095@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    preview_url = f"/api/v1/festivals/{fest.slug}/registrations/import/preview/"
    commit_url = f"/api/v1/festivals/{fest.slug}/registrations/import/commit/"

    a = create_guest_profile(full_name="CapW Alpha", phone="+919876802001", gender="MALE")
    b = create_guest_profile(full_name="CapW Beta", phone="+919876802002", gender="MALE")
    # Pair (A, B) is WITHDRAWN in Badminton Doubles; A already has 1 active sport (Chess, limit 1).
    team_ab = Team.objects.create(category=cat_d, name="CapW Alpha & CapW Beta")
    TeamMember.objects.create(team=team_ab, member=a)
    TeamMember.objects.create(team=team_ab, member=b)
    reg_ab = EventRegistration.objects.create(
        category=cat_d, team=team_ab, status=EventRegistration.Status.WITHDRAWN
    )
    EventRegistration.objects.create(
        category=cat_chess, member=a, status=EventRegistration.Status.REGISTERED
    )

    # Import A + B with NO Status column (status_explicit=False) -> stays WITHDRAWN, no cap error.
    wb_pair = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Age Tier",
                "Player Name",
                "Partner / Team",
                "Mobile No.",
            ],
            ["Badminton", "Doubles", "Men", "Open", "CapW Alpha", "CapW Beta", "9876802001"],
            ["Badminton", "Doubles", "Men", "Open", "CapW Beta", "CapW Alpha", "9876802002"],
        ]
    )
    prev = org_client.post(preview_url, {"file": _upload(wb_pair)}, format="multipart")
    assert prev.status_code == 200, prev.content
    pdata = prev.json()
    assert all(r["registration_action"] == "same" for r in pdata["rows"])
    assert not any(w["code"] == "cap_exceeded" for r in pdata["rows"] for w in r["warnings"])

    commit = org_client.post(commit_url, {"file": _upload(wb_pair)}, format="multipart")
    assert commit.status_code == 200, commit.content
    reg_ab.refresh_from_db()
    assert reg_ab.status == EventRegistration.Status.WITHDRAWN


def test_t096_reactivating_withdrawn_exact_pair_withdraws_active_solo_reg():
    env = _setup_excel_festival(slug="t096-reactivate-solo")
    fest = env["festival"]
    cat_d = env["cats"]["b_men_open_d"]
    org_client, _ = _user_client(
        "t096@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    preview_url = f"/api/v1/festivals/{fest.slug}/registrations/import/preview/"
    commit_url = f"/api/v1/festivals/{fest.slug}/registrations/import/commit/"

    a = create_guest_profile(full_name="React A", phone="+919876803001", gender="MALE")
    b = create_guest_profile(full_name="React B", phone="+919876803002", gender="MALE")
    team_ab = Team.objects.create(category=cat_d, name="React A & React B")
    TeamMember.objects.create(team=team_ab, member=a)
    TeamMember.objects.create(team=team_ab, member=b)
    reg_ab = EventRegistration.objects.create(
        category=cat_d, team=team_ab, status=EventRegistration.Status.WITHDRAWN
    )
    solo_a = EventRegistration.objects.create(
        category=cat_d,
        member=a,
        status=EventRegistration.Status.REGISTERED,
        needs_partner=True,
    )

    wb = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Age Tier",
                "Player Name",
                "Partner / Team",
                "Status",
                "Mobile No.",
            ],
            [
                "Badminton",
                "Doubles",
                "Men",
                "Open",
                "React A",
                "React B",
                "Registered",
                "9876803001",
            ],
            [
                "Badminton",
                "Doubles",
                "Men",
                "Open",
                "React B",
                "React A",
                "Registered",
                "9876803002",
            ],
        ]
    )
    prev = org_client.post(preview_url, {"file": _upload(wb)}, format="multipart")
    assert prev.status_code == 200, prev.content
    rows = prev.json()["rows"]
    assert all(r["registration_action"] == "update" for r in rows)
    assert all(
        any(
            w["code"] == "possible_duplicate"
            and w.get("meta", {}).get("reason") == "already_registered_solo"
            for w in r["warnings"]
        )
        for r in rows
    )

    commit = org_client.post(commit_url, {"file": _upload(wb)}, format="multipart")
    assert commit.status_code == 200, commit.content
    reg_ab.refresh_from_db()
    solo_a.refresh_from_db()
    assert reg_ab.status == EventRegistration.Status.REGISTERED
    assert solo_a.status == EventRegistration.Status.WITHDRAWN


def test_t098_broken_mutual_withdrawal_note_merge_emits_notes_truncated():
    env = _setup_excel_festival(slug="t098-withdrawn-note-trunc")
    fest = env["festival"]
    cat_d = env["cats"]["b_men_open_d"]
    org_client, _ = _user_client(
        "t098@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    preview_url = f"/api/v1/festivals/{fest.slug}/registrations/import/preview/"
    commit_url = f"/api/v1/festivals/{fest.slug}/registrations/import/commit/"

    p1 = create_guest_profile(full_name="TruncW One", phone="+919876804001")
    p2 = create_guest_profile(full_name="TruncW Two", phone="+919876804002")
    team_w = Team.objects.create(category=cat_d, name="TruncW One & TruncW Two")
    TeamMember.objects.create(team=team_w, member=p1)
    TeamMember.objects.create(team=team_w, member=p2)
    reg_w = EventRegistration.objects.create(
        category=cat_d, team=team_w, status=EventRegistration.Status.REGISTERED
    )

    wb = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Player Name",
                "Partner / Team",
                "Status",
                "Notes",
                "Mobile No.",
            ],
            [
                "Badminton",
                "Doubles",
                "Men",
                "TruncW One",
                "TruncW Two Typo",
                "Withdrawn",
                "A" * 300,
                "9876804001",
            ],
            [
                "Badminton",
                "Doubles",
                "Men",
                "TruncW Two",
                "TruncW One Typo",
                "Withdrawn",
                "B" * 300,
                "9876804002",
            ],
        ]
    )
    prev = org_client.post(preview_url, {"file": _upload(wb)}, format="multipart")
    assert prev.status_code == 200, prev.content
    prev_row2 = next(r for r in prev.json()["rows"] if r["player_name"] == "TruncW Two")
    assert any(w["code"] == "notes_truncated" for w in prev_row2["warnings"])

    commit = org_client.post(commit_url, {"file": _upload(wb)}, format="multipart")
    assert commit.status_code == 200, commit.content
    commit_row2 = next(r for r in commit.json()["rows"] if r["player_name"] == "TruncW Two")
    assert any(w["code"] == "notes_truncated" for w in commit_row2["warnings"])
    reg_w.refresh_from_db()
    assert reg_w.status == EventRegistration.Status.WITHDRAWN
    assert len(reg_w.notes) == 500
    assert reg_w.notes.startswith("A" * 300 + "; " + "B" * 100)


# ---------------------------------------------------------------------------
# Phase 11 convergence regression tests (T101, T102, T103)
# ---------------------------------------------------------------------------


def test_t101_non_reactivating_withdrawn_solo_and_team_skip_cap_exceeded():
    env = _setup_excel_festival(slug="t101-withdrawn-cap")
    fest = env["festival"]
    fest.max_sports_per_person = 1
    fest.save(update_fields=["max_sports_per_person"])
    cat_solo = env["cats"]["b_men_open_s"]
    cat_team = _make_modular_category(env["badminton"], env["blocks"], "team", "men", "open")
    cat_chess = env["cats"]["c_mix_open_s"]
    org_client, _ = _user_client(
        "t101@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    preview_url = f"/api/v1/festivals/{fest.slug}/registrations/import/preview/"
    commit_url = f"/api/v1/festivals/{fest.slug}/registrations/import/commit/"

    solo_p = create_guest_profile(full_name="CapW Solo", phone="+919876811001", gender="MALE")
    solo_reg = EventRegistration.objects.create(
        category=cat_solo, member=solo_p, status=EventRegistration.Status.WITHDRAWN
    )
    EventRegistration.objects.create(
        category=cat_chess, member=solo_p, status=EventRegistration.Status.REGISTERED
    )

    team_p = create_guest_profile(full_name="CapW Team", phone="+919876811002", gender="MALE")
    withdrawn_team = Team.objects.create(
        category=cat_team, name="Dormant Squad", captain_member=team_p
    )
    TeamMember.objects.create(team=withdrawn_team, member=team_p)
    team_reg = EventRegistration.objects.create(
        category=cat_team, team=withdrawn_team, status=EventRegistration.Status.WITHDRAWN
    )
    EventRegistration.objects.create(
        category=cat_chess, member=team_p, status=EventRegistration.Status.REGISTERED
    )

    # Without explicit Status -> stays WITHDRAWN, zero cap_exceeded warnings, commits cleanly.
    wb_no_status = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Age Tier",
                "Player Name",
                "Partner / Team",
                "Mobile No.",
            ],
            ["Badminton", "Singles", "Men", "Open", "CapW Solo", "", "9876811001"],
            ["Badminton", "Team", "Men", "Open", "CapW Team", "Dormant Squad", "9876811002"],
        ]
    )
    prev = org_client.post(preview_url, {"file": _upload(wb_no_status)}, format="multipart")
    assert prev.status_code == 200, prev.content
    pdata = prev.json()
    assert all(r["registration_action"] == "same" for r in pdata["rows"])
    assert not any(w["code"] == "cap_exceeded" for r in pdata["rows"] for w in r["warnings"])

    commit = org_client.post(commit_url, {"file": _upload(wb_no_status)}, format="multipart")
    assert commit.status_code == 200, commit.content
    solo_reg.refresh_from_db()
    team_reg.refresh_from_db()
    assert solo_reg.status == EventRegistration.Status.WITHDRAWN
    assert team_reg.status == EventRegistration.Status.WITHDRAWN

    # With explicit Status=Registered -> reactivating MUST trigger cap_exceeded on both rows.
    wb_reactivate = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Age Tier",
                "Player Name",
                "Partner / Team",
                "Status",
                "Mobile No.",
            ],
            ["Badminton", "Singles", "Men", "Open", "CapW Solo", "", "Registered", "9876811001"],
            [
                "Badminton",
                "Team",
                "Men",
                "Open",
                "CapW Team",
                "Dormant Squad",
                "Registered",
                "9876811002",
            ],
        ]
    )
    prev_react = org_client.post(preview_url, {"file": _upload(wb_reactivate)}, format="multipart")
    assert prev_react.status_code == 200, prev_react.content
    for row in prev_react.json()["rows"]:
        assert any(w["code"] == "cap_exceeded" for w in row["warnings"]), row


def test_t102_preview_matches_commit_pair_first_withdrawal_notes_truncated():
    env = _setup_excel_festival(slug="t102-pair-first-trunc")
    fest = env["festival"]
    cat_d = env["cats"]["b_men_open_d"]
    org_client, _ = _user_client(
        "t102@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    preview_url = f"/api/v1/festivals/{fest.slug}/registrations/import/preview/"
    commit_url = f"/api/v1/festivals/{fest.slug}/registrations/import/commit/"

    p1 = create_guest_profile(full_name="OrderW One", phone="+919876812001")
    p2 = create_guest_profile(full_name="OrderW Two", phone="+919876812002")
    team_w = Team.objects.create(category=cat_d, name="OrderW One & OrderW Two")
    TeamMember.objects.create(team=team_w, member=p1)
    TeamMember.objects.create(team=team_w, member=p2)
    reg_w = EventRegistration.objects.create(
        category=cat_d, team=team_w, status=EventRegistration.Status.REGISTERED
    )

    # Row 1 (earlier) is unpaired with 300-char notes; Rows 2-3 (later) are the mutual pair
    # withdrawing reg_w with 300-char notes. Commit runs pair_groups before solo loop, so
    # both preview and commit MUST emit notes_truncated on Row 1.
    wb = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Player Name",
                "Partner / Team",
                "Status",
                "Notes",
                "Mobile No.",
            ],
            [
                "Badminton",
                "Doubles",
                "Men",
                "OrderW One",
                "OrderW Two Typo",
                "",
                "A" * 300,
                "9876812001",
            ],
            [
                "Badminton",
                "Doubles",
                "Men",
                "OrderW One",
                "OrderW Two",
                "Withdrawn",
                "B" * 300,
                "9876812001",
            ],
            [
                "Badminton",
                "Doubles",
                "Men",
                "OrderW Two",
                "OrderW One",
                "Withdrawn",
                "",
                "9876812002",
            ],
        ]
    )
    prev = org_client.post(preview_url, {"file": _upload(wb)}, format="multipart")
    assert prev.status_code == 200, prev.content
    prev_row1 = prev.json()["rows"][0]
    assert prev_row1["source_row"] == 2
    assert any(w["code"] == "notes_truncated" for w in prev_row1["warnings"]), prev_row1

    commit = org_client.post(commit_url, {"file": _upload(wb)}, format="multipart")
    assert commit.status_code == 200, commit.content
    commit_row1 = commit.json()["rows"][0]
    assert any(w["code"] == "notes_truncated" for w in commit_row1["warnings"]), commit_row1
    reg_w.refresh_from_db()
    assert reg_w.status == EventRegistration.Status.WITHDRAWN
    assert len(reg_w.notes) == 500
    assert reg_w.notes.startswith("B" * 300 + "; " + "A" * 100)


@pytest.mark.parametrize("neg_token", ["No", "n", "0", "false", "नहीं", "नही", "—"])
def test_t103_team_name_extraction_guards_negative_tick_tokens(neg_token: str):
    t_idx = ["No", "n", "0", "false", "नहीं", "नही", "—"].index(neg_token)
    env = _setup_excel_festival(slug=f"t103-{t_idx}")
    fest = env["festival"]
    team_cat = _make_modular_category(env["badminton"], env["blocks"], "team", "men", "open")
    org_client, _ = _user_client(
        f"t103-{t_idx}@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    preview_url = f"/api/v1/festivals/{fest.slug}/registrations/import/preview/"
    commit_url = f"/api/v1/festivals/{fest.slug}/registrations/import/commit/"

    wb = _xlsx_bytes(
        [
            ["Game / Activity", "Play Format", "Group", "Age Tier", "Player Name", "Club / Team"],
            ["Badminton", "Team", "Men", "Open", "Real Lead", "Sagwara Tigers"],
            ["Badminton", "Team", "Men", "Open", "Solo Captain One", neg_token],
            ["Badminton", "Team", "Men", "Open", "Solo Captain Two", neg_token],
        ]
    )
    prev = org_client.post(preview_url, {"file": _upload(wb)}, format="multipart")
    assert prev.status_code == 200, prev.content
    rows = prev.json()["rows"]
    by_name = {r["player_name"]: r for r in rows}
    assert by_name["Real Lead"]["partner_name"] == "Sagwara Tigers"
    assert by_name["Solo Captain One"]["partner_name"] == "Solo Captain One"
    assert by_name["Solo Captain Two"]["partner_name"] == "Solo Captain Two"

    commit = org_client.post(commit_url, {"file": _upload(wb)}, format="multipart")
    assert commit.status_code == 200, commit.content
    team_names = set(Team.objects.filter(category=team_cat).values_list("name", flat=True))
    assert team_names == {"Sagwara Tigers", "Solo Captain One", "Solo Captain Two"}


# ---------------------------------------------------------------------------
# Spec 027 (T011, T012, T016): bilingual export, combined EN+HI import & enrich
# ---------------------------------------------------------------------------


def test_spec027_bilingual_public_staff_exports_and_translation_workbook():
    env = _setup_excel_festival(slug="s027-exports")
    fest = env["festival"]
    org_client, _ = _user_client(
        "s027-org@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    member_client, _ = _user_client("s027-member@samaj.test", "Regular Member")

    hi_only = create_guest_profile(
        full_name="रमेश शर्मा",
        phone="+919876900001",
        gender=MemberProfile.Gender.MALE,
    )
    hi_only.village_unit = "सागवाड़ा"
    hi_only.email = "ramesh-secret@example.com"
    hi_only.save()

    both = create_guest_profile(
        full_name="Kavita Patel",
        phone="+919876900002",
        gender=MemberProfile.Gender.FEMALE,
    )
    both.full_name_hi = "कविता पटेल"
    both.village_unit = "North Unit"
    both.village_unit_hi = "उत्तरी इकाई"
    both.save()

    EventRegistration.objects.create(
        category=env["cats"]["b_men_open_s"],
        member=hi_only,
        notes="Private staff note",
    )
    EventRegistration.objects.create(
        category=env["cats"]["c_mix_open_s"],
        member=both,
        notes="Another private note",
    )

    # Regular member is forbidden from translation sheet and staff exports.
    forbid_res = member_client.get(
        f"/api/v1/festivals/{fest.slug}/exports/registrations.xlsx?mode=translation"
    )
    assert forbid_res.status_code == 403

    # Invalid mode rejected cleanly.
    bad_mode = org_client.get(
        f"/api/v1/festivals/{fest.slug}/exports/registrations.xlsx?mode=bogus"
    )
    assert bad_mode.status_code == 400
    assert bad_mode.json()["code"] == "invalid_mode"

    # Default public & staff exports keep exact legacy headers.
    pub_default = org_client.get(
        f"/api/v1/festivals/{fest.slug}/exports/registrations.xlsx?mode=public"
    )
    assert pub_default.status_code == 200
    pub_def_rows = list(
        load_workbook(io.BytesIO(pub_default.content)).active.iter_rows(values_only=True)
    )
    assert list(pub_def_rows[0]) == [
        *CANONICAL_PUBLIC_REGISTRATION_HEADERS,
        PUBLIC_NUMBER_HEADER,
    ]

    staff_default = org_client.get(
        f"/api/v1/festivals/{fest.slug}/exports/registrations.xlsx?mode=staff"
    )
    assert staff_default.status_code == 200
    staff_def_rows = list(
        load_workbook(io.BytesIO(staff_default.content)).active.iter_rows(values_only=True)
    )
    assert list(staff_def_rows[0]) == CANONICAL_REGISTRATION_HEADERS

    # ?bilingual=1 public export adds HI columns and strictly leaks zero PII.
    pub_bi = org_client.get(
        f"/api/v1/festivals/{fest.slug}/exports/registrations.xlsx?mode=public&bilingual=1"
    )
    assert pub_bi.status_code == 200
    pub_bi_rows = list(load_workbook(io.BytesIO(pub_bi.content)).active.iter_rows(values_only=True))
    assert list(pub_bi_rows[0]) == [*BILINGUAL_PUBLIC_REGISTRATION_HEADERS, PUBLIC_NUMBER_HEADER]
    flat_pub = "\n".join(str(c or "") for r in pub_bi_rows for c in r)
    assert "कविता पटेल" in flat_pub
    assert "उत्तरी इकाई" in flat_pub
    for secret in (
        "9876900001",
        "ramesh-secret@example.com",
        "Private staff note",
        hi_only.claim_code,
    ):
        assert secret not in flat_pub

    # ?bilingual=1 staff export includes HI columns + 8 staff columns.
    staff_bi = org_client.get(
        f"/api/v1/festivals/{fest.slug}/exports/registrations.xlsx?mode=staff&bilingual=1"
    )
    assert staff_bi.status_code == 200
    staff_bi_rows = list(
        load_workbook(io.BytesIO(staff_bi.content)).active.iter_rows(values_only=True)
    )
    assert list(staff_bi_rows[0]) == [
        *BILINGUAL_PUBLIC_REGISTRATION_HEADERS,
        *CANONICAL_STAFF_EXTRA_HEADERS,
    ]

    # mode=translation exports exact 12 columns and moves Hindi-only values into (HI) column.
    tr_res = org_client.get(
        f"/api/v1/festivals/{fest.slug}/exports/registrations.xlsx?mode=translation"
    )
    assert tr_res.status_code == 200
    tr_ws = load_workbook(io.BytesIO(tr_res.content)).active
    tr_rows = list(tr_ws.iter_rows(values_only=True))
    assert list(tr_rows[0]) == TRANSLATION_HEADERS
    assert len(tr_rows) == 3
    assert tr_ws.cell(2, len(TRANSLATION_HEADERS)).number_format == "@"
    col = {h: idx for idx, h in enumerate(TRANSLATION_HEADERS)}
    ramesh_row = next(r for r in tr_rows[1:] if r[col["Player Name (HI)"]] == "रमेश शर्मा")
    assert not ramesh_row[col["Player Name (EN)"]]
    assert not ramesh_row[col["Village / Unit (EN)"]]
    assert ramesh_row[col["Village / Unit (HI)"]] == "सागवाड़ा"
    assert ramesh_row[col["Serial No"]] == 1
    kavita_row = next(r for r in tr_rows[1:] if r[col["Player Name (EN)"]] == "Kavita Patel")
    assert kavita_row[col["Player Name (HI)"]] == "कविता पटेल"
    assert kavita_row[col["Village / Unit (EN)"]] == "North Unit"
    assert kavita_row[col["Village / Unit (HI)"]] == "उत्तरी इकाई"


def test_spec027_combined_bilingual_import_and_dual_header_pairs():
    env = _setup_excel_festival(slug="s027-combined")
    fest = env["festival"]
    team_cat = _make_modular_category(env["badminton"], env["blocks"], "team", "men", "open")
    org_client, _ = _user_client(
        "s027-comb@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    commit_url = f"/api/v1/festivals/{fest.slug}/registrations/import/commit/"

    # Pre-existing Hindi-only member matched later via phone + Hindi name in combined sheet.
    existing_hi = create_guest_profile(
        full_name="अजय वर्मा",
        phone="+919876910001",
        gender=MemberProfile.Gender.MALE,
    )
    existing_hi.village_unit = "पुराना गांव"
    existing_hi.save()
    existing_member_count = MemberProfile.objects.count()

    # Sheet 1: Explicit (EN) / (HI) pairs including Hindi-only row and Team EN+HI.
    wb_pairs = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "Age Tier",
                "Player Name (EN)",
                "Player Name (HI)",
                "Village / Unit (EN)",
                "Village / Unit (HI)",
                "Partner / Team (EN)",
                "Partner / Team (HI)",
                "Mobile No.",
            ],
            [
                "Badminton",
                "Singles",
                "Men",
                "Open",
                "Ajay Verma",
                "अजय वर्मा",
                "Old Village",
                "",
                "",
                "",
                "9876910001",
            ],
            [
                "Chess",
                "Singles",
                "Mix",
                "Open",
                "",
                "सीता देवी",
                "",
                "नया गांव",
                "",
                "",
                "9876910002",
            ],
            [
                "Badminton",
                "Team",
                "Men",
                "Open",
                "Team Lead",
                "टीम लीड",
                "West Unit",
                "पश्चिम इकाई",
                "West Eagles",
                "वेस्ट ईगल्स",
                "9876910003",
            ],
        ]
    )
    res1 = org_client.post(commit_url, {"file": _upload(wb_pairs, "bi.xlsx")}, format="multipart")
    assert res1.status_code == 200, res1.content

    existing_hi.refresh_from_db()
    assert existing_hi.full_name == "Ajay Verma"
    assert existing_hi.full_name_hi == "अजय वर्मा"
    assert existing_hi.village_unit == "Old Village"
    assert existing_hi.village_unit_hi == "पुराना गांव"

    sita = MemberProfile.objects.get(phone="+919876910002")
    assert sita.full_name == "सीता देवी"  # Never blank!
    assert sita.full_name_hi == "सीता देवी"
    assert sita.village_unit == ""
    assert sita.village_unit_hi == "नया गांव"

    team_obj = Team.objects.get(category=team_cat)
    assert team_obj.name == "West Eagles"
    assert team_obj.name_hi == "वेस्ट ईगल्स"
    assert MemberProfile.objects.count() == existing_member_count + 2

    # Sheet 2: Separate Hindi header BEFORE English header auto-pairs into EN + HI fields.
    wb_dual = _xlsx_bytes(
        [
            [
                "Game / Activity",
                "Play Format",
                "Group",
                "खिलाड़ी का नाम",
                "Player Name",
                "गाँव / इकाई",
                "Village / Unit",
                "Mobile No.",
            ],
            [
                "Carrom",
                "Singles",
                "Mix",
                "मोहन जोशी",
                "Mohan Joshi",
                "दक्षिण इकाई",
                "South Unit",
                "9876910004",
            ],
        ]
    )
    res2 = org_client.post(commit_url, {"file": _upload(wb_dual, "dual.xlsx")}, format="multipart")
    assert res2.status_code == 200, res2.content
    mohan = MemberProfile.objects.get(phone="+919876910004")
    assert mohan.full_name == "Mohan Joshi"
    assert mohan.full_name_hi == "मोहन जोशी"
    assert mohan.village_unit == "South Unit"
    assert mohan.village_unit_hi == "दक्षिण इकाई"


def test_spec027_enrich_mode_priority_devanagari_move_and_no_duplicates():
    env = _setup_excel_festival(slug="s027-enrich")
    fest = env["festival"]
    team_cat = _make_modular_category(env["badminton"], env["blocks"], "team", "men", "open")
    org_client, _ = _user_client(
        "s027-enr@samaj.test",
        "Organizer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    preview_url = f"/api/v1/festivals/{fest.slug}/registrations/import/preview/"
    commit_url = f"/api/v1/festivals/{fest.slug}/registrations/import/commit/"

    # 1. Solo Hindi-only member (matched by Registration ID)
    m_reg = create_guest_profile(full_name="रवि कुमार", phone="+919876920001")
    m_reg.village_unit = "पूर्वी इकाई"
    m_reg.save()
    reg_solo = EventRegistration.objects.create(category=env["cats"]["b_men_open_s"], member=m_reg)

    # 2. Solo Hindi-only member (matched by Member ID)
    m_mem = create_guest_profile(full_name="निशा मेहता", phone="+919876920002")
    EventRegistration.objects.create(category=env["cats"]["c_mix_open_s"], member=m_mem)

    # 3. Solo Hindi-only member (matched by Mobile No. + Category)
    m_ph = create_guest_profile(full_name="करण पटेल", phone="+919876920003")
    EventRegistration.objects.create(category=env["cats"]["ca_mix_open_s"], member=m_ph)

    # 4. Doubles pair (auto-derived Team.name/name_hi refreshes without partner clobber!)
    d1 = create_guest_profile(full_name="राहुल", phone="+919876920004")
    d2 = create_guest_profile(full_name="विवेक", phone="+919876920005")
    d_team = Team.objects.create(category=env["cats"]["b_men_open_d"], name="राहुल & विवेक")
    TeamMember.objects.create(team=d_team, member=d1)
    TeamMember.objects.create(team=d_team, member=d2)
    reg_d = EventRegistration.objects.create(category=env["cats"]["b_men_open_d"], team=d_team)

    # 5. Squad team with Devanagari name
    sq_mem = create_guest_profile(full_name="कप्तान सिंह", phone="+919876920006")
    sq_team = Team.objects.create(category=team_cat, name="एकता दल", captain_member=sq_mem)
    TeamMember.objects.create(team=sq_team, member=sq_mem)
    reg_sq = EventRegistration.objects.create(category=team_cat, team=sq_team)

    # 6. Two family members sharing the same phone in the same category (ambiguous without name/ID)
    fam1 = create_guest_profile(full_name="राम वन", phone="+919876920099")
    fam2 = create_guest_profile(full_name="राम टू", phone="+919876920099")
    EventRegistration.objects.create(category=env["cats"]["r_mix_open_s"], member=fam1)
    EventRegistration.objects.create(category=env["cats"]["r_mix_open_s"], member=fam2)

    # Mark Badminton LIVE to confirm enrich mode still succeeds on existing entries.
    env["badminton"].live_status = ActivityModule.LiveStatus.LIVE
    env["badminton"].save(update_fields=["live_status"])

    before_members = MemberProfile.objects.count()
    before_regs = EventRegistration.objects.count()
    before_teams = Team.objects.count()

    # Export translation sheet to grab the exact Serial No for m_ph / d1 / d2.
    tr_res = org_client.get(
        f"/api/v1/festivals/{fest.slug}/exports/registrations.xlsx?mode=translation"
    )
    assert tr_res.status_code == 200
    tr_rows = list(load_workbook(io.BytesIO(tr_res.content)).active.iter_rows(values_only=True))
    tcol = {h: idx for idx, h in enumerate(tr_rows[0])}
    serial_of_karan = next(
        r[tcol["Serial No"]] for r in tr_rows[1:] if r[tcol["Player Name (HI)"]] == "करण पटेल"
    )

    wb_enrich = _xlsx_bytes(
        [
            TRANSLATION_HEADERS,
            # Priority 1: Registration ID (moves Devanagari name & village into *_hi)
            [
                str(reg_solo.id),
                "",
                "",
                "Badminton",
                env["cats"]["b_men_open_s"].name,
                "Ravi Kumar",
                "",
                "East Unit",
                "",
                "",
                "",
                "",
            ],
            # Priority 2: Member ID
            [
                "",
                str(m_mem.id),
                "",
                "Chess",
                env["cats"]["c_mix_open_s"].name,
                "Nisha Mehta",
                "",
                "",
                "",
                "",
                "",
                "",
            ],
            # Priority 3: Mobile No. + Category (with bogus Reg ID skipped cleanly via fallback)
            [
                "00000000-0000-0000-0000-000000000000",
                "",
                "",
                "Carrom",
                env["cats"]["ca_mix_open_s"].name,
                "Karan Patel",
                "",
                "",
                "",
                "",
                "",
                "9876920003",
            ],
            # Priority 4: Serial No + Category (matches Karan without phone/ID too; harmless dup)
            [
                "",
                "",
                serial_of_karan,
                "Carrom",
                env["cats"]["ca_mix_open_s"].name,
                "Karan Patel",
                "",
                "Central Unit",
                "",
                "",
                "",
                "",
            ],
            # Doubles pair round-trip: Partner cell holds other member's name -> must NOT clobber!
            [
                str(reg_d.id),
                str(d1.id),
                "",
                "Badminton",
                env["cats"]["b_men_open_d"].name,
                "Rahul",
                "राहुल",
                "",
                "",
                "Vivek",
                "विवेक",
                "",
            ],
            [
                str(reg_d.id),
                str(d2.id),
                "",
                "Badminton",
                env["cats"]["b_men_open_d"].name,
                "Vivek",
                "विवेक",
                "",
                "",
                "Rahul",
                "राहुल",
                "",
            ],
            # Squad team EN+HI update (moves Devanagari Team.name -> Team.name_hi)
            [
                str(reg_sq.id),
                str(sq_mem.id),
                "",
                "Badminton",
                team_cat.name,
                "Captain Singh",
                "",
                "",
                "",
                "Unity Squad",
                "",
                "",
            ],
            # Unmatched row (no match anywhere)
            [
                "11111111-1111-1111-1111-111111111111",
                "",
                "",
                "Chess",
                env["cats"]["c_mix_open_s"].name,
                "Ghost Player",
                "",
                "",
                "",
                "",
                "",
                "",
            ],
            # Ambiguous row (shared family phone in same category with no name/ID)
            [
                "",
                "",
                "",
                "Recitation",
                env["cats"]["r_mix_open_s"].name,
                "",
                "",
                "Should Not Apply",
                "",
                "",
                "",
                "9876920099",
            ],
        ]
    )

    bad_imp_mode = org_client.post(
        preview_url, {"file": _upload(wb_enrich), "mode": "bogus"}, format="multipart"
    )
    assert bad_imp_mode.status_code == 400
    assert bad_imp_mode.json()["code"] == "invalid_mode"

    # Default mode=import with ID columns emits suggest_enrich_mode once.
    imp_hint = org_client.post(preview_url, {"file": _upload(wb_enrich)}, format="multipart")
    assert imp_hint.status_code == 200
    assert (
        sum(
            1
            for r in imp_hint.json()["rows"]
            for w in r["warnings"]
            if w["code"] == "suggest_enrich_mode"
        )
        == 1
    )

    # Multi-member Doubles pair with only Registration ID + Partner/Team flags ambiguous.
    wb_amb_pair = _xlsx_bytes(
        [
            TRANSLATION_HEADERS,
            [str(reg_d.id), "", "", "Badminton", "", "", "", "", "", "Other / Pair", "", ""],
        ]
    )
    amb_prev = org_client.post(
        preview_url, {"file": _upload(wb_amb_pair), "mode": "enrich"}, format="multipart"
    )
    assert amb_prev.status_code == 200, amb_prev.content
    amb_row = amb_prev.json()["rows"][0]
    assert amb_row["registration_action"] == "ambiguous"
    assert amb_row["warnings"][0]["code"] == "enrich_ambiguous"

    prev = org_client.post(
        preview_url, {"file": _upload(wb_enrich), "mode": "enrich"}, format="multipart"
    )
    assert prev.status_code == 200, prev.content
    pdata = prev.json()
    assert pdata["counts"]["members_new"] == 0
    assert pdata["counts"]["registrations_new"] == 0
    assert pdata["counts"]["problems"] == 0

    rows_by_sr = {r["source_row"]: r for r in pdata["rows"]}
    assert rows_by_sr[9]["registration_action"] == "unmatched"
    assert rows_by_sr[9]["warnings"][0]["code"] == "enrich_unmatched"
    assert rows_by_sr[10]["registration_action"] == "ambiguous"
    assert rows_by_sr[10]["warnings"][0]["code"] == "enrich_ambiguous"

    commit = org_client.post(
        commit_url, {"file": _upload(wb_enrich), "mode": "enrich"}, format="multipart"
    )
    assert commit.status_code == 200, commit.content
    assert commit.json()["saved"] is True

    # Zero duplicates created anywhere.
    assert MemberProfile.objects.count() == before_members
    assert EventRegistration.objects.count() == before_regs
    assert Team.objects.count() == before_teams

    # Verify Devanagari moved to *_hi and English saved in primary fields.
    m_reg.refresh_from_db()
    assert m_reg.full_name == "Ravi Kumar"
    assert m_reg.full_name_hi == "रवि कुमार"
    assert m_reg.village_unit == "East Unit"
    assert m_reg.village_unit_hi == "पूर्वी इकाई"

    m_mem.refresh_from_db()
    assert m_mem.full_name == "Nisha Mehta"
    assert m_mem.full_name_hi == "निशा मेहता"

    m_ph.refresh_from_db()
    assert m_ph.full_name == "Karan Patel"
    assert m_ph.full_name_hi == "करण पटेल"
    assert m_ph.village_unit == "Central Unit"

    d_team.refresh_from_db()
    assert d_team.name == "Rahul & Vivek"
    assert d_team.name_hi == "राहुल & विवेक"

    sq_team.refresh_from_db()
    assert sq_team.name == "Unity Squad"
    assert sq_team.name_hi == "एकता दल"

    fam1.refresh_from_db()
    fam2.refresh_from_db()
    assert fam1.village_unit == ""
    assert fam2.village_unit == ""


def test_sheets_from_before_and_after_the_rename_are_read_alike():
    """ADR 0010: the files say "Entries" and "Digitized"; older ones keep working."""
    from events.services.registration_excel import (
        REGISTRATION_HEADERS,
        STATUS_ALIASES,
        _read_uploaded_rows,
    )

    for title, status, header in (
        ("Registrations", "registered", "registration id"),
        ("Entries", "digitized", "digitization id"),
    ):
        book = Workbook()
        book.active.title = "Notes"
        book.create_sheet(title).append(["Player Name", status])
        out = io.BytesIO()
        book.save(out)
        assert _read_uploaded_rows("list.xlsx", out.getvalue()) == [["Player Name", status]]
        assert STATUS_ALIASES[status] == EventRegistration.Status.REGISTERED
        assert header in REGISTRATION_HEADERS["registration_id"]
