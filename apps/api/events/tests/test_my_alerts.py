"""Spec 056: the bell shows what concerns one member now, and nothing about anybody else."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any
from unittest import mock

import pytest
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import RoleAssignment
from accounts.tests.test_member_register import _person
from events import models as m
from events.services import volunteer_controls
from events.services.control_board import forget
from events.tests.control_client import (
    act,
    code_of,
    make_admin,
    make_event,
    make_game,
    make_knockout,
    undo,
)
from events.tests.test_scoring_jobs import give, volunteer

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role
URL = "/api/v1/me/alerts/"
WIN = {"winner": "A", "score_a": 2, "score_b": 1}


@pytest.fixture
def event() -> m.Festival:
    return make_event(0)


@pytest.fixture
def games(event: m.Festival) -> dict[str, m.Match]:
    return make_knockout(make_game(event))


@pytest.fixture
def boss(event: m.Festival) -> Any:
    return make_admin(event, area="PEOPLE")


def lines(client: APIClient) -> dict[str, dict[str, Any]]:
    res = client.get(URL)
    assert res.status_code == 200, res.content
    assert res["Cache-Control"] == "private, no-store"
    return {i["kind"]: i for i in res.json()["items"]}


def test_who_only_watches_has_no_lines(event, games, boss) -> None:  # noqa: ANN001
    client, _ = _person("w@example.test", "Watcher")
    body = client.get(URL).json()
    assert body["items"] == [] and body["again_in"] == 90
    assert APIClient().get(URL).status_code in (401, 403)


def test_a_live_match_leads_its_scorer_to_the_points(event, games, boss) -> None:  # noqa: ANN001
    ravi, ravi_p = volunteer(event, "Ravi")
    other, _ = volunteer(event, "Sita")
    give(boss[0], games["one"], ravi_p)
    coming = lines(ravi)["SCORE_NEXT"]
    assert coming["url"] == "/work/events/fair/control" and coming["side_a"]
    started = act(boss[0], "START", games["one"])
    assert code_of(started) == "APPLIED"
    now = lines(ravi)
    assert now["SCORE_NOW"]["url"] == f"/work/score/{games['one'].pk}"
    assert "SCORE_NEXT" not in now and "IN_TEAM" not in now
    # A match that takes long asks nobody (spec 057).
    row = m.Match.objects.filter(pk=games["one"].pk)
    began = row.get().started_at
    row.update(started_at=timezone.now() - timedelta(hours=5))
    forget(event.pk)
    games_boss, _ = make_admin(event, "Om", area="GAMES")
    assert "NEEDS" not in lines(ravi) and "NEEDS" not in lines(games_boss)
    # The bell counts it again, because it is something new.
    assert now["SCORE_NOW"]["id"] != coming["id"]
    assert not {"SCORE_NOW", "SCORE_NEXT"} & set(lines(other))
    row.update(started_at=began)  # Undo wants the match as Start left it.
    assert code_of(undo(boss[0], started)) == "APPLIED"
    assert "SCORE_NEXT" in lines(ravi)
    act(boss[0], "RESULT", games["one"], **WIN)
    assert not {"SCORE_NOW", "SCORE_NEXT"} & set(lines(ravi))


def test_players_hear_of_their_own_match_only_when_it_is_near(event, games) -> None:  # noqa: ANN001
    client, person = _person("p@example.test", "Player")
    entry = games["one"].side_a_registration
    entry.member = person
    entry.save()
    assert lines(client)["PLAY_NEXT"]["url"] == f"/events/fair/matches/{games['one'].pk}"
    m.Match.objects.filter(pk=games["one"].pk).update(
        scheduled_at=timezone.now() + timedelta(hours=5)
    )
    forget(event.pk)
    assert lines(client) == {}


def test_admins_read_numbers_and_no_names(event, games, boss) -> None:  # noqa: ANN001
    _, person = _person("n@example.test", "Newcomer")
    m.VolunteerRequest.objects.create(
        festival=event, member=person, tasks=["SCORER"], asked_at=timezone.now()
    )
    res = boss[0].get(URL)
    rows = {i["kind"]: i for i in res.json()["items"]}
    assert rows["SCORERS"]["count"] == 1
    assert rows["SCORERS"]["url"] == "/events/fair/schedule?scorer=asked"
    assert "Newcomer" not in res.content.decode()
    waiting, _ = _person("x@example.test", "X")
    assert "SCORERS" not in lines(waiting)


def test_admins_read_which_match_somebody_wants_to_score(event, games, boss) -> None:  # noqa: ANN001
    one, two = games["one"], games["two"]
    for name, match in (("Asha", one), ("Bina", one), ("Chetan", two)):
        phone, _ = volunteer(event, name)
        phone.post(f"/api/v1/scoring/{match.pk}/", {}, format="json")
    m.VolunteerRequest.objects.create(
        festival=event,
        member=_person("n@example.test", "Newcomer")[1],
        tasks=["SCORER"],
        asked_at=timezone.now(),
    )
    forget(event.pk)
    res = boss[0].get(URL)
    rows = {i["item_id"]: i for i in res.json()["items"] if i["kind"] == "SCORERS"}
    assert {k: r["count"] for k, r in rows.items()} == {str(one.pk): 2, str(two.pk): 1, None: 1}
    line = rows[str(one.pk)]
    assert (line["side_a"], line["side_b"]) == (one.side_a_name, one.side_b_name)
    assert line["game"] and line["url"].endswith(f"/control#scorer/{one.pk}")
    for name in ("Asha", "Bina", "Chetan", "Newcomer"):
        assert name not in res.content.decode()


def test_answers_are_news_for_three_days(event, boss) -> None:  # noqa: ANN001
    _, site = _person("site@example.test", "Site", Role.ADMIN)
    client, person = volunteer(event, "Mina", ("MEDIA",))
    assert "IN_TEAM" not in lines(client)  # Nobody knows when that was decided.
    row = m.VolunteerRequest.objects.get(member=person)
    m.VolunteerRequest.objects.filter(pk=row.pk).update(decided_at=timezone.now())
    volunteer_controls.switch(event, row.pk, ["JOURNALIST"], [], site)
    found = lines(client)
    assert found["IN_TEAM"]["words"] == ["MEDIA"]
    assert found["CONTROLS"]["words"] == ["JOURNALIST"]
    assert found["CONTROLS"]["url"] == "/work/events/fair/news/new"
    old = timezone.now() - timedelta(days=4)
    m.VolunteerRequest.objects.filter(pk=row.pk).update(decided_at=old)
    RoleAssignment.everything.filter(member=person).update(created_at=old)
    assert lines(client) == {}


def _phone(event: m.Festival, person: Any, language: str) -> None:
    m.PushSubscription.objects.create(
        festival=event,
        member=person,
        endpoint=f"https://push.test/{person.full_name}",
        p256dh="k",
        auth="a",
        language=language,
    )


@override_settings(WEBPUSH_VAPID_PUBLIC_KEY="x", WEBPUSH_VAPID_PRIVATE_KEY="y", WEBPUSH_INLINE=True)
def test_the_phone_of_the_scorer_opens_the_points(
    event,  # noqa: ANN001
    games,  # noqa: ANN001
    boss,  # noqa: ANN001
    django_capture_on_commit_callbacks,  # noqa: ANN001
) -> None:
    ravi, ravi_p = volunteer(event, "Ravi")
    _, sita_p = volunteer(event, "Sita")
    _phone(event, ravi_p, "hi")
    _phone(event, sita_p, "en")
    give(boss[0], games["one"], ravi_p)
    give(boss[0], games["two"], ravi_p)

    def sent(who: APIClient, match: m.Match) -> list[tuple[str, str]]:
        with mock.patch("pywebpush.webpush") as sender:
            with django_capture_on_commit_callbacks(execute=True):
                act(who, "START", match)
            return [
                (
                    c.kwargs["subscription_info"]["endpoint"].rsplit("/", 1)[1],
                    json.loads(c.kwargs["data"])["url"],
                )
                for c in sender.call_args_list
            ]

    assert sent(boss[0], games["one"]) == [("Ravi", f"/hi/work/score/{games['one'].pk}")]
    # Whoever starts it is looking at it already.
    assert sent(ravi, games["two"]) == []
