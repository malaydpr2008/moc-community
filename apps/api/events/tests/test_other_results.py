"""Spec 055 FR-007: two different results of one match. The first stays, both are shown."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from django.utils import timezone

from accounts.models import RoleAssignment
from events import models as m
from events.services import clean_up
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
from events.tests.test_scoring_jobs import give, volunteer

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role
BOARD = "/api/v1/festivals/fair/control/"


@pytest.fixture
def event() -> m.Festival:
    return make_event(0)


@pytest.fixture
def games(event: m.Festival) -> dict[str, m.Match]:
    return make_knockout(make_game(event))


@pytest.fixture
def boss(event: m.Festival) -> Any:
    return make_admin(event)


def results(client: Any) -> list[dict[str, Any]]:
    found = [n for n in client.get(BOARD).json()["needs"] if n["kind"] == "RESULTS"]
    assert len(found) <= 1
    return found[0]["results"] if found else []


def sets(a: int, b: int) -> dict[str, Any]:
    return {"sets": [{"a": a, "b": b}, {"a": a, "b": b}]}


def send(client: Any, match: m.Match, winner: str, points: tuple[int, int], base: int) -> str:
    """A whole match that a phone counted without internet."""
    mutation = {
        "mutation_id": str(uuid.uuid4()),
        "entity_type": "Match",
        "entity_id": str(match.pk),
        "operation": "UPSERT",
        "base_version": base,
        "payload": {
            "status": "COMPLETED",
            "winner_side": winner,
            "score_payload": sets(*points),
        },
        "field_timestamps": {"status": timezone.now().isoformat()},
    }
    res = client.post("/api/v1/sync/push/", {"mutations": [mutation]}, format="json")
    return code_of(res.json()["results"][0])


def scorer(event: m.Festival, name: str) -> Any:
    """Had the first match at the moment of the tap. The match moved from one to the other while
    a phone was without internet, so both taps count."""
    client, person = volunteer(event, name)
    match = m.Match.objects.get(
        category__module__festival=event, bracket_position=1, round_number=1
    )
    RoleAssignment.objects.create(
        member=person,
        role=Role.MATCH_SCORER,
        scope_festival_id=event.pk,
        scope_item_id=match.pk,
        ends_at=timezone.now() + timedelta(hours=1),
    )
    return client, person


def test_the_first_stays_and_the_admin_takes_the_other(event, games, boss) -> None:  # noqa: ANN001
    ravi, _ = scorer(event, "Ravi")
    sita, _ = scorer(event, "Sita")
    assert code_of(act(ravi, "RESULT", games["one"], **won("A"))) == "APPLIED"
    assert code_of(act(sita, "RESULT", games["one"], **won("B"))) == "other_result"
    match = games["one"]
    match.refresh_from_db()
    assert match.winner_side == "A"
    first, other = results(boss[0])
    assert (first["id"], first["winner"], first["who"]) == (None, "A", "Ravi")
    assert (other["winner"], other["who"]) == ("B", "Sita")
    assert other["winner_name"] == match.side_b_name
    # Volunteers see no such card, and cannot decide.
    assert results(ravi) == [] and results(sita) == []
    assert code_of(act(sita, "RESULT", match, other=other["id"])) == "forbidden"

    done = act(boss[0], "RESULT", match, other=other["id"])
    assert code_of(done) == "APPLIED"
    match.refresh_from_db()
    games["final"].refresh_from_db()
    assert (match.winner_side, match.status) == ("B", "COMPLETED")
    assert games["final"].side_a_registration_id == match.side_b_registration_id
    assert results(boss[0]) == []
    # Undo brings the first one back, and the question too.
    assert code_of(undo(boss[0], done)) == "APPLIED"
    match.refresh_from_db()
    assert match.winner_side == "A" and len(results(boss[0])) == 2


def test_keeping_the_first_ends_the_question(event, games, boss) -> None:  # noqa: ANN001
    other_admin, _ = make_admin(event, "Om")
    ravi, _ = scorer(event, "Ravi")
    sita, _ = scorer(event, "Sita")
    act(ravi, "RESULT", games["one"], **won("A"))
    act(sita, "RESULT", games["one"], **won("B"))
    pk = results(boss[0])[1]["id"]
    done = act(boss[0], "RESULT", games["one"], other=pk, keep=True)
    assert code_of(done) == "APPLIED" and results(boss[0]) == []
    # The other admin still has the card open.
    assert code_of(act(other_admin, "RESULT", games["one"], other=pk)) == "changed_since"
    games["one"].refresh_from_db()
    assert games["one"].winner_side == "A"
    assert m.OtherResult.objects.count() == 1  # Kept, though it is settled.
    undo(boss[0], done)
    assert len(results(boss[0])) == 2


def test_the_same_winner_is_no_question(event, games, boss) -> None:  # noqa: ANN001
    ravi, _ = scorer(event, "Ravi")
    sita, _ = scorer(event, "Sita")
    act(ravi, "RESULT", games["one"], **won("A"))
    assert code_of(act(sita, "RESULT", games["one"], **won("A"))) == "APPLIED"
    assert code_of(act(sita, "NOT_HERE", games["one"], side="B")) == "already_done"
    assert results(boss[0]) == []
    assert code_of(act(sita, "NOT_HERE", games["one"], side="A")) == "other_result"
    assert results(boss[0])[1]["walkover"] is True


def test_points_from_a_phone_that_was_offline_do_not_replace_the_result(  # noqa: ANN201
    event,  # noqa: ANN001
    games,  # noqa: ANN001
    boss,  # noqa: ANN001
):
    match = games["one"]
    phone, ravi = volunteer(event, "Ravi")
    give(boss[0], match, ravi)
    assert code_of(act(phone, "START", match)) == "APPLIED"
    match.refresh_from_db()
    base = match.version
    # Without a signal Ravi scores on. Meanwhile an admin enters who won.
    act(boss[0], "RESULT", match, winner="A")
    RoleAssignment.everything.filter(member=ravi, role=Role.MATCH_SCORER).update(ends_at=None)
    assert send(phone, match, "B", (15, 21), base) == "other_result"
    match.refresh_from_db()
    assert match.winner_side == "A"
    first, other = results(boss[0])
    assert (first["who"], first["score"]) == ("Kavya", "")
    assert (other["who"], other["winner"]) == ("Ravi", "B") and "15" in other["score"]
    act(boss[0], "RESULT", match, other=other["id"])
    match.refresh_from_db()
    assert match.winner_side == "B" and match.score_payload["sets"][0]["b"] == 21


def test_a_result_after_a_takeover_is_not_counted_but_kept(event, games, boss) -> None:  # noqa: ANN001
    match = games["one"]
    phone, ravi = volunteer(event, "Ravi")
    give(boss[0], match, ravi)
    act(phone, "START", match)
    match.refresh_from_db()
    give(boss[0], match, instead_of=str(ravi.pk))
    assert send(phone, match, "B", (15, 21), match.version) == "not_your_match"
    assert results(boss[0]) == []  # The match is not over yet, so there is nothing to compare.
    act(boss[0], "RESULT", match, winner="A")
    assert [r["winner"] for r in results(boss[0])] == ["A", "B"]


def test_two_admins_who_did_not_know_of_each_other(event, games, boss) -> None:  # noqa: ANN001
    other, _ = make_admin(event, "Om")
    match = games["one"]
    assert code_of(act(boss[0], "RESULT", match, winner="A", open=True)) == "APPLIED"
    late = act(other, "RESULT", match, winner="B", open=True)
    assert code_of(late) == "other_result"
    match.refresh_from_db()
    assert match.winner_side == "A"
    assert [r["winner"] for r in results(boss[0])] == ["A", "B"]
    # Nor does "did not come" replace a result, and an admin who saw the first can put it right.
    assert code_of(act(other, "NOT_HERE", match, side="A", open=True)) == "other_result"
    assert code_of(act(other, "RESULT", match, winner="B")) == "APPLIED"
    assert results(boss[0]) == []


def test_the_own_result_put_right_is_no_question(event, games, boss) -> None:  # noqa: ANN001
    match = games["one"]
    phone, _ = scorer(event, "Sam")
    act(phone, "START", match)
    match.refresh_from_db()
    base = match.version
    assert send(phone, match, "A", (21, 15), base) == "APPLIED"
    # Both waited on the phone, so the second does not know the first either.
    assert send(phone, match, "B", (15, 21), base) != "other_result"
    match.refresh_from_db()
    assert match.winner_side == "B" and results(boss[0]) == []
    assert not m.OtherResult.objects.exists()


def test_one_card_for_many_and_it_goes_with_the_event(event, games, boss) -> None:  # noqa: ANN001
    for n, winner in enumerate("ABB"):
        phone, _ = scorer(event, f"Person{n}")
        made = timezone.now() + timedelta(seconds=0)
        act(phone, "RESULT", games["one"], at=made, **won(winner))
        act(phone, "RESULT", games["one"], at=made, **won(winner))
    assert [r["winner"] for r in results(boss[0])] == ["A", "B", "B"]
    clean_up.remove_event(event)
    assert not m.OtherResult.objects.exists()
