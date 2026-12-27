"""Spec 076: from the lines of a file to games, groups, teams and players.

Two layouts mean the same. A table has one row for each person, with the columns Game, Group, Team
and Player. A list has headings: `# Game`, `## Group`, `### Team`, and one line for each player.
Nothing is decided here about what is on the site already, and a line that is not understood is kept
with its number instead of being dropped.
"""

from __future__ import annotations

import csv
import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from itertools import pairwise, takewhile
from typing import Any

from core import files
from core.files import FileError, Line, Sheet, blank, clean
from core.filewords import column_field, header_field, is_label, is_sensitive
from core.names import devanagari as _devanagari
from core.names import two_languages
from events.services.files.bare import Bare, bare_rows
from events.services.files.cells import (
    BRACKETS,
    NUMBERING,
    SAID,
    called_a_village,
    cut_person_number,
    may_be_a_name,
    pair_of,
    players_in,
    several,
    split_name,
    village_in,
    without_team,
)
from events.services.files.fields import (
    ENOUGH,
    GAME_FIELDS,
    GROUP_FIELDS,
    HINTS,
    IN_ORDER,
    KIND_OF,
    NAMES,
    OF_A_GROUP,
    OF_THE_ENTRY,
    PARTNER,
    PERSONAL,
    PLACE,
    SURELY_GAMES,
)
from events.services.files.lines import (
    ALL_GAMES,
    ALL_PLAYERS,
    BOX,
    EVENT,
    HEAD,
    ITEM,
    LED,
    PLAIN,
    SOME_PLAYERS,
    Blocks,
    Texts,
    a_count_begins,
    a_heading_follows,
    alone,
    details_below,
    groups_behind,
    marks_begin,
    nearest,
    next_item_depth,
    plain_marks,
    says,
    with_strokes,
)
from events.services.files.ticks import Tick, of_people, one_head, tick_columns
from events.services.files.words import (
    Entry,
    Facts,
    cut_private,
    entry_of,
    facts_of,
    is_stand_in,
    is_total,
    letters_lost,
    role_of,
    says_a_game,
    setting_of,
    tidy_name,
    tight,
    without_count,
    yes_no,
)

TEAMS = frozenset((Entry.TEAM, Entry.GROUP))
# Lines that are rightly left out: nothing is missing without them.
REMARKS = frozenset(("title", "total", "same_team"))
MAX_ITEMS = 5000


@dataclass(slots=True)
class Item:
    """One thing a file says. ``entry``: a line below a group; the group says if it is a person, a
    pair or a team."""

    what: str  # game | group | team | player | entry
    sheet: str
    no: int
    game: str = ""
    group: str = ""
    hints: dict[str, str] = field(default_factory=dict)
    team: str = ""
    values: dict[str, Any] = field(default_factory=dict)
    # A row of a table says everything at once; a line below a heading adds one word to it.
    row: bool = False
    # Nobody knows whether ``game`` is one: it stands above a column of ticks, or it is the name of
    # a sheet.
    unsure: bool = False
    # `Rope pull: Men, Women` in one line. A person and the own groups can be written like it.
    in_short: bool = False
    # Only this name stands in the row, and a list of villages with their people begins like that.
    bare: bool = False
    # The one above these people, for everybody who has no other one.
    village: str = ""


@dataclass(slots=True)
class Left:
    """A line that brings nothing in, and why."""

    sheet: str
    no: int
    text: str
    why: str


@dataclass
class Found:
    items: list[Item] = field(default_factory=list)
    left: list[Left] = field(default_factory=list)
    columns: list[tuple[str, str]] = field(default_factory=list)
    unused: list[str] = field(default_factory=list)
    private: list[str] = field(default_factory=list)
    # Columns with values and no word above them: "C", as people see it in a sheet.
    nameless: list[str] = field(default_factory=list)
    sheets: list[tuple[str, int]] = field(default_factory=list)
    layout: str = ""  # table | list


@dataclass
class Known:
    """Names that exist already, so that a heading is read as what it is."""

    games: set[str] = field(default_factory=set)
    groups: set[str] = field(default_factory=set)
    teams: set[str] = field(default_factory=set)
    villages: frozenset[str] = frozenset()
    # Who takes part in a group, by the names of the game and the group; "" is the whole game.
    kinds: dict[tuple[str, str], set[str]] = field(default_factory=dict)
    facts: Callable[[str], Facts] = facts_of

    def is_game(self, text: str) -> bool:
        return tight(text) in self.games

    def is_group(self, text: str) -> bool:
        return tight(text) in self.groups

    def is_team(self, text: str) -> bool:
        return tight(text) in self.teams or tight(without_team(text)) in self.teams

    def says_group(self, text: str) -> bool:
        """Only words such as "Women under 18 doubles"."""
        found = self.facts(text)
        return not found.rest and (found.entry, found.gender, found.ages) != (None, None, None)

    def kind_of(self, text: str, expected: str, game: str = "") -> str | None:
        """What a heading names, by what the site knows; ``expected`` when it knows nothing.
        ``game``: the one that is open. Its own groups come first, whatever else is called so."""
        names = [name for name in two_languages(text) if name]
        its_own = any((tight(game), tight(name)) in self.kinds for name in names if tight(name))
        if its_own and expected in ("", "group"):
            return "group"
        team = any(map(self.is_team, names))
        if team and expected == "team":
            return "team"
        if any(map(self.is_game, names)) or self.both(text):
            return "game"
        if any(map(self.is_group, names)) and expected != "team":
            return "group"
        if team and expected != "game":
            return "team"
        if expected in ("game", "group") and self.says_group(text):
            return "group"
        return expected or None

    def both(self, text: str, *, sure: bool = True) -> tuple[str, str] | None:
        """`Game – Group` in one heading or cell. ``sure``: only when the site knows the game."""
        for mark in re.finditer(r"\s*[–—:|]\s*|\s+[-/]\s+|\s*,\s+|\s*[(]|\s+", text):
            left, right = text[: mark.start()], text[mark.end() :].rstrip(") ")
            if not clean(left) or not clean(right) or self.is_game(right):
                continue
            sign = mark.group().strip()
            if self.is_game(left):
                if sign in ("", "(") and not (self.is_group(right) or self.says_group(right)):
                    continue
            elif sure or not sign or not self.says_group(right) or two_languages(text)[1]:
                continue  # `Men / पुरुष` is one name in two languages
            return tidy_name(left), tidy_name(right)
        return None


@dataclass(slots=True)
class Place:
    """Where a line stands."""

    game: str = ""
    game_hi: str = ""
    group: str = ""
    group_hi: str = ""
    team: str = ""
    team_hi: str = ""
    hints: dict[str, str] = field(default_factory=dict)
    village: str = ""
    unsure: bool = False


_DEPTH = {"": 0, "game": 1, "group": 2, "team": 3}


def _deepest(place: Place) -> str:
    """What is open. The name of a village that stands for a team is none."""
    if place.team and tight(place.team) != tight(place.village):
        return "team"
    return "group" if place.group else "game" if place.game else ""


def read_file(name: str, content: bytes, known: Known | None = None, game: str = "") -> Found:
    return read_sheets(files.read(name, content), known, game)


def read_text(text: str, known: Known | None = None, game: str = "") -> Found:
    if len(text.encode()) > files.MAX_BYTES:
        raise FileError("too_big", max_mb=files.MAX_BYTES // (1024 * 1024))
    return read_sheets(files.of_text(text), known, game)


def read_sheets(sheets: list[Sheet], known: Known | None = None, game: str = "") -> Found:
    known = known or Known()
    found = Found()
    alone = sum(1 for sheet in sheets if sheet.lines) == 1
    for sheet in sheets:
        before, left = len(found.items), len(found.left)
        place = Place(game=game)
        _Reader(sheet, found, known, place, alone=alone).read()
        titles = [says(x.text) for x in found.left[left:] if x.why == "title"]
        event = any(t and t[0] == "activity" for t in titles)
        called = not sheet.text and says_a_game(sheet.name) and not known.says_group(sheet.name)
        for instead, can_be in (("event_is_game", event), ("sheet_is_game", called)):
            read = found.items[before:]
            if not can_be or not read or any(i.game for i in read):
                continue
            # Nothing else names a game: then `Event: Long jump` above the list does, or the name
            # of the sheet.
            again = Found()
            _Reader(sheet, again, known, place, alone=alone, **{instead: True}).read()
            if any(i.game for i in again.items):
                found.items[before:], found.left[left:] = again.items, again.left
        found.sheets.append((sheet.name, len(found.items) - before))
    if len(found.items) > MAX_ITEMS:
        raise FileError("too_many_lines", limit=MAX_ITEMS)
    if not found.items:
        no_head = any(line.why == "no_head" for line in found.left)
        raise FileError("no_head" if no_head else "nothing_found")
    return found


# --- One sheet or one text ----------------------------------------------------------------------


class _Reader:
    def __init__(
        self,
        sheet: Sheet,
        found: Found,
        known: Known,
        place: Place,
        *,
        alone: bool = True,
        event_is_game: bool = False,
        sheet_is_game: bool = False,
    ) -> None:
        self.sheet, self.found, self.known, self.place = sheet, found, known, place
        self.alone, self.event_is_game = alone, event_is_game
        self.sheet_is_game = sheet_is_game
        self.chosen_game = place.game
        self.placed = True
        self.in_one_line: set[tuple[str, str]] = set()
        self.forgotten: set[tuple[int, str]] = set()
        self.bare = Bare()  # rows of the open table with only a name
        self.no = 0  # the line that is read now
        self.numbers: set[str] = set()
        self.role = ""  # "Captain:" stands alone in its line, the name in the next one
        self.led = False  # the open team has a captain already
        self.only_games = False  # "Games" stands above a list: its lines are games
        # How far in the line of a list stands that opened the game or the group; None when it was
        # a heading. The next line that stands there names the next one.
        self.game_at: int | None = None
        self.group_at: int | None = None
        self.peopled = False  # somebody stands below the open game or group already
        # "Men" and its Hindi name while "Men Singles" is open, after "Men" and "Singles" below it.
        self.wide = ("", "")
        self.plan: bool | None = None  # whether one line surely is a game with its groups
        # `Village: Rampura` above headings is the village of everybody below them: what was open
        # when it was said ("" is nothing), and the village. And its line, until somebody has it.
        self.above_all = ("", "")
        self.nobodys: tuple[int, str] | None = None

    def read(self) -> None:
        self._read()
        self._village_ends()

    def _read(self) -> None:
        if not self.sheet.lines:
            return
        if self.sheet.text:
            table = self._delimited()
            cells = self._cells(self.sheet) if table is None else None
            if cells is not None and self._side_by_side(cells.lines):
                self.found.layout = "table"
                return
            if table is None:
                self.found.layout = "list"
                self._list(self.sheet.lines)
                return
            self.sheet = table
        elif files.find_header(self.sheet.lines, column_field, enough=ENOUGH) is None:
            self._sheet_name(table=False)
            if self._side_by_side(self.sheet.lines):
                self.found.layout = "table"
                return
            # A list that was typed into the first column of a sheet.
            lines = [
                Line(x.no, [" ".join(clean(c) for c in x.cells if not blank(c))])
                for x in self.sheet.lines
            ]
            self.found.layout = self.found.layout or "list"
            self._list(lines)
            return
        self.found.layout = "table"
        self._sheet_name(table=True)
        self._table(self.sheet.lines)

    def _delimited(self) -> Sheet | None:
        """A text whose lines are cut by commas, semicolons or tabs. Headings and lists are none."""
        if any(HEAD.match(str(x.cells[0])) for x in self.sheet.lines):
            return None

        def column(text: str) -> str | None:
            # Only the names and one column of ticks for each game.
            return column_field(text) or ("ticks" if self._place_kind(text) else None)

        return files.cut_at_marks(self.sheet, column_field) or files.cut_at_marks(
            self.sheet, column
        )

    def _leave(self, no: int, text: Any, why: str) -> None:
        self.found.left.append(Left(self.sheet.name, no, clean(text)[:200], why))

    def _public(self, text: Any) -> str:
        """The name of a game, a group or a team. A number beside it is somebody's: left out."""
        for number in cut_private(text)[1].values():
            if number not in self.numbers:
                self.numbers.add(number)
                self._leave(self.no, text, "whose")
        return tidy_name(text)[:120]

    def _kinds(self) -> set[str]:
        """Who takes part in the open group, or in every group of the open game."""
        p, k = self.place, self.known
        kinds = set(k.kinds.get((tight(p.game), tight(p.group)), ()))
        if not kinds and p.group and (said := k.facts(p.group).entry):
            kinds = {said}
        return kinds

    def _kinds_near(self) -> set[str]:
        """The same; in a group that the site does not know, as in the others of its game."""
        return self._kinds() or self.known.kinds.get((tight(self.place.game), ""), set())

    def _in_teams(self, *, near: bool = False) -> bool | None:
        """Whether teams take part here; None when nothing says so."""
        kinds = self._kinds_near() if near else self._kinds()
        if not kinds or (kinds & TEAMS and kinds - TEAMS):
            return None
        return bool(kinds & TEAMS)

    def _item(self, what: str, no: int, values: dict[str, Any], place: Place) -> Item:
        if isinstance(values.get("notes"), str):
            values["notes"] = files.in_lines(values["notes"])
        item = Item(
            what,
            self.sheet.name,
            no,
            game=place.game,
            group=place.group,
            hints=dict(place.hints),
            team=place.team,
            values=values,
            unsure=place.unsure,
            village=place.village,
        )
        self.found.items.append(item)
        if what in ("player", "entry"):
            self.peopled = True
            self.nobodys = None if place.village else self.nobodys
            if self.above_all[0] == _deepest(place):
                self.above_all = ("", "")  # it stood above people, not above headings
        return item

    def _sheet_name(self, *, table: bool) -> None:
        name = self.sheet.name
        kind = self._heading_kind(name, "") if name else None
        if kind is not None:
            self._go(name, kind)
        elif self.sheet_is_game:
            self._go(name, "game")
            # In an empty event every game is new. Beside others, or without columns, it is asked.
            self.place.unsure = bool(self.known.kinds) or not table

    # --- where a line stands ---

    def _heading_kind(self, text: str, expected: str) -> str | None:
        return self.known.kind_of(text, expected, self.place.game)

    def _uncounted(self, text: str) -> str:
        """`Lions (11 players)`, `Women's Singles (24)` → the name alone, unless the site knows
        something by this very name."""
        k = self.known
        if k.is_game(text) or k.is_group(text) or k.is_team(text):
            return text
        short = re.sub(r"\s*[(\[]\s*\d{1,4}\s*[)\]]$", "", text)
        if short != text and (k.is_game(short) or k.is_group(short) or k.says_group(short)):
            return short
        return without_count(text)

    def _go(self, text: str, kind: str, *, whole: bool = False) -> str:
        """Move to this game, group or team. Returns the kind that is open now. ``whole``: the
        words are the name of a game, and none of them the name of a group."""
        p = self.place
        village = self._village_below(kind)
        if kind != "team":
            self.group_at, self.peopled, self.wide = None, False, ("", "")
        if kind == "game":
            self.game_at = None
            alone = whole or self.known.is_game(text)
            both = None if alone else self.known.both(text, sure=False)
            game, group = both or (text, "")
            self.place = Place(game=self._public(game), group=self._public(group), village=village)
            return "group" if group else "game"
        if kind == "group":
            group = self._public(text)
            self.place = Place(p.game, p.game_hi, group, village=village, unsure=p.unsure)
            return "group"
        self.place = replace(p, team=self._public(text), team_hi="", village=village)
        self.role, self.led = "", False
        return "team"

    def _narrower(self, no: int, words: str, *, sure: bool = False) -> bool:
        """`Singles` below `Men`, `Men` below `Net - Doubles`: both lines together name one
        group, and it opens. Where one person or a pair plays there are no teams, so it is none of
        those. ``sure``: only groups can stand there."""
        p, k = self.place, self.known
        name, hi = two_languages(words)
        bare = self._bare_group()
        wide, wide_hi = self.wide
        if not wide and not self.peopled:
            wide, wide_hi = p.group, bare.values.get("group_hi", "") if bare else ""
        if not wide or (p.team and not sure) or not (k.says_group(wide) and k.says_group(name)):
            return False
        one, two = k.facts(wide), k.facts(name)
        said = ((one.entry, two.entry), (one.gender, two.gender), (one.ages, two.ages))
        if any(None not in both for both in said):
            return False
        if not sure and not {*said[0]} & {Entry.SOLO, Entry.DOUBLES}:
            return False
        own = self._kinds_of(name, hi)
        if own and self._kinds_of(wide, wide_hi):
            return False  # two groups of the site
        whole, whole_hi = name, hi
        # `Boys` below `Net (solo)`: the site can call its group just that.
        if not own or one.entry not in own or (one.gender, one.ages) != (None, None):
            first = one.entry is not None or two.gender is not None
            whole = f"{name} {wide}" if first else f"{wide} {name}"
            both_hi = f"{hi} {wide_hi}" if first else f"{wide_hi} {hi}"
            whole_hi = both_hi if hi and wide_hi else ""
        if bare is not None and not self.wide[0]:
            self.found.items.pop()  # the wide part alone is no group of its own
        self._go(whole, "group")
        self.wide = wide, wide_hi
        self._item("group", no, {"group_hi": whole_hi} if whole_hi else {}, self.place)
        return True

    def _bare_group(self) -> Item | None:
        """The line that opened this group, when nothing stands below it yet."""
        last = self.found.items[-1] if self.found.items else None
        here = ("group", self.place.game, self.place.group)
        if last is None or (last.what, last.game, last.group) != here:
            return None
        return None if last.values.keys() - {"group_hi"} else last

    def _kinds_of(self, *names: str) -> set[str]:
        """Who takes part in the group of the open game that has exactly this name on the site."""
        game, kinds = tight(self.place.game), self.known.kinds
        return {kind for name in names if name for kind in kinds.get((game, tight(name)), ())}

    # --- one column for each team ---

    def _side_by_side(self, lines: list[Line]) -> bool:
        """The names of the teams, or of the groups, stand beside each other and the players below
        them. False: these lines are no such table."""
        wide = [i for i, x in enumerate(lines) if len([c for c in x.cells if not blank(c)]) > 1]
        if len(wide) < 2 or len(wide) * 2 < len(lines):
            return False
        start, at, end = self.place, 0, len(lines)
        while at < end:
            line = lines[at]
            self.no = line.no
            cells = [clean(c) for c in line.cells if not blank(c)]
            title = [self._place_kind(c) for c in cells] == ["game", "group"]
            told = _two_cells(line) is not None
            if title:
                self._go(cells[0], "game")
                self._go(cells[1], "group")
            elif told or len(cells) == 1:
                self._above(line)
            if title or told or len(cells) == 1:
                start = self.place
                at += 1
                continue
            until = next(
                (
                    i
                    for i in range(at + 1, end)
                    if lines[i].no - lines[i - 1].no > 1 or self._names_a_place(lines[i])
                ),
                end,
            )
            self._columns_of_names(lines[at:until], start)
            at = until
        return True

    def _cells(self, sheet: Sheet) -> Sheet | None:
        """A text without the names of its columns that was a spreadsheet before: copied with
        tabs, or saved as CSV, where a title is followed by empty cells."""
        tabs = [Line(x.no, str(x.cells[0]).split("\t")) for x in sheet.lines]
        if sum(len(x.cells) > 1 for x in tabs) > 1:
            return Sheet(sheet.name, tabs)
        for line in sheet.lines:
            # "Net - Men, Women": a game and its groups, not two columns.
            name, parts = groups_behind(clean(line.cells[0]))
            if name and len(parts) > 1 and all(map(self._group_alone, parts)):
                return None
        for mark in ";,":
            cut = [
                Line(x.no, next(csv.reader([str(x.cells[0])], delimiter=mark), []))
                for x in sheet.lines
            ]
            if len(cut) < 2 or len({len(x.cells) for x in cut}) != 1 or len(cut[0].cells) < 2:
                continue
            wide = next((x for x in cut if len([c for c in x.cells if not blank(c)]) > 1), cut[0])
            padded = any(blank(x.cells[-1]) for x in cut[: cut.index(wide)])
            known = any(self._place_kind(clean(c)) for c in wide.cells if not blank(c))
            if padded or known or (len(cut) > 2 and self._in_teams()):
                return Sheet(sheet.name, cut)
            if all(re.fullmatch(r"[\d०-९]{1,4}\.?", clean(x.cells[0])) for x in cut[1:]):
                return Sheet(sheet.name, cut)  # 1,Asha One,Rampura
        return None

    def _names_a_place(self, line: Line) -> bool:
        cells = [clean(c) for c in line.cells if not blank(c)]
        return len(cells) == 1 and self._place_kind(cells[0]) is not None

    def _place_kind(self, text: str) -> str | None:
        text = self._uncounted(text)
        return self._heading_kind(text, "") or ("group" if self.known.says_group(text) else None)

    def _columns_of_names(self, lines: list[Line], start: Place) -> None:
        self.place = start
        head = lines[0]
        columns = {
            i: self._uncounted(clean(c))
            for i, c in enumerate(head.cells)
            if not blank(c) and column_field(c) != "serial_no"
        }
        kinds = {i: self._place_kind(text) for i, text in columns.items()}
        common = Counter(k for k in kinds.values() if k).most_common(1)
        names = [tight(t) for t in columns.values()]
        if common:
            usual = common[0][0]
        elif self._in_teams() and len(set(names)) == len(names):
            usual = "team"
        else:
            usual = ""
        if not usual or len(lines) < 2 or not all(map(may_be_a_name, columns.values())):
            for line in lines:
                self._leave(line.no, _joined(line), "no_head")
            return
        for line in [x for x in lines[1:] if any(map(is_total, x.cells))]:
            self._leave(line.no, _joined(line), "total")
            lines.remove(line)
        for index, text in columns.items():
            self.no, self.place = head.no, start
            values: dict[str, Any] = {}
            name, hi = two_languages(self._in_brackets(text, values))
            opened = self._go(name, kinds[index] or usual)
            if hi:
                values[{"game": "activity_hi", "group": "group_hi", "team": "team_hi"}[opened]] = hi
            self._item(opened, head.no, values, self.place)
            for line in lines[1:]:
                cell = line.cells[index] if index < len(line.cells) else None
                self.no = line.no
                if not blank(cell):
                    self._line_item(line.no, clean(cell), self.place)
        self.place = start

    # --- a table ---

    def _table(self, lines: list[Line]) -> None:
        at = 0
        while at < len(lines):
            head = files.find_header(lines, column_field, at, ENOUGH)
            if head is None:
                for line in lines[at:]:
                    self._leave(line.no, _joined(line), "not_understood")
                return
            games = "activity" in map(column_field, lines[head].cells)
            for line in lines[at:head]:
                self._above(line, games=games)
            at = self._rows(lines, head)

    def _the_day(self, text: str) -> bool:
        """`Event: Sports day 2027`: not a game, unless the site knows one by this name."""
        said = says(text)
        if said and said[0] == "activity" and (self.event_is_game or self.known.is_game(said[1])):
            return False
        return bool(EVENT.match(text))

    def _above(self, line: Line, *, games: bool = False) -> None:
        """A title above a table; when it names a game or a group, the rows below belong to it.
        ``games``: the table has a column for the game."""
        self.no = line.no
        text = self._uncounted(_joined(line))
        said = _two_cells(line) or says(text)
        if said and (games or self.place.game) and self._the_day(text.replace(" | ", ": ", 1)):
            self._leave(line.no, text, "title")
            return
        if said and said[0] in ("activity", "group", "category", "team"):
            self._go(said[1], KIND_OF[said[0]])
            return
        kind = self._heading_kind(text, "")
        if kind:
            self._go(text, kind)
        else:
            self._leave(line.no, text, "title")

    def _about_games(self, columns: dict[int, str], texts: dict[int, str]) -> dict[int, str]:
        """In a table without people the columns "Gender" and "Age" say for whom a group is, and a
        column that is no setting of a game is one that is not used."""
        used = set(columns.values())
        people = {*NAMES, *PARTNER, "team", "captain", "vice_captain", *PERSONAL}
        if used & (people - {*OF_A_GROUP}) or not used & {"activity", "category", "group"}:
            return columns
        out: dict[int, str] = {}
        for index, name in columns.items():
            name = name if OF_A_GROUP.get(name, name) in used else OF_A_GROUP.get(name, name)
            if name in (*PLACE, *GAME_FIELDS, *GROUP_FIELDS, "serial_no"):
                out[index] = name
            else:
                _once(self.found.unused, texts[index])
        return out

    def _columns(self, line: Line, ticks: dict[int, Tick], body: list[Line]) -> dict[int, str]:
        columns: dict[int, str] = {}
        texts: dict[int, str] = {}
        label: list[tuple[int, str]] = []
        for index, cell in enumerate(line.cells):
            if blank(cell):
                continue
            text = clean(cell)[:60]
            if index in ticks:
                self.found.columns.append((text, ticks[index].field))
                continue
            if is_sensitive(text):
                _once(self.found.private, text)
                continue
            name = column_field(text)
            if name is not None:
                below = (x.cells[index] for x in body if index < len(x.cells))
                name = setting_of(name, below, self.known.facts) or None
            if name is None or (name in columns.values() and name != "player_n"):
                twin = f"{name}_hi" if name else ""
                if twin and _devanagari(text) and twin not in columns.values():
                    name = twin if twin in _HI_FIELDS else None
                else:
                    name = None
            if name is None and is_label(text) and not label:
                label = [(index, text)]
                continue
            if name is None:
                _once(self.found.unused, text)
                continue
            columns[index], texts[index] = name, text
        for index, text in label:
            if "team" in columns.values():
                _once(self.found.unused, text)
            else:
                columns[index], texts[index] = "team", text
        used = set(columns.values())
        # A list of games may call its first column just "Name".
        if (
            "full_name" in used
            and not used & {"activity", "team", "phone", "village_unit", *PARTNER}
            and used & {*SURELY_GAMES}
        ):
            swap = {"full_name": "activity", "full_name_hi": "activity_hi"}
            columns = {i: swap.get(f, f) for i, f in columns.items()}
        columns = self._about_games(columns, texts)
        for index, name in columns.items():
            if (texts[index], name) not in self.found.columns:
                self.found.columns.append((texts[index], name))
        return columns

    def _names_a_group(self, text: str) -> bool:
        """A cell in the column of a game. "Both" says who may play and names no group."""
        facts = self.known.facts(text)
        said = not facts.rest and bool(facts.entry or facts.gender or facts.ages)
        return said or self.known.is_group(text)

    def _rows(self, lines: list[Line], head: int) -> int:
        below = lines[head + 1] if head + 1 < len(lines) else None
        if (both := one_head(lines[head], below, self._names_a_group)) is not None:
            head += 1
            lines[head] = both
        body = list(takewhile(lambda x: not _is_header(x), lines[head + 1 :]))
        ticks = tick_columns(
            lines[head],
            body,
            self._place_kind,
            self._names_a_group,
            placed=bool(self.place.game),
        )
        # A column without a name is not read, and that has to be said.
        for letter in files.nameless(lines[head], of_people(lines[head], body)):
            _once(self.found.nameless, letter)
        columns = self._columns(lines[head], ticks, body)
        used = set(columns.values())
        above: dict[str, str] = {}
        self.forgotten = _forgotten(lines[head + 1 :], columns)
        self.bare = bare_rows(body, columns, self.known.villages, self._alone)
        start = self.place
        at = head + 1
        while at < len(lines):
            line = lines[at]
            self.no = line.no
            cells = [c for c in line.cells if not blank(c)]
            if _is_header(line):
                return at
            if (
                len(cells) == 1
                and (len(columns) > 1 or used <= {*NAMES})
                and self._section(line, columns)
            ):
                above, start = {}, self.place
                at += 1
                continue
            values: dict[str, Any] = {}
            numbered: list[Any] = []
            for index, name in columns.items():
                cell = line.cells[index] if index < len(line.cells) else None
                if blank(cell):
                    continue
                if name == "player_n":
                    numbered.append(cell)
                else:
                    values[name] = cell
            if ticks and (values or numbered):
                self._ticked(line, values, numbered, used, above, start, ticks)
            elif values or numbered:
                self._row(line, values, numbered, used, above, start)
            at += 1
        return at

    def _ticked(
        self,
        line: Line,
        values: dict[str, Any],
        numbered: list[Any],
        used: set[str],
        above: dict[str, str],
        start: Place,
        ticks: dict[int, Tick],
    ) -> None:
        """One row for each tick. Without any, the row alone must say where the person stands."""
        if any(map(is_total, line.cells)):
            self._leave(line.no, _joined(line), "total")
            return
        there = [
            (tick, words)
            for index, tick in ticks.items()
            if index < len(line.cells) and (words := tick.place(line.cells[index]))
        ]
        for tick, words in there:
            self._row(line, dict(values), list(numbered), used, above, start, tick, words)
        if not there and "activity" in used:
            self._row(line, values, numbered, used, above, start)
        elif not there:
            self._leave(line.no, _joined(line), "no_tick")

    def _alone(self, cell: Any) -> str | None:
        """The words of the only cell of a row. None: they name a game or a group."""
        words = two_languages(self._uncounted(clean(cell)))[0]
        return None if self._place_kind(words) in ("game", "group") else words

    def _village(self, words: str) -> str:
        """The village that a heading names, where no teams play."""
        if self._in_teams(near=True) is not False:
            return ""
        return village_in(words, self.known.villages) or called_a_village(words)

    def _section(self, line: Line, columns: dict[int, str]) -> bool:
        """A row with one cell, such as a team's name above its players."""
        index = next(i for i, c in enumerate(line.cells) if not blank(c))
        text = self._uncounted(clean(line.cells[index]))
        if is_total(text):
            self._leave(line.no, text, "total")
            return True
        said = says(text)
        if said and said[0] in ("activity", "group", "category", "team"):
            self._open_row(line.no, said[1], KIND_OF[said[0]])
            return True
        if said and said[0] == "village_unit":
            self._go_to_village(line.no, said[1])
            return True
        name = columns.get(index)
        kind = self._heading_kind(text, "")
        if kind is None and role_of(text) is None and re.match(r"(?i)^(?:team|टीम)\s+\S", text):
            kind = "team"
        words = two_languages(text)[0]
        a_group = self._group_alone(words)  # nobody is called "Men" or "Singles"
        surely = line.no in self.bare.above
        if name in NAMES and kind not in ("game", "group") and not a_group and not surely:
            if kind != "team" or tight(without_team(text)) == tight(text):
                return False
        if name in ("activity", "group", "category", "team"):
            return False
        if kind is None and (village := self._village(words)):
            self._go_to_village(line.no, village)
            return True
        if self._narrower(line.no, text):
            return True
        if kind is None and a_group:
            a_group = self._only_a_group(text) or line.no in self.bare.groups
            kind = "group" if a_group else self._unknown_heading()
        if kind is None:
            if name is not None and name != "serial_no" and not surely:
                return False
            teams = self._in_teams()
            # Without a group nobody can tell, unless only teams take part in the game.
            fits = self.place.group or teams or (surely and teams is None)
            if not fits or not (surely or may_be_a_name(text)):
                self._leave(line.no, text, "not_understood")
                self._village_ends()  # nobody below is from the one above
                self.place = replace(self.place, village="")
                return True
            kind = "team"
        self._open_row(line.no, text, kind)
        return True

    def _go_to_village(self, no: int, words: str) -> None:
        """The village of the people below who have no other one. Two names below it are a pair,
        where pairs play. Where teams do, and none has a name, it is that of the village."""
        above, teams = self.above_all, self._in_teams(near=True)
        self._village_ends()
        village = tidy_name(two_languages(words)[0])[:120]
        last = self.found.items[-1] if self.found.items else None
        below_people = last is not None and last.what in ("player", "entry")
        if _deepest(self.place) != "team" or (below_people and teams is False):
            named = teams or self._kinds_near() == {Entry.DOUBLES}
            team = self._public(village) if named else ""
            self.place = replace(self.place, team=team, team_hi="")
        self.place = replace(self.place, village=village)
        self.above_all = (above[0] if above[1] else _deepest(self.place), village)
        self.nobodys = no, words

    def _village_below(self, kind: str) -> str:
        """What the next game, group or team has from a village above it."""
        level, village = self.above_all
        if village and level and _DEPTH[level] < _DEPTH[kind]:
            return village
        self._village_ends()
        return ""

    def _village_ends(self) -> None:
        if self.nobodys is not None:
            self._leave(*self.nobodys, "not_understood")
        self.above_all, self.nobodys = ("", ""), None

    def _alone_in_line(self, text: str) -> tuple[str, str] | None:
        """`Rampura` or a mobile number below a name. Where teams play a village can be one."""
        found = alone(text, self.known.villages)
        return None if found and found[0] == "village_unit" and not self._village(text) else found

    def _village_line(self, no: int, value: str, last: Item | None) -> bool:
        """`Village: Rampura` above people. Below one of them it is said about this one."""
        p = self.place
        if not (p.game or p.group or not self.placed):
            return False
        if self.peopled and not p.village and not (p.team and last is None):
            return False
        self._go_to_village(no, value)
        return True

    def _open_row(self, no: int, words: str, kind: str) -> None:
        """The rows below a game or a group say where they stand. A team is entered without any."""
        name, hi = two_languages(words)
        opened = self._go(name, kind)
        values = {f"{'activity' if kind == 'game' else kind}_hi": hi} if hi else {}
        if opened == "team" or (hi and opened == kind):
            self._item(opened, no, values, self.place)

    def _row(
        self,
        line: Line,
        values: dict[str, Any],
        numbered: list[Any],
        used: set[str],
        above: dict[str, str],
        start: Place,
        tick: Tick | None = None,
        ticked: dict[str, str] | None = None,
    ) -> None:
        # Merged cells and "same as above": an empty place is the place of the row above, unless
        # it was forgotten. In a table of games each row is a group of its own, so there only the
        # game comes from above.
        about_games = not used & {*NAMES, "team", "captain"}
        if any(is_total(values.get(f)) for f in (*IN_ORDER, *NAMES, "serial_no") if f in values):
            self._leave(line.no, _joined(line), "total")
            return
        games = self._several_games(values.get("activity"))
        if len(games) > 1:
            for one in games:
                row = {**values, "activity": one}
                self._row(line, row, list(numbered), used, above, start, tick, ticked)
            return
        now = {f: clean(values.pop(f, "")) for f in PLACE if f in used}
        moved = False
        for name in IN_ORDER:
            if name not in now:
                continue
            if now[name]:
                moved = moved or tight(now[name]) != tight(above.get(name, ""))
            elif (line.no, name) in self.forgotten:
                moved = True
            elif name == "activity" or not (moved or about_games):
                now[name] = above.get(name, "")
        for name in IN_ORDER:
            if name in now:
                above[name] = now[name]
        now.update(ticked or {})
        for name, twin in (
            ("activity", "activity_hi"),
            ("category", "group_hi"),
            ("group", "group_hi"),
            ("team", "team_hi"),
        ):
            # `Name / नाम` in one cell.
            now[name], hindi = two_languages(now.get(name, ""))
            if hindi and not now.get(twin):
                now[twin] = hindi
        game, group = now.get("activity", ""), now.get("category") or now.get("group") or ""
        if game and not used & {"group", "category"} and not self.known.is_game(game):
            game, group = self.known.both(game, sure=False) or (game, "")
        place = Place(
            game=self._public(game or start.game),
            game_hi=tidy_name(now.get("activity_hi", ""))[:120],
            group=self._public(group or start.group),
            group_hi=now.get("group_hi", "")[:120],
            team=self._public(now.get("team") or ("" if moved else start.team)),
            team_hi=tidy_name(now.get("team_hi", ""))[:120],
            hints={h: now[h] for h in HINTS if now.get(h)},
            village=start.village,
            unsure=tick.unsure if tick is not None else start.unsure and "activity" not in used,
        )
        if now.get("category") and now.get("group"):
            place.hints["group"] = now["group"]
        if not now.get("activity") and place.game != self.chosen_game and "activity" in used:
            place.game = place.game or self.chosen_game
        for hi, value in (("activity_hi", place.game_hi), ("group_hi", place.group_hi)):
            if value:
                values[hi] = value
        settings = {f: values.pop(f) for f in (*GAME_FIELDS, *GROUP_FIELDS) if f in values}
        if about_games:
            self._settings_row(line, place, {**settings, **place.hints}, values)
            return
        if settings:
            self._settings_row(line, place, settings, {})
        self._people(line, place, values, numbered, "team" in used)

    def _several_games(self, cell: Any) -> list[str]:
        """Several games in one cell, as forms write it, when the site knows each of them."""
        k = self.known
        parts = [clean(p) for p in re.split(r"[,;\n]+", str(cell or "")) if clean(p)]
        if k.is_game(clean(cell)) or not all(k.is_game(p) or k.both(p) for p in parts):
            return []
        return parts

    def _settings_row(
        self, line: Line, place: Place, settings: dict[str, Any], values: dict[str, Any]
    ) -> None:
        if not place.game and not place.group:
            self._leave(line.no, _joined(line), "no_game")
            return
        names = {"activity_hi": place.game_hi, "group_hi": place.group_hi}
        merged = {**values, **settings, **{k: v for k, v in names.items() if v}}
        merged.pop("group", None)
        self._item("group" if place.group else "game", line.no, merged, place).row = True

    def _people(
        self,
        line: Line,
        place: Place,
        values: dict[str, Any],
        numbered: list[Any],
        has_team_column: bool,
    ) -> None:
        if place.team_hi:
            values["team_hi"] = place.team_hi
        villages = self.known.villages
        name = values.pop("full_name", None)
        name_hi = values.pop("full_name_hi", None)
        for either, field_ in (
            ("partner_or_team", "partner"),
            ("partner_or_team_hi", "partner_hi"),
        ):
            if clean(values.get(either)):
                values.setdefault(field_, values[either])
        partner = clean(values.get("partner"))
        in_team = bool(place.team)
        # Lists the site gave out before spec 076: the team in the name column, its players beside.
        if not in_team and name is not None and partner and tight(partner) == tight(name):
            self._item("team", line.no, {}, replace(place, team=tidy_name(name)[:120]))
            return
        if not in_team and len(several(partner)) > 1 and name is not None and not numbered:
            place = replace(place, team=tidy_name(name)[:120])
            values.pop("partner")
            for one in several(partner):
                self._person(line, place, {}, one, None)
            return
        captain = clean(values.pop("captain", ""))
        vice = clean(values.pop("vice_captain", ""))
        for said, role in ((vice, "vice_captain"), (captain, "captain")):
            if said and yes_no(said):
                values["role"] = role
        captain = "" if yes_no(captain) is not None else captain
        vice = "" if yes_no(vice) is not None else vice
        names = list(numbered)
        if name is not None and in_team and len(inside := players_in(name, villages)) > 1:
            names = [*inside, *names]
            name = None
        if name is not None or name_hi is not None:
            names.insert(0, name if name is not None else name_hi)
        if in_team and (captain or vice):
            self._item(
                "team",
                line.no,
                {k: v for k, v in (("captain", captain), ("vice_captain", vice)) if v}
                | ({"team_hi": place.team_hi} if place.team_hi else {}),
                place,
            )
        if in_team and (not names or all(tight(n) == tight(place.team) for n in names)):
            self._item("team", line.no, values, place)
            return
        if not names:
            if values or place.group or place.game:
                self._leave(line.no, _joined(line), "no_name")
            return
        shared = values
        if len(names) > 1:
            # Several people in one row: the village is of all of them, the rest is of nobody.
            shared = {k: v for k, v in values.items() if k in ("village_unit", "village_unit_hi")}
            unclear = [clean(v) for k, v in values.items() if k not in shared and k in PERSONAL]
            if unclear:
                self._leave(line.no, " | ".join(unclear), "whose")
        for index, one in enumerate(names):
            self._person(line, place, dict(shared), one, name_hi if index == 0 else None)

    def _person(
        self, line: Line, place: Place, values: dict[str, Any], name: Any, name_hi: Any
    ) -> None:
        if not place.team and len(pair_of(name)) > 1 and not letters_lost(name):
            # Two people in one cell: each keeps what stands beside the own name.
            self._item("player", line.no, {**values, "full_name": clean(name)}, place)
            return
        text, facts = split_name(name, villages=self.known.villages)
        text, hindi = two_languages(text)
        name_hi = name_hi if name_hi is not None else hindi or None
        for key_, value in facts.items():
            values.setdefault(key_, value)
        if letters_lost(name) or letters_lost(name_hi):
            self._leave(line.no, _joined(line), "letters_lost")
            return
        if is_stand_in(text) and place.team:
            self._item("team", line.no, {"letter": text, "letter_line": _joined(line)}, place)
            return
        if is_stand_in(text):
            self._leave(line.no, _joined(line), "stand_in")
            return
        values["full_name"] = text
        if name_hi is not None and clean(name_hi) != clean(name):
            values["full_name_hi"] = split_name(name_hi)[0]
        if place.village and not values.get("village_unit"):
            values["village_unit"] = place.village
        self._item("player", line.no, values, place).bare = line.no in self.bare.perhaps

    # --- a list ---

    def _piped(self, texts: Texts) -> None:
        """A Markdown table below the headings of a list. It is read like a sheet, and what it says
        about the place ends with it."""
        lines = [Line(no, list(files.pipes(t) or [])) for no, t in texts if not files.is_rule(t)]
        place, at = self.place, 0
        while at < len(lines):
            if files.count_known(lines[at].cells, column_field) == 0:
                self._columns_of_names(lines[at:], place)
                break
            at = self._rows(lines, at)
        self.place = place

    def _list(self, lines: list[Line]) -> None:
        texts = [(x.no, plain_marks(str(x.cells[0]))) for x in lines]
        heads = [
            (i, len(m[1]), clean(m[2])) for i, (_, t) in enumerate(texts) if (m := HEAD.match(t))
        ]
        title = self._title(heads)
        # `## Group: Open` below a heading: then that one names a game and nothing else.
        whole = {
            above[0]
            for above, below in pairwise(heads)
            if below[1] > above[1] and (said := says(below[2])) and KIND_OF.get(said[0]) == "group"
        }
        groups = self._surely_groups(heads)
        # A bare list of names has no place in it at all; the page then asks for it. Beside other
        # sheets such lines are a remark.
        self.placed = (
            not self.alone
            or bool(heads)
            or any(
                (said := says(t)) and said[0] in ("activity", "group", "category", "team")
                for _, t in texts
            )
        )
        stack: list[tuple[int, str]] = []
        root = "game" if self.place.game else ""
        parent: tuple[int, Place] | None = None  # an item that has its own items below it
        last: Item | None = None
        last_depth = 0
        self.texts = texts
        blocks = Blocks(texts, self.known.villages)
        named: tuple[int, Item] | None = None  # the line with `Name: …`, and who that is
        partners: set[int] = set()  # the second lines of pairs that stand in two lines
        done: set[int] = set()  # lines that were read together with one above them
        for i, (no, raw) in enumerate(texts):
            self.no = no
            if i in partners or i in done:
                continue
            text = clean(raw)
            head = HEAD.match(raw)
            if _is_piped(raw):
                rows = [*takewhile(lambda at: _is_piped(texts[at][1]), range(i, len(texts)))]
                done.update(rows)
                self._piped([texts[at] for at in rows])
                continue
            if not text or re.fullmatch(r"[-*_=~\s]{3,}", text):
                continue
            item = ITEM.match(raw)
            if is_total(clean(item[2] if item else head[2] if head else text).strip("*_ ")):
                self._leave(no, text, "total")
                continue
            if not item and self._part_of_team(no, clean(head[2]) if head else text):
                last = None
                continue
            if not head and self._second_line(texts, i, partners):
                partners.add(i + 1)
                both = f"{clean(item[2]) if item else text} & {clean(texts[i + 1][1])}"
                last, parent = self._line_item(no, both, self.place), None
                continue
            if head:
                parent = last = None
                level, words = len(head[1]), clean(head[2]).strip("*_ ").rstrip(":")
                words = self._uncounted(words)
                if i == title or self._all_games(words):
                    self._leave(no, words, "title")
                    continue
                while stack and stack[-1][0] >= level:
                    stack.pop()
                above = [root, *(kind for _, kind in stack)]
                if self._village_heading(no, words):
                    continue
                in_a_group = above[-1] == "group" and not says(words)
                if in_a_group and self._narrower(no, words, sure=i in groups):
                    opened = "group"
                else:
                    opened = self._open_heading(no, words, above, whole=i in whole)
                stack.append((level, opened))
                continue
            if item:
                depth = len(item[1].expandtabs(4))
                words = BOX.sub("", clean(item[2]))
                inside = parent is not None and depth > parent[0]
                if not inside and self._place_item(texts, i, words, depth):
                    parent = last = None
                    continue
                if parent is not None and depth > parent[0]:
                    self._line_item(no, words, parent[1])
                    continue
                parent = None
                about = says(words)
                if last is not None and depth > last_depth and about and about[0] not in PLACE:
                    last.values.setdefault(*about)  # "  - Mobile: …" below "- Asha One"
                    continue
                below = next_item_depth(texts, i)
                own_items = below is not None and below > depth and not details_below(texts, i)
                if own_items and (village := self._village_item(words)):
                    before = self.place
                    self._go_to_village(no, village)
                    parent, self.place = (depth, self.place), before
                    continue
                if self.place.group and not self.place.team and own_items:
                    values: dict[str, Any] = {}
                    name = self._in_brackets(words.split("|")[0].strip("*_ ").rstrip(":"), values)
                    name, hi = two_languages(NUMBERING.sub("", name))
                    parent = (depth, replace(self.place, team=self._public(name)))
                    self._item("team", no, values | ({"team_hi": hi} if hi else {}), parent[1])
                    continue
                last, last_depth = self._line_item(no, words, self.place), depth
                continue
            if self._the_day(text):
                self._leave(no, text, "title")
                continue
            said = says(text.strip("*_ "))
            told = said or self._alone_in_line(text)
            at = named[0] if named and named[1] is last else None
            mine = last if last and told and blocks.below(i, told[0], name=at) else None
            if mine is not None and told and not said:
                mine.values.setdefault(*told)
                continue
            if said and said[0] == "village_unit" and mine is None:
                if self._village_line(no, said[1], last):
                    last = None
                    continue
            if said:
                one = self._said_line(no, text, *said, mine)
                if one is not None:
                    last, named = one, (i, one)
                if said[0] in ("activity", "group", "category", "team"):
                    stack = [(0, "game")]
                    stack += [(1, "group")] if self.place.group else []
                    stack += [(2, "team")] if self.place.team else []
                    last = None
                continue
            last = self._plain(no, text, texts, i, blocks)

    def _all_games(self, words: str) -> bool:
        """`Games` above a list: the lines below it are games, and it is none itself."""
        if tight(words) not in ALL_GAMES or self.known.is_game(words) or self.place.game:
            return False
        self.only_games = True
        return True

    def _group_alone(self, name: str) -> bool:
        """`Men singles`: nobody is called that. One letter can be somebody's place."""
        return len(tight(name)) > 2 and (self.known.says_group(name) or self.known.is_group(name))

    def _place_item(self, texts: Texts, i: int, words: str, depth: int) -> bool:
        """A line of a list that names a game or a group, and nobody who plays: `- Men singles`
        below a game, `- Rope pull` with such lines below it, every line below `Games`."""
        p, no = self.place, texts[i][0]
        first, *details = files.cut_pipes(words)
        name = self._uncounted(NUMBERING.sub("", clean(first)).strip("*_ ").rstrip(":").strip())
        if p.team or not re.search(r"[^\W\d_]", name):
            return False
        next_game = not p.game or (self.game_at is not None and depth <= self.game_at)
        if self._groups_in_line(no, name, depth, next_game=next_game):
            opened = True
        elif p.game and self._next_group(depth) and self._group_alone(name):
            opened = self._open_item(no, name, "group", depth)
        elif next_game and may_be_a_name(name):
            below = ITEM.match(nearest(texts, i))
            deeper = below is not None and len(below[1].expandtabs(4)) > depth
            nested = deeper and below is not None and self._group_alone(clean(below[2]))
            if not (self.only_games or self.known.is_game(name) or nested):
                return False
            opened = self._open_item(no, name, "game", depth)
        else:
            return False
        for part in (clean(d) for d in details):
            said = says(part)
            if said:
                self._said_line(no, part, *said, None)
            elif part:
                self._leave(no, part, "not_understood")
        return opened

    def _next_group(self, depth: int) -> bool:
        return not self.place.group or (self.group_at is not None and depth <= self.group_at)

    def _open_item(self, no: int, text: str, kind: str, depth: int) -> bool:
        name, hi = two_languages(text)
        opened = self._go(name, kind)
        if kind == "game":
            self.game_at = depth
        if opened == "group":
            self.group_at = depth
        what = {"game": "activity_hi", "group": "group_hi"}[kind]
        self._item(opened, no, {what: hi} if hi and opened == kind else {}, self.place)
        return True

    def _groups_in_line(self, no: int, words: str, depth: int, *, next_game: bool) -> bool:
        """`Rope pull: Men, Women`, and `Men: Singles, Doubles` below a game."""
        name, parts = groups_behind(words)
        if not name or not parts or not all(map(self._group_alone, parts)):
            return False
        begin, known = len(self.found.items), self.known.is_game(name)
        a_group = not known and self._group_alone(name)
        if a_group:
            if not self.place.game or not self._next_group(depth):
                return False
            parts = [f"{name} {part}" for part in parts]
        elif known or (next_game and (len(parts) > 1 or self._is_plan())):
            self._open_item(no, self._uncounted(name), "game", depth)
        else:
            return False  # "Asha One: Singles, Doubles" below a game is a person
        for part in parts:
            self._open_item(no, part, "group", depth)
        for item in self.found.items[begin:]:
            item.in_short = not known and not a_group
        if len(parts) > 1:
            # Nobody can say to which of them the next line belongs.
            self.place = Place(game=self.place.game, game_hi=self.place.game_hi)
        return True

    def _is_plan(self) -> bool:
        """`Ball: Men` alone says little. Beside `Net: Men, Women` it is the next game."""
        if self.plan is None:
            self.plan = any(map(self._game_and_groups, self.texts))
        return self.plan

    def _game_and_groups(self, line: tuple[int, str]) -> bool:
        item = ITEM.match(line[1])
        name, parts = groups_behind(clean(item[2] if item else line[1]).strip("*_ "))
        if not name or not parts or not (len(parts) > 1 or self.known.is_game(name)):
            return False
        return not self._group_alone(name) and all(map(self._group_alone, parts))

    def _part_of_team(self, no: int, text: str) -> bool:
        """`Players:` or `Substitutes:` above some of a team's players, and `Captain:` alone in
        its line. The names below belong to the team or group that is open."""
        words = text.strip("*_ ").rstrip(":").strip()
        if self._heading_kind(words, "") is not None or not (self.place.group or self.place.team):
            return False
        word = tight(words)
        if word in ALL_PLAYERS:
            return True
        if not self.place.team:
            return False
        if word in SOME_PLAYERS:
            self._leave(no, words, "same_team")
            return True
        role = role_of(words) if len(words) > 2 else None
        self.role = role or self.role
        return role is not None

    def _surely_groups(self, heads: list[tuple[int, int, str]]) -> set[int]:
        """`## Under 14` and `## 60+` below `# Net (Men)`: below a game stand its groups. So does
        `### Under 14` below `## Men` when it has headings of its own: no team has any."""
        found: set[int] = set()
        for n, (_, level, words) in enumerate(heads):
            below = [*takewhile(lambda h, top=level: h[1] > top, heads[n + 1 :])]
            if not below:
                continue
            first = min(h[1] for h in below)
            near = [h for h in below if h[1] == first]
            names = [self._uncounted(h[2].strip("*_ ").rstrip(":")) for h in near]
            if not all(self.known.says_group(two_languages(name)[0]) for name in names):
                continue
            if self.known.both(words, sure=False):
                found.update(h[0] for h in near)
            else:
                found.update(a[0] for a, b in pairwise(below) if a[1] == first < b[1])
        return found

    def _title(self, heads: list[tuple[int, int, str]]) -> int | None:
        """The first heading, when it only names the document."""
        if len(heads) < 2:
            return None
        at, top, text = heads[0]
        if sum(1 for h in heads if h[1] == top) != 1 or says(text):
            return None
        if self._heading_kind(text, "") or self.known.says_group(text):
            return None
        below = [h for h in heads[1:]]
        levels = sorted({h[1] for h in below})
        direct = [h[2] for h in below if h[1] == levels[0]]
        if len(levels) >= 3 or any(self.known.is_game(t) or self.known.both(t) for t in direct):
            return at
        return None

    def _open_heading(self, no: int, words: str, above: list[str], *, whole: bool) -> str:
        """``above``: what the headings above this one were, the nearest one last."""
        expected = {"": "game", "game": "group", "group": "team", "team": "team"}[above[-1]]
        said = says(words)
        if said and said[0] in ("activity", "group", "category", "team"):
            kind, words = KIND_OF[said[0]], said[1]
        elif expected == "team" and "game" in above and self.known.is_game(self.place.game):
            # Below a game and one of its groups "Rope boys" is a team, whatever else is called so.
            kind = "team"
        else:
            kind = self._heading_kind(words, expected) or expected
        values: dict[str, Any] = {}
        if kind == "team":
            words = self._in_brackets(words, values)
        name, hi = two_languages(words)
        opened = self._go(name, kind, whole=whole)
        if hi:
            values[{"game": "activity_hi", "group": "group_hi", "team": "team_hi"}[kind]] = hi
        if opened == "group" and kind == "game" and hi:
            values = {}
        self._item(opened, no, values, self.place)
        return opened

    def _in_brackets(self, words: str, values: dict[str, Any]) -> str:
        """`Lions (Captain: Asha One)`"""

        def take(match: re.Match[str]) -> str:
            said = says(match.group(1))
            if said and said[0] in ("captain", "vice_captain"):
                values[said[0]] = said[1]
                return " "
            return match.group(0)

        return BRACKETS.sub(take, words)

    def _setting(self, name: str, value: str) -> str:
        """`Age: 10-14` and `Gender: Girls` below a group say for whom it is, as long as nobody
        stands in it. `Age: 34` is somebody's."""
        to = OF_A_GROUP.get(name)
        if to is None or self.place.team or self.peopled:
            return name
        facts = self.known.facts(value)
        said = {
            "for_whom": facts.gender,
            "age_tier": facts.ages,
            "play_format": entry_of(value),
        }
        return to if said[to] is not None and not facts.rest else name

    def _village_item(self, words: str) -> str:
        """`- Rampura` with its people further in, below a group."""
        said = says(words)
        if not self.place.group or self.place.team:
            return ""
        return said[1] if said and said[0] == "village_unit" else self._village(words)

    def _village_heading(self, no: int, words: str) -> bool:
        """`### Village: Rampura`, and `### Rampura` where no teams play."""
        said = says(words)
        village = said[1] if said and said[0] == "village_unit" else ""
        if not village and self._heading_kind(words, "") is None:
            village = self._village(words)
        if not village or not (self.place.game or self.place.group):
            return False
        self._go_to_village(no, village)
        return True

    def _said_line(
        self, no: int, text: str, name: str, value: str, last: Item | None
    ) -> Item | None:
        """Returns the person of `Name: …`."""
        if last is None:
            name = setting_of(self._setting(name, value), [value], self.known.facts)
        place = {"activity": "game", "group": "group", "category": "group", "team": "team"}.get(
            name
        )
        if place:
            words, hi = two_languages(value)
            opened = self._go(words, place)
            key_ = {"game": "activity_hi", "group": "group_hi", "team": "team_hi"}[place]
            self._item(opened, no, {key_: hi} if hi else {}, self.place)
            return None
        if name in GAME_FIELDS or name in GROUP_FIELDS:
            if not self.place.game and not self.place.group:
                self._leave(no, text, "no_game")
                return None
            where = "group" if self.place.group and name not in ("kind", "style") else "game"
            at = self.place if where == "group" else Place(game=self.place.game)
            self._item(where, no, {name: value}, at)
            return None
        if name in ("captain", "vice_captain") and self.place.team:
            self.led = self.led or name == "captain"
            self._item("team", no, {name: value}, self.place)
            return None
        if name in ("activity_hi", "group_hi", "team_hi"):
            what = {"activity_hi": "game", "group_hi": "group", "team_hi": "team"}[name]
            self._item(what, no, {name: value}, self.place)
            return None
        if name in NAMES:
            value = with_strokes(value)
            names = [value] if " | " in value else several(value)
            people = [self._line_item(no, one, self.place) for one in names]
            return people[0] if len(people) == 1 else None
        if name in OF_THE_ENTRY and self.place.team and last is None:
            self._item("team", no, {name: value}, self.place)
            return None
        if last is not None and last.what in ("player", "entry"):
            last.values.setdefault(name, value)
            return None
        # "Contact: …" below a whole team is not the number of its last player.
        self._leave(no, text, "whose" if name in PERSONAL else "not_understood")
        return None

    def _line_item(self, no: int, words: str, place: Place) -> Item | None:
        parts = [p.strip() for p in files.cut_pipes(with_strokes(words))]
        values: dict[str, Any] = {}
        for part in parts[1:]:
            said, number = says(part), cut_person_number(part)[1]
            if said and said[0] not in PLACE:
                values.setdefault(said[0], said[1])
            elif number:
                values.setdefault("person_number", number)
            elif part:
                self._leave(no, part, "not_understood")
        text = clean(parts[0]).strip("*_ ") if parts[0].strip()[:1] in "*_" else clean(parts[0])
        if not place.team and place.group and self._team_line(no, words, text, values, place):
            return None
        said = says(text)
        if said and said[0] in NAMES and len(parts) > 1:
            said, text = None, said[1]  # `Name: Asha One, Village: Example`
        if said and not place.team:
            said = (self._setting(*said), said[1])
        if said and said[0] in ("captain", "vice_captain") and place.team:
            self.led = self.led or said[0] == "captain"
            return self._item("team", no, {said[0]: said[1]}, place)
        if said and said[0] in (*GAME_FIELDS, *GROUP_FIELDS):
            self._said_line(no, words, said[0], said[1], None)
            return None
        if letters_lost(text):
            self._leave(no, words, "letters_lost")
            return None
        if self._the_day(text):
            self._leave(no, words, "title")
            return None
        named = SAID.match(text)
        if named:
            self._named_line(no, words, named[1], named[2], place)
            return None
        if place.team and self._kinds() != {Entry.DOUBLES}:
            return self._players(no, words, text, values, place)
        return self._item("entry", no, {**values, "text": text}, place)

    def _team_line(
        self, no: int, words: str, text: str, values: dict[str, Any], place: Place
    ) -> bool:
        """`Lions (Asha, Bina, Chaya)`, `Lions - Asha, Bina, Chaya` and `Lions (Captain: Asha)`,
        where teams take part."""
        teams = self._in_teams()
        if teams is False:
            return False
        about: dict[str, Any] = {}
        name = self._in_brackets(text, about)
        if not about and (led := _LEADER_BEHIND.match(text)) and role_of(led[2]):
            name, about = led[1], {str(role_of(led[2])): led[3]}
        if about and tidy_name(name):
            all_ = SAID.match(name)  # `Lions (Captain: Asha): Asha, Bina, Chaya`
            name, hi = two_languages(tidy_name(all_[1] if all_ else name))
            more = {**values, **about} | ({"team_hi": hi} if hi else {})
            at = replace(place, team=self._public(name))
            self._item("team", no, more, at)
            if all_:
                self._players(no, words, all_[2], {}, at)
            return True
        found = _TEAM_AND_REST.match(text)
        if not found:
            return False
        rest = found[2] or found[3]
        if len(players_in(rest, self.known.villages)) < (2 if teams else 3):
            return False
        self._named_line(no, words, found[1], rest, place)
        return True

    def _named_line(self, no: int, words: str, name: str, rest: str, place: Place) -> None:
        """`Lions: Asha, Bina, Chaya`: a team and its players in one line. Where nobody plays in
        a team it is a village and its people."""
        villages = self.known.villages
        people = players_in(rest, villages)
        here, teams = (place.game, place.group), self._in_teams()
        sure = len(people) > 1 or self.known.is_team(name) or here in self.in_one_line
        names = all(may_be_a_name(p) and not p[:1].isdigit() for p in people)
        village = teams is False and tight(name) in villages
        if (
            place.team
            or not place.group
            or not names
            or not (village or (sure and teams is not False))
        ):
            self._leave(no, words, "not_understood")
            return
        if village:
            for one in people:
                self._item("entry", no, {"text": one, "village_unit": tidy_name(name)}, place)
            return
        self.in_one_line.add(here)
        at = replace(place, team=self._public(name))
        self._item("team", no, {}, at)
        self._players(no, words, rest, {}, at)

    def _players(
        self, no: int, words: str, text: str, values: dict[str, Any], place: Place
    ) -> Item | None:
        """One line below a team: mostly one player, sometimes all of them."""
        people = players_in(text, self.known.villages)
        if len(people) > 1:
            unclear = [clean(v) for k, v in values.items() if k in PERSONAL]
            if unclear:
                self._leave(no, " | ".join(unclear), "whose")
            values = {k: v for k, v in values.items() if k.startswith("village_unit")}
        item = None
        for one in people:
            name, facts = split_name(one, loose=True, villages=self.known.villages)
            if is_stand_in(name):
                self._item("team", no, {"letter": name, "letter_line": words}, place)
                continue
            own = {**facts, **values}
            if self.role:
                own.setdefault("role", self.role)
                self.role = ""
            self.led = self.led or own.get("role") == "captain"
            if place.village and not own.get("village_unit"):
                own["village_unit"] = place.village
            own["full_name"], hi = two_languages(name)
            if hi:
                own.setdefault("full_name_hi", hi)
            item = self._item("player", no, own, place)
        return item if len(people) == 1 else None

    def _plain(
        self,
        no: int,
        text: str,
        texts: Texts,
        i: int,
        blocks: Blocks,
    ) -> Item | None:
        """A line without a mark: a name the site knows, a heading in bold, or one more player."""
        bold = bool(re.fullmatch(r"(\*{1,3}|_{1,3})\S.*\1:?|\[[^\]]{3,}\]:?", text))
        words = self._uncounted(text.strip("*_[] " if bold else "*_ ").rstrip(":").strip())
        if self._all_games(words):
            self._leave(no, words, "title")
            return None
        next_game = not self.place.game or self.game_at == PLAIN
        if self._groups_in_line(no, words, PLAIN, next_game=next_game):
            return None
        if self.only_games and tight(words) in ALL_PLAYERS | SOME_PLAYERS:
            self.only_games = False
        if self.only_games and next_game and may_be_a_name(words):
            group = self.place.game and self._group_alone(words)
            self._open_item(no, words, "group" if group else "game", PLAIN)
            return None
        # Without headings nobody can see what stands below what: names have to follow.
        named = next_item_depth(texts, i) is not None or len(pair_of(nearest(texts, i))) > 1
        if named and self._narrower(no, words):
            return None
        here = "team" if self.place.team else "group" if self.place.group else ""
        name, hi = two_languages(words)
        kind = self._heading_kind(words, "") or (self._heading_kind(name, "") if hi else None)
        kind = kind or self._new_place(texts, i, words, bold)
        below = next_item_depth(texts, i, first=True)
        if kind is None and below is not None and not SAID.match(words):
            team = without_team(name) != clean(name)
            counted = words != text.strip("*_ ").rstrip(":").strip()
            gap = i > 0 and no - texts[i - 1][0] > 1
            if village := self._village(words):
                self._go_to_village(no, village)
                return None
            if below == LED:
                own = self.led or gap or not self.place.team
                if own and (self.place.group or self.place.game):
                    kind = "team" if self._in_teams() is not False else self._unknown_heading()
            elif bold or counted or text.endswith(":") or (team and here):
                kind = self._unknown_heading()
            elif a_count_begins(texts, i) or marks_begin(texts, i):
                kind = self._unknown_heading()
            elif i in blocks.between and self._counted_on():
                kind = self._unknown_heading()
            elif self._in_teams() and self._team_above(blocks, texts, i):
                kind = "team"
        if kind:
            opened = self._go(name, kind)
            what = {"game": "activity_hi", "group": "group_hi", "team": "team_hi"}[kind]
            self._item(opened, no, {what: hi} if hi and opened == kind else {}, self.place)
            return None
        if SAID.match(words) and self.place.group and not self.place.team:
            return self._line_item(no, words, self.place)
        if may_be_a_name(words) and (here or self.place.game or not self.placed):
            return self._line_item(no, words, self.place)
        self._leave(no, text, "not_understood")
        return None

    def _counted_on(self) -> bool:
        """The open group has villages or teams in it, or it is one of those itself, for all that
        the site knows. Then the numbers can go on below the next one."""
        p, k = self.place, self.known
        unknown = p.group and not k.is_group(p.group) and not k.says_group(p.group)
        return bool(p.village or p.team or unknown)

    def _new_place(self, texts: Texts, i: int, words: str, bold: bool) -> str | None:
        """`Rope pull`, `Men` and `Rope pull - Men` in lines without a mark, for a game that the
        site does not know yet: an event is empty before its first list comes in."""
        words = two_languages(words)[0]
        if self._only_a_group(words):
            return "group"
        begins = i == 0 or texts[i][0] - texts[i - 1][0] > 1 or bool(HEAD.match(texts[i - 1][1]))
        if not begins or not may_be_a_name(words) or role_of(words) is not None:
            return None
        close = i + 1 < len(texts) and texts[i + 1][0] - texts[i][0] == 1
        after = self._uncounted(clean(nearest(texts, i)).strip("*_ ").rstrip(":").strip())
        after = two_languages(after)[0]
        if self.known.both(words, sure=False):
            # "Asha One - Women" above "Bina Two - Women" is a person.
            return None if after and self.known.both(after, sure=False) else "game"
        nothing_open = not self.place.game
        # Below names with numbers or dots nobody stands without one.
        apart = bool(ITEM.match(next((raw for _, raw in reversed(texts[:i]) if raw.strip()), "")))
        if (close or bold or nothing_open or apart) and self.known.says_group(after):
            return "game"
        if nothing_open and not self.known.is_team(words) and a_heading_follows(texts, i):
            return "game"
        return None

    def _only_a_group(self, words: str) -> bool:
        """`Women` below the teams of the group `Men` is the next group. `Boys` below `Open` can be
        a team of this name."""
        if not self.known.says_group(words):
            return False
        said, here = self.known.facts(words), self.known.facts(self.place.group)
        return (
            not self.place.group
            or (self.peopled and not self.place.team)  # people stand there, and no teams
            or said.entry is not None
            or (said.gender is not None and here.gender is not None)
            or (said.ages is not None and here.ages is not None)
        )

    def _second_line(self, texts: Texts, i: int, partners: set[int]) -> bool:
        """A pair in two lines: `1. Asha One` with `Bina Two` below it, or blocks of two lines."""
        if not self.place.group or self._kinds() != {Entry.DOUBLES}:
            return False

        def one(at: int) -> bool:
            words = clean(texts[at][1]) if at < len(texts) else ""
            alone = bool(words) and not HEAD.match(texts[at][1]) and may_be_a_name(words)
            if not alone or len(pair_of(words)) > 1:
                return False
            name = words.strip("*_ ").rstrip(":")
            return self._heading_kind(name, "") is None and not self._village(name)

        def begins(at: int) -> bool:
            return at >= len(texts) or at == 0 or texts[at][0] - texts[at - 1][0] > 1

        marked = [bool(ITEM.match(texts[at][1])) for at in range(i, min(i + 3, len(texts)))]
        if len(marked) < 2 or marked[1] or begins(i + 1) or not one(i) or not one(i + 1):
            return False
        if marked[0]:
            return begins(i + 2) or marked[2] or not one(i + 2)
        head_above = i > 0 and (HEAD.match(texts[i - 1][1]) is not None or not one(i - 1))
        if not (begins(i) or head_above) or not (begins(i + 2) or not one(i + 2)):
            return False
        after = one(i + 2) and one(i + 3) and not begins(i + 3) and begins(i + 4)
        return after or (i - 1) in partners

    def _team_above(self, blocks: Blocks, texts: Texts, i: int) -> bool:
        """Lines without any mark, an empty line between the teams: the first one of each block
        is the team. One block alone is a list of teams, unless somebody in it has a role."""
        first, *others = blocks.plain(i) or [""]
        if not others or first != clean(texts[i][1]) or any(map(self.known.is_team, others)):
            return False
        return blocks.several or any("role" in split_name(x, loose=True)[1] for x in others)

    def _unknown_heading(self) -> str:
        """What a heading names that the site does not know, by what is open now."""
        teams = self._in_teams(near=True)
        if self.place.team:
            return "team"
        if self.place.group:
            return "group" if teams is False else "team"
        if self.place.game:
            # Words such as "Men" or "Under 14" name a group; any other name is mostly a team.
            return "group" if teams is False else "team"
        return "game"


# --- Small helpers --------------------------------------------------------------------------------

_TEAM_AND_REST = re.compile(r"^([^,:]+?)\s*(?:\(([^()]+)\)|\s[-–—]\s+(.+))$")
_LEADER_BEHIND = re.compile(r"^(.+?)\s*[-–—,|]\s*([^-–—,|:]{1,20}?)\s*:\s*(\S.*)$")
_HI_FIELDS = {"activity_hi", "group_hi", "team_hi", "full_name_hi", "partner_hi", "village_unit_hi"}


def _two_cells(line: Line) -> tuple[str, str] | None:
    """`Game | Rope pull` in two cells above a table says the same as `Game: Rope pull`."""
    cells = [clean(c) for c in line.cells if not blank(c)]
    if len(cells) != 2 or column_field(cells[1]) is not None:
        return None
    name = header_field(cells[0].rstrip(":"))
    return (name, cells[1]) if name in KIND_OF else None


def _is_piped(text: str) -> bool:
    """A row of a Markdown table. In a line of a list the same mark cuts off the details, and in
    `Name: Asha One | Age: 34`."""
    if HEAD.match(text) or ITEM.match(text) or (cells := files.pipes(text)) is None:
        return False
    said = says(clean(cells[0]))
    return not said or said[0] not in NAMES


def _joined(line: Line) -> str:
    return " | ".join(clean(c) for c in line.cells if not blank(c))


def _once(where: list[str], text: str) -> None:
    if text not in where:
        where.append(text)


def _is_header(line: Line) -> bool:
    cells = [clean(c) for c in line.cells if not blank(c)]
    known = [f for c in cells if (f := column_field(c))]
    if len(set(known)) < 2:
        return False
    return len(known) == len(cells) or (len(set(known)) >= 3 and len(known) >= 0.6 * len(cells))


def _forgotten(lines: Iterable[Line], columns: dict[int, str]) -> set[tuple[int, str]]:
    """The empty cells that do not mean "same as above": the other rows write the place each time,
    and this row does so for the game or group further out. The rows of the same team decide; when
    they are too few, those of the same group, and then the whole table."""
    at = [(name, i) for name in IN_ORDER for i, n in columns.items() if n == name]
    seen: dict[Any, list[int]] = {}  # how often it is written again, and how often left empty
    empty: list[tuple[int, str, list[Any], bool]] = []
    above: dict[str, str] = {}
    for line in lines:
        if _is_header(line):
            break
        filled = [i for i, c in enumerate(line.cells) if not blank(c)]
        if len(filled) == 1 and columns.get(filled[0]) not in NAMES:
            continue
        inside: tuple[str, ...] = ()
        moved = written = False
        for name, index in at:
            now = clean(line.cells[index]).casefold() if index < len(line.cells) else ""
            before = above.get(name, "")
            where = [(name, inside, before), (name, inside), (name,)]
            if now and now == before and not moved:
                written = True
                for place in where:
                    seen.setdefault(place, [0, 0])[0] += 1
            elif now:
                moved = True
            elif before and not moved:
                for place in where:
                    seen.setdefault(place, [0, 0])[1] += 1
                if written or not inside:
                    empty.append((line.no, name, where, written))
            above[name] = now or ("" if moved else before)
            inside = (*inside, above[name])
    out: set[tuple[int, str]] = set()
    for no, name, where, written in empty:
        again, left = next((seen[p] for p in where if sum(seen[p]) > 1), seen[where[-1]])
        if again > left or (written and again and again == left):
            out.add((no, name))
    return out


def names_of(items: Iterable[Item]) -> set[str]:
    return {tight(i.game) for i in items if i.game}
