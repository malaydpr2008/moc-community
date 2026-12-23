"""Spec 013 story 7: news from ready lines. Tap, photo, tap, send.

A line has places such as {winner}. They are filled in from the match, the result or the
performance the news is about; a line whose places cannot be filled is not offered. While a post
waits its words follow the result, and once it is posted they stay.
"""

from __future__ import annotations

import io
import re
import time
from typing import Any
from uuid import UUID

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Max, QuerySet
from django.utils import timezone
from PIL import Image

from accounts.models import MemberProfile, RoleAssignment
from core.history import diff, record
from core.private_images import PrivateImageError, sanitize_private_image
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    NewsKind,
    NewsPost,
    PerformanceEntry,
    PunchLine,
)
from events.permissions import can_post_notice, can_send_news, posts_news_at_once
from events.services import push, volunteer_work
from events.services.winners import category_podium

State = NewsPost.State
PLACES = ("winner", "champion", "name", "village", "game", "group", "score")
PLACE = re.compile(r"\{([^{}]*)\}")
SUBJECTS = 40
TELL_EVERY = 10 * 60
SMALL_SIDE = 640
PAGE = 20
# What each kind of news is about.
ABOUT: dict[str, tuple[str, ...]] = {
    NewsKind.WINNER: ("match", "category"),
    NewsKind.CLOSE: ("match",),
    NewsKind.STAGE: ("performance",),
    NewsKind.MOMENT: (),
    NewsKind.NOTICE: (),
}
TEXTS = {
    "en": {"one": "News to look at", "many": "News to look at: {count}", "tap": "Tap to post it."},
    "hi": {
        "one": "नया समाचार देखें",
        "many": "देखने के लिए समाचार: {count}",
        "tap": "प्रकाशित करने के लिए दबाएँ।",
    },
}
Values = dict[str, tuple[str, str]]


class NewsError(Exception):
    def __init__(self, code: str, http_status: int = 400) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status


# ---- Filling in the names ------------------------------------------------------------------


def places_of(text: str) -> set[str]:
    return set(PLACE.findall(text))


def fill(text: str, values: Values, language: str) -> str | None:
    """The line with its names, or None when one of them is not known (yet)."""
    if any(not any(values.get(p, ("", ""))) for p in places_of(text)):
        return None

    def put(found: re.Match[str]) -> str:
        english, hindi = values[found.group(1)]
        return (hindi or english) if language == "hi" else (english or hindi)

    return PLACE.sub(put, text)


def _name(entry: EventRegistration | None) -> tuple[str, str]:
    if entry is None:
        return "", ""
    if entry.team is not None:
        return entry.team.name, entry.team.name_hi
    if entry.member is not None:
        return entry.member.full_name, entry.member.full_name_hi
    return "", ""


def _village(entry: EventRegistration | None) -> tuple[str, str]:
    if entry is None or entry.member is None:
        return "", ""
    return entry.member.village_unit, entry.member.village_unit_hi


def _game(category: EventCategory) -> Values:
    module = category.module
    return {
        "game": (module.name, module.name_hi),
        "group": (category.name, category.name_hi),
    }


def score_text(match: Match) -> str:
    """The score from the winner's side, "21–15, 18–21". Only digits: right in any language."""
    payload = match.score_payload or {}
    if match.status != Match.Status.COMPLETED or not match.winner_side:
        return ""
    turned = match.winner_side == Match.Side.B
    kind = match.category.module.template_type
    if kind == ActivityModule.TemplateType.SETS_POINTS:
        pairs = [(s.get("a"), s.get("b")) for s in payload.get("sets") or [] if isinstance(s, dict)]
        if not pairs and payload.get("sets_won_a") is not None:
            pairs = [(payload["sets_won_a"], payload.get("sets_won_b"))]
    elif kind == ActivityModule.TemplateType.GENERIC_SCORE:
        pairs = [(payload.get("score_a"), payload.get("score_b"))]
    else:
        return ""
    if not pairs or any(a is None or b is None for a, b in pairs):
        return ""
    return ", ".join(f"{b}–{a}" if turned else f"{a}–{b}" for a, b in pairs)


def _champion_id(category: EventCategory) -> str | None:
    first = [p for p in category_podium(category) if p["rank"] == 1]
    return first[0]["registration_id"] if len(first) == 1 else None


def match_values(match: Match, champion_id: str | None) -> Values:
    winner = match.winner_registration
    values = _game(match.category)
    if match.status not in (Match.Status.COMPLETED, Match.Status.WALKOVER) or winner is None:
        return values
    score = score_text(match)
    values |= {"winner": _name(winner), "village": _village(winner), "score": (score, score)}
    if champion_id == str(winner.pk):
        values["champion"] = _name(winner)
    return values


def category_values(category: EventCategory, champion_id: str | None) -> Values:
    values = _game(category)
    entry = (
        EventRegistration.objects.select_related("member", "team").filter(pk=champion_id).first()
        if champion_id
        else None
    )
    if entry is not None:
        name = _name(entry)
        values |= {"winner": name, "champion": name, "village": _village(entry)}
    return values


def performance_values(entry: PerformanceEntry) -> Values:
    if entry.status in (PerformanceEntry.Status.ABSENT, PerformanceEntry.Status.SCHEDULED):
        return _game(entry.category)
    return _game(entry.category) | {
        "name": _name(entry.registration),
        "village": _village(entry.registration),
    }


# ---- For the person who writes -------------------------------------------------------------

_PEOPLE = tuple(
    f"{side}__{who}"
    for side in ("winner_registration", "side_a_registration", "side_b_registration")
    for who in ("member", "team")
)


def _matches(festival: Festival) -> QuerySet[Match]:
    return (
        Match.objects.filter(
            category__module__festival=festival,
            status__in=[Match.Status.COMPLETED, Match.Status.WALKOVER],
            winner_registration__isnull=False,
        )
        .exclude(score_payload__has_key="bye")
        .select_related("category__module", *_PEOPLE)
    )


def _performances(festival: Festival) -> QuerySet[PerformanceEntry]:
    Status = PerformanceEntry.Status
    return PerformanceEntry.objects.filter(
        category__module__festival=festival, status__in=[Status.PERFORMING, Status.COMPLETED]
    ).select_related("category__module", "registration__member", "registration__team")


def _subject(kind: str, pk: UUID, title: tuple[str, str], values: Values, **more: Any) -> dict:
    return {
        "type": kind,
        "id": pk,
        "title": title[0] or title[1],
        "title_hi": title[1] or title[0],
        "round_label": "",
        "round_label_hi": "",
        "walkover": False,
        **more,
        "values": [
            {"place": place, "text": en, "text_hi": hi}
            for place, (en, hi) in values.items()
            if en or hi
        ],
    }


def subjects(festival: Festival) -> list[dict[str, Any]]:
    """What news can be about: the newest results first, then results without a match, the stage."""
    matches = list(_matches(festival).order_by("-updated_at")[:SUBJECTS])
    categories = {
        c.pk: c
        for c in EventCategory.objects.filter(module__festival=festival).select_related("module")
        if c.winners_published or any(m.category_id == c.pk for m in matches)
    }
    champions = {pk: _champion_id(c) for pk, c in categories.items()}
    out = []
    told: set[UUID] = set()
    for m in matches:
        values = match_values(m, champions[m.category_id])
        # Only the final makes a champion; an earlier win of the same person is just a win.
        if "champion" in values and m.next_match_id is not None:
            del values["champion"]
        if "champion" in values and m.category_id in told:
            del values["champion"]
        if "champion" in values:
            told.add(m.category_id)
        a, b = _name(m.side_a_registration), _name(m.side_b_registration)
        both = tuple(
            " – ".join(n for n in names if n)
            for names in ((a[0] or a[1], b[0] or b[1]), (a[1] or a[0], b[1] or b[0]))
        )
        out.append(
            _subject(
                "match",
                m.pk,
                both,
                values,
                round_label=m.round_label,
                round_label_hi=m.round_label_hi,
                walkover=m.status == Match.Status.WALKOVER,
            )
        )
    for pk, category in categories.items():
        if champions[pk] and pk not in told:
            values = category_values(category, champions[pk])
            out.append(_subject("category", pk, values["winner"], values))
    for entry in _performances(festival).order_by("-updated_at")[:SUBJECTS]:
        out.append(
            _subject("performance", entry.pk, _name(entry.registration), performance_values(entry))
        )
    return out


def writing(festival: Festival, member: MemberProfile) -> dict[str, Any]:
    return {
        "event_title": festival.title,
        "event_title_hi": festival.title_hi,
        "can_post": can_post_notice(member, festival.pk),
        "at_once": posts_news_at_once(member, festival.pk),
        "lines": list(PunchLine.objects.filter(in_use=True)),
        "subjects": subjects(festival),
    }


# ---- Sending -------------------------------------------------------------------------------


def _find_subject(festival: Festival, kind: str, wanted: str, pk: UUID | None) -> dict[str, Any]:
    """`{match|category|performance: object}`, or {} when the news is about nothing special."""
    if not ABOUT[kind]:
        return {}
    if pk is None or wanted not in ABOUT[kind]:
        raise NewsError("subject_missing")
    if wanted == "match":
        found: Any = (
            Match.objects.filter(category__module__festival=festival)
            .select_related("category__module", *_PEOPLE)
            .filter(pk=pk)
            .first()
        )
    elif wanted == "category":
        found = (
            EventCategory.objects.filter(module__festival=festival)
            .select_related("module")
            .filter(pk=pk)
            .first()
        )
    else:
        found = (
            PerformanceEntry.objects.filter(category__module__festival=festival)
            .select_related("category__module", "registration__member", "registration__team")
            .filter(pk=pk)
            .first()
        )
    if found is None:
        raise NewsError("subject_missing")
    return {wanted: found}


def _values(post: NewsPost) -> Values:
    if post.match is not None:
        final = post.match.next_match_id is None
        champion = _champion_id(post.match.category) if final else None
        return match_values(post.match, champion)
    if post.performance is not None:
        return performance_values(post.performance)
    if post.category is not None:
        return category_values(post.category, _champion_id(post.category))
    return {}


def _refresh_words(post: NewsPost) -> bool:
    """Fill the names in again. False when the result it speaks of is not there (any more)."""
    values = _values(post)
    line = fill(post.line_raw, values, "en")
    line_hi = fill(post.line_raw_hi, values, "hi")
    if line is None or line_hi is None:
        return False
    post.line, post.line_hi = line, line_hi
    return True


def _small(photo: ContentFile) -> ContentFile:
    photo.seek(0)
    with Image.open(io.BytesIO(photo.read())) as img:
        img.thumbnail((SMALL_SIDE, SMALL_SIDE), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=80, optimize=True)
    photo.seek(0)
    return ContentFile(out.getvalue(), name="small.jpg")


def send(
    festival: Festival, author: MemberProfile, data: dict[str, Any], photo: Any
) -> tuple[NewsPost, bool]:
    """Take in one piece of news. (post, whether it is new): sending it again changes nothing."""
    before = NewsPost.objects.filter(pk=data["id"]).first()
    if before is not None:
        if before.author_id != author.pk or before.festival_id != festival.pk:
            raise NewsError("already_used", 409)
        return before, False
    # A line hidden meanwhile still counts: the phone may have been offline when it was chosen.
    line = PunchLine.objects.filter(pk=data["line"], kind=data["kind"]).first()
    if line is None:
        raise NewsError("line_missing")
    heading, body = data.get("heading", ""), data.get("body", "")
    if photo is None:
        if data["kind"] != NewsKind.NOTICE:
            raise NewsError("photo_missing")
        if not heading and not body:
            raise NewsError("words_missing")
    decides = can_post_notice(author, festival.pk)
    # A trusted journalist posts at once, but who sees the photo stays the choice of the admins.
    may_post = decides or posts_news_at_once(author, festival.pk)
    now = timezone.now()
    post = NewsPost(
        id=data["id"],
        festival=festival,
        kind=data["kind"],
        author=author,
        line_raw=line.text,
        line_raw_hi=line.text_hi,
        heading=heading,
        body=body,
        state=State.POSTED if may_post else State.WAITING,
        photo_public=decides and data.get("photo_public", False),
        posted_at=now if may_post else None,
        decided_by=author if may_post else None,
        decided_at=now if may_post else None,
        **_find_subject(
            festival, data["kind"], data.get("subject_type", ""), data.get("subject_id")
        ),
    )
    if not _refresh_words(post):
        raise NewsError("result_missing", 409)
    if photo is not None:
        try:
            clean = sanitize_private_image(photo)
        except PrivateImageError as exc:
            raise NewsError(exc.code, exc.http_status) from exc
        post.photo_small.save("small.jpg", _small(clean), save=False)
        post.photo.save("photo.jpg", clean, save=False)
    try:
        with transaction.atomic():
            post.save(force_insert=True)
            if may_post:
                _record(author, "news.post", post)
                volunteer_work.news_decided(post)
    except Exception:
        _drop_files(post)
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
            line = one and push._pick(language, one.line, one.line_hi)
            return {
                "title": text["one"] if one else text["many"].format(count=len(waiting)),
                "body": line or text["tap"],
                "url": f"{'/hi' if language == 'hi' else ''}/work/events/{festival.slug}/news",
                "tag": f"news:{festival.pk}",
            }

        phones = push.first_phones(festival, RoleAssignment.Area.STAGE, editors=True)
        push.deliver(phones, f"news:{time.time_ns()}", build)

    push._run_later(job)


def _drop_files(post: NewsPost) -> None:
    for file in (post.photo, post.photo_small):
        if file:
            file.storage.delete(file.name)


def _record(
    actor: MemberProfile, action: str, post: NewsPost, changes: dict[str, Any] | None = None
) -> None:
    record(actor, action, "news", post.pk, str(post), changes)


# ---- Deciding ------------------------------------------------------------------------------


def _lock(pk: UUID, version: int) -> NewsPost:
    post = NewsPost.objects.select_for_update().get(pk=pk)
    if post.version != version:
        raise NewsError("changed", 409)
    return post


@transaction.atomic
def decide(post: NewsPost, decision: str, version: int, actor: MemberProfile) -> NewsPost:
    """POST a waiting one, REFUSE it, HIDE a posted one, or SHOW a hidden one again."""
    post = _lock(post.pk, version)
    now = timezone.now()
    step = (post.state, decision)
    if step == (State.WAITING, "POST"):
        if not _refresh_words(post):
            raise NewsError("result_missing", 409)
        post.state, post.posted_at = State.POSTED, now
    elif step == (State.WAITING, "REFUSE"):
        # FR-010: a refused photo is deleted, once this is really saved.
        gone = [(f.storage, f.name) for f in (post.photo, post.photo_small) if f]
        for storage, name in gone:
            transaction.on_commit(lambda s=storage, n=name: s.delete(n), robust=True)
        post.photo = post.photo_small = ""
        post.state = State.REFUSED
    elif step == (State.POSTED, "HIDE"):
        post.state = State.HIDDEN
    elif step == (State.HIDDEN, "SHOW"):
        post.state = State.POSTED
    else:
        raise NewsError("changed", 409)
    post.decided_by, post.decided_at = actor, now
    post.version += 1
    post.save()
    _record(actor, f"news.{decision.lower()}", post)
    volunteer_work.news_decided(post)
    return post


@transaction.atomic
def change(post: NewsPost, words: dict[str, Any], version: int, actor: MemberProfile) -> NewsPost:
    """An organizer corrects the own words, or opens the photo to everyone."""
    post = _lock(post.pk, version)
    if post.state == State.REFUSED:
        raise NewsError("changed", 409)
    before = {key: getattr(post, key) for key in words}
    for key, value in words.items():
        setattr(post, key, value)
    if not post.photo and not post.heading and not post.body:
        raise NewsError("words_missing")
    changes = diff(before, words)
    if changes:
        post.version += 1
        post.save()
        _record(actor, "news.change", post, changes)
    return post


# ---- Reading -------------------------------------------------------------------------------

_SHOWN = (
    "festival",
    "match__category__module",
    "category__module",
    "performance__category__module",
)


def posted(festival: Festival) -> QuerySet[NewsPost]:
    return NewsPost.objects.filter(festival=festival, state=State.POSTED).select_related(*_SHOWN)


def latest(limit: int) -> list[dict[str, Any]]:
    """The newest of all public events, for the first page between two events."""
    posts = NewsPost.objects.filter(
        state=State.POSTED, festival__is_published=True, festival__is_casual_bucket=False
    )
    return [shown(p) for p in posts.select_related(*_SHOWN)[:limit]]


def _about(post: NewsPost) -> EventCategory | None:
    if post.match is not None:
        return post.match.category
    if post.performance is not None:
        return post.performance.category
    return post.category


def shown(post: NewsPost) -> dict[str, Any]:
    """What everybody may read. No name of the writer."""
    about = _about(post)
    return {
        "id": post.pk,
        "event_slug": post.festival.slug,
        "event_title": post.festival.title,
        "event_title_hi": post.festival.title_hi,
        "kind": post.kind,
        "game": about.module.name if about else "",
        "game_hi": about.module.name_hi if about else "",
        "game_slug": about.module.slug if about else "",
        "match_id": post.match_id,
        "line": post.line,
        "line_hi": post.line_hi,
        "heading": post.heading,
        "body": post.body,
        "photo": "NONE" if not post.photo else "EVERYONE" if post.photo_public else "MEMBERS",
        "posted_at": post.posted_at,
    }


def desk(festival: Festival, member: MemberProfile) -> dict[str, Any]:
    """Organizers: everything of the event. Others who may send: only their own."""
    decides = can_post_notice(member, festival.pk)
    posts = NewsPost.objects.filter(festival=festival)
    if not decides:
        posts = posts.filter(author=member)
    # Values of the newest result in the words of what still waits.
    waiting = posts.filter(state=State.WAITING).select_related(
        *_SHOWN,
        "author",
        *(f"match__{p}" for p in _PEOPLE),
        "performance__registration__member",
        "performance__registration__team",
    )
    rows = []
    for post in waiting.order_by("created_at"):
        rows.append(_desk_row(post, ready=_refresh_words(post)))
    others = posts.exclude(state=State.WAITING).select_related(*_SHOWN, "author")
    rows += [_desk_row(p, ready=True) for p in others.order_by("-decided_at")[:100]]
    return {
        "event_title": festival.title,
        "event_title_hi": festival.title_hi,
        "can_post": decides,
        "can_change_lines": can_post_notice(member, None),
        "waiting": sum(1 for r in rows if r["state"] == State.WAITING),
        "posts": rows,
    }


def _desk_row(post: NewsPost, *, ready: bool) -> dict[str, Any]:
    author = post.author
    return {
        **shown(post),
        "state": post.state,
        "version": post.version,
        "ready": ready,
        "author": author.full_name if author else "",
        "author_hi": author.full_name_hi if author else "",
        "created_at": post.created_at,
    }


def may_see_photo(member: MemberProfile | None, post: NewsPost) -> bool:
    if post.state == State.POSTED and post.festival.is_published:
        return post.photo_public or member is not None
    if member is None:
        return False
    if post.state == State.WAITING and post.author_id == member.pk:
        return can_send_news(member, post.festival_id)
    return can_post_notice(member, post.festival_id)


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
