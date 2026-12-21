"""Spec 028 (T061/T062): pairing two players loses no payment, answer or rules acceptance."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import RoleAssignment
from accounts.services.guests import create_guest_profile, merge_guest_into_profile
from events.models import (
    EntryPaymentStatus,
    EventRegistration,
    Festival,
    PaymentReceipt,
    PaymentReceiptTarget,
    Team,
    TeamMember,
)
from events.services.payment_receipts import approve_payment_receipt
from events.tests.test_registration_excel import (
    _setup_excel_festival,
    _upload,
    _user_client,
    _xlsx_bytes,
)

ROUTES = ["combine", "sheet", "excel", "excel_reactivate"]
BASES = [Festival.FeeBillingBasis.PER_ACTIVITY, Festival.FeeBillingBasis.PER_ENTRY]
PROMPTS = [
    {
        "key": "size",
        "label": "Kit size",
        "label_hi": "किट का नाप",
        "kind": "choice",
        "choices": [
            {"value": "s", "label": "Small", "label_hi": "छोटा"},
            {"value": "l", "label": "Large", "label_hi": "बड़ा"},
        ],
        "required": True,
        "is_public": False,
    }
]


def _env(basis: str) -> dict[str, Any]:
    env = _setup_excel_festival(slug="pair-carry")
    fest, cat = env["festival"], env["cats"]["b_men_open_d"]
    fest.fee_billing_basis = basis
    fest.is_published = True
    fest.save()
    module = cat.module
    module.entry_fee_amount = 100
    module.intake_prompts = PROMPTS
    module.rules_declaration_required = True
    module.save()
    client, admin = _user_client("pair@samaj.test", "Pair Admin", RoleAssignment.Role.ADMIN)
    env.update(cat=cat, module=module, client=client, admin=admin)
    return env


def _single(
    env: dict[str, Any], name: str, phone: str, *, size: str, accepted: bool = True
) -> EventRegistration:
    member = create_guest_profile(full_name=name, phone=f"+91{phone}", gender="MALE")
    return EventRegistration.objects.create(
        category=env["cat"],
        member=member,
        needs_partner=True,
        custom_intake_responses={"size": size},
        rules_declaration_accepted_at=timezone.now() if accepted else None,
    )


def _pay(env: dict[str, Any], reg: EventRegistration, code: str, status: str) -> PaymentReceipt:
    """A receipt for this entry, and its private payment status."""
    fest = env["festival"]
    per_entry = fest.fee_billing_basis == Festival.FeeBillingBasis.PER_ENTRY
    verified = status == EntryPaymentStatus.Status.VERIFIED
    receipt = PaymentReceipt.objects.create(
        festival=fest,
        reference_code=code,
        status=PaymentReceipt.Status.VERIFIED if verified else PaymentReceipt.Status.PENDING,
    )
    PaymentReceiptTarget.objects.create(
        receipt=receipt, member=reg.member, registration=reg, module=env["module"]
    )
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=reg.member,
        module=env["module"],
        registration=reg if per_entry else None,
        status=status,
        fee_amount_snapshot=100,
        verified_receipt=receipt if verified else None,
    )
    return receipt


def _pair(env: dict[str, Any], route: str, a: EventRegistration, b: EventRegistration):  # noqa: ANN202
    slug, cat, client = env["festival"].slug, env["cat"], env["client"]
    if route == "combine":
        res = client.post(
            f"/api/v1/categories/{cat.id}/pairs/combine/",
            {"registration_a_id": str(a.id), "registration_b_id": str(b.id)},
            format="json",
        )
    elif route == "sheet":
        res = client.patch(
            f"/api/v1/festivals/{slug}/participant-sheet/{a.id}/direct-edit/",
            {"partner_registration_id": str(b.id)},
            format="json",
        )
    else:
        if route == "excel_reactivate":
            team = Team.objects.create(category=cat, name="Old pair")
            for reg in (a, b):
                TeamMember.objects.create(team=team, member=reg.member)
            EventRegistration.objects.create(
                category=cat, team=team, status=EventRegistration.Status.WITHDRAWN
            )
        head = "Game / Activity|Play Format|Group|Age Tier|Player Name|Partner / Team|Status"
        names = [(a.member, b.member), (b.member, a.member)]
        rows = [
            ["Badminton", "Doubles", "Men", "Open", p.full_name, q.full_name, "Registered"]
            + [p.phone[-10:]]
            for p, q in names
        ]
        sheet = _xlsx_bytes([[*head.split("|"), "Mobile No."], *rows])
        res = client.post(
            f"/api/v1/festivals/{slug}/registrations/import/commit/",
            {"file": _upload(sheet)},
            format="multipart",
        )
    assert res.status_code in (200, 201), res.content
    pair = EventRegistration.objects.get(category=cat, status="REGISTERED")
    assert pair.team is not None
    assert set(pair.team.members.values_list("member_id", flat=True)) == {a.member_id, b.member_id}
    return pair


def _sheet_entry(env: dict[str, Any], client: Any, pair: EventRegistration) -> dict[str, Any]:
    res = client.get(f"/api/v1/festivals/{env['festival'].slug}/participant-sheet/")
    assert res.status_code == 200, res.content
    return next(r for r in res.json()["rows"] if r["registration_id"] == str(pair.id))


@pytest.mark.django_db
@pytest.mark.parametrize("basis", BASES)
@pytest.mark.parametrize("route", ROUTES)
def test_payments_and_receipts_stay_with_their_player(route: str, basis: str) -> None:
    env = _env(basis)
    a = _single(env, "Pair One", "9876811001", size="s")
    b = _single(env, "Pair Two", "9876811002", size="s")
    paid = _pay(env, a, "PAY-A", EntryPaymentStatus.Status.VERIFIED)
    waiting = _pay(env, b, "PAY-B", EntryPaymentStatus.Status.PENDING)

    pair = _pair(env, route, a, b)

    unit = pair.id if basis == Festival.FeeBillingBasis.PER_ENTRY else None
    rows = {r.member_id: r for r in EntryPaymentStatus.objects.all()}
    assert {r.registration_id for r in rows.values()} == {unit}
    assert rows[a.member_id].status == "VERIFIED"
    assert rows[a.member_id].verified_receipt_id == paid.id
    assert rows[b.member_id].status == "PENDING"
    assert set(PaymentReceiptTarget.objects.values_list("member_id", "registration_id")) == {
        (a.member_id, pair.id),
        (b.member_id, pair.id),
    }

    # The waiting receipt can still be approved, for the right player and entry.
    approve_payment_receipt(waiting.id, actor=env["admin"])
    after = EntryPaymentStatus.objects.get(member_id=b.member_id)
    assert (after.status, after.registration_id) == ("VERIFIED", unit)
    assert EntryPaymentStatus.objects.count() == 2


@pytest.mark.django_db
@pytest.mark.parametrize("route", ROUTES)
def test_answers_and_rules_are_kept_and_stay_private(route: str) -> None:
    env = _env(Festival.FeeBillingBasis.PER_ACTIVITY)
    a = _single(env, "Pair One", "9876811001", size="s")
    b = _single(env, "Pair Two", "9876811002", size="l")

    pair = _pair(env, route, a, b)

    assert pair.custom_intake_responses == {"size": "s"}
    assert pair.rules_declaration_accepted_at is not None
    assert "Pair Two – Kit size: Large" in pair.notes
    staff_row = _sheet_entry(env, env["client"], pair)
    assert "Kit size" in str(staff_row)
    public = APIClient().get(f"/api/v1/festivals/{env['festival'].slug}/participant-sheet/")
    assert str(pair.id) in public.content.decode()
    for private in ("Kit size", "Large", "किट का नाप", "rules_declaration_accepted_at"):
        assert private not in public.content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("route", ROUTES)
def test_the_pair_accepted_the_rules_only_when_both_players_did(route: str) -> None:
    env = _env(Festival.FeeBillingBasis.PER_ACTIVITY)
    a = _single(env, "Pair One", "9876811001", size="s")
    b = _single(env, "Pair Two", "9876811002", size="s", accepted=False)
    pair = _pair(env, route, a, b)
    assert pair.rules_declaration_accepted_at is None
    assert "Rules accepted only by Pair One" in pair.notes
    assert "Kit size" not in pair.notes  # The same answer is not repeated.


@pytest.mark.django_db
def test_merging_a_guest_fills_the_kept_entrys_empty_answers() -> None:
    env = _env(Festival.FeeBillingBasis.PER_ACTIVITY)
    guest_entry = _single(env, "Ravi Guest", "9876811003", size="l")
    _, member = _user_client("ravi@samaj.test", "Ravi Member", gender="MALE")
    kept = EventRegistration.objects.create(
        category=env["cat"], member=member, needs_partner=True, custom_intake_responses={"size": ""}
    )
    merge_guest_into_profile(guest_entry.member, member)
    kept.refresh_from_db()
    assert kept.custom_intake_responses == {"size": "l"}
    assert kept.rules_declaration_accepted_at == guest_entry.rules_declaration_accepted_at


@pytest.mark.django_db
def test_merging_a_guest_never_replaces_the_kept_entrys_own_answers() -> None:
    env = _env(Festival.FeeBillingBasis.PER_ACTIVITY)
    guest_entry = _single(env, "Ravi Guest", "9876811003", size="l")
    _, member = _user_client("ravi@samaj.test", "Ravi Member", gender="MALE")
    earlier = timezone.now() - timedelta(days=2)
    kept = EventRegistration.objects.create(
        category=env["cat"],
        member=member,
        needs_partner=True,
        custom_intake_responses={"size": "s"},
        rules_declaration_accepted_at=earlier,
    )
    merge_guest_into_profile(guest_entry.member, member)
    kept.refresh_from_db()
    assert kept.custom_intake_responses == {"size": "s"}
    assert kept.rules_declaration_accepted_at == earlier
