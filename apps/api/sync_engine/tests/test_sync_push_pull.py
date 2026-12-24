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
    assign_role(scorer_profile, RoleAssignment.Role.ORGANIZER)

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
                "entity_id": str(scorer_profile.id),
                "operation": "UPSERT",
                "base_version": 1,
                "payload": {"work_occupation": "Hacked"},
                "field_timestamps": {"work_occupation": "2026-12-18T10:02:00Z"},
            },
        ]
    }

    forbidden = batch["mutations"].pop()
    # Whoever scores one match edits no card but their own, and makes none (ADR 0021).
    RoleAssignment.objects.create(member=other_profile, role=RoleAssignment.Role.MATCH_SCORER)
    other = APIClient()
    other.force_authenticate(user=other_user)
    own_guest = {**batch["mutations"][1], "mutation_id": str(uuid.uuid4())}
    refused = other.post("/api/v1/sync/push/", {"mutations": [forbidden, own_guest]}, format="json")
    assert [r["status"] for r in refused.json()["results"]] == ["REJECTED_FORBIDDEN"] * 2
    assert other.get("/api/v1/sync/pull/").json()["guests"] == []

    res = client.post("/api/v1/sync/push/", batch, format="json")
    assert res.status_code == 200
    results = {r["mutation_id"]: r for r in res.json()["results"]}
    assert results[mut_self_id]["status"] == "APPLIED"
    assert results[mut_guest_id]["status"] == "APPLIED"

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


@pytest.mark.django_db
def test_sync_conflicts_isolated_from_festival_scoped_admins_and_organizers() -> None:
    from events.models import ActivityModule, EventCategory, EventRegistration, Festival
    from sync_engine.models import SyncConflict

    fest_a = Festival.objects.create(title="Fest A", slug="conflict-fest-a", is_published=True)
    fest_b = Festival.objects.create(title="Fest B", slug="conflict-fest-b", is_published=True)
    mod_a = ActivityModule.objects.create(festival=fest_a, name="Badminton A")
    cat_a = EventCategory.objects.create(module=mod_a, name="Open Solo A")

    player_u = User.objects.create_user(email="conflict-player@example.com")
    player_p = ensure_member_profile_for_user(player_u, display_name="Player A")
    player_p.phone = "+919876543210"
    player_p.address = "42 Secret Lane"
    player_p.save()

    reg_a = EventRegistration.objects.create(
        category=cat_a,
        member=player_p,
        notes="VIP medical accommodation",
    )

    reg_conflict = SyncConflict.objects.create(
        entity_type="EventRegistration",
        entity_id=reg_a.id,
        incoming_actor=player_p,
        conflicting_fields=["notes"],
        server_snapshot={"category_id": str(cat_a.id), "notes": "VIP medical accommodation"},
        incoming_payload={"notes": "Updated staff note"},
        merged_snapshot={"category_id": str(cat_a.id), "notes": "Updated staff note"},
        resolution_status=SyncConflict.ResolutionStatus.OPEN,
    )
    profile_conflict = SyncConflict.objects.create(
        entity_type="MemberProfile",
        entity_id=player_p.id,
        incoming_actor=player_p,
        conflicting_fields=["phone"],
        server_snapshot={"phone": "+919876543210", "address": "42 Secret Lane"},
        incoming_payload={"phone": "+919111122222"},
        merged_snapshot={"phone": "+919111122222", "address": "42 Secret Lane"},
        resolution_status=SyncConflict.ResolutionStatus.OPEN,
    )

    org_b_u = User.objects.create_user(email="org-b@example.com")
    org_b_p = ensure_member_profile_for_user(org_b_u, display_name="Org B")
    assign_role(org_b_p, RoleAssignment.Role.ORGANIZER, scope_festival_id=fest_b.id)

    admin_b_u = User.objects.create_user(email="admin-b@example.com")
    admin_b_p = ensure_member_profile_for_user(admin_b_u, display_name="Admin B")
    assign_role(admin_b_p, RoleAssignment.Role.ADMIN, scope_festival_id=fest_b.id)

    org_a_u = User.objects.create_user(email="org-a@example.com")
    org_a_p = ensure_member_profile_for_user(org_a_u, display_name="Org A")
    assign_role(org_a_p, RoleAssignment.Role.ORGANIZER, scope_festival_id=fest_a.id)

    global_org_u = User.objects.create_user(email="global-org@example.com")
    global_org_p = ensure_member_profile_for_user(global_org_u, display_name="Global Org")
    assign_role(global_org_p, RoleAssignment.Role.ORGANIZER)

    client = APIClient()
    for user in (org_b_u, admin_b_u, org_a_u):
        client.force_authenticate(user=user)
        assert client.get("/api/v1/conflicts/").status_code == 403
        assert client.get("/api/v1/conflicts/?status=ALL").status_code == 403
        assert (
            client.post(
                f"/api/v1/conflicts/{reg_conflict.id}/resolve/",
                {"action": "ACCEPTED"},
                format="json",
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/conflicts/{profile_conflict.id}/resolve/",
                {"action": "REVERTED"},
                format="json",
            ).status_code
            == 403
        )
        assert client.get("/api/v1/sync/pull/").json()["open_conflicts_count"] == 0

    reg_conflict.refresh_from_db()
    profile_conflict.refresh_from_db()
    assert reg_conflict.resolution_status == SyncConflict.ResolutionStatus.OPEN
    assert profile_conflict.resolution_status == SyncConflict.ResolutionStatus.OPEN

    client.force_authenticate(user=global_org_u)
    list_res = client.get("/api/v1/conflicts/")
    assert list_res.status_code == 200
    assert {c["id"] for c in list_res.json()} == {str(reg_conflict.id), str(profile_conflict.id)}
    assert client.get("/api/v1/sync/pull/").json()["open_conflicts_count"] == 2

    resolve_res = client.post(
        f"/api/v1/conflicts/{reg_conflict.id}/resolve/",
        {"action": "ACCEPTED"},
        format="json",
    )
    assert resolve_res.status_code == 200
    assert resolve_res.json()["resolution_status"] == "ACCEPTED"


@pytest.mark.django_db
def test_event_registration_sync_validates_notes_type_and_length() -> None:
    from events.models import ActivityModule, EventCategory, EventRegistration, Festival

    fest = Festival.objects.create(title="Notes Fest", slug="notes-fest", is_published=True)
    mod = ActivityModule.objects.create(festival=fest, name="Carrom")
    cat = EventCategory.objects.create(module=mod, name="Open")

    staff_u = User.objects.create_user(email="notes-staff@example.com")
    staff_p = ensure_member_profile_for_user(staff_u, display_name="Staff")
    assign_role(staff_p, RoleAssignment.Role.ORGANIZER)

    player_u = User.objects.create_user(email="notes-player@example.com")
    player_p = ensure_member_profile_for_user(player_u, display_name="Player")
    reg = EventRegistration.objects.create(category=cat, member=player_p, notes="Existing note")

    client = APIClient()
    client.force_authenticate(user=staff_u)

    def _push(notes_val: object) -> dict:
        res = client.post(
            "/api/v1/sync/push/",
            {
                "mutations": [
                    {
                        "mutation_id": str(uuid.uuid4()),
                        "entity_type": "EventRegistration",
                        "entity_id": str(reg.id),
                        "operation": "UPSERT",
                        "base_version": reg.version,
                        "payload": {"notes": notes_val},
                        "field_timestamps": {"notes": "2026-12-21T10:00:00Z"},
                    }
                ]
            },
            format="json",
        )
        assert res.status_code == 200
        return res.json()["results"][0]

    assert _push(123)["status"] == "REJECTED_INVALID"
    assert _push(["bad"])["status"] == "REJECTED_INVALID"
    assert _push("x" * 501)["status"] == "REJECTED_INVALID"
    reg.refresh_from_db()
    assert reg.notes == "Existing note"

    ok = _push("  Prefers morning  ")
    assert ok["status"] == "APPLIED"
    reg.refresh_from_db()
    assert reg.notes == "Prefers morning"

    cleared = _push(None)
    assert cleared["status"] == "APPLIED"
    reg.refresh_from_db()
    assert reg.notes == ""


@pytest.mark.django_db
def test_scoped_member_manager_does_not_receive_global_notes_or_intake() -> None:
    from events.models import (
        ActivityModule,
        EventCategory,
        EventRegistration,
        Festival,
        RegistrationRequest,
    )
    from events.permissions import can_enter_people

    fest_a = Festival.objects.create(title="MM Fest A", slug="mm-fest-a", is_published=True)
    fest_b = Festival.objects.create(title="MM Fest B", slug="mm-fest-b", is_published=True)
    mod_b = ActivityModule.objects.create(festival=fest_b, name="Chess")
    cat_b = EventCategory.objects.create(module=mod_b, name="Open")

    player_u = User.objects.create_user(email="mm-player@example.com")
    player_p = ensure_member_profile_for_user(player_u, display_name="Player B")
    reg_b = EventRegistration.objects.create(
        category=cat_b,
        member=player_p,
        notes="Private staff remark",
    )
    reg_req = RegistrationRequest.objects.create(
        festival=fest_b,
        reference_code="REG-MM001",
        full_name="Waiting Applicant",
        status=RegistrationRequest.Status.WAITING,
    )

    scoped_mm_u = User.objects.create_user(email="scoped-mm@example.com")
    scoped_mm_p = ensure_member_profile_for_user(scoped_mm_u, display_name="Scoped MM")
    assign_role(scoped_mm_p, RoleAssignment.Role.MEMBER_MANAGER, scope_festival_id=fest_a.id)

    global_mm_u = User.objects.create_user(email="global-mm@example.com")
    global_mm_p = ensure_member_profile_for_user(global_mm_u, display_name="Global MM")
    assign_role(global_mm_p, RoleAssignment.Role.MEMBER_MANAGER)

    assert can_enter_people(scoped_mm_p, mod_b) is False
    assert can_enter_people(global_mm_p, mod_b) is True

    client = APIClient()
    client.force_authenticate(user=scoped_mm_u)
    scoped_pull = client.get("/api/v1/sync/pull/").json()
    scoped_reg = next(r for r in scoped_pull["registrations"] if r["id"] == str(reg_b.id))
    assert "notes" not in scoped_reg
    assert scoped_pull["registration_requests"] == []
    scoped_push = client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "RegistrationRequest",
                    "entity_id": str(reg_req.id),
                    "operation": "UPSERT",
                    "base_version": reg_req.version,
                    "payload": {"action": "reject"},
                    "field_timestamps": {},
                }
            ]
        },
        format="json",
    )
    assert scoped_push.status_code == 200
    assert scoped_push.json()["results"][0]["status"] == "REJECTED_FORBIDDEN"

    client.force_authenticate(user=global_mm_u)
    global_pull = client.get("/api/v1/sync/pull/").json()
    global_reg = next(r for r in global_pull["registrations"] if r["id"] == str(reg_b.id))
    assert global_reg["notes"] == "Private staff remark"
    assert len(global_pull["registration_requests"]) == 1
