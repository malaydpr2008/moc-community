"""Every entry of one event, loaded once, with what each person owes.

The site gives no invoices and never records who has paid (ADR 0002, ADR 0012). The amounts are
only for the printed cash sheet, the people page and the last screen of a sign-up.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from typing import Any
from uuid import UUID

from django.db.models import Q

from accounts.models import MemberProfile
from events.models import EventCategory, EventRegistration, Festival, RegistrationRequest
from events.services.caps import ACTIVE_STATUSES
from events.services.fees import (
    ENTRY_UNIT_BASES,
    effective_fee_billing_basis,
    fee_unit,
    freed_people,
    is_team_fee,
    owed_total,
    team_payer,
)


class EntryBook:
    """Entries of one event, loaded once, so a list does not query per person."""

    def __init__(self, festival: Festival, *, member_ids: Iterable[UUID] | None = None) -> None:
        self.festival = festival
        self.freed = freed_people(festival)
        regs = EventRegistration.objects.filter(
            category__module__festival=festival, status__in=ACTIVE_STATUSES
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

    def unit(self, reg: EventRegistration) -> tuple[UUID, UUID | None]:
        return fee_unit(self.festival, reg)

    def total(self, member_id: UUID) -> int:
        """Every fee of one person once."""
        return owed_total(self.festival, member_id, self.of_member.get(member_id, []), self.freed)

    def leaves_open(self, member_id: UUID) -> bool:
        """Freed from a fee that no teammate carries instead: the organizer writes the amount."""
        if member_id not in self.freed:
            return False
        for reg in self.of_member.get(member_id, []):
            module = reg.category.module
            if not module.entry_fee_amount:
                continue
            basis = effective_fee_billing_basis(self.festival, module)
            if not is_team_fee(basis, reg) or team_payer(reg, self.freed) is None:
                return True
        return False


def request_categories(req: RegistrationRequest) -> list[EventCategory]:
    ids = [i.get("category_id") for i in req.items or [] if isinstance(i, dict)]
    return list(
        EventCategory.objects.filter(module__festival=req.festival, id__in=[i for i in ids if i])
        .select_related("module")
        .order_by("module__display_order", "module__name", "created_at")
    )


def _request_fee(req: RegistrationRequest, freed: Collection[UUID]) -> dict[str, Any]:
    """What a sign-up will owe once staff approve it."""
    fees: dict[UUID, int] = {}
    for category in request_categories(req):
        module = category.module
        basis = effective_fee_billing_basis(req.festival, module)
        key = category.id if basis in ENTRY_UNIT_BASES else module.id
        fees.setdefault(key, int(module.entry_fee_amount or 0))
    total = sum(fees.values())
    if total and req.matched_member_id in freed:
        return {"total": 0, "amount_open": True}
    return {"total": total, "amount_open": False}


def signup_fee(req: RegistrationRequest) -> dict[str, Any] | None:
    """The amount on the last screen of a sign-up. It names nobody."""
    from events.services.intake import joined_someone_known

    if req.request_type == RegistrationRequest.RequestType.CORRECTION or not req.items:
        return None
    if joined_someone_known(req):
        # Only what was just sent: the rest of this person's entries is not the sender's news.
        return _request_fee(req, ())
    member: MemberProfile | None = req.matched_member
    added = (
        RegistrationRequest.Status.AUTO_ADDED,
        RegistrationRequest.Status.APPROVED,
        RegistrationRequest.Status.MERGED,
    )
    if member is None or req.status not in added:
        return _request_fee(req, freed_people(req.festival))
    book = EntryBook(req.festival, member_ids=[member.pk])
    is_open = book.leaves_open(member.pk)
    return {"total": 0 if is_open else book.total(member.pk), "amount_open": is_open}
