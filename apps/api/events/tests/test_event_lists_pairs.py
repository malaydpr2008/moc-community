"""Spec 022 US2: participant lists, Doubles pairing, locked-bracket guard, and Excel import."""

from __future__ import annotations

from datetime import date

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.member_import import entry_index, find_group
from events.models import (
    ActivityModule,
    BracketTemplate,
    CategoryModule,
    Draw,
    EventCategory,
    EventRegistration,
    Festival,
)
from events.services import category_modules, draws

pytestmark = pytest.mark.django_db
User = get_user_model()


def _organizer_client():
    user = User.objects.create_user(email="org@example.com", password="pw")
    profile, _ = MemberProfile.objects.get_or_create(user=user, defaults={"full_name": "Organizer"})
    RoleAssignment.objects.create(member=profile, role=RoleAssignment.Role.ORGANIZER)
    client = APIClient()
    client.force_authenticate(user=user)
    return client, profile


def test_new_festival_defaults_to_staff_only_entries():
    fest = Festival.objects.create(title="Winter Meet", start_date=date(2027, 1, 2))
    assert fest.who_can_join == Festival.WhoCanJoin.STAFF


def test_doubles_pair_entries_two_members_mixed_guest_quick_name_and_duplicate_guard():
    client, _ = _organizer_client()
    fest = Festival.objects.create(
        title="Annual Meet", start_date=date(2027, 1, 2), is_published=True
    )
    mod = ActivityModule.objects.create(
        festival=fest, name="Shuttle", template_type=ActivityModule.TemplateType.SETS_POINTS
    )
    doubles_cat = EventCategory.objects.create(
        module=mod,
        name="Men Doubles",
        entry_type=EventCategory.EntryType.DOUBLES,
        gender_filter="MALE",
        module_signature="format:doubles|group:men",
    )

    m1 = MemberProfile.objects.create(full_name="Aarav", gender=MemberProfile.Gender.MALE)
    m2 = MemberProfile.objects.create(full_name="Bhavesh", gender=MemberProfile.Gender.MALE)
    m3 = MemberProfile.objects.create(full_name="Chirag", gender=MemberProfile.Gender.MALE)

    # 1. Pick two registered members -> auto-built pair name
    r1 = client.post(
        f"/api/v1/categories/{doubles_cat.id}/pairs/",
        {"member_a_id": str(m1.id), "member_b_id": str(m2.id)},
        format="json",
    )
    assert r1.status_code == 201
    assert r1.json()["registration"]["display_name"] == "Aarav & Bhavesh"
    assert len(r1.json()["registration"]["team_members"]) == 2

    # 2. Duplicate member in same Doubles list -> 409 already_entered
    r_dup = client.post(
        f"/api/v1/categories/{doubles_cat.id}/pairs/",
        {"member_a_id": str(m1.id), "member_b_id": str(m3.id)},
        format="json",
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["code"] == "already_entered"

    # 3. One registered member + one walk-in guest
    r2 = client.post(
        f"/api/v1/categories/{doubles_cat.id}/pairs/",
        {"member_a_id": str(m3.id), "guest_b_name": "Deepak"},
        format="json",
    )
    assert r2.status_code == 201
    assert r2.json()["registration"]["display_name"] == "Chirag & Deepak"

    # 4. Quick pair name without picking registered members
    r3 = client.post(
        f"/api/v1/categories/{doubles_cat.id}/pairs/",
        {"pair_name": "Ramesh & Suresh"},
        format="json",
    )
    assert r3.status_code == 201
    assert r3.json()["registration"]["display_name"] == "Ramesh & Suresh"


def test_delete_registration_prunes_draft_draw_and_blocks_locked_bracket():
    client, profile = _organizer_client()
    fest = Festival.objects.create(
        title="Annual Meet", start_date=date(2027, 1, 2), is_published=True
    )
    mod = ActivityModule.objects.create(
        festival=fest, name="Board Game", template_type=ActivityModule.TemplateType.SETS_POINTS
    )
    cat = EventCategory.objects.create(
        module=mod,
        name="Open Singles",
        entry_type=EventCategory.EntryType.SOLO,
        format=EventCategory.Format.KNOCKOUT,
    )
    members = [MemberProfile.objects.create(full_name=f"Player {i}") for i in range(1, 6)]
    regs = [
        EventRegistration.objects.create(category=cat, member=m, registered_by=profile)
        for m in members
    ]

    tpl = BracketTemplate.objects.filter(kind=BracketTemplate.Kind.KNOCKOUT).first()
    assert tpl is not None
    draw = draws.start_draw(cat, tpl, profile)
    draw = draws.fill_draw(draw, "lots", profile)
    assert draw.state == Draw.State.DRAFT

    # Removing an entry while draw is DRAFT succeeds and clears its slot
    removed_id = str(regs[4].id)
    del_draft = client.delete(f"/api/v1/registrations/{removed_id}/")
    assert del_draft.status_code == 204
    draw.refresh_from_db()
    assert removed_id not in draw.slots

    # Rebuild & lock with the remaining 4 players
    draw = draws.start_draw(cat, tpl, profile)
    draw = draws.fill_draw(draw, "lots", profile)
    draw = draws.lock_draw(draw, profile)
    assert draw.state == Draw.State.LOCKED

    # Removing a placed entry while bracket is LOCKED -> 409 bracket_locked
    placed_id = str(regs[0].id)
    del_locked = client.delete(f"/api/v1/registrations/{placed_id}/")
    assert del_locked.status_code == 409
    assert del_locked.json()["code"] == "bracket_locked"
    assert len(del_locked.json()["match_ids"]) >= 1
    assert EventRegistration.objects.filter(pk=regs[0].id).exists()


def test_excel_import_entry_parser_matches_modular_combined_singles_category():
    _, profile = _organizer_client()
    fest = Festival.objects.create(
        title="Spring Meet", start_date=date(2027, 1, 2), is_published=True
    )
    mod = ActivityModule.objects.create(
        festival=fest,
        name="Shuttle",
        name_hi="शटल",
        template_type=ActivityModule.TemplateType.SETS_POINTS,
    )
    singles = CategoryModule.objects.get(dimension="FORMAT", slug="singles")
    men = CategoryModule.objects.get(dimension="GROUP", slug="men")
    all_ages = CategoryModule.objects.get(dimension="AGE_TIER", slug="all-ages")
    created, _ = category_modules.combine_categories(
        mod,
        [{"format_id": singles.id, "group_id": men.id, "age_tier_id": all_ages.id}],
        actor=profile,
    )
    assert len(created) == 1
    cat = created[0]
    assert cat.name == "Men Singles"

    pairs, single = entry_index(fest)
    matched_en = find_group(f"{mod.name} - {cat.name}", pairs, single)
    matched_hi = find_group(f"{mod.name_hi} - {cat.name_hi}", pairs, single)
    assert matched_en is not None and matched_en.id == cat.id
    assert matched_hi is not None and matched_hi.id == cat.id


def test_public_participant_list_exposes_names_only_never_private_details():
    """Spec 022 FR-009 / Constitution II: public lists show display names/photos only."""
    _, profile = _organizer_client()
    fest = Festival.objects.create(
        title="Public Meet", start_date=date(2027, 1, 2), is_published=True
    )
    mod = ActivityModule.objects.create(
        festival=fest, name="Shuttle", template_type=ActivityModule.TemplateType.SETS_POINTS
    )
    cat = EventCategory.objects.create(
        module=mod,
        name="Open Singles",
        entry_type=EventCategory.EntryType.SOLO,
    )
    secret_member = MemberProfile.objects.create(
        full_name="Public Player",
        phone="+919876543210",
        email="secret-player@example.com",
        address="42 Secret Lane",
        date_of_birth=date(1995, 4, 15),
        directory_opt_in=False,
    )
    EventRegistration.objects.create(category=cat, member=secret_member, registered_by=profile)

    pub = APIClient().get(f"/api/v1/categories/{cat.id}/")
    assert pub.status_code == 200
    raw = str(pub.content)
    assert "Public Player" in raw
    for secret in ("9876543210", "secret-player@example.com", "42 Secret Lane", "1995-04-15"):
        assert secret not in raw


def test_public_module_registrations_count_and_pair_partner_avatar_field():
    """Spec 022 T059/T061: module entry count and pair partner avatar_url are exposed."""
    client, _ = _organizer_client()
    fest = Festival.objects.create(
        title="Avatar Meet", start_date=date(2027, 2, 1), is_published=True
    )
    mod = ActivityModule.objects.create(
        festival=fest, name="Doubles Game", template_type=ActivityModule.TemplateType.SETS_POINTS
    )
    cat = EventCategory.objects.create(
        module=mod, name="Open Doubles", entry_type=EventCategory.EntryType.DOUBLES
    )
    p1 = MemberProfile.objects.create(full_name="Partner One")
    p2 = MemberProfile.objects.create(full_name="Partner Two")

    res = client.post(
        f"/api/v1/categories/{cat.id}/pairs/",
        {"member_a_id": str(p1.id), "member_b_id": str(p2.id)},
        format="json",
    )
    assert res.status_code == 201

    cat_pub = APIClient().get(f"/api/v1/categories/{cat.id}/")
    assert cat_pub.status_code == 200
    regs = cat_pub.json()["registrations"]
    assert len(regs) == 1
    assert "avatar_url" in regs[0]
    assert len(regs[0]["team_members"]) == 2
    assert all("avatar_url" in tm for tm in regs[0]["team_members"])

    fest_pub = APIClient().get(f"/api/v1/festivals/{fest.slug}/")
    assert fest_pub.status_code == 200
    modules = fest_pub.json()["modules"]
    assert len(modules) == 1
    assert modules[0]["categories_count"] == 1
    assert modules[0]["registrations_count"] == 1
