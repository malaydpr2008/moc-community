"""Spec 076: one reader for every file that people bring in.

It goes by what is inside a file, not by its name, and gives lines of cells with the numbers that
people see in the file. What the cells mean is decided by whoever asked: `find_header` and the
others are told which words are columns.

Excel (.xlsx, .xlsm), OpenDocument (.ods), CSV with commas, semicolons or tabs, text, Markdown and
JSON. A new kind of file is one more function here that returns `Sheet`s.
"""

from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
import zipfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any
from xml.etree import ElementTree

from openpyxl.utils import get_column_letter

MAX_BYTES = 2 * 1024 * 1024
MAX_LINES = 20_000
MAX_CELLS = 200
MAX_UNPACKED = 80 * 1024 * 1024
HEADER_WITHIN = 25

Known = Callable[[str], str | None]


class FileError(Exception):
    """The file cannot be read at all. `code` says why, and the page says what to do."""

    def __init__(self, code: str, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.params = params


@dataclass(slots=True)
class Line:
    no: int
    cells: list[Any]


@dataclass
class Sheet:
    name: str
    lines: list[Line] = field(default_factory=list)
    # Lines of a text file: one cell holds the whole line, until `cut` finds a table in it.
    text: bool = False


# --- Cells ------------------------------------------------------------------------------------

_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200e\u200f\u202a\u202b\u202c\u2060\ufeff\u00ad"))
_FORMULA = ("=", "+", "-", "@", "\t", "\r", "\n")


def clean(value: Any) -> str:
    """The text of a cell: no invisible characters, one space between words, no Excel quote."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value.isoformat()
    text = unicodedata.normalize("NFC", str(value)).translate(_INVISIBLE)
    text = " ".join(text.split())
    if len(text) >= 2 and text[0] == "'" and text[1] in _FORMULA:
        text = text[1:]
    return text


def in_lines(value: Any) -> str:
    """A longer text with its lines, such as rules or a note. One empty line in a row is enough."""
    text = re.sub(r"[ \t]*<br\s*/?>[ \t]*", "\n", str(value or ""))
    text = unicodedata.normalize("NFC", text).translate(_INVISIBLE)
    text = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    if len(text) >= 2 and text[0] == "'" and text[1] in _FORMULA:
        text = text[1:]
    return re.sub(r"\n{3,}", "\n\n", text)


def blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not clean(value))


def _tidy(cells: Iterable[Any]) -> list[Any]:
    row = [None if isinstance(c, str) and not c.strip() else c for c in cells]
    while row and row[-1] is None:
        row.pop()
    return row[:MAX_CELLS]


def add_line(sheet: Sheet, no: int, cells: Iterable[Any]) -> None:
    row = _tidy(cells)
    if not row:
        return
    if len(sheet.lines) >= MAX_LINES:
        raise FileError("too_many_lines", limit=MAX_LINES)
    sheet.lines.append(Line(no, row))


# --- Which kind of file -----------------------------------------------------------------------


def read(name: str, content: bytes, one_row: Iterable[str] = ()) -> list[Sheet]:
    """The sheets of a file. A text file is one sheet without a name. ``one_row``: in JSON, lists
    that stay in the row of their person instead of making one row each."""
    if not content or not content.strip():
        raise FileError("empty")
    if len(content) > MAX_BYTES:
        raise FileError("too_big", max_mb=MAX_BYTES // (1024 * 1024))
    if content.startswith(b"PK"):
        return _zipped(content)
    if content.startswith(b"\xd0\xcf\x11\xe0"):
        raise FileError("old_excel")
    if content.startswith(b"%PDF"):
        raise FileError("pdf")
    if (
        content.startswith((b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"RIFF"))
        or content[4:8] == b"ftyp"
    ):
        raise FileError("picture")
    if content.startswith(b"SQLite format 3"):
        raise FileError("file_type")
    return of_text(_decode(content), one_row)


def of_text(text: str, one_row: Iterable[str] = ()) -> list[Sheet]:
    # `[x] Asha One` is a line of a list, and no JSON.
    if re.match(r"\s*(?:\{|\[\s*[\[{\"])", text):
        return _json(text, _ONE_EACH - {*one_row})
    return [from_text(text)]


def from_text(text: str) -> Sheet:
    """Text that was pasted or read from a file, line by line."""
    sheet = Sheet("", text=True)
    for no, line in enumerate(text.splitlines(), 1):
        # The marks around a piece of code: an AI often puts them around its whole answer.
        if not re.fullmatch(r"\s*(?:```|~~~)\s*\w*\s*", line):
            add_line(sheet, no, [line])
    if not sheet.lines:
        raise FileError("empty")
    return sheet


def _decode(content: bytes) -> str:
    for mark, encoding in ((b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):
        if content.startswith(mark):
            try:
                return content.decode(encoding)
            except UnicodeDecodeError as exc:
                raise FileError("unreadable") from exc
    if b"\x00" in content[:400]:
        # UTF-16 without its mark: every second byte of plain letters is empty.
        for encoding in ("utf-16-le", "utf-16-be"):
            try:
                text = content.decode(encoding)
            except UnicodeDecodeError:
                continue
            if "\x00" not in text:
                return text
        raise FileError("file_type")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    text = content.decode("cp1252", errors="replace")
    strange = sum(1 for c in text if c == "\ufffd" or (ord(c) > 126 and not c.isalpha()))
    if strange > max(3, len(text) // 200):
        raise FileError("letters")
    return text


# --- Excel and OpenDocument -------------------------------------------------------------------


def _zipped(content: bytes) -> list[Sheet]:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as pack:
            names = set(pack.namelist())
            if sum(i.file_size for i in pack.infolist()) > MAX_UNPACKED:
                raise FileError("too_big", max_mb=MAX_BYTES // (1024 * 1024))
            if "xl/workbook.xml" in names:
                return _excel(content)
            if "word/document.xml" in names:
                raise FileError("word")
            if "content.xml" in names:
                return _open_document(pack.read("content.xml"))
    except (zipfile.BadZipFile, KeyError, RuntimeError, NotImplementedError) as exc:
        raise FileError("unreadable") from exc
    raise FileError("file_type")


def _excel(content: bytes) -> list[Sheet]:
    from openpyxl import load_workbook

    try:
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001  (any broken workbook is "cannot read")
        raise FileError("unreadable") from exc
    sheets: list[Sheet] = []
    try:
        for page in book.worksheets:
            if getattr(page, "sheet_state", "visible") != "visible":
                continue
            sheet = Sheet(clean(page.title))
            # Some programs write a wrong size into the file, and then only a part would be read.
            page.reset_dimensions()
            for no, cells in enumerate(page.iter_rows(values_only=True), 1):
                add_line(sheet, no, cells)
            sheets.append(sheet)
    except FileError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise FileError("unreadable") from exc
    finally:
        book.close()
    if not any(s.lines for s in sheets):
        raise FileError("empty")
    return sheets


_ODS_TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
_ODS_OFFICE = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
_ODS_TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
_ODS_STYLE = "{urn:oasis:names:tc:opendocument:xmlns:style:1.0}"


def _ods_value(cell: ElementTree.Element) -> Any:
    kind = cell.get(f"{_ODS_OFFICE}value-type")
    if kind == "date":
        raw = (cell.get(f"{_ODS_OFFICE}date-value") or "")[:10]
        try:
            return date.fromisoformat(raw)
        except ValueError:
            return raw
    if kind == "float":
        try:
            number = float(cell.get(f"{_ODS_OFFICE}value") or "")
        except ValueError:
            number = None
        if number is not None:
            return int(number) if number.is_integer() else number
    # Only the text of the cell itself: a note about it has its own text further inside.
    return "\n".join("".join(p.itertext()) for p in cell.findall(f"{_ODS_TEXT}p")) or None


def _open_document(content: bytes) -> list[Sheet]:
    if b"<!DOCTYPE" in content or b"<!ENTITY" in content:
        raise FileError("unreadable")
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as exc:
        raise FileError("unreadable") from exc
    hidden = {
        style.get(f"{_ODS_STYLE}name")
        for style in root.iter(f"{_ODS_STYLE}style")
        for shown in style.iter(f"{_ODS_STYLE}table-properties")
        if shown.get(f"{_ODS_TABLE}display") == "false"
    }
    sheets: list[Sheet] = []
    for table in root.iter(f"{_ODS_TABLE}table"):
        if table.get(f"{_ODS_TABLE}style-name") in hidden:
            continue
        sheet = Sheet(clean(table.get(f"{_ODS_TABLE}name")))
        no = 0
        for row in table.iter(f"{_ODS_TABLE}table-row"):
            again = _times(row.get(f"{_ODS_TABLE}number-rows-repeated"))
            cells: list[Any] = []
            for cell in row:
                if cell.tag not in (f"{_ODS_TABLE}table-cell", f"{_ODS_TABLE}covered-table-cell"):
                    continue
                times = _times(cell.get(f"{_ODS_TABLE}number-columns-repeated"))
                cells.extend([_ods_value(cell)] * min(times, max(0, MAX_CELLS - len(cells))))
            if _tidy(cells):
                for step in range(min(again, MAX_LINES)):
                    add_line(sheet, no + step + 1, cells)
            no += again
        sheets.append(sheet)
    if not sheets:
        raise FileError("file_type")
    if not any(s.lines for s in sheets):
        raise FileError("empty")
    return sheets


def _times(raw: str | None) -> int:
    return int(raw) if raw and raw.isdigit() else 1


# --- JSON -------------------------------------------------------------------------------------


# Lists with these names hold one thing in each place, and not several words about one thing.
GAMES = frozenset(("game", "sport", "activity", "event", "entry"))
_ONE_EACH = GAMES | {"group", "category", "team", "pair", "player", "member", "participant", "name"}


def _json(text: str, each: frozenset[str]) -> list[Sheet]:
    """A list of rows, several lists by name, or things inside each other: `[{"game": …}]`,
    `{"players": [{…}], …}` and `{"games": [{"name": …, "groups": [{…}]}]}`."""
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise FileError("json") from exc
    if isinstance(data, list):
        lists = {"": data}
    elif any(not isinstance(v, (list, dict)) for v in data.values()):
        lists = {"": [data]}  # {"game": "Net", "players": […]}
    else:
        lists = data
    sheets: list[Sheet] = []
    for name, found in lists.items():
        called = _one(name) if _one(name) in _ONE_EACH else ""
        things = [
            t if isinstance(t, dict) else {called or name or "name": t}
            for t in (found if isinstance(found, list) else [found])
        ]
        rows = [
            r for t in things for r in _rows(t, called if any(map(_deep, things)) else "", each)
        ]
        heads = list(dict.fromkeys(k for row in rows for k in row))
        sheet = Sheet(clean(name))
        add_line(sheet, 1, heads)
        for no, row in enumerate(rows, 2):
            add_line(sheet, no, [row.get(h) for h in heads])
        if len(sheet.lines) > 1:
            sheets.append(sheet)
    if not sheets:
        raise FileError("json")
    return sheets


def _one(words: Any) -> str:
    """`groups` → `group`, `categories` → `category`."""
    word = clean(words).replace("_", " ").casefold()
    if word.endswith("ies"):
        return word[:-3] + "y"
    return word[:-1] if word.endswith("s") and not word.endswith("ss") else word


def _deep(thing: Any) -> bool:
    """Something with parts of its own stands in it."""
    parts = thing.values() if isinstance(thing, dict) else thing if isinstance(thing, list) else ()
    return any(isinstance(p, (list, dict)) for p in parts)


def _rows(
    thing: dict[str, Any],
    called: str,
    each: frozenset[str],
    above: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """One row for each of the innermost things, with everything that is said further out."""
    row, inner = dict(above or {}), []
    for key, value in thing.items():
        word = " ".join(str(key).replace("_", " ").split())
        if called:  # The "name" of a team stands in the column "team".
            word = re.sub(r"(?i)^name\b", called, word)
        alone = _one(word) in each
        if isinstance(value, dict) and not _deep(value):
            for more, part in _rows(value, word, each)[0].items():
                own = more == word or (alone and more not in row)  # {"player": {"mobile": …}}
                row[more if own else f"{word} {more}"] = part
        elif isinstance(value, dict):
            inner.append((_one(word), [value]))
        elif isinstance(value, list) and value and (alone or _deep(value)):
            inner.append((_one(word), value))
        else:
            word = f"{called} {word}" if word in (above or {}) and called else word
            row[word] = ", ".join(map(clean, value)) if isinstance(value, list) else value
    rows: list[dict[str, Any]] = []
    for word, values in inner:
        word = {"entry": "player", "pair": "player"}.get(word, word)
        for one in values:
            if isinstance(one, dict):
                rows += _rows(one, word, each, row)
            else:
                several = isinstance(one, list)
                rows.append({**row, word: " & ".join(map(clean, one)) if several else one})
    return rows or [row]


# --- Tables in text ---------------------------------------------------------------------------

_RULE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")


def cut_pipes(text: str) -> list[str]:
    """The parts between the lines `|`; `\\|` is a line that belongs to the text."""
    return [p.replace("\\|", "|") for p in re.split(r"(?<!\\)\|", text)]


def pipes(line: str) -> list[str] | None:
    """The cells of one line of a Markdown table, or None when it is no such line."""
    text = line.strip()
    if not text.startswith("|") and text.count("|") < 1:
        return None
    parts = cut_pipes(text.removeprefix("|").removesuffix("|"))
    if len(parts) < 2 and not text.startswith("|"):
        return None
    return [re.sub(r"\s*<br\s*/?>\s*", "\n", p).strip().strip("*").strip() for p in parts]


def is_rule(line: str) -> bool:
    """`|---|:---:|`, the line below the head of a Markdown table."""
    return "-" in line and bool(_RULE.match(line))


def count_known(cells: Iterable[Any], known: Known) -> int:
    return len({f for c in cells if not blank(c) and (f := known(clean(c)))})


def nameless(head: Line, rows: list[Line]) -> list[str]:
    """Columns with values and no word above them, as people see them in a sheet: "C". One that only
    counts the rows is none of them: nothing is missing without it."""
    out = []
    for index in range(max((len(x.cells) for x in rows), default=0)):
        if index < len(head.cells) and not blank(head.cells[index]):
            continue
        cells = [clean(x.cells[index]) for x in rows if index < len(x.cells)]
        if any(c and not re.fullmatch(r"[\d०-९]{1,4}[.)]?", c) for c in cells):
            out.append(get_column_letter(index + 1))
    return out


def cut_at_marks(sheet: Sheet, known: Known, least: int = 2) -> Sheet | None:
    """The text cut at commas, semicolons or tabs, when its head has ``least`` known columns."""
    raw: list[str] = []
    for line in sheet.lines:
        # Empty lines count: they can stand inside a text in quotes.
        raw += [""] * (line.no - 1 - len(raw))
        raw.append(str(line.cells[0]))
    best, mark = least - 1, ""
    for candidate in ("\t", ";", ","):
        for line in sheet.lines[:HEADER_WITHIN]:
            text = str(line.cells[0])
            if candidate not in text:
                continue
            try:
                cells = next(csv.reader([text], delimiter=candidate), [])
            except csv.Error:
                continue
            score = count_known(cells, known)
            if score > best:
                best, mark = score, candidate
    if not mark:
        return None
    out = Sheet(sheet.name)
    reader = csv.reader(io.StringIO("\n".join(raw)), delimiter=mark)
    began = 0
    try:
        for cells in reader:
            add_line(out, began + 1, cells)
            began = reader.line_num
    except csv.Error as exc:
        raise FileError("unreadable") from exc
    return out


def as_table(sheet: Sheet, known: Known, least: int = 2) -> Sheet:
    """A text whose lines are one table, cut into cells; for pages that read nothing but tables."""
    if not sheet.text:
        return sheet
    table = cut_at_marks(sheet, known, least)
    if table is not None:
        return table
    out = Sheet(sheet.name)
    for line in sheet.lines:
        text = str(line.cells[0])
        if not is_rule(text):
            add_line(out, line.no, pipes(text) or [text])
    return out


def find_header(
    lines: list[Line], known: Known, start: int = 0, enough: Iterable[str] = ()
) -> int | None:
    """Where the head of a table stands: the first line with two known columns. Else a line with
    one of the columns that are ``enough`` beside others nobody knows, or a known word that stands
    alone. Titles above it do no harm."""
    beside: int | None = None
    alone: int | None = None
    for at in range(start, min(len(lines), start + HEADER_WITHIN)):
        cells = [clean(c) for c in lines[at].cells if not blank(c)]
        found = {f for c in cells if (f := known(c))}
        if len(found) >= 2:
            return at
        if found and len(cells) > 1 and beside is None and found & {*enough}:
            beside = at
        if found and len(cells) == 1 and alone is None:
            alone = at
    return alone if beside is None else beside
