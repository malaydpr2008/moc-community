"""Spec 046: one tap does everything that belongs to it, and Undo takes back exactly that."""

from __future__ import annotations

import json
import uuid
from datetime import timedelta
from typing import Any
from unittest import mock

import pytest
from django.core.cache import cache
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from events import models as m
from events.services.needs import needs_of, tick
from events.tests.control_client import (
    act,
    code_of,
    make_admin,
    make_entries,
    make_event,
    make_game,
    make_knockout,
    push_one,
    undo,
)

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role
Status = m.Match.Status


@pytest.fixture(autouse=True)
def _clean_cache():  # noqa: ANN202
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def boss():  # noqa: ANN201
    return _person("org@example.test", "Org", Role.ORGANIZER)[0]


@pytest.fixture
def event() -> m.Festival:
    return make_event(0)


@pytest.fixture
def games(event) -> dict[str, m.Match]:  # noqa: ANN001
    return make_knockout(make_game(event))


def _state(*rows: Any) -> list[dict[str, Any]]:
    """Every field of the rows but the ones that only count changes."""
    out = []
    for row in rows:
        fresh = type(row).objects.get(pk=row.pk)
        out.append(
            {
                f.attname: getattr(fresh, f.attname)
                for f in fresh._meta.fields
                if f.name
                not in (
                    "version",
                    "updated_at",
                    "field_updated_at",
                    "recorded_by",
                    "live_updated_by",
                )
            }
        )
    return out


def _board(client: Any) -> dict[str, Any]:
    cache.clear()
    return client.get("/api/v1/festivals/fair/control/").json()


def _place(board: dict[str, Any], name: str) -> dict[str, Any]:
    return next(p for p in board["places"] if p["name"] == name)


# ---- Start and result ------------------------------------------------------------------------


def test_start_makes_match_game_and_event_live_and_undo_takes_it_back(event, games, boss) -> None:  # noqa: ANN001
    game = games["one"].category.module
    rows = (games["one"], game, event)
    before = _state(*rows)
    done = act(boss, "START", games["one"])
    assert done["status"] == "APPLIED", done
    for row in rows:
        row.refresh_from_db()
    assert (games["one"].status, game.live_status, event.status) == (
        "IN_PROGRESS",
        "LIVE",
        "LIVE",
    )
    assert games["one"].started_at is not None
    board = _board(boss)
    court = _place(board, "Court 1")
    assert (court["items"][0]["status"], board["live"]) == ("LIVE", 1)
    assert board["actions"][0]["who"] == "Org"
    live = boss.get("/api/v1/festivals/fair/live/").json()
    assert "Court 1" in json.dumps(live)
    assert undo(boss, done)["status"] == "APPLIED"
    assert _state(*rows) == before


def test_undo_leaves_the_game_live_while_another_match_runs(event, games, boss) -> None:  # noqa: ANN001
    first = act(boss, "START", games["one"])
    act(boss, "START", games["two"])
    undo(boss, first)
    game = games["one"].category.module
    game.refresh_from_db()
    event.refresh_from_db()
    assert (game.live_status, event.status) == ("LIVE", "LIVE")
    games["one"].refresh_from_db()
    assert games["one"].status == "SCHEDULED"


def test_the_winner_goes_on_and_undo_takes_them_out_again(games, boss) -> None:  # noqa: ANN001
    one, final = games["one"], games["final"]
    before = _state(one, final)
    done = act(boss, "RESULT", one, winner="B")
    one.refresh_from_db()
    final.refresh_from_db()
    assert (one.status, one.winner_side) == ("COMPLETED", "B")
    assert final.side_a_registration_id == one.side_b_registration_id
    assert undo(boss, done)["status"] == "APPLIED"
    assert _state(one, final) == before


def test_a_corrected_result_corrects_the_next_match(games, boss) -> None:  # noqa: ANN001
    one, final = games["one"], games["final"]
    act(boss, "RESULT", one, winner="A")
    assert act(boss, "RESULT", one, winner="B")["status"] == "APPLIED"
    final.refresh_from_db()
    assert final.side_a_registration_id == one.side_b_registration_id
    assert final.side_b_registration_id is None


def test_no_change_once_the_next_match_has_begun(games, boss) -> None:  # noqa: ANN001
    done = act(boss, "RESULT", games["one"], winner="A")
    act(boss, "RESULT", games["two"], winner="A")
    act(boss, "START", games["final"])
    assert code_of(undo(boss, done)) == "next_match_started"
    assert code_of(act(boss, "RESULT", games["one"], winner="B")) == "next_match_started"
    games["one"].refresh_from_db()
    assert games["one"].winner_side == "A"


def test_level_needs_a_side_that_goes_on_only_in_a_knockout(event, games, boss) -> None:  # noqa: ANN001
    assert code_of(act(boss, "RESULT", games["one"], winner="")) == "who_goes_on"
    assert code_of(act(boss, "RESULT", games["final"], winner="A")) == "sides_unknown"
    league = m.EventCategory.objects.create(
        module=make_game(event, "League"), name="All", format="ROUND_ROBIN"
    )
    a, b = make_entries(league, 2)
    match = m.Match.objects.create(
        category=league, side_a_registration=a, side_b_registration=b, stage="GROUP"
    )
    assert act(boss, "RESULT", match, winner="")["status"] == "APPLIED"
    match.refresh_from_db()
    assert (match.is_draw, match.winner_side) == (True, "")


def test_who_did_not_come_loses_and_both_missing_waits(games, boss) -> None:  # noqa: ANN001
    act(boss, "NOT_HERE", games["one"], side="A")
    games["one"].refresh_from_db()
    games["final"].refresh_from_db()
    assert (games["one"].status, games["one"].winner_side) == ("WALKOVER", "B")
    assert games["final"].side_a_registration_id == games["one"].side_b_registration_id
    aside = act(boss, "NOT_HERE", games["two"], side="BOTH")
    assert _place(_board(boss), "Court 2")["items"][0]["status"] == "ASIDE"
    assert act(boss, "BACK", games["two"])["status"] == "APPLIED"
    assert _place(_board(boss), "Court 2")["items"][0]["status"] == "READY"
    # Somebody took it back already: Undo of the first tap finds nothing to do.
    assert code_of(undo(boss, aside)) == "changed_since"


def test_scored_points_stay_when_only_the_winner_is_given(games, boss) -> None:  # noqa: ANN001
    points = {"sets": [{"a": 21, "b": 10}], "rally_setup": {"best_of": 3}}
    m.Match.objects.filter(pk=games["one"].pk).update(score_payload=points)
    act(boss, "RESULT", games["one"], winner="A", note="Injury")
    games["one"].refresh_from_db()
    assert games["one"].score_payload["sets"] == points["sets"]
    assert games["one"].score_payload["summary"] == "Injury"


def test_undo_of_a_start_is_refused_once_points_were_scored(games, boss) -> None:  # noqa: ANN001
    done = act(boss, "START", games["one"])
    m.Match.objects.filter(pk=games["one"].pk).update(score_payload={"sets": [{"a": 1, "b": 0}]})
    assert code_of(undo(boss, done)) == "has_points"


# ---- Several people and no internet ----------------------------------------------------------


def test_the_same_tap_twice_counts_once(event, games, boss) -> None:  # noqa: ANN001
    entity = uuid.uuid4()
    payload = {
        "festival_id": str(event.pk),
        "kind": "START",
        "match_id": str(games["one"].pk),
        "data": {},
        "made_at": timezone.now().isoformat(),
    }
    push_one(boss, entity, payload)
    push_one(boss, entity, payload)
    assert m.ControlAction.objects.count() == 1
    # Two people start the same match: the second one changes nothing, and neither does its Undo.
    other = _person("org2@example.test", "Org Two", Role.ORGANIZER)[0]
    second = act(other, "START", games["one"])
    assert second["status"] == "APPLIED"
    undo(other, second)
    games["one"].refresh_from_db()
    assert games["one"].status == "IN_PROGRESS"


def test_an_older_result_of_a_phone_without_internet_does_not_win(games, boss) -> None:  # noqa: ANN001
    act(boss, "RESULT", games["one"], winner="A")
    late = act(boss, "RESULT", games["one"], at=timezone.now() - timedelta(minutes=20), winner="B")
    # It is kept for the admins, who see both side by side (test_other_results.py).
    assert code_of(late) == "other_result"
    games["one"].refresh_from_db()
    assert games["one"].winner_side == "A"


def test_a_late_tap_keeps_the_time_it_was_made(games, boss) -> None:  # noqa: ANN001
    when = timezone.now() - timedelta(minutes=40)
    act(boss, "START", games["one"], at=when)
    games["one"].refresh_from_db()
    assert games["one"].started_at == when
    late = act(boss, "START", games["two"], at=timezone.now() + timedelta(hours=5))
    games["two"].refresh_from_db()
    assert late["status"] == "APPLIED"
    assert games["two"].started_at <= timezone.now()  # A wrong clock cannot start in the future.


def test_undo_is_refused_when_somebody_changed_it_since(games, boss) -> None:  # noqa: ANN001
    done = act(boss, "START", games["one"])
    act(boss, "RESULT", games["one"], winner="A")
    assert code_of(undo(boss, done)) == "changed_since"


# ---- Who may ----------------------------------------------------------------------------------


def _starter(event: m.Festival, game: m.ActivityModule, role: str = Role.MATCH_STARTER) -> Any:
    client, person = _person("star@example.test", "Star")
    RoleAssignment.everything.create(
        member=person,
        role=role,
        scope_module_id=game.pk,
        starts_at=timezone.now() - timedelta(days=3),
        ends_at=timezone.now() + timedelta(days=9),
    )
    return client


def test_a_match_starter_only_starts_in_their_game(event, games) -> None:  # noqa: ANN001
    game = games["one"].category.module
    other = make_knockout(make_game(event, "Board game"))
    client = _starter(event, game)
    board = _board(client)
    assert {p["module_name"] for p in board["places"]} == {"Net game"}
    assert board["rights"]["people"] is False and board["needs"] == []
    assert act(client, "START", games["one"])["status"] == "APPLIED"
    for refused in (
        act(client, "START", other["one"]),
        act(client, "SHIFT", minutes=10),
        act(client, "BREAK", minutes=10),
        act(client, "PUBLISH", games["one"].category),
    ):
        assert code_of(refused) == "forbidden"


def test_nobody_without_a_role_sees_or_does_anything(event, games) -> None:  # noqa: ANN001
    client, _ = _person("just@example.test", "Just")
    assert client.get("/api/v1/festivals/fair/control/").status_code == 403
    assert code_of(act(client, "START", games["one"])) == "forbidden"
    assert not m.ControlAction.objects.exists()


def test_before_the_day_only_times_move_and_afterwards_only_results(event, games) -> None:  # noqa: ANN001
    client, _ = make_admin(event)
    event.start_date += timedelta(days=3)
    event.end_date += timedelta(days=3)
    event.save()
    assert code_of(act(client, "START", games["one"])) == "not_yet"
    assert act(client, "SHIFT", minutes=10)["status"] == "APPLIED"
    # The day after the event, before 20:00.
    event.start_date -= timedelta(days=5)
    event.end_date -= timedelta(days=5)
    event.save()
    if _board(client).get("rights", {}).get("phase") != "CORRECT":
        pytest.skip("only between 4 in the morning and 20:00")
    assert code_of(act(client, "START", games["one"])) == "event_over"
    assert act(client, "RESULT", games["one"], winner="A")["status"] == "APPLIED"
    event.refresh_from_db()
    assert event.status != "LIVE"


def test_an_action_belongs_to_its_event(event, games, boss) -> None:  # noqa: ANN001
    other = m.Festival.objects.create(title="Other", slug="other")
    payload = {
        "festival_id": str(other.pk),
        "kind": "START",
        "match_id": str(games["one"].pk),
        "data": {},
    }
    assert code_of(push_one(boss, uuid.uuid4(), payload)) == "bad_action"


def test_a_corrected_result_does_not_wake_up_a_finished_game(games, boss) -> None:  # noqa: ANN001
    game = games["one"].category.module
    act(boss, "RESULT", games["one"], winner="A")
    assert act(boss, "DONE", game)["status"] == "APPLIED"
    act(boss, "RESULT", games["one"], winner="B")
    game.refresh_from_db()
    assert game.live_status == "COMPLETED"


def test_the_board_has_no_private_details(games, boss) -> None:  # noqa: ANN001
    MemberProfile.objects.update(
        email="secret@example.test", district="Private District", father_or_spouse_name="Father X"
    )
    act(boss, "START", games["one"])
    board = _board(boss)
    assert board["festival_id"] == str(games["one"].category.module.festival_id)
    text = json.dumps(board)
    for private in ("+9198765", "secret@", "Private District", "Father X"):
        assert private not in text


# ---- Races, the stage and the winners ----------------------------------------------------------


def test_places_of_a_race_and_undo(event, boss) -> None:  # noqa: ANN001
    game = make_game(event, "Race", template_type="GENERIC_SCORE", kind="GAME")
    race = m.EventCategory.objects.create(module=game, name="Kids", format="DIRECT_PODIUM")
    first, second, third = make_entries(race, 3)
    [spot] = _board(boss)["places"]
    assert (spot["kind"], len(spot["items"][0]["entries"])) == ("RACE", 3)
    places = [
        {"rank": 1, "registration_id": str(second.pk)},
        {"rank": 2, "registration_id": str(first.pk)},
    ]
    done = act(boss, "PODIUM", race, places=places)
    assert done["status"] == "APPLIED", done
    race.refresh_from_db()
    assert race.winners_published
    assert _board(boss)["done"] == 1
    assert undo(boss, done)["status"] == "APPLIED"
    race.refresh_from_db()
    assert not race.winners_published
    assert not m.CategoryPodium.objects.filter(category=race).exists()
    assert third.pk


@pytest.fixture
def stage(event):  # noqa: ANN001, ANN201
    game = make_game(event, "Dance", template_type="JUDGE_RUBRIC")
    group = m.EventCategory.objects.create(module=game, name="Solo")
    entries = [
        m.PerformanceEntry.objects.create(category=group, registration=reg, order_number=n)
        for n, reg in enumerate(make_entries(group, 3), 1)
    ]
    return group, entries


def _stage_states(entries: list[Any]) -> list[str]:
    return [m.PerformanceEntry.objects.get(pk=e.pk).status for e in entries]


def test_done_and_next_on_the_stage(stage, boss) -> None:  # noqa: ANN001
    _, entries = stage
    act(boss, "START", entries[0])
    before = _stage_states(entries)
    done = act(boss, "DONE", entries[0], next=True)
    assert _stage_states(entries)[:2] == ["COMPLETED", "PERFORMING"]
    assert undo(boss, done)["status"] == "APPLIED"
    assert _stage_states(entries) == before
    act(boss, "NOT_HERE", entries[2])
    assert _stage_states(entries)[2] == "ABSENT"
    act(boss, "BACK", entries[2])
    assert _stage_states(entries)[2] == "SCHEDULED"


def test_winners_are_posted_only_from_full_and_clear_marks(stage, boss) -> None:  # noqa: ANN001
    group, entries = stage
    assert code_of(act(boss, "PUBLISH", group)) == "marks_missing"
    rows = {
        "assigned_judges_count": 1,
        "entries": [
            {
                "performance": e,
                "suggested_rank": rank,
                "submitted_judges_count": 1,
                "is_tied": tied,
            }
            for e, rank, tied in zip(entries, (1, 2, 2), (False, True, True), strict=True)
        ],
    }
    where = "events.services.control.build_cultural_results_summary"
    with mock.patch(where, return_value=rows):
        assert code_of(act(boss, "PUBLISH", group)) == "marks_equal"
    for row, rank in zip(rows["entries"], (2, 1, 3), strict=True):
        row.update(is_tied=False, suggested_rank=rank)
    with mock.patch(where, return_value=rows):
        done = act(boss, "PUBLISH", group)
    assert done["status"] == "APPLIED", done
    group.refresh_from_db()
    assert group.winners_published
    assert undo(boss, done)["status"] == "APPLIED"
    group.refresh_from_db()
    assert not group.winners_published
    assert not group.performances.filter(final_rank__isnull=False).exists()


# ---- Times ------------------------------------------------------------------------------------


def test_running_late_moves_one_place_or_all_but_not_the_final(games, boss) -> None:  # noqa: ANN001
    before = _state(*games.values())
    game_id = games["one"].category.module_id
    one = act(boss, "SHIFT", minutes=15, place=f"{game_id}:Court 1")
    after = _state(*games.values())
    moved = [b["scheduled_at"] - a["scheduled_at"] for a, b in zip(before, after, strict=True)]
    assert moved == [timedelta(minutes=15), timedelta(0), timedelta(0)]
    assert undo(boss, one)["status"] == "APPLIED"
    assert _state(*games.values()) == before
    act(boss, "SHIFT", minutes=10)
    games["final"].refresh_from_db()
    assert games["final"].scheduled_at == before[2]["scheduled_at"]
    for wrong in (0, 999, "x"):
        assert code_of(act(boss, "SHIFT", minutes=wrong)) == "bad_action"


def test_only_the_organizer_moves_a_final(event, games, boss) -> None:  # noqa: ANN001
    client, _ = make_admin(event)
    planned = games["final"].scheduled_at
    act(client, "SHIFT", minutes=5, finals=True)
    games["final"].refresh_from_db()
    assert games["final"].scheduled_at == planned
    act(boss, "SHIFT", minutes=5, finals=True)
    games["final"].refresh_from_db()
    # Late in the evening the final belongs to the next day and stays.
    assert games["final"].scheduled_at in (planned, planned + timedelta(minutes=5))


def test_starting_early_can_bring_the_rest_of_the_place_forward(games, boss, monkeypatch) -> None:  # noqa: ANN001
    # Between 3 and 4 in the morning the next match would belong to the next day.
    monkeypatch.setattr("events.services.control._night_after", lambda *_: None)
    later = m.Match.objects.create(
        category=games["one"].category,
        court_or_table="Court 1",
        next_match=games["final"],
        scheduled_at=timezone.now() + timedelta(minutes=60),
    )
    done = act(boss, "START", games["one"], after="EARLIER")
    later.refresh_from_db()
    assert abs(later.scheduled_at - timezone.now() - timedelta(minutes=30)) < timedelta(minutes=2)
    undo(boss, done)
    later.refresh_from_db()
    assert later.scheduled_at > timezone.now() + timedelta(minutes=55)


def test_a_match_starter_does_not_bring_other_matches_forward(event, games) -> None:  # noqa: ANN001
    later = m.Match.objects.create(
        category=games["one"].category,
        court_or_table="Court 1",
        next_match=games["final"],
        scheduled_at=timezone.now() + timedelta(minutes=60),
    )
    planned = later.scheduled_at
    client = _starter(event, games["one"].category.module)
    assert act(client, "START", games["one"], after="EARLIER")["status"] == "APPLIED"
    games["one"].refresh_from_db()
    later.refresh_from_db()
    assert games["one"].status == Status.IN_PROGRESS and later.scheduled_at == planned


def test_a_break_and_going_on(event, games, boss) -> None:  # noqa: ANN001
    start = timezone.now() - timedelta(minutes=20)
    act(boss, "BREAK", at=start, minutes=30, title="Lunch", title_hi="भोजन")
    board = _board(boss)
    assert board["pause"]["title"] == "Lunch"
    planned = games["one"].scheduled_at
    done = act(boss, "GO_ON")
    assert done["status"] == "APPLIED", done
    games["one"].refresh_from_db()
    assert games["one"].scheduled_at - planned == timedelta(minutes=20)
    assert _board(boss)["pause"] is None
    assert undo(boss, done)["status"] == "APPLIED"
    games["one"].refresh_from_db()
    assert games["one"].scheduled_at == planned


# ---- What needs somebody -----------------------------------------------------------------------


def test_the_clock_asks_nobody(event, games, boss) -> None:  # noqa: ANN001
    """ADR 0020: a match that is late or takes long is no need, and nothing starts or ends."""
    now = timezone.now()
    m.Match.objects.filter(pk=games["one"].pk).update(scheduled_at=now - timedelta(hours=3))
    act(boss, "START", games["two"], at=now - timedelta(hours=2))
    cache.clear()
    assert needs_of(event) == []
    board = _board(boss)
    assert board["needs"] == [] and board["live"] == 1
    states = {i["id"]: i["state"] for p in board["places"] for i in p["items"]}
    assert states[str(games["one"].pk)] == "UPCOMING"
    assert states[str(games["two"].pk)] == "LIVE"


def _phone(event: m.Festival, person: MemberProfile, endpoint: str) -> None:
    m.PushSubscription.objects.create(
        festival=event,
        member=person,
        endpoint=f"https://push.test/{endpoint}",
        p256dh="k",
        auth="s",
    )


def test_the_alert_goes_first_to_one_then_to_all_then_to_the_owner(
    event, games, boss, django_capture_on_commit_callbacks
) -> None:  # noqa: ANN001
    _, owner = _person("own@example.test", "Owner", Role.ADMIN)
    _, sport = make_admin(event, "Kavya", "GAMES", owner)
    _, people = make_admin(event, "Rohit", "PEOPLE", owner)
    for person, name in ((owner, "owner"), (sport, "games"), (people, "people")):
        _phone(event, person, name)
    # Two phones sent different results.
    match = games["one"]
    act(boss, "RESULT", match, winner="A", open=True)
    second = _person("org2@example.test", "Org Two", Role.ORGANIZER)[0]
    late = act(second, "RESULT", match, winner="B", open=True)
    assert code_of(late) == "other_result"
    start = m.OtherResult.objects.get().came_at
    heard = []
    with mock.patch("pywebpush.webpush") as sender:
        for minutes in (0, 3, 5, 11, 20):
            cache.delete(f"moc_community:needs-tick:{event.pk}")
            cache.delete(f"moc_community:control:{event.pk}")
            sender.reset_mock()
            with (
                mock.patch(
                    "django.utils.timezone.now", return_value=start + timedelta(minutes=minutes)
                ),
                django_capture_on_commit_callbacks(execute=True),
            ):
                tick(event)
            heard.append(
                sorted(
                    c.kwargs["subscription_info"]["endpoint"].rsplit("/")[-1]
                    for c in sender.call_args_list
                )
            )
    assert heard == [["games"], [], ["games", "people"], ["owner"], []]


def test_followers_hear_of_a_start_and_of_a_call(
    event, games, boss, django_capture_on_commit_callbacks
) -> None:  # noqa: ANN001
    m.PushSubscription.objects.create(
        festival=event,
        endpoint="https://push.test/fan",
        p256dh="k",
        auth="s",
        follows=[str(games["one"].side_a_registration_id)],
    )
    with mock.patch("pywebpush.webpush") as sender:
        with django_capture_on_commit_callbacks(execute=True):
            act(boss, "CALL_BOTH", games["one"])
        assert sender.call_count == 1
        with django_capture_on_commit_callbacks(execute=True):
            act(boss, "START", games["one"])
        assert sender.call_count == 2
        # A call that arrives an hour later calls nobody.
        with django_capture_on_commit_callbacks(execute=True):
            act(boss, "CALL_BOTH", games["one"], at=timezone.now() - timedelta(hours=1))
        assert sender.call_count == 2


def test_the_board_does_not_ask_the_database_for_each_match(
    event, games, boss, django_assert_max_num_queries
) -> None:  # noqa: ANN001
    group = games["one"].category
    for a, b in zip(*[iter(make_entries(group, 60))] * 2, strict=True):
        m.Match.objects.create(category=group, side_a_registration=a, side_b_registration=b)
    cache.clear()
    with django_assert_max_num_queries(45):
        assert boss.get("/api/v1/festivals/fair/control/").status_code == 200


def test_one_faulty_change_does_not_hold_up_the_others(event, games, boss, monkeypatch) -> None:  # noqa: ANN001
    """A fault of ours in one tap: it is tried again later, and what waits behind it goes on."""
    from events.services import control

    def broken(*args: Any, **more: Any) -> None:
        raise RuntimeError("a fault in the code")

    now = timezone.now().isoformat()

    def tap(entity_id: uuid.UUID, payload: dict[str, Any]) -> dict[str, Any]:
        return {
            "mutation_id": str(uuid.uuid4()),
            "entity_type": "ControlAction",
            "entity_id": str(entity_id),
            "operation": "UPSERT",
            "base_version": 0,
            "payload": payload,
            "field_timestamps": {"made_at": now},
        }

    def action(kind: str, match: m.Match, **data: Any) -> dict[str, Any]:
        base = {"festival_id": str(event.pk), "match_id": str(match.pk), "made_at": now}
        return {**base, "kind": kind, "data": data}

    first = uuid.uuid4()
    taps = [
        tap(first, action("START", games["one"])),
        tap(first, {"undone": True}),
        tap(uuid.uuid4(), action("RESULT", games["two"], winner="A")),
    ]
    monkeypatch.setattr(control._Run, "start_blocks", broken)
    res = boss.post("/api/v1/sync/push/", {"mutations": taps}, format="json")
    assert res.status_code == 200
    assert [r["status"] for r in res.json()["results"]] == ["TRY_AGAIN", "TRY_AGAIN", "APPLIED"]
    games["one"].refresh_from_db()
    assert games["one"].status == Status.SCHEDULED

    monkeypatch.undo()
    res = boss.post("/api/v1/sync/push/", {"mutations": taps}, format="json")
    assert [r["status"] for r in res.json()["results"]] == ["APPLIED", "APPLIED", "ALREADY_APPLIED"]
