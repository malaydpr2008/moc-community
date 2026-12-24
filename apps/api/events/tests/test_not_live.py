"""Spec 068: a match that was started by mistake is not live any more, also with points in it."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from accounts.models import RoleAssignment, VolunteerWork
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events import models as m
from events.services import match_steps
from events.tests.control_client import (
    act,
    code_of,
    make_admin,
    make_event,
    make_game,
    make_knockout,
    undo,
    won,
)
from events.tests.match_saving import save_match
from events.tests.test_scoring_jobs import give, volunteer

pytestmark = pytest.mark.django_db
SCORE = {"innings": [{"side": "A", "runs": 9}], "summary": "9/0 (1.4)", "balls": [{"id": "x"}]}


@pytest.fixture(autouse=True)
def _clean_cache():  # noqa: ANN202
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def boss():  # noqa: ANN201
    return _person("org@example.test", "Org", RoleAssignment.Role.ADMIN)[0]


@pytest.fixture
def event() -> m.Festival:
    return make_event(0)


@pytest.fixture
def games(event) -> dict[str, m.Match]:  # noqa: ANN001
    return make_knockout(make_game(event))


def points(match: m.Match) -> m.Match:
    """As if somebody had counted."""
    match.refresh_from_db()
    match.score_payload = SCORE
    match.version += 1
    match.save()
    return match


def back(client: Any, match: m.Match, version: int | None = None) -> Any:
    match.refresh_from_db()
    return client.post(
        f"/api/v1/festivals/fair/control/matches/{match.pk}/not-live/",
        {"version": match.version if version is None else version},
        format="json",
    )


def live(match: m.Match) -> tuple[str, str, str]:
    row = m.Match.objects.select_related("category__module__festival").get(pk=match.pk)
    module = row.category.module
    return row.status, module.live_status, module.festival.status


def test_a_match_with_points_goes_back_and_its_game_too(event, games, boss) -> None:  # noqa: ANN001
    one = games["one"]
    before = live(one)
    start = act(boss, "START", one)
    points(one)
    assert live(one) == ("IN_PROGRESS", "LIVE", "LIVE")
    assert code_of(undo(boss, start)) == "has_points"

    assert back(boss, one).status_code == 204
    assert live(one) == before
    one.refresh_from_db()
    assert (one.score_payload, one.started_at, one.scoring_by) == ({}, None, None)
    assert one.side_a_registration_id and one.side_b_registration_id and one.scheduled_at
    entry = HistoryEntry.objects.get(action="match.not_live")
    assert entry.changes == {"score": ["9/0 (1.4)", ""]}
    last = one.steps.order_by("-came_at").first()
    assert (last.kind, last.note, last.member.full_name) == ("REOPEN", "MISTAKE", "Org")
    assert boss.get("/api/v1/festivals/fair/live/").json()["live"] == []
    # The same request again, and an old "Undo", change nothing.
    assert back(boss, one, version=1).status_code == 204
    assert m.ControlAction.objects.get().undone_at is not None
    assert one.steps.filter(note="MISTAKE").count() == 1
    # It really begins later.
    assert code_of(act(boss, "START", one)) == "APPLIED"
    assert live(one) == ("IN_PROGRESS", "LIVE", "LIVE")
    assert code_of(act(boss, "RESULT", one, **won("A"))) == "APPLIED"


def test_the_game_stays_live_while_something_of_it_ran(event, games, boss) -> None:  # noqa: ANN001
    one, two = games["one"], games["two"]
    act(boss, "START", one)
    act(boss, "START", two)
    act(boss, "RESULT", two, **won("A"))
    assert back(boss, one).status_code == 204
    assert live(one) == ("SCHEDULED", "LIVE", "LIVE")
    two.refresh_from_db()
    assert (two.status, two.winner_side) == ("COMPLETED", "A")


def test_a_game_marked_by_hand_and_the_state_of_the_event(event, games, boss) -> None:  # noqa: ANN001
    """The event was live before the tap, so it stays so."""
    event.status = "LIVE"
    event.save()
    act(boss, "START", games["one"])
    assert back(boss, games["one"]).status_code == 204
    assert live(games["one"]) == ("SCHEDULED", "UPCOMING", "LIVE")


def test_points_that_came_since_are_not_cleared_unseen(event, games, boss) -> None:  # noqa: ANN001
    one = games["one"]
    act(boss, "START", one)
    one.refresh_from_db()
    seen = one.version
    points(one)
    late = back(boss, one, version=seen)
    assert (late.status_code, late.json()["code"]) == (409, "changed_meanwhile")
    one.refresh_from_db()
    assert one.score_payload == SCORE
    act(boss, "RESULT", one, **won("A"))
    assert back(boss, one).json()["code"] == "already_done"


def test_the_scorer_keeps_match_and_points_but_an_open_page_saves_nothing(event, games) -> None:  # noqa: ANN001
    admin, _ = make_admin(event)
    phone, ravi = volunteer(event, "Ravi")
    one = games["one"]
    assert give(admin, one, ravi).status_code == 200
    assert code_of(act(phone, "START", one)) == "APPLIED"
    typed = {"sets": [{"a": 3, "b": 1}]}
    seen = {"status": "IN_PROGRESS", "score_payload": {}}
    saved = save_match(phone, one.pk, {"status": "IN_PROGRESS", "score_payload": typed}, seen=seen)
    assert saved.status_code == 200, saved.data
    shown = {"status": "IN_PROGRESS", "score_payload": saved.data["score_payload"]}

    assert back(phone, one).status_code == 403
    assert back(admin, one).status_code == 204
    more = {"status": "IN_PROGRESS", "score_payload": {"sets": [{"a": 4, "b": 1}]}}
    late = save_match(phone, one.pk, more, seen=shown)
    assert (late.status_code, late.data["code"]) == (403, "activity_not_live")
    act(admin, "START", games["two"])
    late = save_match(phone, one.pk, more, seen=shown)
    assert (late.status_code, late.data["code"]) == (400, "changed_meanwhile")
    assert live(one)[0] == "SCHEDULED"
    holds = RoleAssignment.everything.filter(scope_item_id=one.pk, ends_at__isnull=True)
    assert [r.member_id for r in holds] == [ravi.pk]
    work = VolunteerWork.objects.get(member=ravi, work="STARTED")
    assert (work.undone, work.points) == (False, 1)


def test_who_may_not(event, games, boss) -> None:  # noqa: ANN001
    one = games["one"]
    act(boss, "START", one)
    member, _ = _person("m@example.test", "Member")
    for client in (member, APIClient()):
        assert back(client, one).status_code in (401, 403)
    assert live(one)[0] == "IN_PROGRESS"
    # Another event's address does not reach it.
    other = m.Festival.objects.create(title="Other", slug="other", start_date=event.start_date)
    wrong = boss.post(
        f"/api/v1/festivals/{other.slug}/control/matches/{one.pk}/not-live/", {"version": 1}
    )
    assert wrong.status_code == 404


def test_the_place_in_the_plan_waits_again(event, games, boss) -> None:  # noqa: ANN001
    one = games["one"]
    track = m.ScheduleTrack.objects.create(festival=event, title="Court 1", day_number=1)
    block = m.ScheduleBlock.objects.create(track=track, title="One", match=one)
    act(boss, "START", one)
    block.refresh_from_db()
    assert block.state == "IN_PROGRESS"
    points(one)
    assert back(boss, one).status_code == 204
    block.refresh_from_db()
    track.refresh_from_db()
    assert (block.state, block.actual_started_at, track.state) == ("QUEUED", None, "NOT_STARTED")


def test_undo_in_any_order_leaves_no_game_live(event, games, boss) -> None:  # noqa: ANN001
    before = live(games["one"])
    first = act(boss, "START", games["one"])
    second = act(boss, "START", games["two"])
    assert undo(boss, first)["status"] == "APPLIED"
    assert live(games["one"])[1] == "LIVE"
    assert undo(boss, second)["status"] == "APPLIED"
    assert live(games["one"]) == before


def test_undo_leaves_a_game_live_that_was_marked_by_hand(event, games, boss) -> None:  # noqa: ANN001
    module = games["one"].category.module
    marked = boss.post(
        f"/api/v1/modules/{module.pk}/live-status/", {"live_status": "LIVE"}, format="json"
    )
    assert marked.status_code == 200, marked.content
    undo(boss, act(boss, "START", games["one"]))
    assert live(games["one"])[1] == "LIVE"


def test_the_alert_of_the_real_start_is_a_new_one(event, games, boss) -> None:  # noqa: ANN001
    one = games["one"]
    assert match_steps.starts_anew(one) == ""
    act(boss, "START", one)
    back(boss, one)
    assert match_steps.starts_anew(one) == ":1"
