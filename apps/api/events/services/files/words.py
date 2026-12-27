"""Spec 076: what the words in a file mean. Every word people use here is listed once.

The first English and Hindi word of each row is the one the site writes itself, as on its pages.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from core.files import clean
from core.filewords import MEN, WOMEN, key
from core.names import DIGITS
from core.names import cut_private as cut_private
from core.names import day as day
from core.names import is_stand_in as is_stand_in
from core.names import is_total as is_total
from core.names import letters_lost as letters_lost
from core.names import name_key as name_key
from core.names import number as number
from core.names import tidy_name as tidy_name
from core.names import tight as tight
from core.names import without_count as without_count
from events.models import ActivityModule, CategoryModule, EventCategory, EventRegistration

Entry = EventCategory.EntryType
Style = ActivityModule.TemplateType
Kind = ActivityModule.Kind
Played = EventCategory.Format

# What people and programs call a sheet when its name says nothing about the list in it.
_ANY_SHEET = frozenset(
    clean("""all and book contacts contents copy cover data details entries entry event export file
    final form guide help hints import index info instructions list lists members name names new
    notes of old options page participant participants people player players public readme responses
    result results rules schedule settings sheet staff summary tab table team teams template the
    total untitled upload अंतिम एंट्री खिलाड़ी टीम टीमें नई नया नाम नियम पत्रक पेज प्रतिभागी लिस्ट लोग
    शीट सदस्य सूचना सूची""").split()
)

ENTRY: dict[str, tuple[str, ...]] = {
    Entry.SOLO: (
        "One person",
        "एक व्यक्ति",
        "single",
        "singles",
        "solo",
        "individual",
        "one player",
        "sgl",
        "एकल",
        "अकेले",
    ),
    Entry.DOUBLES: (
        "Pairs",
        "जोड़ियाँ",
        "pair",
        "double",
        "doubles",
        "dbl",
        "dbls",
        "duet",
        "duo",
        "two players",
        "युगल",
        "जोड़ी",
        "जोड़ियां",
    ),
    Entry.TEAM: (
        "Teams",
        "टीमें",
        "team",
        "team event",
        "squad",
        "group event",
        "टीम",
        "दल",
        "समूह",
    ),
}
FOR: dict[str, tuple[str, ...]] = {
    "": (
        "Anyone",
        "सभी",
        "all",
        "everyone",
        "everybody",
        "anybody",
        "both",
        "mix",
        "mixed",
        "men and women",
        "male and female",
        "unisex",
        "कोई भी",
        "मिश्रित",
        "सभी के लिए",
    ),
    "FEMALE": ("Women and girls", "महिलाएँ और लड़कियाँ", *WOMEN),
    "MALE": ("Men and boys", "पुरुष और लड़के", *MEN),
}
KIND: dict[str, tuple[str, ...]] = {
    Kind.GAME: ("Main game", "मुख्य खेल", "game", "main", "sport", "sports", "खेल", "मुख्य"),
    Kind.FUN: ("Fun game", "मनोरंजक खेल", "fun", "fun games", "मनोरंजक"),
    Kind.CULTURAL: (
        "Cultural event",
        "सांस्कृतिक कार्यक्रम",
        "cultural",
        "culture",
        "stage",
        "programme",
        "सांस्कृतिक",
    ),
    Kind.OTHER: ("Other", "अन्य", "others"),
}
STYLE: dict[str, tuple[str, ...]] = {
    Style.SETS_POINTS: ("Sets and points", "सेट और अंक", "sets", "sets & points", "points in sets"),
    Style.WIN_DRAW_LOSS: (
        "Win / draw / lose",
        "जीत / बराबरी / हार",
        "win, draw, lose",
        "win/draw/lose",
        "win draw loss",
        "win or lose",
        "win / lose",
    ),
    Style.CRICKET_INNINGS: ("Cricket innings", "क्रिकेट पारी", "innings", "overs", "runs"),
    Style.GENERIC_SCORE: (
        "Any score",
        "कोई भी स्कोर",
        "score",
        "points",
        "goals",
        "time",
        "distance",
    ),
    Style.JUDGE_RUBRIC: ("On stage", "मंच पर", "judges", "marks", "judged", "stage"),
    Style.PARTICIPATION: (
        "Taking part only",
        "केवल भागीदारी",
        "participation",
        "no result",
        "no results",
    ),
}
PLAYED: dict[str, tuple[str, ...]] = {
    Played.KNOCKOUT: ("Knockout", "नॉकआउट", "knock out", "knock-out", "elimination", "ko"),
    Played.ROUND_ROBIN: (
        "League: everyone plays everyone",
        "लीग: सब एक-दूसरे से खेलते हैं",
        "league",
        "round robin",
        "round-robin",
        "everyone plays everyone",
        "लीग",
    ),
    Played.GROUPS_KNOCKOUT: (
        "Groups, then knockout",
        "पहले समूह, फिर नॉकआउट",
        "groups then knockout",
        "groups and knockout",
        "groups + knockout",
        "league cum knockout",
        "league then knockout",
        "league, then knockout",
        "pools then knockout",
    ),
    Played.DIRECT_PODIUM: (
        "Race: only 1st, 2nd and 3rd place",
        "दौड़: केवल पहला, दूसरा और तीसरा स्थान",
        "race",
        "heats",
        "direct podium",
        "only winners",
        "1st, 2nd, 3rd",
        "1st 2nd 3rd",
        "दौड़",
    ),
    Played.MANUAL: (
        "No fixed plan",
        "कोई तय तरीका नहीं",
        "none",
        "no plan",
        "manual",
        "friendly",
        "one after the other",
    ),
}
STATUS: dict[str, tuple[str, ...]] = {
    EventRegistration.Status.REGISTERED: ("Digitized", "डिजिटल प्रविष्टि"),
    EventRegistration.Status.CHECKED_IN: ("Checked in", "चेक इन"),
    EventRegistration.Status.WITHDRAWN: ("Withdrawn", "नाम वापस"),
    EventRegistration.Status.DISQUALIFIED: ("Disqualified", "अयोग्य"),
}
YES = ("Yes", "हाँ", "y", "true", "1", "open", "tick", "x", "✓", "✔", "☑", "हां", "खुला", "खुली")
NO = ("No", "नहीं", "n", "false", "0", "closed", "close", "✗", "✘", "नही", "बंद", "-", "–", "—")
ROLE: dict[str, tuple[str, ...]] = {
    "captain": ("Captain", "कप्तान", "c", "cap", "capt", "capt.", "skipper", "team captain", "(c)"),
    "vice_captain": (
        "Vice-captain",
        "उप-कप्तान",
        "vice captain",
        "vc",
        "v c",
        "v.c",
        "v.c.",
        "vice",
        "उपकप्तान",
        "उप कप्तान",
    ),
}
LOOKING = (
    "Looking for a partner",
    "जोड़ीदार चाहिए",
    "looking for partner",
    "partner needed",
    "needs partner",
    "needs a partner",
    "partner wanted",
    "no partner",
    "unpaired",
    "tbd",
    "tba",
    "पार्टनर चाहिए",
)


def _index(table: dict[Any, tuple[str, ...]]) -> dict[str, Any]:
    return {key(word).rstrip("."): value for value, words in table.items() for word in words}


_ENTRY, _FOR, _KIND = _index(ENTRY), _index(FOR), _index(KIND)
_STYLE, _PLAYED, _ROLE = _index(STYLE), _index(PLAYED), _index(ROLE)
_YES = {key(w) for w in YES}
_NO = {key(w) for w in NO}
_LOOKING = {key(w) for w in LOOKING}


def _word(text: Any) -> str:
    return key(clean(text)).replace("’", "'").rstrip(".")


# Alone in the place for who takes part, "Group" is a team. In a name it says nothing: "Group A".
_ALONE = {"group": Entry.TEAM, "groups": Entry.TEAM, "ग्रुप": Entry.TEAM}


def entry_of(text: Any) -> str | None:
    return _ENTRY.get(_word(text)) or _ALONE.get(_word(text))


def kind_of(text: Any) -> str | None:
    return _KIND.get(_word(text))


def style_of(text: Any) -> str | None:
    return _STYLE.get(_word(text))


def played_of(text: Any) -> str | None:
    return _PLAYED.get(_word(text))


def role_of(text: Any) -> str | None:
    return _ROLE.get(_word(text))


def yes_no(text: Any) -> bool | None:
    word = _word(text)
    return True if word in _YES else False if word in _NO else None


def is_looking(text: Any) -> bool:
    return _word(text) in _LOOKING


_NONE = (None, None, None)
_READ = {"play_format": entry_of, "played_as": played_of, "kind": kind_of, "style": style_of}


def says_a_game(sheet: str) -> bool:
    """Whether the name of a sheet can be the name of a game: not `Sheet1` or `Final list 2027`."""
    words = re.split(r"[\s\d_.,()\[\]/|:–-]+", clean(sheet).casefold())
    return any(word and word not in _ANY_SHEET for word in words)


def setting_of(name: str, said: Iterable[Any], facts: Callable[[str], Facts]) -> str:
    """People write "Format", "Type" and "Category" above very different things. What stands there
    decides: `Format: Knockout`, `Format: Singles` and `Type: Cultural` are three settings."""
    words = {clean(v) for v in said if clean(v)}
    if not words or name not in (*_READ, "category", "full_name"):
        return name
    if name == "full_name":
        return _of_people(words, facts)

    def fits(word: str) -> bool:
        if name in _READ and _READ[name](word) is not None:
            return True
        found = facts(word)
        said = found.entry if name == "play_format" else (found.entry, found.gender, found.ages)
        return name in ("play_format", "category") and not found.rest and said not in (None, _NONE)

    if any(map(fits, words)):
        return name
    return next((n for n, read in _READ.items() if n != name and all(map(read, words))), name)


def _of_people(words: set[str], facts: Callable[[str], Facts]) -> str:
    """Below "Participants" and "Players" stand names; or `24`, a count; or `Boys and girls`."""
    if all(number(w) is not None for w in words):
        return ""
    found = [facts(w) for w in words]
    whom = all(not f.rest and (f.gender is not None or f.ages is not None) for f in found)
    return "for_whom" if whom else "full_name"


def said(table: dict[Any, tuple[str, ...]], value: Any, lang: str = "en") -> str:
    """The word the site writes for a value."""
    words = table.get(value)
    return words[1 if lang == "hi" else 0] if words else ""


# --- Who a group is for -----------------------------------------------------------------------


@dataclass(frozen=True)
class Facts:
    """What the words of a group say. None: nothing is said about it."""

    entry: str | None = None
    gender: str | None = None
    ages: tuple[int | None, int | None] | None = None
    # Words nobody here understands: the group then has to be chosen by a person.
    rest: str = ""

    def with_(self, other: Facts) -> Facts:
        return Facts(
            self.entry if self.entry is not None else other.entry,
            self.gender if self.gender is not None else other.gender,
            self.ages if self.ages is not None else other.ages,
            " ".join(p for p in (self.rest, other.rest) if p),
        )


_YEARS = r"(?:\s*(?:yrs?|years?|y|वर्ष|साल))?"
_AGES: tuple[tuple[re.Pattern[str], Any], ...] = (
    # 18 to 40, 18-40 years
    (
        re.compile(
            rf"(?<!\d)(\d{{1,2}}){_YEARS}\s*(?:-|–|to|से)\s*(\d{{1,2}})(?!\d){_YEARS}"
            r"(?!\s*(?:कम|ऊपर))"
        ),
        lambda m: (int(m[1]), int(m[2])),
    ),
    # under 18, U-18, below 18, 18 वर्ष से कम
    (
        re.compile(rf"(?:\bunder|\bbelow|\bless than|\bu)\s*-?\s*(\d{{1,2}})\b{_YEARS}"),
        lambda m: (None, int(m[1]) - 1),
    ),
    (
        re.compile(r"(?<!\d)(\d{1,2})\s*(?:वर्ष|साल)?\s*से\s*(?:कम|नीचे)"),
        lambda m: (None, int(m[1]) - 1),
    ),
    # up to 17, 17 वर्ष तक
    (re.compile(rf"\b(?:up\s?to|till)\s*(\d{{1,2}})\b{_YEARS}"), lambda m: (None, int(m[1]))),
    (re.compile(r"(?<!\d)(\d{1,2})\s*(?:वर्ष|साल)?\s*तक"), lambda m: (None, int(m[1]))),
    # above 45, over 45: 45 itself counts, as in "45+"
    (
        re.compile(rf"\b(?:above|over|from|age)\s*(\d{{1,2}})\b\s*\+?{_YEARS}"),
        lambda m: (int(m[1]), None),
    ),
    (
        re.compile(
            rf"(?<!\d)(\d{{1,2}}){_YEARS}\s*(?:\+|plus\b|and above\b|& above\b|and over\b|above\b"
            r"|(?:से|और)\s*(?:ऊपर|अधिक)|से ज़्यादा)"
        ),
        lambda m: (int(m[1]), None),
    ),
)
# People count other things in the same way: "Class 1 to 5" is no age.
_COUNTED = re.compile(
    r"(?<![^\s/,&+(-])(?:class|classes|std|standard|grade|round|day|part|level|batch|sem|semester"
    r"|कक्षा|क्लास|राउंड|दिन|भाग)(?![^\s\d./,&+)-])"
)
_SAYS_AGE = re.compile(r"\b(?:age|ages|aged|years?|yrs?)\b|आयु|उम्र|वर्ष|साल")
# "Open" says that nobody is left out; it says nothing about singles or pairs.
_FREE = {"open", "all ages", "any age", "सभी आयु", "खुला"}
_FILL = {
    "and", "or", "the", "of", "for", "only", "group", "category", "event", "years", "year", "yrs",
    "age", "ages", "aged", "section", "और", "के", "लिए", "की", "का", "वर्ग", "आयु", "वर्ष", "साल",
}  # fmt: skip


def _phrases() -> list[tuple[str, str, Any]]:
    out: list[tuple[str, str, Any]] = []
    out += [(word, "entry", value) for word, value in _ENTRY.items()]
    out += [(word, "gender", value) for word, value in _FOR.items()]
    out += [(word, "ages", (None, None)) for word in _FREE]
    return out


_PHRASES = _phrases()


def block_phrases(blocks: Iterable[CategoryModule]) -> list[tuple[str, str, Any]]:
    """The names the samaj gave its building blocks say the same as the plain words."""
    out: list[tuple[str, str, Any]] = []
    for b in blocks:
        names = {b.name, b.name_hi, b.slug.replace("-", " ")}
        if b.dimension == CategoryModule.Dimension.FORMAT and b.entry_type:
            out += [(key(n), "entry", b.entry_type) for n in names if n]
        elif b.dimension == CategoryModule.Dimension.GROUP:
            names |= {b.youth_name, b.youth_name_hi, b.doubles_name, b.doubles_name_hi}
            out += [(key(n), "gender", b.gender or "") for n in names if n]
        elif b.dimension == CategoryModule.Dimension.AGE_TIER:
            out += [(key(n), "ages", (b.age_min, b.age_max)) for n in names if n]
    return out


def facts_of(text: Any, extra: Iterable[tuple[str, str, Any]] = ()) -> Facts:
    """`Women Under 18 Singles` → one person, women, up to 17."""
    rest = f" {key(clean(text)).translate(DIGITS).replace('’', chr(39))} "
    found: dict[str, Any] = {}

    def take(phrases: Iterable[tuple[str, str, Any]]) -> None:
        nonlocal rest
        for word, what, value in sorted(phrases, key=lambda p: -len(p[0])):
            if len(word) < 2 and rest.strip() != word:
                continue
            spot = re.compile(rf"(?<![^\s/,&+-]){re.escape(word)}(?![^\s/,&+-])")
            if spot.search(rest):
                rest = spot.sub(" ", rest)
                if what == "gender" and found.get("gender") not in (None, value):
                    found["gender"] = ""  # "men and women"
                else:
                    found.setdefault(what, value)

    take(extra)
    counted = _COUNTED.search(rest) and not _SAYS_AGE.search(rest)
    for pattern, ages in () if counted else _AGES:
        match = pattern.search(rest)
        if match and "ages" not in found:
            found["ages"] = ages(match)
            rest = rest[: match.start()] + " " + rest[match.end() :]
    take(_PHRASES)
    left = [w for w in re.split(r"[\s/,&+–—-]+", rest) if w and w not in _FILL]
    return Facts(found.get("entry"), found.get("gender"), found.get("ages"), " ".join(left))
