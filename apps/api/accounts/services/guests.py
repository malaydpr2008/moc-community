"""Guest profile creation, claim-code generation, self-claim, and Admin merge."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime

from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.roles import sync_django_admin_flags

CLAIM_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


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

    # Copy missing fields from Guest without overwriting non-empty user fields
    fillable_fields = [
        "phone",
        "date_of_birth",
        "approx_age",
        "age_group",
        "gender",
        "father_or_spouse_name",
        "village_unit",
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
        EventRegistration,
        JudgeScore,
        Match,
        PerformanceEntry,
        Team,
        TeamMember,
    )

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
            reg.delete()
        else:
            reg.member = target_locked
            reg.save(update_fields=["member"])

    EventRegistration.objects.filter(registered_by=guest_locked).update(registered_by=target_locked)
    Team.objects.filter(captain_member=guest_locked).update(captain_member=target_locked)
    TeamMember.objects.filter(member=guest_locked).update(member=target_locked)
    Match.objects.filter(recorded_by=guest_locked).update(recorded_by=target_locked)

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
