"""Spec 075: the coverage on the front page, and who puts photos there. Made-up people only."""

from __future__ import annotations

import io
import json
import uuid
from datetime import datetime, timedelta
from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import RoleAssignment
from accounts.services.person_numbers import person_number
from accounts.services.roles import assign_role
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from core.private_images import ContentFile, ratio_of, small_copy
from events import models as m
from events.services import coverage, live, setup, winners
from events.services.current import sections_of, today
from events.services.event_days import day_of, day_window
from events.tests.control_client import (
    act,
    local,
    make_admin,
    make_event,
    make_game,
    make_knockout,
    won,
)
from events.tests.test_entry_photos import SECRETS, add
from events.tests.test_news import _photo
from events.tests.test_site_layout import _no_private
from events.tests.test_stage import make_songs

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role
FAIR = "/api/v1/festivals/fair/"
MINUTE = timedelta(minutes=1)


@pytest.fixture(autouse=True)
def _apart(settings, tmp_path, monkeypatch):  # noqa: ANN001, ANN202
    """Always 9 in the evening: "90 minutes ago" is the same day, whenever these tests run."""
    settings.MEDIA_ROOT = tmp_path
    real = timezone.now
    ahead = local(today(), 21) - real()
    monkeypatch.setattr(timezone, "now", lambda: real() + ahead)
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def event() -> m.Festival:
    """Three days, and the second is today."""
    fair = make_event(-1)
    fair.end_date = today() + timedelta(days=1)
    fair.save()
    return fair


@pytest.fixture
def songs(event: m.Festival) -> list[m.EventRegistration]:
    _, rows = make_songs(event)
    for n, row in enumerate(rows):
        card = row.member
        card.phone, card.father_or_spouse_name = "+919876500011", "Secret Father"
        card.district, card.date_of_birth = "Secret District", "2015-04-03"
        card.full_name_hi, card.village_unit, card.village_unit_hi = f"नाम {n}", "Rampura", "रामपुरा"
        card.save()
    return rows


@pytest.fixture
def fan() -> APIClient:
    return _person("fan@example.test", "Fan One")[0]


@pytest.fixture
def writer(event: m.Festival) -> APIClient:
    client, card = _person("writer@example.test", "Writer One")
    assign_role(card, Role.JOURNALIST, scope_festival_id=event.pk)
    return client


def look(client: APIClient | None = None, **ask: Any) -> dict[str, Any]:
    cache.clear()
    res = (client or APIClient()).get(f"{FAIR}coverage/", ask)
    assert res.status_code == 200, res.content
    return res.json()


def cards(kind: str = "", **ask: Any) -> list[dict[str, Any]]:
    return [c for c in look(**ask)["cards"] if kind in ("", c["kind"])]


def photo_ids() -> list[str]:
    return [p["id"] for c in cards("PHOTOS") for p in c["photos"]]


def desk(client: APIClient) -> dict[str, Any]:
    res = client.get(f"{FAIR}photos/front/")
    assert res.status_code == 200, res.content
    return res.json()


def choose(client: APIClient, *changes: tuple[str, str, str]) -> Any:
    body = {"photos": [{"id": i, "was": was, "front": front} for i, was, front in changes]}
    return client.post(f"{FAIR}photos/front/", body, format="json")


def put(photo_id: str, at: datetime) -> None:
    m.EntryPhoto.objects.filter(pk=photo_id).update(front_at=at)


def post_news(event: m.Festival, at: datetime | None = None, **more: Any) -> m.NewsPost:
    kind = more.pop("kind", "WINNER" if more.get("match") else "MOMENT")
    return m.NewsPost.objects.create(
        festival=event,
        kind=kind,
        line_raw="A line",
        line_raw_hi="एक पंक्ति",
        line="A line",
        line_hi="एक पंक्ति",
        state="POSTED",
        posted_at=at or timezone.now(),
        **more,
    )


def finish(match: m.Match, side: str = "A", at: datetime | None = None, **more: Any) -> m.Match:
    match.status, match.winner_side = "COMPLETED", side
    match.winner_registration = {
        "A": match.side_a_registration,
        "B": match.side_b_registration,
    }.get(side)
    match.score_payload = {"sets": [{"a": 21, "b": 15}, {"a": 21, "b": 9}]}
    match.ended_at = at or timezone.now()
    for key, value in more.items():
        setattr(match, key, value)
    match.save()
    return match


# ---- Which photos ------------------------------------------------------------------------------


def test_photos_of_admins_and_journalists_come_by_themselves_others_when_chosen(
    event, songs, fan, writer
) -> None:  # noqa: ANN001
    assert look() | {"generated_at": 0, "version": 0} == {
        "version": 0,
        "unchanged": False,
        "generated_at": 0,
        "day": None,
        "earlier": None,
        "more": False,
        "cards": [],
        "pinned": None,
    }
    theirs = add(fan, songs[0]).json()["id"]
    assert photo_ids() == []
    mine = add(writer, songs[1]).json()["id"]
    admin, _ = make_admin(event, area="STAGE")
    third = add(admin, songs[2]).json()["id"]
    assert photo_ids() == [third, mine]

    board = desk(writer)
    assert [p["id"] for p in board["new"]] == [theirs]
    assert (board["new_count"], len(board["on"]), len(board["other"])) == (1, 2, 0)
    assert writer.get(f"{FAIR}photos/front/count/").json() == {"new": 1}
    # The page for choosing does not say who took a photo.
    assert "Fan One" not in json.dumps(board)
    after = choose(writer, (theirs, "NEW", "ON")).json()
    assert (after["new_count"], len(after["on"])) == (0, 3)
    assert photo_ids() == [theirs, third, mine]
    assert HistoryEntry.objects.filter(action="photo.front_on").count() == 1

    (card,) = cards("PHOTOS")
    assert (card["game"], card["group"]) == ("Songs", "")
    assert card["photos"][0] == {
        "id": theirs,
        "name": "Songs solo player 1",
        "name_hi": "नाम 0",
        "village": "Rampura",
        "village_hi": "रामपुरा",
        "number": person_number(songs[0].member),
        "ratio": 200,
    }


def test_who_may_choose(event, songs, fan, writer) -> None:  # noqa: ANN001
    theirs = add(fan, songs[0]).json()["id"]
    elsewhere = m.Festival.objects.create(title="Other", slug="other", is_published=True)
    other, card = _person("other@example.test", "Other Writer")
    assign_role(card, Role.JOURNALIST, scope_festival_id=elsewhere.pk)
    for client in (APIClient(), fan, other):
        assert client.get(f"{FAIR}photos/front/").status_code in (401, 403)
        assert client.get(f"{FAIR}photos/front/count/").status_code in (401, 403)
        assert choose(client, (theirs, "NEW", "ON")).status_code in (401, 403)
    assert photo_ids() == []
    boss = _person("boss@example.test", "Boss", Role.ADMIN)[0]
    for client in (boss, make_admin(event)[0], writer):
        res = client.get(f"{FAIR}photos/front/")
        assert (res.status_code, res["Cache-Control"]) == (200, "private, no-store")
    # A photo of another event is not chosen here.
    group = m.EventCategory.objects.create(
        module=make_game(elsewhere, "Talks", template_type="JUDGE_RUBRIC"), name="All"
    )
    entry = m.EventRegistration.objects.create(category=group, member=songs[0].member)
    foreign = m.EntryPhoto.objects.create(registration=entry)
    choose(writer, (str(foreign.pk), "NEW", "ON"))
    foreign.refresh_from_db()
    assert foreign.front == "NEW"


def test_two_people_choose_at_the_same_time(event, songs, fan, writer) -> None:  # noqa: ANN001
    one, two = (add(fan, songs[n]).json()["id"] for n in (0, 1))
    admin, _ = make_admin(event)
    choose(writer, (one, "NEW", "ON"), (two, "NEW", "OFF"))
    # The page of the admin still shows both as new. What the journalist decided stays.
    after = choose(admin, (one, "NEW", "OFF"), (two, "NEW", "ON")).json()
    assert [p["id"] for p in after["on"]] == [one]
    assert [p["id"] for p in after["other"]] == [two]
    assert photo_ids() == [one]


def test_undo_and_a_photo_taken_off_by_mistake(event, songs, fan, writer) -> None:  # noqa: ANN001
    old, new = (add(fan, songs[n]).json()["id"] for n in (0, 1))
    choose(writer, (old, "NEW", "ON"), (new, "NEW", "OFF"))
    choose(writer, (old, "ON", "NEW"), (new, "OFF", "NEW"))
    assert m.EntryPhoto.objects.filter(front="NEW", front_at=None).count() == 2
    assert photo_ids() == []

    now = timezone.now()
    choose(writer, (old, "NEW", "ON"))
    put(old, now - 90 * MINUTE)
    choose(writer, (new, "NEW", "ON"))
    choose(writer, (old, "ON", "OFF"))
    assert photo_ids() == [new]
    assert HistoryEntry.objects.filter(action="photo.front_off").count() == 2
    # Put back, it stands where it stood, and is not "new" for everybody again.
    choose(writer, (old, "OFF", "ON"))
    assert photo_ids() == [new, old]


def test_a_photo_with_a_problem_leaves_the_front_page(event, songs, writer) -> None:  # noqa: ANN001
    boss, card = _person("boss@example.test", "Boss", Role.ADMIN)
    ids = [add(writer, songs[n]).json()["id"] for n in (0, 1, 2)]
    path = "/api/v1/entry-photos/{}/"
    assert APIClient().post(path.format(ids[0]) + "report/").status_code == 204
    assert photo_ids() == [ids[2], ids[1]]
    # Choosing says nothing about a report: the first one hides at once also here.
    assert m.EntryPhoto.objects.get(pk=ids[1]).checked is False
    boss.post(path.format(ids[0]) + "decide/", {"decision": "SHOW"}, format="json")
    assert len(photo_ids()) == 3
    boss.post(path.format(ids[1]) + "decide/", {"decision": "HIDE"}, format="json")
    assert photo_ids() == [ids[2], ids[0]]
    assert writer.delete(path.format(ids[2])).status_code == 204
    assert photo_ids() == [ids[0]]
    m.PhotoStop.objects.create(festival=event, registration=songs[0], stopped_by=card)
    assert photo_ids() == []


def test_photos_of_one_programme_that_came_together_are_one_card(event, songs, writer) -> None:  # noqa: ANN001
    _, dances = make_songs(event, "Dances", 1)
    ids = [add(writer, e).json()["id"] for e in (*songs, dances[0], songs[0])]
    now = timezone.now()
    for photo_id, ago in zip(ids, (70, 60, 41, 50, 10), strict=True):
        put(photo_id, now - ago * MINUTE)
    first, dance, second = ids[:3], ids[3], ids[4]
    found = cards("PHOTOS")
    assert [[p["id"] for p in c["photos"]] for c in found] == [[second], first[::-1], [dance]]
    # The key stays when a card grows, so that the page knows it again.
    assert [c["key"] for c in found] == [f"photos-{i}" for i in (second, first[0], dance)]


# ---- The other cards ---------------------------------------------------------------------------


def test_a_result_is_told_once(event) -> None:  # noqa: ANN001
    now = timezone.now()
    draw = make_knockout(make_game(event, name_hi="जाल"))
    finish(draw["one"], "B", now - 50 * MINUTE)
    finish(draw["two"], "A", now - 40 * MINUTE)
    (card,) = cards()
    assert card["key"] == f"results-{draw['one'].pk}"
    assert [r["id"] for r in card["results"]] == [str(draw["two"].pk), str(draw["one"].pk)]
    assert card["results"][1] | {"at": "", "id": ""} == {
        "id": "",
        "at": "",
        "game": "Net game",
        "game_hi": "जाल",
        "outcome": "WON",
        "winner": "Open player 2",
        "winner_hi": "",
        "loser": "Open player 1",
        "loser_hi": "",
        "score": "15–21, 9–21",
        "words": "",
    }
    # Something between two results parts them.
    post_news(event, now - 45 * MINUTE)
    assert [c["kind"] for c in cards()] == ["RESULTS", "NEWS", "RESULTS"]

    # News that announced a match does not tell its result.
    ahead = post_news(event, now - 300 * MINUTE, match=draw["one"], kind="COMING")
    assert [c["kind"] for c in cards()] == ["RESULTS", "NEWS", "RESULTS", "NEWS"]
    ahead.delete()

    # News about a match tells its result, and the winners tell that of the final.
    post_news(event, now - 30 * MINUTE, match=draw["one"])
    final = draw["final"]
    final.side_a_registration = draw["one"].side_b_registration
    final.side_b_registration = draw["two"].side_a_registration
    finish(final, "A", now - 20 * MINUTE)
    found = cards()
    assert [c["kind"] for c in found] == ["WINNERS", "NEWS", "RESULTS", "NEWS"]
    assert [r["id"] for r in found[2]["results"]] == [str(draw["two"].pk)]
    prize = found[0]["winners"]
    assert [(p["rank"], p["name"]) for p in prize["places"]] == [
        (1, "Open player 2"),
        (2, "Open player 3"),
        (3, "Open player 1"),
        (3, "Open player 4"),
    ]
    assert (prize["final"]["id"], prize["final"]["score"]) == (str(final.pk), "21–15, 21–9")
    # The time of the final, not of the last change of the list.
    m.EventCategory.objects.update(updated_at=now - timedelta(days=3))
    (row,) = winners.festival_winners(event)
    assert row["decided_at"] == final.ended_at
    assert [w["category_id"] for w in APIClient().get(f"{FAIR}live/").json()["highlights"]] == [
        str(final.category_id)
    ]


def play_to_the_end(
    event: m.Festival, semis: datetime, last: datetime, name: str = "Net game"
) -> None:
    draw = make_knockout(make_game(event, name))
    finish(draw["one"], "A", semis - 30 * MINUTE)
    finish(draw["two"], "A", semis)
    final = draw["final"]
    final.side_a_registration = draw["one"].side_a_registration
    final.side_b_registration = draw["two"].side_a_registration
    finish(final, "B", last)


def test_winners_belong_to_the_day_of_the_final(event) -> None:  # noqa: ANN001
    begins, _ = day_window(today())
    play_to_the_end(event, begins - 60 * MINUTE, timezone.now())
    assert [c["kind"] for c in cards()] == ["WINNERS"]
    before = cards(day=str(today() - timedelta(days=1)))
    assert [(c["kind"], len(c["results"])) for c in before] == [("RESULTS", 2)]


def test_winners_of_the_last_evening_stay_until_four(event, monkeypatch) -> None:  # noqa: ANN001
    event.end_date = today()
    event.save()
    late = local(event.end_date, 23, 30)
    play_to_the_end(event, late - 60 * MINUTE, late)
    # Half past midnight, half past 3 and half past 4.
    for hours, expected in ((1, ("during", 1)), (4, ("during", 1)), (5, ("after", 0))):
        monkeypatch.setattr(timezone, "now", lambda hours=hours: late + timedelta(hours=hours))
        cache.clear()
        feed = APIClient().get(f"{FAIR}live/").json()
        assert (feed["phase"], len(feed["highlights"])) == expected, hours


def test_the_live_list_has_only_the_newest_winners(event) -> None:  # noqa: ANN001
    now = timezone.now()
    for ago in (40, 10, 30, 20):
        play_to_the_end(event, now - 60 * MINUTE, now - ago * MINUTE, f"Over {ago} minutes ago")
    feed = APIClient().get(f"{FAIR}live/").json()
    assert [w["module_name"] for w in feed["highlights"]] == [
        f"Over {ago} minutes ago" for ago in (10, 20, 30)
    ]


def test_scores_read_right_in_any_language(event) -> None:  # noqa: ANN001
    def one(payload: dict[str, Any], side: str = "B", style: str = "GENERIC_SCORE", **more: Any):  # noqa: ANN202
        m.ActivityModule.objects.filter(festival=event).delete()
        match = make_knockout(make_game(event, template_type=style))["one"]
        finish(match, side, score_payload=payload, **more)
        (row,) = cards("RESULTS")[0]["results"]
        return row["outcome"], row["winner"][-1], row["score"], row["words"]

    points = {"score_a": 30, "score_b": 42, "summary": "30 – 42 Points"}
    assert one(points) == ("WON", "2", "42–30", "")
    assert one({"score_a": 2, "score_b": 2}, "", is_draw=True) == ("DRAW", "1", "2–2", "")
    walkover = {"summary": "Walkover — Open player 1"}
    assert one(walkover, "A", status="WALKOVER") == ("WALKOVER", "1", "", "")
    quick = {"quick": True, "summary": "Open player 2 won"}
    assert one(quick, style="WIN_DRAW_LOSS") == ("WON", "2", "", "")
    said = {"quick": True, "summary": "Hurt hand"}
    assert one(said, style="WIN_DRAW_LOSS") == ("WON", "2", "", "Hurt hand")
    innings = [
        {"side": "A", "runs": 98, "wickets": 9, "overs": "10.0"},
        {"side": "B", "runs": 99, "wickets": 2, "overs": "8.3"},
    ]
    full = {"innings": innings, "mode": "QUICK", "summary": "B won by 8 wickets"}
    assert one(full, style="CRICKET_INNINGS")[2:] == ("99/2 (8.3) – 98/9 (10.0)", "")
    told = {"innings": [], "mode": "QUICK", "summary": "Won by 8 runs"}
    assert one(told, style="CRICKET_INNINGS")[2:] == ("", "Won by 8 runs")


def test_unfinished_byes_and_results_to_come_are_not_there(event) -> None:  # noqa: ANN001
    draw = make_knockout(make_game(event))
    finish(draw["one"], "A", score_payload={"bye": True})
    finish(draw["two"], "", score_payload={"result_later": True})
    assert cards() == []


def test_posted_winners_of_a_stage_programme_and_notices(event, songs) -> None:  # noqa: ANN001
    now = timezone.now()
    group = songs[0].category
    for rank, entry in enumerate(songs, start=1):
        m.CategoryPodium.objects.create(category=group, rank=rank, registration=entry)
    assert cards() == []
    group.winners_published, group.winners_published_at = True, now - 5 * MINUTE
    group.save()
    m.EventNotice.objects.create(festival=event, text="Lunch", text_hi="भोजन")
    m.EventNotice.objects.create(festival=event, text="Gone", is_removed=True)
    notice, prize = cards()
    assert (notice["kind"], notice["notice"]["text_hi"]) == ("NOTICE", "भोजन")
    assert prize["winners"]["places"][0] | {"registration_id": ""} == {
        "rank": 1,
        "registration_id": "",
        "name": "Songs solo player 1",
        "name_hi": "नाम 0",
        "village": "Rampura",
        "village_hi": "रामपुरा",
        "note": "",
    }
    assert prize["winners"]["final"] is None


def test_the_winners_stand_in_the_first_story_about_them(event, songs) -> None:  # noqa: ANN001
    now = timezone.now()
    group = songs[0].category
    for rank, entry in enumerate(songs, start=1):
        m.CategoryPodium.objects.create(category=group, rank=rank, registration=entry)
    group.winners_published, group.winners_published_at = True, now - 50 * MINUTE
    group.save()
    play_to_the_end(event, now - 90 * MINUTE, now - 40 * MINUTE)
    final = m.Match.objects.get(ended_at=now - 40 * MINUTE)
    assert [c["kind"] for c in cards()] == ["WINNERS", "WINNERS", "RESULTS"]

    words = {"body": "The winners in a sentence.", "body_hi": "एक वाक्य में विजेता।"}
    by_site = {"site_words": ["body", "body_hi"], **words}
    first = post_news(event, now - 30 * MINUTE, kind="WINNER", category=group, **by_site)
    again = post_news(event, now - 20 * MINUTE, kind="WINNER", category=group, **by_site)
    ended = post_news(event, now - 10 * MINUTE, kind="CLOSE", match=final, **words)
    # News that it comes says nothing about the winners.
    post_news(event, now - 60 * MINUTE, kind="COMING", category=group)
    found = cards()
    assert [c["kind"] for c in found] == ["NEWS"] * 4 + ["RESULTS"]
    assert [c["winners"] and len(c["winners"]["places"]) for c in found[:4]] == [4, None, 3, None]
    assert found[0]["winners"]["final"]["id"] == str(final.pk)
    # The sentence of the site names the same people as the list. What a person wrote stays.
    assert [c["news"]["body"] for c in found[:3]] == [words["body"], words["body"], ""]
    assert found[2]["news"]["body_hi"] == ""

    # A story on top of the page stands outside of the list, so its winners stay in the list.
    again.delete()
    m.NewsPost.objects.filter(pk=first.pk).update(pinned_until=now + 60 * MINUTE)
    assert [c["kind"] for c in cards()] == ["NEWS", "NEWS", "WINNERS", "NEWS", "RESULTS"]
    assert [c["winners"] and c["winners"]["category_id"] for c in cards("NEWS")] == [
        str(final.category_id),
        None,
        None,
    ]
    # A story that is taken down leaves the winners there.
    m.NewsPost.objects.filter(pk=ended.pk).update(state="HIDDEN")
    assert [c["kind"] for c in cards()] == ["NEWS", "WINNERS", "WINNERS", "NEWS", "RESULTS"]


# ---- The day -----------------------------------------------------------------------------------


def test_the_evening_ends_at_four_in_the_morning(event) -> None:  # noqa: ANN001
    begins, _ = day_window(today())
    late, early = begins - 5 * MINUTE, begins - timedelta(hours=20)
    kept = [post_news(event, at) for at in (late, early)]
    long_ago = post_news(event, begins - timedelta(days=9))
    page = look()
    yesterday = str(today() - timedelta(days=1))
    # Nothing of today yet: people see what there was last.
    assert (page["day"], page["earlier"]) == (yesterday, None)
    assert [c["news"]["id"] for c in page["cards"]] == [str(p.pk) for p in kept]
    now = post_news(event, timezone.now())
    page = look()
    assert (page["day"], page["earlier"]) == (str(today()), yesterday)
    assert [c["news"]["id"] for c in page["cards"]] == [str(now.pk)]
    assert [c["news"]["id"] for c in look(day=yesterday)["cards"]] == [str(p.pk) for p in kept]
    # Weeks before the event are no part of it, and neither is tomorrow.
    assert str(long_ago.pk) not in json.dumps(look(day=str(today() - timedelta(days=9))))
    assert look(day=str(today() + timedelta(days=1)))["cards"] == []
    assert look(day="nonsense")["day"] == str(today())


def test_before_the_event_the_news_of_every_day_is_there(event) -> None:  # noqa: ANN001
    """A site admin can show the coverage early. When the event begins, only its own days count."""
    event.start_date, event.end_date = (today() + timedelta(days=n) for n in (1, 2))
    event.save()
    new, old = (post_news(event, timezone.now() - timedelta(days=n)) for n in (0, 9))
    page = look()
    nine_days_ago = str(today() - timedelta(days=9))
    assert (page["day"], page["earlier"]) == (str(today()), nine_days_ago)
    assert [c["news"]["id"] for c in page["cards"]] == [str(new.pk)]
    page = look(day=nine_days_ago)
    assert [c["news"]["id"] for c in page["cards"]] == [str(old.pk)]
    assert page["earlier"] is None
    event.start_date = today()
    event.save()
    assert (look()["day"], look()["earlier"]) == (str(today()), None)
    assert look(day=nine_days_ago)["cards"] == []


def test_a_phone_that_has_it_all_gets_a_short_answer(event) -> None:  # noqa: ANN001
    now = timezone.now()
    for n in range(4):
        post_news(event, now - n * MINUTE)
    page = look(limit=3)
    assert (len(page["cards"]), page["more"]) == (3, True)
    assert look(limit=3, v=page["version"]) == {"version": page["version"], "unchanged": True}
    # More cards are asked for: that is another answer.
    more = look(limit=10, v=page["version"])
    assert (len(more["cards"]), more["more"]) == (4, False)
    post_news(event)
    assert look(limit=3, v=page["version"])["unchanged"] is False
    for odd in ("0", "-1", "x", ""):
        assert len(look(limit=odd)["cards"]) == 5


# ---- Private details, and the load -------------------------------------------------------------


def test_nothing_private_and_nothing_of_a_hidden_event(event, songs, fan, writer) -> None:  # noqa: ANN001
    now = timezone.now()
    theirs = add(fan, songs[0]).json()["id"]
    add(writer, songs[1])
    choose(writer, (theirs, "NEW", "ON"))
    draw = make_knockout(make_game(event))
    finish(draw["one"], at=now - MINUTE)
    line = m.PunchLine.objects.filter(kind="MOMENT")[0]
    body = {"id": str(uuid.uuid4()), "kind": "MOMENT", "line": str(line.pk), "photo": _photo()}
    assert writer.post(f"{FAIR}news/", body, format="multipart").status_code == 201
    m.NewsPost.objects.update(state="POSTED", posted_at=now)
    m.EventNotice.objects.create(festival=event, text="Lunch")
    group = songs[0].category
    m.CategoryPodium.objects.create(category=group, rank=1, registration=songs[2])
    m.EventCategory.objects.filter(pk=group.pk).update(
        winners_published=True, winners_published_at=now
    )
    page = look()
    assert {c["kind"] for c in page["cards"]} == set(coverage.KINDS)
    _no_private(page)
    text = json.dumps(page, ensure_ascii=False)
    phones = [p.phone for p in type(songs[0].member).objects.exclude(phone="") if p.phone]
    for secret in (*SECRETS, *phones, "Fan One", "Writer One", "private/", "added_by", "author"):
        assert secret not in text, secret

    # Everybody may see the photos in it, also the one of the news, without signing in.
    news_id = next(c["news"]["id"] for c in page["cards"] if c["news"])
    visitor = APIClient()
    for path in (f"news/{news_id}/photo/", f"entry-photos/{theirs}/"):
        assert visitor.get(f"/api/v1/{path}?size=small").status_code == 200
    event.is_published = False
    event.save()
    assert visitor.get(f"{FAIR}coverage/").status_code == 404
    assert make_admin(event)[0].get(f"{FAIR}coverage/").status_code == 200


# ---- The link to one photo, or to the winners of one group -------------------------------------


def link(kind: str, item: Any, client: APIClient | None = None, slug: str = "fair") -> Any:
    cache.clear()
    path = f"/api/v1/festivals/{slug}/coverage/{kind}/{item}/"
    return (client or APIClient()).get(path)


def test_a_shared_photo_stands_first_and_the_others_of_its_card_follow(
    event, songs, fan, writer
) -> None:  # noqa: ANN001
    ids = [add(writer, song).json()["id"] for song in songs]
    (card,) = cards("PHOTOS")
    assert [p["id"] for p in card["photos"]] == ids[::-1]
    for asked in ids:
        found = link("photos", asked).json()
        assert found["card"]["key"] == card["key"]
        assert found["photo"] == {"kind": "ENTRY", "id": asked, "key": ""}
        others = [p for p in card["photos"] if p["id"] != asked]
        assert found["card"]["photos"][1:] == others
        assert found["card"]["photos"][0]["id"] == asked
    # Hours later the same programme is another card.
    put(ids[0], timezone.now() - 5 * 60 * MINUTE)
    assert [p["id"] for p in link("photos", ids[0]).json()["card"]["photos"]] == [ids[0]]
    # The day before stands no more on the front page, and its links still open.
    yesterday = timezone.now() - timedelta(days=1)
    put(ids[1], yesterday)
    found = link("photos", ids[1]).json()["card"]
    at = datetime.fromisoformat(found["at"])
    assert (len(found["photos"]), day_of(at)) == (1, today() - timedelta(days=1))

    # One that nobody chose stands alone. Who sends its link has picked it, so its picture has it.
    theirs = add(fan, songs[0]).json()["id"]
    found = link("photos", theirs).json()
    assert [p["id"] for p in found["card"]["photos"]] == [theirs]
    assert found["photo"] == {"kind": "ENTRY", "id": theirs, "key": ""}
    assert m.EntryPhoto.objects.get(pk=theirs).front_at is None


def test_the_link_of_a_photo_that_is_gone(event, songs, writer) -> None:  # noqa: ANN001
    boss, card = _person("boss@example.test", "Boss", Role.ADMIN)
    ids = [add(writer, song).json()["id"] for song in songs]
    path = "/api/v1/entry-photos/{}/"
    assert APIClient().post(path.format(ids[0]) + "report/").status_code == 204
    # The others stay, without it.
    assert [link("photos", i).status_code for i in ids] == [404, 200, 200]
    assert ids[0] not in link("photos", ids[1]).content.decode()
    assert boss.delete(path.format(ids[1])).status_code == 204
    m.PhotoStop.objects.create(festival=event, registration=songs[2], stopped_by=card)
    assert [link("photos", i).status_code for i in ids] == [404] * 3
    for kind, item in (("photos", uuid.uuid4()), ("winners", uuid.uuid4()), ("news", ids[0])):
        assert link(kind, item).status_code == 404


def test_the_link_to_the_winners_of_one_group(event) -> None:  # noqa: ANN001
    begins, _ = day_window(today())
    play_to_the_end(event, begins - 60 * MINUTE, begins - 30 * MINUTE, "Cup")
    play_to_the_end(event, timezone.now() - 60 * MINUTE, timezone.now(), "Other cup")
    draw = make_knockout(make_game(event, "Open cup"))
    group = m.EventCategory.objects.get(module__name="Cup")
    # Of yesterday, with its final, as it stood on the front page then.
    (there,) = (
        c for c in look(day=str(today() - timedelta(days=1)))["cards"] if c["kind"] == "WINNERS"
    )
    assert there["winners"]["final"]["score"] == "15–21, 9–21"
    assert link("winners", group.pk).json()["card"] == there
    # Nobody has won there yet.
    assert link("winners", draw["one"].category_id).status_code == 404


def test_a_league_has_winners_and_no_final(event) -> None:  # noqa: ANN001
    group, rows = make_songs(event, "League", 2, template_type="SETS_POINTS")
    m.EventCategory.objects.filter(pk=group.pk).update(format="ROUND_ROBIN")
    for turn in (1, 2):
        match = m.Match.objects.create(
            category=group,
            side_a_registration=rows[0],
            side_b_registration=rows[1],
            round_number=turn,
        )
        finish(match, "B", timezone.now() - (5 - turn) * MINUTE)
    prize, results = cards()
    assert (prize["kind"], prize["winners"]["final"]) == ("WINNERS", None)
    assert len(results["results"]) == 2
    assert link("winners", group.pk).json()["card"] == prize


def test_a_link_shows_nothing_private_and_nothing_of_a_hidden_event(
    event, songs, fan, writer
) -> None:  # noqa: ANN001
    group = songs[0].category
    m.CategoryPodium.objects.create(category=group, rank=1, registration=songs[0])
    m.EventCategory.objects.filter(pk=group.pk).update(
        winners_published=True, winners_published_at=timezone.now()
    )
    items = [
        ("photos", add(writer, songs[0]).json()["id"]),
        ("photos", add(fan, songs[1]).json()["id"]),
        ("winners", str(group.pk)),
    ]
    m.Festival.objects.create(title="Other", slug="other", is_published=True)
    phones = [p.phone for p in type(songs[0].member).objects.exclude(phone="") if p.phone]
    for item in items:
        res = link(*item)
        assert res.status_code == 200
        _no_private(res.json())
        text = res.content.decode()
        for secret in (*SECRETS, *phones, "Fan One", "Writer One", "private/", "added_by"):
            assert secret not in text, secret
        # It belongs to its event, and to no other.
        assert link(*item, slug="other").status_code == 404
    event.is_published = False
    event.save()
    admin = make_admin(event)[0]
    for item in items:
        assert [link(*item, client).status_code for client in (None, fan, admin)] == [404, 404, 200]


def test_a_link_asks_the_database_a_few_times_only(event, songs, writer) -> None:  # noqa: ANN001
    """However many photos the card has, and however many groups the event."""

    def queries() -> dict[str, int]:
        found = {}
        group = m.EventCategory.objects.get(module__name="First cup")
        for kind, item in (("photos", first), ("winners", group.pk)):
            with CaptureQueriesContext(connection) as seen:
                assert coverage.LINKS[kind](event, item)
            found[kind] = len(seen)
        return found

    first = uuid.UUID(add(writer, songs[0], side=60).json()["id"])
    add_winners(event, "First")
    before = queries()
    for song in (*songs, *songs):
        add(writer, song, side=60)
    add_winners(event, "Second")
    assert len(link("photos", first).json()["card"]["photos"]) == 7
    assert queries() == before


def add_winners(event: m.Festival, name: str) -> None:
    """One group of each kind that has winners, and one of each that has none yet."""
    now = timezone.now()
    play_to_the_end(event, now - 60 * MINUTE, now, f"{name} cup")
    finish(make_knockout(make_game(event, f"{name} open cup"))["one"])
    for number, game in enumerate(("posted", "ranks", "not posted")):
        group, rows = make_songs(event, f"{name} {game}")
        for rank, row in enumerate(rows, start=1):
            if number:
                m.PerformanceEntry.objects.create(
                    category=group, registration=row, order_number=9 - rank, final_rank=rank
                )
            else:
                m.CategoryPodium.objects.create(category=group, registration=row, rank=rank)
        if number < 2:
            m.EventCategory.objects.filter(pk=group.pk).update(
                winners_published=True, winners_published_at=now
            )


def test_places_of_many_groups_are_those_of_each_group(event) -> None:  # noqa: ANN001
    add_winners(event, "First")
    for name in ("Over", "Open", "Later"):
        league = make_songs(event, f"{name} league", 2, template_type="SETS_POINTS")
        m.EventCategory.objects.filter(pk=league[0].pk).update(format="ROUND_ROBIN")
        for turn in range(2):
            match = m.Match.objects.create(
                category=league[0],
                side_a_registration=league[1][0],
                side_b_registration=league[1][1],
            )
            if name == "Later" and turn:
                finish(match, score_payload={"result_later": True})
            elif name != "Open" or not turn:
                finish(match, "B")
    groups = m.EventCategory.objects.filter(module__festival=event).select_related("module")
    together = winners.podiums(groups)
    assert together == {g.pk: found for g in groups if (found := winners.category_podium(g))}
    named = {g.module.name: [p["name"][-1] for p in together.get(g.pk, [])] for g in groups}
    assert named == {
        "First cup": ["3", "1", "2", "4"],
        "First open cup": [],
        "First posted": ["1", "2", "3"],
        "First ranks": ["1", "2", "3"],
        "First not posted": [],
        "Over league": ["2", "1"],
        "Open league": [],
        "Later league": [],
    }


def test_more_to_show_does_not_ask_the_database_more_often(event, songs, writer) -> None:  # noqa: ANN001
    """The real event has a hundred groups, and phones ask for these lists all the time."""
    game = make_game(event)

    def queries() -> dict[str, int]:
        found = {}
        for make in (
            coverage.build,
            live.build_feed,
            winners.festival_winners,
            winners.festival_has_winners,
            sections_of,
            setup.dashboard,
        ):
            with CaptureQueriesContext(connection) as seen:
                make(event)
            found[make.__name__] = len(seen)
        return found

    def more(name: str) -> None:
        add_winners(event, name)
        group = m.EventCategory.objects.create(module=game, name="Friendly", format="MANUAL")
        pair = [
            m.EventRegistration.objects.create(category=group, member=s.member) for s in songs[:2]
        ]
        for _ in range(3):
            match = m.Match.objects.create(
                category=group, side_a_registration=pair[0], side_b_registration=pair[1]
            )
            finish(match)
            post_news(event, match=match)
            finish(m.Match.objects.create(category=group, side_a_registration=pair[0]))
            m.EventNotice.objects.create(festival=event, text="Lunch", module=game)
        for song in songs:
            add(writer, song, side=60)

    more("First")
    first, before = queries(), len(coverage.build(event)["cards"])
    more("Second")
    more("Third")
    assert len(coverage.build(event)["cards"]) > before
    assert queries() == first


# ---- What else came with it --------------------------------------------------------------------


def test_the_board_has_names_in_hindi(event, songs) -> None:  # noqa: ANN001
    group = songs[0].category
    m.PerformanceEntry.objects.create(category=group, registration=songs[0], status="PERFORMING")
    game = make_game(event, live_status="LIVE")
    draw = make_knockout(game)
    draw["one"].side_a_registration.member.full_name_hi = "पहला"
    draw["one"].side_a_registration.member.save()
    act(make_admin(event)[0], "START", draw["one"])
    live = {i["kind"]: i for i in APIClient().get(f"{FAIR}live/").json()["live"]}
    assert live["performance"]["performer_name_hi"] == "नाम 0"
    assert (live["match"]["side_a_name_hi"], live["match"]["side_b_name_hi"]) == ("पहला", "")

    # The page of the match calls them the same, and says what staff wrote instead of a score.
    def page(match: m.Match) -> tuple[str, str, str]:
        found = APIClient().get(f"/api/v1/matches/{match.pk}/scorecard/").json()
        return found["side_a_name_hi"], found["side_b_name_hi"], found["words"]

    assert page(draw["one"]) == ("पहला", "", "")
    assert page(draw["final"]) == ("", "", "")
    finish(draw["two"], score_payload={"quick": True, "summary": "Hurt hand"})
    assert page(draw["two"]) == ("", "", "Hurt hand")
    walkover = {"status": "WALKOVER", "score_payload": {"summary": "Walkover — Player 3"}}
    finish(draw["two"], version=draw["two"].version + 1, **walkover)
    assert page(draw["two"]) == ("", "", "")


def test_a_result_entered_in_control_is_there(event) -> None:  # noqa: ANN001
    admin, _ = make_admin(event)
    draw = make_knockout(make_game(event))
    assert act(admin, "RESULT", draw["one"], **won("B"))["status"] != "REJECTED"
    ((row,),) = (c["results"] for c in cards("RESULTS"))
    assert (row["winner"], row["score"]) == ("Open player 2", "21–15, 21–15")


def test_an_upright_photo_is_as_wide_as_the_others_in_lists() -> None:
    def tall(width: int, height: int) -> tuple[int, tuple[int, int]]:
        out = io.BytesIO()
        Image.new("RGB", (width, height)).save(out, format="JPEG")
        photo = ContentFile(out.getvalue())
        return ratio_of(photo), Image.open(small_copy(photo)).size

    assert tall(1500, 2000) == (75, (640, 853))
    assert tall(2000, 1500) == (133, (640, 480))
    assert tall(2000, 3)[0] == 1000


def test_a_site_admin_decides_when_visitors_see_the_coverage(fan, writer) -> None:  # noqa: ANN001
    path = "/api/v1/site/"

    def now() -> tuple[bool, bool]:
        site = APIClient().get(path).json()
        return site["coverage_front_page"], site["coverage_always"]

    assert now() == (True, False)  # By itself, on event days.
    boss = _person("boss@example.test", "Boss", Role.ADMIN)[0]
    for shown, always in ((True, True), (False, False)):
        change = {"coverage_front_page": shown, "coverage_always": always}
        before = now()
        for other in (APIClient(), fan, writer):
            assert other.patch(path, change, format="json").status_code == 403
        assert now() == before
        assert boss.patch(path, change, format="json").status_code == 200
        assert now() == (shown, always)
        # The settings of the site are another form. What it does not name stays.
        assert boss.patch(path, {"short_name": "S"}, format="multipart").status_code == 200
        assert now() == (shown, always)
    # A page of an older version has a switch, and it knows only the first field.
    old_switch = {"coverage_front_page": "true"}
    assert boss.patch(path, old_switch, format="multipart").status_code == 200
    assert now() == (True, False)


# ---- Spec 079: all of these photos on one page, and the group that is on now ---------------------


def gallery(client: APIClient | None = None) -> list[dict[str, Any]]:
    cache.clear()
    res = (client or APIClient()).get(f"{FAIR}photos/gallery/")
    assert res.status_code == 200, res.content
    assert "no-store" in res["Cache-Control"]
    return res.json()


def test_the_gallery_has_the_photos_of_the_front_page_and_nothing_private(  # noqa: ANN201
    event,  # noqa: ANN001
    songs,  # noqa: ANN001
    fan,  # noqa: ANN001
    writer,  # noqa: ANN001
):
    assert gallery() == []
    of_fan = add(fan, songs[0], side=60).json()["id"]
    first, second = (add(writer, s, side=60).json()["id"] for s in songs[:2])
    # Nobody has chosen the one of the fan: it stays on the page of the participant.
    assert [p["id"] for p in gallery()] == [second, first]
    choose(writer, (of_fan, "NEW", "ON"))
    assert [p["id"] for p in gallery()] == [of_fan, second, first]
    row = gallery()[0]
    assert (row["name_hi"], row["village"], row["number"]) == (
        "नाम 0",
        "Rampura",
        person_number(songs[0].member),
    )
    _no_private(gallery())
    assert not [s for s in (*SECRETS, "Fan One", "Writer One") if s in str(gallery())]

    APIClient().post(f"/api/v1/entry-photos/{first}/report/")
    choose(writer, (of_fan, "ON", "OFF"))
    assert [p["id"] for p in gallery()] == [second]
    m.Festival.objects.filter(pk=event.pk).update(is_published=False)
    assert APIClient().get(f"{FAIR}photos/gallery/").status_code == 404


def test_the_gallery_asks_the_database_a_few_times_only(event, songs, writer) -> None:  # noqa: ANN001
    def queries() -> int:
        cache.clear()
        with CaptureQueriesContext(connection) as seen:
            gallery()
        return len(seen)

    add(writer, songs[0], side=60)
    before = queries()
    for song in songs:
        add(writer, song, side=60)
    assert queries() == before


def test_a_game_says_which_group_is_on_now(event) -> None:  # noqa: ANN001
    game = make_game(event, "Cup")
    women = m.EventCategory.objects.create(module=game, name="Women", format="MANUAL")
    men = m.EventCategory.objects.create(module=game, name="Men", format="MANUAL")
    match = m.Match.objects.create(category=men, round_label="Final", round_number=1)

    def ask() -> tuple[dict[str, bool], int]:
        with CaptureQueriesContext(connection) as seen:
            res = APIClient().get(f"{FAIR}modules/{game.slug}/")
        assert res.status_code == 200, res.content
        return {c["name"]: c["on_now"] for c in res.json()["categories"]}, len(seen)

    groups, before = ask()
    assert groups == {"Women": False, "Men": False}
    match.status = m.Match.Status.IN_PROGRESS
    match.save()
    assert ask()[0] == {"Women": False, "Men": True}
    match.status = m.Match.Status.COMPLETED
    match.save()
    assert ask()[0] == {"Women": False, "Men": False}
    # One more group is no more questions.
    m.EventCategory.objects.create(module=game, name="Children", format="MANUAL")
    assert ask()[1] == before
    assert women.pk


def test_a_programme_on_the_stage_is_on_now(event, songs) -> None:  # noqa: ANN001
    group = songs[0].category

    def on_now() -> bool:
        res = APIClient().get(f"{FAIR}modules/{group.module.slug}/")
        return next(c["on_now"] for c in res.json()["categories"] if c["id"] == str(group.pk))

    assert not on_now()
    m.EventCategory.objects.filter(pk=group.pk).update(stage_started_at=timezone.now())
    assert on_now()
    m.EventCategory.objects.filter(pk=group.pk).update(stage_over_at=timezone.now())
    assert not on_now()
