"""Spec 011 Part A: the library of activities, groups and event types (T004)."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from accounts.models import RoleAssignment
from events.models import (
    ActivityModule,
    ActivityType,
    CategoryModule,
    Division,
    EventCategory,
    Festival,
)
from events.services.casual import get_or_create_casual_festival
from events.services.library import SUPERSEDED_STARTER_CATEGORY_MODULES, link_existing
from events.tests.test_templates_and_fixtures import _make_member

LIB = "/api/v1/library/"


def _admin() -> APIClient:
    user, _ = _make_member("admin@samaj.test", "Admin", RoleAssignment.Role.ADMIN)
    c = APIClient()
    c.force_authenticate(user=user)
    return c


@pytest.mark.django_db
def test_the_starter_list_is_loaded_once_and_never_duplicated():
    starter_size = ActivityType.objects.count()
    assert starter_size > 0 and Division.objects.exists()
    active_modules = CategoryModule.objects.filter(active=True)
    assert active_modules.count() == 11
    assert set(active_modules.values_list("dimension", "slug")) == {
        ("FORMAT", "singles"),
        ("FORMAT", "doubles"),
        ("FORMAT", "team"),
        ("GROUP", "mix"),
        ("GROUP", "men"),
        ("GROUP", "women"),
        ("AGE_TIER", "open"),
        ("AGE_TIER", "under-18"),
        ("AGE_TIER", "45-plus"),
        ("AGE_TIER", "60-plus"),
        ("AGE_TIER", "75-plus"),
    }
    assert (
        not CategoryModule.objects.filter(active=True)
        .filter(slug__in=[slug for _, slug in SUPERSEDED_STARTER_CATEGORY_MODULES])
        .exclude(dimension="AGE_TIER", slug="open")
        .exists()
    )
    c = _admin()
    res = c.post(f"{LIB}starter/")
    assert res.status_code == 200
    assert res.json()["activities"] == 0 and res.json()["divisions"] == 0
    assert res.json()["category_modules"] == 0
    assert ActivityType.objects.count() == starter_size

    # Delete one activity and one category module, deactivate another: starter restores all 11.
    ActivityType.objects.filter(slug="chess").delete()
    CategoryModule.objects.filter(dimension="AGE_TIER", slug="75-plus").delete()
    CategoryModule.objects.filter(dimension="AGE_TIER", slug="open").update(active=False)
    reloaded = c.post(f"{LIB}starter/").json()
    assert reloaded["activities"] == 1
    assert reloaded["category_modules"] == 1
    assert ActivityType.objects.count() == starter_size
    assert CategoryModule.objects.filter(active=True).count() == 11
    assert CategoryModule.objects.get(dimension="AGE_TIER", slug="open").active is True


@pytest.mark.django_db
def test_only_admins_change_the_library_and_anyone_reads_active_items():
    _, _ = _make_member("m@samaj.test", "Member")
    member = APIClient()
    member.force_authenticate(user=_make_member("m2@samaj.test", "Member Two")[0])
    assert member.post(f"{LIB}activities/", {"name": "Kabaddi"}, format="json").status_code == 403
    assert APIClient().get(f"{LIB}divisions/").status_code == 200
    assert APIClient().get(f"{LIB}nothing/").status_code == 404


@pytest.mark.django_db
def test_an_event_keeps_its_copy_when_the_library_activity_changes():
    c = _admin()
    res = c.post(
        f"{LIB}activities/",
        {
            "name": "Sack relay",
            "name_hi": "बोरा दौड़",
            "template_type": "GENERIC_SCORE",
            "rules_summary": "Best of three pulls.",
            "entry_kind": "TEAM",
            "colour": "#aa3300",
        },
        format="json",
    )
    assert res.status_code == 201, res.json()
    act = res.json()
    assert act["slug"] == "sack-relay" and act["template_config"]["score_unit"] == "Points"

    fest = Festival.objects.create(title="Sports day", is_published=True)
    mod = c.post(
        f"/api/v1/festivals/{fest.slug}/modules/",
        {"activity_type_id": act["id"]},
        format="json",
    )
    assert mod.status_code == 201, mod.json()
    assert mod.json()["name_hi"] == "बोरा दौड़" and mod.json()["activity_type_id"] == act["id"]
    assert mod.json()["entry_kind"] == "TEAM"
    # Unlinked module defaults entry_kind to SOLO (Spec 025 T064)
    unlinked = c.post(
        f"/api/v1/festivals/{fest.slug}/modules/",
        {"name": "Custom Unlinked", "template_type": "GENERIC_SCORE"},
        format="json",
    )
    assert unlinked.status_code == 201
    assert unlinked.json()["entry_kind"] == "SOLO"

    upd = c.patch(
        f"{LIB}activities/{act['id']}/",
        {"rules_summary": "One long pull.", "template_type": "WIN_DRAW_LOSS"},
        format="json",
    )
    assert upd.status_code == 200
    assert upd.json()["template_config"]["allow_draw"] is True  # the new style's defaults
    module = ActivityModule.objects.get(pk=mod.json()["id"])
    assert module.rules_summary == "Best of three pulls."
    assert module.template_type == "GENERIC_SCORE"

    # Used, so it can't be deleted; it can be switched off.
    assert c.delete(f"{LIB}activities/{act['id']}/").status_code == 409
    assert (
        c.patch(f"{LIB}activities/{act['id']}/", {"active": False}, format="json").status_code
        == 200
    )
    public = {a["slug"] for a in APIClient().get(f"{LIB}activities/").json()}
    assert "sack-relay" not in public
    everything = {a["slug"] for a in c.get(f"{LIB}activities/?all=1").json()}
    assert "sack-relay" in everything


@pytest.mark.django_db
def test_same_name_only_with_another_result_style_and_bad_input_refused():
    c = _admin()
    carrom = ActivityType.objects.get(slug="carrom")
    same = c.post(
        f"{LIB}activities/",
        {"name": carrom.name, "template_type": carrom.template_type},
        format="json",
    )
    assert same.status_code == 400 and same.json()["detail"] == "same_name"
    other = c.post(
        f"{LIB}activities/", {"name": carrom.name, "template_type": "GENERIC_SCORE"}, format="json"
    )
    assert other.status_code == 201 and other.json()["slug"] == "carrom-2"
    assert (
        c.post(f"{LIB}activities/", {"name": ""}, format="json").json()["detail"] == "name_needed"
    )
    bad = c.post(f"{LIB}divisions/", {"name": "Odd", "age_min": 20, "age_max": 10}, format="json")
    assert bad.json()["detail"] == "bad_ages"
    ladies = c.post(
        f"{LIB}divisions/", {"name": "Ladies 35+", "age_min": 35, "gender": "FEMALE"}, format="json"
    )
    assert ladies.status_code == 201
    assert c.delete(f"{LIB}divisions/{ladies.json()['id']}/").status_code == 204


@pytest.mark.django_db
def test_casual_games_follow_the_library():
    c = _admin()
    new = c.post(
        f"{LIB}activities/", {"name": "Kabaddi", "template_type": "GENERIC_SCORE"}, format="json"
    )
    assert new.status_code == 201
    fest = get_or_create_casual_festival()
    assert fest.modules.filter(slug="kabaddi", activity_type__isnull=False).exists()

    # A member logs a casual match of the new game.
    player = APIClient()
    player.force_authenticate(user=_make_member("p@samaj.test", "Player")[0])
    res = player.post(
        "/api/v1/casual/matches/",
        {"game_preset": "kabaddi", "opponent_name": "Friend", "score_payload": {"a": 3, "b": 1}},
        format="json",
    )
    assert res.status_code == 201, res.json()
    # Old keys with "_" still work.
    res = player.post(
        "/api/v1/casual/matches/",
        {"game_preset": "table_tennis", "opponent_name": "Friend", "score_payload": {}},
        format="json",
    )
    assert res.status_code == 201, res.json()
    bad = player.post(
        "/api/v1/casual/matches/",
        {"game_preset": "no-such-game", "opponent_name": "Friend"},
        format="json",
    )
    assert bad.status_code == 400


@pytest.mark.django_db
def test_events_made_before_the_library_are_linked():
    fest = Festival.objects.create(title="Old event")
    module = ActivityModule.objects.create(
        festival=fest, name="Carrom", slug="carrom-2", template_type="SETS_POINTS"
    )
    kids = EventCategory.objects.create(module=module, name="Kids", age_group_filter="UNDER_12")
    open_ = EventCategory.objects.create(module=module, name="Open")
    women = EventCategory.objects.create(module=module, name="Ladies", gender_filter="FEMALE")
    mixed = EventCategory.objects.create(
        module=module, name="Girls", age_group_filter="UNDER_16", gender_filter="FEMALE"
    )
    out = link_existing()
    assert out["activities"] >= 1
    module.refresh_from_db()
    assert module.activity_type.slug == "carrom"
    for cat, slug in ((kids, "under-12"), (open_, "open"), (women, "women")):
        cat.refresh_from_db()
        assert cat.division.slug == slug
    mixed.refresh_from_db()
    assert mixed.division is None  # no library group fits; the old filters stay
