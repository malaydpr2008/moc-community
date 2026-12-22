"""Spec 024 (Wave 1): participation caps, anti-bypass, lifecycle control & Excel export tests."""

from __future__ import annotations

import io
import uuid
from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook, load_workbook
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.guests import create_guest_profile
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    RegistrationRequest,
    Team,
    TeamMember,
)
from events.services.caps import is_cultural_module
from events.tests.intake_client import IntakeClient

pytestmark = pytest.mark.django_db
User = get_user_model()

PRIVATE_PUBLIC_FORBIDDEN_KEYS = {
    "phone",
    "phone_raw",
    "email",
    "address",
    "date_of_birth",
    "approx_age",
    "father_or_spouse_name",
    "district",
    "submitted_by_name",
    "submitted_by_phone",
    "submitted_by_phone_raw",
    "partner_phone",
    "partner_phone_raw",
    "requested_partner_name",
    "claim_code",
    "notes",
}


@pytest.fixture(autouse=True)
def _clear_throttle_cache():
    cache.clear()
    yield
    cache.clear()


def _user_client(
    email: str,
    name: str,
    role: str | None = None,
    scope_festival_id=None,
    **profile_kwargs,
) -> tuple[APIClient, MemberProfile]:
    user = User.objects.create_user(email=email, password="pw")
    profile, _ = MemberProfile.objects.get_or_create(
        user=user,
        defaults={"full_name": name, **profile_kwargs},
    )
    if role:
        RoleAssignment.objects.create(
            member=profile,
            role=role,
            scope_festival_id=scope_festival_id,
        )
    client = IntakeClient()
    client.force_authenticate(user=user)
    return client, profile


def _setup_multi_activity_event(
    *,
    slug: str = "caps-meet",
    is_published: bool = True,
    intake_open: bool = True,
    status: str = Festival.Status.OPEN_FOR_REGISTRATION,
    max_sports: int | None = 2,
    max_cultural: int | None = 1,
):
    fest = Festival.objects.create(
        title="Annual Meet",
        slug=slug,
        start_date=date(2027, 1, 2),
        is_published=is_published,
        public_intake_open=intake_open,
        status=status,
        max_sports_per_person=max_sports,
        max_cultural_per_person=max_cultural,
    )
    sport_a = ActivityModule.objects.create(
        festival=fest,
        name="Activity Alpha",
        kind=ActivityModule.Kind.GAME,
        template_type=ActivityModule.TemplateType.SETS_POINTS,
        display_order=1,
    )
    sport_a_singles = EventCategory.objects.create(
        module=sport_a, name="Open Solo", entry_type=EventCategory.EntryType.SOLO
    )
    sport_a_doubles = EventCategory.objects.create(
        module=sport_a, name="Open Pair", entry_type=EventCategory.EntryType.DOUBLES
    )

    sport_b = ActivityModule.objects.create(
        festival=fest,
        name="Activity Beta",
        kind=ActivityModule.Kind.GAME,
        template_type=ActivityModule.TemplateType.WIN_DRAW_LOSS,
        display_order=2,
    )
    sport_b_singles = EventCategory.objects.create(
        module=sport_b, name="Open Solo", entry_type=EventCategory.EntryType.SOLO
    )

    sport_c = ActivityModule.objects.create(
        festival=fest,
        name="Activity Gamma",
        kind=ActivityModule.Kind.GAME,
        template_type=ActivityModule.TemplateType.GENERIC_SCORE,
        display_order=3,
    )
    sport_c_singles = EventCategory.objects.create(
        module=sport_c, name="Open Solo", entry_type=EventCategory.EntryType.SOLO
    )

    sport_d = ActivityModule.objects.create(
        festival=fest,
        name="Activity Delta",
        kind=ActivityModule.Kind.GAME,
        template_type=ActivityModule.TemplateType.SETS_POINTS,
        display_order=4,
    )
    sport_d_singles = EventCategory.objects.create(
        module=sport_d, name="Open Solo", entry_type=EventCategory.EntryType.SOLO
    )

    sport_e = ActivityModule.objects.create(
        festival=fest,
        name="Activity Epsilon",
        kind=ActivityModule.Kind.GAME,
        template_type=ActivityModule.TemplateType.WIN_DRAW_LOSS,
        display_order=4,
    )
    sport_e_singles = EventCategory.objects.create(
        module=sport_e, name="Open Solo", entry_type=EventCategory.EntryType.SOLO
    )

    cult_1 = ActivityModule.objects.create(
        festival=fest,
        name="Stage One",
        kind=ActivityModule.Kind.CULTURAL,
        template_type=ActivityModule.TemplateType.JUDGE_RUBRIC,
        display_order=5,
    )
    cult_1_cat = EventCategory.objects.create(
        module=cult_1, name="Solo Item", entry_type=EventCategory.EntryType.SOLO
    )

    cult_2 = ActivityModule.objects.create(
        festival=fest,
        name="Stage Two",
        kind=ActivityModule.Kind.GAME,  # Template-based cultural classification
        template_type=ActivityModule.TemplateType.PARTICIPATION,
        display_order=6,
    )
    cult_2_cat = EventCategory.objects.create(
        module=cult_2, name="Open Item", entry_type=EventCategory.EntryType.SOLO
    )

    return {
        "festival": fest,
        "sport_a": sport_a,
        "sport_a_singles": sport_a_singles,
        "sport_a_doubles": sport_a_doubles,
        "sport_b": sport_b,
        "sport_b_singles": sport_b_singles,
        "sport_c": sport_c,
        "sport_c_singles": sport_c_singles,
        "sport_d": sport_d,
        "sport_d_singles": sport_d_singles,
        "sport_e": sport_e,
        "sport_e_singles": sport_e_singles,
        "cult_1": cult_1,
        "cult_1_cat": cult_1_cat,
        "cult_2": cult_2,
        "cult_2_cat": cult_2_cat,
    }


def _xlsx_bytes(rows: list[list]) -> bytes:
    book = Workbook()
    for row in rows:
        book.active.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_is_cultural_classification_and_intake_options_expose_caps():
    env = _setup_multi_activity_event()
    fest = env["festival"]
    other_mod = ActivityModule.objects.create(
        festival=fest,
        name="Misc Item",
        kind=ActivityModule.Kind.OTHER,
        template_type=ActivityModule.TemplateType.GENERIC_SCORE,
    )

    assert is_cultural_module(env["sport_a"]) is False
    assert is_cultural_module(env["cult_1"]) is True
    assert is_cultural_module(env["cult_2"]) is True
    assert is_cultural_module(other_mod) is True

    res = IntakeClient().get(f"/api/v1/festivals/{fest.slug}/intake/options/")
    assert res.status_code == 200
    data = res.json()
    assert data["festival"]["max_sports_per_person"] == 2
    assert data["festival"]["max_cultural_per_person"] == 1
    by_name = {m["name"]: m for m in data["modules"]}
    assert by_name["Activity Alpha"]["is_cultural"] is False
    assert by_name["Activity Alpha"]["live_status"] == ActivityModule.LiveStatus.UPCOMING
    assert by_name["Stage One"]["is_cultural"] is True
    assert by_name["Stage Two"]["is_cultural"] is True
    assert by_name["Misc Item"]["is_cultural"] is True


def test_q1a_single_form_caps_and_multi_category_same_sport():
    env = _setup_multi_activity_event()
    fest = env["festival"]
    anon = IntakeClient()

    # 3 distinct sports in a single form -> 400 entry_limit_exceeded
    too_many_sports = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Kiran Rao",
            "village_unit": "Unit One",
            "items": [
                {"category_id": str(env["sport_a_singles"].id)},
                {"category_id": str(env["sport_b_singles"].id)},
                {"category_id": str(env["sport_c_singles"].id)},
            ],
        },
        format="json",
    )
    assert too_many_sports.status_code == 400
    assert too_many_sports.json() == {
        "code": "entry_limit_exceeded",
        "detail": "entry_limit_exceeded",
        "bucket": "sports",
        "selected": 3,
        "limit": 2,
    }

    # 2 distinct cultural events in a single form -> 400 entry_limit_exceeded
    too_many_cult = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Kiran Rao",
            "village_unit": "Unit One",
            "items": [
                {"category_id": str(env["cult_1_cat"].id)},
                {"category_id": str(env["cult_2_cat"].id)},
            ],
        },
        format="json",
    )
    assert too_many_cult.status_code == 400
    assert too_many_cult.json() == {
        "code": "entry_limit_exceeded",
        "detail": "entry_limit_exceeded",
        "bucket": "cultural",
        "selected": 2,
        "limit": 1,
    }

    # Q1: A — Singles + Doubles inside Activity Alpha count as 1 distinct sport,
    # so Activity Beta (2nd sport) + Stage One (1st cultural) all succeed in one form.
    ok = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Kiran Rao",
            "father_or_spouse_name": "Mohan Rao",
            "village_unit": "Unit One",
            "phone": "9876501111",
            "items": [
                {"category_id": str(env["sport_a_singles"].id)},
                {"category_id": str(env["sport_a_doubles"].id), "partner_mode": "LOOKING"},
                {"category_id": str(env["sport_b_singles"].id)},
                {"category_id": str(env["cult_1_cat"].id), "performance_title": "Opening Item"},
            ],
        },
        format="json",
    )
    assert ok.status_code == 201, ok.content
    assert ok.json()["status"] == "AUTO_ADDED"
    assert EventRegistration.objects.filter(member__full_name="Kiran Rao").count() == 4


def test_repeat_submission_anti_bypass_routes_to_waiting_without_pii_leak():
    env = _setup_multi_activity_event()
    fest = env["festival"]
    anon = IntakeClient()

    # First submission fills 2 distinct sports + 1 cultural event and auto-adds.
    first = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Asha Verma",
            "father_or_spouse_name": "Harish Verma",
            "village_unit": "North Unit",
            "district": "Secret District",
            "date_of_birth": "1996-03-14",
            "phone": "9876543210",
            "items": [
                {"category_id": str(env["sport_a_singles"].id)},
                {"category_id": str(env["sport_b_singles"].id)},
                {"category_id": str(env["cult_1_cat"].id)},
            ],
        },
        format="json",
    )
    assert first.status_code == 201
    assert first.json()["status"] == "AUTO_ADDED"

    # Repeat submission with same name + phone + village for a 3rd sport NEVER auto-adds.
    repeat = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Asha Verma",
            "father_or_spouse_name": "Harish Verma",
            "village_unit": "North Unit",
            "phone": "9876543210",
            "items": [{"category_id": str(env["sport_c_singles"].id)}],
        },
        format="json",
    )
    assert repeat.status_code == 201
    receipt = repeat.json()
    assert receipt["status"] == "WAITING"
    assert receipt["has_warnings"] is True
    assert not (set(receipt.keys()) & PRIVATE_PUBLIC_FORBIDDEN_KEYS)
    raw = str(receipt)
    for leaked in ("9876543210", "Harish Verma", "Secret District", "1996-03-14", "Activity Alpha"):
        assert leaked not in raw
    assert EventRegistration.objects.filter(category=env["sport_c_singles"]).count() == 0

    req = RegistrationRequest.objects.get(reference_code=receipt["reference_code"])
    assert any(
        w.get("code") == "entry_limit_exceeded"
        and w.get("bucket") == "sports"
        and w.get("current") == 2
        and w.get("combined") == 3
        and w.get("limit") == 2
        for w in req.warnings
    )

    # Repeat submission while an earlier submission is STILL WAITING (no MemberProfile yet)
    # also catches combined cap violation and flags entry_limit_exceeded.
    w1 = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Neha Gupta",
            "father_or_spouse_name": "Ramesh Gupta",
            "village_unit": "East Unit",
            "phone": "9876502222",
            "request_type": "ADD_EVENTS",
            "items": [
                {"category_id": str(env["sport_a_singles"].id)},
                {"category_id": str(env["sport_b_singles"].id)},
            ],
        },
        format="json",
    )
    assert w1.status_code == 201
    assert w1.json()["status"] == "WAITING"

    w2 = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Neha Gupta",
            "father_or_spouse_name": "Ramesh Gupta",
            "village_unit": "East Unit",
            "phone": "9876502222",
            "items": [{"category_id": str(env["sport_c_singles"].id)}],
        },
        format="json",
    )
    assert w2.status_code == 201
    assert w2.json()["status"] == "WAITING"
    w2_obj = RegistrationRequest.objects.get(reference_code=w2.json()["reference_code"])
    assert any(
        w.get("code") == "entry_limit_exceeded"
        and w.get("bucket") == "sports"
        and w.get("combined") == 3
        for w in w2_obj.warnings
    )


def test_namesake_isolation_does_not_falsely_trigger_cap_block():
    env = _setup_multi_activity_event()
    fest = env["festival"]
    anon = IntakeClient()

    # Person 1 fills both sports.
    p1 = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Suresh Mehta",
            "father_or_spouse_name": "Vinod Mehta",
            "village_unit": "Village North",
            "phone": "9876503331",
            "items": [
                {"category_id": str(env["sport_a_singles"].id)},
                {"category_id": str(env["sport_b_singles"].id)},
            ],
        },
        format="json",
    )
    assert p1.status_code == 201 and p1.json()["status"] == "AUTO_ADDED"

    # Also create a pending WAITING request for Person 1 in a cultural event.
    RegistrationRequest.objects.create(
        festival=fest,
        reference_code="REG-WAIT001",
        request_type=RegistrationRequest.RequestType.ADD_EVENTS,
        status=RegistrationRequest.Status.WAITING,
        full_name="Suresh Mehta",
        father_or_spouse_name="Vinod Mehta",
        village_unit="Village North",
        phone="+919876503331",
        items=[{"category_id": str(env["cult_1_cat"].id)}],
    )

    # Person 2 has identical full_name, but DIFFERENT father + village and NO phone match.
    p2 = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Suresh Mehta",
            "father_or_spouse_name": "Kailash Mehta",
            "village_unit": "Village South",
            "phone": "9876503332",
            "items": [
                {"category_id": str(env["sport_c_singles"].id)},
                {"category_id": str(env["cult_2_cat"].id)},
            ],
        },
        format="json",
    )
    assert p2.status_code == 201, p2.content
    assert p2.json()["status"] == "AUTO_ADDED"
    assert p2.json()["has_warnings"] is False


def test_member_self_join_and_staff_manual_pair_bulk_caps_with_override_audit():
    env = _setup_multi_activity_event()
    fest = env["festival"]
    org_client, org_profile = _user_client(
        "org@samaj.test", "Organizer", RoleAssignment.Role.ORGANIZER, scope_festival_id=fest.id
    )
    mem_client, mem_profile = _user_client(
        "member@samaj.test", "Player One", RoleAssignment.Role.MEMBER
    )
    # Allow member self-join on this festival.
    fest.who_can_join = Festival.WhoCanJoin.MEMBERS
    fest.save(update_fields=["who_can_join"])

    # Member joins Sport A (both Singles & Doubles -> still 1 sport) and Sport B (2nd sport).
    EventRegistration.objects.create(category=env["sport_a_singles"], member=mem_profile)
    EventRegistration.objects.create(category=env["sport_a_doubles"], member=mem_profile)
    EventRegistration.objects.create(category=env["sport_b_singles"], member=mem_profile)

    # Join-check on Sport C reports entry_limit_exceeded and state=not_fit.
    jc = mem_client.get(f"/api/v1/categories/{env['sport_c_singles'].id}/join/")
    assert jc.status_code == 200
    assert jc.json()["state"] == "not_fit"
    assert "entry_limit_exceeded" in jc.json()["problems"]

    # Member self-join on Sport C -> 400 entry_limit_exceeded even if override_cap=True sent!
    self_join = mem_client.post(
        f"/api/v1/categories/{env['sport_c_singles'].id}/registrations/",
        {"override_cap": True},
        format="json",
    )
    assert self_join.status_code == 400
    assert self_join.json()["code"] == "entry_limit_exceeded"
    assert (
        EventRegistration.objects.filter(
            category=env["sport_c_singles"], member=mem_profile
        ).count()
        == 0
    )

    # Staff manual entry on Sport C -> 409 without override_cap, 201 with override_cap=True.
    manual_blocked = org_client.post(
        f"/api/v1/categories/{env['sport_c_singles'].id}/registrations/",
        {"member_id": str(mem_profile.id)},
        format="json",
    )
    assert manual_blocked.status_code == 409
    assert manual_blocked.json()["code"] == "entry_limit_exceeded"

    manual_ok = org_client.post(
        f"/api/v1/categories/{env['sport_c_singles'].id}/registrations/",
        {"member_id": str(mem_profile.id), "override_cap": True},
        format="json",
    )
    assert manual_ok.status_code == 201
    assert HistoryEntry.objects.filter(
        actor=org_profile,
        action="registration.cap_overridden",
        changes__override_cap=True,
    ).exists()

    # Staff pair entry on Sport D Doubles with a capped member -> 409, then 201 with override_cap.
    sport_d_doubles = EventCategory.objects.create(
        module=env["sport_d"], name="Open Pair", entry_type=EventCategory.EntryType.DOUBLES
    )
    partner = MemberProfile.objects.create(full_name="Player Two")
    pair_blocked = org_client.post(
        f"/api/v1/categories/{sport_d_doubles.id}/pairs/",
        {"member_a_id": str(mem_profile.id), "member_b_id": str(partner.id)},
        format="json",
    )
    assert pair_blocked.status_code == 409
    assert pair_blocked.json()["code"] == "entry_limit_exceeded"

    pair_ok = org_client.post(
        f"/api/v1/categories/{sport_d_doubles.id}/pairs/",
        {"member_a_id": str(mem_profile.id), "member_b_id": str(partner.id), "override_cap": True},
        format="json",
    )
    assert pair_ok.status_code == 201

    # Staff bulk entry on Sport E Singles with capped member -> 409, then 200 with override_cap.
    fresh = MemberProfile.objects.create(full_name="Player Three")
    bulk_blocked = org_client.post(
        f"/api/v1/categories/{env['sport_e_singles'].id}/registrations/bulk/",
        {"member_ids": [str(mem_profile.id), str(fresh.id)]},
        format="json",
    )
    assert bulk_blocked.status_code == 409
    assert bulk_blocked.json()["code"] == "entry_limit_exceeded"
    assert str(mem_profile.id) in bulk_blocked.json()["exceeded_member_ids"]
    # Atomic: fresh member wasn't partially added on failure.
    assert not EventRegistration.objects.filter(
        category=env["sport_e_singles"], member=fresh
    ).exists()

    bulk_ok = org_client.post(
        f"/api/v1/categories/{env['sport_e_singles'].id}/registrations/bulk/",
        {"member_ids": [str(mem_profile.id), str(fresh.id)], "override_cap": True},
        format="json",
    )
    assert bulk_ok.status_code == 200
    assert bulk_ok.json()["added"] == 2
    assert HistoryEntry.objects.filter(action="registration.cap_overridden").count() == 3

    # EventRegistration offline sync enforces cap too.
    reg_id = str(uuid.uuid4())
    sync_blocked = org_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "EventRegistration",
                    "entity_id": reg_id,
                    "operation": "UPSERT",
                    "base_version": 0,
                    "payload": {
                        "category_id": str(env["sport_c_singles"].id),
                        "member_id": str(partner.id),
                        "status": "CHECKED_IN",
                    },
                    "field_timestamps": {"status": "2026-12-20T10:00:00Z"},
                }
            ]
        },
        format="json",
    )
    # Partner only has 1 sport (Sport D Doubles), so Sport C succeeds.
    assert sync_blocked.status_code == 200
    assert sync_blocked.data["results"][0]["status"] == "APPLIED"

    # Now partner has 2 sports (D + C); Sport B via sync fails without override_cap.
    sync_cap = org_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "EventRegistration",
                    "entity_id": str(uuid.uuid4()),
                    "operation": "UPSERT",
                    "base_version": 0,
                    "payload": {
                        "category_id": str(env["sport_b_singles"].id),
                        "member_id": str(partner.id),
                        "status": "CHECKED_IN",
                    },
                    "field_timestamps": {"status": "2026-12-20T10:01:00Z"},
                }
            ]
        },
        format="json",
    )
    assert sync_cap.data["results"][0]["status"] == "REJECTED_INVALID"
    assert "entry_limit_exceeded" in sync_cap.data["results"][0]["detail"]


def test_staff_review_approve_merge_and_correction_cap_override_audit():
    env = _setup_multi_activity_event()
    fest = env["festival"]
    org_client, org_profile = _user_client(
        "review-org@samaj.test",
        "Review Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )

    # 1. approve_request: request carrying 3 sports -> 409 without override_cap, 200 with override.
    req_approve = RegistrationRequest.objects.create(
        festival=fest,
        reference_code="REG-APP001",
        request_type=RegistrationRequest.RequestType.NEW,
        status=RegistrationRequest.Status.WAITING,
        full_name="Approve Candidate",
        items=[
            {"category_id": str(env["sport_a_singles"].id)},
            {"category_id": str(env["sport_b_singles"].id)},
            {"category_id": str(env["sport_c_singles"].id)},
        ],
    )
    app_409 = org_client.post(f"/api/v1/requests/{req_approve.id}/approve/", {}, format="json")
    assert app_409.status_code == 409
    assert app_409.json()["code"] == "entry_limit_exceeded"

    app_200 = org_client.post(
        f"/api/v1/requests/{req_approve.id}/approve/", {"override_cap": True}, format="json"
    )
    assert app_200.status_code == 200
    assert app_200.json()["status"] == "APPROVED"
    assert HistoryEntry.objects.filter(
        actor=org_profile, action="intake.approved", changes__override_cap=True
    ).exists()

    # 2. merge_request: target has 2 sports, WAITING request adds 3rd -> 409, then 200 w/ override.
    target = MemberProfile.objects.create(full_name="Existing Player")
    EventRegistration.objects.create(category=env["sport_a_singles"], member=target)
    reg_b = EventRegistration.objects.create(category=env["sport_b_singles"], member=target)

    req_merge = RegistrationRequest.objects.create(
        festival=fest,
        reference_code="REG-MRG001",
        request_type=RegistrationRequest.RequestType.ADD_EVENTS,
        status=RegistrationRequest.Status.WAITING,
        full_name="Existing Player",
        items=[{"category_id": str(env["sport_c_singles"].id)}],
    )
    mrg_409 = org_client.post(
        f"/api/v1/requests/{req_merge.id}/merge/",
        {"target_member_id": str(target.id), "add_items": True},
        format="json",
    )
    assert mrg_409.status_code == 409
    assert mrg_409.json()["code"] == "entry_limit_exceeded"

    mrg_200 = org_client.post(
        f"/api/v1/requests/{req_merge.id}/merge/",
        {"target_member_id": str(target.id), "add_items": True, "override_cap": True},
        format="json",
    )
    assert mrg_200.status_code == 200
    assert mrg_200.json()["status"] == "MERGED"
    assert HistoryEntry.objects.filter(
        actor=org_profile, action="intake.merged", changes__override_cap=True
    ).exists()

    # 3. apply_correction: adding 4th sport -> 409 without override_cap, 200 with override_cap.
    req_corr = RegistrationRequest.objects.create(
        festival=fest,
        reference_code="REG-COR001",
        request_type=RegistrationRequest.RequestType.CORRECTION,
        status=RegistrationRequest.Status.WAITING,
        full_name="Existing Player",
        items=[{"category_id": str(env["sport_d_singles"].id)}],
    )
    cor_409 = org_client.post(
        f"/api/v1/requests/{req_corr.id}/apply-correction/",
        {
            "target_member_id": str(target.id),
            "add_category_ids": [str(env["sport_d_singles"].id)],
        },
        format="json",
    )
    assert cor_409.status_code == 409
    assert cor_409.json()["code"] == "entry_limit_exceeded"

    cor_200 = org_client.post(
        f"/api/v1/requests/{req_corr.id}/apply-correction/",
        {
            "target_member_id": str(target.id),
            "add_category_ids": [str(env["sport_d_singles"].id)],
            "override_cap": True,
        },
        format="json",
    )
    assert cor_200.status_code == 200
    assert cor_200.json()["status"] == "APPROVED"
    assert HistoryEntry.objects.filter(
        actor=org_profile, action="intake.corrected", changes__override_cap=True
    ).exists()

    # 4. Swapping out 1 sport while adding another in apply_correction keeps total within cap.
    swap_member = MemberProfile.objects.create(full_name="Swap Player")
    EventRegistration.objects.create(category=env["sport_a_singles"], member=swap_member)
    swap_reg_b = EventRegistration.objects.create(
        category=env["sport_b_singles"], member=swap_member
    )
    assert reg_b.pk != swap_reg_b.pk
    req_swap = RegistrationRequest.objects.create(
        festival=fest,
        reference_code="REG-SWP001",
        request_type=RegistrationRequest.RequestType.CORRECTION,
        status=RegistrationRequest.Status.WAITING,
        full_name="Swap Player",
        items=[{"category_id": str(env["sport_c_singles"].id)}],
    )
    swap_res = org_client.post(
        f"/api/v1/requests/{req_swap.id}/apply-correction/",
        {
            "target_member_id": str(swap_member.id),
            "add_category_ids": [str(env["sport_c_singles"].id)],
            "remove_registration_ids": [str(swap_reg_b.id)],
        },
        format="json",
    )
    assert swap_res.status_code == 200, swap_res.content


def test_custom_and_unlimited_caps_via_patch():
    env = _setup_multi_activity_event(max_sports=2, max_cultural=1)
    fest = env["festival"]
    org_client, _ = _user_client(
        "cap-org@samaj.test", "Cap Org", RoleAssignment.Role.ORGANIZER, scope_festival_id=fest.id
    )
    anon = IntakeClient()

    # Raise caps to 3 sports / 2 cultural.
    patch_res = org_client.patch(
        f"/api/v1/festivals/{fest.slug}/",
        {"max_sports_per_person": 3, "max_cultural_per_person": 2},
        format="json",
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["max_sports_per_person"] == 3
    assert patch_res.json()["max_cultural_per_person"] == 2

    ok_3_2 = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Custom Limit User",
            "village_unit": "Unit C",
            "items": [
                {"category_id": str(env["sport_a_singles"].id)},
                {"category_id": str(env["sport_b_singles"].id)},
                {"category_id": str(env["sport_c_singles"].id)},
                {"category_id": str(env["cult_1_cat"].id)},
                {"category_id": str(env["cult_2_cat"].id)},
            ],
        },
        format="json",
    )
    assert ok_3_2.status_code == 201 and ok_3_2.json()["status"] == "AUTO_ADDED"

    # 4th sport still blocked under limit=3.
    blocked_4 = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Four Sport User",
            "items": [
                {"category_id": str(env["sport_a_singles"].id)},
                {"category_id": str(env["sport_b_singles"].id)},
                {"category_id": str(env["sport_c_singles"].id)},
                {"category_id": str(env["sport_d_singles"].id)},
            ],
        },
        format="json",
    )
    assert blocked_4.status_code == 400
    assert blocked_4.json()["limit"] == 3

    # Unlimited (null/null) allows all 4 sports + 2 cultural events.
    unlim = org_client.patch(
        f"/api/v1/festivals/{fest.slug}/",
        {"max_sports_per_person": None, "max_cultural_per_person": None},
        format="json",
    )
    assert unlim.status_code == 200
    assert unlim.json()["max_sports_per_person"] is None
    assert unlim.json()["max_cultural_per_person"] is None

    ok_all = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Unlimited User",
            "items": [
                {"category_id": str(env["sport_a_singles"].id)},
                {"category_id": str(env["sport_b_singles"].id)},
                {"category_id": str(env["sport_c_singles"].id)},
                {"category_id": str(env["sport_d_singles"].id)},
                {"category_id": str(env["cult_1_cat"].id)},
                {"category_id": str(env["cult_2_cat"].id)},
            ],
        },
        format="json",
    )
    assert ok_all.status_code == 201 and ok_all.json()["status"] == "AUTO_ADDED"


def test_bulk_excel_import_flags_entry_limit_exceeded_warning():
    env = _setup_multi_activity_event(max_sports=2, max_cultural=1)
    fest = env["festival"]
    mm_client, _ = _user_client(
        "mm-cap@samaj.test", "Member Manager", RoleAssignment.Role.MEMBER_MANAGER
    )

    existing = MemberProfile.objects.create(
        full_name="Sheet Existing",
        phone="+919876599901",
        is_guest_profile=True,
    )
    EventRegistration.objects.create(category=env["sport_a_singles"], member=existing)
    EventRegistration.objects.create(category=env["sport_b_singles"], member=existing)

    content = _xlsx_bytes(
        [
            ["Name", "Phone", "Entries"],
            ["Sheet Existing", "9876599901", "Activity Gamma - Open Solo"],
            [
                "Sheet New",
                "9876599902",
                "Activity Alpha - Open Solo, Activity Beta - Open Solo, Activity Gamma - Open Solo",
            ],
            ["Sheet Ok", "9876599903", "Activity Alpha - Open Solo, Activity Beta - Open Solo"],
        ]
    )
    res = mm_client.post(
        "/api/v1/admin/members/import/",
        {
            "file": SimpleUploadedFile("caps.xlsx", content),
            "mode": "preview",
            "on_match": "update",
            "festival": fest.slug,
        },
        format="multipart",
    )
    assert res.status_code == 200, res.content
    rows = {r["row"]: r for r in res.json()["rows"]}
    assert any(
        w.get("code") == "entry_limit_exceeded"
        and w.get("bucket") == "sports"
        and w.get("combined") == 3
        and w.get("limit") == 2
        for w in rows[2]["warnings"]
    )
    assert any(
        w.get("code") == "entry_limit_exceeded"
        and w.get("bucket") == "sports"
        and w.get("combined") == 3
        and w.get("limit") == 2
        for w in rows[3]["warnings"]
    )
    assert not any(w.get("code") == "entry_limit_exceeded" for w in rows[4]["warnings"])


def test_registration_state_lifecycle_rbac_audit_and_festival_sync():
    env = _setup_multi_activity_event(
        slug="lifecycle-meet",
        is_published=False,
        intake_open=False,
        status=Festival.Status.DRAFT,
    )
    fest = env["festival"]
    other_fest = Festival.objects.create(title="Other Meet", slug="other-meet", is_published=True)

    org_client, org_profile = _user_client(
        "life-org@samaj.test",
        "Lifecycle Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    cross_org_client, _ = _user_client(
        "cross-org@samaj.test",
        "Cross Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=other_fest.id,
    )
    scorer_client, _ = _user_client(
        "life-scorer@samaj.test",
        "Scorer",
        RoleAssignment.Role.SCORER,
        scope_festival_id=fest.id,
    )
    member_client, _ = _user_client("life-member@samaj.test", "Member", RoleAssignment.Role.MEMBER)

    # Seed waiting request and unpaired doubles entry.
    RegistrationRequest.objects.create(
        festival=fest,
        reference_code="REG-WAIT999",
        request_type=RegistrationRequest.RequestType.NEW,
        status=RegistrationRequest.Status.WAITING,
        full_name="Waiting Person",
        items=[{"category_id": str(env["sport_a_singles"].id)}],
    )
    unpaired = MemberProfile.objects.create(full_name="Needs Partner")
    EventRegistration.objects.create(
        category=env["sport_a_doubles"], member=unpaired, needs_partner=True
    )

    # Non-organizers rejected with 403; anonymous rejected with 401/403 (DRF session auth).
    assert IntakeClient().post(
        f"/api/v1/festivals/{fest.slug}/registration-state/", {"action": "open"}, format="json"
    ).status_code in (401, 403)
    for denied in (scorer_client, member_client, cross_org_client):
        r = denied.post(
            f"/api/v1/festivals/{fest.slug}/registration-state/", {"action": "open"}, format="json"
        )
        assert r.status_code == 403

    # Open from DRAFT with publish_if_draft=False keeps is_published=False.
    open_draft = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registration-state/",
        {"action": "open", "publish_if_draft": False},
        format="json",
    )
    assert open_draft.status_code == 200
    od = open_draft.json()
    assert od["status"] == Festival.Status.OPEN_FOR_REGISTRATION
    assert od["public_intake_open"] is True
    assert od["is_published"] is False
    assert od["waiting_requests_count"] == 1
    assert od["unpaired_doubles_count"] == 1

    # Open with publish_if_draft=True publishes draft.
    open_pub = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registration-state/",
        {"action": "open", "publish_if_draft": True},
        format="json",
    )
    assert open_pub.status_code == 200
    assert open_pub.json()["is_published"] is True
    assert HistoryEntry.objects.filter(
        actor=org_profile, action="festival.registration_opened"
    ).exists()

    # Close transition moves to REGISTRATION_CLOSED and stops public intake.
    close_res = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registration-state/",
        {"action": "close"},
        format="json",
    )
    assert close_res.status_code == 200
    cd = close_res.json()
    assert cd["status"] == Festival.Status.REGISTRATION_CLOSED
    assert cd["public_intake_open"] is False
    assert cd["waiting_requests_count"] == 1
    assert cd["unpaired_doubles_count"] == 1
    assert HistoryEntry.objects.filter(
        actor=org_profile, action="festival.registration_closed"
    ).exists()

    # FestivalSyncHandler offline push: authorized organizer succeeds; non-organizer rejected.
    fest.is_published = False
    fest.save(update_fields=["is_published"])
    fest.refresh_from_db()
    denied_sync = scorer_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "Festival",
                    "entity_id": str(fest.id),
                    "operation": "UPSERT",
                    "base_version": fest.version,
                    "payload": {"public_intake_open": True, "is_published": True},
                    "field_timestamps": {
                        "public_intake_open": "2026-12-20T12:00:00Z",
                        "is_published": "2026-12-20T12:00:00Z",
                    },
                }
            ]
        },
        format="json",
    )
    assert denied_sync.data["results"][0]["status"] == "REJECTED_FORBIDDEN"

    ok_sync = org_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "Festival",
                    "entity_id": str(fest.id),
                    "operation": "UPSERT",
                    "base_version": fest.version,
                    "payload": {
                        "status": Festival.Status.OPEN_FOR_REGISTRATION,
                        "public_intake_open": True,
                        "is_published": True,
                        "max_sports_per_person": 3,
                        "max_cultural_per_person": None,
                    },
                    "field_timestamps": {
                        "status": "2026-12-20T12:05:00Z",
                        "public_intake_open": "2026-12-20T12:05:00Z",
                        "is_published": "2026-12-20T12:05:00Z",
                        "max_sports_per_person": "2026-12-20T12:05:00Z",
                        "max_cultural_per_person": "2026-12-20T12:05:00Z",
                    },
                }
            ]
        },
        format="json",
    )
    assert ok_sync.data["results"][0]["status"] == "APPLIED"
    fest.refresh_from_db()
    assert fest.status == Festival.Status.OPEN_FOR_REGISTRATION
    assert fest.public_intake_open is True
    assert fest.is_published is True
    assert fest.max_sports_per_person == 3
    assert fest.max_cultural_per_person is None
    assert HistoryEntry.objects.filter(actor=org_profile, action="festival.sync_updated").exists()


def test_registrations_excel_export_privacy_staff_columns_and_rbac():
    env = _setup_multi_activity_event(slug="export-meet")
    fest = env["festival"]
    other_fest = Festival.objects.create(title="Other Exp", slug="other-exp", is_published=True)

    org_client, _ = _user_client(
        "exp-org@samaj.test",
        "Export Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    mm_client, _ = _user_client(
        "exp-mm@samaj.test", "Global MM", RoleAssignment.Role.MEMBER_MANAGER
    )
    scorer_client, _ = _user_client(
        "exp-sc@samaj.test", "Scorer", RoleAssignment.Role.SCORER, scope_festival_id=fest.id
    )
    judge_client, _ = _user_client(
        "exp-jg@samaj.test", "Judge", RoleAssignment.Role.JUDGE, scope_festival_id=fest.id
    )
    editor_client, _ = _user_client("exp-ed@samaj.test", "Editor", RoleAssignment.Role.EDITOR)
    member_client, _ = _user_client("exp-mb@samaj.test", "Member", RoleAssignment.Role.MEMBER)
    cross_org_client, _ = _user_client(
        "exp-co@samaj.test",
        "Cross Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=other_fest.id,
    )

    secret_guest = create_guest_profile(
        full_name="Export Solo",
        phone="+919876543219",
        gender=MemberProfile.Gender.MALE,
    )
    secret_guest.email = "hidden-export@example.com"
    secret_guest.date_of_birth = date(1992, 7, 21)
    secret_guest.father_or_spouse_name = "Secret Father Name"
    secret_guest.village_unit = "Visible Village"
    secret_guest.district = "Hidden District"
    secret_guest.address = "99 Hidden Street"
    secret_guest.approx_age = 34
    secret_guest.save(
        update_fields=[
            "email",
            "date_of_birth",
            "father_or_spouse_name",
            "village_unit",
            "district",
            "address",
            "approx_age",
        ]
    )
    EventRegistration.objects.create(
        category=env["sport_a_singles"],
        member=secret_guest,
        requested_partner_name="Hidden Partner Req",
        notes="Hidden Staff Note",
    )
    unpaired_guest = create_guest_profile(
        full_name="Looking Solo",
        phone="+919876543220",
    )
    unpaired_guest.village_unit = "Unit Two"
    unpaired_guest.save(update_fields=["village_unit"])
    EventRegistration.objects.create(
        category=env["sport_a_doubles"],
        member=unpaired_guest,
        needs_partner=True,
    )
    team = Team.objects.create(category=env["sport_a_doubles"], name="Pair Alpha")
    TeamMember.objects.create(team=team, member=secret_guest)
    TeamMember.objects.create(team=team, guest_name="Guest Partner")
    EventRegistration.objects.create(category=env["sport_a_doubles"], team=team)

    url = f"/api/v1/festivals/{fest.slug}/exports/registrations.xlsx"
    assert IntakeClient().get(url).status_code in (401, 403)
    for denied in (scorer_client, judge_client, member_client, editor_client, cross_org_client):
        assert denied.get(url).status_code == 403
        assert denied.get(f"{url}?mode=staff").status_code == 403

    # Global MEMBER_MANAGER is permitted.
    assert mm_client.get(f"{url}?mode=public").status_code == 200
    assert org_client.get(f"{url}?mode=bogus").status_code == 400

    # mode=public: expected headers, village_unit, Looking for a partner, ZERO secrets.
    pub_res = org_client.get(f"{url}?mode=public")
    assert pub_res.status_code == 200
    assert (
        pub_res["Content-Type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert f"{fest.slug}-registrations-public.xlsx" in pub_res["Content-Disposition"]
    pub_sheet = load_workbook(io.BytesIO(pub_res.content)).active
    pub_rows = list(pub_sheet.iter_rows(values_only=True))
    assert list(pub_rows[0]) == [
        "Game / Activity",
        "Play Format",
        "Group",
        "Age Tier",
        "Category",
        "Player Name",
        "Partner / Team",
        "Village / Unit",
        "Status",
        "Person No.",
        "Invoice",
    ]
    pub_flat = "\n".join(str(cell or "") for row in pub_rows for cell in row)
    assert "Export Solo" in pub_flat
    assert "Visible Village" in pub_flat
    assert "Looking for a partner" in pub_flat
    assert "Pair Alpha" in pub_flat
    assert "Notes" not in pub_rows[0]
    for secret in (
        "9876543219",
        "9876543220",
        "hidden-export@example.com",
        "99 Hidden Street",
        "1992-07-21",
        "34",
        "Secret Father Name",
        "Hidden District",
        "Hidden Partner Req",
        "Hidden Staff Note",
        secret_guest.claim_code,
    ):
        assert secret not in pub_flat

    # mode=staff: canonical 19 headers with Notes and both numbers, private values present.
    staff_res = org_client.get(f"{url}?mode=staff")
    assert staff_res.status_code == 200
    staff_sheet = load_workbook(io.BytesIO(staff_res.content)).active
    staff_rows = list(staff_sheet.iter_rows(values_only=True))
    assert list(staff_rows[0]) == [
        "Game / Activity",
        "Play Format",
        "Group",
        "Age Tier",
        "Category",
        "Player Name",
        "Partner / Team",
        "Village / Unit",
        "Status",
        "Gender",
        "Age",
        "Date of Birth",
        "Father's / Husband's Name",
        "Mobile No.",
        "District",
        "Email",
        "Notes",
        "Invoice No.",
        "Person No.",
    ]
    staff_flat = "\n".join(str(cell or "") for row in staff_rows for cell in row)
    for expected in (
        "Secret Father Name",
        "Hidden District",
        "1992-07-21",
        "34",
        "9876543219",
        "hidden-export@example.com",
        "Hidden Staff Note",
    ):
        assert expected in staff_flat

    # category_id filter restricts rows to one category.
    cat_res = org_client.get(f"{url}?mode=public&category_id={env['sport_a_singles'].id}")
    assert cat_res.status_code == 200
    cat_rows = list(load_workbook(io.BytesIO(cat_res.content)).active.iter_rows(values_only=True))
    assert len(cat_rows) == 2


def test_t050_and_t052_reactivation_cap_and_override_cap_rbac():
    env = _setup_multi_activity_event(slug="t050-meet", max_sports=2, max_cultural=1)
    fest = env["festival"]
    org_client, org_profile = _user_client(
        "t050-org@samaj.test",
        "Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    scorer_client, _ = _user_client(
        "t050-sc@samaj.test",
        "Scorer",
        RoleAssignment.Role.SCORER,
        scope_festival_id=fest.id,
    )
    mm_client, _ = _user_client(
        "t050-mm@samaj.test", "Member Mgr", RoleAssignment.Role.MEMBER_MANAGER
    )
    player = MemberProfile.objects.create(full_name="Cap Player")
    EventRegistration.objects.create(category=env["sport_a_singles"], member=player)
    EventRegistration.objects.create(category=env["sport_b_singles"], member=player)
    withdrawn_reg = EventRegistration.objects.create(
        category=env["sport_c_singles"],
        member=player,
        status=EventRegistration.Status.WITHDRAWN,
    )

    # T052: SCORER and MEMBER_MANAGER cannot pass override_cap=True on manual/pair/bulk/update.
    sport_d_dbl = EventCategory.objects.create(
        module=env["sport_d"], name="Pair", entry_type=EventCategory.EntryType.DOUBLES
    )
    partner = MemberProfile.objects.create(full_name="Partner Two")
    for client, expected_manual_status in ((scorer_client, 403), (mm_client, 403)):
        r_manual = client.post(
            f"/api/v1/categories/{env['sport_d_singles'].id}/registrations/",
            {"member_id": str(player.id), "override_cap": True},
            format="json",
        )
        assert r_manual.status_code == expected_manual_status
        if expected_manual_status == 403:
            assert r_manual.json()["code"] == "override_cap_forbidden"

        r_pair = client.post(
            f"/api/v1/categories/{sport_d_dbl.id}/pairs/",
            {
                "member_a_id": str(player.id),
                "member_b_id": str(partner.id),
                "override_cap": True,
            },
            format="json",
        )
        assert r_pair.status_code == 403
        assert r_pair.json()["code"] == "override_cap_forbidden"

        r_bulk = client.post(
            f"/api/v1/categories/{env['sport_e_singles'].id}/registrations/bulk/",
            {"member_ids": [str(player.id)], "override_cap": True},
            format="json",
        )
        assert r_bulk.status_code == 403
        assert r_bulk.json()["code"] == "override_cap_forbidden"

    # Scorer also cannot override on reactivation PATCH or sync push.
    r_patch_sc = scorer_client.patch(
        f"/api/v1/registrations/{withdrawn_reg.id}/",
        {"status": EventRegistration.Status.REGISTERED, "override_cap": True},
        format="json",
    )
    assert r_patch_sc.status_code == 403
    assert r_patch_sc.json()["code"] == "override_cap_forbidden"

    r_sync_sc = scorer_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "EventRegistration",
                    "entity_id": str(withdrawn_reg.id),
                    "operation": "UPSERT",
                    "base_version": withdrawn_reg.version,
                    "payload": {"status": "REGISTERED", "override_cap": True},
                    "field_timestamps": {"status": "2026-12-20T12:00:00Z"},
                }
            ]
        },
        format="json",
    )
    assert r_sync_sc.data["results"][0]["status"] == "REJECTED_FORBIDDEN"
    assert r_sync_sc.data["results"][0]["error_code"] == "override_cap_forbidden"

    # T050: Reactivation blocked with 409 entry_limit_exceeded without override_cap.
    r_react_409 = org_client.patch(
        f"/api/v1/registrations/{withdrawn_reg.id}/",
        {"status": EventRegistration.Status.REGISTERED},
        format="json",
    )
    assert r_react_409.status_code == 409
    assert r_react_409.json()["code"] == "entry_limit_exceeded"

    # Sync reactivation blocked without override_cap, allowed with Organizer override_cap + audit.
    r_sync_409 = org_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "EventRegistration",
                    "entity_id": str(withdrawn_reg.id),
                    "operation": "UPSERT",
                    "base_version": withdrawn_reg.version,
                    "payload": {"status": "REGISTERED"},
                    "field_timestamps": {"status": "2026-12-20T12:01:00Z"},
                }
            ]
        },
        format="json",
    )
    assert r_sync_409.data["results"][0]["status"] == "REJECTED_INVALID"
    assert r_sync_409.data["results"][0]["error_code"] == "entry_limit_exceeded"

    r_sync_ok = org_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "EventRegistration",
                    "entity_id": str(withdrawn_reg.id),
                    "operation": "UPSERT",
                    "base_version": withdrawn_reg.version,
                    "payload": {"status": "REGISTERED", "override_cap": True},
                    "field_timestamps": {"status": "2026-12-20T12:02:00Z"},
                }
            ]
        },
        format="json",
    )
    assert r_sync_ok.data["results"][0]["status"] == "APPLIED"
    assert HistoryEntry.objects.filter(
        actor=org_profile, action="registration.cap_overridden"
    ).exists()

    # HTTP reactivation with Organizer override_cap=True also succeeds and logs audit.
    withdrawn_d = EventRegistration.objects.create(
        category=env["sport_d_singles"],
        member=player,
        status=EventRegistration.Status.WITHDRAWN,
    )
    r_react_ok = org_client.patch(
        f"/api/v1/registrations/{withdrawn_d.id}/",
        {"status": EventRegistration.Status.CHECKED_IN, "override_cap": True},
        format="json",
    )
    assert r_react_ok.status_code == 200
    assert (
        HistoryEntry.objects.filter(actor=org_profile, action="registration.cap_overridden").count()
        == 2
    )


def test_t051_member_import_multirow_accumulation_and_waiting_check():
    env = _setup_multi_activity_event(slug="t051-meet", max_sports=2, max_cultural=1)
    fest = env["festival"]
    mm_client, _ = _user_client(
        "t051-mm@samaj.test", "Member Manager", RoleAssignment.Role.MEMBER_MANAGER
    )

    # Pending WAITING request fills 2 sports for unmatched participant "Waiting Sheet User".
    RegistrationRequest.objects.create(
        festival=fest,
        reference_code="REG-T051-1",
        request_type=RegistrationRequest.RequestType.ADD_EVENTS,
        status=RegistrationRequest.Status.WAITING,
        full_name="Waiting Sheet User",
        father_or_spouse_name="Ramesh Father",
        village_unit="Village A",
        phone="+919876588801",
        items=[
            {"category_id": str(env["sport_a_singles"].id)},
            {"category_id": str(env["sport_b_singles"].id)},
        ],
    )

    content = _xlsx_bytes(
        [
            ["Name", "Father", "Village", "Phone", "Entries"],
            # Multi-row accumulation for same brand-new participant across rows 2 & 3
            ["Multi Row Player", "Father X", "Unit X", "9876588802", "Activity Alpha - Open Solo"],
            [
                "Multi Row Player",
                "Father X",
                "Unit X",
                "9876588802",
                "Activity Beta - Open Solo, Activity Gamma - Open Solo",
            ],
            # Distinct namesake (different father & village & phone) stays isolated -> no warning
            ["Multi Row Player", "Father Y", "Unit Y", "9876588803", "Activity Gamma - Open Solo"],
            # Unmatched participant matching WAITING request (2 existing + 1 incoming = 3 > 2)
            [
                "Waiting Sheet User",
                "Ramesh Father",
                "Village A",
                "9876588801",
                "Activity Gamma - Open Solo",
            ],
        ]
    )
    res = mm_client.post(
        "/api/v1/admin/members/import/",
        {
            "file": SimpleUploadedFile("t051.xlsx", content),
            "mode": "preview",
            "on_match": "update",
            "festival": fest.slug,
        },
        format="multipart",
    )
    assert res.status_code == 200, res.content
    rows = {r["row"]: r for r in res.json()["rows"]}
    assert not any(w.get("code") == "entry_limit_exceeded" for w in rows[2]["warnings"])
    assert any(
        w.get("code") == "entry_limit_exceeded" and w.get("combined") == 3
        for w in rows[3]["warnings"]
    )
    assert not any(w.get("code") == "entry_limit_exceeded" for w in rows[4]["warnings"])
    assert any(
        w.get("code") == "entry_limit_exceeded" and w.get("combined") == 3
        for w in rows[5]["warnings"]
    )


def test_t060_and_t063_festival_patch_and_sync_lifecycle_alignment():
    env = _setup_multi_activity_event(
        slug="t060-meet",
        is_published=True,
        intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
    )
    fest = env["festival"]
    org_client, _ = _user_client(
        "t060-org@samaj.test",
        "Life Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )

    # T060: is_published=False closes intake and reverts OPEN -> DRAFT.
    unpub = org_client.patch(
        f"/api/v1/festivals/{fest.slug}/", {"is_published": False}, format="json"
    )
    assert unpub.status_code == 200
    assert unpub.json()["public_intake_open"] is False
    assert unpub.json()["status"] == Festival.Status.DRAFT

    # T063: close rejected on DRAFT festival with 409 invalid_registration_transition.
    close_draft = org_client.post(
        f"/api/v1/festivals/{fest.slug}/registration-state/", {"action": "close"}, format="json"
    )
    assert close_draft.status_code == 409
    assert close_draft.json()["code"] == "invalid_registration_transition"

    # T060: public_intake_open=True promotes DRAFT -> OPEN; status=COMPLETED closes intake.
    reopen = org_client.patch(
        f"/api/v1/festivals/{fest.slug}/",
        {"is_published": True, "public_intake_open": True},
        format="json",
    )
    assert reopen.status_code == 200
    assert reopen.json()["status"] == Festival.Status.OPEN_FOR_REGISTRATION

    finish = org_client.patch(
        f"/api/v1/festivals/{fest.slug}/",
        {"status": Festival.Status.COMPLETED},
        format="json",
    )
    assert finish.status_code == 200
    assert finish.json()["public_intake_open"] is False

    # T063: open rejected on COMPLETED and ARCHIVED via registration-state, PATCH & sync.
    for finished_status in (Festival.Status.COMPLETED, Festival.Status.ARCHIVED):
        fest.status = finished_status
        fest.public_intake_open = False
        fest.save(update_fields=["status", "public_intake_open"])
        fest.refresh_from_db()

        rs = org_client.post(
            f"/api/v1/festivals/{fest.slug}/registration-state/",
            {"action": "open"},
            format="json",
        )
        assert rs.status_code == 409
        assert rs.json()["code"] == "invalid_registration_transition"

        pt = org_client.patch(
            f"/api/v1/festivals/{fest.slug}/",
            {"public_intake_open": True},
            format="json",
        )
        assert pt.status_code == 400
        assert pt.json()["code"] == "invalid_registration_transition"

        sy = org_client.post(
            "/api/v1/sync/push/",
            {
                "mutations": [
                    {
                        "mutation_id": str(uuid.uuid4()),
                        "entity_type": "Festival",
                        "entity_id": str(fest.id),
                        "operation": "UPSERT",
                        "base_version": fest.version,
                        "payload": {"public_intake_open": True},
                        "field_timestamps": {"public_intake_open": "2026-12-20T12:00:00Z"},
                    }
                ]
            },
            format="json",
        )
        assert sy.data["results"][0]["status"] == "REJECTED_INVALID"
        assert sy.data["results"][0]["error_code"] == "invalid_registration_transition"

    # T063: Casual bucket guarded in FestivalSyncHandler & FestivalDetailView.patch.
    casual_fest = Festival.objects.create(
        title="Casual Bucket", slug="t063-casual", is_casual_bucket=True, is_published=True
    )
    global_org_client, _ = _user_client(
        "t063-gorg@samaj.test", "Global Org", RoleAssignment.Role.ORGANIZER
    )
    cas_patch = global_org_client.patch(
        f"/api/v1/festivals/{casual_fest.slug}/", {"public_intake_open": True}, format="json"
    )
    assert cas_patch.status_code == 400
    assert cas_patch.json()["code"] == "casual_bucket_forbidden"

    cas_sync = global_org_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "Festival",
                    "entity_id": str(casual_fest.id),
                    "operation": "UPSERT",
                    "base_version": casual_fest.version,
                    "payload": {"public_intake_open": True},
                    "field_timestamps": {"public_intake_open": "2026-12-20T12:01:00Z"},
                }
            ]
        },
        format="json",
    )
    assert cas_sync.data["results"][0]["status"] == "REJECTED_INVALID"
    assert cas_sync.data["results"][0]["error_code"] == "casual_bucket_forbidden"


def test_t061_enter_team_and_change_entry_squad_per_member_caps():
    from events.models import LastingTeam, LastingTeamPlayer, TeamGame
    from events.services.team_entries import change_entry_squad, enter_team
    from events.services.teams import TeamError

    env = _setup_multi_activity_event(slug="t061-meet", max_sports=2, max_cultural=1)
    fest = env["festival"]
    _, org_profile = _user_client(
        "t061-org@samaj.test",
        "Team Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    _, manager = _user_client("t061-mgr@samaj.test", "Team Mgr", RoleAssignment.Role.MEMBER)
    p1 = MemberProfile.objects.create(full_name="Squad One")
    p2 = MemberProfile.objects.create(full_name="Squad Two")
    p3 = MemberProfile.objects.create(full_name="Squad Capped")

    # Fill p3's 2 sports already.
    EventRegistration.objects.create(category=env["sport_a_singles"], member=p3)
    EventRegistration.objects.create(category=env["sport_b_singles"], member=p3)

    game = TeamGame.objects.create(name="Squad Game", playing=2, squad_max=3)
    lasting = LastingTeam.objects.create(name="Red Squad", slug="t061-red-squad", game=game)
    RoleAssignment.objects.create(
        member=manager, role=RoleAssignment.Role.TEAM_MANAGER, scope_team_id=lasting.id
    )
    LastingTeamPlayer.objects.create(team=lasting, member=p1)
    LastingTeamPlayer.objects.create(team=lasting, member=p2)
    LastingTeamPlayer.objects.create(team=lasting, member=p3)

    team_cat = EventCategory.objects.create(
        module=env["sport_c"],
        name="Team Open",
        entry_type=EventCategory.EntryType.TEAM,
        squad_min=1,
        squad_max=3,
    )

    # Entering capped p3 fails with entry_limit_exceeded.
    with pytest.raises(TeamError) as exc_info:
        enter_team(manager, team_cat, lasting, [p1.id, p3.id])
    assert exc_info.value.code == "entry_limit_exceeded"

    # Team manager cannot pass override_cap=True.
    with pytest.raises(TeamError) as exc_mgr:
        enter_team(manager, team_cat, lasting, [p1.id, p3.id], override_cap=True)
    assert exc_mgr.value.code == "forbidden"

    # Entering uncapped p1 + p2 succeeds.
    reg = enter_team(manager, team_cat, lasting, [p1.id, p2.id])

    # Swapping in capped p3 via change_entry_squad fails without override, succeeds for organizer.
    with pytest.raises(TeamError) as exc_swap:
        change_entry_squad(manager, reg, [{"member_id": p1.id}, {"member_id": p3.id}])
    assert exc_swap.value.code == "entry_limit_exceeded"

    reg = change_entry_squad(
        org_profile, reg, [{"member_id": p1.id}, {"member_id": p3.id}], override_cap=True
    )
    assert reg.team.members.filter(member=p3).exists()
    assert HistoryEntry.objects.filter(
        actor=org_profile, action="registration.cap_overridden"
    ).exists()

    # Casual bucket exempts squad cap check (even when participant already hit casual cap).
    casual_fest = Festival.objects.create(
        title="Casual Squad Fest",
        slug="t061-casual",
        is_casual_bucket=True,
        is_published=True,
        max_sports_per_person=1,
    )
    casual_mod_other = ActivityModule.objects.create(
        festival=casual_fest,
        name="Casual Other Sport",
        template_type=ActivityModule.TemplateType.SETS_POINTS,
    )
    casual_cat_other = EventCategory.objects.create(module=casual_mod_other, name="Other Solo")
    EventRegistration.objects.create(category=casual_cat_other, member=p3)

    casual_mod = ActivityModule.objects.create(
        festival=casual_fest,
        name="Casual Team Sport",
        template_type=ActivityModule.TemplateType.SETS_POINTS,
    )
    casual_cat = EventCategory.objects.create(
        module=casual_mod, name="Open Team", entry_type=EventCategory.EntryType.TEAM, squad_min=1
    )
    _, global_org = _user_client(
        "t061-gorg@samaj.test", "Global Org", RoleAssignment.Role.ORGANIZER
    )
    cas_reg = enter_team(global_org, casual_cat, lasting, [p3.id])
    assert cas_reg.team.members.filter(member=p3).exists()


def test_t091_member_manager_override_cap_forbidden_http_sync_and_service():
    from events.services import intake as intake_svc

    env = _setup_multi_activity_event(slug="t091-meet", max_sports=2, max_cultural=1)
    fest = env["festival"]
    org_client, org_profile = _user_client(
        "t091-org@samaj.test",
        "Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    mm_client, mm_profile = _user_client(
        "t091-mm@samaj.test", "Member Mgr", RoleAssignment.Role.MEMBER_MANAGER
    )

    capped = MemberProfile.objects.create(full_name="Capped Target")
    EventRegistration.objects.create(category=env["sport_a_singles"], member=capped)
    EventRegistration.objects.create(category=env["sport_b_singles"], member=capped)

    req_approve = RegistrationRequest.objects.create(
        festival=fest,
        reference_code="REG-T091-APP",
        request_type=RegistrationRequest.RequestType.NEW,
        status=RegistrationRequest.Status.WAITING,
        full_name="Approve Three",
        items=[
            {"category_id": str(env["sport_a_singles"].id)},
            {"category_id": str(env["sport_b_singles"].id)},
            {"category_id": str(env["sport_c_singles"].id)},
        ],
    )
    req_merge = RegistrationRequest.objects.create(
        festival=fest,
        reference_code="REG-T091-MRG",
        request_type=RegistrationRequest.RequestType.ADD_EVENTS,
        status=RegistrationRequest.Status.WAITING,
        full_name="Capped Target",
        items=[{"category_id": str(env["sport_c_singles"].id)}],
    )
    req_corr = RegistrationRequest.objects.create(
        festival=fest,
        reference_code="REG-T091-COR",
        request_type=RegistrationRequest.RequestType.CORRECTION,
        status=RegistrationRequest.Status.WAITING,
        full_name="Capped Target",
        items=[{"category_id": str(env["sport_c_singles"].id)}],
    )

    # HTTP endpoints reject MEMBER_MANAGER override_cap=True with 403 override_cap_forbidden.
    r_app = mm_client.post(
        f"/api/v1/requests/{req_approve.id}/approve/", {"override_cap": True}, format="json"
    )
    assert r_app.status_code == 403
    assert r_app.json()["code"] == "override_cap_forbidden"

    r_mrg = mm_client.post(
        f"/api/v1/requests/{req_merge.id}/merge/",
        {"target_member_id": str(capped.id), "add_items": True, "override_cap": True},
        format="json",
    )
    assert r_mrg.status_code == 403
    assert r_mrg.json()["code"] == "override_cap_forbidden"

    r_cor = mm_client.post(
        f"/api/v1/requests/{req_corr.id}/apply-correction/",
        {
            "target_member_id": str(capped.id),
            "add_category_ids": [str(env["sport_c_singles"].id)],
            "override_cap": True,
        },
        format="json",
    )
    assert r_cor.status_code == 403
    assert r_cor.json()["code"] == "override_cap_forbidden"

    # Sync push rejects MEMBER_MANAGER override_cap=True with REJECTED_FORBIDDEN.
    for req_obj, payload in (
        (req_approve, {"action": "approve", "override_cap": True}),
        (
            req_merge,
            {
                "action": "merge",
                "target_member_id": str(capped.id),
                "add_items": True,
                "override_cap": True,
            },
        ),
        (
            req_corr,
            {
                "action": "apply_correction",
                "target_member_id": str(capped.id),
                "add_category_ids": [str(env["sport_c_singles"].id)],
                "override_cap": True,
            },
        ),
    ):
        sync_res = mm_client.post(
            "/api/v1/sync/push/",
            {
                "mutations": [
                    {
                        "mutation_id": str(uuid.uuid4()),
                        "entity_type": "RegistrationRequest",
                        "entity_id": str(req_obj.id),
                        "operation": "UPSERT",
                        "base_version": req_obj.version,
                        "payload": payload,
                        "field_timestamps": {"status": "2026-12-21T10:00:00Z"},
                    }
                ]
            },
            format="json",
        )
        res_item = sync_res.data["results"][0]
        assert res_item["status"] == "REJECTED_FORBIDDEN", payload["action"]
        assert res_item["error_code"] == "override_cap_forbidden", payload["action"]

    # Service-layer calls enforce the same rule.
    with pytest.raises(intake_svc.IntakeError) as exc_app:
        intake_svc.approve_request(req_approve.id, actor=mm_profile, override_cap=True)
    assert exc_app.value.code == "override_cap_forbidden"
    assert exc_app.value.http_status == 403

    with pytest.raises(intake_svc.IntakeError) as exc_mrg:
        intake_svc.merge_request(
            req_merge.id, actor=mm_profile, target_member_id=capped.id, override_cap=True
        )
    assert exc_mrg.value.code == "override_cap_forbidden"
    assert exc_mrg.value.http_status == 403

    with pytest.raises(intake_svc.IntakeError) as exc_cor:
        intake_svc.apply_correction(
            req_corr.id,
            actor=mm_profile,
            target_member_id=capped.id,
            add_category_ids=[str(env["sport_c_singles"].id)],
            override_cap=True,
        )
    assert exc_cor.value.code == "override_cap_forbidden"
    assert exc_cor.value.http_status == 403

    # Organizer can still override.
    ok_res = org_client.post(
        f"/api/v1/requests/{req_approve.id}/approve/", {"override_cap": True}, format="json"
    )
    assert ok_res.status_code == 200, ok_res.content
    assert HistoryEntry.objects.filter(
        actor=org_profile, action="intake.approved", changes__override_cap=True
    ).exists()


def test_t095_non_staff_doubles_team_self_join_caps_directory_teammates():
    env = _setup_multi_activity_event(slug="t095-meet", max_sports=2, max_cultural=1)
    fest = env["festival"]
    fest.who_can_join = Festival.WhoCanJoin.MEMBERS
    fest.save(update_fields=["who_can_join"])

    mem_client, _ = _user_client("t095-mem@samaj.test", "Self Joiner", RoleAssignment.Role.MEMBER)
    capped_mate = MemberProfile.objects.create(full_name="Capped Mate", directory_opt_in=True)
    uncapped_mate = MemberProfile.objects.create(full_name="Uncapped Mate", directory_opt_in=True)
    EventRegistration.objects.create(category=env["sport_a_singles"], member=capped_mate)
    EventRegistration.objects.create(category=env["sport_b_singles"], member=capped_mate)

    sport_c_dbl = EventCategory.objects.create(
        module=env["sport_c"], name="Open Doubles", entry_type=EventCategory.EntryType.DOUBLES
    )
    sport_d_team = EventCategory.objects.create(
        module=env["sport_d"], name="Open Team", entry_type=EventCategory.EntryType.TEAM
    )

    # Non-staff DOUBLES self-join with capped directory teammate -> 409 even with override_cap=True.
    dbl_res = mem_client.post(
        f"/api/v1/categories/{sport_c_dbl.id}/registrations/",
        {
            "team_name": "Self Pair",
            "teammates": [{"member_id": str(capped_mate.id)}],
            "override_cap": True,
        },
        format="json",
    )
    assert dbl_res.status_code == 409, dbl_res.content
    assert dbl_res.json()["code"] == "entry_limit_exceeded"
    assert dbl_res.json()["member_id"] == str(capped_mate.id)
    assert not EventRegistration.objects.filter(category=sport_c_dbl).exists()

    # Non-staff TEAM self-join with capped directory teammate -> 409 entry_limit_exceeded.
    team_res = mem_client.post(
        f"/api/v1/categories/{sport_d_team.id}/registrations/",
        {
            "team_name": "Self Squad",
            "teammates": [
                {"member_id": str(uncapped_mate.id)},
                {"member_id": str(capped_mate.id)},
            ],
            "override_cap": True,
        },
        format="json",
    )
    assert team_res.status_code == 409, team_res.content
    assert team_res.json()["code"] == "entry_limit_exceeded"
    assert team_res.json()["member_id"] == str(capped_mate.id)
    assert not EventRegistration.objects.filter(category=sport_d_team).exists()

    # Uncapped directory teammate succeeds.
    ok_res = mem_client.post(
        f"/api/v1/categories/{sport_c_dbl.id}/registrations/",
        {
            "team_name": "Valid Pair",
            "teammates": [{"member_id": str(uncapped_mate.id)}],
        },
        format="json",
    )
    assert ok_res.status_code == 201, ok_res.content


def test_t096_registration_update_patch_teammates_caps_newly_added_members():
    env = _setup_multi_activity_event(slug="t096-meet", max_sports=2, max_cultural=1)
    fest = env["festival"]
    org_client, org_profile = _user_client(
        "t096-org@samaj.test",
        "Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    scorer_client, _ = _user_client(
        "t096-sc@samaj.test",
        "Scorer",
        RoleAssignment.Role.SCORER,
        scope_festival_id=fest.id,
    )
    p1 = MemberProfile.objects.create(full_name="Mate One")
    p2 = MemberProfile.objects.create(full_name="Mate Two")
    capped_p3 = MemberProfile.objects.create(full_name="Mate Capped")
    EventRegistration.objects.create(category=env["sport_a_singles"], member=capped_p3)
    EventRegistration.objects.create(category=env["sport_b_singles"], member=capped_p3)

    sport_c_dbl = EventCategory.objects.create(
        module=env["sport_c"], name="Open Doubles", entry_type=EventCategory.EntryType.DOUBLES
    )
    team = Team.objects.create(category=sport_c_dbl, name="Patch Pair")
    TeamMember.objects.create(team=team, member=p1)
    TeamMember.objects.create(team=team, member=p2)
    reg = EventRegistration.objects.create(category=sport_c_dbl, team=team)

    # Adding capped member without override -> 409 entry_limit_exceeded.
    blocked = org_client.patch(
        f"/api/v1/registrations/{reg.id}/",
        {"teammates": [{"member_id": str(p1.id)}, {"member_id": str(capped_p3.id)}]},
        format="json",
    )
    assert blocked.status_code == 409, blocked.content
    assert blocked.json()["code"] == "entry_limit_exceeded"
    assert blocked.json()["member_id"] == str(capped_p3.id)

    # Scorer cannot override.
    sc_denied = scorer_client.patch(
        f"/api/v1/registrations/{reg.id}/",
        {
            "teammates": [{"member_id": str(p1.id)}, {"member_id": str(capped_p3.id)}],
            "override_cap": True,
        },
        format="json",
    )
    assert sc_denied.status_code == 403
    assert sc_denied.json()["code"] == "override_cap_forbidden"

    # Organizer override succeeds and writes HistoryEntry.
    ok_res = org_client.patch(
        f"/api/v1/registrations/{reg.id}/",
        {
            "teammates": [{"member_id": str(p1.id)}, {"member_id": str(capped_p3.id)}],
            "override_cap": True,
        },
        format="json",
    )
    assert ok_res.status_code == 200, ok_res.content
    assert HistoryEntry.objects.filter(
        actor=org_profile, action="registration.cap_overridden"
    ).exists()

    # Re-patching keeping already-entered capped_p3 does NOT re-trigger cap check.
    noop_res = org_client.patch(
        f"/api/v1/registrations/{reg.id}/",
        {
            "status": EventRegistration.Status.CHECKED_IN,
            "teammates": [
                {"member_id": str(p1.id), "role_label": "Captain"},
                {"member_id": str(capped_p3.id), "role_label": "Player"},
            ],
        },
        format="json",
    )
    assert noop_res.status_code == 200, noop_res.content


def test_t097_matched_member_unlinked_waiting_requests_checked_in_member_import_and_caps():
    from events.services.caps import evaluate_member_combined_caps

    env = _setup_multi_activity_event(slug="t097-meet", max_sports=2, max_cultural=1)
    fest = env["festival"]
    mm_client, _ = _user_client(
        "t097-mm@samaj.test", "Member Manager", RoleAssignment.Role.MEMBER_MANAGER
    )

    existing = MemberProfile.objects.create(
        full_name="Matched Waiter",
        father_or_spouse_name="Mohan Father",
        village_unit="North Unit",
        phone="+919876577701",
        is_guest_profile=True,
    )
    EventRegistration.objects.create(category=env["sport_a_singles"], member=existing)

    # Unlinked WAITING request matching existing member adds 2nd sport.
    RegistrationRequest.objects.create(
        festival=fest,
        reference_code="REG-T097-MATCH",
        request_type=RegistrationRequest.RequestType.ADD_EVENTS,
        status=RegistrationRequest.Status.WAITING,
        matched_member=None,
        full_name="Matched Waiter",
        father_or_spouse_name="Mohan Father",
        village_unit="North Unit",
        phone="+919876577701",
        items=[{"category_id": str(env["sport_b_singles"].id)}],
    )
    # Unlinked WAITING request for a namesake (different father+village+phone) fills cultural.
    RegistrationRequest.objects.create(
        festival=fest,
        reference_code="REG-T097-NAME",
        request_type=RegistrationRequest.RequestType.NEW,
        status=RegistrationRequest.Status.WAITING,
        matched_member=None,
        full_name="Matched Waiter",
        father_or_spouse_name="Other Father",
        village_unit="South Unit",
        phone="+919876577799",
        items=[{"category_id": str(env["cult_1_cat"].id)}],
    )

    # caps.py sees unlinked WAITING row for existing member, ignores namesake.
    sport_cap = evaluate_member_combined_caps(fest, existing, [env["sport_c"]])
    assert sport_cap["ok"] is False
    assert sport_cap["violations"][0] == {
        "code": "entry_limit_exceeded",
        "bucket": "sports",
        "current": 2,
        "combined": 3,
        "limit": 2,
    }
    cult_cap = evaluate_member_combined_caps(fest, existing, [env["cult_2"]])
    assert cult_cap["ok"] is True

    # member_import.py also checks unlinked WAITING rows for matched rows while isolating namesakes.
    content = _xlsx_bytes(
        [
            ["Name", "Father Name", "Village", "Phone", "Entries"],
            [
                "Matched Waiter",
                "Mohan Father",
                "North Unit",
                "9876577701",
                "Activity Gamma - Open Solo, Stage Two - Open Item",
            ],
            [
                "Matched Waiter",
                "Third Father",
                "West Unit",
                "9876577755",
                "Activity Gamma - Open Solo, Stage Two - Open Item",
            ],
        ]
    )
    res = mm_client.post(
        "/api/v1/admin/members/import/",
        {
            "file": SimpleUploadedFile("t097.xlsx", content),
            "mode": "preview",
            "on_match": "update",
            "festival": fest.slug,
        },
        format="multipart",
    )
    assert res.status_code == 200, res.content
    rows = {r["row"]: r for r in res.json()["rows"]}
    assert any(
        w.get("code") == "entry_limit_exceeded"
        and w.get("bucket") == "sports"
        and w.get("combined") == 3
        and w.get("limit") == 2
        for w in rows[2]["warnings"]
    )
    assert not any(
        w.get("code") == "entry_limit_exceeded" and w.get("bucket") == "cultural"
        for w in rows[2]["warnings"]
    )
    assert not any(w.get("code") == "entry_limit_exceeded" for w in rows[3]["warnings"])


def test_t099_team_entry_and_squad_http_409_and_organizer_only_override_cap():
    from events.models import LastingTeam, LastingTeamPlayer, TeamGame

    env = _setup_multi_activity_event(slug="t099-meet", max_sports=2, max_cultural=1)
    fest = env["festival"]
    org_client, org_profile = _user_client(
        "t099-org@samaj.test",
        "Team Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    scorer_client, _ = _user_client(
        "t099-sc@samaj.test",
        "Scorer",
        RoleAssignment.Role.SCORER,
        scope_festival_id=fest.id,
    )
    mgr_client, manager = _user_client(
        "t099-mgr@samaj.test", "Team Mgr", RoleAssignment.Role.MEMBER
    )

    p1 = MemberProfile.objects.create(full_name="HTTP Squad One")
    p2 = MemberProfile.objects.create(full_name="HTTP Squad Two")
    p3 = MemberProfile.objects.create(full_name="HTTP Squad Capped")
    EventRegistration.objects.create(category=env["sport_a_singles"], member=p3)
    EventRegistration.objects.create(category=env["sport_b_singles"], member=p3)

    game = TeamGame.objects.create(name="HTTP Squad Game", playing=2, squad_max=3)
    lasting = LastingTeam.objects.create(name="Blue Squad", slug="t099-blue-squad", game=game)
    RoleAssignment.objects.create(
        member=manager, role=RoleAssignment.Role.TEAM_MANAGER, scope_team_id=lasting.id
    )
    LastingTeamPlayer.objects.create(team=lasting, member=p1)
    LastingTeamPlayer.objects.create(team=lasting, member=p2)
    LastingTeamPlayer.objects.create(team=lasting, member=p3)

    team_cat = EventCategory.objects.create(
        module=env["sport_c"],
        name="HTTP Team Open",
        entry_type=EventCategory.EntryType.TEAM,
        squad_min=1,
        squad_max=3,
    )
    entry_url = f"/api/v1/categories/{team_cat.id}/team-entry/"

    # TEAM_MANAGER blocked with HTTP 409 (not 400); override_cap -> 403 override_cap_forbidden.
    mgr_409 = mgr_client.post(
        entry_url,
        {"team_id": str(lasting.id), "member_ids": [str(p1.id), str(p3.id)]},
        format="json",
    )
    assert mgr_409.status_code == 409
    assert mgr_409.json()["code"] == "entry_limit_exceeded"

    for denied_client in (mgr_client, scorer_client):
        r_forbid = denied_client.post(
            entry_url,
            {
                "team_id": str(lasting.id),
                "member_ids": [str(p1.id), str(p3.id)],
                "override_cap": True,
            },
            format="json",
        )
        assert r_forbid.status_code == 403
        assert r_forbid.json()["code"] == "override_cap_forbidden"

    # Organizer blocked with 409 without override_cap; allowed with override_cap=True.
    org_409 = org_client.post(
        entry_url,
        {"team_id": str(lasting.id), "member_ids": [str(p1.id), str(p3.id)]},
        format="json",
    )
    assert org_409.status_code == 409
    assert org_409.json()["code"] == "entry_limit_exceeded"

    # Enter uncapped squad first, then verify squad PUT 409 / 403 / 200 override.
    enter_ok = mgr_client.post(
        entry_url,
        {"team_id": str(lasting.id), "member_ids": [str(p1.id), str(p2.id)]},
        format="json",
    )
    assert enter_ok.status_code == 201, enter_ok.content
    reg = EventRegistration.objects.get(category=team_cat, team__lasting_team=lasting)
    squad_url = f"/api/v1/registrations/{reg.id}/squad/"

    sq_409 = mgr_client.put(
        squad_url,
        {"players": [{"member_id": str(p1.id)}, {"member_id": str(p3.id)}]},
        format="json",
    )
    assert sq_409.status_code == 409
    assert sq_409.json()["code"] == "entry_limit_exceeded"

    sq_403 = mgr_client.put(
        squad_url,
        {"players": [{"member_id": str(p1.id)}, {"member_id": str(p3.id)}], "override_cap": True},
        format="json",
    )
    assert sq_403.status_code == 403
    assert sq_403.json()["code"] == "override_cap_forbidden"

    sq_200 = org_client.put(
        squad_url,
        {"players": [{"member_id": str(p1.id)}, {"member_id": str(p3.id)}], "override_cap": True},
        format="json",
    )
    assert sq_200.status_code == 200, sq_200.content
    assert HistoryEntry.objects.filter(
        actor=org_profile, action="registration.cap_overridden"
    ).exists()


def test_t100_completed_archived_blocks_public_intake_open_regardless_of_next_status():
    env = _setup_multi_activity_event(slug="t100-meet", is_published=True, intake_open=False)
    fest = env["festival"]
    org_client, _ = _user_client(
        "t100-org@samaj.test",
        "Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )

    for prev_status in (Festival.Status.COMPLETED, Festival.Status.ARCHIVED):
        for next_status in (
            Festival.Status.LIVE,
            Festival.Status.REGISTRATION_CLOSED,
            Festival.Status.DRAFT,
        ):
            fest.status = prev_status
            fest.public_intake_open = False
            fest.save(update_fields=["status", "public_intake_open"])
            fest.refresh_from_db()

            pt = org_client.patch(
                f"/api/v1/festivals/{fest.slug}/",
                {"status": next_status, "public_intake_open": True},
                format="json",
            )
            assert pt.status_code == 400, (prev_status, next_status, pt.content)
            assert pt.json()["code"] == "invalid_registration_transition"
            fest.refresh_from_db()
            assert fest.status == prev_status
            assert fest.public_intake_open is False

            sy = org_client.post(
                "/api/v1/sync/push/",
                {
                    "mutations": [
                        {
                            "mutation_id": str(uuid.uuid4()),
                            "entity_type": "Festival",
                            "entity_id": str(fest.id),
                            "operation": "UPSERT",
                            "base_version": fest.version,
                            "payload": {"status": next_status, "public_intake_open": True},
                            "field_timestamps": {
                                "status": "2026-12-21T10:00:00Z",
                                "public_intake_open": "2026-12-21T10:00:00Z",
                            },
                        }
                    ]
                },
                format="json",
            )
            item = sy.data["results"][0]
            assert item["status"] == "REJECTED_INVALID", (prev_status, next_status, item)
            assert item["error_code"] == "invalid_registration_transition"
            fest.refresh_from_db()
            assert fest.status == prev_status
            assert fest.public_intake_open is False
