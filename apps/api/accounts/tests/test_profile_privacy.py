"""Tests for MemberProfile editing, avatar validation, and strict Directory privacy."""

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from accounts.adapters import ensure_member_profile_for_user
from accounts.models import MemberProfile, User
from accounts.services.guests import create_guest_profile


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), color=(234, 88, 12)).save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.django_db
def test_profile_update_age_group_derivation_and_avatar_upload() -> None:
    user = User.objects.create_user(email="alice@example.com")
    ensure_member_profile_for_user(user, display_name="Alice")
    client = APIClient()
    client.force_authenticate(user=user)

    res = client.patch(
        "/api/v1/me/",
        {
            "full_name": "Alice Sharma",
            "phone": "+919876543210",
            "date_of_birth": "2012-05-01",
            "address": "123 Secret Lane",
            "work_occupation": "Student",
            "skills_interests": ["Badminton", "Singing"],
        },
        format="json",
    )
    assert res.status_code == 200
    data = res.json()
    assert data["directory_opt_in"] is False
    assert data["age_group"] == MemberProfile.AgeGroup.UNDER_16
    assert data["version"] == 2

    # Invalid phone rejected
    bad_phone = client.patch("/api/v1/me/", {"phone": "not-a-phone"}, format="json")
    assert bad_phone.status_code == 400

    # Valid PNG avatar upload succeeds
    avatar = SimpleUploadedFile("me.png", _make_png_bytes(), content_type="image/png")
    res_av = client.post("/api/v1/me/avatar/", {"avatar": avatar}, format="multipart")
    assert res_av.status_code == 200
    assert res_av.json()["avatar_url"] is not None

    # Non-image avatar rejected
    bad_av = SimpleUploadedFile("evil.txt", b"not an image", content_type="text/plain")
    res_bad = client.post("/api/v1/me/avatar/", {"avatar": bad_av}, format="multipart")
    assert res_bad.status_code == 400


@pytest.mark.django_db
def test_directory_enforces_strict_zero_pii_leakage() -> None:
    u_private = User.objects.create_user(email="private@example.com")
    p_private = ensure_member_profile_for_user(u_private, display_name="Private Member")
    p_private.phone = "+919111111111"
    p_private.address = "Private Address"
    p_private.directory_opt_in = False
    p_private.save()

    u_opted = User.objects.create_user(email="opted@example.com")
    p_opted = ensure_member_profile_for_user(u_opted, display_name="Opted Member")
    p_opted.phone = "+919222222222"
    p_opted.address = "Hidden Street 42"
    p_opted.date_of_birth = "1995-03-15"
    p_opted.work_occupation = "Engineer"
    p_opted.skills_interests = ["Carrom", "Chess"]
    p_opted.directory_opt_in = True
    p_opted.save()

    # Walk-in guest must never appear in directory
    create_guest_profile(full_name="Walkin Kid", age_group="UNDER_12")

    # Unauthenticated visitor receives 403 and zero data
    anon_client = APIClient()
    assert anon_client.get("/api/v1/directory/").status_code == 403
    assert anon_client.get("/api/v1/me/").status_code == 403

    # Authenticated non-Admin member sees ONLY opted-in non-guest member and NEVER email/address/DOB
    member_client = APIClient()
    member_client.force_authenticate(user=u_private)
    res = member_client.get("/api/v1/directory/?q=Carrom")
    assert res.status_code == 200
    rows = res.json()
    assert len(rows) == 1
    entry = rows[0]
    assert set(entry.keys()) == {
        "id",
        "full_name",
        "avatar_url",
        "age_group",
        "father_or_spouse_name",
        "village_unit",
        "district",
        "skills_interests",
        "work_occupation",
        "phone",
    }
    assert "email" not in entry
    assert "address" not in entry
    assert "date_of_birth" not in entry
    assert "claim_code" not in entry
    assert entry["full_name"] == "Opted Member"

    # Toggling directory_opt_in OFF removes member immediately
    p_opted.directory_opt_in = False
    p_opted.save()
    assert member_client.get("/api/v1/directory/").json() == []
