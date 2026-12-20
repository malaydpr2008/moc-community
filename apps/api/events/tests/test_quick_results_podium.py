"""Spec 022 US3: quick Win/Lose/Draw results, offline sync, Quick Podium, and innings-only Live."""

from __future__ import annotations

import uuid
from datetime import date

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from events.models import (
    ActivityModule,
    BracketTemplate,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
)
from events.services import draws

pytestmark = pytest.mark.django_db
User = get_user_model()


def _organizer():
    user = User.objects.create_user(email="org-b@example.com", password="pw")
    profile, _ = MemberProfile.objects.get_or_create(
        user=user, defaults={"full_name": "Organizer B"}
    )
    RoleAssignment.objects.create(member=profile, role=RoleAssignment.Role.ORGANIZER)
    client = APIClient()
    client.force_authenticate(user=user)
    return client, profile


def test_quick_result_knockout_advance_clear_guard_and_live_rejected_on_non_innings():
    client, profile = _organizer()
    fest = Festival.objects.create(
        title="Games 2027", start_date=date(2027, 1, 2), is_published=True
    )
    mod = ActivityModule.objects.create(
        festival=fest,
        name="Shuttle",
        template_type=ActivityModule.TemplateType.SETS_POINTS,
        live_status=ActivityModule.LiveStatus.LIVE,
    )
    cat = EventCategory.objects.create(
        module=mod,
        name="Open Singles",
        entry_type=EventCategory.EntryType.SOLO,
        format=EventCategory.Format.KNOCKOUT,
    )
    for i in range(1, 5):
        EventRegistration.objects.create(
            category=cat,
            member=MemberProfile.objects.create(full_name=f"P{i}"),
            registered_by=profile,
        )
    tpl = BracketTemplate.objects.filter(kind=BracketTemplate.Kind.KNOCKOUT).first()
    draw = draws.start_draw(cat, tpl, profile)
    draw = draws.fill_draw(draw, "lots", profile)
    draws.lock_draw(draw, profile)

    r1 = list(Match.objects.filter(category=cat, round_number=1).order_by("bracket_position"))
    final = Match.objects.get(category=cat, round_number=2)
    m1, m2 = r1[0], r1[1]

    # Non-innings match cannot be set IN_PROGRESS -> 400 live_innings_only
    live_try = client.patch(
        f"/api/v1/matches/{m1.id}/",
        {"status": "IN_PROGRESS", "score_payload": {"quick": True}},
        format="json",
    )
    assert live_try.status_code == 400
    assert live_try.json()["code"] == "live_innings_only"

    # Knockout match cannot end in a Draw -> 400 draw_not_allowed
    draw_try = client.patch(
        f"/api/v1/matches/{m1.id}/",
        {"status": "COMPLETED", "is_draw": True, "score_payload": {"quick": True}},
        format="json",
    )
    assert draw_try.status_code == 400
    assert draw_try.json()["code"] == "draw_not_allowed"

    # Record Side A Won with optional score note + court
    win1 = client.patch(
        f"/api/v1/matches/{m1.id}/",
        {
            "status": "COMPLETED",
            "winner_side": "A",
            "is_draw": False,
            "court_or_table": "Court 2",
            "score_payload": {"quick": True, "summary": "21-18, 21-15"},
        },
        format="json",
    )
    assert win1.status_code == 200
    final.refresh_from_db()
    assert final.side_a_registration_id == m1.side_a_registration_id

    # Clearing m1 while Final is still SCHEDULED succeeds and clears Final slot
    clr = client.patch(
        f"/api/v1/matches/{m1.id}/",
        {
            "status": "SCHEDULED",
            "winner_side": "",
            "is_draw": False,
            "score_payload": {"quick": True},
        },
        format="json",
    )
    assert clr.status_code == 200
    final.refresh_from_db()
    assert final.side_a_registration_id is None

    # Now record both semi-finals via offline sync/push (entity_type="Match") and finish Final
    m1.refresh_from_db()
    m2.refresh_from_db()
    push_res = client.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "Match",
                    "entity_id": str(m1.id),
                    "operation": "UPSERT",
                    "base_version": m1.version,
                    "field_timestamps": {"status": "2027-01-02T10:00:00Z"},
                    "payload": {
                        "status": "COMPLETED",
                        "winner_side": "A",
                        "is_draw": False,
                        "score_payload": {"quick": True, "summary": "2-0"},
                    },
                },
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "Match",
                    "entity_id": str(m2.id),
                    "operation": "UPSERT",
                    "base_version": m2.version,
                    "field_timestamps": {"status": "2027-01-02T10:05:00Z"},
                    "payload": {
                        "status": "WALKOVER",
                        "winner_side": "B",
                        "is_draw": False,
                        "score_payload": {"quick": True},
                    },
                },
            ]
        },
        format="json",
    )
    assert push_res.status_code == 200
    assert all(r["status"] == "APPLIED" for r in push_res.json()["results"])

    final.refresh_from_db()
    assert final.side_a_registration_id == m1.side_a_registration_id
    assert final.side_b_registration_id == m2.side_b_registration_id

    # Finish Final -> clearing m1 is now blocked with 409 next_match_decided
    fin_res = client.patch(
        f"/api/v1/matches/{final.id}/",
        {"status": "COMPLETED", "winner_side": "A", "score_payload": {"quick": True}},
        format="json",
    )
    assert fin_res.status_code == 200

    blocked = client.patch(
        f"/api/v1/matches/{m1.id}/",
        {"status": "SCHEDULED", "winner_side": "", "score_payload": {"quick": True}},
        format="json",
    )
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "next_match_decided"


def test_league_quick_draw_and_quick_podium_with_member_medals():
    client, profile = _organizer()
    fest = Festival.objects.create(
        title="League Meet", start_date=date(2027, 1, 2), is_published=True
    )
    mod = ActivityModule.objects.create(
        festival=fest,
        name="Board Strategy",
        template_type=ActivityModule.TemplateType.WIN_DRAW_LOSS,
        live_status=ActivityModule.LiveStatus.LIVE,
    )
    cat = EventCategory.objects.create(
        module=mod,
        name="Open",
        entry_type=EventCategory.EntryType.SOLO,
        format=EventCategory.Format.ROUND_ROBIN,
    )
    m1 = MemberProfile.objects.create(full_name="Asha", directory_opt_in=True)
    m2 = MemberProfile.objects.create(full_name="Bina", directory_opt_in=True)
    m3 = MemberProfile.objects.create(full_name="Charu", directory_opt_in=True)
    r1 = EventRegistration.objects.create(category=cat, member=m1, registered_by=profile)
    r2 = EventRegistration.objects.create(category=cat, member=m2, registered_by=profile)
    r3 = EventRegistration.objects.create(category=cat, member=m3, registered_by=profile)

    match = Match.objects.create(
        category=cat,
        round_label="Round 1",
        round_number=1,
        side_a_registration=r1,
        side_b_registration=r2,
    )
    # Keep a second league match unplayed so computed league podium is not yet decided
    Match.objects.create(
        category=cat,
        round_label="Round 2",
        round_number=2,
        side_a_registration=r2,
        side_b_registration=r3,
    )
    # Draw allowed on Round-Robin
    draw_res = client.patch(
        f"/api/v1/matches/{match.id}/",
        {
            "status": "COMPLETED",
            "is_draw": True,
            "score_payload": {"quick": True, "summary": "Draw"},
        },
        format="json",
    )
    assert draw_res.status_code == 200
    assert draw_res.json()["is_draw"] is True

    # Quick Podium publishes 1st/2nd/3rd directly even with unfinished league matches
    pod_res = client.put(
        f"/api/v1/categories/{cat.id}/podium/",
        {
            "places": [
                {"rank": 1, "registration_id": str(r1.id)},
                {"rank": 2, "registration_id": str(r2.id)},
                {"rank": 3, "registration_id": str(r3.id)},
            ],
            "publish": True,
        },
        format="json",
    )
    assert pod_res.status_code == 200
    assert pod_res.json()["winners_published"] is True
    assert [p["name"] for p in pod_res.json()["places"]] == ["Asha", "Bina", "Charu"]

    # Public winners endpoint and member medals both include the quick podium
    pub = APIClient().get(f"/api/v1/festivals/{fest.slug}/winners/")
    assert pub.status_code == 200
    assert len(pub.json()) == 1
    assert pub.json()[0]["places"][0]["name"] == "Asha"

    medals = client.get(f"/api/v1/members/{m1.id}/medals/")
    assert medals.status_code == 200
    assert medals.json()["medals"][0]["rank"] == 1

    # Clearing quick podium unpublishes it
    clr = client.delete(f"/api/v1/categories/{cat.id}/podium/")
    assert clr.status_code == 204
    assert APIClient().get(f"/api/v1/festivals/{fest.slug}/winners/").json() == []


def test_live_feed_and_sections_only_track_innings_games():
    _, profile = _organizer()
    fest_no_innings = Festival.objects.create(
        title="Indoor Meet", start_date=date(2027, 1, 2), is_published=True
    )
    mod_indoor = ActivityModule.objects.create(
        festival=fest_no_innings,
        name="Indoor Board",
        template_type=ActivityModule.TemplateType.SETS_POINTS,
    )
    cat_indoor = EventCategory.objects.create(module=mod_indoor, name="Open")
    p1 = EventRegistration.objects.create(
        category=cat_indoor,
        member=MemberProfile.objects.create(full_name="One"),
        registered_by=profile,
    )
    p2 = EventRegistration.objects.create(
        category=cat_indoor,
        member=MemberProfile.objects.create(full_name="Two"),
        registered_by=profile,
    )
    # Even if a legacy non-innings match exists as IN_PROGRESS in DB, live feed excludes it
    Match.objects.create(
        category=cat_indoor,
        round_label="Final",
        side_a_registration=p1,
        side_b_registration=p2,
        status=Match.Status.IN_PROGRESS,
    )

    pub = APIClient()
    sec1 = pub.get(f"/api/v1/festivals/{fest_no_innings.slug}/sections/").json()
    assert sec1["games"] is True
    assert sec1["has_innings"] is False
    feed1 = pub.get(f"/api/v1/festivals/{fest_no_innings.slug}/live/").json()
    assert feed1["live"] == []

    # Event with CRICKET_INNINGS module shows live match and has_innings=True
    fest_innings = Festival.objects.create(
        title="Stadium Cup", start_date=date(2027, 1, 2), is_published=True
    )
    mod_innings = ActivityModule.objects.create(
        festival=fest_innings,
        name="Stadium XI",
        template_type=ActivityModule.TemplateType.CRICKET_INNINGS,
        live_status=ActivityModule.LiveStatus.LIVE,
    )
    cat_innings = EventCategory.objects.create(
        module=mod_innings, name="Open", entry_type=EventCategory.EntryType.TEAM
    )
    t1 = EventRegistration.objects.create(
        category=cat_innings,
        member=MemberProfile.objects.create(full_name="Team A"),
        registered_by=profile,
    )
    t2 = EventRegistration.objects.create(
        category=cat_innings,
        member=MemberProfile.objects.create(full_name="Team B"),
        registered_by=profile,
    )
    live_match = Match.objects.create(
        category=cat_innings,
        round_label="Final",
        side_a_registration=t1,
        side_b_registration=t2,
        status=Match.Status.IN_PROGRESS,
        score_payload={"summary": "84/3 (9.2 ov)"},
    )
    sec2 = pub.get(f"/api/v1/festivals/{fest_innings.slug}/sections/").json()
    assert sec2["has_innings"] is True
    feed2 = pub.get(f"/api/v1/festivals/{fest_innings.slug}/live/").json()
    assert len(feed2["live"]) == 1
    assert feed2["live"][0]["id"] == str(live_match.id)
