"""Spec 076: a list becomes a file: Excel, CSV, or text with headings.

The names of the columns are the first words of ``core.filewords``, so every file that leaves the
site can be read by it again.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from itertools import groupby
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from core.files import FileError, clean, in_lines
from core.filewords import label
from core.names import two_languages
from events.models import Festival
from events.services.excel_io import _safe_excel_cell, _style_header
from events.services.files import words
from events.services.files.cells import cut_person_number
from events.services.files.finding import known_elsewhere
from events.services.files.reading import Known, read_text
from events.services.files.takeout import GENDER, OF_A_GAME, OF_A_GROUP, RULES, Row, Table, games

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CONTENT_TYPES = {
    "xlsx": XLSX,
    "csv": "text/csv; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
}
SHEETS = {"entries": ("Entries", "प्रविष्टियाँ"), "games": ("Games", "खेल")}
WIDTHS = {
    "activity": 22,
    "activity_hi": 22,
    "group": 26,
    "group_hi": 26,
    "team": 26,
    "team_hi": 26,
    "full_name": 28,
    "full_name_hi": 28,
    "partner": 28,
    "kind": 18,
    "style": 22,
    "play_format": 16,
    "for_whom": 20,
    "played_as": 34,
    "playing": 18,
    "village_unit": 20,
    "village_unit_hi": 20,
    "date_of_birth": 14,
    "father_or_spouse_name": 28,
    "phone": 16,
    "email": 28,
    "notes": 30,
    "performance_title": 28,
    "rules": 60,
    "rules_hi": 60,
}
# What a person types into the empty sheet.
EMPTY = (
    "activity",
    "group",
    "team",
    "full_name",
    "full_name_hi",
    "role",
    "partner",
    "village_unit",
    "phone",
    "gender",
    "age",
    "father_or_spouse_name",
    "notes",
)
ROWS_TO_FILL = 2000


def _sheet_name(what: str, lang: str) -> str:
    return SHEETS[what][1 if lang == "hi" else 0]


# --- Excel ----------------------------------------------------------------------------------------


def excel(table: Table, lang: str = "en", *, choices: dict[str, list[str]] | None = None) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = _sheet_name(table.what, lang)
    sheet.append([label(f, lang) for f in table.fields])
    for row in table.rows:
        sheet.append([_cell(row.get(f)) for f in table.fields])
    _style_header(sheet, [WIDTHS.get(f, 13) for f in table.fields])
    for at, name in enumerate(table.fields, 1):
        letter = get_column_letter(at)
        if name in ("date_of_birth", "last_date"):
            _format(sheet, letter, "DD-MM-YYYY")
        elif name in ("phone", "person_number"):
            _format(sheet, letter, "@")
        elif name in RULES:
            for cell in sheet[letter][1:]:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
    offered = {**_settings(lang), **(choices or {})}
    offered = {name: some for name, some in offered.items() if some and name in table.fields}
    if offered:
        _dropdowns(book, sheet, table.fields, offered)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _cell(value: Any) -> Any:
    return None if value in (None, "") else _safe_excel_cell(value)


def _format(sheet: Any, letter: str, number_format: str) -> None:
    sheet.column_dimensions[letter].number_format = number_format
    for cell in sheet[letter][1:]:
        cell.number_format = number_format


def _dropdowns(
    book: Workbook, sheet: Any, fields: tuple[str, ...], choices: dict[str, list[str]]
) -> None:
    """The words to choose from stand in a hidden sheet, which the reader leaves out."""
    lists = book.create_sheet("Lists")
    lists.sheet_state = "hidden"
    for at, (name, values) in enumerate(choices.items(), 1):
        letter = get_column_letter(at)
        for row, value in enumerate(values, 1):
            lists.cell(row, at, _safe_excel_cell(value))
        rule = DataValidation(
            type="list",
            formula1=f"Lists!${letter}$1:${letter}${len(values)}",
            allow_blank=True,
            showErrorMessage=False,  # Another word is allowed: the page asks what it means.
        )
        column = get_column_letter(fields.index(name) + 1)
        rule.add(f"{column}2:{column}{ROWS_TO_FILL}")
        sheet.add_data_validation(rule)


def _settings(lang: str) -> dict[str, list[str]]:
    """The words for the settings of a game and a group."""
    at = 1 if lang == "hi" else 0
    return {
        "kind": [w[at] for w in words.KIND.values()],
        "style": [w[at] for w in words.STYLE.values()],
        "play_format": [w[at] for w in words.ENTRY.values()],
        "for_whom": [w[at] for w in words.FOR.values()],
        "played_as": [w[at] for w in words.PLAYED.values()],
        "open": [words.YES[at], words.NO[at]],
    }


def words_to_choose(festival: Festival, lang: str) -> dict[str, list[str]]:
    """The games and groups of the event, and the words about a person."""
    at = 1 if lang == "hi" else 0
    rows = games(festival, lang=lang).rows
    return {
        "activity": list(dict.fromkeys(r["activity"] for r in rows)),
        "group": list(dict.fromkeys(r["group"] for r in rows if r.get("group"))),
        "role": [w[at] for w in words.ROLE.values()],
        "gender": [w[at] for w in GENDER.values()],
    }


def empty_sheet(festival: Festival, lang: str = "en") -> bytes:
    """The columns for people and teams, with the event's own games and groups to choose from."""
    return excel(Table("entries", EMPTY), lang, choices=words_to_choose(festival, lang))


# --- CSV ------------------------------------------------------------------------------------------


def comma_text(table: Table, lang: str = "en") -> bytes:
    """With the mark that lets Excel show Hindi letters."""
    out = io.StringIO()
    write = csv.writer(out, lineterminator="\r\n").writerow
    write([label(f, lang) for f in table.fields])
    for row in table.rows:
        write([_plain(row.get(f)) for f in table.fields])
    return out.getvalue().encode("utf-8-sig")


def _plain(value: Any) -> Any:
    if value is None:
        return ""
    return value.isoformat() if isinstance(value, date) else _safe_excel_cell(value)


# --- Text with headings ---------------------------------------------------------------------------


@dataclass
class _Head:
    """A heading, and the place it has to be read as: its game, group and team."""

    marks: str
    kind: str
    text: str
    place: tuple[str, ...]
    says_kind: bool = False

    def __str__(self) -> str:
        return " ".join([self.marks, *([f"{self.kind}:"] if self.says_kind else []), self.text])


def headed_text(table: Table, festival: Festival, lang: str = "en") -> bytes:
    lines: list[str | _Head]
    lines = [f"{'आयोजन' if lang == 'hi' else 'Event'}: {clean(festival.display_title)}"]
    write = _games_in_words if table.what == "games" else _entries_in_words
    if table.what == "entries" and "phone" not in table.fields:
        _number_namesakes(table.rows)
    for _, rows in groupby(table.rows, key=lambda r: (r["activity"], r.get("activity_hi"))):
        lines += write(list(rows), table.fields, lang)
    _make_clear([x for x in lines if isinstance(x, _Head)], known_elsewhere(festival))
    return ("\n".join(map(str, lines)) + "\n").encode()


def _make_clear(heads: list[_Head], readers: list[Known]) -> None:
    """A group can have the name of a game, and a game that of a group. So the headings are read
    once before they go out, and one that would be taken for something else says what it is:
    `## Group: Rope pull`."""
    unclear = heads
    while unclear:
        text = "\n".join(map(str, heads))
        read = [_places(text, reader) for reader in readers]
        # Below a heading that is taken for something else nothing is right: that one comes first.
        unclear, waits = [], [False] * 3
        for no, head in enumerate(heads, 1):
            level = len(head.marks) - 1
            wrong = any(places.get(no) != head.place for places in read) and not head.says_kind
            if wrong and not any(waits[:level]):
                unclear.append(head)
            waits[level:] = [wrong, False, False][: 3 - level]
        for head in unclear:
            head.says_kind = True


def _places(text: str, reader: Known) -> dict[int, tuple[str, ...]]:
    """Where each line stands for this reader."""
    try:
        items = read_text(text, reader).items
    except FileError:
        return {}
    return {i.no: tuple(map(words.tight, (i.game, i.group, i.team))) for i in items}


def _number_namesakes(rows: list[Row]) -> None:
    """Two people of one name can be told apart only by their numbers."""
    both = ("full_name", "full_name_hi")
    keys = [{words.name_key(row.get(n)) for n in both} - {""} for row in rows]
    who: dict[str, set[str]] = {}
    for row, names in zip(rows, keys, strict=True):
        for name in names:
            who.setdefault(name, set()).add(row.get("person_number") or "")
    for row, names in zip(rows, keys, strict=True):
        row["numbered"] = any(len(who[name]) > 1 for name in names)


def _both(row: Row, name: str, lang: str) -> tuple[str, list[str]]:
    """`Name / नाम`. When the reader could not tell the two apart again, the second one stands on
    its own: `Game (Hindi): …`."""
    first, second = clean(row.get(name)), clean(row.get(f"{name}_hi"))
    if not first or not second or first == second:
        return first or second, []
    both = f"{first} / {second}"
    again = [words.name_key(text) for text in two_languages(both)]
    if again == [words.name_key(first), words.name_key(second)]:
        return both, []
    return first, _said(row, (f"{name}_hi",), lang)


def _heading(name: str, row: Row, lang: str) -> list[str | _Head]:
    text, more = _both(row, name, lang)
    names = ("activity", "group", "team")
    level = names.index(name)
    place = [words.tight(row.get(n) or row.get(f"{n}_hi")) for n in names[: level + 1]]
    place += [""] * (2 - level)
    return ["", _Head("#" * (level + 1), label(name, lang), text, tuple(place)), *more]


def _said(row: Row, names: Iterable[str], lang: str) -> list[str]:
    out = []
    for name in names:
        value = row.get(name)
        if value in (None, ""):
            continue
        text = value.isoformat() if isinstance(value, date) else in_lines(value)
        text = "<br>".join(clean(part) for part in text.splitlines())
        out.append(f"{label(name, lang)}: {text}".replace("|", "\\|"))
    return out


def _games_in_words(rows: list[Row], fields: tuple[str, ...], lang: str) -> list[str | _Head]:
    game = rows[0]
    lines = [*_heading("activity", game, lang), *_said(game, (*OF_A_GAME[2:], *RULES), lang)]
    for row in rows:
        if row.get("group"):
            lines += [*_heading("group", row, lang), *_said(row, OF_A_GROUP[2:], lang)]
    return lines


def _entries_in_words(rows: list[Row], fields: tuple[str, ...], lang: str) -> list[str | _Head]:
    lines = _heading("activity", rows[0], lang)
    staff = "phone" in fields
    details = [f for f in fields if f in _BEHIND] if staff else []
    for _, group in groupby(rows, key=lambda r: (r["group"], r.get("group_hi"))):
        people = list(group)
        lines += _heading("group", people[0], lang)
        for _, some in groupby(people, key=lambda r: r["entry"]):
            entry = list(some)
            if entry[0].get("team"):
                lines += _heading("team", entry[0], lang)
            if len(entry) == 2 and entry[0].get("partner") and not staff:
                both = [_person(p, lang) for p in entry]
                if not any(more for _, more in both):
                    lines.append("- " + " & ".join(name for name, _ in both))
                    continue
            for row in entry:
                if not row.get("full_name"):
                    lines += _said(row, ("status", "notes", "performance_title"), lang)
                    continue
                name, more = _person(row, lang)
                if row.get("partner"):
                    more += _said(row, ("partner",), lang)
                lines.append(" | ".join([f"- {name}", *more, *_said(row, details, lang)]))
    return lines


_BEHIND = (
    "person_number",
    "status",
    "gender",
    "age",
    "date_of_birth",
    "father_or_spouse_name",
    "phone",
    "district",
    "email",
    "notes",
    "performance_title",
    "wished_partner",
)


def _person(row: Row, lang: str) -> tuple[str, list[str]]:
    """The name with role and village in brackets, and what does not fit into brackets."""
    text, more = _both(row, "full_name", lang)
    role, village = clean(row.get("role")), clean(row.get("village_unit"))
    if row.get("numbered") and row.get("person_number"):
        text += f" ({row['person_number']})"
    if words.role_of(role):
        text += f" ({role})"
    elif role:
        more += _said(row, ("role",), lang)
    if village and _fits_brackets(village):
        text += f" ({village})"
    elif village:
        more += _said(row, ("village_unit",), lang)
    if row.get("village_unit_hi") and "village_unit_hi" in row:
        more += _said(row, ("village_unit_hi",), lang)
    return text, more


def _fits_brackets(village: str) -> bool:
    odd = re.search(r"[()\[\]|]|^[\d०-९\s]+", village) or cut_person_number(village)[1]
    return not odd and not words.role_of(village)
