"""Spec 076: one file brings in games, groups, teams and players.

Checking and saving run the same code in one transaction. A check stops before the people of the
list are saved and takes everything back, so what it shows is what saving would do. Saving works
only when no question is open and the result is still the one that was shown (its seal).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field, replace
from itertools import combinations
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import MemberProfile, community_today
from accounts.services.guests import create_guest_profile
from accounts.services.member_import import _key as text_key
from accounts.services.name_match import similar
from accounts.services.person_numbers import show_number
from core.files import clean
from core.history import record
from core.names import same_text
from events.models import (
    ActivityModule,
    Draw,
    EventCategory,
    EventRegistration,
    Festival,
    LastingTeam,
    LastingTeamPlayer,
    Match,
    RegistrationImport,
    Team,
    TeamGame,
    TeamMember,
)
from events.services.caps import place_limit
from events.services.eligibility import effective_age
from events.services.excel_io import contains_devanagari
from events.services.files import words
from events.services.files.cells import split_name
from events.services.files.fields import GAME_FIELDS, GROUP_FIELDS, WHO
from events.services.files.finding import (
    ACTIVE,
    LEAVE,
    NEW,
    Choice,
    Here,
    Question,
    TeamHere,
    agrees,
    facts_of_group,
    question_id,
    says_all,
    speak_of_one,
    team_keys,
    very_like,
    wrong_letter,
)
from events.services.files.games import (
    Change,
    Made,
    change_game,
    change_group,
    make_game,
    make_group,
    wanted_game,
    wanted_group,
)
from events.services.files.people import (
    NOT_IN,
    Row,
    TeamWords,
    ages_apart,
    differ,
    for_the_engine,
    into_one,
    kind_of_items,
    lines_left,
    listed_twice,
    names_of_pair,
    other_details,
    pairs_of,
    players_out,
    put_together,
    singles_of,
    teams_of,
)
from events.services.files.reading import REMARKS, Found, Item, Left, read_file, read_text
from events.services.files.roles import (
    captain_code,
    codes_of,
    is_the_team,
    role_name,
    roles_in,
)
from events.services.files.undo import as_before
from events.services.files.words import Entry, Facts, name_key, role_of, tight
from events.services.final_lists import need_unlocked
from events.services.import_undo import AddedByImport, drop_unused_cards
from events.services.registration_excel import (
    LIVE_LOCKED_STATUSES,
    MEMBER_UPDATE_FIELDS,
    STATUS_ALIASES,
    ReadyRow,
    ReadyRows,
    _analyze_registration_sheet,
    _join_distinct_notes,
    _resolve_pair_status_target,
    replaced_by_sheet,
    save_drafts,
)
from events.services.team_entries import _game_of, limits, touch_entries
from events.services.teams import TeamError

ONE, APART, ENTER, KEEP, OUT, TAKE = "one", "apart", "enter", "keep", "out", "take"
TEAMS = (Entry.TEAM, Entry.GROUP)
Status = EventRegistration.Status
# What a file can change about an entry that is there.
OF_AN_ENTRY = ("status", "notes", "performance_title", "needs_partner", "requested_partner_name")
OF_A_PERSON = (*MEMBER_UPDATE_FIELDS, "age_group")
# Of a person everybody may see only these: a log keeps no other value.
SEEN_BY_ALL = {"full_name", "full_name_hi", "village_unit", "village_unit_hi"}
# Columns the site knows, but not in a list of entries.
NOT_HERE = {"address", "work_occupation", "entries"}


@dataclass
class Source:
    """What was given: a file, or text pasted into the page."""

    name: str = ""
    content: bytes = b""
    text: str = ""
    # The game from whose page it was given; it is meant when the file names none.
    game_id: str = ""

    def read(self, here: Here, game: str) -> Found:
        known = here.known()
        if self.content:
            return read_file(self.name, self.content, known, game)
        return read_text(self.text, known, game)

    def stamp(self) -> str:
        return hashlib.sha256(self.content or self.text.encode()).hexdigest()


class NotSaved(Exception):
    """Saving was asked for, but a question is open or something has changed since the check."""

    def __init__(self, code: str, check: dict[str, Any]) -> None:
        super().__init__(code)
        self.code = code
        self.check = check


@dataclass(eq=False)
class _Place:
    """One game or one group as the file names it."""

    name: str
    game: Any = None
    raw: dict[str, Any] = field(default_factory=dict)
    hints: dict[str, str] = field(default_factory=dict)
    items: list[Item] = field(default_factory=list)
    lines: list[Item] = field(default_factory=list)
    notes: list[dict[str, str]] = field(default_factory=list)
    # The file describes it; it is more than a heading above some names.
    told: bool = False

    def take(self, values: dict[str, Any], fields: Iterable[str]) -> None:
        for what in fields:
            value = values.pop(what, None)
            if not clean(value):
                continue
            self.told = True
            if what in self.raw and not same_text(self.raw[what], value):
                said = {"code": "said_twice", "what": what, "value": clean(value)[:60]}
                self.notes.append(said)
                continue
            self.raw.setdefault(what, value)


@dataclass(eq=False)
class _Line:
    """One person of the file in one group, on the way into the site."""

    row: Row
    group: EventCategory
    values: dict[str, Any] = field(default_factory=dict)
    team: _Team | None = None
    # Who it is: known before anybody is asked, and what staff said (member, one new person, apart).
    member: MemberProfile | None = None
    said: tuple[MemberProfile | None, str, bool] | None = None
    draft: Any = None
    codes: list[str] = field(default_factory=list)
    # On the site somebody only typed the name, without a card. The person of the file takes this
    # place when the file knows more; if not (``there``), all stays as it is.
    place: TeamMember | None = None
    there: bool = False

    @property
    def why_left(self) -> str:
        d = self.draft
        if d is None:
            return ""
        if d.problems:
            running = any(p["code"] == "activity_live_locked" for p in d.problems)
            return "game_running" if running else "not_understood"
        if d.pair_conflict:
            return "already_paired"
        return "by_you" if d.registration_action == "skip" else ""


@dataclass(eq=False)
class _Team:
    words: TeamWords
    team: Team
    entry: EventRegistration
    status: str = "same"
    changes: list[Change] = field(default_factory=list)
    notes: list[dict[str, Any]] = field(default_factory=list)
    lines: list[_Line] = field(default_factory=list)
    before: list[TeamMember] = field(default_factory=list)
    # Letters that held a place, and whom staff takes out.
    out: list[TeamMember] = field(default_factory=list)

    @property
    def roles(self) -> list[dict[str, Any]]:
        return roles_in(self.team)


@dataclass(eq=False)
class _Part:
    """One group with everything the file says about it."""

    group: EventCategory
    items: list[Item] = field(default_factory=list)
    teams: list[_Team] = field(default_factory=list)
    lines: list[_Line] = field(default_factory=list)
    notes: list[dict[str, Any]] = field(default_factory=list)
    # Pairs of the site with a typed name that the file lists as well.
    met: set[UUID] = field(default_factory=set)


def _hints_key(hints: dict[str, str]) -> tuple[tuple[str, str], ...]:
    return tuple(sorted((k, tight(v)) for k, v in hints.items() if clean(v)))


def _what_it_says(item: Item) -> str:
    name = item.values.get("text") or item.values.get("full_name") or ""
    return " · ".join(p for p in (clean(item.team), clean(name)) if p) or item.group or item.game


class _Bringing:
    def __init__(
        self,
        festival: Festival,
        source: Source,
        *,
        actor: MemberProfile | None,
        answers: dict[str, str],
        lang: str,
    ) -> None:
        self.festival, self.source, self.actor = festival, source, actor
        self.answers, self.lang = answers, lang
        self.here = Here(festival)
        self.was_empty = not self.here.games
        self.chosen = next((g for g in self.here.games if str(g.pk) == source.game_id), None)
        self.questions: list[Question] = []
        self.added = AddedByImport()
        self.fresh: set[UUID] = set()  # games and groups this file makes
        self.made: dict[UUID, Made] = {}
        self.called: dict[UUID, list[str]] = {}
        self.game_of: dict[str, ActivityModule | None] = {}
        self.games: list[ActivityModule] = []
        self.game_places: list[_Place] = []  # the games, as the file names them
        self.places: list[_Place] = []  # and the groups
        self.parts: dict[UUID, _Part] = {}
        self.changed: list[tuple[str, Any, dict[str, Any]]] = []
        self.entering: list[_Line] = []
        self.typed: list[list[_Line]] = []  # a player, or the two of a pair
        self.drafts: list[Any] = []
        self.skip: set[str] = set()
        self.team_games: dict[UUID, TeamGame | None] = {}
        self.pages: dict[UUID, list[LastingTeam]] = {}
        self.found = source.read(self.here, self.chosen.name if self.chosen else "")
        self.left = self.found.left
        self.only_games = all(i.what in ("game", "group") for i in self.found.items)

    def plan(self) -> None:
        self._read_games()
        self._read_groups()
        self._read_people()
        self._who_they_are()
        for part in self.parts.values():
            part.notes += listed_twice(x.row for x in part.lines)
            for team in part.teams:
                team.notes += listed_twice(x.row for x in team.lines)
                self._who_leaves(team)
                self._captains(team)
            self._compare(part)

    # --- Questions -------------------------------------------------------------------------------

    def _ask(
        self,
        kind: str,
        about_id: list[Any],
        about: dict[str, Any],
        choices: list[Choice],
        *,
        suggest: str = "",
        items: Iterable[Item] = (),
        lines: Iterable[_Line] = (),
        needed: bool = True,
    ) -> str:
        asked = question_id(kind, *about_id)
        answer = self.answers.get(asked, "")
        if answer not in {c.value for c in choices}:
            answer = ""
        shown = [{"sheet": i.sheet, "line": i.no, "text": _what_it_says(i)[:120]} for i in items]
        shown += [{"sheet": x.row.sheet, "line": x.row.no, "text": self._where(x)} for x in lines]
        question = Question(asked, kind, about, choices, suggest, answer, needed=needed)
        question.lines, question.count = shown[:5], len(shown)
        self.questions.append(question)
        return answer

    def _leave(self, items: Iterable[Item], why: str) -> None:
        self.left += [Left(i.sheet, i.no, _what_it_says(i)[:200], why) for i in items]

    def _name(self, thing: Any) -> str:
        return (thing.name_hi if self.lang == "hi" else "") or thing.name or thing.name_hi

    def _where(self, line: _Line) -> str:
        parts = [self._name(line.group.module), self._name(line.group)]
        if line.team is not None:
            parts.append(self._name(line.team.team))
        return " · ".join(parts)

    def _value(self, thing: Any) -> str:
        """What stands for a game or group in an answer; the same each time the file is read."""
        return f"made:{tight(thing.name)}" if thing.pk in self.fresh else str(thing.pk)

    def _choices(self, things: Iterable[Any], *more: str) -> list[Choice]:
        rows = [Choice(self._value(t), t.name, t.name_hi) for t in things]
        return rows + [Choice(value) for value in more if value]

    def _call(self, thing: Any, name: str) -> None:
        """The file uses another word for it: shown, so that a wrong match is seen."""
        if tight(name) and tight(name) not in {tight(thing.name), tight(thing.name_hi)}:
            names = self.called.setdefault(thing.pk, [])
            if clean(name) not in names:
                names.append(clean(name))

    def _remember(self, thing: Any, made: Made, what: str) -> None:
        if thing.pk in self.made:
            self.made[thing.pk].and_then(made)
        else:
            self.made[thing.pk] = made
        if made.before and thing.pk not in self.fresh:
            self.changed.append((what, thing, made.before))

    # --- Games -----------------------------------------------------------------------------------

    def _read_games(self) -> None:
        places: dict[str, _Place] = {}
        for item in self.found.items:
            place = places.setdefault(tight(item.game), _Place(item.game))
            place.items.append(item)
            hindi = item.values.pop("activity_hi", None)
            if clean(hindi):
                place.raw.setdefault("activity_hi", hindi)
            if item.what in ("game", "group"):
                place.take(item.values, GAME_FIELDS)
        self.game_places = list(places.values())
        slips = _slips(self.game_places)
        # A name with a wrong letter comes last, when the right one is there.
        for word, place in sorted(places.items(), key=lambda p: id(p[1]) in slips):
            game = self._which_game(place)
            self.game_of[word] = game
            if game is not None and game not in self.games:
                self.games.append(game)

    def _which_game(self, place: _Place) -> ActivityModule | None:
        here, name = self.here, place.name
        named = bool(tight(name))
        same = here.game_named(name) if named else []
        if self.chosen is not None and (not named or self.chosen in same):
            same = [self.chosen]
        if not named and not same and len(here.games) == 1:
            same = list(here.games)
        if len(same) == 1:
            return self._known_game(same[0], place)
        if not named and not here.games:
            self._leave(place.items, "no_game")
            return None
        near = here.games_like(name) if named and not same else []
        # "Small ball" beside "Ball": the file names that game itself as well. Two lines of a list
        # of games are two games then; in a list of people nobody can know.
        too = {g.pk: p for g in near if (p := self._named_too(g, place)) is not None}
        told = {g for g, other in too.items() if _described(place) and _described(other)}
        like = same or [g for g in near if g.pk not in told]
        best = next((self._value(g) for g in like if g.pk not in too), "")
        # A column of ticks below a word that nobody knows can be a game, or just "Present".
        unsure = bool(place.items) and all(i.unsure for i in place.items)
        # A file without people only describes games: a name unlike all others is a new one. But
        # "Asha One: Singles, Doubles" is written like a game with its groups.
        plan = self.only_games and not all(i.in_short for i in place.items)
        clear = _described(place) or self.was_empty or plan or here.library_named(name)
        if named and not like and clear and not unsure:
            return self._new_game(place)
        answer = self._ask(
            "game",
            [tight(name)],
            {"name": name},
            self._choices(here.games, NEW if named else "", LEAVE),
            suggest=best or (NEW if named and not unsure and not like else ""),
            items=place.items,
        )
        if answer == NEW:
            return self._new_game(place)
        if answer == LEAVE:
            self._leave(place.items, "by_you")
        chosen = next((g for g in here.games if answer and self._value(g) == answer), None)
        return self._known_game(chosen, place) if chosen is not None else None

    def _named_too(self, game: ActivityModule, place: _Place) -> _Place | None:
        """Where the file names this game as well, when ``place`` is no wrong spelling of it."""
        names = {tight(game.name), tight(game.name_hi)} - {"", tight(place.name)}
        others = (p for p in self.game_places if tight(p.name) in names)
        return next((p for p in others if not wrong_letter(place.name, p.name)), None)

    def _known_game(self, game: ActivityModule, place: _Place) -> ActivityModule:
        made = change_game(game, wanted_game(place.raw), self.lang)
        made.notes += place.notes
        self._remember(game, made, "game")
        self._call(game, place.name)
        return game

    def _new_game(self, place: _Place) -> ActivityModule:
        game, made = make_game(self.here, place.name, wanted_game(place.raw))
        made.notes += place.notes
        self.fresh.add(game.pk)
        self._remember(game, made, "game")
        return game

    # --- Groups ----------------------------------------------------------------------------------

    def _read_groups(self) -> None:
        self.places = places = self._group_places()
        order = {id(p): n for n, p in enumerate(places)}
        found: list[tuple[int, _Place, EventCategory]] = []
        # What the file describes comes first: the lines of people then find it by its name. A
        # name with a wrong letter comes last, when the right one is there.
        self.slips = _slips(places)
        for place in sorted(places, key=lambda p: (not p.told, id(p) in self.slips)):
            group = self._which_group(place)
            if group is not None:
                found.append((order[id(place)], place, group))
        for _, place, group in sorted(found, key=lambda f: f[0]):
            part = self.parts.setdefault(group.pk, _Part(group))
            part.items += place.items

    def _group_places(self) -> list[_Place]:
        """Where the lines of the file stand. The same name beside other words is another group:
        "Men" with "Teams", and "Men" with "Pairs"."""
        beside: dict[tuple[UUID, str], set[Any]] = {}
        placed = [(i, self.game_of[tight(i.game)]) for i in self.found.items]
        for item, game in placed:
            if game is not None and _hints_key(item.hints):
                names = beside.setdefault((game.pk, tight(item.group)), set())
                names.add(_hints_key(item.hints))
        places: dict[tuple[Any, ...], _Place] = {}
        nameless: dict[UUID, _Place] = {}
        of_all: dict[UUID, _Place] = {}  # said below the game: it holds for each of its groups
        for item, game in placed:
            if game is None:
                continue
            name, hints = item.group, {k: v for k, v in item.hints.items() if clean(v)}
            if tight(name) and len(beside.get((game.pk, tight(name)), ())) > 1:
                name, hints = "", {"group": name, **hints}
            hindi = item.values.pop("group_hi", None)
            if item.what == "game":
                fields = {f for f in GROUP_FIELDS if clean(item.values.get(f))}
                if not fields and not hints:
                    continue
                if not item.row or not (hints or fields & set(WHO)):
                    of_all.setdefault(game.pk, _Place("", game)).take(item.values, GROUP_FIELDS)
                    of_all[game.pk].lines.append(item)
                    continue
                last = nameless.get(game.pk)
                if last is None or fields & set(last.raw):
                    last = nameless[game.pk] = _Place("", game)
                    places[(game.pk, "", len(places))] = last
                last.take(item.values, GROUP_FIELDS)
                last.hints.update(hints)
                last.lines.append(item)
                continue
            where = (game.pk, tight(name), _hints_key(hints))
            place = places.setdefault(where, _Place(name, game, hints=hints))
            if clean(hindi):
                place.raw.setdefault("group_hi", hindi)
            if item.what == "group":
                place.take(item.values, GROUP_FIELDS)
                place.lines.append(item)
            else:
                place.items.append(item)
        for pk, general in of_all.items():
            groups = [p for p in places.values() if p.game.pk == pk]
            for place in groups:
                place.raw = {**general.raw, **place.raw}
                place.told = True
            if not groups:
                places[(pk, "", len(places))] = general
        return list(places.values())

    def _which_group(self, place: _Place) -> EventCategory | None:
        here, game, name = self.here, place.game, place.name
        named = bool(tight(name))
        raw = {**place.raw, **place.hints}
        want, facts = wanted_group(here, name, raw)
        want.notes += place.notes
        beside = facts_of_group(here, "", raw)
        if facts.ages is None:
            beside = replace(beside, ages=None)  # Ages that nobody can have are named already.
        kind = kind_of_items(place.items)
        same = here.group_named(game, name) if named else []
        if len(same) == 1 and (place.told or agrees(same[0], beside)):
            return self._known_group(same[0], place, want, beside)
        groups = here.groups[game.pk]
        fitting = [g for g in groups if _may_take(g, kind)]
        agree = [g for g in fitting if agrees(g, facts) and not self._is_another(g, place, facts)]
        if not same and not named and facts == Facts():
            if len(fitting) == 1:
                return self._known_group(fitting[0], place, want, beside)
            if not groups:
                return self._new_group(place, want, facts, kind)
        elif not same:
            sure = [g for g in agree if says_all(g, facts) and not here.facts(g.name).rest]
            if not facts.rest and len(agree) == 1 and sure:
                return self._known_group(sure[0], place, want, beside)
            fresh = game.pk in self.fresh and id(place) not in self.slips
            if place.told or self.only_games or fresh:
                return self._new_group(place, want, facts, kind)
        said = " · ".join(dict.fromkeys(clean(w) for w in (name, *place.hints.values()) if w))
        # Beside "Mixed doubles" the word "Doubles" is no wrong spelling of it.
        spelled = [
            g
            for g in (here.groups_like(game, name) if named else [])
            if agrees(g, facts) and not (_holds(g, name) and self._is_another(g, place, facts))
        ]
        says = (facts.entry, facts.gender, facts.ages) != (None, None, None)
        like = same or spelled[:1] or (agree if says or not said else [])
        may_be_new = bool(said)
        answer = self._ask(
            "group",
            [self._value(game), tight(name), *_hints_key(place.hints)],
            {"name": said, "game": self._name(game)},
            self._choices(groups, NEW if may_be_new else "", LEAVE),
            suggest=self._value(like[0]) if len(like) == 1 else NEW if said and not like else "",
            items=place.items or place.lines,
        )
        if answer == NEW:
            return self._new_group(place, want, facts, kind)
        if answer == LEAVE:
            self._leave(place.items or place.lines, "by_you")
        chosen = next((g for g in groups if answer and self._value(g) == answer), None)
        return self._known_group(chosen, place, want, beside) if chosen is not None else None

    def _is_another(self, group: EventCategory, place: _Place, facts: Facts) -> bool:
        """The file names this group itself as well, so other words can mean another one. Two lines
        of a list of games always do. In lists of people "Doubles" and "Mixed doubles" do: only
        below a list of the games "Men" can be short for its "Men singles". And one with teams is
        never one with pairs."""
        names = {tight(group.name), tight(group.name_hi)} - {tight(place.name)}
        kind = kind_of_items(place.items)
        for other in self.places:
            if other is place or other.game is not place.game or not tight(other.name):
                continue
            if tight(other.name) not in names:
                continue
            if place.told and other.told:
                return True
            if kind is not None and kind_of_items(other.items) not in (None, kind):
                return True
            theirs = facts_of_group(self.here, other.name, {**other.raw, **other.hints})
            if not (speak_of_one(facts, theirs) if other.told else facts == theirs):
                return True
        return False

    def _known_group(
        self, group: EventCategory, place: _Place, want: Any, facts: Facts
    ) -> EventCategory:
        made = change_group(self.here, group, want, facts if place.told else Facts(), self.lang)
        self._remember(group, made, "group")
        self._call(group, place.name or " · ".join(place.hints.values()))
        return group

    def _new_group(
        self, place: _Place, want: Any, facts: Facts, kind: str | None
    ) -> EventCategory | None:
        if place.game.live_status in LIVE_LOCKED_STATUSES:
            self._leave(place.items or place.lines, "game_running")
            return None
        spoken = " ".join(clean(w) for w in place.hints.values())
        group, made = make_group(
            self.here, place.game, place.name, want, facts, entry=kind, spoken=spoken
        )
        self.fresh.add(group.pk)
        self._remember(group, made, "group")
        return group

    # --- Teams and people ------------------------------------------------------------------------

    def _read_people(self) -> None:
        for part in self.parts.values():
            if not part.items:
                continue
            kind = part.group.entry_type
            if kind in TEAMS:
                self._read_teams(part)
                continue
            if kind == Entry.DOUBLES:
                rows = pairs_of(part.items, self.left, self.here.villages)
                known = self._pairs_with_a_name(part.group)
            else:
                rows, teams = singles_of(part.items, self.left, self.here.villages)
                known = {}
                if teams:
                    part.notes.append({"code": "teams_not_kept"})
            together: dict[str, list[Row]] = {}
            for row in rows:
                together.setdefault(row.pair or f"#{id(row)}", []).append(row)
            for some in together.values():
                lines = [_Line(row, part.group, for_the_engine(row)) for row in some]
                part.lines += lines
                pair = known.get(frozenset(name_key(r.name) for r in some))
                if pair is not None:
                    part.met.add(pair.pk)
                    self._meet_pair(pair, lines)
                self.entering += [x for x in lines if not x.there]

    def _meet_pair(self, pair: EventRegistration, lines: list[_Line]) -> None:
        """One of the two, or both, are only typed names on the site."""
        both = list(pair.team.members.all())
        places = {name: m for m in both for name in _names_of(m)}
        here = [places.get(name_key(x.row.name)) for x in lines]
        more = any(
            _knows_more(_not_typed(x.values, m), m.member if m is not None else None)
            for x, m in zip(lines, here, strict=True)
        )
        if not more and not any(_says_else(x.values, pair) for x in lines):
            for line in lines:
                line.there = True
            return
        for line, place in zip(lines, here, strict=True):
            if place is None:
                # Both names stood in one place: "Asha & Bina".
                (whole,) = both
                line.place = whole if line is lines[0] else TeamMember(team=pair.team)
            elif place.member is None:
                line.place = place
            elif not differ(line.values, _as_values(place.member)):
                line.member = place.member
        self.typed.append(lines)

    def _pairs_with_a_name(self, group: EventCategory) -> dict[frozenset[str], EventRegistration]:
        """Pairs on the site where one of the two is only a name; the engine looks for cards."""
        if group.pk in self.fresh:
            return {}
        entries = (
            EventRegistration.objects.filter(
                category=group,
                status__in=ACTIVE,
                team__isnull=False,
                team__members__member__isnull=True,
            )
            .select_related("team")
            .prefetch_related("team__members__member")
            .distinct()
        )
        found: dict[frozenset[str], EventRegistration] = {}
        for entry in entries:
            names = [
                m.display_name if m.member_id is not None else _typed(m)[0]
                for m in entry.team.members.all()
            ]
            if len(names) == 1:
                names = names_of_pair(names[0], self.here.villages)
            found.setdefault(frozenset(name_key(n) for n in names), entry)
        return found

    def _read_teams(self, part: _Part) -> None:
        said = teams_of(part.items, self.left, self.here.teams_apart(part.group))
        names = [w.name for w in said]
        found: dict[UUID, _Team] = {}
        for one in said:
            team = self._which_team(part, one, names)
            if team is None:
                continue
            first = found.setdefault(team.team.pk, team)
            if first is not team:
                # Listed under two names, for example once in English and once in Hindi.
                put_together(first.words, one)
                first.changes += team.changes
                first.notes += [n for n in team.notes if n not in first.notes]
                if first.status == "same":
                    first.status = team.status
                continue
            alike = very_like(one.name, [n for n in names if n != one.name])
            if alike:
                team.notes.append({"code": "like_another", "value": alike[0]})
        part.teams = list(found.values())
        for team in part.teams:
            typed = {n: m for m in team.before if m.member_id is None for n in _names_of(m)}
            for row in team.words.rows:
                line = _Line(row, part.group, for_the_engine(row), team)
                team.lines.append(line)
                place = typed.get(name_key(row.name))
                if place is not None:
                    typed = {n: m for n, m in typed.items() if m is not place}
                    has = codes_of(place, team.team, team.roles)
                    told = {c for _, c in _codes_said(team.roles, row.role)} - {None}
                    if _knows_more(_not_typed(line.values, place), None) or told - set(has):
                        line.place = place
                        self.typed.append([line])
                    else:
                        line.there = True
                        continue
                self.entering.append(line)
        bare_teams = [t for t in part.teams if t.status == "new" and not t.lines]
        if len(bare_teams) > 2 and len(bare_teams) == len(part.teams):
            part.notes.append({"code": "only_team_names", "count": len(bare_teams)})

    def _which_team(self, part: _Part, said: TeamWords, names: list[str]) -> _Team | None:
        here, group = self.here, part.group
        same = here.team_named(group, said.name)
        if len(same) == 1:
            return self._known_team(same[0], said)
        gone = [] if same else here.gone_named(group, said.name)
        if gone:
            return self._team_is_back(part, gone[-1], said)
        in_file = {k for n in names for k in team_keys(n)}
        like = same or [t for t in here.teams_like(group, said.name) if not t.keys & in_file]
        if not like:
            return self._new_team(part, said)
        choices = [Choice(str(t.team.pk), t.team.name, t.team.name_hi) for t in like]
        answer = self._ask(
            "team",
            [group.pk, tight(said.name)],
            {"name": said.name, "game": self._name(group.module), "group": self._name(group)},
            [*choices, Choice(NEW), Choice(LEAVE)],
            suggest=choices[0].value,
            items=[
                i for i in part.items if tight(i.team or i.values.get("text")) == tight(said.name)
            ],
        )
        if answer == NEW:
            return self._new_team(part, said)
        if answer == LEAVE:
            self._leave_team(said, "by_you")
        chosen = next((t for t in like if str(t.team.pk) == answer), None)
        return self._known_team(chosen, said) if chosen is not None else None

    def _leave_team(self, said: TeamWords, why: str) -> None:
        self.left.append(Left(said.sheet, said.no, said.name, why))
        for row in said.rows:
            self.left += lines_left(row, f"{said.name} · {row.name}", why)

    def _known_team(self, found: TeamHere, said: TeamWords) -> _Team:
        team = found.team
        here = list(team.members.all())
        if said.out_by_rows and self._others_play(said, team, here):
            # A short correction, "Chaya of the Tigers has withdrawn": it is about this player.
            players_out(said, list(said.rows), self.left)
            said.values.pop("status")
        this = _Team(said, team, found.entry, before=here, notes=list(said.notes))
        if tight(said.name) not in {tight(team.name), tight(team.name_hi)}:
            this.notes.append({"code": "written_as", "value": said.name})
        hindi = said.values.get("team_hi", "")
        if hindi and hindi != team.name_hi:
            this.changes.append(Change("name_hi", team.name_hi, hindi))
            self.changed.append(("team", team, {"name_hi": team.name_hi}))
            team.name_hi = hindi
            team.save(update_fields=["name_hi", "updated_at"])
            touch_entries(team)
            page = team.lasting_team
            if page is not None and page.name_hi != hindi:
                self.changed.append(("page", page, {"name_hi": page.name_hi}))
                page.name_hi = hindi
                page.version += 1
                page.save(update_fields=["name_hi", "version", "updated_at"])
        self._entry_words(this)
        if this.changes:
            this.status = "changed"
        return this

    def _others_play(self, said: TeamWords, team: Team, here: list[TeamMember]) -> bool:
        """The team has players whom the file does not name."""
        named = {name_key(row.name) for row in said.rows}
        return any(not _holds_a_place(m, team) and not named & _names_of(m) for m in here)

    def _entry_words(self, this: _Team) -> None:
        """Status, note and title that stand beside a team."""
        entry, values, asked = this.entry, this.words.values, {}
        status = _told_status(values, entry)
        if status and status != entry.status:
            asked["status"] = status
            was, will = (words.said(words.STATUS, s, self.lang) for s in (entry.status, status))
            this.changes.append(Change("status", was, will))
            if status in NOT_IN and entry.status in ACTIVE:
                this.notes.append({"code": "goes_out", "value": will})
        title = clean(values.get("performance_title"))[:200]
        if title and title != clean(entry.performance_title):
            asked["performance_title"] = title
            this.changes.append(Change("title", entry.performance_title, title))
        note = str(values.get("notes") or "").strip()[:500]
        if clean(note) != clean(entry.notes) and note:
            asked["notes"] = note
            this.changes.append(Change("notes", "", ""))
        if not asked:
            return
        self.changed.append(("entry", entry, {k: getattr(entry, k) for k in asked}))
        now = timezone.now().isoformat()
        for what, value in asked.items():
            setattr(entry, what, value)
        entry.field_updated_at = {**(entry.field_updated_at or {}), **dict.fromkeys(asked, now)}
        entry.version += 1
        entry.save(update_fields=[*asked, "field_updated_at", "version", "updated_at"])

    def _team_is_back(self, part: _Part, found: TeamHere, said: TeamWords) -> _Team:
        """The team is out, and stands in the list again. Whoever withdrew is back with that.
        Nobody is disqualified by mistake: that ends only when the file says so."""
        status = STATUS_ALIASES.get(text_key(said.values.get("status")))
        stays = status is None and found.entry.status == Status.DISQUALIFIED
        status = found.entry.status if stays else status or Status.REGISTERED
        if status in ACTIVE:
            entry = found.entry
            entry.status = status
            entry.version += 1
            stamps = {**(entry.field_updated_at or {}), "status": timezone.now().isoformat()}
            entry.field_updated_at = stamps
            entry.save(update_fields=["status", "field_updated_at", "version", "updated_at"])
            self.added.revived.append(entry.pk)
            self.here.teams.setdefault(part.group.pk, []).append(found)
        this = self._known_team(found, said)
        if status in ACTIVE:
            this.status = "changed"
            this.notes.append({"code": "back_again"})
        elif stays:
            this.notes.append(self._stays_out(status))
        return this

    def _stays_out(self, status: str) -> dict[str, Any]:
        return {"code": "stays_out", "value": words.said(words.STATUS, status, self.lang)}

    def _new_team(self, part: _Part, said: TeamWords) -> _Team | None:
        group = part.group
        if group.module.live_status in LIVE_LOCKED_STATUSES:
            self._leave_team(said, "game_running")
            return None
        name = said.name
        hindi = said.values.get("team_hi", "") or (name if contains_devanagari(name) else "")
        page, used = self._page(part, name, hindi)
        team = Team.objects.create(
            category=group,
            name=name,
            name_hi=hindi or (page.name_hi if page is not None else ""),
            lasting_team=page,
        )
        now = timezone.now().isoformat()
        entry = EventRegistration.objects.create(
            category=group,
            team=team,
            status=STATUS_ALIASES.get(text_key(said.values.get("status")), Status.REGISTERED),
            notes=str(said.values.get("notes") or "").strip()[:500],
            performance_title=clean(said.values.get("performance_title"))[:200],
            registered_by=self.actor,
            version=1,
            field_updated_at={"status": now},
        )
        self.added.entries.append(entry.pk)
        self.here.add_team(entry)
        notes = [*said.notes, *([{"code": "page_from_before"}] if used else [])]
        notes += self._is_out(entry.status)
        if re.search(r"[,;]", name):
            notes.append({"code": "comma_in_name"})
        return _Team(said, team, entry, "new", notes=notes)

    def _is_out(self, status: str) -> list[dict[str, Any]]:
        """An entry that comes in without taking part: else the numbers do not agree afterwards."""
        if status not in NOT_IN:
            return []
        return [{"code": "is_out", "value": words.said(words.STATUS, status, self.lang)}]

    def _page(self, part: _Part, name: str, hindi: str) -> tuple[LastingTeam | None, bool]:
        """The team page of this name in the team game, or a new one (as on the page of a group)."""
        group = part.group
        if group.entry_type != Entry.TEAM:
            return None, False
        if group.module_id not in self.team_games:
            try:
                self.team_games[group.module_id] = _game_of(self.actor, group, None)
            except TeamError:
                self.team_games[group.module_id] = None
        game = self.team_games[group.module_id]
        if game is None:
            if {"code": "no_team_pages"} not in part.notes:
                part.notes.append({"code": "no_team_pages"})
            return None, False
        if group.pk not in self.pages:
            entered = EventRegistration.objects.filter(
                category=group, status__in=ACTIVE, team__lasting_team__isnull=False
            ).values("team__lasting_team")
            pages = LastingTeam.objects.filter(game=game, active=True).exclude(pk__in=entered)
            self.pages[group.pk] = list(pages.select_related("game").order_by("created_at", "pk"))
        pages = self.pages[group.pk]
        same = [p for p in pages if tight(name) in {tight(p.name), tight(p.name_hi)}]
        same += [p for p in pages if team_keys(name) & team_keys(p.name, p.name_hi)]
        if same:
            pages.remove(same[0])
            return same[0], True
        page = LastingTeam.objects.create(
            game=game, name=name, name_hi=hindi, created_by=self.actor
        )
        self.added.note("pages", str(page.pk))
        return page, False

    # --- Who the people are ----------------------------------------------------------------------

    def _who_they_are(self) -> None:
        if self.answers.get(question_id("details")) == TAKE:
            self.on_match = "update"
        else:
            self.on_match = "fill"
        if not self.entering:
            return
        self._known_people()
        self._run_engine()
        self._ask_who()
        if any(x.said for x in self.entering):
            self._run_engine()
        if self._one_voice():
            self._run_engine()
        if self._names_get_cards():
            self._run_engine()
        self._ask_limits()
        if self.skip:
            self._run_engine()
        self._ask_details()

    def _run_engine(self) -> None:
        rows = []
        for line in self.entering:
            values = dict(line.values)
            if line.team is not None:
                values["partner"] = line.team.team.name
            elif line.row.partner:
                values["partner"] = line.row.partner
            member, person, apart = line.said or (line.member, "", False)
            pair = f"{line.group.pk}:{line.row.pair}" if line.row.pair else ""
            wish = clean(values.get("wished_partner"))
            rows.append(ReadyRow(values, line.group, pair, member, person, apart, wish))
        _, self.drafts, _, _ = _analyze_registration_sheet(
            self.festival,
            ReadyRows(self.source.name, rows),
            on_match=self.on_match,
            skip_row_keys=self.skip,
        )
        by_row = {d.source_row: d for d in self.drafts}
        for number, line in enumerate(self.entering, start=1):
            line.draft = by_row.get(number)

    def _names_get_cards(self) -> bool:
        """The place of a typed name goes over to the person of the file, known or new. From here
        on it is a place like any other: details, captain, squad."""
        moved = False
        same: dict[tuple[UUID, str], list[_Line]] = {}
        for x in self.entering:
            same.setdefault((_where(x), name_key(x.row.name)), []).append(x)
        for lines in self.typed:
            who = [x.draft.matched_member if x.draft is not None else None for x in lines]
            if any(x.draft is None or x.draft.problems for x in lines) or any(
                x.place is not None and person is not None and self._is_entered(person, x)
                for x, person in zip(lines, who, strict=True)
            ):
                continue
            for line, person in zip(lines, who, strict=True):
                if line.place is None:
                    continue
                self._take_place(line, line.place, person)
                # A new card has no details yet. Somebody else of this name in the file, from
                # another village, is not meant with it.
                for x in same[_where(line), name_key(line.row.name)] if person is None else ():
                    if x.said is None and differ(x.values, line.values):
                        x.said = (None, "", True)
            touch_entries(*{x.place.team_id for x in lines if x.place is not None})
            moved = True
        return moved

    def _is_entered(self, person: MemberProfile, line: _Line) -> bool:
        """Somebody who has a place already does not get a second one."""
        if line.team is not None:
            return TeamMember.objects.filter(team=line.team.team, member=person).exists()
        of_the_pair = Q(member=person) | Q(team__members__member=person)
        return (
            EventRegistration.objects.filter(category=line.group, status__in=ACTIVE)
            .filter(of_the_pair)
            .exists()
        )

    def _take_place(self, line: _Line, place: TeamMember, person: MemberProfile | None) -> None:
        typed = place.guest_name
        if person is None:
            person = create_guest_profile(full_name=line.row.name[:150])
            self.added.people.append(person.pk)
        place.member, place.guest_name = person, ""
        place.save()
        if typed:
            row = {"id": str(place.pk), "name": typed, "member": str(person.pk)}
            self.added.note("named", row)
        else:
            self.added.players.append(place.pk)
        line.member, line.said = person, None
        line.row.notes.append({"code": "gets_a_card"})

    def _known_people(self) -> None:
        """The member id of an older export, the same pair in the same group, the same name in the
        same team or group: that is the same person."""
        ids = {}
        for line in self.entering:
            try:
                ids[id(line)] = UUID(clean(line.row.values.get("member_id")))
            except ValueError:
                continue
        members = MemberProfile.objects.filter(deleted_at__isnull=True).in_bulk(ids.values())
        for line in self.entering:
            member = members.get(ids.get(id(line)))
            if member is not None and name_key(line.row.name) in {
                name_key(member.full_name),
                name_key(member.full_name_hi),
            }:
                line.member = member
        entries: dict[UUID, list[EventRegistration]] = {}
        for entry in (
            EventRegistration.objects.filter(
                category__in={x.group.pk for x in self.entering if x.team is None} - self.fresh
            )
            .select_related("member", "team")
            .prefetch_related("team__members__member")
        ):
            entries.setdefault(entry.category_id, []).append(entry)
        self._known_pairs(entries)
        self._known_names(entries)

    def _known_names(self, entries: dict[UUID, list[EventRegistration]]) -> None:
        """Who has this name in the same team or group."""
        pages = {x.team.team.lasting_team_id for x in self.entering if x.team is not None}
        squads: dict[Any, list[LastingTeamPlayer]] = {}
        for place in LastingTeamPlayer.objects.filter(team__in=pages - {None}).select_related(
            "member"
        ):
            squads.setdefault(place.team_id, []).append(place)
        here: dict[UUID, list[dict[str, list[MemberProfile]]]] = {}
        for line in self.entering:
            if line.member is not None:
                continue
            where = _where(line)
            if where not in here and line.team is not None:
                squad = squads.get(line.team.team.lasting_team_id, [])
                here[where] = [
                    _by_name(p.member for p in line.team.before),
                    _by_name(p.member for p in squad if p.left_at is None),
                    _by_name(p.member for p in squad),
                ]
            elif where not in here:
                playing, out = [], []
                for entry in entries.get(where, []):
                    (playing if entry.status in ACTIVE else out).extend(_people_of(entry))
                here[where] = [_by_name(playing), _by_name(out)]
            names = {name_key(line.row.name), name_key(clean(line.values.get("full_name_hi")))}
            line.member = _who_is_meant(
                line.values, [[p for n in names for p in some.get(n, [])] for some in here[where]]
            )

    def _known_pairs(self, entries: dict[UUID, list[EventRegistration]]) -> None:
        """The same two names in the same group are the same two people, also when somebody else in
        the group has one of the names."""
        two: dict[tuple[UUID, str], list[_Line]] = {}
        for line in self.entering:
            if line.row.pair and line.member is None and line.group.pk not in self.fresh:
                two.setdefault((line.group.pk, line.row.pair), []).append(line)
        for (group, _), lines in two.items():
            if len(lines) != 2:
                continue
            pairs = [e for e in entries.get(group, []) if e.team is not None]
            for some in (
                [e for e in pairs if e.status in ACTIVE],
                [e for e in pairs if e.status not in ACTIVE],
            ):
                found = [p for e in some if (p := _these_two(lines, e)) is not None]
                if len(found) == 1:
                    for line, person in zip(lines, found[0], strict=True):
                        line.member = person
                if found:
                    break

    def _ask_who(self) -> None:
        """Names that are on the site already, or stand in the file more than once."""
        by_name: dict[str, list[_Line]] = {}
        meant: dict[UUID, list[_Line]] = {}  # the lines of each card
        for line in self.entering:
            d = line.draft
            if d is None or line.why_left:
                continue
            if d.matched_member is not None:
                meant.setdefault(d.matched_member.pk, []).append(line)
            elif d.person_key.startswith("new:"):
                by_name.setdefault(name_key(line.row.name), []).append(line)
        for person, lines in meant.items():
            meant[person], unsure = _one_card(lines)
            for line in unsure:
                by_name.setdefault(name_key(line.row.name), []).append(line)
        namesakes = self._namesakes(set(by_name))
        plays = self._who_plays() if namesakes else {}
        for name, lines in by_name.items():
            people, unclear = _by_person(lines)
            cards = namesakes.get(name, [])
            asks = [([name, *filter(None, [_tells(some, people)])], some) for some in people]
            # Answers first: whoever has the card by an answer leaves it to nobody else.
            asks.sort(key=lambda ask: not self.answers.get(question_id("person", *ask[0])))
            for who, some in asks:
                others = [x for one in people if one is not some for x in one if x.said is None]
                self._ask_about(who, some, others, cards, plays, meant)
                for x in some:
                    # Found only by the name, and the card is somebody else's.
                    if x.said is None and x.draft.matched_member is not None:
                        x.said = (None, ":".join(who), True)
            for n, line in enumerate(unclear):
                before = sum(_where(x) == _where(line) for x in unclear[:n])
                self._ask_which([name, self._where(line), before], line, people, cards)

    def _ask_about(
        self,
        who: list[str],
        lines: list[_Line],
        others: list[_Line],
        namesakes: list[MemberProfile],
        plays: dict[UUID, set[UUID]],
        meant: dict[UUID, list[_Line]],
    ) -> None:
        """Lines with one name that can be one person. ``who``: the name, and what tells this person
        from somebody else of the name in the file. ``others``: lines about those who have no answer
        yet. ``meant``: the lines that each card has already. A card belongs to nobody who
        contradicts them."""

        def is_not(line: _Line, person: MemberProfile) -> bool:
            return differ(line.values, _as_values(person)) or any(
                differ(line.values, x.values) for x in meant.get(person.pk, [])
            )

        known = [m for m in namesakes if not all(is_not(x, m) for x in lines)]
        apart = [m for m in namesakes if m not in known]
        # Another village, but the name is in this very team or group already, and in no line of
        # the file: one of the two villages may be wrong. That is asked.
        near = [m for m in apart if any(m.pk in plays[_where(x)] for x in lines)]
        if near and not known:
            here = [x for x in lines if any(m.pk in plays[_where(x)] for m in near)]
            more = [x for x in lines if not all(differ(x.values, y.values) for y in here)]
            self._not_these([x for x in lines if x not in more], apart)
            lines = more
        known = [*known, *near]
        others_of_it = [m for m in apart if m not in near]
        if not known and len({x.draft.person_key for x in lines}) == 1:
            self._not_these(lines, others_of_it)
            return
        several = len(lines) > 1
        choices = [Choice(str(m.pk), m.full_name, m.full_name_hi, self._note(m)) for m in known]
        choices += [Choice(ONE), Choice(APART)] if several else [Choice(NEW)]
        unlike = _said_differently(lines)
        groups = [x.group.pk for x in lines]
        # Another line of the same list has the only card, and says something else.
        its_lines = [y for m in known for y in meant.get(m.pk, [])]
        has_it = [y for y in its_lines if any(_at_odds(x, y) for x in lines)]
        if not known:
            suggest = APART if unlike or len(set(groups)) < len(groups) else ONE
        elif len(known) > 1 or unlike or not all(is_not(x, known[0]) for x in others):
            suggest = ""  # Also when the only card could be somebody else of this name.
        elif has_it:
            suggest = ONE if several else NEW
        else:
            suggest = choices[0].value
        about = {"name": lines[0].row.name, "places": [self._where(x) for x in lines][:6]}
        other = next((t for x in lines if (t := _other(x.values, near[0]))), "") if near else ""
        other = other or unlike or "".join(who[1:]) or (_tells(lines, [has_it]) if has_it else "")
        if other:
            about["differs"] = other
        answer = self._ask("person", who, about, choices, suggest=suggest, lines=lines)
        # Until somebody answers, the rest of the check goes on with the suggestion: who has too
        # many games depends on it, and is asked in the same round. Saving waits all the same.
        answer = answer or suggest
        if not answer:
            return
        member = next((m for m in known if str(m.pk) == answer), None)
        for line in lines:
            line.said = (member, ":".join(who) if answer == ONE else "", answer in (APART, NEW))
            if member is None or member in near:
                continue
            if is_not(line, member):
                # The answer was about the other lines: this one is from another village.
                line.said = (None, "", True)
                self._not_these([line], [member])
        if member is None:
            self._not_these(lines, others_of_it)
        else:
            meant.setdefault(member.pk, []).extend(x for x in lines if x.said[0] is member)

    def _ask_which(
        self, words: list[Any], line: _Line, people: list[list[_Line]], cards: list[MemberProfile]
    ) -> None:
        """The file has several people of this name, and this line does not say which it means."""
        told = [one for some in people for one in _told_apart(some)]
        tells = [_tells(one, told) for one in told]
        ways: dict[str, list[_Line]] = {}
        choices, given = [], set()
        for one, note in zip(told, tells, strict=True):
            first = one[0]
            if not note or tells.count(note) > 1:
                note = " · ".join(t for t in (note, self._where(first)) if t)
            value = question_id("is", note)
            if value in ways:
                continue  # Nothing tells the two apart, so either will do.
            ways[value] = one
            who = first.said[0] if first.said else None
            if who is not None:
                given.add(who)
                choices.append(Choice(value, who.full_name, who.full_name_hi, self._note(who)))
            else:
                hindi = clean(first.values.get("full_name_hi"))
                choices.append(Choice(value, first.row.name, hindi, note))
        for m in cards:
            if m not in given and not differ(line.values, _as_values(m)):
                choices.append(Choice(str(m.pk), m.full_name, m.full_name_hi, self._note(m)))
        choices.append(Choice(NEW))
        about = {"name": line.row.name, "places": [self._where(line)]}
        answer = self._ask("person", words, about, choices, lines=[line])
        line.said = (next((m for m in cards if str(m.pk) == answer), None), "", True)
        if answer in ways:
            for x in ways[answer]:
                if x.said is None or x.said[0] is None:
                    x.said = (None, f"{words[0]}:{answer}", True)
            line.said = ways[answer][0].said

    def _who_plays(self) -> dict[UUID, set[UUID]]:
        """Who takes part in each team and group of the file by now, or stands in the squad of the
        team, and is in no line of the file."""
        found: dict[UUID, set[UUID]] = {_where(x): set() for x in self.entering}
        squads: dict[Any, set[UUID]] = {}
        for x in self.entering:
            if x.team is not None:
                found[_where(x)] |= {m.member_id for m in x.team.before}
                squads.setdefault(x.team.team.lasting_team_id, set()).add(_where(x))
        rows = EventRegistration.objects.filter(
            category__in={x.group.pk for x in self.entering if x.team is None} - self.fresh,
            status__in=ACTIVE,
        )
        for group, *people in rows.values_list("category", "member", "team__members__member"):
            found[group].update(people)
        for page, person in LastingTeamPlayer.objects.filter(
            team__in=squads.keys() - {None}, left_at=None
        ).values_list("team", "member"):
            for team in squads[page]:
                found[team].add(person)
        for x in self.entering:
            if x.draft is not None and x.draft.matched_member is not None:
                found[_where(x)].discard(x.draft.matched_member.pk)
        return found

    def _not_these(self, lines: list[_Line], people: list[MemberProfile]) -> None:
        """A new card beside somebody of the same name is said, so that a wrong village is seen."""
        if lines and people:
            who = "; ".join(self._note(m) for m in people[:3])
            lines[0].row.notes.append({"code": "another_of_this_name", "value": who})

    def _note(self, member: MemberProfile) -> str:
        village = member.village_unit_hi if self.lang == "hi" else member.village_unit
        village = village or member.village_unit or member.village_unit_hi
        return " · ".join(p for p in (village, show_number(member.person_no)) if p)

    def _namesakes(self, names: set[str]) -> dict[str, list[MemberProfile]]:
        rows = MemberProfile.objects.filter(deleted_at__isnull=True)
        found: dict[Any, set[str]] = {}
        for pk, one, two in rows.values_list("pk", "full_name", "full_name_hi"):
            keys = {name_key(one), name_key(two)} & names
            if keys:
                found[pk] = keys
        out: dict[str, list[MemberProfile]] = {}
        for member in rows.filter(pk__in=found).order_by("person_no", "pk"):
            for name in found[member.pk]:
                out.setdefault(name, []).append(member)
        return out

    def _ask_limits(self) -> None:
        over: dict[str, list[tuple[_Line, dict[str, Any]]]] = {}
        for line in self.entering:
            d = line.draft
            if d is None or line.why_left:
                continue
            for warning in d.warnings:
                if warning["code"] == "cap_exceeded":
                    over.setdefault(d.person_key, []).append((line, warning["meta"]))
        for found in over.values():
            line, meta = found[-1]
            lines = [x for x, _ in found]
            answer = self._ask(
                "limit",
                [name_key(line.row.name), *sorted({self._value(x.group) for x in lines})],
                {"name": line.row.name, **meta},
                [Choice(ENTER), Choice(LEAVE)],
                suggest=ENTER,
                lines=list(dict.fromkeys(lines)),
            )
            if answer == LEAVE:
                self.skip.update(x.draft.row_key for x in lines)

    def _ask_details(self) -> None:
        """The file says something else about a person than the site."""
        people: dict[Any, tuple[_Line, list[str]]] = {}
        for line in self.entering:
            if line.draft is None or line.why_left or line.draft.matched_member is None:
                continue
            other = replaced_by_sheet(line.draft)
            if other:
                people.setdefault(line.draft.matched_member.pk, (line, other))
        if not people:
            return
        shown = [
            {"name": x.draft.matched_member.full_name, "fields": fields}
            for x, fields in list(people.values())[:20]
        ]
        self._ask(
            "details",
            [],
            {"people": shown, "count": len(people)},
            [Choice(KEEP), Choice(TAKE)],
            suggest=KEEP,
            lines=[x for x, _ in people.values()],
            needed=False,
        )

    def _one_voice(self) -> bool:
        """Several lines about one person: in the same team or group they become one. Where they do
        not agree the first one counts, and that is said."""
        changed = False
        here: dict[tuple[UUID, str], _Line] = {}
        people: dict[str, dict[str, Any]] = {}
        for line in list(self.entering):
            if line.draft is None or line.why_left:
                continue
            who = line.draft.person_key
            first = here.setdefault((_where(line), who), line)
            if first is not line and not (first.row.pair and line.row.pair):
                if line.row.pair:
                    first, line = line, first
                    here[_where(line), who] = first
                self._fold(first, line)
                changed = True
                continue
            said = people.setdefault(who, {})
            for what in other_details(said, line.values):
                line.row.notes.append({"code": "two_details", "what": what})
                line.values.pop(what)
                line.member = line.draft.matched_member or line.member
                changed = True
            for what, value in line.values.items():
                if clean(value):
                    said.setdefault(what, value)
        return changed

    def _fold(self, line: _Line, other: _Line) -> None:
        into_one(line.row, other.row)
        for what, value in other.row.values.items():
            if what in other.values and not clean(line.values.get(what)):
                line.values[what] = value
        if clean(line.row.values.get("notes")):
            line.values["notes"] = line.row.values["notes"]
        this = line.team.lines if line.team is not None else self.parts[line.group.pk].lines
        for lines in (self.entering, this):
            lines.remove(other)
        self.typed = [some for some in self.typed if other not in some]

    # --- Who leaves a team, and who leads it -----------------------------------------------------

    def _who_leaves(self, this: _Team) -> None:
        listed = [x for x in this.lines if not x.why_left]
        names = {name_key(x.row.name) for x in listed}
        holding = {name_key(m.display_name) for m in this.before if _holds_a_place(m, this.team)}
        self.left += [x for name, x in this.words.letters if name_key(name) not in holding]
        named = names | {name_key(name) for name, _ in this.words.letters}
        letters = [
            m
            for m in this.before
            if listed and _holds_a_place(m, this.team) and name_key(m.display_name) not in named
        ]
        if letters:
            if self._has_played(this, letters):
                this.notes.append({"code": "letters_stay", "count": len(letters)})
            else:
                this.out += letters
                this.notes.append({"code": "letters_go", "count": len(letters)})
        cards = {x.draft.matched_member.pk for x in listed if x.draft and x.draft.matched_member}
        # Once it is known who a line means, somebody else of this name in the team is not named.
        unsure = {
            name_key(x.row.name)
            for x in listed
            if x.draft is None or (x.draft.matched_member is None and x.said is None)
        }
        missing = [
            m
            for m in this.before
            if not _holds_a_place(m, this.team)
            and m.member_id not in cards
            and not (names if m.member_id is None else unsure) & _names_of(m)
        ]
        withdrew = _those_named([row.name for row in this.words.gone], missing)
        if withdrew:
            choices = [Choice(OUT), Choice(KEEP)]
            if self._ask_out("withdrawn", this, withdrew, choices, needed=True) == OUT:
                this.out += withdrew
        missing = [m for m in missing if m not in withdrew]
        # A file that names only who has withdrawn says nothing about the others.
        if missing and listed:
            choices = [Choice(KEEP), Choice(OUT)]
            if self._ask_out("missing", this, missing, choices, needed=False) == OUT:
                this.out += missing

    def _ask_out(
        self,
        kind: str,
        this: _Team,
        people: list[TeamMember],
        choices: list[Choice],
        *,
        needed: bool,
    ) -> str:
        about = {
            "team": self._name(this.team),
            "game": self._name(this.team.category.module),
            "group": self._name(this.team.category),
            "names": [m.display_name for m in people[:20]],
            "count": len(people),
        }
        suggest = choices[0].value
        return self._ask(kind, [this.team.pk], about, choices, suggest=suggest, needed=needed)

    def _has_played(self, this: _Team, letters: list[TeamMember]) -> bool:
        """A match with these names has begun: they stand in its scorecard."""
        own = Q(side_a_registration=this.entry) | Q(side_b_registration=this.entry)
        begun = Match.objects.filter(own).exclude(
            status__in=[Match.Status.SCHEDULED, Match.Status.CANCELLED]
        )
        if begun.exists():
            return True
        chosen = Match.objects.filter(own).values_list("lineups__players", flat=True)
        ids = {str(m.member_id) for m in letters if m.member_id}
        return any(ids & {str(p) for p in players or []} for players in chosen)

    def _captains(self, this: _Team) -> None:
        only_one = [r["code"] for r in this.roles if r.get("one")]
        taken: set[str] = set()
        for line in this.lines:
            if line.why_left:
                continue
            for word, code in _codes_said(this.roles, line.row.role):
                if code is None:
                    said = {"code": "not_understood", "what": "role", "value": clean(word)[:60]}
                    line.row.notes.append(said)
                elif code in line.codes:
                    continue
                elif code in only_one and code in taken:
                    line.row.notes.append(
                        {"code": "role_taken", "value": role_name(this.roles, code, self.lang)}
                    )
                else:
                    line.codes.append(code)
                    taken.add(code)

    def _now(self, this: _Team, line: _Line) -> TeamMember | None:
        """The place this person has in the team already."""
        person = line.draft.matched_member if line.draft is not None else None
        for place in this.before:
            if person is not None and place.member_id == person.pk:
                return place
            if line.there and place.member is None and name_key(line.row.name) in _names_of(place):
                return place
        return None

    # --- Compared with the site ------------------------------------------------------------------

    def _compare(self, part: _Part) -> None:
        """What is on the site and not in the file; it stays, and is said."""
        group = part.group
        if group.pk in self.fresh or not part.items:
            return
        listed = {t.entry.pk for t in part.teams}
        listed |= {
            x.draft.existing_registration.pk
            for x in part.lines
            if x.draft is not None and x.draft.existing_registration is not None
        }
        listed |= part.met
        on_site = list(
            EventRegistration.objects.filter(category=group, status__in=ACTIVE)
            .select_related("member", "team")
            .order_by("created_at", "pk")
        )
        other = [e for e in on_site if e.pk not in listed]
        if other:
            names = [e.display_name for e in other[:20]]
            part.notes.append({"code": "not_in_file", "count": len(other), "names": names})
        new = sum(1 for t in part.teams if t.status == "new") or _new_entries(part.lines)
        if not new:
            return
        places = place_limit(group)
        teams = sum(1 for t in part.teams if t.status == "new")
        total = len(on_site) + (0 if teams else new)
        if places and total > places:
            part.notes.append({"code": "more_than_places", "count": total, "limit": places})
        if (
            Draw.objects.filter(category=group).exists()
            or Match.objects.filter(category=group).exists()
        ):
            part.notes.append({"code": "drawn_already"})

    # --- What is shown ---------------------------------------------------------------------------

    def result(self) -> dict[str, Any]:
        games = [self._show_game(g) for g in self.games]
        for line in self.entering:
            if line.why_left:
                name = f"{self._where(line)} · {line.row.name}"
                self.left += lines_left(line.row, name, line.why_left)
        columns = [
            {"text": text, "field": name}
            for text, name in self.found.columns
            if name not in NOT_HERE
        ]
        unused = [text for text, name in self.found.columns if name in NOT_HERE]
        out: dict[str, Any] = {
            "file": {
                "name": self.source.name[:120],
                "layout": self.found.layout,
                "sheets": [{"name": n, "count": c} for n, c in self.found.sheets],
                "columns": columns,
                "unused": [*self.found.unused, *unused],
                "private": self.found.private,
                "nameless": self.found.nameless,
            },
            "questions": [q.as_dict() for q in self.questions],
            "games": games,
            "left": [
                {"sheet": x.sheet, "line": x.no, "text": x.text, "why": x.why} for x in self.left
            ],
        }
        out["counts"] = _count(games, self.left, self.questions)
        text = json.dumps(
            [self.source.stamp(), self.answers, out],
            sort_keys=True,
            default=str,
            ensure_ascii=False,
        )
        out["seal"] = hashlib.sha256(text.encode()).hexdigest()
        return out

    def _thing(self, thing: Any) -> dict[str, Any]:
        made = self.made.get(thing.pk) or Made("same")
        return {
            "id": None if thing.pk in self.fresh else str(thing.pk),
            "name": thing.name,
            "name_hi": thing.name_hi,
            "status": made.status,
            "changes": [c.as_dict() for c in made.changes],
            "notes": list(made.notes),
            "written_as": self.called.get(thing.pk, []),
        }

    def _show_game(self, game: ActivityModule) -> dict[str, Any]:
        groups = []
        for part in self.parts.values():
            group = part.group
            if group.module_id != game.pk:
                continue
            shown = self._thing(group)
            shown["kind"] = group.entry_type
            shown["notes"] += part.notes
            shown["teams"] = [self._show_team(t) for t in part.teams]
            shown["entries"] = self._show_entries(part.lines)
            groups.append(shown)
        return {**self._thing(game), "groups": groups}

    def _show_team(self, this: _Team) -> dict[str, Any]:
        players = [self._show_line(x) for x in this.lines if not x.why_left]
        notes = list(this.notes)
        stay = [m for m in this.before if m not in this.out and not is_the_team(m, this.team)]
        count = len(stay) + sum(1 for p in players if p["status"] == "new")
        size = limits(this.team.category, this.team.lasting_team)
        if count and size["playing"] and count < size["playing"]:
            notes.append({"code": "team_short", "count": count, "limit": size["playing"]})
        if size["squad_max"] and count > size["squad_max"]:
            notes.append({"code": "team_big", "count": count, "limit": size["squad_max"]})
        status = this.status
        if status == "same" and (this.out or any(p["status"] != "same" for p in players)):
            status = "changed"
        return {
            "id": None if this.status == "new" else str(this.entry.pk),
            "name": this.team.name,
            "name_hi": this.team.name_hi,
            "status": status,
            "changes": [c.as_dict() for c in this.changes],
            "notes": notes,
            "players": players,
            "out": [m.display_name for m in this.out if not _holds_a_place(m, this.team)],
        }

    def _entry_changes(self, drafts: list[Any], shown: dict[str, Any]) -> None:
        """Status, title and note of an entry, as the engine will save them."""
        one = drafts[0]
        entry = one.existing_registration
        status, told = one.status_target, one.status_explicit
        if len(drafts) == 2:
            now = entry.status if entry is not None else None
            status, told = _resolve_pair_status_target(*drafts, existing_status=now)
        if entry is None:
            shown["notes"] += self._is_out(status)
            return
        out = []
        if told and status != entry.status:
            was, will = (words.said(words.STATUS, s, self.lang) for s in (entry.status, status))
            out.append(Change("status", was, will))
            if status in NOT_IN and entry.status in ACTIVE:
                shown["notes"].append({"code": "goes_out", "value": will})
            if status in ACTIVE and entry.status in NOT_IN:
                shown["notes"].append({"code": "back_again"})
        elif not told and entry.status == Status.DISQUALIFIED:
            shown["notes"].append(self._stays_out(entry.status))
        titles = [d.performance_title for d in drafts if d.performance_title]
        if titles and titles[-1] != entry.performance_title:
            out.append(Change("title", entry.performance_title, titles[-1]))
        note = _join_distinct_notes([d.notes for d in drafts])
        if note and note != entry.notes:
            out.append(Change("notes", "", ""))
        wish = one.requested_partner_name if one.needs_partner and entry.member_id else ""
        if wish and wish != entry.requested_partner_name:
            out.append(Change("wished_partner", entry.requested_partner_name, wish))
        shown["changes"] = [c.as_dict() for c in out]
        if out and shown["status"] == "same":
            shown["status"] = "changed"

    def _show_entries(self, lines: list[_Line]) -> list[dict[str, Any]]:
        """Two of a pair stand in one row."""
        out, pairs = [], {}
        together: dict[str, list[Any]] = {}
        for line in lines:
            if line.draft is not None and not line.why_left:
                together.setdefault(line.row.pair or line.draft.row_key, []).append(line.draft)
        for line in lines:
            if line.why_left:
                continue
            shown = self._show_line(line)
            pair = line.row.pair
            if line.draft is not None:
                self._entry_changes(together[pair or line.draft.row_key], shown)
            if not pair or (line.draft is not None and not line.draft.pair_group_id):
                out.append(shown)
            elif pair in pairs:
                first = pairs[pair]
                first["partner"] = shown["name"]
                first["partner_hi"] = shown["name_hi"]
                first["partner_known"] = shown["known"]
                first["fills"] = sorted({*first["fills"], *shown["fills"]})
                first["notes"] += [n for n in shown["notes"] if n not in first["notes"]]
                if "changed" in (first["status"], shown["status"]) and first["status"] != "new":
                    first["status"] = "changed"
            else:
                pairs[pair] = shown
                out.append(shown)
        return out

    def _show_line(self, line: _Line) -> dict[str, Any]:
        row, d = line.row, line.draft
        person = d.matched_member if d is not None else line.member
        values = line.values
        all_roles = line.team.roles if line.team is not None else []
        roles = [role_name(all_roles, c, self.lang) for c in line.codes]
        shown: dict[str, Any] = {
            "name": person.full_name if person is not None else row.name,
            "name_hi": (person.full_name_hi if person is not None else "")
            or clean(values.get("full_name_hi")),
            "partner": "",
            "partner_hi": "",
            "partner_known": False,
            "village": (person.village_unit if person is not None else "")
            or clean(values.get("village_unit")),
            "roles": roles,
            "status": "same",
            "known": line.there or (person is not None and person.pk not in self.added.people),
            "fills": list(d.member_changes) if d is not None else [],
            "looking": bool(d is not None and d.needs_partner),
            "changes": [],
            "sheet": row.sheet,
            "line": row.no,
            "notes": [*row.notes, *self._warnings(d)],
        }
        if person is not None and name_key(row.name) not in {
            name_key(person.full_name),
            name_key(person.full_name_hi),
        }:
            shown["notes"].append({"code": "written_as", "value": row.name})
        if line.team is not None:
            place = self._now(line.team, line)
            if place is None:
                shown["status"] = "new"
            elif shown["fills"] or set(line.codes) - set(
                codes_of(place, line.team.team, all_roles)
            ):
                shown["status"] = "changed"
        elif d is not None:
            if d.existing_registration is None:
                shown["status"] = "new"
            elif shown["fills"] or d.registration_action == "update":
                shown["status"] = "changed"
        return shown

    def _warnings(self, d: Any) -> list[dict[str, Any]]:
        """What the import engine found, in the short form the page translates."""
        out: list[dict[str, Any]] = []
        for warning in d.warnings if d is not None else ():
            code, meta = warning["code"], warning.get("meta") or {}
            if code == "invalid_phone":
                note = {"code": "not_understood", "what": "phone", "value": meta["value"]}
            elif code == "possible_duplicate":
                if meta.get("reason") != "already_registered_solo":
                    continue  # Asked, or shown as left out.
                note = {"code": "single_becomes_pair", "value": meta["member_name"]}
            elif code == "maybe_same_person":
                if name_key(meta["existing_name"]) == name_key(d.player_name):
                    continue  # That is a question.
                village = f", {meta['existing_village']}" if meta.get("existing_village") else ""
                note = {"code": code, "value": f"{meta['existing_name']}{village}"}
            elif code == "same_person":
                note = {"code": "written_otherwise", "value": meta["existing_name"]}
            elif code == "day_or_month":
                note = {"code": code, "value": meta["value"], "date": meta["date"]}
            elif code == "person_number_unknown":
                note = {"code": code, "value": meta["number"]}
            elif code == "player_in_two_teams":
                note = {"code": code, "value": meta["other_teams"]}
            elif code == "cap_exceeded":
                note = {"code": "over_limit", "count": meta["combined"], "limit": meta["limit"]}
            elif code in ("team_short", "suggest_enrich_mode"):
                continue
            else:
                note = {"code": code}
            if note not in out:
                out.append(note)
        return out

    # --- Saving ----------------------------------------------------------------------------------

    def save(self, counts: dict[str, int]) -> RegistrationImport | None:
        drafts = [d for d in self.drafts if d.row_key not in self.skip and not d.problems]
        # A card that this file made goes as a whole.
        known = {d.matched_member.pk for d in drafts if d.matched_member is not None}
        known -= set(self.added.people)
        entries, details = self._entries(), _details(known)
        people: dict[str, MemberProfile] = {}
        if drafts:
            people, _ = save_drafts(
                self.festival, drafts, actor=self.actor, on_match=self.on_match, added=self.added
            )
        for part in self.parts.values():
            self.added.speaks_of.update(part.met)
            for team in part.teams:
                self._finish_team(team, people)
                self.added.speaks_of.update({team.entry.pk, team.team.pk})
        for pk, now in _details(known).items():
            was = details[pk]
            other = [f for f in OF_A_PERSON if was[f] != now[f]]
            if other:
                empty = [f for f in other if was[f] in (None, "")]
                seen = {f: was[f] for f in other if f in SEEN_BY_ALL and f not in empty}
                row = {"id": str(pk), "version": now["version"], "fields": empty, "was": seen}
                row["lost"] = [f for f in other if f not in empty and f not in seen]
                self.added.note("filled", row)
        for what, thing, before in self.changed:
            now = {f: getattr(thing, f) for f in before if f != "source_modules"}
            self.added.note("before", as_before(what, thing.pk, before, now))
        # The engine saved these: a status, a title, a note of an entry that was there.
        moved = {*self.added.status_before, *self.added.revived}
        for pk, now in self._entries().items():
            was = entries.get(pk, now)
            other = [f for f in was if was[f] != now[f] and not (f == "status" and pk in moved)]
            if other:
                values = ({f: of[f] for f in other} for of in (was, now))
                self.added.note("before", as_before("entry", pk, *values))
        for what, things in (
            ("games", self.games),
            ("groups", (p.group for p in self.parts.values())),
        ):
            for thing in things:
                if thing.pk in self.fresh:
                    self.added.note(what, {"id": str(thing.pk), "version": thing.version})
        record(
            self.actor,
            "festival.file_brought_in",
            "festival",
            self.festival.pk,
            self.festival.display_title,
            {k: v for k, v in counts.items() if v},
        )
        self.added.games = self.games
        return self.added.save(self.festival, actor=self.actor, file_name=self.source.name)

    def _entries(self) -> dict[UUID, dict[str, Any]]:
        groups = [p.group.pk for p in self.parts.values() if p.group.pk not in self.fresh]
        rows = EventRegistration.objects.filter(category__in=groups).values("pk", *OF_AN_ENTRY)
        return {row.pop("pk"): row for row in rows}

    def _finish_team(self, this: _Team, people: dict[str, MemberProfile]) -> None:
        """Letters and people who leave, the squad of the team's page, captain and other roles."""
        captain = this.team.captain_member_id  # may leave with this file
        changed = self._take_out(this)
        page = this.team.lasting_team
        entering = [x for x in this.lines if not x.why_left and not x.there]
        if page is not None and entering:
            squad = set(
                LastingTeamPlayer.objects.filter(team=page, left_at=None).values_list(
                    "member", flat=True
                )
            )
            joining = {p.pk: p for x in entering if (p := people.get(x.draft.person_key))}
            spots = [
                LastingTeamPlayer(team=page, member=person)
                for pk, person in joining.items()
                if pk not in squad
            ]
            LastingTeamPlayer.objects.bulk_create(spots)
            for spot in spots:
                self.added.note("squad", str(spot.pk))
        if any(x.codes for x in this.lines if not x.why_left):
            changed = self._give_roles(this, people, captain) or changed
        if changed:
            entry = EventRegistration.objects.get(pk=this.entry.pk)
            entry.version += 1
            entry.save(update_fields=["version", "updated_at"])

    def _take_out(self, this: _Team) -> bool:
        if not this.out:
            return False
        page = this.team.lasting_team
        letters = {m.member_id for m in this.out if _holds_a_place(m, this.team)} - {None}
        # The same team may play in another group too: who stays there stays in its squad.
        others = TeamMember.objects.filter(
            team__lasting_team=page, team__category__module__festival=self.festival
        ).exclude(team=this.team)
        elsewhere = set(others.values_list("member", flat=True)) if page is not None else set()
        for place in this.out:
            person = place.member_id
            gone = {
                "place": str(place.pk),
                "team": str(this.team.pk),
                "member": str(person) if person is not None else "",
                "name": place.guest_name,
                "roles": place.roles or [],
                "label": place.role_label,
                "captain": person is not None and person == this.team.captain_member_id,
            }
            self.added.note("out", gone)
            if page is not None and person is not None and person not in elsewhere:
                for spot in LastingTeamPlayer.objects.filter(
                    team=page, member=place.member_id, left_at=None
                ):
                    if place.member_id in letters:
                        # "A" is nobody who was once in the team.
                        was = {"place": str(spot.pk), "team": str(page.pk)}
                        was |= {"member": str(place.member_id), "roles": spot.roles or []}
                        self.added.note("dropped", was)
                        spot.delete()
                        continue
                    spot.left_at = timezone.now()
                    spot.save(update_fields=["left_at"])
                    self.added.note("left_squad", str(spot.pk))
            if place.member_id is not None and place.member_id == this.team.captain_member_id:
                this.team.captain_member = None
                this.team.save(update_fields=["captain_member", "updated_at"])
            place.delete()
        for pk in drop_unused_cards(letters):
            self.added.note("cards", str(pk))
        return True

    def _give_roles(self, this: _Team, people: dict[str, MemberProfile], led: Any) -> bool:
        wanted: dict[Any, list[str]] = {}
        for line in this.lines:
            if line.codes and line.draft is not None and not line.why_left:
                person = people.get(line.draft.person_key)
                if person is not None:
                    wanted[person.pk] = line.codes
        only_one = {r["code"] for r in this.roles if r.get("one")}
        moving = {c for codes in wanted.values() for c in codes} & only_one

        def now(person: Any, had: list[str]) -> list[str]:
            kept = [c for c in had if c not in moving]
            return kept + [c for c in wanted.get(person, []) if c not in kept]

        # What this file made goes as a whole: only a change of what was there is written down.
        new_team, new_places = this.entry.pk in self.added.entries, set(self.added.players)
        touched = set()
        for place in TeamMember.objects.filter(team=this.team).order_by("pk"):
            had = codes_of(place, this.team, this.roles)
            new = now(place.member_id, had)
            if set(new) == set(had):
                continue
            if not new_team and place.pk not in new_places:
                was = {"id": str(place.pk), "roles": list(place.roles or []), "now": new}
                self.added.note("roles", {**was, "label": place.role_label})
            place.roles = new
            place.role_label = ", ".join(role_name(this.roles, c, "en") for c in new)[:60]
            place.save(update_fields=["roles", "role_label"])
            touched.add(place.member_id)
        # The team's own page follows, but only for whom something has changed here. Whoever was
        # its captain hands that on, as when it is changed there by hand.
        given = {c for person in touched for c in wanted.get(person, [])} & only_one
        page = this.team.lasting_team if touched else None
        for spot in LastingTeamPlayer.objects.filter(team=page, left_at=None).order_by("pk"):
            had = list(spot.roles or [])
            mine = spot.member_id in touched
            new = now(spot.member_id, had) if mine else [c for c in had if c not in given]
            if set(new) != set(had):
                self.added.note("squad_roles", {"id": str(spot.pk), "roles": had, "now": new})
                spot.roles = new
                spot.save(update_fields=["roles"])
        changed = bool(touched)
        first = captain_code(this.roles)
        captain = next((pk for pk, codes in wanted.items() if first and first in codes), None)
        if captain is not None and this.team.captain_member_id != captain:
            if not new_team:
                was = {"team": str(this.team.pk), "member": str(led or "")}
                self.added.note("captains", {**was, "now": str(captain)})
            this.team.captain_member_id = captain
            this.team.save(update_fields=["captain_member", "updated_at"])
            changed = True
        return changed


def _people_of(entry: EventRegistration) -> list[MemberProfile | None]:
    return [entry.member] if entry.team is None else [m.member for m in entry.team.members.all()]


def _by_name(people: Iterable[MemberProfile | None]) -> dict[str, list[MemberProfile]]:
    found: dict[str, list[MemberProfile]] = {}
    for p in people:
        if p is not None and p.deleted_at is None:
            for name in {name_key(p.full_name), name_key(p.full_name_hi)} - {""}:
                found.setdefault(name, []).append(p)
    return found


def _who_is_meant(
    values: dict[str, Any], people: list[list[MemberProfile]]
) -> MemberProfile | None:
    """Somebody in a team or group who has the name of a line. ``people``: who plays there now, then
    who was there before. Whoever says the most things alike comes first, and last somebody of
    another age. When two could be meant, nobody is: that is asked."""
    ranks: dict[tuple[int, int], set[MemberProfile]] = {}
    for n, some in enumerate(people):
        for person in some:
            if not differ(values, _as_values(person)):
                ranks.setdefault((-_alike(values, person), n), set()).add(person)
    best = ranks[min(ranks)] if ranks else ()
    return next(iter(best)) if len(best) == 1 else None


def _alike(values: dict[str, Any], person: MemberProfile) -> int:
    """How many things a line and a card of this name both say, when they do not differ. -1 when
    their ages do."""
    has = _as_values(person)
    if ages_apart(values, has):
        return -1
    some = ("village_unit", "father_or_spouse_name", "phone", "date_of_birth", "age")
    return sum(bool(clean(values.get(what)) and clean(has[what])) for what in some)


def _these_two(lines: list[_Line], pair: EventRegistration) -> list[MemberProfile] | None:
    """The people of this pair in the order of the lines, when both lines can mean them."""
    both = [m.member for m in pair.team.members.all() if m.member is not None]
    if len(both) != 2:
        return None

    def fits(line: _Line, person: MemberProfile) -> bool:
        names = {name_key(person.full_name), name_key(person.full_name_hi)}
        return name_key(line.row.name) in names and not differ(line.values, _as_values(person))

    ways = [
        (sum(_alike(x.values, p) for x, p in zip(lines, way, strict=True)), way)
        for way in (both, both[::-1])
        if all(fits(x, p) for x, p in zip(lines, way, strict=True))
    ]
    most = max((alike for alike, _ in ways), default=0)
    best = [way for alike, way in ways if alike == most]
    return best[0] if len(best) == 1 else None


def _where(line: _Line) -> UUID:
    return line.team.team.pk if line.team is not None else line.group.pk


def _other(values: dict[str, Any], person: MemberProfile) -> str:
    """What the file says about this name and the card of the site does not."""
    site = _as_values(person)
    for what in ("village_unit", "father_or_spouse_name", "phone", "date_of_birth"):
        if clean(values.get(what)) and differ({what: values[what]}, {what: site[what]}):
            return clean(values[what])[:60]
    return ""


def _details(people: Collection[UUID]) -> dict[UUID, dict[str, Any]]:
    rows = MemberProfile.objects.filter(pk__in=people).values("pk", "version", *OF_A_PERSON)
    return {row.pop("pk"): row for row in rows}


def _described(game: _Place) -> bool:
    """The file says something about this game or its groups; it does not just name it."""
    of_groups = {*GROUP_FIELDS}
    return game.told or any(i.what == "group" and of_groups & {*i.values} for i in game.items)


def _slips(places: list[_Place]) -> set[int]:
    """Where a name has a wrong letter: `Men singels`, when the file has more to say about
    `Men singles` in the same game."""
    return {
        id(place)
        for n, place in enumerate(places)
        if any(
            (other.told, len(other.items), n) > (place.told, len(place.items), m)
            for m, other in enumerate(places)
            if m != n and other.game is place.game and wrong_letter(place.name, other.name)
        )
    }


def _holds(group: EventCategory, name: str) -> bool:
    """One of the two names is a part of the other one, and not by a wrong letter."""
    said, names = tight(name), [n for n in (group.name, group.name_hi) if tight(n)]
    inside = any(said in tight(one) or tight(one) in said for one in names)
    return inside and not any(wrong_letter(name, one) for one in names)


def _may_take(group: EventCategory, kind: str | None) -> bool:
    if kind is None:
        return True
    if kind == Entry.TEAM:
        return group.entry_type in (*TEAMS, Entry.DOUBLES)
    return group.entry_type == kind


def _as_values(member: MemberProfile) -> dict[str, Any]:
    return {
        "phone": member.phone,
        "gender": member.gender,
        "date_of_birth": member.date_of_birth,
        "village_unit": member.village_unit or member.village_unit_hi,
        "father_or_spouse_name": member.father_or_spouse_name,
        "age": effective_age(member, community_today()),
    }


def _one_card(lines: list[_Line]) -> tuple[list[_Line], list[_Line]]:
    """The lines that surely mean this card, and those that found it only by the name although the
    lines contradict each other: at most one of these people can be meant."""
    if not any(_at_odds(one, two) for one, two in combinations(lines, 2)):
        return lines, []
    by_name = [
        x
        for x in lines
        if x.draft.matched_via == "chosen" and _alike(x.values, x.draft.matched_member) < 1
    ]
    sure = [x for x in lines if x not in by_name]
    if sure:
        by_name = [x for x in by_name if any(_at_odds(x, y) for y in sure)]
    return [x for x in lines if x not in by_name], by_name


def _at_odds(one: _Line, two: _Line) -> bool:
    """Hardly the same person. Ages that are far apart say so only in one list: a wrong age beside a
    name in another group changes nothing."""
    apart = _where(one) == _where(two) and ages_apart(one.values, two.values)
    return apart or differ(one.values, two.values)


def _by_person(lines: list[_Line]) -> tuple[list[list[_Line]], list[_Line]]:
    """Lines that contradict each other are about different people. Also returns those that could be
    about two of these: they say less than the others, so their turn comes last."""
    order = {id(x): n for n, x in enumerate(lines)}
    people: list[list[_Line]] = []
    unclear: list[_Line] = []
    for line in sorted(
        lines, key=lambda x: -sum(bool(clean(x.values.get(w))) for w in _TELLS_APART)
    ):
        fits = [some for some in people if not any(differ(line.values, x.values) for x in some)]
        if len(fits) > 1:
            fits = [
                some for some in fits if any(_agree(line.values, x.values) for x in some)
            ] or fits
        if len(fits) == 1:
            fits[0].append(line)
        elif fits:
            unclear.append(line)
        else:
            people.append([line])
    for some in (*people, unclear):
        some.sort(key=lambda x: order[id(x)])
    return sorted(people, key=lambda some: order[id(some[0])]), unclear


def _told_apart(lines: list[_Line]) -> list[list[_Line]]:
    """The people whom these lines are about, once the question about them has its answer."""
    found: dict[Any, list[_Line]] = {}
    for n, line in enumerate(lines):
        person, name, apart = line.said or (None, "", False)
        found.setdefault(person or name or (n if apart else ""), []).append(line)
    return list(found.values())


def _agree(one: dict[str, Any], two: dict[str, Any]) -> bool:
    """Both say one of these things about a person. They do not differ, so it is the same."""
    some = ("village_unit", "father_or_spouse_name", "phone", "date_of_birth", "person_number")
    return any(clean(one.get(what)) and clean(two.get(what)) for what in some)


_TELLS_APART = (
    "village_unit",
    "father_or_spouse_name",
    "phone",
    "date_of_birth",
    "gender",
    "age",
    "person_number",
)


def _values_of(lines: list[_Line], what: str) -> list[str]:
    return list(dict.fromkeys(t for x in lines if (t := clean(x.values.get(what)))))


def _unlike(what: str, one: str, two: str) -> bool:
    return differ({what: one}, {what: two}) or ages_apart({what: one}, {what: two})


def _tells(some: list[_Line], people: list[list[_Line]]) -> str:
    """What tells these lines apart from those of everybody else with this name: `Rampur`."""
    others = [other for other in people if other is not some]
    said = []
    for what in _TELLS_APART:
        for value in _values_of(some, what):
            alike = [
                other
                for other in others
                if not any(_unlike(what, value, x) for x in _values_of(other, what))
            ]
            if len(alike) < len(others):
                said.append(value)
                others = alike
    return " · ".join(said)[:60]


def _said_differently(lines: list[_Line]) -> str:
    """`Rampur, Sitapur`: what lines with one name do not agree about."""
    for what in _TELLS_APART:
        values = _values_of(lines, what)
        if any(_unlike(what, one, two) for one, two in combinations(values, 2)):
            return ", ".join(values)[:60]
    return ""


def _typed(place: TeamMember) -> tuple[str, dict[str, Any]]:
    """`Old Player (Rampur)`: a name that was typed on the site can say more than the name."""
    return split_name(place.guest_name, loose=True)


def _not_typed(values: dict[str, Any], place: TeamMember | None) -> dict[str, Any]:
    """What the file says and the typed name does not."""
    if place is None or place.member is not None:
        return values
    said = _typed(place)[1]
    return {k: v for k, v in values.items() if k not in said or not same_text(v, said[k])}


def _names_of(place: TeamMember) -> set[str]:
    both = [place.display_name, getattr(place.member, "full_name_hi", "")]
    if place.member is None:
        both.append(_typed(place)[0])
    return {name_key(name) for name in both} - {""}


def _those_named(names: list[str], places: list[TeamMember]) -> list[TeamMember]:
    """The places of these names. Another spelling will do when it can only be one: it is asked."""
    found: list[TeamMember] = []
    for name in names:
        same = [m for m in places if name_key(name) in _names_of(m)]
        if not same:
            like = [m for m in places if similar(m.display_name, name)]
            same = like if len(like) == 1 else []
        found += [m for m in same if m not in found]
    return found


def _holds_a_place(place: TeamMember, team: Team) -> bool:
    """A letter, or the team's own name: nobody who could leave the team."""
    return words.is_stand_in(place.display_name) or is_the_team(place, team)


def _codes_said(roles: list[dict[str, Any]], said: str) -> list[tuple[str, str | None]]:
    """The words of a role column, each with the role of the game it means."""
    lookup: dict[str, str] = {}
    for role in roles:
        initials = "".join(w[0] for w in re.split(r"[\s-]+", role.get("en") or "") if w)
        short = initials if len(initials) > 1 else ""  # "WK" of a wicket-keeper
        for word in (role.get("code"), role.get("en"), role.get("hi"), short):
            if word:
                lookup.setdefault(tight(word), role["code"])
    out: list[tuple[str, str | None]] = []
    for word in re.split(r"[,;/&+]|\band\b|\bऔर\b", said or ""):
        if not clean(word):
            continue
        code, meant = lookup.get(tight(word)), role_of(word)
        if code is None and meant:
            code = lookup.get(tight(words.ROLE[meant][0]))
            if code is None and meant == "captain":
                code = captain_code(roles) or None
        out.append((word, code))
    return out


# Which places of a card a detail of the file fills.
_PLACES = {
    "full_name_hi": ("full_name_hi",),
    "village_unit": ("village_unit",),
    "village_unit_hi": ("village_unit_hi",),
    "gender": ("gender",),
    "age": ("approx_age", "date_of_birth"),
    "age_dob": ("approx_age", "date_of_birth"),
    "date_of_birth": ("date_of_birth",),
    "father_or_spouse_name": ("father_or_spouse_name",),
    "phone": ("phone",),
    "district": ("district",),
    "email": ("email",),
}


def _knows_more(values: dict[str, Any], person: MemberProfile | None) -> bool:
    """The file says something about this person that the site does not have."""
    if person is None:
        return any(clean(values.get(k)) for k in (*_PLACES, "person_number"))
    return differ(values, _as_values(person)) or any(
        clean(values.get(what)) and not any(getattr(person, place) for place in places)
        for what, places in _PLACES.items()
    )


def _told_status(values: dict[str, Any], entry: EventRegistration) -> str:
    """The state the file gives an entry. "Digitized" says only that somebody takes part: it takes
    no check-in back, because the list may be from the evening before."""
    status = STATUS_ALIASES.get(text_key(values.get("status")), "")
    if (status, entry.status) == (Status.REGISTERED, Status.CHECKED_IN):
        return ""
    return status


def _says_else(values: dict[str, Any], entry: EventRegistration) -> bool:
    status = _told_status(values, entry)
    note = str(values.get("notes") or "").strip()
    title = clean(values.get("performance_title"))
    return (
        (bool(status) and status != entry.status)
        or (bool(note) and note not in entry.notes)
        or (bool(title) and title != entry.performance_title)
    )


def _new_entries(lines: list[_Line]) -> int:
    new = [
        x
        for x in lines
        if x.draft is not None and not x.why_left and x.draft.existing_registration is None
    ]
    pairs = {x.row.pair for x in new if x.row.pair}
    return len(pairs) + sum(1 for x in new if not x.row.pair)


def _count(
    games: list[dict[str, Any]], left: list[Left], questions: list[Question]
) -> dict[str, int]:
    groups = [g for game in games for g in game["groups"]]
    teams = [t for g in groups for t in g["teams"]]
    players = [p for t in teams for p in t["players"]]
    entries = [e for g in groups for e in g["entries"]]
    out: dict[str, int] = {}
    for what, rows in (
        ("games", games),
        ("groups", groups),
        ("teams", teams),
        ("players", players),
        ("entries", entries),
    ):
        for status in ("new", "changed", "same"):
            out[f"{what}_{status}"] = sum(1 for r in rows if r["status"] == status)
    out["left"] = sum(1 for x in left if x.why not in REMARKS)
    out["open"] = sum(1 for q in questions if q.open)
    out["waiting"] = sum(
        q.count for q in questions if q.open and q.kind in ("game", "group", "team")
    )
    return out


def _run(
    festival: Festival,
    source: Source,
    *,
    actor: MemberProfile | None,
    answers: dict[str, str] | None,
    lang: str,
    seal: str | None,
) -> dict[str, Any]:
    need_unlocked(actor, festival)
    with transaction.atomic():
        if seal is not None:
            # One file at a time, also when two people save at the same moment.
            Festival.objects.select_for_update().filter(pk=festival.pk).first()
        bringing = _Bringing(festival, source, actor=actor, answers=answers or {}, lang=lang)
        if seal is not None:
            bringing.added.look(festival)
        bringing.plan()
        check = bringing.result()
        if seal is None:
            transaction.set_rollback(True)
            return check
        if check["counts"]["open"]:
            raise NotSaved("questions_open", check)
        if check["seal"] != seal:
            raise NotSaved("changed_meanwhile", check)
        saved = bringing.save(check["counts"])
        return {**check, "saved": True, "import_id": str(saved.pk) if saved is not None else None}


def check_file(
    festival: Festival,
    source: Source,
    *,
    actor: MemberProfile | None,
    answers: dict[str, str] | None = None,
    lang: str = "en",
) -> dict[str, Any]:
    """What the file would do. Nothing is saved."""
    return _run(festival, source, actor=actor, answers=answers, lang=lang, seal=None)


def save_file(
    festival: Festival,
    source: Source,
    *,
    actor: MemberProfile | None,
    seal: str,
    answers: dict[str, str] | None = None,
    lang: str = "en",
) -> dict[str, Any]:
    """Save exactly what a check showed, or raise ``NotSaved`` with a new check."""
    return _run(festival, source, actor=actor, answers=answers, lang=lang, seal=seal)
