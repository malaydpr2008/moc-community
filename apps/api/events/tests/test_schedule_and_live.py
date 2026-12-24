"""Spec 024 (Wave 2): parallel dynamic schedule, Lunch Break, Mark Live & Q3: A edit guard tests."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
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
from events.services.schedule import project_festival_schedule
from events.tests.match_saving import save_match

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
        RoleAssignment.Role.JUDGE,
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
    done_res = save_match(
        org_client,
        env["match_a1"].id,
        {
            "status": Match.Status.COMPLETED,
            "score_payload": {"sets": [{"a": 21, "b": 4}, {"a": 21, "b": 6}]},
        },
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
    )
    for match in (env["match_a1"], env["match_b1"]):
        RoleAssignment.objects.create(
            member=scorer_profile,
            role=RoleAssignment.Role.MATCH_SCORER,
            scope_festival_id=fest.id,
            scope_item_id=match.pk,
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
    scorer_client, scorer_profile = _user_client(
        "sy-sc@samaj.test",
        "Scorer",
    )
    for match in (env["match_a1"],):
        RoleAssignment.objects.create(
            member=scorer_profile,
            role=RoleAssignment.Role.MATCH_SCORER,
            scope_festival_id=fest.id,
            scope_item_id=match.pk,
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
                        "score_payload": {"sets": [{"a": 21, "b": 4}, {"a": 21, "b": 6}]},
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


@pytest.mark.django_db(transaction=True)
def test_t048_mark_linked_blocks_completed_wraps_select_for_update_in_atomic(monkeypatch):
    from django.db import connection
    from django.db.models.query import QuerySet

    from events.services.schedule import mark_linked_blocks_completed

    env = _setup_live_event()
    track = ScheduleTrack.objects.create(
        festival=env["festival"],
        activity_module=env["sport_a"],
        title="Atomic Court",
        state=ScheduleTrack.State.RUNNING,
        active_offset_minutes=15,
    )
    block = ScheduleBlock.objects.create(
        track=track,
        category=env["cat_a"],
        match=env["match_a1"],
        title="Atomic Block",
        duration_minutes=20,
        state=ScheduleBlock.State.IN_PROGRESS,
    )

    assert connection.in_atomic_block is False
    observed_in_atomic: list[tuple[str, bool]] = []
    orig_sfu = QuerySet.select_for_update

    def spy_sfu(self, *args, **kwargs):
        observed_in_atomic.append((self.model.__name__, connection.in_atomic_block))
        return orig_sfu(self, *args, **kwargs)

    monkeypatch.setattr(QuerySet, "select_for_update", spy_sfu)

    updated = mark_linked_blocks_completed(
        match_id=env["match_a1"].id,
        ended_at=datetime(2027, 3, 15, 11, 0, tzinfo=UTC),
    )
    assert updated == 1
    assert len(observed_in_atomic) >= 2
    assert all(in_tx for _, in_tx in observed_in_atomic), observed_in_atomic
    block.refresh_from_db()
    track.refresh_from_db()
    assert block.state == ScheduleBlock.State.COMPLETED
    assert track.active_offset_minutes == 0


def test_t049_and_t070_scoped_org_pull_isolation_and_schedule_id_snapshots():
    env_a = _setup_live_event(is_published=False, status=Festival.Status.DRAFT)
    fest_a = env_a["festival"]
    fest_b = Festival.objects.create(
        title="Festival B Draft",
        slug="festival-b-draft",
        is_published=False,
        status=Festival.Status.DRAFT,
    )
    mod_b = ActivityModule.objects.create(
        festival=fest_b,
        name="B Secret Sport",
        template_type=ActivityModule.TemplateType.SETS_POINTS,
    )
    track_a = ScheduleTrack.objects.create(
        festival=fest_a, activity_module=env_a["sport_a"], title="A Track"
    )
    block_a = ScheduleBlock.objects.create(track=track_a, title="A Block")
    break_a = ScheduleBreak.objects.create(festival=fest_a, title="A Break")
    track_b = ScheduleTrack.objects.create(festival=fest_b, activity_module=mod_b, title="B Track")
    block_b = ScheduleBlock.objects.create(track=track_b, title="B Block")
    break_b = ScheduleBreak.objects.create(festival=fest_b, title="B Break")

    org_a_client, _ = _user_client(
        "t049-orga@samaj.test",
        "Org A",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest_a.id,
    )
    global_org_client, _ = _user_client(
        "t049-global@samaj.test",
        "Global Org",
        RoleAssignment.Role.ORGANIZER,
    )

    # T049: Scoped Festival A organizer sees ONLY Festival A draft schedule, never Festival B.
    pull_a = org_a_client.get("/api/v1/sync/pull/")
    assert pull_a.status_code == 200
    assert {t["id"] for t in pull_a.data["schedule_tracks"]} == {str(track_a.id)}
    assert {b["id"] for b in pull_a.data["schedule_blocks"]} == {str(block_a.id)}
    assert {b["id"] for b in pull_a.data["schedule_breaks"]} == {str(break_a.id)}
    assert str(track_b.id) not in pull_a.data["schedule_track_ids"]
    assert str(block_b.id) not in pull_a.data["schedule_block_ids"]
    assert str(break_b.id) not in pull_a.data["schedule_break_ids"]

    # T070: Future `since` yields empty delta rows, while schedule_*_ids keep full active snapshot.
    future_since = "2099-01-01T00:00:00Z"
    delta_a = org_a_client.get(f"/api/v1/sync/pull/?since={future_since}")
    assert delta_a.status_code == 200
    assert delta_a.data["schedule_tracks"] == []
    assert delta_a.data["schedule_blocks"] == []
    assert delta_a.data["schedule_breaks"] == []
    assert delta_a.data["schedule_track_ids"] == [str(track_a.id)]
    assert delta_a.data["schedule_block_ids"] == [str(block_a.id)]
    assert delta_a.data["schedule_break_ids"] == [str(break_a.id)]

    # Global organizer sees both Festival A and Festival B draft schedules.
    pull_g = global_org_client.get("/api/v1/sync/pull/")
    assert pull_g.status_code == 200
    assert {str(track_a.id), str(track_b.id)} <= set(pull_g.data["schedule_track_ids"])


def test_t056_schedule_break_sync_pauses_and_resumes_same_day_tracks():
    env = _setup_live_event()
    fest = env["festival"]
    org_client, _ = _user_client(
        "t056-org@samaj.test",
        "Break Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    track_d1 = ScheduleTrack.objects.create(
        festival=fest,
        activity_module=env["sport_a"],
        title="Day 1 Court",
        day_number=1,
        state=ScheduleTrack.State.RUNNING,
    )
    track_d2 = ScheduleTrack.objects.create(
        festival=fest,
        activity_module=env["sport_b"],
        title="Day 2 Court",
        day_number=2,
        state=ScheduleTrack.State.RUNNING,
    )
    brk = ScheduleBreak.objects.create(
        festival=fest,
        day_number=1,
        title="Lunch",
        planned_duration_minutes=45,
        state=ScheduleBreak.State.PLANNED,
    )

    # ACTIVE pauses Day 1 RUNNING tracks; leaves Day 2 untouched.
    act_res = org_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "ScheduleBreak",
                    "entity_id": str(brk.id),
                    "operation": "UPSERT",
                    "base_version": brk.version,
                    "payload": {"state": "ACTIVE"},
                    "field_timestamps": {"state": "2027-03-15T12:00:00Z"},
                }
            ]
        },
        format="json",
    )
    assert act_res.data["results"][0]["status"] == "APPLIED"
    track_d1.refresh_from_db()
    track_d2.refresh_from_db()
    assert track_d1.state == ScheduleTrack.State.PAUSED_BREAK
    assert track_d2.state == ScheduleTrack.State.RUNNING

    # RESUMED returns Day 1 PAUSED_BREAK tracks to RUNNING.
    brk.refresh_from_db()
    res_res = org_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "ScheduleBreak",
                    "entity_id": str(brk.id),
                    "operation": "UPSERT",
                    "base_version": brk.version,
                    "payload": {"state": "RESUMED"},
                    "field_timestamps": {"state": "2027-03-15T12:45:00Z"},
                }
            ]
        },
        format="json",
    )
    assert res_res.data["results"][0]["status"] == "APPLIED"
    track_d1.refresh_from_db()
    assert track_d1.state == ScheduleTrack.State.RUNNING

    # Create-as-ACTIVE immediately pauses RUNNING same-day tracks.
    new_brk_id = str(uuid.uuid4())
    create_act = org_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "ScheduleBreak",
                    "entity_id": new_brk_id,
                    "operation": "UPSERT",
                    "base_version": 0,
                    "payload": {
                        "festival_id": str(fest.id),
                        "day_number": 1,
                        "title": "Rain Break",
                        "planned_duration_minutes": 30,
                        "state": "ACTIVE",
                    },
                    "field_timestamps": {"state": "2027-03-15T13:00:00Z"},
                }
            ]
        },
        format="json",
    )
    assert create_act.data["results"][0]["status"] == "APPLIED"
    track_d1.refresh_from_db()
    assert track_d1.state == ScheduleTrack.State.PAUSED_BREAK


def test_t057_day_breaks_never_overwrite_in_progress_cursor_or_unstarted_track():
    from events.services.schedule import project_festival_schedule

    env = _setup_live_event()
    fest = env["festival"]
    t0 = datetime(2027, 3, 15, 10, 0, tzinfo=UTC)
    resumed_at = datetime(2027, 3, 15, 11, 30, tzinfo=UTC)
    now = datetime(2027, 3, 15, 11, 0, tzinfo=UTC)

    track_live = ScheduleTrack.objects.create(
        festival=fest,
        activity_module=env["sport_a"],
        title="Started Court",
        day_number=1,
        state=ScheduleTrack.State.RUNNING,
        anchor_started_at=t0,
    )
    b_in_prog = ScheduleBlock.objects.create(
        track=track_live,
        title="Active Match",
        order_index=0,
        duration_minutes=20,
        state=ScheduleBlock.State.IN_PROGRESS,
        actual_started_at=t0,
    )
    b_queued = ScheduleBlock.objects.create(
        track=track_live,
        title="Next Match",
        order_index=1,
        duration_minutes=15,
        state=ScheduleBlock.State.QUEUED,
    )
    track_unstarted = ScheduleTrack.objects.create(
        festival=fest,
        activity_module=env["sport_b"],
        title="Unstarted Court",
        day_number=1,
        state=ScheduleTrack.State.NOT_STARTED,
        anchor_started_at=None,
        planned_start_time=None,
    )
    ScheduleBlock.objects.create(
        track=track_unstarted,
        title="Unstarted Queued",
        order_index=0,
        duration_minutes=15,
        state=ScheduleBlock.State.QUEUED,
    )

    # Case 1: RESUMED break shifts QUEUED block to >= resumed_at, leaves IN_PROGRESS at t0.
    brk = ScheduleBreak.objects.create(
        festival=fest,
        day_number=1,
        title="Lunch",
        planned_duration_minutes=60,
        state=ScheduleBreak.State.RESUMED,
        actual_started_at=t0 + timedelta(minutes=20),
        actual_resumed_at=resumed_at,
    )
    proj_r = project_festival_schedule(fest, day_number=1, now=now)
    tl_r = next(t for t in proj_r["tracks"] if t["id"] == track_live.id)
    tu_r = next(t for t in proj_r["tracks"] if t["id"] == track_unstarted.id)
    assert tl_r["blocks"][0]["id"] == b_in_prog.id
    assert tl_r["blocks"][0]["projected_start_at"] == t0
    assert tl_r["blocks"][1]["id"] == b_queued.id
    assert tl_r["blocks"][1]["projected_start_at"] == resumed_at
    assert tu_r["blocks"][0]["projected_start_at"] is None

    # Case 2: ACTIVE break leaves IN_PROGRESS at t0 and pushes QUEUED past break end.
    brk.state = ScheduleBreak.State.ACTIVE
    brk.actual_started_at = datetime(2027, 3, 15, 10, 30, tzinfo=UTC)
    brk.actual_resumed_at = None
    brk.save()
    proj_a = project_festival_schedule(fest, day_number=1, now=now)
    tl_a = next(t for t in proj_a["tracks"] if t["id"] == track_live.id)
    assert tl_a["blocks"][0]["projected_start_at"] == t0
    assert tl_a["blocks"][1]["projected_start_at"] == datetime(2027, 3, 15, 11, 30, tzinfo=UTC)


def test_t058_and_t082_block_sync_rejects_cross_festival_fks_and_resets_offset():
    env_a = _setup_live_event()
    fest_a = env_a["festival"]
    fest_b = Festival.objects.create(title="Other Fest", slug="t058-other", is_published=True)
    mod_b = ActivityModule.objects.create(
        festival=fest_b,
        name="Other Sport",
        template_type=ActivityModule.TemplateType.SETS_POINTS,
    )
    cat_b = EventCategory.objects.create(module=mod_b, name="Other Cat")
    p_b1 = MemberProfile.objects.create(full_name="Other One")
    p_b2 = MemberProfile.objects.create(full_name="Other Two")
    reg_b1 = EventRegistration.objects.create(category=cat_b, member=p_b1)
    reg_b2 = EventRegistration.objects.create(category=cat_b, member=p_b2)
    match_b = Match.objects.create(
        category=cat_b, side_a_registration=reg_b1, side_b_registration=reg_b2
    )
    perf_b = PerformanceEntry.objects.create(category=cat_b, registration=reg_b1, order_number=1)
    break_b = ScheduleBreak.objects.create(festival=fest_b, title="Other Break")

    org_a_client, _ = _user_client(
        "t058-orga@samaj.test",
        "Org A",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest_a.id,
    )
    track_a = ScheduleTrack.objects.create(
        festival=fest_a,
        activity_module=env_a["sport_a"],
        title="Court A",
        active_offset_minutes=25,
    )

    # T058: Every cross-festival FK is rejected on create.
    for fk_field, fk_val in (
        ("category_id", str(cat_b.id)),
        ("match_id", str(match_b.id)),
        ("performance_id", str(perf_b.id)),
        ("after_break_id", str(break_b.id)),
    ):
        res = org_a_client.post(
            "/api/v1/sync/push/",
            {
                "mutations": [
                    {
                        "mutation_id": str(uuid.uuid4()),
                        "entity_type": "ScheduleBlock",
                        "entity_id": str(uuid.uuid4()),
                        "operation": "UPSERT",
                        "base_version": 0,
                        "payload": {
                            "track_id": str(track_a.id),
                            "title": "Bad FK",
                            fk_field: fk_val,
                        },
                        "field_timestamps": {"title": "2027-03-15T10:00:00Z"},
                    }
                ]
            },
            format="json",
        )
        assert res.data["results"][0]["status"] == "REJECTED_INVALID", fk_field

    # Valid block created, then cross-festival update rejected.
    block_a = ScheduleBlock.objects.create(
        track=track_a,
        title="Good Block",
        duration_minutes=15,
        state=ScheduleBlock.State.IN_PROGRESS,
    )
    bad_upd = org_a_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "ScheduleBlock",
                    "entity_id": str(block_a.id),
                    "operation": "UPSERT",
                    "base_version": block_a.version,
                    "payload": {"match_id": str(match_b.id)},
                    "field_timestamps": {"match_id": "2027-03-15T10:05:00Z"},
                }
            ]
        },
        format="json",
    )
    assert bad_upd.data["results"][0]["status"] == "REJECTED_INVALID"

    # T082: Completing a block via ScheduleBlockSyncHandler resets track.active_offset_minutes = 0.
    done_res = org_a_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "ScheduleBlock",
                    "entity_id": str(block_a.id),
                    "operation": "UPSERT",
                    "base_version": block_a.version,
                    "payload": {"state": "COMPLETED"},
                    "field_timestamps": {"state": "2027-03-15T10:20:00Z"},
                }
            ]
        },
        format="json",
    )
    assert done_res.data["results"][0]["status"] == "APPLIED"
    block_a.refresh_from_db()
    track_a.refresh_from_db()
    assert block_a.state == ScheduleBlock.State.COMPLETED
    assert block_a.actual_ended_at is not None
    assert track_a.active_offset_minutes == 0


def test_t071_live_feed_filters_live_matches_by_live_status():
    from django.core.cache import cache

    cache.clear()
    env = _setup_live_event()
    fest = env["festival"]
    innings_mod = ActivityModule.objects.create(
        festival=fest,
        name="Innings Live Test",
        kind=ActivityModule.Kind.GAME,
        template_type=ActivityModule.TemplateType.CRICKET_INNINGS,
        live_status=ActivityModule.LiveStatus.UPCOMING,
    )
    innings_cat = EventCategory.objects.create(module=innings_mod, name="Open")
    p2 = MemberProfile.objects.create(full_name="Innings Two")
    ra = EventRegistration.objects.create(category=innings_cat, member=env["p1"])
    rb = EventRegistration.objects.create(category=innings_cat, member=p2)
    live_match = Match.objects.create(
        category=innings_cat,
        side_a_registration=ra,
        side_b_registration=rb,
        status=Match.Status.IN_PROGRESS,
    )

    # UPCOMING module -> excluded from feed["live"].
    feed_up = APIClient().get(f"/api/v1/festivals/{fest.slug}/live/")
    assert feed_up.status_code == 200
    assert feed_up.json()["live"] == []

    # LIVE module -> included in feed["live"].
    innings_mod.live_status = ActivityModule.LiveStatus.LIVE
    innings_mod.save(update_fields=["live_status"])
    cache.clear()
    feed_live = APIClient().get(f"/api/v1/festivals/{fest.slug}/live/")
    assert feed_live.status_code == 200
    assert [m["id"] for m in feed_live.json()["live"]] == [str(live_match.id)]

    # COMPLETED module -> leaves feed["live"] immediately.
    innings_mod.live_status = ActivityModule.LiveStatus.COMPLETED
    innings_mod.save(update_fields=["live_status"])
    cache.clear()
    feed_done = APIClient().get(f"/api/v1/festivals/{fest.slug}/live/")
    assert feed_done.status_code == 200
    assert feed_done.json()["live"] == []


def test_t072_manual_create_match_lineup_and_cultural_q3a_guards():
    from events.models import LastingTeam, Team, TeamGame, TeamMember
    from events.serializers import PublishWinnerRankItemSerializer

    env = _setup_live_event()
    fest = env["festival"]
    org_client, _ = _user_client(
        "t072-org@samaj.test",
        "Guard Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    scorer_client, scorer_profile = _user_client(
        "t072-sc@samaj.test",
        "Guard Scorer",
        RoleAssignment.Role.JUDGE,
        scope_festival_id=fest.id,
    )
    extra_member = MemberProfile.objects.create(full_name="Extra Reg")
    reg_a_extra = EventRegistration.objects.create(category=env["cat_a"], member=extra_member)
    reg_c_extra = EventRegistration.objects.create(category=env["cat_cult"], member=extra_member)

    # 1. Manual HTTP match create guard
    sc_match = scorer_client.post(
        f"/api/v1/categories/{env['cat_a'].id}/matches/",
        {
            "side_a_registration_id": str(reg_a_extra.id),
            "side_b_registration_id": str(env["match_a1"].side_a_registration_id),
        },
        format="json",
    )
    assert sc_match.status_code == 403  # Only organizers and event admins add matches.

    org_match_confirm = org_client.post(
        f"/api/v1/categories/{env['cat_a'].id}/matches/",
        {
            "side_a_registration_id": str(reg_a_extra.id),
            "side_b_registration_id": str(env["match_a1"].side_a_registration_id),
        },
        format="json",
    )
    assert org_match_confirm.status_code == 409
    assert org_match_confirm.json()["code"] == "activity_not_live_confirm_override"

    org_match_ok = org_client.post(
        f"/api/v1/categories/{env['cat_a'].id}/matches/",
        {
            "side_a_registration_id": str(reg_a_extra.id),
            "side_b_registration_id": str(env["match_a1"].side_a_registration_id),
            "override_not_live": True,
        },
        format="json",
    )
    assert org_match_ok.status_code == 201, org_match_ok.content

    # 2. Manual HTTP performance create guard + Q3:A on update & populate-lineup
    perf_confirm = org_client.post(
        f"/api/v1/categories/{env['cat_cult'].id}/performances/",
        {"registration_id": str(reg_c_extra.id), "title_or_topic": "Blocked Piece"},
        format="json",
    )
    assert perf_confirm.status_code == 409
    assert perf_confirm.json()["code"] == "activity_not_live_confirm_override"

    perf_ok = org_client.post(
        f"/api/v1/categories/{env['cat_cult'].id}/performances/",
        {
            "registration_id": str(reg_c_extra.id),
            "title_or_topic": "Override Piece",
            "override_not_live": True,
        },
        format="json",
    )
    assert perf_ok.status_code == 201, perf_ok.content

    patch_confirm = org_client.patch(
        f"/api/v1/performances/{env['perf_1'].id}/",
        {"title_or_topic": "Edited Piece"},
        format="json",
    )
    assert patch_confirm.status_code == 409
    assert patch_confirm.json()["code"] == "activity_not_live_confirm_override"

    patch_ok = org_client.patch(
        f"/api/v1/performances/{env['perf_1'].id}/",
        {"title_or_topic": "Edited Piece", "override_not_live": True},
        format="json",
    )
    assert patch_ok.status_code == 200, patch_ok.content

    pop_confirm = org_client.post(
        f"/api/v1/categories/{env['cat_cult'].id}/populate-lineup/", {}, format="json"
    )
    assert pop_confirm.status_code == 409
    assert pop_confirm.json()["code"] == "activity_not_live_confirm_override"

    pop_ok = org_client.post(
        f"/api/v1/categories/{env['cat_cult'].id}/populate-lineup/",
        {"override_not_live": True},
        format="json",
    )
    assert pop_ok.status_code == 200, pop_ok.content

    # 3. MatchLineup sync guard & error_code
    game = TeamGame.objects.create(name="Innings Game", playing=2, squad_max=4)
    lt_a = LastingTeam.objects.create(name="XI A", slug="t072-xi-a", game=game)
    lt_b = LastingTeam.objects.create(name="XI B", slug="t072-xi-b", game=game)
    inn_mod = ActivityModule.objects.create(
        festival=fest,
        name="Cricket Guard",
        template_type=ActivityModule.TemplateType.CRICKET_INNINGS,
        live_status=ActivityModule.LiveStatus.UPCOMING,
    )
    inn_cat = EventCategory.objects.create(
        module=inn_mod, name="Team Open", entry_type=EventCategory.EntryType.TEAM
    )
    tm_a = Team.objects.create(category=inn_cat, name="XI A", lasting_team=lt_a)
    tm_b = Team.objects.create(category=inn_cat, name="XI B", lasting_team=lt_b)
    TeamMember.objects.create(team=tm_a, member=env["p1"])
    TeamMember.objects.create(team=tm_b, member=extra_member)
    ir_a = EventRegistration.objects.create(category=inn_cat, team=tm_a)
    ir_b = EventRegistration.objects.create(category=inn_cat, team=tm_b)
    inn_match = Match.objects.create(
        category=inn_cat, side_a_registration=ir_a, side_b_registration=ir_b
    )

    RoleAssignment.objects.create(
        member=scorer_profile,
        role=RoleAssignment.Role.MATCH_SCORER,
        scope_festival_id=fest.id,
        scope_item_id=inn_match.pk,
    )
    lu_sc = scorer_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "MatchLineup",
                    "entity_id": str(uuid.uuid4()),
                    "operation": "UPSERT",
                    "base_version": 0,
                    "payload": {
                        "match_id": str(inn_match.id),
                        "side": "A",
                        "players": [str(env["p1"].id)],
                    },
                    "field_timestamps": {"players": "2027-03-15T10:00:00Z"},
                }
            ]
        },
        format="json",
    )
    r_sc = lu_sc.data["results"][0]
    assert r_sc["status"] == "REJECTED_FORBIDDEN"
    assert r_sc["error_code"] == "activity_not_live"

    lu_org_confirm = org_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "MatchLineup",
                    "entity_id": str(uuid.uuid4()),
                    "operation": "UPSERT",
                    "base_version": 0,
                    "payload": {
                        "match_id": str(inn_match.id),
                        "side": "A",
                        "players": [str(env["p1"].id)],
                    },
                    "field_timestamps": {"players": "2027-03-15T10:01:00Z"},
                }
            ]
        },
        format="json",
    )
    assert lu_org_confirm.data["results"][0]["status"] == "REJECTED_FORBIDDEN"
    assert lu_org_confirm.data["results"][0]["error_code"] == "activity_not_live_confirm_override"

    lu_org_ok = org_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "MatchLineup",
                    "entity_id": str(uuid.uuid4()),
                    "operation": "UPSERT",
                    "base_version": 0,
                    "payload": {
                        "match_id": str(inn_match.id),
                        "side": "A",
                        "players": [str(env["p1"].id)],
                        "override_not_live": True,
                    },
                    "field_timestamps": {"players": "2027-03-15T10:02:00Z"},
                }
            ]
        },
        format="json",
    )
    assert lu_org_ok.data["results"][0]["status"] == "APPLIED"

    # 4. Unused override_not_live field removed from PublishWinnerRankItemSerializer
    assert "override_not_live" not in PublishWinnerRankItemSerializer().fields


def test_t092_live_status_http_and_sync_invalidate_live_feed_cache():
    from django.core.cache import cache

    from events.services.live_guard import set_module_live_status

    cache.clear()
    env = _setup_live_event()
    fest = env["festival"]
    org_client, org_profile = _user_client(
        "t092-org@samaj.test",
        "Cache Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    innings_mod = ActivityModule.objects.create(
        festival=fest,
        name="Innings Cache Test",
        kind=ActivityModule.Kind.GAME,
        template_type=ActivityModule.TemplateType.CRICKET_INNINGS,
        live_status=ActivityModule.LiveStatus.UPCOMING,
    )
    innings_cat = EventCategory.objects.create(module=innings_mod, name="Open")
    p2 = MemberProfile.objects.create(full_name="Innings Cache Two")
    ra = EventRegistration.objects.create(category=innings_cat, member=env["p1"])
    rb = EventRegistration.objects.create(category=innings_cat, member=p2)
    live_match = Match.objects.create(
        category=innings_cat,
        side_a_registration=ra,
        side_b_registration=rb,
        status=Match.Status.IN_PROGRESS,
    )
    cache_key = f"moc_community:live:{fest.id}"

    # Warm cache with UPCOMING module -> live == [].
    f0 = APIClient().get(f"/api/v1/festivals/{fest.slug}/live/")
    assert f0.status_code == 200
    v0 = f0.json()["version"]
    assert f0.json()["live"] == []
    assert cache.get(cache_key) is not None

    # Mark LIVE via HTTP (set_module_live_status) -> cache cleared immediately.
    r_live = org_client.post(
        f"/api/v1/modules/{innings_mod.id}/live-status/",
        {"live_status": "LIVE"},
        format="json",
    )
    assert r_live.status_code == 200
    assert cache.get(cache_key) is None

    f1 = APIClient().get(f"/api/v1/festivals/{fest.slug}/live/?v={v0}")
    assert f1.status_code == 200
    assert f1.json()["unchanged"] is False
    v1 = f1.json()["version"]
    assert v1 != v0
    assert [m["id"] for m in f1.json()["live"]] == [str(live_match.id)]

    # Calling with fresh v1 returns unchanged=True.
    f1_same = APIClient().get(f"/api/v1/festivals/{fest.slug}/live/?v={v1}")
    assert f1_same.status_code == 200
    assert f1_same.json() == {"version": v1, "unchanged": True}

    # Direct service call to COMPLETED invalidates warm cache immediately.
    set_module_live_status(innings_mod, ActivityModule.LiveStatus.COMPLETED, actor=org_profile)
    assert cache.get(cache_key) is None
    f2 = APIClient().get(f"/api/v1/festivals/{fest.slug}/live/?v={v1}")
    assert f2.status_code == 200
    assert f2.json()["unchanged"] is False
    v2 = f2.json()["version"]
    assert v2 != v1
    assert f2.json()["live"] == []

    # ActivityModuleSyncHandler invalidates warm cache immediately.
    innings_mod.refresh_from_db()
    push = org_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "ActivityModule",
                    "entity_id": str(innings_mod.id),
                    "operation": "UPSERT",
                    "base_version": innings_mod.version,
                    "payload": {"live_status": "LIVE"},
                    "field_timestamps": {"live_status": "2027-03-15T12:00:00Z"},
                }
            ]
        },
        format="json",
    )
    assert push.data["results"][0]["status"] == "APPLIED"
    assert cache.get(cache_key) is None

    f3 = APIClient().get(f"/api/v1/festivals/{fest.slug}/live/?v={v2}")
    assert f3.status_code == 200
    assert f3.json()["unchanged"] is False
    assert [m["id"] for m in f3.json()["live"]] == [str(live_match.id)]


def test_t093_multiday_bootstrap_and_action_return_all_days():
    env = _setup_live_event()
    fest = env["festival"]
    org_client, _ = _user_client(
        "t093-org@samaj.test",
        "Multiday Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )

    b1 = org_client.post(
        f"/api/v1/festivals/{fest.slug}/schedule/bootstrap/",
        {"day_number": 1, "default_minutes": 15, "include_lunch": True},
        format="json",
    )
    assert b1.status_code == 200, b1.content
    assert {t["day_number"] for t in b1.json()["tracks"]} == {1}

    # Add a Day 2 track + Day 2 break via bootstrap/create and confirm Day 1 stays present.
    d2_track = org_client.post(
        f"/api/v1/festivals/{fest.slug}/schedule/tracks/",
        {
            "activity_module_id": str(env["sport_b"].id),
            "title": "Day 2 Arena",
            "day_number": 2,
            "default_item_minutes": 20,
        },
        format="json",
    )
    assert d2_track.status_code == 201
    d2_break = org_client.post(
        f"/api/v1/festivals/{fest.slug}/schedule/breaks/",
        {"day_number": 2, "title": "Day 2 Lunch", "planned_duration_minutes": 45},
        format="json",
    )
    assert d2_break.status_code == 201

    b2 = org_client.post(
        f"/api/v1/festivals/{fest.slug}/schedule/bootstrap/",
        {"day_number": 2, "default_minutes": 15, "include_lunch": False},
        format="json",
    )
    assert b2.status_code == 200, b2.content
    assert {t["day_number"] for t in b2.json()["tracks"]} == {1, 2}
    assert {b["day_number"] for b in b2.json()["breaks"]} == {1, 2}

    # Action on Day 1 returns BOTH Day 1 (RUNNING) and Day 2 (NOT_STARTED) rows.
    act = org_client.post(
        f"/api/v1/festivals/{fest.slug}/schedule/action/",
        {"action": "start_event", "day_number": 1, "at": "2027-03-15T09:00:00Z"},
        format="json",
    )
    assert act.status_code == 200, act.content
    tracks = act.json()["tracks"]
    assert {t["day_number"] for t in tracks} == {1, 2}
    assert {b["day_number"] for b in act.json()["breaks"]} == {1, 2}
    assert all(t["state"] == ScheduleTrack.State.RUNNING for t in tracks if t["day_number"] == 1)
    assert all(
        t["state"] == ScheduleTrack.State.NOT_STARTED for t in tracks if t["day_number"] == 2
    )

    # Start Day 1 break -> Day 2 track stays present & NOT_STARTED.
    d1_break_id = next(b["id"] for b in act.json()["breaks"] if b["day_number"] == 1)
    brk_act = org_client.post(
        f"/api/v1/festivals/{fest.slug}/schedule/action/",
        {"action": "start_break", "break_id": d1_break_id, "at": "2027-03-15T10:00:00Z"},
        format="json",
    )
    assert brk_act.status_code == 200, brk_act.content
    assert {t["day_number"] for t in brk_act.json()["tracks"]} == {1, 2}
    assert all(
        t["state"] == ScheduleTrack.State.NOT_STARTED
        for t in brk_act.json()["tracks"]
        if t["day_number"] == 2
    )


def test_t106_http_break_post_and_patch_sync_tracks():
    env = _setup_live_event()
    fest = env["festival"]
    org_client, _ = _user_client(
        "t106-org@samaj.test",
        "Break HTTP Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    base_anchor = timezone.now() - timedelta(minutes=5)
    track_d1 = ScheduleTrack.objects.create(
        festival=fest,
        activity_module=env["sport_a"],
        title="Day 1 Main",
        day_number=1,
        state=ScheduleTrack.State.RUNNING,
        anchor_started_at=base_anchor,
    )
    ScheduleBlock.objects.create(
        track=track_d1,
        title="After-break match",
        order_index=0,
        duration_minutes=15,
        state=ScheduleBlock.State.QUEUED,
    )
    track_d2 = ScheduleTrack.objects.create(
        festival=fest,
        activity_module=env["sport_b"],
        title="Day 2 Main",
        day_number=2,
        state=ScheduleTrack.State.RUNNING,
    )

    # POST break directly as ACTIVE pauses Day 1 RUNNING track only and sets actual_started_at.
    create_active = org_client.post(
        f"/api/v1/festivals/{fest.slug}/schedule/breaks/",
        {
            "day_number": 1,
            "title": "Rain Delay",
            "planned_duration_minutes": 30,
            "state": ScheduleBreak.State.ACTIVE,
        },
        format="json",
    )
    assert create_active.status_code == 201, create_active.content
    brk_id = create_active.json()["id"]
    assert create_active.json()["actual_started_at"] is not None
    assert create_active.json()["actual_resumed_at"] is None
    brk = ScheduleBreak.objects.get(pk=brk_id)
    assert brk.actual_started_at is not None
    assert brk.actual_resumed_at is None
    assert "actual_started_at" in brk.field_updated_at
    first_started_at = brk.actual_started_at
    proj_active = project_festival_schedule(fest, now=first_started_at)
    assert proj_active["active_break"]["id"] == brk.id
    assert proj_active["active_break"]["actual_started_at"] == first_started_at
    proj_active_brk = next(b for b in proj_active["breaks"] if b["id"] == brk.id)
    assert proj_active_brk["actual_started_at"] == first_started_at
    assert proj_active_brk["actual_resumed_at"] is None
    proj_d1_active = next(t for t in proj_active["tracks"] if t["id"] == track_d1.id)
    assert proj_d1_active["blocks"][0]["projected_start_at"] == first_started_at + timedelta(
        minutes=30
    )
    track_d1.refresh_from_db()
    track_d2.refresh_from_db()
    assert track_d1.state == ScheduleTrack.State.PAUSED_BREAK
    assert track_d2.state == ScheduleTrack.State.RUNNING

    # PATCH break to RESUMED returns Day 1 PAUSED_BREAK track to RUNNING and sets actual_resumed_at.
    res_patch = org_client.patch(
        f"/api/v1/schedule/breaks/{brk_id}/",
        {"state": ScheduleBreak.State.RESUMED},
        format="json",
    )
    assert res_patch.status_code == 200, res_patch.content
    assert res_patch.json()["actual_started_at"] == create_active.json()["actual_started_at"]
    assert res_patch.json()["actual_resumed_at"] is not None
    brk.refresh_from_db()
    assert brk.actual_started_at == first_started_at
    assert brk.actual_resumed_at is not None
    assert "actual_resumed_at" in brk.field_updated_at
    proj_resumed = project_festival_schedule(fest, now=brk.actual_resumed_at)
    assert proj_resumed["active_break"] is None
    proj_resumed_brk = next(b for b in proj_resumed["breaks"] if b["id"] == brk.id)
    assert proj_resumed_brk["actual_started_at"] == first_started_at
    assert proj_resumed_brk["actual_resumed_at"] == brk.actual_resumed_at
    proj_d1_resumed = next(t for t in proj_resumed["tracks"] if t["id"] == track_d1.id)
    assert proj_d1_resumed["blocks"][0]["projected_start_at"] == brk.actual_resumed_at
    track_d1.refresh_from_db()
    assert track_d1.state == ScheduleTrack.State.RUNNING

    # PATCH break back to ACTIVE pauses Day 1 track again and preserves actual_started_at.
    act_patch = org_client.patch(
        f"/api/v1/schedule/breaks/{brk_id}/",
        {"state": ScheduleBreak.State.ACTIVE},
        format="json",
    )
    assert act_patch.status_code == 200, act_patch.content
    assert act_patch.json()["actual_started_at"] == create_active.json()["actual_started_at"]
    track_d1.refresh_from_db()
    assert track_d1.state == ScheduleTrack.State.PAUSED_BREAK
    assert track_d2.state == ScheduleTrack.State.RUNNING

    # PATCHing an unrelated field (same state) does not re-trigger track transition.
    track_d1.state = ScheduleTrack.State.RUNNING
    track_d1.save(update_fields=["state"])
    noop_patch = org_client.patch(
        f"/api/v1/schedule/breaks/{brk_id}/",
        {"title": "Rain Delay Updated"},
        format="json",
    )
    assert noop_patch.status_code == 200
    track_d1.refresh_from_db()
    assert track_d1.state == ScheduleTrack.State.RUNNING

    # PATCH PLANNED -> ACTIVE defaults actual_started_at.
    create_planned = org_client.post(
        f"/api/v1/festivals/{fest.slug}/schedule/breaks/",
        {
            "day_number": 2,
            "title": "Tea Break",
            "planned_duration_minutes": 15,
            "state": ScheduleBreak.State.PLANNED,
        },
        format="json",
    )
    assert create_planned.status_code == 201, create_planned.content
    assert create_planned.json()["actual_started_at"] is None
    assert create_planned.json()["actual_resumed_at"] is None
    planned_id = create_planned.json()["id"]
    patch_active = org_client.patch(
        f"/api/v1/schedule/breaks/{planned_id}/",
        {"state": ScheduleBreak.State.ACTIVE},
        format="json",
    )
    assert patch_active.status_code == 200, patch_active.content
    assert patch_active.json()["actual_started_at"] is not None
    planned_brk = ScheduleBreak.objects.get(pk=planned_id)
    assert planned_brk.actual_started_at is not None
    assert "actual_started_at" in planned_brk.field_updated_at

    # POST directly as RESUMED defaults actual_resumed_at and is reflected in projection.
    create_resumed = org_client.post(
        f"/api/v1/festivals/{fest.slug}/schedule/breaks/",
        {
            "day_number": 2,
            "title": "Already Resumed Break",
            "planned_duration_minutes": 10,
            "state": ScheduleBreak.State.RESUMED,
        },
        format="json",
    )
    assert create_resumed.status_code == 201, create_resumed.content
    assert create_resumed.json()["actual_resumed_at"] is not None
    resumed_brk = ScheduleBreak.objects.get(pk=create_resumed.json()["id"])
    assert resumed_brk.actual_resumed_at is not None
    assert "actual_resumed_at" in resumed_brk.field_updated_at
    proj_d2 = project_festival_schedule(fest, day_number=2, now=resumed_brk.actual_resumed_at)
    proj_d2_brk = next(b for b in proj_d2["breaks"] if b["id"] == resumed_brk.id)
    assert proj_d2_brk["actual_resumed_at"] == resumed_brk.actual_resumed_at
