"""Spec 080: what news can be about, with the story written already.

The list is made when the page of the writer opens. So nothing old lies around, and a corrected
result is right in it. Nobody types a name, a score or a link.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from django.db.models import Q, QuerySet
from django.utils import timezone

from events.models import (
    ActivityModule,
    EntryPhoto,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    NewsKind,
    NewsPost,
    PerformanceEntry,
    PunchLine,
)
from events.services import entry_photos
from events.services.control_board import kept_plan, planned_start
from events.services.names import entry_name
from events.services.news_words import (
    Known,
    Two,
    Values,
    Words,
    both,
    category_values,
    category_words,
    coming_group_words,
    coming_match_words,
    day_name,
    day_words,
    entry_values,
    entry_words,
    fill,
    game_values,
    game_words,
    group_values,
    is_over,
    match_values,
    match_words,
    newest_days,
    performance_values,
    performance_words,
    places_of,
    round_name,
    score_digits,
)
from events.services.winners import DONE, ENDED, KNOCKOUTS, last_ends

Kind = NewsKind
MATCHES, PERFORMANCES, COMING, DAYS, FOUND = 60, 40, 12, 2, 12
PHOTOS = 6  # Of one participant, to tap.
AHEAD = timedelta(hours=36)
FEW_RUNS = 5
# The order of the ready stories. The page shows the first ones at once.
TITLE, NEAR, OTHER, ON_STAGE, DAY, SOON, GAME = range(7)

PEOPLE = tuple(
    f"{side}__{who}"
    for side in ("winner_registration", "side_a_registration", "side_b_registration")
    for who in ("member", "team")
)
NEXT = tuple(
    f"next_match__{side}__{who}"
    for side in ("side_a_registration", "side_b_registration")
    for who in ("member", "team")
)


# ---- What there is -----------------------------------------------------------------------------


def matches(festival: Festival) -> QuerySet[Match]:
    return (
        Match.objects.filter(category__module__festival=festival)
        .exclude(score_payload__has_key="bye")
        .select_related("category__module", "next_match", *PEOPLE, *NEXT)
    )


def groups(festival: Festival) -> QuerySet[EventCategory]:
    return EventCategory.objects.filter(module__festival=festival).select_related("module")


def performances(festival: Festival) -> QuerySet[PerformanceEntry]:
    return PerformanceEntry.objects.filter(category__module__festival=festival).select_related(
        "category__module", "registration__member", "registration__team"
    )


def was_close(match: Match) -> bool:
    """It went to the last set, or a few runs decided it."""
    payload = match.score_payload or {}
    sets = [s for s in payload.get("sets") or [] if isinstance(s, dict)]
    if len(sets) >= 3:
        won = sum((s.get("a") or 0) > (s.get("b") or 0) for s in sets)
        return abs(2 * won - len(sets)) == 1
    text = str(payload.get("result_text") or "")
    count = text.partition("won by ")[2].partition(" run")[0]
    return count.isdecimal() and int(count) <= FEW_RUNS


class Told:
    """What has news already, also news that waits or was taken down."""

    def __init__(self, festival: Festival) -> None:
        about = ("kind", "match", "category", "performance", "day")
        posts = NewsPost.objects.filter(festival=festival).exclude(state=NewsPost.State.REFUSED)
        self._keys: set[tuple[bool, Any]] = set()
        for kind, *subjects in posts.order_by().values_list(*about):
            self._keys |= {(kind == Kind.COMING, pk) for pk in subjects if pk is not None}
        # News about a final is the news about the winners of its group too.
        finals = posts.filter(
            kind__in=(Kind.WINNER, Kind.CLOSE),
            match__next_match=None,
            match__category__format__in=KNOCKOUTS,
        ).exclude(match__stage__in=("THIRD", "GROUP"))
        self._keys |= {(False, pk) for pk in finals.values_list("match__category", flat=True)}

    def __call__(self, pk: UUID | date, *, coming: bool = False) -> bool:
        return (coming, pk) in self._keys


# ---- One thing that news can be about ----------------------------------------------------------


class Ideas:
    def __init__(self, festival: Festival) -> None:
        self.festival = festival
        self.known = Known(festival)
        self.told = Told(festival)
        self.rows: dict[str, dict[str, Any]] = {}
        self._photos: dict[UUID, list[UUID]] = {}
        self._lines: dict[str, list[PunchLine]] = {}
        for line in PunchLine.objects.filter(in_use=True):
            self._lines.setdefault(line.kind, []).append(line)

    def learn_photos(self, entries: Iterable[UUID | None]) -> None:
        """Photos of these that everybody can see already."""
        ids = {pk for pk in entries if pk is not None and pk not in self._photos}
        for pk in ids:
            self._photos[pk] = []
        shown = entry_photos.shown().filter(registration__in=ids).order_by("-created_at")
        for photo, entry in shown.values_list("pk", "registration"):
            if len(self._photos[entry]) < PHOTOS:
                self._photos[entry].append(photo)

    def _line(self, kind: str, values: Values, turn: int) -> UUID | None:
        """A ready line that fits. They take turns, so that not all stories say the same. One about
        the champion comes last: the headline says that already."""
        if kind == NewsKind.NOTICE:
            return None  # "A change today" above "Lunch is ready": only the writer knows.
        fits = [
            line
            for line in self._lines.get(kind, [])
            if fill(line.text, values, "en") and fill(line.text_hi, values, "hi")
        ]
        others = [line for line in fits if "champion" not in places_of(line.text)]
        choice = others or fits
        return choice[turn % len(choice)].pk if choice else None

    def add(
        self,
        kind: str,
        pk: UUID | date,
        title: Two,
        values: Values,
        stories: dict[str, Words | None],
        *,
        order: int,
        at: datetime | None = None,
        told: bool = False,
        entries: Iterable[UUID | None] = (),
        round_label: Two = ("", ""),
        score: str = "",
        front: str = "",
    ) -> str:
        """`front`: what comes before the id in its key when one thing has two stories, one before
        and one after it took place."""
        key = f"{front or kind}:{pk}"
        turn = pk.int if isinstance(pk, UUID) else pk.toordinal()
        self.learn_photos(entries)
        self.rows.setdefault(
            key,
            {
                "key": key,
                "type": kind,
                "id": str(pk),
                "title": both(title)[0],
                "title_hi": both(title)[1],
                "round_label": round_label[0],
                "round_label_hi": round_label[1],
                "score": score,
                "at": at,
                "told": told,
                "order": order,
                "photos": [p for entry in entries if entry for p in self._photos[entry]][:PHOTOS],
                "values": [
                    {"place": place, "text": en, "text_hi": hi}
                    for place, (en, hi) in values.items()
                    if en or hi
                ],
                "stories": [
                    {
                        "kind": story,
                        "line": self._line(story, values, turn),
                        "heading": words.heading,
                        "heading_hi": words.heading_hi,
                        "body": words.body,
                        "body_hi": words.body_hi,
                    }
                    for story, words in stories.items()
                    if words is not None
                ],
            },
        )
        return key

    # -- each kind of thing --

    def match(self, match: Match, at: datetime | None = None) -> str:
        known = self.known
        sides = (match.side_a_registration, match.side_b_registration)
        names = [both(entry_name(side)) for side in sides if side is not None]
        title = " – ".join(n[0] for n in names), " – ".join(n[1] for n in names)
        label = round_name(match)
        if match.status not in DONE:
            return self.add(
                "match",
                match.pk,
                title,
                group_values(match.category),
                {Kind.COMING: coming_match_words(match, known)},
                order=SOON,
                at=at,
                told=self.told(match.pk, coming=True),
                round_label=label,
                front="next",
            )
        title_match = known.is_title(match)
        words = {Kind.WINNER: match_words(match, known)}
        if match.status == Match.Status.COMPLETED:
            words[Kind.CLOSE] = match_words(match, known, close=True)
            if was_close(match) and not title_match:
                words = dict(reversed(words.items()))
        following = match.next_match
        near = following is not None and following.next_match_id is None
        return self.add(
            "match",
            match.pk,
            title,
            match_values(match, known),
            words,
            order=TITLE if title_match else NEAR if near or was_close(match) else OTHER,
            at=at or match.ended_at or match.updated_at,
            told=self.told(match.pk),
            round_label=label,
            score=score_digits(match),
        )

    def group(self, category: EventCategory, at: datetime | None) -> str:
        """The winners of a group. For a knockout that is its final."""
        firsts = self.known.firsts(category)
        entries = [entry.pk for _, entry in self.known.places(category)]
        names = [both(entry_name(entry)) for entry in firsts]
        return self.add(
            "category",
            category.pk,
            (", ".join(n[0] for n in names), ", ".join(n[1] for n in names)),
            category_values(category, self.known),
            {Kind.WINNER: category_words(category, self.known)},
            order=TITLE,
            at=at,
            told=self.told(category.pk),
            entries=entries,
        )

    def coming_group(self, category: EventCategory, at: datetime | None) -> str:
        return self.add(
            "category",
            category.pk,
            self.known.programme(category),
            group_values(category),
            {Kind.COMING: coming_group_words(category, self.known)},
            order=SOON,
            at=at,
            told=self.told(category.pk, coming=True),
            front="next",
        )

    def performance(self, entry: PerformanceEntry) -> str:
        return self.add(
            "performance",
            entry.pk,
            entry_name(entry.registration),
            performance_values(entry),
            {Kind.STAGE: performance_words(entry, self.known)},
            order=ON_STAGE,
            at=entry.updated_at,
            told=self.told(entry.pk),
            entries=[entry.registration_id],
        )

    def entry(self, entry: EventRegistration) -> str:
        return self.add(
            "entry",
            entry.pk,
            entry_name(entry),
            entry_values(entry, entry.category),
            {Kind.MOMENT: entry_words(entry, entry.category, self.known)},
            order=GAME,
            entries=[entry.pk],
        )

    def game(self, module: ActivityModule) -> str:
        words = {Kind.MOMENT: game_words(module), Kind.NOTICE: Words("", "")}
        title = (module.name, module.name_hi)
        return self.add("game", module.pk, title, game_values(module), words, order=GAME)

    def day(self, day: date) -> str:
        name, words = day_name(self.festival, day), day_words(self.festival, day, self.known)
        return self.add("day", day, name, {}, {Kind.REPORT: words}, order=DAY, told=self.told(day))

    # -- all of them --

    def collect(self) -> None:
        festival = self.festival
        over = matches(festival).filter(status__in=DONE, winner_registration__isnull=False)
        played = list(over.annotate(over_at=ENDED).order_by("-over_at")[:MATCHES])
        ends = last_ends(festival)
        decided = [g for g in groups(festival) if g.winners_published or g.pk in ends]
        self.known.learn(decided)
        titles = {match.pk: match.category_id for match in played if self.known.is_title(match)}
        for match in played:
            # Nobody wants to read that a match did not take place, unless it was the final.
            if match.status != Match.Status.WALKOVER or match.pk in titles:
                self.match(match, match.over_at)  # type: ignore[attr-defined]
        told = set(titles.values())
        winners = [g for g in decided if g.pk not in told and self.known.firsts(g)]
        self.learn_photos(entry.pk for g in winners for _, entry in self.known.places(g))
        for group in winners:
            self.group(group, group.winners_published_at or ends.get(group.pk))
        Status = PerformanceEntry.Status
        on_stage = performances(festival).filter(status__in=(Status.PERFORMING, Status.COMPLETED))
        shows = list(on_stage.order_by("-updated_at")[:PERFORMANCES])
        self.learn_photos(show.registration_id for show in shows)
        for show in shows:
            self.performance(show)
        self.collect_coming()
        for day in newest_days(festival, DAYS):
            self.day(day)
        for module in ActivityModule.objects.filter(festival=festival):
            if module.display_name:
                self.game(module)

    def collect_coming(self) -> None:
        """The next hours: finals and programmes first, then what begins first."""
        now, plan = timezone.now(), kept_plan(self.festival)
        rows: list[tuple[bool, datetime, str, Match | EventCategory]] = []
        waiting = matches(self.festival).filter(
            status=Match.Status.SCHEDULED,
            side_a_registration__isnull=False,
            side_b_registration__isnull=False,
        )
        for match in waiting:
            at = planned_start(match, plan.get(match.pk))
            if at and now <= at <= now + AHEAD:
                last = match.next_match_id is None and match.stage not in ("GROUP", "THIRD", "")
                rows.append((not last, at, str(match.pk), match))
        for group in groups(self.festival):
            planned = plan.get(group.pk)
            begun = group.stage_started_at is not None or is_over(group)
            if group.is_stage and planned and planned.start and not begun:
                if now <= planned.start <= now + AHEAD:
                    rows.append((False, planned.start, str(group.pk), group))
        for _, at, _, item in sorted(rows, key=lambda row: row[:3])[:COMING]:
            if isinstance(item, Match):
                self.match(item, at)
            else:
                self.coming_group(item, at)

    def start(self, asked: dict[str, UUID]) -> str | None:
        """The story that a tap on another page asks for. None when that is not there."""
        if pk := asked.get("match"):
            match = matches(self.festival).filter(pk=pk).first()
            return self._with_story(self.match(match)) if match else None
        if pk := asked.get("group"):
            return self._winners(pk)
        if pk := asked.get("photo"):
            here = entry_photos.shown().filter(**{entry_photos.EVENT: self.festival})
            photo = here.filter(pk=pk).first()
            return self._of_photo(photo) if photo else None
        return None

    def _with_story(self, key: str) -> str | None:
        return key if self.rows[key]["stories"] else None

    def _winners(self, pk: UUID) -> str | None:
        category = groups(self.festival).filter(pk=pk).first()
        if category is None or not self.known.firsts(category):
            return None
        finals = matches(self.festival).filter(category=category, next_match=None, status__in=DONE)
        final = next((match for match in finals if self.known.is_title(match)), None)
        if final is not None:
            return self.match(final)
        return self.group(category, category.winners_published_at)

    def _of_photo(self, photo: EntryPhoto) -> str:
        """First place, else the performance, else a nice moment of this participant."""
        entry = photo.registration
        first = entry.pk in [e.pk for e in self.known.firsts(entry.category)]
        if first and not self.told(entry.category_id):
            return self.group(entry.category, entry.category.winners_published_at)
        show = performances(self.festival).filter(registration=entry).first()
        if show is not None:
            key = self.performance(show)
            if self._with_story(key):
                return key
        return self.entry(entry)


def _sorted(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """What has no news yet comes first, then the more important, then the newer. What comes next
    is in the order in which it begins."""

    def place(row: dict[str, Any]) -> tuple[bool, int, float]:
        at = row["at"].timestamp() if row["at"] else 0
        return row["told"], row["order"], at if row["order"] == SOON else -at

    return sorted((row for row in rows if row["stories"]), key=place)


def subjects(festival: Festival, asked: dict[str, UUID]) -> tuple[list[dict[str, Any]], str | None]:
    """Everything that news can be about, and the key of what `asked` names."""
    ideas = Ideas(festival)
    ideas.collect()
    start = ideas.start(asked)
    return _sorted(ideas.rows.values()), start


def find(festival: Festival, search: str) -> list[dict[str, Any]]:
    """Participants by name or village, for a nice moment. Only what other people see too."""
    words = search.split()[:4]
    if len("".join(words)) < 2:
        return []
    entries = entry_photos.entries(festival)
    fields = ("member__full_name", "member__village_unit", "team__name")
    for word in words:
        name = Q()
        for field in (*fields, "team__members__member__full_name"):
            name |= Q(**{f"{field}__icontains": word}) | Q(**{f"{field}_hi__icontains": word})
        entries = entries.filter(name)
    ideas = Ideas(festival)
    found = list(entries.order_by("member__full_name", "team__name", "pk").distinct()[:FOUND])
    ideas.learn_photos(entry.pk for entry in found)
    for entry in found:
        ideas.entry(entry)
    return list(ideas.rows.values())
