"""Spec 032: the invoice a person or a team shows at the cash counter.

An invoice stores no amounts. What it shows is worked out each time from the entries and the
fees, so it always agrees with the cash sheet. The site does not know who has paid (ADR 0002): an
invoice is not a receipt, and the organizing body gives its own. Everyone can open the invoice of
anyone on the public list (ADR 0007).

Never add phone, age, birth date, father's name or district to a payload here (FR-005), nor that
someone was freed from the fee: ``amount_open`` leaves an empty space, and the event organizer
fills it in (spec 036).
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Collection, Iterable
from datetime import date
from typing import Any
from uuid import UUID

from django.db.models import Q

from accounts.models import GuardianLink, MemberProfile, community_today
from accounts.services.guests import CLAIM_ALPHABET
from accounts.services.person_numbers import find_person, person_number
from events.models import (
    ActivityModule,
    EntryInvoice,
    EventCategory,
    EventRegistration,
    Festival,
    RegistrationRequest,
)
from events.services.fees import (
    ENTRY_UNIT_BASES,
    effective_fee_billing_basis,
    fee_owed,
    fee_unit,
    freed_people,
    is_team_fee,
    place_fee,
    team_payer,
)

ACTIVE = (EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN)
WAITING = "WAITING"
TO_PAY = "TO_PAY"
FREE = "FREE"
OPEN = "OPEN"  # The event organizer writes the amount.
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
    """The old number stays, and leads to the kept invoice."""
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
    """When two profiles turn out to be one person, both numbers lead to one invoice."""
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


# --- Working out what is owed ----------------------------------------------------------------


class _Book:
    """Entries of one event, loaded once, so a list does not query per person."""

    def __init__(self, festival: Festival, *, member_ids: Iterable[UUID] | None = None) -> None:
        self.festival = festival
        self.freed = freed_people(festival)
        regs = EventRegistration.objects.filter(
            category__module__festival=festival, status__in=ACTIVE
        )
        if member_ids is not None:
            ids = list(member_ids)
            regs = regs.filter(Q(member_id__in=ids) | Q(team__members__member_id__in=ids))
        self.regs = list(
            regs.select_related("category__module", "member", "team")
            .prefetch_related("team__members__member")
            .distinct()
        )
        self.of_member: dict[UUID, list[EventRegistration]] = {}
        for reg in self.regs:
            if reg.member_id is not None:
                self.of_member.setdefault(reg.member_id, []).append(reg)
            elif reg.team is not None:
                for place in reg.team.members.all():
                    if place.member_id is not None:
                        self.of_member.setdefault(place.member_id, []).append(reg)

    def owed(self, member_id: UUID, reg: EventRegistration) -> int:
        return fee_owed(self.festival, member_id, reg, self.freed)

    def unit(self, reg: EventRegistration) -> tuple[UUID, UUID | None]:
        return fee_unit(self.festival, reg)


def _group(category: EventCategory) -> dict[str, Any]:
    return {"name": category.name, "name_hi": category.name_hi}


def _fee_changed(invoice: EntryInvoice, module: ActivityModule) -> bool:
    """The fee was changed after this invoice was given out."""
    stamp = str((module.field_updated_at or {}).get("entry_fee_amount") or "")
    return bool(stamp) and stamp > invoice.created_at.isoformat().replace("+00:00", "Z")


def _has_fee(module: ActivityModule) -> bool:
    return bool(module.entry_fee_amount)


def _line(module: ActivityModule, amount: int) -> dict[str, Any]:
    return {
        "module_name": module.name,
        "module_name_hi": module.name_hi,
        "groups": [],
        "team_name": "",
        "looking_for": "",
        "amount": amount,
        "state": TO_PAY if amount else FREE,
        "amount_open": False,
        "fee_changed": False,
    }


def _is_open(book: _Book, member_id: UUID | None, reg: EventRegistration) -> bool:
    """Freed from this fee, and no teammate carries it instead (one fee for the whole team)."""
    if member_id not in book.freed or not _has_fee(reg.category.module):
        return False
    basis = effective_fee_billing_basis(book.festival, reg.category.module)
    return not is_team_fee(basis, reg) or team_payer(reg, book.freed) is None


def _leave_open(row: dict[str, Any], is_open: bool) -> None:
    """An honored person: the amount is an empty space, without saying why (ADR 0007)."""
    row["amount_open"] = is_open
    if is_open:
        row.update(amount=0, state=OPEN)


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
            line = _line(reg.category.module, book.owed(member_id, reg))
            _leave_open(line, _is_open(book, member_id, reg))
            line["fee_changed"] = (
                invoice is not None
                and line["amount"] > 0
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
        amount = place_fee(book.festival, place, reg, book.freed)
        player = {
            "name": place.display_name,
            "name_hi": (place.member.full_name_hi or "") if place.member else "",
            "person_number": person_number(place.member),
            "captain": bool(place.member_id) and place.member_id == team.captain_member_id,
            "amount": amount,
            "state": TO_PAY if amount else FREE,
        }
        _leave_open(player, _is_open(book, place.member_id, reg))
        players.append(player)
    total = _total(players)
    if not players and is_team_fee(effective_fee_billing_basis(book.festival, module), reg):
        # Nobody is named yet, but the team has its one fee, as on the cash sheet.
        total = int(module.entry_fee_amount or 0)
    return {
        "registration_id": reg.id,
        "name": team.name,
        "name_hi": team.name_hi or "",
        "module_name": module.name,
        "module_name_hi": module.name_hi,
        "group": _group(reg.category),
        "players": players,
        "number": "",
        "total": total,
        "amount_open": any(p["amount_open"] for p in players),
    }


def _total(rows: list[dict[str, Any]]) -> int:
    """What is waiting for approval is not owed yet."""
    return sum(r["amount"] for r in rows if r["state"] == TO_PAY)


def _state(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return CANCELLED
    if all(r["state"] == WAITING for r in rows):
        return WAITING
    if any(r["amount_open"] for r in rows):
        return OPEN  # Then the total is an empty space too.
    return TO_PAY if _total(rows) else FREE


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
        "person_number": "",
        "registration_id": invoice.registration_id,
        "captain_name": "",
        "lines": [],
        "players": [],
        "teams": [],
    }


def _member_payload(
    book: _Book,
    invoice: EntryInvoice,
    member: MemberProfile,
    *,
    with_teams: bool = False,
    waiting: Iterable[RegistrationRequest] = (),
) -> dict[str, Any]:
    lines = _member_lines(book, member.id, invoice)
    for req in waiting:
        lines += [{**line, "state": WAITING} for line in _request_lines(req, book.freed)]
    out = _base(invoice, "PERSON")
    out.update(
        name=member.full_name,
        name_hi=member.full_name_hi or "",
        person_number=person_number(member),
        village_unit=member.village_unit,
        village_unit_hi=member.village_unit_hi or "",
        lines=lines,
        state=_state(lines),
        total=_total(lines),
    )
    if with_teams:
        for reg in book.of_member.get(member.id, []):
            if reg.team is not None and reg.team.captain_member_id == member.id:
                block = _team_block(book, reg)
                if block["total"] or block["amount_open"]:
                    block["number"] = invoice_for_team(reg).number
                    out["teams"].append(block)
    return out


def _team_payload(book: _Book, invoice: EntryInvoice, reg: EventRegistration) -> dict[str, Any]:
    out = _base(invoice, "TEAM")
    if reg.status not in ACTIVE or reg.team is None:
        out.update(name=reg.display_name, state=CANCELLED, total=0)
        return out
    block = _team_block(book, reg)
    line = _line(reg.category.module, block["total"])
    line["groups"] = [_group(reg.category)]
    line["team_name"] = block["name"]
    _leave_open(line, block["amount_open"])
    line["fee_changed"] = block["total"] > 0 and _fee_changed(invoice, reg.category.module)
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
        total=block["total"],
    )
    return out


def _request_lines(req: RegistrationRequest, freed: Collection[UUID]) -> list[dict[str, Any]]:
    """What a sign-up will owe once staff approve it."""
    is_freed = req.matched_member_id in freed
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
        basis = effective_fee_billing_basis(req.festival, module)
        key = category.id if basis in ENTRY_UNIT_BASES else module.id
        line = lines.setdefault(key, _line(module, module.entry_fee_amount or 0))
        _leave_open(line, is_freed and _has_fee(module))
        line["groups"].append(_group(category))
        if item.get("team_mode") == "HAVE_TEAM":
            line["team_name"] = line["team_name"] or str(item.get("team_name") or "")
        elif item.get("partner_mode") == "NAMED" and item.get("partner_name"):
            line["team_name"] = line["team_name"] or f"{req.full_name} & {item['partner_name']}"
        elif item.get("team_mode") == "FIND_TEAM":
            line["looking_for"] = "TEAM"
        elif item.get("partner_mode") == "LOOKING":
            line["looking_for"] = "PARTNER"
    return list(lines.values())


def _signup_lines(invoice: EntryInvoice, req: RegistrationRequest) -> list[dict[str, Any]]:
    from events.services.intake import joined_someone_known

    if joined_someone_known(req):
        # Only what was just sent: the rest of this person's entries is not the sender's news.
        return _request_lines(req, ())
    if invoice.merged_into is not None:
        invoice = invoice.merged_into
    if invoice.request is not None:
        return _request_lines(invoice.request, freed_people(invoice.festival))
    if invoice.member is None:
        return []
    book = _Book(invoice.festival, member_ids=[invoice.member.id])
    return _member_lines(book, invoice.member.id)


def amount_for_signup(invoice: EntryInvoice, req: RegistrationRequest) -> dict[str, Any]:
    """The amount on the last screen of a sign-up. It names nobody."""
    lines = _signup_lines(invoice, req)
    is_open = any(line["amount_open"] for line in lines)
    return {"total": 0 if is_open else _total(lines), "amount_open": is_open}


# --- Everyone's invoice (ADR 0007) ------------------------------------------------------------


def _entry_with_team(festival: Festival, registration_id: UUID) -> EventRegistration | None:
    reg = (
        EventRegistration.objects.select_related("category__module", "member", "team")
        .prefetch_related("team__members__member")
        .filter(pk=registration_id, category__module__festival=festival)
        .first()
    )
    return reg if reg is not None and reg.team is not None else None


def public_invoice(
    festival: Festival, *, person: str = "", registration_id: UUID | None = None
) -> dict[str, Any] | None:
    """The invoice of anyone on the public list, by person number or team entry.

    Sign-ups that staff have not approved are not on that list, so they are left out. A withdrawn
    team has no active entry; a person without one has no invoice here.
    """
    if registration_id is not None:
        reg = _entry_with_team(festival, registration_id)
        if reg is None:
            return None
        if reg.status not in ACTIVE and not EntryInvoice.objects.filter(registration=reg).exists():
            return None
        payload = _team_payload(_Book(festival, member_ids=[]), invoice_for_team(reg), reg)
        return {**payload, "event": event_payload(festival)}
    member = find_person(person)
    if member is None:
        return None
    book = _Book(festival, member_ids=[member.id])
    if member.id not in book.of_member:
        return None
    invoice = invoice_for_member(festival, member)
    payload = _member_payload(book, invoice, member, with_teams=True)
    return {**payload, "event": event_payload(festival)}


# --- The person's own invoices ----------------------------------------------------------------


def people_of_account(account: MemberProfile) -> list[tuple[MemberProfile, GuardianLink | None]]:
    """The signed-in person first, then their linked children."""
    links = (
        GuardianLink.objects.filter(guardian=account, child__deleted_at__isnull=True)
        .select_related("child")
        .order_by("child__full_name")
    )
    return [(account, None), *((link.child, link) for link in links)]


def _waiting_requests(festival: Festival, member: MemberProfile) -> list[RegistrationRequest]:
    """Sign-ups this person sent while signed in that staff have not looked at yet."""
    return list(
        RegistrationRequest.objects.filter(
            festival=festival,
            matched_member=member,
            status=RegistrationRequest.Status.WAITING,
        )
        .exclude(request_type=RegistrationRequest.RequestType.CORRECTION)
        .select_related("festival")
        .order_by("created_at")
    )


def _own_invoice(
    festival: Festival, member: MemberProfile, *, with_teams: bool
) -> dict[str, Any] | None:
    book = _Book(festival, member_ids=[member.id])
    waiting = _waiting_requests(festival, member)
    had = EntryInvoice.objects.filter(festival=festival, member=member).first()
    if member.id not in book.of_member and had is None:
        # Nothing approved yet: show the sign-up under its own number, which stays theirs.
        had = next((i for r in waiting if (i := invoice_for_request(r)) is not None), None)
        if had is None:
            return None
    invoice = had or invoice_for_member(festival, member)
    return _member_payload(book, invoice, member, with_teams=with_teams, waiting=waiting)


def my_invoice(
    festival: Festival,
    account: MemberProfile,
    *,
    member_id: UUID | None = None,
    registration_id: UUID | None = None,
) -> dict[str, Any] | None:
    """The invoice of the signed-in person or a linked child; None when it is not theirs.

    With ``registration_id``, the invoice of a team whose captain is one of them.
    """
    people = {member.id: member for member, _ in people_of_account(account)}
    if registration_id is not None:
        reg = _entry_with_team(festival, registration_id)
        if reg is None or reg.team is None or reg.team.captain_member_id not in people:
            return None
        payload = _team_payload(_Book(festival, member_ids=[]), invoice_for_team(reg), reg)
    else:
        member = people.get(member_id or account.id)
        found = _own_invoice(festival, member, with_teams=True) if member is not None else None
        if found is None:
            return None
        payload = found
    return {**payload, "event": event_payload(festival)}


def my_invoices(account: MemberProfile) -> list[dict[str, Any]]:
    """For the profile page: every event of the person and their children, with the amount."""
    out: list[dict[str, Any]] = []
    for member, link in people_of_account(account):
        festivals = (
            Festival.objects.filter(is_casual_bucket=False, is_published=True)
            .filter(
                Q(
                    pk__in=EventRegistration.objects.filter(status__in=ACTIVE)
                    .filter(Q(member=member) | Q(team__members__member=member))
                    .values("category__module__festival")
                )
                | Q(
                    pk__in=RegistrationRequest.objects.filter(
                        matched_member=member, status=RegistrationRequest.Status.WAITING
                    ).values("festival")
                )
            )
            .order_by("start_date", "created_at")
        )
        events = []
        for festival in festivals:
            invoice = _own_invoice(festival, member, with_teams=False)
            if invoice is None:
                continue
            events.append(
                {
                    "slug": festival.slug,
                    "title": festival.title,
                    "title_hi": festival.title_hi,
                    "start_date": festival.start_date,
                    "number": invoice["number"],
                    "state": invoice["state"],
                    "total": invoice["total"],
                    "games": [
                        {"name": line["module_name"], "name_hi": line["module_name_hi"]}
                        for line in invoice["lines"]
                    ],
                }
            )
        # The next event first, finished ones last.
        events.sort(key=lambda e: _soonest_first(e["start_date"]))
        out.append(
            {
                "member_id": member.id,
                "name": member.full_name,
                "name_hi": member.full_name_hi or "",
                "link_id": link.id if link is not None else None,
                "events": events,
            }
        )
    return out


def _soonest_first(start: date | None) -> tuple[bool, int]:
    if start is None:
        return (True, 0)
    days = (start - community_today()).days
    return (days < -30, abs(days))


# --- Staff: printing invoices -----------------------------------------------------------------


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
    """People whose name, village, phone, person or invoice number matches what staff typed."""
    text = words.strip()
    if text[:1] in "Pp" and (exact := find_person(text)) is not None:
        return {exact.id}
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
    """All invoices for staff to print."""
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
                _member_payload(book, by_member[member_id], member) | {"member_id": member_id}
            )
    rows.sort(key=lambda r: (r["village_unit"].casefold(), r["name"].casefold(), r["number"]))
    return rows
