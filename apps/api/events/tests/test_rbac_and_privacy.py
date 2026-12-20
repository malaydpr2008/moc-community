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
def test_scoped_scorer_cannot_score_outside_assigned_module():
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
    assign_role(
        scorer_profile,
        RoleAssignment.Role.SCORER,
        scope_festival_id=f1.id,
        scope_module_id=mod_carrom.id,
    )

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

    client = APIClient()
    client.force_authenticate(user=scorer_user)

    # Allowed on assigned Carrom module (non-innings uses completed/quick result per Spec 022)
    ok_res = client.patch(
        f"/api/v1/matches/{m_carrom.id}/",
        {
            "status": "COMPLETED",
            "winner_side": "A",
            "score_payload": {"quick": True, "summary": "12-8"},
        },
        format="json",
    )
    assert ok_res.status_code == 200

    # Denied on unassigned Chess module
    denied_res = client.patch(
        f"/api/v1/matches/{m_chess.id}/",
        {"status": "COMPLETED", "score_payload": {"result": "1-0"}},
        format="json",
    )
    assert denied_res.status_code == 403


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
