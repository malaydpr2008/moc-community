"""Pluggable EntitySyncHandler registry (Slice 02: MemberProfile + GuestProfile)."""

from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError
from django.core.validators import validate_email

from accounts.models import MemberProfile, RoleAssignment, derive_age_group, validate_e164_phone
from accounts.services.guests import generate_claim_code
from accounts.services.roles import member_has_any_role, member_is_member_staff
from core.history import diff, record

PROFILE_SYNC_FIELDS = {
    "full_name",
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
    "skills_interests",
    "preferred_language",
    "directory_opt_in",
    # Spec 010: staff may set the email of a card not linked to an account (ignored otherwise).
    "email",
}

# Spec 010: a card typed in by staff (walk-in or register) can carry the core details at once.
GUEST_CREATE_FIELDS = {
    "full_name",
    "phone",
    "email",
    "age_group",
    "gender",
    "date_of_birth",
    "approx_age",
    "father_or_spouse_name",
    "village_unit",
    "district",
    "address",
    "work_occupation",
    "is_guest_profile",
    "claim_code",
}


class ForbiddenSyncError(Exception):
    pass


class InvalidSyncPayloadError(Exception):
    pass


class MemberProfileSyncHandler:
    entity_type = "MemberProfile"

    def get_instance(self, entity_id: UUID) -> MemberProfile | None:
        return MemberProfile.objects.filter(pk=entity_id).first()

    def snapshot(self, instance: MemberProfile) -> dict[str, Any]:
        return {
            "full_name": instance.full_name,
            "phone": instance.phone,
            "date_of_birth": instance.date_of_birth.isoformat() if instance.date_of_birth else None,
            "approx_age": instance.approx_age,
            "age_group": instance.age_group,
            "gender": instance.gender,
            "father_or_spouse_name": instance.father_or_spouse_name,
            "village_unit": instance.village_unit,
            "district": instance.district,
            "address": instance.address,
            "work_occupation": instance.work_occupation,
            "skills_interests": list(instance.skills_interests or []),
            "preferred_language": instance.preferred_language,
            "directory_opt_in": instance.directory_opt_in,
            "is_guest_profile": instance.is_guest_profile,
            "claim_code": instance.claim_code,
            "email": instance.email,
        }

    def check_permission(
        self,
        actor: MemberProfile,
        instance: MemberProfile | None,
        payload: dict[str, Any],
    ) -> None:
        # Spec 010: Member managers add and edit member cards like Organizers.
        is_member_staff = member_is_member_staff(actor)
        is_scorer_or_above = is_member_staff or member_has_any_role(
            actor, {RoleAssignment.Role.SCORER}
        )

        if instance is None:
            # Creating a new record offline is only allowed for cards not linked to an account.
            if payload.get("is_guest_profile") is True and is_scorer_or_above:
                return
            raise ForbiddenSyncError(
                "Only Member managers, Scorers, Organizers, or Admins can add member cards."
            )

        if instance.deleted_at is not None:
            raise ForbiddenSyncError("This member card was deleted.")
        if instance.pk == actor.pk:
            return
        if is_member_staff:
            return
        if instance.is_guest_profile and is_scorer_or_above:
            return
        raise ForbiddenSyncError("You do not have permission to edit this profile.")

    def validate_fields(
        self, fields: dict[str, Any], *, is_create_guest: bool = False
    ) -> dict[str, Any]:
        allowed = GUEST_CREATE_FIELDS if is_create_guest else PROFILE_SYNC_FIELDS
        cleaned: dict[str, Any] = {}
        for key, value in fields.items():
            if key not in allowed:
                continue
            if key == "phone":
                val_str = str(value or "").strip()
                if val_str:
                    try:
                        validate_e164_phone(val_str)
                    except ValidationError as exc:
                        raise InvalidSyncPayloadError(exc.messages[0]) from exc
                cleaned[key] = val_str
            elif key == "date_of_birth":
                if value in (None, ""):
                    cleaned[key] = None
                elif isinstance(value, str):
                    try:
                        cleaned[key] = date.fromisoformat(value)
                    except ValueError as exc:
                        raise InvalidSyncPayloadError("Invalid date_of_birth format.") from exc
                else:
                    cleaned[key] = value
            elif key == "skills_interests":
                if not isinstance(value, list):
                    raise InvalidSyncPayloadError("skills_interests must be a list.")
                cleaned[key] = [str(x).strip()[:40] for x in value[:20] if str(x).strip()]
            elif key == "directory_opt_in":
                cleaned[key] = bool(value)
            elif key == "email":
                email = str(value or "").strip().lower()
                if email:
                    try:
                        validate_email(email)
                    except ValidationError as exc:
                        raise InvalidSyncPayloadError("Invalid email address.") from exc
                cleaned[key] = email[:254]
            elif key == "approx_age":
                if value in (None, ""):
                    cleaned[key] = None
                else:
                    try:
                        age_int = int(value)
                    except (TypeError, ValueError) as exc:
                        raise InvalidSyncPayloadError(
                            "approx_age must be a whole number between 1 and 120."
                        ) from exc
                    if age_int < 1 or age_int > 120:
                        raise InvalidSyncPayloadError("approx_age must be between 1 and 120.")
                    cleaned[key] = age_int
            elif key in ("father_or_spouse_name", "village_unit", "district"):
                max_len = 150 if key == "father_or_spouse_name" else 120
                cleaned[key] = str(value or "").strip()[:max_len]
            elif key in ("address", "work_occupation"):
                cleaned[key] = str(value or "").strip()[: 500 if key == "address" else 120]
            elif key == "full_name":
                name = str(value or "").strip()
                if not name:
                    raise InvalidSyncPayloadError("full_name cannot be empty.")
                cleaned[key] = name[:150]
            else:
                cleaned[key] = value
        return cleaned

    def create_instance(
        self,
        entity_id: UUID,
        payload: dict[str, Any],
        field_timestamps: dict[str, str],
        actor: MemberProfile | None = None,
    ) -> MemberProfile:
        cleaned = self.validate_fields(payload, is_create_guest=True)
        if "full_name" not in cleaned:
            raise InvalidSyncPayloadError("full_name is required for a Guest profile.")

        requested_code = str(cleaned.get("claim_code") or "").strip().upper()
        if requested_code and not MemberProfile.objects.filter(claim_code=requested_code).exists():
            claim_code = requested_code[:16]
        else:
            claim_code = generate_claim_code()

        profile = MemberProfile.objects.create(
            id=entity_id,
            user=None,
            full_name=cleaned["full_name"],
            phone=cleaned.get("phone", ""),
            email=cleaned.get("email", ""),
            age_group=cleaned.get("age_group", ""),
            gender=cleaned.get("gender", ""),
            date_of_birth=cleaned.get("date_of_birth"),
            approx_age=cleaned.get("approx_age"),
            father_or_spouse_name=cleaned.get("father_or_spouse_name", ""),
            village_unit=cleaned.get("village_unit", ""),
            district=cleaned.get("district", ""),
            address=cleaned.get("address", ""),
            work_occupation=cleaned.get("work_occupation", ""),
            directory_opt_in=False,
            is_guest_profile=True,
            claim_code=claim_code,
            added_by=actor,
            version=1,
            field_updated_at=dict(field_timestamps),
        )
        record(actor, "member.add", "member", profile.pk, profile.full_name)
        return profile

    def after_change(
        self, actor: MemberProfile, before: dict[str, Any], instance: MemberProfile
    ) -> None:
        """History for an edit (spec 010); a member editing their own card is not recorded."""
        if actor.pk == instance.pk:
            return
        changes = diff(before, self.snapshot(instance))
        if changes:
            record(actor, "member.edit", "member", instance.pk, instance.full_name, changes)

    def apply_fields(
        self,
        instance: MemberProfile,
        fields: dict[str, Any],
        timestamps: dict[str, str],
    ) -> MemberProfile:
        cleaned = self.validate_fields(fields, is_create_guest=False)
        if instance.user_id is not None:
            cleaned.pop("email", None)  # a signed-in member's email comes from their account
        for key, value in cleaned.items():
            setattr(instance, key, value)
        if "date_of_birth" in cleaned and not cleaned.get("age_group") and instance.date_of_birth:
            instance.age_group = derive_age_group(instance.date_of_birth)
        instance.version += 1
        instance.field_updated_at = timestamps
        instance.save()
        return instance


def _build_handlers() -> dict[str, Any]:
    from events.services.control import ControlActionSyncHandler
    from events.services.lineups import MatchLineupSyncHandler
    from events.services.sync_handlers import (
        ActivityModuleSyncHandler,
        CategoryPodiumSyncHandler,
        DirectPodiumHeatSyncHandler,
        EventRegistrationSyncHandler,
        FestivalSyncHandler,
        JudgeScoreSyncHandler,
        MatchSyncHandler,
        PerformanceEntrySyncHandler,
        RegistrationRequestSyncHandler,
        ScheduleBlockSyncHandler,
        ScheduleBreakSyncHandler,
        ScheduleTrackSyncHandler,
    )
    from events.services.team_entries import TeamEntryPlayerSyncHandler

    return {
        "MemberProfile": MemberProfileSyncHandler(),
        "Festival": FestivalSyncHandler(),
        "ActivityModule": ActivityModuleSyncHandler(),
        "Match": MatchSyncHandler(),
        "EventRegistration": EventRegistrationSyncHandler(),
        "PerformanceEntry": PerformanceEntrySyncHandler(),
        "JudgeScore": JudgeScoreSyncHandler(),
        "MatchLineup": MatchLineupSyncHandler(),
        "TeamEntryPlayer": TeamEntryPlayerSyncHandler(),
        "RegistrationRequest": RegistrationRequestSyncHandler(),
        "ScheduleTrack": ScheduleTrackSyncHandler(),
        "ScheduleBlock": ScheduleBlockSyncHandler(),
        "ScheduleBreak": ScheduleBreakSyncHandler(),
        "DirectPodiumHeat": DirectPodiumHeatSyncHandler(),
        "CategoryPodium": CategoryPodiumSyncHandler(),
        "ControlAction": ControlActionSyncHandler(),
    }


def get_sync_handler(entity_type: str) -> Any:
    handler = _build_handlers().get(entity_type)
    if handler is None:
        raise InvalidSyncPayloadError(f"Unsupported entity_type '{entity_type}'.")
    return handler
