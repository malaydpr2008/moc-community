"""ADR 0021, point 7: a volunteer asks for one match, scores it, and only then asks for the next."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from django.core.cache import cache
from django.utils import timezone

from events import models as m
from events.services import volunteers
from events.tests.control_client import act, code_of, make_admin, won
from events.tests.test_get_ready import phone, sender  # noqa: F401
from events.tests.test_my_alerts import lines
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


def scan(client: Any, match: m.Match, **body: Any) -> dict[str, Any]:
    return client.post(f"/api/v1/scoring/{match.pk}/", body, format="json").json()


def ask(client: Any, match: m.Match, **body: Any) -> Any:
    return client.post(f"{BASE}{match.pk}/ask/", body, format="json")


def wanted(event: m.Festival) -> list[Any]:  # noqa: F811
    return list(m.ScoringRequest.objects.filter(festival=event).values_list("item_id", flat=True))


def test_one_request_at_a_time(event, games) -> None:  # noqa: ANN001, F811
    ravi, _ = volunteer(event, "Ravi")
    one, two = games["one"], games["two"]
    assert ask(ravi, one).json()["may_ask"] is False
    assert ask(ravi, one).status_code == 200  # The same tap again.
    late = ask(ravi, two)
    assert (late.status_code, late.json()["code"]) == (409, "asked_other")
    # The code of a match does not go around it, and says which match it was.
    page = scan(ravi, two)
    assert (page["state"], page["other"]["scores"]) == ("FREE", False)
    assert page["other"]["item"]["side_a"] == one.side_a_name
    assert wanted(event) == [one.pk]
    # One tap changes to this one. It never becomes two.
    assert scan(ravi, two, instead=True)["state"] == "ASKED"
    assert wanted(event) == [two.pk]
    assert ask(ravi, two, wants=False).json()["may_ask"] is True
    assert ask(ravi, one).status_code == 200


def test_the_next_one_only_after_the_result(event, games, boss) -> None:  # noqa: ANN001, F811
    ravi, person = volunteer(event, "Ravi")
    one, two = games["one"], games["two"]
    ask(ravi, one)
    give(boss[0], one, person)
    assert ask(ravi, two).json()["code"] == "scores_other"
    page = scan(ravi, two, instead=True)
    assert (page["state"], page["other"]["scores"], page["other"]["id"]) == (
        "FREE",
        True,
        str(one.pk),
    )
    assert wanted(event) == []
    assert ravi.get(BASE).json()["may_ask"] is False
    act(ravi, "START", one)
    assert ask(ravi, two).json()["code"] == "scores_other"
    assert code_of(act(ravi, "RESULT", one, **won("A"))) == "APPLIED"
    assert ravi.get(BASE).json()["may_ask"] is True
    assert ask(ravi, two).status_code == 200
    assert give(boss[0], two, person).status_code == 200


def test_no_admin_gives_a_second_match(event, games, boss) -> None:  # noqa: ANN001, F811
    other, _ = make_admin(event, "Om")
    _, person = volunteer(event, "Ravi")
    one, two = games["one"], games["two"]
    give(boss[0], one, person)
    for more in ({}, {"sure": True}):
        late = give(other, two, person, **more)
        assert (late.status_code, late.json()["code"]) == (409, "scores_other")
        assert late.json()["other_id"] == str(one.pk)
        assert late.json()["other"]["side_a"] == one.side_a_name
    assert open_jobs(two) == []
    [row] = other.get(f"{BASE}{two.pk}/").json()["people"]
    assert (row["scores"], row["scores_what"]["id"]) == (True, str(one.pk))
    # Taking the first one back frees them at once.
    boss[0].post(f"{BASE}{one.pk}/take-back/", {"member_id": str(person.pk)}, format="json")
    assert give(other, two, person).status_code == 200
    # Admins may score every match anyway, so they can take several.
    assert give(boss[0], one).status_code == 200
    assert give(boss[0], games["final"]).status_code == 200


def test_old_requests_do_not_come_through(event, games, boss) -> None:  # noqa: ANN001, F811
    """From before the rule, or two at the same moment."""
    ravi, person = volunteer(event, "Ravi")
    one, two = games["one"], games["two"]
    for match in (one, two):
        m.ScoringRequest.objects.create(festival=event, item_id=match.pk, member=person)
    give(boss[0], one, person)
    assert wanted(event) == []
    # Somebody else got the match they asked for: they are free to ask again.
    sita, _ = volunteer(event, "Sita")
    ask(sita, two)
    give(boss[0], two)
    assert sita.get(BASE).json()["may_ask"] is True


def test_the_alert_says_who_and_which_match(event, games, boss, sender) -> None:  # noqa: ANN001, F811
    ravi, person = volunteer(event, "Ravi")
    sita, _ = volunteer(event, "Sita")
    phone(event, "boss", boss[1])
    phone(event, "sita")
    one, two = games["one"], games["two"]
    told = sender(lambda: ask(ravi, one))
    assert set(told) == {"boss"}  # Visitors read no names.
    [alert] = told["boss"]
    assert alert["title"] == "Ravi wants to score"
    assert one.side_a_name in alert["body"] and one.side_b_name in alert["body"]
    assert alert["url"] == f"/work/events/fair/control#scorer/{one.pk}"
    # Quiet for 15 minutes; then one alert names both matches.
    assert sender(lambda: ask(sita, two)) == {}
    cache.delete(f"moc_community:volunteers-told:{event.pk}")
    [alert] = sender(lambda: volunteers.tell_organizers(event))["boss"]
    assert alert["title"] == "2 people want to help"
    assert alert["body"].count("\n") == 1
    assert "Ravi: " in alert["body"] and f"{two.side_a_name} – {two.side_b_name}" in alert["body"]
    assert alert["url"] == "/events/fair/schedule?scorer=asked"


STATE = ("status", "version", "scheduled_at", "ready_at", "soon_at", "score_payload", "winner_side")


def test_a_left_match_is_like_any_other(event, games, boss) -> None:  # noqa: ANN001, F811
    ravi, _ = volunteer(event, "Ravi")
    sita, sita_p = volunteer(event, "Sita")
    one, two = games["one"], games["two"]
    act(boss[0], "READY", one)
    before = m.Match.objects.filter(pk=one.pk).values(*STATE).get()
    steps = one.steps.count()
    scan(ravi, one)
    seen = lines(boss[0])["SCORERS"]
    assert seen["item_id"] == str(one.pk) and seen["text"]
    scan(ravi, two, instead=True)
    # Gone from the admins' lists at once, and nothing of the match moved.
    assert lines(boss[0])["SCORERS"]["item_id"] == str(two.pk)
    items = boss[0].get(f"{BASE.replace('/scoring/', '/scoring/open/')}").json()["items"]
    assert {i["id"]: i["asked"] for i in items}[str(one.pk)] == 0
    assert m.Match.objects.filter(pk=one.pk).values(*STATE).get() == before
    assert one.steps.count() == steps
    # There and back again, as often as they like.
    assert scan(ravi, one)["other"]["id"] == str(two.pk)
    assert scan(ravi, one, instead=True)["state"] == "ASKED"
    assert scan(ravi, two, instead=True)["state"] == "ASKED"
    # Somebody else asks for the one that was left, gets it and finishes it.
    assert scan(sita, one)["state"] == "ASKED"
    assert give(boss[0], one, sita_p, asked_for=True).status_code == 200
    assert code_of(act(sita, "START", one)) == "APPLIED"
    assert code_of(act(sita, "RESULT", one, **won("A"))) == "APPLIED"


def test_an_open_page_does_not_give_the_match_they_left(event, games, boss) -> None:  # noqa: ANN001, F811
    ravi, person = volunteer(event, "Ravi")
    one, two = games["one"], games["two"]
    ask(ravi, one)
    scan(ravi, two, instead=True)
    late = give(boss[0], one, person, asked_for=True)
    assert (late.status_code, late.json()["code"]) == (409, "request_gone")
    assert open_jobs(one) == [] and wanted(event) == [two.pk]
    assert give(boss[0], two, person, asked_for=True).status_code == 200
    # The same tap again after a lost connection is still no error.
    assert give(boss[0], two, person, asked_for=True).status_code == 200


def test_a_failed_change_keeps_the_first_request(event, games, boss) -> None:  # noqa: ANN001, F811
    ravi, _ = volunteer(event, "Ravi")
    ask(ravi, games["one"])
    give(boss[0], games["two"])
    assert scan(ravi, games["two"], instead=True)["state"] == "TAKEN"
    assert wanted(event) == [games["one"].pk]


def test_a_new_request_for_a_left_match_is_news(event, games, boss, sender) -> None:  # noqa: ANN001, F811
    ravi, person = volunteer(event, "Ravi")
    sita, _ = volunteer(event, "Sita")
    phone(event, "boss", boss[1])
    one = games["one"]
    act(boss[0], "READY", one)
    assert len(sender(lambda: ask(ravi, one))["boss"]) == 1
    first = lines(boss[0])["SCORERS"]["id"]
    row = m.ScoringRequest.objects.filter(member=person)
    row.update(asked_at=row.get().asked_at - timedelta(minutes=1))
    first = lines(boss[0])["SCORERS"]["id"]
    ask(ravi, one, wants=False)
    # The one who called for a scorer hears of the second person too, and the bell counts it.
    assert len(sender(lambda: ask(sita, one))["boss"]) == 1
    assert lines(boss[0])["SCORERS"]["id"] != first
    # SQLite does not check the length, and on PostgreSQL a longer key loses the alert silently.
    longest = m.PushSent._meta.get_field("key").max_length
    assert all(len(k) <= longest for k in m.PushSent.objects.values_list("key", flat=True))


def test_the_old_alert_is_replaced(event, games, boss, sender) -> None:  # noqa: ANN001, F811
    ravi, _ = volunteer(event, "Ravi")
    sita, _ = volunteer(event, "Sita")
    phone(event, "boss", boss[1])
    one, two = games["one"], games["two"]
    [old] = sender(lambda: ask(ravi, one))["boss"]
    [new] = sender(lambda: scan(ravi, two, instead=True))["boss"]
    assert new["tag"] == old["tag"]  # The phone shows the new one in the place of the old one.
    assert new["url"].endswith(str(two.pk)) and two.side_a_name in new["body"]
    # Quick changes do not ring each time.
    assert sender(lambda: scan(ravi, one, instead=True)) == {}
    cache.delete(f"moc_community:volunteers-renewed:{event.pk}")
    assert sender(lambda: ask(ravi, one, wants=False)) == {}  # No alert named this one.
    cache.delete(f"moc_community:volunteers-told:{event.pk}")
    sender(lambda: ask(ravi, one))
    [left] = sender(lambda: ask(ravi, one, wants=False))["boss"]
    assert (left["title"], left["tag"]) == ("Nobody waits to score any more", old["tag"])
    # The next request is not kept quiet because of the one that is gone.
    assert len(sender(lambda: ask(sita, two))["boss"]) == 1


def test_giving_back_a_started_match_frees_it(event, games, boss) -> None:  # noqa: ANN001, F811
    ravi, person = volunteer(event, "Ravi")
    sita, sita_p = volunteer(event, "Sita")
    one = games["one"]
    give(boss[0], one, person)
    act(ravi, "START", one)
    m.Match.objects.filter(pk=one.pk).update(
        scoring_by=person, scoring_at=timezone.now(), score_payload={"sets": [[5, 3]]}
    )
    assert ravi.post(f"{BASE}{one.pk}/give-up/").status_code == 200
    one.refresh_from_db()
    assert (one.scoring_by, one.status, one.score_payload) == (
        None,
        "IN_PROGRESS",
        {"sets": [[5, 3]]},
    )
    assert ravi.get(BASE).json()["may_ask"] is True
    assert scan(sita, one)["state"] == "ASKED"
    assert give(boss[0], one, sita_p, asked_for=True).status_code == 200
    assert code_of(act(sita, "RESULT", one, **won("A"))) == "APPLIED"
