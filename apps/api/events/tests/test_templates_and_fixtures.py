"""Tests for game templates, presets, Knockout BYEs/auto-advance & Round-Robin standings."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment, User
from accounts.services.roles import assign_role
from events.models import ActivityModule, EventCategory, EventRegistration, Festival, Match


def _make_member(email: str, name: str, role: str | None = None) -> tuple[User, MemberProfile]:
    user = User.objects.create_user(email=email)
    profile = MemberProfile.objects.create(user=user, full_name=name)
    if role:
        assign_role(profile, role)
    return user, profile


@pytest.mark.django_db
def test_presets_and_custom_game_templates():
    admin_user, _ = _make_member("admin@samaj.test", "Admin User", RoleAssignment.Role.ADMIN)
    client = APIClient()
    client.force_authenticate(user=admin_user)

    presets_res = client.get("/api/v1/library/activities/")
    assert presets_res.status_code == 200
    keys = {p["slug"] for p in presets_res.data}
    assert {"carrom", "badminton", "table-tennis", "chess", "cricket", "generic"} <= keys

    fest_res = client.post(
        "/api/v1/festivals/",
        {"title": "Annual Sports Meet 2026", "venue": "Community Hall", "is_published": True},
        format="json",
    )
    assert fest_res.status_code == 201
    slug = fest_res.data["slug"]

    # Preset Badminton
    mod1 = client.post(
        f"/api/v1/festivals/{slug}/modules/",
        {"preset_key": "badminton"},
        format="json",
    )
    assert mod1.status_code == 201
    assert mod1.data["template_type"] == ActivityModule.TemplateType.SETS_POINTS
    assert mod1.data["template_config"]["points_to_win"] == 21

    # Custom Generic Score game (Tug of War)
    mod2 = client.post(
        f"/api/v1/festivals/{slug}/modules/",
        {
            "name": "Tug of War",
            "template_type": ActivityModule.TemplateType.GENERIC_SCORE,
            "template_config": {"score_unit": "Pulls", "higher_is_better": True},
        },
        format="json",
    )
    assert mod2.status_code == 201
    assert mod2.data["template_config"]["score_unit"] == "Pulls"


@pytest.mark.django_db
def test_knockout_five_participants_byes_auto_advance_and_regeneration_guard():
    admin_user, admin_profile = _make_member(
        "ko-admin@samaj.test", "KO Admin", RoleAssignment.Role.ADMIN
    )
    festival = Festival.objects.create(title="KO Fest", is_published=True, created_by=admin_profile)
    module = ActivityModule.objects.create(
        festival=festival,
        name="Badminton",
        template_type=ActivityModule.TemplateType.SETS_POINTS,
        template_config={"unit_label": "Set", "best_of": 3, "points_to_win": 21},
        live_status=ActivityModule.LiveStatus.LIVE,
    )
    cat = EventCategory.objects.create(
        module=module,
        name="Open Singles",
        entry_type=EventCategory.EntryType.SOLO,
        format=EventCategory.Format.KNOCKOUT,
    )

    for idx in range(1, 6):
        _, mp = _make_member(f"p{idx}@samaj.test", f"Player {idx}")
        EventRegistration.objects.create(
            category=cat,
            member=mp,
            status=EventRegistration.Status.CHECKED_IN,
            seed_number=idx,
            registered_by=admin_profile,
        )

    client = APIClient()
    client.force_authenticate(user=admin_user)

    res = client.post(f"/api/v1/categories/{cat.id}/generate-bracket/", {}, format="json")
    assert res.status_code == 200
    # 5 participants -> 8-slot bracket -> 4 R1 + 2 SF + 1 Final = 7 matches
    assert len(res.data) == 7

    r1_matches = [m for m in res.data if m["round_number"] == 1]
    byes = [m for m in r1_matches if m["score_payload"].get("bye")]
    real_r1 = [m for m in r1_matches if not m["score_payload"].get("bye")]
    assert len(byes) == 3
    assert len(real_r1) == 1

    # Regeneration before any real match starts requires confirm_replace=True
    regen_unconfirmed = client.post(
        f"/api/v1/categories/{cat.id}/generate-bracket/", {}, format="json"
    )
    assert regen_unconfirmed.status_code == 409
    assert regen_unconfirmed.data["code"] == "CONFIRM_REPLACE_REQUIRED"

    # Score and complete the real R1 match -> winner auto-advances into linked SF match
    r1 = real_r1[0]
    score_res = client.patch(
        f"/api/v1/matches/{r1['id']}/",
        {
            "status": "COMPLETED",
            "score_payload": {"sets": [{"a": 21, "b": 15}, {"a": 21, "b": 17}]},
        },
        format="json",
    )
    assert score_res.status_code == 200
    assert score_res.data["winner_side"] == "A"
    assert score_res.data["score_payload"]["sets_won_a"] == 2

    next_m = Match.objects.get(pk=r1["next_match_id"])
    expected_winner_id = r1["side_a_registration_id"]
    assert expected_winner_id in {
        str(next_m.side_a_registration_id),
        str(next_m.side_b_registration_id),
    }

    # Now regeneration is blocked even with confirm_replace=True
    regen_blocked = client.post(
        f"/api/v1/categories/{cat.id}/generate-bracket/",
        {"confirm_replace": True},
        format="json",
    )
    assert regen_blocked.status_code == 409
    assert regen_blocked.data["code"] == "REGENERATION_BLOCKED"


@pytest.mark.django_db
def test_round_robin_schedule_and_standings_across_chess_and_cricket():
    admin_user, admin_profile = _make_member(
        "rr-admin@samaj.test", "RR Admin", RoleAssignment.Role.ADMIN
    )
    festival = Festival.objects.create(title="RR Fest", is_published=True, created_by=admin_profile)
    chess_mod = ActivityModule.objects.create(
        festival=festival,
        name="Chess",
        template_type=ActivityModule.TemplateType.WIN_DRAW_LOSS,
        template_config={
            "allow_draw": True,
            "points_win": 1.0,
            "points_draw": 0.5,
            "points_loss": 0.0,
        },
        live_status=ActivityModule.LiveStatus.LIVE,
    )
    cat = EventCategory.objects.create(
        module=chess_mod,
        name="Chess League",
        entry_type=EventCategory.EntryType.SOLO,
        format=EventCategory.Format.ROUND_ROBIN,
    )

    for idx in range(1, 5):
        _, mp = _make_member(f"c{idx}@samaj.test", f"Chess Player {idx}")
        EventRegistration.objects.create(
            category=cat,
            member=mp,
            status=EventRegistration.Status.REGISTERED,
            registered_by=admin_profile,
        )

    client = APIClient()
    client.force_authenticate(user=admin_user)

    rr_res = client.post(f"/api/v1/categories/{cat.id}/generate-round-robin/", {}, format="json")
    assert rr_res.status_code == 200
    assert len(rr_res.data) == 6  # C(4, 2) = 6 pairings

    # Complete first match as 1-0 win, second match as 0.5-0.5 draw
    m0 = rr_res.data[0]
    m1 = rr_res.data[1]
    assert (
        client.patch(
            f"/api/v1/matches/{m0['id']}/",
            {"status": "COMPLETED", "score_payload": {"result": "1-0", "termination": "Checkmate"}},
            format="json",
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/matches/{m1['id']}/",
            {
                "status": "COMPLETED",
                "score_payload": {"result": "0.5-0.5", "termination": "Stalemate"},
            },
            format="json",
        ).status_code
        == 200
    )

    standings_res = client.get(f"/api/v1/categories/{cat.id}/standings/")
    assert standings_res.status_code == 200
    rows = standings_res.data
    assert rows[0]["registration_id"] == m0["side_a_registration_id"]
    assert rows[0]["points"] == 1.0
    assert rows[0]["won"] == 1
    drawn_rows = [r for r in rows if r["drawn"] == 1]
    assert len(drawn_rows) == 2
    assert all(r["points"] == 0.5 for r in drawn_rows)
