"""Tests for Guest walk-in creation, Scorer non-PII boundary, self-claim, and Admin merge."""

import pytest
from rest_framework.test import APIClient

from accounts.adapters import ensure_member_profile_for_user
from accounts.models import MemberProfile, RoleAssignment, User
from accounts.services.roles import assign_role


@pytest.mark.django_db
def test_organizer_creates_guest_and_member_claims_atomically() -> None:
    scorer_user = User.objects.create_user(email="scorer@example.com")
    scorer_profile = ensure_member_profile_for_user(scorer_user, display_name="Court Organizer")
    assign_role(scorer_profile, RoleAssignment.Role.ORGANIZER)

    scorer_client = APIClient()
    scorer_client.force_authenticate(user=scorer_user)

    # Somebody who scores one match reads and makes no cards (ADR 0021).
    match_user = User.objects.create_user(email="match@example.com")
    match_profile = ensure_member_profile_for_user(match_user, display_name="Match Scorer")
    RoleAssignment.objects.create(member=match_profile, role=RoleAssignment.Role.MATCH_SCORER)
    match_client = APIClient()
    match_client.force_authenticate(user=match_user)
    assert match_client.get("/api/v1/admin/members/").status_code == 403
    assert match_client.get("/api/v1/guests/").status_code == 403
    walk_in = {"full_name": "Rohan Junior", "age_group": "UNDER_12", "gender": "MALE"}
    assert match_client.post("/api/v1/guests/", walk_in, format="json").status_code == 403

    # An organizer creates walk-in Guest profile
    res_create = scorer_client.post(
        "/api/v1/guests/",
        {"full_name": "Rohan Junior", "age_group": "UNDER_12", "gender": "MALE"},
        format="json",
    )
    assert res_create.status_code == 201
    guest_data = res_create.json()
    assert guest_data["is_guest_profile"] is True
    assert guest_data["claim_code"].startswith("MOC-")
    assert "address" not in guest_data
    assert "date_of_birth" not in guest_data
    claim_code = guest_data["claim_code"]

    # New user signs up and claims Guest profile via /me/claim-profile/
    new_user = User.objects.create_user(email="rohan@example.com")
    new_profile = ensure_member_profile_for_user(new_user, display_name="Rohan")
    new_profile.work_occupation = "School Student"
    new_profile.save()

    new_client = APIClient()
    new_client.force_authenticate(user=new_user)
    res_claim = new_client.post(
        "/api/v1/me/claim-profile/", {"claim_code": claim_code}, format="json"
    )
    assert res_claim.status_code == 200
    merged = res_claim.json()
    # Preserves non-empty account field while filling missing guest fields
    assert merged["work_occupation"] == "School Student"
    assert merged["age_group"] == "UNDER_12"
    assert merged["gender"] == "MALE"
    assert merged["is_guest_profile"] is False

    # Duplicate guest retired and claim code cannot be reused
    assert MemberProfile.objects.filter(claim_code=claim_code).count() == 0
    assert (
        new_client.post(
            "/api/v1/me/claim-profile/", {"claim_code": claim_code}, format="json"
        ).status_code
        == 400
    )


@pytest.mark.django_db
def test_admin_merges_guest_into_existing_member() -> None:
    admin_user = User.objects.create_user(email="admin@example.com")
    admin_profile = ensure_member_profile_for_user(admin_user, display_name="Admin")
    assign_role(admin_profile, RoleAssignment.Role.ADMIN)

    target_user = User.objects.create_user(email="elder@example.com")
    target_profile = ensure_member_profile_for_user(target_user, display_name="Dada Ji")

    admin_client = APIClient()
    admin_client.force_authenticate(user=admin_user)

    guest_res = admin_client.post(
        "/api/v1/guests/",
        {"full_name": "Dada Ji Walkin", "age_group": "SENIOR_45_PLUS"},
        format="json",
    )
    guest_id = guest_res.json()["id"]

    merge_res = admin_client.post(
        f"/api/v1/admin/guests/{guest_id}/merge/",
        {"target_member_id": str(target_profile.id)},
        format="json",
    )
    assert merge_res.status_code == 200
    assert merge_res.json()["age_group"] == "SENIOR_45_PLUS"
    assert not MemberProfile.objects.filter(pk=guest_id).exists()
