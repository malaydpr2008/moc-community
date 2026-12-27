"""Spec 078: what the pictures of links say, and whose photos stand in them. Made-up people only."""

# ruff: noqa: ANN001, F811 (fixtures, some of another file)

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import MemberProfile
from accounts.services.person_numbers import person_number
from accounts.tests.test_member_register import _person
from events import models as m
from events.services import link_cards
from events.services.control_board import kept_plan
from events.services.current import today
from events.tests.control_client import local, make_admin, make_entries, make_game, make_knockout
from events.tests.test_coverage import (  # noqa: F401
    FAIR,
    MINUTE,
    _apart,
    event,
    fan,
    finish,
    link,
    post_news,
    put,
    songs,
    writer,
)
from events.tests.test_entry_photos import SECRETS, add
from events.tests.test_site_layout import _no_private
from events.tests.test_stage import make_songs

pytestmark = pytest.mark.django_db
Entry = m.EventRegistration
ANY = "news/any.jpg"


def ask(path: str, client: APIClient | None = None) -> Any:
    from django.core.cache import cache

    cache.clear()
    return (client or APIClient()).get(f"{FAIR}{path}/card/")


def person(entry: Entry) -> dict[str, Any]:
    res = ask(f"people/{person_number(entry.member)}")
    assert res.status_code == 200, res.content
    return res.json()


def programme(module: m.ActivityModule) -> dict[str, Any]:
    res = ask(f"modules/{module.slug}")
    assert res.status_code == 200, res.content
    return res.json()


def rank(entries: list[Entry], group: m.EventCategory) -> None:
    for place, entry in enumerate(entries, start=1):
        m.CategoryPodium.objects.create(category=group, rank=place, registration=entry)
    m.EventCategory.objects.filter(pk=group.pk).update(
        winners_published=True, winners_published_at=timezone.now()
    )


def entry_photo(photo_id: str) -> dict[str, str]:
    return {"kind": "ENTRY", "id": photo_id, "key": ""}


def news_photo(post: m.NewsPost) -> dict[str, str]:
    return {"kind": "NEWS", "id": str(post.pk), "key": post.photo.name.rsplit("/", 1)[-1][:8]}


def plan(event: m.Festival, day: int, hour: int, title: str, **block: Any) -> None:
    track = m.ScheduleTrack.objects.create(
        festival=event, title=title, day_number=day, planned_start_time=f"{hour:02d}:00"
    )
    m.ScheduleBlock.objects.create(track=track, **block)


# ---- One participant ---------------------------------------------------------------------------


def test_a_participant_with_everything_they_do(event, songs) -> None:
    first = songs[0]
    group, _ = make_songs(event, "Drawing", 1)
    Entry.objects.create(category=group, member=first.member)
    m.EventCategory.objects.create(module=group.module, name="Juniors", format="MANUAL")
    card = person(first)
    assert (card["name"], card["name_hi"]) == ("Songs solo player 1", "नाम 0")
    assert (card["village"], card["village_hi"]) == ("Rampura", "रामपुरा")
    # A group nobody is entered in does not make its name worth telling.
    assert [(e["game"], e["group"], e["team"], e["rank"]) for e in card["entries"]] == [
        ("Drawing", "", "", None),
        ("Songs", "", "", None),
    ]
    assert (card["on_now"], card["next"], card["photo"]) == (False, None, None)

    rank([first, songs[1]], first.category)
    assert [(e["game"], e["rank"]) for e in person(first)["entries"]] == [
        ("Drawing", None),
        ("Songs", 1),
    ]
    # On the stage now.
    m.PerformanceEntry.objects.create(category=group, registration=group.registrations.last())
    group.performances.update(status="PERFORMING")
    assert [person(e)["on_now"] for e in songs[:2]] == [True, False]


def test_the_next_time_and_place_of_a_participant(event, songs) -> None:
    """It is 9 in the evening of the second day; the event has one more."""
    draw = make_knockout(make_game(event, "Net game"))
    match, player = draw["one"], draw["one"].side_a_registration
    found = person(player)["next"]
    assert datetime.fromisoformat(found["at"]) == match.scheduled_at
    assert (found["place"], found["place_hi"]) == ("Court 1", "")
    # When it should have begun already, nobody knows when it does.
    m.Match.objects.filter(pk=match.pk).update(scheduled_at=timezone.now() - MINUTE)
    assert person(player)["next"] is None

    # A programme has its time from the plan of the days.
    group = songs[0].category
    plan(event, 3, 11, "Main stage", category=group)
    found = person(songs[0])["next"]
    assert datetime.fromisoformat(found["at"]) == local(today() + timedelta(days=1), 11)
    assert found["place"] == "Main stage"
    assert programme(group.module)["next"] == found
    m.EventCategory.objects.filter(pk=group.pk).update(stage_over_at=timezone.now())
    assert person(songs[0])["next"] is None


def test_only_photos_that_somebody_chose_stand_beside_a_participant(
    event,
    songs,
    fan,
    writer,
) -> None:
    entry = songs[0]
    theirs = add(fan, entry).json()["id"]
    assert person(entry)["photo"] is None
    chosen = add(writer, entry).json()["id"]
    add(writer, songs[1])
    put(chosen, timezone.now() - 20 * MINUTE)
    assert person(entry)["photo"] == entry_photo(chosen)

    # A newer one of the news about their performance, when everybody may see it.
    act = m.PerformanceEntry.objects.create(category=entry.category, registration=entry)
    post = post_news(event, performance=act, photo=ANY, photo_public=False)
    assert person(entry)["photo"] == entry_photo(chosen)
    m.NewsPost.objects.filter(pk=post.pk).update(photo_public=True)
    assert person(entry)["photo"] == news_photo(post)
    m.NewsPost.objects.filter(pk=post.pk).update(state="HIDDEN")
    assert person(entry)["photo"] == entry_photo(chosen)
    # Somebody reports it, and it is gone here too. The one that nobody chose never comes.
    assert APIClient().post(f"/api/v1/entry-photos/{chosen}/report/").status_code == 204
    assert person(entry)["photo"] is None
    assert link("photos", theirs).json()["photo"] == entry_photo(theirs)


def test_the_photo_of_a_match_stands_beside_who_won_it_alone(event) -> None:
    match = finish(make_knockout(make_game(event, "Net game"))["one"])
    post = post_news(event, match=match, photo=ANY, photo_public=True)
    m.NewsPost.objects.filter(pk=post.pk).update(kind="WINNER")
    winner, loser = match.side_a_registration, match.side_b_registration
    assert (person(winner)["photo"], person(loser)["photo"]) == (news_photo(post), None)

    # A team won: the photo may show any of its players.
    player = MemberProfile.objects.create(full_name="Team Player", village_unit="Rampura")
    team = m.Team.objects.create(category=match.category, name="Red team", name_hi="लाल टीम")
    m.TeamMember.objects.create(team=team, member=player)
    Entry.objects.filter(pk=winner.pk).update(member=None, team=team)
    winner.member = player
    card = person(winner)
    assert (card["photo"], card["entries"][0]["team_hi"]) == (None, "लाल टीम")


# ---- One programme -----------------------------------------------------------------------------


def test_a_programme_from_the_plan_to_its_winners(event, songs) -> None:
    group = songs[0].category
    module = group.module
    module.rules_summary, module.rules_summary_hi = "One song, three minutes.", "एक गीत, तीन मिनट।"
    module.save()
    card = programme(module)
    assert (card["game"], card["about"], card["about_hi"]) == (
        "Songs",
        "One song, three minutes.",
        "एक गीत, तीन मिनट।",
    )
    assert (card["entries"], card["on_now"], card["on_stage"], card["winners"]) == (
        3,
        False,
        "",
        [],
    )

    # In drawing everybody works at once, so nobody is on the stage.
    m.EventCategory.objects.filter(pk=group.pk).update(stage_started_at=timezone.now())
    assert (programme(module)["on_now"], programme(module)["on_stage"]) == (True, "")
    act = m.PerformanceEntry.objects.create(category=group, registration=songs[1])
    m.PerformanceEntry.objects.filter(pk=act.pk).update(status="PERFORMING")
    card = programme(module)
    assert (card["on_stage"], card["on_stage_hi"]) == ("Songs solo player 2", "नाम 1")

    m.PerformanceEntry.objects.filter(pk=act.pk).update(status="COMPLETED")
    m.EventCategory.objects.filter(pk=group.pk).update(stage_over_at=timezone.now())
    rank(songs, group)
    card = programme(module)
    assert card["on_now"] is False
    assert [(w["rank"], w["name_hi"], w["group"]) for w in card["winners"]] == [
        (1, "नाम 0", ""),
        (2, "नाम 1", ""),
        (3, "नाम 2", ""),
    ]
    # With two lists: the first of each, and whose list it is.
    juniors = m.EventCategory.objects.create(module=module, name="Juniors", format="MANUAL")
    small = make_entries(juniors, 2)
    rank(small, juniors)
    assert [(w["rank"], w["name"], w["group"]) for w in programme(module)["winners"]] == [
        (1, "Juniors player 1", "Juniors"),
        (1, "Songs solo player 1", "Songs solo"),
    ]


def test_photos_of_a_programme_are_chosen_ones_of_different_entries(
    event,
    songs,
    fan,
    writer,
) -> None:
    module = songs[0].category.module
    add(fan, songs[0])
    assert programme(module)["photos"] == []
    ids = [add(writer, song).json()["id"] for song in (songs[0], songs[0], songs[1], songs[2])]
    for n, photo in enumerate(ids):
        put(photo, timezone.now() - (40 - n) * MINUTE)
    # The older one of the first entry stays out.
    assert programme(module)["photos"] == [entry_photo(i) for i in (ids[3], ids[2], ids[1])]
    post = post_news(event, category=songs[0].category, photo=ANY, photo_public=True)
    assert programme(module)["photos"][0] == news_photo(post)
    # News of another programme does not come here.
    other, _ = make_songs(event, "Drawing", 1)
    post_news(event, category=other, photo=ANY, photo_public=True)
    assert [p["kind"] for p in programme(module)["photos"]] == ["NEWS", "ENTRY", "ENTRY"]


# ---- Winners -----------------------------------------------------------------------------------


def test_the_photo_of_the_winner_comes_from_the_news_first(
    event,
    songs,
    fan,
    writer,
) -> None:
    group = songs[0].category
    rank(songs, group)
    add(fan, songs[0])
    add(writer, songs[1])
    assert link("winners", group.pk).json()["photo"] is None  # Of the second, or not chosen.
    chosen = add(writer, songs[0]).json()["id"]
    assert link("winners", group.pk).json()["photo"] == entry_photo(chosen)
    post = post_news(
        event, timezone.now() - 60 * MINUTE, category=group, photo=ANY, photo_public=True
    )
    # A nice moment is not about who won.
    assert link("winners", group.pk).json()["photo"] == entry_photo(chosen)
    m.NewsPost.objects.filter(pk=post.pk).update(kind="WINNER")
    assert link("winners", group.pk).json()["photo"] == news_photo(post)
    m.NewsPost.objects.filter(pk=post.pk).update(photo_public=False)
    assert link("winners", group.pk).json()["photo"] == entry_photo(chosen)


def test_the_photo_of_a_final_and_not_of_a_match_before(event) -> None:
    draw = make_knockout(make_game(event, "Net game"))
    for match in (draw["one"], draw["two"]):
        finish(match)
    final = draw["final"]
    final.side_a_registration = draw["one"].side_a_registration
    final.side_b_registration = draw["two"].side_a_registration
    finish(final)
    before, last = (
        post_news(event, match=match, photo=ANY, photo_public=True)
        for match in (draw["one"], final)
    )
    m.NewsPost.objects.update(kind="WINNER")
    m.NewsPost.objects.filter(pk=before.pk).update(posted_at=timezone.now() + MINUTE)
    assert link("winners", final.category_id).json()["photo"] == news_photo(last)


def test_a_match_has_the_photo_of_the_news_about_its_end(event) -> None:
    draw = make_knockout(make_game(event, "Net game"))
    match = draw["one"]

    def photo() -> Any:
        from django.core.cache import cache

        cache.clear()
        return APIClient().get(f"/api/v1/matches/{match.pk}/scorecard/").json()["photo"]

    post = post_news(event, match=match, photo=ANY, photo_public=True)
    m.NewsPost.objects.filter(pk=post.pk).update(kind="WINNER")
    assert photo() is None  # Nobody has won yet.
    finish(match)
    assert photo() == news_photo(post)
    for change in ({"photo_public": False}, {"photo_public": True, "kind": "MOMENT"}):
        m.NewsPost.objects.filter(pk=post.pk).update(**change)
        assert photo() is None, change


def test_the_link_of_a_photo_says_which_place_it_got(event, songs, fan) -> None:
    ids = [add(fan, song).json()["id"] for song in songs[:2]]
    assert [link("photos", i).json()["rank"] for i in ids] == [None, None]
    rank([songs[1]], songs[0].category)
    assert [link("photos", i).json()["rank"] for i in ids] == [None, 1]
    assert link("winners", songs[0].category_id).json()["rank"] is None


# ---- Who may see it ----------------------------------------------------------------------------


def test_a_card_shows_nothing_private_and_nothing_of_a_hidden_event(
    event,
    songs,
    fan,
    writer,
) -> None:
    number = person_number(songs[0].member)
    paths = (f"people/{number}", f"modules/{songs[0].category.module.slug}")
    add(writer, songs[0])
    add(fan, songs[0])
    rank(songs, songs[0].category)
    phones = [p.phone for p in MemberProfile.objects.exclude(phone="") if p.phone]
    for path in paths:
        res = ask(path)
        assert res.status_code == 200
        _no_private(res.json())
        text = res.content.decode()
        for secret in (*SECRETS, *phones, "Fan One", "Writer One", "private/", "added_by"):
            assert secret not in text, secret

    # Somebody who is not in the event, a number that nobody has, and a game of another event.
    guest = _person("guest@example.test", "Guest One")[1]
    m.Festival.objects.create(title="Other", slug="other", is_published=True)
    for path in (f"people/{person_number(guest)}", "people/P-9999", "people/x", "modules/none"):
        assert ask(path).status_code == 404, path
    for path in paths:
        assert APIClient().get(f"/api/v1/festivals/other/{path}/card/").status_code == 404
    # Who withdrew is not in the event any more.
    Entry.objects.filter(pk=songs[1].pk).update(status="WITHDRAWN")
    assert ask(f"people/{person_number(songs[1].member)}").status_code == 404

    event.is_published = False
    event.save()
    admin = make_admin(event)[0]
    for path in paths:
        assert [ask(path, c).status_code for c in (None, fan, admin)] == [404, 404, 200]


def test_a_card_asks_the_database_a_few_times_only(event, songs, writer) -> None:
    """However many programmes, groups and photos there are."""
    group = songs[0].category

    def queries() -> list[int]:
        counts = []
        for make in (
            lambda: link_cards.person_card(event, songs[0].member),
            lambda: link_cards.programme_card(event, group.module),
        ):
            with CaptureQueriesContext(connection) as seen:
                assert make()
            counts.append(len(seen))
        return counts

    kept_plan(event)  # Kept for a minute.
    add(writer, songs[0], side=60)
    rank(songs, group)
    before = queries()
    for n in range(3):
        more, _ = make_songs(event, f"Songs {n}", 2)
        mine = Entry.objects.create(category=more, member=songs[0].member)
        rank([mine], more)
        add(writer, mine, side=60)
        extra = m.EventCategory.objects.create(module=group.module, name=f"G{n}", format="MANUAL")
        rank(make_entries(extra, 2), extra)
    assert queries() == before
