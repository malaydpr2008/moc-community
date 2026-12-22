"""Spec 035: honored people owe no fee, everywhere the same, and only staff see why."""

from __future__ import annotations

import io
import json
from typing import Any

import pytest
from openpyxl import load_workbook
from rest_framework.test import APIClient

from accounts.models import MemberProfile
from accounts.services.guests import merge_guest_into_profile
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    EventAward,
    EventCategory,
    EventRegistration,
    FeeWaiver,
    Festival,
    TalentNomination,
    Team,
    TeamMember,
)
from events.services.cash_sheet import cash_sheet
from events.services.invoices import list_invoices, my_invoice
from events.services.people import people_of
from events.tests.test_registration_release_a import (  # noqa: F401
    PAIR,
    SOLO,
    _clear_cache,
    _client,
    _game,
    _send,
    fest,
)

pytestmark = pytest.mark.django_db
NOTE = "First in the district board"


def _person(name: str, **over: Any) -> MemberProfile:
    return MemberProfile.objects.create(full_name=name, is_guest_profile=True, **over)


def _enter(member: MemberProfile, *groups: EventCategory) -> None:
    for group in groups:
        EventRegistration.objects.create(category=group, member=member)


def _team(group: EventCategory, *players: MemberProfile | str, captain: int | None = 0) -> Any:
    lead = players[captain] if captain is not None else None
    team = Team.objects.create(category=group, name="River Side", captain_member=lead)
    for p in players:
        who = {"guest_name": p} if isinstance(p, str) else {"member": p}
        TeamMember.objects.create(team=team, **who)
    return EventRegistration.objects.create(category=group, team=team)


def _url(fest: Festival, member: MemberProfile | None = None) -> str:  # noqa: F811
    base = f"/api/v1/festivals/{fest.slug}/people/fee-waivers/"
    return f"{base}{member.pk}/" if member else base


def _free(
    client: APIClient,
    fest: Festival,  # noqa: F811
    who: MemberProfile,
    reason: str = "STUDIES",
    note: str = "",
) -> Any:
    body = {"member_id": str(who.pk), "reason": reason, "note": note}
    return client.post(_url(fest), body, format="json")


def _waive(fest: Festival, *people: MemberProfile) -> None:  # noqa: F811
    for p in people:
        FeeWaiver.objects.create(festival=fest, member=p, reason="STUDIES", note=NOTE)


def _sheet_agrees_with_invoices(fest: Festival) -> int:  # noqa: F811
    total = cash_sheet(fest)["total"]
    assert total == sum(i["total"] for i in list_invoices(fest))
    assert total == sum(p["total"] for p in people_of(fest)["people"])
    return total


# --- Story 1 ----------------------------------------------------------------------------------


def test_an_organizer_frees_someone_from_every_fee_and_takes_it_back(fest: Festival) -> None:  # noqa: F811
    org, _ = _client("Olga Org", "ORGANIZER")
    me_client, me = _client("Asha Rao")
    _enter(me, *(_game(fest, n)[SOLO] for n in ("Alpha", "Beta", "Gamma")))
    other = _person("Bela Rao")
    _enter(other, *_game(fest, "Delta").values())
    assert _sheet_agrees_with_invoices(fest) == 400

    res = _free(org, fest, me, "OTHER", NOTE)
    assert res.status_code == 200 and res["Cache-Control"] == "private, no-store"
    row = next(p for p in res.json()["people"] if p["name"] == "Asha Rao")
    assert (row["total"], row["waivers"]) == (0, [{"reason": "OTHER", "note": NOTE}])
    assert (res.json()["counts"]["no_fee"], res.json()["counts"]["with_fee"]) == (1, 1)

    # A game joined later has no fee either.
    _enter(me, _game(fest, "Epsilon")[SOLO])
    page = me_client.get(f"/api/v1/festivals/{fest.slug}/my-invoice/").json()
    assert (page["total"], page["state"], len(page["lines"])) == (0, "OPEN", 4)
    assert all(line["amount_open"] and line["amount"] == 0 for line in page["lines"])
    strip = me_client.get(f"/api/v1/festivals/{fest.slug}/my-sheet-status/").json()
    assert (strip["total_fee"], strip["no_fee"]) == (0, True)
    assert _sheet_agrees_with_invoices(fest) == 100

    assert org.delete(_url(fest, me)).status_code == 200
    assert _sheet_agrees_with_invoices(fest) == 500
    told = HistoryEntry.objects.filter(action__startswith="fee_waiver").order_by("created_at")
    assert [(h.action, h.actor_name) for h in told] == [
        ("fee_waiver.given", "Olga Org"),
        ("fee_waiver.taken_back", "Olga Org"),
    ]
    assert NOTE not in json.dumps([h.changes for h in told])
    assert org.delete(_url(fest, me)).json()["code"] == "no_waiver"


@pytest.mark.parametrize("role", [None, "MEMBER_MANAGER", "SCORER"])
def test_only_organizers_may_free_someone(fest: Festival, role: str | None) -> None:  # noqa: F811
    client, me = _client("Asha Rao", role)
    _enter(me, _game(fest, "Alpha")[SOLO])
    assert _free(client, fest, me).status_code == 403
    _waive(fest, me)
    assert client.delete(_url(fest, me)).status_code == 403
    assert FeeWaiver.objects.count() == 1
    assert _free(APIClient(), fest, me).status_code in (401, 403)
    if role == "MEMBER_MANAGER":
        assert client.get(f"/api/v1/festivals/{fest.slug}/people/").json()["can_free"] is False


def test_other_needs_a_short_text_and_a_known_reason(fest: Festival) -> None:  # noqa: F811
    org, me = _client("Olga Org", "ORGANIZER")
    assert _free(org, fest, me).json()["code"] == "person_not_found"
    _enter(me, _game(fest, "Alpha")[SOLO])
    assert _free(org, fest, me, "OTHER", "  ").json()["code"] == "note_required"
    # Only an approved nomination sets that reason.
    assert _free(org, fest, me, "NOMINATION").status_code == 400
    assert not FeeWaiver.objects.exists()
    assert _free(org, fest, me).status_code == 200
    assert _free(org, fest, me, "ACHIEVEMENT").status_code == 200
    assert FeeWaiver.objects.get().reason == "ACHIEVEMENT"


def test_only_this_event_is_free(fest: Festival) -> None:  # noqa: F811
    me = _person("Asha Rao")
    later = Festival.objects.create(title="Next Meet", slug="next-meet", is_published=True)
    for event in (fest, later):
        _enter(me, _game(event, "Alpha")[SOLO])
    _waive(fest, me)
    assert (cash_sheet(fest)["total"], cash_sheet(later)["total"]) == (0, 100)


def test_in_a_team_where_everyone_pays_only_their_share_is_zero(fest: Festival) -> None:  # noqa: F811
    a, b, c = (_person(n) for n in ("Asha Rao", "Bela Rao", "Chitra Rao"))
    reg = _team(_game(fest, "Alpha", types=("TEAM",))["TEAM"], a, b, c, "Typed Only")
    _waive(fest, b)
    page = my_invoice(fest, a, registration_id=reg.pk)
    assert page is not None
    assert [(p["name"], p["amount"], p["amount_open"]) for p in page["players"]] == [
        ("Asha Rao", 100, False),
        ("Bela Rao", 0, True),
        ("Chitra Rao", 100, False),
        ("Typed Only", 100, False),
    ]
    # One empty space makes the total one too; the cash sheet still knows the sum.
    assert (page["total"], page["state"], page["lines"][0]["amount_open"]) == (300, "OPEN", True)
    assert cash_sheet(fest)["total"] == 300


def test_a_free_game_is_free_for_everyone_and_not_a_waiver(fest: Festival) -> None:  # noqa: F811
    me = _person("Asha Rao")
    _enter(me, _game(fest, "Alpha", fee=0)[SOLO])
    _waive(fest, me)
    assert list_invoices(fest)[0]["lines"][0]["amount_open"] is False
    assert cash_sheet(fest)["rows"] == []


# --- One fee for the whole team ---------------------------------------------------------------


def _team_fee_game(fest: Festival) -> EventCategory:  # noqa: F811
    return _game(fest, "Alpha", types=("TEAM",), fee_billing_basis_override="PER_TEAM")["TEAM"]


def test_a_freed_captain_passes_the_team_fee_on(fest: Festival) -> None:  # noqa: F811
    a, b, c = (_person(n) for n in ("Asha Rao", "Bela Rao", "Chitra Rao"))
    reg = _team(_team_fee_game(fest), a, b, c)
    _waive(fest, a)
    sheet = cash_sheet(fest)
    assert [(r["name"], r["amount"], r["waived"]) for r in sheet["rows"]] == [
        ("Asha Rao", 0, True),
        ("Bela Rao", 100, False),
    ]
    assert _sheet_agrees_with_invoices(fest) == 100
    page = my_invoice(fest, a, registration_id=reg.pk)
    assert page is not None and (page["total"], page["state"]) == (100, "TO_PAY")

    _waive(fest, b, c)
    assert _sheet_agrees_with_invoices(fest) == 0
    page = my_invoice(fest, a, registration_id=reg.pk)
    assert page is not None
    assert (page["total"], page["lines"][0]["amount_open"]) == (0, True)


def test_a_team_known_only_by_names_owes_its_one_fee_once(fest: Festival) -> None:  # noqa: F811
    _team(_team_fee_game(fest), "One Typed", "Two Typed", "Three Typed", captain=None)
    assert [i["total"] for i in list_invoices(fest, kind="TEAM")] == [100]
    assert cash_sheet(fest)["total"] == 100


def test_a_typed_name_carries_the_team_fee_when_everyone_else_is_freed(fest: Festival) -> None:  # noqa: F811
    a = _person("Asha Rao")
    _team(_team_fee_game(fest), a, "Typed Only")
    _waive(fest, a)
    assert [i["total"] for i in list_invoices(fest, kind="TEAM")] == [100]
    assert cash_sheet(fest)["total"] == 100


# --- Signing up -------------------------------------------------------------------------------


def test_the_sign_up_total_of_a_freed_person_is_zero(fest: Festival) -> None:  # noqa: F811
    client, me = _client("Asha Rao", phone="+919876543210")
    _waive(fest, me)
    sent = _send(fest, _game(fest, "Alpha")[SOLO], client=client, for_self=True)
    assert sent.status_code == 201, sent.content
    assert sent.json()["invoice"]["total"] == 0
    assert sent.json()["invoice"]["amount_open"] is True
    page = client.get(f"/api/v1/festivals/{fest.slug}/my-invoice/").json()
    assert page["total"] == 0 and all(line["amount_open"] for line in page["lines"])
    # The same sign-up without signing in is not known to be theirs.
    anon = _send(fest, _game(fest, "Beta")[SOLO], full_name="Someone Else", phone="9876500009")
    assert anon.json()["invoice"]["total"] == 100


# --- Story 2: nominations ---------------------------------------------------------------------


def _nominate(fest: Festival, **over: Any) -> TalentNomination:  # noqa: F811
    code = f"N{TalentNomination.objects.count()}"
    return TalentNomination.objects.create(
        festival=fest, reference_code=code, achievement_title=NOTE, **over
    )


def _review(client: APIClient, nom: TalentNomination, status: str, **over: Any) -> Any:
    url = f"/api/v1/talent-nominations/{nom.pk}/review/"
    res = client.post(url, {"status": status, **over}, format="json")
    assert res.status_code == 200, res.content
    return res


def test_an_approved_nomination_frees_the_linked_person(fest: Festival) -> None:  # noqa: F811
    org, _ = _client("Olga Org", "ORGANIZER")
    a, b = _person("Asha Rao"), _person("Bela Rao")
    game = _game(fest, "Alpha")[SOLO]
    _enter(a, game)
    _enter(b, game)
    nom = _nominate(fest, nominee_name="Asha Rao")

    _review(org, nom, "APPROVED")
    assert not FeeWaiver.objects.exists()  # Nobody is linked yet.
    _review(org, nom, "SHORTLISTED", linked_member_id=str(a.pk))
    assert not FeeWaiver.objects.exists()
    _review(org, nom, "APPROVED")
    _review(org, nom, "APPROVED")
    assert FeeWaiver.objects.get().member_id == a.pk
    assert _sheet_agrees_with_invoices(fest) == 100
    # It cannot be taken back on the people page: the approval is the reason.
    assert org.delete(_url(fest, a)).json()["code"] == "waiver_from_nomination"

    _review(org, nom, "APPROVED", linked_member_id=str(b.pk))
    assert FeeWaiver.objects.get().member_id == b.pk
    _review(org, nom, "APPROVED", linked_member_id=None)
    assert not FeeWaiver.objects.exists()


def test_refusing_later_ends_only_the_nominations_waiver(fest: Festival) -> None:  # noqa: F811
    org, _ = _client("Olga Org", "ORGANIZER")
    a = _person("Asha Rao")
    _enter(a, _game(fest, "Alpha")[SOLO])
    nom = _nominate(fest, linked_member=a)
    _review(org, nom, "APPROVED")
    assert _free(org, fest, a).status_code == 200
    assert len(people_of(fest)["people"][0]["waivers"]) == 2
    _review(org, nom, "REJECTED")
    assert FeeWaiver.objects.get().reason == "STUDIES"
    assert cash_sheet(fest)["total"] == 0
    org.delete(_url(fest, a))
    assert cash_sheet(fest)["total"] == 100


def test_winning_an_award_never_frees_anyone(fest: Festival) -> None:  # noqa: F811
    a = _person("Asha Rao")
    _enter(a, _game(fest, "Alpha")[SOLO])
    EventAward.objects.create(festival=fest, title="Best player", member=a, published=True)
    assert cash_sheet(fest)["total"] == 100


# --- Cards that turn out to be one person -----------------------------------------------------


@pytest.mark.parametrize("both", [False, True])
def test_joining_two_cards_keeps_the_waiver(fest: Festival, both: bool) -> None:  # noqa: F811
    org, _ = _client("Olga Org", "ORGANIZER")
    old, kept = _person("Asha Rao"), _person("Asha Raao")
    _enter(old, _game(fest, "Alpha")[SOLO])
    nom = _nominate(fest, linked_member=old)
    _review(org, nom, "APPROVED")
    _waive(fest, old, *([kept] if both else []))
    merge_guest_into_profile(old, kept, allow_guest_target=True)
    assert sorted(FeeWaiver.objects.values_list("member", "reason")) == [
        (kept.pk, "NOMINATION"),
        (kept.pk, "STUDIES"),
    ]
    assert cash_sheet(fest)["total"] == 0
    nom.refresh_from_db()
    assert nom.linked_member_id == kept.pk


# --- Who sees the reason ----------------------------------------------------------------------


def test_the_reason_is_in_no_public_or_member_answer(fest: Festival) -> None:  # noqa: F811
    client, me = _client("Asha Rao", phone="+919876543210")
    mate = _person("Bela Rao")
    pair = _game(fest, "Alpha", types=(PAIR,))[PAIR]
    reg = _team(pair, me, mate)
    _enter(me, _game(fest, "Beta", kind=ActivityModule.Kind.CULTURAL)[SOLO])
    FeeWaiver.objects.create(festival=fest, member=me, reason="OTHER", note=NOTE)
    FeeWaiver.objects.create(festival=fest, member=mate, reason="ACHIEVEMENT", note=NOTE)
    base = f"/api/v1/festivals/{fest.slug}/"
    pages = ["", "intake/options/", "participant-sheet/", "awards/"]
    mine = ["my-invoice/", f"my-invoice/?team={reg.pk}", "my-sheet-status/", *pages]
    seen = 0
    for who, paths in ((APIClient(), pages), (client, mine)):
        for path in paths:
            res = who.get(base + path)
            if res.status_code == 404 and path == "awards/":
                continue
            assert res.status_code == 200, (path, res.content)
            text = json.dumps(res.json(), ensure_ascii=False)
            for word in (NOTE, "ACHIEVEMENT", "waivers", '"reason"'):
                assert word not in text, path
            if who is not client:
                assert "waived" not in text and "no_fee" not in text
            seen += 1
    assert seen >= 9
    assert client.get("/api/v1/me/invoices/").status_code == 200
    assert client.get(base + "people/").status_code == 403


def test_staff_sheet_has_the_reason_and_the_cash_sheet_does_not(fest: Festival) -> None:  # noqa: F811
    org, _ = _client("Olga Org", "ORGANIZER")
    me = _person("Asha Rao")
    _enter(me, _game(fest, "Alpha")[SOLO])
    assert _free(org, fest, me, "OTHER", "=1+1").status_code == 200
    file = org.get(f"/api/v1/festivals/{fest.slug}/people/list.xlsx")
    rows = list(load_workbook(io.BytesIO(file.content)).active.iter_rows(values_only=True))
    why = next(i for i, title in enumerate(rows[0]) if str(title).startswith("Why no fee"))
    assert "=1+1" in rows[1][why] and rows[1][why - 1] == 0
    paper = org.get(f"/api/v1/festivals/{fest.slug}/cash-sheet/").json()
    assert (paper["total"], paper["rows"][0]["waived"]) == (0, True)
    assert "=1+1" not in json.dumps(paper) and "OTHER" not in json.dumps(paper)


def test_freeing_people_adds_no_question_per_person(
    fest: Festival,  # noqa: F811
    django_assert_max_num_queries: Any,
) -> None:
    game = _game(fest, "Alpha")[SOLO]
    people = [_person(f"Player {n:02d}") for n in range(30)]
    for p in people:
        _enter(p, game)
    _waive(fest, *people[:15])
    people_of(fest)  # makes the missing invoices
    with django_assert_max_num_queries(12):
        assert people_of(fest)["counts"]["no_fee"] == 15
    with django_assert_max_num_queries(12):
        assert cash_sheet(fest)["total"] == 1500
