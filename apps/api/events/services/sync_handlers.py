"""Offline Sync handlers for Match and EventRegistration (Slice 03)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.utils import timezone
from django.utils.dateparse import parse_datetime, parse_time

from accounts.models import MemberProfile
from core.history import diff, record
from events.models import (
    ActivityModule,
    DirectPodiumHeat,
    EventCategory,
    EventRegistration,
    Festival,
    JudgeScore,
    Match,
    PerformanceEntry,
    ScheduleBlock,
    ScheduleBreak,
    ScheduleTrack,
)
from events.permissions import (
    can_edit_match,
    can_enter_people,
    can_enter_places,
    can_judge_module,
    can_keep_stage,
    can_manage_festival,
    can_score_module,
)
from events.services import match_rules, match_steps, other_results, scoring_jobs, volunteer_work
from events.services.brackets import (
    NextMatchDecidedError,
    advance_knockout_winner,
    assert_can_clear_match_result,
    clear_knockout_advance,
    needs_winner,
)
from events.services.caps import ACTIVE_STATUSES, evaluate_member_combined_caps
from events.services.casual import create_casual_match
from events.services.cultural import (
    WINNERS_PUBLISHED_LOCK_MESSAGE,
    recompute_performance_score,
)
from events.services.final_lists import LOCKED, is_day_work, is_locked_for
from events.services.innings import balls_held_by_other, decision_changed, lineups_of
from events.services.live_guard import LiveGuardError, assert_activity_editable
from events.services.rally import may_go_live
from events.services.schedule import (
    mark_linked_blocks_completed,
    sync_tracks_for_break_transition,
)
from events.services.templates import (
    validate_and_normalize_score_payload,
    validate_criterion_scores,
)
from sync_engine.handlers import ForbiddenSyncError, InvalidSyncPayloadError

FINISHED = match_rules.FINISHED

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
    "notes",
}


class MatchSyncHandler:
    entity_type = "Match"
    together = ({"score_payload", "status", "winner_side", "is_draw"},)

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
            try:
                category = (
                    EventCategory.objects.select_related("module__festival")
                    .filter(pk=category_id)
                    .first()
                )
            except (ValueError, TypeError):
                category = None
            if category is None:
                return  # Will be caught as invalid in create_instance
            if category.module.festival.is_casual_bucket:
                return
            if not can_score_module(actor, category.module):
                raise ForbiddenSyncError(
                    "You do not have permission to create matches in this module."
                )
            try:
                assert_activity_editable(
                    actor,
                    category.module,
                    override_not_live=bool(payload.get("override_not_live", False)),
                    action_label="sync.match.create",
                )
            except LiveGuardError as exc:
                raise ForbiddenSyncError(exc.code) from exc
            return

        if not can_edit_match(actor, instance):
            if scoring_jobs.had(actor, instance.pk):
                other_results.keep_sent(instance, actor, payload)
                raise ForbiddenSyncError("not_your_match")
            raise ForbiddenSyncError("You do not have permission to score or edit this match.")
        instance._sync_actor = actor  # type: ignore[attr-defined]
        if not can_score_module(actor, instance.category.module) and (
            {"court_or_table", "round_label", "scheduled_at"} & set(payload)
            or str(payload.get("status") or "").upper() == Match.Status.CANCELLED
        ):
            # Spec 055: the scorer of one match scores it. Time and place are not theirs.
            if not instance.category.module.festival.is_casual_bucket:
                raise ForbiddenSyncError("not_your_match")
        if (
            "score_payload" in payload
            and decision_changed(instance.score_payload, payload["score_payload"])
            and not can_manage_festival(actor, instance.category.module.festival_id)
        ):
            raise ForbiddenSyncError("organizer_decision_only")  # Spec 031.
        if "score_payload" in payload and balls_held_by_other(
            instance, actor, payload["score_payload"]
        ):
            other_results.keep_sent(instance, actor, payload)
            raise ForbiddenSyncError("scoring_taken_over")  # Spec 031: one phone scores.
        try:
            assert_activity_editable(
                actor,
                instance.category.module,
                override_not_live=bool(payload.get("override_not_live", False)),
                action_label="sync.match.update",
            )
        except LiveGuardError as exc:
            raise ForbiddenSyncError(exc.code) from exc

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
            raise InvalidSyncPayloadError("Valid distinct side_a and side_b entries required.")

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
            # Spec 046: started in Control, a match is live without points.
            and not (prev_status == Match.Status.IN_PROGRESS and instance.started_at)
            and not may_go_live(
                raw_payload, instance.score_payload, instance.category.module.template_config
            )
        ):
            raise InvalidSyncPayloadError("live_innings_only")

        clearing = prev_status in FINISHED and new_status not in FINISHED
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
                must_be_final=match_rules.must_be_final(instance, raw_payload),
            )
            match_rules.check(
                instance._sync_actor,  # type: ignore[attr-defined]
                instance,
                new_status,
                normalized_payload,
                inferred_winner,
            )
        except DjangoValidationError as exc:
            raise InvalidSyncPayloadError(exc.messages[0]) from exc
        except match_rules.MatchRuleError as exc:
            raise InvalidSyncPayloadError(exc.code) from exc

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
        match_rules.stamp(instance, prev_status)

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

        if prev_status not in FINISHED and new_status in FINISHED:
            mark_linked_blocks_completed(match_id=instance.id, ended_at=timezone.now())

        return instance

    def as_kept(self, instance: Match, values: dict[str, Any]) -> dict[str, Any]:
        """The values as they would be stored, so that the same score is never taken for another."""
        if not isinstance(values.get("score_payload"), dict):
            return values
        score = dict(values["score_payload"])
        for key in ("balls", "points"):
            # Lists of matches leave the single points out and say so. All the rest must be equal.
            if score.get(f"{key}_omitted") and not score.get(key):
                rest = {k: v for k, v in score.items() if k != f"{key}_omitted"}
                stored = instance.score_payload or {}
                if {**rest, key: stored.get(key)} != stored:
                    return values
                score = dict(stored)
        try:
            score, winner, draw = validate_and_normalize_score_payload(
                template_type=instance.category.module.template_type,
                template_config=instance.category.module.template_config,
                score_payload=score,
                side_a_name=instance.side_a_name,
                side_b_name=instance.side_b_name,
                status=values.get("status") or instance.status,
                explicit_winner_side=values.get("winner_side") or "",
                explicit_is_draw=bool(values.get("is_draw")),
                lineups=lineups_of(instance),
                must_be_final=False,
            )
        except (DjangoValidationError, TypeError, ValueError, KeyError):
            return {**values, "score_payload": score}
        kept = {"score_payload": score, "winner_side": winner, "is_draw": draw}
        return {**values, **{k: v for k, v in kept.items() if k in values}}

    def builds_on(self, name: str, old: Any, new: Any) -> bool:
        """Points were added to the ones the server has. So it is with a save whose answer was lost:
        the scorer goes on from there."""
        if name != "score_payload" or not isinstance(old, dict) or not isinstance(new, dict):
            return False
        for key in ("balls", "points"):
            before, after = old.get(key), new.get(key)
            if before and isinstance(before, list) and isinstance(after, list):
                ids = [p.get("id") for p in before if isinstance(p, dict)]
                longer = [p.get("id") for p in after[: len(before)] if isinstance(p, dict)]
                return None not in ids and ids == longer
        return False

    def stands_against(self, actor: MemberProfile, instance: Match, payload: dict[str, Any]) -> str:
        """The phone did not know that this match has a result. Another winner is kept for the
        admins and does not replace the first (spec 055 FR-007)."""
        if other_results.last_by(instance)[0] == actor and (
            match_rules.leads(actor, instance.category.module.festival_id)
            or match_rules.own_moment(actor, instance)
        ):
            return ""  # Two taps of one phone, both sent later: they put their own result right.
        if not other_results.says_something_else(instance, payload):
            return ""
        other_results.keep_sent(instance, actor, payload)
        return "other_result"

    def after_change(self, actor: MemberProfile, before: dict[str, Any], updated: Match) -> None:
        volunteer_work.match_changed(actor, updated, before["status"])
        match_steps.changed(updated, actor, before)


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
            "notes": instance.notes,
        }

    def check_permission(
        self,
        actor: MemberProfile,
        instance: EventRegistration | None,
        payload: dict[str, Any],
    ) -> None:
        override_cap = bool(payload.get("override_cap", False))
        if instance is None:
            try:
                category = (
                    EventCategory.objects.select_related("module__festival")
                    .filter(pk=payload.get("category_id"))
                    .first()
                )
            except (ValueError, TypeError):
                category = None
            if category is None:
                return
            if not can_enter_people(actor, category.module):
                raise ForbiddenSyncError(
                    "Only Organizers, scoped Scorers, or global Member Managers "
                    "can sync offline walk-in entries."
                )
            if override_cap and not can_manage_festival(actor, category.module.festival_id):
                raise ForbiddenSyncError("override_cap_forbidden")
            if is_locked_for(actor, category.module.festival):
                raise ForbiddenSyncError(LOCKED)
            return

        if not can_enter_people(actor, instance.category.module):
            raise ForbiddenSyncError("You do not have permission to update this entry.")
        if is_locked_for(actor, instance.category.module.festival) and not is_day_work(
            instance, payload
        ):
            raise ForbiddenSyncError(LOCKED)
        if override_cap and not can_manage_festival(actor, instance.category.module.festival_id):
            raise ForbiddenSyncError("override_cap_forbidden")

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
                    raise InvalidSyncPayloadError(f"Invalid entry status '{val}'.")
                cleaned[key] = val
            elif key == "seed_number":
                if value in (None, ""):
                    cleaned[key] = None
                else:
                    seed = int(value)
                    if seed < 1 or seed > 256:
                        raise InvalidSyncPayloadError("seed_number must be between 1 and 256.")
                    cleaned[key] = seed
            elif key == "notes":
                if value is None:
                    cleaned[key] = ""
                elif not isinstance(value, str):
                    raise InvalidSyncPayloadError("notes must be a string.")
                else:
                    note_text = value.strip()
                    if len(note_text) > 500:
                        raise InvalidSyncPayloadError("notes must be at most 500 characters.")
                    cleaned[key] = note_text
        return cleaned

    def create_instance(
        self,
        entity_id: UUID,
        payload: dict[str, Any],
        field_timestamps: dict[str, str],
        actor: MemberProfile | None = None,
    ) -> EventRegistration:
        category = (
            EventCategory.objects.select_related("module__festival")
            .filter(pk=payload.get("category_id"))
            .first()
        )
        if category is None:
            raise InvalidSyncPayloadError("Target EventCategory not found.")
        member = MemberProfile.objects.filter(pk=payload.get("member_id")).first()
        if member is None:
            raise InvalidSyncPayloadError("Target MemberProfile not found for this entry.")

        cleaned = self.validate_fields(payload)
        new_status = cleaned.get("status", EventRegistration.Status.CHECKED_IN)
        override_cap = bool(payload.get("override_cap", False))
        cap_overridden_violations: list[dict[str, Any]] = []
        if new_status in ACTIVE_STATUSES and not category.module.festival.is_casual_bucket:
            cap = evaluate_member_combined_caps(category.module.festival, member, [category.module])
            if not cap["ok"]:
                if not override_cap:
                    raise InvalidSyncPayloadError("entry_limit_exceeded")
                if actor is None or not can_manage_festival(actor, category.module.festival_id):
                    raise InvalidSyncPayloadError("override_cap_forbidden")
                cap_overridden_violations = cap["violations"]

        try:
            registration = EventRegistration.objects.create(
                id=entity_id,
                category=category,
                member=member,
                status=new_status,
                seed_number=cleaned.get("seed_number"),
                notes=cleaned.get("notes", ""),
                registered_by=actor,
                version=1,
                field_updated_at=dict(field_timestamps),
            )
        except IntegrityError as exc:
            raise InvalidSyncPayloadError(
                "This participant already has an active entry in this category."
            ) from exc
        if cap_overridden_violations:
            record(
                actor,
                "registration.cap_overridden",
                "category",
                category.pk,
                category.display_name,
                {
                    "override_cap": True,
                    "registration_id": str(registration.id),
                    "member_ids": [str(member.id)],
                    "violations": cap_overridden_violations,
                },
            )
        return registration

    def apply_fields(
        self,
        instance: EventRegistration,
        fields: dict[str, Any],
        timestamps: dict[str, str],
    ) -> EventRegistration:
        cleaned = self.validate_fields(fields)
        new_status = cleaned.get("status", instance.status)
        override_cap = bool(getattr(instance, "_sync_override_cap", False))
        actor: MemberProfile | None = getattr(instance, "_sync_actor", None)
        overridden_entries: list[dict[str, Any]] = []
        if (
            instance.status not in ACTIVE_STATUSES
            and new_status in ACTIVE_STATUSES
            and not instance.category.module.festival.is_casual_bucket
        ):
            members_to_check: list[MemberProfile] = []
            if instance.member is not None:
                members_to_check.append(instance.member)
            elif instance.team is not None:
                members_to_check.extend(
                    tm.member
                    for tm in instance.team.members.select_related("member").filter(
                        member__isnull=False
                    )
                )
            seen_ids: set[UUID] = set()
            for member in members_to_check:
                if member.id in seen_ids:
                    continue
                seen_ids.add(member.id)
                cap = evaluate_member_combined_caps(
                    instance.category.module.festival, member, [instance.category.module]
                )
                if not cap["ok"]:
                    if not override_cap:
                        raise InvalidSyncPayloadError("entry_limit_exceeded")
                    if actor is None or not can_manage_festival(
                        actor, instance.category.module.festival_id
                    ):
                        raise InvalidSyncPayloadError("override_cap_forbidden")
                    overridden_entries.append(
                        {"member_id": str(member.id), "violations": cap["violations"]}
                    )
        for key, value in cleaned.items():
            setattr(instance, key, value)
        instance.version += 1
        instance.field_updated_at = timestamps
        instance.save()
        if overridden_entries:
            instance._cap_overridden_entries = overridden_entries
        return instance

    def after_change(
        self, actor: MemberProfile, before: dict[str, Any], instance: EventRegistration
    ) -> None:
        overridden = getattr(instance, "_cap_overridden_entries", None)
        if overridden:
            instance._cap_overridden_entries = None
            record(
                actor,
                "registration.cap_overridden",
                "category",
                instance.category_id,
                instance.category.display_name,
                {
                    "override_cap": True,
                    "registration_id": str(instance.id),
                    "member_ids": [e["member_id"] for e in overridden],
                    "violations": overridden,
                },
            )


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
            try:
                category = (
                    EventCategory.objects.select_related("module__festival")
                    .filter(pk=payload.get("category_id"))
                    .first()
                )
            except (ValueError, TypeError):
                category = None
            if category is None:
                return  # Caught as invalid in create_instance
            if not can_manage_festival(actor, category.module.festival_id):
                raise ForbiddenSyncError(
                    "Only Festival Organizers or Admins can manage performance lineups."
                )
            try:
                assert_activity_editable(
                    actor,
                    category.module,
                    override_not_live=bool(payload.get("override_not_live", False)),
                    action_label="sync.performance.create",
                )
            except LiveGuardError as exc:
                raise ForbiddenSyncError(exc.code) from exc
            return

        # Spec 030: scoped Scorers may sync status-only backstage updates (incl. UP_NEXT);
        # structural fields remain restricted to Festival Organizers / Admins.
        is_manager = can_manage_festival(actor, instance.category.module.festival_id)
        if not is_manager:
            if not can_keep_stage(actor, instance.category.module):
                raise ForbiddenSyncError(
                    "Only Festival Organizers, Admins, or scoped Scorers can update stage status."
                )
            editable_keys = {k for k in payload.keys() if k in PERFORMANCE_UPDATE_FIELDS}
            if editable_keys != {"status"}:
                raise ForbiddenSyncError(
                    "Scoped Scorers may only sync stage status updates on performance entries."
                )
        try:
            assert_activity_editable(
                actor,
                instance.category.module,
                override_not_live=bool(payload.get("override_not_live", False)),
                action_label="sync.performance.update",
            )
        except LiveGuardError as exc:
            raise ForbiddenSyncError(exc.code) from exc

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
                "A performance entry already exists for this entry."
            ) from exc

    def apply_fields(
        self,
        instance: PerformanceEntry,
        fields: dict[str, Any],
        timestamps: dict[str, str],
    ) -> PerformanceEntry:
        prev_status = instance.status
        cleaned = self.validate_fields(fields)
        for key, value in cleaned.items():
            setattr(instance, key, value)
        instance.version += 1
        instance.field_updated_at = timestamps
        instance.save()
        if (
            prev_status != PerformanceEntry.Status.COMPLETED
            and instance.status == PerformanceEntry.Status.COMPLETED
        ):
            mark_linked_blocks_completed(performance_id=instance.id, ended_at=timezone.now())
        return instance


class JudgeScoreSyncHandler:
    entity_type = "JudgeScore"
    together = ({"criterion_scores", "comment", "is_submitted"},)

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
            try:
                assert_activity_editable(
                    actor,
                    entry.category.module,
                    override_not_live=bool(payload.get("override_not_live", False)),
                    action_label="sync.judge_score.create",
                )
            except LiveGuardError as exc:
                raise ForbiddenSyncError(exc.code) from exc
            return

        if instance.judge_member_id != actor.id:
            raise ForbiddenSyncError("Judges can only view and edit their own JudgeScore entries.")
        if not can_judge_module(actor, instance.entry.category.module):
            raise ForbiddenSyncError("You are not assigned as a Judge for this module.")
        try:
            assert_activity_editable(
                actor,
                instance.entry.category.module,
                override_not_live=bool(payload.get("override_not_live", False)),
                action_label="sync.judge_score.update",
            )
        except LiveGuardError as exc:
            raise ForbiddenSyncError(exc.code) from exc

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
            member=actor,
            role=RoleAssignment.Role.MEMBER_MANAGER,
            scope_festival_id__isnull=True,
            scope_module_id__isnull=True,
        ).exists()
        if not (can_manage_festival(actor, instance.festival_id) or is_global_mm):
            raise ForbiddenSyncError(
                "Only Admins, event Organizers, or Member managers can review requests."
            )
        if str(payload.get("action") or "").strip().lower() != "reject" and is_locked_for(
            actor, instance.festival
        ):
            raise ForbiddenSyncError(LOCKED)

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
            ("player_links", dict, "JSON object"),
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
        override_cap = bool(cleaned.get("override_cap", False))
        confirm_draw_made = cleaned.get("confirm_draw_made") is True
        player_links = {
            str(category_id): {str(i): str(member) for i, member in links.items()}
            for category_id, links in (cleaned.get("player_links") or {}).items()
            if isinstance(links, dict)
        }
        if (
            action in {"approve", "merge", "apply_correction"}
            and override_cap
            and not can_manage_festival(actor, instance.festival_id)
        ):
            return {
                "mutation_id": str(mutation_id),
                "status": "REJECTED_FORBIDDEN",
                "entity_id": str(instance.pk),
                "server_version": instance.version,
                "conflict_id": None,
                "detail": "override_cap_forbidden",
                "error_code": "override_cap_forbidden",
            }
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
                    player_links=player_links,
                    confirm_draw_made=confirm_draw_made,
                    allow_non_new=bool(cleaned.get("allow_non_new", False)),
                    review_note=note,
                    override_cap=override_cap,
                )
            elif action == "merge":
                updated = intake_svc.merge_request(
                    instance.pk,
                    actor=actor,
                    target_member_id=cleaned["target_member_id"],
                    field_choices=cleaned.get("field_choices") or {},
                    add_items=bool(cleaned.get("add_items", True)),
                    player_links=player_links,
                    confirm_draw_made=confirm_draw_made,
                    base_version=base_version,
                    review_note=note,
                    override_cap=override_cap,
                )
            elif action == "apply_correction":
                updated = intake_svc.apply_correction(
                    instance.pk,
                    actor=actor,
                    target_member_id=cleaned["target_member_id"],
                    field_choices=cleaned.get("field_choices") or {},
                    add_category_ids=cleaned.get("add_category_ids"),
                    remove_registration_ids=cleaned.get("remove_registration_ids") or [],
                    confirm_draw_made=confirm_draw_made,
                    base_version=base_version,
                    review_note=note,
                    override_cap=override_cap,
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
                    "error_code": exc.code,
                }
            if exc.code == "override_cap_forbidden":
                return {
                    "mutation_id": str(mutation_id),
                    "status": "REJECTED_FORBIDDEN",
                    "entity_id": str(instance.pk),
                    "server_version": instance.version,
                    "conflict_id": None,
                    "detail": exc.code,
                    "error_code": exc.code,
                }
            return {
                "mutation_id": str(mutation_id),
                "status": "REJECTED_INVALID",
                "entity_id": str(instance.pk),
                "server_version": instance.version,
                "conflict_id": None,
                "detail": exc.code,
                "error_code": exc.code,
            }
        except (MemberProfile.DoesNotExist, EventRegistration.DoesNotExist):
            return {
                "mutation_id": str(mutation_id),
                "status": "REJECTED_INVALID",
                "entity_id": str(instance.pk),
                "server_version": instance.version,
                "conflict_id": None,
                "detail": "not_found",
                "error_code": "not_found",
            }
        except DjangoValidationError as exc:
            msg = exc.messages[0] if exc.messages else "invalid_payload"
            return {
                "mutation_id": str(mutation_id),
                "status": "REJECTED_INVALID",
                "entity_id": str(instance.pk),
                "server_version": instance.version,
                "conflict_id": None,
                "detail": msg,
                "error_code": "invalid_payload",
            }
        except (KeyError, TypeError, ValueError):
            return {
                "mutation_id": str(mutation_id),
                "status": "REJECTED_INVALID",
                "entity_id": str(instance.pk),
                "server_version": instance.version,
                "conflict_id": None,
                "detail": "invalid_payload",
                "error_code": "invalid_payload",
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


FESTIVAL_SYNC_FIELDS = {
    "status",
    "is_published",
    "public_intake_open",
    "max_sports_per_person",
    "max_cultural_per_person",
    "max_total_per_person",
}


class FestivalSyncHandler:
    """Spec 024: offline-capable sync for Festival lifecycle & participation cap settings."""

    entity_type = "Festival"

    def get_instance(self, entity_id: UUID) -> Festival | None:
        return Festival.objects.filter(pk=entity_id).first()

    def snapshot(self, instance: Festival) -> dict[str, Any]:
        return {
            "status": instance.status,
            "is_published": instance.is_published,
            "public_intake_open": instance.public_intake_open,
            "max_sports_per_person": instance.max_sports_per_person,
            "max_cultural_per_person": instance.max_cultural_per_person,
            "max_total_per_person": instance.max_total_per_person,
        }

    def check_permission(
        self,
        actor: MemberProfile,
        instance: Festival | None,
        payload: dict[str, Any],
    ) -> None:
        if instance is None:
            raise ForbiddenSyncError("Festivals cannot be created offline.")
        if not can_manage_festival(actor, instance.id):
            raise ForbiddenSyncError("You do not have permission to manage this festival.")

    def validate_fields(
        self, fields: dict[str, Any], *, is_create_guest: bool = False
    ) -> dict[str, Any]:
        cleaned: dict[str, Any] = {}
        valid_statuses = set(Festival.Status.values)
        for key, value in fields.items():
            if key not in FESTIVAL_SYNC_FIELDS:
                continue
            if key == "status":
                val = str(value or "").strip().upper()
                if val not in valid_statuses:
                    raise InvalidSyncPayloadError(f"Invalid festival status '{val}'.")
                cleaned[key] = val
            elif key in ("is_published", "public_intake_open"):
                if not isinstance(value, bool):
                    raise InvalidSyncPayloadError(f"{key} must be a boolean.")
                cleaned[key] = value
            elif key in (
                "max_sports_per_person",
                "max_cultural_per_person",
                "max_total_per_person",
            ):
                if value in (None, ""):
                    cleaned[key] = None
                elif isinstance(value, bool):
                    raise InvalidSyncPayloadError(f"{key} must be an integer between 1 and 50.")
                else:
                    try:
                        num = int(value)
                    except (TypeError, ValueError) as exc:
                        raise InvalidSyncPayloadError(
                            f"{key} must be an integer between 1 and 50."
                        ) from exc
                    if num < 1 or num > 50:
                        raise InvalidSyncPayloadError(f"{key} must be between 1 and 50.")
                    cleaned[key] = num
        return cleaned

    def create_instance(
        self,
        entity_id: UUID,
        payload: dict[str, Any],
        field_timestamps: dict[str, str],
        actor: MemberProfile | None = None,
    ) -> Festival:
        raise InvalidSyncPayloadError("Festivals cannot be created offline.")

    def apply_fields(
        self,
        instance: Festival,
        fields: dict[str, Any],
        timestamps: dict[str, str],
    ) -> Festival:
        cleaned = self.validate_fields(fields)
        prev_status = instance.status
        has_pub = "is_published" in cleaned
        has_status = "status" in cleaned
        has_intake = "public_intake_open" in cleaned
        next_pub = cleaned.get("is_published", instance.is_published)
        next_status = cleaned.get("status", prev_status)
        next_intake = cleaned.get("public_intake_open", instance.public_intake_open)

        if instance.is_practice and (next_pub or next_intake):
            raise InvalidSyncPayloadError("practice_hidden")

        if instance.is_casual_bucket and (
            (has_intake and next_intake)
            or (has_status and next_status == Festival.Status.OPEN_FOR_REGISTRATION)
        ):
            raise InvalidSyncPayloadError("casual_bucket_forbidden")

        if prev_status in (Festival.Status.COMPLETED, Festival.Status.ARCHIVED) and (
            (has_intake and next_intake)
            or (has_status and next_status == Festival.Status.OPEN_FOR_REGISTRATION)
        ):
            raise InvalidSyncPayloadError("invalid_registration_transition")

        updated_timestamps = dict(timestamps)
        now_iso = timezone.now().isoformat().replace("+00:00", "Z")
        if has_pub and not next_pub:
            cleaned["public_intake_open"] = False
            updated_timestamps.setdefault("public_intake_open", now_iso)
            if not has_status and next_status == Festival.Status.OPEN_FOR_REGISTRATION:
                cleaned["status"] = Festival.Status.DRAFT
                updated_timestamps.setdefault("status", now_iso)
        elif has_status and next_status == Festival.Status.OPEN_FOR_REGISTRATION:
            if not has_intake:
                cleaned["public_intake_open"] = True
                updated_timestamps.setdefault("public_intake_open", now_iso)
        elif has_status and next_status in (
            Festival.Status.DRAFT,
            Festival.Status.REGISTRATION_CLOSED,
            Festival.Status.COMPLETED,
            Festival.Status.ARCHIVED,
        ):
            if not has_intake:
                cleaned["public_intake_open"] = False
                updated_timestamps.setdefault("public_intake_open", now_iso)
        elif has_intake and not next_intake:
            if not has_status and next_status == Festival.Status.OPEN_FOR_REGISTRATION:
                cleaned["status"] = Festival.Status.REGISTRATION_CLOSED
                updated_timestamps.setdefault("status", now_iso)
        elif has_intake and next_intake:
            if not has_status and next_status in (
                Festival.Status.DRAFT,
                Festival.Status.REGISTRATION_CLOSED,
            ):
                cleaned["status"] = Festival.Status.OPEN_FOR_REGISTRATION
                updated_timestamps.setdefault("status", now_iso)

        for key, value in cleaned.items():
            setattr(instance, key, value)
        instance.version += 1
        instance.field_updated_at = updated_timestamps
        instance.save()
        return instance

    def after_change(
        self, actor: MemberProfile, before: dict[str, Any], instance: Festival
    ) -> None:
        changes = diff(before, self.snapshot(instance))
        if changes:
            record(
                actor,
                "festival.sync_updated",
                "festival",
                instance.pk,
                instance.display_title,
                changes,
            )


def _parse_optional_dt(value: Any, field_name: str) -> Any:
    if value in (None, ""):
        return None
    parsed = parse_datetime(str(value))
    if parsed is None:
        raise InvalidSyncPayloadError(f"Invalid {field_name} datetime.")
    return parsed


def _parse_bounded_int(value: Any, field_name: str, low: int, high: int) -> int:
    if isinstance(value, bool):
        raise InvalidSyncPayloadError(f"{field_name} must be an integer between {low} and {high}.")
    try:
        num = int(value)
    except (TypeError, ValueError) as exc:
        raise InvalidSyncPayloadError(
            f"{field_name} must be an integer between {low} and {high}."
        ) from exc
    if num < low or num > high:
        raise InvalidSyncPayloadError(f"{field_name} must be between {low} and {high}.")
    return num


def _parse_optional_uuid(value: Any, field_name: str) -> UUID | None:
    if value in (None, ""):
        return None
    try:
        return UUID(str(value))
    except (TypeError, ValueError) as exc:
        raise InvalidSyncPayloadError(f"Invalid {field_name}.") from exc


MODULE_LIVE_SYNC_FIELDS = {
    "live_status",
    "live_started_at",
    "live_ended_at",
}


class ActivityModuleSyncHandler:
    """Spec 024: offline-capable sync for ActivityModule live_status switches."""

    entity_type = "ActivityModule"

    def get_instance(self, entity_id: UUID) -> ActivityModule | None:
        return ActivityModule.objects.select_related("festival").filter(pk=entity_id).first()

    def snapshot(self, instance: ActivityModule) -> dict[str, Any]:
        return {
            "live_status": instance.live_status,
            "live_started_at": instance.live_started_at.isoformat()
            if instance.live_started_at
            else None,
            "live_ended_at": instance.live_ended_at.isoformat() if instance.live_ended_at else None,
        }

    def check_permission(
        self,
        actor: MemberProfile,
        instance: ActivityModule | None,
        payload: dict[str, Any],
    ) -> None:
        if instance is None:
            raise ForbiddenSyncError("ActivityModules cannot be created via live sync.")
        if not can_manage_festival(actor, instance.festival_id):
            raise ForbiddenSyncError("You do not have permission to manage this activity.")

    def validate_fields(
        self, fields: dict[str, Any], *, is_create_guest: bool = False
    ) -> dict[str, Any]:
        cleaned: dict[str, Any] = {}
        valid_statuses = set(ActivityModule.LiveStatus.values)
        for key, value in fields.items():
            if key not in MODULE_LIVE_SYNC_FIELDS:
                continue
            if key == "live_status":
                val = str(value or "").strip().upper()
                if val not in valid_statuses:
                    raise InvalidSyncPayloadError(f"Invalid live_status '{val}'.")
                cleaned[key] = val
            elif key in ("live_started_at", "live_ended_at"):
                cleaned[key] = _parse_optional_dt(value, key)
        return cleaned

    def create_instance(
        self,
        entity_id: UUID,
        payload: dict[str, Any],
        field_timestamps: dict[str, str],
        actor: MemberProfile | None = None,
    ) -> ActivityModule:
        raise InvalidSyncPayloadError("ActivityModules cannot be created via live sync.")

    def apply_fields(
        self,
        instance: ActivityModule,
        fields: dict[str, Any],
        timestamps: dict[str, str],
    ) -> ActivityModule:
        cleaned = self.validate_fields(fields)
        prev_status = instance.live_status
        now = timezone.now()
        for key, value in cleaned.items():
            setattr(instance, key, value)
        if "live_status" in cleaned and cleaned["live_status"] != prev_status:
            new_status = cleaned["live_status"]
            if new_status == ActivityModule.LiveStatus.LIVE:
                if "live_started_at" not in cleaned:
                    instance.live_started_at = now
                if "live_ended_at" not in cleaned:
                    instance.live_ended_at = None
            elif new_status == ActivityModule.LiveStatus.COMPLETED:
                if "live_ended_at" not in cleaned:
                    instance.live_ended_at = now
            else:
                if "live_started_at" not in cleaned:
                    instance.live_started_at = None
                if "live_ended_at" not in cleaned:
                    instance.live_ended_at = None
        instance.version += 1
        instance.field_updated_at = timestamps
        instance.save()
        return instance

    def after_change(
        self, actor: MemberProfile, before: dict[str, Any], instance: ActivityModule
    ) -> None:
        changes = diff(before, self.snapshot(instance))
        if not changes:
            return
        instance.live_updated_by = actor
        instance.save(update_fields=["live_updated_by"])
        if before.get("live_status") != instance.live_status:
            record(
                actor,
                "module.live_status_changed",
                "module",
                instance.pk,
                instance.display_name,
                {"live_status": [before.get("live_status"), instance.live_status]},
            )
            if (
                instance.live_status == ActivityModule.LiveStatus.LIVE
                and not instance.festival.is_casual_bucket
                and instance.festival.status == Festival.Status.REGISTRATION_CLOSED
            ):
                fest = Festival.objects.select_for_update().get(pk=instance.festival_id)
                if fest.status == Festival.Status.REGISTRATION_CLOSED:
                    fest_stamps = dict(fest.field_updated_at or {})
                    fest_stamps["status"] = timezone.now().isoformat().replace("+00:00", "Z")
                    fest.status = Festival.Status.LIVE
                    fest.field_updated_at = fest_stamps
                    fest.version += 1
                    fest.save(update_fields=["status", "field_updated_at", "version", "updated_at"])
                    record(
                        actor,
                        "festival.auto_live",
                        "festival",
                        fest.pk,
                        fest.display_title,
                        {"status": [Festival.Status.REGISTRATION_CLOSED, Festival.Status.LIVE]},
                    )
        cache.delete(f"moc_community:live:{instance.festival_id}")


SCHEDULE_TRACK_SYNC_FIELDS = {
    "title",
    "title_hi",
    "day_number",
    "default_item_minutes",
    "state",
    "planned_start_time",
    "anchor_started_at",
    "active_offset_minutes",
    "display_order",
    "activity_module_id",
}


class ScheduleTrackSyncHandler:
    """Spec 024: offline-capable sync for ScheduleTrack."""

    entity_type = "ScheduleTrack"

    def get_instance(self, entity_id: UUID) -> ScheduleTrack | None:
        return ScheduleTrack.objects.select_related("festival").filter(pk=entity_id).first()

    def snapshot(self, instance: ScheduleTrack) -> dict[str, Any]:
        return {
            "festival_id": str(instance.festival_id),
            "activity_module_id": str(instance.activity_module_id)
            if instance.activity_module_id
            else None,
            "title": instance.title,
            "title_hi": instance.title_hi,
            "day_number": instance.day_number,
            "default_item_minutes": instance.default_item_minutes,
            "state": instance.state,
            "planned_start_time": instance.planned_start_time.isoformat()
            if instance.planned_start_time
            else None,
            "anchor_started_at": instance.anchor_started_at.isoformat()
            if instance.anchor_started_at
            else None,
            "active_offset_minutes": instance.active_offset_minutes,
            "display_order": instance.display_order,
        }

    def check_permission(
        self,
        actor: MemberProfile,
        instance: ScheduleTrack | None,
        payload: dict[str, Any],
    ) -> None:
        if instance is not None:
            if not can_manage_festival(actor, instance.festival_id):
                raise ForbiddenSyncError("You do not have permission to edit this schedule track.")
            return
        fest_id = _parse_optional_uuid(payload.get("festival_id"), "festival_id")
        if fest_id is None:
            return
        festival = Festival.objects.filter(pk=fest_id).first()
        if festival is None:
            return
        if not can_manage_festival(actor, festival.id):
            raise ForbiddenSyncError("You do not have permission to create schedule tracks.")

    def validate_fields(
        self, fields: dict[str, Any], *, is_create_guest: bool = False
    ) -> dict[str, Any]:
        cleaned: dict[str, Any] = {}
        valid_states = set(ScheduleTrack.State.values)
        for key, value in fields.items():
            if key not in SCHEDULE_TRACK_SYNC_FIELDS:
                continue
            if key == "title":
                text = str(value or "").strip()[:120]
                if not text:
                    raise InvalidSyncPayloadError("title cannot be empty.")
                cleaned[key] = text
            elif key == "title_hi":
                cleaned[key] = str(value or "").strip()[:120]
            elif key == "day_number":
                cleaned[key] = _parse_bounded_int(value, key, 1, 365)
            elif key == "default_item_minutes":
                cleaned[key] = _parse_bounded_int(value, key, 1, 360)
            elif key == "active_offset_minutes":
                cleaned[key] = _parse_bounded_int(value, key, -360, 360)
            elif key == "display_order":
                cleaned[key] = _parse_bounded_int(value, key, 0, 10000)
            elif key == "state":
                val = str(value or "").strip().upper()
                if val not in valid_states:
                    raise InvalidSyncPayloadError(f"Invalid schedule track state '{val}'.")
                cleaned[key] = val
            elif key == "planned_start_time":
                if value in (None, ""):
                    cleaned[key] = None
                else:
                    parsed = parse_time(str(value))
                    if parsed is None:
                        raise InvalidSyncPayloadError("Invalid planned_start_time.")
                    cleaned[key] = parsed
            elif key == "anchor_started_at":
                cleaned[key] = _parse_optional_dt(value, key)
            elif key == "activity_module_id":
                cleaned[key] = _parse_optional_uuid(value, key)
        return cleaned

    def create_instance(
        self,
        entity_id: UUID,
        payload: dict[str, Any],
        field_timestamps: dict[str, str],
        actor: MemberProfile | None = None,
    ) -> ScheduleTrack:
        fest_id = _parse_optional_uuid(payload.get("festival_id"), "festival_id")
        festival = Festival.objects.filter(pk=fest_id).first() if fest_id else None
        if festival is None:
            raise InvalidSyncPayloadError("Target Festival not found.")
        cleaned = self.validate_fields(payload)
        if "title" not in cleaned:
            raise InvalidSyncPayloadError("title is required for ScheduleTrack.")
        mod_id = cleaned.pop("activity_module_id", None)
        module = (
            ActivityModule.objects.filter(pk=mod_id, festival=festival).first() if mod_id else None
        )
        return ScheduleTrack.objects.create(
            id=entity_id,
            festival=festival,
            activity_module=module,
            title=cleaned["title"],
            title_hi=cleaned.get("title_hi", ""),
            day_number=cleaned.get("day_number", 1),
            default_item_minutes=cleaned.get("default_item_minutes", 15),
            state=cleaned.get("state", ScheduleTrack.State.NOT_STARTED),
            planned_start_time=cleaned.get("planned_start_time"),
            anchor_started_at=cleaned.get("anchor_started_at"),
            active_offset_minutes=cleaned.get("active_offset_minutes", 0),
            display_order=cleaned.get("display_order", 0),
            version=1,
            field_updated_at=dict(field_timestamps),
        )

    def apply_fields(
        self,
        instance: ScheduleTrack,
        fields: dict[str, Any],
        timestamps: dict[str, str],
    ) -> ScheduleTrack:
        cleaned = self.validate_fields(fields)
        if "activity_module_id" in cleaned:
            mod_id = cleaned.pop("activity_module_id")
            if mod_id is None:
                instance.activity_module = None
            else:
                mod = ActivityModule.objects.filter(pk=mod_id, festival=instance.festival).first()
                if mod is None:
                    raise InvalidSyncPayloadError("activity_module_id not found in this festival.")
                instance.activity_module = mod
        for key, value in cleaned.items():
            setattr(instance, key, value)
        instance.version += 1
        instance.field_updated_at = timestamps
        instance.save()
        return instance


def _validate_block_fks(festival: Festival, cleaned: dict[str, Any]) -> None:
    """Reject cross-festival foreign keys on ScheduleBlock to prevent title/name leaks (T058)."""
    if (cat_id := cleaned.get("category_id")) is not None:
        if not EventCategory.objects.filter(pk=cat_id, module__festival=festival).exists():
            raise InvalidSyncPayloadError("category_id does not belong to this festival.")
    if (match_id := cleaned.get("match_id")) is not None:
        if not Match.objects.filter(pk=match_id, category__module__festival=festival).exists():
            raise InvalidSyncPayloadError("match_id does not belong to this festival.")
    if (perf_id := cleaned.get("performance_id")) is not None:
        if not PerformanceEntry.objects.filter(
            pk=perf_id, category__module__festival=festival
        ).exists():
            raise InvalidSyncPayloadError("performance_id does not belong to this festival.")
    if (break_id := cleaned.get("after_break_id")) is not None:
        if not ScheduleBreak.objects.filter(pk=break_id, festival=festival).exists():
            raise InvalidSyncPayloadError("after_break_id does not belong to this festival.")


SCHEDULE_BLOCK_SYNC_FIELDS = {
    "title",
    "title_hi",
    "order_index",
    "duration_minutes",
    "state",
    "actual_started_at",
    "actual_ended_at",
    "category_id",
    "match_id",
    "performance_id",
    "after_break_id",
}


class ScheduleBlockSyncHandler:
    """Spec 024: offline-capable sync for ScheduleBlock."""

    entity_type = "ScheduleBlock"

    def get_instance(self, entity_id: UUID) -> ScheduleBlock | None:
        return ScheduleBlock.objects.select_related("track__festival").filter(pk=entity_id).first()

    def snapshot(self, instance: ScheduleBlock) -> dict[str, Any]:
        return {
            "track_id": str(instance.track_id),
            "category_id": str(instance.category_id) if instance.category_id else None,
            "match_id": str(instance.match_id) if instance.match_id else None,
            "performance_id": str(instance.performance_id) if instance.performance_id else None,
            "title": instance.title,
            "title_hi": instance.title_hi,
            "order_index": instance.order_index,
            "duration_minutes": instance.duration_minutes,
            "state": instance.state,
            "actual_started_at": instance.actual_started_at.isoformat()
            if instance.actual_started_at
            else None,
            "actual_ended_at": instance.actual_ended_at.isoformat()
            if instance.actual_ended_at
            else None,
            "after_break_id": str(instance.after_break_id) if instance.after_break_id else None,
        }

    def check_permission(
        self,
        actor: MemberProfile,
        instance: ScheduleBlock | None,
        payload: dict[str, Any],
    ) -> None:
        if instance is not None:
            if not can_manage_festival(actor, instance.track.festival_id):
                raise ForbiddenSyncError("You do not have permission to edit this schedule block.")
            return
        track_id = _parse_optional_uuid(payload.get("track_id"), "track_id")
        if track_id is None:
            return
        track = ScheduleTrack.objects.filter(pk=track_id).first()
        if track is None:
            return
        if not can_manage_festival(actor, track.festival_id):
            raise ForbiddenSyncError("You do not have permission to create schedule blocks.")

    def validate_fields(
        self, fields: dict[str, Any], *, is_create_guest: bool = False
    ) -> dict[str, Any]:
        cleaned: dict[str, Any] = {}
        valid_states = set(ScheduleBlock.State.values)
        for key, value in fields.items():
            if key not in SCHEDULE_BLOCK_SYNC_FIELDS:
                continue
            if key in ("title", "title_hi"):
                cleaned[key] = str(value or "").strip()[:160]
            elif key == "order_index":
                cleaned[key] = _parse_bounded_int(value, key, 0, 10000)
            elif key == "duration_minutes":
                cleaned[key] = _parse_bounded_int(value, key, 1, 360)
            elif key == "state":
                val = str(value or "").strip().upper()
                if val not in valid_states:
                    raise InvalidSyncPayloadError(f"Invalid schedule block state '{val}'.")
                cleaned[key] = val
            elif key in ("actual_started_at", "actual_ended_at"):
                cleaned[key] = _parse_optional_dt(value, key)
            elif key in ("category_id", "match_id", "performance_id", "after_break_id"):
                cleaned[key] = _parse_optional_uuid(value, key)
        return cleaned

    def create_instance(
        self,
        entity_id: UUID,
        payload: dict[str, Any],
        field_timestamps: dict[str, str],
        actor: MemberProfile | None = None,
    ) -> ScheduleBlock:
        track_id = _parse_optional_uuid(payload.get("track_id"), "track_id")
        track = (
            ScheduleTrack.objects.select_related("festival").filter(pk=track_id).first()
            if track_id
            else None
        )
        if track is None:
            raise InvalidSyncPayloadError("Target ScheduleTrack not found.")
        cleaned = self.validate_fields(payload)
        _validate_block_fks(track.festival, cleaned)
        return ScheduleBlock.objects.create(
            id=entity_id,
            track=track,
            category_id=cleaned.get("category_id"),
            match_id=cleaned.get("match_id"),
            performance_id=cleaned.get("performance_id"),
            after_break_id=cleaned.get("after_break_id"),
            title=cleaned.get("title", ""),
            title_hi=cleaned.get("title_hi", ""),
            order_index=cleaned.get("order_index", 0),
            duration_minutes=cleaned.get("duration_minutes", track.default_item_minutes),
            state=cleaned.get("state", ScheduleBlock.State.QUEUED),
            actual_started_at=cleaned.get("actual_started_at"),
            actual_ended_at=cleaned.get("actual_ended_at"),
            version=1,
            field_updated_at=dict(field_timestamps),
        )

    def apply_fields(
        self,
        instance: ScheduleBlock,
        fields: dict[str, Any],
        timestamps: dict[str, str],
    ) -> ScheduleBlock:
        cleaned = self.validate_fields(fields)
        _validate_block_fks(instance.track.festival, cleaned)
        prev_state = instance.state
        for key, value in cleaned.items():
            setattr(instance, key, value)
        completed_now = (
            prev_state != ScheduleBlock.State.COMPLETED
            and instance.state == ScheduleBlock.State.COMPLETED
        )
        now = timezone.now()
        now_iso = now.isoformat().replace("+00:00", "Z")
        if completed_now and "actual_ended_at" not in cleaned and instance.actual_ended_at is None:
            instance.actual_ended_at = now
        instance.version += 1
        instance.field_updated_at = timestamps
        instance.save()
        if completed_now and instance.track.active_offset_minutes != 0:
            track = ScheduleTrack.objects.select_for_update().get(pk=instance.track_id)
            if track.active_offset_minutes != 0:
                t_stamps = dict(track.field_updated_at or {})
                track.active_offset_minutes = 0
                t_stamps["active_offset_minutes"] = now_iso
                track.field_updated_at = t_stamps
                track.version += 1
                track.save(
                    update_fields=[
                        "active_offset_minutes",
                        "field_updated_at",
                        "version",
                        "updated_at",
                    ]
                )
        return instance


SCHEDULE_BREAK_SYNC_FIELDS = {
    "day_number",
    "title",
    "title_hi",
    "planned_duration_minutes",
    "state",
    "actual_started_at",
    "actual_resumed_at",
    "display_order",
}


class ScheduleBreakSyncHandler:
    """Spec 024: offline-capable sync for ScheduleBreak."""

    entity_type = "ScheduleBreak"

    def get_instance(self, entity_id: UUID) -> ScheduleBreak | None:
        return ScheduleBreak.objects.select_related("festival").filter(pk=entity_id).first()

    def snapshot(self, instance: ScheduleBreak) -> dict[str, Any]:
        return {
            "festival_id": str(instance.festival_id),
            "day_number": instance.day_number,
            "title": instance.title,
            "title_hi": instance.title_hi,
            "planned_duration_minutes": instance.planned_duration_minutes,
            "state": instance.state,
            "actual_started_at": instance.actual_started_at.isoformat()
            if instance.actual_started_at
            else None,
            "actual_resumed_at": instance.actual_resumed_at.isoformat()
            if instance.actual_resumed_at
            else None,
            "display_order": instance.display_order,
        }

    def check_permission(
        self,
        actor: MemberProfile,
        instance: ScheduleBreak | None,
        payload: dict[str, Any],
    ) -> None:
        if instance is not None:
            if not can_manage_festival(actor, instance.festival_id):
                raise ForbiddenSyncError("You do not have permission to edit this schedule break.")
            return
        fest_id = _parse_optional_uuid(payload.get("festival_id"), "festival_id")
        if fest_id is None:
            return
        festival = Festival.objects.filter(pk=fest_id).first()
        if festival is None:
            return
        if not can_manage_festival(actor, festival.id):
            raise ForbiddenSyncError("You do not have permission to create schedule breaks.")

    def validate_fields(
        self, fields: dict[str, Any], *, is_create_guest: bool = False
    ) -> dict[str, Any]:
        cleaned: dict[str, Any] = {}
        valid_states = set(ScheduleBreak.State.values)
        for key, value in fields.items():
            if key not in SCHEDULE_BREAK_SYNC_FIELDS:
                continue
            if key == "day_number":
                cleaned[key] = _parse_bounded_int(value, key, 1, 365)
            elif key == "planned_duration_minutes":
                cleaned[key] = _parse_bounded_int(value, key, 5, 240)
            elif key == "display_order":
                cleaned[key] = _parse_bounded_int(value, key, 0, 10000)
            elif key in ("title", "title_hi"):
                cleaned[key] = str(value or "").strip()[:120]
            elif key == "state":
                val = str(value or "").strip().upper()
                if val not in valid_states:
                    raise InvalidSyncPayloadError(f"Invalid schedule break state '{val}'.")
                cleaned[key] = val
            elif key in ("actual_started_at", "actual_resumed_at"):
                cleaned[key] = _parse_optional_dt(value, key)
        return cleaned

    def create_instance(
        self,
        entity_id: UUID,
        payload: dict[str, Any],
        field_timestamps: dict[str, str],
        actor: MemberProfile | None = None,
    ) -> ScheduleBreak:
        fest_id = _parse_optional_uuid(payload.get("festival_id"), "festival_id")
        festival = Festival.objects.filter(pk=fest_id).first() if fest_id else None
        if festival is None:
            raise InvalidSyncPayloadError("Target Festival not found.")
        cleaned = self.validate_fields(payload)
        now = timezone.now()
        now_iso = now.isoformat().replace("+00:00", "Z")
        state = cleaned.get("state", ScheduleBreak.State.PLANNED)
        actual_started_at = cleaned.get("actual_started_at")
        actual_resumed_at = cleaned.get("actual_resumed_at")
        if state == ScheduleBreak.State.ACTIVE and actual_started_at is None:
            actual_started_at = now
        if state == ScheduleBreak.State.RESUMED and actual_resumed_at is None:
            actual_resumed_at = now
        brk = ScheduleBreak.objects.create(
            id=entity_id,
            festival=festival,
            day_number=cleaned.get("day_number", 1),
            title=cleaned.get("title") or "Lunch Break",
            title_hi=cleaned.get("title_hi", "भोजन अवकाश"),
            planned_duration_minutes=cleaned.get("planned_duration_minutes", 60),
            state=state,
            actual_started_at=actual_started_at,
            actual_resumed_at=actual_resumed_at,
            display_order=cleaned.get("display_order", 0),
            version=1,
            field_updated_at=dict(field_timestamps),
        )
        sync_tracks_for_break_transition(brk, prev_state=None, now_iso=now_iso)
        return brk

    def apply_fields(
        self,
        instance: ScheduleBreak,
        fields: dict[str, Any],
        timestamps: dict[str, str],
    ) -> ScheduleBreak:
        cleaned = self.validate_fields(fields)
        prev_state = instance.state
        now = timezone.now()
        now_iso = now.isoformat().replace("+00:00", "Z")
        updated_timestamps = dict(timestamps)
        for key, value in cleaned.items():
            setattr(instance, key, value)
        if prev_state != instance.state:
            if (
                instance.state == ScheduleBreak.State.ACTIVE
                and "actual_started_at" not in cleaned
                and instance.actual_started_at is None
            ):
                instance.actual_started_at = now
                updated_timestamps["actual_started_at"] = now_iso
            elif (
                instance.state == ScheduleBreak.State.RESUMED
                and "actual_resumed_at" not in cleaned
                and instance.actual_resumed_at is None
            ):
                instance.actual_resumed_at = now
                updated_timestamps["actual_resumed_at"] = now_iso
        instance.version += 1
        instance.field_updated_at = updated_timestamps
        instance.save()
        sync_tracks_for_break_transition(instance, prev_state=prev_state, now_iso=now_iso)
        return instance


DIRECT_PODIUM_HEAT_UPDATE_FIELDS = {
    "label",
    "is_final",
    "status",
    "participant_registration_ids",
    "qualifier_registration_ids",
    "notes",
}

CATEGORY_PODIUM_UPDATE_FIELDS = {
    "podium_places",
    "winners_published",
}


class DirectPodiumHeatSyncHandler:
    """Spec 030: offline sync handler for DirectPodiumHeat (client UUIDv4 create/update)."""

    entity_type = "DirectPodiumHeat"

    def get_instance(self, entity_id: UUID) -> DirectPodiumHeat | None:
        return (
            DirectPodiumHeat.objects.select_related("category__module__festival")
            .filter(pk=entity_id)
            .first()
        )

    def resolve_instance(
        self, entity_id: UUID, payload: dict[str, Any], actor: MemberProfile
    ) -> DirectPodiumHeat | None:
        """Resolve by PK or (category_id, round_number, heat_number) to avoid 500 collisions."""
        existing = self.get_instance(entity_id)
        if existing is not None:
            return existing
        category_id = payload.get("category_id")
        round_number = payload.get("round_number")
        heat_number = payload.get("heat_number")
        if category_id and round_number is not None and heat_number is not None:
            try:
                cat_uuid = UUID(str(category_id))
                r_num = int(round_number)
                h_num = int(heat_number)
            except (ValueError, TypeError):
                return None
            return (
                DirectPodiumHeat.objects.select_related("category__module__festival")
                .filter(category_id=cat_uuid, round_number=r_num, heat_number=h_num)
                .first()
            )
        return None

    def snapshot(self, instance: DirectPodiumHeat) -> dict[str, Any]:
        return {
            "category_id": str(instance.category_id),
            "round_number": instance.round_number,
            "heat_number": instance.heat_number,
            "label": instance.label,
            "is_final": instance.is_final,
            "status": instance.status,
            "participant_registration_ids": list(instance.participant_registration_ids or []),
            "qualifier_registration_ids": list(instance.qualifier_registration_ids or []),
            "notes": instance.notes,
        }

    def check_permission(
        self,
        actor: MemberProfile,
        instance: DirectPodiumHeat | None,
        payload: dict[str, Any],
    ) -> None:
        if instance is None:
            category_id = payload.get("category_id")
            if not category_id:
                return  # Caught as invalid in create_instance
            try:
                category = (
                    EventCategory.objects.select_related("module__festival")
                    .filter(pk=category_id)
                    .first()
                )
            except (ValueError, TypeError):
                category = None
            if category is None:
                return
            if not can_enter_places(actor, category):
                raise ForbiddenSyncError("forbidden")
            try:
                assert_activity_editable(
                    actor,
                    category.module,
                    override_not_live=bool(payload.get("override_not_live", False)),
                    action_label="sync.podium_heat.create",
                )
            except LiveGuardError as exc:
                raise ForbiddenSyncError(exc.code) from exc
            return

        if not can_enter_places(actor, instance.category):
            raise ForbiddenSyncError("forbidden")
        try:
            assert_activity_editable(
                actor,
                instance.category.module,
                override_not_live=bool(payload.get("override_not_live", False)),
                action_label="sync.podium_heat.update",
            )
        except LiveGuardError as exc:
            raise ForbiddenSyncError(exc.code) from exc

    def validate_fields(
        self, fields: dict[str, Any], *, is_create_guest: bool = False
    ) -> dict[str, Any]:
        from events.services.direct_podium import DirectPodiumError, normalize_uuid_list

        cleaned: dict[str, Any] = {}
        for key, value in fields.items():
            if key not in DIRECT_PODIUM_HEAT_UPDATE_FIELDS:
                continue
            if key == "label":
                cleaned[key] = str(value or "").strip()[:80]
            elif key == "is_final":
                cleaned[key] = bool(value)
            elif key == "status":
                val = str(value or "").upper()
                if val not in set(DirectPodiumHeat.Status.values):
                    raise InvalidSyncPayloadError("invalid_status")
                cleaned[key] = val
            elif key in ("participant_registration_ids", "qualifier_registration_ids"):
                try:
                    cleaned[key] = normalize_uuid_list(value, field_name=key)
                except DirectPodiumError as exc:
                    raise InvalidSyncPayloadError(exc.code) from exc
            elif key == "notes":
                cleaned[key] = str(value or "").strip()[:300]
        return cleaned

    def create_instance(
        self,
        entity_id: UUID,
        payload: dict[str, Any],
        field_timestamps: dict[str, str],
        actor: MemberProfile | None = None,
    ) -> DirectPodiumHeat:
        from events.services.direct_podium import DirectPodiumError, create_podium_heat

        category_id = payload.get("category_id")
        try:
            category = (
                EventCategory.objects.select_related("module__festival")
                .filter(pk=category_id)
                .first()
            )
        except (ValueError, TypeError):
            category = None
        if category is None:
            raise InvalidSyncPayloadError("category_not_found")

        try:
            round_number = int(payload.get("round_number", 1))
        except (TypeError, ValueError) as exc:
            raise InvalidSyncPayloadError("invalid_round_number") from exc

        raw_heat_number = payload.get("heat_number")
        heat_number: int | None
        if raw_heat_number in (None, ""):
            heat_number = None
        else:
            try:
                heat_number = int(raw_heat_number)
            except (TypeError, ValueError) as exc:
                raise InvalidSyncPayloadError("invalid_heat_number") from exc

        cleaned = self.validate_fields(payload)
        try:
            return create_podium_heat(
                category,
                heat_id=entity_id,
                round_number=round_number,
                heat_number=heat_number,
                label=cleaned.get("label", ""),
                is_final=cleaned.get("is_final", False),
                status=cleaned.get("status", DirectPodiumHeat.Status.PENDING),
                participant_registration_ids=cleaned.get("participant_registration_ids", []),
                qualifier_registration_ids=cleaned.get("qualifier_registration_ids", []),
                notes=cleaned.get("notes", ""),
                field_timestamps=dict(field_timestamps),
                actor=actor,
            )
        except (DirectPodiumError, IntegrityError) as exc:
            code = exc.code if isinstance(exc, DirectPodiumError) else "duplicate_heat_number"
            raise InvalidSyncPayloadError(code) from exc

    def apply_fields(
        self,
        instance: DirectPodiumHeat,
        fields: dict[str, Any],
        timestamps: dict[str, str],
    ) -> DirectPodiumHeat:
        from events.services.direct_podium import DirectPodiumError, validate_heat_memberships

        cleaned = self.validate_fields(fields)
        actor: MemberProfile | None = getattr(instance, "_sync_actor", None)

        for simple_field in ("label", "is_final", "status", "notes"):
            if simple_field in cleaned:
                setattr(instance, simple_field, cleaned[simple_field])

        if "participant_registration_ids" in cleaned or "qualifier_registration_ids" in cleaned:
            next_p = cleaned.get(
                "participant_registration_ids",
                list(instance.participant_registration_ids or []),
            )
            if "qualifier_registration_ids" in cleaned:
                next_q = cleaned["qualifier_registration_ids"]
            else:
                p_set = set(next_p)
                next_q = [
                    str(qid)
                    for qid in (instance.qualifier_registration_ids or [])
                    if str(qid) in p_set
                ]
            try:
                clean_p, clean_q = validate_heat_memberships(instance.category, next_p, next_q)
            except DirectPodiumError as exc:
                raise InvalidSyncPayloadError(exc.code) from exc
            instance.participant_registration_ids = clean_p
            instance.qualifier_registration_ids = clean_q

        if actor is not None:
            instance.recorded_by = actor
        instance.version += 1
        instance.field_updated_at = timestamps
        instance.save()
        return instance


class CategoryPodiumSyncHandler:
    """Spec 030: atomic per-category podium sync keyed by EventCategory.id.

    snapshot() projects strictly podium_places and winners_published so unrelated
    EventCategory version bumps never produce false SyncConflicts.
    """

    entity_type = "CategoryPodium"
    together = ({"podium_places", "winners_published"},)

    def get_instance(self, entity_id: UUID) -> EventCategory | None:
        return (
            EventCategory.objects.select_related("module__festival")
            .prefetch_related("manual_podium")
            .filter(pk=entity_id)
            .first()
        )

    def snapshot(self, instance: EventCategory) -> dict[str, Any]:
        from events.services.winners import category_podium_snapshot

        return category_podium_snapshot(instance)

    def check_permission(
        self,
        actor: MemberProfile,
        instance: EventCategory | None,
        payload: dict[str, Any],
    ) -> None:
        if instance is None:
            return  # Caught as invalid in create_instance
        if not can_enter_places(actor, instance):
            raise ForbiddenSyncError("forbidden")
        try:
            assert_activity_editable(
                actor,
                instance.module,
                override_not_live=bool(payload.get("override_not_live", False)),
                action_label="sync.category_podium",
            )
        except LiveGuardError as exc:
            raise ForbiddenSyncError(exc.code) from exc

    def validate_fields(
        self, fields: dict[str, Any], *, is_create_guest: bool = False
    ) -> dict[str, Any]:
        cleaned: dict[str, Any] = {}
        for key, value in fields.items():
            if key not in CATEGORY_PODIUM_UPDATE_FIELDS:
                continue
            if key == "winners_published":
                cleaned[key] = bool(value)
            elif key == "podium_places":
                if not isinstance(value, list):
                    raise InvalidSyncPayloadError("invalid_podium_places")
                if len(value) == 0:
                    raise InvalidSyncPayloadError("podium_empty")
                if len(value) > 12:
                    raise InvalidSyncPayloadError("podium_too_many_places")
                normalized: list[dict[str, Any]] = []
                for item in value:
                    if not isinstance(item, dict):
                        raise InvalidSyncPayloadError("invalid_podium_places")
                    try:
                        rank = int(item["rank"])
                    except (KeyError, TypeError, ValueError) as exc:
                        raise InvalidSyncPayloadError("invalid_podium_rank") from exc
                    if rank not in (1, 2, 3):
                        raise InvalidSyncPayloadError("invalid_podium_rank")
                    try:
                        reg_id = str(UUID(str(item["registration_id"])))
                    except (KeyError, TypeError, ValueError) as exc:
                        raise InvalidSyncPayloadError("invalid_registration_id") from exc
                    result_note = str(item.get("result_note") or "").strip()[:120]
                    normalized.append(
                        {
                            "rank": rank,
                            "registration_id": reg_id,
                            "result_note": result_note,
                        }
                    )
                normalized.sort(key=lambda r: (r["rank"], r["registration_id"], r["result_note"]))
                cleaned[key] = normalized
        return cleaned

    def create_instance(
        self,
        entity_id: UUID,
        payload: dict[str, Any],
        field_timestamps: dict[str, str],
        actor: MemberProfile | None = None,
    ) -> EventCategory:
        raise InvalidSyncPayloadError("category_not_found")

    def apply_fields(
        self,
        instance: EventCategory,
        fields: dict[str, Any],
        timestamps: dict[str, str],
    ) -> EventCategory:
        from events.services.winners import PodiumError, save_quick_podium

        cleaned = self.validate_fields(fields)
        actor: MemberProfile | None = getattr(instance, "_sync_actor", None)
        publish = cleaned.get("winners_published", instance.winners_published)

        if "podium_places" in cleaned:
            try:
                save_quick_podium(
                    instance,
                    cleaned["podium_places"],
                    publish=publish,
                    actor=actor,
                    field_timestamps=timestamps,
                )
            except ValueError as exc:
                code = exc.code if isinstance(exc, PodiumError) else "invalid_podium_places"
                raise InvalidSyncPayloadError(code) from exc
            instance.refresh_from_db()
            return instance

        if "winners_published" in cleaned:
            instance.winners_published = bool(cleaned["winners_published"])
            instance.winners_published_at = timezone.now() if instance.winners_published else None
            instance.version += 1
            instance.field_updated_at = timestamps
            instance.save(
                update_fields=[
                    "winners_published",
                    "winners_published_at",
                    "version",
                    "field_updated_at",
                    "updated_at",
                ]
            )
        return instance
