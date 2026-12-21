"""Spec 026 tests: Participant Sheet, Edit Suggestions & Member Feedback."""

from __future__ import annotations

import datetime
from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment, User
from accounts.services.roles import assign_role
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    Draw,
    EventCategory,
    EventFeedbackNote,
    EventRegistration,
    Festival,
    Team,
    TeamMember,
)

FORBIDDEN_PUBLIC_ROW_KEYS = {
    "staff_fields",
    "staff_members",
    "gender",
    "age",
    "date_of_birth",
    "father_or_spouse_name",
    "phone",
    "district",
    "email",
    "notes",
    "requested_partner_name",
}

FORBIDDEN_FEEDBACK_PUBLIC_KEYS = {
    "phone",
    "email",
    "date_of_birth",
    "district",
    "father_or_spouse_name",
    "moderation_reason",
    "address",
}


def _assert_keys_absent(obj: Any, forbidden: set[str]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            assert k not in forbidden, f"Forbidden key '{k}' leaked in response!"
            _assert_keys_absent(v, forbidden)
    elif isinstance(obj, list):
        for item in obj:
            _assert_keys_absent(item, forbidden)


def _make_member(
    email: str,
    full_name: str,
    *,
    village: str = "Sagwara",
    phone: str = "+919876543210",
    dob: datetime.date | None = datetime.date(2000, 7, 7),
    gender: str = MemberProfile.Gender.MALE,
    father: str = "Father Name",
    district: str = "Dungarpur",
) -> tuple[User, MemberProfile]:
    user = User.objects.create_user(email=email)
    profile = MemberProfile.objects.create(
        user=user,
        full_name=full_name,
        village_unit=village,
        phone=phone,
        date_of_birth=dob,
        gender=gender,
        father_or_spouse_name=father,
        district=district,
        email=email,
    )
    return user, profile


@pytest.fixture(autouse=True)
def _clear_throttle_cache() -> None:
    cache.clear()


@pytest.fixture
def seed_festival() -> dict[str, Any]:
    org_user, org = _make_member("org@samaj.test", "Event Organizer", phone="+919000000001")
    other_org_user, other_org = _make_member(
        "other-org@samaj.test", "Other Org", phone="+919000000002"
    )
    admin_user, admin = _make_member("admin@samaj.test", "Global Admin", phone="+919000000003")
    mm_user, mm = _make_member("mm@samaj.test", "Member Manager", phone="+919000000004")
    scorer_user, scorer = _make_member("scorer@samaj.test", "Fest Scorer", phone="+919000000005")
    mod_scorer_user, mod_scorer = _make_member(
        "mod-scorer@samaj.test", "Badminton Scorer", phone="+919000000006"
    )
    member_user, member = _make_member(
        "member@samaj.test",
        "कन्दर्प जोशी",
        village="गरियता",
        phone="+919876500011",
        dob=datetime.date(2001, 7, 7),
        gender=MemberProfile.Gender.MALE,
        father="रमेश जोशी",
        district="डूंगरपुर",
    )
    p2_user, p2 = _make_member(
        "p2@samaj.test",
        "Ramesh Sharma",
        village="Sagwara",
        phone="+919876500022",
        dob=datetime.date(1998, 4, 12),
        gender=MemberProfile.Gender.MALE,
        father="Suresh Sharma",
        district="Dungarpur",
    )
    _, p3 = _make_member(
        "p3@samaj.test",
        "Anita Joshi",
        village="बांसवाड़ा",
        phone="+919876500033",
        dob=datetime.date(1999, 9, 1),
        gender=MemberProfile.Gender.FEMALE,
        father="Mohan Joshi",
        district="Banswara",
    )

    fest = Festival.objects.create(
        title="Annual Sports 2026",
        title_hi="वार्षिक खेल 2026",
        is_published=True,
        public_intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
        max_sports_per_person=2,
        max_cultural_per_person=1,
    )
    other_fest = Festival.objects.create(
        title="Other Fest 2026",
        is_published=True,
        public_intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
    )
    draft_fest = Festival.objects.create(
        title="Draft Fest 2026",
        is_published=False,
        status=Festival.Status.DRAFT,
    )

    assign_role(org, RoleAssignment.Role.ORGANIZER, scope_festival_id=fest.id)
    assign_role(other_org, RoleAssignment.Role.ORGANIZER, scope_festival_id=other_fest.id)
    assign_role(admin, RoleAssignment.Role.ADMIN)
    assign_role(mm, RoleAssignment.Role.MEMBER_MANAGER)
    assign_role(scorer, RoleAssignment.Role.SCORER, scope_festival_id=fest.id)

    mod_badminton = ActivityModule.objects.create(
        festival=fest,
        name="Badminton",
        name_hi="बैडमिंटन",
        slug="badminton",
        kind=ActivityModule.Kind.GAME,
    )
    assign_role(
        mod_scorer,
        RoleAssignment.Role.SCORER,
        scope_festival_id=fest.id,
        scope_module_id=mod_badminton.id,
    )
    mod_carrom = ActivityModule.objects.create(
        festival=fest,
        name="Carrom",
        name_hi="कैरम",
        slug="carrom",
        kind=ActivityModule.Kind.GAME,
    )
    mod_chess = ActivityModule.objects.create(
        festival=fest,
        name="Chess",
        name_hi="शतरंज",
        slug="chess",
        kind=ActivityModule.Kind.GAME,
    )

    cat_men_singles = EventCategory.objects.create(
        module=mod_badminton,
        name="Men Singles",
        name_hi="पुरुष एकल",
        entry_type=EventCategory.EntryType.SOLO,
        gender_filter=MemberProfile.Gender.MALE,
    )
    cat_open_singles = EventCategory.objects.create(
        module=mod_badminton,
        name="Open Singles",
        name_hi="ओपन एकल",
        entry_type=EventCategory.EntryType.SOLO,
    )
    cat_doubles = EventCategory.objects.create(
        module=mod_badminton,
        name="Men Doubles",
        name_hi="पुरुष युगल",
        entry_type=EventCategory.EntryType.DOUBLES,
        gender_filter=MemberProfile.Gender.MALE,
    )
    cat_carrom = EventCategory.objects.create(
        module=mod_carrom,
        name="Carrom Singles",
        entry_type=EventCategory.EntryType.SOLO,
    )
    cat_chess = EventCategory.objects.create(
        module=mod_chess,
        name="Chess Singles",
        entry_type=EventCategory.EntryType.SOLO,
    )
    cat_doubles_2 = EventCategory.objects.create(
        module=mod_carrom,
        name="Carrom Doubles",
        entry_type=EventCategory.EntryType.DOUBLES,
    )

    reg_solo = EventRegistration.objects.create(
        category=cat_men_singles,
        member=member,
        notes="VIP private staff note",
    )
    reg_unpaired = EventRegistration.objects.create(
        category=cat_doubles,
        member=p3,
        needs_partner=True,
        requested_partner_name="Secret Partner Request",
        notes="Needs female partner confirmation",
    )
    pair_team = Team.objects.create(
        category=cat_doubles,
        name="Kandarp & Ramesh",
        captain_member=member,
    )
    TeamMember.objects.create(team=pair_team, member=member)
    TeamMember.objects.create(team=pair_team, member=p2)
    reg_pair = EventRegistration.objects.create(
        category=cat_doubles,
        team=pair_team,
        notes="Paired confirmed",
    )

    return {
        "org_user": org_user,
        "org": org,
        "other_org_user": other_org_user,
        "admin_user": admin_user,
        "mm_user": mm_user,
        "scorer_user": scorer_user,
        "mod_scorer_user": mod_scorer_user,
        "member_user": member_user,
        "member": member,
        "p2_user": p2_user,
        "p2": p2,
        "p3": p3,
        "fest": fest,
        "other_fest": other_fest,
        "draft_fest": draft_fest,
        "mod_badminton": mod_badminton,
        "mod_carrom": mod_carrom,
        "mod_chess": mod_chess,
        "cat_men_singles": cat_men_singles,
        "cat_open_singles": cat_open_singles,
        "cat_doubles": cat_doubles,
        "cat_doubles_2": cat_doubles_2,
        "cat_carrom": cat_carrom,
        "cat_chess": cat_chess,
        "reg_solo": reg_solo,
        "reg_unpaired": reg_unpaired,
        "reg_pair": reg_pair,
        "pair_team": pair_team,
    }


@pytest.mark.django_db
def test_participant_sheet_privacy_rbac_and_filters(seed_festival: dict[str, Any]) -> None:
    fest = seed_festival["fest"]
    draft_fest = seed_festival["draft_fest"]
    url = f"/api/v1/festivals/{fest.slug}/participant-sheet/"

    anon = APIClient()
    # Draft festival hidden from anonymous callers
    assert anon.get(f"/api/v1/festivals/{draft_fest.slug}/participant-sheet/").status_code == 404

    # Public caller sees 9 public fields, zero PII
    res = anon.get(url)
    assert res.status_code == 200
    assert res.data["is_staff_view"] is False
    assert res.data["counts"]["total_rows"] == 3
    assert res.data["counts"]["looking_for_partner"] == 1
    _assert_keys_absent(res.data["rows"], FORBIDDEN_PUBLIC_ROW_KEYS)
    serialized = str(res.data)
    for secret in [
        "+919876500011",
        "VIP private staff note",
        "Secret Partner Request",
        "रमेश जोशी",
        "डूंगरपुर",
        "member@samaj.test",
    ]:
        assert secret not in serialized

    # Search oracle guard: public ?q= must NOT match private phone/notes
    assert anon.get(url, {"q": "9876500011"}).data["counts"]["total_rows"] == 0
    assert anon.get(url, {"q": "VIP private"}).data["counts"]["total_rows"] == 0
    # Devanagari name & village search works
    hi_res = anon.get(url, {"q": "कन्दर्प"})
    assert hi_res.data["counts"]["total_rows"] == 2  # solo + doubles pair
    village_res = anon.get(url, {"village": "बांसवाड़ा"})
    assert village_res.data["counts"]["total_rows"] == 1

    # Regular member also gets zero PII
    mem_client = APIClient()
    mem_client.force_authenticate(user=seed_festival["member_user"])
    m_res = mem_client.get(url)
    assert m_res.status_code == 200
    assert m_res.data["is_staff_view"] is False
    _assert_keys_absent(m_res.data["rows"], FORBIDDEN_PUBLIC_ROW_KEYS)

    # Cross-festival organizer gets zero PII on this festival
    cross_client = APIClient()
    cross_client.force_authenticate(user=seed_festival["other_org_user"])
    c_res = cross_client.get(url)
    assert c_res.status_code == 200
    assert c_res.data["is_staff_view"] is False
    _assert_keys_absent(c_res.data["rows"], FORBIDDEN_PUBLIC_ROW_KEYS)

    # Module-scoped scorer: no PII festival-wide, staff view ONLY when filtered to own module
    ms_client = APIClient()
    ms_client.force_authenticate(user=seed_festival["mod_scorer_user"])
    assert ms_client.get(url).data["is_staff_view"] is False
    ms_mod_res = ms_client.get(url, {"module": "badminton"})
    assert ms_mod_res.data["is_staff_view"] is True
    assert "staff_fields" in ms_mod_res.data["rows"][0]

    # Authorized festival organizer, global admin, member manager, festival scorer see 17 fields
    for key in ("org_user", "admin_user", "mm_user", "scorer_user"):
        sc = APIClient()
        sc.force_authenticate(user=seed_festival[key])
        s_res = sc.get(url)
        assert s_res.status_code == 200
        assert s_res.data["is_staff_view"] is True
        solo_row = next(
            r
            for r in s_res.data["rows"]
            if r["registration_id"] == str(seed_festival["reg_solo"].id)
        )
        assert solo_row["staff_fields"]["phone"] == "+919876500011"
        assert solo_row["staff_fields"]["father_or_spouse_name"] == "रमेश जोशी"
        assert solo_row["staff_fields"]["district"] == "डूंगरपुर"
        assert solo_row["staff_fields"]["notes"] == "VIP private staff note"
        assert solo_row["staff_fields"]["email"] == "member@samaj.test"
        assert solo_row["staff_fields"]["date_of_birth"] == "2001-07-07"
        assert isinstance(solo_row["staff_fields"]["age"], int)
        assert "staff_members" not in solo_row

        pair_row = next(
            r
            for r in s_res.data["rows"]
            if r["registration_id"] == str(seed_festival["reg_pair"].id)
        )
        assert len(pair_row["staff_members"]) == 2
        assert pair_row["staff_members"][0]["phone"] == "+919876500011"
        assert pair_row["staff_members"][1]["phone"] == "+919876500022"


@pytest.mark.django_db
def test_participant_sheet_query_count_batched(seed_festival: dict[str, Any]) -> None:
    cat = seed_festival["cat_open_singles"]
    for i in range(15):
        _, mp = _make_member(
            f"batch-{i}@samaj.test",
            f"Player {i}",
            village=f"Village {i % 3}",
            phone=f"+91987600{i:04d}",
        )
        EventRegistration.objects.create(category=cat, member=mp)

    client = APIClient()
    client.force_authenticate(user=seed_festival["org_user"])
    url = f"/api/v1/festivals/{seed_festival['fest'].slug}/participant-sheet/"
    with CaptureQueriesContext(connection) as ctx:
        res = client.get(url)
    assert res.status_code == 200
    assert res.data["counts"]["total_rows"] == 18
    # Batched query count must stay small & constant (well below row count)
    assert len(ctx) <= 15


@pytest.mark.django_db
def test_edit_suggestion_lifecycle_locks_caps_and_audit(seed_festival: dict[str, Any]) -> None:
    fest = seed_festival["fest"]
    reg_solo = seed_festival["reg_solo"]
    reg_pair = seed_festival["reg_pair"]
    member = seed_festival["member"]
    cat_men = seed_festival["cat_men_singles"]
    cat_open = seed_festival["cat_open_singles"]
    cat_doubles = seed_festival["cat_doubles"]
    cat_carrom = seed_festival["cat_carrom"]
    cat_chess = seed_festival["cat_chess"]

    submit_url = f"/api/v1/festivals/{fest.slug}/edit-suggestions/"
    sheet_url = f"/api/v1/festivals/{fest.slug}/participant-sheet/"

    anon = APIClient()
    # Unpublished festival returns 404
    assert (
        anon.post(
            f"/api/v1/festivals/{seed_festival['draft_fest'].slug}/edit-suggestions/",
            {"registration_id": str(reg_solo.id), "reason_note": "Fix"},
            format="json",
        ).status_code
        == 404
    )

    # Validation checks
    bad_key = anon.post(
        submit_url,
        {"registration_id": str(reg_solo.id), "proposed_changes": {"is_admin": True}},
        format="json",
    )
    assert bad_key.status_code == 400
    assert bad_key.data["code"] == "invalid_proposed_changes"

    empty_res = anon.post(
        submit_url,
        {"registration_id": str(reg_solo.id), "proposed_changes": {"full_name": "  "}},
        format="json",
    )
    assert empty_res.status_code == 400
    assert empty_res.data["code"] == "empty_suggestion"

    bad_phone = anon.post(
        submit_url,
        {"registration_id": str(reg_solo.id), "proposed_changes": {"phone": "123"}},
        format="json",
    )
    assert bad_phone.status_code == 400
    assert bad_phone.data["code"] == "invalid_phone"

    bad_dob = anon.post(
        submit_url,
        {"registration_id": str(reg_solo.id), "proposed_changes": {"date_of_birth": "1850-01-01"}},
        format="json",
    )
    assert bad_dob.status_code == 400
    assert bad_dob.data["code"] == "invalid_date_of_birth"

    bad_age = anon.post(
        submit_url,
        {"registration_id": str(reg_solo.id), "proposed_changes": {"approx_age": 121}},
        format="json",
    )
    assert bad_age.status_code == 400
    assert bad_age.data["code"] == "invalid_approx_age"

    bad_entry_type = anon.post(
        submit_url,
        {
            "registration_id": str(reg_solo.id),
            "proposed_changes": {"category_id": str(cat_doubles.id)},
        },
        format="json",
    )
    assert bad_entry_type.status_code == 400
    assert bad_entry_type.data["code"] == "incompatible_entry_type"

    # Multi-member Doubles row requires target_member_id for member-level edits
    missing_target = anon.post(
        submit_url,
        {"registration_id": str(reg_pair.id), "proposed_changes": {"full_name": "New Name"}},
        format="json",
    )
    assert missing_target.status_code == 400
    assert missing_target.data["code"] == "target_member_required"

    # Duplicate target check
    EventRegistration.objects.create(category=cat_carrom, member=member)
    dup_res = anon.post(
        submit_url,
        {
            "registration_id": str(reg_solo.id),
            "proposed_changes": {"category_id": str(cat_carrom.id)},
        },
        format="json",
    )
    assert dup_res.status_code == 409
    assert dup_res.data["code"] == "already_registered_in_target"

    # Valid public + blind private suggestion by anonymous visitor
    old_member_ver = member.version
    old_reg_ver = reg_solo.version
    ok_res = anon.post(
        submit_url,
        {
            "registration_id": str(reg_solo.id),
            "proposed_changes": {
                "full_name": "कंदर्प जोशी",
                "village_unit": "आनंदपुरी",
                "category_id": str(cat_open.id),
                "phone": "9876543219",
                "date_of_birth": "2012-01-15",
                "gender": "MALE",
                "father_or_spouse_name": "रामेश्वर जोशी",
                "district": "बांसवाड़ा",
            },
            "reason_note": "Spelling & DOB fix",
            "submitter_name": "Uncle",
            "submitter_phone": "9829012345",
        },
        format="json",
    )
    assert ok_res.status_code == 201
    assert ok_res.data["reference_code"].startswith("EDT-")
    assert "9876543219" not in str(ok_res.data)
    assert "9829012345" not in str(ok_res.data)
    suggestion_id = ok_res.data["id"]

    # Live list stays untouched while pending, and pending_edits_count increments
    sheet_after_submit = anon.get(sheet_url).data
    row_after = next(
        r for r in sheet_after_submit["rows"] if r["registration_id"] == str(reg_solo.id)
    )
    assert row_after["player_name"] == "कन्दर्प जोशी"
    assert row_after["pending_edits_count"] == 1

    # RBAC on review inbox: anon 401/403 (DRF session auth), member 403, cross-org 403, org & mm 200
    assert anon.get(submit_url).status_code in (401, 403)
    mem_client = APIClient()
    mem_client.force_authenticate(user=seed_festival["member_user"])
    assert mem_client.get(submit_url).status_code == 403
    cross_client = APIClient()
    cross_client.force_authenticate(user=seed_festival["other_org_user"])
    assert cross_client.get(submit_url).status_code == 403

    org_client = APIClient()
    org_client.force_authenticate(user=seed_festival["org_user"])
    inbox = org_client.get(submit_url)
    assert inbox.status_code == 200
    assert inbox.data["counts"]["pending"] == 1
    item = inbox.data["results"][0]
    assert item["submitter_phone"] == "+919829012345"
    assert item["current_live_values"]["phone"] == "+919876500011"
    assert item["target_category_name"] == "Open Singles"

    # Global MEMBER_MANAGER cannot pass override_cap=True
    mm_client = APIClient()
    mm_client.force_authenticate(user=seed_festival["mm_user"])
    deny_override = mm_client.post(
        f"/api/v1/edit-suggestions/{suggestion_id}/approve/",
        {"override_cap": True},
        format="json",
    )
    assert deny_override.status_code == 403
    assert deny_override.data["code"] == "override_cap_forbidden"

    # Approve as Organizer: atomically updates MemberProfile (recalc age_group!) + EventRegistration
    approve_res = org_client.post(
        f"/api/v1/edit-suggestions/{suggestion_id}/approve/",
        {"review_note": "Verified with coordinator"},
        format="json",
    )
    assert approve_res.status_code == 200
    assert approve_res.data["status"] == "APPROVED"

    member.refresh_from_db()
    reg_solo.refresh_from_db()
    assert member.full_name == "कंदर्प जोशी"
    assert member.village_unit == "आनंदपुरी"
    assert member.phone == "+919876543219"
    assert member.date_of_birth == datetime.date(2012, 1, 15)
    assert member.age_group == MemberProfile.AgeGroup.UNDER_16
    assert member.father_or_spouse_name == "रामेश्वर जोशी"
    assert member.district == "बांसवाड़ा"
    assert member.version == old_member_ver + 1
    assert "date_of_birth" in member.field_updated_at
    assert "age_group" in member.field_updated_at

    assert reg_solo.category_id == cat_open.id
    assert reg_solo.version == old_reg_ver + 1
    assert "category_id" in reg_solo.field_updated_at

    # HistoryEntry audit recorded with private fields masked as "changed"
    entry = HistoryEntry.objects.filter(
        action="event.edit_suggestion.approved", target_id=suggestion_id
    ).first()
    assert entry is not None
    assert entry.changes["member"]["phone"] == "changed"
    assert entry.changes["member"]["date_of_birth"] == "changed"
    assert "+919876543219" not in str(entry.changes)

    # Double approve fails 409 already_reviewed
    assert (
        org_client.post(f"/api/v1/edit-suggestions/{suggestion_id}/approve/", format="json").data[
            "code"
        ]
        == "already_reviewed"
    )

    # Reject suggestion leaves live list untouched + writes HistoryEntry
    rej_sub = anon.post(
        submit_url,
        {"registration_id": str(reg_solo.id), "proposed_changes": {"withdraw": True}},
        format="json",
    )
    assert rej_sub.status_code == 201
    rej_res = org_client.post(
        f"/api/v1/edit-suggestions/{rej_sub.data['id']}/reject/",
        {"review_note": "Duplicate"},
        format="json",
    )
    assert rej_res.status_code == 200
    assert rej_res.data["status"] == "REJECTED"
    reg_solo.refresh_from_db()
    assert reg_solo.status == EventRegistration.Status.REGISTERED
    assert HistoryEntry.objects.filter(
        action="event.edit_suggestion.rejected", target_id=rej_sub.data["id"]
    ).exists()

    # Category move on Doubles updates Team.category too
    team_move_sub = anon.post(
        submit_url,
        {
            "registration_id": str(reg_pair.id),
            "proposed_changes": {
                "category_id": str(seed_festival["cat_doubles_2"].id),
                "partner_name": "New Partner Note",
            },
        },
        format="json",
    )
    assert team_move_sub.status_code == 201
    # Moving reg_pair into Carrom Doubles keeps member within Carrom (no duplicate in target cat).
    assert (
        org_client.post(
            f"/api/v1/edit-suggestions/{team_move_sub.data['id']}/approve/", format="json"
        ).status_code
        == 200
    )
    reg_pair.refresh_from_db()
    seed_festival["pair_team"].refresh_from_db()
    assert reg_pair.category_id == seed_festival["cat_doubles_2"].id
    assert seed_festival["pair_team"].category_id == seed_festival["cat_doubles_2"].id
    assert "Requested partner change: New Partner Note" in reg_pair.notes

    # Withdraw suggestion removes entry from active sheet
    wd_sub = anon.post(
        submit_url,
        {"registration_id": str(reg_solo.id), "proposed_changes": {"withdraw": True}},
        format="json",
    )
    assert (
        org_client.post(
            f"/api/v1/edit-suggestions/{wd_sub.data['id']}/approve/", format="json"
        ).status_code
        == 200
    )
    reg_solo.refresh_from_db()
    assert reg_solo.status == EventRegistration.Status.WITHDRAWN

    # Lock enforcement: locked draw blocks submit AND approve with 409 category_locked_for_draw
    reg_unpaired = seed_festival["reg_unpaired"]
    pending_before_lock = anon.post(
        submit_url,
        {
            "registration_id": str(reg_unpaired.id),
            "proposed_changes": {"partner_name": "Sunita Joshi"},
        },
        format="json",
    )
    assert pending_before_lock.status_code == 201

    Draw.objects.create(category=cat_doubles, kind="KNOCKOUT", state=Draw.State.LOCKED)
    locked_submit = anon.post(
        submit_url,
        {"registration_id": str(reg_unpaired.id), "reason_note": "Too late"},
        format="json",
    )
    assert locked_submit.status_code == 409
    assert locked_submit.data["code"] == "category_locked_for_draw"

    locked_approve = org_client.post(
        f"/api/v1/edit-suggestions/{pending_before_lock.data['id']}/approve/", format="json"
    )
    assert locked_approve.status_code == 409
    assert locked_approve.data["code"] == "category_locked_for_draw"

    # LIVE/COMPLETED module also locks edit suggestions
    reg_chess = EventRegistration.objects.create(category=cat_chess, member=seed_festival["p3"])
    chess_mod = seed_festival["mod_chess"]
    chess_mod.live_status = ActivityModule.LiveStatus.LIVE
    chess_mod.save(update_fields=["live_status"])
    live_locked = anon.post(
        submit_url,
        {"registration_id": str(reg_chess.id), "reason_note": "Live game"},
        format="json",
    )
    assert live_locked.status_code == 409
    assert live_locked.data["code"] == "category_locked_for_draw"

    # Unpaired category target move into locked category is blocked
    reg_men_p2 = EventRegistration.objects.create(category=cat_men, member=seed_festival["p2"])
    Draw.objects.create(category=cat_open, kind="KNOCKOUT", state=Draw.State.LOCKED)
    locked_target = anon.post(
        submit_url,
        {
            "registration_id": str(reg_men_p2.id),
            "proposed_changes": {"category_id": str(cat_open.id)},
        },
        format="json",
    )
    assert locked_target.status_code == 409
    assert locked_target.data["code"] == "category_locked_for_draw"


@pytest.mark.django_db
def test_edit_suggestion_cap_check_on_move_and_rate_limit(seed_festival: dict[str, Any]) -> None:
    fest = seed_festival["fest"]
    fest.max_sports_per_person = 1
    fest.save(update_fields=["max_sports_per_person"])

    _, solo_m = _make_member("cap@samaj.test", "Cap Player", phone="+919876111111")
    reg_badm = EventRegistration.objects.create(
        category=seed_festival["cat_men_singles"], member=solo_m
    )
    # Moving from Badminton to Carrom keeps distinct sports count at 1 -> ALLOWED!
    anon = APIClient()
    org_client = APIClient()
    org_client.force_authenticate(user=seed_festival["org_user"])
    submit_url = f"/api/v1/festivals/{fest.slug}/edit-suggestions/"

    move_ok = anon.post(
        submit_url,
        {
            "registration_id": str(reg_badm.id),
            "proposed_changes": {"category_id": str(seed_festival["cat_carrom"].id)},
        },
        format="json",
    )
    assert move_ok.status_code == 201
    assert (
        org_client.post(
            f"/api/v1/edit-suggestions/{move_ok.data['id']}/approve/", format="json"
        ).status_code
        == 200
    )

    # Adding another sport so solo_m occupies 2 sports (via direct registration), then moving
    # to Chess leaves 2 sports (still > max_sports_per_person=1) -> 409 unless override_cap=True!
    EventRegistration.objects.create(category=seed_festival["cat_men_singles"], member=solo_m)
    move_cap = anon.post(
        submit_url,
        {
            "registration_id": str(reg_badm.id),
            "proposed_changes": {"category_id": str(seed_festival["cat_chess"].id)},
        },
        format="json",
    )
    assert move_cap.status_code == 201
    cap_denied = org_client.post(
        f"/api/v1/edit-suggestions/{move_cap.data['id']}/approve/", format="json"
    )
    assert cap_denied.status_code == 409
    assert cap_denied.data["code"] == "entry_limit_exceeded"
    cap_overridden = org_client.post(
        f"/api/v1/edit-suggestions/{move_cap.data['id']}/approve/",
        {"override_cap": True},
        format="json",
    )
    assert cap_overridden.status_code == 200

    # Rate limit: 20/hour
    cache.clear()
    for i in range(20):
        r = anon.post(
            submit_url,
            {"registration_id": str(reg_badm.id), "reason_note": f"Check {i}"},
            format="json",
        )
        assert r.status_code == 201
    throttled = anon.post(
        submit_url,
        {"registration_id": str(reg_badm.id), "reason_note": "Over limit"},
        format="json",
    )
    assert throttled.status_code == 429


@pytest.mark.django_db
def test_feedback_board_crud_privacy_moderation_and_rate_limit(
    seed_festival: dict[str, Any],
) -> None:
    fest = seed_festival["fest"]
    draft_fest = seed_festival["draft_fest"]
    mod_badm = seed_festival["mod_badminton"]
    url = f"/api/v1/festivals/{fest.slug}/feedback/"

    anon = APIClient()
    # Draft festival returns 404
    assert anon.get(f"/api/v1/festivals/{draft_fest.slug}/feedback/").status_code == 404
    # Anonymous POST blocked with 401/403 (DRF session auth)
    anon_post = anon.post(url, {"topic": "IMPROVEMENT", "body": "Add water station"}, format="json")
    assert anon_post.status_code in (401, 403)

    member_client = APIClient()
    member_client.force_authenticate(user=seed_festival["member_user"])
    p2_client = APIClient()
    p2_client.force_authenticate(user=seed_festival["p2_user"])
    org_client = APIClient()
    org_client.force_authenticate(user=seed_festival["org_user"])
    cross_org_client = APIClient()
    cross_org_client.force_authenticate(user=seed_festival["other_org_user"])

    # Short body rejected
    assert (
        member_client.post(url, {"topic": "IMPROVEMENT", "body": "hi"}, format="json").status_code
        == 400
    )

    # Create note in Hindi/English
    created = member_client.post(
        url,
        {
            "module_id": str(mod_badm.id),
            "topic": "IMPROVEMENT",
            "body": "कृपया कोर्ट 2 के पास पीने का पानी रखें।",
        },
        format="json",
    )
    assert created.status_code == 201
    note_id = created.data["id"]
    assert created.data["author_name"] == "कन्दर्प जोशी"
    assert created.data["author_village_unit"] == "गरियता"
    assert created.data["is_mine"] is True
    _assert_keys_absent(created.data, FORBIDDEN_FEEDBACK_PUBLIC_KEYS)

    # Public GET reads note with zero PII
    pub_list = anon.get(url)
    assert pub_list.status_code == 200
    assert pub_list.data["can_post"] is False
    assert pub_list.data["can_moderate"] is False
    assert pub_list.data["counts"]["total"] == 1
    assert pub_list.data["counts"]["improvement"] == 1
    _assert_keys_absent(pub_list.data["results"], FORBIDDEN_FEEDBACK_PUBLIC_KEYS)
    assert "+919876500011" not in str(pub_list.data)
    assert "member@samaj.test" not in str(pub_list.data)

    # Author edit works; another member & even organizer get 403 on PATCH/DELETE
    assert (
        p2_client.patch(
            f"/api/v1/feedback/{note_id}/", {"body": "Hijacked edit"}, format="json"
        ).status_code
        == 403
    )
    assert (
        org_client.patch(
            f"/api/v1/feedback/{note_id}/", {"body": "Org edit"}, format="json"
        ).status_code
        == 403
    )
    assert p2_client.delete(f"/api/v1/feedback/{note_id}/").status_code == 403
    edited = member_client.patch(
        f"/api/v1/feedback/{note_id}/",
        {"body": "कृपया कोर्ट 1 और 2 के पास पीने का पानी रखें।", "topic": "QUESTION"},
        format="json",
    )
    assert edited.status_code == 200
    assert edited.data["topic"] == "QUESTION"
    assert edited.data["edited_at"] is not None

    # Reply & moderation require can_manage_festival
    assert (
        member_client.post(
            f"/api/v1/feedback/{note_id}/reply/", {"organizer_reply": "Sure"}, format="json"
        ).status_code
        == 403
    )
    assert (
        cross_org_client.post(
            f"/api/v1/feedback/{note_id}/reply/", {"organizer_reply": "Sure"}, format="json"
        ).status_code
        == 403
    )
    assert (
        cross_org_client.post(
            f"/api/v1/feedback/{note_id}/moderate/",
            {"status": "HIDDEN", "reason": "Wrong fest"},
            format="json",
        ).status_code
        == 403
    )

    replied = org_client.post(
        f"/api/v1/feedback/{note_id}/reply/",
        {"organizer_reply": "Arranged near Court 1 and 2."},
        format="json",
    )
    assert replied.status_code == 200
    assert replied.data["organizer_reply"] == "Arranged near Court 1 and 2."
    assert replied.data["replied_by_name"] == "Event Organizer"
    assert HistoryEntry.objects.filter(action="event.feedback.replied", target_id=note_id).exists()

    # Hide note: invisible to public & members even with include_hidden=1
    moderated = org_client.post(
        f"/api/v1/feedback/{note_id}/moderate/",
        {"status": "HIDDEN", "reason": "Off-topic test"},
        format="json",
    )
    assert moderated.status_code == 200
    assert moderated.data["status"] == "HIDDEN"
    assert moderated.data["moderation_reason"] == "Off-topic test"
    assert HistoryEntry.objects.filter(
        action="event.feedback.moderated", target_id=note_id
    ).exists()

    assert anon.get(url, {"include_hidden": "1"}).data["counts"]["total"] == 0
    assert member_client.get(url, {"include_hidden": "1"}).data["counts"]["total"] == 0
    org_hidden = org_client.get(url, {"include_hidden": "1"})
    assert org_hidden.data["counts"]["total"] == 1
    assert org_hidden.data["results"][0]["moderation_reason"] == "Off-topic test"

    # Author delete works cleanly
    assert member_client.delete(f"/api/v1/feedback/{note_id}/").status_code == 204
    assert not EventFeedbackNote.objects.filter(pk=note_id).exists()

    # Rate limit: 15/hour on POST /feedback/
    cache.clear()
    for i in range(15):
        r = p2_client.post(
            url,
            {"topic": "APPRECIATION", "body": f"Great event note #{i}"},
            format="json",
        )
        assert r.status_code == 201
    assert (
        p2_client.post(
            url,
            {"topic": "APPRECIATION", "body": "One note too many"},
            format="json",
        ).status_code
        == 429
    )


@pytest.mark.django_db
def test_edit_suggestion_phase8_convergence_edge_cases(seed_festival: dict[str, Any]) -> None:
    fest = seed_festival["fest"]
    other_fest = seed_festival["other_fest"]
    cat_men = seed_festival["cat_men_singles"]
    cat_doubles = seed_festival["cat_doubles"]
    cat_chess = seed_festival["cat_chess"]
    mod_chess = seed_festival["mod_chess"]
    member = seed_festival["member"]
    reg_solo = seed_festival["reg_solo"]

    submit_url = f"/api/v1/festivals/{fest.slug}/edit-suggestions/"
    anon = APIClient()
    org_client = APIClient()
    org_client.force_authenticate(user=seed_festival["org_user"])
    member_client = APIClient()
    member_client.force_authenticate(user=seed_festival["member_user"])
    scorer_client = APIClient()
    scorer_client.force_authenticate(user=seed_festival["scorer_user"])

    # SCORER denied edit-suggestions GET review inbox
    assert scorer_client.get(submit_url).status_code == 403

    # Cross-festival registration_id (404) & cross-festival category_id (400)
    other_mod = ActivityModule.objects.create(festival=other_fest, name="Kabaddi", slug="kabaddi")
    other_cat = EventCategory.objects.create(
        module=other_mod, name="Open", entry_type=EventCategory.EntryType.SOLO
    )
    other_reg = EventRegistration.objects.create(category=other_cat, member=seed_festival["p3"])
    assert (
        anon.post(
            submit_url,
            {"registration_id": str(other_reg.id), "reason_note": "Cross fest reg"},
            format="json",
        ).status_code
        == 404
    )
    cross_cat = anon.post(
        submit_url,
        {
            "registration_id": str(reg_solo.id),
            "proposed_changes": {"category_id": str(other_cat.id)},
        },
        format="json",
    )
    assert cross_cat.status_code == 400
    assert cross_cat.data["code"] == "category_not_found"

    # approx_age=0, DOB < 1 yr, invalid gender rejected
    assert (
        anon.post(
            submit_url,
            {"registration_id": str(reg_solo.id), "proposed_changes": {"approx_age": 0}},
            format="json",
        ).data["code"]
        == "invalid_approx_age"
    )
    infant_dob = (datetime.date.today() - datetime.timedelta(days=100)).isoformat()
    assert (
        anon.post(
            submit_url,
            {
                "registration_id": str(reg_solo.id),
                "proposed_changes": {"date_of_birth": infant_dob},
            },
            format="json",
        ).data["code"]
        == "invalid_date_of_birth"
    )
    assert (
        anon.post(
            submit_url,
            {"registration_id": str(reg_solo.id), "proposed_changes": {"gender": "ALIEN"}},
            format="json",
        ).data["code"]
        == "invalid_gender"
    )

    # T037: Guest-only Doubles/Team row rejects member-field edits on submit (400)
    guest_team = Team.objects.create(category=cat_doubles, name="Guest A & Guest B")
    TeamMember.objects.create(team=guest_team, guest_name="Guest A")
    TeamMember.objects.create(team=guest_team, guest_name="Guest B")
    guest_reg = EventRegistration.objects.create(category=cat_doubles, team=guest_team)
    guest_edit = anon.post(
        submit_url,
        {"registration_id": str(guest_reg.id), "proposed_changes": {"full_name": "Guest Alpha"}},
        format="json",
    )
    assert guest_edit.status_code == 400
    assert guest_edit.data["code"] == "member_not_editable"

    # T032: list_festival_edit_suggestions returns player_name & submitted_by_member_name
    note_only = member_client.post(
        submit_url,
        {"registration_id": str(reg_solo.id), "reason_note": "Just double-checking spelling"},
        format="json",
    )
    assert note_only.status_code == 201
    inbox = org_client.get(submit_url)
    assert inbox.status_code == 200
    note_item = next(r for r in inbox.data["results"] if r["id"] == note_only.data["id"])
    assert note_item["player_name"] == member.full_name
    assert note_item["activity_name"] == "Badminton"
    assert note_item["submitted_by_member_name"] == member.full_name

    # T044: reason_note-only approval does NOT bump reg.version
    old_reg_ver = reg_solo.version
    assert (
        org_client.post(
            f"/api/v1/edit-suggestions/{note_only.data['id']}/approve/", format="json"
        ).status_code
        == 200
    )
    reg_solo.refresh_from_db()
    assert reg_solo.version == old_reg_ver

    # T043 + T045: approx_age/father/district/gender approval bumps member.version & masks History
    old_member_ver = member.version
    priv_edit = anon.post(
        submit_url,
        {
            "registration_id": str(reg_solo.id),
            "proposed_changes": {
                "approx_age": 26,
                "father_or_spouse_name": "New Father",
                "district": "New District",
                "gender": "OTHER",
            },
        },
        format="json",
    )
    assert priv_edit.status_code == 201
    assert (
        org_client.post(
            f"/api/v1/edit-suggestions/{priv_edit.data['id']}/approve/", format="json"
        ).status_code
        == 200
    )
    member.refresh_from_db()
    assert member.approx_age == 26
    assert member.version == old_member_ver + 1
    hist = HistoryEntry.objects.get(
        action="event.edit_suggestion.approved", target_id=priv_edit.data["id"]
    )
    assert hist.changes["member"]["approx_age"] == "changed"
    assert hist.changes["member"]["father_or_spouse_name"] == "changed"
    assert hist.changes["member"]["district"] == "changed"
    assert hist.changes["member"]["gender"] == "changed"
    for secret in ("New Father", "New District", "OTHER"):
        assert secret not in str(hist.changes)

    # T044: solo DOUBLES (needs_partner=False) approving partner_name sets needs_partner=True
    _, p4 = _make_member("p4-dbl@samaj.test", "Solo Doubles Player", phone="+919876500044")
    solo_dbl_reg = EventRegistration.objects.create(
        category=cat_doubles, member=p4, needs_partner=False
    )
    dbl_partner_sub = anon.post(
        submit_url,
        {
            "registration_id": str(solo_dbl_reg.id),
            "proposed_changes": {"partner_name": "Partner Candidate"},
        },
        format="json",
    )
    assert dbl_partner_sub.status_code == 201
    assert (
        org_client.post(
            f"/api/v1/edit-suggestions/{dbl_partner_sub.data['id']}/approve/", format="json"
        ).status_code
        == 200
    )
    solo_dbl_reg.refresh_from_db()
    assert solo_dbl_reg.needs_partner is True
    assert solo_dbl_reg.requested_partner_name == "Partner Candidate"

    # T042: full_name rename on paired Doubles updates auto-derived team.name, leaves club name
    _, pa = _make_member("pa-pair@samaj.test", "Old Alpha", phone="+919876500051")
    _, pb = _make_member("pb-pair@samaj.test", "Beta Two", phone="+919876500052")
    auto_team = Team.objects.create(category=cat_doubles, name="Old Alpha & Beta Two")
    TeamMember.objects.create(team=auto_team, member=pa)
    TeamMember.objects.create(team=auto_team, member=pb)
    auto_reg = EventRegistration.objects.create(category=cat_doubles, team=auto_team)
    rename_sub = anon.post(
        submit_url,
        {
            "registration_id": str(auto_reg.id),
            "target_member_id": str(pa.id),
            "proposed_changes": {"full_name": "New Alpha"},
        },
        format="json",
    )
    assert rename_sub.status_code == 201
    assert (
        org_client.post(
            f"/api/v1/edit-suggestions/{rename_sub.data['id']}/approve/", format="json"
        ).status_code
        == 200
    )
    auto_team.refresh_from_db()
    assert auto_team.name == "New Alpha & Beta Two"

    # T037: target_member deleted (SET_NULL) before approve -> 409 target_member_missing
    _, doomed = _make_member("doomed@samaj.test", "Doomed Player", phone="+919876500053")
    doomed_team = Team.objects.create(category=cat_doubles, name="Club Eagles")
    TeamMember.objects.create(team=doomed_team, member=doomed, guest_name="Doomed Guest")
    TeamMember.objects.create(team=doomed_team, guest_name="Still Guest")
    doomed_reg = EventRegistration.objects.create(category=cat_doubles, team=doomed_team)
    doomed_sub = anon.post(
        submit_url,
        {
            "registration_id": str(doomed_reg.id),
            "target_member_id": str(doomed.id),
            "proposed_changes": {"full_name": "Renamed"},
        },
        format="json",
    )
    assert doomed_sub.status_code == 201
    doomed.delete()
    doomed_approve = org_client.post(
        f"/api/v1/edit-suggestions/{doomed_sub.data['id']}/approve/", format="json"
    )
    assert doomed_approve.status_code == 409
    assert doomed_approve.data["code"] == "target_member_missing"

    # T042: WITHDRAWN reg -> 404 on submit, 409 registration_not_active on approve
    _, wd_member = _make_member("wd@samaj.test", "Withdraw Test", phone="+919876500054")
    wd_reg = EventRegistration.objects.create(category=cat_men, member=wd_member)
    wd_pending = anon.post(
        submit_url,
        {"registration_id": str(wd_reg.id), "proposed_changes": {"village_unit": "New Village"}},
        format="json",
    )
    assert wd_pending.status_code == 201
    wd_reg.status = EventRegistration.Status.WITHDRAWN
    wd_reg.save(update_fields=["status"])
    assert (
        anon.post(
            submit_url,
            {"registration_id": str(wd_reg.id), "reason_note": "Already withdrawn"},
            format="json",
        ).status_code
        == 404
    )
    wd_approve = org_client.post(
        f"/api/v1/edit-suggestions/{wd_pending.data['id']}/approve/", format="json"
    )
    assert wd_approve.status_code == 409
    assert wd_approve.data["code"] == "registration_not_active"

    # COMPLETED module locks both submit & approve
    chess_reg = EventRegistration.objects.create(category=cat_chess, member=seed_festival["p3"])
    chess_sub = anon.post(
        submit_url,
        {"registration_id": str(chess_reg.id), "reason_note": "Before completion"},
        format="json",
    )
    assert chess_sub.status_code == 201
    mod_chess.live_status = ActivityModule.LiveStatus.COMPLETED
    mod_chess.save(update_fields=["live_status"])
    assert (
        anon.post(
            submit_url,
            {"registration_id": str(chess_reg.id), "reason_note": "After completion"},
            format="json",
        ).status_code
        == 409
    )
    assert (
        org_client.post(
            f"/api/v1/edit-suggestions/{chess_sub.data['id']}/approve/", format="json"
        ).status_code
        == 409
    )


@pytest.mark.django_db
def test_feedback_phase8_convergence_edge_cases(seed_festival: dict[str, Any]) -> None:
    fest = seed_festival["fest"]
    mod_badm = seed_festival["mod_badminton"]
    mod_carrom = seed_festival["mod_carrom"]
    url = f"/api/v1/festivals/{fest.slug}/feedback/"

    member_client = APIClient()
    member_client.force_authenticate(user=seed_festival["member_user"])
    org_client = APIClient()
    org_client.force_authenticate(user=seed_festival["org_user"])
    scorer_client = APIClient()
    scorer_client.force_authenticate(user=seed_festival["scorer_user"])

    # body > 1000 rejected
    assert (
        member_client.post(
            url, {"topic": "IMPROVEMENT", "body": "a" * 1001}, format="json"
        ).status_code
        == 400
    )

    n1 = member_client.post(
        url,
        {"module_id": str(mod_badm.id), "topic": "IMPROVEMENT", "body": "Badminton idea"},
        format="json",
    )
    n2 = member_client.post(
        url,
        {"module_id": str(mod_carrom.id), "topic": "QUESTION", "body": "Carrom question?"},
        format="json",
    )
    assert n1.status_code == 201 and n2.status_code == 201

    # ?module= and ?topic= filtering + invalid ?topic= 400
    assert member_client.get(url, {"module": "badminton"}).data["counts"]["total"] == 1
    assert member_client.get(url, {"module": str(mod_carrom.id)}).data["counts"]["total"] == 1
    topic_res = member_client.get(url, {"topic": "QUESTION"})
    assert len(topic_res.data["results"]) == 1
    assert topic_res.data["results"][0]["id"] == n2.data["id"]
    assert member_client.get(url, {"topic": "UNKNOWN"}).status_code == 400

    # Empty {} PATCH does NOT set edited_at
    empty_patch = member_client.patch(f"/api/v1/feedback/{n1.data['id']}/", {}, format="json")
    assert empty_patch.status_code == 200
    assert empty_patch.data["edited_at"] is None

    # Reply & clear reply
    replied = org_client.post(
        f"/api/v1/feedback/{n1.data['id']}/reply/",
        {"organizer_reply": "Thanks!"},
        format="json",
    )
    assert replied.status_code == 200 and replied.data["organizer_reply"] == "Thanks!"
    cleared = org_client.post(
        f"/api/v1/feedback/{n1.data['id']}/reply/",
        {"organizer_reply": "   "},
        format="json",
    )
    assert cleared.status_code == 200
    assert cleared.data["organizer_reply"] == ""
    assert cleared.data["replied_at"] is None

    # SCORER denied reply, moderate, and include_hidden
    assert (
        scorer_client.post(
            f"/api/v1/feedback/{n1.data['id']}/reply/", {"organizer_reply": "Nope"}, format="json"
        ).status_code
        == 403
    )
    assert (
        scorer_client.post(
            f"/api/v1/feedback/{n1.data['id']}/moderate/",
            {"status": "HIDDEN", "reason": "Nope"},
            format="json",
        ).status_code
        == 403
    )

    # Hide -> SCORER cannot see via include_hidden -> Restore VISIBLE
    assert (
        org_client.post(
            f"/api/v1/feedback/{n1.data['id']}/moderate/",
            {"status": "HIDDEN", "reason": "Temp hide"},
            format="json",
        ).status_code
        == 200
    )
    assert scorer_client.get(url, {"include_hidden": "1"}).data["counts"]["total"] == 1
    restored = org_client.post(
        f"/api/v1/feedback/{n1.data['id']}/moderate/",
        {"status": "VISIBLE", "reason": "Restored"},
        format="json",
    )
    assert restored.status_code == 200
    assert restored.data["status"] == "VISIBLE"
    assert member_client.get(url).data["counts"]["total"] == 2
