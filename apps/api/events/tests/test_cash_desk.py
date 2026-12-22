"""Spec 032 Release B: marking invoices paid, and money totals that leave nobody out."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from core.models import HistoryEntry
from events.models import (
    EntryPaymentStatus,
    EventCategory,
    EventRegistration,
    Festival,
    Team,
    TeamMember,
)
from events.services.payment_receipts import set_entry_payment_status_direct
from events.tests.test_registration_release_a import PAIR, SOLO, TEAM, _client, _game, fest

pytestmark = pytest.mark.django_db
__all__ = ["fest"]


def _enter(cat: EventCategory, name: str) -> MemberProfile:
    member = MemberProfile.objects.create(
        full_name=name, village_unit="North", phone="9876512345", father_or_spouse_name="Hidden"
    )
    EventRegistration.objects.create(category=cat, member=member)
    return member


def _team(cat: EventCategory, *people: MemberProfile | str) -> EventRegistration:
    team = Team.objects.create(category=cat, name="Side")
    for p in people:
        if isinstance(p, str):
            TeamMember.objects.create(team=team, guest_name=p)
        else:
            TeamMember.objects.create(team=team, member=p)
            if team.captain_member is None:
                team.captain_member = p
                team.save()
    return EventRegistration.objects.create(category=cat, team=team)


def _url(fest: Festival, tail: str) -> str:
    return f"/api/v1/festivals/{fest.slug}/{tail}"


def _rows(staff: APIClient, fest: Festival, kind: str = "PERSON") -> dict[str, dict[str, Any]]:
    res = staff.get(_url(fest, f"invoices/?kind={kind}"))
    assert res.status_code == 200
    return {r["name"]: r for r in res.json()["results"]}


def _pay(staff: APIClient, fest: Festival, *numbers: str, **over: Any) -> Any:
    body = {"numbers": list(numbers), "paper_receipt_number": "BK-7", **over}
    return staff.post(_url(fest, "invoices/paid/"), body, format="json")


def test_a_marked_invoice_shows_paid_everywhere_and_is_counted_once(fest: Festival) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.MEMBER_MANAGER)
    one, two = _game(fest, "Alpha")[SOLO], _game(fest, "Beta")[SOLO]
    asha = _enter(one, "Asha")
    EventRegistration.objects.create(category=two, member=asha)
    _enter(one, "Bina")
    number = _rows(staff, fest)["Asha"]["number"]
    assert _pay(staff, fest, number, number).json() == {"invoices": 1, "games": 2, "amount": 200}
    assert _pay(staff, fest, number).json() == {"invoices": 0, "games": 0, "amount": 0}
    rows = _rows(staff, fest)
    assert (rows["Asha"]["state"], rows["Asha"]["balance_due"]) == ("PAID", 0)
    assert rows["Bina"]["state"] == "NOT_PAID"
    money = staff.get(_url(fest, "money/")).json()
    assert money["total"] == {
        "expected": 300,
        "cash": 200,
        "online": 0,
        "other": 0,
        "due": 100,
        "payers": 3,
        "unpaid": 1,
    }
    assert [(d["staff_name"], d["amount"]) for d in money["days"]] == [("Desk Person", 200)]
    entry = HistoryEntry.objects.get(action="invoice.marked_paid")
    assert (entry.actor_name, entry.changes["amount"]) == ("Desk Person", 200)
    assert "BK-7" not in str(entry.changes)


def test_a_later_fee_change_leaves_a_paid_invoice_alone(fest: Festival) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.ORGANIZER)
    cat = _game(fest, "Alpha")[SOLO]
    _enter(cat, "Asha")
    _pay(staff, fest, _rows(staff, fest)["Asha"]["number"])
    cat.module.entry_fee_amount = 150
    cat.module.save()
    assert _rows(staff, fest)["Asha"]["total"] == 100
    assert staff.get(_url(fest, "money/")).json()["total"]["cash"] == 100


def test_players_known_only_by_name_are_on_every_money_list(fest: Festival) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.ORGANIZER)
    game = _game(fest, "Alpha", types=(PAIR, TEAM))
    asha = MemberProfile.objects.create(full_name="Asha")
    _team(game[PAIR], asha, "Partner Only Name")
    _team(game[TEAM], MemberProfile.objects.create(full_name="Capt"), "Two", "Three")
    total = staff.get(_url(fest, "money/")).json()["total"]
    assert (total["expected"], total["due"], total["payers"]) == (500, 500, 5)
    register = staff.get(_url(fest, "fee-verification-register/")).json()
    names = {r["display_name"]: r["total_due"] for r in register["rows"]}
    assert names == {"Asha": 100, "Partner Only Name": 100, "Capt": 100, "Two": 100, "Three": 100}
    assert register["summary"]["partial_or_unpaid_count"] == 5

    teams = staff.get(_url(fest, "invoices/?kind=TEAM")).json()["results"]
    numbers = [t["number"] for t in teams]
    assert _pay(staff, fest, *numbers).json()["amount"] == 500
    total = staff.get(_url(fest, "money/")).json()["total"]
    assert (total["cash"], total["due"], total["payers"]) == (500, 0, 5)
    register = staff.get(_url(fest, "fee-verification-register/")).json()
    assert {r["display_name"] for r in register["rows"]} == set(names)
    assert register["summary"]["fully_paid_count"] == 5


def test_a_player_who_paid_alone_is_not_charged_on_the_team_invoice(fest: Festival) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.ORGANIZER)
    cat = _game(fest, "Alpha", types=(TEAM,))[TEAM]
    capt, two = (MemberProfile.objects.create(full_name=n) for n in ("Capt", "Two"))
    _team(cat, capt, two)
    _pay(staff, fest, _rows(staff, fest)["Two"]["number"])
    number = _rows(staff, fest, "TEAM")["Side"]["number"]
    assert _pay(staff, fest, number).json() == {"invoices": 1, "games": 1, "amount": 100}


def test_taking_back_needs_an_organizer_and_a_reason_and_stays_in_history(fest: Festival) -> None:
    organizer, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    desk, _ = _client("Desk Person", RoleAssignment.Role.MEMBER_MANAGER)
    _enter(_game(fest, "Alpha")[SOLO], "Asha")
    number = _rows(desk, fest)["Asha"]["number"]
    _pay(desk, fest, number)
    url = _url(fest, "invoices/paid/undo/")
    body = {"number": number, "reason": "Wrong person"}
    assert desk.post(url, body, format="json").status_code == 403
    empty = organizer.post(url, {"number": number, "reason": " "}, format="json")
    assert (empty.status_code, empty.json()["code"]) == (400, "reason_required")
    assert organizer.post(url, body, format="json").json() == {"amount": 100}
    assert organizer.post(url, body, format="json").json()["code"] == "nothing_to_undo"
    assert _rows(desk, fest)["Asha"]["state"] == "NOT_PAID"
    row = EntryPaymentStatus.objects.get()
    assert (row.paid_by, row.paper_receipt_number, row.paid_at) == ("", "", None)
    actions = list(HistoryEntry.objects.order_by("created_at").values_list("action", flat=True))
    assert actions[-2:] == ["invoice.marked_paid", "invoice.paid_mark_removed"]


def test_money_sent_online_earlier_is_counted_apart(fest: Festival) -> None:
    staff, me = _client("Desk Person", RoleAssignment.Role.ORGANIZER)
    cat = _game(fest, "Alpha")[SOLO]
    _enter(cat, "Asha")
    bina = _enter(cat, "Bina")
    _pay(staff, fest, _rows(staff, fest)["Asha"]["number"], paid_by="ONLINE", note="Sent in Nov")
    set_entry_payment_status_direct(fest, bina, cat.module, status_value="VERIFIED", actor=me)
    total = staff.get(_url(fest, "money/")).json()["total"]
    assert (total["online"], total["other"], total["cash"], total["due"]) == (100, 100, 0, 0)


def test_waiting_and_unknown_invoices_are_refused(fest: Festival) -> None:
    from events.tests.test_registration_release_a import _signed

    staff, _ = _client("Desk Person", RoleAssignment.Role.ORGANIZER)
    cat = _game(fest, "Alpha", types=(TEAM,))[TEAM]
    waiting = _signed(
        fest,
        {
            "category_id": str(cat.id),
            "team_mode": "HAVE_TEAM",
            "team_name": "T",
            "team_players": ["Other"],
        },
    )
    assert _pay(staff, fest, waiting["invoice"]["number"]).json()["code"] == "invoice_waiting"
    assert _pay(staff, fest, "INV-NOPE00").status_code == 404
    assert not EntryPaymentStatus.objects.exists()


def test_only_allowed_staff_see_or_change_money_and_nothing_leaks(fest: Festival) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.ORGANIZER)
    scorer, _ = _client("Score Person", RoleAssignment.Role.SCORER)
    _enter(_game(fest, "Alpha")[SOLO], "Asha")
    number = _rows(staff, fest)["Asha"]["number"]
    _pay(staff, fest, number, note="Private words")
    for who, codes in ((APIClient(), (401, 403)), (scorer, (403,))):
        assert who.get(_url(fest, "money/")).status_code in codes
        assert _pay(who, fest, number).status_code in codes
    res = staff.get(_url(fest, "money/"))
    assert res["Cache-Control"] == "private, no-store"
    for tail in ("", "participant-sheet/", "intake/options/"):
        text = APIClient().get(_url(fest, tail)).content.decode()
        assert "BK-7" not in text
        assert "Private words" not in text
        assert "paid_by" not in text


def test_totals_do_not_query_per_person(fest: Festival, django_assert_max_num_queries: Any) -> None:
    staff, _ = _client("Desk Person", RoleAssignment.Role.ORGANIZER)
    cat = _game(fest, "Alpha")[SOLO]
    for i in range(30):
        _enter(cat, f"P{i}")
    with django_assert_max_num_queries(16):
        assert staff.get(_url(fest, "money/")).json()["total"]["expected"] == 3000
