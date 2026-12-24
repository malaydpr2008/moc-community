"""Specs 041 and 052: courts, minutes and hours give a schedule in which nobody is needed twice."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.roles import assign_role
from accounts.tests.test_member_register import _person
from events import models as m
from events.tests.control_client import (
    act,
    code_of,
    local,
    make_admin,
    make_entries,
    make_event,
    make_game,
)

pytestmark = pytest.mark.django_db
URL = "/api/v1/festivals/fair/plan/"


@pytest.fixture
def event() -> m.Festival:
    return make_event(3)


@pytest.fixture
def owner() -> Any:
    client, person = _person("owner@example.test", "Owner")
    assign_role(person, RoleAssignment.Role.ADMIN)
    return client


def draw(module: m.ActivityModule, count: int = 4) -> tuple[m.EventCategory, list[m.Match]]:
    """First round and a final."""
    group = m.EventCategory.objects.create(module=module, name="Open", format="KNOCKOUT")
    regs = make_entries(group, count)
    final = m.Match.objects.create(category=group, round_label="Final", round_number=2)
    first = [
        m.Match.objects.create(
            category=group,
            round_label="Round 1",
            bracket_position=i,
            side_a_registration=regs[2 * i],
            side_b_registration=regs[2 * i + 1],
            next_match=final,
        )
        for i in range(count // 2)
    ]
    return group, [*first, final]


def chosen(client: Any, **games: dict) -> dict:
    """The settings as the page opens them, with changes for each game by its name."""
    page = client.get(URL).json()
    names = {g["id"]: g["name"].split()[0].lower() for g in page["games"]}
    for game in page["settings"]["games"]:
        game.update(games.get(names[game["id"]], {}))
    return page["settings"]


def test_two_courts_a_lunch_and_a_final(event, owner) -> None:  # noqa: ANN001
    _, matches = draw(make_game(event))
    want = chosen(owner, net={"count": 2, "minutes": 30, "rest": 20})
    want["days"][0]["start"] = "12:30"
    body = owner.put(URL, want, format="json").json()
    day = event.start_date
    expect = [(local(day, 12, 30), "Court 1"), (local(day, 12, 30), "Court 2")]
    expect.append((local(day, 14, 0), "Court 1"))  # 13:20 is lunch.
    for match, (at, court) in zip(matches, expect, strict=True):
        match.refresh_from_db()
        assert (match.scheduled_at, match.court_or_table) == (at, court)
    assert (body["clashes"], body["saved_clashes"], body["games"][0]["over"]) == ([], [], 0)

    public = owner.get("/api/v1/festivals/fair/schedule/").json()["tracks"]
    assert [(t["title"], t["title_hi"], len(t["blocks"])) for t in public] == [
        ("Court 1", "कोर्ट 1", 3),  # A match, lunch and the final.
        ("Court 2", "कोर्ट 2", 1),
    ]
    lane = public[0]["blocks"]
    assert lane[1]["title"] == "Lunch"
    starts = [m.Match.objects.get(pk=b["match_id"]).scheduled_at for b in lane if b["match_id"]]
    shown = [b["projected_start_at"] for b in lane if b["match_id"]]
    assert [s.isoformat() for s in starts] == [
        timezone.datetime.fromisoformat(x).astimezone(starts[0].tzinfo).isoformat() for x in shown
    ]


def test_somebody_in_two_games_is_not_called_twice(event, owner) -> None:  # noqa: ANN001
    _, net = draw(make_game(event))
    _, board = draw(make_game(event, "Board game", template_type="WIN_DRAW_LOSS"))
    m.EventRegistration.objects.filter(pk=board[0].side_a_registration_id).update(
        member=net[0].side_a_registration.member
    )
    body = owner.put(URL, chosen(owner), format="json").json()
    assert body["clashes"] == body["saved_clashes"] == []

    # The court waits a little after a match: that is rest for its players, not a longer match.
    first = min((net[0], board[0]), key=lambda x: m.Match.objects.get(pk=x.pk).scheduled_at)
    row = m.ScheduleBlock.objects.get(match=first)
    m.ScheduleBlock.objects.filter(pk=row.pk).update(duration_minutes=row.duration_minutes + 10)
    assert owner.get(URL).json()["saved_clashes"] == []

    # Somebody moves the match by hand: now the page says so, with both matches.
    net[0].refresh_from_db()
    board_track = m.ScheduleBlock.objects.get(match=board[0]).track
    m.ScheduleBlock.objects.filter(match=board[0]).update(order_index=0)
    m.ScheduleBlock.objects.filter(track=board_track).exclude(match=board[0]).update(order_index=5)
    at = net[0].scheduled_at.astimezone(local(event.start_date, 9).tzinfo).time()
    m.ScheduleTrack.objects.filter(pk=board_track.pk).update(planned_start_time=at)
    found = owner.get(URL).json()["saved_clashes"]
    assert [(c["name"], c["gap"] < 0) for c in found] == [
        (net[0].side_a_registration.member.full_name, True)
    ]
    assert {found[0]["first"]["game"], found[0]["second"]["game"]} == {"Net game", "Board game"}


def test_everybody_in_a_pair_counts(event, owner) -> None:  # noqa: ANN001
    _, net = draw(make_game(event))
    other, board = draw(make_game(event, "Board game", template_type="WIN_DRAW_LOSS"))
    both = net[0].side_a_registration.member
    team = m.Team.objects.create(name="Two", category=other)
    m.TeamMember.objects.create(team=team, member=both)
    m.TeamMember.objects.create(team=team, member=MemberProfile.objects.create(full_name="Two"))
    m.EventRegistration.objects.filter(pk=board[0].side_a_registration_id).update(
        member=None, team=team
    )
    from events.services.plan_facts import collect

    facts = {f.id: f for f in collect(event).items}
    assert both.pk in facts[str(board[0].pk)].people
    assert both.pk in facts[str(board[-1].pk)].maybe
    owner.put(URL, chosen(owner), format="json")
    assert owner.get(URL).json()["saved_clashes"] == []


def test_trying_keeps_only_the_settings(event, owner) -> None:  # noqa: ANN001
    draw(make_game(event))
    assert owner.post(URL, chosen(owner, net={"count": 4}), format="json").status_code == 200
    assert not m.ScheduleTrack.objects.exists()
    assert not m.Match.objects.filter(scheduled_at__isnull=False).exists()
    assert chosen(owner)["games"][0]["count"] == 4


def test_a_second_plan_replaces_the_first_and_leaves_hand_made_lines(event, owner) -> None:  # noqa: ANN001
    _, matches = draw(make_game(event))
    hand = m.ScheduleTrack.objects.create(festival=event, title="Prizes", day_number=2)
    m.ScheduleBlock.objects.create(track=hand, title="Prizes for all")
    m.ScheduleBlock.objects.create(track=hand, match=matches[0], order_index=1)
    owner.put(URL, chosen(owner), format="json")
    owner.put(URL, chosen(owner, net={"count": 2}), format="json")
    assert list(hand.blocks.values_list("title", flat=True)) == ["Prizes for all"]
    assert m.ScheduleTrack.objects.filter(from_plan=True).count() == 2
    assert m.ScheduleBlock.objects.filter(match__isnull=False).count() == 3
    assert chosen(owner)["games"][0]["count"] == 2  # Kept for the next time.


def test_what_does_not_fit_and_what_has_no_draw_yet(event, owner) -> None:  # noqa: ANN001
    group = m.EventCategory.objects.create(module=make_game(event), name="Open", format="KNOCKOUT")
    make_entries(group, 9)
    want = chosen(owner, net={"minutes": 60, "days": [1]})
    want["days"][0] = {"start": "09:00", "end": "15:00"}
    body = owner.post(URL, want, format="json").json()
    game = body["games"][0]
    assert (game["items"], game["guessed"], game["late"], game["over"]) == (8, 8, 3, 180)
    assert body["can_save"] is False
    assert owner.put(URL, want, format="json").json()["code"] == "nothing_to_plan"


def test_races_and_the_stage_have_their_time_too(event, owner) -> None:  # noqa: ANN001
    race = m.EventCategory.objects.create(
        module=make_game(event, "Race", template_type="GENERIC_SCORE"),
        name="Women",
        format="DIRECT_PODIUM",
    )
    runners = make_entries(race, 3)
    song = m.EventCategory.objects.create(
        module=make_game(event, "Songs", template_type="JUDGE_RUBRIC"), name="Solo"
    )
    singers = make_entries(song, 2)
    m.EventRegistration.objects.filter(pk=singers[0].pk).update(member=runners[0].member)
    for n, reg in enumerate(singers, 1):
        m.PerformanceEntry.objects.create(
            category=song, registration=reg, order_number=n, title_or_topic="Song"
        )
    body = owner.put(URL, chosen(owner), format="json").json()
    assert body["saved_clashes"] == []
    assert m.ScheduleBlock.objects.filter(performance__isnull=False).count() == 0
    for group in (race, song):  # One time for the whole programme: nobody has an order.
        assert m.ScheduleBlock.objects.filter(category=group).count() == 1


def test_two_games_can_share_one_ground(event, owner) -> None:  # noqa: ANN001
    one, two = make_game(event), make_game(event, "Board game")
    draw(one), draw(two)
    want = chosen(owner, board={"same_as": str(one.pk)})
    owner.put(URL, want, format="json")
    track = m.ScheduleTrack.objects.get()
    assert (track.activity_module_id, track.blocks.filter(match__isnull=False).count()) == (None, 6)


def test_no_new_plan_once_the_event_runs(owner) -> None:  # noqa: ANN001
    event = make_event(0)
    _, matches = draw(make_game(event))
    want = chosen(owner)
    boss, _ = make_admin(event)
    assert code_of(act(boss, "START", matches[0])) == "APPLIED"
    answer = owner.put(URL, want, format="json")
    assert (answer.status_code, answer.json()["code"]) == (409, "already_begun")
    assert owner.get(URL).json()["begun"] is True


def test_only_organizers_plan_and_nothing_private_is_said(event, owner) -> None:  # noqa: ANN001
    _, matches = draw(make_game(event))
    boss, _ = make_admin(event)
    guest, _ = _person("guest@example.test", "Guest")
    want = chosen(owner)
    for client in (boss, guest):
        assert client.get(URL).status_code == 403
        assert client.put(URL, want, format="json").status_code == 403
    phone = matches[0].side_a_registration.member.phone
    assert phone and phone not in owner.get(URL).content.decode()


def test_bad_settings(event, owner) -> None:  # noqa: ANN001
    one = make_game(event)
    draw(one)
    assert owner.post(URL, chosen(owner, net={"days": [3]}), format="json").status_code == 400
    same = chosen(owner, net={"same_as": str(one.pk)})
    assert owner.post(URL, same, format="json").json()["code"] == "bad_place"
    m.Festival.objects.update(start_date=None, end_date=None)
    assert owner.get(URL).json()["code"] == "event_needs_date"


def test_the_number_of_questions_does_not_grow(event, owner, django_assert_max_num_queries) -> None:  # noqa: ANN001
    draw(make_game(event), 32)
    owner.put(URL, chosen(owner), format="json")
    with django_assert_max_num_queries(60):
        assert owner.get(URL).status_code == 200


def test_the_day_moves_on_from_the_plan(owner) -> None:  # noqa: ANN001
    """Control shows the courts of the plan."""
    event = make_event(0)
    draw(make_game(event))
    owner.put(URL, chosen(owner, net={"count": 2}), format="json")
    boss, _ = make_admin(event)
    names = {
        (p["name"], p["name_hi"])
        for p in boss.get("/api/v1/festivals/fair/control/").json()["places"]
    }
    assert names == {("Court 1", "कोर्ट 1"), ("Court 2", "कोर्ट 2")}
    assert timedelta(0) < m.Match.objects.get(round_label="Final").scheduled_at - local(
        event.start_date, 9
    )
