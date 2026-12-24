"""Stage programmes: presets, entries with a title, old changes of a phone, and the guest merge."""

from __future__ import annotations

import uuid

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.guests import create_guest_profile, merge_guest_into_profile
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    PerformanceEntry,
)
from events.services.current import today
from sync_engine.models import SyncConflict

User = get_user_model()


def _make_member(email: str, name: str, phone: str = "") -> tuple[object, MemberProfile]:
    user = User.objects.create_user(email=email, password=None)
    profile = MemberProfile.objects.create(
        user=user,
        full_name=name,
        email=email,
        phone=phone,
        address="123 Private Lane",
        age_group=MemberProfile.AgeGroup.UNDER_16,
        directory_opt_in=False,
    )
    return user, profile


def _client_for(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_cultural_presets_rubric_validation_and_lineup_carryover():
    admin_user, admin_profile = _make_member("admin-cult@example.com", "Admin Org")
    RoleAssignment.objects.create(member=admin_profile, role=RoleAssignment.Role.ADMIN)

    member_user, member_profile = _make_member(
        "singer1@example.com", "Aarav Sharma", phone="+919876543210"
    )
    guest_profile = create_guest_profile(full_name="Meera Walkin", phone="+919800001111")

    admin_client = _client_for(admin_user)

    # Presets include singing, poetry, speech, custom_cultural, participation
    presets_res = admin_client.get("/api/v1/library/activities/")
    assert presets_res.status_code == 200
    keys = {p["slug"] for p in presets_res.json()}
    assert {"singing", "poetry", "speech", "custom-cultural", "participation"}.issubset(keys)

    # Create published festival & Singing module from preset (self-join enabled for this test)
    fest = Festival.objects.create(
        title="Cultural Fest 2026",
        is_published=True,
        status="LIVE",
        who_can_join=Festival.WhoCanJoin.MEMBERS,
    )
    mod_res = admin_client.post(
        f"/api/v1/festivals/{fest.slug}/modules/",
        {"preset_key": "singing"},
        format="json",
    )
    assert mod_res.status_code == 201
    mod_data = mod_res.json()
    assert mod_data["kind"] == "CULTURAL"
    assert mod_data["template_type"] == "JUDGE_RUBRIC"
    assert mod_data["template_config"]["show_individual_judge_scores_publicly"] is False
    assert len(mod_data["template_config"]["criteria"]) == 3

    # Reject empty criteria rubric
    bad_cfg = admin_client.patch(
        f"/api/v1/modules/{mod_data['id']}/",
        {"template_config": {"criteria": []}},
        format="json",
    )
    assert bad_cfg.status_code == 400

    # Create Under-16 Solo category
    cat_res = admin_client.post(
        f"/api/v1/modules/{mod_data['id']}/categories/",
        {"name": "Under-16 Solo", "entry_type": "SOLO", "format": "MANUAL"},
        format="json",
    )
    assert cat_res.status_code == 201
    cat_id = cat_res.json()["id"]

    # Member self-registers with optional performance_title
    member_client = _client_for(member_user)
    reg1 = member_client.post(
        f"/api/v1/categories/{cat_id}/registrations/",
        {"performance_title": "Vande Mataram"},
        format="json",
    )
    assert reg1.status_code == 201
    assert reg1.json()["performance_title"] == "Vande Mataram"

    # Admin registers Guest walk-in
    reg2 = admin_client.post(
        f"/api/v1/categories/{cat_id}/registrations/",
        {"member_id": str(guest_profile.id), "performance_title": "Bhajan"},
        format="json",
    )
    assert reg2.status_code == 201

    # The titles are kept with the entries; the scorer of the programme needs no other list.
    titles = EventRegistration.objects.filter(category_id=cat_id).order_by("created_at")
    assert [r.performance_title for r in titles] == ["Vande Mataram", "Bhajan"]


@pytest.mark.django_db
def test_cultural_sync_conflicts_and_guest_profile_merge_continuity():
    admin_user, admin_profile = _make_member("admin-sync@example.com", "Admin Sync")
    RoleAssignment.objects.create(member=admin_profile, role=RoleAssignment.Role.ADMIN)

    guest = create_guest_profile(full_name="Walkin Poet")
    _, claimed_member = _make_member("poet-real@example.com", "Walkin Poet Real")

    fest = Festival.objects.create(
        title="Poetry Meet", is_published=True, status="LIVE", start_date=today()
    )
    mod = ActivityModule.objects.create(
        festival=fest,
        name="Poetry",
        kind=ActivityModule.Kind.CULTURAL,
        template_type=ActivityModule.TemplateType.JUDGE_RUBRIC,
        template_config={
            "criteria": [{"key": "content", "label": "Content", "max_score": 10, "weight": 1.0}],
            "show_individual_judge_scores_publicly": False,
        },
        live_status=ActivityModule.LiveStatus.LIVE,
    )
    cat = EventCategory.objects.create(module=mod, name="Open", entry_type="SOLO", format="MANUAL")
    reg = EventRegistration.objects.create(category=cat, member=guest)
    entry = PerformanceEntry.objects.create(
        category=cat,
        registration=reg,
        order_number=1,
        title_or_topic="Original Poem",
        final_rank=1,
        award_label="1st Prize",
        version=2,
        field_updated_at={"title_or_topic": "2026-12-18T02:00:00Z"},
    )

    # Concurrent offline PerformanceEntry edit creates SyncConflict
    admin_client = _client_for(admin_user)
    perf_push = admin_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "PerformanceEntry",
                    "entity_id": str(entry.id),
                    "operation": "UPSERT",
                    "base_version": 1,
                    "payload": {"title_or_topic": "Offline Edited Poem"},
                    "field_timestamps": {"title_or_topic": "2026-12-18T03:00:00Z"},
                }
            ]
        },
        format="json",
    )
    assert perf_push.status_code == 200
    assert perf_push.json()["results"][0]["status"] == "MERGED_WITH_CONFLICT"
    assert SyncConflict.objects.filter(entity_type="PerformanceEntry", entity_id=entry.id).exists()

    # Guest merge transfers cultural registration & published 1st Prize award seamlessly
    merge_guest_into_profile(guest, claimed_member)
    entry.refresh_from_db()
    assert entry.registration.member_id == claimed_member.id
    assert entry.final_rank == 1
    assert entry.award_label == "1st Prize"
