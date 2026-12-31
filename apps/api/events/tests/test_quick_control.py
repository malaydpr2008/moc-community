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
from events.services import draws
from events.services.needs import needs_of, tick
from events.services.standings import compute_category_standings
from events.services.winners import category_podium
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
    return _person("org@example.test", "Org", Role.ADMIN)[0]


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


def _close(client, match):  # noqa: ANN001, ANN202
    return act(client, "NOT_HERE", match, side="BOTH", close=True)


def _fresh(match: m.Match) -> m.Match:
    return m.Match.objects.get(pk=match.pk)


def test_nobody_came_and_the_other_finalist_wins(games, boss) -> None:  # noqa: ANN001
    closed = _close(boss, games["one"])
    one = _fresh(games["one"])
    assert (one.status, one.winner_side, one.is_draw) == ("WALKOVER", "", False)
    # Who comes from the other match is still open.
    assert _fresh(games["final"]).status == "SCHEDULED"
    won = act(boss, "RESULT", games["two"], winner="A")
    final = _fresh(games["final"])
    assert (final.status, final.winner_side) == ("COMPLETED", "B")
    assert final.winner_registration_id == games["two"].side_a_registration_id
    places = category_podium(final.category)
    assert [(p["rank"], p["registration_id"]) for p in places] == [
        (1, str(games["two"].side_a_registration_id)),
        (3, str(games["two"].side_b_registration_id)),
    ]
    # The first tap was wrong: the final waits again, and keeps who is in it.
    assert undo(boss, closed)["status"] == "APPLIED"
    final = _fresh(games["final"])
    assert (final.status, final.winner_side, final.score_payload) == ("SCHEDULED", "", {})
    assert final.side_b_registration_id == games["two"].side_a_registration_id
    assert undo(boss, won)["status"] == "APPLIED"
    assert _fresh(games["final"]).side_b_registration_id is None


@pytest.mark.parametrize("first", ["closed", "won"])
def test_nobody_came_can_be_opened_and_put_right_again(games, boss, first) -> None:  # noqa: ANN001
    steps = {
        "closed": lambda: _close(boss, games["one"]),
        "won": lambda: act(boss, "RESULT", games["two"], winner="A"),
    }
    for name in sorted(steps, key=lambda n: n != first):
        steps[name]()
    assert _fresh(games["final"]).status == "COMPLETED"
    assert act(boss, "REOPEN", games["two"])["status"] == "APPLIED"
    final = _fresh(games["final"])
    assert (final.status, final.side_b_registration_id) == ("SCHEDULED", None)
    act(boss, "RESULT", games["two"], winner="B")
    assert _fresh(games["final"]).winner_registration_id == games["two"].side_b_registration_id
    assert act(boss, "REOPEN", games["one"])["status"] == "APPLIED"
    act(boss, "RESULT", games["one"], winner="A")
    final = _fresh(games["final"])
    assert (final.status, final.winner_registration_id) == ("SCHEDULED", None)
    assert final.side_a_registration_id == games["one"].side_a_registration_id
    assert final.side_b_registration_id == games["two"].side_b_registration_id


def test_nobody_came_to_both_semi_finals(games, boss) -> None:  # noqa: ANN001
    _close(boss, games["one"])
    _close(boss, games["two"])
    final = _fresh(games["final"])
    assert (final.status, final.winner_side) == ("COMPLETED", "")
    assert category_podium(final.category) == []


def test_only_who_leads_closes_a_match_and_never_one_with_points(event, games, boss) -> None:  # noqa: ANN001
    scorer, person = _person("scorer@example.test", "Scorer")
    RoleAssignment.objects.create(
        member=person,
        role=Role.MATCH_SCORER,
        scope_festival_id=event.pk,
        scope_item_id=games["one"].pk,
    )
    assert code_of(_close(scorer, games["one"])) == "forbidden"
    m.Match.objects.filter(pk=games["one"].pk).update(score_payload={"sets": [{"a": 1, "b": 0}]})
    assert code_of(_close(boss, games["one"])) == "has_points"


def test_a_site_admin_puts_nobody_came_right(event, games, boss) -> None:  # noqa: ANN001
    from events.services import change_result

    _close(boss, games["one"])
    act(boss, "RESULT", games["two"], winner="A")
    me = MemberProfile.objects.get(full_name="Org")
    look = change_result.change(event, games["one"].pk, me, {"winner": "B"})
    data = {"winner": "B", "save": True, "seen": look["seen"], "id": uuid.uuid4()}
    change_result.change(event, games["one"].pk, me, data)
    final = _fresh(games["final"])
    assert (final.status, final.winner_side, final.score_payload) == ("SCHEDULED", "", {})
    assert final.side_a_registration_id == games["one"].side_b_registration_id
    assert _fresh(games["one"]).status == "COMPLETED"


def test_nobody_came_goes_through_several_rounds_and_third_place(event, boss) -> None:  # noqa: ANN001
    game = make_game(event)
    group = m.EventCategory.objects.create(module=game, name="Eight", format="KNOCKOUT")
    make_entries(group, 8)
    template = m.BracketTemplate.objects.get(is_starter=True, name="Knockout with 3rd place match")
    draws.lock_draw(draws.fill_draw(draws.start_draw(group, template, None), "seeding", None), None)

    def at(round_number: int, position: int, stage: str = "KNOCKOUT") -> m.Match:
        return m.Match.objects.get(
            category=group, round_number=round_number, bracket_position=position, stage=stage
        )

    _close(boss, at(1, 1))
    act(boss, "RESULT", at(1, 2), winner="A")
    lucky = at(1, 2).side_a_registration_id
    assert at(2, 1).winner_registration_id == lucky
    assert at(3, 1).side_a_registration_id == lucky
    act(boss, "RESULT", at(1, 3), winner="A")
    act(boss, "RESULT", at(1, 4), winner="A")
    # Only one semi-final has a loser: they are third.
    act(boss, "RESULT", at(2, 2), winner="A")
    third = at(3, 2, "THIRD")
    assert third.winner_registration_id == at(2, 2).side_b_registration_id
    # The final is played, so nothing before it is opened any more.
    act(boss, "RESULT", at(3, 1), winner="A")
    assert code_of(act(boss, "REOPEN", at(1, 1))) == "next_match_started"
    assert code_of(act(boss, "REOPEN", at(1, 2))) == "next_match_started"
    assert [p["rank"] for p in category_podium(group)] == [1, 2, 3]


def test_a_league_match_without_anybody_counts_for_nobody(event, boss) -> None:  # noqa: ANN001
    game = make_game(event)
    group = m.EventCategory.objects.create(module=game, name="League", format="ROUND_ROBIN")
    a, b = make_entries(group, 2)
    match = m.Match.objects.create(category=group, side_a_registration=a, side_b_registration=b)
    assert _close(boss, match)["status"] == "APPLIED"
    assert {row["played"] for row in compute_category_standings(group)} == {0}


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
    other = _person("org2@example.test", "Org Two", Role.ADMIN)[0]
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


def test_nobody_without_a_role_sees_or_does_anything(event, games) -> None:  # noqa: ANN001
    client, _ = _person("just@example.test", "Just")
    assert client.get("/api/v1/festivals/fair/control/").status_code == 403
    assert code_of(act(client, "START", games["one"])) == "forbidden"
    assert not m.ControlAction.objects.exists()


def test_nothing_starts_before_the_day_and_afterwards_only_results(event, games) -> None:  # noqa: ANN001
    client, _ = make_admin(event)
    event.start_date += timedelta(days=3)
    event.end_date += timedelta(days=3)
    event.save()
    assert code_of(act(client, "START", games["one"])) == "not_yet"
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


# ---- Races ------------------------------------------------------------------------------------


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


# ---- Times ------------------------------------------------------------------------------------


def test_nothing_in_control_moves_a_time(games, boss) -> None:  # noqa: ANN001
    """Matches are started and ended by hand; dinner and rain are messages (spec 060)."""
    before = _state(*games.values())
    for kind in ("SHIFT", "BREAK", "GO_ON"):
        assert code_of(act(boss, kind, minutes=10)) == "bad_action"
    assert _state(*games.values()) == before
    assert act(boss, "START", games["one"], after="EARLIER")["status"] == "APPLIED"
    assert _state(games["two"], games["final"]) == before[1:]


def test_an_old_move_of_times_stays_in_the_list_and_is_not_undone(event, games, boss) -> None:  # noqa: ANN001
    old = m.ControlAction.objects.create(
        festival=event, kind="SHIFT", data={"minutes": 10}, made_at=timezone.now(), made_by=None
    )
    assert _board(boss)["actions"][0]["kind"] == "SHIFT"
    assert code_of(undo(boss, {"entity_id": str(old.pk)})) == "bad_action"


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
    second = _person("org2@example.test", "Org Two", Role.ADMIN)[0]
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
