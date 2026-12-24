"""Spec 063: a site admin puts a result right, also when later matches have begun."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.core.cache import cache

from accounts.models import MemberProfile, RoleAssignment, VolunteerWork
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events import models as m
from events.services import draws, winners
from events.tests.control_client import act, code_of, make_admin, make_event, make_game, won

pytestmark = pytest.mark.django_db
Status = m.Match.Status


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


def _entries(group: m.EventCategory, count: int) -> list[m.EventRegistration]:
    names = ["Asha", "Bala", "Chetan", "Devi", "Esha", "Farid", "Gita", "Hari"]
    return [
        m.EventRegistration.objects.create(
            category=group,
            member=MemberProfile.objects.create(full_name=names[n], phone=f"+9198700000{n:02d}"),
        )
        for n in range(count)
    ]


def _drawn(module: m.ActivityModule, structure: dict, kind: str, count: int) -> m.EventCategory:
    group = m.EventCategory.objects.create(module=module, name="Open")
    entries = _entries(group, count)
    template = m.BracketTemplate.objects.create(name="Shape", kind=kind, structure=structure)
    draw = draws.start_draw(group, template, None)
    draw.slots = [str(e.pk) for e in entries]
    draw.save()
    draws.lock_draw(draw, None)
    return m.EventCategory.objects.get(pk=group.pk)


@pytest.fixture
def cup(event) -> m.EventCategory:  # noqa: ANN001
    """Eight entries: quarter-finals, semi-finals, a final and a match for third place."""
    return _drawn(make_game(event), {"third_place": True}, "KNOCKOUT", 8)


def _match(group: m.EventCategory, round_number: int, place: int, stage: str = "") -> m.Match:
    rows = group.matches.filter(round_number=round_number, bracket_position=place)
    return group.matches.get(stage="THIRD") if stage else rows.exclude(stage__in=("THIRD",)).get()


def ask(client: Any, match: m.Match, winner: str, **more: Any) -> Any:
    return client.post(
        f"/api/v1/festivals/fair/control/matches/{match.pk}/change/",
        {"winner": winner, **more},
        format="json",
    )


def save(client: Any, match: m.Match, winner: str, **more: Any) -> Any:
    look = ask(client, match, winner, **more)
    assert look.status_code == 200, look.content
    more = {"id": str(uuid.uuid4()), "seen": look.json()["seen"], **more}
    return ask(client, match, winner, save=True, **more)


def names(match: m.Match) -> tuple[str, str]:
    match = m.Match.objects.get(pk=match.pk)
    return match.side_a_name, match.side_b_name


def _play(boss: Any, group: m.EventCategory, *rounds: int) -> None:
    for n in rounds:
        for match in group.matches.filter(round_number=n).exclude(stage="THIRD"):
            assert code_of(act(boss, "RESULT", match, **won("A"))) == "APPLIED"


def test_before_the_next_match_begins_the_right_name_goes_on(cup, boss) -> None:  # noqa: ANN001
    first = _match(cup, 1, 1)
    act(boss, "RESULT", first, winner="A")
    look = ask(boss, first, "B").json()
    assert (look["saved"], look["asks"]) == (False, False)
    assert [(r["side_a"], r["after"]["side_a"], r["again"]) for r in look["later"]] == [
        ("Asha", "Bala", False)
    ]
    assert names(_match(cup, 2, 1))[0] == "Asha"  # Only a look: nothing changed.
    assert save(boss, first, "B", note="Wrong button").json()["saved"] is True
    assert names(_match(cup, 2, 1))[0] == "Bala"
    first.refresh_from_db()
    assert (first.winner_side, first.score_payload["summary"]) == ("B", "Bala won")


def test_only_the_name_was_wrong_up_to_the_final(cup, boss) -> None:  # noqa: ANN001
    _play(boss, cup, 1, 2, 3)
    act(boss, "RESULT", _match(cup, 3, 2, "THIRD"), **won("A"))
    first, semi, final = _match(cup, 1, 1), _match(cup, 2, 1), _match(cup, 3, 1)
    look = ask(boss, first, "B").json()
    assert (look["asks"], look["may_rename"]) == (True, True)
    refused = save(boss, first, "B")
    assert (refused.status_code, refused.json()["code"]) == (409, "say_what_happened")
    assert names(semi)[0] == "Asha"

    assert save(boss, first, "B", later="NAME").status_code == 200
    assert names(semi)[0] == names(final)[0] == "Bala"
    final.refresh_from_db()
    assert final.status == Status.COMPLETED
    assert final.score_payload["sets"]  # The score stays.
    assert final.winner_registration.display_name == "Bala"
    cup.refresh_from_db()
    assert winners.category_podium(cup)[0]["name"] == "Bala"


def test_a_semi_final_changes_the_final_and_the_third_place(cup, boss) -> None:  # noqa: ANN001
    _play(boss, cup, 1, 2, 3)
    third = _match(cup, 3, 2, "THIRD")
    act(boss, "RESULT", third, **won("A"))
    semi, final = _match(cup, 2, 1), _match(cup, 3, 1)
    winner, loser = names(semi)
    assert (names(final)[0], names(third)[0]) == (winner, loser)
    assert save(boss, semi, "B", later="NAME").status_code == 200
    assert (names(final)[0], names(third)[0]) == (loser, winner)
    third.refresh_from_db()
    assert third.winner_registration.display_name == winner


def test_played_again_takes_back_all_that_came_from_it(event, cup, boss) -> None:  # noqa: ANN001
    _play(boss, cup, 1, 2, 3)
    first, semi, final = _match(cup, 1, 1), _match(cup, 2, 1), _match(cup, 3, 1)
    third = _match(cup, 3, 2, "THIRD")
    act(boss, "RESULT", third, **won("A"))
    track = m.ScheduleTrack.objects.create(festival=event, title="Court", day_number=1)
    block = m.ScheduleBlock.objects.create(track=track, match=semi, state="COMPLETED")
    points = VolunteerWork.objects.filter(undone=False).count()
    m.EventCategory.objects.filter(pk=cup.pk).update(winners_published=True)

    look = ask(boss, first, "B").json()
    assert {r["id"] for r in look["later"] if r["again"]} == {
        str(x.pk) for x in (semi, final, third)
    }
    assert save(boss, first, "B", later="AGAIN").status_code == 200
    for match in (semi, final, third):
        match.refresh_from_db()
        assert (match.status, match.winner_side, match.score_payload) == ("SCHEDULED", "", {})
        assert match.steps.filter(kind="REOPEN", note="AGAIN").count() == 1
    assert names(semi) == ("Bala", "Chetan")
    assert names(final) == ("TBD", "Esha")
    assert third.side_a_registration_id is None
    block.refresh_from_db()
    cup.refresh_from_db()
    assert (block.state, cup.winners_published) == ("QUEUED", False)
    # What volunteers did stays counted.
    assert VolunteerWork.objects.filter(undone=False).count() == points
    # And it goes on as usual.
    assert code_of(act(boss, "START", semi)) == "APPLIED"
    assert code_of(act(boss, "RESULT", semi, **won("A"))) == "APPLIED"
    assert names(final)[0] == "Bala"


def test_only_the_score_touches_no_other_match(cup, boss) -> None:  # noqa: ANN001
    _play(boss, cup, 1, 2)
    first = _match(cup, 1, 1)
    before = _match(cup, 2, 1).version
    sets = {"sets": [{"a": 21, "b": 3}, {"a": 21, "b": 4}]}
    assert save(boss, first, "A", score=sets).status_code == 200
    first.refresh_from_db()
    assert first.score_payload["sets"][0]["b"] == 3
    assert _match(cup, 2, 1).version == before
    wrong = ask(boss, first, "B", score=sets)
    assert wrong.json()["code"] == "score_other_winner"
    assert ask(boss, first, "A").json()["code"] == "nothing_new"
    assert ask(boss, first, "").json()["code"] == "who_goes_on"


def test_only_site_admins(event, cup, boss) -> None:  # noqa: ANN001
    _play(boss, cup, 1)
    first = _match(cup, 1, 1)
    helper = make_admin(event)[0]
    visitor = _person("m@example.test", "Meera")[0]
    for client in (helper, visitor):
        assert ask(client, first, "B").status_code == 403
    # Event admins still correct a result while the next match waits, and then no more.
    assert code_of(act(helper, "RESULT", first, **won("B"))) == "APPLIED"
    act(boss, "START", _match(cup, 2, 1))
    assert code_of(act(helper, "RESULT", first, **won("A"))) == "next_match_started"
    assert ask(helper, first, "A", save=True, seen="x", id=str(uuid.uuid4())).status_code == 403


def test_a_change_meanwhile_and_the_same_tap_twice(cup, boss) -> None:  # noqa: ANN001
    _play(boss, cup, 1)
    first = _match(cup, 1, 1)
    seen = ask(boss, first, "B").json()["seen"]
    act(boss, "START", _match(cup, 2, 1))
    tap = {"save": True, "id": str(uuid.uuid4()), "later": "NAME"}
    assert ask(boss, first, "B", seen=seen, **tap).json()["code"] == "changed_since"
    seen = ask(boss, first, "B").json()["seen"]
    for _ in range(2):
        assert ask(boss, first, "B", seen=seen, **tap).json()["saved"] is True
    assert m.ControlAction.objects.filter(kind="CHANGE").count() == 1
    # Nobody takes such a change back with "Undo", or makes one through the old way.
    assert code_of(act(boss, "CHANGE", first, winner="A")) != "APPLIED"
    assert ask(boss, _match(cup, 3, 1), "A").json()["code"] == "not_over"


def test_the_history_keeps_the_old_result(cup, boss) -> None:  # noqa: ANN001
    _play(boss, cup, 1, 2)
    first = _match(cup, 1, 1)
    save(boss, first, "B", later="NAME", note="Sides were mixed up")
    row = HistoryEntry.objects.get(action="match.result_changed")
    assert row.changes["winner"] == ["A", "B"]
    assert row.changes["reason"] == "Sides were mixed up"
    assert row.changes["names_changed"] == 2
    kept = m.ControlAction.objects.get(kind="CHANGE").changes
    old = next(c for c in kept if c["pk"] == str(first.pk))["fields"]["score_payload"][0]
    assert len(old["sets"]) == 2


def test_a_card_with_the_wrong_players_is_not_renamed(event, boss) -> None:  # noqa: ANN001
    cup = _drawn(make_game(event), {}, "KNOCKOUT", 4)
    _play(boss, cup, 1, 2)
    final, semi = _match(cup, 2, 1), _match(cup, 1, 1)
    m.MatchLineup.objects.create(match=final, side="A", players=[])
    look = ask(boss, semi, "B").json()
    assert (look["asks"], look["may_rename"]) == (True, False)
    assert ask(boss, semi, "B", later="NAME").json()["code"] == "card_names_players"
    assert save(boss, semi, "B", later="AGAIN").status_code == 200
    assert not final.lineups.exists()


def test_a_group_match_changes_who_goes_on(event, boss) -> None:  # noqa: ANN001
    shape = {"groups": 2, "advance": 2, "crossover": [["A1", "B2"], ["B1", "A2"]]}
    cup = _drawn(make_game(event), shape, "GROUPS_KNOCKOUT", 6)
    group = cup.matches.filter(stage="GROUP")
    strong = {"Asha": 3, "Bala": 2, "Chetan": 1, "Devi": 3, "Esha": 2, "Farid": 1}
    for match in group:
        side = "A" if strong[match.side_a_name] > strong[match.side_b_name] else "B"
        assert code_of(act(boss, "RESULT", match, **won(side))) == "APPLIED"
    draws.advance_groups(m.Draw.objects.get(category=cup), None)
    semi = cup.matches.get(stage="KNOCKOUT", round_number=1, bracket_position=1)
    other = cup.matches.get(stage="KNOCKOUT", round_number=1, bracket_position=2)
    assert (names(semi), names(other)) == (("Asha", "Esha"), ("Devi", "Bala"))
    act(boss, "START", semi)
    # Bala beat Asha: they change places in the table.
    match = next(x for x in group if set(names(x)) == {"Asha", "Bala"})
    right = "A" if names(match)[0] == "Bala" else "B"
    assert ask(boss, match, right).json()["asks"] is True
    assert save(boss, match, right, later="NAME").status_code == 200
    assert (names(semi), names(other)) == (("Bala", "Esha"), ("Devi", "Asha"))
    semi.refresh_from_db()
    assert semi.status == Status.IN_PROGRESS
