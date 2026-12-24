"""Comprehensive Slice 04 tests: Cultural modules, Judge isolation, privacy, sync & Guest merge."""

from __future__ import annotations

import uuid
from decimal import Decimal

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
    JudgeScore,
    PerformanceEntry,
)
from events.services.cultural import WINNERS_PUBLISHED_LOCK_MESSAGE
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

    # Populate lineup carries over performance_title (mark module LIVE for Q3: A edit guard)
    ActivityModule.objects.filter(pk=mod_data["id"]).update(
        live_status=ActivityModule.LiveStatus.LIVE
    )
    pop_res = admin_client.post(f"/api/v1/categories/{cat_id}/populate-lineup/")
    assert pop_res.status_code == 200
    assert pop_res.json()["created_count"] == 2
    perfs = pop_res.json()["performances"]
    assert [p["title_or_topic"] for p in perfs] == ["Vande Mataram", "Bhajan"]
    assert [p["order_number"] for p in perfs] == [1, 2]


@pytest.mark.django_db
def test_strict_judge_isolation_aggregation_ties_publish_lock_and_privacy():
    admin_user, admin_profile = _make_member("admin-j@example.com", "Admin")
    RoleAssignment.objects.create(member=admin_profile, role=RoleAssignment.Role.ADMIN)

    j1_user, j1_profile = _make_member("judge1@example.com", "Judge One")
    j2_user, j2_profile = _make_member("judge2@example.com", "Judge Two")
    scorer_user, scorer_profile = _make_member("scorer@example.com", "Sports Scorer")
    _, p1 = _make_member("perf1@example.com", "Rohan", phone="+919999000001")
    _, p2 = _make_member("perf2@example.com", "Kavya", phone="+919999000002")
    _, p3 = _make_member("perf3@example.com", "Dev", phone="+919999000003")

    fest = Festival.objects.create(
        title="Samaj Utsav 2026", is_published=True, status="LIVE", start_date=today()
    )
    mod = ActivityModule.objects.create(
        festival=fest,
        name="Singing",
        kind=ActivityModule.Kind.CULTURAL,
        template_type=ActivityModule.TemplateType.JUDGE_RUBRIC,
        template_config={
            "criteria": [
                {"key": "sur", "label": "Sur", "max_score": 10, "weight": 1.0},
                {"key": "taal", "label": "Taal", "max_score": 10, "weight": 1.0},
            ],
            "show_individual_judge_scores_publicly": False,
        },
        live_status=ActivityModule.LiveStatus.LIVE,
    )
    cat = EventCategory.objects.create(module=mod, name="Solo", entry_type="SOLO", format="MANUAL")

    RoleAssignment.objects.create(
        member=j1_profile, role=RoleAssignment.Role.EVENT_ADMIN, scope_festival_id=fest.id
    )
    RoleAssignment.objects.create(
        member=j2_profile, role=RoleAssignment.Role.EVENT_ADMIN, scope_festival_id=fest.id
    )
    RoleAssignment.objects.create(
        member=scorer_profile, role=RoleAssignment.Role.STAGE, scope_festival_id=fest.id
    )

    r1 = EventRegistration.objects.create(category=cat, member=p1)
    r2 = EventRegistration.objects.create(category=cat, member=p2)
    r3 = EventRegistration.objects.create(category=cat, member=p3)
    e1 = PerformanceEntry.objects.create(category=cat, registration=r1, order_number=1)
    e2 = PerformanceEntry.objects.create(category=cat, registration=r2, order_number=2)
    e3 = PerformanceEntry.objects.create(
        category=cat, registration=r3, order_number=3, status=PerformanceEntry.Status.ABSENT
    )

    # Whoever keeps the stage list cannot access judge sheet or submit judge scores
    scorer_client = _client_for(scorer_user)
    assert scorer_client.get(f"/api/v1/categories/{cat.id}/judge-sheet/").status_code == 403
    assert (
        scorer_client.put(
            f"/api/v1/performances/{e1.id}/judge-score/",
            {"criterion_scores": {"sur": 8, "taal": 8}, "is_submitted": True},
            format="json",
        ).status_code
        == 403
    )

    # Judge 1 submits scores (half-point precision) + private comment
    j1_client = _client_for(j1_user)
    bad_step = j1_client.put(
        f"/api/v1/performances/{e1.id}/judge-score/",
        {"criterion_scores": {"sur": 8.333, "taal": 9}, "is_submitted": True},
        format="json",
    )
    assert bad_step.status_code == 400

    s1 = j1_client.put(
        f"/api/v1/performances/{e1.id}/judge-score/",
        {
            "criterion_scores": {"sur": 8.5, "taal": 9.0},
            "comment": "Secret J1 note",
            "is_submitted": True,
        },
        format="json",
    )
    assert s1.status_code == 200
    assert s1.json()["total_score"] == 17.5

    # Judge 1 saves draft for e2 (should NOT affect computed_total_score)
    s2_draft = j1_client.put(
        f"/api/v1/performances/{e2.id}/judge-score/",
        {"criterion_scores": {"sur": 5.0}, "is_submitted": False},
        format="json",
    )
    assert s2_draft.status_code == 200
    e2.refresh_from_db()
    assert e2.computed_total_score is None

    # Judge 2 opens judge-sheet, offline-bundle, and sync/pull -> ZERO Judge 1 data leaked!
    j2_client = _client_for(j2_user)
    sheet2 = j2_client.get(f"/api/v1/categories/{cat.id}/judge-sheet/")
    assert sheet2.status_code == 200
    assert sheet2.json()["my_scores"] == []
    assert "Secret J1 note" not in str(sheet2.json())

    bundle2 = j2_client.get(f"/api/v1/festivals/{fest.slug}/offline-bundle/")
    assert bundle2.status_code == 200
    assert bundle2.json()["judge_scores"] == []

    pull2 = j2_client.get("/api/v1/sync/pull/")
    assert pull2.status_code == 200
    assert pull2.json()["judge_scores"] == []

    # Judge 2 cannot forge Judge 1's ID in sync/push
    forged_push = j2_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "JudgeScore",
                    "entity_id": s1.json()["id"],
                    "operation": "UPSERT",
                    "base_version": 1,
                    "payload": {
                        "entry_id": str(e1.id),
                        "judge_member_id": str(j1_profile.id),
                        "criterion_scores": {"sur": 1, "taal": 1},
                        "is_submitted": True,
                    },
                    "field_timestamps": {"criterion_scores": "2026-12-18T05:00:00Z"},
                }
            ]
        },
        format="json",
    )
    assert forged_push.status_code == 200
    assert forged_push.json()["results"][0]["status"] == "REJECTED_FORBIDDEN"

    # Judge 2 submits scores creating a tie between e1 (avg 18.0) and e2 (avg 18.0)
    j2_client.put(
        f"/api/v1/performances/{e1.id}/judge-score/",
        {"criterion_scores": {"sur": 9.5, "taal": 9.0}, "is_submitted": True},
        format="json",
    )
    j1_client.put(
        f"/api/v1/performances/{e2.id}/judge-score/",
        {"criterion_scores": {"sur": 9.0, "taal": 9.0}, "is_submitted": True},
        format="json",
    )
    j2_client.put(
        f"/api/v1/performances/{e2.id}/judge-score/",
        {"criterion_scores": {"sur": 9.0, "taal": 9.0}, "is_submitted": True},
        format="json",
    )

    e1.refresh_from_db()
    e2.refresh_from_db()
    assert e1.computed_total_score == Decimal("18.00")
    assert e2.computed_total_score == Decimal("18.00")

    # Judge cannot access Organizer cultural-results
    assert j1_client.get(f"/api/v1/categories/{cat.id}/cultural-results/").status_code == 403

    # Admin views cultural-results: tie, real judge names, ABSENT excluded from suggested rank
    admin_client = _client_for(admin_user)
    res_tally = admin_client.get(f"/api/v1/categories/{cat.id}/cultural-results/")
    assert res_tally.status_code == 200
    entries_by_id = {row["performance"]["id"]: row for row in res_tally.json()["entries"]}
    assert entries_by_id[str(e1.id)]["is_tied"] is True
    assert entries_by_id[str(e2.id)]["is_tied"] is True
    assert entries_by_id[str(e3.id)]["suggested_rank"] is None
    assert any(js["judge_name"] == "Judge One" for js in entries_by_id[str(e1.id)]["judge_scores"])

    # Admin publishes winners
    pub_res = admin_client.post(
        f"/api/v1/categories/{cat.id}/publish-winners/",
        {
            "rankings": [
                {"entry_id": str(e1.id), "final_rank": 1, "award_label": "1st Prize"},
                {"entry_id": str(e2.id), "final_rank": 1, "award_label": "Joint 1st Prize"},
            ]
        },
        format="json",
    )
    assert pub_res.status_code == 200
    assert pub_res.json()["winners_published"] is True

    # Late REST & offline sync edits by Judge are rejected with exact lock message
    late_rest = j1_client.put(
        f"/api/v1/performances/{e1.id}/judge-score/",
        {"criterion_scores": {"sur": 10, "taal": 10}, "is_submitted": True},
        format="json",
    )
    assert late_rest.status_code == 409
    assert late_rest.json()["detail"] == WINNERS_PUBLISHED_LOCK_MESSAGE

    late_sync = j1_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "JudgeScore",
                    "entity_id": s1.json()["id"],
                    "operation": "UPSERT",
                    "base_version": 1,
                    "payload": {
                        "entry_id": str(e1.id),
                        "criterion_scores": {"sur": 10, "taal": 10},
                        "is_submitted": True,
                    },
                    "field_timestamps": {"criterion_scores": "2026-12-18T06:00:00Z"},
                }
            ]
        },
        format="json",
    )
    assert late_sync.status_code == 200
    assert late_sync.json()["results"][0]["status"] == "REJECTED_INVALID"
    assert late_sync.json()["results"][0]["detail"] == WINNERS_PUBLISHED_LOCK_MESSAGE

    # Public showcase: zero PII, zero judge remarks, hidden breakdown by default
    anon = APIClient()
    pub_perfs = anon.get(f"/api/v1/categories/{cat.id}/performances/")
    assert pub_perfs.status_code == 200
    raw_text = str(pub_perfs.json())
    assert "+919999000001" not in raw_text
    assert "123 Private Lane" not in raw_text
    assert "Secret J1 note" not in raw_text
    assert "Judge One" not in raw_text
    assert pub_perfs.json()[0]["public_judge_breakdown"] == []

    # Enable show_individual_judge_scores_publicly -> anonymous "Judge 1"/"Judge 2" only!
    mod.template_config["show_individual_judge_scores_publicly"] = True
    mod.save()
    pub_perfs_shown = anon.get(f"/api/v1/categories/{cat.id}/performances/")
    assert pub_perfs_shown.status_code == 200
    shown_text = str(pub_perfs_shown.json())
    assert "Judge One" not in shown_text
    assert "Judge Two" not in shown_text
    assert "Secret J1 note" not in shown_text
    breakdown = pub_perfs_shown.json()[0]["public_judge_breakdown"]
    assert len(breakdown) == 2
    assert [b["judge_label"] for b in breakdown] == ["Judge 1", "Judge 2"]

    # Unpublish/re-open judging allows Judge 1 to edit again
    reopen = admin_client.post(f"/api/v1/categories/{cat.id}/unpublish-winners/")
    assert reopen.status_code == 200
    assert reopen.json()["winners_published"] is False
    retry_rest = j1_client.put(
        f"/api/v1/performances/{e1.id}/judge-score/",
        {"criterion_scores": {"sur": 10, "taal": 9.5}, "is_submitted": True},
        format="json",
    )
    assert retry_rest.status_code == 200


@pytest.mark.django_db
def test_cultural_sync_conflicts_and_guest_profile_merge_continuity():
    admin_user, admin_profile = _make_member("admin-sync@example.com", "Admin Sync")
    RoleAssignment.objects.create(member=admin_profile, role=RoleAssignment.Role.ADMIN)

    j_user, j_profile = _make_member("judge-sync@example.com", "Judge Sync")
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
    RoleAssignment.objects.create(
        member=j_profile, role=RoleAssignment.Role.EVENT_ADMIN, scope_festival_id=fest.id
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

    # Multi-device offline JudgeScore creation with different UUIDs resolves by (entry, judge)
    j_client = _client_for(j_user)
    first_id = uuid.uuid4()
    second_id = uuid.uuid4()

    j_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "JudgeScore",
                    "entity_id": str(first_id),
                    "operation": "UPSERT",
                    "base_version": 0,
                    "payload": {
                        "entry_id": str(entry.id),
                        "criterion_scores": {"content": 8.0},
                        "is_submitted": True,
                    },
                    "field_timestamps": {"criterion_scores": "2026-12-18T03:00:00Z"},
                }
            ]
        },
        format="json",
    )
    # Bump version via second edit so third stale-version edit from another device triggers conflict
    j_client.put(
        f"/api/v1/performances/{entry.id}/judge-score/",
        {"criterion_scores": {"content": 8.5}, "is_submitted": True},
        format="json",
    )
    stale_device_push = j_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "JudgeScore",
                    "entity_id": str(second_id),
                    "operation": "UPSERT",
                    "base_version": 1,
                    "payload": {
                        "entry_id": str(entry.id),
                        "criterion_scores": {"content": 9.5},
                        "is_submitted": True,
                    },
                    "field_timestamps": {"criterion_scores": "2026-12-18T05:00:00Z"},
                }
            ]
        },
        format="json",
    )
    assert stale_device_push.status_code == 200
    assert stale_device_push.json()["results"][0]["status"] == "MERGED_WITH_CONFLICT"
    assert JudgeScore.objects.filter(entry=entry, judge_member=j_profile).count() == 1
    conflict = SyncConflict.objects.get(entity_type="JudgeScore", entity_id=first_id)

    # Admin reverts JudgeScore conflict -> entry.computed_total_score recomputes cleanly!
    revert_res = admin_client.post(
        f"/api/v1/conflicts/{conflict.id}/resolve/",
        {"action": "REVERTED"},
        format="json",
    )
    assert revert_res.status_code == 200
    entry.refresh_from_db()
    assert entry.computed_total_score == Decimal("8.50")

    # Guest merge transfers cultural registration & published 1st Prize award seamlessly
    merge_guest_into_profile(guest, claimed_member)
    entry.refresh_from_db()
    assert entry.registration.member_id == claimed_member.id
    assert entry.final_rank == 1
    assert entry.award_label == "1st Prize"
