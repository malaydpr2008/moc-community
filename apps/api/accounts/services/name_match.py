"""Spec 033: does this look like the same person, written differently?

Finds pairs for staff to look at. Only ``surely_same`` is strong enough to act on without staff,
and only through ``auto_approval`` or an import (ADR 0008). Exact matching stays in
``member_import``.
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
    email: str = ""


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
        email=(member.email or "").strip().casefold(),
    )


def _any_similar(ones: Iterable[str], twos: Iterable[str]) -> bool:
    others = [t for t in twos if t]
    return any(similar(a, b) for a in ones if a for b in others)


def _maybe_twins(a: Card, b: Card) -> bool:
    """Another first name, but one birth date and one phone or father: staff know which it is."""
    if a.born is None or a.born != b.born:
        return False
    if a.gender and b.gender and a.gender != b.gender:
        return False
    if a.father and b.father:
        return similar(a.father, b.father)
    return bool(a.phone) and a.phone == b.phone


def why_alike(a: Card, b: Card) -> str:
    """Why staff should look: ``phone``, ``father``, ``village``, ``name`` or ``twins``.

    ``""`` when there is nothing to look at.
    """
    if not _any_similar((a.name, a.name_hi), (b.name, b.name_hi)):
        return "twins" if _maybe_twins(a, b) else ""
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


def _plain(name: str) -> str:
    return " ".join(unicodedata.normalize("NFC", name or "").casefold().split())


def _surely_same_name(a: Card, b: Card) -> bool:
    """Stricter than ``similar``: twins are often Manish and Manisha, or Kamal and Kamla.

    A different spelling counts only when both genders are known, and so are the same.
    """
    ones = [n for n in (a.name, a.name_hi) if n]
    twos = [n for n in (b.name, b.name_hi) if n]
    if any(_plain(x) == _plain(y) for x in ones for y in twos):
        return True
    return bool(a.gender and b.gender) and any(
        fold(x)[:1] == fold(y)[:1] and similar(x, y) for x in ones for y in twos
    )


def surely_same(a: Card, b: Card, *, by_contact: bool = False) -> bool:
    """ADR 0008: the birth date and the name agree, and so do enough other details.

    Enough is the phone, the email, or both the father's name and the village. Whatever is filled
    in on both cards must not disagree. ``by_contact`` leaves out father and village, which every
    neighbor knows.
    """
    if a.born is None or a.born != b.born or not _surely_same_name(a, b):
        return False

    def agree(one: bool, two: bool, same: bool) -> bool | None:
        return same if one and two else None

    phone = agree(bool(a.phone), bool(b.phone), a.phone == b.phone)
    email = agree(bool(a.email), bool(b.email), a.email == b.email)
    father = agree(bool(a.father), bool(b.father), similar(a.father, b.father))
    places_a, places_b = (a.village, a.village_hi), (b.village, b.village_hi)
    village = agree(any(places_a), any(places_b), _any_similar(places_a, places_b))
    gender = agree(bool(a.gender), bool(b.gender), a.gender == b.gender)
    if False in (phone, email, father, village, gender):
        return False
    return bool(phone or email or (not by_contact and father and village))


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
