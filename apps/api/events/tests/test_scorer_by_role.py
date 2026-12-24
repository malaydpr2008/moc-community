"""Spec 067: "Give a role" also makes somebody the scorer of one match, offered or not."""

from __future__ import annotations

import threading
from typing import Any

import pytest
from django.db import connections
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from events import models as m
from events.services import scoring_jobs
from events.tests.control_client import act, code_of, make_admin, make_entries, make_game, won
from events.tests.test_scoring_jobs import (  # noqa: F401
    BASE,
    boss,
    event,
    games,
    give,
    open_jobs,
    volunteer,
)

pytestmark = pytest.mark.django_db
ACCESS = "/api/v1/festivals/fair/access/"


def page(client: Any, person: Any) -> Any:
    return client.get(f"{ACCESS}{person.pk}/scoring/")


def appoint(client: Any, match: Any, person: Any, **more: Any) -> Any:
    return give(client, match, person, appoint=True, **more)


def test_somebody_who_never_offered_scores_one_match(event, games, boss) -> None:  # noqa: ANN001, F811
    phone, ravi = _person("r@example.test", "Ravi")
    before = page(boss[0], ravi).json()
    assert before["person"]["scores"] is None
    assert {i["id"] for i in before["free"]} == {str(games["one"].pk), str(games["two"].pk)}
    assert before["free"][0]["group"] == "Open"

    # Without choosing them by name the old rule stays.
    assert give(boss[0], games["one"], ravi).json()["code"] == "not_a_scorer"
    assert appoint(boss[0], games["one"], ravi).status_code == 200
    assert appoint(boss[0], games["one"], ravi).status_code == 200
    assert [r.member_id for r in open_jobs(games["one"])] == [ravi.pk]

    after = page(boss[0], ravi).json()
    assert after["person"]["scores"]["id"] == str(games["one"].pk)
    assert after["person"]["in_team"] and after["person"]["wants"] == []
    assert [i["id"] for i in after["free"]] == [str(games["two"].pk)]
    listed = boss[0].get(ACCESS).json()["people"]
    assert [p["scores"]["id"] for p in listed if p["id"] == str(ravi.pk)] == [str(games["one"].pk)]

    # One match at a time, and the right ends with it.
    assert appoint(boss[0], games["two"], ravi).json()["code"] == "scores_other"
    assert code_of(act(phone, "START", games["one"])) == "APPLIED"
    assert code_of(act(phone, "RESULT", games["one"], **won("A"))) == "APPLIED"
    assert page(boss[0], ravi).json()["person"]["scores"] is None
    assert appoint(boss[0], games["two"], ravi).status_code == 200


def test_only_admins_of_the_event_see_or_do_it(event, games, boss) -> None:  # noqa: ANN001, F811
    helper, helps = volunteer(event, "Sita")
    owner, _ = _person("o@example.test", "Owner", RoleAssignment.Role.ADMIN)
    for client in (helper, APIClient()):
        assert page(client, helps).status_code in (401, 403)
        assert appoint(client, games["one"], helps).status_code in (401, 403)
    assert not open_jobs(games["one"])
    assert appoint(owner, games["one"], helps).status_code == 200


def test_who_cannot_be_chosen(event, games, boss) -> None:  # noqa: ANN001, F811
    no_account = MemberProfile.objects.create(full_name="Never signed in")
    assert appoint(boss[0], games["one"], no_account).json()["code"] == "must_sign_in_first"
    _, gone = _person("g@example.test", "Gone")
    gone.deleted_at = gone.created_at
    gone.save()
    assert appoint(boss[0], games["one"], gone).status_code == 404
    assert page(boss[0], gone).status_code == 404
    assert not m.VolunteerRequest.objects.exists()


def test_a_taken_match_stays_with_its_scorer(event, games, boss) -> None:  # noqa: ANN001, F811
    _, sita = volunteer(event, "Sita")
    _, ravi = _person("r@example.test", "Ravi")
    give(boss[0], games["one"], sita)
    assert appoint(boss[0], games["one"], ravi).json()["code"] == "already_given"
    # A refused match leaves no trace of an offer they never made.
    assert not m.VolunteerRequest.objects.filter(member=ravi).exists()


def test_what_they_offered_before_is_kept(event, games, boss) -> None:  # noqa: ANN001, F811
    _, asks = volunteer(event, "Asks")
    waits = m.VolunteerRequest.objects.get(member=asks)
    waits.tasks, waits.approved_tasks, waits.status = ["MEDIA"], [], "WAITING"
    waits.save()
    assert appoint(boss[0], games["one"], asks).status_code == 200
    waits.refresh_from_db()
    assert (set(waits.tasks), waits.approved_tasks) == ({"MEDIA", "SCORER"}, ["SCORER"])
    assert waits.status == "WAITING"

    _, no = volunteer(event, "No")
    row = m.VolunteerRequest.objects.get(member=no)
    row.tasks, row.approved_tasks, row.status = ["MEDIA"], [], "DECLINED"
    row.save()
    assert appoint(boss[0], games["two"], no).status_code == 200
    row.refresh_from_db()
    assert (row.tasks, row.approved_tasks, row.status) == (["SCORER"], ["SCORER"], "APPROVED")


def test_matches_come_before_programmes_without_a_time(event, games, boss) -> None:  # noqa: ANN001, F811
    game = make_game(event, "A run")
    race = m.EventCategory.objects.create(module=game, name="All", format="DIRECT_PODIUM")
    make_entries(race, 2)
    m.Match.objects.filter(category__module__festival=event).update(scheduled_at=None)
    _, ravi = _person("r@example.test", "Ravi")
    free = page(boss[0], ravi).json()["free"]
    assert [i["kind"] == "MATCH" for i in free] == [True, True, False]
    assert appoint(boss[0], race, ravi).status_code == 200


def test_a_player_needs_one_more_yes(event, games, boss) -> None:  # noqa: ANN001, F811
    _, ravi = _person("r@example.test", "Ravi")
    side = games["one"].side_a_registration
    side.member = ravi
    side.save()
    assert all(i["plays_then"] for i in page(boss[0], ravi).json()["free"])
    assert appoint(boss[0], games["two"], ravi).json()["code"] == "plays_then"
    assert appoint(boss[0], games["two"], ravi, sure=True).status_code == 200


def test_the_page_tells_nothing_private(event, games, boss) -> None:  # noqa: ANN001, F811
    _, ravi = _person("ravi.private@example.test", "Ravi")
    ravi.phone, ravi.father_or_spouse_name = "+919876500001", "Mohan Private"
    ravi.save()
    text = page(boss[0], ravi).content.decode()
    for secret in ("ravi.private", "9876500001", "Mohan Private", "date_of_birth", "address"):
        assert secret not in text


@pytest.mark.django_db(transaction=True)
def test_two_admins_choose_the_same_person_at_once(event, games) -> None:  # noqa: ANN001, F811
    admins = [make_admin(event, n)[1] for n in ("Kavya", "Om")]
    _, ravi = _person("r@example.test", "Ravi")
    both, answers = threading.Barrier(2), []

    def tap(admin: Any, match: Any) -> None:
        try:
            both.wait()
            scoring_jobs.give(event, match.pk, ravi.pk, admin, sure=True, appoint=True)
            answers.append("given")
        except scoring_jobs.JobError as exc:
            answers.append(exc.code)
        finally:
            connections.close_all()

    taps = [
        threading.Thread(target=tap, args=(a, games[g]))
        for a, g in zip(admins, ("one", "two"), strict=True)
    ]
    for t in taps:
        t.start()
    for t in taps:
        t.join()
    assert sorted(answers) == ["given", "scores_other"]
    assert m.VolunteerRequest.objects.filter(member=ravi).count() == 1
