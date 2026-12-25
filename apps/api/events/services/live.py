"""The event's live feed (spec 019 US1): what is on now, what comes next, what just finished.

Public data only (constitution II): names, photos, results. A short version string lets a phone that
polls every 15 seconds get a tiny "unchanged" reply when nothing moved.
"""

from __future__ import annotations

import hashlib
from datetime import timedelta
from typing import Any

from django.db.models import Count, Max, Q
from django.utils import timezone

from core.kept import kept
from events.models import (
    ActivityModule,
    EventCategory,
    EventNotice,
    EventRegistration,
    Festival,
    Match,
    PerformanceEntry,
)
from events.services.current import phase_of, today
from events.services.event_days import day_of
from events.services.innings import slim_score
from events.services.names import entry_name
from events.services.rally import live_scored

STALE_AFTER = timedelta(minutes=20)
LIST_SIZE = 8
WINNERS_SIZE = 3  # As many as the front page shows. Every phone loads the list after each point.
NOTICES_SIZE = 20
CACHE_SECONDS = 5
DONE = [Match.Status.COMPLETED, Match.Status.WALKOVER]

_MATCH_RELATED = (
    "category__module",
    "side_a_registration__member",
    "side_a_registration__team",
    "side_b_registration__member",
    "side_b_registration__team",
)


def _avatar(reg: EventRegistration | None) -> str | None:
    if reg is None or reg.member is None or not reg.member.avatar:
        return None
    return reg.member.avatar.url


def _names(category: Any) -> dict[str, str]:
    module = category.module
    return {
        "module_name": module.name,
        "module_name_hi": module.name_hi,
        "module_slug": module.slug,
        "category_id": str(category.id),
        "category_name": category.name,
        "category_name_hi": category.name_hi,
        "category_format": category.format,
        "template_type": module.template_type,
    }


def match_item(match: Match, now: Any) -> dict[str, Any]:
    payload = match.score_payload or {}
    scheduled = match.scheduled_at
    return {
        "kind": "match",
        "id": str(match.id),
        **_names(match.category),
        "round_label": match.round_label,
        "round_label_hi": match.round_label_hi,
        "place": match.court_or_table,
        "scheduled_at": scheduled.isoformat() if scheduled else None,
        "status": match.status,
        "delayed": False,  # ADR 0020: a match stays "Upcoming" until a person starts it.
        "stale": bool(
            match.status == Match.Status.IN_PROGRESS and now - match.updated_at >= STALE_AFTER
        ),
        "side_a_name": match.side_a_name,
        "side_a_name_hi": entry_name(match.side_a_registration)[1],
        "side_b_name": match.side_b_name,
        "side_b_name_hi": entry_name(match.side_b_registration)[1],
        "side_a_registration_id": (
            str(match.side_a_registration_id) if match.side_a_registration_id else None
        ),
        "side_b_registration_id": (
            str(match.side_b_registration_id) if match.side_b_registration_id else None
        ),
        "side_a_avatar_url": _avatar(match.side_a_registration),
        "side_b_avatar_url": _avatar(match.side_b_registration),
        "score_summary": str(payload.get("summary") or ""),
        "score_payload": slim_score(payload),
        "winner_side": match.winner_side,
        "is_draw": match.is_draw,
        "performer_name": "",
        "performer_name_hi": "",
        "title_or_topic": "",
        "order_number": None,
        "final_rank": None,
        "updated_at": match.updated_at.isoformat(),
    }


def performance_item(entry: PerformanceEntry) -> dict[str, Any]:
    published = entry.category.winners_published
    return {
        "kind": "performance",
        "id": str(entry.id),
        **_names(entry.category),
        "round_label": "",
        "round_label_hi": "",
        "place": "",
        "scheduled_at": None,
        "status": entry.status,
        "delayed": False,
        "stale": False,
        "side_a_name": "",
        "side_a_name_hi": "",
        "side_b_name": "",
        "side_b_name_hi": "",
        "side_a_registration_id": str(entry.registration_id) if entry.registration_id else None,
        "side_b_registration_id": None,
        "side_a_avatar_url": _avatar(entry.registration) if entry.registration_id else None,
        "side_b_avatar_url": None,
        "score_summary": "",
        "score_payload": {},
        "winner_side": "",
        "is_draw": False,
        "performer_name": entry.performer_name if entry.registration_id else "",
        "performer_name_hi": entry_name(entry.registration)[1] if entry.registration_id else "",
        "title_or_topic": entry.title_or_topic,
        "order_number": entry.order_number,
        # From before spec 062: only when the winners were posted.
        "final_rank": entry.final_rank if published else None,
        "updated_at": entry.updated_at.isoformat(),
    }


def programme_item(group: EventCategory) -> dict[str, Any]:
    """A programme that runs and has nobody on stage: a break, or everybody works at once, as in
    drawing. Visitors read that it is going on (spec 062)."""
    empty = PerformanceEntry(id=group.pk, category=group, status=PerformanceEntry.Status.PERFORMING)
    empty.updated_at = group.updated_at
    return performance_item(empty)


def notice_item(notice: EventNotice) -> dict[str, Any]:
    module = notice.module
    return {
        "id": str(notice.id),
        "circular_number": notice.circular_number,
        "title": notice.title,
        "title_hi": notice.title_hi,
        "text": notice.text,
        "text_hi": notice.text_hi,
        "important": notice.important,
        "module_slug": module.slug if module else None,
        "module_name": module.name if module else "",
        "module_name_hi": module.name_hi if module else "",
        "created_at": notice.created_at.isoformat(),
        "edited_at": notice.edited_at.isoformat() if notice.edited_at else None,
    }


def feed_version(festival: Festival) -> str:
    """Changes whenever a match, performance or notice of the event changes, or the day turns."""
    parts = [today().isoformat(), festival.updated_at.isoformat()]
    for queryset in (
        Match.objects.filter(category__module__festival=festival),
        PerformanceEntry.objects.filter(category__module__festival=festival),
        EventCategory.objects.filter(module__festival=festival),
        EventNotice.objects.filter(festival=festival),
    ):
        agg = queryset.aggregate(last=Max("updated_at"), n=Count("id"))
        parts.append(f"{agg['last'].isoformat() if agg['last'] else '-'}:{agg['n']}")
    # Delayed and stale flags depend on the clock: refresh them at least once a minute.
    parts.append(timezone.now().strftime("%Y%m%d%H%M"))
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]


def build_feed(festival: Festival) -> dict[str, Any]:
    now = timezone.now()
    matches = (
        Match.objects.filter(category__module__festival=festival)
        .exclude(score_payload__has_key="bye")
        .select_related(*_MATCH_RELATED)
    )

    # Spec 022 FR-007 + Spec 024 T071: Live Scoreboard applies strictly to innings-style games
    # whose activity module is currently LIVE (casual bucket stays exempt). Spec 032: and to games
    # in sets that are scored point by point.
    performances = PerformanceEntry.objects.filter(
        category__module__festival=festival, status=PerformanceEntry.Status.PERFORMING
    ).select_related("category__module", "registration__member", "registration__team")
    named = {p.category_id for p in performances}
    running = [
        group
        for group in EventCategory.objects.filter(
            module__festival=festival, stage_started_at__isnull=False, stage_over_at__isnull=True
        ).select_related("module")
        if group.is_stage and group.pk not in named
    ]
    live = (
        [
            match_item(m, now)
            for m in matches.filter(status=Match.Status.IN_PROGRESS)
            # Spec 046: and to every match started in Control, with or without points.
            .filter(live_scored() | Q(started_at__isnull=False))
            .filter(
                Q(category__module__live_status=ActivityModule.LiveStatus.LIVE)
                | Q(category__module__festival__is_casual_bucket=True)
            )
        ]
        + [performance_item(p) for p in performances]
        + [programme_item(g) for g in running]
    )

    scheduled = list(
        matches.filter(status=Match.Status.SCHEDULED)
        .exclude(side_a_registration__isnull=True, side_a_label="")
        .exclude(side_b_registration__isnull=True, side_b_label="")
    )
    # Timed matches first by time, then the rest by round (spec 019 US1 "Up next").
    scheduled.sort(
        key=lambda m: (
            m.scheduled_at is None,
            m.scheduled_at or now,
            m.round_number,
            m.bracket_position or 0,
        )
    )
    up_next = [match_item(m, now) for m in scheduled[:LIST_SIZE]]

    finished = [
        match_item(m, now)
        for m in matches.filter(status__in=DONE).order_by("-updated_at")[:LIST_SIZE]
    ]

    from events.services.winners import festival_winners

    on = today()
    highlights = [w for w in festival_winners(festival, None) if day_of(w["decided_at"]) == on]
    highlights = sorted(highlights, key=lambda w: w["decided_at"], reverse=True)[:WINNERS_SIZE]
    for w in highlights:
        w["decided_at"] = w["decided_at"].isoformat()

    notices = [
        notice_item(n)
        for n in EventNotice.objects.filter(festival=festival, is_removed=False).select_related(
            "module"
        )[:NOTICES_SIZE]
    ]

    return {
        "version": feed_version(festival),
        "unchanged": False,
        "phase": phase_of(festival),
        "generated_at": now.isoformat(),
        "notices": notices,
        "live": live,
        "up_next": up_next,
        "just_finished": finished,
        "highlights": highlights,
    }


def cached_feed(festival: Festival) -> dict[str, Any]:
    key = f"moc_community:live:{festival.id}"
    return kept(key, CACHE_SECONDS, lambda: build_feed(festival))
