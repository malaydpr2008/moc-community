"""Domain services for Cultural & Participation event modules (Slice 04)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from core.history import diff, record
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    JudgeScore,
    PerformanceEntry,
)
from events.services.schedule import mark_linked_blocks_completed
from events.services.templates import compute_judge_total_score

WINNERS_PUBLISHED_LOCK_MESSAGE = "Winners already published — ask Organizer to re-open judging."
_UNSET: Any = object()
ON_STAGE = (EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN)


class CallingQueueError(Exception):
    """Domain error raised for invalid or locked Stage Calling Queue operations."""

    def __init__(self, code: str, detail: str, *, http_status: int = 400) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.http_status = http_status

    def to_payload(self) -> dict[str, Any]:
        return {"code": self.code, "detail": self.detail}


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def calling_queue_live_slots(category: EventCategory) -> tuple[int | None, int | None]:
    """Return (now_on_stage_slot, up_next_slot) for a category."""
    rows = list(
        PerformanceEntry.objects.filter(
            category=category,
            status__in=(PerformanceEntry.Status.PERFORMING, PerformanceEntry.Status.UP_NEXT),
        )
        .order_by("order_number", "created_at")
        .values_list("status", "order_number")
    )
    now_slot = next((slot for st, slot in rows if st == PerformanceEntry.Status.PERFORMING), None)
    up_next_slot = next((slot for st, slot in rows if st == PerformanceEntry.Status.UP_NEXT), None)
    return now_slot, up_next_slot


@transaction.atomic
def bring_entries_to_stage(
    category: EventCategory, *, actor: MemberProfile | None
) -> tuple[int, int, list[PerformanceEntry]]:
    """Fit the stage list to the entries: (added, still waiting, the list).

    Runs when somebody who keeps the order opens the stage page, so nobody has to build the list
    by hand. A locked order never changes: people entered later are only counted.
    """
    group = EventCategory.objects.select_for_update().get(pk=category.pk)
    waiting = (
        EventRegistration.objects.filter(category=group, status__in=ON_STAGE)
        .exclude(performance_entries__category=group)
        .count()
    )
    added = 0
    if not group.calling_queue_locked:
        gone, _ = (
            PerformanceEntry.objects.filter(
                category=group,
                status=PerformanceEntry.Status.SCHEDULED,
                judge_scores__isnull=True,
            )
            .exclude(registration__status__in=ON_STAGE)
            .delete()
        )
        if waiting:
            added, _ = populate_category_lineup(group)
            waiting = 0
        if added or gone:
            record(
                actor,
                "event.stage_list.filled",
                "category",
                group.pk,
                group.display_name,
                {"added": added, "taken_off": gone},
            )
    entries = list(
        PerformanceEntry.objects.filter(category=group)
        .select_related("registration__member", "registration__team")
        .prefetch_related("judge_scores")
        .order_by("order_number", "created_at")
    )
    return added, waiting, entries


@transaction.atomic
def populate_category_lineup(category: EventCategory) -> tuple[int, list[PerformanceEntry]]:
    """Create PerformanceEntry rows for active registrations not yet in the lineup."""
    locked_cat = EventCategory.objects.select_for_update().get(pk=category.pk)
    if locked_cat.calling_queue_locked:
        raise CallingQueueError(
            "calling_queue_locked",
            "Unlock the calling queue before adding or regenerating lineup entries.",
            http_status=409,
        )
    existing_reg_ids = set(
        PerformanceEntry.objects.filter(category=locked_cat).values_list(
            "registration_id", flat=True
        )
    )
    max_order = (
        PerformanceEntry.objects.filter(category=locked_cat).aggregate(m=Max("order_number"))["m"]
        or 0
    )

    active_regs = (
        EventRegistration.objects.filter(
            category=category,
            status__in=ON_STAGE,
        )
        .exclude(id__in=existing_reg_ids)
        .select_related("member", "team")
        .order_by("created_at", "id")
    )

    created: list[PerformanceEntry] = []
    next_order = max_order + 1
    for reg in active_regs:
        entry = PerformanceEntry.objects.create(
            category=category,
            registration=reg,
            title_or_topic=reg.performance_title or "",
            order_number=next_order,
            status=PerformanceEntry.Status.SCHEDULED,
        )
        created.append(entry)
        next_order += 1

    all_entries = list(
        PerformanceEntry.objects.filter(category=category)
        .select_related("registration__member", "registration__team")
        .order_by("order_number", "created_at")
    )
    return len(created), all_entries


def recompute_performance_score(entry: PerformanceEntry) -> Decimal | None:
    """Compute arithmetic mean of submitted JudgeScore.total_score values for an entry."""
    submitted_totals = list(
        JudgeScore.objects.filter(entry=entry, is_submitted=True).values_list(
            "total_score", flat=True
        )
    )
    if not submitted_totals:
        computed = None
    else:
        total_sum = sum(submitted_totals, Decimal("0.00"))
        computed = (total_sum / Decimal(len(submitted_totals))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    if entry.computed_total_score != computed:
        entry.computed_total_score = computed
        entry.save(update_fields=["computed_total_score", "updated_at"])
    return computed


@transaction.atomic
def recompute_module_scores(module: ActivityModule) -> None:
    """Recompute JudgeScore.total_score and PerformanceEntry.computed_total_score in a module."""
    if module.template_type != ActivityModule.TemplateType.JUDGE_RUBRIC:
        return

    scores = JudgeScore.objects.filter(entry__category__module=module).select_related("entry")
    affected_entries: dict[Any, PerformanceEntry] = {}
    for score in scores:
        new_total = compute_judge_total_score(
            template_config=module.template_config,
            criterion_scores=score.criterion_scores,
        )
        if score.total_score != new_total:
            score.total_score = new_total
            score.save(update_fields=["total_score", "updated_at"])
        affected_entries[score.entry_id] = score.entry

    for entry in affected_entries.values():
        recompute_performance_score(entry)


def count_assigned_judges_for_module(module: ActivityModule) -> int:
    """Count distinct members assigned the JUDGE role for this module/festival."""
    return (
        RoleAssignment.objects.filter(role=RoleAssignment.Role.JUDGE)
        .filter(
            Q(scope_festival_id__isnull=True, scope_module_id__isnull=True)
            | Q(scope_festival_id=module.festival_id, scope_module_id__isnull=True)
            | Q(scope_module_id=module.id)
        )
        .values("member_id")
        .distinct()
        .count()
    )


def build_cultural_results_summary(category: EventCategory) -> dict[str, Any]:
    """Build Organizer/Admin cultural tally with per-judge breakdowns, ties & suggested ranks."""
    entries = list(
        PerformanceEntry.objects.filter(category=category)
        .select_related("registration__member", "registration__team")
        .prefetch_related("judge_scores__judge_member")
        .order_by("order_number", "created_at")
    )

    assigned_judges_count = count_assigned_judges_for_module(category.module)

    # Determine score-sorted eligible entries (non-ABSENT with computed_total_score)
    eligible = [
        e
        for e in entries
        if e.status != PerformanceEntry.Status.ABSENT and e.computed_total_score is not None
    ]
    eligible.sort(key=lambda e: (-e.computed_total_score, e.order_number))

    # Count score occurrences for tie detection & compute standard competition ranks (1, 2, 2, 4)
    score_counts: dict[Decimal, int] = {}
    for e in eligible:
        assert e.computed_total_score is not None
        score_counts[e.computed_total_score] = score_counts.get(e.computed_total_score, 0) + 1

    suggested_rank_by_id: dict[Any, int] = {}
    prev_score: Decimal | None = None
    prev_rank = 0
    for idx, e in enumerate(eligible, start=1):
        assert e.computed_total_score is not None
        if prev_score is not None and e.computed_total_score == prev_score:
            rank = prev_rank
        else:
            rank = idx
            prev_score = e.computed_total_score
            prev_rank = rank
        suggested_rank_by_id[e.id] = rank

    rows: list[dict[str, Any]] = []
    for entry in entries:
        j_scores = sorted(
            entry.judge_scores.all(),
            key=lambda s: (s.judge_member.full_name.lower(), str(s.judge_member_id)),
        )
        submitted_count = sum(1 for s in j_scores if s.is_submitted)
        draft_count = sum(1 for s in j_scores if not s.is_submitted)
        is_tied = (
            entry.status != PerformanceEntry.Status.ABSENT
            and entry.computed_total_score is not None
            and score_counts.get(entry.computed_total_score, 0) > 1
        )
        rows.append(
            {
                "performance": entry,
                "submitted_judges_count": submitted_count,
                "draft_judges_count": draft_count,
                "computed_total_score": entry.computed_total_score,
                "suggested_rank": suggested_rank_by_id.get(entry.id),
                "is_tied": is_tied,
                "judge_scores": j_scores,
            }
        )

    # Order organizer tally by suggested rank first (scored), then order_number
    rows.sort(
        key=lambda r: (
            0 if r["suggested_rank"] is not None else 1,
            r["suggested_rank"] or 999999,
            r["performance"].order_number,
        )
    )

    return {
        "category_id": category.id,
        "winners_published": category.winners_published,
        "winners_published_at": category.winners_published_at,
        "assigned_judges_count": assigned_judges_count,
        "entries": rows,
    }


@transaction.atomic
def publish_category_winners(
    category: EventCategory,
    rankings: list[dict[str, Any]],
) -> dict[str, Any]:
    """Persist Organizer-confirmed final ranks/awards and lock judging for the category."""
    entries_by_id = {
        e.id: e for e in PerformanceEntry.objects.select_for_update().filter(category=category)
    }
    now_iso = timezone.now().isoformat()

    for item in rankings:
        entry = entries_by_id.get(item["entry_id"])
        if entry is None:
            continue
        changed = False
        if "final_rank" in item:
            entry.final_rank = item["final_rank"]
            entry.field_updated_at["final_rank"] = now_iso
            changed = True
        if "award_label" in item:
            entry.award_label = (item["award_label"] or "").strip()[:120]
            entry.field_updated_at["award_label"] = now_iso
            changed = True
        if "remarks" in item:
            entry.remarks = (item["remarks"] or "").strip()
            entry.field_updated_at["remarks"] = now_iso
            changed = True
        if changed:
            entry.version += 1
            entry.save()

    category.winners_published = True
    category.winners_published_at = timezone.now()
    category.version += 1
    category.save(
        update_fields=["winners_published", "winners_published_at", "version", "updated_at"]
    )
    return build_cultural_results_summary(category)


@transaction.atomic
def unpublish_category_winners(category: EventCategory) -> EventCategory:
    """Re-open judging for a category while preserving previously entered ranks/awards."""
    category.winners_published = False
    category.version += 1
    category.save(update_fields=["winners_published", "version", "updated_at"])
    return category


@transaction.atomic
def configure_calling_queue(
    category: EventCategory,
    *,
    actor: MemberProfile | None,
    ordered_entry_ids: list[UUID] | None = None,
    calling_queue_locked: bool | None = None,
    calling_session_starts_at: datetime | None = _UNSET,
    calling_slot_duration_minutes: int | None = _UNSET,
    calling_stage_label: str | None = None,
    calling_stage_label_hi: str | None = None,
) -> tuple[EventCategory, list[PerformanceEntry]]:
    """Atomically configure, reorder, lock/unlock a category's Stage Calling Queue."""
    locked_cat = EventCategory.objects.select_for_update().get(pk=category.pk)
    before = {
        "calling_queue_locked": locked_cat.calling_queue_locked,
        "calling_session_starts_at": (
            locked_cat.calling_session_starts_at.isoformat()
            if locked_cat.calling_session_starts_at
            else None
        ),
        "calling_slot_duration_minutes": locked_cat.calling_slot_duration_minutes,
        "calling_stage_label": locked_cat.calling_stage_label,
        "calling_stage_label_hi": locked_cat.calling_stage_label_hi,
    }
    now = timezone.now()
    now_iso = _now_iso()
    stamps = dict(locked_cat.field_updated_at or {})
    update_fields = ["version", "field_updated_at", "updated_at"]

    if calling_slot_duration_minutes is not _UNSET:
        if calling_slot_duration_minutes is not None:
            dur = int(calling_slot_duration_minutes)
            if not (1 <= dur <= 180):
                raise CallingQueueError(
                    "invalid_slot_duration",
                    "calling_slot_duration_minutes must be between 1 and 180.",
                    http_status=400,
                )
            locked_cat.calling_slot_duration_minutes = dur
        else:
            locked_cat.calling_slot_duration_minutes = None
        stamps["calling_slot_duration_minutes"] = now_iso
        update_fields.append("calling_slot_duration_minutes")

    if calling_session_starts_at is not _UNSET:
        locked_cat.calling_session_starts_at = calling_session_starts_at
        stamps["calling_session_starts_at"] = now_iso
        update_fields.append("calling_session_starts_at")

    if calling_stage_label is not None:
        locked_cat.calling_stage_label = str(calling_stage_label).strip()[:120]
        stamps["calling_stage_label"] = now_iso
        update_fields.append("calling_stage_label")

    if calling_stage_label_hi is not None:
        locked_cat.calling_stage_label_hi = str(calling_stage_label_hi).strip()[:120]
        stamps["calling_stage_label_hi"] = now_iso
        update_fields.append("calling_stage_label_hi")

    if calling_queue_locked is not None:
        next_locked = bool(calling_queue_locked)
        if next_locked != locked_cat.calling_queue_locked:
            locked_cat.calling_queue_locked = next_locked
            locked_cat.calling_queue_locked_at = now if next_locked else None
            stamps["calling_queue_locked"] = now_iso
            stamps["calling_queue_locked_at"] = now_iso
            update_fields.extend(["calling_queue_locked", "calling_queue_locked_at"])

    reordered = False
    if ordered_entry_ids is not None:
        entries_by_id = {
            e.id: e
            for e in PerformanceEntry.objects.select_for_update().filter(category=locked_cat)
        }
        seen_ids: set[UUID] = set()
        normalized_order: list[UUID] = []
        for eid in ordered_entry_ids:
            uid = eid if isinstance(eid, UUID) else UUID(str(eid))
            if uid not in entries_by_id:
                raise CallingQueueError(
                    "invalid_performance_id",
                    "Every entry in ordered_entry_ids must belong to this category.",
                    http_status=400,
                )
            if uid not in seen_ids:
                seen_ids.add(uid)
                normalized_order.append(uid)

        # Append any remaining entries not explicitly listed, keeping their relative order.
        remaining = sorted(
            (e for eid, e in entries_by_id.items() if eid not in seen_ids),
            key=lambda e: (e.order_number, e.created_at),
        )
        full_order = [*normalized_order, *(e.id for e in remaining)]

        for slot_number, eid in enumerate(full_order, start=1):
            entry = entries_by_id[eid]
            if entry.order_number != slot_number:
                entry.order_number = slot_number
                entry.version += 1
                entry_stamps = dict(entry.field_updated_at or {})
                entry_stamps["order_number"] = now_iso
                entry.field_updated_at = entry_stamps
                entry.save(
                    update_fields=["order_number", "version", "field_updated_at", "updated_at"]
                )
                reordered = True

    locked_cat.field_updated_at = stamps
    locked_cat.version += 1
    locked_cat.save(update_fields=update_fields)

    after = {
        "calling_queue_locked": locked_cat.calling_queue_locked,
        "calling_session_starts_at": (
            locked_cat.calling_session_starts_at.isoformat()
            if locked_cat.calling_session_starts_at
            else None
        ),
        "calling_slot_duration_minutes": locked_cat.calling_slot_duration_minutes,
        "calling_stage_label": locked_cat.calling_stage_label,
        "calling_stage_label_hi": locked_cat.calling_stage_label_hi,
    }
    if actor is not None:
        changes = diff(before, after)
        if reordered:
            changes["reordered_count"] = len(ordered_entry_ids or [])
        record(
            actor,
            "event.calling_queue.update",
            "category",
            locked_cat.pk,
            locked_cat.display_name,
            changes or {"updated": True},
        )

    entries = list(
        PerformanceEntry.objects.filter(category=locked_cat)
        .select_related("registration__member", "registration__team")
        .prefetch_related("judge_scores")
        .order_by("order_number", "created_at")
    )
    return locked_cat, entries


@transaction.atomic
def update_performance_stage_status(
    entry: PerformanceEntry,
    *,
    status: str,
    auto_complete_current: bool = False,
    actor: MemberProfile | None = None,
) -> tuple[PerformanceEntry, int | None, int | None]:
    """One-tap backstage status transition for a PerformanceEntry."""
    status_val = str(status or "").upper()
    if status_val not in PerformanceEntry.Status.values:
        raise CallingQueueError(
            "invalid_stage_status",
            f"Invalid stage status '{status_val}'.",
            http_status=400,
        )

    locked = (
        PerformanceEntry.objects.select_for_update(of=("self",))
        .select_related("category__module__festival", "registration__member", "registration__team")
        .get(pk=entry.pk)
    )
    now = timezone.now()
    now_iso = _now_iso()

    if status_val == PerformanceEntry.Status.PERFORMING and auto_complete_current:
        others = list(
            PerformanceEntry.objects.select_for_update()
            .filter(category_id=locked.category_id, status=PerformanceEntry.Status.PERFORMING)
            .exclude(pk=locked.pk)
        )
        for other in others:
            other_stamps = dict(other.field_updated_at or {})
            other_stamps["status"] = now_iso
            other.status = PerformanceEntry.Status.COMPLETED
            other.version += 1
            other.field_updated_at = other_stamps
            other.save(update_fields=["status", "version", "field_updated_at", "updated_at"])
            mark_linked_blocks_completed(performance_id=other.id, ended_at=now)

    prev_status = locked.status
    stamps = dict(locked.field_updated_at or {})
    stamps["status"] = now_iso
    locked.status = status_val
    locked.version += 1
    locked.field_updated_at = stamps
    locked.save(update_fields=["status", "version", "field_updated_at", "updated_at"])

    if prev_status != PerformanceEntry.Status.COMPLETED and (
        status_val == PerformanceEntry.Status.COMPLETED
    ):
        mark_linked_blocks_completed(performance_id=locked.id, ended_at=now)

    if actor is not None and prev_status != status_val:
        record(
            actor,
            "event.performance.stage_status",
            "performance_entry",
            locked.pk,
            locked.performer_name,
            {"status": [prev_status, status_val]},
        )

    now_slot, up_next_slot = calling_queue_live_slots(locked.category)
    return locked, now_slot, up_next_slot
