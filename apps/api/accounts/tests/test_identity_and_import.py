"""Spec 023 US4: identity visibility, approx_age eligibility, guest merge & import upgrades."""

from __future__ import annotations

import io
from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook, load_workbook
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.guests import merge_guest_into_profile
from events.models import ActivityModule, EventCategory, EventRegistration, Festival
from events.services import eligibility

pytestmark = pytest.mark.django_db
User = get_user_model()


def _xlsx(rows: list[list[object]]) -> bytes:
    book = Workbook()
    sheet = book.active
    for r in rows:
        sheet.append(r)
    buf = io.BytesIO()
    book.save(buf)
    return buf.getvalue()


def _client_with_role(email: str, role: str):
    user = User.objects.create_user(email=email, password="pw")
    profile, _ = MemberProfile.objects.get_or_create(user=user, defaults={"full_name": email})
    RoleAssignment.objects.create(member=profile, role=role)
    client = APIClient()
    client.force_authenticate(user=user)
    return client, profile


def test_identity_fields_visibility_scorer_guard_and_admin_search():
    mm, _ = _client_with_role("mm2@test.com", RoleAssignment.Role.MEMBER_MANAGER)
    scorer, _ = _client_with_role("sc2@test.com", RoleAssignment.Role.ORGANIZER)
    m = MemberProfile.objects.create(
        full_name="Anil Sharma",
        father_or_spouse_name="Raghav Sharma",
        village_unit="Lake Town",
        district="North District",
        approx_age=63,
        phone="+919333344444",
    )

    # Admin member list search finds by village_unit and district
    r_v = mm.get("/api/v1/admin/members/?q=Lake")
    assert r_v.status_code == 200
    assert [row["id"] for row in r_v.json()] == [str(m.id)]
    assert r_v.json()[0]["approx_age"] == 63

    # Scorer guest serializer omits father_or_spouse_name, district, approx_age, phone, DOB
    guest_res = scorer.post("/api/v1/guests/", {"full_name": "Walkin Player"}, format="json")
    assert guest_res.status_code == 201
    g_keys = set(guest_res.json().keys())
    assert not (
        g_keys & {"father_or_spouse_name", "district", "approx_age", "phone", "date_of_birth"}
    )


def test_approx_age_eligibility_and_guest_merge_preserves_identity_fields():
    fest = Festival.objects.create(title="Check", start_date=date(2027, 1, 2), is_published=True)
    mod = ActivityModule.objects.create(festival=fest, name="Table")
    senior = EventCategory.objects.create(
        module=mod, name="60+", age_min=60, module_signature="age:60plus"
    )
    young = MemberProfile(full_name="Young", approx_age=52)
    old = MemberProfile(full_name="Old", approx_age=62)
    assert eligibility.fits(young, senior).problems == ["age"]
    assert eligibility.fits(old, senior).ok

    user = User.objects.create_user(email="claimant@test.com", password="pw")
    target, _ = MemberProfile.objects.get_or_create(user=user, defaults={"full_name": "Claimant"})
    guest = MemberProfile.objects.create(
        full_name="Claimant",
        father_or_spouse_name="Senior Father",
        village_unit="Hill Unit",
        district="West District",
        approx_age=45,
        is_guest_profile=True,
        claim_code="MOC-TEST",
    )
    merged = merge_guest_into_profile(guest, target)
    assert merged.father_or_spouse_name == "Senior Father"
    assert merged.village_unit == "Hill Unit"
    assert merged.district == "West District"
    assert merged.approx_age == 45


def test_import_new_columns_ignores_aadhaar_flags_phone_conflict_and_looking_for_partner():
    mm, _ = _client_with_role("mm3@test.com", RoleAssignment.Role.MEMBER_MANAGER)
    fest = Festival.objects.create(
        title="Meet", slug="meet-imp", start_date=date(2027, 1, 2), is_published=True
    )
    mod = ActivityModule.objects.create(festival=fest, name="Racket")
    EventCategory.objects.create(
        module=mod, name="Open Doubles", entry_type=EventCategory.EntryType.DOUBLES
    )

    MemberProfile.objects.create(
        full_name="Suresh Joshi",
        father_or_spouse_name="Harilal Joshi",
        village_unit="River Unit",
        phone="+919444400001",
    )

    content = _xlsx(
        [
            [
                "Name / नाम",
                "Father's Name / पिता का नाम",
                "Phone / फ़ोन",
                "DOB",
                "Approx. age",
                "Village/unit",
                "District",
                "Aadhaar No.",
                "Entries",
                "Partner",
            ],
            [
                "Suresh Joshi",
                "Harilal Joshi",
                "9444400009",
                "",
                "44",
                "River Unit",
                "Central",
                "123456789012",
                "Racket - Open Doubles",
                "Looking for partner",
            ],
            [
                "Bad DOB Person",
                "",
                "9444400010",
                "31-09-2000",
                "",
                "East",
                "",
                "",
                "",
                "",
            ],
            [
                "Fresh Doubles",
                "Kishore",
                "9444400011",
                "",
                "30",
                "South Unit",
                "South",
                "",
                "Racket - Open Doubles (Looking for partner)",
                "",
            ],
        ]
    )

    preview = mm.post(
        "/api/v1/admin/members/import/",
        {
            "file": SimpleUploadedFile("list.xlsx", content),
            "mode": "preview",
            "festival": fest.slug,
        },
        format="multipart",
    )
    assert preview.status_code == 200, preview.content
    data = preview.json()
    assert data["columns"]["ignored_sensitive"] == ["Aadhaar No."]
    rows = {r["name"]: r for r in data["rows"]}
    assert rows["Bad DOB Person"]["status"] == "problem"
    assert rows["Bad DOB Person"]["problems"][0]["code"] == "date"
    assert any(w["code"] == "phone_conflict" for w in rows["Suresh Joshi"]["warnings"])
    assert rows["Fresh Doubles"]["entries"][0]["status"] == "looking_for_partner"

    saved = mm.post(
        "/api/v1/admin/members/import/",
        {
            "file": SimpleUploadedFile("list.xlsx", content),
            "mode": "import",
            "festival": fest.slug,
        },
        format="multipart",
    )
    assert saved.status_code == 200
    assert MemberProfile.objects.filter(full_name="Suresh Joshi", phone="+919444400001").exists()
    assert EventRegistration.objects.filter(
        member__full_name="Fresh Doubles", needs_partner=True
    ).exists()

    # Sample workbook downloads cleanly with new columns and doubles entries included.
    sample = mm.get(f"/api/v1/admin/members/import/sample/?event={fest.slug}")
    assert sample.status_code == 200
    book = load_workbook(io.BytesIO(sample.content))
    headers = [c.value for c in book["Members"][1]]
    assert "Village/unit / गाँव / इकाई" in headers
    assert "Partner / जोड़ीदार" in headers


def test_convergence_email_match_phone_conflict_and_self_approx_age_bounds():
    mm, _ = _client_with_role("mm_c@test.com", RoleAssignment.Role.MEMBER_MANAGER)
    user = User.objects.create_user(email="u_age@test.com", password="pw")
    member, _ = MemberProfile.objects.get_or_create(
        user=user,
        defaults={
            "full_name": "Email Match",
            "phone": "+919111122222",
            "directory_opt_in": True,
        },
    )
    member.email = "u_age@test.com"
    member.phone = "+919111122222"
    member.directory_opt_in = True
    member.save()

    u_client = APIClient()
    u_client.force_authenticate(user=user)
    assert u_client.patch("/api/v1/me/", {"approx_age": 0}, format="json").status_code == 400
    assert u_client.patch("/api/v1/me/", {"approx_age": 121}, format="json").status_code == 400
    assert u_client.patch("/api/v1/me/", {"approx_age": 42}, format="json").status_code == 200

    # Directory exposes village_unit/father_or_spouse_name/district but NEVER approx_age
    dir_rows = u_client.get("/api/v1/directory/").json()
    assert dir_rows and "approx_age" not in dir_rows[0]

    # T055: email-matched import row with differing phone raises phone_conflict & never overwrites
    content = _xlsx(
        [
            ["Name", "Email", "Phone", "Village"],
            ["Email Match", "u_age@test.com", "9999900000", "New Village"],
        ]
    )
    prev = mm.post(
        "/api/v1/admin/members/import/",
        {"file": SimpleUploadedFile("e.xlsx", content), "mode": "preview"},
        format="multipart",
    ).json()
    assert any(w["code"] == "phone_conflict" for w in prev["rows"][0]["warnings"])
    assert "phone" not in prev["rows"][0]["changes"]

    mm.post(
        "/api/v1/admin/members/import/",
        {"file": SimpleUploadedFile("e.xlsx", content), "mode": "import"},
        format="multipart",
    )
    member.refresh_from_db()
    assert member.phone == "+919111122222"
    assert member.village_unit == "New Village"


def test_phase11_import_already_paired_phone_conflict_same_member_check_and_directory():
    import unicodedata

    from events.models import Team

    mm, _ = _client_with_role("mm_p11@test.com", RoleAssignment.Role.MEMBER_MANAGER)
    plain_user = User.objects.create_user(email="plain_p11@test.com", password="pw")
    plain_member, _ = MemberProfile.objects.get_or_create(
        user=plain_user, defaults={"full_name": "Plain Reader"}
    )
    plain_client = APIClient()
    plain_client.force_authenticate(user=plain_user)

    fest = Festival.objects.create(
        title="Pairs Meet", slug="pairs-meet", start_date=date(2027, 1, 2), is_published=True
    )
    mod = ActivityModule.objects.create(festival=fest, name="Carrom")
    cat_doubles = EventCategory.objects.create(
        module=mod, name="Open Doubles", entry_type=EventCategory.EntryType.DOUBLES
    )

    p_email = "paired_p11@test.com"
    paired = MemberProfile.objects.create(
        full_name=unicodedata.normalize("NFC", "राहुल  जैन"),
        father_or_spouse_name="सुरेश जैन",
        village_unit="Lake Unit",
        district="East District",
        email=p_email,
        phone="+919300011111",
        date_of_birth=date(1990, 1, 2),
        approx_age=60,
        directory_opt_in=True,
    )
    teammate = MemberProfile.objects.create(full_name="Partner Two")
    team = Team.objects.create(category=cat_doubles, name="Pair Team", captain_member=paired)
    team.members.create(member=paired)
    team.members.create(member=teammate)
    EventRegistration.objects.create(category=cat_doubles, team=team)

    # T096 + T097: Already-paired TeamMember gets status="already" (not looking_for_partner),
    # and email-matched row with ONLY a differing phone gets status="same" and empty changes.
    content = _xlsx(
        [
            ["Name", "Email", "Phone", "Entries", "Partner"],
            [
                "राहुल  जैन",
                p_email,
                "9300099999",
                "Carrom - Open Doubles",
                "Looking for partner",
            ],
        ]
    )
    prev = mm.post(
        "/api/v1/admin/members/import/",
        {
            "file": SimpleUploadedFile("paired.xlsx", content),
            "mode": "preview",
            "festival": fest.slug,
        },
        format="multipart",
    ).json()
    row = prev["rows"][0]
    assert any(w["code"] == "phone_conflict" for w in row["warnings"])
    assert "phone" not in row["changes"]
    assert row["changes"] == []
    assert row["status"] == "same"
    assert row["entries"][0]["status"] == "already"

    # T102 + T094 (7): MemberCheckView matches normalized name + father/village/district;
    # strictly staff-only (plain member receives 403).
    nfd_name = unicodedata.normalize("NFD", "राहुल जैन")
    for param, value in (
        ("father_or_spouse_name", "सुरेश जैन"),
        ("village_unit", "lake  unit"),
        ("district", "EAST DISTRICT"),
    ):
        chk = mm.get(
            "/api/v1/admin/members/check/",
            {"name": nfd_name, param: value},
        )
        assert chk.status_code == 200
        hits = chk.json()
        assert len(hits) == 1
        assert hits[0]["id"] == str(paired.id)
        assert hits[0]["father_or_spouse_name"] == "सुरेश जैन"
        assert hits[0]["village_unit"] == "Lake Unit"
        assert hits[0]["district"] == "East District"

    # Non-staff cannot call MemberCheckView.
    assert (
        plain_client.get(
            "/api/v1/admin/members/check/", {"name": nfd_name, "village_unit": "Lake Unit"}
        ).status_code
        == 403
    )

    # T094 (7): effective_age() prefers exact DOB over approx_age.
    assert eligibility.effective_age(paired, date(2027, 1, 2)) == 37

    # T094 (7): DirectoryMember exposes father/village/district values & omits approx_age/DOB.
    dir_rows = plain_client.get("/api/v1/directory/").json()
    dir_match = next(r for r in dir_rows if r["id"] == str(paired.id))
    assert dir_match["father_or_spouse_name"] == "सुरेश जैन"
    assert dir_match["village_unit"] == "Lake Unit"
    assert dir_match["district"] == "East District"
    assert "approx_age" not in dir_match
    assert "date_of_birth" not in dir_match
    assert plain_member.id is not None
