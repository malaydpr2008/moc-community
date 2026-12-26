"""Spec 076: which game, group and team of the event a file means.

A name that is written the same decides. Then the meaning of the words decides, but only when
exactly one group agrees with all of them. Everything else is asked: nothing is put somewhere by a
guess.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import cached_property, partial
from typing import Any
from uuid import UUID

from django.db.models import QuerySet

from accounts.models import MemberProfile
from core.files import clean
from events.models import (
    ActivityModule,
    ActivityType,
    CategoryModule,
    EventCategory,
    EventRegistration,
    Festival,
    Team,
)
from events.services.files.cells import without_team
from events.services.files.reading import Known
from events.services.files.words import (
    Entry,
    Facts,
    block_phrases,
    entry_of,
    facts_of,
    name_key,
    number,
    tight,
)

ACTIVE = (EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN)
NEW, LEAVE = "new", "leave"
ALIKE = 0.8


@dataclass
class Choice:
    value: str
    name: str = ""
    name_hi: str = ""
    # What the page writes beside it, for example the village of a person.
    note: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"value": self.value, "name": self.name, "name_hi": self.name_hi, "note": self.note}


@dataclass
class Question:
    """Something a person has to decide. ``id`` is the same for the same words, so an answer stays
    good when the file is checked again."""

    id: str
    kind: str  # game | group | team | person | limit | withdrawn | missing | details
    about: dict[str, Any]
    choices: list[Choice]
    suggest: str = ""
    answer: str = ""
    lines: list[dict[str, Any]] = field(default_factory=list)
    count: int = 0
    # Saving waits for the answer. Without it the suggestion counts when this is not set.
    needed: bool = True

    @property
    def open(self) -> bool:
        return self.needed and not self.answer

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "about": self.about,
            "choices": [c.as_dict() for c in self.choices],
            "suggest": self.suggest,
            "answer": self.answer,
            "lines": self.lines[:5],
            "count": self.count,
            "needed": self.needed,
        }


def question_id(kind: str, *words: Any) -> str:
    text = "|".join(str(w) for w in (kind, *words))
    return f"{kind}:{hashlib.sha256(text.encode()).hexdigest()[:16]}"


def known_elsewhere(festival: Festival) -> list[Known]:
    """What a reader knows of these names where nobody has brought in this event yet: the games of
    the site, and in an event with the same games those as well."""

    def names(rows: QuerySet[Any]) -> set[str]:
        return {tight(n) for row in rows.values_list("name", "name_hi") for n in row if n}

    phrases = block_phrases(CategoryModule.objects.filter(active=True).order_by("display_order"))
    library = names(ActivityType.objects.filter(active=True))
    own = names(ActivityModule.objects.filter(festival=festival))
    facts = partial(facts_of, extra=phrases)
    return [Known(games, facts=facts) for games in (library, library | own)]


@dataclass
class TeamHere:
    team: Team
    entry: EventRegistration
    keys: set[str]


class Here:
    """What the event has already, read once."""

    def __init__(self, festival: Festival) -> None:
        self.festival = festival
        self.games = list(
            ActivityModule.objects.filter(festival=festival)
            .select_related("activity_type")
            .order_by("display_order", "name", "pk")
        )
        self.blocks = list(CategoryModule.objects.filter(active=True).order_by("display_order"))
        self.phrases = block_phrases(self.blocks)
        self.groups: dict[UUID, list[EventCategory]] = {g.pk: [] for g in self.games}
        games = {g.pk: g for g in self.games}
        for game in self.games:
            game.festival = festival
        for group in (
            EventCategory.objects.filter(module__festival=festival)
            .select_related("division")
            .prefetch_related("source_modules")
            .order_by("created_at", "name", "pk")
        ):
            # The same game as above: what the file changes about it counts for its groups too.
            group.module = games[group.module_id]
            self.groups[group.module_id].append(group)
        self.library = list(ActivityType.objects.filter(active=True))
        self.teams: dict[UUID, list[TeamHere]] = {}
        # Teams that withdrew or were disqualified.
        self.gone: dict[UUID, list[TeamHere]] = {}
        for entry in (
            EventRegistration.objects.filter(
                category__module__festival=festival, team__isnull=False
            )
            .exclude(category__entry_type=Entry.DOUBLES)
            .select_related("team__lasting_team__game", "category")
            .prefetch_related("team__members__member")
            .order_by("created_at", "pk")
        ):
            self.add_team(entry)

    def add_team(self, entry: EventRegistration) -> TeamHere:
        assert entry.team is not None
        here = TeamHere(entry.team, entry, team_keys(entry.team.name, entry.team.name_hi))
        where = self.teams if entry.status in ACTIVE else self.gone
        where.setdefault(entry.category_id, []).append(here)
        return here

    def add_game(self, game: ActivityModule) -> None:
        self.games.append(game)
        self.groups[game.pk] = []

    def add_group(self, group: EventCategory) -> None:
        self.groups[group.module_id].append(group)

    def facts(self, text: Any) -> Facts:
        return facts_of(text, self.phrases)

    def known(self) -> Known:
        games = {tight(n) for g in self.games for n in (g.name, g.name_hi) if n}
        games |= {tight(n) for a in self.library for n in (a.name, a.name_hi) if n}
        groups = {
            tight(n) for gs in self.groups.values() for g in gs for n in (g.name, g.name_hi) if n
        }
        teams = {k for ts in self.teams.values() for t in ts for k in t.keys}
        kinds: dict[tuple[str, str], set[str]] = {}
        for game in self.games:
            for name in {tight(game.name), tight(game.name_hi)} - {""}:
                for group in self.groups[game.pk]:
                    for label in {"", tight(group.name), tight(group.name_hi)}:
                        kinds.setdefault((name, label), set()).add(group.entry_type)
        return Known(games, groups - games, teams, self.villages, kinds, self.facts)

    @cached_property
    def villages(self) -> frozenset[str]:
        rows = MemberProfile.objects.values_list("village_unit", "village_unit_hi").distinct()
        return frozenset(k for row in rows for v in row if (k := tight(v)))

    # --- games ---

    def game_named(self, text: str) -> list[ActivityModule]:
        want = tight(text)
        return [g for g in self.games if want in {tight(g.name), tight(g.name_hi), tight(g.slug)}]

    def library_named(self, text: str) -> ActivityType | None:
        want = tight(text)
        return next(
            (
                a
                for a in self.library
                if want in {tight(a.name), tight(a.name_hi), tight(a.slug)} - {""}
            ),
            None,
        )

    def games_like(self, text: str) -> list[ActivityModule]:
        return _like(text, self.games, lambda g: (g.name, g.name_hi))

    # --- groups ---

    def group_named(self, game: ActivityModule, text: str) -> list[EventCategory]:
        want = tight(text)
        return [g for g in self.groups[game.pk] if want in {tight(g.name), tight(g.name_hi)}]

    def groups_like(self, game: ActivityModule, text: str) -> list[EventCategory]:
        return _like(text, self.groups[game.pk], lambda g: (g.name, g.name_hi))

    def groups_that_agree(self, game: ActivityModule, facts: Facts) -> list[EventCategory]:
        return [g for g in self.groups[game.pk] if agrees(g, facts)]

    # --- teams ---

    def team_named(self, group: EventCategory, text: str) -> list[TeamHere]:
        return _teams_named(text, self.teams.get(group.pk, []))

    def teams_apart(self, group: EventCategory) -> set[str]:
        """The names of teams that only the word "team" tells apart: "Lions" and "Team Lions"."""
        teams = self.teams.get(group.pk, [])
        count = Counter(k for t in teams for k in t.keys)
        alike = [t.team for t in teams if any(count[k] > 1 for k in t.keys)]
        return {tight(n) for team in alike for n in (team.name, team.name_hi)} - {""}

    def gone_named(self, group: EventCategory, text: str) -> list[TeamHere]:
        return _teams_named(text, self.gone.get(group.pk, []))

    def teams_like(self, group: EventCategory, text: str) -> list[TeamHere]:
        return _like(text, self.teams.get(group.pk, []), lambda t: (t.team.name, t.team.name_hi))


def _teams_named(text: str, teams: list[TeamHere]) -> list[TeamHere]:
    """The whole name counts first: beside "Team Lions" the name "Lions" can be another team."""
    whole = tight(text)
    return (
        [t for t in teams if whole in {tight(t.team.name), tight(t.team.name_hi)}]
        or [t for t in teams if whole in t.keys]
        or [t for t in teams if team_keys(text) & t.keys]
    )


def team_keys(*names: str) -> set[str]:
    """`Team Lions` and `Lions` are one team."""
    return {k for n in names if n for k in (tight(n), tight(without_team(n))) if k}


def _like(text: str, rows: Iterable[Any], names: Any) -> list[Any]:
    want = tight(without_team(text))
    scored = []
    for row in rows:
        best = 0.0
        for name in names(row):
            have = tight(without_team(name)) if name else ""
            if not have or not want:
                continue
            score = SequenceMatcher(None, want, have).ratio()
            if min(len(want), len(have)) >= 4 and (want in have or have in want):
                score = max(score, 0.85)
            # "A" and "B", "Team 1" and "Team 2" are close to each other, and never the same.
            if min(len(want), len(have)) < 4 or _digits(want) != _digits(have):
                score = 0.0
            best = max(best, score)
        if best >= ALIKE:
            scored.append((best, row))
    return [row for _, row in sorted(scored, key=lambda x: -x[0])]


def very_like(text: str, names: list[str]) -> list[str]:
    """Other names in the same file that may be the same one, spelled wrongly. "Lions A" and
    "Lions B" are two on purpose."""
    others = [n for n in names if not (_mark(text) and _mark(n) and _mark(text) != _mark(n))]
    return _like(text, others, lambda name: (name,))


def wrong_letter(one: str, two: str) -> bool:
    """`Men singels` and `Men singles`: one word has a letter too many, too few or a wrong one, or
    two of them changed places. Another letter at the end can make another word."""
    mine, other = name_key(one).split(), name_key(two).split()
    odd = [sorted(pair, key=len) for pair in zip(mine, other, strict=False) if pair[0] != pair[1]]
    if len(mine) != len(other) or len(odd) != 1:
        return False
    ((a, b),) = odd
    if len(a) < 4 or len(b) > len(a) + 1 or _digits(a) != _digits(b):
        return False
    at = next((i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), len(a))
    if len(a) < len(b):
        return a[at:] == b[at + 1 :] and (at < len(a) or b[-1] == "s")
    swapped = a[at : at + 2] == b[at : at + 2][::-1] and a[at + 2 :] == b[at + 2 :]
    return swapped or a[at + 1 :] == b[at + 1 :]


def _mark(name: str) -> str:
    """The letter or number at the end that tells two teams of one place apart."""
    words = name_key(name).split()
    return words[-1] if len(words) > 1 and len(words[-1]) <= 2 else ""


def _digits(text: str) -> str:
    return "".join(c for c in text if c.isdigit())


def same_entry(one: str, two: str) -> bool:
    teams = {Entry.TEAM, Entry.GROUP}
    return one == two or (one in teams and two in teams)


def limits_of(group: EventCategory) -> tuple[str, int | None, int | None]:
    """Gender and ages, also of groups that follow a library group."""
    division = group.division if group.division_id else None
    gender = group.gender_filter or (division.gender if division else "")
    low = group.age_min if group.age_min is not None else (division.age_min if division else None)
    high = group.age_max if group.age_max is not None else (division.age_max if division else None)
    return gender if gender in ("MALE", "FEMALE") else "", low, high


def agrees(group: EventCategory, facts: Facts) -> bool:
    gender, low, high = limits_of(group)
    if facts.entry is not None and not same_entry(facts.entry, group.entry_type):
        return False
    if facts.gender is not None and facts.gender != gender:
        return False
    return facts.ages is None or facts.ages == (low, high)


def speak_of_one(one: Facts, two: Facts) -> bool:
    """Everything the shorter one says, the other one says too: "Men" and "Men Singles"."""

    def within(a: Facts, b: Facts) -> bool:
        rows = ((a.entry, b.entry), (a.gender, b.gender), (a.ages, b.ages))
        return all(mine is None or mine == yours for mine, yours in rows)

    return within(one, two) or within(two, one)


def says_all(group: EventCategory, facts: Facts) -> bool:
    """Every limit of the group stands in the file. "Women" alone is not "Women under 18"."""
    gender, low, high = limits_of(group)
    return (not gender or facts.gender == gender) and (
        (low, high) == (None, None) or facts.ages == (low, high)
    )


def facts_of_group(here: Here, name: str, hints: dict[str, Any]) -> Facts:
    """Everything a file says about a group: its name, and the columns beside it."""
    entry = entry_of(hints.get("play_format")) if hints.get("play_format") else None
    low, high = number(hints.get("age_from")), number(hints.get("age_to"))
    out = Facts(entry=entry, ages=(low, high) if (low, high) != (None, None) else None)
    for word in ("for_whom", "group", "age_tier", "play_format"):
        if clean(hints.get(word)) and not (word == "play_format" and entry):
            out = out.with_(here.facts(hints[word]))
    return out.with_(here.facts(name)) if clean(name) else out
