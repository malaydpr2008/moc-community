"""Pluggable EntitySyncHandler registry (Slice 02: MemberProfile + GuestProfile)."""

from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError

from accounts.models import MemberProfile, RoleAssignment, derive_age_group, validate_e164_phone
from accounts.services.guests import generate_claim_code
from accounts.services.roles import member_has_any_role

PROFILE_SYNC_FIELDS = {
    "full_name",
    "phone",
    "date_of_birth",
    "age_group",
    "gender",
    "address",
    "work_occupation",
    "skills_interests",
    "preferred_language",
    "directory_opt_in",
}

GUEST_CREATE_FIELDS = {
    "full_name",
    "phone",
    "age_group",
    "gender",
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
            "age_group": instance.age_group,
            "gender": instance.gender,
            "address": instance.address,
            "work_occupation": instance.work_occupation,
            "skills_interests": list(instance.skills_interests or []),
            "preferred_language": instance.preferred_language,
            "directory_opt_in": instance.directory_opt_in,
            "is_guest_profile": instance.is_guest_profile,
            "claim_code": instance.claim_code,
        }

    def check_permission(
        self,
        actor: MemberProfile,
        instance: MemberProfile | None,
        payload: dict[str, Any],
    ) -> None:
        is_admin_or_org = member_has_any_role(
            actor, {RoleAssignment.Role.ADMIN, RoleAssignment.Role.ORGANIZER}
        )
        is_scorer_or_above = member_has_any_role(
            actor,
            {
                RoleAssignment.Role.ADMIN,
                RoleAssignment.Role.ORGANIZER,
                RoleAssignment.Role.SCORER,
            },
        )

        if instance is None:
            # Creating a new record offline is only allowed for walk-in Guest profiles by Scorer+
            if payload.get("is_guest_profile") is True and is_scorer_or_above:
                return
            raise ForbiddenSyncError(
                "Only Scorers, Organizers, or Admins can create walk-in Guests."
            )

        if instance.pk == actor.pk:
            return
        if is_admin_or_org:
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

        return MemberProfile.objects.create(
            id=entity_id,
            user=None,
            full_name=cleaned["full_name"],
            phone=cleaned.get("phone", ""),
            age_group=cleaned.get("age_group", ""),
            gender=cleaned.get("gender", ""),
            directory_opt_in=False,
            is_guest_profile=True,
            claim_code=claim_code,
            version=1,
            field_updated_at=dict(field_timestamps),
        )

    def apply_fields(
        self,
        instance: MemberProfile,
        fields: dict[str, Any],
        timestamps: dict[str, str],
    ) -> MemberProfile:
        cleaned = self.validate_fields(fields, is_create_guest=False)
        for key, value in cleaned.items():
            setattr(instance, key, value)
        if "date_of_birth" in cleaned and not cleaned.get("age_group") and instance.date_of_birth:
            instance.age_group = derive_age_group(instance.date_of_birth)
        instance.version += 1
        instance.field_updated_at = timestamps
        instance.save()
        return instance


def _build_handlers() -> dict[str, Any]:
    from events.services.sync_handlers import (
        EventRegistrationSyncHandler,
        JudgeScoreSyncHandler,
        MatchSyncHandler,
        PerformanceEntrySyncHandler,
    )

    return {
        "MemberProfile": MemberProfileSyncHandler(),
        "Match": MatchSyncHandler(),
        "EventRegistration": EventRegistrationSyncHandler(),
        "PerformanceEntry": PerformanceEntrySyncHandler(),
        "JudgeScore": JudgeScoreSyncHandler(),
    }


def get_sync_handler(entity_type: str) -> Any:
    handler = _build_handlers().get(entity_type)
    if handler is None:
        raise InvalidSyncPayloadError(f"Unsupported entity_type '{entity_type}'.")
    return handler
