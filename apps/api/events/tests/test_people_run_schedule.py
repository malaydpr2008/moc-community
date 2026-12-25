"""Spec 057: event admins and scorers move the matches, with final scores and names on each step."""

from __future__ import annotations

import json
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import RoleAssignment
from accounts.tests.test_member_register import _person
from events import models as m
from events.services.draws import groups_progress
from events.services.final_score import rules_of, sets_problem
from events.services.standings import compute_category_standings
from events.services.winners import category_podium
from events.tests.control_client import (
    act,
    began_yesterday,
    code_of,
    make_admin,
    make_entries,
    make_event,
    make_game,
    make_knockout,
    undo,
    won,
)
from events.tests.test_my_alerts import lines
from events.tests.test_scoring_jobs import give, volunteer

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role
EXAMPLES = json.loads(
    (Path(__file__).parent / "fixtures" / "final_scores.json").read_text(encoding="utf-8")
)
MATCHES = "/api/v1/festivals/fair/control/matches/"


@pytest.fixture
def event() -> m.Festival:
    return make_event(0)


@pytest.fixture
def games(event: m.Festival) -> dict[str, m.Match]:
    return make_knockout(make_game(event))


@pytest.fixture
def boss(event: m.Festival) -> Any:
    return make_admin(event)[0]


@pytest.fixture
def other(event: m.Festival) -> Any:
    return make_admin(event, "Om", "STAGE")[0]


def row(client: Any, match: m.Match) -> dict[str, Any]:
    cache.clear()
    return next(r for r in client.get(MATCHES).json()["matches"] if r["id"] == str(match.pk))


def send(client: Any, match: m.Match, base: int | None = None, **payload: Any) -> str:
    """The match itself, as the score pages send it."""
    match.refresh_from_db()
    mutation = {
        "mutation_id": str(uuid.uuid4()),
        "entity_type": "Match",
        "entity_id": str(match.pk),
        "operation": "UPSERT",
        "base_version": match.version if base is None else base,
        "payload": payload,
        "field_timestamps": {k: timezone.now().isoformat() for k in payload},
    }
    res = client.post("/api/v1/sync/push/", {"mutations": [mutation]}, format="json")
    return code_of(res.json()["results"][0])


def typed(*pairs: tuple[int, int]) -> dict[str, Any]:
    return {"sets": [{"a": a, "b": b} for a, b in pairs]}


def rally(line: str, points: int = 21, best_of: int = 1) -> dict[str, Any]:
    """ "A21 B3": 21 points in a row for A, then 3 for B."""
    sides = [part[0] for part in line.split() for _ in range(int(part[1:]))]
    return {
        "points": [{"id": str(n), "side": side} for n, side in enumerate(sides)],
        "rally_setup": {
            "best_of": best_of,
            "points": points,
            "last_points": points,
            "win_by_two": True,
            "serves": [],
        },
    }


# ---- Final scores ------------------------------------------------------------------------------


@pytest.mark.parametrize("case", EXAMPLES["cases"], ids=lambda c: f"{c['game']} {c['sets']}")
def test_typed_sets(case: dict[str, Any]) -> None:
    sets = [{"a": a, "b": b} for a, b in case["sets"]]
    assert sets_problem(sets, rules_of(EXAMPLES["games"][case["game"]])) == case["problem"]


def test_nobody_finishes_with_a_score_that_is_not_final(event, games, boss) -> None:  # noqa: ANN001
    phone, ravi = volunteer(event, "Ravi")
    match = games["one"]
    give(make_admin(event, "Asha")[0], match, ravi)
    act(phone, "START", match)
    for client in (phone, boss):
        for pairs in ([(15, 9)], [(21, 15)], [(21, 20), (21, 3)], [(25, 3), (21, 3)]):
            bad = act(client, "RESULT", match, winner="A", score=typed(*pairs))
            assert code_of(bad) == "score_not_final"
            sent = send(client, match, status="COMPLETED", score_payload=typed(*pairs))
            assert sent == "score_not_final"
        wrong = act(client, "RESULT", match, **{**won("A"), "winner": "B"})
        assert code_of(wrong) == "score_other_winner"
    match.refresh_from_db()
    assert match.status == "IN_PROGRESS"
    # The scorer needs a score; an event admin may give only the winner.
    assert code_of(act(phone, "RESULT", match, winner="A")) == "score_needed"
    quick = {"quick": True, "summary": "A won"}
    sent = send(phone, match, status="COMPLETED", winner_side="A", score_payload=quick)
    assert sent == "score_needed"
    assert code_of(act(phone, "RESULT", match, later=True)) == "forbidden"
    later = {"result_later": True}
    assert send(phone, match, status="COMPLETED", score_payload=later) == "bad_action"
    assert code_of(act(phone, "RESULT", match, **won("A"))) == "APPLIED"
    games["final"].refresh_from_db()
    assert games["final"].side_a_registration_id == match.side_a_registration_id


def test_who_leads_the_event_may_end_typed_sets_early(event, games, boss) -> None:  # noqa: ANN001
    """Spec 073: a game was played to other points than the site knows."""
    phone, ravi = volunteer(event, "Ravi")
    match = games["one"]
    give(boss, match, ravi)
    act(phone, "START", match)
    # Every point is sent while the match goes on, and the running set belongs to nobody yet.
    now = {"sets": [{"a": 15, "b": 9}, {"a": 1, "b": 0}]}
    assert send(phone, match, status="IN_PROGRESS", score_payload=now) == "APPLIED"
    match.refresh_from_db()
    assert match.score_payload["summary"] == "1–0 (15-9, 1-0)"
    early = {**typed((15, 9), (15, 4)), "end_early": True}
    assert send(phone, match, status="COMPLETED", score_payload=early) == "score_not_final"
    level = {**typed((15, 9), (4, 15)), "end_early": True}
    assert send(boss, match, status="COMPLETED", score_payload=level) != "APPLIED"
    assert send(boss, match, status="COMPLETED", score_payload=early) == "APPLIED"
    match.refresh_from_db()
    assert (match.status, match.winner_side) == ("COMPLETED", "A")
    assert match.score_payload["summary"] == "2–0 (15-9, 15-4)"
    assert "end_early" not in match.score_payload
    games["final"].refresh_from_db()
    assert games["final"].side_a_registration_id == match.side_a_registration_id


def test_counted_points_decide_and_an_early_end_needs_a_reason(event, games, boss) -> None:  # noqa: ANN001
    phone, ravi = volunteer(event, "Ravi")
    match = games["one"]
    give(boss, match, ravi)
    m.ActivityModule.objects.update(template_config={"rally_scoring": True, "points_to_win": 21})
    act(phone, "START", match)
    assert row(boss, match)["state"] == "LIVE"
    assert send(phone, match, status="IN_PROGRESS", score_payload=rally("A12 B9")) == "APPLIED"
    assert row(boss, match)["state"] == "SCORING"
    assert code_of(act(phone, "RESULT", match, winner="A")) == "score_not_final"
    assert code_of(act(boss, "RESULT", match, winner="A")) == "say_why"
    assert code_of(act(boss, "RESULT", match, later=True)) == "has_points"
    early = act(boss, "RESULT", match, winner="A", note="Rain")
    assert code_of(early) == "APPLIED"
    match.refresh_from_db()
    assert len(match.score_payload["points"]) == 21 and match.score_payload["summary"] == "Rain"
    assert code_of(undo(boss, early)) == "APPLIED"

    send(phone, match, status="IN_PROGRESS", score_payload=rally("A12 B9 A9"))
    assert row(boss, match)["state"] == "RESULTS"  # Final, and nobody tapped yet.
    assert code_of(act(boss, "RESULT", match, winner="B")) == "score_other_winner"
    assert code_of(act(boss, "RESULT", match)) == "APPLIED"  # The points say who won.
    match.refresh_from_db()
    assert match.winner_side == "A"
    last = row(boss, match)["last"]
    # Counted by one, finished by the other (FR-023).
    assert (last["kind"], last["who"]["name"]) == ("FINISH", "Kavya")
    assert [s["name"] for s in last["scorers"]] == ["Ravi"]


# ---- Result later ------------------------------------------------------------------------------


def test_result_later_waits_for_the_result(event, games, boss, other) -> None:  # noqa: ANN001
    one, two, final = games["one"], games["two"], games["final"]
    act(boss, "RESULT", two, winner="A")
    assert code_of(act(boss, "RESULT", one, later=True)) == "APPLIED"
    one.refresh_from_db()
    final.refresh_from_db()
    assert (one.status, one.winner_side, one.is_draw) == ("COMPLETED", "", False)
    assert final.side_a_registration_id is None and final.side_b_registration_id
    found = row(boss, one)
    assert found["missing"] and found["state"] == "FINISHED" and found["last"]["note"] == "LATER"
    cache.clear()
    assert boss.get("/api/v1/festivals/fair/control/").json()["missing"] == 1
    public = APIClient().get(f"/api/v1/matches/{one.pk}/").json()
    assert public["status"] == "COMPLETED" and public["score_payload"]["summary"] == ""
    # Anybody of the event admins adds it later, and the winner goes on.
    assert code_of(act(other, "RESULT", one, **won("B"))) == "APPLIED"
    final.refresh_from_db()
    assert final.side_a_registration_id == one.side_b_registration_id
    found = row(boss, one)
    assert not found["missing"] and found["last"]["kind"] == "RESULT"
    assert found["last"]["who"]["name"] == "Om" and found["score"].startswith("0–2")


def test_a_missing_result_counts_nowhere(event, boss) -> None:  # noqa: ANN001
    group = m.EventCategory.objects.create(
        module=make_game(event), name="League", format="ROUND_ROBIN"
    )
    a, b, c = make_entries(group, 3)
    first, second, third = (
        m.Match.objects.create(category=group, side_a_registration=x, side_b_registration=y)
        for x, y in ((a, b), (b, c), (a, c))
    )
    for match in (first, second):
        assert code_of(act(boss, "RESULT", match, **won("A"))) == "APPLIED"
    act(boss, "RESULT", third, later=True)
    played = {r["display_name"]: r["played"] for r in compute_category_standings(group)}
    assert sorted(played.values()) == [1, 1, 2]
    assert category_podium(group) == []  # The league is not over yet.
    act(boss, "RESULT", third, **won("A"))
    assert category_podium(group)[0]["registration_id"] == str(a.pk)

    draw = m.Draw.objects.create(category=group, kind="GROUPS_KNOCKOUT", state="LOCKED")
    m.Match.objects.filter(category=group).update(draw=draw, stage="GROUP")
    assert groups_progress(draw)["groups_done"]
    third.refresh_from_db()
    third.score_payload = {"result_later": True}
    third.save()
    assert not groups_progress(draw)["groups_done"]


# ---- Open again --------------------------------------------------------------------------------


def test_another_event_admin_opens_a_match_again(event, games, boss, other) -> None:  # noqa: ANN001
    one, final = games["one"], games["final"]
    phone, ravi = volunteer(event, "Ravi")
    give(boss, one, ravi)
    act(boss, "START", one)
    m.ActivityModule.objects.update(template_config={"rally_scoring": True})
    send(phone, one, status="IN_PROGRESS", score_payload=rally("A21"))
    assert row(boss, one)["last"]["kind"] == "SCORED"  # The tiny line names who counts.
    send(phone, one, status="COMPLETED", score_payload=rally("A21"))
    one.refresh_from_db()
    assert one.status == "COMPLETED" and one.ended_at
    last = row(boss, one)["last"]
    assert last["who"]["name"] == "Ravi" and [s["name"] for s in last["scorers"]] == ["Ravi"]

    assert code_of(act(other, "REOPEN", one)) == "APPLIED"
    one.refresh_from_db()
    final.refresh_from_db()
    assert (one.status, one.winner_side, one.ended_at) == ("IN_PROGRESS", "", None)
    assert len(one.score_payload["points"]) == 21  # The points stay.
    assert final.side_a_registration_id is None
    assert row(boss, one)["last"]["who"]["name"] == "Om"
    assert row(boss, one)["scorer"]["name"] == "Ravi"  # And so does the scorer.
    assert code_of(act(boss, "REOPEN", one)) == "already_open"
    # All steps stay, also when it is finished again.
    act(boss, "RESULT", one, winner="A")
    kinds = [s["kind"] for s in row(boss, one)["steps"]]
    assert kinds == ["SCORER", "START", "SCORED", "FINISH", "REOPEN", "FINISH"]


def test_a_match_that_never_began_is_upcoming_again(event, games, boss) -> None:  # noqa: ANN001
    act(boss, "RESULT", games["one"], winner="A")
    done = act(boss, "REOPEN", games["one"])
    games["one"].refresh_from_db()
    assert (games["one"].status, games["one"].score_payload) == ("SCHEDULED", {})
    # Undo of the undo: finished as before.
    assert code_of(undo(boss, done)) == "APPLIED"
    games["one"].refresh_from_db()
    games["final"].refresh_from_db()
    assert games["one"].winner_side == "A" and games["final"].side_a_registration_id
    steps = row(boss, games["one"])["steps"]
    assert [(s["kind"], s["note"]) for s in steps][-1] == ("UNDO", "REOPEN")


def test_nobody_opens_it_once_the_next_match_began(event, games, boss) -> None:  # noqa: ANN001
    act(boss, "RESULT", games["one"], winner="A")
    act(boss, "RESULT", games["two"], winner="A")
    act(boss, "START", games["final"])
    assert " – " in row(boss, games["one"])["blocked_by"]
    assert code_of(act(boss, "REOPEN", games["one"])) == "next_match_started"
    changed = send(boss, games["one"], status="COMPLETED", score_payload=won("B")["score"])
    assert changed == "next_match_started"
    games["one"].refresh_from_db()
    assert games["one"].winner_side == "A"


def test_the_loser_leaves_the_match_for_third_place(event, games, boss) -> None:  # noqa: ANN001
    group = games["one"].category
    draw = m.Draw.objects.create(category=group, kind="KNOCKOUT", state="LOCKED")
    third = m.Match.objects.create(category=group, draw=draw, stage="THIRD", round_number=2)
    m.Match.objects.filter(category=group).exclude(pk=third.pk).update(draw=draw, stage="KNOCKOUT")
    act(boss, "RESULT", games["one"], winner="A")
    third.refresh_from_db()
    assert third.side_a_registration_id == games["one"].side_b_registration_id
    assert code_of(act(boss, "REOPEN", games["one"])) == "APPLIED"
    third.refresh_from_db()
    assert third.side_a_registration_id is None


def test_scorers_and_others_cannot_open_or_change_it(event, games, boss) -> None:  # noqa: ANN001
    one = games["one"]
    phone, ravi = volunteer(event, "Ravi")
    give(boss, one, ravi)
    act(phone, "START", one)
    done = act(phone, "RESULT", one, **won("A"))
    wide, person = _person("sam@example.test", "Sam")
    RoleAssignment.objects.create(member=person, role=Role.JOURNALIST, scope_festival_id=event.pk)
    member, _ = _person("x@example.test", "X")
    for client in (phone, wide, member):
        assert code_of(act(client, "REOPEN", one)) in ("ask_event_admin", "forbidden")
    score = won("B")["score"]
    for payload in ({"status": "SCHEDULED"}, {"status": "COMPLETED", "score_payload": score}):
        assert send(wide, one, **payload) not in ("APPLIED", "MERGED_WITH_CONFLICT")
    # The own tap can be taken back for a moment, and not later.
    m.ControlAction.objects.filter(pk=done["entity_id"]).update(
        created_at=timezone.now() - timedelta(minutes=3)
    )
    RoleAssignment.everything.filter(member=ravi).update(
        ends_at=timezone.now() - timedelta(minutes=3)
    )
    assert code_of(undo(phone, done)) in ("ask_event_admin", "not_your_match")
    one.refresh_from_db()
    assert (one.status, one.winner_side) == ("COMPLETED", "A")


# ---- Names -------------------------------------------------------------------------------------


def test_names_are_only_for_event_admins(event, games, boss) -> None:  # noqa: ANN001
    one = games["one"]
    phone, ravi = volunteer(event, "Ravi")
    give(boss, one, ravi)
    act(boss, "START", one)
    act(boss, "RESULT", one, winner="A")
    act(boss, "REOPEN", one)
    wide, person = _person("sam@example.test", "Sam")
    RoleAssignment.objects.create(member=person, role=Role.JOURNALIST, scope_festival_id=event.pk)
    owner, _ = _person("owner@example.test", "Owner", Role.ADMIN)
    assert row(owner, one)["last"]["who"]["name"] == "Kavya"
    member, _ = _person("x@example.test", "X")
    for client in (phone, wide, member, APIClient()):
        assert client.get(MATCHES).status_code in (401, 403)
    cache.clear()
    paths = (
        "/api/v1/festivals/fair/control/",
        f"/api/v1/matches/{one.pk}/",
        "/api/v1/festivals/fair/offline-bundle/",
        "/api/v1/festivals/fair/live/",
        "/api/v1/sync/pull/",
        "/api/v1/me/alerts/",
    )
    boss.get(paths[0])  # The board is kept for a few seconds; it must not carry names.
    for client in (phone, wide, member):
        for path in paths:
            res = client.get(path)
            assert res.status_code != 404, path
            assert "Kavya" not in res.content.decode(), path
    public = APIClient().get(f"/api/v1/matches/{one.pk}/").json()
    assert public["recorded_by_id"] is None


def test_a_step_made_without_internet_shows_both_times(event, games, boss) -> None:  # noqa: ANN001
    began_yesterday(event)
    at = timezone.now() - timedelta(minutes=40)
    act(boss, "START", games["one"], at=at)
    [step] = row(boss, games["one"])["steps"]
    assert (
        step["made_at"][:16] == at.astimezone(tz=None).isoformat()[:16]
        or step["made_at"] < (step["came_at"])
    )


def test_the_steps_stay_when_a_person_leaves(event, games, boss) -> None:  # noqa: ANN001
    act(boss, "START", games["one"])
    RoleAssignment.everything.filter(role=Role.EVENT_ADMIN).delete()
    owner, _ = _person("owner@example.test", "Owner", Role.ADMIN)
    assert row(owner, games["one"])["last"]["who"]["name"] == "Kavya"


# ---- Starts soon -------------------------------------------------------------------------------


def test_every_member_reads_starts_soon(event, games, boss) -> None:  # noqa: ANN001
    one, two = games["one"], games["two"]
    member, _ = _person("x@example.test", "X")
    player, person = _person("p@example.test", "Player")
    entry = one.side_a_registration
    entry.member = person
    entry.save()
    for match in (two, one):
        done = act(boss, "READY", match, minutes=30)
        assert code_of(done) == "APPLIED"
    cache.clear()
    items = [i for i in player.get("/api/v1/me/alerts/").json()["items"]]
    assert [(i["kind"], i["item_id"], i["mine"]) for i in items] == [
        ("STARTS_SOON", str(one.pk), True),  # The own one first, and only once.
        ("STARTS_SOON", str(two.pk), False),
    ]
    assert items[0]["text"].startswith(
        one.category.name
    )  # Which group, and the round if it has one.
    assert lines(member)["STARTS_SOON"]["mine"] is False
    # Announced again: another time, and something new for the bell.
    before = {i["id"] for i in items}
    assert code_of(act(boss, "READY", one, minutes=15)) == "APPLIED"
    cache.clear()
    after = {i["id"] for i in player.get("/api/v1/me/alerts/").json()["items"]}
    assert len(after - before) == 1
    # It leaves the bell when the match starts, or half an hour after its time.
    act(boss, "START", one)
    m.Match.objects.filter(pk=two.pk).update(soon_at=timezone.now() - timedelta(minutes=20))
    cache.clear()
    assert lines(member)["STARTS_SOON"]["item_id"] == str(two.pk)
    m.Match.objects.filter(pk=two.pk).update(soon_at=timezone.now() - timedelta(minutes=31))
    cache.clear()
    assert "STARTS_SOON" not in lines(member)


def test_phones_ring_once_for_each_time(
    event, games, boss, other, django_capture_on_commit_callbacks
) -> None:  # noqa: ANN001
    began_yesterday(event)
    one = games["one"]
    m.PushSubscription.objects.create(
        festival=event,
        endpoint="https://push.test/fan",
        p256dh="k",
        auth="s",
        follows=[str(one.side_a_registration_id)],
    )
    m.PushSubscription.objects.create(
        festival=event, endpoint="https://push.test/nobody", p256dh="k", auth="s"
    )

    def calls(client: Any, **data: Any) -> tuple[str, int]:
        with (
            mock.patch("pywebpush.webpush") as sender,
            django_capture_on_commit_callbacks(execute=True),
        ):
            code = code_of(act(client, "READY", one, **data))
        return code, sender.call_count

    assert calls(boss, minutes=15) == ("APPLIED", 1)
    assert calls(other, minutes=15) == ("APPLIED", 0)  # Two people tapped.
    assert calls(other, minutes=30) == ("APPLIED", 1)
    assert calls(boss, minutes=20) == ("bad_action", 0)
    # A phone that was offline for longer than the time it announced.
    old = timezone.now() - timedelta(minutes=16)
    assert calls(boss, minutes=15, at=old) == ("soon_over", 0)
    one.refresh_from_db()
    assert one.soon_at > timezone.now() + timedelta(minutes=28)
    notes = [s["note"] for s in row(boss, one)["steps"] if s["kind"] == "SOON"]
    assert notes == ["15", "30"]


def test_a_changed_result_after_open_again_rings_again(
    event, games, boss, django_capture_on_commit_callbacks
) -> None:  # noqa: ANN001
    one = games["one"]
    m.PushSubscription.objects.create(
        festival=event,
        endpoint="https://push.test/fan",
        p256dh="k",
        auth="s",
        follows=[str(one.side_a_registration_id)],
    )
    heard = []
    with mock.patch("pywebpush.webpush") as sender:
        for step in (
            lambda: act(boss, "RESULT", one, later=True),
            lambda: act(boss, "RESULT", one, **won("A")),
            lambda: act(boss, "REOPEN", one),
            lambda: act(boss, "RESULT", one, **won("B")),
        ):
            sender.reset_mock()
            with django_capture_on_commit_callbacks(execute=True):
                step()
            heard.append(sender.call_count)
    assert heard == [0, 1, 0, 1]


def test_the_list_does_not_ask_the_database_for_each_match(
    event, games, boss, django_assert_max_num_queries
) -> None:  # noqa: ANN001
    group = games["one"].category
    for a, b in zip(*[iter(make_entries(group, 60))] * 2, strict=True):
        m.Match.objects.create(category=group, side_a_registration=a, side_b_registration=b)
    cache.clear()
    with django_assert_max_num_queries(40):
        assert len(boss.get(MATCHES).json()["matches"]) == 33
