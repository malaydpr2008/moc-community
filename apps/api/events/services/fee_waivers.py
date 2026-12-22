"""Spec 035: people honored for studies or achievements owe no fee in an event (ADR 0004).

The waiver belongs to the person, so it covers every present and later entry of theirs, and nobody
else's. Invoices and the cash sheet only say "No fee": the reason is for staff.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django.db import transaction

from accounts.models import MemberProfile
from core.history import record
from events.models import FeeWaiver, Festival, TalentNomination


class WaiverError(Exception):
    def __init__(self, code: str, http_status: int = 409) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status


def _remember(
    actor: MemberProfile | None, action: str, festival: Festival, member: MemberProfile, reason: str
) -> None:
    """Who, when and which kind of reason. The typed text is never copied."""
    record(
        actor,
        action,
        "member",
        member.pk,
        member.full_name,
        {"festival": festival.display_title, "reason": reason},
    )


@transaction.atomic
def give_waiver(
    festival: Festival, member: MemberProfile, *, actor: MemberProfile, reason: str, note: str = ""
) -> FeeWaiver:
    note = note.strip()
    if reason not in FeeWaiver.STAFF_REASONS:
        raise WaiverError("invalid_reason", 400)
    if reason == FeeWaiver.Reason.OTHER and not note:
        raise WaiverError("note_required", 400)
    waiver, made = FeeWaiver.objects.select_for_update().get_or_create(
        festival=festival,
        member=member,
        nomination=None,
        defaults={"reason": reason, "note": note, "given_by": actor},
    )
    if not made:
        if (waiver.reason, waiver.note) == (reason, note):
            return waiver
        waiver.reason, waiver.note, waiver.given_by = reason, note, actor
        waiver.save(update_fields=["reason", "note", "given_by"])
    _remember(actor, "fee_waiver.given", festival, member, reason)
    return waiver


@transaction.atomic
def take_back_waiver(festival: Festival, member: MemberProfile, *, actor: MemberProfile) -> None:
    """Ends what staff gave directly. A waiver from a nomination ends with its approval."""
    waivers = FeeWaiver.objects.select_for_update().filter(festival=festival, member=member)
    direct = waivers.filter(nomination=None).first()
    if direct is None:
        if waivers.exists():
            raise WaiverError("waiver_from_nomination")
        raise WaiverError("no_waiver", 404)
    reason = direct.reason
    direct.delete()
    _remember(actor, "fee_waiver.taken_back", festival, member, reason)


def follow_nomination(nomination: TalentNomination, *, actor: MemberProfile) -> None:
    """An approved nomination linked to a person frees them; anything else ends only that."""
    festival, person = nomination.festival, None
    if nomination.status == TalentNomination.Status.APPROVED:
        person = nomination.linked_member
    waiver = (
        FeeWaiver.objects.select_for_update(of=("self",))
        .select_related("member")
        .filter(nomination=nomination)
        .first()
    )
    if waiver is not None and (person is None or waiver.member_id != person.pk):
        _remember(actor, "fee_waiver.taken_back", festival, waiver.member, waiver.reason)
        waiver.delete()
        waiver = None
    if waiver is None and person is not None:
        FeeWaiver.objects.create(
            festival=festival,
            member=person,
            nomination=nomination,
            reason=FeeWaiver.Reason.NOMINATION,
            given_by=actor,
        )
        _remember(actor, "fee_waiver.given", festival, person, FeeWaiver.Reason.NOMINATION)


def move_waivers(source: MemberProfile, target: MemberProfile) -> None:
    """Two cards were one person: a waiver of either stays (FR-008)."""
    for waiver in FeeWaiver.objects.filter(member=source):
        if waiver.nomination_id is not None:
            # The nomination must keep pointing at the same person as its waiver.
            TalentNomination.objects.filter(pk=waiver.nomination_id).update(linked_member=target)
        elif FeeWaiver.objects.filter(
            festival_id=waiver.festival_id, member=target, nomination=None
        ).exists():
            waiver.delete()
            continue
        waiver.member = target
        waiver.save(update_fields=["member"])


def reasons_by_member(festival: Festival) -> dict[UUID, list[dict[str, Any]]]:
    """For staff only: why each freed person owes nothing."""
    out: dict[UUID, list[dict[str, Any]]] = {}
    for w in FeeWaiver.objects.filter(festival=festival).order_by("created_at"):
        out.setdefault(w.member_id, []).append({"reason": w.reason, "note": w.note})
    return out
