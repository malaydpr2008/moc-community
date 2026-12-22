"""Spec 032 (FR-030): the day schedule on paper. Names, places and times only."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from django.conf import settings

from events.models import EventCategory, Festival, Match
from events.services.schedule import project_festival_schedule


def _row(**values: Any) -> dict[str, Any]:
    return {
        "kind": "SESSION",
        "starts_at": None,
        "ends_at": None,
        "place": "",
        "place_hi": "",
        "title": "",
        "title_hi": "",
        "module_name": "",
        "module_name_hi": "",
        "group_name": "",
        "group_name_hi": "",
        "round_label": "",
        "round_label_hi": "",
        "match_number": None,
        "side_a": "",
        "side_a_hi": "",
        "side_b": "",
        "side_b_hi": "",
        **values,
    }


def _track_start(festival: Festival, track: dict[str, Any]) -> datetime | None:
    if track["anchor_started_at"] is not None:
        return track["anchor_started_at"]
    if track["planned_start_time"] is None or festival.start_date is None:
        return None
    day = festival.start_date + timedelta(days=track["day_number"] - 1)
    return datetime.combine(
        day, track["planned_start_time"], tzinfo=ZoneInfo(settings.COMMUNITY_TIME_ZONE)
    )


def paper_schedule(
    festival: Festival,
    *,
    module_ids: Collection[UUID],
    category_ids: Collection[UUID] = (),
    whole_event: bool = False,
) -> list[dict[str, Any]]:
    """Every match and stage session of these games. ``whole_event`` adds the timetable lines
    that belong to no game. A match keeps the number it has on its draw and score sheets."""
    from events.services.paperwork import _match_side_fields

    groups_qs = EventCategory.objects.filter(module_id__in=module_ids).select_related("module")
    if category_ids:
        groups_qs = groups_qs.filter(id__in=category_ids)
    groups = {c.id: c for c in groups_qs}

    tracks = project_festival_schedule(festival)["tracks"]
    planned: dict[UUID, tuple[dict[str, Any], dict[str, Any]]] = {
        block["match_id"]: (track, block)
        for track in tracks
        for block in track["blocks"]
        if block["match_id"] is not None
    }

    rows: list[dict[str, Any]] = []
    numbers: dict[UUID, int] = defaultdict(int)
    matches = (
        Match.objects.filter(category_id__in=groups)
        .select_related(
            "side_a_registration__member",
            "side_a_registration__team",
            "side_b_registration__member",
            "side_b_registration__team",
        )
        .prefetch_related(
            "side_a_registration__team__members__member",
            "side_b_registration__team__members__member",
        )
        .order_by("round_number", "bracket_position", "created_at")
    )
    for match in matches:
        numbers[match.category_id] += 1
        if (match.score_payload or {}).get("bye"):
            continue
        group = groups[match.category_id]
        track, block = planned.get(match.id, (None, None))
        side_a = _match_side_fields(match.side_a_registration, match.side_a_label)
        side_b = _match_side_fields(match.side_b_registration, match.side_b_label)
        rows.append(
            _row(
                kind="MATCH",
                starts_at=match.scheduled_at or (block["projected_start_at"] if block else None),
                place=match.court_or_table or (track["title"] if track else ""),
                place_hi="" if match.court_or_table else (track["title_hi"] if track else ""),
                module_name=group.module.name,
                module_name_hi=group.module.name_hi or "",
                group_name=group.name,
                group_name_hi=group.name_hi or "",
                round_label=match.round_label or "",
                round_label_hi=match.round_label_hi or "",
                match_number=numbers[match.category_id],
                side_a=side_a["name"],
                side_a_hi=side_a["name_hi"],
                side_b=side_b["name"],
                side_b_hi=side_b["name_hi"],
            )
        )

    with_session: set[UUID] = set()
    for group in groups.values():
        if group.calling_session_starts_at is None:
            continue
        with_session.add(group.module_id)
        rows.append(
            _row(
                starts_at=group.calling_session_starts_at,
                place=group.calling_stage_label or "",
                place_hi=group.calling_stage_label_hi or "",
                module_name=group.module.name,
                module_name_hi=group.module.name_hi or "",
                group_name=group.name,
                group_name_hi=group.name_hi or "",
            )
        )

    allowed = set(module_ids)
    for track in tracks:
        module_id = track["activity_module_id"]
        if module_id is None:
            if not whole_event:
                continue
        elif module_id not in allowed or category_ids:
            continue
        others = [b for b in track["blocks"] if b["match_id"] is None]
        for block in others:
            if block["performance_id"] is not None:
                continue
            if block["category_id"] is not None and block["category_id"] not in groups:
                continue
            rows.append(
                _row(
                    starts_at=block["projected_start_at"],
                    ends_at=block["projected_end_at"],
                    place=track["title"],
                    place_hi=track["title_hi"],
                    title=block["title"],
                    title_hi=block["title_hi"],
                )
            )
        # A stage list is one line here; its order is on the stage calling sheet.
        on_stage = [b for b in others if b["performance_id"] is not None]
        if (on_stage or not track["blocks"]) and module_id not in with_session:
            rows.append(
                _row(
                    starts_at=on_stage[0]["projected_start_at"]
                    if on_stage
                    else _track_start(festival, track),
                    ends_at=on_stage[-1]["projected_end_at"] if on_stage else None,
                    title=track["title"],
                    title_hi=track["title_hi"],
                )
            )
    return rows
