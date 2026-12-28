"""Spec 020: English and Hindi texts, either one required, both returned."""

from __future__ import annotations

import importlib

import pytest
from django.apps import apps as django_apps
from rest_framework.test import APIClient

from accounts.models import RoleAssignment
from core.models import SiteSettings
from events.models import ActivityModule, EventCategory, Festival
from events.tests.test_site_layout import _client, _knockout_with_results, _member

ONE_OF_TWO = "Fill at least one: English or Hindi."


def _admin(tag: str):  # noqa: ANN202
    return _member(f"{tag}@samaj.test", f"{tag} Admin", RoleAssignment.Role.ADMIN)


@pytest.mark.django_db
def test_event_name_in_hindi_only_is_saved_with_a_plain_address():
    user, _ = _admin("bi-event")
    client = _client(user)
    res = client.post(
        "/api/v1/festivals/",
        {"title": "", "title_hi": "सांस्कृतिक कार्यक्रम", "venue_hi": "खड़कड़ा"},
        format="json",
    )
    assert res.status_code == 201, res.data
    assert res.data["title"] == ""
    assert res.data["title_hi"] == "सांस्कृतिक कार्यक्रम"
    assert res.data["slug"] == "event"
    again = client.post("/api/v1/festivals/", {"title_hi": "दूसरा"}, format="json")
    assert again.data["slug"] == "event-2"
    assert str(Festival.objects.get(slug="event")) == "सांस्कृतिक कार्यक्रम"


@pytest.mark.django_db
def test_event_name_needs_one_of_two():
    user, _ = _admin("bi-none")
    client = _client(user)
    res = client.post("/api/v1/festivals/", {"title": " ", "title_hi": ""}, format="json")
    assert res.status_code == 400
    assert res.data["title"] == [ONE_OF_TWO]

    fest = Festival.objects.create(title="Two Names", is_published=True)
    url = f"/api/v1/festivals/{fest.slug}/"
    ok = client.patch(url, {"title_hi": "दो नाम", "description_hi": "विवरण"}, format="json")
    assert ok.status_code == 200
    cleared = client.patch(url, {"title": ""}, format="json")
    assert cleared.status_code == 200  # the Hindi name is still there
    both = client.patch(url, {"title_hi": ""}, format="json")
    assert both.status_code == 400
    fest.refresh_from_db()
    assert (fest.title, fest.title_hi, fest.description_hi) == ("", "दो नाम", "विवरण")
    assert fest.slug == "two-names"  # the address never changes


@pytest.mark.django_db
def test_game_and_group_names_in_both_languages():
    user, _ = _admin("bi-game")
    client = _client(user)
    fest = Festival.objects.create(title="Games Fest")
    preset = client.post(
        f"/api/v1/festivals/{fest.slug}/modules/", {"preset_key": "carrom"}, format="json"
    )
    assert preset.status_code == 201, preset.data
    assert (preset.data["name"], preset.data["name_hi"]) == ("Carrom", "कैरम")
    assert preset.data["rules_summary_hi"]

    custom = client.post(
        f"/api/v1/festivals/{fest.slug}/modules/",
        {"name_hi": "रस्साकशी", "template_type": "GENERIC_SCORE"},
        format="json",
    )
    assert custom.status_code == 201, custom.data
    assert custom.data["slug"] == "game"
    empty = client.post(
        f"/api/v1/festivals/{fest.slug}/modules/",
        {"name": "", "template_type": "GENERIC_SCORE"},
        format="json",
    )
    assert empty.status_code == 400

    module_id = preset.data["id"]
    renamed = client.patch(
        f"/api/v1/modules/{module_id}/", {"rules_summary_hi": "नियम"}, format="json"
    )
    assert renamed.status_code == 200, renamed.data
    assert renamed.data["rules_summary_hi"] == "नियम"

    cat = client.post(
        f"/api/v1/modules/{module_id}/categories/",
        {"name": "Open", "name_hi": "खुला वर्ग"},
        format="json",
    )
    assert cat.status_code == 201, cat.data
    assert cat.data["name_hi"] == "खुला वर्ग"
    bad = client.patch(
        f"/api/v1/categories/{cat.data['id']}/", {"name": "", "name_hi": ""}, format="json"
    )
    assert bad.status_code == 400
    new_name = client.patch(
        f"/api/v1/categories/{cat.data['id']}/",
        {"name": "Everybody", "name_hi": "सब लोग"},
        format="json",
    )
    assert new_name.status_code == 200, new_name.data
    assert (new_name.data["name"], new_name.data["name_hi"]) == ("Everybody", "सब लोग")
    stranger = APIClient().patch(
        f"/api/v1/categories/{cat.data['id']}/", {"name": "Mine"}, format="json"
    )
    assert stranger.status_code in (401, 403)


@pytest.mark.django_db
def test_winners_carry_hindi_names():
    user, profile = _admin("bi-win")
    festival = _knockout_with_results(user, profile)
    festival.title_hi = "विजेता उत्सव"
    festival.save()
    ActivityModule.objects.filter(festival=festival).update(name_hi="बैडमिंटन")
    EventCategory.objects.filter(module__festival=festival).update(name_hi="खुला एकल")
    row = _client().get(f"/api/v1/festivals/{festival.slug}/winners/").data[0]
    assert (row["festival_title_hi"], row["module_name_hi"], row["category_name_hi"]) == (
        "विजेता उत्सव",
        "बैडमिंटन",
        "खुला एकल",
    )


@pytest.mark.django_db
def test_site_name_migration_clears_untouched_defaults():
    migration = importlib.import_module("core.migrations.0002_bilingual_content")
    SiteSettings.objects.update_or_create(
        pk=1, defaults={"name_en": "Our samaj", "name_hi": "हमारा समाज"}
    )
    migration.clear_untouched_defaults(django_apps, None)
    site = SiteSettings.objects.get(pk=1)
    assert (site.name_en, site.name_hi) == ("", "")
    assert site.is_default

    site.name_en = "Real Samaj"
    site.name_hi = "हमारा समाज"
    site.save()
    migration.clear_untouched_defaults(django_apps, None)
    site.refresh_from_db()
    assert (site.name_en, site.name_hi) == ("Real Samaj", "")


@pytest.mark.django_db
def test_games_made_from_presets_before_get_hindi_names():
    migration = importlib.import_module("events.migrations.0004_bilingual_content")
    fest = Festival.objects.create(title="Old Fest")
    old = ActivityModule.objects.create(
        festival=fest,
        name="Chess",
        rules_summary="Standard Chess scoring (1 Win, 0.5 Draw, 0 Loss).",
    )
    own = ActivityModule.objects.create(festival=fest, name="Kabaddi Plus", name_hi="")
    migration.fill_preset_hindi(django_apps, None)
    old.refresh_from_db()
    own.refresh_from_db()
    assert old.name_hi == "शतरंज"
    assert old.rules_summary_hi
    assert own.name_hi == ""
