"""Spec 027 T061 & T063 backend tests: restore-withdrawn guard and DOB-over-approx_age on sheet."""

from __future__ import annotations

import datetime
from typing import Any

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment, User, community_today
from accounts.services.roles import assign_role
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    Team,
    TeamMember,
)


def _age_for_dob(dob: datetime.date) -> int:
    today = community_today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def _make_member(
    email: str,
    full_name: str,
    *,
    village: str = "North Block",
    dob: datetime.date | None = None,
    approx_age: int | None = None,
    gender: str = MemberProfile.Gender.MALE,
) -> tuple[User, MemberProfile]:
    user = User.objects.create_user(email=email)
    profile = MemberProfile.objects.create(
        user=user,
        full_name=full_name,
        village_unit=village,
        phone="+919876500001",
        email=email,
        date_of_birth=dob,
        approx_age=approx_age,
        gender=gender,
    )
    return user, profile


def _make_team_reg(
    category: EventCategory,
    name: str,
    members: list[MemberProfile],
    *,
    status: str = EventRegistration.Status.REGISTERED,
) -> EventRegistration:
    team = Team.objects.create(
        category=category,
        name=name,
        captain_member=members[0] if members else None,
    )
    for m in members:
        TeamMember.objects.create(team=team, member=m)
    return EventRegistration.objects.create(category=category, team=team, status=status)


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    cache.clear()


@pytest.fixture
def env(db: Any) -> dict[str, Any]:
    admin_user, admin = _make_member("admin-guard@example.com", "Admin User", village="Central")
    assign_role(admin, RoleAssignment.Role.ADMIN)

    today = community_today()
    festival = Festival.objects.create(
        title="Annual Meet",
        slug="annual-meet-guard",
        start_date=today,
        end_date=today + datetime.timedelta(days=2),
        is_published=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
        public_intake_open=True,
    )
    solo_mod = ActivityModule.objects.create(
        festival=festival,
        name="Track Event",
        slug="track-event",
    )
    solo_cat = EventCategory.objects.create(
        module=solo_mod,
        name="Open Singles",
        entry_type=EventCategory.EntryType.SOLO,
    )
    doubles_mod = ActivityModule.objects.create(
        festival=festival,
        name="Net Event",
        slug="net-event",
    )
    doubles_cat = EventCategory.objects.create(
        module=doubles_mod,
        name="Open Pairs",
        entry_type=EventCategory.EntryType.DOUBLES,
    )

    admin_client = APIClient()
    admin_client.force_authenticate(user=admin_user)
    anon_client = APIClient()

    return {
        "festival": festival,
        "solo_cat": solo_cat,
        "doubles_cat": doubles_cat,
        "admin_client": admin_client,
        "anon_client": anon_client,
    }


def _direct_edit_url(festival: Festival, reg: EventRegistration) -> str:
    return f"/api/v1/festivals/{festival.slug}/participant-sheet/{reg.id}/direct-edit/"


def _patch_reg_url(reg: EventRegistration) -> str:
    return f"/api/v1/registrations/{reg.id}/"


def _sheet_url(festival: Festival) -> str:
    return f"/api/v1/festivals/{festival.slug}/participant-sheet/"


# --- T061: restore withdrawn / disqualified guard ---


@pytest.mark.parametrize(
    ("from_status", "to_status"),
    [
        (EventRegistration.Status.WITHDRAWN, EventRegistration.Status.REGISTERED),
        (EventRegistration.Status.DISQUALIFIED, EventRegistration.Status.REGISTERED),
        (EventRegistration.Status.WITHDRAWN, EventRegistration.Status.CHECKED_IN),
    ],
)
def test_restore_solo_duplicate_returns_409_both_paths(
    env: dict[str, Any], from_status: str, to_status: str
) -> None:
    _, player = _make_member("solo1@example.com", "Player One")
    withdrawn = EventRegistration.objects.create(
        category=env["solo_cat"], member=player, status=from_status
    )
    EventRegistration.objects.create(
        category=env["solo_cat"],
        member=player,
        status=EventRegistration.Status.REGISTERED,
    )

    direct_resp = env["admin_client"].patch(
        _direct_edit_url(env["festival"], withdrawn),
        {"status": to_status},
        format="json",
    )
    assert direct_resp.status_code == 409
    assert direct_resp.data["code"] == "restore_conflict_active_entry"
    assert direct_resp.data["category_id"] == str(env["solo_cat"].id)

    patch_resp = env["admin_client"].patch(
        _patch_reg_url(withdrawn),
        {"status": to_status},
        format="json",
    )
    assert patch_resp.status_code == 409
    assert patch_resp.data["code"] == "restore_conflict_active_entry"
    assert patch_resp.data["category_id"] == str(env["solo_cat"].id)

    withdrawn.refresh_from_db()
    assert withdrawn.status == from_status


def test_restore_doubles_solo_when_active_in_pair_returns_409_both_paths(
    env: dict[str, Any],
) -> None:
    _, player_a = _make_member("dbl-a@example.com", "Player A")
    _, player_b = _make_member("dbl-b@example.com", "Player B")
    withdrawn_solo = EventRegistration.objects.create(
        category=env["doubles_cat"],
        member=player_a,
        status=EventRegistration.Status.WITHDRAWN,
        needs_partner=True,
    )
    _make_team_reg(env["doubles_cat"], "Player A & Player B", [player_a, player_b])

    direct_resp = env["admin_client"].patch(
        _direct_edit_url(env["festival"], withdrawn_solo),
        {"status": EventRegistration.Status.REGISTERED},
        format="json",
    )
    assert direct_resp.status_code == 409
    assert direct_resp.data["code"] == "restore_conflict_active_entry"

    patch_resp = env["admin_client"].patch(
        _patch_reg_url(withdrawn_solo),
        {"status": EventRegistration.Status.REGISTERED},
        format="json",
    )
    assert patch_resp.status_code == 409
    assert patch_resp.data["code"] == "restore_conflict_active_entry"

    withdrawn_solo.refresh_from_db()
    assert withdrawn_solo.status == EventRegistration.Status.WITHDRAWN


def test_restore_pair_when_member_active_in_another_pair_returns_409_both_paths(
    env: dict[str, Any],
) -> None:
    _, player_a = _make_member("pair-a@example.com", "Pair A")
    _, player_b = _make_member("pair-b@example.com", "Pair B")
    _, player_c = _make_member("pair-c@example.com", "Pair C")
    withdrawn_pair = _make_team_reg(
        env["doubles_cat"],
        "Pair A & Pair B",
        [player_a, player_b],
        status=EventRegistration.Status.WITHDRAWN,
    )
    _make_team_reg(env["doubles_cat"], "Pair A & Pair C", [player_a, player_c])

    direct_resp = env["admin_client"].patch(
        _direct_edit_url(env["festival"], withdrawn_pair),
        {"status": EventRegistration.Status.REGISTERED},
        format="json",
    )
    assert direct_resp.status_code == 409
    assert direct_resp.data["code"] == "restore_conflict_active_entry"

    patch_resp = env["admin_client"].patch(
        _patch_reg_url(withdrawn_pair),
        {"status": EventRegistration.Status.REGISTERED},
        format="json",
    )
    assert patch_resp.status_code == 409
    assert patch_resp.data["code"] == "restore_conflict_active_entry"

    withdrawn_pair.refresh_from_db()
    assert withdrawn_pair.status == EventRegistration.Status.WITHDRAWN


def test_restore_pair_when_member_active_solo_returns_409_both_paths(
    env: dict[str, Any],
) -> None:
    _, player_a = _make_member("ps-a@example.com", "Solo A")
    _, player_b = _make_member("ps-b@example.com", "Solo B")
    withdrawn_pair = _make_team_reg(
        env["doubles_cat"],
        "Solo A & Solo B",
        [player_a, player_b],
        status=EventRegistration.Status.WITHDRAWN,
    )
    EventRegistration.objects.create(
        category=env["doubles_cat"],
        member=player_b,
        status=EventRegistration.Status.CHECKED_IN,
        needs_partner=True,
    )

    direct_resp = env["admin_client"].patch(
        _direct_edit_url(env["festival"], withdrawn_pair),
        {"status": EventRegistration.Status.REGISTERED},
        format="json",
    )
    assert direct_resp.status_code == 409
    assert direct_resp.data["code"] == "restore_conflict_active_entry"

    patch_resp = env["admin_client"].patch(
        _patch_reg_url(withdrawn_pair),
        {"status": EventRegistration.Status.REGISTERED},
        format="json",
    )
    assert patch_resp.status_code == 409
    assert patch_resp.data["code"] == "restore_conflict_active_entry"


def test_restore_pair_with_conflicting_replacement_teammates_returns_409(
    env: dict[str, Any],
) -> None:
    _, player_a = _make_member("rt-a@example.com", "Team A")
    _, player_b = _make_member("rt-b@example.com", "Team B")
    _, player_c = _make_member("rt-c@example.com", "Team C")
    withdrawn_pair = _make_team_reg(
        env["doubles_cat"],
        "Team A & Team B",
        [player_a, player_b],
        status=EventRegistration.Status.WITHDRAWN,
    )
    EventRegistration.objects.create(
        category=env["doubles_cat"],
        member=player_c,
        status=EventRegistration.Status.REGISTERED,
        needs_partner=True,
    )

    patch_resp = env["admin_client"].patch(
        _patch_reg_url(withdrawn_pair),
        {
            "status": EventRegistration.Status.REGISTERED,
            "teammates": [
                {"member_id": str(player_a.id)},
                {"member_id": str(player_c.id)},
            ],
        },
        format="json",
    )
    assert patch_resp.status_code == 409
    assert patch_resp.data["code"] == "restore_conflict_active_entry"

    withdrawn_pair.refresh_from_db()
    assert withdrawn_pair.status == EventRegistration.Status.WITHDRAWN


def test_restore_without_conflict_succeeds_both_paths(env: dict[str, Any]) -> None:
    _, player_1 = _make_member("ok1@example.com", "Ok One")
    _, player_2 = _make_member("ok2@example.com", "Ok Two")
    reg_direct = EventRegistration.objects.create(
        category=env["solo_cat"],
        member=player_1,
        status=EventRegistration.Status.WITHDRAWN,
    )
    reg_patch = EventRegistration.objects.create(
        category=env["solo_cat"],
        member=player_2,
        status=EventRegistration.Status.WITHDRAWN,
    )

    direct_resp = env["admin_client"].patch(
        _direct_edit_url(env["festival"], reg_direct),
        {"status": EventRegistration.Status.REGISTERED},
        format="json",
    )
    assert direct_resp.status_code == 200
    reg_direct.refresh_from_db()
    assert reg_direct.status == EventRegistration.Status.REGISTERED

    patch_resp = env["admin_client"].patch(
        _patch_reg_url(reg_patch),
        {"status": EventRegistration.Status.REGISTERED},
        format="json",
    )
    assert patch_resp.status_code == 200
    reg_patch.refresh_from_db()
    assert reg_patch.status == EventRegistration.Status.REGISTERED


# --- T063: date_of_birth wins over approx_age on the participant sheet ---


def test_sheet_age_prefers_dob_over_stale_approx_age_and_keeps_approx_fallback(
    env: dict[str, Any],
) -> None:
    dob = datetime.date(2000, 6, 15)
    expected_dob_age = _age_for_dob(dob)
    stale_approx = expected_dob_age + 12

    _, with_both = _make_member(
        "both@example.com",
        "Has Both",
        dob=dob,
        approx_age=stale_approx,
    )
    _, only_approx = _make_member(
        "approx@example.com",
        "Only Approx",
        dob=None,
        approx_age=41,
    )
    reg_both = EventRegistration.objects.create(
        category=env["solo_cat"],
        member=with_both,
        status=EventRegistration.Status.REGISTERED,
    )
    reg_approx = EventRegistration.objects.create(
        category=env["solo_cat"],
        member=only_approx,
        status=EventRegistration.Status.REGISTERED,
    )
    pair_reg = _make_team_reg(
        env["doubles_cat"],
        "Has Both & Only Approx",
        [with_both, only_approx],
    )

    staff_resp = env["admin_client"].get(_sheet_url(env["festival"]))
    assert staff_resp.status_code == 200
    rows_by_id = {row["registration_id"]: row for row in staff_resp.data["rows"]}

    assert rows_by_id[str(reg_both.id)]["staff_fields"]["age"] == expected_dob_age
    assert rows_by_id[str(reg_approx.id)]["staff_fields"]["age"] == 41

    pair_row = rows_by_id[str(pair_reg.id)]
    assert pair_row["staff_fields"]["age"] == expected_dob_age
    staff_members_by_id = {m["member_id"]: m for m in pair_row["staff_members"]}
    assert staff_members_by_id[str(with_both.id)]["age"] == expected_dob_age
    assert staff_members_by_id[str(only_approx.id)]["age"] == 41

    # Direct edit correcting DOB without sending approx_age updates displayed age.
    new_dob = datetime.date(1995, 3, 20)
    edit_resp = env["admin_client"].patch(
        _direct_edit_url(env["festival"], reg_both),
        {"date_of_birth": new_dob.isoformat()},
        format="json",
    )
    assert edit_resp.status_code == 200

    staff_after = env["admin_client"].get(_sheet_url(env["festival"]))
    rows_after = {row["registration_id"]: row for row in staff_after.data["rows"]}
    assert rows_after[str(reg_both.id)]["staff_fields"]["age"] == _age_for_dob(new_dob)


def test_public_sheet_never_leaks_age_approx_age_or_date_of_birth(env: dict[str, Any]) -> None:
    _, player = _make_member(
        "priv@example.com",
        "Private Person",
        dob=datetime.date(1997, 8, 12),
        approx_age=35,
    )
    EventRegistration.objects.create(
        category=env["solo_cat"],
        member=player,
        status=EventRegistration.Status.REGISTERED,
    )

    pub_resp = env["anon_client"].get(_sheet_url(env["festival"]))
    assert pub_resp.status_code == 200
    assert pub_resp.data["is_staff_view"] is False
    assert len(pub_resp.data["rows"]) == 1
    row = pub_resp.data["rows"][0]
    assert "staff_fields" not in row
    assert "staff_members" not in row
    for forbidden in ("age", "approx_age", "date_of_birth"):
        assert forbidden not in row
        for m in row["members"]:
            assert forbidden not in m
    raw_text = str(pub_resp.data)
    assert "1997-08-12" not in raw_text
    assert "approx_age" not in raw_text
    assert "date_of_birth" not in raw_text


def test_identity_claims_compute_age_prefers_dob_over_approx_age(env: dict[str, Any]) -> None:
    from events.services.identity_claims import _compute_age

    dob = datetime.date(2000, 6, 15)
    expected = _age_for_dob(dob)
    _, with_both = _make_member(
        "claim-age-both@example.com",
        "Claim Both",
        dob=dob,
        approx_age=expected + 10,
    )
    _, only_approx = _make_member(
        "claim-age-approx@example.com",
        "Claim Approx",
        dob=None,
        approx_age=38,
    )
    assert _compute_age(with_both) == expected
    assert _compute_age(only_approx) == 38
