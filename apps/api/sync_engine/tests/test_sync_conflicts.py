"""Tests for field-level LWW merge, SyncConflict creation, and Admin resolution actions."""

import uuid

import pytest
from rest_framework.test import APIClient

from accounts.adapters import ensure_member_profile_for_user
from accounts.models import RoleAssignment, User
from accounts.services.roles import assign_role
from sync_engine.models import SyncConflict


@pytest.mark.django_db
def test_overlapping_offline_edit_creates_conflict_and_supports_revert_and_manual_edit() -> None:
    admin_user = User.objects.create_user(email="admin@example.com")
    admin_profile = ensure_member_profile_for_user(admin_user, display_name="Admin")
    assign_role(admin_profile, RoleAssignment.Role.ADMIN)

    member_user = User.objects.create_user(email="member@example.com")
    member_profile = ensure_member_profile_for_user(member_user, display_name="Member A")

    admin_client = APIClient()
    admin_client.force_authenticate(user=admin_user)
    member_client = APIClient()
    member_client.force_authenticate(user=member_user)

    # Regular member cannot access /api/v1/conflicts/
    assert member_client.get("/api/v1/conflicts/").status_code == 403

    # Device 1 pushes update at v1 -> server becomes v2
    res1 = member_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "MemberProfile",
                    "entity_id": str(member_profile.id),
                    "operation": "UPSERT",
                    "base_version": 1,
                    "payload": {"work_occupation": "Teacher"},
                    "field_timestamps": {"work_occupation": "2026-12-18T10:00:00Z"},
                }
            ]
        },
        format="json",
    )
    assert res1.json()["results"][0]["status"] == "APPLIED"

    # Non-overlapping edit from stale v1 (phone only) merges cleanly with NO conflict
    res_non_overlap = member_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "MemberProfile",
                    "entity_id": str(member_profile.id),
                    "operation": "UPSERT",
                    "base_version": 1,
                    "payload": {"phone": "+919876543210"},
                    "field_timestamps": {"phone": "2026-12-18T10:05:00Z"},
                }
            ]
        },
        format="json",
    )
    assert res_non_overlap.json()["results"][0]["status"] == "APPLIED"
    assert SyncConflict.objects.count() == 0

    # Overlapping edit from stale v1 on work_occupation with newer timestamp -> MERGED_WITH_CONFLICT
    res_conflict = admin_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "MemberProfile",
                    "entity_id": str(member_profile.id),
                    "operation": "UPSERT",
                    "base_version": 1,
                    "payload": {"work_occupation": "Principal"},
                    "field_timestamps": {"work_occupation": "2026-12-18T10:10:00Z"},
                }
            ]
        },
        format="json",
    )
    r = res_conflict.json()["results"][0]
    assert r["status"] == "MERGED_WITH_CONFLICT"
    conflict_id = r["conflict_id"]
    assert conflict_id is not None

    member_profile.refresh_from_db()
    assert member_profile.work_occupation == "Principal"
    assert admin_client.get("/api/v1/sync/pull/").json()["open_conflicts_count"] == 1

    # Admin reverts to previous server snapshot ("Teacher")
    res_revert = admin_client.post(
        f"/api/v1/conflicts/{conflict_id}/resolve/",
        {"action": "REVERTED"},
        format="json",
    )
    assert res_revert.status_code == 200
    assert res_revert.json()["resolution_status"] == "REVERTED"
    member_profile.refresh_from_db()
    assert member_profile.work_occupation == "Teacher"

    # Trigger another conflict and resolve via MANUALLY_EDITED with inline overrides
    res_conflict2 = admin_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "MemberProfile",
                    "entity_id": str(member_profile.id),
                    "operation": "UPSERT",
                    "base_version": 1,
                    "payload": {"work_occupation": "Professor"},
                    "field_timestamps": {"work_occupation": "2026-12-18T10:20:00Z"},
                }
            ]
        },
        format="json",
    )
    c2_id = res_conflict2.json()["results"][0]["conflict_id"]
    res_manual = admin_client.post(
        f"/api/v1/conflicts/{c2_id}/resolve/",
        {"action": "MANUALLY_EDITED", "manual_overrides": {"work_occupation": "Senior Lecturer"}},
        format="json",
    )
    assert res_manual.status_code == 200
    assert res_manual.json()["resolution_status"] == "MANUALLY_EDITED"
    member_profile.refresh_from_db()
    assert member_profile.work_occupation == "Senior Lecturer"
