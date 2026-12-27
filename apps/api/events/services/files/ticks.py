"""Spec 076: a table with one column for each game or group, and a tick for every person who takes
part in it."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from core.files import Line, blank, clean
from core.filewords import column_field, is_sensitive
from events.services.files.fields import NAMES
from events.services.files.words import is_total, yes_no

_CROSS = ("x", "×")
# These words say yes and no for other columns, but in a cell here they can name a group.
_NOT_HERE = ("open", "closed", "close", "खुला", "खुली", "बंद")
_FIELD = {"game": "activity", "group": "group", "team": "team"}


@dataclass(frozen=True, slots=True)
class Tick:
    """One column: which game, group or team everybody with a tick belongs to."""

    field: str
    name: str
    # A cross beside ticks means "no". Alone it is how many people write a tick.
    cross: bool = True
    # Nobody knows this heading. It can be a new game, and just as well "Present".
    unsure: bool = False
    # `Singles` in the column of a game says more than a tick.
    is_group: Callable[[str], bool] = field(default=lambda _: False, compare=False)

    def says(self, cell: Any) -> bool | None:
        word = clean(cell).casefold()
        if word in _CROSS:
            return self.cross
        return None if word in _NOT_HERE else yes_no(word)

    def reads(self, cell: Any) -> bool:
        return self.says(cell) is not None or self.is_group(clean(cell))

    def place(self, cell: Any) -> dict[str, str] | None:
        """What a cell says about the row: nothing, or where the person stands."""
        here = {self.field: self.name}
        said = self.says(cell)
        if said is None and self.is_group(clean(cell)):
            return {**here, "group": clean(cell)}
        return here if said else None


def cell_at(line: Line, index: int) -> str:
    return clean(line.cells[index]) if index < len(line.cells) else ""


def of_people(head: Line, rows: list[Line]) -> list[Line]:
    """The rows with a name, without the sums below them."""
    names = [i for i, c in enumerate(head.cells) if column_field(c) in NAMES]
    return [
        r for r in rows if any(cell_at(r, i) for i in names) and not any(map(is_total, r.cells))
    ]


def one_head(head: Line, below: Line | None, is_group: Callable[[str], bool]) -> Line | None:
    """`Game | |` with `Boys | Girls |` in the row below it: one heading for each column. None when
    the second row is no part of the head."""
    if below is None:
        return None
    cells: list[Any] = []
    over = ""
    for i in range(max(len(head.cells), len(below.cells))):
        top, sub = cell_at(head, i), cell_at(below, i)
        if top:
            over = "" if column_field(top) else top
        if sub and not (over and is_group(sub)):
            return None
        cells.append(f"{over} - {sub}" if sub else top)
    return Line(head.no, cells)


def tick_columns(
    head: Line,
    rows: list[Line],
    kind_of: Callable[[str], str | None],
    is_group: Callable[[str], bool],
    *,
    placed: bool,
) -> dict[int, Tick]:
    """The columns that hold only ticks, by their number in the row. ``kind_of``: what a heading
    names, by what the site knows. ``placed``: a title or the page said the game already."""
    fields = [column_field(c) for c in head.cells]
    people = of_people(head, rows)
    if not {*NAMES, "team"} & {*fields} and "activity" in fields:
        # No people at all: each row is a game, and the ticks say which groups it has.
        people = [r for r in rows if cell_at(r, fields.index("activity"))]
    cells: dict[int, list[str]] = {}
    for i, (heading, name) in enumerate(zip(head.cells, fields, strict=True)):
        # "Team" is a column of names, unless it has only ticks: then it is the way to play.
        if blank(heading) or is_sensitive(heading) or name not in (None, "team"):
            continue
        words = [w for r in people if (w := cell_at(r, i))]
        if words and not (name == "team" and any(len(w) == 1 and w.isalnum() for w in words)):
            cells[i] = words
    cross = not any(w.casefold() not in _CROSS and yes_no(w) for ws in cells.values() for w in ws)
    out: dict[int, Tick] = {}
    for i, words in cells.items():
        text = clean(head.cells[i])
        kind = kind_of(text)
        if kind in (None, "game") and (placed or "activity" in fields):
            continue  # each row has its game: this column says something else
        beside = {"group", "category", "for_whom"} & {*fields}
        where = "play_format" if kind == "group" and beside else _FIELD[kind or "game"]
        more = is_group if kind == "game" and not beside else (lambda _: False)
        tick = Tick(where, text, cross, unsure=kind is None, is_group=more)
        if all(map(tick.reads, words)) and any(map(tick.place, words)):
            out[i] = tick
    return out
