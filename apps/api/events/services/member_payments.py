"""Spec 028 (FR-002): payments follow the person when a guest turns out to be someone else."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from django.utils import timezone

from accounts.models import MemberProfile
from accounts.services.guests import create_guest_profile
from events.models import (
    EntryPaymentStatus,
    EventRegistration,
    ParticipantPaymentStatus,
    PaymentReceiptTarget,
    TeamMember,
)

PAYMENT_RANK = {
    EntryPaymentStatus.Status.VERIFIED: 4,
    EntryPaymentStatus.Status.PENDING: 3,
    EntryPaymentStatus.Status.REJECTED: 2,
    EntryPaymentStatus.Status.UNVERIFIED: 1,
}


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def merge_entry_payment_row(source: EntryPaymentStatus, dest: EntryPaymentStatus) -> None:
    """Keep the better of two statuses in ``dest`` and delete ``source``."""
    update_fields: list[str] = []
    if PAYMENT_RANK.get(source.status, 0) > PAYMENT_RANK.get(dest.status, 0):
        dest.status = source.status
        dest.verified_receipt = source.verified_receipt or dest.verified_receipt
        dest.note = source.note or dest.note
        dest.fee_amount_snapshot = source.fee_amount_snapshot or dest.fee_amount_snapshot
        dest.updated_by = source.updated_by or dest.updated_by
        dest.paid_by = source.paid_by
        dest.paper_receipt_number = source.paper_receipt_number
        dest.paid_at = source.paid_at
        dest.version += 1
        dest.field_updated_at = {**(dest.field_updated_at or {}), "status": _now_iso()}
        update_fields = [
            "paid_by",
            "paper_receipt_number",
            "paid_at",
            "status",
            "verified_receipt",
            "note",
            "fee_amount_snapshot",
            "updated_by",
            "version",
            "field_updated_at",
            "updated_at",
        ]
    elif (
        dest.status == EntryPaymentStatus.Status.VERIFIED
        and not dest.verified_receipt_id
        and source.verified_receipt_id
    ):
        dest.verified_receipt_id = source.verified_receipt_id
        update_fields = ["verified_receipt", "updated_at"]
    if update_fields:
        dest.save(update_fields=update_fields)
    source.delete()


def _merge_festival_status(source: ParticipantPaymentStatus, target: MemberProfile) -> None:
    dest = ParticipantPaymentStatus.objects.filter(
        festival_id=source.festival_id, member=target
    ).first()
    if dest is None:
        source.member = target
        source.save(update_fields=["member"])
        return
    if PAYMENT_RANK.get(source.status, 0) > PAYMENT_RANK.get(dest.status, 0):
        dest.status = source.status
        dest.verified_receipt = source.verified_receipt or dest.verified_receipt
        dest.note = source.note or dest.note
        dest.version += 1
        dest.field_updated_at = {**(dest.field_updated_at or {}), "status": _now_iso()}
        dest.save(
            update_fields=[
                "status",
                "verified_receipt",
                "note",
                "version",
                "field_updated_at",
                "updated_at",
            ]
        )
    elif (
        dest.status == ParticipantPaymentStatus.Status.VERIFIED
        and not dest.verified_receipt_id
        and source.verified_receipt_id
    ):
        dest.verified_receipt_id = source.verified_receipt_id
        dest.save(update_fields=["verified_receipt", "updated_at"])
    source.delete()


def profile_for_team_member(team_member: TeamMember) -> MemberProfile:
    """The person behind a pair or team place, so a payment can be recorded for them.

    A partner known only by name gets a guest profile the first time it is needed. They can
    claim it later with "It's Me", like any other guest.
    """
    place = TeamMember.objects.select_for_update().get(pk=team_member.pk)
    if place.member_id is None:
        place.member = create_guest_profile(full_name=place.guest_name)
        place.guest_name = ""
        place.save(update_fields=["member", "guest_name"])
        # Phones keep a copy of the entry: make them fetch it again.
        EventRegistration.objects.filter(team_id=place.team_id).update(updated_at=timezone.now())
    team_member.member = place.member
    team_member.guest_name = place.guest_name
    return MemberProfile.objects.get(pk=place.member_id)


def _still_entered(member: MemberProfile) -> tuple[set[UUID], set[UUID], set[UUID]]:
    """The entries, activities and events this person still has."""
    ids = set(EventRegistration.objects.filter(member=member).values_list("id", flat=True))
    ids |= set(
        EventRegistration.objects.filter(
            team__in=TeamMember.objects.filter(member=member).values("team_id")
        ).values_list("id", flat=True)
    )
    places = EventRegistration.objects.filter(pk__in=ids).values_list(
        "category__module_id", "category__module__festival_id"
    )
    return ids, {module for module, _ in places}, {festival for _, festival in places}


def move_member_payments(source: MemberProfile, target: MemberProfile) -> None:
    """Give ``target`` the receipts and payment statuses of ``source``.

    Call it after the entries have moved. What belongs to an entry, activity or event that
    ``source`` still takes part in stays.
    """
    from events.services.invoices import move_member_invoices

    move_member_invoices(source, target)
    kept_entries, kept_modules, kept_festivals = _still_entered(source)

    for link in PaymentReceiptTarget.objects.filter(member=source):
        if link.registration_id in kept_entries:
            continue
        if link.registration_id is None and link.module_id in kept_modules:
            continue
        if PaymentReceiptTarget.objects.filter(
            receipt_id=link.receipt_id, member=target, registration_id=link.registration_id
        ).exists():
            link.delete()
        else:
            link.member = target
            link.save(update_fields=["member"])

    for row in EntryPaymentStatus.objects.filter(member=source):
        if row.registration_id is None and row.module_id in kept_modules:
            continue
        if row.registration_id is not None and row.registration_id in kept_entries:
            continue
        same = {"registration_id": row.registration_id}
        if row.registration_id is None:
            same["module_id"] = row.module_id
        existing = EntryPaymentStatus.objects.filter(
            festival_id=row.festival_id, member=target, **same
        ).first()
        if existing is None:
            row.member = target
            row.save(update_fields=["member"])
        else:
            merge_entry_payment_row(row, existing)

    for status in ParticipantPaymentStatus.objects.filter(member=source):
        if status.festival_id not in kept_festivals:
            _merge_festival_status(status, target)
