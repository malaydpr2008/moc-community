"""Spec 034: what approves itself (ADR 0005), linked children, and who opens an invoice."""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import GuardianLink, MemberProfile, RoleAssignment
from accounts.services.guests import merge_guest_into_profile
from core.models import HistoryEntry
from events.models import (
    EventRegistration,
    Festival,
    IdentityClaimRequest,
    Match,
    RegistrationRequest,
    Team,
    TeamMember,
)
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
PHONE = "+919876500001"
EMAIL = "asha@example.test"  # The account address of "Asha Rao" from _client.


def _parent() -> tuple[APIClient, MemberProfile]:
    return _client("Asha Rao", phone=PHONE)


def _card(fest: Festival, name: str, **over: Any) -> MemberProfile:  # noqa: F811
    card = MemberProfile.objects.create(
        full_name=name,
        is_guest_profile=True,
        **{"phone": PHONE, "email": EMAIL, "village_unit": "North", **over},
    )
    game = _game(fest, f"Game {uuid.uuid4().hex[:6]}")[SOLO]
    EventRegistration.objects.create(category=game, member=card)
    return card


def _ask(client: APIClient, fest: Festival, card: MemberProfile, relation: str = "SELF") -> Any:  # noqa: F811
    return client.post(
        f"/api/v1/festivals/{fest.slug}/identity-claims/",
        {"target_member_id": str(card.pk), "relation": relation},
        format="json",
    )


def _exists(card: MemberProfile) -> bool:
    return MemberProfile.objects.filter(pk=card.pk, deleted_at__isnull=True).exists()


# --- Both must match --------------------------------------------------------------------------


@pytest.mark.parametrize("relation", ["SELF", "CHILD"])
@pytest.mark.parametrize(
    ("card", "account"),
    [
        ({"phone": "+919876500002"}, {}),
        ({"phone": ""}, {}),
        ({"email": "other@example.test"}, {}),
        ({"email": ""}, {}),
        ({}, {"phone": "+919876500002"}),
        ({}, {"phone": ""}),
        ({"phone": ""}, {"phone": ""}),
        # The address typed into the profile proves nothing; only the account's own counts.
        ({"email": "typed@example.test"}, {"email": "typed@example.test"}),
    ],
)
def test_one_half_is_never_enough(
    fest: Festival,  # noqa: F811
    relation: str,
    card: dict[str, str],
    account: dict[str, str],
) -> None:
    client, me = _parent()
    for field, value in account.items():
        setattr(me, field, value)
    me.save()
    target = _card(fest, "Asha Rao", **card)
    res = _ask(client, fest, target, relation)
    assert (res.status_code, res.json()["status"]) == (201, "PENDING")
    assert _exists(target) and not GuardianLink.objects.exists()
    # The answer never says which half was wrong.
    assert set(res.json()) == {
        "id",
        "reference_code",
        "status",
        "relation",
        "target_member_id",
        "created_at",
    }
    assert client.get("/api/v1/me/invoices/").json()["cards"] == []


@pytest.mark.parametrize("phone", ["9876500001", "+91 98765 00001", "098765-00001"])
def test_this_is_me_joins_at_once_when_both_match(fest: Festival, phone: str) -> None:  # noqa: F811
    client, me = _parent()
    card = _card(fest, "आशा", phone=phone, email=EMAIL.upper())
    assert _ask(client, fest, card).json()["status"] == "APPROVED"
    assert not _exists(card)
    assert EventRegistration.objects.get().member_id == me.pk
    claim = IdentityClaimRequest.objects.get()
    assert (claim.auto_approved, claim.reviewed_by) == (True, None)
    told = HistoryEntry.objects.get(action="event.identity_claim.approved")
    assert told.changes["automatic"] is True and told.actor_id is None
    invoice = client.get(f"/api/v1/festivals/{fest.slug}/my-invoice/").json()
    assert (invoice["name"], invoice["total"]) == ("Asha Rao", 100)


def test_a_childs_card_is_never_joined_to_the_parent(fest: Festival) -> None:  # noqa: F811
    """A parent's phone and email are on the child's card too, so the name must be alike."""
    client, _ = _parent()
    child = _card(fest, "Rohan Rao")
    assert _ask(client, fest, child, "SELF").json()["status"] == "PENDING"
    assert _exists(child)
    # They notice, and choose "my child": the same request is approved now.
    assert _ask(client, fest, child, "CHILD").json()["status"] == "APPROVED"
    assert _exists(child)
    assert IdentityClaimRequest.objects.count() == 1
    child.refresh_from_db()
    assert child.user_id is None


def test_a_card_with_a_staff_role_waits(fest: Festival) -> None:  # noqa: F811
    client, me = _parent()
    card = _card(fest, "Asha Rao")
    RoleAssignment.objects.create(member=card, role=RoleAssignment.Role.SCORER)
    assert _ask(client, fest, card).json()["status"] == "PENDING"
    assert not RoleAssignment.objects.filter(member=me).exists()


def test_partners_and_opponents_wait(fest: Festival) -> None:  # noqa: F811
    client, me = _parent()
    doubles = _game(fest, "Net", types=(PAIR,))[PAIR]
    partner = _card(fest, "Asha Rao")
    team = Team.objects.create(category=doubles, name="Pair")
    for who in (me, partner):
        TeamMember.objects.create(team=team, member=who)
    EventRegistration.objects.create(category=doubles, team=team)
    assert _ask(client, fest, partner).json()["status"] == "PENDING"

    opponent = _card(fest, "Asha Rao")
    single = _game(fest, "Board")[SOLO]
    sides = [EventRegistration.objects.create(category=single, member=m) for m in (me, opponent)]
    Match.objects.create(
        category=single, side_a_registration=sides[0], side_b_registration=sides[1]
    )
    assert _ask(client, fest, opponent).json()["status"] == "PENDING"


def test_a_person_with_an_account_cannot_be_claimed(fest: Festival) -> None:  # noqa: F811
    client, _ = _parent()
    _, other = _client("Bina Rao", phone=PHONE, email=EMAIL)
    EventRegistration.objects.create(category=_game(fest, "Alpha")[SOLO], member=other)
    for relation in ("SELF", "CHILD"):
        res = _ask(client, fest, other, relation)
        assert (res.status_code, res.json()["code"]) == (409, "already_claimed")


def test_adding_the_phone_number_later_approves_the_waiting_request(fest: Festival) -> None:  # noqa: F811
    client, me = _parent()
    me.phone = ""
    me.save()
    card = _card(fest, "Asha Rao")
    assert _ask(client, fest, card).json()["status"] == "PENDING"
    assert _ask(client, fest, card).json()["code"] == "duplicate_pending_claim"
    me.phone = PHONE
    me.save()
    assert _ask(client, fest, card).json()["status"] == "APPROVED"


# --- An email from a public form ----------------------------------------------------------------


def test_a_strangers_sign_up_never_opens_somebody_elses_card(fest: Festival) -> None:  # noqa: F811
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    victim = _card(fest, "Bina Rao", phone="+919876500009", email="")
    game = _game(fest, "Alpha")[SOLO]
    # The stranger signs up in Bina's name with Bina's phone and the stranger's own email.
    res = _send(fest, game, full_name="Bina Rao", phone="9876500009", email="stranger@example.test")
    assert res.status_code == 201
    req = RegistrationRequest.objects.get()
    assert req.status == "WAITING"
    done = staff.post(
        f"/api/v1/requests/{req.id}/merge/", {"target_member_id": str(victim.id)}, format="json"
    )
    assert done.status_code == 200, done.content
    victim.refresh_from_db()
    assert victim.email == ""
    thief, _ = _client("stranger Bina Rao", phone="+919876500009")
    for relation in ("SELF", "CHILD"):
        assert _ask(thief, fest, victim, relation).json()["status"] == "PENDING"


def test_joining_two_cards_drops_an_email_from_a_public_form(fest: Festival) -> None:  # noqa: F811
    assert _send(fest, _game(fest, "Alpha")[SOLO], email="stranger@example.test").status_code == 201
    typed = MemberProfile.objects.get(full_name="Asha Rao")
    assert typed.email == "stranger@example.test"
    known = _card(fest, "Asha Rao", email="")
    merge_guest_into_profile(typed, known, allow_guest_target=True)
    known.refresh_from_db()
    assert known.email == ""
    staffs = _card(fest, "Asha Rao", email="given@example.test")
    merge_guest_into_profile(staffs, known, allow_guest_target=True)
    known.refresh_from_db()
    assert known.email == "given@example.test"


def test_a_parent_who_signed_up_a_child_gets_the_invoice_with_a_tap(fest: Festival) -> None:  # noqa: F811
    sent = _send(
        fest,
        _game(fest, "Alpha")[SOLO],
        full_name="Rohan Rao",
        phone="",
        email=EMAIL,
        is_on_behalf=True,
        submitted_by_name="Asha Rao",
        submitted_by_phone=PHONE[3:],
    )
    assert sent.status_code == 201, sent.content
    client, _ = _parent()
    page = client.get("/api/v1/me/invoices/").json()
    assert [(c["name"], c["maybe_me"]) for c in page["cards"]] == [("Rohan Rao", False)]
    assert "phone" not in page["cards"][0] and "email" not in page["cards"][0]
    child = MemberProfile.objects.get(full_name="Rohan Rao")
    assert _ask(client, fest, child, "CHILD").json()["status"] == "APPROVED"
    page = client.get("/api/v1/me/invoices/").json()
    assert page["cards"] == []
    mine, theirs = page["people"]
    assert mine["events"] == [] and mine["link_id"] is None
    assert (theirs["name"], theirs["events"][0]["total"]) == ("Rohan Rao", 100)
    assert theirs["events"][0]["number"] == sent.json()["invoice"]["number"]


# --- Linked children ----------------------------------------------------------------------------


def test_a_link_opens_the_childs_invoice_until_it_is_removed(fest: Festival) -> None:  # noqa: F811
    client, me = _parent()
    child = _card(fest, "Rohan Rao")
    _ask(client, fest, child, "CHILD")
    url = f"/api/v1/festivals/{fest.slug}/my-invoice/"
    which = {"member_id": str(child.pk)}
    assert client.get(url, which).json()["name"] == "Rohan Rao"
    assert client.get(url).status_code == 404  # The parent has no entry of their own.
    other, _ = _client("Other Member")
    assert other.get(url, which).status_code == 404
    link = GuardianLink.objects.get(guardian=me)
    assert other.delete(f"/api/v1/me/children/{link.pk}/").status_code == 404
    assert client.delete(f"/api/v1/me/children/{link.pk}/").status_code == 204
    assert client.get(url, which).status_code == 404
    assert EventRegistration.objects.filter(member=child).exists()
    assert HistoryEntry.objects.filter(action="member.child_unlinked", actor=me).exists()
    # Linking it again is a new request.
    assert _ask(client, fest, child, "CHILD").json()["status"] == "APPROVED"
    assert _ask(client, fest, child, "CHILD").json()["code"] == "already_linked"


def test_staff_see_what_approved_itself_and_can_remove_the_link(fest: Festival) -> None:  # noqa: F811
    client, _ = _parent()
    child = _card(fest, "Rohan Rao")
    _ask(client, fest, child, "CHILD")
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    listed = staff.get(
        f"/api/v1/festivals/{fest.slug}/identity-claims/", {"status": "APPROVED"}
    ).json()["results"]
    assert [(c["auto_approved"], c["relation"], c["is_linked"]) for c in listed] == [
        (True, "CHILD", True)
    ]
    url = f"/api/v1/identity-claims/{listed[0]['id']}/unlink/"
    assert client.post(url).status_code == 403
    assert staff.post(url).status_code == 204
    assert not GuardianLink.objects.exists()


def test_two_parents_may_link_one_child_and_staff_may_approve_by_hand(fest: Festival) -> None:  # noqa: F811
    staff, organizer = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    first, _ = _parent()
    second, two = _client("Mohan Rao", phone="+919876500055")
    child = _card(fest, "Rohan Rao")
    assert _ask(first, fest, child, "CHILD").json()["status"] == "APPROVED"
    waiting = _ask(second, fest, child, "CHILD").json()
    assert waiting["status"] == "PENDING"
    res = staff.post(f"/api/v1/identity-claims/{waiting['id']}/approve/", {}, format="json")
    assert (res.status_code, res.json()["auto_approved"]) == (200, False)
    assert _exists(child)
    link = GuardianLink.objects.get(guardian=two)
    assert (link.approved_by, link.auto_approved) == (organizer, False)


def test_a_link_follows_the_child_when_two_cards_are_joined(fest: Festival) -> None:  # noqa: F811
    client, me = _parent()
    child, copy = _card(fest, "Rohan Rao"), _card(fest, "Rohan Rao")
    _ask(client, fest, child, "CHILD")
    merge_guest_into_profile(child, copy, allow_guest_target=True)
    assert GuardianLink.objects.get(guardian=me).child_id == copy.pk
    mine = client.get("/api/v1/me/invoices/").json()["people"]
    assert mine[1]["events"][0]["total"] == 200


# --- Amounts agree, and nothing private -----------------------------------------------------------


def test_the_cash_sheet_total_is_the_sum_of_the_invoices(fest: Festival) -> None:  # noqa: F811
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    game = _game(fest, "Net", types=(SOLO, PAIR))
    a, b = _card(fest, "One Person"), _card(fest, "Two Person")
    team = Team.objects.create(category=game[PAIR], name="Pair")
    for who in (a, b):
        TeamMember.objects.create(team=team, member=who)
    EventRegistration.objects.create(category=game[PAIR], team=team)
    EventRegistration.objects.create(category=game[SOLO], member=a)
    base = f"/api/v1/festivals/{fest.slug}"
    rows = staff.get(f"{base}/invoices/").json()["results"]
    assert sum(r["total"] for r in rows) == staff.get(f"{base}/cash-sheet/").json()["total"] == 400


def test_profile_and_cash_sheet_answers_hold_no_private_details(fest: Festival) -> None:  # noqa: F811
    secrets = {"father_or_spouse_name": "Secret Father", "district": "Secret District"}
    client, _ = _parent()
    child = _card(fest, "Rohan Rao", **secrets)
    _card(fest, "Asha Rao", **secrets)
    _ask(client, fest, child, "CHILD")
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    base = f"/api/v1/festivals/{fest.slug}"
    for res in (
        client.get("/api/v1/me/invoices/"),
        client.get(f"{base}/my-invoice/", {"member_id": str(child.pk)}),
        staff.get(f"{base}/invoices/"),
        staff.get(f"{base}/cash-sheet/"),
    ):
        assert (res.status_code, res["Cache-Control"]) == (200, "private, no-store")
        for secret in (PHONE[3:], EMAIL, *secrets.values()):
            assert secret not in json.dumps(res.json(), ensure_ascii=False)


def test_an_old_phone_may_still_send_a_payment_tick(fest: Festival) -> None:  # noqa: F811
    """A change queued offline before the update is accepted, and changes nothing else."""
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    game = _game(fest, "Alpha")[SOLO]
    assert _send(fest, game).status_code == 201
    req = RegistrationRequest.objects.get()
    res = staff.post(
        "/api/v1/sync/push/",
        {
            "mutations": [
                {
                    "mutation_id": str(uuid.uuid4()),
                    "entity_type": "RegistrationRequest",
                    "entity_id": str(req.id),
                    "operation": "UPSERT",
                    "base_version": req.version,
                    "payload": {"action": "undo", "confirm_payment": True},
                    "field_timestamps": {"status": timezone.now().isoformat()},
                }
            ]
        },
        format="json",
    )
    assert res.json()["results"][0]["status"] == "APPLIED", res.content
    assert not EventRegistration.objects.exists()


def test_removing_an_entry_needs_no_second_yes_and_ends_its_fee(fest: Festival) -> None:  # noqa: F811
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    card = _card(fest, "Rohan Rao")
    sheet = f"/api/v1/festivals/{fest.slug}/cash-sheet/"
    assert staff.get(sheet).json()["total"] == 100
    reg = EventRegistration.objects.get(member=card)
    assert staff.delete(f"/api/v1/registrations/{reg.pk}/").status_code == 204
    assert not EventRegistration.objects.filter(pk=reg.pk).exists()
    assert staff.get(sheet).json() == {"rows": [], "total": 0}
