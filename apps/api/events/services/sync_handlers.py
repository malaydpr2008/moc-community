"""Offline Sync handlers for Match and EventRegistration (Slice 03)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError

from accounts.models import MemberProfile
from events.models import EventCategory, EventRegistration, Match
from events.permissions import can_edit_match, can_score_module
from events.services.brackets import advance_knockout_winner
from events.services.casual import create_casual_match
from events.services.templates import validate_and_normalize_score_payload
from sync_engine.handlers import ForbiddenSyncError, InvalidSyncPayloadError

MATCH_UPDATE_FIELDS = {
    "score_payload",
    "status",
    "winner_side",
    "is_draw",
    "court_or_table",
    "round_label",
    "notes",
}

REGISTRATION_UPDATE_FIELDS = {
    "status",
    "seed_number",
}


class MatchSyncHandler:
    entity_type = "Match"

    def get_instance(self, entity_id: UUID) -> Match | None:
        return (
            Match.objects.select_related(
                "category__module__festival",
                "side_a_registration__member",
                "side_a_registration__team",
                "side_b_registration__member",
                "side_b_registration__team",
            )
            .filter(pk=entity_id)
            .first()
        )

    def snapshot(self, instance: Match) -> dict[str, Any]:
        return {
            "category_id": str(instance.category_id),
            "round_label": instance.round_label,
            "court_or_table": instance.court_or_table,
            "score_payload": dict(instance.score_payload or {}),
            "winner_side": instance.winner_side,
            "is_draw": instance.is_draw,
            "status": instance.status,
            "notes": instance.notes,
        }

    def check_permission(
        self,
        actor: MemberProfile,
        instance: Match | None,
        payload: dict[str, Any],
    ) -> None:
        if instance is None:
            # Offline creation: casual match (any Member) or manual tournament match (Scorer+)
            if payload.get("is_casual") or payload.get("casual_preset"):
                return
            category_id = payload.get("category_id")
            if not category_id:
                raise ForbiddenSyncError("category_id or casual_preset is required.")
            category = (
                EventCategory.objects.select_related("module__festival")
                .filter(pk=category_id)
                .first()
            )
            if category is None:
                return  # Will be caught as invalid in create_instance
            if category.module.festival.is_casual_bucket:
                return
            if not can_score_module(actor, category.module):
                raise ForbiddenSyncError(
                    "You do not have permission to create matches in this module."
                )
            return

        if not can_edit_match(actor, instance):
            raise ForbiddenSyncError("You do not have permission to score or edit this match.")

    def validate_fields(
        self, fields: dict[str, Any], *, is_create_guest: bool = False
    ) -> dict[str, Any]:
        cleaned: dict[str, Any] = {}
        for key, value in fields.items():
            if key not in MATCH_UPDATE_FIELDS:
                continue
            if key == "status":
                val = str(value or "").upper()
                if val not in set(Match.Status.values):
                    raise InvalidSyncPayloadError(f"Invalid match status '{val}'.")
                cleaned[key] = val
            elif key == "winner_side":
                val = str(value or "").upper()
                if val not in ("", "A", "B"):
                    raise InvalidSyncPayloadError("winner_side must be '', 'A', or 'B'.")
                cleaned[key] = val
            elif key == "is_draw":
                cleaned[key] = bool(value)
            elif key == "score_payload":
                if not isinstance(value, dict):
                    raise InvalidSyncPayloadError("score_payload must be a JSON object.")
                cleaned[key] = value
            elif key in ("court_or_table", "round_label"):
                cleaned[key] = str(value or "").strip()[:64]
            elif key == "notes":
                cleaned[key] = str(value or "").strip()[:500]
        return cleaned

    def create_instance(
        self,
        entity_id: UUID,
        payload: dict[str, Any],
        field_timestamps: dict[str, str],
        actor: MemberProfile | None = None,
    ) -> Match:
        if actor is None:
            raise InvalidSyncPayloadError("Authenticated actor is required.")

        # Casual match offline creation (supports casual_preset even if category_id is omitted)
        if payload.get("is_casual") or payload.get("casual_preset"):
            preset = str(payload.get("casual_preset") or payload.get("game_preset") or "carrom")
            opp_id = payload.get("opponent_member_id")
            try:
                opp_uuid = UUID(str(opp_id)) if opp_id else None
            except ValueError as exc:
                raise InvalidSyncPayloadError("Invalid opponent_member_id.") from exc
            try:
                return create_casual_match(
                    actor=actor,
                    game_preset=preset,
                    opponent_member_id=opp_uuid,
                    opponent_name=str(payload.get("opponent_name") or ""),
                    score_payload=payload.get("score_payload") or {},
                    winner_side=str(payload.get("winner_side") or ""),
                    status=str(payload.get("status") or Match.Status.COMPLETED),
                    notes=str(payload.get("notes") or ""),
                    match_id=entity_id,
                )
            except DjangoValidationError as exc:
                raise InvalidSyncPayloadError(exc.messages[0]) from exc

        # Tournament manual match offline creation
        category_id = payload.get("category_id")
        category = (
            EventCategory.objects.select_related("module__festival").filter(pk=category_id).first()
        )
        if category is None:
            raise InvalidSyncPayloadError("Target EventCategory not found.")

        reg_a = EventRegistration.objects.filter(
            pk=payload.get("side_a_registration_id"), category=category
        ).first()
        reg_b = EventRegistration.objects.filter(
            pk=payload.get("side_b_registration_id"), category=category
        ).first()
        if reg_a is None or reg_b is None or reg_a.id == reg_b.id:
            raise InvalidSyncPayloadError(
                "Valid distinct side_a and side_b registrations required."
            )

        new_status = str(payload.get("status") or Match.Status.SCHEDULED).upper()
        try:
            normalized_payload, winner_side, is_draw = validate_and_normalize_score_payload(
                template_type=category.module.template_type,
                template_config=category.module.template_config,
                score_payload=payload.get("score_payload") or {},
                side_a_name=reg_a.display_name,
                side_b_name=reg_b.display_name,
                is_knockout=category.format == EventCategory.Format.KNOCKOUT,
                status=new_status,
                explicit_winner_side=str(payload.get("winner_side") or ""),
            )
        except DjangoValidationError as exc:
            raise InvalidSyncPayloadError(exc.messages[0]) from exc

        winner_reg = reg_a if winner_side == "A" else reg_b if winner_side == "B" else None
        return Match.objects.create(
            id=entity_id,
            category=category,
            round_label=str(payload.get("round_label") or "Match")[:64],
            round_number=int(payload.get("round_number") or 1),
            court_or_table=str(payload.get("court_or_table") or "")[:64],
            side_a_registration=reg_a,
            side_b_registration=reg_b,
            score_payload=normalized_payload,
            winner_registration=winner_reg,
            winner_side=winner_side,
            is_draw=is_draw,
            status=new_status,
            notes=str(payload.get("notes") or "")[:500],
            recorded_by=actor,
            version=1,
            field_updated_at=dict(field_timestamps),
        )

    def apply_fields(
        self,
        instance: Match,
        fields: dict[str, Any],
        timestamps: dict[str, str],
    ) -> Match:
        cleaned = self.validate_fields(fields)
        new_status = cleaned.get("status", instance.status)
        raw_payload = cleaned.get("score_payload", instance.score_payload)
        explicit_winner = cleaned.get("winner_side", instance.winner_side)

        try:
            normalized_payload, inferred_winner, is_draw = validate_and_normalize_score_payload(
                template_type=instance.category.module.template_type,
                template_config=instance.category.module.template_config,
                score_payload=raw_payload,
                side_a_name=instance.side_a_name,
                side_b_name=instance.side_b_name,
                is_knockout=instance.category.format == EventCategory.Format.KNOCKOUT,
                status=new_status,
                explicit_winner_side=explicit_winner,
            )
        except DjangoValidationError as exc:
            raise InvalidSyncPayloadError(exc.messages[0]) from exc

        instance.score_payload = normalized_payload
        instance.status = new_status
        instance.winner_side = inferred_winner
        instance.is_draw = is_draw
        if inferred_winner == Match.Side.A:
            instance.winner_registration = instance.side_a_registration
        elif inferred_winner == Match.Side.B:
            instance.winner_registration = instance.side_b_registration
        else:
            instance.winner_registration = None

        for simple_field in ("court_or_table", "round_label", "notes"):
            if simple_field in cleaned:
                setattr(instance, simple_field, cleaned[simple_field])

        instance.version += 1
        instance.field_updated_at = timestamps
        instance.save()

        if instance.category.format == EventCategory.Format.KNOCKOUT:
            advance_knockout_winner(instance)

        return instance


class EventRegistrationSyncHandler:
    entity_type = "EventRegistration"

    def get_instance(self, entity_id: UUID) -> EventRegistration | None:
        return (
            EventRegistration.objects.select_related("category__module__festival", "member", "team")
            .filter(pk=entity_id)
            .first()
        )

    def snapshot(self, instance: EventRegistration) -> dict[str, Any]:
        return {
            "category_id": str(instance.category_id),
            "member_id": str(instance.member_id) if instance.member_id else None,
            "team_id": str(instance.team_id) if instance.team_id else None,
            "status": instance.status,
            "seed_number": instance.seed_number,
        }

    def check_permission(
        self,
        actor: MemberProfile,
        instance: EventRegistration | None,
        payload: dict[str, Any],
    ) -> None:
        if instance is None:
            category = (
                EventCategory.objects.select_related("module")
                .filter(pk=payload.get("category_id"))
                .first()
            )
            if category is None:
                return
            if not can_score_module(actor, category.module):
                raise ForbiddenSyncError(
                    "Only Organizers or scoped Scorers can sync offline walk-in registrations."
                )
            return

        if not can_score_module(actor, instance.category.module):
            raise ForbiddenSyncError("You do not have permission to update this registration.")

    def validate_fields(
        self, fields: dict[str, Any], *, is_create_guest: bool = False
    ) -> dict[str, Any]:
        cleaned: dict[str, Any] = {}
        for key, value in fields.items():
            if key not in REGISTRATION_UPDATE_FIELDS:
                continue
            if key == "status":
                val = str(value or "").upper()
                if val not in set(EventRegistration.Status.values):
                    raise InvalidSyncPayloadError(f"Invalid registration status '{val}'.")
                cleaned[key] = val
            elif key == "seed_number":
                if value in (None, ""):
                    cleaned[key] = None
                else:
                    seed = int(value)
                    if seed < 1 or seed > 256:
                        raise InvalidSyncPayloadError("seed_number must be between 1 and 256.")
                    cleaned[key] = seed
        return cleaned

    def create_instance(
        self,
        entity_id: UUID,
        payload: dict[str, Any],
        field_timestamps: dict[str, str],
        actor: MemberProfile | None = None,
    ) -> EventRegistration:
        category = EventCategory.objects.filter(pk=payload.get("category_id")).first()
        if category is None:
            raise InvalidSyncPayloadError("Target EventCategory not found.")
        member = MemberProfile.objects.filter(pk=payload.get("member_id")).first()
        if member is None:
            raise InvalidSyncPayloadError("Target MemberProfile not found for registration.")

        cleaned = self.validate_fields(payload)
        try:
            return EventRegistration.objects.create(
                id=entity_id,
                category=category,
                member=member,
                status=cleaned.get("status", EventRegistration.Status.CHECKED_IN),
                seed_number=cleaned.get("seed_number"),
                registered_by=actor,
                version=1,
                field_updated_at=dict(field_timestamps),
            )
        except IntegrityError as exc:
            raise InvalidSyncPayloadError(
                "This participant already has an active registration in this category."
            ) from exc

    def apply_fields(
        self,
        instance: EventRegistration,
        fields: dict[str, Any],
        timestamps: dict[str, str],
    ) -> EventRegistration:
        cleaned = self.validate_fields(fields)
        for key, value in cleaned.items():
            setattr(instance, key, value)
        instance.version += 1
        instance.field_updated_at = timestamps
        instance.save()
        return instance
