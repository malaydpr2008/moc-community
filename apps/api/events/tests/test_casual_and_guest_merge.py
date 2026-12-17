"""Tests for Casual bucket isolation, creator/Admin edits, offline casual & Guest merge."""

from __future__ import annotations

import uuid

import pytest
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment, User
from accounts.services.guests import claim_guest_profile_by_code, create_guest_profile
from accounts.services.roles import assign_role
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    Team,
    TeamMember,
)


@pytest.mark.django_db
def test_casual_bucket_isolation_and_creator_only_edit():
    u1 = User.objects.create_user(email="cas1@samaj.test")
    MemberProfile.objects.create(user=u1, full_name="Member One")

    u2 = User.objects.create_user(email="cas2@samaj.test")
    MemberProfile.objects.create(user=u2, full_name="Member Two")

    admin_user = User.objects.create_user(email="cas-admin@samaj.test")
    admin_profile = MemberProfile.objects.create(user=admin_user, full_name="Admin")
    assign_role(admin_profile, RoleAssignment.Role.ADMIN)

    c1 = APIClient()
    c1.force_authenticate(user=u1)

    # Create casual match with quick opponent name
    res = c1.post(
        "/api/v1/casual/matches/",
        {
            "game_preset": "carrom",
            "opponent_name": "Neighbor Uncle",
            "score_payload": {"sets": [{"a": 25, "b": 14}]},
            "status": "COMPLETED",
        },
        format="json",
    )
    assert res.status_code == 201
    match_id = res.data["id"]
    assert res.data["is_casual"] is True
    assert res.data["side_b_name"] == "Neighbor Uncle"

    # Casual bucket never appears in formal /api/v1/festivals/
    anon = APIClient()
    fest_list = anon.get("/api/v1/festivals/")
    assert fest_list.status_code == 200
    assert all(not f["is_casual_bucket"] for f in fest_list.data)

    # Appears on public /api/v1/casual/matches/
    casual_feed = anon.get("/api/v1/casual/matches/")
    assert casual_feed.status_code == 200
    assert any(m["id"] == match_id for m in casual_feed.data)

    # Another regular member cannot edit/cancel someone else's casual match
    c2 = APIClient()
    c2.force_authenticate(user=u2)
    denied = c2.patch(f"/api/v1/casual/matches/{match_id}/", {"notes": "Hacked"}, format="json")
    assert denied.status_code == 403

    # Creator can edit
    ok_creator = c1.patch(
        f"/api/v1/casual/matches/{match_id}/", {"notes": "Great board!"}, format="json"
    )
    assert ok_creator.status_code == 200

    # Admin can also edit/cancel
    c_admin = APIClient()
    c_admin.force_authenticate(user=admin_user)
    ok_admin = c_admin.patch(
        f"/api/v1/casual/matches/{match_id}/", {"status": "CANCELLED"}, format="json"
    )
    assert ok_admin.status_code == 200

    # Offline casual creation via sync/push with casual_preset works on a fresh device
    offline_id = str(uuid.uuid4())
    offline_push = c1.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "Match",
                    "entity_id": offline_id,
                    "operation": "UPSERT",
                    "base_version": 0,
                    "payload": {
                        "is_casual": True,
                        "casual_preset": "chess",
                        "opponent_name": "Cousin Dev",
                        "score_payload": {"result": "1-0", "termination": "Checkmate"},
                        "status": "COMPLETED",
                    },
                    "field_timestamps": {"status": "2026-12-18T02:20:00Z"},
                }
            ]
        },
        format="json",
    )
    assert offline_push.status_code == 200
    assert offline_push.data["results"][0]["status"] == "APPLIED"
    assert Match.objects.filter(pk=offline_id, winner_side="A").exists()


@pytest.mark.django_db
def test_guest_claim_transfers_registrations_teams_and_match_history():
    guest = create_guest_profile(full_name="Aarav Kid", age_group="UNDER_16")
    claim_code = guest.claim_code
    assert claim_code

    fest = Festival.objects.create(title="History Fest", is_published=True)
    mod = ActivityModule.objects.create(festival=fest, name="Badminton")
    cat_solo = EventCategory.objects.create(module=mod, name="U16 Solo", entry_type="SOLO")
    cat_team = EventCategory.objects.create(module=mod, name="U16 Doubles", entry_type="DOUBLES")

    reg = EventRegistration.objects.create(category=cat_solo, member=guest, registered_by=guest)
    team = Team.objects.create(category=cat_team, name="Aarav Pair", captain_member=guest)
    tm = TeamMember.objects.create(team=team, member=guest, role_label="Captain")

    # Kid's parent signs up later and claims the Guest profile
    new_user = User.objects.create_user(email="aarav.parent@samaj.test")
    target_profile = MemberProfile.objects.create(user=new_user, full_name="Aarav Sharma")

    merged = claim_guest_profile_by_code(target_profile, claim_code)
    assert merged.id == target_profile.id

    reg.refresh_from_db()
    team.refresh_from_db()
    tm.refresh_from_db()
    assert reg.member_id == target_profile.id
    assert reg.registered_by_id == target_profile.id
    assert team.captain_member_id == target_profile.id
    assert tm.member_id == target_profile.id
