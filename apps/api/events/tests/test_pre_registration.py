"""Spec 023: intake, smart routing, status lookup, review/merge, sync, pairing & summary tests."""

from __future__ import annotations

import uuid
from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache

from accounts.models import MemberProfile, RoleAssignment
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    BracketTemplate,
    Draw,
    EventCategory,
    EventRegistration,
    Festival,
    RegistrationRequest,
    Team,
)
from events.services import draws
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
}


@pytest.fixture(autouse=True)
def _clear_throttle_cache():
    cache.clear()
    yield
    cache.clear()


def _user_client(email: str, name: str, role: str | None = None, scope_festival_id=None):
    user = User.objects.create_user(email=email, password="pw")
    profile, _ = MemberProfile.objects.get_or_create(user=user, defaults={"full_name": name})
    if role:
        RoleAssignment.objects.create(
            member=profile, role=role, scope_festival_id=scope_festival_id
        )
    client = IntakeClient()
    client.force_authenticate(user=user)
    return client, profile


def _setup_event(*, intake_open: bool = True):
    fest = Festival.objects.create(
        title="Winter Meet",
        slug="winter-meet",
        start_date=date(2027, 1, 2),
        is_published=True,
        public_intake_open=intake_open,
    )
    mod_a = ActivityModule.objects.create(
        festival=fest, name="Board Game", template_type=ActivityModule.TemplateType.SETS_POINTS
    )
    cat_open = EventCategory.objects.create(
        module=mod_a, name="Open Singles", entry_type=EventCategory.EntryType.SOLO
    )
    cat_senior = EventCategory.objects.create(
        module=mod_a,
        name="Senior 60+",
        entry_type=EventCategory.EntryType.SOLO,
        age_min=60,
        module_signature="format:singles|age:60plus",
    )
    cat_doubles = EventCategory.objects.create(
        module=mod_a,
        name="Open Doubles",
        entry_type=EventCategory.EntryType.DOUBLES,
        module_signature="format:doubles|group:open",
    )
    mod_stage = ActivityModule.objects.create(
        festival=fest,
        name="Stage Art",
        kind=ActivityModule.Kind.CULTURAL,
        template_type=ActivityModule.TemplateType.PARTICIPATION,
    )
    cat_stage = EventCategory.objects.create(
        module=mod_stage, name="Solo Song", entry_type=EventCategory.EntryType.SOLO
    )
    return fest, mod_a, cat_open, cat_senior, cat_doubles, cat_stage


def test_clean_public_submission_auto_adds_and_protects_privacy():
    fest, _, cat_open, _, cat_doubles, cat_stage = _setup_event()
    anon = IntakeClient()

    # Options endpoint exposes zero private fields.
    opt_res = anon.get(f"/api/v1/festivals/{fest.slug}/intake/options/")
    assert opt_res.status_code == 200
    assert opt_res.json()["festival"]["public_intake_open"] is True

    payload = {
        "idempotency_key": str(uuid.uuid4()),
        "request_type": "NEW",
        "full_name": "Kiran Patel",
        "father_or_spouse_name": "Mohan Patel",
        "gender": "FEMALE",
        "date_of_birth": "2014-11-19",
        "village_unit": "North Unit",
        "district": "South District",
        "phone": "9876543210",
        "is_on_behalf": True,
        "submitted_by_name": "Parent Name",
        "submitted_by_phone": "9123456789",
        "items": [
            {"category_id": str(cat_stage.id), "performance_title": "Morning Song"},
            {"category_id": str(cat_doubles.id), "partner_mode": "LOOKING"},
        ],
    }
    res = anon.post(f"/api/v1/festivals/{fest.slug}/intake/", payload, format="json")
    assert res.status_code == 201, res.content
    receipt = res.json()
    assert receipt["status"] == "AUTO_ADDED"
    assert receipt["reference_code"].startswith("REG-")
    assert receipt["village_unit"] == "North Unit"
    assert not (set(receipt.keys()) & PRIVATE_PUBLIC_FORBIDDEN_KEYS)

    # Idempotency replay returns 200 and same receipt without duplicating records.
    replay = anon.post(f"/api/v1/festivals/{fest.slug}/intake/", payload, format="json")
    assert replay.status_code == 200
    assert replay.json()["reference_code"] == receipt["reference_code"]
    assert MemberProfile.objects.filter(full_name="Kiran Patel").count() == 1

    # Public list exposes village_unit & needs_partner only (no phone/DOB/father/district).
    pub_res = anon.get(f"/api/v1/categories/{cat_doubles.id}/registrations/")
    assert pub_res.status_code == 200
    rows = pub_res.json()
    assert len(rows) == 1
    assert rows[0]["village_unit"] == "North Unit"
    assert rows[0]["needs_partner"] is True
    assert not (set(rows[0].keys()) & PRIVATE_PUBLIC_FORBIDDEN_KEYS)

    # Unpaired entry is excluded from draw active_entries() and counted in unpaired_count.
    assert draws.active_entries(cat_doubles) == []
    assert draws.unpaired_count(cat_doubles) == 1

    # Reference-code status lookup returns non-private summary only.
    status_res = anon.get(
        f"/api/v1/festivals/{fest.slug}/intake/status/{receipt['reference_code']}/"
    )
    assert status_res.status_code == 200
    sdata = status_res.json()
    assert sdata["status"] == "AUTO_ADDED"
    assert not (set(sdata.keys()) & PRIVATE_PUBLIC_FORBIDDEN_KEYS)

    # Cross-festival code lookup returns 404.
    other = Festival.objects.create(title="Other", slug="other", is_published=True)
    assert (
        anon.get(
            f"/api/v1/festivals/{other.slug}/intake/status/{receipt['reference_code']}/"
        ).status_code
        == 404
    )

    assert HistoryEntry.objects.filter(action="intake.auto_added").exists()


def test_named_doubles_auto_add_keeps_partner_phone_out_of_team_and_requires_name():
    fest, _, _, _, cat_doubles, _ = _setup_event()
    anon = IntakeClient()

    bad = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Riya Shah",
            "village_unit": "East Unit",
            "items": [
                {"category_id": str(cat_doubles.id), "partner_mode": "NAMED", "partner_name": ""}
            ],
        },
        format="json",
    )
    assert bad.status_code == 400
    assert bad.json()["code"] == "partner_name_required"

    ok = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Riya Shah",
            "village_unit": "East Unit",
            "items": [
                {
                    "category_id": str(cat_doubles.id),
                    "partner_mode": "NAMED",
                    "partner_name": "Meera Joshi",
                    "partner_phone": "9988776655",
                }
            ],
        },
        format="json",
    )
    assert ok.status_code == 201
    assert ok.json()["status"] == "AUTO_ADDED"
    team = Team.objects.get(category=cat_doubles)
    assert team.name == "Riya Shah & Meera Joshi"
    pub = anon.get(f"/api/v1/categories/{cat_doubles.id}/registrations/").json()
    assert "9988776655" not in str(pub)


def test_waiting_routing_validation_honeypot_closed_and_duplicate_boolean():
    fest, _, cat_open, cat_senior, _, _ = _setup_event()
    anon = IntakeClient()

    # Closed intake -> 403
    fest.public_intake_open = False
    fest.save()
    assert (
        anon.post(
            f"/api/v1/festivals/{fest.slug}/intake/",
            {"full_name": "Test User", "items": [{"category_id": str(cat_open.id)}]},
            format="json",
        ).status_code
        == 403
    )
    fest.public_intake_open = True
    fest.save()

    # Impossible calendar date -> 400 invalid_date_of_birth
    bad_dob = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Bad Date User",
            "date_of_birth": "31-09-2000",
            "items": [{"category_id": str(cat_open.id)}],
        },
        format="json",
    )
    assert bad_dob.status_code == 400
    assert bad_dob.json()["code"] == "invalid_date_of_birth"

    # A filled hidden box is kept for staff, never shown as done (spec 032 FR-021)
    bot = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Spam Bot",
            "website": "https://spam.example",
            "items": [{"category_id": str(cat_open.id)}],
        },
        format="json",
    )
    assert bot.status_code == 201
    assert bot.json()["status"] == "WAITING"
    kept = RegistrationRequest.objects.get(full_name="Spam Bot")
    assert bot.json()["reference_code"] == kept.reference_code
    assert {"code": "robot_check"} in kept.warnings
    assert not EventRegistration.objects.filter(category=cat_open).exists()

    # Existing member triggers privacy-safe duplicate boolean ONLY
    MemberProfile.objects.create(
        full_name="Dev Joshi",
        village_unit="West Unit",
        phone="+919555512345",
        date_of_birth=date(1975, 5, 1),
    )
    dup_check = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/check-duplicate/",
        {"full_name": "Dev Joshi", "village_unit": "West Unit"},
        format="json",
    )
    assert dup_check.status_code == 200
    assert dup_check.json() == {"possible_match": True}

    # Submission missing DOB on age-restricted list OR age mismatch OR duplicate lands in WAITING
    wait_res = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Dev Joshi",
            "village_unit": "West Unit",
            "phone": "90012",  # incomplete
            "approx_age": 51,  # too young for 60+
            "items": [{"category_id": str(cat_senior.id)}],
        },
        format="json",
    )
    assert wait_res.status_code == 201
    assert wait_res.json()["status"] == "WAITING"
    assert wait_res.json()["has_warnings"] is True
    assert EventRegistration.objects.filter(category=cat_senior).count() == 0

    # Correction always lands in WAITING and never alters live records.
    corr = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "request_type": "CORRECTION",
            "full_name": "Dev Joshi",
            "phone": "9444455555",
            "correction_note": "Update mobile number",
            "items": [{"category_id": str(cat_open.id)}],
        },
        format="json",
    )
    assert corr.status_code == 201
    assert corr.json()["status"] == "WAITING"
    assert MemberProfile.objects.get(full_name="Dev Joshi").phone == "+919555512345"


def test_throttle_blocks_burst_submissions():
    fest, _, cat_open, _, _, _ = _setup_event()
    anon = IntakeClient()
    statuses = []
    for i in range(59):
        r = anon.post(
            f"/api/v1/festivals/{fest.slug}/intake/check-duplicate/",
            {"full_name": f"Person {i}"},
            format="json",
        )
        statuses.append(r.status_code)
    assert all(s == 200 for s in statuses)
    for _ in range(5):
        r = anon.post(
            f"/api/v1/festivals/{fest.slug}/intake/check-duplicate/",
            {"full_name": "Burst Person"},
            format="json",
        )
        statuses.append(r.status_code)
    assert 429 in statuses


def test_staff_review_merge_undo_rbac_conflict_and_offline_sync():
    fest, mod_a, cat_open, _, _, _ = _setup_event()
    org, org_profile = _user_client("org@test.com", "Org", RoleAssignment.Role.ORGANIZER)
    helper, _ = _user_client("helper@test.com", "Helper", RoleAssignment.Role.ORGANIZER)
    scorer, _ = _user_client(
        "scorer@test.com", "Scorer", RoleAssignment.Role.SCORER, scope_festival_id=fest.id
    )
    member, _ = _user_client("member@test.com", "Member", RoleAssignment.Role.MEMBER)

    existing = MemberProfile.objects.create(
        full_name="Harish Verma",
        village_unit="Central",
        phone="+919000011111",
    )
    anon = IntakeClient()

    # Submit duplicate with conflicting phone -> WAITING
    r1 = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Harish Verma",
            "village_unit": "Central",
            "phone": "9000022222",
            "items": [{"category_id": str(cat_open.id)}],
        },
        format="json",
    ).json()

    # Scorer & regular Member are forbidden from staff review & sync pull of requests
    assert scorer.get(f"/api/v1/festivals/{fest.slug}/requests/").status_code == 403
    assert member.get(f"/api/v1/festivals/{fest.slug}/requests/").status_code == 403
    scorer_pull = scorer.get("/api/v1/sync/pull/")
    assert scorer_pull.status_code == 200
    assert scorer_pull.json()["registration_requests"] == []

    # Organizer sees the request and candidate match
    inbox = org.get(f"/api/v1/festivals/{fest.slug}/requests/")
    assert inbox.status_code == 200
    assert inbox.json()["counts"]["waiting"] == 1
    req_row = inbox.json()["results"][0]
    assert req_row["reference_code"] == r1["reference_code"]
    assert len(req_row["candidate_matches"]) == 1

    # Merge explicitly keeping incoming phone
    merged = org.post(
        f"/api/v1/requests/{req_row['id']}/merge/",
        {
            "base_version": req_row["version"],
            "target_member_id": str(existing.id),
            "field_choices": {"phone": "incoming"},
            "add_items": True,
        },
        format="json",
    )
    assert merged.status_code == 200, merged.content
    assert merged.json()["status"] == "MERGED"
    existing.refresh_from_db()
    assert existing.phone == "+919000022222"
    hist = HistoryEntry.objects.filter(action="intake.merged").first()
    assert hist is not None
    assert hist.changes["fields_changed"]["phone"] == "changed"

    # Second helper holding stale card gets 409 already_reviewed
    stale = helper.post(
        f"/api/v1/requests/{req_row['id']}/approve/",
        {"base_version": 1},
        format="json",
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "already_reviewed"
    assert stale.json()["reviewed_by_name"] == org_profile.full_name

    # Auto-added request can be undone cleanly
    r_auto = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Fresh Player",
            "village_unit": "North",
            "items": [{"category_id": str(cat_open.id)}],
        },
        format="json",
    ).json()
    auto_obj = RegistrationRequest.objects.get(reference_code=r_auto["reference_code"])
    undone = org.post(f"/api/v1/requests/{auto_obj.id}/undo/", {}, format="json")
    assert undone.status_code == 200
    assert undone.json()["status"] == "UNDONE"
    assert EventRegistration.objects.filter(member__full_name="Fresh Player").count() == 0

    # Reject via offline sync push + stale conflict check
    r_rej = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "request_type": "CORRECTION",
            "full_name": "Reject Me",
            "correction_note": "Duplicate",
        },
        format="json",
    ).json()
    rej_obj = RegistrationRequest.objects.get(reference_code=r_rej["reference_code"])
    org_pull = org.get("/api/v1/sync/pull/").json()
    assert any(x["id"] == str(rej_obj.id) for x in org_pull["registration_requests"])

    mut_id = str(uuid.uuid4())
    push = org.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": mut_id,
                    "entity_type": "RegistrationRequest",
                    "entity_id": str(rej_obj.id),
                    "operation": "UPSERT",
                    "base_version": rej_obj.version,
                    "payload": {"action": "reject", "review_note": "Not needed"},
                    "field_timestamps": {},
                }
            ]
        },
        format="json",
    )
    assert push.status_code == 200
    assert push.json()["results"][0]["status"] == "APPLIED"
    st = anon.get(f"/api/v1/festivals/{fest.slug}/intake/status/{r_rej['reference_code']}/").json()
    assert st["status"] == "REJECTED"
    assert st["review_note"] == "Not needed"


def test_doubles_combine_pair_collision_guard_and_verification_summary_privacy():
    fest, _, cat_open, _, cat_doubles, _ = _setup_event()
    org, _ = _user_client("org2@test.com", "Org2", RoleAssignment.Role.ORGANIZER)
    m1 = MemberProfile.objects.create(
        full_name="Solo A", village_unit="Unit 1", phone="+919111111111"
    )
    m2 = MemberProfile.objects.create(full_name="Solo B", village_unit="Unit 2")

    reg1 = org.post(
        f"/api/v1/categories/{cat_doubles.id}/pairs/",
        {"member_a_id": str(m1.id), "needs_partner": True},
        format="json",
    )
    assert reg1.status_code == 201
    assert reg1.json()["registration"]["needs_partner"] is True

    # Adding Solo A via PairEntrySheet endpoint is blocked with 409 already_entered.
    dup = org.post(
        f"/api/v1/categories/{cat_doubles.id}/pairs/",
        {"member_a_id": str(m1.id), "member_b_id": str(m2.id)},
        format="json",
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "already_entered"

    reg2 = org.post(
        f"/api/v1/categories/{cat_doubles.id}/pairs/",
        {"member_a_id": str(m2.id), "needs_partner": True},
        format="json",
    )
    assert reg2.status_code == 201
    assert draws.unpaired_count(cat_doubles) == 2

    # DrawView reports unpaired_count=2
    BracketTemplate.objects.create(
        name="Simple KO", kind=BracketTemplate.Kind.KNOCKOUT, structure={"min_entries": 2}
    )
    draw_res = org.get(f"/api/v1/categories/{cat_doubles.id}/draw/")
    assert draw_res.status_code == 200
    assert draw_res.json()["unpaired_count"] == 2

    # Combine both unpaired entries into one Team pair
    combined = org.post(
        f"/api/v1/categories/{cat_doubles.id}/pairs/combine/",
        {
            "registration_a_id": reg1.json()["registration"]["id"],
            "registration_b_id": reg2.json()["registration"]["id"],
        },
        format="json",
    )
    assert combined.status_code == 201, combined.content
    assert combined.json()["display_name"] == "Solo A & Solo B"
    assert combined.json()["needs_partner"] is False
    assert draws.unpaired_count(cat_doubles) == 0

    # Verification summary has zero private fields anywhere in payload
    summary = org.get(f"/api/v1/festivals/{fest.slug}/verification-summary/")
    assert summary.status_code == 200
    body_text = str(summary.json())
    assert "9111111111" not in body_text
    assert summary.json()["counts"]["approved_entries"] == 1
    assert summary.json()["counts"]["missing_phone"] == 1
    assert summary.json()["by_village"][0]["village_unit"] == "Unit 1"
    assert Draw.objects.filter(category=cat_open).count() == 0


def test_convergence_stale_conflict_sync_and_scoped_organizer_isolation():
    from sync_engine.models import SyncConflict, SyncMutationLog

    fest_a, _, cat_a, _, _, _ = _setup_event()
    fest_b = Festival.objects.create(
        title="Other Meet",
        slug="other-meet",
        start_date=date(2027, 2, 1),
        is_published=True,
        public_intake_open=True,
    )
    mod_b = ActivityModule.objects.create(festival=fest_b, name="Other Game")
    cat_b = EventCategory.objects.create(module=mod_b, name="Open")

    org_a, _ = _user_client(
        "orga@test.com", "Org A", RoleAssignment.Role.ORGANIZER, scope_festival_id=fest_a.id
    )
    org_global, _ = _user_client("orgg@test.com", "Org Global", RoleAssignment.Role.ORGANIZER)
    judge, _ = _user_client(
        "judge@test.com", "Judge", RoleAssignment.Role.JUDGE, scope_festival_id=fest_a.id
    )
    editor, _ = _user_client("editor@test.com", "Editor", RoleAssignment.Role.EDITOR)
    tm, _ = _user_client("tm@test.com", "TM", RoleAssignment.Role.TEAM_MANAGER)
    anon = IntakeClient()

    rb = anon.post(
        f"/api/v1/festivals/{fest_b.slug}/intake/",
        {
            "request_type": "ADD_EVENTS",
            "full_name": "Fest B User",
            "items": [{"category_id": str(cat_b.id)}],
        },
        format="json",
    ).json()
    req_b = RegistrationRequest.objects.get(reference_code=rb["reference_code"])

    # Scoped Organizer A, Judge, Editor, Team Manager cannot view/review Fest B requests
    for cl in (org_a, judge, editor, tm):
        assert cl.get(f"/api/v1/festivals/{fest_b.slug}/requests/").status_code == 403
        assert cl.post(f"/api/v1/requests/{req_b.id}/reject/", {}, format="json").status_code == 403
        assert cl.get(f"/api/v1/festivals/{fest_b.slug}/verification-summary/").status_code == 403

    # Sync pull for scoped Organizer A omits Fest B requests
    pull_a = org_a.get("/api/v1/sync/pull/").json()
    assert all(r["festival_id"] != str(fest_b.id) for r in pull_a["registration_requests"])

    # T051: Stale-version offline conflict creates SyncConflict + MERGED_WITH_CONFLICT log (no 500!)
    assert (
        org_global.post(f"/api/v1/requests/{req_b.id}/reject/", {"base_version": 1}).status_code
        == 200
    )
    mut_id = str(uuid.uuid4())
    push = org_global.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": mut_id,
                    "entity_type": "RegistrationRequest",
                    "entity_id": str(req_b.id),
                    "operation": "UPSERT",
                    "base_version": 1,
                    "payload": {"action": "approve"},
                    "field_timestamps": {},
                }
            ]
        },
        format="json",
    )
    assert push.status_code == 200
    assert push.json()["results"][0]["status"] == "MERGED_WITH_CONFLICT"
    assert (
        SyncMutationLog.objects.get(mutation_id=mut_id).status
        == SyncMutationLog.Status.MERGED_WITH_CONFLICT
    )
    assert SyncConflict.objects.filter(
        entity_type="RegistrationRequest", entity_id=req_b.id
    ).exists()


def test_convergence_no_phone_oracle_apply_correction_scope_and_routing():
    fest, _, cat_open, cat_senior, cat_doubles, cat_stage = _setup_event()
    other_fest = Festival.objects.create(title="F2", slug="f2", is_published=True)
    other_mod = ActivityModule.objects.create(festival=other_fest, name="Other")
    other_cat = EventCategory.objects.create(module=other_mod, name="Open")
    org, _ = _user_client("orgc@test.com", "Org C", RoleAssignment.Role.ORGANIZER)

    existing = MemberProfile.objects.create(
        full_name="Real Person",
        village_unit="Town",
        phone="+919888877777",
        approx_age=30,
    )
    other_member = MemberProfile.objects.create(full_name="Other Person")
    other_reg = EventRegistration.objects.create(category=other_cat, member=other_member)
    own_reg = EventRegistration.objects.create(category=cat_open, member=existing)

    anon = IntakeClient()
    # T054: Dummy name + real phone MUST NOT reveal phone registration.
    probe = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/check-duplicate/",
        {"full_name": "xxx", "phone": "9888877777"},
        format="json",
    )
    assert probe.status_code == 200
    assert probe.json() == {"possible_match": False}

    # Matching name + phone still warns.
    legit = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/check-duplicate/",
        {"full_name": "real person", "phone": "9888877777"},
        format="json",
    )
    assert legit.json() == {"possible_match": True}

    # T066, changed by spec 032 FR-022: a group for women asks for the gender.
    cat_f = EventCategory.objects.create(
        module=cat_open.module,
        name="Women",
        gender_filter="FEMALE",
        module_signature="group:women",
    )
    w_res = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "New NoGender",
            "items": [{"category_id": str(cat_f.id)}],
        },
        format="json",
    )
    assert w_res.status_code == 400
    assert w_res.json()["code"] == "details_required"
    assert w_res.json()["fields"] == ["gender"]

    # T052: apply_correction rejects removing another festival's / member's registration
    c_res = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "request_type": "CORRECTION",
            "full_name": "Real Person",
            "phone": "9777766666",
            "items": [{"category_id": str(cat_stage.id), "performance_title": "My Poem"}],
        },
        format="json",
    ).json()
    c_obj = RegistrationRequest.objects.get(reference_code=c_res["reference_code"])
    bad_rm = org.post(
        f"/api/v1/requests/{c_obj.id}/apply-correction/",
        {
            "target_member_id": str(existing.id),
            "remove_registration_ids": [str(other_reg.id)],
        },
        format="json",
    )
    assert bad_rm.status_code == 404
    assert EventRegistration.objects.filter(pk=other_reg.id).exists()

    # T071: approve_request refuses non-NEW unless allow_non_new=True
    assert org.post(f"/api/v1/requests/{c_obj.id}/approve/", {}, format="json").status_code == 400

    # Valid correction removes own_reg and adds cultural stage entry with performance_title
    ok_corr = org.post(
        f"/api/v1/requests/{c_obj.id}/apply-correction/",
        {
            "target_member_id": str(existing.id),
            "field_choices": {"phone": "incoming", "approx_age": "incoming"},
            "remove_registration_ids": [str(own_reg.id)],
        },
        format="json",
    )
    assert ok_corr.status_code == 200
    existing.refresh_from_db()
    assert existing.phone == "+919777766666"
    assert existing.approx_age == 30  # None incoming did not wipe approx_age
    assert not EventRegistration.objects.filter(pk=own_reg.id).exists()
    assert EventRegistration.objects.filter(
        member=existing, category=cat_stage, performance_title="My Poem"
    ).exists()

    # T056: AUTO_ADDED merge updates team name & prevents locked-bracket mutation
    r_auto = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Auto Dup",
            "village_unit": "V1",
            "items": [
                {
                    "category_id": str(cat_doubles.id),
                    "partner_mode": "NAMED",
                    "partner_name": "Partner X",
                }
            ],
        },
        format="json",
    ).json()
    auto_req = RegistrationRequest.objects.get(reference_code=r_auto["reference_code"])
    Draw.objects.create(category=cat_doubles, kind="KNOCKOUT", state=Draw.State.LOCKED)
    locked_merge = org.post(
        f"/api/v1/requests/{auto_req.id}/merge/",
        {"target_member_id": str(existing.id)},
        format="json",
    )
    assert locked_merge.status_code == 409
    assert locked_merge.json()["code"] == "bracket_locked"

    # T073: pairs/combine validation & verification summary complete assertions
    summary = org.get(f"/api/v1/festivals/{fest.slug}/verification-summary/").json()
    assert "activities_hi" in summary["by_village"][0]["entries"][0]
    assert not (set(summary["by_village"][0]["entries"][0].keys()) & PRIVATE_PUBLIC_FORBIDDEN_KEYS)
    assert (
        org.post(
            f"/api/v1/categories/{cat_open.id}/pairs/combine/",
            {"registration_a_id": str(uuid.uuid4()), "registration_b_id": str(uuid.uuid4())},
            format="json",
        ).status_code
        == 400
    )


def test_convergence_throttles_submit_and_status():
    fest, _, cat_open, _, _, _ = _setup_event()
    anon = IntakeClient()
    codes = []
    for i in range(61):
        r = anon.post(
            f"/api/v1/festivals/{fest.slug}/intake/",
            {
                "full_name": f"Burst {i}",
                "phone": f"98000{i:05d}",
                "items": [{"category_id": str(cat_open.id)}],
            },
            format="json",
        )
        codes.append(r.status_code)
    assert 429 in codes
    cache.clear()
    st_codes = [
        anon.get(f"/api/v1/festivals/{fest.slug}/intake/status/REG-ABCDEF/").status_code
        for _ in range(61)
    ]
    assert 429 in st_codes


def test_phase11_idempotency_integrity_error_and_permanent_replay():
    from datetime import timedelta
    from unittest.mock import patch

    from django.db import IntegrityError
    from django.utils import timezone

    fest, _, cat_open, _, _, cat_stage = _setup_event()
    anon = IntakeClient()
    idem_key = str(uuid.uuid4())
    payload = {
        "idempotency_key": idem_key,
        "request_type": "NEW",
        "full_name": "Race Player",
        "village_unit": "North",
        "items": [{"category_id": str(cat_stage.id), "performance_title": "Raga Yaman"}],
    }

    # T094 (1): Simulate concurrent IntegrityError collision during RegistrationRequest creation.
    # Pre-create the competing committed row outside the atomic block, then raise IntegrityError.
    existing = RegistrationRequest.objects.create(
        festival=fest,
        reference_code="REG-RACE01",
        request_type=RegistrationRequest.RequestType.NEW,
        status=RegistrationRequest.Status.WAITING,
        full_name="Race Player",
        village_unit="North",
        idempotency_key=idem_key,
    )
    from events.services import intake as intake_svc

    with patch.object(
        RegistrationRequest.objects,
        "create",
        side_effect=IntegrityError("duplicate key value violates unique constraint"),
    ):
        # Bypass the pre-check inside submit_intake so the IntegrityError catch path executes.
        real_filter = RegistrationRequest.objects.filter
        call_count = {"n": 0}

        def _miss_precheck_once(*args, **kwargs):
            if call_count["n"] == 0 and kwargs.get("idempotency_key") == idem_key:
                call_count["n"] += 1
                return RegistrationRequest.objects.none()
            return real_filter(*args, **kwargs)

        with patch.object(RegistrationRequest.objects, "filter", side_effect=_miss_precheck_once):
            req_out, is_replay = intake_svc.submit_intake(festival=fest, data=payload)
    assert is_replay is True
    assert req_out is not None
    assert req_out.reference_code == existing.reference_code
    assert RegistrationRequest.objects.filter(festival=fest, idempotency_key=idem_key).count() == 1

    # T106: Replay still works when original request is older than 24h (matches DB constraint).
    RegistrationRequest.objects.filter(pk=existing.pk).update(
        created_at=timezone.now() - timedelta(hours=36)
    )
    replay_old = anon.post(f"/api/v1/festivals/{fest.slug}/intake/", payload, format="json")
    assert replay_old.status_code == 200
    assert replay_old.json()["reference_code"] == existing.reference_code

    # T094 (3): AUTO_ADDED persists performance_title on EventRegistration.
    r_perf = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Singer One",
            "village_unit": "East",
            "items": [{"category_id": str(cat_stage.id), "performance_title": "Evening Bhajan"}],
        },
        format="json",
    )
    assert r_perf.status_code == 201
    assert r_perf.json()["status"] == "AUTO_ADDED"
    assert EventRegistration.objects.filter(
        category=cat_stage,
        member__full_name="Singer One",
        performance_title="Evening Bhajan",
    ).exists()


def test_phase11_waiting_routes_phone_matching_timezone_and_approx_age_validator():
    import unicodedata
    from datetime import UTC, datetime
    from unittest.mock import patch

    from django.core.exceptions import ValidationError

    from accounts.models import community_today
    from events.services import intake as intake_svc

    fest, mod_a, cat_open, cat_senior, _, _ = _setup_event()
    cat_women = EventCategory.objects.create(
        module=mod_a,
        name="Women Singles",
        entry_type=EventCategory.EntryType.SOLO,
        gender_filter="FEMALE",
        module_signature="group:women",
    )
    anon = IntakeClient()

    # T094 (2): WAITING for locked_bracket, gender_mismatch, missing_dob, and ADD_EVENTS.
    Draw.objects.create(category=cat_open, kind="KNOCKOUT", state=Draw.State.LOCKED)
    r_locked = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {"full_name": "Locked Player", "items": [{"category_id": str(cat_open.id)}]},
        format="json",
    )
    assert r_locked.status_code == 201
    assert r_locked.json()["status"] == "WAITING"
    req_locked = RegistrationRequest.objects.get(reference_code=r_locked.json()["reference_code"])
    assert any(w["code"] == "bracket_locked" for w in req_locked.warnings)

    r_gender = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Male In Women",
            "gender": "MALE",
            "items": [{"category_id": str(cat_women.id)}],
        },
        format="json",
    )
    assert r_gender.status_code == 201
    assert r_gender.json()["status"] == "WAITING"
    req_gender = RegistrationRequest.objects.get(reference_code=r_gender.json()["reference_code"])
    assert any(w["code"] == "gender_mismatch" for w in req_gender.warnings)

    r_dob = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {"full_name": "Missing Dob", "items": [{"category_id": str(cat_senior.id)}]},
        format="json",
    )
    assert r_dob.status_code == 400
    assert r_dob.json()["fields"] == ["age"]

    r_add = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "request_type": "ADD_EVENTS",
            "full_name": "Add Event User",
            "gender": "FEMALE",
            "items": [{"category_id": str(cat_women.id)}],
        },
        format="json",
    )
    assert r_add.status_code == 201
    assert r_add.json()["status"] == "WAITING"
    req_add = RegistrationRequest.objects.get(reference_code=r_add.json()["reference_code"])
    assert any(w["code"] == "request_type_needs_review" for w in req_add.warnings)

    # T105: find_member_matches loads phone hits even when unrelated first_token rows exist.
    nfc_name = unicodedata.normalize("NFC", "रेखा  शर्मा")
    nfd_name = unicodedata.normalize("NFD", "रेखा शर्मा")
    MemberProfile.objects.create(full_name="रेखा पटेल", phone="+919666600001")
    target = MemberProfile.objects.create(full_name=nfc_name, phone="+919666600002")
    hits = intake_svc.find_member_matches(
        full_name=nfd_name,
        phone="+919666600002",
        require_name_match=True,
    )
    assert [h["member"].id for h in hits] == [target.id]
    assert (
        intake_svc.find_member_matches(
            full_name="रेखा अन्य",
            phone="+919666600002",
            require_name_match=True,
        )
        == []
    )

    # T112: >200 same-first-token pool without matching phone + NFC/NFD normalization still matches.
    MemberProfile.objects.bulk_create(
        [MemberProfile(full_name=f"रमेश  कुमार{idx:03d}", village_unit="UnitA") for idx in range(210)]
    )
    deep_target = MemberProfile.objects.create(
        full_name=unicodedata.normalize("NFC", "रमेश  पटेल"), village_unit="UnitB"
    )
    deep_hits = intake_svc.find_member_matches(
        full_name=unicodedata.normalize("NFD", "रमेश पटेल"),
        village_unit="UnitB",
    )
    assert [h["member"].id for h in deep_hits] == [deep_target.id]

    # T098: community_today() uses Asia/Kolkata (+05:30), so 2026-12-31T20:00Z is 2027-01-01.
    with patch("django.utils.timezone.now", return_value=datetime(2026, 12, 31, 20, 0, tzinfo=UTC)):
        assert community_today() == date(2027, 1, 1)

    # T107: RegistrationRequest.approx_age field validators reject 0 and 121.
    for bad_age in (0, 121):
        invalid_req = RegistrationRequest(
            festival=fest,
            reference_code=f"REG-BAD{bad_age}",
            full_name="Bad Age",
            approx_age=bad_age,
        )
        with pytest.raises(ValidationError) as exc_info:
            invalid_req.full_clean()
        assert "approx_age" in exc_info.value.message_dict


def test_phase11_approve_partner_links_merge_prune_phone_guard_and_locked_409():
    fest, _, cat_open, _, cat_doubles, cat_stage = _setup_event()
    org, _ = _user_client("org_p11@test.com", "Org P11", RoleAssignment.Role.ORGANIZER)
    anon = IntakeClient()

    partner = MemberProfile.objects.create(
        full_name="Partner Free", village_unit="West", phone="+919500011111"
    )
    busy_solo_partner = MemberProfile.objects.create(
        full_name="Partner Busy Solo", village_unit="West", phone="+919500011112"
    )
    EventRegistration.objects.create(
        category=cat_doubles, member=busy_solo_partner, needs_partner=True
    )
    busy_team_partner = MemberProfile.objects.create(
        full_name="Partner Busy Team", village_unit="West", phone="+919500011113"
    )
    teammate = MemberProfile.objects.create(full_name="Teammate", village_unit="West")
    existing_team = Team.objects.create(
        category=cat_doubles, name="Busy Pair", captain_member=busy_team_partner
    )
    existing_team.members.create(member=busy_team_partner)
    existing_team.members.create(member=teammate)
    EventRegistration.objects.create(category=cat_doubles, team=existing_team)

    # T095: approve with partner already in solo/needs_partner OR TeamMember -> 409 already_entered.
    r_wait = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "request_type": "NEW",
            "full_name": "Approve Candidate",
            "gender": "FEMALE",
            "village_unit": "East",
            "items": [
                {
                    "category_id": str(cat_doubles.id),
                    "partner_mode": "NAMED",
                    "partner_name": "Partner Free",
                }
            ],
        },
        format="json",
    ).json()
    wait_obj = RegistrationRequest.objects.get(reference_code=r_wait["reference_code"])
    # Force WAITING so we can exercise approve_request directly.
    wait_obj.status = RegistrationRequest.Status.WAITING
    wait_obj.save(update_fields=["status"])
    EventRegistration.objects.filter(category=cat_doubles, team__name__contains="Approve").delete()

    for busy in (busy_solo_partner, busy_team_partner):
        conflict_res = org.post(
            f"/api/v1/requests/{wait_obj.id}/approve/",
            {
                "base_version": wait_obj.version,
                "partner_links": {str(cat_doubles.id): str(busy.id)},
            },
            format="json",
        )
        assert conflict_res.status_code == 409
        assert conflict_res.json()["code"] == "already_entered"
    assert (
        not MemberProfile.objects.filter(full_name="Approve Candidate", deleted_at__isnull=True)
        .exclude(pk=wait_obj.matched_member_id)
        .exists()
    )

    # T094 (4): Happy-path approve with partner_links + intake.approved history.
    ok_app = org.post(
        f"/api/v1/requests/{wait_obj.id}/approve/",
        {
            "base_version": wait_obj.version,
            "partner_links": {str(cat_doubles.id): str(partner.id)},
        },
        format="json",
    )
    assert ok_app.status_code == 200, ok_app.content
    assert ok_app.json()["status"] == "APPROVED"
    assert Team.objects.filter(
        category=cat_doubles, name="Approve Candidate & Partner Free"
    ).exists()
    assert HistoryEntry.objects.filter(
        action="intake.approved", target_id=str(wait_obj.id)
    ).exists()

    # T099 (backend): candidate_matches.existing_category_ids includes TeamMember doubles, deduped.
    r_cand = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "request_type": "ADD_EVENTS",
            "full_name": "Partner Busy Team",
            "village_unit": "West",
            "phone": "+919500011113",
            "items": [{"category_id": str(cat_open.id)}],
        },
        format="json",
    ).json()
    inbox = org.get(f"/api/v1/festivals/{fest.slug}/requests/").json()
    cand_req = next(r for r in inbox["results"] if r["reference_code"] == r_cand["reference_code"])
    matched_cand = next(
        c for c in cand_req["candidate_matches"] if c["id"] == str(busy_team_partner.id)
    )
    assert matched_cand["existing_category_ids"] == [str(cat_doubles.id)]

    # T094 (4) + T107 + T091: Happy-path AUTO_ADDED merge (reassignment, team.name rename,
    # guest retirement, pruned duplicate created_registration_ids, blank phone guard).
    existing = MemberProfile.objects.create(
        full_name="Target Player",
        village_unit="Central",
        phone="+919800011111",
    )
    dup_solo = EventRegistration.objects.create(category=cat_open, member=existing)
    assert dup_solo.pk is not None

    r_auto = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Auto Guest",
            "village_unit": "Central",
            "phone": "",
            "items": [
                {"category_id": str(cat_open.id)},
                {"category_id": str(cat_stage.id), "performance_title": "Flute"},
                {
                    "category_id": str(cat_doubles.id),
                    "partner_mode": "NAMED",
                    "partner_name": "Second Player",
                },
            ],
        },
        format="json",
    ).json()
    auto_req = RegistrationRequest.objects.get(reference_code=r_auto["reference_code"])
    old_guest = auto_req.matched_member
    assert old_guest is not None
    orig_ids = list(auto_req.created_registration_ids)
    assert len(orig_ids) == 3

    dup_reg_id = str(EventRegistration.objects.get(pk__in=orig_ids, category=cat_open).id)
    stage_reg_id = str(EventRegistration.objects.get(pk__in=orig_ids, category=cat_stage).id)
    doubles_reg = EventRegistration.objects.get(pk__in=orig_ids, category=cat_doubles)
    doubles_reg_id = str(doubles_reg.id)

    merged = org.post(
        f"/api/v1/requests/{auto_req.id}/merge/",
        {
            "base_version": auto_req.version,
            "target_member_id": str(existing.id),
            "field_choices": {"phone": "incoming"},
        },
        format="json",
    )
    assert merged.status_code == 200, merged.content
    assert merged.json()["status"] == "MERGED"
    # T091: blank incoming phone did NOT wipe non-empty existing.phone.
    existing.refresh_from_db()
    assert existing.phone == "+919800011111"
    # T107: deleted duplicate reg ID pruned from created_registration_ids.
    auto_req.refresh_from_db()
    assert dup_reg_id not in auto_req.created_registration_ids
    assert set(auto_req.created_registration_ids) == {stage_reg_id, doubles_reg_id}
    # Solo registration reassigned to target, team renamed & captain updated, old guest retired.
    assert EventRegistration.objects.get(pk=stage_reg_id).member_id == existing.id
    doubles_reg.refresh_from_db()
    assert doubles_reg.team is not None
    assert doubles_reg.team.captain_member_id == existing.id
    assert doubles_reg.team.name == "Target Player & Second Player"
    old_guest.refresh_from_db()
    assert old_guest.deleted_at is not None
    assert old_guest.claim_code is None

    # T094 (5): Locked 409 on approve, apply_correction, and undo.
    Draw.objects.create(category=cat_open, kind="KNOCKOUT", state=Draw.State.LOCKED)
    r_wait_lock = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {"full_name": "Lock Approve", "items": [{"category_id": str(cat_open.id)}]},
        format="json",
    ).json()
    wait_lock = RegistrationRequest.objects.get(reference_code=r_wait_lock["reference_code"])
    res_app_lock = org.post(f"/api/v1/requests/{wait_lock.id}/approve/", {}, format="json")
    assert res_app_lock.status_code == 409
    assert res_app_lock.json()["code"] == "bracket_locked"

    res_corr_lock = org.post(
        f"/api/v1/requests/{wait_lock.id}/apply-correction/",
        {"target_member_id": str(existing.id), "add_category_ids": [str(cat_open.id)]},
        format="json",
    )
    assert res_corr_lock.status_code == 409
    assert res_corr_lock.json()["code"] == "bracket_locked"

    r_auto_lock = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {"full_name": "Lock Undo", "items": [{"category_id": str(cat_stage.id)}]},
        format="json",
    ).json()
    auto_lock = RegistrationRequest.objects.get(reference_code=r_auto_lock["reference_code"])
    Draw.objects.create(
        category=cat_stage,
        kind="KNOCKOUT",
        state=Draw.State.LOCKED,
        slots=list(auto_lock.created_registration_ids),
    )
    res_undo_lock = org.post(f"/api/v1/requests/{auto_lock.id}/undo/", {}, format="json")
    assert res_undo_lock.status_code == 409
    assert res_undo_lock.json()["code"] == "bracket_locked"


def test_phase11_sync_actions_conflict_revert_validation_and_forbidden():
    from sync_engine.models import SyncConflict

    fest, _, cat_open, _, cat_doubles, cat_stage = _setup_event()
    org, _ = _user_client("org_sync@test.com", "Org Sync", RoleAssignment.Role.ORGANIZER)
    member_client, _ = _user_client("mem_sync@test.com", "Plain Member", RoleAssignment.Role.MEMBER)
    anon = IntakeClient()

    partner = MemberProfile.objects.create(full_name="Sync Partner", village_unit="V1")
    target = MemberProfile.objects.create(
        full_name="Sync Target", village_unit="V1", phone="+919700011111"
    )

    def _push(client, entity_id, base_version, payload):
        return client.post(
            "/api/v1/sync/push/",
            {
                "mutations": [
                    {
                        "mutation_id": str(uuid.uuid4()),
                        "entity_type": "RegistrationRequest",
                        "entity_id": str(entity_id),
                        "operation": "UPSERT",
                        "base_version": base_version,
                        "payload": payload,
                        "field_timestamps": {},
                    }
                ]
            },
            format="json",
        )

    # T090 + T094 (6): Sync approve forwards partner_links and allow_non_new.
    r_app = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "request_type": "ADD_EVENTS",
            "full_name": "Sync New",
            "village_unit": "V1",
            "items": [
                {
                    "category_id": str(cat_doubles.id),
                    "partner_mode": "NAMED",
                    "partner_name": "Sync Partner",
                }
            ],
        },
        format="json",
    ).json()
    req_app = RegistrationRequest.objects.get(reference_code=r_app["reference_code"])

    # Non-staff push -> REJECTED_FORBIDDEN.
    forb = _push(member_client, req_app.id, req_app.version, {"action": "approve"})
    assert forb.status_code == 200
    assert forb.json()["results"][0]["status"] == "REJECTED_FORBIDDEN"

    # Invalid action & invalid container types -> REJECTED_INVALID.
    for bad_payload in (
        {"action": "bogus"},
        {"action": "approve", "category_ids": "not-a-list"},
        {"action": "approve", "partner_links": ["not-a-dict"]},
        {"action": "merge", "target_member_id": str(target.id), "field_choices": ["bad"]},
        {
            "action": "apply_correction",
            "target_member_id": str(target.id),
            "remove_registration_ids": "not-a-list",
        },
        {
            "action": "apply_correction",
            "target_member_id": str(target.id),
            "add_category_ids": "not-a-list",
        },
        {
            "action": "apply_correction",
            "target_member_id": str(target.id),
            "add_category_ids": ["not-a-uuid"],
        },
        {
            "action": "merge",
            "target_member_id": "not-a-uuid",
            "field_choices": {},
        },
    ):
        bad_res = _push(org, req_app.id, req_app.version, bad_payload)
        assert bad_res.status_code == 200
        assert bad_res.json()["results"][0]["status"] == "REJECTED_INVALID"

    # Happy-path sync approve with allow_non_new + partner_links.
    ok_app = _push(
        org,
        req_app.id,
        req_app.version,
        {
            "action": "approve",
            "allow_non_new": True,
            "partner_links": {str(cat_doubles.id): str(partner.id)},
        },
    )
    assert ok_app.status_code == 200
    assert ok_app.json()["results"][0]["status"] == "APPLIED"
    assert Team.objects.filter(category=cat_doubles, name="Sync New & Sync Partner").exists()

    # Sync merge.
    r_merge = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "request_type": "ADD_EVENTS",
            "full_name": "Sync Target",
            "village_unit": "V1",
            "items": [{"category_id": str(cat_open.id)}],
        },
        format="json",
    ).json()
    req_merge = RegistrationRequest.objects.get(reference_code=r_merge["reference_code"])
    ok_merge = _push(
        org,
        req_merge.id,
        req_merge.version,
        {
            "action": "merge",
            "target_member_id": str(target.id),
            "field_choices": {},
            "add_items": True,
        },
    )
    assert ok_merge.json()["results"][0]["status"] == "APPLIED"
    req_merge.refresh_from_db()
    assert req_merge.status == RegistrationRequest.Status.MERGED

    # Sync apply_correction.
    r_corr = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "request_type": "CORRECTION",
            "full_name": "Sync Target",
            "items": [{"category_id": str(cat_stage.id)}],
        },
        format="json",
    ).json()
    req_corr = RegistrationRequest.objects.get(reference_code=r_corr["reference_code"])
    ok_corr = _push(
        org,
        req_corr.id,
        req_corr.version,
        {
            "action": "apply_correction",
            "target_member_id": str(target.id),
            "field_choices": {},
            "add_category_ids": [str(cat_stage.id)],
            "remove_registration_ids": [],
        },
    )
    assert ok_corr.json()["results"][0]["status"] == "APPLIED"
    req_corr.refresh_from_db()
    assert req_corr.status == RegistrationRequest.Status.APPROVED

    # Sync undo on AUTO_ADDED.
    r_undo = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {"full_name": "Undo Sync Player", "items": [{"category_id": str(cat_open.id)}]},
        format="json",
    ).json()
    req_undo = RegistrationRequest.objects.get(reference_code=r_undo["reference_code"])
    ok_undo = _push(org, req_undo.id, req_undo.version, {"action": "undo"})
    assert ok_undo.json()["results"][0]["status"] == "APPLIED"
    req_undo.refresh_from_db()
    assert req_undo.status == RegistrationRequest.Status.UNDONE

    # T089: Resolving a RegistrationRequest conflict with REVERTED returns 400 (never 500).
    stale_res = _push(org, req_undo.id, 1, {"action": "reject"})
    assert stale_res.json()["results"][0]["status"] == "MERGED_WITH_CONFLICT"
    conflict_id = stale_res.json()["results"][0]["conflict_id"]
    rev_res = org.post(
        f"/api/v1/conflicts/{conflict_id}/resolve/",
        {"action": "REVERTED"},
        format="json",
    )
    assert rev_res.status_code == 400
    assert SyncConflict.objects.get(pk=conflict_id).resolution_status == (
        SyncConflict.ResolutionStatus.OPEN
    )


def test_phase11_pairs_combine_audit_guards_and_full_verification_summary():
    fest, _, cat_open, _, cat_doubles, _ = _setup_event()
    org, _ = _user_client("org_sum@test.com", "Org Sum", RoleAssignment.Role.ORGANIZER)
    member_client, _ = _user_client("mem_sum@test.com", "Plain Mem", RoleAssignment.Role.MEMBER)
    anon = IntakeClient()

    p1 = MemberProfile.objects.create(
        full_name="Pair One", village_unit="Alpha", phone="+919400011111"
    )
    p2 = MemberProfile.objects.create(full_name="Pair Two", village_unit="")
    p3 = MemberProfile.objects.create(full_name="Solo Wait", village_unit="Beta")

    r1 = org.post(
        f"/api/v1/categories/{cat_doubles.id}/pairs/",
        {"member_a_id": str(p1.id), "needs_partner": True},
        format="json",
    ).json()["registration"]
    r2 = org.post(
        f"/api/v1/categories/{cat_doubles.id}/pairs/",
        {"member_a_id": str(p2.id), "needs_partner": True},
        format="json",
    ).json()["registration"]
    r3 = org.post(
        f"/api/v1/categories/{cat_doubles.id}/pairs/",
        {"member_a_id": str(p3.id), "needs_partner": True},
        format="json",
    ).json()["registration"]
    normal_solo = EventRegistration.objects.create(category=cat_open, member=p3)

    # T094 (8): Non-staff 403, same-ID/non-unpaired 400, bracket exclusion, pair.combined audit.
    assert (
        member_client.post(
            f"/api/v1/categories/{cat_doubles.id}/pairs/combine/",
            {"registration_a_id": r1["id"], "registration_b_id": r2["id"]},
            format="json",
        ).status_code
        == 403
    )
    assert (
        org.post(
            f"/api/v1/categories/{cat_doubles.id}/pairs/combine/",
            {"registration_a_id": r1["id"], "registration_b_id": r1["id"]},
            format="json",
        ).status_code
        == 400
    )
    assert (
        org.post(
            f"/api/v1/categories/{cat_doubles.id}/pairs/combine/",
            {"registration_a_id": r1["id"], "registration_b_id": str(normal_solo.id)},
            format="json",
        ).status_code
        == 400
    )
    assert draws.active_entries(cat_doubles) == []

    combined = org.post(
        f"/api/v1/categories/{cat_doubles.id}/pairs/combine/",
        {"registration_a_id": r1["id"], "registration_b_id": r2["id"]},
        format="json",
    )
    assert combined.status_code == 201
    assert HistoryEntry.objects.filter(
        action="pair.combined", target_id=str(cat_doubles.id)
    ).exists()
    assert len(draws.active_entries(cat_doubles)) == 1
    assert draws.active_entries(cat_doubles)[0].id == uuid.UUID(combined.json()["id"])
    assert r3["id"] != combined.json()["id"]

    # Create 1 AUTO_ADDED and 1 WAITING request for summary counts.
    anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Auto Summary",
            "village_unit": "Gamma",
            "date_of_birth": "1995-01-01",
            "phone": "9400099999",
            "items": [{"category_id": str(cat_open.id)}],
        },
        format="json",
    )
    anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "request_type": "CORRECTION",
            "full_name": "Waiting Summary",
            "correction_note": "Fix age",
        },
        format="json",
    )

    # T094 (9): Full verification-summary counts, team_members, share_links, recursive zero-leak.
    summary = org.get(f"/api/v1/festivals/{fest.slug}/verification-summary/").json()
    assert summary["counts"] == {
        "approved_entries": 4,  # combined pair, r3 unpaired, normal_solo, Auto Summary
        "waiting_requests": 1,
        "auto_added_requests": 1,
        "unpaired_doubles": 1,
        "missing_dob": 3,  # p1, p2, p3
        "missing_phone": 2,  # p2, p3
        "missing_village": 1,  # p2
    }
    doubles_group = next(
        g for g in summary["by_activity"] if g["category_id"] == str(cat_doubles.id)
    )
    pair_entry = next(e for e in doubles_group["entries"] if not e["needs_partner"])
    assert pair_entry["team_members"] == [
        {"display_name": "Pair One", "village_unit": "Alpha"},
        {"display_name": "Pair Two", "village_unit": ""},
    ]
    assert summary["share_links"] == {
        "list_url": f"/events/{fest.slug}",
        "register_url": f"/events/{fest.slug}/register",
    }

    def _collect_keys(node):
        keys = set()
        if isinstance(node, dict):
            for k, v in node.items():
                keys.add(k)
                keys |= _collect_keys(v)
        elif isinstance(node, list):
            for item in node:
                keys |= _collect_keys(item)
        return keys

    assert not (_collect_keys(summary) & PRIVATE_PUBLIC_FORBIDDEN_KEYS)
    assert "9400011111" not in str(summary)
    assert "9400099999" not in str(summary)


def test_receipt_and_status_include_hindi_labels_and_fallback_for_old_snapshots():
    fest, mod_a, cat_open, _, _, _ = _setup_event()
    mod_a.name_hi = "बोर्ड खेल"
    mod_a.save(update_fields=["name_hi"])
    cat_open.name_hi = "ओपन एकल"
    cat_open.save(update_fields=["name_hi"])

    anon = IntakeClient()
    res = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        {
            "full_name": "Asha Verma",
            "date_of_birth": "1995-03-10",
            "village_unit": "North Unit",
            "items": [{"category_id": str(cat_open.id)}],
        },
        format="json",
    )
    assert res.status_code == 201, res.content
    receipt = res.json()
    assert receipt["items"] == [
        {
            "module_label": "Board Game",
            "module_label_hi": "बोर्ड खेल",
            "category_label": "Open Singles",
            "category_label_hi": "ओपन एकल",
            "partner_mode": "NONE",
        }
    ]
    assert not (set(receipt.keys()) & PRIVATE_PUBLIC_FORBIDDEN_KEYS)

    status_res = anon.get(
        f"/api/v1/festivals/{fest.slug}/intake/status/{receipt['reference_code']}/"
    )
    assert status_res.status_code == 200
    assert status_res.json()["items"] == receipt["items"]

    # Older stored snapshot missing *_hi keys falls back to live EventCategory/module Hindi labels.
    req = RegistrationRequest.objects.get(reference_code=receipt["reference_code"])
    req.items = [
        {
            "category_id": str(cat_open.id),
            "module_label": "Board Game",
            "category_label": "Open Singles",
            "partner_mode": "NONE",
        },
        {
            "category_id": "not-a-uuid",
            "module_label": "Legacy Activity",
            "category_label": "Legacy Group",
            "partner_mode": "NONE",
        },
    ]
    req.save(update_fields=["items"])

    legacy_res = anon.get(
        f"/api/v1/festivals/{fest.slug}/intake/status/{receipt['reference_code']}/"
    )
    assert legacy_res.status_code == 200
    assert legacy_res.json()["items"] == [
        {
            "module_label": "Board Game",
            "module_label_hi": "बोर्ड खेल",
            "category_label": "Open Singles",
            "category_label_hi": "ओपन एकल",
            "partner_mode": "NONE",
        },
        {
            "module_label": "Legacy Activity",
            "module_label_hi": "",
            "category_label": "Legacy Group",
            "category_label_hi": "",
            "partner_mode": "NONE",
        },
    ]
    assert not (set(legacy_res.json().keys()) & PRIVATE_PUBLIC_FORBIDDEN_KEYS)
