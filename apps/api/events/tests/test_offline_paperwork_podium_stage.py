"""Spec 030 (Phases 1-2, T009): foundational models, guest merge & paperwork pack tests."""

from __future__ import annotations

import datetime
import io
import json
import tempfile
import uuid
from typing import Any

import pytest
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment, User
from accounts.services.guests import merge_guest_into_profile
from accounts.services.roles import assign_role
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    CategoryPodium,
    DirectPodiumHeat,
    Draw,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    PaymentReceipt,
    PaymentReceiptTarget,
    PerformanceEntry,
    Team,
    TeamMember,
)
from events.permissions import can_print_paperwork_module, get_printable_module_ids
from events.services.winners import clear_quick_podium
from sync_engine.models import SyncConflict

pytestmark = pytest.mark.django_db

FORBIDDEN_PII_KEYS = frozenset(
    {
        "phone",
        "email",
        "address",
        "date_of_birth",
        "approx_age",
        "father_or_spouse_name",
        "district",
        "verification_note",
        "review_note",
        "notes",
        "remarks",
        "custom_intake_responses",
        "submitter_phone",
        "transaction_note",
        "amount_text",
        "void_reason",
        "payment_status",
        "verified_amount",
    }
)


def _make_member(
    email: str,
    full_name: str,
    *,
    full_name_hi: str = "",
    village: str = "Village North",
    village_hi: str = "गांव उत्तर",
    phone: str = "+919800000001",
    dob: datetime.date | None = datetime.date(1996, 4, 12),
    approx_age: int | None = None,
    father_or_spouse_name: str = "Guardian Private Name",
    district: str = "Private District",
    address: str = "123 Private Lane",
    gender: str = MemberProfile.Gender.MALE,
) -> tuple[User, MemberProfile]:
    user = User.objects.create_user(email=email)
    profile = MemberProfile.objects.create(
        user=user,
        full_name=full_name,
        full_name_hi=full_name_hi,
        village_unit=village,
        village_unit_hi=village_hi,
        phone=phone,
        email=email,
        date_of_birth=dob,
        approx_age=approx_age,
        father_or_spouse_name=father_or_spouse_name,
        district=district,
        address=address,
        gender=gender,
    )
    return user, profile


def _make_guest(
    full_name: str,
    *,
    full_name_hi: str = "",
    village: str = "Village East",
    village_hi: str = "गांव पूर्व",
    phone: str = "+919800009991",
) -> MemberProfile:
    return MemberProfile.objects.create(
        user=None,
        full_name=full_name,
        full_name_hi=full_name_hi,
        village_unit=village,
        village_unit_hi=village_hi,
        phone=phone,
        is_guest_profile=True,
    )


def _client_for(user: User | None) -> APIClient:
    client = APIClient()
    if user is not None:
        client.force_authenticate(user=user)
    return client


def _make_image(name: str = "slip.jpg") -> SimpleUploadedFile:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=(40, 100, 160)).save(buf, format="JPEG", quality=85)
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


def _collect_keys(obj: Any, found: set[str] | None = None) -> set[str]:
    if found is None:
        found = set()
    if isinstance(obj, dict):
        for key, value in obj.items():
            found.add(str(key))
            _collect_keys(value, found)
    elif isinstance(obj, list):
        for item in obj:
            _collect_keys(item, found)
    return found


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    cache.clear()


@pytest.fixture(autouse=True)
def _isolated_media() -> Any:
    with tempfile.TemporaryDirectory() as media_dir, override_settings(MEDIA_ROOT=media_dir):
        yield media_dir


@pytest.fixture
def env() -> dict[str, Any]:
    admin_user, admin = _make_member("s30-admin@example.test", "Site Admin", phone="+919300000001")
    assign_role(admin, RoleAssignment.Role.ADMIN)

    org_user, org = _make_member("s30-org@example.test", "Event Organizer", phone="+919300000002")
    mm_user, mm = _make_member("s30-mm@example.test", "Member Manager", phone="+919300000003")
    assign_role(mm, RoleAssignment.Role.MEMBER_MANAGER)

    scorer_user, scorer = _make_member(
        "s30-scorer@example.test", "Scoped Scorer", phone="+919300000004"
    )
    judge_user, judge = _make_member(
        "s30-judge@example.test", "Scoped Judge", phone="+919300000005"
    )
    plain_user, plain = _make_member(
        "s30-member@example.test", "Plain Member", phone="+919300000006"
    )

    festival = Festival.objects.create(
        title="Annual Meet 2026",
        title_hi="वार्षिक मिलन 2026",
        slug="annual-meet-2026",
        start_date=datetime.date(2026, 12, 28),
        end_date=datetime.date(2026, 12, 29),
        venue="Central Ground",
        venue_hi="केंद्रीय मैदान",
        is_published=True,
        status=Festival.Status.LIVE,
    )
    other_festival = Festival.objects.create(
        title="Second Meet 2026",
        title_hi="द्वितीय मिलन 2026",
        slug="second-meet-2026",
        start_date=datetime.date(2026, 12, 30),
        end_date=datetime.date(2026, 12, 31),
        venue="West Hall",
        venue_hi="पश्चिम सभागार",
        is_published=True,
        status=Festival.Status.DRAFT,
    )
    other_mod = ActivityModule.objects.create(
        festival=other_festival,
        name="Other Festival Activity",
        name_hi="अन्य गतिविधि",
        slug="other-activity",
        kind=ActivityModule.Kind.GAME,
        template_type=ActivityModule.TemplateType.SETS_POINTS,
    )
    other_cat = EventCategory.objects.create(
        module=other_mod,
        name="Other Group",
        name_hi="अन्य समूह",
        entry_type=EventCategory.EntryType.SOLO,
        format=EventCategory.Format.KNOCKOUT,
    )

    # Module A: SETS_POINTS / KNOCKOUT (Scorer assigned here)
    mod_a = ActivityModule.objects.create(
        festival=festival,
        name="Activity Alpha",
        name_hi="गतिविधि अल्फा",
        slug="activity-alpha",
        kind=ActivityModule.Kind.GAME,
        template_type=ActivityModule.TemplateType.SETS_POINTS,
        template_config={"best_of": 3, "points_to_win": 21},
        display_order=1,
    )
    cat_a = EventCategory.objects.create(
        module=mod_a,
        name="Alpha Open",
        name_hi="अल्फा ओपन",
        entry_type=EventCategory.EntryType.SOLO,
        format=EventCategory.Format.KNOCKOUT,
    )

    # Module B: WIN_DRAW_LOSS / ROUND_ROBIN (unassigned to scorer & judge)
    mod_b = ActivityModule.objects.create(
        festival=festival,
        name="Activity Beta",
        name_hi="गतिविधि बीटा",
        slug="activity-beta",
        kind=ActivityModule.Kind.GAME,
        template_type=ActivityModule.TemplateType.WIN_DRAW_LOSS,
        template_config={"win_points": 3, "draw_points": 1},
        display_order=2,
    )
    cat_b = EventCategory.objects.create(
        module=mod_b,
        name="Beta League",
        name_hi="बीटा लीग",
        entry_type=EventCategory.EntryType.TEAM,
        format=EventCategory.Format.ROUND_ROBIN,
    )

    # Module C: JUDGE_RUBRIC (Judge assigned here)
    mod_c = ActivityModule.objects.create(
        festival=festival,
        name="Activity Gamma",
        name_hi="गतिविधि गामा",
        slug="activity-gamma",
        kind=ActivityModule.Kind.CULTURAL,
        template_type=ActivityModule.TemplateType.JUDGE_RUBRIC,
        template_config={
            "criteria": [
                {"key": "clarity", "label": "Clarity", "label_hi": "स्पष्टता", "max_score": 10},
                {"key": "stage", "label": "Presence", "label_hi": "उपस्थिति", "max_score": 10},
            ]
        },
        display_order=3,
    )
    cat_c = EventCategory.objects.create(
        module=mod_c,
        name="Gamma Stage",
        name_hi="गामा मंच",
        entry_type=EventCategory.EntryType.SOLO,
        format=EventCategory.Format.MANUAL,
        calling_queue_locked=True,
        calling_queue_locked_at=timezone.now(),
        calling_session_starts_at=datetime.datetime(2026, 12, 28, 18, 30, tzinfo=datetime.UTC),
        calling_slot_duration_minutes=5,
        calling_stage_label="Main Stage",
        calling_stage_label_hi="मुख्य मंच",
    )

    # Module D: CRICKET_INNINGS template (team format)
    mod_d = ActivityModule.objects.create(
        festival=festival,
        name="Activity Delta",
        name_hi="गतिविधि डेल्टा",
        slug="activity-delta",
        kind=ActivityModule.Kind.GAME,
        template_type=ActivityModule.TemplateType.CRICKET_INNINGS,
        template_config={"overs": 10},
        display_order=4,
    )
    cat_d = EventCategory.objects.create(
        module=mod_d,
        name="Delta Open",
        name_hi="डेल्टा ओपन",
        entry_type=EventCategory.EntryType.TEAM,
        format=EventCategory.Format.KNOCKOUT,
    )

    # Module E: PARTICIPATION showcase (stage calling sheet)
    mod_e = ActivityModule.objects.create(
        festival=festival,
        name="Activity Epsilon",
        name_hi="गतिविधि एप्सिलॉन",
        slug="activity-epsilon",
        kind=ActivityModule.Kind.CULTURAL,
        template_type=ActivityModule.TemplateType.PARTICIPATION,
        display_order=5,
    )
    cat_e = EventCategory.objects.create(
        module=mod_e,
        name="Epsilon Showcase",
        name_hi="एप्सिलॉन प्रदर्शनी",
        entry_type=EventCategory.EntryType.SOLO,
        format=EventCategory.Format.MANUAL,
        calling_queue_locked=True,
        calling_session_starts_at=datetime.datetime(2026, 12, 29, 10, 0, tzinfo=datetime.UTC),
        calling_slot_duration_minutes=7,
        calling_stage_label="Side Stage",
        calling_stage_label_hi="सह मंच",
    )

    # Module F: DIRECT_PODIUM / Heats
    mod_f = ActivityModule.objects.create(
        festival=festival,
        name="Activity Zeta",
        name_hi="गतिविधि ज़ेटा",
        slug="activity-zeta",
        kind=ActivityModule.Kind.GAME,
        template_type=ActivityModule.TemplateType.GENERIC_SCORE,
        display_order=6,
    )
    cat_f = EventCategory.objects.create(
        module=mod_f,
        name="Zeta Heats",
        name_hi="ज़ेटा हीट्स",
        entry_type=EventCategory.EntryType.SOLO,
        format=EventCategory.Format.DIRECT_PODIUM,
    )

    assign_role(org, RoleAssignment.Role.ORGANIZER, scope_festival_id=festival.id)
    assign_role(scorer, RoleAssignment.Role.SCORER, scope_module_id=mod_a.id)
    assign_role(judge, RoleAssignment.Role.JUDGE, scope_module_id=mod_c.id)

    return {
        "festival": festival,
        "other_festival": other_festival,
        "other_mod": other_mod,
        "other_cat": other_cat,
        "admin_user": admin_user,
        "admin": admin,
        "org_user": org_user,
        "org": org,
        "mm_user": mm_user,
        "mm": mm,
        "scorer_user": scorer_user,
        "scorer": scorer,
        "judge_user": judge_user,
        "judge": judge,
        "plain_user": plain_user,
        "plain": plain,
        "mod_a": mod_a,
        "cat_a": cat_a,
        "mod_b": mod_b,
        "cat_b": cat_b,
        "mod_c": mod_c,
        "cat_c": cat_c,
        "mod_d": mod_d,
        "cat_d": cat_d,
        "mod_e": mod_e,
        "cat_e": cat_e,
        "mod_f": mod_f,
        "cat_f": cat_f,
    }


# --- 1. Foundational model sanity (T001) --------------------------------------------------------


def test_foundational_model_fields_validators_and_constraints(env: dict[str, Any]) -> None:
    cat_f = env["cat_f"]
    cat_c = env["cat_c"]
    _, p1 = _make_member("s30-p1@example.test", "Aarav Test")

    # EventCategory.Format.DIRECT_PODIUM fits max_length=16
    assert EventCategory.Format.DIRECT_PODIUM == "DIRECT_PODIUM"
    assert len(EventCategory.Format.DIRECT_PODIUM) <= 16
    assert cat_f.format == EventCategory.Format.DIRECT_PODIUM

    # calling_queue_* defaults & calling_slot_duration_minutes 1..180 validator
    assert cat_f.calling_queue_locked is False
    assert cat_f.calling_queue_locked_at is None
    assert cat_f.calling_session_starts_at is None
    assert cat_f.calling_slot_duration_minutes is None
    assert cat_f.calling_stage_label == ""
    assert cat_f.calling_stage_label_hi == ""

    for bad_duration in (0, 181):
        cat_f.calling_slot_duration_minutes = bad_duration
        with pytest.raises(ValidationError) as exc_info:
            cat_f.full_clean()
        assert "calling_slot_duration_minutes" in exc_info.value.message_dict

    for ok_duration in (1, 180, None):
        cat_f.calling_slot_duration_minutes = ok_duration
        cat_f.full_clean()

    # CategoryPodium new fields
    reg1 = EventRegistration.objects.create(category=cat_f, member=p1)
    podium = CategoryPodium.objects.create(
        category=cat_f,
        rank=1,
        registration=reg1,
        result_note="11.8s",
        recorded_by=env["scorer"],
    )
    assert podium.version == 1
    assert podium.field_updated_at == {}
    assert podium.result_note == "11.8s"
    assert podium.recorded_by_id == env["scorer"].id

    # PerformanceEntry.Status.UP_NEXT preserves existing choices
    assert PerformanceEntry.Status.UP_NEXT == "UP_NEXT"
    statuses = {choice[0] for choice in PerformanceEntry.Status.choices}
    assert {"SCHEDULED", "UP_NEXT", "PERFORMING", "COMPLETED", "ABSENT"}.issubset(statuses)
    reg_c = EventRegistration.objects.create(category=cat_c, member=p1)
    perf = PerformanceEntry.objects.create(
        category=cat_c,
        registration=reg_c,
        order_number=1,
        status=PerformanceEntry.Status.UP_NEXT,
    )
    perf.full_clean()
    assert perf.status == "UP_NEXT"

    # DirectPodiumHeat defaults, validators, UUID PK & unique constraint
    heat = DirectPodiumHeat.objects.create(category=cat_f)
    assert isinstance(heat.id, uuid.UUID)
    assert heat.round_number == 1
    assert heat.heat_number == 1
    assert heat.label == ""
    assert heat.is_final is False
    assert heat.status == DirectPodiumHeat.Status.PENDING
    assert heat.participant_registration_ids == []
    assert heat.qualifier_registration_ids == []
    assert heat.notes == ""
    assert heat.version == 1
    assert heat.field_updated_at == {}

    bad_round = DirectPodiumHeat(category=cat_f, round_number=21, heat_number=1)
    with pytest.raises(ValidationError):
        bad_round.full_clean()
    bad_heat_num = DirectPodiumHeat(category=cat_f, round_number=1, heat_number=101)
    with pytest.raises(ValidationError):
        bad_heat_num.full_clean()

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            DirectPodiumHeat.objects.create(category=cat_f, round_number=1, heat_number=1)


# --- 2. Guest merge (T003 API half) -------------------------------------------------------------


def test_merge_guest_rewrites_podium_heats_and_preserves_category_podium(
    env: dict[str, Any],
) -> None:
    cat_f = env["cat_f"]
    cat_a = env["cat_a"]
    guest = _make_guest("Guest Runner", phone="+919300009001")
    _, target = _make_member("s30-target@example.test", "Target Runner", phone="+919300009002")
    _, other = _make_member("s30-other@example.test", "Other Runner", phone="+919300009003")

    guest_reg_f = EventRegistration.objects.create(category=cat_f, member=guest)
    target_reg_f = EventRegistration.objects.create(category=cat_f, member=target)
    other_reg_f = EventRegistration.objects.create(category=cat_f, member=other)

    # Heat 1 contains BOTH guest and target (must deduplicate preserving order).
    heat_dup = DirectPodiumHeat.objects.create(
        category=cat_f,
        round_number=1,
        heat_number=1,
        label="Heat 1",
        participant_registration_ids=[
            str(other_reg_f.id),
            str(guest_reg_f.id),
            str(target_reg_f.id),
        ],
        qualifier_registration_ids=[str(guest_reg_f.id), str(target_reg_f.id)],
        recorded_by=guest,
    )
    # Heat 2 contains ONLY guest (must rewrite old_reg_id -> new_reg_id).
    heat_single = DirectPodiumHeat.objects.create(
        category=cat_f,
        round_number=1,
        heat_number=2,
        label="Heat 2",
        participant_registration_ids=[str(guest_reg_f.id), str(other_reg_f.id)],
        qualifier_registration_ids=[str(guest_reg_f.id)],
    )
    # Heat 3 contains neither (version must remain 1).
    heat_untouched = DirectPodiumHeat.objects.create(
        category=cat_f,
        round_number=1,
        heat_number=3,
        label="Heat 3",
        participant_registration_ids=[str(other_reg_f.id)],
        qualifier_registration_ids=[],
    )

    # Duplicate podium rows in cat_f -> keep target's row, delete guest's row cleanly.
    CategoryPodium.objects.create(
        category=cat_f, rank=1, registration=target_reg_f, result_note="11.5s", recorded_by=guest
    )
    CategoryPodium.objects.create(
        category=cat_f, rank=2, registration=guest_reg_f, result_note="11.9s"
    )

    # Non-duplicate podium row in cat_a (guest only, target also registered) -> repointed.
    guest_reg_a = EventRegistration.objects.create(category=cat_a, member=guest)
    target_reg_a = EventRegistration.objects.create(category=cat_a, member=target)
    podium_a = CategoryPodium.objects.create(
        category=cat_a, rank=3, registration=guest_reg_a, result_note="Joint 3rd"
    )

    old_f_id = str(guest_reg_f.id)
    new_f_id = str(target_reg_f.id)
    other_f_id = str(other_reg_f.id)

    merge_guest_into_profile(guest, target)

    heat_dup.refresh_from_db()
    assert heat_dup.participant_registration_ids == [other_f_id, new_f_id]
    assert heat_dup.qualifier_registration_ids == [new_f_id]
    assert heat_dup.version == 2
    assert "participant_registration_ids" in heat_dup.field_updated_at
    assert "qualifier_registration_ids" in heat_dup.field_updated_at
    assert heat_dup.recorded_by_id == target.id

    heat_single.refresh_from_db()
    assert heat_single.participant_registration_ids == [new_f_id, other_f_id]
    assert heat_single.qualifier_registration_ids == [new_f_id]
    assert heat_single.version == 2
    assert old_f_id not in heat_single.participant_registration_ids
    assert old_f_id not in heat_single.qualifier_registration_ids

    heat_untouched.refresh_from_db()
    assert heat_untouched.participant_registration_ids == [other_f_id]
    assert heat_untouched.version == 1

    # Duplicate podium in cat_f resolved without IntegrityError; target row preserved.
    cat_f_podium = list(CategoryPodium.objects.filter(category=cat_f))
    assert len(cat_f_podium) == 1
    assert cat_f_podium[0].registration_id == target_reg_f.id
    assert cat_f_podium[0].rank == 1
    assert cat_f_podium[0].result_note == "11.5s"
    assert cat_f_podium[0].recorded_by_id == target.id

    # Unique guest podium in cat_a repointed to surviving target_reg_a.
    podium_a.refresh_from_db()
    assert podium_a.registration_id == target_reg_a.id
    assert podium_a.version == 2
    assert podium_a.result_note == "Joint 3rd"


# --- 3. Paperwork Pack RBAC (T002/T005) ----------------------------------------------------------


def test_paperwork_pack_rbac_and_permission_helpers(env: dict[str, Any]) -> None:
    festival = env["festival"]
    other_festival = env["other_festival"]
    mod_a = env["mod_a"]
    mod_b = env["mod_b"]
    cat_b = env["cat_b"]
    mod_c = env["mod_c"]
    url = f"/api/v1/festivals/{festival.slug}/paperwork-pack/"
    other_url = f"/api/v1/festivals/{other_festival.slug}/paperwork-pack/"
    all_mod_ids = {mod_a.id, mod_b.id, mod_c.id, env["mod_d"].id, env["mod_e"].id, env["mod_f"].id}

    # Direct helper checks
    assert get_printable_module_ids(None, festival) == set()
    assert get_printable_module_ids(env["plain"], festival) == set()
    assert get_printable_module_ids(env["scorer"], festival) == {mod_a.id}
    assert can_print_paperwork_module(env["scorer"], mod_a) is True
    assert can_print_paperwork_module(env["scorer"], mod_b) is False
    assert get_printable_module_ids(env["judge"], festival) == {mod_c.id}
    assert can_print_paperwork_module(env["judge"], mod_c) is True
    assert can_print_paperwork_module(env["judge"], mod_a) is False
    assert get_printable_module_ids(env["mm"], festival) == all_mod_ids
    assert get_printable_module_ids(env["org"], festival) == all_mod_ids
    assert get_printable_module_ids(env["org"], other_festival) == set()
    assert get_printable_module_ids(env["admin"], festival) == all_mod_ids
    assert get_printable_module_ids(env["admin"], other_festival) == {env["other_mod"].id}

    # Anonymous & plain Member -> 403
    assert _client_for(None).get(url).status_code == 403
    assert _client_for(env["plain_user"]).get(url).status_code == 403

    # Scoped Scorer (module A only)
    scorer_client = _client_for(env["scorer_user"])
    res = scorer_client.get(url)
    assert res.status_code == 200, res.content
    assert res.data["scope"] == "ASSIGNED_ACTIVITIES"
    assert {m["id"] for m in res.data["modules"]} == {str(mod_a.id)}
    assert scorer_client.get(f"{url}?module_id={mod_b.id}").status_code == 403
    assert scorer_client.get(f"{url}?category_id={cat_b.id}").status_code == 403
    assert scorer_client.get(f"{url}?module_id={mod_a.id}&module_id={mod_b.id}").status_code == 403

    # Scoped Judge (module C only)
    judge_client = _client_for(env["judge_user"])
    res = judge_client.get(url)
    assert res.status_code == 200, res.content
    assert res.data["scope"] == "ASSIGNED_ACTIVITIES"
    assert {m["id"] for m in res.data["modules"]} == {str(mod_c.id)}
    assert judge_client.get(f"{url}?module_id={mod_a.id}").status_code == 403

    # Global MEMBER_MANAGER -> full festival
    mm_res = _client_for(env["mm_user"]).get(url)
    assert mm_res.status_code == 200, mm_res.content
    assert mm_res.data["scope"] == "FULL_FESTIVAL"
    assert {m["id"] for m in mm_res.data["modules"]} == {str(mid) for mid in all_mod_ids}

    # Festival Organizer -> full festival on own festival, 403 on other festival
    org_client = _client_for(env["org_user"])
    org_res = org_client.get(url)
    assert org_res.status_code == 200, org_res.content
    assert org_res.data["scope"] == "FULL_FESTIVAL"
    assert {m["id"] for m in org_res.data["modules"]} == {str(mid) for mid in all_mod_ids}
    assert org_client.get(other_url).status_code == 403

    # Global Site Admin -> unrestricted across festivals
    admin_client = _client_for(env["admin_user"])
    admin_res1 = admin_client.get(url)
    assert admin_res1.status_code == 200, admin_res1.content
    assert admin_res1.data["scope"] == "FULL_FESTIVAL"
    assert {m["id"] for m in admin_res1.data["modules"]} == {str(mid) for mid in all_mod_ids}

    admin_res2 = admin_client.get(other_url)
    assert admin_res2.status_code == 200, admin_res2.content
    assert admin_res2.data["scope"] == "FULL_FESTIVAL"
    assert {m["id"] for m in admin_res2.data["modules"]} == {str(env["other_mod"].id)}

    # Cross-festival module/category UUIDs -> 404; malformed UUID -> 400
    assert admin_client.get(f"{url}?module_id={env['other_mod'].id}").status_code == 404
    assert admin_client.get(f"{url}?category_id={env['other_cat'].id}").status_code == 404
    assert admin_client.get(f"{url}?module_id=not-a-uuid").status_code == 400


# --- 4. Headers, validation bounds & doc_type / repeatable filters ------------------------------


def test_paperwork_pack_headers_validation_and_filtering(env: dict[str, Any]) -> None:
    festival = env["festival"]
    url = f"/api/v1/festivals/{festival.slug}/paperwork-pack/"
    admin_client = _client_for(env["admin_user"])

    res = admin_client.get(url)
    assert res.status_code == 200
    cache_control = res.headers.get("Cache-Control", "").lower()
    assert "private" in cache_control
    assert "no-store" in cache_control

    # Validation bounds: blank_count 0..50
    assert admin_client.get(f"{url}?blank_count=-1").status_code == 400
    assert admin_client.get(f"{url}?blank_count=51").status_code == 400
    assert admin_client.get(f"{url}?blank_count=abc").status_code == 400
    assert admin_client.get(f"{url}?blank_count=0").status_code == 200
    ok_blank = admin_client.get(f"{url}?blank_count=50")
    assert ok_blank.status_code == 200
    assert ok_blank.data["blank_count"] == 50

    # Validation bounds: judge_copies 1..10
    assert admin_client.get(f"{url}?judge_copies=0").status_code == 400
    assert admin_client.get(f"{url}?judge_copies=11").status_code == 400
    assert admin_client.get(f"{url}?judge_copies=xyz").status_code == 400
    assert admin_client.get(f"{url}?judge_copies=1").status_code == 200
    ok_copies = admin_client.get(f"{url}?judge_copies=10")
    assert ok_copies.status_code == 200
    assert ok_copies.data["judge_copies"] == 10

    # Invalid doc_type
    assert admin_client.get(f"{url}?doc_type=invalid_type").status_code == 400

    # doc_type filters
    brackets_res = admin_client.get(f"{url}?doc_type=brackets")
    assert brackets_res.status_code == 200
    assert {m["id"] for m in brackets_res.data["modules"]} == {
        str(env["mod_a"].id),
        str(env["mod_b"].id),
        str(env["mod_d"].id),
    }

    scorecards_res = admin_client.get(f"{url}?doc_type=scorecards")
    assert scorecards_res.status_code == 200
    assert {m["id"] for m in scorecards_res.data["modules"]} == {
        str(env["mod_a"].id),
        str(env["mod_b"].id),
        str(env["mod_d"].id),
        str(env["mod_f"].id),
    }

    rubrics_res = admin_client.get(f"{url}?doc_type=rubrics")
    assert rubrics_res.status_code == 200
    assert {m["id"] for m in rubrics_res.data["modules"]} == {str(env["mod_c"].id)}

    heats_res = admin_client.get(f"{url}?doc_type=heats")
    assert heats_res.status_code == 200
    assert {m["id"] for m in heats_res.data["modules"]} == {str(env["mod_f"].id)}

    stage_res = admin_client.get(f"{url}?doc_type=stage_queue")
    assert stage_res.status_code == 200
    assert {m["id"] for m in stage_res.data["modules"]} == {
        str(env["mod_c"].id),
        str(env["mod_e"].id),
    }

    # Repeatable module_id & category_id filters
    mod_filter = admin_client.get(f"{url}?module_id={env['mod_a'].id}&module_id={env['mod_c'].id}")
    assert mod_filter.status_code == 200
    assert {m["id"] for m in mod_filter.data["modules"]} == {
        str(env["mod_a"].id),
        str(env["mod_c"].id),
    }

    cat_filter = admin_client.get(
        f"{url}?category_id={env['cat_b'].id}&category_id={env['cat_f'].id}"
    )
    assert cat_filter.status_code == 200
    returned_cats = {cat["id"] for mod in cat_filter.data["modules"] for cat in mod["categories"]}
    assert returned_cats == {str(env["cat_b"].id), str(env["cat_f"].id)}


# --- 5. Multi-template payloads & bilingual match villages --------------------------------------


def test_paperwork_pack_multi_template_payloads_and_bilingual_villages(
    env: dict[str, Any],
) -> None:
    festival = env["festival"]
    _, p1 = _make_member(
        "s30-pl1@example.test",
        "Aarav Sharma",
        full_name_hi="आरव शर्मा",
        village="North Zone",
        village_hi="उत्तरी क्षेत्र",
    )
    _, p2 = _make_member(
        "s30-pl2@example.test",
        "Rohan Verma",
        full_name_hi="रोहन वर्मा",
        village="South Zone",
        village_hi="दक्षिणी क्षेत्र",
    )
    _, p3 = _make_member(
        "s30-pl3@example.test",
        "Meera Joshi",
        full_name_hi="मीरा जोशी",
        village="East Zone",
        village_hi="पूर्वी क्षेत्र",
    )

    # Module A: SETS_POINTS KNOCKOUT with drawn matches & BYE
    reg_a1 = EventRegistration.objects.create(category=env["cat_a"], member=p1, seed_number=1)
    reg_a2 = EventRegistration.objects.create(category=env["cat_a"], member=p2, seed_number=2)
    reg_a3 = EventRegistration.objects.create(category=env["cat_a"], member=p3, seed_number=3)
    draw_a = Draw.objects.create(
        category=env["cat_a"],
        kind=Draw.objects.model._meta.get_field("kind").choices[0][0],
        places=4,
        state=Draw.State.LOCKED,
    )
    Match.objects.create(
        category=env["cat_a"],
        draw=draw_a,
        stage="KNOCKOUT",
        round_number=1,
        round_label="Semifinal",
        round_label_hi="सेमीफाइनल",
        bracket_position=1,
        court_or_table="Court 1",
        side_a_registration=reg_a1,
        side_b_registration=reg_a2,
    )
    Match.objects.create(
        category=env["cat_a"],
        draw=draw_a,
        stage="KNOCKOUT",
        round_number=1,
        round_label="Semifinal",
        round_label_hi="सेमीफाइनल",
        bracket_position=2,
        side_a_registration=reg_a3,
        side_b_registration=None,
        score_payload={"bye": True},
    )

    # Module B: ROUND_ROBIN team match
    team_b1 = Team.objects.create(category=env["cat_b"], name="Unit One", name_hi="इकाई एक")
    TeamMember.objects.create(team=team_b1, member=p1)
    TeamMember.objects.create(team=team_b1, guest_name="Guest Helper")
    team_b2 = Team.objects.create(category=env["cat_b"], name="Unit Two", name_hi="इकाई दो")
    TeamMember.objects.create(team=team_b2, member=p2)
    reg_b1 = EventRegistration.objects.create(category=env["cat_b"], team=team_b1)
    reg_b2 = EventRegistration.objects.create(category=env["cat_b"], team=team_b2)
    Match.objects.create(
        category=env["cat_b"],
        stage="GROUP",
        group_label="A",
        round_number=1,
        round_label="Round 1",
        side_a_registration=reg_b1,
        side_b_registration=reg_b2,
    )

    # Module D: CRICKET_INNINGS team match
    team_d1 = Team.objects.create(category=env["cat_d"], name="Squad North", name_hi="दल उत्तर")
    TeamMember.objects.create(team=team_d1, member=p1)
    team_d2 = Team.objects.create(category=env["cat_d"], name="Squad South", name_hi="दल दक्षिण")
    TeamMember.objects.create(team=team_d2, member=p2)
    reg_d1 = EventRegistration.objects.create(category=env["cat_d"], team=team_d1)
    reg_d2 = EventRegistration.objects.create(category=env["cat_d"], team=team_d2)
    Match.objects.create(
        category=env["cat_d"],
        stage="KNOCKOUT",
        round_number=1,
        round_label="Final",
        side_a_registration=reg_d1,
        side_b_registration=reg_d2,
    )

    # Module C: JUDGE_RUBRIC with criteria & ordered performances (incl. UP_NEXT)
    reg_c1 = EventRegistration.objects.create(
        category=env["cat_c"], member=p1, performance_title="Opening Item"
    )
    reg_c2 = EventRegistration.objects.create(category=env["cat_c"], member=p2)
    PerformanceEntry.objects.create(
        category=env["cat_c"],
        registration=reg_c1,
        order_number=1,
        title_or_topic="Classic Recital",
        status=PerformanceEntry.Status.PERFORMING,
    )
    PerformanceEntry.objects.create(
        category=env["cat_c"],
        registration=reg_c2,
        order_number=2,
        title_or_topic="Evening Piece",
        status=PerformanceEntry.Status.UP_NEXT,
    )

    # Module E: PARTICIPATION showcase (stage calling sheet)
    reg_e1 = EventRegistration.objects.create(category=env["cat_e"], member=p3)
    PerformanceEntry.objects.create(
        category=env["cat_e"],
        registration=reg_e1,
        order_number=1,
        title_or_topic="Welcome Presentation",
        status=PerformanceEntry.Status.SCHEDULED,
    )

    # Module F: DIRECT_PODIUM with heats & podium (incl. tie)
    reg_f1 = EventRegistration.objects.create(category=env["cat_f"], member=p1)
    reg_f2 = EventRegistration.objects.create(category=env["cat_f"], member=p2)
    reg_f3 = EventRegistration.objects.create(category=env["cat_f"], member=p3)
    DirectPodiumHeat.objects.create(
        category=env["cat_f"],
        round_number=1,
        heat_number=1,
        label="Heat 1",
        status=DirectPodiumHeat.Status.COMPLETED,
        participant_registration_ids=[str(reg_f1.id), str(reg_f2.id), str(reg_f3.id)],
        qualifier_registration_ids=[str(reg_f1.id), str(reg_f2.id)],
    )
    CategoryPodium.objects.create(
        category=env["cat_f"], rank=1, registration=reg_f1, result_note="11.4s"
    )
    CategoryPodium.objects.create(
        category=env["cat_f"], rank=2, registration=reg_f2, result_note="11.9s"
    )
    CategoryPodium.objects.create(
        category=env["cat_f"], rank=2, registration=reg_f3, result_note="11.9s"
    )

    url = f"/api/v1/festivals/{festival.slug}/paperwork-pack/"
    res = _client_for(env["org_user"]).get(url)
    assert res.status_code == 200, res.content
    by_slug = {m["slug"]: m for m in res.data["modules"]}

    # SETS_POINTS KNOCKOUT assertions (bilingual match villages + BYE)
    cat_a_data = by_slug["activity-alpha"]["categories"][0]
    assert cat_a_data["draw_state"] == "LOCKED"
    assert len(cat_a_data["matches"]) == 2
    regular_match, bye_match = cat_a_data["matches"]
    assert regular_match["side_a_name"] == "Aarav Sharma"
    assert regular_match["side_a_name_hi"] == "आरव शर्मा"
    assert regular_match["side_a_village"] == "North Zone"
    assert regular_match["side_a_village_hi"] == "उत्तरी क्षेत्र"
    assert regular_match["side_a_seed"] == 1
    assert regular_match["side_b_name"] == "Rohan Verma"
    assert regular_match["side_b_name_hi"] == "रोहन वर्मा"
    assert regular_match["side_b_village"] == "South Zone"
    assert regular_match["side_b_village_hi"] == "दक्षिणी क्षेत्र"
    assert regular_match["side_b_seed"] == 2
    assert regular_match["is_bye"] is False
    assert bye_match["is_bye"] is True
    assert bye_match["side_b_name"] == "BYE"
    assert bye_match["side_b_village_hi"] == ""

    # ROUND_ROBIN team assertions
    cat_b_data = by_slug["activity-beta"]["categories"][0]
    assert cat_b_data["format"] == "ROUND_ROBIN"
    assert cat_b_data["matches"][0]["side_a_name"] == "Unit One"
    assert cat_b_data["matches"][0]["side_a_village_hi"] == "उत्तरी क्षेत्र"
    assert set(cat_b_data["participants"][0]["team_member_names"]) == {
        "Aarav Sharma",
        "Guest Helper",
    }

    # CRICKET_INNINGS assertions
    mod_d_data = by_slug["activity-delta"]
    assert mod_d_data["template_type"] == "CRICKET_INNINGS"
    assert mod_d_data["categories"][0]["matches"][0]["side_a_name"] == "Squad North"
    assert mod_d_data["categories"][0]["matches"][0]["side_b_village_hi"] == "दक्षिणी क्षेत्र"

    # JUDGE_RUBRIC assertions
    mod_c_data = by_slug["activity-gamma"]
    assert mod_c_data["template_type"] == "JUDGE_RUBRIC"
    assert len(mod_c_data["template_config"]["criteria"]) == 2
    assert mod_c_data["template_config"]["criteria"][0]["max_score"] == 10
    cat_c_data = mod_c_data["categories"][0]
    assert cat_c_data["calling_queue_locked"] is True
    assert cat_c_data["calling_slot_duration_minutes"] == 5
    assert cat_c_data["calling_stage_label"] == "Main Stage"
    assert cat_c_data["calling_stage_label_hi"] == "मुख्य मंच"
    assert [p["status"] for p in cat_c_data["performances"]] == ["PERFORMING", "UP_NEXT"]
    assert cat_c_data["performances"][0]["title_or_topic"] == "Classic Recital"

    # PARTICIPATION showcase assertions
    mod_e_data = by_slug["activity-epsilon"]
    assert mod_e_data["template_type"] == "PARTICIPATION"
    cat_e_data = mod_e_data["categories"][0]
    assert cat_e_data["calling_slot_duration_minutes"] == 7
    assert cat_e_data["performances"][0]["title_or_topic"] == "Welcome Presentation"

    # DIRECT_PODIUM heats + podium assertions
    cat_f_data = by_slug["activity-zeta"]["categories"][0]
    assert cat_f_data["format"] == "DIRECT_PODIUM"
    assert len(cat_f_data["heats"]) == 1
    assert cat_f_data["heats"][0]["label"] == "Heat 1"
    assert len(cat_f_data["heats"][0]["participant_registration_ids"]) == 3
    assert len(cat_f_data["heats"][0]["qualifier_registration_ids"]) == 2
    assert [(p["rank"], p["result_note"]) for p in cat_f_data["podium"]] == [
        (1, "11.4s"),
        (2, "11.9s"),
        (2, "11.9s"),
    ]


# --- 6. Strict zero-PII assertions --------------------------------------------------------------


def test_paperwork_pack_strict_zero_pii_and_includes_staff_slot_duration(
    env: dict[str, Any],
) -> None:
    sentinels = [
        "+919998887776",
        "secret-pii-member@example.test",
        "SENTINEL-ADDRESS-99",
        "1988-07-19",
        "SENTINEL-GUARDIAN-42",
        "SENTINEL-DISTRICT-77",
        "SENTINEL-REG-NOTE-11",
        "SENTINEL-INTAKE-ANS-22",
        "SENTINEL-MATCH-NOTE-33",
        "SENTINEL-HEAT-NOTE-44",
        "SENTINEL-PERF-REMARK-55",
        "+919777666555",
        "SENTINEL-UTR-66",
        "SENTINEL-PAY-NOTE-77",
        "SENTINEL-VOID-88",
        "PAY-SENTINEL9",
    ]
    _, secret_member = _make_member(
        "secret-pii-member@example.test",
        "Karan Public Name",
        full_name_hi="करण सार्वजनिक नाम",
        village="Central Zone",
        village_hi="केंद्रीय क्षेत्र",
        phone="+919998887776",
        dob=datetime.date(1988, 7, 19),
        approx_age=38,
        father_or_spouse_name="SENTINEL-GUARDIAN-42",
        district="SENTINEL-DISTRICT-77",
        address="SENTINEL-ADDRESS-99",
    )

    reg_a = EventRegistration.objects.create(
        category=env["cat_a"],
        member=secret_member,
        notes="SENTINEL-REG-NOTE-11",
        custom_intake_responses={"shirt": "SENTINEL-INTAKE-ANS-22"},
    )
    reg_c = EventRegistration.objects.create(
        category=env["cat_c"],
        member=secret_member,
        notes="SENTINEL-REG-NOTE-11",
    )
    reg_f = EventRegistration.objects.create(
        category=env["cat_f"],
        member=secret_member,
        notes="SENTINEL-REG-NOTE-11",
    )
    Match.objects.create(
        category=env["cat_a"],
        round_number=1,
        side_a_registration=reg_a,
        notes="SENTINEL-MATCH-NOTE-33",
    )
    PerformanceEntry.objects.create(
        category=env["cat_c"],
        registration=reg_c,
        order_number=1,
        remarks="SENTINEL-PERF-REMARK-55",
    )
    DirectPodiumHeat.objects.create(
        category=env["cat_f"],
        round_number=1,
        heat_number=1,
        participant_registration_ids=[str(reg_f.id)],
        notes="SENTINEL-HEAT-NOTE-44",
    )
    receipt = PaymentReceipt.objects.create(
        reference_code="PAY-SENTINEL9",
        festival=env["festival"],
        image=_make_image(),
        amount_text="987654",
        transaction_note="SENTINEL-UTR-66",
        uploaded_by_member=secret_member,
        submitter_name="Secret Payer",
        submitter_phone="+919777666555",
        status=PaymentReceipt.Status.VERIFIED,
        verified_amount=987654,
        review_note="SENTINEL-PAY-NOTE-77",
        void_reason="SENTINEL-VOID-88",
    )
    PaymentReceiptTarget.objects.create(
        receipt=receipt,
        member=secret_member,
        registration=reg_a,
        module=env["mod_a"],
        participant_name_snapshot="Karan Public Name",
        fee_amount_snapshot=987654,
    )

    url = f"/api/v1/festivals/{env['festival'].slug}/paperwork-pack/"
    admin_client = _client_for(env["admin_user"])

    for doc_type in ("all", "brackets", "scorecards", "rubrics", "heats", "stage_queue"):
        res = admin_client.get(f"{url}?doc_type={doc_type}")
        assert res.status_code == 200, (doc_type, res.content)
        keys = _collect_keys(res.data)
        leaked_keys = keys & FORBIDDEN_PII_KEYS
        assert not leaked_keys, f"Forbidden keys leaked for doc_type={doc_type}: {leaked_keys}"

        raw_json = json.dumps(res.data, ensure_ascii=False, default=str)
        for sentinel in sentinels:
            assert sentinel not in raw_json, f"Sentinel {sentinel!r} leaked in doc_type={doc_type}"
        assert "987654" not in raw_json
        for mod in res.data["modules"]:
            for cat in mod["categories"]:
                for participant in cat["participants"]:
                    assert 38 not in participant.values()
                    assert "38" not in participant.values()

        # Confirm calling_slot_duration_minutes IS present on the staff-only paperwork pack.
        if doc_type in ("all", "rubrics", "stage_queue"):
            by_slug = {m["slug"]: m for m in res.data["modules"]}
            assert by_slug["activity-gamma"]["categories"][0]["calling_slot_duration_minutes"] == 5


# --- Phase 3 (T015): Direct Podium, Multi-Heat, Privacy Gating & Offline Sync -------------------


def _set_module_live(module: ActivityModule) -> ActivityModule:
    module.live_status = ActivityModule.LiveStatus.LIVE
    module.save(update_fields=["live_status"])
    return module


def _make_podium_participants(
    cat: EventCategory, count: int, *, prefix: str = "dp", checked_in_count: int = 0
) -> list[tuple[MemberProfile, EventRegistration]]:
    rows: list[tuple[MemberProfile, EventRegistration]] = []
    for idx in range(1, count + 1):
        _, profile = _make_member(
            f"s30-{prefix}-{idx}@example.test",
            f"Participant {prefix.upper()} {idx}",
            full_name_hi=f"प्रतिभागी {idx}",
            village=f"Zone {idx}",
            village_hi=f"क्षेत्र {idx}",
        )
        reg_status = (
            EventRegistration.Status.CHECKED_IN
            if idx <= checked_in_count
            else EventRegistration.Status.REGISTERED
        )
        reg = EventRegistration.objects.create(category=cat, member=profile, status=reg_status)
        rows.append((profile, reg))
    return rows


def test_direct_podium_partial_ties_validation_get_and_clear(env: dict[str, Any]) -> None:
    _set_module_live(env["mod_f"])
    cat_f = env["cat_f"]
    participants = _make_podium_participants(cat_f, 10, prefix="ties")
    regs = [r for _, r in participants]
    org_client = _client_for(env["org_user"])
    podium_url = f"/api/v1/categories/{cat_f.id}/podium/"

    # Empty places=[] rejected (min_length=1)
    empty_res = org_client.put(podium_url, {"places": [], "publish": True}, format="json")
    assert empty_res.status_code == 400, empty_res.content

    # Partial podium: 1st & 2nd only (omitting 3rd) with result_note
    partial_res = org_client.put(
        podium_url,
        {
            "places": [
                {"rank": 1, "registration_id": str(regs[0].id), "result_note": "11.2s"},
                {"rank": 2, "registration_id": str(regs[1].id), "result_note": "11.6s"},
            ],
            "publish": False,
        },
        format="json",
    )
    assert partial_res.status_code == 200, partial_res.content
    assert partial_res.data["winners_published"] is False
    assert partial_res.data["category_version"] == 2
    assert [(p["rank"], p["result_note"]) for p in partial_res.data["places"]] == [
        (1, "11.2s"),
        (2, "11.6s"),
    ]

    # GET /podium/ returns result_note & category_version
    get_res = org_client.get(podium_url)
    assert get_res.status_code == 200, get_res.content
    assert get_res.data["category_version"] == 2
    assert get_res.data["winners_published"] is False
    assert [(p["rank"], p["result_note"]) for p in get_res.data["places"]] == [
        (1, "11.2s"),
        (2, "11.6s"),
    ]

    # Tied 1st (2), tied 2nd (2), tied 3rd (4) -> all accepted
    tied_places = [
        {"rank": 1, "registration_id": str(regs[0].id), "result_note": "10.9s"},
        {"rank": 1, "registration_id": str(regs[1].id), "result_note": "10.9s"},
        {"rank": 2, "registration_id": str(regs[2].id), "result_note": "11.3s"},
        {"rank": 2, "registration_id": str(regs[3].id), "result_note": "11.3s"},
        {"rank": 3, "registration_id": str(regs[4].id), "result_note": "11.7s"},
        {"rank": 3, "registration_id": str(regs[5].id), "result_note": "11.7s"},
        {"rank": 3, "registration_id": str(regs[6].id), "result_note": "11.7s"},
        {"rank": 3, "registration_id": str(regs[7].id), "result_note": "11.7s"},
    ]
    tied_res = org_client.put(podium_url, {"places": tied_places, "publish": True}, format="json")
    assert tied_res.status_code == 200, tied_res.content
    assert tied_res.data["winners_published"] is True
    assert len(tied_res.data["places"]) == 8
    cat_f.refresh_from_db()
    assert "podium_places" in cat_f.field_updated_at
    assert "winners_published" in cat_f.field_updated_at

    # More than 4 tied at rank 3 rejected
    too_many = tied_places + [{"rank": 3, "registration_id": str(regs[8].id)}]
    assert (
        org_client.put(podium_url, {"places": too_many, "publish": True}, format="json").status_code
        == 400
    )

    # Duplicate registration across ranks rejected
    dup_res = org_client.put(
        podium_url,
        {
            "places": [
                {"rank": 1, "registration_id": str(regs[0].id)},
                {"rank": 2, "registration_id": str(regs[0].id)},
            ],
            "publish": True,
        },
        format="json",
    )
    assert dup_res.status_code == 400

    # clear_quick_podium updates field_updated_at["podium_places"] & ["winners_published"]
    prev_podium_ts = cat_f.field_updated_at["podium_places"]
    prev_pub_ts = cat_f.field_updated_at["winners_published"]
    clear_quick_podium(cat_f, actor=env["org"])
    cat_f.refresh_from_db()
    assert cat_f.winners_published is False
    assert cat_f.manual_podium.count() == 0
    assert "podium_places" in cat_f.field_updated_at
    assert "winners_published" in cat_f.field_updated_at
    assert cat_f.field_updated_at["podium_places"] >= prev_podium_ts
    assert cat_f.field_updated_at["winners_published"] >= prev_pub_ts


def test_direct_podium_multi_heat_workflow_and_validation(env: dict[str, Any]) -> None:
    _set_module_live(env["mod_f"])
    cat_f = env["cat_f"]
    cat_a = env["cat_a"]
    participants = _make_podium_participants(cat_f, 7, prefix="heat", checked_in_count=5)
    regs = [r for _, r in participants]
    _, foreign_member = _make_member("s30-foreign-h@example.test", "Foreign Player")
    foreign_reg = EventRegistration.objects.create(category=cat_a, member=foreign_member)

    org_client = _client_for(env["org_user"])
    heats_url = f"/api/v1/categories/{cat_f.id}/heats/"
    advance_url = f"/api/v1/categories/{cat_f.id}/heats/advance/"

    # Auto-generate balanced heats with heat_size=3 (7 participants -> 3 heats)
    gen_res = org_client.post(
        heats_url,
        {
            "action": "generate",
            "round_number": 1,
            "heat_size": 3,
            "only_checked_in": False,
            "replace_existing_round": True,
        },
        format="json",
    )
    assert gen_res.status_code == 201, gen_res.content
    assert len(gen_res.data["heats"]) == 3
    sizes = sorted(len(h["participant_registration_ids"]) for h in gen_res.data["heats"])
    assert sizes == [2, 2, 3]

    # Regenerate with only_checked_in=True & heat_count=2 (5 checked-in -> 2 heats: 2 & 3)
    regen_res = org_client.post(
        heats_url,
        {
            "action": "generate",
            "round_number": 1,
            "heat_count": 2,
            "only_checked_in": True,
            "replace_existing_round": True,
        },
        format="json",
    )
    assert regen_res.status_code == 201, regen_res.content
    assert len(regen_res.data["heats"]) == 2
    assert sorted(len(h["participant_registration_ids"]) for h in regen_res.data["heats"]) == [2, 3]
    h1, h2 = regen_res.data["heats"]

    # Manual create with client UUIDv4
    manual_id = uuid.uuid4()
    create_res = org_client.post(
        heats_url,
        {
            "action": "create",
            "id": str(manual_id),
            "round_number": 1,
            "heat_number": 3,
            "label": "Heat 3 Extra",
            "is_final": False,
            "participant_registration_ids": [str(regs[5].id), str(regs[6].id)],
        },
        format="json",
    )
    assert create_res.status_code == 201, create_res.content
    created_ids = [h["id"] for h in create_res.data["heats"]]
    assert str(manual_id) in created_ids

    # Invalid registration UUID (foreign category) rejected
    bad_reg_res = org_client.patch(
        f"/api/v1/podium-heats/{manual_id}/",
        {"participant_registration_ids": [str(foreign_reg.id)]},
        format="json",
    )
    assert bad_reg_res.status_code == 400

    # Qualifier not in participant_registration_ids rejected
    bad_qual_res = org_client.patch(
        f"/api/v1/podium-heats/{manual_id}/",
        {"qualifier_registration_ids": [str(regs[0].id)]},
        format="json",
    )
    assert bad_qual_res.status_code == 400

    # Delete manual extra heat
    del_res = org_client.delete(f"/api/v1/podium-heats/{manual_id}/")
    assert del_res.status_code == 204
    assert not DirectPodiumHeat.objects.filter(pk=manual_id).exists()

    # Mark qualifiers on h1 & h2 (including overlap sanity via direct advance)
    q1 = h1["participant_registration_ids"][:2]
    q2 = h2["participant_registration_ids"][:2]
    assert (
        org_client.patch(
            f"/api/v1/podium-heats/{h1['id']}/",
            {"qualifier_registration_ids": q1, "status": "IN_PROGRESS", "notes": "Fast heat"},
            format="json",
        ).status_code
        == 200
    )
    assert (
        org_client.patch(
            f"/api/v1/podium-heats/{h2['id']}/",
            {"qualifier_registration_ids": q2, "status": "IN_PROGRESS"},
            format="json",
        ).status_code
        == 200
    )

    # Advance into balanced semifinal heats (round 2)
    semi_res = org_client.post(
        advance_url,
        {"from_round_number": 1, "as_final": False, "heat_size": 2, "label": "Semi"},
        format="json",
    )
    assert semi_res.status_code == 201, semi_res.content
    r1_after = [h for h in semi_res.data["heats"] if h["round_number"] == 1]
    r2_heats = [h for h in semi_res.data["heats"] if h["round_number"] == 2]
    assert all(h["status"] == "COMPLETED" for h in r1_after)
    assert len(r2_heats) == 2

    # Mark qualifiers in round 2 and advance to Final (round 3)
    for semi in r2_heats:
        assert (
            org_client.patch(
                f"/api/v1/podium-heats/{semi['id']}/",
                {"qualifier_registration_ids": semi["participant_registration_ids"][:1]},
                format="json",
            ).status_code
            == 200
        )
    final_res = org_client.post(
        advance_url,
        {"from_round_number": 2, "as_final": True, "label": "Grand Final"},
        format="json",
    )
    assert final_res.status_code == 201, final_res.content
    r3_heats = [h for h in final_res.data["heats"] if h["round_number"] == 3]
    assert len(r3_heats) == 1
    assert r3_heats[0]["is_final"] is True
    assert r3_heats[0]["label"] == "Grand Final"
    assert len(r3_heats[0]["participant_registration_ids"]) == 2


def test_direct_podium_public_publication_winners_and_medals(env: dict[str, Any]) -> None:
    _set_module_live(env["mod_f"])
    festival = env["festival"]
    cat_f = env["cat_f"]
    participants = _make_podium_participants(cat_f, 4, prefix="pub")
    (p1, r1), (p2, r2), (p3, r3), (p4, r4) = participants
    p1.directory_opt_in = True
    p1.save(update_fields=["directory_opt_in"])
    p4.directory_opt_in = True
    p4.save(update_fields=["directory_opt_in"])

    org_client = _client_for(env["org_user"])
    res = org_client.put(
        f"/api/v1/categories/{cat_f.id}/podium/",
        {
            "places": [
                {"rank": 1, "registration_id": str(r1.id), "result_note": "10.8s"},
                {"rank": 2, "registration_id": str(r2.id), "result_note": "11.1s"},
                {"rank": 3, "registration_id": str(r3.id), "result_note": "11.5s"},
                {"rank": 3, "registration_id": str(r4.id), "result_note": "11.5s"},
            ],
            "publish": True,
        },
        format="json",
    )
    assert res.status_code == 200, res.content

    anon = APIClient()
    # CategoryDetailView includes podium with tied ranks & result_note
    cat_detail = anon.get(f"/api/v1/categories/{cat_f.id}/")
    assert cat_detail.status_code == 200, cat_detail.content
    assert [
        (p["rank"], p["registration_id"], p["result_note"]) for p in cat_detail.data["podium"]
    ] == [
        (1, str(r1.id), "10.8s"),
        (2, str(r2.id), "11.1s"),
        (3, str(r3.id), "11.5s"),
        (3, str(r4.id), "11.5s"),
    ]

    # FestivalWinnersView includes the published Direct Podium
    winners_res = anon.get(f"/api/v1/festivals/{festival.slug}/winners/")
    assert winners_res.status_code == 200, winners_res.content
    entry = next(w for w in winners_res.data if w["category_id"] == str(cat_f.id))
    assert [(p["rank"], p["result_note"]) for p in entry["places"]] == [
        (1, "10.8s"),
        (2, "11.1s"),
        (3, "11.5s"),
        (3, "11.5s"),
    ]

    # MemberMedalsView exposes medals for tied 3rd-place winners too
    medals_p1 = org_client.get(f"/api/v1/members/{p1.id}/medals/")
    assert medals_p1.status_code == 200, medals_p1.content
    assert medals_p1.data["medals"][0]["rank"] == 1

    medals_p4 = org_client.get(f"/api/v1/members/{p4.id}/medals/")
    assert medals_p4.status_code == 200, medals_p4.content
    assert medals_p4.data["medals"][0]["rank"] == 3


def test_direct_podium_rbac_and_live_guard(env: dict[str, Any]) -> None:
    cat_f = env["cat_f"]
    mod_f = env["mod_f"]
    participants = _make_podium_participants(cat_f, 3, prefix="rbac")
    r1 = participants[0][1]

    # Assign a dedicated scorer strictly to mod_f
    mod_f_scorer_user, mod_f_scorer = _make_member("s30-scorer-f@example.test", "Scorer F")
    assign_role(mod_f_scorer, RoleAssignment.Role.SCORER, scope_module_id=mod_f.id)

    heats_url = f"/api/v1/categories/{cat_f.id}/heats/"
    podium_url = f"/api/v1/categories/{cat_f.id}/podium/"

    # Forbidden roles: anonymous, plain member, Judge, unassigned Scorer (mod_a)
    for client in (
        APIClient(),
        _client_for(env["plain_user"]),
        _client_for(env["judge_user"]),
        _client_for(env["scorer_user"]),
    ):
        assert client.get(heats_url).status_code == 403
        assert (
            client.post(
                heats_url, {"action": "create", "round_number": 1}, format="json"
            ).status_code
            == 403
        )
        assert client.get(podium_url).status_code == 403
        assert (
            client.put(
                podium_url,
                {"places": [{"rank": 1, "registration_id": str(r1.id)}], "publish": True},
                format="json",
            ).status_code
            == 403
        )

    # Live guard: mod_f is currently UPCOMING -> assigned scorer blocked on write
    scorer_f_client = _client_for(mod_f_scorer_user)
    not_live_res = scorer_f_client.put(
        podium_url,
        {"places": [{"rank": 1, "registration_id": str(r1.id)}], "publish": True},
        format="json",
    )
    assert not_live_res.status_code == 409
    assert not_live_res.data.get("code") == "activity_not_live"

    # Once LIVE, assigned Scorer, Organizer, and Global Admin succeed
    _set_module_live(mod_f)
    assert scorer_f_client.get(heats_url).status_code == 200
    create_res = scorer_f_client.post(
        heats_url,
        {
            "action": "create",
            "round_number": 1,
            "heat_number": 1,
            "participant_registration_ids": [str(r1.id)],
        },
        format="json",
    )
    assert create_res.status_code == 201, create_res.content
    heat_id = create_res.data["heats"][0]["id"]
    assert (
        scorer_f_client.patch(
            f"/api/v1/podium-heats/{heat_id}/", {"label": "Scorer Heat"}, format="json"
        ).status_code
        == 200
    )
    assert (
        scorer_f_client.put(
            podium_url,
            {"places": [{"rank": 1, "registration_id": str(r1.id)}], "publish": False},
            format="json",
        ).status_code
        == 200
    )
    assert (
        _client_for(env["org_user"]).delete(f"/api/v1/podium-heats/{heat_id}/").status_code == 204
    )
    assert _client_for(env["admin_user"]).get(podium_url).status_code == 200


def test_offline_bundle_and_sync_pull_privacy_gating(env: dict[str, Any]) -> None:
    _set_module_live(env["mod_f"])
    festival = env["festival"]
    cat_f = env["cat_f"]
    cat_a = env["cat_a"]
    participants_f = _make_podium_participants(cat_f, 2, prefix="privf")
    participants_a = _make_podium_participants(cat_a, 2, prefix="priva")
    rf1 = participants_f[0][1]
    ra1 = participants_a[0][1]

    secret_heat_note = "SENTINEL-HEAT-STAFF-ONLY-NOTE"
    DirectPodiumHeat.objects.create(
        category=cat_f,
        round_number=1,
        heat_number=1,
        label="Private Heat",
        participant_registration_ids=[str(rf1.id)],
        notes=secret_heat_note,
    )
    # Unpublished podium on cat_f
    CategoryPodium.objects.create(category=cat_f, rank=1, registration=rf1, result_note="draft")
    cat_f.winners_published = False
    cat_f.save(update_fields=["winners_published"])

    # Published podium on cat_a
    CategoryPodium.objects.create(category=cat_a, rank=1, registration=ra1, result_note="12.0s")
    cat_a.winners_published = True
    cat_a.save(update_fields=["winners_published"])

    bundle_url = f"/api/v1/festivals/{festival.slug}/offline-bundle/"
    pull_url = "/api/v1/sync/pull/"

    # Anonymous & plain member on offline-bundle: zero podium_heats & zero unpublished podiums
    for client in (APIClient(), _client_for(env["plain_user"])):
        b_res = client.get(bundle_url)
        assert b_res.status_code == 200, b_res.content
        assert b_res.data["podium_heats"] == []
        assert secret_heat_note not in json.dumps(b_res.data, default=str)
        pub_cat_ids = {p["category_id"] for p in b_res.data["category_podiums"]}
        assert str(cat_f.id) not in pub_cat_ids
        assert str(cat_a.id) in pub_cat_ids

    # Plain member & judge on sync/pull: zero podium_heats & zero unpublished podiums
    for client in (_client_for(env["plain_user"]), _client_for(env["judge_user"])):
        p_res = client.get(pull_url)
        assert p_res.status_code == 200, p_res.content
        assert p_res.data["podium_heats"] == []
        assert secret_heat_note not in json.dumps(p_res.data, default=str)
        pull_cat_ids = {p["category_id"] for p in p_res.data["category_podiums"]}
        assert str(cat_f.id) not in pull_cat_ids
        assert str(cat_a.id) in pull_cat_ids

    # Organizer on both offline-bundle & sync/pull sees heats + unpublished podium
    org_client = _client_for(env["org_user"])
    org_bundle = org_client.get(bundle_url)
    assert org_bundle.status_code == 200, org_bundle.content
    assert len(org_bundle.data["podium_heats"]) == 1
    assert org_bundle.data["podium_heats"][0]["notes"] == secret_heat_note
    assert {p["category_id"] for p in org_bundle.data["category_podiums"]} >= {
        str(cat_f.id),
        str(cat_a.id),
    }

    org_pull = org_client.get(pull_url)
    assert org_pull.status_code == 200, org_pull.content
    assert len(org_pull.data["podium_heats"]) == 1
    assert org_pull.data["podium_heats"][0]["notes"] == secret_heat_note
    assert str(cat_f.id) in {p["category_id"] for p in org_pull.data["category_podiums"]}


def test_sync_push_direct_podium_heat_collisions_and_conflicts(env: dict[str, Any]) -> None:
    _set_module_live(env["mod_f"])
    cat_f = env["cat_f"]
    participants = _make_podium_participants(cat_f, 3, prefix="sync")
    r1, r2, r3 = [r for _, r in participants]

    scorer_f_user, scorer_f = _make_member("s30-sync-scorer@example.test", "Sync Scorer")
    assign_role(scorer_f, RoleAssignment.Role.SCORER, scope_module_id=env["mod_f"].id)
    scorer_client = _client_for(scorer_f_user)
    org_client = _client_for(env["org_user"])
    push_url = "/api/v1/sync/push/"

    # 1. Offline create DirectPodiumHeat with client UUIDv4
    heat_uuid = uuid.uuid4()
    res_create = scorer_client.post(
        push_url,
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "DirectPodiumHeat",
                    "entity_id": str(heat_uuid),
                    "operation": "UPSERT",
                    "base_version": 0,
                    "payload": {
                        "category_id": str(cat_f.id),
                        "round_number": 1,
                        "heat_number": 1,
                        "label": "Offline Heat 1",
                        "participant_registration_ids": [str(r1.id), str(r2.id)],
                        "qualifier_registration_ids": [str(r1.id)],
                    },
                    "field_timestamps": {
                        "label": "2026-12-28T10:00:00Z",
                        "participant_registration_ids": "2026-12-28T10:00:00Z",
                        "qualifier_registration_ids": "2026-12-28T10:00:00Z",
                    },
                }
            ]
        },
        format="json",
    )
    assert res_create.status_code == 200, res_create.content
    assert res_create.data["results"][0]["status"] == "APPLIED"
    assert res_create.data["results"][0]["entity_id"] == str(heat_uuid)

    # 2. Collision with DIFFERENT UUIDv4 on same (category, round_number, heat_number) -> NO 500!
    colliding_uuid = uuid.uuid4()
    res_collide = org_client.post(
        push_url,
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "DirectPodiumHeat",
                    "entity_id": str(colliding_uuid),
                    "operation": "UPSERT",
                    "base_version": 0,
                    "payload": {
                        "category_id": str(cat_f.id),
                        "round_number": 1,
                        "heat_number": 1,
                        "label": "Colliding Heat 1",
                        "participant_registration_ids": [str(r1.id), str(r2.id), str(r3.id)],
                    },
                    "field_timestamps": {
                        "label": "2026-12-28T10:05:00Z",
                        "participant_registration_ids": "2026-12-28T10:05:00Z",
                    },
                }
            ]
        },
        format="json",
    )
    assert res_collide.status_code == 200, res_collide.content
    assert res_collide.data["results"][0]["status"] in (
        "APPLIED",
        "MERGED_WITH_CONFLICT",
        "REJECTED_INVALID",
    )
    assert (
        DirectPodiumHeat.objects.filter(category=cat_f, round_number=1, heat_number=1).count() == 1
    )
    assert SyncConflict.objects.filter(
        entity_type="DirectPodiumHeat",
        entity_id=heat_uuid,
        resolution_status=SyncConflict.ResolutionStatus.OPEN,
    ).exists()

    # 3. CategoryPodium: unrelated EventCategory edit bumping version must NOT false-conflict
    cat_f.name = "Zeta Heats Renamed"
    cat_f.version += 1
    cat_f.save(update_fields=["name", "version", "updated_at"])
    stale_base_version = cat_f.version - 1

    res_podium_no_false_conflict = scorer_client.post(
        push_url,
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "CategoryPodium",
                    "entity_id": str(cat_f.id),
                    "operation": "UPSERT",
                    "base_version": stale_base_version,
                    "payload": {
                        "podium_places": [
                            {"rank": 1, "registration_id": str(r1.id), "result_note": "11.1s"}
                        ],
                        "winners_published": True,
                    },
                    "field_timestamps": {
                        "podium_places": "2026-12-28T11:00:00Z",
                        "winners_published": "2026-12-28T11:00:00Z",
                    },
                }
            ]
        },
        format="json",
    )
    assert res_podium_no_false_conflict.status_code == 200, res_podium_no_false_conflict.content
    assert res_podium_no_false_conflict.data["results"][0]["status"] == "APPLIED"
    assert res_podium_no_false_conflict.data["results"][0]["conflict_id"] is None
    assert not SyncConflict.objects.filter(
        entity_type="CategoryPodium",
        entity_id=cat_f.id,
        resolution_status=SyncConflict.ResolutionStatus.OPEN,
    ).exists()

    # 4. Concurrent CategoryPodium offline edit -> OPEN SyncConflict
    cat_f.refresh_from_db()
    conflict_base_version = cat_f.version - 1
    res_podium_conflict = org_client.post(
        push_url,
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "CategoryPodium",
                    "entity_id": str(cat_f.id),
                    "operation": "UPSERT",
                    "base_version": conflict_base_version,
                    "payload": {
                        "podium_places": [
                            {"rank": 1, "registration_id": str(r2.id), "result_note": "11.0s"}
                        ],
                        "winners_published": True,
                    },
                    "field_timestamps": {
                        "podium_places": "2026-12-28T11:05:00Z",
                        "winners_published": "2026-12-28T11:05:00Z",
                    },
                }
            ]
        },
        format="json",
    )
    assert res_podium_conflict.status_code == 200, res_podium_conflict.content
    assert res_podium_conflict.data["results"][0]["status"] == "MERGED_WITH_CONFLICT"
    assert SyncConflict.objects.filter(
        entity_type="CategoryPodium",
        entity_id=cat_f.id,
        resolution_status=SyncConflict.ResolutionStatus.OPEN,
    ).exists()


# --- Phase 4 (T020): Locked Stage Calling Queue, Staff Gating & Backstage Sync -----------------


def _setup_stage_performances(
    cat: EventCategory, count: int = 3, *, prefix: str = "stg"
) -> list[tuple[User, MemberProfile, EventRegistration, PerformanceEntry]]:
    rows: list[tuple[User, MemberProfile, EventRegistration, PerformanceEntry]] = []
    for idx in range(1, count + 1):
        user, profile = _make_member(
            f"s30-{prefix}-{idx}@example.test",
            f"Performer {prefix.upper()} {idx}",
            full_name_hi=f"कलाकार {idx}",
            village=f"Stage Zone {idx}",
            village_hi=f"मंच क्षेत्र {idx}",
        )
        reg = EventRegistration.objects.create(category=cat, member=profile)
        perf = PerformanceEntry.objects.create(
            category=cat,
            registration=reg,
            order_number=idx,
            title_or_topic=f"Item {idx}",
            status=PerformanceEntry.Status.SCHEDULED,
        )
        rows.append((user, profile, reg, perf))
    return rows


def test_calling_queue_configure_rbac_reorder_validation_and_history(env: dict[str, Any]) -> None:
    cat_c = env["cat_c"]
    cat_e = env["cat_e"]
    cat_c.calling_queue_locked = False
    cat_c.calling_queue_locked_at = None
    cat_c.calling_slot_duration_minutes = None
    cat_c.save(
        update_fields=[
            "calling_queue_locked",
            "calling_queue_locked_at",
            "calling_slot_duration_minutes",
        ]
    )

    rows = _setup_stage_performances(cat_c, 3, prefix="cfg")
    _, _, _, p1 = rows[0]
    _, _, _, p2 = rows[1]
    _, _, _, p3 = rows[2]

    _, foreign_m = _make_member("s30-cfg-foreign@example.test", "Foreign Performer")
    foreign_reg = EventRegistration.objects.create(category=cat_e, member=foreign_m)
    foreign_perf = PerformanceEntry.objects.create(
        category=cat_e, registration=foreign_reg, order_number=1
    )

    url = f"/api/v1/categories/{cat_c.id}/calling-queue/"
    payload = {
        "ordered_entry_ids": [str(p3.id), str(p1.id), str(p2.id)],
        "calling_queue_locked": True,
        "calling_session_starts_at": "2026-12-28T19:00:00+05:30",
        "calling_slot_duration_minutes": 6,
        "calling_stage_label": "Grand Stage",
        "calling_stage_label_hi": "भव्य मंच",
    }

    # 403 for anonymous, plain member, Judge (even assigned to mod_c), and Scorer
    for client in (
        APIClient(),
        _client_for(env["plain_user"]),
        _client_for(env["judge_user"]),
        _client_for(env["scorer_user"]),
    ):
        assert client.put(url, payload, format="json").status_code == 403

    org_client = _client_for(env["org_user"])
    # Duration bounds (0, 181 -> 400)
    for bad_dur in (0, 181):
        res_bad = org_client.put(
            url, {**payload, "calling_slot_duration_minutes": bad_dur}, format="json"
        )
        assert res_bad.status_code == 400, res_bad.content

    # Foreign entry ID rejected (400)
    res_foreign = org_client.put(
        url, {**payload, "ordered_entry_ids": [str(p1.id), str(foreign_perf.id)]}, format="json"
    )
    assert res_foreign.status_code == 400, res_foreign.content

    # Organizer locks & atomically reorders 1..3
    res_ok = org_client.put(url, payload, format="json")
    assert res_ok.status_code == 200, res_ok.content
    cat_c.refresh_from_db()
    assert cat_c.calling_queue_locked is True
    assert cat_c.calling_queue_locked_at is not None
    assert cat_c.calling_slot_duration_minutes == 6
    assert cat_c.calling_stage_label == "Grand Stage"
    assert cat_c.calling_stage_label_hi == "भव्य मंच"

    p1.refresh_from_db()
    p2.refresh_from_db()
    p3.refresh_from_db()
    assert (p3.order_number, p1.order_number, p2.order_number) == (1, 2, 3)

    assert HistoryEntry.objects.filter(
        action="event.calling_queue.update", target_id=str(cat_c.id)
    ).exists()

    # Global Admin unlocks -> calling_queue_locked_at cleared
    admin_res = _client_for(env["admin_user"]).put(
        url, {"calling_queue_locked": False}, format="json"
    )
    assert admin_res.status_code == 200, admin_res.content
    cat_c.refresh_from_db()
    assert cat_c.calling_queue_locked is False
    assert cat_c.calling_queue_locked_at is None


def test_calling_queue_lock_enforces_409_on_populate_and_order_edit(env: dict[str, Any]) -> None:
    _set_module_live(env["mod_c"])
    cat_c = env["cat_c"]
    rows = _setup_stage_performances(cat_c, 2, prefix="lck")
    _, _, _, p1 = rows[0]

    org_client = _client_for(env["org_user"])
    populate_url = f"/api/v1/categories/{cat_c.id}/populate-lineup/"
    perf_url = f"/api/v1/performances/{p1.id}/"

    # cat_c starts locked in env fixture
    assert cat_c.calling_queue_locked is True
    pop_locked = org_client.post(populate_url, {}, format="json")
    assert pop_locked.status_code == 409, pop_locked.content
    assert pop_locked.data.get("code") == "calling_queue_locked"

    patch_locked = org_client.patch(perf_url, {"order_number": 5}, format="json")
    assert patch_locked.status_code == 409, patch_locked.content
    assert patch_locked.data.get("code") == "calling_queue_locked"

    # Unlocking allows both populate and individual order_number edit
    assert (
        org_client.put(
            f"/api/v1/categories/{cat_c.id}/calling-queue/",
            {"calling_queue_locked": False},
            format="json",
        ).status_code
        == 200
    )
    assert org_client.post(populate_url, {}, format="json").status_code in (200, 201)
    assert org_client.patch(perf_url, {"order_number": 5}, format="json").status_code == 200


def test_calling_slot_duration_staff_gating_and_confirmed_slots(env: dict[str, Any]) -> None:
    _set_module_live(env["mod_c"])
    festival = env["festival"]
    cat_c = env["cat_c"]
    mod_c = env["mod_c"]
    assert cat_c.calling_queue_locked is True
    assert cat_c.calling_slot_duration_minutes == 5

    rows = _setup_stage_performances(cat_c, 3, prefix="slot")
    u1, _, r1, p1 = rows[0]
    u2, _, r2, p2 = rows[1]
    p1.status = PerformanceEntry.Status.PERFORMING
    p1.save(update_fields=["status"])
    p2.status = PerformanceEntry.Status.UP_NEXT
    p2.save(update_fields=["status"])

    scorer_c_user, scorer_c = _make_member("s30-scorer-c@example.test", "Scorer C")
    assign_role(scorer_c, RoleAssignment.Role.SCORER, scope_module_id=mod_c.id)

    cat_url = f"/api/v1/categories/{cat_c.id}/"
    bundle_url = f"/api/v1/festivals/{festival.slug}/offline-bundle/"
    pull_url = "/api/v1/sync/pull/"

    # Hidden (None) for anonymous, plain member, and Judge
    for client in (APIClient(), _client_for(env["plain_user"]), _client_for(env["judge_user"])):
        c_res = client.get(cat_url)
        assert c_res.status_code == 200, c_res.content
        assert c_res.data["calling_slot_duration_minutes"] is None
        assert c_res.data["calling_queue_locked"] is True
        assert c_res.data["now_on_stage_slot"] == 1
        assert c_res.data["up_next_slot"] == 2

        b_res = client.get(bundle_url)
        assert b_res.status_code == 200, b_res.content
        b_cat = next(c for c in b_res.data["categories"] if c["id"] == str(cat_c.id))
        assert b_cat["calling_slot_duration_minutes"] is None

    for client in (_client_for(env["plain_user"]), _client_for(env["judge_user"])):
        p_res = client.get(pull_url)
        assert p_res.status_code == 200, p_res.content
        p_cat = next(c for c in p_res.data["categories"] if c["id"] == str(cat_c.id))
        assert p_cat["calling_slot_duration_minutes"] is None

    # Visible (5) for assigned Scorer, Organizer, and Global Admin
    for client in (
        _client_for(scorer_c_user),
        _client_for(env["org_user"]),
        _client_for(env["admin_user"]),
    ):
        assert client.get(cat_url).data["calling_slot_duration_minutes"] == 5
        b_cat = next(
            c for c in client.get(bundle_url).data["categories"] if c["id"] == str(cat_c.id)
        )
        assert b_cat["calling_slot_duration_minutes"] == 5
        p_cat = next(c for c in client.get(pull_url).data["categories"] if c["id"] == str(cat_c.id))
        assert p_cat["calling_slot_duration_minutes"] == 5

    # Confirmed slot fields on my-sheet-status & me/entries (ZERO duration)
    u2_client = _client_for(u2)
    me_res = u2_client.get("/api/v1/me/entries/")
    assert me_res.status_code == 200, me_res.content
    me_entry = next(e for e in me_res.data if str(e["registration_id"]) == str(r2.id))
    assert me_entry["calling_slot_number"] == 2
    assert me_entry["calling_session_starts_at"] is not None
    assert me_entry["calling_stage_label"] == "Main Stage"
    assert me_entry["calling_stage_label_hi"] == "मुख्य मंच"
    assert me_entry["calling_entry_status"] == "UP_NEXT"
    assert me_entry["calling_now_on_stage_slot"] == 1
    assert "calling_slot_duration_minutes" not in me_entry

    sheet_res = u2_client.get(f"/api/v1/festivals/{festival.slug}/my-sheet-status/")
    assert sheet_res.status_code == 200, sheet_res.content
    sheet_entry = next(
        e for e in sheet_res.data["my_entries"] if str(e["registration_id"]) == str(r2.id)
    )
    assert sheet_entry["calling_slot_number"] == 2
    assert sheet_entry["calling_session_starts_at"] is not None
    assert sheet_entry["calling_stage_label"] == "Main Stage"
    assert sheet_entry["calling_stage_label_hi"] == "मुख्य मंच"
    assert sheet_entry["calling_entry_status"] == "UP_NEXT"
    assert sheet_entry["calling_now_on_stage_slot"] == 1
    assert "calling_slot_duration_minutes" not in sheet_entry

    # Unlocked queue emits None/empty confirmed slot fields
    cat_c.calling_queue_locked = False
    cat_c.save(update_fields=["calling_queue_locked"])
    u1_entry = next(
        e
        for e in _client_for(u1).get("/api/v1/me/entries/").data
        if str(e["registration_id"]) == str(r1.id)
    )
    assert u1_entry["calling_slot_number"] is None
    assert u1_entry["calling_entry_status"] is None
    assert u1_entry["calling_now_on_stage_slot"] is None


def test_stage_status_endpoint_and_offline_scorer_sync_permissions(env: dict[str, Any]) -> None:
    cat_c = env["cat_c"]
    mod_c = env["mod_c"]
    rows = _setup_stage_performances(cat_c, 3, prefix="stgs")
    _, _, _, p1 = rows[0]
    _, _, _, p2 = rows[1]
    _, _, _, p3 = rows[2]

    scorer_c_user, scorer_c = _make_member("s30-stgs-scorer@example.test", "Stage Scorer C")
    assign_role(scorer_c, RoleAssignment.Role.SCORER, scope_module_id=mod_c.id)
    scorer_c_client = _client_for(scorer_c_user)

    stage_url_1 = f"/api/v1/performances/{p1.id}/stage-status/"
    stage_url_2 = f"/api/v1/performances/{p2.id}/stage-status/"
    stage_url_3 = f"/api/v1/performances/{p3.id}/stage-status/"

    # 403 for Judge, plain member, unassigned Scorer (mod_a), and anonymous
    for client in (
        APIClient(),
        _client_for(env["plain_user"]),
        _client_for(env["judge_user"]),
        _client_for(env["scorer_user"]),
    ):
        assert client.post(stage_url_1, {"status": "UP_NEXT"}, format="json").status_code == 403

    # 409 activity_not_live when mod_c is UPCOMING (both REST & offline sync)
    not_live = scorer_c_client.post(stage_url_1, {"status": "UP_NEXT"}, format="json")
    assert not_live.status_code == 409, not_live.content
    assert not_live.data.get("code") == "activity_not_live"

    sync_not_live = scorer_c_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "PerformanceEntry",
                    "entity_id": str(p1.id),
                    "operation": "UPSERT",
                    "base_version": p1.version,
                    "payload": {"status": "UP_NEXT"},
                    "field_timestamps": {"status": "2026-12-28T12:00:00Z"},
                }
            ]
        },
        format="json",
    )
    assert sync_not_live.status_code == 200
    assert sync_not_live.data["results"][0]["status"] == "REJECTED_FORBIDDEN"
    assert sync_not_live.data["results"][0]["error_code"] == "activity_not_live"

    # Once LIVE: one-tap transitions + auto_complete_current=True
    _set_module_live(mod_c)
    r_up = scorer_c_client.post(stage_url_2, {"status": "UP_NEXT"}, format="json")
    assert r_up.status_code == 200, r_up.content
    assert r_up.data["up_next_slot"] == 2

    r_on1 = scorer_c_client.post(
        stage_url_1, {"status": "PERFORMING", "auto_complete_current": True}, format="json"
    )
    assert r_on1.status_code == 200, r_on1.content
    assert r_on1.data["now_on_stage_slot"] == 1
    assert r_on1.data["up_next_slot"] == 2

    r_on2 = scorer_c_client.post(
        stage_url_2, {"status": "PERFORMING", "auto_complete_current": True}, format="json"
    )
    assert r_on2.status_code == 200, r_on2.content
    p1.refresh_from_db()
    assert p1.status == PerformanceEntry.Status.COMPLETED
    assert r_on2.data["now_on_stage_slot"] == 2

    r_abs = _client_for(env["org_user"]).post(stage_url_3, {"status": "ABSENT"}, format="json")
    assert r_abs.status_code == 200
    p3.refresh_from_db()
    assert p3.status == PerformanceEntry.Status.ABSENT

    # Offline status-only sync (incl. UP_NEXT) succeeds for scoped Scorer when LIVE
    p3.refresh_from_db()
    sync_ok = scorer_c_client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "PerformanceEntry",
                    "entity_id": str(p3.id),
                    "operation": "UPSERT",
                    "base_version": p3.version,
                    "payload": {"status": "UP_NEXT"},
                    "field_timestamps": {"status": "2026-12-28T12:10:00Z"},
                }
            ]
        },
        format="json",
    )
    assert sync_ok.status_code == 200, sync_ok.content
    assert sync_ok.data["results"][0]["status"] == "APPLIED"
    p3.refresh_from_db()
    assert p3.status == PerformanceEntry.Status.UP_NEXT

    # Structural field edits via sync MUST be rejected for scoped Scorer
    for bad_payload in (
        {"order_number": 99},
        {"title_or_topic": "Hijacked"},
        {"award_label": "Gold"},
        {"remarks": "Staff note"},
        {"status": "COMPLETED", "order_number": 1},
    ):
        res_bad = scorer_c_client.post(
            "/api/v1/sync/push/",
            {
                "mutations": [
                    {
                        "mutation_id": str(uuid.uuid4()),
                        "entity_type": "PerformanceEntry",
                        "entity_id": str(p3.id),
                        "operation": "UPSERT",
                        "base_version": p3.version,
                        "payload": bad_payload,
                        "field_timestamps": {k: "2026-12-28T12:15:00Z" for k in bad_payload},
                    }
                ]
            },
            format="json",
        )
        assert res_bad.status_code == 200
        assert res_bad.data["results"][0]["status"] == "REJECTED_FORBIDDEN", bad_payload


def test_podium_and_heat_refusals_carry_stable_codes(env: dict[str, Any]) -> None:
    """Spec 030 T025: every podium/heat refusal names a code the web can translate."""
    _set_module_live(env["mod_f"])
    cat_f = env["cat_f"]
    regs = [r for _, r in _make_podium_participants(cat_f, 6, prefix="codes")]
    org_client = _client_for(env["org_user"])
    podium_url = f"/api/v1/categories/{cat_f.id}/podium/"

    def put_code(places: list[dict[str, Any]]) -> str:
        res = org_client.put(podium_url, {"places": places, "publish": True}, format="json")
        assert res.status_code == 400, res.content
        return str(res.data.get("code"))

    assert put_code([{"rank": 1, "registration_id": str(uuid.uuid4())}]) == (
        "podium_entry_not_active"
    )
    assert (
        put_code(
            [
                {"rank": 1, "registration_id": str(regs[0].id)},
                {"rank": 2, "registration_id": str(regs[0].id)},
            ]
        )
        == "podium_duplicate_entry"
    )
    assert (
        put_code([{"rank": 1, "registration_id": str(r.id)} for r in regs[:5]])
        == "podium_too_many_tied"
    )

    push_url = "/api/v1/sync/push/"

    def push(client: APIClient, mutation: dict[str, Any]) -> dict[str, Any]:
        res = client.post(
            push_url,
            {"mutations": [{"mutation_id": str(uuid.uuid4()), "operation": "UPSERT", **mutation}]},
            format="json",
        )
        assert res.status_code == 200, res.content
        return res.data["results"][0]

    cat_f.refresh_from_db()
    podium_mutation = {
        "entity_type": "CategoryPodium",
        "entity_id": str(cat_f.id),
        "base_version": cat_f.version,
        "field_timestamps": {
            "podium_places": "2026-12-28T12:00:00Z",
            "winners_published": "2026-12-28T12:00:00Z",
        },
    }
    bad_rank = push(
        org_client,
        {
            **podium_mutation,
            "payload": {
                "podium_places": [{"rank": 5, "registration_id": str(regs[0].id)}],
                "winners_published": True,
            },
        },
    )
    assert bad_rank["status"] == "REJECTED_INVALID"
    assert bad_rank["detail"] == "invalid_podium_rank"

    duplicate = push(
        org_client,
        {
            **podium_mutation,
            "payload": {
                "podium_places": [
                    {"rank": 1, "registration_id": str(regs[0].id)},
                    {"rank": 2, "registration_id": str(regs[0].id)},
                ],
                "winners_published": True,
            },
        },
    )
    assert duplicate["status"] == "REJECTED_INVALID"
    assert duplicate["detail"] == "podium_duplicate_entry"

    member_user, _ = _make_member("s30-codes-member@example.test", "Plain Member")
    forbidden = push(
        _client_for(member_user),
        {
            **podium_mutation,
            "payload": {
                "podium_places": [{"rank": 1, "registration_id": str(regs[0].id)}],
                "winners_published": True,
            },
        },
    )
    assert forbidden["status"] == "REJECTED_FORBIDDEN"
    assert forbidden["detail"] == "forbidden"

    bad_heat = push(
        org_client,
        {
            "entity_type": "DirectPodiumHeat",
            "entity_id": str(uuid.uuid4()),
            "base_version": 0,
            "payload": {
                "category_id": str(cat_f.id),
                "round_number": "first",
                "heat_number": 1,
                "participant_registration_ids": [str(regs[0].id)],
            },
            "field_timestamps": {},
        },
    )
    assert bad_heat["status"] == "REJECTED_INVALID"
    assert bad_heat["detail"] == "invalid_round_number"
