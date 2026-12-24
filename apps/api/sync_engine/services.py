"""Core sync push (idempotent LWW + conflict log), delta pull, and conflict resolution."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import IntegrityError, InterfaceError, OperationalError, transaction
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from accounts.role_time import acting_at
from accounts.serializers import (
    AdminMemberProfileSerializer,
    DirectoryMemberSerializer,
    SelfMemberProfileSerializer,
)
from accounts.services.roles import member_has_any_role, member_is_member_staff
from sync_engine.handlers import (
    ForbiddenSyncError,
    InvalidSyncPayloadError,
    get_sync_handler,
)
from sync_engine.meanwhile import CHANGED_MEANWHILE, compare, lock_row
from sync_engine.models import SyncConflict, SyncMutationLog

logger = logging.getLogger(__name__)

_SYNC_ERROR_CODES = {
    "activity_not_live",
    "activity_not_live_confirm_override",
    "entry_limit_exceeded",
    "override_cap_forbidden",
    "invalid_registration_transition",
    "casual_bucket_forbidden",
    "live_innings_only",
    "next_match_decided",
    # Quick control (events/services/control.py, spec 046).
    "already_done",
    "bad_action",
    "changed_since",
    "event_over",
    "forbidden",
    "has_points",
    "marks_equal",
    "marks_missing",
    "newer_result",
    "next_match_started",
    "not_found",
    "not_yet",
    "not_your_match",
    "other_result",
    "sides_unknown",
    "who_goes_on",
    # The end of a match and the way back (spec 057).
    "already_open",
    "ask_event_admin",
    "rally_not_finished",
    "say_why",
    "score_needed",
    "score_not_final",
    "score_other_winner",
    "soon_over",
}


def _extract_error_code(detail: str) -> str:
    return detail if detail in _SYNC_ERROR_CODES else ""


def _parse_iso(ts: str | None) -> str:
    return str(ts or "")


def _serialize_val(val: Any) -> Any:
    if hasattr(val, "isoformat"):
        return val.isoformat()
    return val


@transaction.atomic
def _apply_single_mutation(actor: MemberProfile, mut: dict[str, Any]) -> dict[str, Any]:
    mutation_id: UUID = mut["mutation_id"]
    entity_type: str = mut["entity_type"]
    entity_id: UUID = mut["entity_id"]
    base_version: int = mut["base_version"]
    payload: dict[str, Any] = mut["payload"]
    field_timestamps: dict[str, str] = mut["field_timestamps"]

    # 1. Idempotency check
    existing_log = SyncMutationLog.objects.filter(mutation_id=mutation_id).first()
    if existing_log is not None:
        return {
            "mutation_id": str(mutation_id),
            "status": "ALREADY_APPLIED",
            "entity_id": str(entity_id),
            "server_version": None,
            "conflict_id": None,
            "detail": "",
        }

    try:
        handler = get_sync_handler(entity_type)
    except InvalidSyncPayloadError as exc:
        return {
            "mutation_id": str(mutation_id),
            "status": "REJECTED_INVALID",
            "entity_id": str(entity_id),
            "server_version": None,
            "conflict_id": None,
            "detail": str(exc),
        }

    if hasattr(handler, "resolve_instance"):
        instance = handler.resolve_instance(entity_id, payload, actor)
    else:
        instance = handler.get_instance(entity_id)

    if instance is not None and not hasattr(handler, "apply_command"):
        lock_row(instance)
        instance = handler.get_instance(instance.pk)
        if SyncMutationLog.objects.filter(mutation_id=mutation_id).exists():
            # The same save came twice, and the first one finished while this one waited.
            return {
                "mutation_id": str(mutation_id),
                "status": "ALREADY_APPLIED",
                "entity_id": str(entity_id),
                "server_version": None,
                "conflict_id": None,
                "detail": "",
            }

    # 2. RBAC check
    try:
        handler.check_permission(actor, instance, payload)
        if entity_type == "MatchLineup":
            from events.models import Match as SyncMatch
            from events.services.live_guard import LiveGuardError, assert_activity_editable

            match_id = instance.match_id if instance is not None else payload.get("match_id")
            if match_id:
                try:
                    sync_match = (
                        SyncMatch.objects.select_related("category__module__festival")
                        .filter(pk=match_id)
                        .first()
                    )
                except (ValueError, TypeError):
                    sync_match = None
                if sync_match is not None:
                    try:
                        assert_activity_editable(
                            actor,
                            sync_match.category.module,
                            override_not_live=bool(payload.get("override_not_live", False)),
                            action_label="sync.match_lineup",
                        )
                    except LiveGuardError as lg_exc:
                        raise ForbiddenSyncError(lg_exc.code) from lg_exc
    except ForbiddenSyncError as exc:
        detail = str(exc)
        return {
            "mutation_id": str(mutation_id),
            "status": "REJECTED_FORBIDDEN",
            "entity_id": str(entity_id),
            "server_version": instance.version if instance else None,
            "conflict_id": None,
            "detail": detail,
            "error_code": _extract_error_code(detail),
        }

    # 3. New entity creation (e.g., offline walk-in Guest, Match, EventRegistration)
    if instance is None:
        try:
            created = handler.create_instance(entity_id, payload, field_timestamps, actor=actor)
        except InvalidSyncPayloadError as exc:
            detail = str(exc)
            return {
                "mutation_id": str(mutation_id),
                "status": "REJECTED_INVALID",
                "entity_id": str(entity_id),
                "server_version": None,
                "conflict_id": None,
                "detail": detail,
                "error_code": _extract_error_code(detail),
            }
        SyncMutationLog.objects.create(
            mutation_id=mutation_id,
            actor_member=actor,
            entity_type=entity_type,
            entity_id=created.pk,
            status=SyncMutationLog.Status.APPLIED,
        )
        return {
            "mutation_id": str(mutation_id),
            "status": "APPLIED",
            "entity_id": str(created.pk),
            "server_version": created.version,
            "conflict_id": None,
            "detail": "",
        }

    # Something newer than this phone knows stands against it, and a person has to decide.
    if base_version < instance.version and hasattr(handler, "stands_against"):
        code = handler.stands_against(actor, instance, payload)
        if code:
            return {
                "mutation_id": str(mutation_id),
                "status": "REJECTED_INVALID",
                "entity_id": str(entity_id),
                "server_version": instance.version,
                "conflict_id": None,
                "detail": code,
                "error_code": code,
            }

    # 4. Existing entity update — command-based handlers (e.g. RegistrationRequest) run atomically
    if hasattr(handler, "apply_command"):
        return handler.apply_command(actor, instance, mutation_id, base_version, payload)

    # Field-level Last-Write-Wins for regular mutable records
    now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    server_before = handler.snapshot(instance)
    server_ts_map = dict(instance.field_updated_at or {})

    try:
        validated_incoming = handler.validate_fields(payload, is_create_guest=False)
    except InvalidSyncPayloadError as exc:
        return {
            "mutation_id": str(mutation_id),
            "status": "REJECTED_INVALID",
            "entity_id": str(entity_id),
            "server_version": instance.version,
            "conflict_id": None,
            "detail": str(exc),
        }

    if mut.get("seen") is not None:
        # ADR 0022: the values decide, not the clock of a phone.
        found = compare(handler, instance, validated_incoming, mut["seen"])
        if found.refused:
            return {
                "mutation_id": str(mutation_id),
                "status": "REJECTED_INVALID",
                "entity_id": str(instance.pk),
                "server_version": instance.version,
                "conflict_id": None,
                "detail": CHANGED_MEANWHILE,
                "error_code": CHANGED_MEANWHILE,
                "current": {k: _serialize_val(v) for k, v in found.current.items()},
            }
        validated_incoming = found.fields
        base_version = instance.version

    if entity_type in ("EventRegistration", "DirectPodiumHeat", "CategoryPodium") and (
        instance is not None
    ):
        # Attach transient per-request options without polluting field_updated_at or SyncConflict.
        instance._sync_actor = actor
        if entity_type == "EventRegistration":
            instance._sync_override_cap = bool(payload.get("override_cap", False))

    if base_version >= instance.version:
        # Normal non-conflicting fast-forward
        new_ts = dict(server_ts_map)
        for field in validated_incoming:
            new_ts[field] = _parse_iso(field_timestamps.get(field) or now_iso)
        try:
            updated = handler.apply_fields(instance, validated_incoming, new_ts)
            if hasattr(handler, "after_change"):
                handler.after_change(actor, server_before, updated)
        except InvalidSyncPayloadError as exc:
            detail = str(exc)
            return {
                "mutation_id": str(mutation_id),
                "status": "REJECTED_INVALID",
                "entity_id": str(instance.pk),
                "server_version": instance.version,
                "conflict_id": None,
                "detail": detail,
                "error_code": _extract_error_code(detail),
            }
        SyncMutationLog.objects.create(
            mutation_id=mutation_id,
            actor_member=actor,
            entity_type=entity_type,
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

    # Concurrent edit (base_version < server.version): Field-level Last-Write-Wins
    merged_fields: dict[str, Any] = {}
    new_ts = dict(server_ts_map)
    conflicting_fields: list[str] = []

    for field, incoming_val in validated_incoming.items():
        incoming_ts = _parse_iso(field_timestamps.get(field) or now_iso)
        server_ts = _parse_iso(server_ts_map.get(field))
        server_val = server_before.get(field)

        # Overlapping field if server also recorded a modification timestamp and values differ
        if server_ts and _serialize_val(server_val) != _serialize_val(incoming_val):
            conflicting_fields.append(field)

        if not server_ts or incoming_ts >= server_ts:
            merged_fields[field] = incoming_val
            new_ts[field] = incoming_ts

    try:
        updated = handler.apply_fields(instance, merged_fields, new_ts)
        if hasattr(handler, "after_change"):
            handler.after_change(actor, server_before, updated)
    except InvalidSyncPayloadError as exc:
        detail = str(exc)
        return {
            "mutation_id": str(mutation_id),
            "status": "REJECTED_INVALID",
            "entity_id": str(instance.pk),
            "server_version": instance.version,
            "conflict_id": None,
            "detail": detail,
            "error_code": _extract_error_code(detail),
        }
    merged_after = handler.snapshot(updated)

    conflict_id: str | None = None
    final_status = SyncMutationLog.Status.APPLIED
    if conflicting_fields:
        conflict = SyncConflict.objects.create(
            entity_type=entity_type,
            entity_id=updated.pk,
            incoming_actor=actor,
            server_snapshot=server_before,
            incoming_payload={k: _serialize_val(v) for k, v in validated_incoming.items()},
            merged_snapshot=merged_after,
            conflicting_fields=conflicting_fields,
            resolution_status=SyncConflict.ResolutionStatus.OPEN,
        )
        conflict_id = str(conflict.id)
        final_status = SyncMutationLog.Status.MERGED_WITH_CONFLICT

    SyncMutationLog.objects.create(
        mutation_id=mutation_id,
        actor_member=actor,
        entity_type=entity_type,
        entity_id=updated.pk,
        status=final_status,
    )
    return {
        "mutation_id": str(mutation_id),
        "status": final_status,
        "entity_id": str(updated.pk),
        "server_version": updated.version,
        "conflict_id": conflict_id,
        "detail": "",
    }


def _made_at(mut: dict[str, Any]) -> datetime | None:
    """When the phone made this change; roles are judged by that time (accounts/role_time.py)."""
    times = []
    for raw in mut["field_timestamps"].values():
        try:
            at = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        except ValueError:
            continue
        times.append(at if at.tzinfo else at.replace(tzinfo=UTC))
    return max(times, default=None)


def _by_server_time(mut: dict[str, Any]) -> dict[str, Any]:
    """A save that says what the person saw was made now. The clock of the phone may be wrong."""
    if mut.get("seen") is None:
        return mut  # From an older app: it may have waited on the phone.
    now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    return {
        **mut,
        "payload": {k: v for k, v in mut["payload"].items() if k != "made_at"},
        "field_timestamps": dict.fromkeys(mut["payload"], now_iso),
    }


def process_push_batch(
    actor: MemberProfile, mutations: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    results = []
    stuck: set[str] = set()
    for mut in mutations:
        if str(mut["entity_id"]) in stuck:
            # It builds on a change that has to be sent again, so it keeps its place behind it.
            results.append(_try_again(mut))
            continue
        mut = _by_server_time(mut)
        try:
            with acting_at(_made_at(mut) if mut.get("seen") is None else None):
                results.append(_apply_single_mutation(actor, mut))
        except IntegrityError:
            # On a weak signal a phone sends again before the first try has finished. The first
            # one won and this one was rolled back, so it is simply already applied.
            if not SyncMutationLog.objects.filter(mutation_id=mut["mutation_id"]).exists():
                raise
            results.append(
                {
                    "mutation_id": str(mut["mutation_id"]),
                    "status": "ALREADY_APPLIED",
                    "entity_id": str(mut["entity_id"]),
                    "server_version": None,
                    "conflict_id": None,
                    "detail": "",
                }
            )
        except (OperationalError, InterfaceError):
            raise  # The database is away: the phone sends everything again later.
        except Exception:
            # A fault of ours in one change must not hold up all that wait behind it.
            logger.exception("sync push failed: %s %s", mut["entity_type"], mut["mutation_id"])
            stuck.add(str(mut["entity_id"]))
            results.append(_try_again(mut))
    return results


def _try_again(mut: dict[str, Any]) -> dict[str, Any]:
    return {
        "mutation_id": str(mut["mutation_id"]),
        "status": "TRY_AGAIN",
        "entity_id": str(mut["entity_id"]),
        "server_version": None,
        "conflict_id": None,
        "detail": "server_error",
    }


def build_pull_delta(actor: MemberProfile, since_raw: str | None) -> dict[str, Any]:
    since_dt = None
    if since_raw:
        try:
            since_dt = datetime.fromisoformat(since_raw.replace("Z", "+00:00"))
        except ValueError:
            since_dt = None

    # ADR 0011: after an event was deleted, a phone gets everything again instead of the changes.
    from events.services.clean_up import last_clearing

    cleared = last_clearing() if since_dt is not None else None
    reset = cleared is not None and cleared >= since_dt
    if reset:
        since_dt = None

    next_cursor = datetime.now(UTC).isoformat().replace("+00:00", "Z")

    from events.permissions import is_global_admin_or_organizer

    is_global_admin_org = is_global_admin_or_organizer(actor)
    runs_an_event = member_has_any_role(
        actor,
        {
            RoleAssignment.Role.ADMIN,
            RoleAssignment.Role.ORGANIZER,
        },
    )

    # Privacy-enforced delta records
    self_profile = SelfMemberProfileSerializer(actor).data

    dir_qs = MemberProfile.objects.filter(
        directory_opt_in=True, is_guest_profile=False, deleted_at__isnull=True
    )
    if since_dt is not None:
        dir_qs = dir_qs.filter(updated_at__gte=since_dt)
    directory_records = DirectoryMemberSerializer(dir_qs, many=True).data

    guests_records: list[dict[str, Any]] = []
    if member_is_member_staff(actor):
        # Deleted cards are sent too (with deleted_at) so phones drop them from their lists.
        g_qs = MemberProfile.objects.filter(is_guest_profile=True)
        if since_dt is not None:
            g_qs = g_qs.filter(updated_at__gte=since_dt)
        guests_records = AdminMemberProfileSerializer(
            g_qs.prefetch_related("role_assignments"), many=True
        ).data

    open_conflicts_count = (
        SyncConflict.objects.filter(resolution_status=SyncConflict.ResolutionStatus.OPEN).count()
        if is_global_admin_org
        else 0
    )

    # Slice 03: Privacy-safe delta pull for festivals, modules, categories, registrations, matches
    from django.db.models import Q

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
    from events.serializers import (
        ActivityModuleSerializer,
        CategoryPodiumPullSerializer,
        DirectPodiumHeatSerializer,
        EventCategorySerializer,
        EventRegistrationPublicSerializer,
        FestivalListSerializer,
        JudgeScoreSerializer,
        MatchLineupSerializer,
        MatchPublicSerializer,
        PerformanceEntrySerializer,
    )
    from events.services.casual import get_or_create_casual_festival
    from events.services.lineups import visible_lineups
    from events.services.loading import with_groups, with_numbers
    from events.services.winners import _place

    # Ensure casual bucket & default casual categories exist proactively for offline devices
    get_or_create_casual_festival()

    if is_global_admin_org:
        fest_qs = Festival.objects.all()
    else:
        scoped_fest_ids = list(
            RoleAssignment.objects.filter(
                member=actor, scope_festival_id__isnull=False
            ).values_list("scope_festival_id", flat=True)
        )
        scoped_mod_fest_ids = list(
            ActivityModule.objects.filter(
                id__in=RoleAssignment.objects.filter(
                    member=actor, scope_module_id__isnull=False
                ).values_list("scope_module_id", flat=True)
            ).values_list("festival_id", flat=True)
        )
        fest_qs = Festival.objects.filter(
            Q(is_published=True) | Q(id__in=scoped_fest_ids) | Q(id__in=scoped_mod_fest_ids)
        )

    visible_fest_ids = list(fest_qs.values_list("id", flat=True))

    mod_qs = ActivityModule.objects.filter(festival_id__in=visible_fest_ids)
    cat_qs = EventCategory.objects.filter(module__festival_id__in=visible_fest_ids)
    reg_qs = (
        EventRegistration.objects.filter(category__module__festival_id__in=visible_fest_ids)
        .select_related("member", "team__lasting_team__game", "category__module")
        .prefetch_related("team__members__member", "performance_entries__category")
    )
    match_qs = Match.objects.filter(
        category__module__festival_id__in=visible_fest_ids
    ).select_related(
        "category__module__festival",
        "side_a_registration__member",
        "side_a_registration__team",
        "side_b_registration__member",
        "side_b_registration__team",
        "winner_registration__member",
        "winner_registration__team",
    )
    perf_qs = (
        PerformanceEntry.objects.filter(category__module__festival_id__in=visible_fest_ids)
        .select_related(
            "category__module__festival",
            "registration__member",
            "registration__team",
        )
        .prefetch_related("judge_scores")
    )

    # Strict Judge isolation: Judges receive ONLY their own JudgeScores;
    # Festival Organizers/Admins receive scores for festivals they manage + their own.
    managed_fest_ids = list(
        RoleAssignment.objects.filter(
            member=actor,
            role__in=[RoleAssignment.Role.ADMIN, RoleAssignment.Role.ORGANIZER],
            scope_festival_id__isnull=False,
            scope_module_id__isnull=True,
        ).values_list("scope_festival_id", flat=True)
    )
    if is_global_admin_org:
        judge_score_qs = JudgeScore.objects.filter(
            entry__category__module__festival_id__in=visible_fest_ids
        ).select_related("entry")
    elif managed_fest_ids:
        judge_score_qs = JudgeScore.objects.filter(
            Q(entry__category__module__festival_id__in=managed_fest_ids)
            | Q(judge_member=actor, entry__category__module__festival_id__in=visible_fest_ids)
        ).select_related("entry")
    else:
        judge_score_qs = JudgeScore.objects.filter(
            judge_member=actor,
            entry__category__module__festival_id__in=visible_fest_ids,
        ).select_related("entry")

    lineup_qs = visible_lineups(actor, visible_fest_ids, runs_an_event)

    # Spec 023: pull RegistrationRequest only for global Admins/Organizers,
    # unscoped Member managers, or Organizers scoped to those specific festivals.
    from events.models import RegistrationRequest
    from events.serializers_intake import RegistrationRequestStaffSerializer

    has_global_intake = (
        is_global_admin_org
        or RoleAssignment.objects.filter(
            member=actor,
            role=RoleAssignment.Role.MEMBER_MANAGER,
            scope_festival_id__isnull=True,
            scope_module_id__isnull=True,
        ).exists()
    )
    if has_global_intake:
        intake_qs = RegistrationRequest.objects.filter(
            festival__is_casual_bucket=False
        ).select_related("matched_member", "reviewed_by")
    elif managed_fest_ids:
        intake_qs = RegistrationRequest.objects.filter(
            festival_id__in=managed_fest_ids
        ).select_related("matched_member", "reviewed_by")
    else:
        intake_qs = RegistrationRequest.objects.none()

    # Spec 024 (C4 / T049): pull non-PII schedule tables strictly for published festivals OR
    # festivals where the actor satisfies can_manage_festival (never leak unpublished drafts).
    if is_global_admin_org:
        schedule_fest_ids = list(Festival.objects.values_list("id", flat=True))
    else:
        schedule_fest_ids = list(
            Festival.objects.filter(Q(is_published=True) | Q(id__in=managed_fest_ids)).values_list(
                "id", flat=True
            )
        )
    track_qs = ScheduleTrack.objects.filter(festival_id__in=schedule_fest_ids)
    block_qs = ScheduleBlock.objects.filter(track__festival_id__in=schedule_fest_ids)
    break_qs = ScheduleBreak.objects.filter(festival_id__in=schedule_fest_ids)

    # Spec 024 (T070): active UUID snapshots before delta filtering so clients can prune deletions.
    active_schedule_track_ids = [str(pk) for pk in track_qs.values_list("id", flat=True)]
    active_schedule_block_ids = [str(pk) for pk in block_qs.values_list("id", flat=True)]
    active_schedule_break_ids = [str(pk) for pk in break_qs.values_list("id", flat=True)]

    # Spec 030 (C1 privacy gate): podium_heats (with staff notes) and unpublished
    # category_podiums are emitted strictly for modules where caller satisfies can_score_module.
    staff_scorable_fest_ids = set(
        RoleAssignment.objects.filter(
            member=actor,
            role__in=[
                RoleAssignment.Role.ADMIN,
                RoleAssignment.Role.ORGANIZER,
            ],
            scope_festival_id__isnull=False,
            scope_module_id__isnull=True,
        ).values_list("scope_festival_id", flat=True)
    )
    if is_global_admin_org:
        scorable_mod_ids = set(mod_qs.values_list("id", flat=True))
    else:
        scorable_mod_ids = set(
            mod_qs.filter(festival_id__in=staff_scorable_fest_ids).values_list("id", flat=True)
        )
    # A race that is this person's job (ADR 0021): its heats, and its places before they are posted.
    own_race_ids = set(
        RoleAssignment.objects.filter(
            member=actor, role=RoleAssignment.Role.MATCH_SCORER
        ).values_list("scope_item_id", flat=True)
    )

    podium_heat_qs = DirectPodiumHeat.objects.filter(
        Q(category__module_id__in=scorable_mod_ids) | Q(category_id__in=own_race_ids)
    )
    category_podium_qs = (
        EventCategory.objects.filter(module__festival_id__in=visible_fest_ids)
        .filter(
            Q(winners_published=True) | Q(module_id__in=scorable_mod_ids) | Q(pk__in=own_race_ids)
        )
        .prefetch_related(
            "manual_podium__registration__member", "manual_podium__registration__team"
        )
    )

    if since_dt is not None:
        # A lineup becomes visible to everyone when its match starts: send it then too.
        lineup_qs = lineup_qs.filter(
            Q(updated_at__gte=since_dt) | Q(match__updated_at__gte=since_dt)
        )
        fest_qs = fest_qs.filter(updated_at__gte=since_dt)
        mod_qs = mod_qs.filter(updated_at__gte=since_dt)
        cat_qs = cat_qs.filter(updated_at__gte=since_dt)
        reg_qs = reg_qs.filter(updated_at__gte=since_dt)
        match_qs = match_qs.filter(updated_at__gte=since_dt)
        perf_qs = perf_qs.filter(updated_at__gte=since_dt)
        judge_score_qs = judge_score_qs.filter(updated_at__gte=since_dt)
        intake_qs = intake_qs.filter(updated_at__gte=since_dt)
        track_qs = track_qs.filter(updated_at__gte=since_dt)
        block_qs = block_qs.filter(updated_at__gte=since_dt)
        break_qs = break_qs.filter(updated_at__gte=since_dt)
        podium_heat_qs = podium_heat_qs.filter(updated_at__gte=since_dt)
        category_podium_qs = category_podium_qs.filter(updated_at__gte=since_dt)

    category_podium_items = []
    for cat in category_podium_qs:
        manual_rows = list(cat.manual_podium.all())
        if not manual_rows and not cat.winners_published:
            continue
        category_podium_items.append(
            {
                "category_id": cat.id,
                "winners_published": cat.winners_published,
                "winners_published_at": cat.winners_published_at,
                "version": cat.version,
                "field_updated_at": dict(cat.field_updated_at or {}),
                "updated_at": cat.updated_at,
                "podium_places": [
                    p
                    for r in sorted(manual_rows, key=lambda x: (x.rank, x.created_at))
                    if (p := _place(r.rank, r.registration, None, result_note=r.result_note))
                ],
            }
        )

    # Spec 025: emit staff-only EventRegistration.notes strictly for actors with
    # can_enter_people access on the registration's festival/module.
    is_member_manager = RoleAssignment.objects.filter(
        member=actor,
        role=RoleAssignment.Role.MEMBER_MANAGER,
        scope_festival_id__isnull=True,
        scope_module_id__isnull=True,
    ).exists()
    notes_all_visible = is_global_admin_org or is_member_manager
    staff_notes_fest_ids = staff_scorable_fest_ids
    reg_list = list(reg_qs)
    reg_payload = EventRegistrationPublicSerializer(reg_list, many=True).data
    serialized_registrations = [
        {**item, "notes": reg.notes}
        if notes_all_visible or reg.category.module.festival_id in staff_notes_fest_ids
        else dict(item)
        for item, reg in zip(reg_payload, reg_list, strict=True)
    ]

    return {
        "next_cursor": next_cursor,
        "reset": reset,
        "open_conflicts_count": open_conflicts_count,
        "self_profile": self_profile,
        "directory_members": directory_records,
        "guests": guests_records,
        "festivals": FestivalListSerializer(
            fest_qs.select_related("event_type").prefetch_related("modules"), many=True
        ).data,
        "modules": ActivityModuleSerializer(
            with_groups(mod_qs),
            many=True,
            context={"member": actor, "scorable_module_ids": scorable_mod_ids},
        ).data,
        "categories": EventCategorySerializer(
            with_numbers(cat_qs),
            many=True,
            context={"member": actor, "scorable_module_ids": scorable_mod_ids},
        ).data,
        "registrations": serialized_registrations,
        "matches": MatchPublicSerializer(match_qs, many=True, context={"full_score": True}).data,
        "performances": PerformanceEntrySerializer(perf_qs, many=True).data,
        "judge_scores": JudgeScoreSerializer(judge_score_qs, many=True).data,
        "lineups": MatchLineupSerializer(lineup_qs, many=True).data,
        "registration_requests": RegistrationRequestStaffSerializer(intake_qs, many=True).data,
        "schedule_tracks": [
            {
                "id": str(t.id),
                "festival_id": str(t.festival_id),
                "activity_module_id": str(t.activity_module_id) if t.activity_module_id else None,
                "title": t.title,
                "title_hi": t.title_hi,
                "day_number": t.day_number,
                "default_item_minutes": t.default_item_minutes,
                "state": t.state,
                "planned_start_time": t.planned_start_time.isoformat()
                if t.planned_start_time
                else None,
                "anchor_started_at": t.anchor_started_at.isoformat()
                if t.anchor_started_at
                else None,
                "active_offset_minutes": t.active_offset_minutes,
                "display_order": t.display_order,
                "version": t.version,
                "field_updated_at": dict(t.field_updated_at or {}),
                "created_at": t.created_at.isoformat(),
                "updated_at": t.updated_at.isoformat(),
            }
            for t in track_qs
        ],
        "schedule_blocks": [
            {
                "id": str(b.id),
                "track_id": str(b.track_id),
                "category_id": str(b.category_id) if b.category_id else None,
                "match_id": str(b.match_id) if b.match_id else None,
                "performance_id": str(b.performance_id) if b.performance_id else None,
                "title": b.title,
                "title_hi": b.title_hi,
                "order_index": b.order_index,
                "duration_minutes": b.duration_minutes,
                "state": b.state,
                "actual_started_at": b.actual_started_at.isoformat()
                if b.actual_started_at
                else None,
                "actual_ended_at": b.actual_ended_at.isoformat() if b.actual_ended_at else None,
                "after_break_id": str(b.after_break_id) if b.after_break_id else None,
                "version": b.version,
                "field_updated_at": dict(b.field_updated_at or {}),
                "created_at": b.created_at.isoformat(),
                "updated_at": b.updated_at.isoformat(),
            }
            for b in block_qs
        ],
        "schedule_breaks": [
            {
                "id": str(br.id),
                "festival_id": str(br.festival_id),
                "day_number": br.day_number,
                "title": br.title,
                "title_hi": br.title_hi,
                "planned_duration_minutes": br.planned_duration_minutes,
                "state": br.state,
                "actual_started_at": br.actual_started_at.isoformat()
                if br.actual_started_at
                else None,
                "actual_resumed_at": br.actual_resumed_at.isoformat()
                if br.actual_resumed_at
                else None,
                "display_order": br.display_order,
                "version": br.version,
                "field_updated_at": dict(br.field_updated_at or {}),
                "created_at": br.created_at.isoformat(),
                "updated_at": br.updated_at.isoformat(),
            }
            for br in break_qs
        ],
        "schedule_track_ids": active_schedule_track_ids,
        "schedule_block_ids": active_schedule_block_ids,
        "schedule_break_ids": active_schedule_break_ids,
        "podium_heats": DirectPodiumHeatSerializer(podium_heat_qs, many=True).data,
        "category_podiums": CategoryPodiumPullSerializer(category_podium_items, many=True).data,
    }


@transaction.atomic
def resolve_conflict(
    conflict: SyncConflict,
    reviewer: MemberProfile,
    action: str,
    manual_overrides: dict[str, Any] | None = None,
) -> SyncConflict:
    locked = SyncConflict.objects.select_for_update().get(pk=conflict.pk)
    if locked.resolution_status != SyncConflict.ResolutionStatus.OPEN:
        raise ValidationError("This conflict has already been resolved.")

    handler = get_sync_handler(locked.entity_type)
    instance = handler.get_instance(locked.entity_id)
    now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")

    if action == SyncConflict.ResolutionStatus.ACCEPTED:
        locked.resolution_status = SyncConflict.ResolutionStatus.ACCEPTED
    elif action == SyncConflict.ResolutionStatus.REVERTED:
        if instance is None:
            raise ValidationError("Target entity no longer exists.")
        revert_fields = {
            f: locked.server_snapshot[f]
            for f in locked.conflicting_fields
            if f in locked.server_snapshot
        }
        new_ts = dict(instance.field_updated_at or {})
        for f in revert_fields:
            new_ts[f] = now_iso
        try:
            updated = handler.apply_fields(instance, revert_fields, new_ts)
        except InvalidSyncPayloadError as exc:
            raise ValidationError(str(exc)) from exc
        locked.merged_snapshot = handler.snapshot(updated)
        locked.resolution_status = SyncConflict.ResolutionStatus.REVERTED
    elif action == SyncConflict.ResolutionStatus.MANUALLY_EDITED:
        if instance is None:
            raise ValidationError("Target entity no longer exists.")
        if not manual_overrides or not isinstance(manual_overrides, dict):
            raise ValidationError("manual_overrides is required for MANUALLY_EDITED resolution.")
        try:
            new_ts = dict(instance.field_updated_at or {})
            for f in manual_overrides:
                new_ts[f] = now_iso
            updated = handler.apply_fields(instance, manual_overrides, new_ts)
        except InvalidSyncPayloadError as exc:
            raise ValidationError(str(exc)) from exc
        locked.merged_snapshot = handler.snapshot(updated)
        locked.resolution_status = SyncConflict.ResolutionStatus.MANUALLY_EDITED
    else:
        raise ValidationError("Invalid conflict resolution action.")

    locked.reviewed_by = reviewer
    locked.reviewed_at = timezone.now()
    locked.save()
    return locked
