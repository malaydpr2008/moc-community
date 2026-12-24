"""Spec 054 story 5: a hidden event with made-up people, to try everything before the real days."""

from __future__ import annotations

import json
import re
from datetime import timedelta
from typing import Any
from unittest import mock

import pytest
from django.core.cache import cache
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from events import models as m
from events.services.current import today
from events.services.practice import VILLAGE
from events.tests.control_client import make_admin, make_event, make_game, make_knockout
from events.urls import urlpatterns
from sync_engine.services import build_pull_delta

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role
Kind = m.ActivityModule.Kind
Template = m.ActivityModule.TemplateType
URL = "/api/v1/admin/practice-event/"


@pytest.fixture(autouse=True)
def _clean_cache():  # noqa: ANN202
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def boss():  # noqa: ANN201
    return _person("boss@example.test", "Boss", Role.ADMIN)[0]


@pytest.fixture
def real() -> m.Festival:
    event = make_event(10)
    make_knockout(make_game(event))
    pairs = make_game(event, "Pairs game")
    m.EventCategory.objects.create(module=pairs, name="Doubles", entry_type="DOUBLES")
    sides = make_game(event, "Side game", template_type=Template.CRICKET_INNINGS)
    m.EventCategory.objects.create(module=sides, name="Teams", entry_type="TEAM", playing=11)
    make_game(event, "Race", kind=Kind.FUN, template_type=Template.GENERIC_SCORE)
    stage = make_game(event, "Stage", kind=Kind.CULTURAL, template_type=Template.JUDGE_RUBRIC)
    m.EventCategory.objects.create(module=stage, name="Solo", format="MANUAL")
    return event


def _made(boss: APIClient) -> m.Festival:
    res = boss.post(URL)
    assert res.status_code == 200, res.content
    return m.Festival.objects.get(is_practice=True)


def _counts() -> dict[str, int]:
    models = (m.Festival, m.ActivityModule, m.EventCategory, m.EventRegistration, m.Match)
    models += (m.Team, m.TeamMember, m.PerformanceEntry, m.VolunteerRequest, MemberProfile)
    return {x.__name__: x.objects.count() for x in (*models, RoleAssignment)}


def test_only_admins_make_and_remove_it(real) -> None:  # noqa: ANN001
    organizer, _ = _person("org@example.test", "Org", Role.TEAM_MANAGER)
    helper, _ = make_admin(real)
    for client in (APIClient(), organizer, helper):
        for call in (client.get, client.post, client.delete):
            assert call(URL).status_code in (401, 403)
    assert not m.Festival.objects.filter(is_practice=True).exists()


def test_it_has_the_games_of_the_real_event_and_enough_to_do(boss, real) -> None:  # noqa: ANN001
    assert boss.get(URL).json()["slug"] is None
    event = _made(boss)
    shown = boss.get(URL).json()
    assert (shown["slug"], shown["games"], shown["matches"], shown["over"]) == (
        event.slug,
        5,
        42,
        False,
    )
    assert set(event.modules.values_list("name", flat=True)) == set(
        real.modules.values_list("name", flat=True)
    )
    assert (event.start_date, event.is_published, event.is_current) == (today(), False, False)
    matches = m.Match.objects.filter(category__module__festival=event)
    places = {(x.category.module_id, x.court_or_table) for x in matches.select_related("category")}
    assert len(places) == 8
    by_place: dict[Any, list[Any]] = {}
    for x in matches.select_related("category").order_by("scheduled_at"):
        by_place.setdefault((x.category.module_id, x.court_or_table), []).append(x.scheduled_at)
        if x.next_match_id:
            assert x.next_match.scheduled_at > x.scheduled_at
    for times in by_place.values():
        assert all(b - a >= timedelta(minutes=13) for a, b in zip(times, times[1:], strict=False))
    assert m.PerformanceEntry.objects.filter(category__module__festival=event).count() == 5
    assert m.VolunteerRequest.objects.filter(festival=event).count() == 2


def test_no_made_up_person_can_be_called(boss, real) -> None:  # noqa: ANN001
    before = set(MemberProfile.objects.values_list("pk", flat=True))
    _made(boss)
    made = MemberProfile.objects.exclude(pk__in=before)
    assert made.count() == 96
    assert not made.exclude(phone="", email="").exists()


def test_it_works_without_a_real_event(boss) -> None:  # noqa: ANN001
    event = _made(boss)
    assert event.modules.exists()


def test_nobody_outside_sees_anything_of_it(boss, real) -> None:  # noqa: ANN001
    """Every address of the API that can be read, once as a visitor and once as a member."""
    event = _made(boss)
    member, person = _person("one@example.test", "One")
    match = m.Match.objects.get(category__module__festival=event, status="IN_PROGRESS")
    team = m.Team.objects.filter(category__module__festival=event).first()
    known = {
        "slug": event.slug,
        "festival_id": event.pk,
        "match_id": match.pk,
        "category_id": match.category_id,
        "module_id": match.category.module_id,
        "registration_id": match.side_a_registration_id,
        "member_id": match.side_a_registration.member_id or team.captain_member_id,
        "team_id": team.pk,
    }
    hidden = ("Testwala", "Sampleji", "Namunaji", str(event.pk), str(match.pk), VILLAGE[1])
    seen = 0
    for pattern in urlpatterns:
        names = pattern.pattern.converters
        if set(names) - set(known):
            continue
        route = str(pattern.pattern)
        path = "/api/v1/" + re.sub(r"<(?:\w+:)?(\w+)>", lambda x: str(known[x[1]]), route)
        for client in (APIClient(), member):
            res = client.get(path)
            if res.status_code != 200:
                assert res.status_code < 500, path
                continue
            seen += 1
            body = b"".join(res.streaming_content) if res.streaming else res.content
            text = json.dumps(res.json(), ensure_ascii=False) if b"{" in body[:2] else str(body)
            assert not [x for x in hidden if x in text], path
    assert seen > 10
    delta = json.dumps(build_pull_delta(person, None), default=str)
    assert not [x for x in hidden if x in delta]


def test_it_can_never_be_made_public(boss, real) -> None:  # noqa: ANN001
    event = _made(boss)
    url = f"/api/v1/festivals/{event.slug}/"
    for change in ({"is_published": True}, {"public_intake_open": True}):
        res = boss.patch(url, change, format="json")
        assert (res.status_code, res.json()["code"]) == (400, "practice_hidden")
    boss.patch(url, {"is_practice": False}, format="json")
    event.refresh_from_db()
    assert event.is_practice and not event.is_published
    for field in ("is_published", "is_current"):
        with pytest.raises(IntegrityError), transaction.atomic():
            m.Festival.objects.filter(pk=event.pk).update(**{field: True})


def test_starting_over_keeps_the_team_and_its_alerts(boss, real) -> None:  # noqa: ANN001
    event = _made(boss)
    one = _counts()
    client, admin = make_admin(event)
    m.PushSubscription.objects.create(
        festival=event, member=admin, endpoint="https://push.example.test/1", p256dh="a", auth="b"
    )
    player = m.EventRegistration.objects.filter(category__module__festival=event, team=None)[0]
    RoleAssignment.objects.create(member=player.member, role=Role.STAGE, scope_festival_id=event.pk)
    # A real person who tried it stays a member.
    m.EventRegistration.objects.create(category=player.category, member=admin)
    old = set(m.Match.objects.values_list("pk", flat=True))
    made_up = player.member_id

    again = _made(boss)
    assert (again.pk, again.slug) == (event.pk, event.slug)
    assert m.PushSubscription.objects.filter(festival=event, member=admin).exists()
    assert client.get(f"/api/v1/festivals/{event.slug}/control/").status_code == 200
    assert not MemberProfile.objects.filter(pk=made_up).exists()
    assert not RoleAssignment.everything.filter(role=Role.STAGE).exists()
    assert set(m.Match.objects.values_list("pk", flat=True)) & old == set(
        m.Match.objects.filter(category__module__festival=real).values_list("pk", flat=True)
    )
    two = _counts()
    # The new event admin with the person who named them, and the task.
    assert {k: two[k] - one[k] for k in one if two[k] != one[k]} == {
        "MemberProfile": 2,
        "RoleAssignment": 1,
    }


def test_removing_it_leaves_nothing_and_the_real_event_alone(boss, real) -> None:  # noqa: ANN001
    before = _counts()
    _made(boss)
    assert boss.delete(URL).json()["slug"] is None
    assert _counts() == before
    assert boss.delete(URL).status_code == 200


def test_control_is_marked_and_sends_alerts_though_nobody_sees_the_live_page(boss, real) -> None:  # noqa: ANN001
    event = _made(boss)
    client, _ = make_admin(event)
    names = ("needs.tick", "news.tell_waiting", "volunteers.tell_organizers")
    with (
        mock.patch(f"events.views_control.{names[0]}") as tick,
        mock.patch(f"events.views_control.{names[1]}") as waiting,
        mock.patch(f"events.views_control.{names[2]}") as volunteers,
    ):
        body = client.get(f"/api/v1/festivals/{event.slug}/control/").json()
    assert body["practice"] is True
    assert tick.called and waiting.called and volunteers.called
    assert boss.get("/api/v1/festivals/fair/control/").json()["practice"] is False


def test_practice_matches_do_not_stand_among_the_real_work(boss, real) -> None:  # noqa: ANN001
    event = _made(boss)
    body = boss.get("/api/v1/work/assignments/").json()
    assert event.slug in [f["slug"] for f in body["festivals"]]
    shown = [str(x["category_id"]) for x in body["assigned_cultural_categories"]]
    shown += [x["id"] for x in body["matches"]]
    assert len(shown) == 4  # three matches and the stage program of the real event
    # Somebody with a task in the practice event has to find it.
    client, person = _person("score@example.test", "Scorer")
    RoleAssignment.objects.create(member=person, role=Role.EVENT_ADMIN, scope_festival_id=event.pk)
    mine = client.get("/api/v1/work/assignments/").json()["festivals"]
    assert [f["slug"] for f in mine] == [event.slug]
