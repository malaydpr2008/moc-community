"""Spec 024 (Wave 2): parallel dynamic schedule, Lunch Break, Mark Live & Q3: A edit guard tests."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    PerformanceEntry,
    ScheduleBlock,
    ScheduleBreak,
    ScheduleTrack,
)

pytestmark = pytest.mark.django_db
User = get_user_model()

PRIVATE_KEYS = {
    "phone",
    "phone_raw",
    "email",
    "address",
    "date_of_birth",
    "approx_age",
    "father_or_spouse_name",
    "district",
}


def _user_client(
    email: str,
    name: str,
    role: str | None = None,
    scope_festival_id=None,
) -> tuple[APIClient, MemberProfile]:
    user = User.objects.create_user(email=email, password="pw")
    profile, _ = MemberProfile.objects.get_or_create(user=user, defaults={"full_name": name})
    if role:
        RoleAssignment.objects.create(
            member=profile,
            role=role,
            scope_festival_id=scope_festival_id,
        )
    client = APIClient()
    client.force_authenticate(user=user)
    return client, profile


def _setup_live_event(
    *, is_published: bool = True, status: str = Festival.Status.REGISTRATION_CLOSED
):
    fest = Festival.objects.create(
        title="Live Day Fest",
        slug="live-day-fest",
        start_date=date(2027, 3, 15),
        is_published=is_published,
        status=status,
    )
    sport_a = ActivityModule.objects.create(
        festival=fest,
        name="Activity Alpha",
        kind=ActivityModule.Kind.GAME,
        template_type=ActivityModule.TemplateType.SETS_POINTS,
        live_status=ActivityModule.LiveStatus.UPCOMING,
        display_order=1,
    )
    cat_a = EventCategory.objects.create(
        module=sport_a, name="Open Solo", entry_type=EventCategory.EntryType.SOLO
    )
    sport_b = ActivityModule.objects.create(
        festival=fest,
        name="Activity Beta",
        kind=ActivityModule.Kind.GAME,
        template_type=ActivityModule.TemplateType.SETS_POINTS,
        live_status=ActivityModule.LiveStatus.UPCOMING,
        display_order=2,
    )
    cat_b = EventCategory.objects.create(
        module=sport_b, name="Open Solo", entry_type=EventCategory.EntryType.SOLO
    )
    cult = ActivityModule.objects.create(
        festival=fest,
        name="Stage One",
        kind=ActivityModule.Kind.CULTURAL,
        template_type=ActivityModule.TemplateType.JUDGE_RUBRIC,
        template_config={
            "criteria": [
                {"key": "delivery", "label": "Delivery", "max_score": 10, "weight": 1.0},
            ],
            "show_individual_judge_scores_publicly": False,
        },
        live_status=ActivityModule.LiveStatus.UPCOMING,
        display_order=3,
    )
    cat_cult = EventCategory.objects.create(
        module=cult,
        name="Solo Stage",
        entry_type=EventCategory.EntryType.SOLO,
    )

    p1 = MemberProfile.objects.create(
        full_name="Secret Player One",
        father_or_spouse_name="Hidden Father 1",
        village_unit="Village One",
        district="Hidden District 1",
        phone="+919876511111",
        email="p1@hidden.test",
        address="1 Secret St",
        date_of_birth=date(1994, 5, 10),
        approx_age=32,
    )
    p2 = MemberProfile.objects.create(
        full_name="Secret Player Two",
        phone="+919876522222",
        email="p2@hidden.test",
    )
    r1a = EventRegistration.objects.create(category=cat_a, member=p1)
    r2a = EventRegistration.objects.create(category=cat_a, member=p2)
    match_a1 = Match.objects.create(
        category=cat_a,
        round_label="Round 1",
        round_number=1,
        bracket_position=1,
        side_a_registration=r1a,
        side_b_registration=r2a,
        status=Match.Status.SCHEDULED,
    )
    match_a2 = Match.objects.create(
        category=cat_a,
        round_label="Round 2",
        round_number=2,
        bracket_position=1,
        side_a_registration=r1a,
        side_b_registration=r2a,
        status=Match.Status.SCHEDULED,
    )

    r1b = EventRegistration.objects.create(category=cat_b, member=p1)
    r2b = EventRegistration.objects.create(category=cat_b, member=p2)
    match_b1 = Match.objects.create(
        category=cat_b,
        round_label="Final",
        round_number=1,
        bracket_position=1,
        side_a_registration=r1b,
        side_b_registration=r2b,
        status=Match.Status.SCHEDULED,
    )

    r_cult = EventRegistration.objects.create(category=cat_cult, member=p1)
    perf_1 = PerformanceEntry.objects.create(
        category=cat_cult,
        registration=r_cult,
        order_number=1,
        title_or_topic="Stage Piece",
        status=PerformanceEntry.Status.SCHEDULED,
    )

    return {
        "festival": fest,
        "sport_a": sport_a,
        "cat_a": cat_a,
        "match_a1": match_a1,
        "match_a2": match_a2,
        "sport_b": sport_b,
        "cat_b": cat_b,
        "match_b1": match_b1,
        "cult": cult,
        "cat_cult": cat_cult,
        "perf_1": perf_1,
        "p1": p1,
    }


def test_schedule_bootstrap_parallel_actions_lunch_shift_multiday_and_privacy():
    env = _setup_live_event()
    fest = env["festival"]
    org_client, _ = _user_client(
        "sch-org@samaj.test",
        "Schedule Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    scorer_client, _ = _user_client(
        "sch-sc@samaj.test",
        "Scorer",
        RoleAssignment.Role.SCORER,
        scope_festival_id=fest.id,
    )

    # RBAC: non-organizer cannot bootstrap or trigger actions
    assert (
        scorer_client.post(
            f"/api/v1/festivals/{fest.slug}/schedule/bootstrap/", {}, format="json"
        ).status_code
        == 403
    )

    # Bootstrap idempotently creates 1 track per module + 60-min Lunch Break
    boot1 = org_client.post(
        f"/api/v1/festivals/{fest.slug}/schedule/bootstrap/",
        {"day_number": 1, "default_minutes": 15, "include_lunch": True},
        format="json",
    )
    assert boot1.status_code == 200, boot1.content
    b1 = boot1.json()
    assert len(b1["tracks"]) == 3
    assert len(b1["breaks"]) == 1
    assert b1["breaks"][0]["title"] == "Lunch Break"

    # Second call is idempotent
    boot2 = org_client.post(
        f"/api/v1/festivals/{fest.slug}/schedule/bootstrap/",
        {"day_number": 1, "default_minutes": 15, "include_lunch": True},
        format="json",
    )
    assert boot2.status_code == 200
    assert len(boot2.json()["tracks"]) == 3
    assert len(boot2.json()["breaks"]) == 1

    # Q2: A — add extra named court under Activity Alpha + Day 2 track for multi-day isolation
    court2 = org_client.post(
        f"/api/v1/festivals/{fest.slug}/schedule/tracks/",
        {
            "activity_module_id": str(env["sport_a"].id),
            "title": "Court 2",
            "day_number": 1,
            "default_item_minutes": 20,
        },
        format="json",
    )
    assert court2.status_code == 201
    day2 = org_client.post(
        f"/api/v1/festivals/{fest.slug}/schedule/tracks/",
        {
            "activity_module_id": str(env["sport_b"].id),
            "title": "Day 2 Main",
            "day_number": 2,
            "default_item_minutes": 30,
        },
        format="json",
    )
    assert day2.status_code == 201
    day2_id = day2.json()["id"]

    # FestivalSectionsView reports schedule=True
    sec = APIClient().get(f"/api/v1/festivals/{fest.slug}/sections/")
    assert sec.status_code == 200
    assert sec.json()["schedule"] is True

    # Start Event on Day 1 at T0 = 09:40 UTC -> Day 1 tracks RUNNING; Day 2 untouched
    t0 = datetime(2027, 3, 15, 9, 40, tzinfo=UTC)
    start_res = org_client.post(
        f"/api/v1/festivals/{fest.slug}/schedule/action/",
        {"action": "start_event", "day_number": 1, "at": t0.isoformat()},
        format="json",
    )
    assert start_res.status_code == 200
    sdata = start_res.json()
    track_a = next(t for t in sdata["tracks"] if t["activity_module_id"] == str(env["sport_a"].id))
    assert track_a["state"] == ScheduleTrack.State.RUNNING
    # First block starts at 09:40, second at 09:55
    assert datetime.fromisoformat(track_a["blocks"][0]["projected_start_at"]) == t0
    assert datetime.fromisoformat(track_a["blocks"][1]["projected_start_at"]) == t0 + timedelta(
        minutes=15
    )

    day2_track = ScheduleTrack.objects.get(pk=day2_id)
    assert day2_track.state == ScheduleTrack.State.NOT_STARTED

    # Shift Track A by +10 min; Track B stays anchored at 09:40
    track_b = next(t for t in sdata["tracks"] if t["activity_module_id"] == str(env["sport_b"].id))
    shift_res = org_client.post(
        f"/api/v1/festivals/{fest.slug}/schedule/action/",
        {"action": "shift_track", "track_id": track_a["id"], "delta_minutes": 10},
        format="json",
    )
    assert shift_res.status_code == 200
    sh_a = next(t for t in shift_res.json()["tracks"] if t["id"] == track_a["id"])
    sh_b = next(t for t in shift_res.json()["tracks"] if t["id"] == track_b["id"])
    assert datetime.fromisoformat(sh_a["blocks"][0]["projected_start_at"]) == t0 + timedelta(
        minutes=10
    )
    assert datetime.fromisoformat(sh_b["blocks"][0]["projected_start_at"]) == t0

    # Start Lunch Break -> Day 1 running tracks pause (PAUSED_BREAK); active_break returned
    lunch_id = sdata["breaks"][0]["id"]
    lunch_start = t0 + timedelta(minutes=30)
    brk_on = org_client.post(
        f"/api/v1/festivals/{fest.slug}/schedule/action/",
        {"action": "start_break", "break_id": lunch_id, "at": lunch_start.isoformat()},
        format="json",
    )
    assert brk_on.status_code == 200
    assert brk_on.json()["active_break"]["id"] == lunch_id
    assert brk_on.json()["active_break"]["state"] == ScheduleBreak.State.ACTIVE
    assert all(
        t["state"] == ScheduleTrack.State.PAUSED_BREAK
        for t in brk_on.json()["tracks"]
        if t["id"] in (track_a["id"], track_b["id"])
    )

    # Resume Lunch at 11:00 UTC -> queued blocks recalculate from 11:00 onward
    resume_at = datetime(2027, 3, 15, 11, 0, tzinfo=UTC)
    brk_off = org_client.post(
        f"/api/v1/festivals/{fest.slug}/schedule/action/",
        {"action": "resume_break", "break_id": lunch_id, "at": resume_at.isoformat()},
        format="json",
    )
    assert brk_off.status_code == 200
    assert brk_off.json()["active_break"] is None
    resumed_b = next(t for t in brk_off.json()["tracks"] if t["id"] == track_b["id"])
    assert resumed_b["state"] == ScheduleTrack.State.RUNNING
    assert datetime.fromisoformat(resumed_b["blocks"][0]["projected_start_at"]) == resume_at

    # Start Track for Day 2 independently
    t_day2 = datetime(2027, 3, 16, 10, 0, tzinfo=UTC)
    st_d2 = org_client.post(
        f"/api/v1/festivals/{fest.slug}/schedule/action/",
        {"action": "start_track", "track_id": day2_id, "at": t_day2.isoformat()},
        format="json",
    )
    assert st_d2.status_code == 200
    assert next(t for t in st_d2.json()["tracks"] if t["id"] == day2_id)["state"] == "RUNNING"

    # Match completion hook marks linked ScheduleBlock COMPLETED & resets track offset
    env["sport_a"].live_status = ActivityModule.LiveStatus.LIVE
    env["sport_a"].save(update_fields=["live_status"])
    done_res = org_client.patch(
        f"/api/v1/matches/{env['match_a1'].id}/",
        {
            "status": Match.Status.COMPLETED,
            "score_payload": {"sets": [{"a": 11, "b": 4}, {"a": 11, "b": 6}]},
        },
        format="json",
    )
    assert done_res.status_code == 200, done_res.content
    linked_block = ScheduleBlock.objects.get(match=env["match_a1"])
    assert linked_block.state == ScheduleBlock.State.COMPLETED
    assert linked_block.actual_ended_at is not None
    assert ScheduleTrack.objects.get(pk=track_a["id"]).active_offset_minutes == 0

    # Public /schedule returns zero PII
    pub = APIClient().get(f"/api/v1/festivals/{fest.slug}/schedule/")
    assert pub.status_code == 200
    pub_raw = str(pub.json())
    assert "Secret Player One" in pub_raw
    for secret in (
        "9876511111",
        "9876522222",
        "p1@hidden.test",
        "p2@hidden.test",
        "Hidden Father 1",
        "Hidden District 1",
        "1 Secret St",
        "1994-05-10",
    ):
        assert secret not in pub_raw
    assert not (set(pub.json().keys()) & PRIVATE_KEYS)


def test_draft_schedule_hidden_from_public_and_sync_pull_c4():
    env = _setup_live_event(is_published=False, status=Festival.Status.DRAFT)
    fest = env["festival"]
    ScheduleTrack.objects.create(festival=fest, activity_module=env["sport_a"], title="Secret Lane")
    ScheduleBreak.objects.create(festival=fest, title="Secret Break")

    org_client, _ = _user_client(
        "c4-org@samaj.test",
        "Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    member_client, _ = _user_client("c4-mem@samaj.test", "Member", RoleAssignment.Role.MEMBER)

    assert APIClient().get(f"/api/v1/festivals/{fest.slug}/schedule/").status_code == 404
    assert member_client.get(f"/api/v1/festivals/{fest.slug}/schedule/").status_code == 404
    assert org_client.get(f"/api/v1/festivals/{fest.slug}/schedule/").status_code == 200

    # C4: build_pull_delta excludes unpublished festival schedule for unauthorized members
    mem_pull = member_client.get("/api/v1/sync/pull/")
    assert mem_pull.status_code == 200
    assert not any(t["title"] == "Secret Lane" for t in mem_pull.data["schedule_tracks"])
    assert not any(b["title"] == "Secret Break" for b in mem_pull.data["schedule_breaks"])

    org_pull = org_client.get("/api/v1/sync/pull/")
    assert org_pull.status_code == 200
    assert any(t["title"] == "Secret Lane" for t in org_pull.data["schedule_tracks"])
    assert any(b["title"] == "Secret Break" for b in org_pull.data["schedule_breaks"])


def test_mark_live_parallel_promotion_live_feed_and_q3a_edit_guards():
    env = _setup_live_event()
    fest = env["festival"]
    org_client, org_profile = _user_client(
        "ml-org@samaj.test",
        "Live Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    scorer_client, scorer_profile = _user_client(
        "ml-sc@samaj.test",
        "Scorer",
        RoleAssignment.Role.SCORER,
        scope_festival_id=fest.id,
    )
    judge_client, _ = _user_client(
        "ml-jg@samaj.test",
        "Judge",
        RoleAssignment.Role.JUDGE,
        scope_festival_id=fest.id,
    )

    # RBAC: Scorer cannot toggle Mark Live
    assert (
        scorer_client.post(
            f"/api/v1/modules/{env['sport_b'].id}/live-status/",
            {"live_status": "LIVE"},
            format="json",
        ).status_code
        == 403
    )

    # Mark Activity Beta AND Stage One LIVE simultaneously -> festival auto-promotes to LIVE
    res_b = org_client.post(
        f"/api/v1/modules/{env['sport_b'].id}/live-status/",
        {"live_status": "LIVE"},
        format="json",
    )
    assert res_b.status_code == 200
    assert res_b.json()["live_status"] == "LIVE"
    assert res_b.json()["festival_status"] == Festival.Status.LIVE

    res_c = org_client.post(
        f"/api/v1/modules/{env['cult'].id}/live-status/",
        {"live_status": "LIVE"},
        format="json",
    )
    assert res_c.status_code == 200
    assert (
        HistoryEntry.objects.filter(actor=org_profile, action="module.live_status_changed").count()
        == 2
    )

    # FestivalLiveFeedView spotlights LIVE modules only (zero PII)
    feed = APIClient().get(f"/api/v1/festivals/{fest.slug}/live/")
    assert feed.status_code == 200
    live_names = {m["name"] for m in feed.json()["live_modules"]}
    assert live_names == {"Activity Beta", "Stage One"}
    assert "Activity Alpha" not in live_names

    # Q3: A — Scorer blocked on UPCOMING Activity Alpha (409 activity_not_live), allowed on Beta
    sc_blocked = scorer_client.post(
        f"/api/v1/matches/{env['match_a1'].id}/scoring/",
        {"status": Match.Status.IN_PROGRESS},
        format="json",
    )
    assert sc_blocked.status_code == 409
    assert sc_blocked.json()["code"] == "activity_not_live"
    assert sc_blocked.json()["live_status"] == "UPCOMING"

    sc_live = scorer_client.post(
        f"/api/v1/matches/{env['match_b1'].id}/scoring/",
        {"status": Match.Status.IN_PROGRESS},
        format="json",
    )
    assert sc_live.status_code == 200

    # Organizer on UPCOMING Alpha gets 409 activity_not_live_confirm_override without flag,
    # then succeeds with override_not_live=True and logs audit entry.
    org_confirm = org_client.post(
        f"/api/v1/matches/{env['match_a1'].id}/scoring/",
        {"status": Match.Status.IN_PROGRESS},
        format="json",
    )
    assert org_confirm.status_code == 409
    assert org_confirm.json()["code"] == "activity_not_live_confirm_override"

    org_override = org_client.post(
        f"/api/v1/matches/{env['match_a1'].id}/scoring/",
        {"status": Match.Status.IN_PROGRESS, "override_not_live": True},
        format="json",
    )
    assert org_override.status_code == 200
    assert HistoryEntry.objects.filter(
        actor=org_profile, action="module.not_live_override"
    ).exists()

    # Cultural Judge works while Stage One is LIVE, blocked after COMPLETED
    jg_ok = judge_client.put(
        f"/api/v1/performances/{env['perf_1'].id}/judge-score/",
        {"criterion_scores": {"delivery": 8}},
        format="json",
    )
    assert jg_ok.status_code == 200

    end_c = org_client.post(
        f"/api/v1/modules/{env['cult'].id}/live-status/",
        {"live_status": "COMPLETED"},
        format="json",
    )
    assert end_c.status_code == 200
    jg_blocked = judge_client.put(
        f"/api/v1/performances/{env['perf_1'].id}/judge-score/",
        {"criterion_scores": {"delivery": 9}},
        format="json",
    )
    assert jg_blocked.status_code == 409
    assert jg_blocked.json()["code"] == "activity_not_live"
    assert jg_blocked.json()["live_status"] == "COMPLETED"

    # Casual-bucket exemption (I3): casual matches stay editable regardless of live_status
    from events.services.live_guard import assert_activity_editable

    casual_fest = Festival.objects.create(
        title="Casual Bucket",
        slug="casual-bucket-test",
        is_casual_bucket=True,
        is_published=True,
    )
    casual_mod = ActivityModule.objects.create(
        festival=casual_fest,
        name="Casual Activity",
        template_type=ActivityModule.TemplateType.SETS_POINTS,
        live_status=ActivityModule.LiveStatus.UPCOMING,
    )
    assert assert_activity_editable(scorer_profile, casual_mod) is False
    casual_mod.live_status = ActivityModule.LiveStatus.COMPLETED
    casual_mod.save(update_fields=["live_status"])
    assert assert_activity_editable(scorer_profile, casual_mod) is False


def test_offline_sync_live_guard_module_and_schedule_entities():
    env = _setup_live_event()
    fest = env["festival"]
    org_client, _ = _user_client(
        "sy-org@samaj.test",
        "Sync Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    scorer_client, _ = _user_client(
        "sy-sc@samaj.test",
        "Scorer",
        RoleAssignment.Role.SCORER,
        scope_festival_id=fest.id,
    )

    # C2: Scorer offline match push while Activity Alpha is UPCOMING -> REJECTED_FORBIDDEN
    sc_push = scorer_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "Match",
                    "entity_id": str(env["match_a1"].id),
                    "operation": "UPSERT",
                    "base_version": env["match_a1"].version,
                    "payload": {"status": "IN_PROGRESS"},
                    "field_timestamps": {"status": "2027-03-15T10:00:00Z"},
                }
            ]
        },
        format="json",
    )
    assert sc_push.data["results"][0]["status"] == "REJECTED_FORBIDDEN"
    assert "activity_not_live" in str(sc_push.data["results"][0])

    # Organizer offline match push with override_not_live=True succeeds
    org_push = org_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "Match",
                    "entity_id": str(env["match_a1"].id),
                    "operation": "UPSERT",
                    "base_version": env["match_a1"].version,
                    "payload": {
                        "status": "COMPLETED",
                        "score_payload": {"sets": [{"a": 11, "b": 4}, {"a": 11, "b": 6}]},
                        "override_not_live": True,
                    },
                    "field_timestamps": {
                        "status": "2027-03-15T10:01:00Z",
                        "score_payload": "2027-03-15T10:01:00Z",
                    },
                }
            ]
        },
        format="json",
    )
    assert org_push.data["results"][0]["status"] == "APPLIED", org_push.data["results"][0]

    # ActivityModuleSyncHandler marks Activity Alpha LIVE & auto-promotes festival
    mod_push = org_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "ActivityModule",
                    "entity_id": str(env["sport_a"].id),
                    "operation": "UPSERT",
                    "base_version": env["sport_a"].version,
                    "payload": {"live_status": "LIVE"},
                    "field_timestamps": {"live_status": "2027-03-15T10:02:00Z"},
                }
            ]
        },
        format="json",
    )
    assert mod_push.data["results"][0]["status"] == "APPLIED"
    env["sport_a"].refresh_from_db()
    fest.refresh_from_db()
    assert env["sport_a"].live_status == ActivityModule.LiveStatus.LIVE
    assert fest.status == Festival.Status.LIVE

    # ScheduleTrack, ScheduleBlock, ScheduleBreak offline push & pull
    track_id = str(uuid.uuid4())
    block_id = str(uuid.uuid4())
    break_id = str(uuid.uuid4())
    sched_push = org_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "ScheduleTrack",
                    "entity_id": track_id,
                    "operation": "UPSERT",
                    "base_version": 0,
                    "payload": {
                        "festival_id": str(fest.id),
                        "activity_module_id": str(env["sport_a"].id),
                        "title": "Offline Court",
                        "day_number": 1,
                        "state": "RUNNING",
                    },
                    "field_timestamps": {"state": "2027-03-15T10:03:00Z"},
                },
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "ScheduleBlock",
                    "entity_id": block_id,
                    "operation": "UPSERT",
                    "base_version": 0,
                    "payload": {
                        "track_id": track_id,
                        "title": "Offline Match Block",
                        "duration_minutes": 20,
                        "state": "QUEUED",
                    },
                    "field_timestamps": {"state": "2027-03-15T10:03:00Z"},
                },
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "ScheduleBreak",
                    "entity_id": break_id,
                    "operation": "UPSERT",
                    "base_version": 0,
                    "payload": {
                        "festival_id": str(fest.id),
                        "title": "Tea Break",
                        "planned_duration_minutes": 20,
                        "state": "PLANNED",
                    },
                    "field_timestamps": {"state": "2027-03-15T10:03:00Z"},
                },
            ]
        },
        format="json",
    )
    assert [r["status"] for r in sched_push.data["results"]] == ["APPLIED", "APPLIED", "APPLIED"]
    assert ScheduleTrack.objects.filter(pk=track_id).exists()
    assert ScheduleBlock.objects.filter(pk=block_id).exists()
    assert ScheduleBreak.objects.filter(pk=break_id).exists()

    # Non-organizer cannot push schedule changes
    deny_sched = scorer_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "ScheduleTrack",
                    "entity_id": track_id,
                    "operation": "UPSERT",
                    "base_version": 1,
                    "payload": {"title": "Hacked"},
                    "field_timestamps": {"title": "2027-03-15T10:04:00Z"},
                }
            ]
        },
        format="json",
    )
    assert deny_sched.data["results"][0]["status"] == "REJECTED_FORBIDDEN"
