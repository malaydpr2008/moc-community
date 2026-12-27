"""Spec 076: what one cell or one line says about a person: the name, and what stands beside it."""

from __future__ import annotations

import re
from collections.abc import Collection
from typing import Any

from accounts.services.name_match import similar
from core.files import clean
from core.filewords import MEN, WOMEN
from core.names import devanagari as _devanagari
from events.services.files.words import cut_private, is_looking, role_of, tidy_name, tight

SAID = re.compile(r"^([^:：|]{1,40}?)\s*[:：]\s*(\S.*)$")
NUMBERING = re.compile(r"^\s*\(?[\d०-९]{1,3}\s*(?:[.):\]]|[-–](?=\s))\s*(?=\S)")
BRACKETS = re.compile(r"[(\[]([^()\[\]]*)[)\]]")
# What stands behind a name after a dash, a comma or a stroke: `Asha One - Rampura`.
_TAIL = re.compile(r"^(.*?\S)(?:\s+[-–—]\s*|\s*[-–—]\s+|\s*([,/])\s*)([^-–—,/]+)$")
_GENDERS = {tight(w) for w in (*MEN, *WOMEN)}  # `Asha One (F)`, `Arun One - Male`
# The number the site gives to a person: `Asha One (P-0427)`.
_PERSON_NUMBER = re.compile(
    r"[(\[]?(?<![^\W_])P(?:\s?[-–]\s?)?[\d०-९]{4,9}(?![^\W_])[)\]]?", re.IGNORECASE
)
_YEARS = re.compile(r"[\d०-९]{1,3}\s*(?:yrs?|years?|वर्ष|साल)?")


def without_number(text: Any) -> str:
    """`3. Lions` → `Lions`"""
    return NUMBERING.sub("", clean(text))


def cut_person_number(text: str) -> tuple[str, str]:
    """`Asha One (P-0427)` → `Asha One` and `P-0427`"""
    found = _PERSON_NUMBER.search(text)
    if not found:
        return text, ""
    rest = f"{text[: found.start()]} {text[found.end() :]}"
    return clean(rest), found[0].strip("()[]")


def split_name(
    text: Any, *, loose: bool = False, villages: Collection[str] = ()
) -> tuple[str, dict[str, Any]]:
    """`Asha One (C)` → the name and what stands beside it. ``loose``: in the list layout other
    words in brackets are the village. In a table they are it only when the site knows it."""
    name, facts = cut_private(NUMBERING.sub("", clean(text)))
    name, number = cut_person_number(name)
    if number:
        facts["person_number"] = number
    if loose:
        name = re.sub(r"^[\d०-९]{1,3}\s+(?=[^\W\d_])", "", name)  # "4 Asha One"

    def bracket(match: re.Match[str]) -> str:
        inside = clean(match.group(1))
        if not role_of(inside) and re.match(r"\s*[^\W\d_]", match.string[match.end() :]):
            return match.group(0)  # "Asha (Mona) One": a second name, not a village
        if tight(inside) in _GENDERS:
            facts["gender"] = inside
        elif role := _roles_in(inside, villages):
            facts["role"] = ", ".join(r for r in (facts.get("role"), role) if r)
        elif _YEARS.fullmatch(inside):
            facts["age"] = inside
        elif is_looking(inside):
            return " "
        elif inside and "village_unit" not in facts and (loose or village_in(inside, villages)):
            facts["village_unit"] = village_in(inside, villages) or tidy_name(inside)
        elif inside:
            return match.group(0)
        return " "

    name = BRACKETS.sub(bracket, name)
    starred = re.fullmatch(r"(.*\S)\s*\*", name)
    if starred:
        name = starred.group(1)
    while tail := _TAIL.match(name.rstrip(" ,-–—/")):
        words = tidy_name(tail[3])
        if role_of(words):
            facts.setdefault("role", role_of(words))
        elif village := village_in(words, villages):
            facts.setdefault("village_unit", village)
        elif tight(words) in _GENDERS:
            facts.setdefault("gender", words)
        elif loose and _YEARS.fullmatch(words):
            facts.setdefault("unread", words)
        elif loose and "village_unit" not in facts and _like_a_place(tail[1], tail[2], words):
            facts["village_unit"] = facts["taken_as_village"] = words
        else:
            break
        name = tail[1]
    return tidy_name(name)[:150], facts


# What stands around the name of a village: `Rampura village`, `गाँव Rampura`, `Rampura (12)`.
_AROUND = re.compile(
    r"^(?:from|village|gaon|गाँव|गांव|ग्राम)\s*[-–—:]?\s+"
    r"|\s+(?:village|gaon|गाँव|गांव|ग्राम|से)$"
    r"|\s*[-–—(\[]\s*[\d०-९]{1,3}$",
    re.IGNORECASE,
)


def village_in(text: Any, villages: Collection[str]) -> str:
    """The village that a heading names, when the site knows it: `[Rampura]`, `Rampura village`."""
    name = ""
    now = clean(text).strip("*_:()[]{} ")
    while now != name:
        name = tidy_name(now)
        if tight(name) in villages:
            return name
        now = _AROUND.sub("", name).strip("()[]{} ")
    return ""


_SAYS_IT = re.compile(
    r"^(?:village|gaon|गाँव|गांव|ग्राम)\s+(\S.*)$|^(\S.*?)\s+village$",
    re.IGNORECASE,
)


def called_a_village(text: Any) -> str:
    """`Example village` in a heading says it itself, whether the site knows it or not. `Bada Gaon`
    is the whole name of one."""
    said = _SAYS_IT.match(tidy_name(clean(text).strip("*_:()[]{} ")))
    return tidy_name(said[1] or said[2]) if said else ""


def _roles_in(text: str, villages: Collection[str]) -> str:
    """`C`, `C & WK`, `Captain/WK`: short words beside a name say what somebody does in the team."""
    if (whole := role_of(text)) is not None:
        return whole
    parts = [p for p in re.split(r"\s*(?:[,;/&+]|\band\b)\s*", text) if p]
    short = parts and all(role_of(p) or re.fullmatch(r"[A-Z]{1,2}", p) for p in parts)
    if not short or tight(text) in villages:
        return ""
    return ", ".join(role_of(p) or p for p in parts)


def _like_a_place(name: str, mark: str | None, words: str) -> bool:
    """`Asha One - Newplace` and `Asha One, Newplace`, but not `Asha One, Bina Two`."""
    many = len(words.split())
    if not re.fullmatch(r"[^\W\d_]+(?:[\s.']+[^\W\d_]+)*[.']?|[\u0900-\u097f\s]+", words):
        return False
    return many <= 2 if not mark else mark == "," and many == 1 and len(name.split()) > 1


def _closed(text: str) -> str:
    """The text with everything in brackets made invisible: what stands there cuts nothing."""
    return BRACKETS.sub(lambda m: "\x00" * len(m[0]), text)


def cut(text: str, mark: re.Pattern[str]) -> list[str]:
    """The parts between these marks. One in brackets cuts nothing."""
    parts, begin = [], 0
    for found in mark.finditer(_closed(text)):
        parts.append(text[begin : found.start()])
        begin = found.end()
    return [*parts, text[begin:]]


_BETWEEN = re.compile(r"[\n;,،]+")


def several(text: Any) -> list[str]:
    """`Asha, Bina; Chaya` or one name on each line of a cell."""
    parts = (NUMBERING.sub("", part).strip() for part in cut(str(text or ""), _BETWEEN))
    return [p for p in parts if clean(p)]


def players_in(text: Any, villages: Collection[str] = ()) -> list[str]:
    """The players that one line or cell names: `Asha, Bina & Chaya` → three. What only says more
    about a player stays beside the name: `Asha One, Rampura`."""
    out: list[str] = []
    parts = several(text)
    for part in parts:
        words = clean(part)
        more = (
            tight(words) in villages
            or role_of(words)
            or not re.search(r"[^\W\d_]", words)
            or (len(parts) == 2 and _like_a_place(parts[0], ",", words))
        )
        if out and more:
            out[-1] += f", {words}"
        else:
            out += pair_of(part) or [part]
    return out


_AND = re.compile(r"\s*(?:\+|&|/|\bwith\b|\band\b|(?<=\s)(?:और|एवं|व|तथा)(?=\s))\s*", re.IGNORECASE)


def pair_of(text: Any) -> list[str]:
    """`Asha & Bina`, `Asha + Bina`, `Asha और Bina` → two names. `Asha / आशा` is one."""
    whole = clean(text)
    cuts = [*_AND.finditer(_closed(whole))]
    parts, begin = [], 0
    for at, cut in enumerate(cuts):
        end = cuts[at + 1].start() if at + 1 < len(cuts) else len(whole)
        if "/" in cut.group() and _one_in_two_scripts(
            whole[begin : cut.start()], whole[cut.end() : end]
        ):
            continue
        parts.append(whole[begin : cut.start()])
        begin = cut.end()
    parts.append(whole[begin:])
    return [clean(p) for p in parts if tidy_name(p)]


def _one_in_two_scripts(one: str, two: str) -> bool:
    first, second = (split_name(x, loose=True)[0] for x in (one, two))
    if not first or not second or _devanagari(first) == _devanagari(second):
        return False
    # The surnames may differ in a short form; the first names say the same in both.
    return similar(first.split()[0], second.split()[0])


_TEAM_WORD = re.compile(r"^(?:team|टीम)\s+(?=\S)|\s+(?:team|टीम)$", re.IGNORECASE)


def without_team(text: str) -> str:
    return _TEAM_WORD.sub("", clean(text)) or clean(text)


def may_be_a_name(text: str) -> bool:
    """Not a sentence, a sum or `Word: value`."""
    text = cut_person_number(text)[0]
    said = SAID.match(text) or re.search(r"[.!?]$|\d{5,}|^[\d०-९\s.,/-]+$", text)
    return not said and len(text.split()) <= 6
