"""Specs 036 and 037: invoices for everyone, and the same person noticed without staff."""

from __future__ import annotations

import io
import json
from datetime import date
from typing import Any

import pytest
from openpyxl import load_workbook
from rest_framework.test import APIClient

from accounts.models import MemberProfile
from accounts.services.person_numbers import person_number
from core.models import HistoryEntry
from events.models import (
    EventRegistration,
    FeeWaiver,
    Festival,
    IdentityClaimRequest,
    RegistrationRequest,
    Team,
    TeamMember,
)
from events.services import registration_excel as rx
from events.services.excel_io import export_registrations_xlsx
from events.services.invoices import my_invoice
from events.services.people import people_of
from events.services.people_list import people_list_xlsx
from events.tests.test_people_and_limits import HEAD, _row, _sheet
from events.tests.test_people_and_limits import event as meet  # noqa: F401
from events.tests.test_registration_release_a import (  # noqa: F401
    PAIR,
    SOLO,
    _clear_cache,
    _client,
    _game,
    _send,
    _signed,
    fest,
)

pytestmark = pytest.mark.django_db
BORN = date(1990, 4, 5)
PRIVATE = {
    "phone": "+919876543210",
    "email": "secret@example.test",
    "father_or_spouse_name": "Secret Father",
    "district": "Secret District",
    "address": "Secret Street",
}


def _known(name: str = "Asha Rao", **over: Any) -> MemberProfile:
    details = {
        **PRIVATE,
        "date_of_birth": BORN,
        "gender": "FEMALE",
        "village_unit": "North Village",
    }
    return MemberProfile.objects.create(
        full_name=name, is_guest_profile=True, **{**details, **over}
    )


def _open(fest: Festival, client: APIClient | None = None, **which: Any) -> Any:  # noqa: F811
    return (client or APIClient()).get(f"/api/v1/festivals/{fest.slug}/invoice/", which)


def _enter(member: MemberProfile, group: Any) -> EventRegistration:
    return EventRegistration.objects.create(category=group, member=member)


# --- Everyone opens an invoice ----------------------------------------------------------------


def test_anyone_opens_the_invoice_of_someone_on_the_list(fest: Festival) -> None:  # noqa: F811
    asha = _known()
    for name in ("Alpha", "Beta"):
        _enter(asha, _game(fest, name)[SOLO])
    res = _open(fest, person=person_number(asha))
    assert res.status_code == 200
    assert (res["Cache-Control"], res["X-Robots-Tag"]) == ("private, no-store", "noindex")
    page = res.json()
    assert (page["name"], page["person_number"], page["total"]) == (
        "Asha Rao",
        person_number(asha),
        200,
    )
    assert _open(fest, person=person_number(asha)).json()["number"] == page["number"]
    text = res.content.decode()
    for secret in (*PRIVATE.values(), "9876543210", "1990", str(asha.pk)):
        assert secret not in text


def test_a_team_invoice_is_open_too(fest: Festival) -> None:  # noqa: F811
    group = _game(fest, "Alpha", types=(PAIR,))[PAIR]
    asha, bela = _known(), _known("Bela Rao")
    team = Team.objects.create(category=group, name="Pair One", captain_member=asha)
    for m in (asha, bela):
        TeamMember.objects.create(team=team, member=m)
    reg = EventRegistration.objects.create(category=group, team=team)
    page = _open(fest, registration_id=str(reg.pk)).json()
    assert (page["kind"], page["total"]) == ("TEAM", 200)
    assert [p["person_number"] for p in page["players"]] == [
        person_number(asha),
        person_number(bela),
    ]
    reg.status = EventRegistration.Status.WITHDRAWN
    reg.save()
    assert _open(fest, registration_id=str(reg.pk)).json()["state"] == "CANCELLED"


def test_nothing_opens_for_strangers_hidden_events_or_waiting_people(fest: Festival) -> None:  # noqa: F811
    asha = _known()
    stranger = person_number(asha)
    for which in ({"person": stranger}, {"person": "P-9999"}, {"person": "x"}, {}):
        assert _open(fest, **which).status_code == 404
    assert _open(fest, registration_id="not-an-id").status_code == 404

    # A sign-up that staff have not approved is on no public list.
    alpha, beta = _game(fest, "Alpha")[SOLO], _game(fest, "Beta")[SOLO]
    client, me = _client("Waiting Rao", phone="+919876500009")
    _enter(me, alpha)
    RegistrationRequest.objects.create(
        festival=fest,
        reference_code="REG-AAAAAA",
        request_type="NEW",
        status="WAITING",
        full_name=me.full_name,
        matched_member=me,
        items=[{"category_id": str(beta.pk)}],
    )
    assert len(_open(fest, person=person_number(me)).json()["lines"]) == 1
    assert len(client.get(f"/api/v1/festivals/{fest.slug}/my-invoice/").json()["lines"]) == 2

    Festival.objects.filter(pk=fest.pk).update(is_published=False)
    assert _open(fest, person=person_number(me)).status_code == 404
    org, _ = _client("Olga Org", "ORGANIZER")
    assert _open(fest, org, person=person_number(me)).status_code == 200


def test_a_freed_persons_amount_is_an_empty_space_without_a_word(fest: Festival) -> None:  # noqa: F811
    asha = _known()
    _enter(asha, _game(fest, "Alpha")[SOLO])
    _enter(asha, _game(fest, "Free", fee=0)[SOLO])
    FeeWaiver.objects.create(festival=fest, member=asha, reason="STUDIES", note="Board topper")
    res = _open(fest, person=person_number(asha))
    page = res.json()
    assert (page["state"], page["total"]) == ("OPEN", 0)
    assert [(line["amount_open"], line["state"]) for line in page["lines"]] == [
        (True, "OPEN"),
        (False, "FREE"),
    ]
    text = json.dumps(page).lower()
    for word in ("waive", "studies", "topper", "no_fee", "no fee"):
        assert word not in text


def test_the_public_sheet_has_a_link_to_each_invoice(fest: Festival) -> None:  # noqa: F811
    asha = _known()
    _enter(asha, _game(fest, "Alpha")[SOLO])
    sheet = load_workbook(io.BytesIO(export_registrations_xlsx(fest))).active
    row = list(sheet.iter_rows())[1]
    assert [c.value for c in row[-2:]] == [person_number(asha), "Invoice"]
    link = row[-1].hyperlink.target
    assert link.endswith(f"/events/{fest.slug}/invoice?person={person_number(asha)}")
    listed = APIClient().get(f"/api/v1/festivals/{fest.slug}/participants/")
    if listed.status_code == 200:
        assert listed.json()["rows"][0]["members"][0]["person_number"] == person_number(asha)


# --- Sign-ups ---------------------------------------------------------------------------------


def test_a_sure_match_goes_to_the_person_without_staff(fest: Festival) -> None:  # noqa: F811
    asha = _known(email="")
    _enter(asha, _game(fest, "Alpha")[SOLO])
    sent = _signed(
        fest,
        _game(fest, "Beta")[SOLO],
        full_name="Aasha Rao",
        district="Another District",
        email="stranger@example.test",
        phone="98765 43210",
    )
    # The sender sees what everybody sees, and only the amount of what they sent.
    assert (sent["status"], sent["has_warnings"], sent["invoice"]["total"]) == (
        "AUTO_ADDED",
        False,
        100,
    )
    assert MemberProfile.objects.count() == 1
    before = {f: getattr(asha, f) for f in (*PRIVATE, "full_name", "version")}
    asha.refresh_from_db()
    assert {f: getattr(asha, f) for f in before} == before
    assert EventRegistration.objects.filter(member=asha).count() == 2
    req = RegistrationRequest.objects.get()
    assert (req.email, [w["code"] for w in req.warnings]) == ("", ["same_person"])
    assert HistoryEntry.objects.get(action="intake.auto_added").changes["known_person"] is True

    # Taking it back leaves the person and the earlier entry.
    org, _ = _client("Olga Org", "ORGANIZER")
    assert org.post(f"/api/v1/requests/{req.pk}/undo/", {}, format="json").status_code == 200
    asha.refresh_from_db()
    assert asha.deleted_at is None and asha.claim_code == _claim(asha)
    assert EventRegistration.objects.filter(member=asha).count() == 1


def _claim(member: MemberProfile) -> str | None:
    return MemberProfile.objects.values_list("claim_code", flat=True).get(pk=member.pk)


def test_undo_keeps_a_known_person_who_has_no_other_entry(fest: Festival) -> None:  # noqa: F811
    asha = _known()
    _signed(fest, _game(fest, "Alpha")[SOLO])
    org, _ = _client("Olga Org", "ORGANIZER")
    req = RegistrationRequest.objects.get()
    assert org.post(f"/api/v1/requests/{req.pk}/undo/", {}, format="json").status_code == 200
    asha.refresh_from_db()
    assert asha.deleted_at is None


@pytest.mark.parametrize(
    "over",
    [
        {"full_name": "Usha Rao"},  # A twin.
        {"date_of_birth": "1991-04-05"},
        {"date_of_birth": None, "approx_age": 36},
        {"father_or_spouse_name": "Someone Else"},
        {"email": "stranger@example.test"},
    ],
)
def test_anything_less_waits_for_staff(fest: Festival, over: dict[str, Any]) -> None:  # noqa: F811
    _known()
    assert _signed(fest, _game(fest, "Alpha")[SOLO], **over)["status"] == "WAITING"


def test_a_repeated_entry_or_a_broken_limit_waits(fest: Festival) -> None:  # noqa: F811
    asha = _known()
    games = [_game(fest, n)[SOLO] for n in ("Alpha", "Beta", "Gamma")]
    _enter(asha, games[0])
    again = _signed(fest, games[0])
    assert again["status"] == "WAITING"
    codes = {w["code"] for w in RegistrationRequest.objects.get().warnings}
    assert codes == {"already_entered", "possible_duplicate"}
    RegistrationRequest.objects.all().delete()
    _enter(asha, games[1])
    assert _signed(fest, games[2])["status"] == "WAITING"  # Two games are the limit here.
    assert EventRegistration.objects.count() == 2


def test_two_cards_that_both_fit_are_for_staff(fest: Festival) -> None:  # noqa: F811
    _known()
    _known()
    assert _signed(fest, _game(fest, "Alpha")[SOLO])["status"] == "WAITING"


# --- "It's me" --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("account", "card", "status"),
    [
        ({"phone": "+919876543210"}, {}, "APPROVED"),
        ({}, {"phone": "", "email": "asha@example.test"}, "APPROVED"),
        # Neighbors know the father and the village.
        ({}, {}, "PENDING"),
        ({"phone": "+919876543210", "date_of_birth": date(1991, 4, 5)}, {}, "PENDING"),
        ({"phone": "+919876543210"}, {"full_name": "Usha Rao"}, "PENDING"),
    ],
)
def test_a_birth_date_can_approve_its_me(
    fest: Festival,  # noqa: F811
    account: dict[str, Any],
    card: dict[str, Any],
    status: str,
) -> None:
    mine = {
        "date_of_birth": BORN,
        "gender": "FEMALE",
        "father_or_spouse_name": "Secret Father",
        "village_unit": "North Village",
    }
    client, me = _client("Asha Rao", **{**mine, **account})
    target = _card(card)
    _enter(target, _game(fest, "Alpha")[SOLO])
    res = client.post(
        f"/api/v1/festivals/{fest.slug}/identity-claims/",
        {"target_member_id": str(target.pk), "relation": "SELF"},
        format="json",
    )
    assert res.json()["status"] == status
    assert IdentityClaimRequest.objects.get().auto_approved is (status == "APPROVED")
    # The profile page never offers a card on a guessed birth date.
    if status == "PENDING":
        assert client.get("/api/v1/me/invoices/").json()["cards"] == []


def _card(over: dict[str, Any]) -> MemberProfile:
    details = {"email": "", **over}
    return _known(details.pop("full_name", "Asha Rao"), **details)


# --- Sheets -----------------------------------------------------------------------------------

WITH_BIRTH = [*HEAD, "Date of Birth"]


def _born(name: str, typed: str, game: str = "Art 1", **more: str) -> list[str]:
    return [*_row(game, name, **more), typed]


def _bring_in(event: Festival, *rows: list[str], head: list[str] | None = None) -> None:
    rx.commit_festival_registration_import(
        event, _sheet(*rows, head=head), actor=None, override_cap=True
    )


def _codes(event: Festival, *rows: list[str], head: list[str] | None = None) -> list[list[str]]:
    out = rx.preview_festival_registration_import(event, _sheet(*rows, head=head))
    return [[w["code"] for w in r["warnings"]] for r in out["rows"]]


def test_a_sheet_finds_the_person_by_birth_date_and_keeps_the_spelling(
    meet: Festival,  # noqa: F811
) -> None:
    asha = _known(phone="+919800000001")
    family = {"Mobile No.": "9800000001", "Gender": "Female"}
    row = _born("Aasha Rao", "05-04-1990", **family)
    assert "same_person" in _codes(meet, row, head=WITH_BIRTH)[0]
    _bring_in(meet, row, head=WITH_BIRTH)
    _bring_in(meet, row, head=WITH_BIRTH)
    reg = EventRegistration.objects.get()
    assert (reg.member_id, reg.member.full_name) == (asha.pk, "Asha Rao")
    _bring_in(meet, _born("Usha Rao", "05-04-1990", **family), head=WITH_BIRTH)  # A twin.
    assert MemberProfile.objects.count() == 2


def test_the_person_number_wins_over_the_spelling(meet: Festival) -> None:  # noqa: F811
    head = [*HEAD, "Person No."]
    asha = _known(phone="")
    right = [*_row("Art 1", "Aashaa Rao"), person_number(asha)]
    _bring_in(meet, right, head=head)
    assert EventRegistration.objects.get().member_id == asha.pk
    wrong = [*_row("Art 1", "Somebody Else"), person_number(asha)]
    unknown = [*_row("Art 2", "Third One"), "P-9999"]
    assert ["person_number_unknown" in c for c in _codes(meet, wrong, unknown, head=head)] == [
        True,
        True,
    ]


@pytest.mark.parametrize(
    ("typed", "asked"),
    [("03/04/1990", True), ("13/04/1990", False), ("04/04/1990", False), ("1990-04-03", False)],
)
def test_a_date_that_can_be_read_two_ways_is_shown(
    meet: Festival,  # noqa: F811
    typed: str,
    asked: bool,
) -> None:
    codes = _codes(meet, _born("Asha Rao", typed), head=WITH_BIRTH)[0]
    assert ("day_or_month" in codes) is asked


# --- The people page --------------------------------------------------------------------------


def test_people_in_several_games_and_missing_details(fest: Festival) -> None:  # noqa: F811
    asha, bela = _known(), _known("Bela Rao", phone="", date_of_birth=None)
    alpha = _game(fest, "Alpha", types=(SOLO, PAIR))
    beta = _game(fest, "Beta")
    _enter(asha, alpha[SOLO])
    _enter(asha, beta[SOLO])
    _enter(bela, alpha[SOLO])
    page = people_of(fest)
    counts = page["counts"]
    assert (counts["several"], counts["no_birth_date"], counts["no_phone"]) == (1, 1, 1)
    assert [(r["one"]["name"], r["two"]["name"], r["member_ids"]) for r in page["sharing"]] == [
        ("Alpha", "Beta", [asha.pk])
    ]
    second = load_workbook(io.BytesIO(people_list_xlsx(fest)))["Games sharing players"]
    assert [c.value for c in second[2]] == ["Alpha", "Beta", 1, f"Asha Rao ({person_number(asha)})"]
    _enter(_known("Aasha Rao"), beta[SOLO])
    assert people_of(fest)["pairs"][0]["sure"] is True


@pytest.mark.parametrize(
    ("other", "why"),
    [
        ({}, ["twins"]),
        ({"date_of_birth": date(1992, 1, 1)}, []),  # A sister with the family's phone.
        ({"gender": "MALE"}, []),  # Twins, but surely two people.
        ({"father_or_spouse_name": "Someone Else"}, []),
    ],
)
def test_staff_are_asked_about_twins(fest: Festival, other: dict[str, Any], why: list[str]) -> None:  # noqa: F811
    game = _game(fest, "Alpha")
    for member in (_known(), _known("Usha Rao", **other)):
        _enter(member, game[SOLO])
    pairs = people_of(fest)["pairs"]
    assert [p["why"] for p in pairs] == why
    assert not any(p["sure"] for p in pairs)


def test_my_own_invoice_has_the_number(fest: Festival) -> None:  # noqa: F811
    _, me = _client("Asha Rao")
    _enter(me, _game(fest, "Alpha")[SOLO])
    page = my_invoice(fest, me)
    assert page is not None and page["person_number"] == person_number(me)
