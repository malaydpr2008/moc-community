"""Spec 075: the coverage of one event day for the front page, as cards, newest first.

Only what everybody may see (ADR 0027): names and villages, results, posted news, notices, and the
photos that an admin or a journalist took or chose. Each card is complete, so that nobody has to
open anything. A photo and the winners of a group also have a link of their own (`cached_card`).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Max, Q, QuerySet
from django.utils import timezone

from core.kept import kept
from events.models import (
    EntryPhoto,
    EventCategory,
    EventNotice,
    EventRegistration,
    Festival,
    Match,
    NewsKind,
    NewsPost,
)
from events.services import entry_photos, link_cards, news
from events.services.control_matches import own_words
from events.services.event_days import day_of, day_window
from events.services.front_photos import Front, on_front
from events.services.live import notice_item
from events.services.names import entry_name, entry_village
from events.services.news_words import score_digits
from events.services.winners import DONE, ENDED, KNOCKOUTS, last_ends, podiums

KINDS = ("PHOTOS", "NEWS", "RESULTS", "WINNERS", "NOTICE")
OUTCOMES = ("WON", "DRAW", "WALKOVER")
TELLS = (NewsKind.WINNER, NewsKind.CLOSE)  # News about how something ended.
CACHE_SECONDS = 10
TOGETHER = timedelta(minutes=30)  # Photos of one programme that came within this time.
MAX_OF_CARD = 30
MAX_PHOTOS, MAX_RESULTS, MAX_NEWS, MAX_NOTICES = 300, 200, 60, 20

Card = dict[str, Any]
Groups = dict[UUID, set[UUID]]


# ---- What there is -----------------------------------------------------------------------------


def _results(festival: Festival) -> QuerySet[Match]:
    """Finished, with a winner or level. One whose result comes later says nothing yet."""
    return (
        Match.objects.filter(category__module__festival=festival, status__in=DONE)
        .filter(Q(winner_side__in=("A", "B")) | Q(is_draw=True))
        .exclude(score_payload__has_key="bye")
        .exclude(score_payload__has_key="result_later")
        .annotate(over_at=ENDED)
        .select_related(
            "category__module",
            "side_a_registration__member",
            "side_a_registration__team",
            "side_b_registration__member",
            "side_b_registration__team",
        )
    )


def _photos(rows: QuerySet[EntryPhoto]) -> QuerySet[EntryPhoto]:
    """With the people of a team, for their page."""
    return rows.prefetch_related("registration__team__members__member")


def _posted_groups(festival: Festival) -> QuerySet[EventCategory]:
    return EventCategory.objects.filter(module__festival=festival, winners_published=True)


def _notices(festival: Festival) -> QuerySet[EventNotice]:
    return EventNotice.objects.filter(festival=festival, is_removed=False)


def _newest_day(festival: Festival, before: datetime | None = None) -> date | None:
    """The newest day with something to show."""
    times = []
    for rows, field in (
        (on_front(festival), "front_at"),
        (news.posted(festival), "posted_at"),
        (_results(festival), "over_at"),
        (_posted_groups(festival), "winners_published_at"),
        (_notices(festival), "created_at"),
    ):
        if before is not None:
            rows = rows.filter(**{f"{field}__lt": before})
        times.append(rows.aggregate(last=Max(field))["last"])
    newest = max((t for t in times if t is not None), default=None)
    if newest is None or not _belongs(festival, day_of(newest)):
        return None
    return day_of(newest)


def _belongs(festival: Festival, day: date) -> bool:
    """The evening before the event counts too. Until the event begins every day does, because a
    site admin can show the coverage early."""
    first = festival.start_date
    if first is None or day_of(timezone.now()) < first:
        return True
    return first - timedelta(days=1) <= day


# ---- The cards ---------------------------------------------------------------------------------


def _card(kind: str, key: Any, at: datetime, **more: Any) -> Card:
    return {
        "key": f"{kind.lower()}-{key}",
        "kind": kind,
        "at": at,
        **{"game": "", "game_hi": "", "group": "", "group_hi": ""},
        "photos": [],
        "news": None,
        "results": [],
        "winners": None,
        "notice": None,
        **more,
    }


def _photo_cards(photos: Iterable[EntryPhoto], groups: Groups) -> list[Card]:
    """Photos of one programme that came together are one card. A card begins with its first photo
    and takes those of the next half hour, so that it does not fall apart when more come."""
    cards: list[Card] = []
    open_cards: dict[UUID, tuple[datetime, Card]] = {}
    for photo in sorted(photos, key=lambda p: (p.front_at, p.pk)):
        entry, at = photo.registration, photo.front_at
        assert at is not None
        began, card = open_cards.get(entry.category_id, (at, None))
        if card is None or at - began > TOGETHER or len(card["photos"]) >= MAX_OF_CARD:
            names = entry_photos.programme(entry.category, groups)
            began, card = at, _card("PHOTOS", photo.pk, at, **names)
            open_cards[entry.category_id] = began, card
            cards.append(card)
        village, village_hi = entry_village(entry)
        card["at"] = at
        card["photos"].insert(
            0,
            {
                "id": photo.pk,
                **entry_photos.both_names(entry),
                "village": village,
                "village_hi": village_hi,
                "number": entry_photos.page_number(entry),
                "ratio": photo.ratio,
            },
        )
    return cards


def _result(match: Match) -> dict[str, Any]:
    a, b = match.side_a_registration, match.side_b_registration
    names = {
        "A": entry_name(a) if a else (match.side_a_name, ""),
        "B": entry_name(b) if b else (match.side_b_name, ""),
    }
    first = match.winner_side or "A"
    winner, loser = names[first], names["B" if first == "A" else "A"]
    walkover = match.status == Match.Status.WALKOVER
    module = match.category.module
    return {
        "id": match.pk,
        "at": match.over_at,  # type: ignore[attr-defined]
        "game": module.name,
        "game_hi": module.name_hi,
        "outcome": "DRAW" if match.is_draw else "WALKOVER" if walkover else "WON",
        "winner": winner[0],
        "winner_hi": winner[1],
        "loser": loser[0],
        "loser_hi": loser[1],
        "score": score_digits(match),
        "words": "" if walkover else own_words(match),
    }


def _finals(matches: list[Match]) -> dict[UUID, Match]:
    """The final of each knockout that is among them. A league has none."""
    found: dict[UUID, Match] = {}
    for match in matches:
        knockout = match.category.format in KNOCKOUTS and match.stage not in ("THIRD", "GROUP")
        if knockout and match.next_match_id is None:
            known = found.get(match.category_id)
            if known is None or match.round_number > known.round_number:
                found[match.category_id] = match
    return found


def _decided(
    festival: Festival, matches: list[Match], begin: datetime, end: datetime
) -> list[tuple[EventCategory, datetime]]:
    """The groups that ended on this day, with the time. That is the day of their last match: with
    the final tomorrow nobody has won today."""
    played = {match.category_id for match in matches}
    ends = last_ends(festival) if played else {}
    posted = Q(
        winners_published=True, winners_published_at__gte=begin, winners_published_at__lt=end
    )
    of_day = []
    for category in (
        EventCategory.objects.filter(module__festival=festival)
        .filter(posted | Q(pk__in=played))
        .select_related("module")
    ):
        at = category.winners_published_at or ends.get(category.pk)
        if at is not None and begin <= at < end:
            of_day.append((category, at))
    return of_day


def _winner_cards(
    ended: list[tuple[EventCategory, datetime]], matches: list[Match], groups: Groups
) -> list[Card]:
    """Of the groups that have their winners. `matches`: the final is taken from these."""
    found = podiums(category for category, _ in ended)
    decided = [(c, at, found[c.pk]) for c, at in ended if c.pk in found]
    entries = EventRegistration.objects.select_related("member", "team").in_bulk(
        [UUID(p["registration_id"]) for _, _, places in decided for p in places]
    )
    finals = _finals(matches)
    return [
        _card(
            "WINNERS",
            category.pk,
            at,
            **entry_photos.programme(category, groups),
            winners={
                "category_id": category.pk,
                "places": [_place(p, entries.get(UUID(p["registration_id"]))) for p in places],
                "final": _result(finals[category.pk]) if category.pk in finals else None,
            },
        )
        for category, at, places in decided
    ]


def _place(place: dict[str, Any], entry: EventRegistration | None) -> dict[str, Any]:
    village, village_hi = entry_village(entry)
    return {
        "rank": place["rank"],
        "registration_id": place["registration_id"],
        "name": place["name"],
        "name_hi": entry_name(entry)[1],
        "village": village,
        "village_hi": village_hi,
        "note": place["result_note"],
    }


def _with_winners(posts: Iterable[NewsPost], winners: list[Card]) -> dict[UUID, Card]:
    """The winners that a story tells stand in its card, and have no card of their own. The first
    story keeps them, so that they do not move when somebody writes about them again."""
    groups = {card["winners"]["category_id"]: card for card in winners}
    finals = {c["winners"]["final"]["id"]: c for c in winners if c["winners"]["final"]}
    found: dict[UUID, Card] = {}
    taken: set[str] = set()
    for post in sorted(posts, key=lambda p: (p.posted_at, str(p.pk))):
        card = groups.get(post.category_id) or finals.get(post.match_id)
        if post.kind in TELLS and card is not None and card["key"] not in taken:
            taken.add(card["key"])
            found[post.pk] = card
    return found


def _story(post: NewsPost, winners: Card | None) -> dict[str, Any]:
    shown = news.shown(post)
    if winners is None:
        return {"news": shown}
    if {"body", "body_hi"} <= set(post.site_words):
        # The sentence of the site names the same people as the list. What a person wrote stays.
        shown |= {"body": "", "body_hi": ""}
    return {"news": shown, "winners": winners["winners"]}


def _in_order(cards: list[Card]) -> list[Card]:
    """Newest first. Results that follow each other are one card."""
    out: list[Card] = []
    for card in sorted(cards, key=lambda c: (c["at"], c["key"]), reverse=True):
        before = out[-1] if out else None
        if before is not None and before["kind"] == card["kind"] == "RESULTS":
            before["results"] += card["results"]
            before["key"] = card["key"]  # The oldest one stays when a newer one comes on top.
        else:
            out.append(card)
    return out


def build(festival: Festival, wanted: date | None = None) -> dict[str, Any]:
    """The cards of one day; without a wish the newest day that has something."""
    # What an admin keeps on top belongs to now, and not to a day that somebody looks up.
    top = None if wanted else news.pinned(festival)
    pinned = news.shown(top) if top else None
    day = wanted or _newest_day(festival)
    if day is None or not _belongs(festival, day) or day > day_of(timezone.now()):
        return {"day": None, "earlier": None, "cards": [], "pinned": pinned}
    begin, end = day_window(day)
    groups = entry_photos.groups_with_entries(festival)
    photos = (
        _photos(on_front(festival))
        .filter(front_at__gte=begin, front_at__lt=end)
        .order_by("-front_at")[:MAX_PHOTOS]
    )
    posts: list[NewsPost] = list(
        news.posted(festival).filter(posted_at__gte=begin, posted_at__lt=end)[:MAX_NEWS]
    )
    matches = list(
        _results(festival)
        .filter(over_at__gte=begin, over_at__lt=end)
        .order_by("-over_at")[:MAX_RESULTS]
    )
    winners = _winner_cards(_decided(festival, matches, begin, end), matches, groups)
    # The news about how a match ended and the winners of a knockout tell its result already
    # (FR-003). News that announced the match does not.
    told = {post.match_id for post in posts if post.kind in TELLS}
    told |= {c["winners"]["final"]["id"] for c in winners if c["winners"]["final"]}
    # The one on top stands outside of the list, so the winners stay in it.
    in_story = _with_winners((p for p in posts if top is None or p.pk != top.pk), winners)
    alone = {c["key"] for c in winners} - {c["key"] for c in in_story.values()}
    notices = _notices(festival).filter(created_at__gte=begin, created_at__lt=end)
    cards = [
        *_photo_cards(photos, groups),
        *(
            _card("NEWS", p.pk, p.posted_at, **_story(p, in_story.get(p.pk)))
            for p in posts
            if p.posted_at
        ),
        *(
            _card("RESULTS", m.pk, m.over_at, results=[_result(m)])  # type: ignore[attr-defined]
            for m in matches
            if m.pk not in told
        ),
        *(c for c in winners if c["key"] in alone),
        *(
            _card("NOTICE", n.pk, n.created_at, notice=notice_item(n))
            for n in notices.select_related("module")[:MAX_NOTICES]
        ),
    ]
    return {
        "day": day,
        "earlier": _newest_day(festival, before=begin),
        "cards": _in_order(cards),
        "pinned": pinned,
    }


def cached(festival: Festival, wanted: date | None = None) -> dict[str, Any]:
    """Kept for some seconds, so that many phones do not each ask the database."""

    def make() -> dict[str, Any]:
        found = build(festival, wanted)
        text = json.dumps(found, cls=DjangoJSONEncoder, sort_keys=True)
        version = hashlib.sha1(text.encode()).hexdigest()[:16]
        return {**found, "version": version, "generated_at": timezone.now()}

    key = f"moc_community:coverage:{festival.pk}:{wanted or 'newest'}"
    return kept(key, CACHE_SECONDS, make)


# ---- The card of a link ------------------------------------------------------------------------


def _photo_link(festival: Festival, photo_id: UUID) -> dict[str, Any] | None:
    """The photo that somebody shared, and after it those that stand with it on the front page."""
    rows = _photos(entry_photos.shown()).filter(**{entry_photos.EVENT: festival})
    photo = rows.filter(pk=photo_id).first()
    if photo is None:
        return None
    together: Iterable[EntryPhoto] = [photo]
    if photo.front == Front.ON and photo.front_at is not None:
        begin, end = day_window(day_of(photo.front_at))
        together = _photos(on_front(festival)).filter(
            registration__category=photo.registration.category_id,
            front_at__gte=begin,
            front_at__lt=end,
        )
    else:
        photo.front_at = photo.created_at  # For the card only: it is not saved.
    for card in _photo_cards(together, entry_photos.groups_with_entries(festival)):
        if any(p["id"] == photo_id for p in card["photos"]):
            card["photos"].sort(key=lambda p: p["id"] != photo_id)
            rank = link_cards.rank_of(photo.registration)
            return {"card": card, "photo": link_cards.of_entry(photo_id), "rank": rank}
    return None


def _winners_link(festival: Festival, category_id: UUID) -> dict[str, Any] | None:
    group = (
        EventCategory.objects.filter(module__festival=festival, pk=category_id)
        .select_related("module")
        .first()
    )
    if group is None:
        return None
    at = group.winners_published_at or last_ends(festival).get(group.pk)
    if at is None:
        return None
    last = list(_results(festival).filter(category=group, next_match=None))
    cards = _winner_cards([(group, at)], last, entry_photos.groups_with_entries(festival))
    if not cards:
        return None
    (card,) = cards
    picture = link_cards.of_winners(festival, group.pk, card["winners"])
    return {"card": card, "photo": picture, "rank": None}


LINKS = {"photos": _photo_link, "winners": _winners_link}


def cached_card(festival: Festival, kind: str, pk: UUID) -> dict[str, Any] | None:
    """What a link to one photo, or to the winners of one group, shows on top of the event. None
    when it is not there any more. A link in a large chat is opened by many at the same time."""

    def make() -> dict[str, Any] | None:
        found = LINKS[kind](festival, pk)
        return found and {**found, "generated_at": timezone.now()}

    return kept(f"moc_community:coverage:{festival.pk}:{kind}:{pk}", CACHE_SECONDS, make)
