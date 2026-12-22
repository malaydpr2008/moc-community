"""Spec 037: one permanent number for each person, and who is surely the same person (ADR 0008)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Any

import pytest

from accounts.models import MemberProfile, PersonNumber
from accounts.services.guests import merge_guest_into_profile
from accounts.services.name_match import Card, surely_same
from accounts.services.person_numbers import find_person, person_number, read_number, show_number

BORN = date(1990, 4, 5)


@pytest.mark.parametrize(
    ("raw", "number"),
    [
        ("P-0427", 427),
        ("p 427", 427),
        ("P-००४२७", 427),
        ("427", 427),
        (427, 427),
        (427.0, 427),
        ("P-12345", 12345),
        ("P-0", None),
        ("INV-0427", None),
        ("", None),
        (None, None),
        ("9876543210", None),
    ],
)
def test_reading_a_number(raw: Any, number: int | None) -> None:
    assert read_number(raw) == number


def test_showing_a_number() -> None:
    assert (show_number(7), show_number(12345), show_number(None)) == ("P-0007", "P-12345", "")


@pytest.mark.django_db
def test_everyone_gets_one_number_that_never_changes_or_returns() -> None:
    one = MemberProfile.objects.create(full_name="Asha Rao")
    two = MemberProfile.objects.create(full_name="Bela Rao")
    first = person_number(one)
    assert first and first != person_number(two)
    one.full_name = "Asha Devi"
    one.save()
    one.refresh_from_db()
    assert person_number(one) == first
    gone = two.person_no
    two.delete()
    three = MemberProfile.objects.create(full_name="Chitra Rao")
    assert three.person_no not in (one.person_no, gone)
    assert find_person(show_number(gone)) is None
    assert PersonNumber.objects.filter(pk=gone, member=None).exists()


@pytest.mark.django_db
def test_after_joining_both_numbers_lead_to_the_person() -> None:
    old, kept = (
        MemberProfile.objects.create(full_name="Asha Rao", is_guest_profile=True) for _ in range(2)
    )
    numbers = person_number(old), person_number(kept)
    merge_guest_into_profile(old, kept, allow_guest_target=True)
    assert [find_person(n) for n in numbers] == [kept, kept]
    kept.refresh_from_db()
    assert person_number(kept) == numbers[1]


BASE = Card(
    ref=1,
    name="Manisha Rao",
    father="Dinesh Rao",
    village="Rampur",
    phone="+919800000001",
    gender="FEMALE",
    born=BORN,
    email="rao@example.test",
)


@pytest.mark.parametrize(
    ("changes", "same"),
    [
        ({}, True),
        # One of phone, email, or father with village is enough, whatever else is unknown.
        ({"email": "", "father": "", "village": ""}, True),
        ({"phone": "", "father": "", "village": ""}, True),
        ({"phone": "", "email": ""}, True),
        ({"phone": "", "email": "", "father": ""}, False),
        ({"phone": "", "email": "", "village": ""}, False),
        # Another spelling, or the other script.
        ({"name": "Maneesha Rao"}, True),
        ({"name": "मनीषा"}, True),
        # Without the birth date nothing is sure.
        ({"born": None}, False),
        ({"born": date(1990, 5, 4)}, False),
        # Twins share the family's details. Their names may differ by one letter.
        ({"name": "Rekha Rao"}, False),
        ({"name": "Manish Rao", "gender": "MALE"}, False),
        ({"name": "Manish Rao", "gender": ""}, False),
        # Something disagrees: staff look at it.
        ({"phone": "+919800000002"}, False),
        ({"father": "Mahesh Joshi"}, False),
        ({"village": "Sagar"}, False),
        ({"gender": "MALE"}, False),
    ],
)
def test_who_is_surely_the_same(changes: dict[str, Any], same: bool) -> None:
    other = replace(BASE, ref=2, **changes)
    assert surely_same(BASE, other) is same
    assert surely_same(other, BASE) is same


def test_father_and_village_never_open_a_card() -> None:
    other = replace(BASE, ref=2, phone="", email="")
    assert surely_same(BASE, other) and not surely_same(BASE, other, by_contact=True)
