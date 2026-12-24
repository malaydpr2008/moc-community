"""Guest profile creation, claim-code generation, self-claim, and Admin merge."""

from __future__ import annotations

import re
import secrets
from datetime import UTC, datetime
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.models import GuardianLink, MemberProfile, RoleAssignment
from accounts.services.person_numbers import move_numbers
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
    card_id: UUID | None = None,
) -> MemberProfile:
    """Make a guest card. ``card_id`` is the id a phone gave the card while offline (spec 031)."""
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
    if card_id is not None:
        profile.pk = card_id
    profile.full_clean()
    profile.save(force_insert=True)
    return profile


def _staff_email(card: MemberProfile) -> str:
    """The card's email, unless it came from a public sign-up."""
    from events.models import RegistrationRequest

    if (
        not card.email
        or RegistrationRequest.objects.filter(
            matched_member=card, email__iexact=card.email
        ).exists()
    ):
        return ""
    return card.email


def _email_after_joining(guest: MemberProfile, target: MemberProfile) -> str:
    """ADR 0005: an email typed in a public form must not reach a card that was already there.

    Otherwise a stranger could sign up in someone's name, wait until staff join the two cards, and
    then claim the result. An email that staff gave stays; so does one that both cards have.
    """
    if guest.email and guest.email.casefold() == target.email.casefold():
        return target.email
    return _staff_email(target) or _staff_email(guest)


def _move_guardian_links(source: MemberProfile, target: MemberProfile) -> None:
    for field, other in (("guardian", "child"), ("child", "guardian")):
        for link in GuardianLink.objects.filter(**{field: source}):
            other_id = getattr(link, f"{other}_id")
            if (
                other_id == target.pk
                or GuardianLink.objects.filter(**{field: target, other: other_id}).exists()
            ):
                link.delete()
            else:
                setattr(link, field, target)
                link.save(update_fields=[field])


@transaction.atomic
def merge_guest_into_profile(
    guest: MemberProfile, target: MemberProfile, *, allow_guest_target: bool = False
) -> MemberProfile:
    guest_locked = MemberProfile.objects.select_for_update().get(pk=guest.pk)
    target_locked = MemberProfile.objects.select_for_update().get(pk=target.pk)

    if not guest_locked.is_guest_profile or guest_locked.user_id is not None:
        raise ValidationError("Source profile is not an unclaimed Guest profile.")
    if not allow_guest_target and (target_locked.is_guest_profile or target_locked.user_id is None):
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

    if target_locked.user_id is None:
        email = _email_after_joining(guest_locked, target_locked)
        if email != target_locked.email:
            target_locked.email = email
            timestamps["email"] = now_iso

    # Transfer any RoleAssignments from Guest to Target (deduplicated)
    for role_row in RoleAssignment.everything.filter(member=guest_locked):
        exists = RoleAssignment.everything.filter(
            member=target_locked,
            role=role_row.role,
            scope_festival_id=role_row.scope_festival_id,
            scope_module_id=role_row.scope_module_id,
            scope_item_id=role_row.scope_item_id,
            half_day=role_row.half_day,
        ).exists()
        if not exists:
            role_row.member = target_locked
            role_row.save(update_fields=["member"])
        else:
            role_row.delete()

    # Transfer Slice 03 & 04 EventRegistrations, Teams, TeamMembers, Matches, Performances & Scores
    from core.history import record
    from events.models import (
        CategoryPodium,
        DirectPodiumHeat,
        Draw,
        EventAward,
        EventFeedbackNote,
        EventRegistration,
        Follow,
        JudgeScore,
        LastingTeamPlayer,
        Match,
        PerformanceEntry,
        RegistrationEditSuggestion,
        RegistrationRequest,
        TalentNomination,
        Team,
        TeamMember,
    )
    from events.services import entry_photos
    from events.services.pairing import answer_text
    from events.services.volunteer_work import move as move_work

    active_statuses = (
        EventRegistration.Status.REGISTERED,
        EventRegistration.Status.CHECKED_IN,
    )

    def _replace_in_draw_slots(removed: EventRegistration, kept: EventRegistration) -> None:
        draw = Draw.objects.select_for_update().filter(category_id=removed.category_id).first()
        if draw is None or not isinstance(draw.slots, list):
            return
        old_id = str(removed.pk)
        new_id = str(kept.pk)
        if old_id not in draw.slots:
            return
        already_placed = new_id in draw.slots
        updated_slots = [
            (None if already_placed else new_id) if slot == old_id else slot for slot in draw.slots
        ]
        if updated_slots != draw.slots:
            draw.slots = updated_slots
            draw.version += 1
            draw.save(update_fields=["slots", "version", "updated_at"])

    def _dedupe_replace_ids(raw_ids: object, old_id: str, new_id: str) -> tuple[list[str], bool]:
        if not isinstance(raw_ids, list):
            return [], False
        if not any(str(item) == old_id for item in raw_ids):
            return raw_ids, False
        deduped: list[str] = []
        seen: set[str] = set()
        for item in raw_ids:
            mapped = new_id if str(item) == old_id else str(item)
            if mapped not in seen:
                seen.add(mapped)
                deduped.append(mapped)
        return deduped, True

    def _replace_in_podium_heats(removed: EventRegistration, kept: EventRegistration) -> None:
        old_id = str(removed.pk)
        new_id = str(kept.pk)
        for heat in DirectPodiumHeat.objects.select_for_update().filter(
            category_id=removed.category_id
        ):
            new_participants, p_changed = _dedupe_replace_ids(
                heat.participant_registration_ids, old_id, new_id
            )
            new_qualifiers, q_changed = _dedupe_replace_ids(
                heat.qualifier_registration_ids, old_id, new_id
            )
            if p_changed or q_changed:
                timestamps = dict(heat.field_updated_at or {})
                update_fields = ["version", "field_updated_at", "updated_at"]
                if p_changed:
                    heat.participant_registration_ids = new_participants
                    timestamps["participant_registration_ids"] = now_iso
                    update_fields.append("participant_registration_ids")
                if q_changed:
                    heat.qualifier_registration_ids = new_qualifiers
                    timestamps["qualifier_registration_ids"] = now_iso
                    update_fields.append("qualifier_registration_ids")
                heat.field_updated_at = timestamps
                heat.version += 1
                heat.save(update_fields=update_fields)

    def _preserve_category_podium(removed: EventRegistration, kept: EventRegistration) -> None:
        for podium_row in CategoryPodium.objects.select_for_update().filter(registration=removed):
            if CategoryPodium.objects.filter(
                category_id=podium_row.category_id, registration=kept
            ).exists():
                podium_row.delete()
            else:
                podium_row.registration = kept
                podium_row.version += 1
                podium_row.save(update_fields=["registration", "version", "updated_at"])

    def _fold_registration_into(
        removed: EventRegistration,
        kept: EventRegistration,
    ) -> None:
        Match.objects.filter(side_a_registration=removed).update(side_a_registration=kept)
        Match.objects.filter(side_b_registration=removed).update(side_b_registration=kept)
        Match.objects.filter(winner_registration=removed).update(winner_registration=kept)
        _replace_in_draw_slots(removed, kept)
        _replace_in_podium_heats(removed, kept)
        _preserve_category_podium(removed, kept)
        for perf in PerformanceEntry.objects.filter(registration=removed):
            if not PerformanceEntry.objects.filter(
                category_id=perf.category_id, registration=kept
            ).exists():
                perf.registration = kept
                perf.save(update_fields=["registration"])
        for fol in Follow.objects.filter(registration=removed):
            if not Follow.objects.filter(member_id=fol.member_id, registration=kept).exists():
                fol.registration = kept
                fol.save(update_fields=["registration"])
            else:
                fol.delete()
        entry_photos.move_all(removed, kept)
        RegistrationEditSuggestion.objects.filter(registration=removed).update(registration=kept)
        # The kept entry's own answers win; the removed entry only fills what is empty.
        is_team_kept = kept.team_id is not None
        kept_answers = dict(kept.custom_intake_responses or {})
        note_lines: list[str] = []
        removed_name = (
            removed.member.full_name if removed.member_id is not None else removed.display_name
        )
        for key, value in (removed.custom_intake_responses or {}).items():
            if value in (None, ""):
                continue
            if kept_answers.get(key) in (None, ""):
                kept_answers[key] = value
            elif is_team_kept and kept_answers.get(key) != value:
                note_lines.append(
                    f"{removed_name} – {answer_text(removed.category.module, key, str(value))}"
                )
        kept.custom_intake_responses = kept_answers
        update_fields = ["custom_intake_responses", "updated_at"]
        if kept.rules_declaration_accepted_at is None and removed.rules_declaration_accepted_at:
            if is_team_kept:
                note_lines.append(f"Rules accepted by {removed_name}")
            else:
                kept.rules_declaration_accepted_at = removed.rules_declaration_accepted_at
                update_fields.append("rules_declaration_accepted_at")
        if is_team_kept and removed.notes:
            note_lines.append(removed.notes)
        if note_lines:
            new_lines = [line for line in note_lines if line and line not in (kept.notes or "")]
            if new_lines:
                kept.notes = "\n".join([part for part in (kept.notes, *new_lines) if part])
                update_fields.append("notes")
        if not kept.performance_title and removed.performance_title:
            kept.performance_title = removed.performance_title
            update_fields.append("performance_title")
        if kept.seed_number is None and removed.seed_number is not None:
            kept.seed_number = removed.seed_number
            update_fields.append("seed_number")
        kept.save(update_fields=update_fields)
        record(
            None,
            "member.guest_merge.duplicate_entry",
            "event_registration",
            kept.id,
            kept.display_name,
            {
                "removed_registration_id": str(removed.id),
                "kept_registration_id": str(kept.id),
                "category_id": str(removed.category_id),
                "merged_into_team": is_team_kept,
            },
        )
        removed.delete()

    # Transfer TeamMember rows first, deduplicating when guest and target share a Team.
    moved_team_ids: set = set()
    for tm in TeamMember.objects.filter(member=guest_locked).select_related("team"):
        existing_tm = TeamMember.objects.filter(team_id=tm.team_id, member=target_locked).first()
        if existing_tm is not None:
            tm_update_fields: list[str] = []
            if not existing_tm.role_label and tm.role_label:
                existing_tm.role_label = tm.role_label
                tm_update_fields.append("role_label")
            merged_roles = list(existing_tm.roles or [])
            for role_code in tm.roles or []:
                if role_code not in merged_roles:
                    merged_roles.append(role_code)
            if merged_roles != list(existing_tm.roles or []):
                existing_tm.roles = merged_roles
                tm_update_fields.append("roles")
            if tm_update_fields:
                existing_tm.save(update_fields=tm_update_fields)
            record(
                None,
                "member.guest_merge.duplicate_team_member",
                "team_member",
                existing_tm.id,
                tm.team.name,
                {
                    "team_id": str(tm.team_id),
                    "category_id": str(tm.team.category_id),
                    "removed_team_member_id": str(tm.id),
                    "kept_team_member_id": str(existing_tm.id),
                },
            )
            tm.delete()
        else:
            tm.member = target_locked
            tm.save(update_fields=["member"])
            moved_team_ids.add(tm.team_id)

    for reg in EventRegistration.objects.filter(member=guest_locked).select_related(
        "category__module", "member"
    ):
        duplicate = EventRegistration.objects.filter(
            category_id=reg.category_id,
            member=target_locked,
            status__in=active_statuses,
        ).first()
        if duplicate is None and reg.status in active_statuses:
            duplicate = (
                EventRegistration.objects.filter(
                    category_id=reg.category_id,
                    team__members__member=target_locked,
                    status__in=active_statuses,
                )
                .distinct()
                .first()
            )
        if duplicate is not None:
            _fold_registration_into(reg, duplicate)
        else:
            reg.member = target_locked
            reg.save(update_fields=["member"])

    # Reverse case: guest moved into a team/pair where target already had an active solo entry
    # (fold target's solo entry into the team) or belongs to another team (record overlap for staff
    # without destroying a partner's team entry).
    if moved_team_ids:
        for team_reg in (
            EventRegistration.objects.filter(
                team_id__in=moved_team_ids,
                status__in=active_statuses,
            )
            .select_related("category__module", "team")
            .distinct()
        ):
            target_solo = (
                EventRegistration.objects.filter(
                    category_id=team_reg.category_id,
                    member=target_locked,
                    status__in=active_statuses,
                )
                .select_related("category__module", "member")
                .first()
            )
            if target_solo is not None:
                _fold_registration_into(target_solo, team_reg)
            other_team_reg_ids = list(
                EventRegistration.objects.filter(
                    category_id=team_reg.category_id,
                    team__members__member=target_locked,
                    status__in=active_statuses,
                )
                .exclude(team_id=team_reg.team_id)
                .values_list("id", flat=True)
                .distinct()
            )
            if other_team_reg_ids:
                record(
                    None,
                    "member.guest_merge.team_overlap",
                    "event_registration",
                    team_reg.id,
                    team_reg.display_name,
                    {
                        "category_id": str(team_reg.category_id),
                        "team_id": str(team_reg.team_id),
                        "other_registration_ids": [str(rid) for rid in other_team_reg_ids],
                    },
                )

    EventRegistration.objects.filter(registered_by=guest_locked).update(registered_by=target_locked)
    Team.objects.filter(captain_member=guest_locked).update(captain_member=target_locked)
    Match.objects.filter(recorded_by=guest_locked).update(recorded_by=target_locked)
    CategoryPodium.objects.filter(recorded_by=guest_locked).update(recorded_by=target_locked)
    DirectPodiumHeat.objects.filter(recorded_by=guest_locked).update(recorded_by=target_locked)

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

    _move_guardian_links(guest_locked, target_locked)
    move_numbers(guest_locked, target_locked)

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
    move_work(guest_locked, target_locked)
    guest_locked.delete()

    if target_locked.user is not None:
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
