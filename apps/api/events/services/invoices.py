"""Spec 032: the invoice a person or a team shows at the cash counter.

An invoice stores no amounts. What it shows is worked out each time from the entries, the fees
and the payment statuses, so it always agrees with the staff fee list. It is a request for
payment, not a receipt: the organizing body takes the cash and gives its own paper receipt.

Never add phone, age, birth date, father's name or district to a payload here (FR-005).
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Iterable
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Q

from accounts.models import MemberProfile
from accounts.services.guests import CLAIM_ALPHABET
from core.history import record
from events.models import (
    ActivityModule,
    EntryInvoice,
    EntryPaymentStatus,
    EventCategory,
    EventRegistration,
    Festival,
    RegistrationRequest,
)
from events.services.payment_receipts import (
    ENTRY_UNIT_BASES,
    effective_fee_billing_basis,
    index_entry_payment_statuses,
    is_team_fee,
    team_payer_id,
)

ACTIVE = (EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN)
VERIFIED = EntryPaymentStatus.Status.VERIFIED

WAITING = "WAITING"
NOT_PAID = "NOT_PAID"
PAID = "PAID"
FREE = "FREE"
CANCELLED = "CANCELLED"


# --- Finding and making invoices -------------------------------------------------------------


def _new_number() -> str:
    for _ in range(30):
        number = "INV-" + "".join(secrets.choice(CLAIM_ALPHABET) for _ in range(6))
        if not EntryInvoice.objects.filter(number=number).exists():
            return number
    raise RuntimeError("Unable to generate a unique invoice number.")


def invoice_for_member(
    festival: Festival, member: MemberProfile, *, number: str = ""
) -> EntryInvoice:
    """The person's one invoice for the event; its number never changes (FR-002)."""
    found, _ = EntryInvoice.objects.get_or_create(
        festival=festival, member=member, defaults={"number": number or _new_number()}
    )
    return found


def invoice_for_team(registration: EventRegistration) -> EntryInvoice:
    found, _ = EntryInvoice.objects.get_or_create(
        registration=registration,
        defaults={
            "festival_id": registration.category.module.festival_id,
            "number": _new_number(),
        },
    )
    return found


def invoice_for_request(req: RegistrationRequest) -> EntryInvoice | None:
    """The invoice of a sign-up. It uses the sign-up's own number, so people keep one number."""
    if req.request_type == RegistrationRequest.RequestType.CORRECTION or not req.items:
        return None
    own = EntryInvoice.objects.filter(number=req.reference_code).first()
    if own is not None:
        return own
    if req.status == RegistrationRequest.Status.AUTO_ADDED and req.matched_member is not None:
        return invoice_for_member(req.festival, req.matched_member, number=req.reference_code)
    return EntryInvoice.objects.create(
        festival=req.festival, number=req.reference_code, request=req
    )


def _join_into(source: EntryInvoice, kept: EntryInvoice) -> None:
    """The old link and number stay, and open the kept invoice."""
    if source.pk == kept.pk:
        return
    EntryInvoice.objects.filter(merged_into=source).update(merged_into=kept)
    source.member = None
    source.registration = None
    source.request = None
    source.merged_into = kept
    source.save(update_fields=["member", "registration", "request", "merged_into", "updated_at"])


def settle_request_invoice(req: RegistrationRequest) -> None:
    """After approving or joining a sign-up, its invoice belongs to the person."""
    if req.matched_member is None:
        return
    invoice = EntryInvoice.objects.filter(request=req).first()
    if invoice is None:
        return
    existing = EntryInvoice.objects.filter(festival=req.festival, member=req.matched_member).first()
    if existing is not None:
        _join_into(invoice, existing)
        return
    invoice.request = None
    invoice.member = req.matched_member
    invoice.save(update_fields=["request", "member", "updated_at"])


def move_member_invoices(source: MemberProfile, target: MemberProfile) -> None:
    """When two profiles turn out to be one person, both links open the same invoice."""
    for invoice in EntryInvoice.objects.filter(member=source):
        kept = EntryInvoice.objects.filter(festival_id=invoice.festival_id, member=target).first()
        if kept is None:
            invoice.member = target
            invoice.save(update_fields=["member", "updated_at"])
        else:
            _join_into(invoice, kept)


def move_team_invoice(source: EventRegistration, target: EventRegistration) -> None:
    """A team entry was replaced by another one (for example two copies were joined)."""
    invoice = EntryInvoice.objects.filter(registration=source).first()
    if invoice is None or source.pk == target.pk:
        return
    kept = EntryInvoice.objects.filter(registration=target).first()
    if kept is None:
        invoice.registration = target
        invoice.save(update_fields=["registration", "updated_at"])
    else:
        _join_into(invoice, kept)


def is_entered(festival: Festival, member: MemberProfile) -> bool:
    return (
        EventRegistration.objects.filter(category__module__festival=festival, status__in=ACTIVE)
        .filter(Q(member=member) | Q(team__members__member=member))
        .exists()
    )


def find_by_token(token: str) -> EntryInvoice | None:
    invoice = (
        EntryInvoice.objects.select_related("merged_into").filter(token=token).first()
        if token
        else None
    )
    return invoice.merged_into if invoice is not None and invoice.merged_into_id else invoice


# --- Working out what is owed ----------------------------------------------------------------


class _Book:
    """Entries and payments of one event, loaded once, so a list does not query per person."""

    def __init__(self, festival: Festival, *, member_ids: Iterable[UUID] | None = None) -> None:
        self.festival = festival
        regs = EventRegistration.objects.filter(
            category__module__festival=festival, status__in=ACTIVE
        )
        statuses = EntryPaymentStatus.objects.filter(festival=festival)
        if member_ids is not None:
            ids = list(member_ids)
            regs = regs.filter(Q(member_id__in=ids) | Q(team__members__member_id__in=ids))
        self.regs = list(
            regs.select_related("category__module", "member", "team")
            .prefetch_related("team__members__member")
            .distinct()
        )
        if member_ids is not None:
            # Teammates' payments are needed for the team lists of a captain.
            people = set(ids)
            for reg in self.regs:
                if reg.team is not None:
                    people |= {p.member_id for p in reg.team.members.all() if p.member_id}
            statuses = statuses.filter(member_id__in=people)
        self.by_module, self.by_reg = index_entry_payment_statuses(list(statuses))
        self.of_member: dict[UUID, list[EventRegistration]] = {}
        for reg in self.regs:
            if reg.member_id is not None:
                self.of_member.setdefault(reg.member_id, []).append(reg)
            elif reg.team is not None:
                for place in reg.team.members.all():
                    if place.member_id is not None:
                        self.of_member.setdefault(place.member_id, []).append(reg)

    def owed(self, member_id: UUID | None, reg: EventRegistration) -> tuple[int, bool, bool]:
        """``(amount, paid, owes)`` for one person in one entry.

        A paid amount is the fee saved when it was paid, so a later fee change never alters it.
        """
        module = reg.category.module
        fee = int(module.entry_fee_amount or 0)
        basis = effective_fee_billing_basis(self.festival, module)
        if is_team_fee(basis, reg):
            payer = team_payer_id(reg)
            if member_id != payer:
                return 0, False, False
        row = None
        if member_id is not None:
            row = (
                self.by_reg.get((member_id, reg.id))
                if basis in ENTRY_UNIT_BASES
                else self.by_module.get((member_id, module.id))
            )
        if row is not None and row.status == VERIFIED:
            return int(row.fee_amount_snapshot or 0) or fee, True, True
        return fee, False, fee > 0

    def unit(self, reg: EventRegistration) -> tuple[UUID, UUID | None]:
        """Singles and doubles of one game are one fee, unless the fee is per entry."""
        basis = effective_fee_billing_basis(self.festival, reg.category.module)
        return (reg.category.module_id, reg.id if basis in ENTRY_UNIT_BASES else None)


def _group(category: EventCategory) -> dict[str, Any]:
    return {"name": category.name, "name_hi": category.name_hi}


def _fee_changed(invoice: EntryInvoice, module: ActivityModule) -> bool:
    """The fee was changed after this invoice was given out."""
    stamp = str((module.field_updated_at or {}).get("entry_fee_amount") or "")
    return bool(stamp) and stamp > invoice.created_at.isoformat().replace("+00:00", "Z")


def _line(module: ActivityModule, *, amount: int, paid: bool, owes: bool) -> dict[str, Any]:
    return {
        "module_name": module.name,
        "module_name_hi": module.name_hi,
        "groups": [],
        "team_name": "",
        "looking_for": "",
        "amount": amount if (paid or owes) else 0,
        "state": PAID if paid else NOT_PAID if owes else FREE,
        "fee_changed": False,
    }


def _member_lines(
    book: _Book, member_id: UUID, invoice: EntryInvoice | None = None
) -> list[dict[str, Any]]:
    lines: dict[tuple[UUID, UUID | None], dict[str, Any]] = {}
    regs = sorted(
        book.of_member.get(member_id, []),
        key=lambda r: (r.category.module.display_order, r.category.module.name, str(r.id)),
    )
    for reg in regs:
        key = book.unit(reg)
        line = lines.get(key)
        if line is None:
            amount, paid, owes = book.owed(member_id, reg)
            line = _line(reg.category.module, amount=amount, paid=paid, owes=owes)
            line["fee_changed"] = (
                invoice is not None
                and owes
                and not paid
                and _fee_changed(invoice, reg.category.module)
            )
            lines[key] = line
        line["groups"].append(_group(reg.category))
        if reg.team is not None and not line["team_name"]:
            line["team_name"] = reg.team.name
        if reg.needs_partner:
            line["looking_for"] = (
                "PARTNER" if reg.category.entry_type == EventCategory.EntryType.DOUBLES else "TEAM"
            )
    return list(lines.values())


def _team_block(book: _Book, reg: EventRegistration) -> dict[str, Any]:
    """Every player of a pair or team with their fee, so one person can pay for all."""
    team = reg.team
    assert team is not None
    module = reg.category.module
    players: list[dict[str, Any]] = []
    places = sorted(
        team.members.all(),
        key=lambda p: (p.member_id != team.captain_member_id, p.display_name.casefold()),
    )
    for place in places:
        amount, paid, owes = book.owed(place.member_id, reg)
        players.append(
            {
                "name": place.display_name,
                "name_hi": (place.member.full_name_hi or "") if place.member else "",
                "captain": bool(place.member_id) and place.member_id == team.captain_member_id,
                "amount": amount if (paid or owes) else 0,
                "state": PAID if paid else NOT_PAID if owes else FREE,
            }
        )
    return {
        "name": team.name,
        "name_hi": team.name_hi or "",
        "module_name": module.name,
        "module_name_hi": module.name_hi,
        "group": _group(reg.category),
        "players": players,
        "number": "",
        "token": "",
        **_totals(players),
    }


def _totals(rows: list[dict[str, Any]]) -> dict[str, int]:
    total = sum(r["amount"] for r in rows)
    paid = sum(r["amount"] for r in rows if r["state"] == PAID)
    return {"total": total, "paid_amount": paid, "balance_due": total - paid}


def _photo_state(book: _Book, pairs: Iterable[tuple[UUID, EventRegistration]]) -> dict[str, str]:
    """Spec 033: is a payment photo waiting for staff, or was the last one refused (and why)?"""
    found: dict[str, str] = {"photo_state": "", "photo_note": ""}
    for member_id, reg in pairs:
        module = reg.category.module
        per_entry = effective_fee_billing_basis(book.festival, module) in ENTRY_UNIT_BASES
        row = (
            book.by_reg.get((member_id, reg.id))
            if per_entry
            else book.by_module.get((member_id, module.id))
        )
        if row is None:
            continue
        if row.status == EntryPaymentStatus.Status.PENDING:
            return {"photo_state": "WAITING", "photo_note": ""}
        if row.status == EntryPaymentStatus.Status.REJECTED:
            found = {"photo_state": "REFUSED", "photo_note": row.note}
    return found


def _state(rows: list[dict[str, Any]], totals: dict[str, int]) -> str:
    if not rows:
        return CANCELLED
    if totals["total"] == 0:
        return FREE
    return PAID if totals["balance_due"] == 0 else NOT_PAID


def event_payload(festival: Festival) -> dict[str, Any]:
    return {
        "slug": festival.slug,
        "title": festival.title,
        "title_hi": festival.title_hi,
        "start_date": festival.start_date,
        "end_date": festival.end_date,
        "venue": festival.venue,
        "venue_hi": festival.venue_hi,
        "organizer_name": festival.organizer_name,
        "organizer_name_hi": festival.organizer_name_hi,
        "payment_mode": festival.payment_mode,
        "fee_instructions": festival.fee_instructions,
        "fee_instructions_hi": festival.fee_instructions_hi,
    }


def _base(invoice: EntryInvoice, kind: str) -> dict[str, Any]:
    return {
        "number": invoice.number,
        "kind": kind,
        "created_at": invoice.created_at,
        "name": "",
        "name_hi": "",
        "village_unit": "",
        "village_unit_hi": "",
        "captain_name": "",
        "lines": [],
        "players": [],
        "teams": [],
        "photo_state": "",
        "photo_note": "",
    }


def _member_payload(
    book: _Book, invoice: EntryInvoice, member: MemberProfile, *, with_team_links: bool
) -> dict[str, Any]:
    lines = _member_lines(book, member.id, invoice)
    out = _base(invoice, "PERSON")
    totals = _totals(lines)
    out.update(
        name=member.full_name,
        name_hi=member.full_name_hi or "",
        village_unit=member.village_unit,
        village_unit_hi=member.village_unit_hi or "",
        lines=lines,
        state=_state(lines, totals),
        **totals,
        **_photo_state(book, [(member.id, r) for r in book.of_member.get(member.id, [])]),
    )
    if with_team_links:
        for reg in book.of_member.get(member.id, []):
            if reg.team is not None and reg.team.captain_member_id == member.id:
                block = _team_block(book, reg)
                if block["total"] == 0:
                    continue
                team_invoice = invoice_for_team(reg)
                block.update(number=team_invoice.number, token=team_invoice.token)
                out["teams"].append(block)
    return out


def _team_payload(book: _Book, invoice: EntryInvoice, reg: EventRegistration) -> dict[str, Any]:
    out = _base(invoice, "TEAM")
    if reg.status not in ACTIVE or reg.team is None:
        out.update(name=reg.display_name, state=CANCELLED, **_totals([]))
        return out
    block = _team_block(book, reg)
    line = _line(reg.category.module, amount=block["total"], paid=False, owes=block["total"] > 0)
    line["groups"] = [_group(reg.category)]
    line["team_name"] = block["name"]
    totals = {k: block[k] for k in ("total", "paid_amount", "balance_due")}
    line["state"] = _state(block["players"], totals)
    line["fee_changed"] = totals["balance_due"] > 0 and _fee_changed(invoice, reg.category.module)
    captain = reg.team.captain_member
    out.update(
        name=block["name"],
        name_hi=block["name_hi"],
        village_unit=captain.village_unit if captain else "",
        village_unit_hi=(captain.village_unit_hi or "") if captain else "",
        captain_name=captain.full_name if captain else "",
        lines=[line],
        players=block["players"],
        state=line["state"],
        **totals,
        **_photo_state(book, [(p.member_id, reg) for p in reg.team.members.all() if p.member_id]),
    )
    return out


def _request_payload(invoice: EntryInvoice, req: RegistrationRequest) -> dict[str, Any]:
    """What a sign-up will owe once staff approve it."""
    out = _base(invoice, "PERSON")
    refused = req.status in (RegistrationRequest.Status.REJECTED, RegistrationRequest.Status.UNDONE)
    out.update(name=req.full_name, village_unit=req.village_unit)
    if refused:
        out.update(state=CANCELLED, **_totals([]))
        return out
    items = {str(i.get("category_id")): i for i in req.items or [] if isinstance(i, dict)}
    lines: dict[UUID, dict[str, Any]] = {}
    categories = (
        EventCategory.objects.filter(module__festival=req.festival, id__in=list(items))
        .select_related("module")
        .order_by("module__display_order", "module__name", "created_at")
    )
    for category in categories:
        item = items[str(category.id)]
        module = category.module
        fee = int(module.entry_fee_amount or 0)
        basis = effective_fee_billing_basis(req.festival, module)
        key = category.id if basis in ENTRY_UNIT_BASES else module.id
        line = lines.get(key)
        if line is None:
            line = _line(module, amount=fee, paid=False, owes=fee > 0)
            lines[key] = line
        line["groups"].append(_group(category))
        others: list[str] = []
        team_name = str(item.get("team_name") or "")
        if item.get("team_mode") == "HAVE_TEAM":
            others = [str(n) for n in item.get("team_players") or [] if str(n).strip()]
        elif item.get("partner_mode") == "NAMED" and item.get("partner_name"):
            others = [str(item["partner_name"])]
            team_name = f"{req.full_name} & {others[0]}"
        elif item.get("team_mode") == "FIND_TEAM":
            line["looking_for"] = "TEAM"
        elif item.get("partner_mode") == "LOOKING":
            line["looking_for"] = "PARTNER"
        if others:
            line["team_name"] = line["team_name"] or team_name
            one_fee = basis == Festival.FeeBillingBasis.PER_TEAM
            players = [
                {
                    "name": name,
                    "name_hi": "",
                    "captain": index == 0,
                    "amount": 0 if one_fee and index else fee,
                    "state": NOT_PAID if fee and not (one_fee and index) else FREE,
                }
                for index, name in enumerate([req.full_name, *others])
            ]
            if fee:
                out["teams"].append(
                    {
                        "name": team_name,
                        "name_hi": "",
                        "module_name": module.name,
                        "module_name_hi": module.name_hi,
                        "group": _group(category),
                        "players": players,
                        "number": "",
                        "token": "",
                        **_totals(players),
                    }
                )
    out["lines"] = list(lines.values())
    out.update(state=WAITING, **_totals(out["lines"]))
    return out


def build_invoice(invoice: EntryInvoice) -> dict[str, Any]:
    """The private page behind the link."""
    if invoice.merged_into is not None:
        invoice = invoice.merged_into
    festival = invoice.festival
    if invoice.request is not None:
        payload = _request_payload(invoice, invoice.request)
    elif invoice.registration is not None:
        reg = (
            EventRegistration.objects.select_related("category__module", "member", "team")
            .prefetch_related("team__members__member")
            .get(pk=invoice.registration_id)
        )
        people = [p.member_id for p in reg.team.members.all() if p.member_id] if reg.team else []
        payload = _team_payload(_Book(festival, member_ids=people), invoice, reg)
    else:
        assert invoice.member is not None
        book = _Book(festival, member_ids=[invoice.member.id])
        payload = _member_payload(book, invoice, invoice.member, with_team_links=True)
    return {**payload, "event": event_payload(festival)}


# --- Staff: printing and giving an invoice again ----------------------------------------------


def _make_missing(festival: Festival, book: _Book) -> dict[UUID, EntryInvoice]:
    """Entries made before invoices existed get theirs now (FR-027)."""
    have = {
        i.member_id: i
        for i in EntryInvoice.objects.filter(festival=festival, member__isnull=False)
        if i.member_id
    }
    missing = [mid for mid in book.of_member if mid not in have]
    if missing:
        EntryInvoice.objects.bulk_create(
            [EntryInvoice(festival=festival, member_id=m, number=_new_number()) for m in missing],
            ignore_conflicts=True,
        )
        have = {
            i.member_id: i
            for i in EntryInvoice.objects.filter(festival=festival, member__isnull=False)
            if i.member_id
        }
    return have


def _make_missing_teams(
    festival: Festival, regs: list[EventRegistration]
) -> dict[UUID, EntryInvoice]:
    def existing() -> dict[UUID, EntryInvoice]:
        rows = EntryInvoice.objects.filter(festival=festival, registration__isnull=False)
        return {i.registration_id: i for i in rows if i.registration_id}

    have = existing()
    missing = [r for r in regs if r.id not in have]
    if missing:
        EntryInvoice.objects.bulk_create(
            [
                EntryInvoice(festival=festival, registration=r, number=_new_number())
                for r in missing
            ],
            ignore_conflicts=True,
        )
        have = existing()
    return have


def _found_by(festival: Festival, words: str) -> set[UUID]:
    """People whose name, village, phone or invoice number matches what staff typed."""
    text = words.strip()
    where = (
        Q(full_name__icontains=text)
        | Q(full_name_hi__icontains=text)
        | Q(village_unit__icontains=text)
        | Q(village_unit_hi__icontains=text)
        | Q(father_or_spouse_name__icontains=text)
    )
    digits = re.sub(r"\D", "", text)
    if len(digits) >= 5 and not re.search(r"[^\d\s+()-]", text):
        where |= Q(phone__contains=digits[-10:])
    found = set(MemberProfile.objects.filter(where).values_list("id", flat=True))
    for invoice in EntryInvoice.objects.filter(
        festival=festival, number__icontains=text
    ).select_related("merged_into"):
        owner = invoice.merged_into or invoice
        if owner.member_id:
            found.add(owner.member_id)
    return found


def list_invoices(
    festival: Festival, *, kind: str = "PERSON", module_id: UUID | None = None, words: str = ""
) -> list[dict[str, Any]]:
    """All invoices for staff to print. The private link is left out on purpose (FR-025)."""
    book = _Book(festival)
    rows: list[dict[str, Any]] = []
    if kind == "TEAM":
        teams = [
            r
            for r in book.regs
            if r.team is not None and (module_id is None or r.category.module_id == module_id)
        ]
        invoices = _make_missing_teams(festival, teams)
        rows = [_team_payload(book, invoices[r.id], r) for r in teams if r.id in invoices]
    else:
        by_member = _make_missing(festival, book)
        wanted = set(book.of_member)
        if words.strip():
            wanted &= _found_by(festival, words)
        people = MemberProfile.objects.in_bulk(list(wanted))
        for member_id, member in people.items():
            if module_id is not None and not any(
                r.category.module_id == module_id for r in book.of_member[member_id]
            ):
                continue
            rows.append(
                _member_payload(book, by_member[member_id], member, with_team_links=False)
                | {"member_id": member_id}
            )
    rows.sort(key=lambda r: (r["village_unit"].casefold(), r["name"].casefold(), r["number"]))
    return rows


@transaction.atomic
def give_again(
    festival: Festival, *, actor: MemberProfile, member: MemberProfile | None, number: str = ""
) -> EntryInvoice | None:
    """Staff hand someone their private link again; it is recorded who did it (FR-025)."""
    invoice: EntryInvoice | None = None
    if member is not None:
        if is_entered(festival, member):
            invoice = invoice_for_member(festival, member)
    elif number:
        invoice = EntryInvoice.objects.filter(festival=festival, number=number.upper()).first()
        if invoice is not None and invoice.merged_into is not None:
            invoice = invoice.merged_into
        if invoice is None:
            req = RegistrationRequest.objects.filter(
                festival=festival, reference_code=number.upper()
            ).first()
            if req is not None and req.matched_member is not None:
                invoice = invoice_for_member(festival, req.matched_member)
            elif req is not None:
                invoice = invoice_for_request(req)
    if invoice is None:
        return None
    label = ""
    if invoice.member is not None:
        label = invoice.member.full_name
    elif invoice.request is not None:
        label = invoice.request.full_name
    elif invoice.registration is not None:
        label = invoice.registration.display_name
    record(actor, "invoice.given_again", "invoice", invoice.pk, label, {"number": invoice.number})
    return invoice
