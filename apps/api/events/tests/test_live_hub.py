"""Spec 019: the live feed and notices."""

from __future__ import annotations

from datetime import timedelta
from unittest import mock

import pytest
from django.utils import timezone

from accounts.models import RoleAssignment
from accounts.services.roles import assign_role
from events.models import (
    ActivityModule,
    EventCategory,
    EventNotice,
    EventRegistration,
    Festival,
    Match,
    PerformanceEntry,
)
from events.tests.test_site_layout import _client, _days, _member, _no_private


def _event_with_matches():  # noqa: ANN202
    admin_user, admin = _member("live-admin@samaj.test", "Live Admin", RoleAssignment.Role.ADMIN)
    fest = Festival.objects.create(
        title="Live Fest", is_published=True, start_date=_days(0), end_date=_days(1)
    )
    module = ActivityModule.objects.create(
        festival=fest,
        name="Innings Cup",
        name_hi="पारी कप",
        template_type="CRICKET_INNINGS",
        live_status=ActivityModule.LiveStatus.LIVE,
    )
    cat = EventCategory.objects.create(module=module, name="Open")
    regs = []
    for i in range(6):
        _, mp = _member(f"live{i}@samaj.test", f"Player {i}")
        regs.append(EventRegistration.objects.create(category=cat, member=mp, registered_by=admin))
    now = timezone.now()

    def match(a: int, b: int, status: str, at=None, summary=""):  # noqa: ANN001, ANN202
        return Match.objects.create(
            category=cat,
            side_a_registration=regs[a],
            side_b_registration=regs[b],
            status=status,
            scheduled_at=at,
            court_or_table="Board 1",
            score_payload={"summary": summary} if summary else {},
        )

    live = match(0, 1, Match.Status.IN_PROGRESS, summary="12–9")
    late = match(2, 3, Match.Status.SCHEDULED, at=now - timedelta(minutes=15))
    later = match(4, 5, Match.Status.SCHEDULED, at=now + timedelta(hours=1))
    done = match(0, 2, Match.Status.COMPLETED, summary="25–20")
    Match.objects.create(
        category=cat, side_a_registration=regs[5], status="COMPLETED", score_payload={"bye": True}
    )
    return admin_user, fest, module, {"live": live, "late": late, "later": later, "done": done}


@pytest.mark.django_db
def test_feed_lists_live_up_next_and_just_finished():
    _, fest, _, m = _event_with_matches()
    res = _client().get(f"/api/v1/festivals/{fest.slug}/live/")
    assert res.status_code == 200
    data = res.data
    assert data["phase"] == "during"
    assert [i["id"] for i in data["live"]] == [str(m["live"].id)]
    assert data["live"][0]["score_summary"] == "12–9"
    assert data["live"][0]["module_name_hi"] == "पारी कप"
    assert [i["id"] for i in data["up_next"]] == [str(m["late"].id), str(m["later"].id)]
    assert data["up_next"][0]["delayed"] is False  # It waits for a person, not for the clock.
    assert data["up_next"][1]["delayed"] is False
    assert [i["id"] for i in data["just_finished"]] == [str(m["done"].id)]  # the bye is left out
    _no_private(data)


@pytest.mark.django_db
def test_feed_unchanged_reply_and_stale_live_match():
    _, fest, _, m = _event_with_matches()
    url = f"/api/v1/festivals/{fest.slug}/live/"
    first = _client().get(url).data
    again = _client().get(url, {"v": first["version"]}).data
    assert again == {"version": first["version"], "unchanged": True}

    Match.objects.filter(pk=m["live"].pk).update(updated_at=timezone.now() - timedelta(minutes=25))
    from django.core.cache import cache

    cache.clear()
    fresh = _client().get(url).data
    assert fresh["live"][0]["stale"] is True

    EventNotice.objects.create(festival=fest, text="New")
    cache.clear()
    changed = _client().get(url, {"v": first["version"]}).data
    assert changed["unchanged"] is False


@pytest.mark.django_db
def test_who_is_on_stage_is_live_and_has_no_rank():
    from events.services.live import performance_item

    admin_user, admin = _member("perf-admin@samaj.test", "Perf Admin", RoleAssignment.Role.ADMIN)
    fest = Festival.objects.create(title="Stage Fest", is_published=True, start_date=_days(0))
    module = ActivityModule.objects.create(
        festival=fest, name="Singing", template_type="JUDGE_RUBRIC"
    )
    cat = EventCategory.objects.create(module=module, name="Solo")
    _, mp = _member("singer@samaj.test", "Singer One")
    reg = EventRegistration.objects.create(category=cat, member=mp, registered_by=admin)
    perf = PerformanceEntry.objects.create(
        category=cat, registration=reg, status="PERFORMING", final_rank=1, computed_total_score=27
    )
    [live] = _client().get(f"/api/v1/festivals/{fest.slug}/live/").data["live"]
    assert (live["kind"], live["performer_name"]) == ("performance", "Singer One")
    assert "final_rank" not in live or live["final_rank"] is None
    item = performance_item(perf)
    assert item["kind"] == "performance"
    assert item["performer_name"] == "Singer One"
    assert item["final_rank"] is None
    assert "computed_total_score" not in item


@pytest.mark.django_db
def test_draft_event_has_no_public_feed():
    fest = Festival.objects.create(title="Draft Fest", is_published=False)
    assert _client().get(f"/api/v1/festivals/{fest.slug}/live/").status_code == 404


@pytest.mark.django_db
def test_notices_posted_by_organizers_only():
    admin_user, fest, module, _ = _event_with_matches()
    url = f"/api/v1/festivals/{fest.slug}/notices/"
    member_user, _ = _member("plain@samaj.test", "Plain Member")
    denied = _client(member_user).post(url, {"text": "Hi"}, format="json")
    assert denied.status_code == 403
    assert _client(member_user).get(url).data["can_post"] is False

    org_user, org = _member("org@samaj.test", "Organizer")
    assign_role(org, RoleAssignment.Role.ADMIN)
    ok = _client(org_user).post(
        url,
        {"text_hi": "दोपहर 2 बजे तक भोजन", "important": True, "module_id": str(module.id)},
        format="json",
    )
    assert ok.status_code == 201, ok.data
    assert ok.data["module_slug"] == module.slug
    empty = _client(org_user).post(url, {"text": " "}, format="json")
    assert empty.status_code == 400

    # The answer got lost and the phone sends it again: it is posted once.
    twice = {"id": "00000000-0000-4000-8000-000000000001", "text": "Rain", "important": True}
    with mock.patch("events.services.push.notify_notice") as told:
        first, second = (_client(org_user).post(url, twice, format="json") for _ in range(2))
    assert first.data["id"] == second.data["id"] == twice["id"] and told.call_count == 1
    assert _client(org_user).delete(f"/api/v1/notices/{twice['id']}/").status_code == 204
    assert _client(org_user).post(url, twice, format="json").status_code == 409

    feed = _client().get(f"/api/v1/festivals/{fest.slug}/live/").data
    assert feed["notices"][0]["text_hi"] == "दोपहर 2 बजे तक भोजन"
    assert feed["notices"][0]["important"] is True

    notice_url = f"/api/v1/notices/{ok.data['id']}/"
    edited = _client(admin_user).patch(notice_url, {"text": "Lunch till 2 pm"}, format="json")
    assert edited.status_code == 200
    assert edited.data["edited_at"] is not None
    assert _client(member_user).delete(notice_url).status_code == 403
    assert _client(admin_user).delete(notice_url).status_code == 204
    assert EventNotice.objects.get(pk=ok.data["id"]).is_removed
    assert _client().get(url).data["notices"] == []
    assert _client().get(f"/api/v1/festivals/{fest.slug}/live/").data["notices"] == []


@pytest.mark.django_db
def test_info_desk_hides_phones_without_consent_and_only_organizers_edit():
    admin_user, fest, _, _ = _event_with_matches()
    url = f"/api/v1/festivals/{fest.slug}/info/"
    empty = _client().get(url).data
    assert empty["places"] == [] and empty["can_edit"] is False
    assert _client().get(f"/api/v1/festivals/{fest.slug}/sections/").data["info"] is False

    body = {
        "how_to_reach_hi": "बस स्टैंड से 1 किमी",
        "map_link": "https://maps.example.org/x",
        "places": [{"name": "Board 1", "where": "Hall, left side"}, {"name": ""}],
        "qa": [{"q": "Is lunch free?", "a": "Yes"}],
        "contacts": [
            {"name": "Desk One", "role": "Organizer", "phone": "+911111111111", "show_phone": True},
            {"name": "Desk Two", "phone": "+912222222222", "show_phone": False},
        ],
    }
    member_user, _ = _member("info-member@samaj.test", "Info Member")
    assert _client(member_user).put(url, body, format="json").status_code == 403
    saved = _client(admin_user).put(url, body, format="json")
    assert saved.status_code == 200, saved.data
    assert len(saved.data["places"]) == 1  # the empty place is dropped
    assert saved.data["contacts"][1]["phone"] == "+912222222222"  # Organizers see all

    public = _client().get(url).data
    assert public["how_to_reach_hi"] == "बस स्टैंड से 1 किमी"
    assert public["contacts"][0]["phone"] == "+911111111111"
    assert public["contacts"][1]["phone"] == ""
    from django.core.cache import cache

    cache.clear()
    assert _client().get(f"/api/v1/festivals/{fest.slug}/sections/").data["info"] is True
