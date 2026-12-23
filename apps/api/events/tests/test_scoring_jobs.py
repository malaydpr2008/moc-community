"""Spec 055: one match has one scorer, whatever two admins or two phones do at the same time."""

from __future__ import annotations

import threading
from datetime import timedelta
from typing import Any

import pytest
from django.db import connection, connections
from django.utils import timezone

from accounts.models import RoleAssignment
from accounts.tests.test_member_register import _person
from events import models as m
from events.services import scoring_jobs
from events.services.needs import needs_of
from events.tests.control_client import (
    act,
    code_of,
    make_admin,
    make_event,
    make_game,
    make_knockout,
    undo,
)

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role
BASE = "/api/v1/festivals/fair/scoring/"
WIN = {"winner": "A", "score_a": 2, "score_b": 1}


def volunteer(event: m.Festival, name: str, tasks: tuple[str, ...] = ("SCORER",)) -> Any:
    client, person = _person(f"{name.lower()}@example.test", name)
    m.VolunteerRequest.objects.create(
        festival=event,
        member=person,
        tasks=list(tasks),
        approved_tasks=list(tasks),
        status="APPROVED",
        asked_at=timezone.now(),
    )
    return client, person


@pytest.fixture
def event() -> m.Festival:
    return make_event(0)


@pytest.fixture
def games(event: m.Festival) -> dict[str, m.Match]:
    return make_knockout(make_game(event))


@pytest.fixture
def boss(event: m.Festival) -> Any:
    return make_admin(event)


def give(client: Any, match: Any, person: Any = None, **more: Any) -> Any:
    body = {"member_id": str(person.pk) if person else None, **more}
    return client.post(f"{BASE}{match.pk}/", body, format="json")


def open_jobs(match: Any) -> list[RoleAssignment]:
    return list(RoleAssignment.everything.filter(scope_item_id=match.pk, ends_at__isnull=True))


def test_the_second_admin_reads_who_has_the_match(event, games, boss) -> None:  # noqa: ANN001
    other, _ = make_admin(event, "Om")
    _, ravi = volunteer(event, "Ravi")
    _, sita = volunteer(event, "Sita")
    assert give(boss[0], games["one"], ravi).status_code == 200
    late = give(other, games["one"], sita)
    body = late.json()
    assert (late.status_code, body["code"]) == (409, "already_given")
    assert (body["holder"]["name"], body["given_by"]["name"]) == ("Ravi", "Kavya")
    assert body["given_at"] and body["next_item"] == str(games["two"].pk)
    # The same person again is no clash: the answer got lost on the way.
    assert give(other, games["one"], ravi).status_code == 200
    assert [r.member_id for r in open_jobs(games["one"])] == [ravi.pk]


def test_moving_needs_the_person_the_admin_saw(event, games, boss) -> None:  # noqa: ANN001
    other, _ = make_admin(event, "Om")
    _, ravi = volunteer(event, "Ravi")
    _, sita = volunteer(event, "Sita")
    _, nila = volunteer(event, "Nila")
    give(boss[0], games["one"], ravi)
    assert give(other, games["one"], sita, instead_of=str(ravi.pk)).status_code == 200
    stale = give(boss[0], games["one"], nila, instead_of=str(ravi.pk))
    assert (stale.status_code, stale.json()["code"]) == (409, "changed")
    assert stale.json()["holder"]["name"] == "Sita"
    back = boss[0].post(
        f"{BASE}{games['one'].pk}/take-back/", {"member_id": str(ravi.pk)}, format="json"
    )
    assert back.json()["code"] == "changed"
    assert [r.member_id for r in open_jobs(games["one"])] == [sita.pk]


def test_an_admin_takes_over_a_silent_match(event, games, boss) -> None:  # noqa: ANN001
    phone, ravi = volunteer(event, "Ravi")
    give(boss[0], games["one"], ravi)
    before = timezone.now()
    assert code_of(act(phone, "START", games["one"])) == "APPLIED"
    assert give(boss[0], games["one"], instead_of=str(ravi.pk)).status_code == 200
    assert [r.member_id for r in open_jobs(games["one"])] == [boss[1].pk]
    assert code_of(act(phone, "RESULT", games["one"], **WIN)) == "not_your_match"
    assert phone.get(BASE).json()["mine"] == []
    assert code_of(act(boss[0], "RESULT", games["one"], **WIN)) == "APPLIED"
    games["one"].refresh_from_db()
    assert games["one"].status == "COMPLETED" and before < timezone.now()


def test_what_was_counted_before_the_takeover_still_arrives(event, games, boss) -> None:  # noqa: ANN001
    phone, ravi = volunteer(event, "Ravi")
    give(boss[0], games["one"], ravi)
    made = timezone.now()
    give(boss[0], games["one"], instead_of=str(ravi.pk))
    assert code_of(act(phone, "START", games["one"], at=made)) == "APPLIED"


def test_the_result_ends_the_job_and_undo_brings_it_back(event, games, boss) -> None:  # noqa: ANN001
    phone, ravi = volunteer(event, "Ravi")
    give(boss[0], games["one"], ravi)
    assert code_of(act(phone, "RESULT", games["two"], **WIN)) == "forbidden"
    assert code_of(act(phone, "START", games["one"])) == "APPLIED"
    done = act(phone, "RESULT", games["one"], **WIN)
    assert code_of(done) == "APPLIED"
    assert open_jobs(games["one"]) == []
    # The page stays, for Undo and a thank you, but there is nothing in it to change.
    after = phone.get("/api/v1/festivals/fair/control/").json()
    assert after["places"] == [] and after["needs"] == []
    assert code_of(undo(phone, done)) == "APPLIED"
    assert [r.member_id for r in open_jobs(games["one"])] == [ravi.pk]
    # A result by an admin ends it too.
    act(boss[0], "RESULT", games["one"], **WIN)
    assert open_jobs(games["one"]) == []
    late = give(boss[0], games["one"], ravi)
    assert late.json()["code"] == "already_done"


def test_a_scorer_of_one_match_sees_and_changes_only_that(event, games, boss) -> None:  # noqa: ANN001
    phone, ravi = volunteer(event, "Ravi")
    assert phone.get("/api/v1/festivals/fair/control/").status_code == 403
    give(boss[0], games["one"], ravi)
    board = phone.get("/api/v1/festivals/fair/control/").json()
    assert [i["id"] for p in board["places"] for i in p["items"]] == [str(games["one"].pk)]
    assert board["rights"]["people"] is False and board["rights"]["times"] is False
    assert all(i["scorer"] is None for p in board["places"] for i in p["items"])
    assert all(i["may_count"] for p in board["places"] for i in p["items"])
    for kind in ("SHIFT", "BREAK", "PUBLISH"):
        assert code_of(act(phone, kind, minutes=10)) != "APPLIED"
    mutation = {
        "mutation_id": "11111111-1111-4111-8111-111111111111",
        "entity_type": "Match",
        "entity_id": str(games["one"].pk),
        "operation": "UPSERT",
        "base_version": games["one"].version,
        "payload": {"court_or_table": "Elsewhere"},
        "field_timestamps": {"court_or_table": timezone.now().isoformat()},
    }
    res = phone.post("/api/v1/sync/push/", {"mutations": [mutation]}, format="json")
    assert code_of(res.json()["results"][0]) == "not_your_match"


def test_only_admins_give_and_only_to_approved_scorers(event, games, boss) -> None:  # noqa: ANN001
    phone, ravi = volunteer(event, "Ravi")
    _, writer = volunteer(event, "Writer", ("MEDIA",))
    assert give(phone, games["one"], ravi).status_code == 403
    assert phone.get(f"{BASE}{games['one'].pk}/").status_code == 403
    assert give(boss[0], games["one"], writer).json()["code"] == "not_a_scorer"
    assert not RoleAssignment.everything.filter(role=Role.MATCH_SCORER).exists()


def test_nobody_gets_two_places_at_once_by_accident(event, games, boss) -> None:  # noqa: ANN001
    _, ravi = volunteer(event, "Ravi")
    give(boss[0], games["one"], ravi)
    twice = give(boss[0], games["two"], ravi)
    assert (twice.status_code, twice.json()["code"]) == (409, "busy_then")
    assert give(boss[0], games["two"], ravi, sure=True).status_code == 200
    _, sita = volunteer(event, "Sita")
    m.EventRegistration.objects.filter(pk=games["one"].side_a_registration_id).update(member=sita)
    plays = give(boss[0], games["one"], sita, instead_of=str(ravi.pk))
    assert plays.json()["code"] == "plays_then"
    assert [r.member_id for r in open_jobs(games["one"])] == [ravi.pk]


def test_the_next_matches_here_go_to_the_same_person(event, games, boss) -> None:  # noqa: ANN001
    _, ravi = volunteer(event, "Ravi")
    _, sita = volunteer(event, "Sita")
    m.Match.objects.filter(pk=games["two"].pk).update(
        court_or_table="Court 1", scheduled_at=games["one"].scheduled_at + timedelta(hours=1)
    )
    res = give(boss[0], games["one"], ravi, also_next=True)
    assert res.json()["item_ids"] == [str(games["one"].pk), str(games["two"].pk)]
    give(boss[0], games["two"], sita, instead_of=str(ravi.pk))
    # One that somebody else has is left alone.
    give(boss[0], games["one"], sita, instead_of=str(ravi.pk))
    give(boss[0], games["one"], ravi, instead_of=str(sita.pk), also_next=True)
    assert [r.member_id for r in open_jobs(games["two"])] == [sita.pk]


def test_two_people_ask_and_the_admins_get_one_question(event, games, boss) -> None:  # noqa: ANN001
    one, ravi = volunteer(event, "Ravi")
    two, sita = volunteer(event, "Sita")
    match = games["one"]
    ask = f"{BASE}{match.pk}/ask/"
    assert one.post(ask, {"wants": True}, format="json").status_code == 200
    seen = {r["id"]: r for r in two.get(BASE).json()["free"]}[str(match.pk)]
    assert seen["asked_by_others"] and not seen["asked_by_me"]
    assert "Ravi" not in two.get(BASE).content.decode()
    two.post(ask, {"wants": True}, format="json")
    two.post(ask, {"wants": True}, format="json")
    # It is a number on the button "Scorers", and no card between the important things.
    board = boss[0].get("/api/v1/festivals/fair/control/").json()
    assert board["scoring"] == {"waiting": 2, "no_match": 0}
    assert str(match.pk) not in [n["item_id"] for n in needs_of(event, timezone.now())]
    late = needs_of(event, match.scheduled_at + timedelta(minutes=20))
    assert [n["kind"] for n in late if n["item_id"] == str(match.pk)] == ["LATE"]
    people = boss[0].get(f"{BASE}{match.pk}/").json()["people"]
    assert [(p["name"], p["asked"]) for p in people] == [("Ravi", True), ("Sita", True)]
    give(boss[0], match, ravi)
    board = boss[0].get("/api/v1/festivals/fair/control/").json()
    assert board["scoring"]["waiting"] == 0
    page = two.get(BASE).json()
    assert page["somebody_else"] and str(match.pk) not in [r["id"] for r in page["free"]]
    # Ravi cannot come: Sita asked before, so she stands first.
    assert one.post(f"{BASE}{match.pk}/give-up/").status_code == 200
    assert boss[0].get(f"{BASE}{match.pk}/").json()["people"][0]["name"] == "Sita"


def test_giving_the_match_is_the_only_approval(event, games, boss) -> None:  # noqa: ANN001
    phone, ravi = volunteer(event, "Ravi", ("SCORER", "MEDIA"))
    row = m.VolunteerRequest.objects.get(member=ravi)
    row.status, row.approved_tasks = "WAITING", []
    row.save()
    control = "/api/v1/festivals/fair/control/"
    assert boss[0].get(control).json()["scoring"] == {"waiting": 1, "no_match": 1}
    page = phone.post(f"{BASE}{games['one'].pk}/ask/", {}, format="json").json()
    assert page["approved"] and page["mine"] == []
    assert boss[0].get(control).json()["scoring"] == {"waiting": 1, "no_match": 0}
    [choice] = boss[0].get(f"{BASE}{games['one'].pk}/").json()["people"]
    assert (choice["asked"], choice["under_18"]) == (True, False)
    assert give(boss[0], games["one"], ravi).status_code == 200
    row.refresh_from_db()
    # Only scoring is approved. The news still waits for an answer.
    assert (row.status, row.approved_tasks) == ("WAITING", ["SCORER"])
    phone.put("/api/v1/festivals/fair/volunteer/", {"tasks": ["SCORER"]}, format="json")
    row.refresh_from_db()
    assert row.status == "APPROVED" and len(open_jobs(games["one"])) == 1


def test_who_only_wants_to_score_is_no_card_on_the_main_page(event, games, boss) -> None:  # noqa: ANN001
    _, ravi = volunteer(event, "Ravi")
    _, sita = volunteer(event, "Sita", ("SCORER", "MEDIA"))
    m.VolunteerRequest.objects.update(status="WAITING", approved_tasks=[])
    cards = [n for n in needs_of(event, timezone.now()) if n["kind"] == "VOLUNTEERS"]
    assert [c["count"] for c in cards] == [1]
    m.VolunteerRequest.objects.filter(member=sita).delete()
    assert not [n for n in needs_of(event, timezone.now()) if n["kind"] == "VOLUNTEERS"]
    # Told no: neither asked nor given.
    m.VolunteerRequest.objects.filter(member=ravi).update(status="DECLINED")
    assert give(boss[0], games["one"], ravi).json()["code"] == "not_a_scorer"


def test_who_may_ask_and_how_much(event, games) -> None:  # noqa: ANN001
    just, _ = _person("just@example.test", "Just")
    ask = f"{BASE}{games['one'].pk}/ask/"
    assert just.post(ask, {}, format="json").json()["code"] == "not_a_scorer"
    phone, _ = volunteer(event, "Ravi")
    more = [
        m.Match.objects.create(
            category=games["one"].category,
            court_or_table=f"Court {n}",
            side_a_registration=games["one"].side_a_registration,
            side_b_registration=games["two"].side_b_registration,
        )
        for n in range(3, 6)
    ]
    answers = [
        phone.post(f"{BASE}{x.pk}/ask/", {}, format="json") for x in (games["one"], *more[:3])
    ]
    assert [a.status_code for a in answers] == [200, 200, 200, 409]
    assert answers[-1].json()["code"] == "too_many"
    phone.post(ask, {"wants": False}, format="json")
    assert phone.post(f"{BASE}{more[2].pk}/ask/", {}, format="json").status_code == 200


def test_leaving_the_team_or_scoring_ends_the_jobs(event, games, boss) -> None:  # noqa: ANN001
    phone, ravi = volunteer(event, "Ravi", ("SCORER", "MEDIA"))
    give(boss[0], games["one"], ravi)
    phone.put("/api/v1/festivals/fair/volunteer/", {"tasks": ["MEDIA"]}, format="json")
    assert open_jobs(games["one"]) == []
    _, sita = volunteer(event, "Sita")
    give(boss[0], games["one"], sita)
    row = m.VolunteerRequest.objects.get(member=sita)
    boss[0].post(
        "/api/v1/festivals/fair/volunteers/decide/",
        {"ids": [str(row.pk)], "decision": "DECLINE"},
        format="json",
    )
    assert open_jobs(games["one"]) == []


def test_a_race_is_a_job_too(event, boss) -> None:  # noqa: ANN001
    from events.tests.control_client import make_entries

    game = make_game(event, "Run")
    race = m.EventCategory.objects.create(module=game, name="Open", format="DIRECT_PODIUM")
    make_entries(race, 3)
    _, ravi = volunteer(event, "Ravi")
    assert give(boss[0], race, ravi).status_code == 200
    race.winners_published = True
    race.save()
    assert open_jobs(race) == []


def test_nobody_is_told_of_a_match_they_did_not_get(
    event,  # noqa: ANN001
    games,  # noqa: ANN001
    boss,  # noqa: ANN001
    monkeypatch,  # noqa: ANN001
    django_capture_on_commit_callbacks,  # noqa: ANN001
) -> None:
    told: list[Any] = []
    monkeypatch.setattr(scoring_jobs, "_tell", lambda f, who, text, *a: told.append((who, text)))
    _, ravi = volunteer(event, "Ravi")
    _, sita = volunteer(event, "Sita")
    with django_capture_on_commit_callbacks(execute=True):
        give(boss[0], games["one"], ravi)
    with django_capture_on_commit_callbacks(execute=True):
        give(boss[0], games["one"], sita)
    with django_capture_on_commit_callbacks(execute=True):
        give(boss[0], games["one"], instead_of=str(ravi.pk))
    assert told == [(ravi.pk, "given"), (ravi.pk, "gone")]


def test_a_deleted_match_leaves_no_job(event, games, boss) -> None:  # noqa: ANN001
    _, ravi = volunteer(event, "Ravi")
    give(boss[0], games["one"], ravi)
    games["one"].delete()
    scoring_jobs.forget_gone(event.pk)
    assert not RoleAssignment.everything.filter(role=Role.MATCH_SCORER).exists()


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(connection.vendor != "postgresql", reason="needs real parallel connections")
def test_fifty_clashes_leave_one_scorer_each() -> None:
    """Two admins, two connections, the same moment."""
    event = make_event(0)
    match = make_knockout(make_game(event))["one"]
    admins = [make_admin(event)[1], make_admin(event, "Om")[1]]
    people = [volunteer(event, "Ravi")[1], volunteer(event, "Sita")[1]]
    for round_no in range(50):
        gate = threading.Barrier(2)
        answers: list[str] = []

        def tap(i: int, gate: threading.Barrier = gate, answers: list[str] = answers) -> None:
            try:
                gate.wait()
                scoring_jobs.give(event, match.pk, people[i].pk, admins[i], sure=True)
                answers.append("given")
            except scoring_jobs.JobError as exc:
                answers.append(exc.code)
                assert exc.more["holder"]
            finally:
                connections.close_all()

        pair = [threading.Thread(target=tap, args=(i,)) for i in (0, 1)]
        for thread in pair:
            thread.start()
        for thread in pair:
            thread.join()
        assert sorted(answers) == ["already_given", "given"], round_no
        assert len(open_jobs(match)) == 1
        # Now both move it at the same moment, one to an admin and one back.
        has = open_jobs(match)[0].member_id
        gate, moved = threading.Barrier(2), []

        def move(
            i: int, gate: threading.Barrier = gate, moved: list[str] = moved, has: Any = has
        ) -> None:
            try:
                gate.wait()
                scoring_jobs.give(
                    event, match.pk, admins[i].pk, admins[i], instead_of=has, sure=True
                )
                moved.append("given")
            except scoring_jobs.JobError as exc:
                moved.append(exc.code)
            finally:
                connections.close_all()

        pair = [threading.Thread(target=move, args=(i,)) for i in (0, 1)]
        for thread in pair:
            thread.start()
        for thread in pair:
            thread.join()
        assert sorted(moved) == ["changed", "given"], round_no
        assert len(open_jobs(match)) == 1
        RoleAssignment.everything.filter(scope_item_id=match.pk).delete()
