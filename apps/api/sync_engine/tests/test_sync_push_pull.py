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


@pytest.mark.django_db
def test_sync_pull_scoped_organizer_isolated_from_other_draft_festivals_and_global_conflicts() -> (
    None
):
    from events.models import (
        ActivityModule,
        EventCategory,
        EventRegistration,
        Festival,
        JudgeScore,
        PerformanceEntry,
    )
    from sync_engine.models import SyncConflict

    fest_a = Festival.objects.create(title="Draft Event A", slug="draft-a", is_published=False)
    fest_b = Festival.objects.create(title="Draft Event B", slug="draft-b", is_published=False)
    mod_a = ActivityModule.objects.create(
        festival=fest_a,
        name="Stage A",
        kind=ActivityModule.Kind.CULTURAL,
        template_type=ActivityModule.TemplateType.JUDGE_RUBRIC,
    )
    mod_b = ActivityModule.objects.create(
        festival=fest_b,
        name="Stage B",
        kind=ActivityModule.Kind.CULTURAL,
        template_type=ActivityModule.TemplateType.JUDGE_RUBRIC,
    )
    cat_a = EventCategory.objects.create(module=mod_a, name="Open A")
    cat_b = EventCategory.objects.create(module=mod_b, name="Open B")

    judge_u = User.objects.create_user(email="judge-b12@example.com")
    judge_p = ensure_member_profile_for_user(judge_u, display_name="Judge B12")
    perf_u = User.objects.create_user(email="perf-b12@example.com")
    perf_p = ensure_member_profile_for_user(perf_u, display_name="Performer B12")

    reg_a = EventRegistration.objects.create(category=cat_a, member=perf_p)
    reg_b = EventRegistration.objects.create(category=cat_b, member=perf_p)
    entry_a = PerformanceEntry.objects.create(category=cat_a, registration=reg_a, order_number=1)
    entry_b = PerformanceEntry.objects.create(category=cat_b, registration=reg_b, order_number=1)
    score_a = JudgeScore.objects.create(
        entry=entry_a, judge_member=judge_p, criterion_scores={"tone": 8}, total_score=8
    )
    score_b = JudgeScore.objects.create(
        entry=entry_b, judge_member=judge_p, criterion_scores={"tone": 9}, total_score=9
    )

    SyncConflict.objects.create(
        entity_type="MemberProfile",
        entity_id=perf_p.id,
        incoming_actor=judge_p,
        conflicting_fields=["full_name"],
        server_snapshot={"full_name": "A"},
        incoming_payload={"full_name": "B"},
        merged_snapshot={"full_name": "B"},
        resolution_status=SyncConflict.ResolutionStatus.OPEN,
    )

    scoped_u = User.objects.create_user(email="scoped-org-a@example.com")
    scoped_p = ensure_member_profile_for_user(scoped_u, display_name="Scoped Org A")
    RoleAssignment.objects.create(
        member=scoped_p, role=RoleAssignment.Role.ORGANIZER, scope_festival_id=fest_a.id
    )

    admin_u = User.objects.create_user(email="global-admin-b12@example.com")
    admin_p = ensure_member_profile_for_user(admin_u, display_name="Global Admin")
    RoleAssignment.objects.create(member=admin_p, role=RoleAssignment.Role.ADMIN)

    client = APIClient()
    client.force_authenticate(user=scoped_u)
    scoped_res = client.get("/api/v1/sync/pull/")
    assert scoped_res.status_code == 200
    scoped_data = scoped_res.json()

    pulled_fest_ids = {f["id"] for f in scoped_data["festivals"]}
    pulled_score_ids = {s["id"] for s in scoped_data["judge_scores"]}
    assert str(fest_a.id) in pulled_fest_ids
    assert str(fest_b.id) not in pulled_fest_ids
    assert str(score_a.id) in pulled_score_ids
    assert str(score_b.id) not in pulled_score_ids
    assert scoped_data["open_conflicts_count"] == 0

    client.force_authenticate(user=admin_u)
    admin_res = client.get("/api/v1/sync/pull/")
    assert admin_res.status_code == 200
    admin_data = admin_res.json()
    admin_fest_ids = {f["id"] for f in admin_data["festivals"]}
    admin_score_ids = {s["id"] for s in admin_data["judge_scores"]}
    assert str(fest_a.id) in admin_fest_ids
    assert str(fest_b.id) in admin_fest_ids
    assert str(score_a.id) in admin_score_ids
    assert str(score_b.id) in admin_score_ids
    assert admin_data["open_conflicts_count"] == 1
