"""Spec 032 Release B: marking invoices paid at the cash counter, and the money totals.

The organizing body takes the cash and gives its own paper receipt. Here staff only note that the
money came, how, and the number of that paper receipt (FR-032, FR-033).
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from accounts.models import MemberProfile
from core.history import record
from events.models import EntryInvoice, EntryPaymentStatus, EventRegistration, Festival
from events.services.invoices import ACTIVE, _Book, _make_missing, _make_missing_teams
from events.services.member_payments import profile_for_team_member
from events.services.payment_receipts import (
    ENTRY_UNIT_BASES,
    effective_fee_billing_basis,
    is_team_fee,
    team_payer_id,
)

VERIFIED = EntryPaymentStatus.Status.VERIFIED
PaidBy = EntryPaymentStatus.PaidBy


class CashDeskError(Exception):
    def __init__(self, code: str, http_status: int = 400, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status
        self.params = params


def _stamp() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _find(festival: Festival, number: str) -> EntryInvoice:
    invoice = (
        EntryInvoice.objects.select_related("merged_into", "member", "registration", "request")
        .filter(festival=festival, number=number.strip().upper())
        .first()
    )
    if invoice is None:
        raise CashDeskError("invoice_not_found", 404, number=number)
    return invoice.merged_into or invoice


def _units(festival: Festival, invoice: EntryInvoice) -> list[tuple[MemberProfile, Any]]:
    """Every fee the invoice covers, as ``(person, entry)``; one per person and game."""
    if invoice.request_id is not None:
        raise CashDeskError("invoice_waiting", 409, number=invoice.number)
    out: list[tuple[MemberProfile, EventRegistration]] = []
    if invoice.member is not None:
        book = _Book(festival, member_ids=[invoice.member.id])
        seen = set()
        for reg in book.of_member.get(invoice.member.id, []):
            key = book.unit(reg)
            if key not in seen:
                seen.add(key)
                out.append((invoice.member, reg))
        return out
    reg = (
        EventRegistration.objects.select_related("category__module", "team")
        .prefetch_related("team__members__member")
        .filter(pk=invoice.registration_id, status__in=ACTIVE)
        .first()
    )
    if reg is None or reg.team is None:
        return []
    places = list(reg.team.members.all())
    if is_team_fee(effective_fee_billing_basis(festival, reg.category.module), reg):
        payer = team_payer_id(reg)
        places = [p for p in places if p.member_id == payer][:1] if payer else places[:1]
    # Someone known only by name gets a card now, so that their payment can be kept.
    return [(p.member or profile_for_team_member(p), reg) for p in places]


def _row(festival: Festival, member: MemberProfile, reg: Any) -> EntryPaymentStatus | None:
    module = reg.category.module
    per_entry = effective_fee_billing_basis(festival, module) in ENTRY_UNIT_BASES
    return (
        EntryPaymentStatus.objects.select_for_update()
        .filter(
            festival=festival,
            member=member,
            module=module,
            registration=reg if per_entry else None,
        )
        .first()
    )


def due_entries(festival: Festival, invoice: EntryInvoice) -> dict[str, list[str]]:
    """What is still to pay on an invoice, as ``{entry id: [person ids]}``."""
    out: dict[str, list[str]] = {}
    for member, reg in _units(festival, invoice):
        module = reg.category.module
        basis = effective_fee_billing_basis(festival, module)
        if not int(module.entry_fee_amount or 0) or (
            is_team_fee(basis, reg) and team_payer_id(reg) not in (None, member.id)
        ):
            continue
        row = EntryPaymentStatus.objects.filter(
            festival=festival,
            member=member,
            module=module,
            registration=reg if basis in ENTRY_UNIT_BASES else None,
        ).first()
        if row is None or row.status != VERIFIED:
            out.setdefault(str(reg.pk), []).append(str(member.pk))
    return out


@transaction.atomic
def mark_paid(
    festival: Festival,
    *,
    actor: MemberProfile,
    numbers: Iterable[str],
    paid_by: str = PaidBy.CASH,
    paper_receipt_number: str = "",
    note: str = "",
) -> dict[str, int]:
    """Mark everything still due on these invoices as paid. What is paid already stays as it is."""
    # One counter at a time per event: two people marking the same invoice count it once.
    Festival.objects.select_for_update().get(pk=festival.pk)
    receipt = paper_receipt_number.strip()[:40]
    text = note.strip()[:300]
    now, total, games = timezone.now(), 0, 0
    marked: set[UUID] = set()
    for number in dict.fromkeys(n.strip().upper() for n in numbers):
        invoice = _find(festival, number)
        amount, names = 0, []
        for member, reg in _units(festival, invoice):
            module = reg.category.module
            fee = int(module.entry_fee_amount or 0)
            basis = effective_fee_billing_basis(festival, module)
            if fee == 0 or (
                is_team_fee(basis, reg) and team_payer_id(reg) not in (None, member.id)
            ):
                continue
            row = _row(festival, member, reg)
            if row is not None and row.status == VERIFIED:
                continue
            if row is None:
                row = EntryPaymentStatus(
                    festival=festival,
                    member=member,
                    module=module,
                    registration=reg if basis in ENTRY_UNIT_BASES else None,
                    version=0,
                )
            row.status = VERIFIED
            row.fee_amount_snapshot = fee
            row.paid_by = paid_by
            row.paper_receipt_number = receipt
            row.paid_at = now
            row.note = text or row.note
            row.updated_by = actor
            row.version += 1
            row.field_updated_at = {**(row.field_updated_at or {}), "status": _stamp()}
            row.save()
            amount += fee
            games += 1
            names.append(module.name)
        if amount == 0:
            continue
        marked.add(invoice.pk)
        total += amount
        record(
            actor,
            "invoice.marked_paid",
            "invoice",
            invoice.pk,
            _label(invoice),
            {
                "number": invoice.number,
                "amount": amount,
                "paid_by": paid_by,
                "games": sorted(set(names)),
            },
        )
    return {"invoices": len(marked), "games": games, "amount": total}


@transaction.atomic
def undo_paid(festival: Festival, *, actor: MemberProfile, number: str, reason: str) -> int:
    """Take back paid marks made here. A payment proved by a photo is revoked with its photo."""
    why = reason.strip()[:300]
    if not why:
        raise CashDeskError("reason_required")
    Festival.objects.select_for_update().get(pk=festival.pk)
    invoice = _find(festival, number)
    amount = 0
    for member, reg in _units(festival, invoice):
        row = _row(festival, member, reg)
        if row is None or row.status != VERIFIED or row.verified_receipt_id is not None:
            continue
        amount += int(row.fee_amount_snapshot or 0)
        row.status = EntryPaymentStatus.Status.UNVERIFIED
        row.clear_paid_mark()
        row.updated_by = actor
        row.version += 1
        row.field_updated_at = {**(row.field_updated_at or {}), "status": _stamp()}
        row.save()
    if amount == 0:
        raise CashDeskError("nothing_to_undo", 409)
    record(
        actor,
        "invoice.paid_mark_removed",
        "invoice",
        invoice.pk,
        _label(invoice),
        {"number": invoice.number, "amount": amount, "reason": why},
    )
    return amount


def _label(invoice: EntryInvoice) -> str:
    if invoice.member is not None:
        return invoice.member.full_name
    return invoice.registration.display_name if invoice.registration is not None else ""


def _bucket() -> dict[str, int]:
    return {"expected": 0, "cash": 0, "online": 0, "other": 0, "due": 0, "payers": 0, "unpaid": 0}


@dataclass(frozen=True)
class _Due:
    reg: EventRegistration
    kind: str  # "member", "name" for a player without a card, "team" for one fee per team
    who: Any
    amount: int
    paid: EntryPaymentStatus | None


def _dues(festival: Festival, book: _Book) -> Iterator[_Due]:
    """Every fee of the event once: who owes it, for which entry, and how it was paid."""
    seen: set[tuple[Any, ...]] = set()
    for reg in sorted(
        book.regs, key=lambda r: (r.category.module.display_order, r.category.module.name)
    ):
        module = reg.category.module
        if not module.entry_fee_amount:
            continue
        people: list[tuple[str, Any]] = []
        if reg.member_id is not None:
            people = [("member", reg.member_id)]
        elif reg.team is not None and is_team_fee(
            effective_fee_billing_basis(festival, module), reg
        ):
            payer = team_payer_id(reg)
            people = [("member", payer) if payer else ("team", reg.team_id)]
        elif reg.team is not None:
            people = [
                ("member", p.member_id) if p.member_id else ("name", p.id)
                for p in reg.team.members.all()
            ]
        for kind, who in people:
            unit = (kind, who, *book.unit(reg))
            if unit in seen:
                continue
            seen.add(unit)
            row = None
            if kind == "member":
                per_entry = book.unit(reg)[1] is not None
                row = (
                    book.by_reg.get((who, reg.id))
                    if per_entry
                    else book.by_module.get((who, module.id))
                )
            paid = row is not None and row.status == VERIFIED
            amount = int(module.entry_fee_amount)
            if row is not None and paid:
                amount = int(row.fee_amount_snapshot or 0) or amount
            yield _Due(reg, kind, who, amount, row if paid else None)


def cash_sheet(festival: Festival, module_ids: Collection[UUID] = ()) -> dict[str, Any]:
    """FR-030: a line for each person who still has to pay, cards or not. Its total is the
    ``due`` of the money totals."""
    book = _Book(festival)
    lines: dict[tuple[str, Any], dict[str, Any]] = {}
    first: dict[tuple[str, Any], EventRegistration] = {}
    for due in _dues(festival, book):
        module = due.reg.category.module
        if due.paid is not None or (module_ids and module.id not in module_ids):
            continue
        key = (due.kind, due.who)
        first.setdefault(key, due.reg)
        line = lines.setdefault(
            key,
            {
                "number": "",
                "name": "",
                "name_hi": "",
                "village_unit": "",
                "village_unit_hi": "",
                "team_name": "",
                "games": [],
                "amount": 0,
            },
        )
        line["amount"] += due.amount
        line["games"].append({"name": module.name, "name_hi": module.name_hi or ""})

    people = MemberProfile.objects.in_bulk([who for kind, who in lines if kind == "member"])
    numbers = _make_missing(festival, book)
    by_team = [first[key] for key in lines if key[0] != "member"]
    team_numbers = _make_missing_teams(festival, by_team)
    for key, line in lines.items():
        kind, who = key
        reg = first[key]
        if kind == "member":
            member = people[who]
            line.update(
                number=numbers[who].number if who in numbers else "",
                name=member.full_name,
                name_hi=member.full_name_hi or "",
                village_unit=member.village_unit or "",
                village_unit_hi=member.village_unit_hi or "",
            )
            continue
        assert reg.team is not None
        invoice = team_numbers.get(reg.id)
        line.update(number=invoice.number if invoice else "", team_name=reg.team.name)
        if kind == "team":
            line["name"], line["name_hi"] = reg.team.name, reg.team.name_hi or ""
            continue
        line["name"] = next(p.display_name for p in reg.team.members.all() if p.id == who)
        captain = reg.team.captain_member
        if captain is not None:
            line["village_unit"] = captain.village_unit or ""
            line["village_unit_hi"] = captain.village_unit_hi or ""
    rows = sorted(
        lines.values(),
        key=lambda r: (r["village_unit"].casefold(), r["name"].casefold(), r["number"]),
    )
    return {"rows": rows, "total": sum(r["amount"] for r in rows)}


def money_totals(festival: Festival) -> dict[str, Any]:
    """What is expected, came in and is still due. Everyone who owes counts, cards or not."""
    book = _Book(festival)
    games: dict[UUID, dict[str, Any]] = {}
    days: dict[tuple[str, str], dict[str, Any]] = {}
    whole = _bucket()
    zone = ZoneInfo(settings.COMMUNITY_TIME_ZONE)
    staff = MemberProfile.objects.in_bulk(
        {
            r.updated_by_id
            for r in [*book.by_module.values(), *book.by_reg.values()]
            if r.updated_by_id
        }
    )
    for due in _dues(festival, book):
        module, row, amount = due.reg.category.module, due.paid, due.amount
        game = games.setdefault(
            module.id,
            {
                "module_id": module.id,
                "module_name": module.name,
                "module_name_hi": module.name_hi,
                "fee": int(module.entry_fee_amount),
                **_bucket(),
            },
        )
        if row is not None:
            if row.verified_receipt_id is not None or row.paid_by == PaidBy.ONLINE:
                how = "online"
            else:
                how = "cash" if row.paid_by == PaidBy.CASH else "other"
            if how == "cash" and row.paid_at is not None:
                day = row.paid_at.astimezone(zone).date().isoformat()
                by = staff.get(row.updated_by_id) if row.updated_by_id else None
                line = days.setdefault(
                    (day, str(row.updated_by_id or "")),
                    {
                        "date": day,
                        "staff_name": by.full_name if by else "",
                        "amount": 0,
                        "games": 0,
                    },
                )
                line["amount"] += amount
                line["games"] += 1
        else:
            how = "due"
        for total in (whole, game):
            total["expected"] += amount
            total[how] += amount
            total["payers"] += 1
            total["unpaid"] += 0 if row is not None else 1
    return {
        "total": whole,
        "games": list(games.values()),
        "days": [days[k] for k in sorted(days)],
    }
