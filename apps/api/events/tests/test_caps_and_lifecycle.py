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
    client = APIClient()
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

    res = APIClient().get(f"/api/v1/festivals/{fest.slug}/intake/options/")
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
    anon = APIClient()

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
    anon = APIClient()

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
    anon = APIClient()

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
    anon = APIClient()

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
    assert APIClient().post(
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
    assert APIClient().get(url).status_code in (401, 403)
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
        "Activity",
        "Group",
        "Display Name",
        "Village / Unit",
        "Entry Type",
        "Partner / Team",
        "Status",
    ]
    pub_flat = "\n".join(str(cell or "") for row in pub_rows for cell in row)
    assert "Export Solo" in pub_flat
    assert "Visible Village" in pub_flat
    assert "Looking for a partner" in pub_flat
    assert "Pair Alpha" in pub_flat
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
        secret_guest.claim_code,
    ):
        assert secret not in pub_flat

    # mode=staff: includes staff-only headers and values.
    staff_res = org_client.get(f"{url}?mode=staff")
    assert staff_res.status_code == 200
    staff_sheet = load_workbook(io.BytesIO(staff_res.content)).active
    staff_rows = list(staff_sheet.iter_rows(values_only=True))
    assert "Father's / Husband's Name" in staff_rows[0]
    assert "District" in staff_rows[0]
    assert "Date of Birth" in staff_rows[0]
    assert "Approx Age" in staff_rows[0]
    assert "Phone" in staff_rows[0]
    assert "Email" in staff_rows[0]
    assert "Requested Partner" in staff_rows[0]
    staff_flat = "\n".join(str(cell or "") for row in staff_rows for cell in row)
    for expected in (
        "Secret Father Name",
        "Hidden District",
        "1992-07-21",
        "9876543219",
        "hidden-export@example.com",
        "Hidden Partner Req",
    ):
        assert expected in staff_flat

    # category_id filter restricts rows to one category.
    cat_res = org_client.get(f"{url}?mode=public&category_id={env['sport_a_singles'].id}")
    assert cat_res.status_code == 200
    cat_rows = list(load_workbook(io.BytesIO(cat_res.content)).active.iter_rows(values_only=True))
    assert len(cat_rows) == 2
