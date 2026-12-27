"""Spec 080: the facts below a story, as they are when somebody reads it: who played, the score,
the place and the time, the winners, the participant. The words of a story can get old, these not.

Only what everybody may read: names, villages, games, places, times and scores.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from core.kept import kept
from events.models import EventCategory, EventRegistration, Festival, Match, NewsKind, NewsPost
from events.models import PerformanceEntry as Performance
from events.services import entry_photos, news
from events.services.control_board import court_of, kept_plan, planned_start, stage_of
from events.services.control_matches import own_words
from events.services.names import entry_name, entry_village
from events.services.news_ideas import matches
from events.services.news_words import Known, day_facts, is_over, round_name, score_digits
from events.services.winners import DONE

KEPT_SECONDS = 10


def cached(post: NewsPost) -> dict[str, Any]:
    """A story in a large chat is opened by many at the same time. A corrected story has another
    version, so nobody gets its old words."""
    key = f"moc_community:story:{post.pk}:{post.version}"
    return kept(key, KEPT_SECONDS, lambda: story(post.pk))


def story(pk: UUID) -> dict[str, Any]:
    post = NewsPost.objects.select_related(*news.SHOWN, "entry__member", "entry__team").get(pk=pk)
    photos = [news.one_more(photo) for photo in post.more_photos.all()]
    return {
        **news.shown(post),
        "event_id": post.festival_id,
        "photo_count": bool(post.photo) + len(photos),
        "photos": photos,
        "facts": facts(post),
    }


def facts(post: NewsPost) -> dict[str, Any]:
    known = Known(post.festival)
    found: dict[str, Any] = dict.fromkeys(("match", "winners", "entry", "programme", "day"))
    group, entry = post.category, post.entry
    if match := matches(post.festival).filter(pk=post.match_id).first():
        found["match"] = _match(match, known)
        if match.status in DONE and known.is_title(match):
            group = match.category
    if post.performance_id is not None:
        who = ("category__module", "member", "team")
        shows = Performance.objects.select_related(*(f"registration__{path}" for path in who))
        entry = shows.get(pk=post.performance_id).registration
    if entry is not None:
        found["entry"] = _entry(entry, known)
    if group is not None:
        found["winners"] = _winners(group, known)
        if found["winners"] is None and post.kind == NewsKind.COMING:
            found["programme"] = _programme(group)
    if post.kind == NewsKind.REPORT and post.day is not None:
        found["day"] = _day(post.festival, post, known)
    return found


def _with_page(entries: Iterable[EventRegistration]) -> dict[UUID, dict[str, str]]:
    """Name and village, and the number of the page of somebody who takes part alone. A team has
    many people, so its name leads nowhere."""
    found = {}
    for entry in entries:
        (name, name_hi), (village, village_hi) = entry_name(entry), entry_village(entry)
        found[entry.pk] = {
            "name": name,
            "name_hi": name_hi,
            "village": village,
            "village_hi": village_hi,
            "number": entry_photos.page_number(entry) if entry.team_id is None else "",
        }
    return found


def _side(match: Match, side: str) -> dict[str, Any]:
    is_a = side == Match.Side.A
    entry = match.side_a_registration if is_a else match.side_b_registration
    won = match.status in DONE and match.winner_side == side
    if entry is not None:
        return {**_with_page([entry])[entry.pk], "won": won}
    label = match.side_a_label if is_a else match.side_b_label
    return {
        **dict.fromkeys(("name", "name_hi"), label),
        **dict.fromkeys(("village", "village_hi", "number"), ""),
        "won": won,
    }


def _match(match: Match, known: Known) -> dict[str, Any]:
    planned = kept_plan(match.category.module.festival).get(match.pk)
    place, place_hi = court_of(match, planned)
    label, label_hi = round_name(match)
    done = match.status in DONE
    # The winner stands first, as the score does.
    order = ("B", "A") if done and match.winner_side == Match.Side.B else ("A", "B")
    coming = match.status == Match.Status.SCHEDULED
    return {
        "id": match.pk,
        "status": match.status,
        **entry_photos.programme(match.category, known.groups),
        "round_label": label,
        "round_label_hi": label_hi,
        "sides": [_side(match, side) for side in order],
        "score": score_digits(match) if done else "",
        "words": own_words(match) if match.status == Match.Status.COMPLETED else "",
        "at": planned_start(match, planned) if coming else match.ended_at if done else None,
        "place": place,
        "place_hi": place_hi,
    }


def _winners(group: EventCategory, known: Known) -> dict[str, Any] | None:
    places = known.places(group)
    if not places:
        return None
    people = _with_page(entry for _, entry in places)
    return {
        "category_id": group.pk,
        **entry_photos.programme(group, known.groups),
        "places": [{**people[entry.pk], "rank": rank} for rank, entry in places],
    }


def _entry(entry: EventRegistration, known: Known) -> dict[str, Any]:
    rank = next((r for r, e in known.places(entry.category) if e.pk == entry.pk), None)
    return {
        **_with_page([entry])[entry.pk],
        **entry_photos.programme(entry.category, known.groups),
        "rank": rank,
    }


def _programme(group: EventCategory) -> dict[str, Any] | None:
    """When and where a programme is, until it is over."""
    if is_over(group):
        return None
    planned = kept_plan(group.module.festival).get(group.pk)
    begun = group.stage_started_at is not None
    if planned is None and not begun:
        return None
    place, place_hi = stage_of(group, planned)
    at = None if begun or planned is None else planned.start
    return {"on_now": begun, "at": at, "place": place, "place_hi": place_hi}


def _day(festival: Festival, post: NewsPost, known: Known) -> dict[str, Any]:
    assert post.day is not None
    found = day_facts(festival, post.day, known)
    names = _with_page({e.pk: e for g in found.groups for e in known.firsts(g)}.values())
    return {
        "winners": [
            {
                "category_id": group.pk,
                **entry_photos.programme(group, known.groups),
                "first": [names[entry.pk] for entry in known.firsts(group)],
            }
            for group in found.groups
        ],
    }
