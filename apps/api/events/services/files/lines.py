"""Spec 076: the lines of a list, as chats and documents write them, and what stands around them."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Collection, Iterator
from itertools import takewhile

from core.files import clean, in_lines
from core.filewords import header_field
from core.names import cut_private
from events.services.files.cells import SAID, may_be_a_name, village_in
from events.services.files.fields import KIND_OF, NAMES, PERSONAL, PLACE
from events.services.files.words import entry_of, role_of, tight

Texts = list[tuple[int, str]]  # the number of the line, and the line

HEAD = re.compile(r"^\s{0,3}(#{1,6})\s+(.*\S)\s*#*\s*$")
ITEM = re.compile(r"^(\s*)(?:[-*•▪◦●‣·–—]|\(?[\d०-९]{1,3}(?:[.)\]:]|\s?[-–]))\s+(\S.*)$")
_COUNT = re.compile(r"^\s*\(?([\d०-९]{1,3})")
_KEYCAP = re.compile(r"([0-9])\ufe0f?\u20e3")
BOX = re.compile(r"^\[[ xX✓]?\]\s*")
# "Event" above a column is a game; in a letter it is the day itself.
EVENT = re.compile(
    r"^[*_\s]*(?:event|event name|name of (?:the )?event|date|event date|venue|place|आयोजन"
    r"|आयोजन का नाम|दिनांक|स्थान)\s*[:：]",
    re.IGNORECASE,
)
# What people write behind a name in the same line.
_ABOUT_SOMEBODY = {*PERSONAL, "village_unit", "partner", "status", "notes", "performance_title"}
# What does not belong to the line above it, when it begins `Word: value`.
_NOT_ABOUT_IT = {*KIND_OF, "captain", "vice_captain", *NAMES}
LED = -1  # "Captain: …" stands below a line: how far in that is does not matter
ALL_PLAYERS = {
    tight(w)
    for w in (
        "players", "player list", "list of players", "list", "names", "name list", "squad",
        "team members", "members", "participants", "entries", "खिलाड़ी", "खिलाड़ियों के नाम",
        "खिलाड़ियों की सूची", "नाम", "सूची", "सदस्य", "प्रतिभागी",
    )
}  # fmt: skip
SOME_PLAYERS = {
    tight(w)
    for w in (
        "playing", "playing 11", "playing xi", "playing eleven", "main players", "main team",
        "substitute", "substitutes", "subs", "reserve", "reserves", "reserve players", "extra",
        "extras", "extra players", "standby", "stand by", "backup", "other players",
        "अतिरिक्त", "अतिरिक्त खिलाड़ी", "रिज़र्व", "रिजर्व", "मुख्य खिलाड़ी", "अन्य खिलाड़ी",
    )
}  # fmt: skip


# Above a list of games, and no game itself.
ALL_GAMES = {
    tight(w)
    for w in (
        "game", "games", "game list", "games list", "list of games", "names of games", "all games",
        "sport", "sports", "sports list", "list of sports", "events", "event list", "events list",
        "list of events", "activities", "list of activities", "competitions",
        "list of competitions", "खेल", "खेल सूची", "खेलों की सूची", "खेलों के नाम", "कार्यक्रम",
        "कार्यक्रमों की सूची", "प्रतियोगिताएँ", "प्रतियोगिताएं", "गतिविधियाँ", "गतिविधियां",
    )
}  # fmt: skip
PLAIN = -1  # how far in a line without a mark stands: less than every line that has one
_GROUPS_BEHIND = re.compile(r"^([^:：(]+?)\s*(?:[:：]\s*|\s[-–—]\s+|\()\s*([^()]+?)\s*\)?$")
_TWO_WAYS = re.compile(r"\s*[/&+]\s*|\s+(?:and|और|व)\s+", re.IGNORECASE)


def groups_behind(text: str) -> tuple[str, list[str]]:
    """`Rope pull: Men, Women` → the first words, and the parts behind them.
    `Men singles & doubles` are two."""
    found = _GROUPS_BEHIND.match(text)
    if not found:
        return "", []
    out: list[str] = []
    for part in (clean(p) for p in re.split(r"[,;،]", found[2])):
        two = [clean(p) for p in _TWO_WAYS.split(part)]
        first = two[0].split()
        if len(two) == 2 and first and entry_of(first[-1]) and entry_of(two[1]):
            out += [two[0], " ".join([*first[:-1], two[1]])]
        elif part:
            out.append(part)
    return clean(found[1]), out


def plain_marks(raw: str) -> str:
    """The small pictures that chats put around their lines: `🏏 *Lions* 🏏`, `1️⃣ Asha One`."""
    text = _KEYCAP.sub(r"\1", raw.replace("🔟", "10"))
    if text != raw:
        text = re.sub(r"^(\s*\d{1,3})\s*(?=[^\d\s.)])", r"\1. ", text)
    if all(unicodedata.category(c) != "So" for c in text):
        return text
    begin, end = 0, len(text)
    while begin < end and (text[begin].isspace() or _picture(text[begin])):
        begin += 1
    while end > begin and (text[end - 1].isspace() or _picture(text[end - 1])):
        end -= 1
    return text[begin:end]


def _picture(letter: str) -> bool:
    return unicodedata.category(letter) in ("So", "Sk") or letter in "\u200d\ufe0f\u20e3"


_WORD_FIRST = re.compile(r"^([^-–—:]{1,20}?)\s*[-–—]\s+(\S.*)$")
_VILLAGE = {tight(w) for w in ("village", "village name", "gaon", "गाँव", "गांव", "ग्राम")}


def says(text: str) -> tuple[str, str] | None:
    """`Village: Example` → the field and its value. `Captain - Asha One` and `Village - Example`
    say it as well."""
    found = SAID.match(clean(text).strip("*_ "))
    if not found:
        found = _WORD_FIRST.match(clean(text).strip("*_ "))
        word = clean(found[1]) if found else ""
        if tight(word) not in _VILLAGE and (role_of(word) is None or len(word) < 3):
            return None
    name = header_field(found[1].strip("*_ "))
    if not name:
        return None
    value = clean(found[2]).strip("*_ ").replace("\\|", "|")
    return name, in_lines(value) if name in ("notes", "rules", "rules_hi") else value


def _after(texts: Texts, i: int) -> Iterator[str]:
    return (texts[at][1] for at in range(i + 1, len(texts)))


def nearest(texts: Texts, i: int) -> str:
    """The next line that is not empty."""
    return next((raw for raw in _after(texts, i) if raw.strip()), "")


def _below(texts: Texts, i: int) -> Iterator[str]:
    """The lines below this one, without what is only said about it: `Contact: …`, `Coach: …`."""
    for raw in _after(texts, i):
        said = None if HEAD.match(raw) or ITEM.match(raw) else SAID.match(clean(raw))
        if raw.strip() and not (said and header_field(said[1].strip("*_ ")) not in _NOT_ABOUT_IT):
            yield raw


def next_item_depth(texts: Texts, i: int, *, first: bool = False) -> int | None:
    """How far in the next line's item stands; None when the next line is no item. ``first``: any
    line that can be a player counts, and `Captain: …` says that a team stands above it."""
    if not first:
        item = ITEM.match(nearest(texts, i))
        return len(item[1].expandtabs(4)) if item else None
    for raw in _below(texts, i):
        item = ITEM.match(raw)
        if item:
            return len(item[1].expandtabs(4))
        said = says(raw)
        if (said and said[0] in ("captain", "vice_captain")) or _begins_players(raw):
            return LED
        return None if said or HEAD.match(raw) else 0
    below = nearest(texts, i)
    return 0 if below and not says(below) else None  # `Lions: Asha, Bina, Chaya`


def marks_begin(texts: Texts, i: int) -> bool:
    """`- Asha One` stands right below, and this line has no mark of its own."""
    item = ITEM.match(next(_below(texts, i), ""))
    return bool(item) and not re.match(r"\s*\(?[\d०-९]", next(_below(texts, i), ""))


def details_below(texts: Texts, i: int) -> bool:
    """`  - Mobile: …` stands below the item, and nothing else."""
    item = ITEM.match(nearest(texts, i))
    said = says(item[2]) if item else None
    return bool(said) and said[0] not in (*PLACE, *NAMES, "captain", "vice_captain")


def _begins_players(raw: str) -> bool:
    """`Playing:`, `Players:` or `Captain:` alone in a line."""
    words = clean(raw).strip("*_ ").rstrip(":").strip()
    return tight(words) in ALL_PLAYERS | SOME_PLAYERS or (
        len(words) > 2 and role_of(words) is not None
    )


def _about_each(block: list[str], villages: Collection[str]) -> tuple[bool, set[str]]:
    """`Phone: …` stands below most of the names here, so it belongs to the person above it. And
    what is said before the first name: that is about nobody above."""
    said = [_said(raw, villages) for raw in block]
    others = [clean(raw) for s, raw in zip(said, block, strict=True) if not s]
    names = sum(map(may_be_a_name, others))
    many = max(Counter(s for s in said if s).values(), default=0)
    first = {s for s in takewhile(lambda s: s and s not in NAMES, said) if s}
    return names > 0 and many * 2 > names, first


def with_strokes(text: str) -> str:
    """`Asha One, Village: Example, Age: 34` → `Asha One | Village: Example | Age: 34`. A line that
    has strokes stays as it is."""
    if "|" in text:
        return text
    out, begin = "", 0
    for colon in re.finditer(r"[:：]", text):
        words = [*re.finditer(r"[^\s,;()|]+", text[begin : colon.start()])]
        for word in words[-3:]:
            at = begin + word.start()
            name = header_field(text[at : colon.start()])
            if name is None:
                continue
            if at and name in _ABOUT_SOMEBODY:
                before = text[begin:at].rstrip(" ,;|-–—")
                if before.endswith("(") and ")" in text[colon.end() :]:
                    text = text[: colon.end()] + text[colon.end() :].replace(")", " ", 1)
                out += before.rstrip("( ") + " | "
                begin = at
            break
    return out + text[begin:]


def alone(raw: str, villages: Collection[str]) -> tuple[str, str] | None:
    """The village or the mobile number of somebody, with nothing else in the line."""
    if village := village_in(raw, villages):
        return "village_unit", village
    rest, private = cut_private(clean(raw).strip("*_ "))
    if len(private) != 1 or rest.strip(" .,:;+-–—/|()"):
        return None
    return next(iter(private.items()))


def _said(raw: str, villages: Collection[str]) -> str:
    said = says(raw) or alone(raw, villages)
    return said[0] if said else ""


def _between(texts: Texts) -> set[int]:
    """The lines without a mark between `4. …` and `5. …`, where nobody is missing. Not where most
    of the numbers have one: then it is said about the person above it."""
    found: set[int] = set()
    many, lines, now = 0, [], []  # people counted in one go, the lines between them, the last ones
    before = 0
    for i, (_, raw) in enumerate([*texts, (0, "# The end")]):
        if raw.strip() and not HEAD.match(raw) and not ITEM.match(raw):
            now.append(i)
        elif raw.strip():
            count = _COUNT.match(raw)
            number = int(count[1]) if count else 0
            if before and number == before + 1 and len(now) < 2:
                many, lines = many + 1, lines + now
            else:
                found.update(lines if 2 * len(lines) < many else ())
                many, lines = 1, []
            before, now = number, []
    return found


class Blocks:
    """The lines of a list in blocks: an empty line or a heading begins a new one. What a whole
    block says is found out once, however many of its lines ask for it."""

    def __init__(self, texts: Texts, villages: Collection[str] = ()) -> None:
        self._of: list[int] = []
        blocks: list[list[str]] = []
        for i, (no, raw) in enumerate(texts):
            if i == 0 or no - texts[i - 1][0] > 1 or HEAD.match(raw):
                blocks.append([])
            if raw.strip() and not HEAD.match(raw):
                blocks[-1].append(raw)
            self._of.append(len(blocks) - 1)
        self._about_each = [_about_each(b, villages) for b in blocks]
        self._plain = [
            [clean(x) for x in b if not ITEM.match(x) and not SAID.match(clean(x))] for b in blocks
        ]
        self.several = sum(1 for b in self._plain if len(b) > 1) > 1
        self.between = _between(texts)

    def plain(self, i: int) -> list[str]:
        """The lines around this one that have no mark and no `Word: value`."""
        return self._plain[self._of[i]]

    def below(self, i: int, what: str, *, name: int | None = None) -> bool:
        """Whether ``what`` in this line is said about the person above it. ``name``: the line
        with `Name: …` that this person stands in."""
        each, first = self._about_each[self._of[i]]
        with_name = name is not None and self._of[name] == self._of[i]
        return (each or with_name) and what not in first


def a_heading_follows(texts: Texts, i: int) -> bool:
    """`Rope pull`, below it `Lions`, and below that `1. Asha One`: the first line names a game."""
    at = next((n for n in range(i + 1, len(texts)) if texts[n][1].strip()), None)
    if at is None or any(m.match(texts[at][1]) for m in (HEAD, ITEM)) or says(texts[at][1]):
        return False
    return a_count_begins(texts, at) or marks_begin(texts, at)


def a_count_begins(texts: Texts, i: int) -> bool:
    """`1. Asha One` stands right below: this line names what the numbers count."""
    below = next(_below(texts, i), "")
    return bool(re.match(r"^\s*\(?[1१]\s*[.)\]:-]\s*\D", below))
