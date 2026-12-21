"""Spec 028: payments and answers when an entry changes game, or a withdrawn person returns."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import MemberProfile
from events.models import (
    ActivityModule,
    EntryPaymentStatus,
    EventRegistration,
    Festival,
    PaymentReceiptTarget,
    TeamMember,
)
from events.services.caps import ACTIVE_STATUSES
from events.services.pairing import answer_text, move_payments
from events.services.payment_receipts import effective_fee_billing_basis

NOTE_MAX = 300


def join_payment_notes(*notes: str) -> str:
    """Join payment notes, newest first, without repeats and within the field's length."""
    parts: list[str] = []
    for note in notes:
        text = (note or "").strip()
        if text and not any(text in part for part in parts):
            parts.append(text)
    return " | ".join(parts)[:NOTE_MAX]


def _linked_member_ids(registration: EventRegistration) -> list[UUID]:
    if registration.member_id is not None:
        return [registration.member_id]
    return list(
        TeamMember.objects.filter(team_id=registration.team_id, member__isnull=False).values_list(
            "member_id", flat=True
        )
    )


def _earlier_payment(
    row: EntryPaymentStatus, registration: EventRegistration, old: ActivityModule
) -> str:
    """What staff need to check the old payment by hand, e.g. ``Moved from <game>: ₹100, …``."""
    if row.status == EntryPaymentStatus.Status.UNVERIFIED:
        return row.note  # Nothing was paid here; an older move's details may be in the note.
    receipt = row.verified_receipt
    if receipt is None:
        link = (
            PaymentReceiptTarget.objects.filter(
                Q(registration=registration) | Q(module=old),
                member_id=row.member_id,
                receipt__festival_id=row.festival_id,
                receipt__status=row.status,
            )
            .select_related("receipt")
            .order_by("-receipt__created_at")
            .first()
        )
        receipt = link.receipt if link is not None else None
    details = [
        f"₹{row.fee_amount_snapshot}" if row.fee_amount_snapshot else "",
        row.get_status_display(),
        f"receipt {receipt.reference_code}" if receipt is not None else "",
    ]
    return join_payment_notes(
        f"Moved from {old.display_name}: {', '.join(d for d in details if d)}", row.note
    )


def _restart_payments(
    registration: EventRegistration, old: ActivityModule, actor: MemberProfile | None, now_iso: str
) -> None:
    new = registration.category.module
    festival = new.festival
    # Old receipts keep saying which game they were for.
    PaymentReceiptTarget.objects.filter(registration=registration, module__isnull=True).update(
        module=old
    )
    per_activity = effective_fee_billing_basis(festival, old) != Festival.FeeBillingBasis.PER_ENTRY
    unit = (
        registration
        if effective_fee_billing_basis(festival, new) == Festival.FeeBillingBasis.PER_ENTRY
        else None
    )
    for member_id in _linked_member_ids(registration):
        rows = EntryPaymentStatus.objects.select_for_update().filter(
            festival=festival, member_id=member_id
        )
        own = rows.filter(registration=registration).first()
        shared = rows.filter(registration__isnull=True, module=old).first()
        note = ""
        if own is not None:
            note = _earlier_payment(own, registration, old)
            own.delete()
        elif per_activity and shared is not None:
            # A payment for the whole activity stays with it. Point staff to it only when no
            # other entry of this person still uses it.
            still_used = (
                EventRegistration.objects.filter(category__module=old, status__in=ACTIVE_STATUSES)
                .filter(Q(member_id=member_id) | Q(team__members__member_id=member_id))
                .exclude(pk=registration.pk)
                .exists()
            )
            if not still_used:
                note = _earlier_payment(shared, registration, old)
        if not note:
            continue

        target = rows.filter(module=new, registration=unit).first()
        if target is None:
            EntryPaymentStatus.objects.create(
                festival=festival,
                member_id=member_id,
                module=new,
                registration=unit,
                fee_amount_snapshot=int(new.entry_fee_amount or 0),
                updated_by=actor,
                note=note,
                field_updated_at={"status": now_iso, "note": now_iso},
            )
        elif own is not None or target.status != EntryPaymentStatus.Status.VERIFIED:
            target.note = join_payment_notes(note, target.note)
            target.field_updated_at = {**(target.field_updated_at or {}), "note": now_iso}
            target.version += 1
            target.updated_by = actor
            target.save()


def _restart_answers(
    registration: EventRegistration, old: ActivityModule, stamps: dict[str, Any], now_iso: str
) -> None:
    lines = [
        answer_text(old, key, str(value))
        for key, value in (registration.custom_intake_responses or {}).items()
        if value not in (None, "")
    ]
    accepted = registration.rules_declaration_accepted_at
    if accepted is not None:
        day = timezone.localtime(accepted, ZoneInfo(settings.COMMUNITY_TIME_ZONE)).date()
        lines.append(f"rules accepted on {day.isoformat()}")
    registration.custom_intake_responses = {}
    registration.rules_declaration_accepted_at = None
    if lines:
        line = f"Moved from {old.display_name}: {'; '.join(lines)}"
        registration.notes = "\n".join(part for part in (registration.notes, line) if part)
        stamps["notes"] = now_iso


@transaction.atomic
def restart_for_new_activity(
    registration: EventRegistration,
    old: ActivityModule,
    *,
    actor: MemberProfile | None,
    stamps: dict[str, Any],
    now_iso: str,
) -> bool:
    """After a move to another game: its fee is unpaid and its questions are unanswered.

    Call it once ``registration.category`` is the new group. What the person paid and answered
    for ``old`` stays readable to staff in the payment note and the entry's notes. Changes
    ``registration`` and ``stamps`` in memory; the caller saves the entry. Returns False, and
    changes nothing, when the entry stays in the same activity.
    """
    if registration.category.module_id == old.pk:
        return False
    _restart_payments(registration, old, actor, now_iso)
    _restart_answers(registration, old, stamps, now_iso)
    return True


@transaction.atomic
def reclaim_withdrawn_payments(registrations: Iterable[EventRegistration]) -> None:
    """Move each person's per-entry payments from their withdrawn entry in the same group.

    ``registrations`` are entries that were just created or made active again. Only the person's
    own payments move: a former partner's or teammate's stay where they are.
    """
    active = [r for r in registrations if r.status in ACTIVE_STATUSES]
    owners: dict[tuple[UUID, UUID], EventRegistration] = {
        (r.category_id, r.member_id): r for r in active if r.member_id is not None
    }
    by_team = {r.team_id: r for r in active if r.team_id is not None}
    if by_team:
        for team_id, member_id in TeamMember.objects.filter(
            team_id__in=list(by_team), member__isnull=False
        ).values_list("team_id", "member_id"):
            owners[(by_team[team_id].category_id, member_id)] = by_team[team_id]
    if not owners:
        return

    where = Q(
        registration__status=EventRegistration.Status.WITHDRAWN,
        registration__category_id__in={category_id for category_id, _ in owners},
        member__isnull=False,
    )
    columns = ("registration_id", "registration__category_id", "member_id")
    found = set(EntryPaymentStatus.objects.filter(where).values_list(*columns))
    found |= set(PaymentReceiptTarget.objects.filter(where).values_list(*columns))
    wanted = [
        (registration_id, member_id, owners[(category_id, member_id)])
        for registration_id, category_id, member_id in sorted(found, key=str)
        if (category_id, member_id) in owners
    ]
    sources = EventRegistration.objects.in_bulk({row[0] for row in wanted})
    for registration_id, member_id, target in wanted:
        move_payments(sources[registration_id], target, member_id=member_id)
