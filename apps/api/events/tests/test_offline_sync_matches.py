"""Offline Sync tests for MatchSyncHandler, EventRegistrationSyncHandler, conflicts & pull delta."""

from __future__ import annotations

import uuid

import pytest
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment, User
from accounts.services.guests import create_guest_profile
from accounts.services.roles import assign_role
from events.models import ActivityModule, EventCategory, EventRegistration, Festival, Match
from sync_engine.models import SyncConflict


@pytest.mark.django_db
def test_offline_match_sync_idempotency_knockout_advance_and_conflict():
    admin_user = User.objects.create_user(email="sync-admin@samaj.test")
    admin_profile = MemberProfile.objects.create(user=admin_user, full_name="Sync Admin")
    assign_role(admin_profile, RoleAssignment.Role.ADMIN)

    scorer2_user = User.objects.create_user(email="sync-scorer2@samaj.test")
    scorer2_profile = MemberProfile.objects.create(user=scorer2_user, full_name="Scorer Two")
    assign_role(scorer2_profile, RoleAssignment.Role.ORGANIZER)

    fest = Festival.objects.create(title="Offline Sync Fest", is_published=True)
    mod = ActivityModule.objects.create(
        festival=fest,
        name="Table Tennis",
        template_type=ActivityModule.TemplateType.SETS_POINTS,
        live_status=ActivityModule.LiveStatus.LIVE,
    )
    cat = EventCategory.objects.create(
        module=mod,
        name="TT Knockout",
        entry_type=EventCategory.EntryType.SOLO,
        format=EventCategory.Format.KNOCKOUT,
    )

    g1 = create_guest_profile(full_name="Guest A")
    g2 = create_guest_profile(full_name="Guest B")
    r1 = EventRegistration.objects.create(category=cat, member=g1, status="CHECKED_IN")
    r2 = EventRegistration.objects.create(category=cat, member=g2, status="CHECKED_IN")

    final_m = Match.objects.create(
        category=cat, round_label="Final", round_number=2, bracket_position=1
    )
    sf_m = Match.objects.create(
        category=cat,
        round_label="Semi-Final",
        round_number=1,
        bracket_position=1,
        next_match=final_m,
        next_match_slot=Match.Side.A,
        side_a_registration=r1,
        side_b_registration=r2,
        status=Match.Status.SCHEDULED,
        version=1,
        field_updated_at={"status": "2026-12-18T01:00:00Z"},
    )

    client1 = APIClient()
    client1.force_authenticate(user=admin_user)

    # Device 1 pushes completed match offline
    mut1_id = str(uuid.uuid4())
    push1 = client1.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": mut1_id,
                    "entity_type": "Match",
                    "entity_id": str(sf_m.id),
                    "operation": "UPSERT",
                    "base_version": 1,
                    "payload": {
                        "status": "COMPLETED",
                        "score_payload": {"sets": [{"a": 21, "b": 6}, {"a": 21, "b": 8}]},
                    },
                    "field_timestamps": {
                        "status": "2026-12-18T02:00:00Z",
                        "score_payload": "2026-12-18T02:00:00Z",
                    },
                }
            ]
        },
        format="json",
    )
    assert push1.status_code == 200
    assert push1.data["results"][0]["status"] == "APPLIED"

    # Replaying exact same mutation_id is idempotent
    replay = client1.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": mut1_id,
                    "entity_type": "Match",
                    "entity_id": str(sf_m.id),
                    "operation": "UPSERT",
                    "base_version": 1,
                    "payload": {"status": "COMPLETED"},
                    "field_timestamps": {"status": "2026-12-18T02:00:00Z"},
                }
            ]
        },
        format="json",
    )
    assert replay.data["results"][0]["status"] == "ALREADY_APPLIED"

    # Verify Knockout winner advanced into Final
    final_m.refresh_from_db()
    assert final_m.side_a_registration_id == r1.id

    # Device 2 pushes other points for the same winner -> MERGED_WITH_CONFLICT + SyncConflict.
    # Another winner is a question for the admins: test_other_results.py.
    client2 = APIClient()
    client2.force_authenticate(user=scorer2_user)
    push2 = client2.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "Match",
                    "entity_id": str(sf_m.id),
                    "operation": "UPSERT",
                    "base_version": 1,
                    "payload": {
                        "status": "COMPLETED",
                        "score_payload": {"sets": [{"a": 21, "b": 9}, {"a": 21, "b": 7}]},
                    },
                    "field_timestamps": {
                        "status": "2026-12-18T02:05:00Z",
                        "score_payload": "2026-12-18T02:05:00Z",
                    },
                }
            ]
        },
        format="json",
    )
    assert push2.status_code == 200
    assert push2.data["results"][0]["status"] == "MERGED_WITH_CONFLICT"
    conflict_id = push2.data["results"][0]["conflict_id"]
    assert SyncConflict.objects.filter(pk=conflict_id, entity_type="Match").exists()

    # Extended sync/pull includes festivals, modules, categories, registrations, matches
    pull_res = client1.get("/api/v1/sync/pull/")
    assert pull_res.status_code == 200
    assert pull_res.data["open_conflicts_count"] >= 1
    assert any(f["id"] == str(fest.id) for f in pull_res.data["festivals"])
    assert any(m["id"] == str(sf_m.id) for m in pull_res.data["matches"])


@pytest.mark.django_db
def test_offline_walkin_registration_sync_and_forbidden_member():
    scorer_user = User.objects.create_user(email="reg-scorer@samaj.test")
    scorer_profile = MemberProfile.objects.create(user=scorer_user, full_name="Walkin Scorer")
    assign_role(scorer_profile, RoleAssignment.Role.ORGANIZER)

    regular_user = User.objects.create_user(email="reg-regular@samaj.test")
    MemberProfile.objects.create(user=regular_user, full_name="Regular Member")

    fest = Festival.objects.create(title="Walkin Fest", is_published=True)
    mod = ActivityModule.objects.create(festival=fest, name="Carrom")
    cat = EventCategory.objects.create(module=mod, name="Open Solo")
    guest = create_guest_profile(full_name="Offline Walk-in")

    new_reg_id = str(uuid.uuid4())
    payload_batch = {
        "mutations": [
            {
                "mutation_id": str(uuid.uuid4()),
                "entity_type": "EventRegistration",
                "entity_id": new_reg_id,
                "operation": "UPSERT",
                "base_version": 0,
                "payload": {
                    "category_id": str(cat.id),
                    "member_id": str(guest.id),
                    "status": "CHECKED_IN",
                },
                "field_timestamps": {"status": "2026-12-18T02:10:00Z"},
            }
        ]
    }

    # Regular member is rejected
    reg_client = APIClient()
    reg_client.force_authenticate(user=regular_user)
    denied = reg_client.post("/api/v1/sync/push/", payload_batch, format="json")
    assert denied.data["results"][0]["status"] == "REJECTED_FORBIDDEN"

    # Scorer succeeds
    scorer_client = APIClient()
    scorer_client.force_authenticate(user=scorer_user)
    ok = scorer_client.post("/api/v1/sync/push/", payload_batch, format="json")
    assert ok.data["results"][0]["status"] == "APPLIED"
    assert EventRegistration.objects.filter(pk=new_reg_id, status="CHECKED_IN").exists()
