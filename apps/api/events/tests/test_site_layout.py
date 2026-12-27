"""Spec 015: current event, event sections, winners, home, rankings and site settings."""

from __future__ import annotations

import datetime
import importlib
from zoneinfo import ZoneInfo

import pytest
from django.apps import apps
from django.conf import settings
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment, User
from accounts.services.roles import assign_role
from core.models import SiteSettings
from events.models import ActivityModule, EventCategory, EventRegistration, Festival, Match
from events.services.current import current_festival, today
from events.tests.match_saving import save_match

PRIVATE_KEYS = {"phone", "email", "address", "date_of_birth", "claim_code"}


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def _member(email: str, name: str, role: str | None = None) -> tuple[User, MemberProfile]:
    user = User.objects.create_user(email=email)
    profile = MemberProfile.objects.create(user=user, full_name=name)
    if role:
        assign_role(profile, role)
    return user, profile


def _client(user: User | None = None) -> APIClient:
    client = APIClient()
    if user is not None:
        client.force_authenticate(user=user)
    return client


def _days(n: int) -> datetime.date:
    return today() + datetime.timedelta(days=n)


def _no_private(obj: object) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            assert k not in PRIVATE_KEYS, k
            _no_private(v)
    elif isinstance(obj, list):
        for item in obj:
            _no_private(item)


@pytest.mark.django_db
def test_current_event_fallback_order_and_flag():
    past = Festival.objects.create(
        title="Old Fest", is_published=True, start_date=_days(-30), end_date=_days(-29)
    )
    later = Festival.objects.create(title="Later Fest", is_published=True, start_date=_days(40))
    soon = Festival.objects.create(title="Soon Fest", is_published=True, start_date=_days(10))
    Festival.objects.create(title="Draft Fest", is_published=False, start_date=_days(1))

    # No live event: the next upcoming published one
    assert current_festival() == soon
    res = _client().get("/api/v1/festivals/current/")
    assert res.status_code == 200
    assert res.data["festival"]["slug"] == soon.slug
    assert res.data["festival"]["phase"] == "before"

    # An event live today wins over upcoming ones
    live = Festival.objects.create(
        title="Live Fest", is_published=True, start_date=_days(-1), end_date=_days(1)
    )
    assert current_festival() == live

    # A flagged event wins over everything, and only one can be flagged
    admin_user, _ = _member("cur-admin@samaj.test", "Cur Admin", RoleAssignment.Role.ADMIN)
    admin = _client(admin_user)
    url = f"/api/v1/festivals/{later.slug}/make-current/"
    assert admin.post(url, {"is_current": True}, format="json").status_code == 200
    assert current_festival() == later
    assert (
        admin.post(
            f"/api/v1/festivals/{past.slug}/make-current/", {"is_current": True}, format="json"
        ).status_code
        == 200
    )
    assert Festival.objects.filter(is_current=True).count() == 1
    assert current_festival() == past

    # Removing the flag goes back to the automatic choice
    admin.post(f"/api/v1/festivals/{past.slug}/make-current/", {"is_current": False}, format="json")
    assert current_festival() == live


@pytest.mark.django_db
def test_an_event_stays_in_front_through_its_last_night(monkeypatch):
    two_days = Festival.objects.create(
        title="Two Days",
        is_published=True,
        start_date=datetime.date(2031, 3, 1),
        end_date=datetime.date(2031, 3, 2),
    )
    later = Festival.objects.create(
        title="Later", is_published=True, start_date=datetime.date(2031, 5, 1)
    )
    zone = ZoneInfo(settings.COMMUNITY_TIME_ZONE)
    for day, hour, expected, phase, live, over in [
        (1, 0, two_days, "before", [], []),
        (3, 0, two_days, "during", ["Two Days"], []),
        (3, 3, two_days, "during", ["Two Days"], []),
        (3, 4, later, "before", [], ["Two Days"]),
    ]:
        moment = datetime.datetime(2031, 3, day, hour, 30, tzinfo=zone)
        monkeypatch.setattr(timezone, "now", lambda moment=moment: moment)
        cache.clear()
        assert current_festival() == expected, (day, hour)
        # The other parts of the site say the same.
        home = _client().get("/api/v1/home/").data
        assert home["current"]["festival"]["phase"] == phase, (day, hour)
        assert [f["title"] for f in home["live_now"]] == live, (day, hour)
        assert [f["title"] for f in home["finished"]] == over, (day, hour)


@pytest.mark.django_db
def test_no_event_at_all_returns_empty_current():
    res = _client().get("/api/v1/festivals/current/")
    assert res.status_code == 200
    assert res.data["festival"] is None


@pytest.mark.django_db
def test_make_current_needs_rights_and_a_published_event():
    draft = Festival.objects.create(title="Draft Only", is_published=False)
    pub = Festival.objects.create(title="Published One", is_published=True)
    member_user, _ = _member("cur-member@samaj.test", "Plain Member")
    admin_user, _ = _member("cur-admin2@samaj.test", "Admin Two", RoleAssignment.Role.ADMIN)

    body = {"is_current": True}
    anon = _client().post(f"/api/v1/festivals/{pub.slug}/make-current/", body, format="json")
    assert anon.status_code in (401, 403)
    member = _client(member_user).post(
        f"/api/v1/festivals/{pub.slug}/make-current/", body, format="json"
    )
    assert member.status_code in (403, 404)
    refused = _client(admin_user).post(
        f"/api/v1/festivals/{draft.slug}/make-current/", body, format="json"
    )
    assert refused.status_code == 400
    assert not Festival.objects.filter(is_current=True).exists()


@pytest.mark.django_db
def test_reserved_slugs_are_not_taken_by_events():
    fest = Festival.objects.create(title="Current", is_published=True)
    assert fest.slug != "current"
    assert _client().get("/api/v1/festivals/current/").status_code == 200


def _knockout_with_results(admin_user: User, admin_profile: MemberProfile) -> Festival:
    festival = Festival.objects.create(
        title="Winners Fest", is_published=True, start_date=_days(-2), end_date=_days(-1)
    )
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
    for idx in range(1, 5):
        _, mp = _member(f"ko{idx}@samaj.test", f"Player {idx}")
        EventRegistration.objects.create(
            category=cat,
            member=mp,
            status=EventRegistration.Status.CHECKED_IN,
            seed_number=idx,
            registered_by=admin_profile,
        )
    client = _client(admin_user)
    res = client.post(f"/api/v1/categories/{cat.id}/generate-bracket/", {}, format="json")
    assert res.status_code == 200
    win_a = {
        "status": "COMPLETED",
        "score_payload": {"sets": [{"a": 21, "b": 10}, {"a": 21, "b": 9}]},
    }
    for round_number in (1, 2):
        for match in Match.objects.filter(category=cat, round_number=round_number):
            assert save_match(client, match.id, win_a).status_code == 200
    return festival


@pytest.mark.django_db
def test_knockout_winners_and_sections():
    admin_user, admin_profile = _member(
        "win-admin@samaj.test", "Win Admin", RoleAssignment.Role.ADMIN
    )
    festival = _knockout_with_results(admin_user, admin_profile)

    sections = _client().get(f"/api/v1/festivals/{festival.slug}/sections/")
    assert sections.status_code == 200
    assert sections.data["activities"] is True
    # Matches alone fill the schedule page, also before the days are planned (spec 069 FR-001).
    assert sections.data["schedule"] is True
    assert sections.data["draws"] is True
    assert sections.data["results"] is True
    assert sections.data["winners"] is True
    assert sections.data["people_count"] == 4

    # A second game does not make a second person.
    player = EventRegistration.objects.filter(category__module__festival=festival).first()
    module = player.category.module
    second = EventCategory.objects.create(module=module, name="Second", entry_type="SOLO")
    EventRegistration.objects.create(
        category=second, member=player.member, registered_by=admin_profile
    )
    sections = _client().get(f"/api/v1/festivals/{festival.slug}/sections/")
    assert sections.data["people_count"] == 4

    res = _client().get(f"/api/v1/festivals/{festival.slug}/winners/")
    assert res.status_code == 200
    assert len(res.data) == 1
    places = res.data[0]["places"]
    assert [p["rank"] for p in places] == [1, 2, 3, 3]
    final = Match.objects.get(category__module__festival=festival, round_number=2)
    assert places[0]["registration_id"] == str(final.winner_registration_id)
    _no_private(res.data)


@pytest.mark.django_db
def test_unfinished_league_has_no_winners_and_finished_one_does():
    admin_user, admin_profile = _member(
        "lg-admin@samaj.test", "Lg Admin", RoleAssignment.Role.ADMIN
    )
    festival = Festival.objects.create(title="League Fest", is_published=True)
    module = ActivityModule.objects.create(
        festival=festival,
        name="Chess",
        template_type=ActivityModule.TemplateType.WIN_DRAW_LOSS,
        template_config={"allow_draw": True, "points_win": 1.0, "points_draw": 0.5},
        live_status=ActivityModule.LiveStatus.LIVE,
    )
    cat = EventCategory.objects.create(
        module=module,
        name="Chess League",
        entry_type=EventCategory.EntryType.SOLO,
        format=EventCategory.Format.ROUND_ROBIN,
    )
    for idx in range(1, 4):
        _, mp = _member(f"lg{idx}@samaj.test", f"Chess {idx}")
        EventRegistration.objects.create(category=cat, member=mp, registered_by=admin_profile)
    client = _client(admin_user)
    rr = client.post(f"/api/v1/categories/{cat.id}/generate-round-robin/", {}, format="json")
    assert rr.status_code == 200
    body = {"status": "COMPLETED", "score_payload": {"result": "1-0"}}
    first, *rest = rr.data
    save_match(client, first["id"], body)
    assert _client().get(f"/api/v1/festivals/{festival.slug}/winners/").data == []

    for match in rest:
        save_match(client, match["id"], body)
    res = _client().get(f"/api/v1/festivals/{festival.slug}/winners/")
    assert [p["rank"] for p in res.data[0]["places"]] == [1, 2, 3]


@pytest.mark.django_db
def test_draft_event_sections_and_winners_hidden():
    draft = Festival.objects.create(title="Hidden Fest", is_published=False)
    assert _client().get(f"/api/v1/festivals/{draft.slug}/sections/").status_code == 404
    assert _client().get(f"/api/v1/festivals/{draft.slug}/winners/").status_code == 404


@pytest.mark.django_db
def test_home_groups_events_and_leaks_nothing_private():
    admin_user, admin_profile = _member(
        "home-admin@samaj.test", "Home Admin", RoleAssignment.Role.ADMIN
    )
    _knockout_with_results(admin_user, admin_profile)  # finished
    Festival.objects.create(
        title="Live Home", is_published=True, start_date=_days(0), end_date=_days(1)
    )
    Festival.objects.create(title="Next Home", is_published=True, start_date=_days(5))
    Festival.objects.create(title="Draft Home", is_published=False, start_date=_days(0))

    res = _client().get("/api/v1/home/")
    assert res.status_code == 200
    assert [f["title"] for f in res.data["live_now"]] == ["Live Home"]
    assert [f["title"] for f in res.data["upcoming"]] == ["Next Home"]
    assert [f["title"] for f in res.data["finished"]] == ["Winners Fest"]
    assert res.data["current"]["festival"]["title"] == "Live Home"
    assert len(res.data["latest_winners"]) == 1
    assert "Draft Home" not in str(res.data)
    _no_private(res.data)


@pytest.mark.django_db
def test_rankings_by_year_from_casual_matches():
    user, _ = _member("rank1@samaj.test", "Ranker One")
    client = _client(user)
    for _ in range(2):
        res = client.post(
            "/api/v1/casual/matches/",
            {
                "game_preset": "carrom",
                "opponent_name": "Neighbour",
                "score_payload": {"sets": [{"a": 25, "b": 14}]},
                "status": "COMPLETED",
            },
            format="json",
        )
        assert res.status_code == 201

    year = timezone.now().year
    res = _client().get(f"/api/v1/stats/rankings/?year={year}")
    assert res.status_code == 200
    assert res.data["year"] == year
    assert year in res.data["years"]
    carrom = next(g for g in res.data["games"] if g["module_name"].lower() == "carrom")
    top = carrom["rows"][0]
    assert top["display_name"] == "Ranker One"
    assert top["won"] == 2

    one = _client().get(f"/api/v1/stats/rankings/{carrom['module_slug']}/?year={year}")
    assert one.status_code == 200
    assert one.data["rows"][0]["played"] == 2

    empty = _client().get(f"/api/v1/stats/rankings/?year={year - 5}")
    assert empty.data["games"] == []
    assert _client().get("/api/v1/stats/rankings/no-such-game/").status_code == 404


@pytest.mark.django_db
def test_site_settings_read_by_all_changed_by_admin_only():
    res = _client().get("/api/v1/site/")
    assert res.status_code == 200
    assert res.data["is_default"] is True

    member_user, _ = _member("site-member@samaj.test", "Site Member")
    denied = _client(member_user).patch("/api/v1/site/", {"name_en": "X"}, format="json")
    assert denied.status_code == 403
    assert _client().patch("/api/v1/site/", {"name_en": "X"}, format="json").status_code in (
        401,
        403,
    )

    admin_user, _ = _member("site-admin@samaj.test", "Site Admin", RoleAssignment.Role.ADMIN)
    admin = _client(admin_user)
    ok = admin.patch(
        "/api/v1/site/", {"name_en": "Test Samaj", "name_hi": "टेस्ट समाज"}, format="json"
    )
    assert ok.status_code == 200
    assert ok.data["name_en"] == "Test Samaj"
    assert ok.data["is_default"] is False
    assert SiteSettings.objects.count() == 1
    assert _client().get("/api/v1/site/").data["name_hi"] == "टेस्ट समाज"

    # Spec 020: one name may be empty, not both.
    only_hi = admin.patch("/api/v1/site/", {"name_en": "  "}, format="json")
    assert only_hi.status_code == 200
    assert (only_hi.data["name_en"], only_hi.data["name_hi"]) == ("", "टेस्ट समाज")
    blank = admin.patch("/api/v1/site/", {"name_hi": ""}, format="json")
    assert blank.status_code == 400


@pytest.mark.django_db
def test_the_first_texts_make_room_for_the_main_line_and_own_texts_stay():
    step = importlib.import_module("core.migrations.0009_main_line")
    first = {field: old for field, (old, _) in step.TEXTS.items()}
    SiteSettings.load()

    SiteSettings.objects.update(**first)
    step.forward(apps, None)
    seen = _client().get("/api/v1/site/").data
    assert seen["platform_line_en"] == "Media and Broadcasting"
    assert seen["platform_line_hi"] == "मीडिया एवं प्रसारण"
    assert "digital simulation and management platform" in seen["purpose_en"]
    assert "डिजिटल सिमुलेशन एवं प्रबंधन मंच" in seen["purpose_hi"]
    # A new site begins with the same texts.
    assert {f: seen[f] for f in first} == {f: getattr(SiteSettings(), f) for f in first}

    own = {"platform_line_en": "Our own line", "purpose_hi": "हमारा अपना पाठ"}
    SiteSettings.objects.update(**{**first, **own})
    step.forward(apps, None)
    seen = _client().get("/api/v1/site/").data
    assert {f: seen[f] for f in own} == own
    assert seen["platform_line_hi"] == "मीडिया एवं प्रसारण"


@pytest.mark.django_db
def test_site_logo_too_large_is_refused():
    admin_user, _ = _member("logo-admin@samaj.test", "Logo Admin", RoleAssignment.Role.ADMIN)
    big = SimpleUploadedFile("logo.png", b"\x89PNG" + b"0" * (5 * 1024 * 1024 + 10), "image/png")
    res = _client(admin_user).patch("/api/v1/site/", {"logo": big}, format="multipart")
    assert res.status_code == 400


@pytest.mark.django_db
def test_organizer_sets_event_short_name_by_form():
    admin_user, _ = _member("form-admin@samaj.test", "Form Admin", RoleAssignment.Role.ADMIN)
    fest = Festival.objects.create(title="Form Fest", is_published=True)
    res = _client(admin_user).patch(
        f"/api/v1/festivals/{fest.slug}/", {"short_name": "Form 27"}, format="multipart"
    )
    assert res.status_code == 200
    fest.refresh_from_db()
    assert fest.short_name == "Form 27"
    listed = _client().get("/api/v1/festivals/").data
    assert next(f for f in listed if f["slug"] == fest.slug)["short_name"] == "Form 27"


@pytest.mark.django_db
def test_event_details_edited_by_form_set_and_clear_dates():
    admin_user, _ = _member("dates-admin@samaj.test", "Dates Admin", RoleAssignment.Role.ADMIN)
    fest = Festival.objects.create(title="Dates Fest", start_date=_days(14), is_published=True)
    slug = fest.slug
    url = f"/api/v1/festivals/{slug}/"
    form = {
        "title": "Dates Fest Renamed",
        "venue": "Hall",
        "start_date": _days(14).isoformat(),
        "end_date": _days(15).isoformat(),
        "description": "Two days",
    }
    res = _client(admin_user).patch(url, form, format="multipart")
    assert res.status_code == 200, res.data
    fest.refresh_from_db()
    assert (fest.title, fest.venue, fest.end_date) == ("Dates Fest Renamed", "Hall", _days(15))
    assert fest.slug == slug  # renaming keeps the web address

    res = _client(admin_user).patch(url, {**form, "end_date": ""}, format="multipart")
    assert res.status_code == 200, res.data
    fest.refresh_from_db()
    assert fest.end_date is None

    res = _client(admin_user).patch(
        url, {**form, "end_date": _days(13).isoformat()}, format="multipart"
    )
    assert res.status_code == 400
    assert "end_date" in res.data
