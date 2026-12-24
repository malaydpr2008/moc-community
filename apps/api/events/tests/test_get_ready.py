"""Spec 056, stories 4 and 5: "Get ready" finds a scorer before a match goes live, and anybody may
wait for one match."""

from __future__ import annotations

import json
from typing import Any
from unittest import mock

import pytest
from rest_framework.test import APIClient

from accounts.tests.test_member_register import _person
from events import models as m
from events.tests.control_client import (
    act,
    code_of,
    make_admin,
    make_event,
    make_game,
    make_knockout,
    undo,
)
from events.tests.test_my_alerts import lines
from events.tests.test_scoring_jobs import BASE, WIN, give, volunteer

pytestmark = pytest.mark.django_db
FOLLOWS = "/api/v1/festivals/fair/follows/"


@pytest.fixture
def event() -> m.Festival:
    return make_event(0)


@pytest.fixture
def games(event: m.Festival) -> dict[str, m.Match]:
    return make_knockout(make_game(event))


@pytest.fixture
def boss(event: m.Festival) -> Any:
    return make_admin(event)


@pytest.fixture
def sender(django_capture_on_commit_callbacks):  # noqa: ANN001, ANN201
    """Runs one tap or request, and gives what phones got: {phone: [alert]}."""

    def run(do: Any) -> dict[str, list[dict[str, Any]]]:
        with mock.patch("pywebpush.webpush") as push:
            with django_capture_on_commit_callbacks(execute=True):
                do()
        out: dict[str, list[dict[str, Any]]] = {}
        for call in push.call_args_list:
            name = call.kwargs["subscription_info"]["endpoint"].rsplit("/", 1)[1]
            out.setdefault(name, []).append(json.loads(call.kwargs["data"]))
        return out

    return run


def phone(event: m.Festival, name: str, member: Any = None, **more: Any) -> None:
    m.PushSubscription.objects.create(
        festival=event,
        endpoint=f"https://push.test/{name}",
        p256dh="k",
        auth="s",
        member=member,
        **more,
    )


def ask(client: APIClient, match: m.Match) -> Any:
    return client.post(f"{BASE}{match.pk}/ask/", {"wants": True}, format="json")


def test_get_ready_looks_for_a_scorer_and_is_not_live(event, games, boss, sender) -> None:  # noqa: ANN001
    ravi, ravi_p = volunteer(event, "Ravi")
    _, media = volunteer(event, "Mina", ("MEDIA",))
    fan = games["one"].side_a_registration_id
    phone(event, "ravi", ravi_p)
    phone(event, "mina", media)
    phone(event, "boss", boss[1])
    phone(event, "fan", follows=[str(fan)])
    assert "CAN_SCORE" not in lines(ravi)

    told = sender(lambda: act(boss[0], "READY", games["one"]))
    assert set(told) == {"ravi", "fan"}  # Spec 057: "Starts soon" also calls the followers.
    assert told["fan"][0]["title"].startswith("Starts soon, about ")
    assert told["ravi"][0]["url"] == "/events/fair/volunteer"
    games["one"].refresh_from_db()
    assert games["one"].status == "SCHEDULED" and games["one"].ready_at

    line = lines(ravi)["CAN_SCORE"]
    assert (line["item_id"], line["event"]) == (str(games["one"].pk), "fair")
    told = sender(lambda: ask(ravi, games["one"]))
    assert [len(told[k]) for k in told] == [1]  # One request, one alert.
    assert set(told) == {"boss"}  # Whoever called hears it, and one tap opens this match.
    assert told["boss"][0]["url"].endswith(f"/control#scorer/{games['one'].pk}")
    assert "Ravi" not in json.dumps(told)
    assert set(lines(ravi)) & {"CAN_SCORE", "ASKED"} == {"ASKED"}

    assert give(boss[0], games["one"], ravi_p).status_code == 200
    assert set(lines(ravi)) & {"ASKED", "SCORE_SOON"} == {"SCORE_SOON"}


def test_the_scorer_is_called_when_there_is_one(event, games, boss, sender) -> None:  # noqa: ANN001
    _, ravi = volunteer(event, "Ravi")
    _, sita = volunteer(event, "Sita")
    phone(event, "ravi", ravi)
    phone(event, "sita", sita)
    give(boss[0], games["one"], ravi)
    told = sender(lambda: act(boss[0], "READY", games["one"]))
    assert set(told) == {"ravi"}


def test_who_plays_or_scores_then_is_not_asked(event, games, boss, sender) -> None:  # noqa: ANN001
    plays, plays_p = volunteer(event, "Plays")
    scores, scores_p = volunteer(event, "Scores")
    entry = games["one"].side_a_registration
    entry.member = plays_p
    entry.save()
    give(boss[0], games["two"], scores_p)
    phone(event, "plays", plays_p)
    phone(event, "scores", scores_p)
    told = sender(lambda: act(boss[0], "READY", games["one"]))
    assert set(told) == {"plays"} and len(told["plays"]) == 1  # As a player, not as a scorer.
    assert "CAN_SCORE" not in lines(plays) and "CAN_SCORE" not in lines(scores)


def test_ready_twice_undone_or_too_late(event, games, boss) -> None:  # noqa: ANN001
    ravi, _ = volunteer(event, "Ravi")
    first = act(boss[0], "READY", games["one"])
    assert code_of(first) == "APPLIED"
    assert code_of(act(boss[0], "READY", games["one"])) == "APPLIED"
    assert code_of(undo(boss[0], first)) == "APPLIED"
    assert "CAN_SCORE" not in lines(ravi)
    assert code_of(act(boss[0], "READY", games["final"])) == "sides_unknown"
    act(boss[0], "RESULT", games["one"], **WIN)
    assert code_of(act(boss[0], "READY", games["one"])) == "already_done"


def test_only_who_may_start_calls_for_a_scorer(event, games, boss) -> None:  # noqa: ANN001
    ravi, ravi_p = volunteer(event, "Ravi")
    member, _ = _person("x@example.test", "X")
    give(boss[0], games["one"], ravi_p)
    for client in (ravi, member):
        assert code_of(act(client, "READY", games["one"])) in ("forbidden", "not_your_match")
    games["one"].refresh_from_db()
    assert games["one"].ready_at is None


def test_an_admin_who_scores_holds_the_match(event, games, boss) -> None:  # noqa: ANN001
    ravi, _ = volunteer(event, "Ravi")
    act(boss[0], "READY", games["one"])
    assert give(boss[0], games["one"]).status_code == 200  # Nobody has to approve an admin.
    assert "CAN_SCORE" not in lines(ravi)
    assert ask(ravi, games["one"]).json()["code"] == "already_given"
    # Starting other matches makes nobody their scorer.
    act(boss[0], "START", games["two"])
    assert ask(ravi, games["two"]).status_code == 200


def test_more_than_five_event_admins(event) -> None:  # noqa: ANN001
    for n in range(7):
        make_admin(event, f"Admin{n}")
    from events.services import event_admins

    assert event_admins.team(event).count() == 7


# ---- One match ---------------------------------------------------------------------------------


def test_waiting_for_one_match(event, games, boss, sender) -> None:  # noqa: ANN001
    fan, fan_p = _person("fan@example.test", "Fan")
    one = str(games["one"].pk)
    body = fan.post(FOLLOWS, {"add_matches": [one]}, format="json").json()
    assert body["matches"] == [one] and body["followed"] == []
    phone(event, "member", fan_p)
    phone(event, "visitor", matches=[one])
    phone(event, "both", fan_p, follows=[str(games["one"].side_a_registration_id)])
    phone(event, "nobody")

    told = sender(lambda: act(boss[0], "READY", games["one"]))
    assert {k: len(v) for k, v in told.items()} == {"member": 1, "visitor": 1, "both": 1}
    assert "WATCH_NOW" not in lines(fan)
    told = sender(lambda: act(boss[0], "START", games["one"]))
    assert {k: len(v) for k, v in told.items()} == {"member": 1, "visitor": 1, "both": 1}
    assert told["visitor"][0]["url"] == f"/events/fair/matches/{one}"
    assert lines(fan)["WATCH_NOW"]["url"] == f"/events/fair/matches/{one}"
    # "Tell me when it starts" says nothing about the result.
    told = sender(lambda: act(boss[0], "RESULT", games["one"], **WIN))
    assert set(told) == {"both"}

    body = fan.post(FOLLOWS, {"remove_matches": [one]}, format="json").json()
    assert body["matches"] == []


def test_a_visitor_keeps_matches_on_the_device(event, games) -> None:  # noqa: ANN001
    one = str(games["one"].pk)
    other = make_event_beside()
    res = APIClient().get(f"{FOLLOWS}?matches={one},{other.pk},nonsense")
    assert res.json()["matches"] == [one]
    assert APIClient().post(FOLLOWS, {"add_matches": [one]}, format="json").status_code == 403
    body = {
        "festival": "fair",
        "endpoint": "https://push.test/v",
        "keys": {"p256dh": "k", "auth": "s"},
        "matches": [one, str(other.pk)],
    }
    assert APIClient().post("/api/v1/push/subscribe/", body, format="json").status_code == 200
    assert m.PushSubscription.objects.get().matches == [one]


def make_event_beside() -> m.Match:
    beside = m.Festival.objects.create(title="Other", slug="other", is_published=True)
    game = m.ActivityModule.objects.create(festival=beside, name="Board game")
    group = m.EventCategory.objects.create(module=game, name="Open", format="KNOCKOUT")
    return m.Match.objects.create(category=group, round_label="Final", round_number=1)
