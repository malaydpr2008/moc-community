"""Guest profile creation, claim-code generation, self-claim, and Admin merge."""

from __future__ import annotations

import re
import secrets
from datetime import UTC, datetime

from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.roles import sync_django_admin_flags

CLAIM_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")


def _has_devanagari(text: str | None) -> bool:
    return bool(text and _DEVANAGARI_RE.search(text))


def generate_claim_code() -> str:
    for _ in range(25):
        suffix = "".join(secrets.choice(CLAIM_ALPHABET) for _ in range(4))
        code = f"MOC-{suffix}"
        if not MemberProfile.objects.filter(claim_code=code).exists():
            return code
    raise RuntimeError("Unable to generate a unique Guest claim code.")


def create_guest_profile(
    *,
    full_name: str,
    phone: str = "",
    age_group: str = "",
    gender: str = "",
) -> MemberProfile:
    now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    field_timestamps = {"full_name": now_iso}
    if phone:
        field_timestamps["phone"] = now_iso
    if age_group:
        field_timestamps["age_group"] = now_iso
    if gender:
        field_timestamps["gender"] = now_iso

    profile = MemberProfile(
        user=None,
        full_name=full_name.strip(),
        phone=phone.strip(),
        age_group=age_group,
        gender=gender,
        directory_opt_in=False,
        is_guest_profile=True,
        claim_code=generate_claim_code(),
        version=1,
        field_updated_at=field_timestamps,
    )
    profile.full_clean()
    profile.save()
    return profile


@transaction.atomic
def merge_guest_into_profile(guest: MemberProfile, target: MemberProfile) -> MemberProfile:
    guest_locked = MemberProfile.objects.select_for_update().get(pk=guest.pk)
    target_locked = MemberProfile.objects.select_for_update().get(pk=target.pk)

    if not guest_locked.is_guest_profile or guest_locked.user_id is not None:
        raise ValidationError("Source profile is not an unclaimed Guest profile.")
    if target_locked.is_guest_profile or target_locked.user_id is None:
        raise ValidationError("Target profile must belong to a signed-up member account.")
    if guest_locked.pk == target_locked.pk:
        raise ValidationError("Cannot merge a profile into itself.")

    now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    timestamps = dict(target_locked.field_updated_at or {})

    # Preserve Devanagari guest name into full_name_hi when target holds English full_name
    if (
        not target_locked.full_name_hi
        and _has_devanagari(guest_locked.full_name)
        and not _has_devanagari(target_locked.full_name)
    ):
        target_locked.full_name_hi = guest_locked.full_name
        timestamps["full_name_hi"] = now_iso

    # Preserve Devanagari guest village into village_unit_hi when target holds English village
    if (
        not target_locked.village_unit_hi
        and _has_devanagari(guest_locked.village_unit)
        and target_locked.village_unit
        and not _has_devanagari(target_locked.village_unit)
    ):
        target_locked.village_unit_hi = guest_locked.village_unit
        timestamps["village_unit_hi"] = now_iso

    # Copy missing fields from Guest without overwriting non-empty user fields
    fillable_fields = [
        "full_name_hi",
        "phone",
        "date_of_birth",
        "approx_age",
        "age_group",
        "gender",
        "father_or_spouse_name",
        "village_unit",
        "village_unit_hi",
        "district",
        "address",
        "work_occupation",
    ]
    for field in fillable_fields:
        target_val = getattr(target_locked, field)
        guest_val = getattr(guest_locked, field)
        if not target_val and guest_val:
            setattr(target_locked, field, guest_val)
            timestamps[field] = now_iso

    if not target_locked.skills_interests and guest_locked.skills_interests:
        target_locked.skills_interests = list(guest_locked.skills_interests)
        timestamps["skills_interests"] = now_iso

    # Transfer any RoleAssignments from Guest to Target (deduplicated)
    for role_row in RoleAssignment.objects.filter(member=guest_locked):
        exists = RoleAssignment.objects.filter(
            member=target_locked,
            role=role_row.role,
            scope_festival_id=role_row.scope_festival_id,
            scope_module_id=role_row.scope_module_id,
        ).exists()
        if not exists:
            role_row.member = target_locked
            role_row.save(update_fields=["member"])
        else:
            role_row.delete()

    # Transfer Slice 03 & 04 EventRegistrations, Teams, TeamMembers, Matches, Performances & Scores
    from events.models import (
        EntryPaymentStatus,
        EventAward,
        EventFeedbackNote,
        EventRegistration,
        Follow,
        JudgeScore,
        LastingTeamPlayer,
        Match,
        ParticipantPaymentStatus,
        PaymentReceipt,
        PaymentReceiptTarget,
        PerformanceEntry,
        RegistrationEditSuggestion,
        RegistrationRequest,
        TalentNomination,
        Team,
        TeamMember,
    )

    payment_status_rank = {
        ParticipantPaymentStatus.Status.VERIFIED: 4,
        ParticipantPaymentStatus.Status.PENDING: 3,
        ParticipantPaymentStatus.Status.REJECTED: 2,
        ParticipantPaymentStatus.Status.UNVERIFIED: 1,
    }

    def _merge_entry_payment_row(source: EntryPaymentStatus, dest: EntryPaymentStatus) -> None:
        update_fields: list[str] = []
        if payment_status_rank.get(source.status, 0) > payment_status_rank.get(dest.status, 0):
            dest.status = source.status
            dest.verified_receipt = source.verified_receipt or dest.verified_receipt
            dest.note = source.note or dest.note
            dest.fee_amount_snapshot = source.fee_amount_snapshot or dest.fee_amount_snapshot
            dest.updated_by = source.updated_by or dest.updated_by
            dest.version += 1
            dest.field_updated_at = {**(dest.field_updated_at or {}), "status": now_iso}
            update_fields = [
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

    for reg in EventRegistration.objects.filter(member=guest_locked):
        duplicate = EventRegistration.objects.filter(
            category_id=reg.category_id,
            member=target_locked,
            status__in=[
                EventRegistration.Status.REGISTERED,
                EventRegistration.Status.CHECKED_IN,
            ],
        ).first()
        if duplicate is not None:
            Match.objects.filter(side_a_registration=reg).update(side_a_registration=duplicate)
            Match.objects.filter(side_b_registration=reg).update(side_b_registration=duplicate)
            Match.objects.filter(winner_registration=reg).update(winner_registration=duplicate)
            for perf in PerformanceEntry.objects.filter(registration=reg):
                if not PerformanceEntry.objects.filter(
                    category_id=perf.category_id, registration=duplicate
                ).exists():
                    perf.registration = duplicate
                    perf.save(update_fields=["registration"])
            for fol in Follow.objects.filter(registration=reg):
                if not Follow.objects.filter(
                    member_id=fol.member_id, registration=duplicate
                ).exists():
                    fol.registration = duplicate
                    fol.save(update_fields=["registration"])
                else:
                    fol.delete()
            RegistrationEditSuggestion.objects.filter(registration=reg).update(
                registration=duplicate
            )
            PaymentReceiptTarget.objects.filter(registration=reg).update(registration=duplicate)
            # Transfer PER_ENTRY payment statuses before deleting duplicate registration.
            for g_eps in EntryPaymentStatus.objects.filter(registration=reg):
                dest_member_id = (
                    target_locked.id if g_eps.member_id == guest_locked.id else g_eps.member_id
                )
                t_eps = EntryPaymentStatus.objects.filter(
                    festival_id=g_eps.festival_id,
                    member_id=dest_member_id,
                    registration=duplicate,
                ).first()
                if t_eps is None:
                    g_eps.member_id = dest_member_id
                    g_eps.registration = duplicate
                    g_eps.save(update_fields=["member", "registration"])
                else:
                    _merge_entry_payment_row(g_eps, t_eps)
            # The kept entry's own answers win; the removed entry only fills what is empty.
            kept_answers = dict(duplicate.custom_intake_responses or {})
            for key, value in (reg.custom_intake_responses or {}).items():
                if kept_answers.get(key) in (None, ""):
                    kept_answers[key] = value
            duplicate.custom_intake_responses = kept_answers
            if duplicate.rules_declaration_accepted_at is None:
                duplicate.rules_declaration_accepted_at = reg.rules_declaration_accepted_at
            duplicate.save(
                update_fields=[
                    "custom_intake_responses",
                    "rules_declaration_accepted_at",
                    "updated_at",
                ]
            )
            reg.delete()
        else:
            reg.member = target_locked
            reg.save(update_fields=["member"])

    EventRegistration.objects.filter(registered_by=guest_locked).update(registered_by=target_locked)
    Team.objects.filter(captain_member=guest_locked).update(captain_member=target_locked)
    TeamMember.objects.filter(member=guest_locked).update(member=target_locked)
    Match.objects.filter(recorded_by=guest_locked).update(recorded_by=target_locked)

    # Transfer member-keyed community/workflow records without duplicates
    for fol in Follow.objects.filter(member=guest_locked):
        if not Follow.objects.filter(
            member=target_locked, registration_id=fol.registration_id
        ).exists():
            fol.member = target_locked
            fol.save(update_fields=["member"])
        else:
            fol.delete()

    RegistrationRequest.objects.filter(matched_member=guest_locked).update(
        matched_member=target_locked
    )
    RegistrationEditSuggestion.objects.filter(target_member=guest_locked).update(
        target_member=target_locked
    )
    RegistrationEditSuggestion.objects.filter(submitted_by_member=guest_locked).update(
        submitted_by_member=target_locked
    )
    EventFeedbackNote.objects.filter(author=guest_locked).update(author=target_locked)
    EventAward.objects.filter(member=guest_locked).update(member=target_locked)
    TalentNomination.objects.filter(linked_member=guest_locked).update(linked_member=target_locked)
    TalentNomination.objects.filter(submitted_by_member=guest_locked).update(
        submitted_by_member=target_locked
    )
    PaymentReceipt.objects.filter(uploaded_by_member=guest_locked).update(
        uploaded_by_member=target_locked
    )

    for ltp in LastingTeamPlayer.objects.filter(member=guest_locked):
        if (
            ltp.left_at is None
            and LastingTeamPlayer.objects.filter(
                team_id=ltp.team_id, member=target_locked, left_at__isnull=True
            ).exists()
        ):
            ltp.delete()
        else:
            ltp.member = target_locked
            ltp.save(update_fields=["member"])

    for prt in PaymentReceiptTarget.objects.filter(member=guest_locked):
        if prt.registration_id is not None:
            exists = PaymentReceiptTarget.objects.filter(
                receipt_id=prt.receipt_id,
                member=target_locked,
                registration_id=prt.registration_id,
            ).exists()
        else:
            exists = PaymentReceiptTarget.objects.filter(
                receipt_id=prt.receipt_id,
                member=target_locked,
                registration__isnull=True,
            ).exists()
        if not exists:
            prt.member = target_locked
            prt.save(update_fields=["member"])
        else:
            prt.delete()

    for g_eps in EntryPaymentStatus.objects.filter(member=guest_locked):
        if g_eps.registration_id is None:
            t_eps = EntryPaymentStatus.objects.filter(
                festival_id=g_eps.festival_id,
                member=target_locked,
                module_id=g_eps.module_id,
                registration__isnull=True,
            ).first()
        else:
            t_eps = EntryPaymentStatus.objects.filter(
                festival_id=g_eps.festival_id,
                member=target_locked,
                registration_id=g_eps.registration_id,
            ).first()
        if t_eps is None:
            g_eps.member = target_locked
            g_eps.save(update_fields=["member"])
        else:
            _merge_entry_payment_row(g_eps, t_eps)

    for g_ps in ParticipantPaymentStatus.objects.filter(member=guest_locked):
        t_ps = ParticipantPaymentStatus.objects.filter(
            festival_id=g_ps.festival_id, member=target_locked
        ).first()
        if t_ps is None:
            g_ps.member = target_locked
            g_ps.save(update_fields=["member"])
        else:
            if payment_status_rank.get(g_ps.status, 0) > payment_status_rank.get(t_ps.status, 0):
                t_ps.status = g_ps.status
                t_ps.verified_receipt = g_ps.verified_receipt or t_ps.verified_receipt
                t_ps.note = g_ps.note or t_ps.note
                t_ps.version += 1
                t_ps.field_updated_at = {**(t_ps.field_updated_at or {}), "status": now_iso}
                t_ps.save(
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
                t_ps.status == ParticipantPaymentStatus.Status.VERIFIED
                and not t_ps.verified_receipt_id
                and g_ps.verified_receipt_id
            ):
                t_ps.verified_receipt_id = g_ps.verified_receipt_id
                t_ps.save(update_fields=["verified_receipt", "updated_at"])
            g_ps.delete()

    for score in JudgeScore.objects.filter(judge_member=guest_locked):
        if not JudgeScore.objects.filter(
            entry_id=score.entry_id, judge_member=target_locked
        ).exists():
            score.judge_member = target_locked
            score.save(update_fields=["judge_member"])
        else:
            score.delete()

    target_locked.version += 1
    target_locked.field_updated_at = timestamps
    target_locked.save()

    # Invalidate claim code and retire duplicate Guest profile
    guest_locked.claim_code = None
    guest_locked.delete()

    sync_django_admin_flags(target_locked.user)
    return target_locked


@transaction.atomic
def claim_guest_profile_by_code(target: MemberProfile, claim_code: str) -> MemberProfile:
    normalized = claim_code.strip().upper()
    guest = (
        MemberProfile.objects.select_for_update()
        .filter(claim_code=normalized, is_guest_profile=True, user__isnull=True)
        .first()
    )
    if guest is None:
        raise ValidationError("Invalid or already-claimed Guest Claim Code.")
    return merge_guest_into_profile(guest, target)
