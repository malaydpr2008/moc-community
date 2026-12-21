"""Spec 024: parallel duration-based dynamic event-day schedule & projection."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import MemberProfile
from core.history import record
from events.models import (
    ActivityModule,
    EventCategory,
    Festival,
    Match,
    PerformanceEntry,
    ScheduleBlock,
    ScheduleBreak,
    ScheduleTrack,
)

SCHEDULE_ACTIONS = (
    "start_event",
    "start_track",
    "start_break",
    "resume_break",
    "shift_track",
)


class ScheduleError(Exception):
    """Domain error for invalid schedule operations."""

    def __init__(self, code: str, *, http_status: int = 400, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status
        self.params = params

    def to_payload(self) -> dict[str, Any]:
        return {"code": self.code, "detail": self.code, **self.params}


def _now_iso(dt: datetime | None = None) -> str:
    value = dt or datetime.now(UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _planned_start_utc(festival: Festival, track: ScheduleTrack) -> datetime | None:
    if track.planned_start_time is None or festival.start_date is None:
        return None
    tz = ZoneInfo(settings.COMMUNITY_TIME_ZONE)
    day_date = festival.start_date + timedelta(days=max(track.day_number - 1, 0))
    return datetime.combine(day_date, track.planned_start_time, tzinfo=tz).astimezone(UTC)


def _derive_block_titles(block: ScheduleBlock) -> tuple[str, str]:
    if block.title or block.title_hi:
        return block.title, block.title_hi
    if block.match_id and block.match is not None:
        m = block.match
        en = f"{m.round_label}: {m.side_a_name} vs {m.side_b_name}"
        hi = f"{m.round_label_hi}: {m.side_a_name} vs {m.side_b_name}" if m.round_label_hi else ""
        return en, hi
    if block.performance_id and block.performance is not None:
        p = block.performance
        label = f"#{p.order_number} {p.performer_name}"
        return label, ""
    if block.category_id and block.category is not None:
        return block.category.name or block.category.name_hi, block.category.name_hi
    return "", ""


def _serialize_break(brk: ScheduleBreak) -> dict[str, Any]:
    return {
        "id": brk.id,
        "festival_id": brk.festival_id,
        "day_number": brk.day_number,
        "title": brk.title,
        "title_hi": brk.title_hi,
        "planned_duration_minutes": brk.planned_duration_minutes,
        "state": brk.state,
        "actual_started_at": brk.actual_started_at,
        "actual_resumed_at": brk.actual_resumed_at,
        "display_order": brk.display_order,
        "version": brk.version,
    }


def _apply_break_to_cursor(
    cursor: datetime | None,
    brk: ScheduleBreak,
    server_now: datetime,
) -> datetime | None:
    if brk.state == ScheduleBreak.State.ACTIVE:
        started = brk.actual_started_at or server_now
        break_end = max(server_now, started + timedelta(minutes=brk.planned_duration_minutes))
        return break_end if cursor is None or cursor < break_end else cursor
    if brk.state == ScheduleBreak.State.RESUMED and brk.actual_resumed_at is not None:
        resumed = brk.actual_resumed_at
        return resumed if cursor is None or cursor < resumed else cursor
    if cursor is not None and brk.state == ScheduleBreak.State.PLANNED:
        return cursor + timedelta(minutes=brk.planned_duration_minutes)
    return cursor


def project_festival_schedule(
    festival: Festival,
    *,
    day_number: int | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Compute projected start/end times across parallel tracks with zero DB writes."""
    server_now = (now or timezone.now()).astimezone(UTC)

    breaks_qs = ScheduleBreak.objects.filter(festival=festival)
    tracks_qs = ScheduleTrack.objects.filter(festival=festival)
    if day_number is not None:
        breaks_qs = breaks_qs.filter(day_number=day_number)
        tracks_qs = tracks_qs.filter(day_number=day_number)

    breaks = list(breaks_qs.order_by("day_number", "display_order", "created_at"))
    tracks = list(
        tracks_qs.select_related("activity_module")
        .prefetch_related(
            "blocks__category",
            "blocks__match__side_a_registration__member",
            "blocks__match__side_a_registration__team",
            "blocks__match__side_b_registration__member",
            "blocks__match__side_b_registration__team",
            "blocks__performance__registration__member",
            "blocks__performance__registration__team",
            "blocks__after_break",
        )
        .order_by("day_number", "display_order", "created_at")
    )

    active_break_by_day: dict[int, ScheduleBreak] = {}
    resumed_break_by_day: dict[int, ScheduleBreak] = {}
    for brk in breaks:
        if brk.state == ScheduleBreak.State.ACTIVE and brk.day_number not in active_break_by_day:
            active_break_by_day[brk.day_number] = brk
        if brk.state == ScheduleBreak.State.RESUMED and brk.actual_resumed_at is not None:
            prev = resumed_break_by_day.get(brk.day_number)
            if prev is None or (
                prev.actual_resumed_at is not None
                and brk.actual_resumed_at > prev.actual_resumed_at
            ):
                resumed_break_by_day[brk.day_number] = brk

    active_break = next(
        (_serialize_break(b) for b in breaks if b.state == ScheduleBreak.State.ACTIVE),
        None,
    )

    projected_tracks: list[dict[str, Any]] = []
    for track in tracks:
        blocks = sorted(track.blocks.all(), key=lambda b: (b.order_index, b.created_at))
        has_explicit_break_tag = any(b.after_break_id is not None for b in blocks)
        day_active_break = active_break_by_day.get(track.day_number)
        day_resumed_break = resumed_break_by_day.get(track.day_number)

        cursor: datetime | None = (
            track.anchor_started_at.astimezone(UTC)
            if track.anchor_started_at is not None
            else _planned_start_utc(festival, track)
        )
        offset = timedelta(minutes=track.active_offset_minutes or 0)
        offset_applied = False
        applied_breaks: set[UUID] = set()
        day_break_applied = False

        projected_blocks: list[dict[str, Any]] = []
        for block in blocks:
            duration = timedelta(minutes=block.duration_minutes or track.default_item_minutes or 15)
            title, title_hi = _derive_block_titles(block)
            proj_start: datetime | None = None
            proj_end: datetime | None = None

            if block.state == ScheduleBlock.State.SKIPPED:
                proj_start = block.actual_started_at
                proj_end = block.actual_ended_at
            elif block.state == ScheduleBlock.State.COMPLETED:
                proj_start = block.actual_started_at or cursor
                if block.actual_ended_at is not None:
                    proj_end = block.actual_ended_at
                    cursor = block.actual_ended_at.astimezone(UTC)
                elif proj_start is not None:
                    proj_end = proj_start + duration
                    cursor = proj_end.astimezone(UTC)
            else:
                if block.after_break_id is not None and block.after_break_id not in applied_breaks:
                    if block.after_break is not None:
                        cursor = _apply_break_to_cursor(cursor, block.after_break, server_now)
                    applied_breaks.add(block.after_break_id)

                if block.state == ScheduleBlock.State.IN_PROGRESS:
                    if block.actual_started_at is not None:
                        proj_start = block.actual_started_at.astimezone(UTC)
                    elif cursor is not None:
                        if not offset_applied:
                            cursor = cursor + offset
                            offset_applied = True
                        proj_start = cursor
                    if proj_start is not None:
                        proj_end = proj_start + duration
                        cursor = proj_end
                else:
                    if cursor is not None and not has_explicit_break_tag and not day_break_applied:
                        if day_active_break is not None:
                            cursor = _apply_break_to_cursor(cursor, day_active_break, server_now)
                            day_break_applied = True
                        elif day_resumed_break is not None:
                            cursor = _apply_break_to_cursor(cursor, day_resumed_break, server_now)
                            day_break_applied = True
                    if cursor is not None:
                        if not offset_applied:
                            cursor = cursor + offset
                            offset_applied = True
                        proj_start = cursor
                        proj_end = cursor + duration
                        cursor = proj_end

            projected_blocks.append(
                {
                    "id": block.id,
                    "track_id": track.id,
                    "category_id": block.category_id,
                    "match_id": block.match_id,
                    "performance_id": block.performance_id,
                    "order_index": block.order_index,
                    "title": title,
                    "title_hi": title_hi,
                    "duration_minutes": block.duration_minutes,
                    "state": block.state,
                    "actual_started_at": block.actual_started_at,
                    "actual_ended_at": block.actual_ended_at,
                    "projected_start_at": proj_start,
                    "projected_end_at": proj_end,
                    "after_break_id": block.after_break_id,
                    "version": block.version,
                }
            )

        projected_tracks.append(
            {
                "id": track.id,
                "festival_id": track.festival_id,
                "activity_module_id": track.activity_module_id,
                "activity_live_status": (
                    track.activity_module.live_status if track.activity_module is not None else None
                ),
                "title": track.title,
                "title_hi": track.title_hi,
                "day_number": track.day_number,
                "default_item_minutes": track.default_item_minutes,
                "state": track.state,
                "planned_start_time": track.planned_start_time,
                "anchor_started_at": track.anchor_started_at,
                "active_offset_minutes": track.active_offset_minutes,
                "display_order": track.display_order,
                "version": track.version,
                "blocks": projected_blocks,
            }
        )

    return {
        "festival": {
            "id": festival.id,
            "slug": festival.slug,
            "title": festival.title,
            "title_hi": festival.title_hi,
            "status": festival.status,
        },
        "server_now": server_now,
        "active_break": active_break,
        "breaks": [_serialize_break(b) for b in breaks],
        "tracks": projected_tracks,
    }


def _populate_track_blocks(
    track: ScheduleTrack,
    module: ActivityModule,
    default_minutes: int,
    now_iso: str,
) -> int:
    matches = list(
        Match.objects.filter(category__module=module)
        .exclude(status=Match.Status.CANCELLED)
        .exclude(score_payload__has_key="bye")
        .select_related(
            "category",
            "side_a_registration__member",
            "side_a_registration__team",
            "side_b_registration__member",
            "side_b_registration__team",
        )
        .order_by("round_number", "bracket_position", "created_at")
    )
    created = 0
    if matches:
        for idx, match in enumerate(matches):
            title = f"{match.round_label}: {match.side_a_name} vs {match.side_b_name}"[:160]
            title_hi = (
                f"{match.round_label_hi}: {match.side_a_name} vs {match.side_b_name}"[:160]
                if match.round_label_hi
                else ""
            )
            block_state = (
                ScheduleBlock.State.COMPLETED
                if match.status in (Match.Status.COMPLETED, Match.Status.WALKOVER)
                else (
                    ScheduleBlock.State.IN_PROGRESS
                    if match.status == Match.Status.IN_PROGRESS
                    else ScheduleBlock.State.QUEUED
                )
            )
            ScheduleBlock.objects.create(
                track=track,
                category=match.category,
                match=match,
                title=title,
                title_hi=title_hi,
                order_index=idx,
                duration_minutes=default_minutes,
                state=block_state,
                version=1,
                field_updated_at={"state": now_iso, "duration_minutes": now_iso},
            )
            created += 1
        return created

    performances = list(
        PerformanceEntry.objects.filter(category__module=module)
        .select_related("category", "registration__member", "registration__team")
        .order_by("category__created_at", "order_number", "created_at")
    )
    if performances:
        for idx, perf in enumerate(performances):
            title = f"#{perf.order_number} {perf.performer_name}"[:160]
            block_state = (
                ScheduleBlock.State.COMPLETED
                if perf.status == PerformanceEntry.Status.COMPLETED
                else (
                    ScheduleBlock.State.IN_PROGRESS
                    if perf.status == PerformanceEntry.Status.PERFORMING
                    else ScheduleBlock.State.QUEUED
                )
            )
            ScheduleBlock.objects.create(
                track=track,
                category=perf.category,
                performance=perf,
                title=title,
                order_index=idx,
                duration_minutes=default_minutes,
                state=block_state,
                version=1,
                field_updated_at={"state": now_iso, "duration_minutes": now_iso},
            )
            created += 1
        return created

    categories = list(EventCategory.objects.filter(module=module).order_by("created_at", "name"))
    for idx, cat in enumerate(categories):
        ScheduleBlock.objects.create(
            track=track,
            category=cat,
            title=(cat.name or cat.name_hi)[:160],
            title_hi=(cat.name_hi or "")[:160],
            order_index=idx,
            duration_minutes=default_minutes,
            state=ScheduleBlock.State.QUEUED,
            version=1,
            field_updated_at={"state": now_iso, "duration_minutes": now_iso},
        )
        created += 1
    return created


def bootstrap_schedule(
    festival: Festival,
    *,
    day_number: int = 1,
    default_minutes: int = 15,
    include_lunch: bool = True,
    actor: MemberProfile | None,
) -> dict[str, Any]:
    """Idempotently create 1 track per ActivityModule, queued blocks, and optional Lunch Break."""
    if day_number < 1:
        raise ScheduleError("invalid_day_number", http_status=400)
    if not (1 <= default_minutes <= 360):
        raise ScheduleError("invalid_duration_minutes", http_status=400)

    now_iso = _now_iso()
    created_tracks = 0
    created_blocks = 0
    created_lunch = False

    with transaction.atomic():
        existing_by_module = {
            t.activity_module_id: t
            for t in ScheduleTrack.objects.filter(
                festival=festival,
                day_number=day_number,
                activity_module_id__isnull=False,
            )
        }
        max_order = (
            ScheduleTrack.objects.filter(festival=festival, day_number=day_number)
            .order_by("-display_order")
            .values_list("display_order", flat=True)
            .first()
        )
        next_order = (max_order + 1) if max_order is not None else 0

        modules = list(
            ActivityModule.objects.filter(festival=festival).order_by("display_order", "name")
        )
        for mod in modules:
            track = existing_by_module.get(mod.id)
            if track is None:
                track = ScheduleTrack.objects.create(
                    festival=festival,
                    activity_module=mod,
                    title=(mod.name or mod.name_hi)[:120],
                    title_hi=(mod.name_hi or "")[:120],
                    day_number=day_number,
                    default_item_minutes=default_minutes,
                    state=ScheduleTrack.State.NOT_STARTED,
                    display_order=next_order,
                    version=1,
                    field_updated_at={"title": now_iso, "state": now_iso},
                )
                next_order += 1
                created_tracks += 1
                created_blocks += _populate_track_blocks(track, mod, default_minutes, now_iso)
            elif not track.blocks.exists():
                created_blocks += _populate_track_blocks(track, mod, default_minutes, now_iso)

        if (
            include_lunch
            and not ScheduleBreak.objects.filter(festival=festival, day_number=day_number).exists()
        ):
            ScheduleBreak.objects.create(
                festival=festival,
                day_number=day_number,
                title="Lunch Break",
                title_hi="भोजन अवकाश",
                planned_duration_minutes=60,
                state=ScheduleBreak.State.PLANNED,
                display_order=0,
                version=1,
                field_updated_at={"state": now_iso},
            )
            created_lunch = True

        if created_tracks or created_blocks or created_lunch:
            record(
                actor,
                "schedule.bootstrapped",
                "festival",
                festival.pk,
                festival.display_title,
                {
                    "day_number": day_number,
                    "created_tracks": created_tracks,
                    "created_blocks": created_blocks,
                    "created_lunch": created_lunch,
                },
            )

    return project_festival_schedule(festival)


def sync_tracks_for_break_transition(
    break_obj: ScheduleBreak,
    *,
    prev_state: str | None = None,
    now_iso: str | None = None,
    actor: MemberProfile | None = None,  # noqa: ARG001
) -> int:
    """Pause RUNNING tracks on break ACTIVE; resume PAUSED_BREAK tracks on RESUMED."""
    if prev_state == break_obj.state:
        return 0
    if break_obj.state == ScheduleBreak.State.ACTIVE:
        from_state = ScheduleTrack.State.RUNNING
        to_state = ScheduleTrack.State.PAUSED_BREAK
    elif break_obj.state == ScheduleBreak.State.RESUMED:
        from_state = ScheduleTrack.State.PAUSED_BREAK
        to_state = ScheduleTrack.State.RUNNING
    else:
        return 0

    stamp = now_iso or _now_iso()
    with transaction.atomic():
        tracks = list(
            ScheduleTrack.objects.select_for_update().filter(
                festival_id=break_obj.festival_id,
                day_number=break_obj.day_number,
                state=from_state,
            )
        )
        for track in tracks:
            t_stamps = dict(track.field_updated_at or {})
            track.state = to_state
            t_stamps["state"] = stamp
            track.field_updated_at = t_stamps
            track.version += 1
            track.save(update_fields=["state", "field_updated_at", "version", "updated_at"])
        return len(tracks)


def apply_schedule_action(
    festival: Festival,
    action: str,
    *,
    actor: MemberProfile | None,
    day_number: int = 1,
    track_id: Any = None,
    break_id: Any = None,
    delta_minutes: int = 0,
    at: datetime | None = None,
) -> dict[str, Any]:
    """Apply a live dynamic event-day action and return the projected schedule."""
    if action not in SCHEDULE_ACTIONS:
        raise ScheduleError("invalid_schedule_action", http_status=400, action=action)

    now = (at or timezone.now()).astimezone(UTC)
    now_iso = _now_iso(now)

    with transaction.atomic():
        if action == "start_event":
            tracks = list(
                ScheduleTrack.objects.select_for_update().filter(
                    festival=festival,
                    day_number=day_number,
                    state=ScheduleTrack.State.NOT_STARTED,
                )
            )
            for track in tracks:
                stamps = dict(track.field_updated_at or {})
                track.anchor_started_at = now
                track.state = ScheduleTrack.State.RUNNING
                stamps["anchor_started_at"] = now_iso
                stamps["state"] = now_iso
                track.field_updated_at = stamps
                track.version += 1
                track.save(
                    update_fields=[
                        "anchor_started_at",
                        "state",
                        "field_updated_at",
                        "version",
                        "updated_at",
                    ]
                )
            details: dict[str, Any] = {
                "action": action,
                "day_number": day_number,
                "started_tracks": len(tracks),
            }

        elif action == "start_track":
            if not track_id:
                raise ScheduleError("track_id_required", http_status=400)
            track = (
                ScheduleTrack.objects.select_for_update()
                .filter(pk=track_id, festival=festival)
                .first()
            )
            if track is None:
                raise ScheduleError("track_not_found", http_status=404)
            stamps = dict(track.field_updated_at or {})
            track.anchor_started_at = now
            track.state = ScheduleTrack.State.RUNNING
            stamps["anchor_started_at"] = now_iso
            stamps["state"] = now_iso
            track.field_updated_at = stamps
            track.version += 1
            track.save(
                update_fields=[
                    "anchor_started_at",
                    "state",
                    "field_updated_at",
                    "version",
                    "updated_at",
                ]
            )
            details = {"action": action, "track_id": str(track.id)}

        elif action == "start_break":
            if not break_id:
                raise ScheduleError("break_id_required", http_status=400)
            brk = (
                ScheduleBreak.objects.select_for_update()
                .filter(pk=break_id, festival=festival)
                .first()
            )
            if brk is None:
                raise ScheduleError("break_not_found", http_status=404)
            stamps = dict(brk.field_updated_at or {})
            brk.state = ScheduleBreak.State.ACTIVE
            brk.actual_started_at = now
            stamps["state"] = now_iso
            stamps["actual_started_at"] = now_iso
            brk.field_updated_at = stamps
            brk.version += 1
            brk.save(
                update_fields=[
                    "state",
                    "actual_started_at",
                    "field_updated_at",
                    "version",
                    "updated_at",
                ]
            )
            paused_count = sync_tracks_for_break_transition(
                brk, prev_state=None, now_iso=now_iso, actor=actor
            )
            details = {
                "action": action,
                "break_id": str(brk.id),
                "paused_tracks": paused_count,
            }

        elif action == "resume_break":
            if not break_id:
                raise ScheduleError("break_id_required", http_status=400)
            brk = (
                ScheduleBreak.objects.select_for_update()
                .filter(pk=break_id, festival=festival)
                .first()
            )
            if brk is None:
                raise ScheduleError("break_not_found", http_status=404)
            stamps = dict(brk.field_updated_at or {})
            brk.state = ScheduleBreak.State.RESUMED
            brk.actual_resumed_at = now
            stamps["state"] = now_iso
            stamps["actual_resumed_at"] = now_iso
            brk.field_updated_at = stamps
            brk.version += 1
            brk.save(
                update_fields=[
                    "state",
                    "actual_resumed_at",
                    "field_updated_at",
                    "version",
                    "updated_at",
                ]
            )
            resumed_count = sync_tracks_for_break_transition(
                brk, prev_state=None, now_iso=now_iso, actor=actor
            )
            details = {
                "action": action,
                "break_id": str(brk.id),
                "resumed_tracks": resumed_count,
            }

        else:  # shift_track
            if not track_id:
                raise ScheduleError("track_id_required", http_status=400)
            track = (
                ScheduleTrack.objects.select_for_update()
                .filter(pk=track_id, festival=festival)
                .first()
            )
            if track is None:
                raise ScheduleError("track_not_found", http_status=404)
            new_offset = max(-360, min(360, int(track.active_offset_minutes or 0) + delta_minutes))
            stamps = dict(track.field_updated_at or {})
            track.active_offset_minutes = new_offset
            stamps["active_offset_minutes"] = now_iso
            track.field_updated_at = stamps
            track.version += 1
            track.save(
                update_fields=[
                    "active_offset_minutes",
                    "field_updated_at",
                    "version",
                    "updated_at",
                ]
            )
            details = {
                "action": action,
                "track_id": str(track.id),
                "delta_minutes": delta_minutes,
                "active_offset_minutes": new_offset,
            }

        record(actor, "schedule.action", "festival", festival.pk, festival.display_title, details)

    return project_festival_schedule(festival, now=now)


def mark_linked_blocks_completed(
    *,
    match_id: Any = None,
    performance_id: Any = None,
    ended_at: datetime | None = None,
) -> int:
    """Mark schedule blocks tied to a completed match/performance as COMPLETED."""
    if not match_id and not performance_id:
        return 0
    when = (ended_at or timezone.now()).astimezone(UTC)
    when_iso = _now_iso(when)
    q = Q()
    if match_id:
        q |= Q(match_id=match_id)
    if performance_id:
        q |= Q(performance_id=performance_id)

    with transaction.atomic():
        blocks = list(
            ScheduleBlock.objects.select_for_update()
            .filter(q)
            .exclude(state__in=(ScheduleBlock.State.COMPLETED, ScheduleBlock.State.SKIPPED))
        )
        if not blocks:
            return 0

        touched_track_ids: set[UUID] = set()
        for block in blocks:
            stamps = dict(block.field_updated_at or {})
            block.state = ScheduleBlock.State.COMPLETED
            block.actual_ended_at = when
            stamps["state"] = when_iso
            stamps["actual_ended_at"] = when_iso
            block.field_updated_at = stamps
            block.version += 1
            block.save(
                update_fields=[
                    "state",
                    "actual_ended_at",
                    "field_updated_at",
                    "version",
                    "updated_at",
                ]
            )
            touched_track_ids.add(block.track_id)

        for track in (
            ScheduleTrack.objects.select_for_update()
            .filter(pk__in=touched_track_ids)
            .exclude(active_offset_minutes=0)
        ):
            t_stamps = dict(track.field_updated_at or {})
            track.active_offset_minutes = 0
            t_stamps["active_offset_minutes"] = when_iso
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

        return len(blocks)
