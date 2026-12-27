"""Spec 077: rows of a table with only a name. That is somebody, or the team or the village of the
people below."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any, NamedTuple

from core.files import Line, blank, clean
from core.names import number
from events.services.files.cells import pair_of
from events.services.files.fields import NAMES
from events.services.files.words import is_total, tight


class _Row(NamedTuple):
    no: int
    alone: str  # the words, when nothing else stands in the row
    number: int | None  # beside somebody; 0 for two people without one
    before: int  # the last number above


@dataclass
class Bare:
    """Lines of the table."""

    above: set[int] = field(default_factory=set)  # surely nobody's name, but one above people
    perhaps: set[int] = field(default_factory=set)  # only a person can tell it
    groups: set[int] = field(default_factory=set)  # with a team right below: no team itself


def bare_rows(
    body: Iterable[Line],
    columns: dict[int, str],
    villages: Collection[str],
    words_of: Callable[[Any], str | None],
) -> Bare:
    """The numbers beside the people tell it: between 3 and 4 nobody is missing, and nobody stands
    above a 1. Without numbers it is clear when the table begins with a village that the site knows.
    Somebody who was added later stands lower. ``words_of``: None when they name a game or a group.
    """
    found = Bare()
    only_names = {*columns.values()} <= {*NAMES}
    parts = _parts(body, columns, words_of)
    found.groups.update(no for (no, rows), _ in pairwise(parts) if not rows)
    for opened_by, rows in parts:
        near = [(a, b) for a, b in pairwise(rows) if a.alone and (only_names or not b.alone)]
        above = {a.no: (a, b) for a, b in near}
        first = rows[0].no if rows and rows[0].no in above else None
        if first is not None and tight(above[first][0].alone) in villages:
            found.above.update(no for no, (a, _) in above.items() if tight(a.alone) in villages)
        if all(row.alone or row.number is not None for row in rows):
            from_one = {no for no, (_, b) in above.items() if b.number == 1}
            go_on = {no for no, (a, b) in above.items() if b.number == a.before + 1}
            if from_one - {first}:
                found.above |= from_one
            elif first in from_one | go_on:
                found.above |= from_one | go_on
        elif first is not None and len(above) * 2 < len(rows):
            found.perhaps.update(row.no for row in rows if row.alone)
        if first in found.above:
            found.groups.add(opened_by)
    found.perhaps -= found.above
    return found


def _parts(
    body: Iterable[Line], columns: dict[int, str], words_of: Callable[[Any], str | None]
) -> list[tuple[int, list[_Row]]]:
    """The rows below each game or group, or each team that stands in the first column."""
    at = next((i for i, name in columns.items() if name == "serial_no"), None)
    parts: list[tuple[int, list[_Row]]] = [(0, [])]
    last = 0
    for line in body:
        filled = [i for i, cell in enumerate(line.cells) if not blank(cell)]
        if any(is_total(line.cells[i]) for i in filled):
            continue
        if len(filled) > 1:
            beside = number(clean(line.cells[at]).rstrip(".)")) if at in filled else None
            parts[-1][1].append(_Row(line.no, "", beside, last))
            last = beside or last
            continue
        words = words_of(line.cells[filled[0]])
        if columns.get(filled[0]) not in NAMES or words is None:
            parts.append((line.no, []))
        elif len(pair_of(words)) > 1:
            parts[-1][1].append(_Row(line.no, "", 0, last))
        else:
            parts[-1][1].append(_Row(line.no, words, None, last))
    return parts
