"""Spec 033: does this look like the same person, written differently?

Never decides that two people are one: it only finds pairs for staff to look at. Exact matching
stays in ``member_import``.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Hashable, Iterable, Iterator
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher
from functools import lru_cache
from typing import Any

_VIRAMA = "\u094d"
_NUKTA = "\u093c"
_LETTERS = {
    **dict(zip("कखगघङचछजझञटठडढण", "k k g g n c c j j n t t d d n".split(), strict=True)),
    **dict(
        zip("तथदधनपफबभमयरलवशषसहळ", "t t d d n p p b b m y r l v s s s h l".split(), strict=True)
    ),
    **dict(zip("अआइईउऊएऐओऔ", "a a i i u u e ai o au".split(), strict=True)),
    **dict(zip("ािीुूृेैोौ", "a i i u u ri e ai o au".split(), strict=True)),
    "ऋ": "ri",
    "ऑ": "o",
    "ॉ": "o",
    "ं": "n",
    "ँ": "n",
    "ः": "",
    _VIRAMA: "",
    _NUKTA: "",
}
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
# Words of respect say nothing about who it is.
_TITLES = frozenset(
    "sri srimti smt kumari ku mr mrs ms dr ji bai bn ben bhn sv late kumr".split()
    + ["srimati", "srimt", "bhai", "miss"]
)


@lru_cache(maxsize=20000)
def fold_word(word: str) -> str:
    """One spelling for ``Aasha``, ``Asha`` and ``आशा``; ``w``/``v``, ``ee``/``i``, ``sh``/``s``."""
    text = "".join(_LETTERS.get(ch, ch) for ch in word.replace("ज्ञ", "गय"))
    text = re.sub(r"[^a-z0-9]", "", text.translate(_DIGITS))
    for old, new in (("x", "ks"), ("w", "v"), ("z", "j"), ("q", "k"), ("f", "p")):
        text = text.replace(old, new)
    text = re.sub(r"(?<=[bcdgjkpst])h|h$", "", text)
    text = text.replace("ee", "i").replace("oo", "u").replace("ou", "u").replace("y", "i")
    text = re.sub(r"m(?=[pb])", "n", text)
    text = text[:1] + text[1:].replace("a", "")
    text = re.sub(r"(.)\1+", r"\1", text)
    # Sureshbhai, Ramilaben and Sureshkumar are Suresh, Ramila and Suresh.
    return re.sub(r"(?<=...)(bi|bn|bin|ben|kumr)$", "", text)


@lru_cache(maxsize=20000)
def fold(text: str) -> tuple[str, ...]:
    raw = unicodedata.normalize("NFD", str(text or "")).lower()
    # Latin accents go; Devanagari signs stay.
    raw = "".join(ch for ch in raw if not (unicodedata.combining(ch) and ch < "\u0900"))
    words = [fold_word(w) for w in re.split(r"[\s.,/()+&'\-]+", raw) if w]
    kept = tuple(w for w in words if w and w not in _TITLES)
    return kept or tuple(w for w in words if w)


def _near(a: str, b: str) -> bool:
    if a == b:
        return True
    if min(len(a), len(b)) < 4:
        return False
    return SequenceMatcher(None, a, b).ratio() >= 0.84


def similar(a: str, b: str) -> bool:
    """The same first name, and nothing in the other words that disagrees."""
    one, two = fold(a), fold(b)
    if not one or not two or not _near(one[0], two[0]):
        return False
    short, long = sorted((one[1:], two[1:]), key=len)
    return all(any(_near(w, other) for other in long) for w in short)


@dataclass(frozen=True)
class Card:
    """What is compared. ``ref`` is whatever the caller uses to find the person again."""

    ref: Hashable
    name: str
    name_hi: str = ""
    father: str = ""
    village: str = ""
    village_hi: str = ""
    phone: str = ""
    gender: str = ""
    born: date | None = None


def card_of(member: Any) -> Card:
    return Card(
        ref=member.id,
        name=member.full_name,
        name_hi=member.full_name_hi or "",
        father=member.father_or_spouse_name or "",
        village=member.village_unit or "",
        village_hi=member.village_unit_hi or "",
        phone=member.phone or "",
        gender=member.gender or "",
        born=member.date_of_birth,
    )


def _any_similar(ones: Iterable[str], twos: Iterable[str]) -> bool:
    others = [t for t in twos if t]
    return any(similar(a, b) for a in ones if a for b in others)


def why_alike(a: Card, b: Card) -> str:
    """``phone``, ``father``, ``village`` or ``name``: why staff should look; ``""`` when not."""
    if not _any_similar((a.name, a.name_hi), (b.name, b.name_hi)):
        return ""
    if a.gender and b.gender and a.gender != b.gender:
        return ""
    if a.born and b.born and a.born != b.born:
        return ""
    if a.phone and a.phone == b.phone:
        return "phone"
    both_fathers = bool(a.father and b.father)
    if both_fathers:
        # Two fathers that differ are two people, unless the phone says otherwise.
        return "father" if similar(a.father, b.father) else ""
    villages_a, villages_b = (a.village, a.village_hi), (b.village, b.village_hi)
    if any(villages_a) and any(villages_b):
        return "village" if _any_similar(villages_a, villages_b) else ""
    return "name"


def _blocks(card: Card) -> set[tuple[str, str]]:
    """Only people who share one of these are compared, so long lists stay fast."""
    keys = {("n", fold(n)[0]) for n in (card.name, card.name_hi) if fold(n)}
    if card.phone:
        keys.add(("p", card.phone))
    if fold(card.father):
        keys.add(("f", " ".join(fold(card.father))))
    return keys


class Lookalikes:
    """People to compare new ones with."""

    def __init__(self, cards: Iterable[Card] = ()) -> None:
        self._by_block: dict[tuple[str, str], list[Card]] = {}
        for card in cards:
            self.add(card)

    def add(self, card: Card) -> None:
        for key in _blocks(card):
            self._by_block.setdefault(key, []).append(card)

    def find(self, card: Card) -> Iterator[tuple[Card, str]]:
        seen: set[Hashable] = {card.ref}
        for key in sorted(_blocks(card)):
            for other in self._by_block.get(key, ()):
                if other.ref in seen:
                    continue
                seen.add(other.ref)
                why = why_alike(card, other)
                if why:
                    yield other, why
