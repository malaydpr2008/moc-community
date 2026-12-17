"""Tests for POST /api/v1/sync/push/ and GET /api/v1/sync/pull/."""

import uuid

import pytest
from rest_framework.test import APIClient

from accounts.adapters import ensure_member_profile_for_user
from accounts.models import MemberProfile, RoleAssignment, User
from accounts.services.roles import assign_role


@pytest.mark.django_db
def test_sync_push_idempotency_rbac_and_offline_guest() -> None:
    scorer_user = User.objects.create_user(email="scorer@example.com")
    scorer_profile = ensure_member_profile_for_user(scorer_user, display_name="Scorer")
    assign_role(scorer_profile, RoleAssignment.Role.SCORER)

    other_user = User.objects.create_user(email="other@example.com")
    other_profile = ensure_member_profile_for_user(other_user, display_name="Other Member")

    client = APIClient()
    client.force_authenticate(user=scorer_user)

    mut_self_id = str(uuid.uuid4())
    mut_guest_id = str(uuid.uuid4())
    mut_forbidden_id = str(uuid.uuid4())
    guest_uuid = str(uuid.uuid4())

    batch = {
        "mutations": [
            {
                "mutation_id": mut_self_id,
                "entity_type": "MemberProfile",
                "entity_id": str(scorer_profile.id),
                "operation": "UPSERT",
                "base_version": 1,
                "payload": {"work_occupation": "Coach", "skills_interests": ["Badminton"]},
                "field_timestamps": {
                    "work_occupation": "2026-12-18T10:00:00Z",
                    "skills_interests": "2026-12-18T10:00:00Z",
                },
            },
            {
                "mutation_id": mut_guest_id,
                "entity_type": "MemberProfile",
                "entity_id": guest_uuid,
                "operation": "UPSERT",
                "base_version": 0,
                "payload": {
                    "full_name": "Offline Walkin",
                    "age_group": "UNDER_16",
                    "is_guest_profile": True,
                    "claim_code": "MOC-7722",
                },
                "field_timestamps": {"full_name": "2026-12-18T10:01:00Z"},
            },
            {
                "mutation_id": mut_forbidden_id,
                "entity_type": "MemberProfile",
                "entity_id": str(other_profile.id),
                "operation": "UPSERT",
                "base_version": 1,
                "payload": {"work_occupation": "Hacked"},
                "field_timestamps": {"work_occupation": "2026-12-18T10:02:00Z"},
            },
        ]
    }

    res = client.post("/api/v1/sync/push/", batch, format="json")
    assert res.status_code == 200
    results = {r["mutation_id"]: r for r in res.json()["results"]}
    assert results[mut_self_id]["status"] == "APPLIED"
    assert results[mut_guest_id]["status"] == "APPLIED"
    assert results[mut_forbidden_id]["status"] == "REJECTED_FORBIDDEN"

    # Verify offline guest preserved client-generated MOC-7722 code
    guest = MemberProfile.objects.get(pk=guest_uuid)
    assert guest.is_guest_profile is True
    assert guest.claim_code == "MOC-7722"

    # Replaying same mutation_id returns ALREADY_APPLIED without bumping version again
    scorer_profile.refresh_from_db()
    v_before = scorer_profile.version
    replay = client.post(
        "/api/v1/sync/push/", {"mutations": [batch["mutations"][0]]}, format="json"
    )
    assert replay.status_code == 200
    assert replay.json()["results"][0]["status"] == "ALREADY_APPLIED"
    scorer_profile.refresh_from_db()
    assert scorer_profile.version == v_before


@pytest.mark.django_db
def test_sync_pull_respects_directory_privacy() -> None:
    u1 = User.objects.create_user(email="u1@example.com")
    ensure_member_profile_for_user(u1, display_name="User One")

    u2 = User.objects.create_user(email="u2@example.com")
    p2 = ensure_member_profile_for_user(u2, display_name="Opted User")
    p2.address = "Top Secret St"
    p2.date_of_birth = "1990-01-01"
    p2.directory_opt_in = True
    p2.save()

    client = APIClient()
    client.force_authenticate(user=u1)
    res = client.get("/api/v1/sync/pull/")
    assert res.status_code == 200
    data = res.json()
    assert data["open_conflicts_count"] == 0
    assert len(data["directory_members"]) == 1
    entry = data["directory_members"][0]
    assert "address" not in entry
    assert "date_of_birth" not in entry
    assert "email" not in entry
