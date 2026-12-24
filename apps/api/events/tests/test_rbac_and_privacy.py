"""RBAC and Privacy tests for Slice 03 (draft visibility, scoped Scorer, zero PII)."""

from __future__ import annotations

import datetime

import pytest
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment, User
from accounts.services.guests import create_guest_profile
from accounts.services.roles import assign_role
from events.models import ActivityModule, EventCategory, EventRegistration, Festival, Match

PRIVATE_KEYS = {"phone", "email", "address", "date_of_birth", "claim_code"}


def _assert_no_private_keys(obj: object) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            assert k not in PRIVATE_KEYS, f"Private key '{k}' leaked in public response!"
            _assert_no_private_keys(v)
    elif isinstance(obj, list):
        for item in obj:
            _assert_no_private_keys(item)


@pytest.mark.django_db
def test_unpublished_festival_hidden_and_public_endpoints_zero_pii():
    admin_user = User.objects.create_user(email="priv-admin@samaj.test")
    admin_profile = MemberProfile.objects.create(
        user=admin_user,
        full_name="Admin Person",
        phone="+919876543210",
        address="123 Secret Street",
        date_of_birth=datetime.date(1990, 5, 10),
    )
    assign_role(admin_profile, RoleAssignment.Role.ADMIN)

    guest = create_guest_profile(
        full_name="Walk-In Kid", phone="+919999988888", age_group="UNDER_16"
    )

    draft_fest = Festival.objects.create(title="Secret Draft Fest", is_published=False)
    pub_fest = Festival.objects.create(title="Public Fest 2026", is_published=True)
    mod = ActivityModule.objects.create(
        festival=pub_fest,
        name="Carrom",
        template_type=ActivityModule.TemplateType.SETS_POINTS,
    )
    cat = EventCategory.objects.create(
        module=mod,
        name="Under-16 Solo",
        entry_type=EventCategory.EntryType.SOLO,
        format=EventCategory.Format.MANUAL,
    )
    reg_a = EventRegistration.objects.create(category=cat, member=admin_profile)
    reg_b = EventRegistration.objects.create(category=cat, member=guest)
    Match.objects.create(
        category=cat,
        round_label="Final",
        side_a_registration=reg_a,
        side_b_registration=reg_b,
        status=Match.Status.SCHEDULED,
    )

    anon = APIClient()
    list_res = anon.get("/api/v1/festivals/")
    assert list_res.status_code == 200
    slugs = [f["slug"] for f in list_res.data]
    assert pub_fest.slug in slugs
    assert draft_fest.slug not in slugs

    # Draft festival returns 404 to public visitor
    assert anon.get(f"/api/v1/festivals/{draft_fest.slug}/").status_code == 404

    # Public category detail & offline bundle never expose PII
    cat_res = anon.get(f"/api/v1/categories/{cat.id}/")
    assert cat_res.status_code == 200
    _assert_no_private_keys(cat_res.data)
    assert "+919876543210" not in str(cat_res.data)
    assert "123 Secret Street" not in str(cat_res.data)
    assert str(guest.claim_code) not in str(cat_res.data)

    bundle_res = anon.get(f"/api/v1/festivals/{pub_fest.slug}/offline-bundle/")
    assert bundle_res.status_code == 200
    _assert_no_private_keys(bundle_res.data)


@pytest.mark.django_db
def test_a_scorer_scores_only_the_match_an_admin_gave_them():
    f1 = Festival.objects.create(title="Fest 1", is_published=True)
    mod_carrom = ActivityModule.objects.create(
        festival=f1, name="Carrom", live_status=ActivityModule.LiveStatus.LIVE
    )
    mod_chess = ActivityModule.objects.create(
        festival=f1,
        name="Chess",
        template_type=ActivityModule.TemplateType.WIN_DRAW_LOSS,
        live_status=ActivityModule.LiveStatus.LIVE,
    )
    cat_carrom = EventCategory.objects.create(module=mod_carrom, name="Carrom Open")
    cat_chess = EventCategory.objects.create(module=mod_chess, name="Chess Open")

    u1 = User.objects.create_user(email="p1@samaj.test")
    p1 = MemberProfile.objects.create(user=u1, full_name="Player One")
    u2 = User.objects.create_user(email="p2@samaj.test")
    p2 = MemberProfile.objects.create(user=u2, full_name="Player Two")

    scorer_user = User.objects.create_user(email="carrom-scorer@samaj.test")
    scorer_profile = MemberProfile.objects.create(user=scorer_user, full_name="Carrom Scorer")
    m_carrom = Match.objects.create(
        category=cat_carrom,
        side_a_registration=EventRegistration.objects.create(category=cat_carrom, member=p1),
        side_b_registration=EventRegistration.objects.create(category=cat_carrom, member=p2),
    )
    m_chess = Match.objects.create(
        category=cat_chess,
        side_a_registration=EventRegistration.objects.create(category=cat_chess, member=p1),
        side_b_registration=EventRegistration.objects.create(category=cat_chess, member=p2),
    )

    m_other = Match.objects.create(
        category=cat_carrom,
        side_a_registration=m_carrom.side_a_registration,
        side_b_registration=m_carrom.side_b_registration,
    )
    RoleAssignment.objects.create(
        member=scorer_profile,
        role=RoleAssignment.Role.MATCH_SCORER,
        scope_festival_id=f1.id,
        scope_item_id=m_carrom.pk,
    )

    client = APIClient()
    client.force_authenticate(user=scorer_user)

    # Allowed for the given match (non-innings uses completed/a final score, spec 057)
    ok_res = client.patch(
        f"/api/v1/matches/{m_carrom.id}/",
        {
            "status": "COMPLETED",
            "winner_side": "A",
            "score_payload": {"sets": [{"a": 21, "b": 8}, {"a": 21, "b": 9}]},
        },
        format="json",
    )
    assert ok_res.status_code == 200

    # Denied for another match of the same game, and for another game
    for other in (m_other, m_chess):
        denied_res = client.patch(
            f"/api/v1/matches/{other.id}/", {"status": "IN_PROGRESS"}, format="json"
        )
        assert denied_res.status_code == 403

    # The result ended the job: the same match is closed to them now.
    again = client.patch(f"/api/v1/matches/{m_carrom.id}/", {"notes": "late"}, format="json")
    assert again.status_code == 403


@pytest.mark.django_db
def test_member_team_self_registration_blocks_non_opted_in_teammate():
    f1 = Festival.objects.create(
        title="Team Fest", is_published=True, who_can_join=Festival.WhoCanJoin.MEMBERS
    )
    mod = ActivityModule.objects.create(
        festival=f1, name="Cricket", template_type=ActivityModule.TemplateType.CRICKET_INNINGS
    )
    cat = EventCategory.objects.create(
        module=mod,
        name="10-Over Teams",
        entry_type=EventCategory.EntryType.TEAM,
        registration_open=True,
    )

    u_self = User.objects.create_user(email="cap@samaj.test")
    MemberProfile.objects.create(user=u_self, full_name="Captain Self")

    u_private = User.objects.create_user(email="hidden@samaj.test")
    private_member = MemberProfile.objects.create(
        user=u_private, full_name="Hidden Member", directory_opt_in=False
    )

    client = APIClient()
    client.force_authenticate(user=u_self)

    # Attempting to pick non-opted-in member fails
    bad = client.post(
        f"/api/v1/categories/{cat.id}/registrations/",
        {
            "team_name": "Samaj XI",
            "teammates": [{"member_id": str(private_member.id)}],
        },
        format="json",
    )
    assert bad.status_code == 400

    # Using typed guest_name roster label succeeds
    good = client.post(
        f"/api/v1/categories/{cat.id}/registrations/",
        {
            "team_name": "Samaj XI",
            "teammates": [{"guest_name": "Rohan Uncle", "role_label": "Bowler"}],
        },
        format="json",
    )
    assert good.status_code == 201
    assert good.data["display_name"] == "Samaj XI"
    assert len(good.data["team_members"]) == 2


@pytest.mark.django_db
def test_scoped_member_manager_isolated_from_other_festival_intake_endpoints():
    """T073: Only global unscoped MEMBER_MANAGER may review intake or view summary."""
    from events.models import RegistrationRequest

    fest_a = Festival.objects.create(title="Intake Fest A", is_published=True)
    fest_b = Festival.objects.create(title="Intake Fest B", is_published=True)
    mod_b = ActivityModule.objects.create(festival=fest_b, name="Carrom")
    req_b = RegistrationRequest.objects.create(
        festival=fest_b,
        reference_code="REG-T073-001",
        full_name="Private Applicant",
        father_or_spouse_name="Secret Father",
        phone="+919876543210",
        district="Secret District",
        date_of_birth=datetime.date(1995, 4, 12),
        status=RegistrationRequest.Status.WAITING,
    )

    scoped_other_u = User.objects.create_user(email="mm-scoped-a@samaj.test")
    scoped_other_p = MemberProfile.objects.create(user=scoped_other_u, full_name="Scoped MM A")
    assign_role(scoped_other_p, RoleAssignment.Role.MEMBER_MANAGER, scope_festival_id=fest_a.id)

    scoped_mod_u = User.objects.create_user(email="mm-scoped-mod@samaj.test")
    scoped_mod_p = MemberProfile.objects.create(user=scoped_mod_u, full_name="Scoped MM Mod B")
    assign_role(
        scoped_mod_p,
        RoleAssignment.Role.MEMBER_MANAGER,
        scope_festival_id=fest_b.id,
        scope_module_id=mod_b.id,
    )

    global_u = User.objects.create_user(email="mm-global-t073@samaj.test")
    global_p = MemberProfile.objects.create(user=global_u, full_name="Global MM")
    assign_role(global_p, RoleAssignment.Role.MEMBER_MANAGER)

    client = APIClient()
    for denied_user in (scoped_other_u, scoped_mod_u):
        client.force_authenticate(user=denied_user)
        assert client.get(f"/api/v1/festivals/{fest_b.slug}/requests/").status_code == 403
        assert (
            client.get(f"/api/v1/festivals/{fest_b.slug}/verification-summary/").status_code == 403
        )
        assert (
            client.post(
                f"/api/v1/requests/{req_b.id}/reject/",
                {"base_version": req_b.version, "review_note": "Unauthorized"},
                format="json",
            ).status_code
            == 403
        )
    req_b.refresh_from_db()
    assert req_b.status == RegistrationRequest.Status.WAITING

    client.force_authenticate(user=global_u)
    inbox = client.get(f"/api/v1/festivals/{fest_b.slug}/requests/")
    assert inbox.status_code == 200
    assert len(inbox.json()["results"]) == 1
    assert client.get(f"/api/v1/festivals/{fest_b.slug}/verification-summary/").status_code == 200
    rejected = client.post(
        f"/api/v1/requests/{req_b.id}/reject/",
        {"base_version": req_b.version, "review_note": "Reviewed globally"},
        format="json",
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "REJECTED"


@pytest.mark.django_db
def test_global_member_manager_can_edit_notes_and_add_walkin_while_scoped_denied():
    """T076: HTTP POST/PATCH and sync/push align to can_enter_people; override_cap stays gated."""
    import uuid

    fest_a = Festival.objects.create(title="Walkin Fest A", is_published=True)
    fest_b = Festival.objects.create(title="Walkin Fest B", is_published=True)
    mod_b = ActivityModule.objects.create(festival=fest_b, name="Badminton")
    cat_b = EventCategory.objects.create(
        module=mod_b,
        name="Open Singles",
        entry_type=EventCategory.EntryType.SOLO,
        registration_open=False,
    )

    walkin_http = create_guest_profile(full_name="HTTP Walkin")
    walkin_sync = create_guest_profile(full_name="Sync Walkin")
    existing_player = create_guest_profile(full_name="Existing Player")
    existing_reg = EventRegistration.objects.create(category=cat_b, member=existing_player)

    global_u = User.objects.create_user(email="mm-global-t076@samaj.test")
    global_p = MemberProfile.objects.create(user=global_u, full_name="Global MM")
    assign_role(global_p, RoleAssignment.Role.MEMBER_MANAGER)

    scoped_u = User.objects.create_user(email="mm-scoped-t076@samaj.test")
    scoped_p = MemberProfile.objects.create(user=scoped_u, full_name="Scoped MM A")
    assign_role(scoped_p, RoleAssignment.Role.MEMBER_MANAGER, scope_festival_id=fest_a.id)

    client = APIClient()

    # Global MEMBER_MANAGER succeeds via HTTP POST (walk-in with notes) and PATCH (edit notes).
    client.force_authenticate(user=global_u)
    post_ok = client.post(
        f"/api/v1/categories/{cat_b.id}/registrations/",
        {"member_id": str(walkin_http.id), "notes": "Arriving at 9am"},
        format="json",
    )
    assert post_ok.status_code == 201, post_ok.content
    assert post_ok.data["notes"] == "Arriving at 9am"

    patch_ok = client.patch(
        f"/api/v1/registrations/{existing_reg.id}/",
        {"notes": "Updated via HTTP"},
        format="json",
    )
    assert patch_ok.status_code == 200, patch_ok.content
    assert patch_ok.data["notes"] == "Updated via HTTP"

    # Global MEMBER_MANAGER succeeds via sync/push for both walk-in create and notes update.
    sync_reg_id = str(uuid.uuid4())
    sync_ok = client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "EventRegistration",
                    "entity_id": sync_reg_id,
                    "operation": "UPSERT",
                    "base_version": 0,
                    "payload": {
                        "category_id": str(cat_b.id),
                        "member_id": str(walkin_sync.id),
                        "status": "REGISTERED",
                        "notes": "Walk-in via sync",
                    },
                    "field_timestamps": {
                        "status": "2026-12-21T10:00:00Z",
                        "notes": "2026-12-21T10:00:00Z",
                    },
                },
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "EventRegistration",
                    "entity_id": str(existing_reg.id),
                    "operation": "UPSERT",
                    "base_version": patch_ok.data["version"],
                    "payload": {"notes": "Updated via sync"},
                    "field_timestamps": {"notes": "2026-12-21T10:01:00Z"},
                },
            ]
        },
        format="json",
    )
    assert sync_ok.status_code == 200
    assert [r["status"] for r in sync_ok.json()["results"]] == ["APPLIED", "APPLIED"]
    assert EventRegistration.objects.get(pk=sync_reg_id).notes == "Walk-in via sync"
    existing_reg.refresh_from_db()
    assert existing_reg.notes == "Updated via sync"

    # override_cap stays strictly forbidden for global MEMBER_MANAGER via sync/push too.
    override_denied = client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "EventRegistration",
                    "entity_id": str(existing_reg.id),
                    "operation": "UPSERT",
                    "base_version": existing_reg.version,
                    "payload": {"notes": "Try override", "override_cap": True},
                    "field_timestamps": {"notes": "2026-12-21T10:02:00Z"},
                }
            ]
        },
        format="json",
    )
    assert override_denied.json()["results"][0]["status"] == "REJECTED_FORBIDDEN"
    assert override_denied.json()["results"][0]["error_code"] == "override_cap_forbidden"

    # Festival-A-scoped MEMBER_MANAGER is denied on Festival B across HTTP and sync/push.
    fest_b.who_can_join = Festival.WhoCanJoin.MEMBERS
    fest_b.save(update_fields=["who_can_join"])
    cat_b.registration_open = True
    cat_b.save(update_fields=["registration_open"])
    denied_guest = create_guest_profile(full_name="Denied Guest")
    client.force_authenticate(user=scoped_u)
    assert (
        client.post(
            f"/api/v1/categories/{cat_b.id}/registrations/",
            {"member_id": str(denied_guest.id), "notes": "Should fail"},
            format="json",
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/registrations/{existing_reg.id}/",
            {"notes": "Should fail"},
            format="json",
        ).status_code
        == 403
    )
    scoped_sync = client.post(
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
                        "category_id": str(cat_b.id),
                        "member_id": str(denied_guest.id),
                        "status": "REGISTERED",
                        "notes": "Should fail",
                    },
                    "field_timestamps": {"notes": "2026-12-21T10:03:00Z"},
                },
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "EventRegistration",
                    "entity_id": str(existing_reg.id),
                    "operation": "UPSERT",
                    "base_version": existing_reg.version,
                    "payload": {"notes": "Should fail"},
                    "field_timestamps": {"notes": "2026-12-21T10:04:00Z"},
                },
            ]
        },
        format="json",
    )
    assert scoped_sync.status_code == 200
    assert [r["status"] for r in scoped_sync.json()["results"]] == [
        "REJECTED_FORBIDDEN",
        "REJECTED_FORBIDDEN",
    ]


@pytest.mark.django_db
def test_waiting_request_modules_isolates_same_village_different_father_namesakes():
    """T088: Differing father OR village isolates WAITING cap pooling; match search stays broad."""
    from events.models import RegistrationRequest
    from events.services.intake import _matching_waiting_request_modules, find_member_matches

    fest = Festival.objects.create(title="Namesake Intake Meet", is_published=True)
    mod_a = ActivityModule.objects.create(festival=fest, name="Carrom")
    cat_a = EventCategory.objects.create(module=mod_a, name="Open Solo")
    RegistrationRequest.objects.create(
        festival=fest,
        reference_code="REG-T088-001",
        full_name="Ram Kumar",
        father_or_spouse_name="Mohan",
        village_unit="Rampur",
        status=RegistrationRequest.Status.WAITING,
        items=[{"category_id": str(cat_a.id)}],
    )
    MemberProfile.objects.create(
        full_name="Ram Kumar",
        father_or_spouse_name="Mohan",
        village_unit="Rampur",
    )

    # Same village, different father -> isolated
    assert (
        _matching_waiting_request_modules(
            fest,
            full_name="Ram Kumar",
            father_or_spouse_name="Sohan",
            village_unit="Rampur",
        )
        == []
    )
    # Same father, different village -> isolated
    assert (
        _matching_waiting_request_modules(
            fest,
            full_name="Ram Kumar",
            father_or_spouse_name="Mohan",
            village_unit="Sitapur",
        )
        == []
    )
    # Same name, same father, same village -> matched
    matched = _matching_waiting_request_modules(
        fest,
        full_name="Ram Kumar",
        father_or_spouse_name="Mohan",
        village_unit="Rampur",
    )
    assert [m.id for m in matched] == [mod_a.id]
    # Phone match still matches even when father/village differ
    RegistrationRequest.objects.create(
        festival=fest,
        reference_code="REG-T088-002",
        full_name="Ram Kumar",
        father_or_spouse_name="Mohan",
        village_unit="Rampur",
        phone="+919876500111",
        status=RegistrationRequest.Status.WAITING,
        items=[{"category_id": str(cat_a.id)}],
    )
    phone_matched = _matching_waiting_request_modules(
        fest,
        full_name="Ram Kumar",
        father_or_spouse_name="Sohan",
        village_unit="Sitapur",
        phone="9876500111",
    )
    assert [m.id for m in phone_matched] == [mod_a.id]

    # find_member_matches stays intentionally broader for human review
    broad = find_member_matches(
        full_name="Ram Kumar",
        father_or_spouse_name="Sohan",
        village_unit="Rampur",
    )
    assert len(broad) == 1
