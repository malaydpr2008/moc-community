"""Offline Sync handlers for Match and EventRegistration (Slice 03)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.utils.dateparse import parse_datetime

from accounts.models import MemberProfile
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    JudgeScore,
    Match,
    PerformanceEntry,
)
from events.permissions import (
    can_edit_match,
    can_judge_module,
    can_manage_festival,
    can_score_module,
)
from events.services.brackets import (
    NextMatchDecidedError,
    advance_knockout_winner,
    assert_can_clear_match_result,
    clear_knockout_advance,
    needs_winner,
)
from events.services.casual import create_casual_match
from events.services.cultural import (
    WINNERS_PUBLISHED_LOCK_MESSAGE,
    recompute_performance_score,
)
from events.services.innings import lineups_of
from events.services.templates import (
    validate_and_normalize_score_payload,
    validate_criterion_scores,
)
from sync_engine.handlers import ForbiddenSyncError, InvalidSyncPayloadError

MATCH_UPDATE_FIELDS = {
    "score_payload",
    "status",
    "winner_side",
    "is_draw",
    "court_or_table",
    "round_label",
    "scheduled_at",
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
            elif key == "scheduled_at":
                if value in (None, ""):
                    cleaned[key] = None
                else:
                    parsed = parse_datetime(str(value))
                    if parsed is None:
                        raise InvalidSyncPayloadError("Invalid scheduled_at datetime.")
                    cleaned[key] = parsed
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
            preset = str(payload.get("casual_preset") or payload.get("game_preset") or "")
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
        prev_status = instance.status
        new_status = cleaned.get("status", instance.status)
        raw_payload = cleaned.get("score_payload", instance.score_payload)
        explicit_winner = cleaned.get("winner_side", instance.winner_side)
        explicit_draw = cleaned.get("is_draw", instance.is_draw)

        if (
            new_status == Match.Status.IN_PROGRESS
            and instance.category.module.template_type
            != ActivityModule.TemplateType.CRICKET_INNINGS
        ):
            raise InvalidSyncPayloadError("live_innings_only")

        clearing = (
            prev_status in (Match.Status.COMPLETED, Match.Status.WALKOVER)
            and new_status == Match.Status.SCHEDULED
        )
        if clearing:
            try:
                assert_can_clear_match_result(instance)
            except NextMatchDecidedError as exc:
                raise InvalidSyncPayloadError("next_match_decided") from exc

        try:
            normalized_payload, inferred_winner, is_draw = validate_and_normalize_score_payload(
                template_type=instance.category.module.template_type,
                template_config=instance.category.module.template_config,
                score_payload=raw_payload,
                side_a_name=instance.side_a_name,
                side_b_name=instance.side_b_name,
                is_knockout=needs_winner(instance),
                status=new_status,
                explicit_winner_side=explicit_winner,
                explicit_is_draw=explicit_draw,
                lineups=lineups_of(instance),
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

        for simple_field in ("court_or_table", "round_label", "scheduled_at", "notes"):
            if simple_field in cleaned:
                setattr(instance, simple_field, cleaned[simple_field])

        instance.version += 1
        instance.field_updated_at = timestamps
        instance.save()

        if clearing:
            clear_knockout_advance(instance)
        elif instance.category.format in (
            EventCategory.Format.KNOCKOUT,
            EventCategory.Format.GROUPS_KNOCKOUT,
        ):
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


PERFORMANCE_UPDATE_FIELDS = {
    "title_or_topic",
    "order_number",
    "status",
    "award_label",
    "remarks",
}

JUDGE_SCORE_UPDATE_FIELDS = {
    "criterion_scores",
    "comment",
    "is_submitted",
}


class PerformanceEntrySyncHandler:
    entity_type = "PerformanceEntry"

    def get_instance(self, entity_id: UUID) -> PerformanceEntry | None:
        return (
            PerformanceEntry.objects.select_related(
                "category__module__festival",
                "registration__member",
                "registration__team",
            )
            .filter(pk=entity_id)
            .first()
        )

    def snapshot(self, instance: PerformanceEntry) -> dict[str, Any]:
        return {
            "category_id": str(instance.category_id),
            "registration_id": str(instance.registration_id),
            "title_or_topic": instance.title_or_topic,
            "order_number": instance.order_number,
            "status": instance.status,
            "award_label": instance.award_label,
            "remarks": instance.remarks,
        }

    def check_permission(
        self,
        actor: MemberProfile,
        instance: PerformanceEntry | None,
        payload: dict[str, Any],
    ) -> None:
        if instance is None:
            category = (
                EventCategory.objects.select_related("module")
                .filter(pk=payload.get("category_id"))
                .first()
            )
            if category is None:
                return  # Caught as invalid in create_instance
            if not can_manage_festival(actor, category.module.festival_id):
                raise ForbiddenSyncError(
                    "Only Festival Organizers or Admins can manage performance lineups."
                )
            return

        if not can_manage_festival(actor, instance.category.module.festival_id):
            raise ForbiddenSyncError(
                "Only Festival Organizers or Admins can edit performance entries."
            )

    def validate_fields(
        self, fields: dict[str, Any], *, is_create_guest: bool = False
    ) -> dict[str, Any]:
        cleaned: dict[str, Any] = {}
        for key, value in fields.items():
            if key not in PERFORMANCE_UPDATE_FIELDS:
                continue
            if key == "status":
                val = str(value or "").upper()
                if val not in set(PerformanceEntry.Status.values):
                    raise InvalidSyncPayloadError(f"Invalid performance status '{val}'.")
                cleaned[key] = val
            elif key == "order_number":
                try:
                    num = int(value)
                except (TypeError, ValueError) as exc:
                    raise InvalidSyncPayloadError("order_number must be an integer.") from exc
                if num < 1 or num > 5000:
                    raise InvalidSyncPayloadError("order_number must be between 1 and 5000.")
                cleaned[key] = num
            elif key == "title_or_topic":
                cleaned[key] = str(value or "").strip()[:200]
            elif key == "award_label":
                cleaned[key] = str(value or "").strip()[:120]
            elif key == "remarks":
                cleaned[key] = str(value or "").strip()[:1000]
        return cleaned

    def create_instance(
        self,
        entity_id: UUID,
        payload: dict[str, Any],
        field_timestamps: dict[str, str],
        actor: MemberProfile | None = None,
    ) -> PerformanceEntry:
        category = (
            EventCategory.objects.select_related("module__festival")
            .filter(pk=payload.get("category_id"))
            .first()
        )
        if category is None:
            raise InvalidSyncPayloadError("Target EventCategory not found.")
        registration = EventRegistration.objects.filter(
            pk=payload.get("registration_id"), category=category
        ).first()
        if registration is None:
            raise InvalidSyncPayloadError("Target EventRegistration not found in this category.")

        cleaned = self.validate_fields(payload)
        try:
            return PerformanceEntry.objects.create(
                id=entity_id,
                category=category,
                registration=registration,
                title_or_topic=cleaned.get("title_or_topic", registration.performance_title or ""),
                order_number=cleaned.get("order_number", 1),
                status=cleaned.get("status", PerformanceEntry.Status.SCHEDULED),
                award_label=cleaned.get("award_label", ""),
                remarks=cleaned.get("remarks", ""),
                version=1,
                field_updated_at=dict(field_timestamps),
            )
        except IntegrityError as exc:
            raise InvalidSyncPayloadError(
                "A performance entry already exists for this registration."
            ) from exc

    def apply_fields(
        self,
        instance: PerformanceEntry,
        fields: dict[str, Any],
        timestamps: dict[str, str],
    ) -> PerformanceEntry:
        cleaned = self.validate_fields(fields)
        for key, value in cleaned.items():
            setattr(instance, key, value)
        instance.version += 1
        instance.field_updated_at = timestamps
        instance.save()
        return instance


class JudgeScoreSyncHandler:
    entity_type = "JudgeScore"

    def get_instance(self, entity_id: UUID) -> JudgeScore | None:
        return (
            JudgeScore.objects.select_related(
                "entry__category__module__festival",
                "judge_member",
            )
            .filter(pk=entity_id)
            .first()
        )

    def resolve_instance(
        self, entity_id: UUID, payload: dict[str, Any], actor: MemberProfile
    ) -> JudgeScore | None:
        """Resolve by pk or (entry_id, judge_member=actor) to prevent multi-device duplicates."""
        existing = self.get_instance(entity_id)
        if existing is not None:
            return existing
        entry_id = payload.get("entry_id")
        if entry_id:
            return (
                JudgeScore.objects.select_related(
                    "entry__category__module__festival",
                    "judge_member",
                )
                .filter(entry_id=entry_id, judge_member=actor)
                .first()
            )
        return None

    def snapshot(self, instance: JudgeScore) -> dict[str, Any]:
        return {
            "entry_id": str(instance.entry_id),
            "judge_member_id": str(instance.judge_member_id),
            "criterion_scores": {k: float(v) for k, v in (instance.criterion_scores or {}).items()},
            "total_score": float(instance.total_score),
            "comment": instance.comment,
            "is_submitted": instance.is_submitted,
        }

    def check_permission(
        self,
        actor: MemberProfile,
        instance: JudgeScore | None,
        payload: dict[str, Any],
    ) -> None:
        # Strict Judge isolation: never allow forging another judge's ID
        req_judge_id = payload.get("judge_member_id")
        if req_judge_id and str(req_judge_id) != str(actor.id):
            raise ForbiddenSyncError("Judges can only create or edit their own JudgeScore entries.")

        if instance is None:
            entry = (
                PerformanceEntry.objects.select_related("category__module__festival")
                .filter(pk=payload.get("entry_id"))
                .first()
            )
            if entry is None:
                return  # Caught as invalid in create_instance
            if not can_judge_module(actor, entry.category.module):
                raise ForbiddenSyncError("You are not assigned as a Judge for this module.")
            return

        if instance.judge_member_id != actor.id:
            raise ForbiddenSyncError("Judges can only view and edit their own JudgeScore entries.")
        if not can_judge_module(actor, instance.entry.category.module):
            raise ForbiddenSyncError("You are not assigned as a Judge for this module.")

    def validate_fields(
        self, fields: dict[str, Any], *, is_create_guest: bool = False
    ) -> dict[str, Any]:
        cleaned: dict[str, Any] = {}
        for key, value in fields.items():
            if key not in JUDGE_SCORE_UPDATE_FIELDS:
                continue
            if key == "criterion_scores":
                if not isinstance(value, dict):
                    raise InvalidSyncPayloadError("criterion_scores must be a JSON object.")
                cleaned[key] = value
            elif key == "comment":
                cleaned[key] = str(value or "").strip()[:1000]
            elif key == "is_submitted":
                cleaned[key] = bool(value)
        return cleaned

    def create_instance(
        self,
        entity_id: UUID,
        payload: dict[str, Any],
        field_timestamps: dict[str, str],
        actor: MemberProfile | None = None,
    ) -> JudgeScore:
        if actor is None:
            raise InvalidSyncPayloadError("Authenticated actor is required.")
        entry = (
            PerformanceEntry.objects.select_related("category__module__festival")
            .filter(pk=payload.get("entry_id"))
            .first()
        )
        if entry is None:
            raise InvalidSyncPayloadError("Target PerformanceEntry not found.")

        module = entry.category.module
        if module.template_type != ActivityModule.TemplateType.JUDGE_RUBRIC:
            raise InvalidSyncPayloadError("This module does not use Judge Rubric scoring.")
        if entry.category.winners_published:
            raise InvalidSyncPayloadError(WINNERS_PUBLISHED_LOCK_MESSAGE)

        cleaned = self.validate_fields(payload)
        is_submitted = cleaned.get("is_submitted", False)
        try:
            validated_scores, total_score = validate_criterion_scores(
                template_config=module.template_config,
                criterion_scores=cleaned.get("criterion_scores", {}),
                is_submitted=is_submitted,
            )
        except DjangoValidationError as exc:
            raise InvalidSyncPayloadError(exc.messages[0]) from exc

        score = JudgeScore.objects.create(
            id=entity_id,
            entry=entry,
            judge_member=actor,
            criterion_scores=validated_scores,
            total_score=total_score,
            comment=cleaned.get("comment", ""),
            is_submitted=is_submitted,
            version=1,
            field_updated_at=dict(field_timestamps),
        )
        recompute_performance_score(entry)
        return score

    def apply_fields(
        self,
        instance: JudgeScore,
        fields: dict[str, Any],
        timestamps: dict[str, str],
    ) -> JudgeScore:
        module = instance.entry.category.module
        if module.template_type != ActivityModule.TemplateType.JUDGE_RUBRIC:
            raise InvalidSyncPayloadError("This module does not use Judge Rubric scoring.")
        if instance.entry.category.winners_published:
            raise InvalidSyncPayloadError(WINNERS_PUBLISHED_LOCK_MESSAGE)

        cleaned = self.validate_fields(fields)
        raw_scores = cleaned.get("criterion_scores", instance.criterion_scores)
        is_submitted = cleaned.get("is_submitted", instance.is_submitted)
        try:
            validated_scores, total_score = validate_criterion_scores(
                template_config=module.template_config,
                criterion_scores=raw_scores,
                is_submitted=is_submitted,
            )
        except DjangoValidationError as exc:
            raise InvalidSyncPayloadError(exc.messages[0]) from exc

        instance.criterion_scores = validated_scores
        instance.total_score = total_score
        instance.is_submitted = is_submitted
        if "comment" in cleaned:
            instance.comment = cleaned["comment"]
        instance.version += 1
        instance.field_updated_at = timestamps
        instance.save()
        recompute_performance_score(instance.entry)
        return instance


class RegistrationRequestSyncHandler:
    """Spec 023: offline-capable atomic staff review actions for RegistrationRequest."""

    entity_type = "RegistrationRequest"

    def get_instance(self, entity_id: UUID) -> Any:
        from events.models import RegistrationRequest

        return (
            RegistrationRequest.objects.select_related("festival", "matched_member", "reviewed_by")
            .filter(pk=entity_id)
            .first()
        )

    def snapshot(self, instance: Any) -> dict[str, Any]:
        return {
            "status": instance.status,
            "reviewed_by_name": instance.reviewed_by.full_name if instance.reviewed_by else "",
            "reviewed_at": instance.reviewed_at.isoformat() if instance.reviewed_at else None,
            "review_note": instance.review_note,
            "matched_member_id": str(instance.matched_member_id)
            if instance.matched_member_id
            else None,
            "version": instance.version,
        }

    def check_permission(
        self,
        actor: MemberProfile,
        instance: Any | None,
        payload: dict[str, Any],
    ) -> None:
        from accounts.models import RoleAssignment
        from events.permissions import can_manage_festival

        if instance is None:
            raise ForbiddenSyncError("RegistrationRequest cannot be created through staff sync.")
        is_global_mm = RoleAssignment.objects.filter(
            member=actor, role=RoleAssignment.Role.MEMBER_MANAGER
        ).exists()
        if not (can_manage_festival(actor, instance.festival_id) or is_global_mm):
            raise ForbiddenSyncError(
                "Only Admins, event Organizers, or Member managers can review requests."
            )

    def validate_fields(
        self, fields: dict[str, Any], *, is_create_guest: bool = False
    ) -> dict[str, Any]:
        action = str(fields.get("action") or "").strip().lower()
        if action not in {"approve", "merge", "apply_correction", "reject", "undo"}:
            raise InvalidSyncPayloadError(f"Unsupported request action '{action}'.")
        for key, expected_type, label in (
            ("field_choices", dict, "JSON object"),
            ("category_ids", list, "JSON list"),
            ("add_category_ids", list, "JSON list"),
            ("remove_registration_ids", list, "JSON list"),
            ("partner_links", dict, "JSON object"),
        ):
            val = fields.get(key)
            if val is not None and not isinstance(val, expected_type):
                raise InvalidSyncPayloadError(f"{key} must be a {label}.")
        return {**fields, "action": action}

    def apply_fields(
        self,
        instance: Any,
        fields: dict[str, Any],
        timestamps: dict[str, str],
    ) -> Any:
        # RegistrationRequest conflicts are resolved in the Requests inbox, not via field overwrite.
        raise InvalidSyncPayloadError(
            "Resolve RegistrationRequest conflicts directly in the Requests tab."
        )

    def apply_command(
        self,
        actor: MemberProfile,
        instance: Any,
        mutation_id: UUID,
        base_version: int,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        from events.services import intake as intake_svc
        from sync_engine.models import SyncConflict, SyncMutationLog

        try:
            cleaned = self.validate_fields(payload)
        except InvalidSyncPayloadError as exc:
            return {
                "mutation_id": str(mutation_id),
                "status": "REJECTED_INVALID",
                "entity_id": str(instance.pk),
                "server_version": instance.version,
                "conflict_id": None,
                "detail": str(exc),
            }

        action = cleaned["action"]
        note = str(cleaned.get("review_note") or "")[:300]
        try:
            if action == "approve":
                partner_links = cleaned.get("partner_links")
                category_ids = cleaned.get("category_ids")
                updated = intake_svc.approve_request(
                    instance.pk,
                    actor=actor,
                    base_version=base_version,
                    category_ids=[str(x) for x in category_ids]
                    if category_ids is not None
                    else None,
                    partner_links={str(k): str(v) for k, v in partner_links.items()}
                    if partner_links is not None
                    else None,
                    allow_non_new=bool(cleaned.get("allow_non_new", False)),
                    review_note=note,
                )
            elif action == "merge":
                updated = intake_svc.merge_request(
                    instance.pk,
                    actor=actor,
                    target_member_id=cleaned["target_member_id"],
                    field_choices=cleaned.get("field_choices") or {},
                    add_items=bool(cleaned.get("add_items", True)),
                    base_version=base_version,
                    review_note=note,
                )
            elif action == "apply_correction":
                updated = intake_svc.apply_correction(
                    instance.pk,
                    actor=actor,
                    target_member_id=cleaned["target_member_id"],
                    field_choices=cleaned.get("field_choices") or {},
                    add_category_ids=cleaned.get("add_category_ids"),
                    remove_registration_ids=cleaned.get("remove_registration_ids") or [],
                    base_version=base_version,
                    review_note=note,
                )
            elif action == "reject":
                updated = intake_svc.reject_request(
                    instance.pk,
                    actor=actor,
                    base_version=base_version,
                    review_note=note,
                )
            else:
                updated = intake_svc.undo_auto_added(
                    instance.pk,
                    actor=actor,
                    base_version=base_version,
                    review_note=note,
                )
        except intake_svc.IntakeError as exc:
            if exc.code == "already_reviewed":
                conflict = SyncConflict.objects.create(
                    entity_type=self.entity_type,
                    entity_id=instance.pk,
                    incoming_actor=actor,
                    server_snapshot=self.snapshot(instance),
                    incoming_payload=dict(cleaned),
                    merged_snapshot=self.snapshot(instance),
                    conflicting_fields=["status"],
                )
                SyncMutationLog.objects.create(
                    mutation_id=mutation_id,
                    actor_member=actor,
                    entity_type=self.entity_type,
                    entity_id=instance.pk,
                    status=SyncMutationLog.Status.MERGED_WITH_CONFLICT,
                )
                return {
                    "mutation_id": str(mutation_id),
                    "status": "MERGED_WITH_CONFLICT",
                    "entity_id": str(instance.pk),
                    "server_version": instance.version,
                    "conflict_id": str(conflict.pk),
                    "detail": exc.code,
                }
            return {
                "mutation_id": str(mutation_id),
                "status": "REJECTED_INVALID",
                "entity_id": str(instance.pk),
                "server_version": instance.version,
                "conflict_id": None,
                "detail": exc.code,
            }
        except (
            DjangoValidationError,
            KeyError,
            TypeError,
            ValueError,
            MemberProfile.DoesNotExist,
            EventRegistration.DoesNotExist,
        ) as exc:
            return {
                "mutation_id": str(mutation_id),
                "status": "REJECTED_INVALID",
                "entity_id": str(instance.pk),
                "server_version": instance.version,
                "conflict_id": None,
                "detail": str(exc),
            }

        SyncMutationLog.objects.create(
            mutation_id=mutation_id,
            actor_member=actor,
            entity_type=self.entity_type,
            entity_id=updated.pk,
            status=SyncMutationLog.Status.APPLIED,
        )
        return {
            "mutation_id": str(mutation_id),
            "status": "APPLIED",
            "entity_id": str(updated.pk),
            "server_version": updated.version,
            "conflict_id": None,
            "detail": "",
        }
