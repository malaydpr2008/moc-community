"""Spec 037: the short permanent number of a person, such as ``P-0427`` (ADR 0008).

It is public, like a name, and opens nothing. It is given once and never used again: after two
cards are joined, both numbers lead to the person.
"""

from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from accounts.models import MemberProfile, PersonNumber

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_NUMBER = re.compile(r"^P?[\s\-–.]*0*(\d{1,9})$", re.IGNORECASE)


def person_number(member: MemberProfile | None) -> str:
    return show_number(member.person_no if member is not None else None)


def show_number(number: int | None) -> str:
    return f"P-{number:04d}" if number else ""


def read_number(raw: Any) -> int | None:
    """``P-0427``, ``p 427``, ``427`` and Excel's ``427.0`` are the same number."""
    if isinstance(raw, float) and raw.is_integer():
        raw = int(raw)
    found = _NUMBER.match(str(raw or "").translate(_DEVANAGARI_DIGITS).strip())
    return int(found.group(1)) or None if found else None


def holders(numbers: set[int]) -> dict[int, UUID]:
    """Who each number leads to today, also the numbers of cards that were joined."""
    rows = PersonNumber.objects.filter(pk__in=numbers, member__deleted_at__isnull=True)
    return {no: member_id for no, member_id in rows.values_list("pk", "member_id") if member_id}


def find_person(raw: Any) -> MemberProfile | None:
    number = read_number(raw)
    if number is None:
        return None
    member_id = holders({number}).get(number)
    return MemberProfile.objects.filter(pk=member_id).first() if member_id else None


def move_numbers(source: MemberProfile, target: MemberProfile) -> None:
    PersonNumber.objects.filter(member=source).update(member=target)
