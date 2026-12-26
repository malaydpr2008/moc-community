"""Spec 076: what a name is, and what only stands beside one.

People write lists by hand: with bullets, numbers and phone numbers around the names. Every import
cleans a name the same way, so the same person is the same name wherever they were read.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta
from typing import Any

from core.files import clean

DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def number(text: Any) -> int | None:
    found = re.fullmatch(r"(\d{1,6})(?:\.0+)?", clean(text).translate(DIGITS))
    return int(found.group(1)) if found else None


_DAY = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%m-%y", "%d/%m/%y", "%d.%m.%y")
_WRITTEN = ("%d %b %Y", "%d %B %Y", "%d %b %y", "%d %B %y", "%b %d %Y", "%B %d %Y")


def day(value: Any) -> date | None:
    """`15-08-1985`, `15/8/85`, `15 Aug 1985`, `15th August, 1985`; the day stands first."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = clean(value).translate(DIGITS).replace(",", " ")
    forms = _DAY
    if re.search(r"[A-Za-z]", text):
        text = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", text, flags=re.IGNORECASE)
        text, forms = " ".join(re.split(r"[\s./-]+", text)), _WRITTEN
    for form in forms:
        try:
            return datetime.strptime(text.strip(), form).date()
        except ValueError:
            continue
    return None


OLDEST = 125


def birth_day(value: Any, today: date) -> date | None:
    """The day somebody was born; None when the cell cannot be one."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        # Excel counts days from 1900. A number as small as 1985 is a year: see `birth_year`.
        found = date(1899, 12, 30) + timedelta(days=int(value)) if 2200 < value < 80000 else None
    else:
        text = clean(value).translate(DIGITS)
        found = day(value) or day(text.split(" ")[0].strip(".,;:"))  # "15-08-1985 00:00"
        if found is not None and found > today and str(found.year) not in text:
            found = found.replace(year=found.year - 100)  # "15/08/60"
    if found is None or found > today or today.year - found.year > OLDEST:
        return None
    return found


def birth_year(value: Any, today: date) -> int | None:
    """`1985`, `08/1985` or `Aug 1985` in a column for dates of birth: only the year is known."""
    if isinstance(value, (date, bool)):
        return None
    text = clean(value).translate(DIGITS)
    found = re.fullmatch(r"(?:(?:\d{1,2}|[A-Za-z]{3,9})[\s./-]+)?((?:19|20)\d{2})", text)
    year = int(found[1]) if found else 0
    return year if today.year - OLDEST <= year <= today.year else None


_ENDS = " \t,;:|/\\-–—_•·*।"
_QUOTES = "\"'“”‘’"


def _mark(letter: str) -> bool:
    """A sign that is no part of a name: a bullet, a dash, a small picture."""
    return unicodedata.category(letter)[0] not in "LNM"


_MOBILE = re.compile(r"(?<!\d)(?:\+?91[\s-]*|0)?[6-9]\d(?:[\s-]?\d){8}(?!\d)")
_LONG = re.compile(r"\+?\d(?:[\s./()-]{0,2}\d){7,14}")
_WRITTEN_DAY = re.compile(
    r"(?<!\d)\d{1,2}(?:st|nd|rd|th)?[\s./-]*(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
    r"[\s.,/-]*(?:19|20)\d{2}(?!\d)",
    re.IGNORECASE,
)
_MAIL = re.compile(r"[^\s@,;()]+@[^\s@,;()]+\.[^\s@,;()]+")
# The word before a number: "Mob. 98250 00001", "मो. नं. 98250 00001".
_BEFORE_IT = re.compile(
    r"(?:\b(?:mobile|mob|phone|ph|tel|contact|whatsapp|dob|born)|मोबाइल|मो|फ़ोन|फोन|जन्म)"
    r"[\s.:-]*(?:(?:no|number|नं|नंबर)[\s.:-]*)?$",
    re.IGNORECASE,
)


def cut_private(text: Any) -> tuple[str, dict[str, str]]:
    """A mobile number, a date of birth or an email address beside a name is not part of it:
    names are for everybody to see. Returns the text without them, and what they were."""
    rest = clean(text)
    found: dict[str, str] = {}
    digits = sum(c.isdigit() for c in rest)
    if "@" not in rest and (digits < 8 and not (digits > 4 and _WRITTEN_DAY.search(rest))):
        return rest, found

    def cut(begin: int, end: int) -> str:
        before = _BEFORE_IT.sub("", rest[:begin])
        return clean(f"{before} {rest[end:]}")

    while match := _MAIL.search(rest):
        found.setdefault("email", match[0])
        rest = cut(*match.span())
    while match := _MOBILE.search(rest.translate(DIGITS)):
        found.setdefault("phone", clean(match[0]))
        rest = cut(*match.span())
    for match in reversed([*_WRITTEN_DAY.finditer(rest)]):
        born = day(match[0])
        if born is not None and born < date.today():
            found["date_of_birth"] = match[0]
            rest = cut(*match.span())
    for match in reversed([*_LONG.finditer(rest.translate(DIGITS))]):
        if day(match[0]) is not None:
            found["date_of_birth"] = match[0]
        elif sum(c.isdigit() for c in match[0]) < 10:
            continue  # "1998-2001" belongs to a name.
        else:
            found.setdefault("phone", clean(match[0]))
        rest = cut(*match.span())
    return rest, found


def tidy_name(text: Any) -> str:
    """A name as it is saved: without the marks that a list leaves at its ends, and never with
    somebody's number in it."""
    name = re.sub(r"[(\[]\s*[)\]]", " ", cut_private(text)[0])
    name = clean(name).strip(_ENDS).strip(_QUOTES)
    while name and _mark(name[0]) and name[0] not in "([":
        name = name[1:]
    while name and _mark(name[-1]) and name[-1] not in ")].+%":
        name = name[:-1]
    if name.endswith("."):
        last = name[:-1].split()[-1:] or [""]
        # "Ram K." and "Jr." keep the point, "Tigers." does not.
        if len(last[0].replace(".", "")) > 3 and "." not in last[0]:
            name = name.rstrip(". ")
    return name


def name_key(text: Any) -> str:
    """Two spellings that differ only in capitals, spaces and marks are one name."""
    value = unicodedata.normalize("NFC", tidy_name(text)).casefold().replace("&", " and ")
    value = re.sub(r"['’`.]", "", value)
    value = re.sub(r"[-–—_/,;:|()\[\]\"“”*]+", " ", value)
    return " ".join(value.split())


def tight(text: Any) -> str:
    return name_key(text).replace(" ", "")


def same_text(one: Any, two: Any) -> bool:
    """`tight` keeps only what can be a name: two mobile numbers or dates would look the same."""
    a, b = tight(one), tight(two)
    return a == b if a or b else clean(one).casefold() == clean(two).casefold()


def devanagari(text: str) -> bool:
    return any("\u0900" <= c <= "\u097f" for c in text)


def two_languages(text: Any) -> tuple[str, str]:
    """`Lions / शेर`: a name in both languages, and "" when it is written in one. A name with a slash
    of its own has it in both: `Rope / Net / रस्सी / जाल`."""
    said = clean(text)
    slashes = [*re.finditer(r"\s*/\s*", said)]
    if len(slashes) % 2:
        middle = slashes[len(slashes) // 2]
        sides = said[: middle.start()], said[middle.end() :]
        # Of each side, the letters of every part: "100 m" has some, "14" has none.
        hindi = [
            {devanagari(part) for part in side.split("/") if any(c.isalpha() for c in part)}
            for side in sides
        ]
        names = tidy_name(sides[0]), tidy_name(sides[1])
        if all(names) and hindi in ([{False}, {True}], [{True}, {False}]):
            return names if True in hindi[1] else (names[1], names[0])
    return said, ""


def _words(pattern: str) -> re.Pattern[str]:
    """The Hindi letters of a pattern, written as `clean` writes those of a name."""
    return re.compile(unicodedata.normalize("NFC", pattern))


_LETTER = r"[a-z\u0904-\u0939\u0958-\u0961][\u093e-\u094d\u0902\u0903]?"
_STAND_IN = _words(
    rf"(?:{_LETTER}|{_LETTER}\s*\d{{1,3}}|\d{{1,3}}|\d{{1,3}}\s*{_LETTER}"
    r"|(?:player|member|name|person|participant|partner|खिलाड़ी|नाम|सदस्य)\s*(?:no\s*)?(?:\d{1,3}|[a-z])?"
    r"|example (?:player|partner|person)(?: \d+)?"
    r"|tbd|tba|to be (?:decided|announced|confirmed)|to come|later|pending"
    r"|not (?:yet )?(?:decided|known|given|available|received|confirmed|yet)"
    r"|no(?: (?:entry|entries|names?|players?|teams?|one|body))?(?: (?:yet|so far|received|given))?"
    r"|nobody|n a|na|nil|none|null|unknown|vacant|bye|x{2,}|abc|xyz"
    r"|तय नहीं|कोई नहीं|कोई (?:नाम|टीम|खिलाड़ी|प्रविष्टि) नहीं|अभी नहीं|बाद में)"
)
_COUNTED = (
    r"(?:players?|members?|entries|entry|names?|teams?|pairs?|participants?|people|persons?"
    r"|खिलाड़ी|खिलाड़ियों|सदस्य|सदस्यों|प्रतिभागी|प्रतिभागियों|प्रविष्टि|प्रविष्टियाँ|प्रविष्टियां|नाम|नामों"
    r"|टीम|टीमें|टीमों|जोड़ी|जोड़ियाँ|जोड़ियां|जोड़ियों|लोग)"
)
_SUM = rf"[\s.:=–—-]*\d{{0,5}}(?:\s*{_COUNTED})?"
_TOTAL = _words(
    rf"(?:(?:grand|sub)[\s-]?)?(?:totals?|count)(?:\s+(?:no\.?|number|of|{_COUNTED}))*{_SUM}"
    rf"|(?:कुल|योग)(?:\s+(?:संख्या|{_COUNTED}|की|के))*{_SUM}|\d{{1,5}}\s*{_COUNTED}"
)
_COUNT_BEHIND = _words(
    rf"\s*(?:[(\[]\s*(?:(?:total|कुल)[\s:=-]*)?\d{{1,4}}\s*{_COUNTED}\s*[)\]]"
    rf"|[-–—:,]\s*(?:(?:total|कुल)[\s:=-]*)?\d{{1,4}}\s*{_COUNTED})$"
)


def is_total(text: Any) -> bool:
    """`Total: 12`, `Grand Total 4 players`, `कुल 12`, `12 players`: a sum below a list."""
    said = clean(text).casefold().strip(_ENDS + "().")
    return bool(said and _TOTAL.fullmatch(said))


def without_count(text: Any) -> str:
    """`Lions (11 players)` → `Lions`"""
    whole = clean(text)
    found = _COUNT_BEHIND.search(whole.casefold())
    return whole[: found.start()] if found and found.start() else whole


def is_stand_in(name: Any) -> bool:
    """A letter, a number or "Player 3" holds a place in a list; it is nobody's name."""
    text = clean(name).casefold().strip(_ENDS + "().")
    if not text or is_total(text):
        return True
    return bool(_STAND_IN.fullmatch(re.sub(r"[/.]", " ", text).strip()))


def letters_lost(text: Any) -> bool:
    """`??? ??`: a list in Hindi that was saved as plain CSV."""
    return bool(re.search(r"\?{2,}", clean(text))) or "\ufffd" in clean(text)
