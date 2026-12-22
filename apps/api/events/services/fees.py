"""What people owe: the fee of a game, who owes it, and the total for one person.

The site works out fees and never records who has paid (ADR 0002). It gives no invoices (ADR 0012).
People honored for studies or achievements owe nothing (ADR 0004); ``freed`` holds their ids.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from uuid import UUID

from django.db.models import Q

from accounts.models import MemberProfile
from events.models import ActivityModule, EventRegistration, FeeWaiver, Festival, TeamMember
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


def freed_people(festival: Festival) -> frozenset[UUID]:
    """Everyone who owes nothing in this event."""
    return frozenset(
        FeeWaiver.objects.filter(festival=festival).values_list("member_id", flat=True)
    )


def team_payer(reg: EventRegistration, freed: Collection[UUID] = ()) -> TeamMember | None:
    """Who carries the one fee of a team: its captain, else the first player with a card, else the
    first player known only by name. Freed people never carry it, so the next player does.

    Uses ``reg.team.members`` (prefetch it on lists).
    """
    if reg.team is None:
        return None
    captain = reg.team.captain_member_id
    places = [p for p in reg.team.members.all() if p.member_id not in freed]
    return min(
        places,
        key=lambda p: (
            p.member_id is None,
            p.member_id != captain,
            (p.member.full_name if p.member else p.guest_name).casefold(),
            str(p.member_id or p.pk),
        ),
        default=None,
    )


def fee_unit(festival: Festival, reg: EventRegistration) -> tuple[UUID, UUID | None]:
    """Singles and doubles of one game are one fee, unless the fee is per entry."""
    basis = effective_fee_billing_basis(festival, reg.category.module)
    return (reg.category.module_id, reg.id if basis in ENTRY_UNIT_BASES else None)


def fee_owed(
    festival: Festival, member_id: UUID, reg: EventRegistration, freed: Collection[UUID] = ()
) -> int:
    """What one person owes for one entry. Teammates of a "one fee per team" payer owe nothing."""
    module = reg.category.module
    if member_id in freed:
        return 0
    if is_team_fee(effective_fee_billing_basis(festival, module), reg):
        payer = team_payer(reg, freed)
        if payer is None or payer.member_id != member_id:
            return 0
    return int(module.entry_fee_amount or 0)


def place_fee(
    festival: Festival, place: TeamMember, reg: EventRegistration, freed: Collection[UUID] = ()
) -> int:
    """The same for a place in a team, whose player may be known only by name."""
    if place.member_id is not None:
        return fee_owed(festival, place.member_id, reg, freed)
    module = reg.category.module
    if is_team_fee(effective_fee_billing_basis(festival, module), reg):
        payer = team_payer(reg, freed)
        if payer is None or payer.pk != place.pk:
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


def owed_total(
    festival: Festival,
    member_id: UUID,
    regs: Iterable[EventRegistration],
    freed: Collection[UUID],
) -> int:
    """Every fee of one person once, however many groups of a game they are in."""
    owed: dict[tuple[UUID, UUID | None], int] = {}
    for reg in regs:
        owed.setdefault(fee_unit(festival, reg), fee_owed(festival, member_id, reg, freed))
    return sum(owed.values())


def total_fee(festival: Festival, member: MemberProfile, regs: Iterable[EventRegistration]) -> int:
    return owed_total(festival, member.id, regs, freed_people(festival))
