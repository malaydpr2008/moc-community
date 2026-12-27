"""Spec 080: the site writes the story, and nobody types a name, a score or a link.
Made-up people only."""

from __future__ import annotations

import json
import uuid
from datetime import date, timedelta
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import RoleAssignment
from accounts.services.person_numbers import person_number
from accounts.tests.test_member_register import _person
from events import models as m
from events.services import news, news_words
from events.services.current import today
from events.services.event_days import day_window
from events.tests.control_client import make_admin, make_entries, make_game, make_knockout
from events.tests.test_coverage import event, fan, finish, songs, writer  # noqa: F401
from events.tests.test_entry_photos import SECRETS, add
from events.tests.test_link_cards import plan, rank
from events.tests.test_news import _apart, _boss, _decide, _line, _photo, _writer, env  # noqa: F401
from events.tests.test_site_layout import _no_private

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role
NEWS = "/api/v1/festivals/fair/news/"
WORDS = ["heading", "heading_hi", "body", "body_hi"]


def send(client: APIClient, kind: str, about: Any = None, **more: Any) -> Any:
    """`about`: what the news is about. Without `site_words` the site writes everything."""
    types = {
        m.Match: "match",
        m.EventCategory: "category",
        m.PerformanceEntry: "performance",
        m.EventRegistration: "entry",
        m.ActivityModule: "game",
    }
    body = {"id": str(uuid.uuid4()), "kind": kind, "photo": _photo(60), "site_words": WORDS} | more
    if about is not None:
        body["subject_type"] = types.get(type(about), "day")
        body["subject_id"] = str(getattr(about, "pk", about))
    return client.post(NEWS, {k: v for k, v in body.items() if v is not None}, format="multipart")


def sent(client: APIClient, kind: str, about: Any = None, **more: Any) -> m.NewsPost:
    res = send(client, kind, about, **more)
    assert res.status_code == 201, res.content
    return m.NewsPost.objects.get(pk=res.json()["id"])


def read(post: m.NewsPost) -> dict[str, Any]:
    res = APIClient().get(f"/api/v1/news/{post.pk}/")
    assert res.status_code == 200, res.content
    return res.json()


def ready(client: APIClient, **ask: Any) -> dict[str, dict[str, Any]]:
    """The ready stories by their key, in their order."""
    res = client.get(f"{NEWS}write/", ask)
    assert res.status_code == 200, res.content
    return {row["key"]: row for row in res.json()["subjects"]}


def change(client: APIClient, post: m.NewsPost, **words: Any) -> Any:
    post.refresh_from_db()
    body = {"version": post.version, **words}
    return client.patch(f"/api/v1/news/{post.pk}/", body, format="json")


def desk_row(client: APIClient, post: m.NewsPost) -> dict[str, Any]:
    posts = client.get(f"{NEWS}desk/").json()["posts"]
    return next(row for row in posts if row["id"] == str(post.pk))


def trusted() -> APIClient:
    client, card = _person("trusted@example.test", "Trusted")
    RoleAssignment.objects.create(member=card, role=Role.TRUSTED_WRITER)
    return client


# ---- What the site writes ----------------------------------------------------------------------


def test_the_story_of_a_final_in_both_languages(env) -> None:  # noqa: ANN001, F811
    post = sent(_boss(), "WINNER", env["final"])
    assert (post.heading, post.heading_hi) == (
        "The Hoops title goes to Bela",
        "छल्ला का खिताब Bela के नाम",
    )
    assert post.body == "Hoops, Final: Bela (Sagarpur) beat Asha (Rampura) 21–15, 18–21, 21–17."
    assert post.body_hi == (
        "छल्ला, Final: Bela (Sagarpur) ने आशा (Rampura) को 21–15, 18–21, 21–17 से हराया।"
    )


def test_what_a_win_means_stands_in_the_story(event) -> None:  # noqa: ANN001, F811
    draw = make_knockout(make_game(event))
    one, two, final = draw["one"], draw["two"], draw["final"]
    known = news_words.Known(event)

    def words(match: m.Match, **more: Any) -> news_words.Words:
        found = news_words.match_words(m.Match.objects.get(pk=match.pk), known, **more)
        assert found is not None
        return found

    assert news_words.match_words(one, known) is None
    finish(one, "A")
    first = words(one)
    assert first.heading == "Open player 1 in the Net game final"
    assert first.heading_hi == "Net game के फ़ाइनल में Open player 1"
    assert first.body.endswith("beat Open player 2 21–15, 21–9. Next round: Final.")
    final.side_a_registration = two.side_a_registration
    final.save()
    assert words(one).body_hi.endswith("अगला राउंड: Final, सामने Open player 3।")
    assert words(one, close=True).heading == "Open player 1 beat Open player 2 in a close match"

    # A match that nobody played to the end is told as it was, without a word about why.
    finish(two, "B", status="WALKOVER", score_payload={})
    assert "the match was not played to the end" in words(two).body
    assert "मैच पूरा नहीं खेला गया" in words(two).body_hi

    final.side_a_registration, final.side_b_registration = (
        one.side_a_registration,
        two.side_b_registration,
    )
    finish(final, "B")
    last = news_words.match_words(final, news_words.Known(event))
    assert last is not None
    assert last.heading == "The Net game title goes to Open player 4"
    assert last.body.endswith("Third place: Open player 2 and Open player 3.")
    assert last.body_hi.endswith("तीसरा स्थान: Open player 2 और Open player 3।")


def test_a_long_name_never_breaks_a_word(event) -> None:  # noqa: ANN001, F811
    draw = make_knockout(make_game(event, "The long game " * 7))
    final = draw["final"]
    final.side_a_registration = draw["one"].side_a_registration
    card = final.side_a_registration.member
    card.full_name = "Asha of the many names " * 4
    card.save()
    finish(final)
    words = news_words.match_words(final, news_words.Known(event))
    assert words is not None
    for heading in (words.heading, words.heading_hi):
        assert len(heading) <= news_words.HEADING_MAX
        assert "Asha of the many" in heading


def test_innings_are_told_with_runs(event) -> None:  # noqa: ANN001, F811
    draw = make_knockout(make_game(event, "Bat game", template_type="CRICKET_INNINGS"))
    match = finish(
        draw["one"],
        "B",
        score_payload={
            "innings": [
                {"side": "A", "runs": 80, "wickets": 6, "overs": 10},
                {"side": "B", "runs": 81, "wickets": 2, "overs": 9.2},
            ],
            "result_text": "Open player 2 won by 8 wickets",
        },
    )
    words = news_words.match_words(match, news_words.Known(event))
    assert words is not None
    assert "Open player 2 beat Open player 1 by 8 wickets." in words.body
    assert "Open player 2: 81/2 in 9.2 overs. Open player 1: 80/6 in 10 overs." in words.body
    assert "को 8 विकेट से हराया" in words.body_hi


def test_the_words_of_the_site_follow_the_result_until_they_are_posted(env) -> None:  # noqa: ANN001, F811
    writer, boss, final = _writer(env["fair"]), _boss(), env["final"]  # noqa: F811
    # The writer keeps all words of the site but the English text.
    mine = [w for w in WORDS if w != "body"]
    post = sent(writer, "WINNER", final, site_words=mine, body="What a game that was.")
    finish(final, "A")
    row = desk_row(boss, post)
    assert (row["heading"], row["body"]) == (
        "The Hoops title goes to Asha",
        "What a game that was.",
    )
    assert _decide(boss, post, "POST").status_code == 200
    assert read(post)["body_hi"].startswith("छल्ला, Final: आशा (Rampura) ने Bela")

    finish(final, "B")
    assert read(post)["heading"] == "The Hoops title goes to Asha"
    assert desk_row(boss, post)["outdated"] is True
    # One tap, and the site writes it again.
    assert change(boss, post, result="WRITE").status_code == 200
    assert read(post)["heading"] == "The Hoops title goes to Bela"
    assert read(post)["corrected_at"] is not None
    assert desk_row(boss, post)["outdated"] is False

    finish(final, "A")
    assert desk_row(boss, post)["outdated"] is True
    assert change(boss, post, result="KEEP").status_code == 200
    row = desk_row(boss, post)
    assert (row["outdated"], row["heading"]) == (False, "The Hoops title goes to Bela")


def test_a_corrected_word_belongs_to_the_person(env) -> None:  # noqa: ANN001, F811
    writer, final = _writer(env["fair"]), env["final"]  # noqa: F811
    post = sent(writer, "WINNER", final)
    assert change(writer, post, heading="Bela, at last!").status_code == 200
    finish(final, "A")
    row = desk_row(writer, post)
    assert (row["heading"], row["heading_hi"]) == ("Bela, at last!", "छल्ला का खिताब आशा के नाम")
    # Nothing is left without a word and without a photo.
    m.NewsPost.objects.update(photo="", photo_small="")
    empty = dict.fromkeys(WORDS, "")
    assert change(writer, post, **empty).json()["code"] == "words_missing"


def test_a_story_with_words_goes_without_a_photo_and_without_a_line(env) -> None:  # noqa: ANN001, F811
    boss = _boss()
    post = sent(boss, "WINNER", env["final"], photo=None)
    assert (post.photo.name, post.line) == ("", "")
    assert read(post)["photo"] == "NONE"
    assert send(boss, "WINNER", env["final"], photo=None, site_words=None).json()["code"] == (
        "photo_missing"
    )
    # What nobody knows is not written by the site.
    assert send(boss, "NOTICE").json()["code"] == "result_missing"
    assert send(boss, "REPORT").json()["code"] == "subject_missing"
    assert send(boss, "REPORT", "tomorrow").json()["code"] == "subject_missing"
    assert send(boss, "REPORT", today() - timedelta(days=9)).json()["code"] == "result_missing"


def test_a_story_needs_a_headline_in_one_language(env) -> None:  # noqa: ANN001, F811
    boss, words = _boss(), {"site_words": None, "body": "The hall is full."}
    for kind in ("MOMENT", "NOTICE"):
        assert send(boss, kind, **words).json()["code"] == "heading_missing"
    post = sent(boss, "MOMENT", **words, heading_hi="हॉल भर गया")
    assert (post.heading, post.heading_hi) == ("", "हॉल भर गया")
    assert change(boss, post, heading_hi="").json()["code"] == "heading_missing"
    # A ready line is a headline too.
    sent(boss, "MOMENT", **words, line=_line("A moment to remember"))


# ---- Ready stories -----------------------------------------------------------------------------


def test_winners_come_first_and_what_was_told_last(event, songs, writer) -> None:  # noqa: ANN001, F811
    draw = make_knockout(make_game(event))
    group = songs[0].category
    now = timezone.now()
    finish(draw["one"], "A", now - timedelta(minutes=9))
    draw["final"].side_a_registration = draw["one"].side_a_registration
    finish(draw["final"], "A", now - timedelta(minutes=5))
    rank(songs, group)
    rows = ready(writer)
    keys = [f"category:{group.pk}", f"match:{draw['final'].pk}", f"match:{draw['one'].pk}"]
    assert list(rows)[:3] == keys
    assert not any(row["told"] for row in rows.values())
    # Somebody writes about the winners: the others stand in front now.
    first = rows[keys[0]]["stories"][0]
    assert first["heading"] == "First place in Songs goes to Songs solo player 1"
    assert first["heading_hi"] == "Songs में पहला स्थान नाम 0 के नाम"
    sent(writer, first["kind"], group, line=first["line"])
    rows = ready(writer)
    assert list(rows)[:2] == keys[1:] and list(rows)[-1] == keys[0]
    assert rows[keys[0]]["told"] is True


def test_a_story_that_is_ready_can_be_sent_as_it_is(event, songs, writer) -> None:  # noqa: ANN001, F811
    """What the page shows is what the site writes when it is sent."""
    draw = make_knockout(make_game(event))
    finish(draw["one"], "B")
    draw["two"].scheduled_at = timezone.now() + timedelta(hours=2)
    draw["two"].save()
    rank(songs, songs[0].category)
    m.PerformanceEntry.objects.create(
        category=songs[1].category, registration=songs[1], status="COMPLETED"
    )
    rows = ready(writer).values()
    assert {row["type"] for row in rows} == {"match", "category", "performance", "game", "day"}
    assert {s["kind"] for row in rows for s in row["stories"]} == set(m.NewsKind.values)
    for row in rows:
        for story in row["stories"]:
            if story["kind"] == "NOTICE":
                # What it says only its writer knows, also which ready line fits.
                assert not any(story[key] for key in ("line", *WORDS))
                continue
            body = {
                "id": str(uuid.uuid4()),
                "kind": story["kind"],
                "subject_type": row["type"],
                "subject_id": row["id"],
                "site_words": [w for w in WORDS if story[w]],
                "photo": _photo(60),
            } | ({"line": story["line"]} if story["line"] else {})
            res = writer.post(NEWS, body, format="multipart")
            assert res.status_code == 201, (row, res.content)
            assert {w: res.json()[w] for w in WORDS} == {w: story[w] for w in WORDS}


def test_a_link_opens_the_story_that_somebody_meant(event, songs, writer) -> None:  # noqa: ANN001, F811
    draw = make_knockout(make_game(event))
    group = songs[0].category

    def start(**ask: Any) -> Any:
        res = writer.get(f"{NEWS}write/", ask).json()
        key = res["start"]
        assert key is None or key in {row["key"] for row in res["subjects"]}
        return key

    assert start() is None
    assert start(match="nonsense") is None and start(group=uuid.uuid4()) is None
    assert start(group=group.pk) is None  # Nobody has won there yet.
    finish(draw["one"])
    assert start(match=draw["one"].pk) == f"match:{draw['one'].pk}"
    photo = add(writer, songs[1], side=60).json()["id"]
    assert start(photo=photo) == f"entry:{songs[1].pk}"
    rank(songs, group)
    assert start(group=group.pk) == f"category:{group.pk}"
    first = add(writer, songs[0], side=60).json()["id"]
    assert start(photo=first) == f"category:{group.pk}"
    # The winners of a knockout are the story of its final.
    draw["final"].side_a_registration = draw["one"].side_a_registration
    finish(draw["final"])
    assert start(group=draw["final"].category_id) == f"match:{draw['final'].pk}"


def test_people_are_found_by_name_and_village(event, songs, writer, fan) -> None:  # noqa: ANN001, F811
    def found(q: str) -> list[str]:
        res = writer.get(f"{NEWS}write/people/", {"q": q})
        _no_private(res.json())
        assert not any(secret in res.content.decode() for secret in SECRETS)
        return [row["title"] for row in res.json()["subjects"]]

    assert found("player 3") == ["Songs solo player 3"]
    assert found("नाम 0") == ["Songs solo player 1"]
    assert len(found("rampura")) == 3
    # Nobody finds somebody by what is private.
    for private in ("98765", "Secret", "2015", "a", ""):
        assert found(private) == []
    for other in (fan, APIClient()):
        assert other.get(f"{NEWS}write/people/", {"q": "player"}).status_code in (401, 403)


def test_a_moment_with_somebody_who_takes_part(event, songs, writer) -> None:  # noqa: ANN001, F811
    photo = add(writer, songs[0], side=300).json()["id"]
    row = next(
        r
        for r in writer.get(f"{NEWS}write/people/", {"q": "player 1"}).json()["subjects"]
        if r["id"] == str(songs[0].pk)
    )
    assert row["photos"] == [photo]
    assert row["stories"][0]["heading"] == "Songs solo player 1 in Songs"
    # This heading alone says nothing: a photo, or the words of a person, make it a story.
    alone = {"photo": None, "site_words": ["heading", "heading_hi"]}
    assert send(writer, "MOMENT", songs[0], **alone).json()["code"] == "photo_missing"
    sent(writer, "MOMENT", songs[0], **alone, body="Everybody sang with her.")
    post = sent(
        writer,
        "MOMENT",
        songs[0],
        photo=None,
        entry_photo=photo,
        site_words=["heading", "heading_hi"],
    )
    # A copy of its own: the other one can go.
    assert post.photo.name.startswith("private/news/") and post.photo_ratio == 200
    m.EntryPhoto.objects.all().delete()
    assert post.photo.storage.exists(post.photo.name)
    gone = send(writer, "MOMENT", songs[0], photo=None, entry_photo=photo)
    assert (gone.status_code, gone.json()["code"]) == (409, "photo_gone")


# ---- What comes next ---------------------------------------------------------------------------


def test_what_comes_next_is_announced_until_it_begins(event, songs, writer) -> None:  # noqa: ANN001, F811
    draw = make_knockout(make_game(event))
    match, group = draw["one"], songs[0].category
    match.scheduled_at = timezone.now() + timedelta(hours=2)
    match.save()
    boss = make_admin(event)[0]
    rows = ready(writer)
    assert rows[f"next:{match.pk}"]["stories"][0]["heading"] == (
        "Net game, Semi-final: Open player 1 against Open player 2"
    )
    # The final has no players yet.
    assert f"next:{draw['final'].pk}" not in rows
    post = sent(writer, "COMING", match)
    assert _decide(boss, post, "POST").status_code == 200
    shown = read(post)
    assert shown["begins_at"] and shown["place"] == "Court 1"
    assert shown["event_id"] == str(event.pk)  # For the button of the media team.
    assert (shown["facts"]["match"]["status"], shown["facts"]["match"]["score"]) == (
        "SCHEDULED",
        "",
    )
    # The time is not in the words: it can change.
    assert not any(
        char.isdigit() for char in shown["body"].replace("player 1", "").replace("2", "")
    )
    # News that it comes is no news about how it ended.
    waits = sent(writer, "COMING", match)
    finish(match)
    assert ready(writer)[f"match:{match.pk}"]["told"] is False
    row = _decide(boss, waits, "POST")
    assert (row.status_code, row.json()["code"]) == (409, "begun")
    m.NewsPost.objects.filter(pk=post.pk).update(version=9)
    shown = read(post)
    assert (shown["begins_at"], shown["facts"]["match"]["score"]) == (None, "21–15, 21–9")
    assert send(writer, "COMING", match).json()["code"] == "begun"

    programme = sent(boss, "COMING", group)
    assert programme.heading == "Coming up: Songs"
    assert (programme.body, programme.body_hi) == ("Participants: 3.", "प्रतिभागी: 3।")
    assert read(programme)["facts"]["winners"] is None
    rank(songs, group)
    m.NewsPost.objects.filter(pk=programme.pk).update(version=9)
    assert len(read(programme)["facts"]["winners"]["places"]) == 3


def test_the_plan_says_when_and_where_a_programme_begins(event, songs, writer) -> None:  # noqa: ANN001, F811
    # The third day of this event is tomorrow.
    plan(event, 3, 18, "Main stage", category=songs[0].category)
    row = ready(writer).get(f"next:{songs[0].category_id}")
    begins = day_window(today() + timedelta(days=1))[0] + timedelta(hours=14)
    if begins - timezone.now() <= timedelta(hours=36):
        assert row and row["at"]
    post = sent(make_admin(event)[0], "COMING", songs[0].category)
    for shown in (read(post), read(post)["facts"]["programme"]):
        assert shown["place"] == "Main stage"
    assert read(post)["facts"]["programme"]["on_now"] is False


# ---- A whole day -------------------------------------------------------------------------------


def test_the_day_with_all_its_winners(event, songs, writer) -> None:  # noqa: ANN001, F811
    draw = make_knockout(make_game(event))
    finish(draw["one"])
    draw["final"].side_a_registration = draw["one"].side_a_registration
    finish(draw["final"])
    rank(songs, songs[0].category)
    m.EventCategory.objects.filter(winners_published=True).update(
        winners_published_at=timezone.now()
    )
    boss = make_admin(event)[0]
    post = sent(boss, "REPORT", today())
    # Yesterday was the first day of this event.
    assert (post.heading, post.heading_hi) == ("Day 2: all winners", "दिन 2: सभी विजेता")
    lines = post.body.split("\n")
    assert lines[0] == "Matches decided: 2."
    assert sorted(lines[1:]) == ["Net game: Open player 1", "Songs: Songs solo player 1"]
    assert "Songs: नाम 0" in post.body_hi
    winners = read(post)["facts"]["day"]["winners"]
    assert len(winners) == 2 and winners[0]["first"][0]["number"].startswith("P-")
    assert desk_row(boss, post)["outdated"] is False
    finish(draw["final"], "A", winner_registration=draw["two"].side_a_registration)
    assert desk_row(boss, post)["outdated"] is True


def test_a_day_has_its_number_or_its_date(event) -> None:  # noqa: ANN001, F811
    """Some games are played before the event begins. That is not "Day 1"."""
    first = event.start_date = date(2027, 1, 2)
    event.end_date = first + timedelta(days=1)
    assert news_words.day_name(event, first + timedelta(days=1)) == ("Day 2", "दिन 2")
    assert news_words.day_name(event, first - timedelta(days=1)) == ("1 January", "1 जनवरी")
    event.end_date = first
    assert news_words.day_name(event, first) == ("2 January", "2 जनवरी")


# ---- Facts -------------------------------------------------------------------------------------


def test_the_facts_are_those_of_now(event, songs, writer) -> None:  # noqa: ANN001, F811
    draw, boss = make_knockout(make_game(event)), make_admin(event)[0]
    one = finish(draw["one"], "B")
    post = sent(boss, "WINNER", one)
    match = read(post)["facts"]["match"]
    assert [(s["name"], s["won"]) for s in match["sides"]] == [
        ("Open player 2", True),
        ("Open player 1", False),
    ]
    assert (match["place"], match["round_label"], match["score"]) == (
        "Court 1",
        "Semi-final",
        "15–21, 9–21",
    )
    assert match["sides"][0]["number"] == person_number(one.side_b_registration.member)
    assert read(post)["facts"]["winners"] is None

    act = m.PerformanceEntry.objects.create(
        category=songs[1].category, registration=songs[1], status="COMPLETED", title_or_topic="Rain"
    )
    stage = sent(boss, "STAGE", act)
    assert stage.body == "Songs solo player 2 (Rampura) took part in Songs with “Rain”."
    assert stage.body_hi == "Songs में नाम 1 (रामपुरा) की प्रस्तुति: “Rain”।"
    assert read(stage)["facts"]["entry"]["rank"] is None
    rank(songs, songs[0].category)
    m.NewsPost.objects.filter(pk=stage.pk).update(version=9)
    assert read(stage)["facts"]["entry"]["rank"] == 2


def test_public_stories_have_nothing_private(event, songs, writer) -> None:  # noqa: ANN001, F811
    boss = make_admin(event)[0]
    draw = make_knockout(make_game(event))
    finish(draw["one"])
    act = m.PerformanceEntry.objects.create(
        category=songs[0].category, registration=songs[0], status="COMPLETED"
    )
    rank(songs, songs[0].category)
    about = {
        "WINNER": songs[0].category,
        "CLOSE": draw["one"],
        "STAGE": act,
        "MOMENT": songs[0],
        "REPORT": today(),
        "COMING": draw["two"],
    }
    posts = [sent(boss, kind, item) for kind, item in about.items()]
    texts = [json.dumps(read(post)) for post in posts]
    texts += [APIClient().get(NEWS).content.decode(), json.dumps(ready(writer))]
    for text in texts:
        _no_private(json.loads(text))
        for private in (*SECRETS, "+9198765", "Kavya", "private/", "author", "example.test"):
            assert private not in text


# ---- Who may -----------------------------------------------------------------------------------


def test_whoever_sent_it_corrects_it_and_takes_it_back_while_it_waits(  # noqa: ANN201
    env,  # noqa: ANN001, F811
    django_capture_on_commit_callbacks,  # noqa: ANN001
):
    mine, other, boss = _writer(env["fair"]), _writer(env["fair"], "o@example.test"), _boss()
    post = sent(mine, "WINNER", env["final"])
    row = desk_row(mine, post)
    assert (row["may_change"], row["may_decide"]) == (True, ["REFUSE"])
    for client in (other, APIClient()):
        assert change(client, post, heading="No").status_code in (401, 403)
        assert _decide(client, post, "REFUSE").status_code in (401, 403)
    assert _decide(mine, post, "POST").status_code == 403
    assert change(mine, post, heading="Yes").status_code == 200
    with django_capture_on_commit_callbacks(execute=True):
        assert _decide(mine, post, "REFUSE").status_code == 200
    post.refresh_from_db()
    assert (post.state, post.photo.name) == ("REFUSED", "")
    assert desk_row(mine, post)["may_change"] is False
    # Once it is posted, only the admins change it.
    again = sent(mine, "WINNER", env["final"])
    _decide(boss, again, "POST")
    assert change(mine, again, heading="No").status_code == 403
    assert desk_row(mine, again)["may_decide"] == []
    # Somebody who is no journalist any more changes nothing.
    third = sent(mine, "WINNER", env["final"])
    RoleAssignment.objects.filter(role=Role.JOURNALIST).delete()
    assert change(mine, third, heading="No").status_code == 403


def test_a_trusted_journalist_takes_down_what_they_posted(env) -> None:  # noqa: ANN001, F811
    client, boss = trusted(), _boss()
    post = sent(client, "WINNER", env["final"])
    assert change(client, post, heading="Better").status_code == 200
    assert _decide(client, post, "HIDE").status_code == 200
    assert APIClient().get(f"/api/v1/news/{post.pk}/").status_code == 404
    assert _decide(client, post, "SHOW").status_code == 200
    # What an admin took down stays down.
    assert _decide(boss, post, "HIDE").status_code == 200
    assert _decide(client, post, "SHOW").status_code == 403
    assert desk_row(client, post)["may_decide"] == []
    until = {"version": 1, "until": "TODAY"}
    assert client.post(f"/api/v1/news/{post.pk}/pin/", until, format="json").status_code == 403


# ---- The list ----------------------------------------------------------------------------------


def pin(client: APIClient, post: m.NewsPost, until: str) -> Any:
    post.refresh_from_db()
    body = {"version": post.version, "until": until}
    return client.post(f"/api/v1/news/{post.pk}/pin/", body, format="json")


def test_one_story_stands_on_top_until_its_time_is_over(event, songs, writer) -> None:  # noqa: ANN001, F811
    from django.core.cache import cache

    boss = make_admin(event)[0]
    first, second = (sent(boss, "MOMENT", song) for song in songs[:2])

    def top() -> list[Any]:
        cache.clear()
        page = APIClient().get(NEWS).json()["pinned"]
        front = APIClient().get("/api/v1/festivals/fair/coverage/").json()["pinned"]
        assert (page and page["id"]) == (front and front["id"])
        return [page and page["id"], [p["pinned"] for p in APIClient().get(NEWS).json()["posts"]]]

    assert top() == [None, [False, False]]
    assert pin(boss, first, "TODAY").status_code == 200
    assert top() == [str(first.pk), [False, True]]
    first.refresh_from_db()
    assert first.pinned_until == day_window(today())[1]
    # Another one takes its place.
    assert pin(boss, second, "EVENT").status_code == 200
    assert top() == [str(second.pk), [True, False]]
    second.refresh_from_db()
    assert second.pinned_until == day_window(event.end_date)[1]
    # An earlier day of the front page has nothing on top.
    earlier = APIClient().get(f"/api/v1/festivals/fair/coverage/?day={event.start_date}").json()
    assert earlier["pinned"] is None
    m.NewsPost.objects.update(pinned_until=timezone.now() - timedelta(seconds=1))
    assert top() == [None, [False, False]]
    # What is taken down does not come back on top.
    assert pin(boss, second, "TOMORROW").status_code == 200
    _decide(boss, second, "HIDE")
    assert pin(boss, second, "TODAY").json()["code"] == "changed"
    _decide(boss, second, "SHOW")
    assert top()[0] is None
    assert pin(writer, first, "TODAY").status_code == 403
    assert pin(boss, first, "TODAY").status_code == pin(boss, first, "OFF").status_code == 200
    assert top()[0] is None


def test_the_list_of_one_game(event, songs, writer) -> None:  # noqa: ANN001, F811
    boss = make_admin(event)[0]
    module = make_game(event, name_hi="जाल")
    make_game(event, "Quiet game")
    draw = make_knockout(module)
    finish(draw["one"])
    act = m.PerformanceEntry.objects.create(
        category=songs[0].category, registration=songs[0], status="COMPLETED"
    )
    of_net = [sent(boss, "WINNER", draw["one"]), sent(boss, "MOMENT", module)]
    of_songs = [sent(boss, "STAGE", act), sent(boss, "MOMENT", songs[1])]
    sent(boss, "NOTICE", site_words=None, heading="Lunch")

    def ids(**ask: Any) -> set[str]:
        return {p["id"] for p in APIClient().get(NEWS, ask).json()["posts"]}

    page = APIClient().get(NEWS).json()
    assert page["games"] == [
        {"slug": songs[0].category.module.slug, "name": "Songs", "name_hi": ""},
        {"slug": module.slug, "name": "Net game", "name_hi": "जाल"},
    ] or [g["slug"] for g in page["games"]] == [module.slug, songs[0].category.module.slug]
    assert page["kinds"] == ["WINNER", "STAGE", "MOMENT", "NOTICE"]
    assert ids(game=module.slug) == {str(p.pk) for p in of_net}
    assert ids(game=songs[0].category.module.slug) == {str(p.pk) for p in of_songs}
    assert ids(game=module.slug, kind="WINNER") == {str(of_net[0].pk)}
    assert ids(game="quiet-game") == set()
    assert len(ids(game="'; --")) == 5


def test_more_news_asks_the_database_no_more_often(event, songs, writer) -> None:  # noqa: ANN001, F811
    from django.core.cache import cache

    boss = make_admin(event)[0]

    def more(n: int) -> None:
        draw = make_knockout(make_game(event, f"Game {n}"))
        finish(draw["one"], "A")
        draw["final"].side_a_registration = draw["one"].side_a_registration
        finish(draw["final"], "A")
        row = make_entries(songs[0].category, 1)[0]
        act = m.PerformanceEntry.objects.create(
            category=row.category, registration=row, status="COMPLETED"
        )
        coming = draw["two"]
        coming.scheduled_at = timezone.now() + timedelta(hours=1)
        coming.save()
        about = (
            ("WINNER", draw["final"]),
            ("CLOSE", draw["one"]),
            ("STAGE", act),
            ("MOMENT", row),
            ("COMING", coming),
        )
        for kind, item in about:
            for client in (boss, writer):
                sent(client, kind, item, photo=_photo(60) if kind == "MOMENT" else None)

    def queries(path: str) -> int:
        cache.clear()
        client = APIClient() if path == NEWS else boss
        with CaptureQueriesContext(connection) as seen:
            assert client.get(path).status_code == 200
        return len(seen)

    more(0)
    paths = (NEWS, f"{NEWS}desk/", f"{NEWS}write/", f"{NEWS}write/people/?q=player")
    before = [queries(path) for path in paths]
    for n in (1, 2):
        more(n)
    after = [queries(path) for path in paths]
    assert after == before, dict(zip(paths, zip(before, after, strict=True), strict=True))


def test_two_entries_that_become_one_keep_their_news(event, songs, writer) -> None:  # noqa: ANN001, F811
    from events.services import entry_photos

    post = sent(writer, "MOMENT", songs[0])
    entry_photos.move_all(songs[0], songs[1])
    songs[0].delete()
    post.refresh_from_db()
    assert post.entry == songs[1]


def test_a_line_is_chosen_for_its_kind(env) -> None:  # noqa: ANN001, F811
    boss = _boss()
    wrong = send(boss, "WINNER", env["final"], line=_line("Good to know"))
    assert wrong.json()["code"] == "line_missing"
    right = sent(boss, "WINNER", env["final"], line=_line("Well done"))
    assert (right.line, right.line_hi) == ("Well done, Bela!", "बहुत खूब, Bela!")
    assert str(right) == "The Hoops title goes to Bela"


def test_the_words_never_say_today_or_a_verb_that_does_not_fit(event, songs) -> None:  # noqa: ANN001, F811
    """A story is read later too, and fits one person, a pair and a team."""
    draw = make_knockout(make_game(event))
    finish(draw["one"])
    known = news.Known(event)
    rank(songs, songs[0].category)
    group = m.EventCategory.objects.select_related("module").get(pk=songs[0].category_id)
    found = [
        news_words.match_words(draw["one"], known),
        news_words.match_words(draw["one"], known, close=True),
        news_words.category_words(group, news.Known(event)),
        news_words.entry_words(songs[0], group, known),
        news_words.coming_match_words(draw["two"], known),
        news_words.game_words(group.module),
        news_words.day_words(event, today(), known),
    ]
    for words in found:
        assert words is not None
        english, hindi = f"{words.heading} {words.body}", f"{words.heading_hi} {words.body_hi}"
        assert "today" not in english.lower() and "आज" not in hindi
        assert not {"wins", "plays", "takes", "is", "has"} & set(english.replace(".", "").split())
        assert "{" not in english + hindi
