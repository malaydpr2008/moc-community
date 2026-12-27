"""Spec 013 story 7 and spec 080: news. Tap, photo, tap, send.

A story knows what it is about: a match, a group, a performance, an entry, a game or a day. From
that the site makes its line, its words (`news_words.py`), its facts (`news_facts.py`) and its
links. While it waits its words follow the result, and once it is posted they stay until a person
changes them.
"""

from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Count, Max, OuterRef, Q, QuerySet, Subquery
from django.db.models.functions import Coalesce
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from core.history import diff, record
from core.kept import kept
from events.models import (
    ActivityModule,
    EventCategory,
    Festival,
    Match,
    NewsKind,
    NewsPhoto,
    NewsPost,
    PunchLine,
)
from events.permissions import can_post_notice, can_send_news, posts_news_at_once
from events.services import entry_photos, push, volunteer_work
from events.services.control_board import court_of, kept_plan, planned_start, stage_of
from events.services.event_days import day_of, day_window, event_days
from events.services.news_ideas import (
    NEXT,
    PEOPLE,
    find,
    groups,
    matches,
    performances,
    subjects,
)
from events.services.news_words import (
    FIELDS,
    PLACE,
    PLACES,
    Known,
    Values,
    Words,
    category_values,
    category_words,
    coming_group_words,
    coming_match_words,
    day_facts,
    day_words,
    entry_values,
    entry_words,
    fill,
    game_values,
    game_words,
    group_values,
    match_values,
    match_words,
    performance_values,
    performance_words,
    places_of,
    score_digits,
)

State = NewsPost.State
Kind = NewsKind
TELL_EVERY = 10 * 60
PAGE = 20
KEPT_SECONDS = 10
# What each kind of news can be about. Those of `FREE` can also be about nothing special.
ABOUT: dict[str, tuple[str, ...]] = {
    Kind.WINNER: ("match", "category"),
    Kind.CLOSE: ("match",),
    Kind.STAGE: ("performance",),
    Kind.COMING: ("match", "category"),
    Kind.REPORT: ("day",),
    Kind.MOMENT: ("entry", "game"),
    Kind.NOTICE: ("game",),
}
FREE = (Kind.MOMENT, Kind.NOTICE)
SUBJECTS = ("match", "category", "performance", "entry", "game", "day")
DECISIONS = ("POST", "REFUSE", "HIDE", "SHOW")
# What can be decided about news in each state.
STEPS: dict[str, tuple[str, ...]] = {
    State.WAITING: ("POST", "REFUSE"),
    State.POSTED: ("HIDE",),
    State.HIDDEN: ("SHOW",),
}
PINS = ("TODAY", "TOMORROW", "EVENT", "OFF")
TEXTS = {
    "en": {"one": "News to look at", "many": "News to look at: {count}", "tap": "Tap to post it."},
    "hi": {
        "one": "नया समाचार देखें",
        "many": "देखने के लिए समाचार: {count}",
        "tap": "प्रकाशित करने के लिए दबाएँ।",
    },
}


class NewsError(Exception):
    def __init__(self, code: str, http_status: int = 400) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status


# ---- For the person who writes -------------------------------------------------------------


def writing(festival: Festival, member: MemberProfile, asked: dict[str, UUID]) -> dict[str, Any]:
    rows, start = subjects(festival, asked)
    rights = rights_of(member, festival.pk)
    return {
        "event_title": festival.title,
        "event_title_hi": festival.title_hi,
        "can_post": rights.decides,
        "at_once": rights.at_once,
        "lines": list(PunchLine.objects.filter(in_use=True)),
        "subjects": rows,
        "start": start,
    }


def people(festival: Festival, search: str) -> dict[str, Any]:
    return {"subjects": find(festival, search)}


# ---- What a story is about -----------------------------------------------------------------


def _find_subject(festival: Festival, kind: str, wanted: str, pk: str) -> dict[str, Any]:
    """`{field of the post: object}`, or {} when the news is about nothing special."""
    if not wanted and kind in FREE:
        return {}
    if wanted not in ABOUT[kind] or not pk:
        raise NewsError("subject_missing")
    if wanted == "day":
        try:
            return {"day": date.fromisoformat(pk)}
        except ValueError as exc:
            raise NewsError("subject_missing") from exc
    try:
        key = UUID(pk)
    except ValueError as exc:
        raise NewsError("subject_missing") from exc
    rows: Any = {
        "match": matches,
        "category": groups,
        "performance": performances,
        "entry": entry_photos.entries,
        "game": lambda event: ActivityModule.objects.filter(festival=event),
    }[wanted](festival)
    found = rows.filter(pk=key).first()
    if found is None:
        raise NewsError("subject_missing")
    return {"module" if wanted == "game" else wanted: found}


def _values(post: NewsPost, known: Known) -> Values:
    if post.match is not None:
        if post.kind == Kind.COMING:
            return group_values(post.match.category)
        return match_values(post.match, known)
    if post.performance is not None:
        return performance_values(post.performance)
    if post.category is not None:
        if post.kind == Kind.COMING:
            return group_values(post.category)
        return category_values(post.category, known)
    if post.entry is not None:
        return entry_values(post.entry, post.entry.category)
    return game_values(post.module) if post.module is not None else {}


def _words(post: NewsPost, known: Known) -> Words | None:
    """What the site says about it now. None when that is not there (any more)."""
    if post.kind == Kind.COMING:
        if post.match is not None:
            return coming_match_words(post.match, known)
        return coming_group_words(post.category, known) if post.category is not None else None
    if post.match is not None:
        return match_words(post.match, known, close=post.kind == Kind.CLOSE)
    if post.performance is not None:
        return performance_words(post.performance, known)
    if post.category is not None:
        return category_words(post.category, known)
    if post.day is not None:
        return day_words(post.festival, post.day, known)
    if post.kind == Kind.MOMENT and post.entry is not None:
        return entry_words(post.entry, post.entry.category, known)
    if post.kind == Kind.MOMENT and post.module is not None:
        return game_words(post.module)
    # About nothing special: then the site has written nothing.
    return Words("", "") if post.kind in FREE and not post.site_words else None


def refresh(post: NewsPost, known: Known) -> bool:
    """Write everything that is the site's again. False when what the story speaks of is not there
    (any more): then nothing is changed."""
    values = _values(post, known)
    line = fill(post.line_raw, values, "en")
    line_hi = fill(post.line_raw_hi, values, "hi")
    words = _words(post, known)
    if line is None or line_hi is None or words is None:
        return False
    post.line, post.line_hi = line, line_hi
    for field in post.site_words:
        setattr(post, field, getattr(words, field))
    return True


def _result(post: NewsPost, known: Known) -> str:
    """What the words rest on: who won, and the score. When it is another one later, the words of
    the posted story are wrong. Empty for a story that tells no result."""
    if post.kind in (Kind.WINNER, Kind.CLOSE) and post.match is not None:
        return f"{post.match.winner_registration_id}|{score_digits(post.match)}"[:300]
    if post.kind == Kind.WINNER and post.category is not None:
        return "|".join(sorted(str(entry.pk) for entry in known.firsts(post.category)))[:300]
    if post.kind == Kind.REPORT and post.day is not None:
        groups = day_facts(post.festival, post.day, known).groups
        firsts = sorted(f"{g.pk}{e.pk}" for g in groups for e in known.firsts(g))
        return hashlib.sha256("|".join(firsts).encode()).hexdigest()
    return ""


def has_words(post: NewsPost) -> bool:
    """Of a nice moment only the words of a person count: "A moment from Songs" alone is empty."""
    by_site = post.site_words if post.kind in FREE else ()
    return any(getattr(post, field) for field in FIELDS if field not in by_site)


def _check_heading(post: NewsPost) -> None:
    """One language is enough: readers of the other one see it too."""
    if not (post.line or post.heading or post.heading_hi):
        raise NewsError("heading_missing")


# ---- Who may -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Rights:
    """What one person may do with the news of one event. Read once for all its stories."""

    person: UUID | None
    decides: bool  # Site admins and event admins.
    at_once: bool  # A trusted journalist: their own news waits for nobody.
    sends: bool

    def owns(self, post: NewsPost) -> bool:
        return self.sends and self.person is not None and post.author_id == self.person

    def change(self, post: NewsPost) -> bool:
        """Those who decide; whoever sent it while it waits; a trusted journalist also what they
        posted."""
        if post.state == State.REFUSED:
            return False
        return self.decides or self.owns(post) and (self.at_once or post.state == State.WAITING)

    def decide(self, post: NewsPost, decision: str) -> bool:
        """Whoever sent it can take it back while it waits. A trusted journalist can take down
        their own story, and show it again unless an admin took it down."""
        if self.decides or not self.owns(post):
            return self.decides
        if decision == "REFUSE":
            return post.state == State.WAITING
        own = decision == "HIDE" or decision == "SHOW" and post.decided_by_id == self.person
        return self.at_once and own


def rights_of(member: MemberProfile | None, festival_id: UUID) -> Rights:
    decides = can_post_notice(member, festival_id)
    return Rights(
        person=member.pk if member is not None else None,
        decides=decides,
        at_once=posts_news_at_once(member, festival_id),
        sends=decides or can_send_news(member, festival_id),
    )


def may_see_photo(member: MemberProfile | None, post: NewsPost) -> bool:
    if post.state == State.POSTED and post.festival.is_published:
        return post.photo_public or member is not None
    if member is None:
        return False
    rights = rights_of(member, post.festival_id)
    return rights.decides or rights.owns(post) and rights.change(post)


# ---- Sending -------------------------------------------------------------------------------


def send(
    festival: Festival, author: MemberProfile, data: dict[str, Any], photo: Any
) -> tuple[NewsPost, bool]:
    """Take in one piece of news. (post, whether it is new): sending it again changes nothing."""
    from events.services import news_photos

    before = NewsPost.objects.filter(pk=data["id"]).first()
    if before is not None:
        if before.author_id != author.pk or before.festival_id != festival.pk:
            raise NewsError("already_used", 409)
        return before, False
    line = None
    if data.get("line"):
        # A line hidden meanwhile still counts: it was there when it was chosen.
        line = PunchLine.objects.filter(pk=data["line"], kind=data["kind"]).first()
        if line is None:
            raise NewsError("line_missing")
    rights = rights_of(author, festival.pk)
    may_post = rights.decides or rights.at_once
    now = timezone.now()
    post = NewsPost(
        id=data["id"],
        festival=festival,
        kind=data["kind"],
        author=author,
        line_raw=line.text if line else "",
        line_raw_hi=line.text_hi if line else "",
        **{field: data.get(field, "") for field in (*FIELDS, "caption", "caption_hi")},
        site_words=sorted(set(data.get("site_words") or ()) & set(FIELDS)),
        state=State.POSTED if may_post else State.WAITING,
        # ADR 0027: for everybody, unless whoever sends it, or later an admin, says no.
        photo_public=data.get("photo_public") is not False,
        posted_at=now if may_post else None,
        decided_by=author if may_post else None,
        decided_at=now if may_post else None,
        **_find_subject(
            festival, data["kind"], data.get("subject_type", ""), data.get("subject_id", "")
        ),
    )
    known = Known(festival)
    if not refresh(post, known):
        raise NewsError("begun" if post.kind == Kind.COMING else "result_missing", 409)
    new = news_photos.picture(festival, photo, data.get("entry_photo"))
    if new is None and not has_words(post):
        # A photo alone says something, and so do words alone.
        raise NewsError("words_missing" if post.kind == Kind.NOTICE else "photo_missing")
    _check_heading(post)
    if may_post:
        post.told_result = _result(post, known)
    if new is not None:
        news_photos.put_first(post, new)
    try:
        with transaction.atomic():
            post.save(force_insert=True)
            if may_post:
                _record(author, "news.post", post)
                volunteer_work.news_decided(post)
    except Exception:
        news_photos.drop_now(post.photo, post.photo_small)
        raise
    if post.state == State.WAITING:
        push.something_new("news", festival)
        tell_waiting(festival)
    return post, True


def tell_waiting(festival: Festival) -> None:
    """An alert to those who decide: at once, then at most every 10 minutes for all that waits. The
    live page calls it too, so that news which came right after an alert is not forgotten."""
    if not push.time_to_tell("news", festival, TELL_EVERY):
        return

    def job() -> None:
        waiting = list(NewsPost.objects.filter(festival=festival, state=State.WAITING)[:100])
        if not waiting:
            return

        def build(language: str) -> dict[str, Any]:
            text = TEXTS[language]
            one = waiting[0] if len(waiting) == 1 else None
            line = one and (
                push._pick(language, one.line, one.line_hi)
                or push._pick(language, one.heading, one.heading_hi)
            )
            return {
                "title": text["one"] if one else text["many"].format(count=len(waiting)),
                "body": line or text["tap"],
                "url": f"{'/hi' if language == 'hi' else ''}/work/events/{festival.slug}/news",
                "tag": f"news:{festival.pk}",
            }

        phones = push.first_phones(festival, RoleAssignment.Area.STAGE)
        push.deliver(phones, f"news:{time.time_ns()}", build)

    push._run_later(job)


def _record(
    actor: MemberProfile, action: str, post: NewsPost, changes: dict[str, Any] | None = None
) -> None:
    record(actor, action, "news", post.pk, str(post), changes)


# ---- Deciding ------------------------------------------------------------------------------


def lock(pk: UUID, version: int | None = None) -> NewsPost:
    """To change it. `version`: the one that the page showed."""
    post = NewsPost.objects.select_for_update().get(pk=pk)
    if post.state == State.REFUSED or version not in (None, post.version):
        raise NewsError("changed", 409)
    return post


@transaction.atomic
def decide(post: NewsPost, decision: str, version: int, actor: MemberProfile) -> NewsPost:
    """POST a waiting one, REFUSE it, HIDE a posted one, or SHOW a hidden one again."""
    from events.services import news_photos

    post = lock(post.pk, version)
    now = timezone.now()
    if decision not in STEPS.get(post.state, ()):
        raise NewsError("changed", 409)
    if decision == "POST":
        known = Known(post.festival)
        if not refresh(post, known):
            raise NewsError("begun" if post.kind == Kind.COMING else "result_missing", 409)
        post.told_result = _result(post, known)
        post.state, post.posted_at = State.POSTED, now
    elif decision == "REFUSE":
        # FR-010 of spec 013: refused photos are deleted, once this is really saved.
        news_photos.drop_later(post.photo, post.photo_small)
        post.photo = post.photo_small = ""
        post.more_photos.all().delete()
        post.state = State.REFUSED
    elif decision == "HIDE":
        post.state, post.pinned_until = State.HIDDEN, None
    else:
        post.state = State.POSTED
    post.decided_by, post.decided_at = actor, now
    post.version += 1
    post.save()
    _record(actor, f"news.{decision.lower()}", post)
    volunteer_work.news_decided(post)
    return post


def corrected(post: NewsPost, actor: MemberProfile, changes: dict[str, Any]) -> NewsPost:
    """Save a post that somebody corrected. `lock` was called before."""
    if post.state == State.POSTED:
        post.corrected_at = timezone.now()
    post.version += 1
    post.save()
    _record(actor, "news.change", post, changes)
    return post


@transaction.atomic
def change(post: NewsPost, words: dict[str, Any], version: int, actor: MemberProfile) -> NewsPost:
    """Correct the words, or choose who sees the photos. `result`, after another result came in:
    WRITE lets the site write the story anew, KEEP says that its words are right."""
    post = lock(post.pk, version)
    known = Known(post.festival)
    result = words.pop("result", "")
    if result == "WRITE" and post.kind in FREE:
        raise NewsError("result_missing", 409)  # What happened there only a person knows.
    shown_now = ("line", "line_hi", *FIELDS)
    before = {key: getattr(post, key) for key in (*shown_now, *words)}
    if result == "WRITE":
        post.site_words = list(FIELDS)
        if not refresh(post, known):
            raise NewsError("result_missing", 409)
    elif post.state == State.WAITING:
        # The page showed the words of now, not those that were saved.
        refresh(post, known)
        before |= {key: getattr(post, key) for key in shown_now}
    for key, value in words.items():
        setattr(post, key, value)
    changes = diff(before, {key: getattr(post, key) for key in before})
    if post.state == State.POSTED and (result or changes.keys() & set(FIELDS)):
        post.told_result = _result(post, known)  # A person has looked at it.
    elif not changes:
        return post
    if result != "WRITE":
        post.site_words = [field for field in post.site_words if field not in changes]
    if not post.photo and not has_words(post):
        raise NewsError("words_missing")
    _check_heading(post)
    if changes.keys() <= {"photo_public"}:
        # Readers get no other story.
        post.version += 1
        post.save()
        _record(actor, "news.change", post, changes)
        return post
    return corrected(post, actor, changes)


def _pin_end(festival: Festival, until: str) -> datetime | None:
    now = timezone.now()
    if until == "OFF":
        return None
    if until == "EVENT":
        days = event_days(festival)
        if days is not None and days.live_until > now:
            return days.live_until
        until = "TODAY"  # The event is over, or nobody knows when it ends.
    day = day_of(now) + timedelta(days=1 if until == "TOMORROW" else 0)
    return day_window(day)[1]


@transaction.atomic
def pin(post: NewsPost, until: str, version: int, actor: MemberProfile) -> NewsPost:
    """On top of the news until then. One story at a time: the one before goes to its place."""
    post = lock(post.pk, version)
    if post.state != State.POSTED:
        raise NewsError("changed", 409)
    end = _pin_end(post.festival, until)
    others = NewsPost.objects.filter(festival=post.festival, pinned_until__isnull=False)
    others.exclude(pk=post.pk).update(pinned_until=None)
    post.pinned_until = end
    post.version += 1
    post.save()
    _record(actor, "news.pin", post, {"until": until})
    return post


# ---- Reading -------------------------------------------------------------------------------

SHOWN = (
    "festival",
    "match__category__module",
    "category__module",
    "performance__category__module",
    "entry__category__module",
    "module",
)


def _with_photos(posts: QuerySet[NewsPost]) -> QuerySet[NewsPost]:
    """Counted apart: with the photos in the same question, the news would come in any order."""
    photos = NewsPhoto.objects.filter(post=OuterRef("pk")).order_by().values("post")
    count = Subquery(photos.annotate(n=Count("pk")).values("n"))
    return posts.select_related(*SHOWN).annotate(photo_count=Coalesce(count, 0))


def posted(festival: Festival) -> QuerySet[NewsPost]:
    return _with_photos(NewsPost.objects.filter(festival=festival, state=State.POSTED))


def pinned(festival: Festival) -> NewsPost | None:
    """The one on top now, if there is one."""
    return posted(festival).filter(pinned_until__gt=timezone.now()).first()


def latest(limit: int) -> list[dict[str, Any]]:
    """The newest of all public events, for the first page between two events."""
    posts = NewsPost.objects.filter(
        state=State.POSTED, festival__is_published=True, festival__is_casual_bucket=False
    )
    return [shown(p) for p in _with_photos(posts)[:limit]]


def about_game(slug: str) -> Q:
    """For `posts.filter(...)`: everything that is about this game."""
    found = Q(module__slug=slug)
    for path in ("match__category", "category", "performance__category", "entry__category"):
        found |= Q(**{f"{path}__module__slug": slug})
    return found


def choices(festival: Festival) -> dict[str, Any]:
    """The games and the kinds that have news. Nobody can choose something that is empty."""
    paths = ("module", *(f"{p}__category__module" for p in ("match", "performance", "entry")))
    posts = NewsPost.objects.filter(festival=festival, state=State.POSTED).order_by()
    kinds: set[str] = set()
    ids: set[UUID] = set()
    for kind, *modules in posts.values_list("kind", *paths, "category__module"):
        kinds.add(kind)
        ids |= {pk for pk in modules if pk is not None}
    games = ActivityModule.objects.filter(pk__in=ids).order_by("display_order", "name")
    return {
        "kinds": [kind for kind in Kind.values if kind in kinds],
        "games": [{"slug": g.slug, "name": g.name, "name_hi": g.name_hi} for g in games],
    }


def page(festival: Festival, number: int, kind: str = "", game: str = "") -> dict[str, Any]:
    """One page of the list. The first one is what a crowd opens: it is made once, and made anew
    as soon as something about the news of the event changes."""

    def make() -> dict[str, Any]:
        posts = posted(festival)
        first = number == 1 and not kind and not game
        if kind:
            posts = posts.filter(kind=kind)
        if game:
            posts = posts.filter(about_game(game))
        start = (number - 1) * PAGE
        rows = list(posts[start : start + PAGE + 1])
        top = pinned(festival) if first else None
        return {
            "posts": [shown(post) for post in rows[:PAGE]],
            "more": len(rows) > PAGE,
            "pinned": shown(top) if top else None,
            **choices(festival),
        }

    if number > 1 or kind or game:
        return make()
    last = NewsPost.objects.filter(festival=festival).aggregate(at=Max("updated_at"))["at"]
    key = f"moc_community:news:{festival.pk}:{last.timestamp() if last else 0}"
    return kept(key, KEPT_SECONDS, make)


def group_of(post: NewsPost) -> EventCategory | None:
    if post.match is not None:
        return post.match.category
    if post.performance is not None:
        return post.performance.category
    if post.entry is not None:
        return post.entry.category
    return post.category


def _game_of(post: NewsPost) -> ActivityModule | None:
    group = group_of(post)
    return group.module if group is not None else post.module


def photo_key(file: Any) -> str:
    """A part of its address that changes with the photo, so that nobody sees the old one again."""
    return file.name.rsplit("/", 1)[-1][:8] if file else ""


def begins(post: NewsPost) -> dict[str, Any]:
    """When and where that begins which a story announces. The words do not say it: a plan moves."""
    nothing = {"begins_at": None, "place": "", "place_hi": ""}
    item: Match | EventCategory | None = post.match or post.category
    if post.kind != Kind.COMING or item is None:
        return nothing
    planned = kept_plan(post.festival).get(item.pk)
    if isinstance(item, Match):
        if item.status != Match.Status.SCHEDULED:
            return nothing
        at, place = planned_start(item, planned), court_of(item, planned)
    else:
        begun = item.stage_started_at is not None or item.stage_over_at is not None
        if planned is None or begun:
            return nothing
        at, place = planned.start, stage_of(item, planned)
    return {"begins_at": at, "place": place[0], "place_hi": place[1]}


def shown(post: NewsPost) -> dict[str, Any]:
    """What everybody may read. No name of the writer."""
    game = _game_of(post)
    now = timezone.now()
    return {
        "id": post.pk,
        "event_slug": post.festival.slug,
        "event_title": post.festival.title,
        "event_title_hi": post.festival.title_hi,
        "kind": post.kind,
        "game": game.name if game else "",
        "game_hi": game.name_hi if game else "",
        "game_slug": game.slug if game else "",
        "match_id": post.match_id,
        "line": post.line,
        "line_hi": post.line_hi,
        **{field: getattr(post, field) for field in FIELDS},
        "photo": "NONE" if not post.photo else "EVERYONE" if post.photo_public else "MEMBERS",
        "photo_ratio": post.photo_ratio,
        "photo_key": photo_key(post.photo),
        "photo_count": bool(post.photo) + getattr(post, "photo_count", 0),
        "caption": post.caption,
        "caption_hi": post.caption_hi,
        **begins(post),
        "posted_at": post.posted_at,
        "corrected_at": post.corrected_at,
        "pinned": post.pinned_until is not None and post.pinned_until > now,
    }


def one_more(photo: NewsPhoto) -> dict[str, Any]:
    return {
        "id": photo.pk,
        "ratio": photo.ratio,
        "key": photo_key(photo.photo),
        "caption": photo.caption,
        "caption_hi": photo.caption_hi,
    }


def desk(festival: Festival, member: MemberProfile) -> dict[str, Any]:
    """Organizers: everything of the event. Others who may send: only their own."""
    rights = rights_of(member, festival.pk)
    posts = NewsPost.objects.filter(festival=festival)
    if not rights.decides:
        posts = posts.filter(author=member)
    rows = [*_desk_posts(posts.filter(state=State.WAITING)).order_by("created_at")]
    others = posts.exclude(state=State.WAITING)
    rows += _desk_posts(others).order_by("-decided_at")[:100]
    known = Known(festival)
    known.learn(group for post in rows if (group := group_of(post)) is not None)
    return {
        "event_title": festival.title,
        "event_title_hi": festival.title_hi,
        "can_post": rights.decides,
        "can_change_lines": can_post_notice(member, None),
        "waiting": sum(1 for post in rows if post.state == State.WAITING),
        "posts": [_desk_row(post, known, rights) for post in rows],
    }


def _desk_posts(posts: QuerySet[NewsPost]) -> QuerySet[NewsPost]:
    return posts.select_related(
        *SHOWN,
        "author",
        "match__next_match",
        *(f"match__{path}" for path in (*PEOPLE, *NEXT)),
        "performance__registration__member",
        "performance__registration__team",
        "entry__member",
        "entry__team",
    ).prefetch_related("more_photos")


def _desk_row(post: NewsPost, known: Known, rights: Rights) -> dict[str, Any]:
    author = post.author
    waits = post.state == State.WAITING
    # The words of what still waits have the names and the score of now.
    ready = refresh(post, known) if waits else True
    told = post.told_result
    photos = [one_more(photo) for photo in post.more_photos.all()]
    return {
        **shown(post),
        "photo_count": bool(post.photo) + len(photos),
        "photos": photos,
        "state": post.state,
        "version": post.version,
        "ready": ready,
        "outdated": post.state == State.POSTED and bool(told) and told != _result(post, known),
        "may_change": rights.change(post),
        "may_decide": [step for step in STEPS.get(post.state, ()) if rights.decide(post, step)],
        "author": author.full_name if author else "",
        "author_hi": author.full_name_hi if author else "",
        "created_at": post.created_at,
    }


def desk_one(post: NewsPost, member: MemberProfile) -> dict[str, Any]:
    """The line of one post after it was changed."""
    fresh = _desk_posts(NewsPost.objects.filter(pk=post.pk)).get()
    return _desk_row(fresh, Known(fresh.festival), rights_of(member, fresh.festival_id))


# ---- The list of lines ---------------------------------------------------------------------


def check_line(text: str, text_hi: str) -> None:
    if not text or not text_hi:
        raise NewsError("both_languages")
    for one in (text, text_hi):
        if places_of(one) - set(PLACES) or re.search(r"[{}]", PLACE.sub("", one)):
            raise NewsError("unknown_place")
    if places_of(text) != places_of(text_hi):
        raise NewsError("places_differ")


def save_line(line: PunchLine | None, data: dict[str, Any], actor: MemberProfile) -> PunchLine:
    new = line is None
    if line is None:
        last = PunchLine.objects.filter(kind=data["kind"]).aggregate(n=Max("display_order"))["n"]
        line = PunchLine(kind=data["kind"], display_order=(last or 0) + 1)
    keys = ("text", "text_hi", "in_use")
    before = {} if new else {k: getattr(line, k) for k in keys}
    for key in keys:
        if key in data:
            setattr(line, key, data[key])
    check_line(line.text, line.text_hi)
    line.save()
    changes = diff(before, {k: getattr(line, k) for k in keys})
    if changes:
        action = "news_line.add" if new else "news_line.change"
        record(actor, action, "news_line", line.pk, line.text, changes)
    return line
