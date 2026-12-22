"""Spec 028 (US1 & US3) tests: fees, privacy, deadlines, caps & prompts."""

from __future__ import annotations

import datetime
import uuid
from typing import Any

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment, User
from accounts.services.roles import assign_role
from core.history import CHANGED
from core.history import diff as history_diff
from events.models import (
    ActivityModule,
    EventCategory,
    EventInfo,
    EventRegistration,
    Festival,
    RegistrationRequest,
    Team,
    TeamMember,
)
from events.services.caps import evaluate_member_combined_caps, evaluate_selection_caps
from events.services.cash_sheet import cash_sheet
from events.tests.intake_client import IntakeClient


def _make_member(
    email: str,
    full_name: str,
    *,
    full_name_hi: str = "",
    village: str = "Village A",
    phone: str = "+919800000001",
    dob: datetime.date | None = datetime.date(1998, 5, 10),
    gender: str = MemberProfile.Gender.MALE,
) -> tuple[User, MemberProfile]:
    user = User.objects.create_user(email=email)
    profile = MemberProfile.objects.create(
        user=user,
        full_name=full_name,
        full_name_hi=full_name_hi,
        village_unit=village,
        phone=phone,
        email=email,
        date_of_birth=dob,
        gender=gender,
    )
    return user, profile


def _make_guest(
    full_name: str,
    *,
    village: str = "Village B",
    phone: str = "",
) -> MemberProfile:
    return MemberProfile.objects.create(
        user=None,
        full_name=full_name,
        village_unit=village,
        phone=phone,
        is_guest_profile=True,
    )


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    cache.clear()


@pytest.fixture
def seed_env() -> dict[str, Any]:
    admin_user, admin = _make_member("s28-admin@example.test", "Site Admin", phone="+919100000001")
    assign_role(admin, RoleAssignment.Role.ADMIN)

    org_user, org = _make_member("s28-org@example.test", "Fest Organizer", phone="+919100000002")

    fest = Festival.objects.create(
        title="Spec 028 Fee Fest",
        title_hi="स्पेक 028 शुल्क उत्सव",
        is_published=True,
        public_intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
        fee_billing_basis=Festival.FeeBillingBasis.PER_ACTIVITY,
        fee_instructions="Pay at registration desk.",
        fee_instructions_hi="पंजीकरण काउंटर पर भुगतान करें।",
    )
    assign_role(org, RoleAssignment.Role.ORGANIZER, scope_festival_id=fest.id)

    mod_g1 = ActivityModule.objects.create(
        festival=fest,
        name="Game One",
        name_hi="खेल एक",
        slug="game-one",
        entry_fee_amount=100,
    )
    g1_singles = EventCategory.objects.create(
        module=mod_g1,
        name="Singles",
        name_hi="एकल",
        entry_type=EventCategory.EntryType.SOLO,
    )
    g1_doubles = EventCategory.objects.create(
        module=mod_g1,
        name="Doubles",
        name_hi="युगल",
        entry_type=EventCategory.EntryType.DOUBLES,
    )

    mod_g2 = ActivityModule.objects.create(
        festival=fest,
        name="Game Two",
        name_hi="खेल दो",
        slug="game-two",
        entry_fee_amount=100,
    )
    g2_solo = EventCategory.objects.create(
        module=mod_g2,
        name="Open",
        name_hi="ओपन",
        entry_type=EventCategory.EntryType.SOLO,
    )

    mod_free = ActivityModule.objects.create(
        festival=fest,
        name="Game Three Free",
        name_hi="खेल तीन निशुल्क",
        slug="game-three-free",
        entry_fee_amount=0,
    )
    g3_free = EventCategory.objects.create(
        module=mod_free,
        name="Showcase",
        name_hi="प्रस्तुति",
        entry_type=EventCategory.EntryType.SOLO,
    )

    return {
        "admin_user": admin_user,
        "admin": admin,
        "org_user": org_user,
        "org": org,
        "fest": fest,
        "mod_g1": mod_g1,
        "g1_singles": g1_singles,
        "g1_doubles": g1_doubles,
        "mod_g2": mod_g2,
        "g2_solo": g2_solo,
        "mod_free": mod_free,
        "g3_free": g3_free,
    }


@pytest.mark.django_db
def test_per_activity_vs_per_entry_billing_and_module_override(seed_env: dict[str, Any]) -> None:
    fest = seed_env["fest"]
    mod_g1 = seed_env["mod_g1"]
    seed_env["mod_g2"]

    u1, p1 = _make_member("s28-p1@example.test", "Player Alpha", phone="+919800000011")
    _, partner = _make_member("s28-p1b@example.test", "Player Partner", phone="+919800000012")

    reg_s = EventRegistration.objects.create(category=seed_env["g1_singles"], member=p1)
    team = Team.objects.create(category=seed_env["g1_doubles"], name="Alpha Duo")
    TeamMember.objects.create(team=team, member=p1)
    TeamMember.objects.create(team=team, member=partner)
    reg_d = EventRegistration.objects.create(category=seed_env["g1_doubles"], team=team)
    reg_g2 = EventRegistration.objects.create(category=seed_env["g2_solo"], member=p1)

    p1_client = IntakeClient()
    p1_client.force_authenticate(user=u1)
    org_client = IntakeClient()
    org_client.force_authenticate(user=seed_env["org_user"])

    my_status_url = f"/api/v1/festivals/{fest.slug}/my-sheet-status/"

    # Under PER_ACTIVITY default: Singles + Doubles in Game One count as 1 unit (₹100),
    # plus Game Two (₹100) => total_payable = 200 (NOT 300).
    assert p1_client.get(my_status_url).data["total_fee"] == 200
    invoice_url = f"/api/v1/festivals/{fest.slug}/my-invoice/"
    assert p1_client.get(invoice_url).data["total"] == 200

    # The partner owes for Game One only, and may see nobody else's amount.
    owed = {r["name"]: r["amount"] for r in cash_sheet(fest)["rows"]}
    assert owed == {p1.full_name: 200, partner.full_name: 100}

    # With one fee per entry in Game One, Singles and Doubles are two fees; Game Two stays one.
    mod_patch = org_client.patch(
        f"/api/v1/modules/{mod_g1.id}/", {"fee_billing_basis_override": "PER_ENTRY"}, format="json"
    )
    assert mod_patch.status_code == 200
    after = p1_client.get(my_status_url).data
    assert after["total_fee"] == 300
    basis = {e["registration_id"]: e["effective_fee_billing_basis"] for e in after["my_entries"]}
    assert basis[str(reg_s.id)] == basis[str(reg_d.id)] == "PER_ENTRY"
    assert basis[str(reg_g2.id)] == "PER_ACTIVITY"
    assert p1_client.get(invoice_url).data["total"] == 300
    assert cash_sheet(fest)["total"] == 400


@pytest.mark.django_db
def test_the_public_sheet_shows_fee_rules_and_nobodys_total(seed_env: dict[str, Any]) -> None:
    fest = seed_env["fest"]
    _, owner = _make_member("s28-own@example.test", "Owner Player", phone="+919800000091")
    other, _ = _make_member("s28-oth@example.test", "Unrelated Player", phone="+919800000092")
    reg = EventRegistration.objects.create(category=seed_env["g1_singles"], member=owner)
    sheet_url = f"/api/v1/festivals/{fest.slug}/participant-sheet/"
    other_c = IntakeClient()
    other_c.force_authenticate(user=other)

    pub = IntakeClient().get(sheet_url)
    assert pub.data["festival"]["fee_instructions"] == "Pay at registration desk."
    row = next(r for r in pub.data["rows"] if r["registration_id"] == str(reg.id))
    assert row["entry_fee_amount"] == 100
    for seen in (str(pub.data), str(other_c.get(sheet_url).data)):
        for forbidden in ("total_fee", "staff_fields", "staff_members", "payment"):
            assert forbidden not in seen
    mine = other_c.get(f"/api/v1/festivals/{fest.slug}/my-sheet-status/").data
    assert (mine["my_entries"], mine["total_fee"]) == ([], 0)


def test_history_never_stores_nominators_details() -> None:
    masked = history_diff(
        {
            "nominee_phone": "",
            "nominator_phone": "",
            "nominator_name": "",
            "public_label": "old",
        },
        {
            "nominee_phone": "+919999999991",
            "nominator_phone": "+919999999992",
            "nominator_name": "Secret Nominator",
            "public_label": "new",
        },
    )
    assert masked["nominee_phone"] == CHANGED
    assert masked["nominator_phone"] == CHANGED
    assert masked["nominator_name"] == CHANGED
    assert masked["public_label"] == ["old", "new"]


# ---------------------------------------------------------------------------
# Spec 028 Phase 5 (US3 / T022): Deadlines, Cap Exemption & Custom Prompts
# ---------------------------------------------------------------------------


def _us3_intake_payload(
    *,
    full_name: str,
    phone: str,
    items: list[dict[str, Any]],
    village: str = "Village A",
    father_or_spouse_name: str = "Parent Alpha",
    gender: str = "MALE",
    approx_age: int = 24,
) -> dict[str, Any]:
    return {
        "idempotency_key": str(uuid.uuid4()),
        "request_type": "NEW",
        "full_name": full_name,
        "father_or_spouse_name": father_or_spouse_name,
        "gender": gender,
        "approx_age": approx_age,
        "village_unit": village,
        "phone": phone,
        "items": items,
    }


@pytest.mark.django_db
def test_us3_staggered_per_activity_deadlines() -> None:
    now = timezone.now()
    past = now - datetime.timedelta(days=2)
    future = now + datetime.timedelta(days=2)

    fest = Festival.objects.create(
        title="Staggered Deadline Fest",
        is_published=True,
        public_intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
        entries_close_at=past,
    )
    mod_closed = ActivityModule.objects.create(
        festival=fest,
        name="Closed Activity",
        slug="closed-activity",
        entries_close_at=past,
    )
    cat_closed = EventCategory.objects.create(
        module=mod_closed, name="Open", entry_type=EventCategory.EntryType.SOLO
    )
    mod_open = ActivityModule.objects.create(
        festival=fest,
        name="Extended Activity",
        slug="extended-activity",
        entries_close_at=future,
    )
    cat_open = EventCategory.objects.create(
        module=mod_open, name="Open", entry_type=EventCategory.EntryType.SOLO
    )
    mod_inherit = ActivityModule.objects.create(
        festival=fest,
        name="Inherited Closed Activity",
        slug="inherited-closed",
        entries_close_at=None,
    )
    cat_inherit = EventCategory.objects.create(
        module=mod_inherit, name="Open", entry_type=EventCategory.EntryType.SOLO
    )

    anon = IntakeClient()
    opts = anon.get(f"/api/v1/festivals/{fest.slug}/intake/options/")
    assert opts.status_code == 200
    mods_by_id = {str(m["id"]): m for m in opts.data["modules"]}
    assert mods_by_id[str(mod_closed.id)]["is_registration_closed"] is True
    assert mods_by_id[str(mod_inherit.id)]["is_registration_closed"] is True
    assert mods_by_id[str(mod_open.id)]["is_registration_closed"] is False

    submit_url = f"/api/v1/festivals/{fest.slug}/intake/"

    # After the last date only a late request is saved, for staff to decide (spec 032 FR-029).
    res_closed = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Player Late",
            phone="9800001001",
            items=[{"category_id": str(cat_closed.id)}],
        ),
        format="json",
    )
    assert res_closed.status_code == 201
    assert res_closed.data["status"] == "WAITING"
    assert res_closed.data["is_late"] is True

    # Module inheriting past festival.entries_close_at: the same.
    res_inherit = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Player Inherit Late",
            phone="9800001002",
            items=[{"category_id": str(cat_inherit.id)}],
        ),
        format="json",
    )
    assert res_inherit.status_code == 201
    assert res_inherit.data["is_late"] is True
    assert not EventRegistration.objects.filter(category__in=[cat_closed, cat_inherit]).exists()

    # Module with later override stays open even though festival.entries_close_at is in the past.
    res_open = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Player On Time",
            phone="9800001003",
            items=[{"category_id": str(cat_open.id)}],
        ),
        format="json",
    )
    assert res_open.status_code == 201
    assert EventRegistration.objects.filter(category=cat_open).count() == 1


@pytest.mark.django_db
def test_us3_cap_enforcement_and_cap_exemption() -> None:
    fest = Festival.objects.create(
        title="Cap Exemption Fest",
        is_published=True,
        public_intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
        max_sports_per_person=2,
        max_cultural_per_person=1,
    )
    sport_1 = ActivityModule.objects.create(
        festival=fest, name="Sport One", slug="sport-one", counts_toward_cap=True
    )
    sport_2 = ActivityModule.objects.create(
        festival=fest, name="Sport Two", slug="sport-two", counts_toward_cap=True
    )
    cult_1 = ActivityModule.objects.create(
        festival=fest,
        name="Cultural One",
        slug="cult-one",
        kind=ActivityModule.Kind.CULTURAL,
        counts_toward_cap=True,
    )
    cult_2 = ActivityModule.objects.create(
        festival=fest,
        name="Cultural Two",
        slug="cult-two",
        kind=ActivityModule.Kind.CULTURAL,
        counts_toward_cap=True,
    )
    showcase = ActivityModule.objects.create(
        festival=fest,
        name="Open Showcase",
        slug="open-showcase",
        kind=ActivityModule.Kind.CULTURAL,
        counts_toward_cap=False,
    )

    c_s1 = EventCategory.objects.create(
        module=sport_1, name="Open", entry_type=EventCategory.EntryType.SOLO
    )
    c_s2 = EventCategory.objects.create(
        module=sport_2, name="Open", entry_type=EventCategory.EntryType.SOLO
    )
    c_c1 = EventCategory.objects.create(
        module=cult_1, name="Open", entry_type=EventCategory.EntryType.SOLO
    )
    c_c2 = EventCategory.objects.create(
        module=cult_2, name="Open", entry_type=EventCategory.EntryType.SOLO
    )
    c_show = EventCategory.objects.create(
        module=showcase, name="Showcase", entry_type=EventCategory.EntryType.SOLO
    )

    # Selection cap helper: 2 Sports + 1 Cultural + 1 exempt Showcase passes.
    ok_eval = evaluate_selection_caps(fest, [sport_1, sport_2, cult_1, showcase])
    assert ok_eval["ok"] is True
    assert ok_eval["sports_count"] == 2
    assert ok_eval["cultural_count"] == 1

    # Adding a 2nd competitive Cultural violates max_cultural_per_person=1.
    bad_eval = evaluate_selection_caps(fest, [sport_1, sport_2, cult_1, cult_2])
    assert bad_eval["ok"] is False
    assert bad_eval["violations"][0]["bucket"] == "cultural"

    # Combined member cap check also ignores cap-exempt showcase.
    _, member = _make_member("s28-cap@example.test", "Cap Player", phone="+919800001010")
    EventRegistration.objects.create(category=c_s1, member=member)
    EventRegistration.objects.create(category=c_s2, member=member)
    EventRegistration.objects.create(category=c_c1, member=member)
    assert evaluate_member_combined_caps(fest, member, [showcase])["ok"] is True
    assert evaluate_member_combined_caps(fest, member, [cult_2])["ok"] is False

    # Intake API allows 2 Sports + 1 competitive Cultural + cap-exempt Showcase in one submit.
    anon = IntakeClient()
    submit_url = f"/api/v1/festivals/{fest.slug}/intake/"
    ok_res = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Cap Allowed Player",
            phone="9800001011",
            items=[
                {"category_id": str(c_s1.id)},
                {"category_id": str(c_s2.id)},
                {"category_id": str(c_c1.id)},
                {"category_id": str(c_show.id)},
            ],
        ),
        format="json",
    )
    assert ok_res.status_code == 201
    assert ok_res.data["status"] == RegistrationRequest.Status.AUTO_ADDED

    # Intake API flags/blocks 2nd competitive Cultural via entry_limit_exceeded.
    bad_res = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Cap Blocked Player",
            phone="9800001012",
            items=[
                {"category_id": str(c_s1.id)},
                {"category_id": str(c_s2.id)},
                {"category_id": str(c_c1.id)},
                {"category_id": str(c_c2.id)},
            ],
        ),
        format="json",
    )
    assert bad_res.status_code == 400
    assert bad_res.data["code"] == "entry_limit_exceeded"


@pytest.mark.django_db
def test_us3_intake_prompts_and_rules_declaration_validation() -> None:
    org_user, org = _make_member("s28-us3-org@example.test", "Prompt Org", phone="+919100001020")
    fest = Festival.objects.create(
        title="Prompt Validation Fest",
        is_published=True,
        public_intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
    )
    assign_role(org, RoleAssignment.Role.ORGANIZER, scope_festival_id=fest.id)
    mod = ActivityModule.objects.create(
        festival=fest,
        name="Creative Contest",
        slug="creative-contest",
        intake_prompts=[
            {
                "key": "medium",
                "label": "Medium",
                "label_hi": "माध्यम",
                "kind": "choice",
                "choices": [
                    {"value": "paper", "label": "Paper", "label_hi": "कागज़"},
                    {"value": "canvas", "label": "Canvas", "label_hi": "कैनवास"},
                ],
                "required": True,
                "is_public": False,
            },
            {
                "key": "theme_note",
                "label": "Theme Note",
                "label_hi": "विषय नोट",
                "kind": "text",
                "choices": [],
                "required": False,
                "is_public": True,
            },
        ],
        rules_declaration_required=True,
        rules_declaration_text="I confirm this is original work.",
        rules_declaration_text_hi="मैं पुष्टि करता हूँ कि यह मौलिक कार्य है।",
    )
    cat = EventCategory.objects.create(
        module=mod, name="Open", entry_type=EventCategory.EntryType.SOLO
    )

    org_c = IntakeClient()
    org_c.force_authenticate(user=org_user)
    anon = IntakeClient()
    submit_url = f"/api/v1/festivals/{fest.slug}/intake/"

    # ActivityModuleSerializer rejects >10 prompts and duplicate keys.
    too_many = [
        {"key": f"k{i}", "label": f"L{i}", "kind": "text", "required": False} for i in range(11)
    ]
    assert (
        org_c.patch(
            f"/api/v1/modules/{mod.id}/", {"intake_prompts": too_many}, format="json"
        ).status_code
        == 400
    )
    dup_keys = [
        {"key": "dup", "label": "One", "kind": "text", "required": False},
        {"key": "dup", "label": "Two", "kind": "text", "required": False},
    ]
    assert (
        org_c.patch(
            f"/api/v1/modules/{mod.id}/", {"intake_prompts": dup_keys}, format="json"
        ).status_code
        == 400
    )

    # Missing required prompt -> 400 intake_prompt_required.
    r_req = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Prompt Player One",
            phone="9800001021",
            items=[
                {
                    "category_id": str(cat.id),
                    "custom_responses": {},
                    "rules_declaration_accepted": True,
                }
            ],
        ),
        format="json",
    )
    assert r_req.status_code == 400
    assert r_req.data["code"] == "intake_prompt_required"
    assert r_req.data["prompt_key"] == "medium"
    assert str(r_req.data["module_id"]) == str(mod.id)

    # Invalid choice value -> 400 invalid_intake_prompt_value.
    r_choice = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Prompt Player Two",
            phone="9800001022",
            items=[
                {
                    "category_id": str(cat.id),
                    "custom_responses": {"medium": "stone"},
                    "rules_declaration_accepted": True,
                }
            ],
        ),
        format="json",
    )
    assert r_choice.status_code == 400
    assert r_choice.data["code"] == "invalid_intake_prompt_value"
    assert r_choice.data["prompt_key"] == "medium"

    # Text > 200 chars -> 400 invalid_intake_prompt_value.
    r_long = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Prompt Player Three",
            phone="9800001023",
            items=[
                {
                    "category_id": str(cat.id),
                    "custom_responses": {"medium": "paper", "theme_note": "a" * 201},
                    "rules_declaration_accepted": True,
                }
            ],
        ),
        format="json",
    )
    assert r_long.status_code == 400
    assert r_long.data["code"] == "invalid_intake_prompt_value"
    assert r_long.data["prompt_key"] == "theme_note"

    # Missing rules declaration -> 400 rules_declaration_required.
    r_decl = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Prompt Player Four",
            phone="9800001024",
            items=[
                {
                    "category_id": str(cat.id),
                    "custom_responses": {"medium": "paper"},
                    "rules_declaration_accepted": False,
                }
            ],
        ),
        format="json",
    )
    assert r_decl.status_code == 400
    assert r_decl.data["code"] == "rules_declaration_required"
    assert str(r_decl.data["module_id"]) == str(mod.id)

    # Valid submission ignores unknown keys cleanly.
    r_ok = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Prompt Player Five",
            phone="9800001025",
            items=[
                {
                    "category_id": str(cat.id),
                    "custom_responses": {
                        "medium": "canvas",
                        "theme_note": "Village Sunrise",
                        "unknown_key": "ignored",
                    },
                    "rules_declaration_accepted": True,
                }
            ],
        ),
        format="json",
    )
    assert r_ok.status_code == 201
    reg = EventRegistration.objects.get(category=cat)
    assert reg.custom_intake_responses == {"medium": "canvas", "theme_note": "Village Sunrise"}
    assert reg.rules_declaration_accepted_at is not None


@pytest.mark.django_db
def test_us3_intake_responses_propagation_and_privacy() -> None:
    org_user, org = _make_member("s28-priv-org@example.test", "Privacy Org", phone="+919100001030")
    u_owner, owner = _make_member(
        "s28-priv-own@example.test",
        "Existing Owner",
        village="Village A",
        phone="+919800001031",
    )
    u_other, _ = _make_member("s28-priv-oth@example.test", "Other Member", phone="+919800001032")

    fest = Festival.objects.create(
        title="Prompt Privacy Fest",
        is_published=True,
        public_intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
    )
    assign_role(org, RoleAssignment.Role.ORGANIZER, scope_festival_id=fest.id)
    mod = ActivityModule.objects.create(
        festival=fest,
        name="Writing Contest",
        slug="writing-contest",
        intake_prompts=[
            {
                "key": "school_secret",
                "label": "School Name",
                "label_hi": "विद्यालय का नाम",
                "kind": "text",
                "choices": [],
                "required": True,
                "is_public": False,
            },
            {
                "key": "topic_public",
                "label": "Topic",
                "label_hi": "विषय",
                "kind": "text",
                "choices": [],
                "required": True,
                "is_public": True,
            },
        ],
        rules_declaration_required=True,
        rules_declaration_text="Original self-authored entry.",
        rules_declaration_text_hi="मौलिक स्व-रचित प्रविष्टि।",
    )
    cat = EventCategory.objects.create(
        module=mod, name="Open", entry_type=EventCategory.EntryType.SOLO
    )

    # Coordinators on EventInfo: one opted-in, one NOT opted-in.
    EventInfo.objects.create(
        festival=fest,
        contacts=[
            {
                "name": "Hidden Coord",
                "role": "Coordinator",
                "phone": "+919900001111",
                "show_phone": False,
                "module_ids": [str(mod.id)],
            },
            {
                "name": "Public Coord",
                "role": "Coordinator",
                "phone": "+919900002222",
                "show_phone": True,
                "module_ids": [str(mod.id)],
            },
        ],
    )

    anon = IntakeClient()
    org_c = IntakeClient()
    org_c.force_authenticate(user=org_user)
    owner_c = IntakeClient()
    owner_c.force_authenticate(user=u_owner)
    other_c = IntakeClient()
    other_c.force_authenticate(user=u_other)

    # Verify intake/options coordinators[] strictly strips phone when show_phone=False.
    opts = anon.get(f"/api/v1/festivals/{fest.slug}/intake/options/")
    assert opts.status_code == 200
    coords = {c["name"]: c for c in opts.data["modules"][0]["coordinators"]}
    assert coords["Hidden Coord"]["phone"] == ""
    assert coords["Hidden Coord"]["show_phone"] is False
    assert coords["Public Coord"]["phone"] == "+919900002222"
    assert coords["Public Coord"]["show_phone"] is True

    # Submit matching existing owner's phone/name so it routes to NEEDS_REVIEW (approval path).
    sub = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        _us3_intake_payload(
            full_name=owner.full_name,
            village=owner.village_unit,
            phone="9800001031",
            items=[
                {
                    "category_id": str(cat.id),
                    "custom_responses": {
                        "school_secret": "TOP-SECRET-SCHOOL",
                        "topic_public": "Public Essay Title",
                    },
                    "rules_declaration_accepted": True,
                }
            ],
        ),
        format="json",
    )
    assert sub.status_code == 201
    req_obj = RegistrationRequest.objects.get(reference_code=sub.data["reference_code"])
    req_id = str(req_obj.id)

    # Staff requests list exposes custom_responses & rules_declaration_accepted_at.
    reqs = org_c.get(f"/api/v1/festivals/{fest.slug}/requests/")
    assert reqs.status_code == 200
    req_item = next(r for r in reqs.data["results"] if str(r["id"]) == req_id)
    assert req_item["items"][0]["custom_responses"] == {
        "school_secret": "TOP-SECRET-SCHOOL",
        "topic_public": "Public Essay Title",
    }
    assert req_item["items"][0]["rules_declaration_accepted_at"] is not None

    # Approve/link into existing owner if not already auto-added.
    if sub.data["status"] != RegistrationRequest.Status.AUTO_ADDED:
        app = org_c.post(
            f"/api/v1/requests/{req_id}/approve/",
            {"target_member_id": str(owner.id)},
            format="json",
        )
        assert app.status_code == 200

    # Verify propagation onto EventRegistration.
    reg = EventRegistration.objects.get(category=cat)
    assert reg.custom_intake_responses == {
        "school_secret": "TOP-SECRET-SCHOOL",
        "topic_public": "Public Essay Title",
    }
    assert reg.rules_declaration_accepted_at is not None

    # Public participant sheet exposes ONLY is_public=True response; zero private leakage.
    sheet_url = f"/api/v1/festivals/{fest.slug}/participant-sheet/"
    pub_sheet = anon.get(sheet_url)
    assert pub_sheet.status_code == 200
    pub_row = next(r for r in pub_sheet.data["rows"] if r["registration_id"] == str(reg.id))
    assert pub_row["public_intake_responses"] == [
        {
            "key": "topic_public",
            "label": "Topic",
            "label_hi": "विषय",
            "value": "Public Essay Title",
            "value_label": "",
            "value_label_hi": "",
        }
    ]
    assert "TOP-SECRET-SCHOOL" not in str(pub_sheet.data)
    assert "custom_intake_responses" not in str(pub_sheet.data)
    assert "rules_declaration_accepted_at" not in str(pub_sheet.data)

    # Unrelated signed-in member also sees zero private prompt answers.
    other_sheet = other_c.get(sheet_url)
    assert "TOP-SECRET-SCHOOL" not in str(other_sheet.data)
    assert "custom_intake_responses" not in str(other_sheet.data)

    # Staff view sees full custom_intake_responses & rules_declaration_accepted_at.
    staff_sheet = org_c.get(sheet_url)
    staff_row = next(r for r in staff_sheet.data["rows"] if r["registration_id"] == str(reg.id))
    staff_answers = {a["key"]: a for a in staff_row["staff_fields"]["custom_intake_responses"]}
    assert staff_answers["school_secret"]["value"] == "TOP-SECRET-SCHOOL"
    assert staff_answers["school_secret"]["is_public"] is False
    assert staff_answers["topic_public"]["is_public"] is True
    assert staff_row["staff_fields"]["rules_declaration_accepted_at"] is not None

    # Owner's my-sheet-status sees full answers & declaration timestamp when linked to owner.
    if reg.member_id == owner.id:
        my_st = owner_c.get(f"/api/v1/festivals/{fest.slug}/my-sheet-status/")
        assert my_st.status_code == 200
        owner_answers = {
            a["key"]: a for a in my_st.data["my_entries"][0]["custom_intake_responses"]
        }
        assert owner_answers["school_secret"]["value"] == "TOP-SECRET-SCHOOL"
        assert my_st.data["my_entries"][0]["rules_declaration_accepted_at"] is not None


# Convergence (T037 - T040, T043, T051).


def _joiner(seed_env: dict[str, Any]) -> tuple[APIClient, MemberProfile, EventCategory]:
    """A member on an event where members join themselves."""
    fest = seed_env["fest"]
    fest.who_can_join = Festival.WhoCanJoin.MEMBERS
    fest.save(update_fields=["who_can_join"])
    user, member = _make_member("s28-joiner@example.test", "Joining Member", phone="+919100000088")
    client = IntakeClient()
    client.force_authenticate(user=user)
    category = EventCategory.objects.get(
        module__festival=fest, name="Singles", module__name="Game One"
    )
    return client, member, category


def _organizer(seed_env: dict[str, Any]) -> APIClient:
    client = IntakeClient()
    client.force_authenticate(user=User.objects.get(email="s28-org@example.test"))
    return client


@pytest.mark.django_db
def test_self_join_closes_at_the_activitys_own_deadline(seed_env: dict[str, Any]) -> None:
    client, member, category = _joiner(seed_env)
    module = category.module
    closed_at = timezone.now() - datetime.timedelta(hours=1)
    module.entries_close_at = closed_at
    module.save(update_fields=["entries_close_at"])

    check = client.get(f"/api/v1/categories/{category.id}/join/")
    assert check.data["state"] == "closed"
    assert check.data["closes_at"] is not None
    url = f"/api/v1/categories/{category.id}/registrations/"
    refused = client.post(url, {}, format="json")
    assert refused.status_code == 400
    assert refused.data["detail"] == "closed"
    # Staff can still enter someone late.
    late = _organizer(seed_env).post(url, {"member_id": str(member.id)}, format="json")
    assert late.status_code == 201


@pytest.mark.django_db
def test_self_join_stays_open_past_the_events_deadline(seed_env: dict[str, Any]) -> None:
    client, _member, category = _joiner(seed_env)
    fest = seed_env["fest"]
    fest.entries_close_at = timezone.now() - datetime.timedelta(days=1)
    fest.save(update_fields=["entries_close_at"])
    category.module.entries_close_at = timezone.now() + datetime.timedelta(days=2)
    category.module.save(update_fields=["entries_close_at"])

    assert client.get(f"/api/v1/categories/{category.id}/join/").data["state"] == "open"
    res = client.post(f"/api/v1/categories/{category.id}/registrations/", {}, format="json")
    assert res.status_code == 201


@pytest.mark.django_db
def test_self_join_asks_the_questions_and_the_rules(seed_env: dict[str, Any]) -> None:
    client, member, category = _joiner(seed_env)
    module = category.module
    module.intake_prompts = [
        {"key": "style", "label": "Style", "kind": "text", "required": True, "is_public": False}
    ]
    module.rules_declaration_required = True
    module.save()
    url = f"/api/v1/categories/{category.id}/registrations/"

    missing = client.post(url, {}, format="json")
    assert missing.status_code == 400
    assert missing.data["code"] == "intake_prompt_required"
    answers = {"custom_responses": {"style": "Secret style"}}
    no_rules = client.post(url, answers, format="json")
    assert no_rules.status_code == 400
    assert no_rules.data["code"] == "rules_declaration_required"
    assert not EventRegistration.objects.filter(category=category, member=member).exists()

    done = client.post(url, {**answers, "rules_declaration_accepted": True}, format="json")
    assert done.status_code == 201
    # A staff-only answer is stored, and never sent back publicly.
    assert "Secret style" not in str(done.data)
    entry = EventRegistration.objects.get(category=category, member=member)
    assert entry.custom_intake_responses == {"style": "Secret style"}
    assert entry.rules_declaration_accepted_at is not None
    fest = seed_env["fest"]
    public = IntakeClient().get(f"/api/v1/festivals/{fest.slug}/participant-sheet/")
    assert "Secret style" not in str(public.data)


@pytest.mark.django_db
def test_correction_request_is_not_asked_for_the_rules_again(seed_env: dict[str, Any]) -> None:
    category = EventCategory.objects.get(name="Singles", module__name="Game One")
    category.module.rules_declaration_required = True
    category.module.intake_prompts = [
        {
            "key": "style",
            "label": "Style",
            "kind": "choice",
            "choices": [{"value": "a", "label": "A"}],
            "required": True,
        }
    ]
    category.module.save()
    url = f"/api/v1/festivals/{seed_env['fest'].slug}/intake/"

    def body(**item: Any) -> dict[str, Any]:
        return {
            "idempotency_key": str(uuid.uuid4()),
            "request_type": "CORRECTION",
            "full_name": "Correcting Person",
            "village_unit": "Village A",
            "gender": "MALE",
            "phone": "9829012345",
            "approx_age": 25,
            "correction_note": "Please fix my name",
            "items": [{"category_id": str(category.id), **item}],
        }

    assert IntakeClient().post(url, body(), format="json").status_code == 201
    wrong = IntakeClient().post(url, body(custom_responses={"style": "zzz"}), format="json")
    assert wrong.status_code == 400
    assert wrong.data["code"] == "invalid_intake_prompt_value"


@pytest.mark.django_db
def test_public_sheet_has_dates_and_venue_for_the_printout(seed_env: dict[str, Any]) -> None:
    fest = seed_env["fest"]
    fest.start_date = datetime.date(2030, 1, 5)
    fest.venue, fest.venue_hi = "Main Ground", "मुख्य मैदान"
    fest.entries_close_at = timezone.now() + datetime.timedelta(days=3)
    fest.save()
    data = (
        IntakeClient().get(f"/api/v1/festivals/{fest.slug}/participant-sheet/").json()["festival"]
    )
    assert data["start_date"] == "2030-01-05"
    assert data["end_date"] is None
    assert (data["venue"], data["venue_hi"]) == ("Main Ground", "मुख्य मैदान")
    assert data["entries_close_at"]
