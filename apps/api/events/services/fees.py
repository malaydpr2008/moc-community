"""What people owe: the fee of a game, who owes it, and the total for one person.

The site works out fees and shows them on invoices. It does not know who has paid (ADR 0002).
"""

from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID

from django.db.models import Q

from accounts.models import MemberProfile
from events.models import ActivityModule, EventRegistration, Festival
from events.services.caps import ACTIVE_STATUSES

# Bases whose payable unit is one entry, not the whole game.
ENTRY_UNIT_BASES = (Festival.FeeBillingBasis.PER_ENTRY, Festival.FeeBillingBasis.PER_TEAM)


def effective_fee_billing_basis(festival: Festival, module: ActivityModule) -> str:
    """Resolve effective billing basis (PER_ACTIVITY default unless overridden)."""
    override = (module.fee_billing_basis_override or "").strip()
    if override in Festival.FeeBillingBasis.values:
        return override
    basis = (festival.fee_billing_basis or "").strip()
    if basis in Festival.FeeBillingBasis.values:
        return basis
    return Festival.FeeBillingBasis.PER_ACTIVITY


def is_team_fee(basis: str, reg: EventRegistration | None) -> bool:
    """Spec 031: one fee for the whole team entry, owed by its payer only."""
    return (
        basis == Festival.FeeBillingBasis.PER_TEAM and reg is not None and reg.team_id is not None
    )


def team_payer_id(reg: EventRegistration) -> UUID | None:
    """The team entry's payer: its captain when on the squad, else its first player with a card.

    Uses ``reg.team.members`` (prefetch it on lists). A single-player entry pays for itself.
    """
    if reg.team is None:
        return reg.member_id
    places = [tm for tm in reg.team.members.all() if tm.member_id is not None]
    if not places:
        return None
    captain = reg.team.captain_member_id
    if captain is not None and any(tm.member_id == captain for tm in places):
        return captain
    places.sort(
        key=lambda tm: (
            (tm.member.full_name if tm.member else "").casefold(),
            str(tm.member_id),
        )
    )
    return places[0].member_id


def fee_unit(festival: Festival, reg: EventRegistration) -> tuple[UUID, UUID | None]:
    """Singles and doubles of one game are one fee, unless the fee is per entry."""
    basis = effective_fee_billing_basis(festival, reg.category.module)
    return (reg.category.module_id, reg.id if basis in ENTRY_UNIT_BASES else None)


def fee_owed(festival: Festival, member_id: UUID | None, reg: EventRegistration) -> int:
    """What one person owes for one entry. Teammates of a "one fee per team" payer owe nothing.

    ``member_id`` is None for a player known only by name.
    """
    module = reg.category.module
    if is_team_fee(effective_fee_billing_basis(festival, module), reg):
        if member_id != team_payer_id(reg):
            return 0
    return int(module.entry_fee_amount or 0)


def entries_of(festival: Festival, member: MemberProfile) -> list[EventRegistration]:
    return list(
        EventRegistration.objects.filter(
            category__module__festival=festival, status__in=ACTIVE_STATUSES
        )
        .filter(Q(member=member) | Q(team__members__member=member))
        .select_related("category__module", "team")
        .prefetch_related("team__members__member")
        .distinct()
    )


def total_fee(festival: Festival, member: MemberProfile, regs: Iterable[EventRegistration]) -> int:
    """Every fee of one person once, however many groups of a game they are in."""
    owed: dict[tuple[UUID, UUID | None], int] = {}
    for reg in regs:
        owed.setdefault(fee_unit(festival, reg), fee_owed(festival, member.id, reg))
    return sum(owed.values())
