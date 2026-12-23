"""Spec 011 Part D: the New event helper (activities and groups from the library) and the
event dashboard (the jobs in order)."""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.db.models import Count, Q

from accounts.models import MemberProfile, RoleAssignment
from events.models import (
    ActivityModule,
    ActivityType,
    Division,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    PerformanceEntry,
)
from events.services.caps import is_fun_module
from events.services.event_history import last_changes
from events.services.library import module_values
from events.services.winners import category_podium

ACTIVE = (EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN)
DRAWN_FORMATS = (
    EventCategory.Format.KNOCKOUT,
    EventCategory.Format.ROUND_ROBIN,
    EventCategory.Format.GROUPS_KNOCKOUT,
)
STAGE_STYLES = (
    ActivityModule.TemplateType.JUDGE_RUBRIC,
    ActivityModule.TemplateType.PARTICIPATION,
)


def _group_is_empty(category: EventCategory) -> bool:
    return not (
        category.registrations.exists()
        or category.matches.exists()
        or category.performances.exists()
    )


def _module_is_empty(module: ActivityModule) -> bool:
    return all(_group_is_empty(c) for c in module.categories.all())


def set_activities(festival: Festival, activity_ids: list[Any]) -> dict[str, Any]:
    """Make the event's library activities the ticked ones. Unticked activities go only when
    nothing is in them yet (no entries, matches or performances); the others are kept."""
    wanted = list(ActivityType.objects.filter(pk__in=activity_ids))
    wanted_ids = {a.pk for a in wanted}
    have = {m.activity_type_id: m for m in festival.modules.filter(activity_type__isnull=False)}
    added, removed, kept = 0, 0, []
    with transaction.atomic():
        for activity in wanted:
            if activity.pk in have:
                continue
            values = module_values(activity)
            module = ActivityModule.objects.create(
                festival=festival,
                activity_type=activity,
                display_order=activity.display_order,
                **values,
            )
            ensure_fun_group(module)
            added += 1
        for activity_id, module in have.items():
            if activity_id in wanted_ids:
                continue
            if _module_is_empty(module):
                module.delete()
                removed += 1
            else:
                kept.append(module.display_name)
    return {"added": added, "removed": removed, "kept": kept}


def _entry_type(module: ActivityModule) -> str:
    kind = module.activity_type.entry_kind if module.activity_type else "SOLO"
    return {
        ActivityType.EntryKind.DOUBLES: EventCategory.EntryType.DOUBLES,
        ActivityType.EntryKind.TEAM: EventCategory.EntryType.TEAM,
    }.get(kind, EventCategory.EntryType.SOLO)


def ensure_fun_group(module: ActivityModule) -> EventCategory | None:
    """Spec 032 FR-011: a fun game starts with one group that is open to everyone."""
    if not is_fun_module(module) or module.categories.exists():
        return None
    return EventCategory.objects.create(
        module=module,
        name="Open to all",
        name_hi="सबके लिए खुला",
        entry_type=_entry_type(module),
        format=EventCategory.Format.DIRECT_PODIUM,
    )


def _format(module: ActivityModule) -> str:
    if is_fun_module(module):
        return EventCategory.Format.DIRECT_PODIUM
    if module.template_type in STAGE_STYLES:
        return EventCategory.Format.MANUAL
    return EventCategory.Format.KNOCKOUT


def set_groups(module: ActivityModule, division_ids: list[Any]) -> dict[str, Any]:
    """Make the activity's library groups the ticked ones (unticked groups go only when empty)."""
    wanted = list(Division.objects.filter(pk__in=division_ids))
    wanted_ids = {d.pk for d in wanted}
    have = {c.division_id: c for c in module.categories.filter(division__isnull=False)}
    added, removed, kept = 0, 0, []
    with transaction.atomic():
        for division in wanted:
            if division.pk in have:
                continue
            EventCategory.objects.create(
                module=module,
                name=division.name,
                name_hi=division.name_hi,
                division=division,
                entry_type=_entry_type(module),
                format=_format(module),
            )
            added += 1
        for division_id, category in have.items():
            if division_id in wanted_ids:
                continue
            if _group_is_empty(category):
                category.delete()
                removed += 1
            else:
                kept.append(category.display_name)
    return {"added": added, "removed": removed, "kept": kept}


def dashboard(festival: Festival) -> dict[str, Any]:
    """The event's jobs in order, each with how far it has got."""
    categories = list(
        EventCategory.objects.filter(module__festival=festival)
        .select_related("module")
        .annotate(
            entries=Count(
                "registrations", filter=Q(registrations__status__in=ACTIVE), distinct=True
            ),
            match_count=Count("matches", distinct=True),
            performance_count=Count("performances", distinct=True),
        )
        .order_by("module__display_order", "module__name", "created_at")
    )
    matches = Match.objects.filter(category__module__festival=festival).exclude(
        score_payload__has_key="bye"
    )
    done = matches.filter(status__in=[Match.Status.COMPLETED, Match.Status.WALKOVER]).count()
    stage_done = PerformanceEntry.objects.filter(
        category__module__festival=festival, status=PerformanceEntry.Status.COMPLETED
    ).count()
    staff = RoleAssignment.objects.filter(
        scope_festival_id=festival.pk,
        role__in=[RoleAssignment.Role.SCORER, RoleAssignment.Role.JUDGE],
    ).count()

    groups = []
    for c in categories:
        stage = c.module.template_type in STAGE_STYLES and not is_fun_module(c.module)
        groups.append(
            {
                "id": c.pk,
                "name": c.name,
                "name_hi": c.name_hi,
                "module_name": c.module.name,
                "module_name_hi": c.module.name_hi,
                "module_slug": c.module.slug,
                "entries": c.entries,
                "stage": stage,
                "needs_draw": stage or c.format in DRAWN_FORMATS,
                "drawn": (c.performance_count > 0) if stage else c.match_count > 0,
                "has_winners": bool(category_podium(c)),
            }
        )
    entries = EventRegistration.objects.filter(
        category__module__festival=festival, status__in=ACTIVE
    )
    total = matches.count()
    needs_draw = [g for g in groups if g["needs_draw"]]
    jobs = [
        {"key": "entries", "count": sum(g["entries"] for g in groups), "total": len(groups)},
        {
            "key": "draws",
            "count": sum(1 for g in needs_draw if g["drawn"]),
            "total": len(needs_draw),
        },
        {
            "key": "schedule",
            "count": matches.filter(scheduled_at__isnull=False).count(),
            "total": total,
        },
        {"key": "staff", "count": staff, "total": 0},
        {"key": "results", "count": done + stage_done, "total": total},
        {
            "key": "winners",
            "count": sum(1 for g in groups if g["has_winners"]),
            "total": len(groups),
        },
    ]
    for job in jobs:
        job["done"] = bool(job["count"]) and (
            job["key"] in ("entries", "staff") or job["count"] >= job["total"]
        )
    return {
        "slug": festival.slug,
        "title": festival.title,
        "title_hi": festival.title_hi,
        "is_published": festival.is_published,
        "setup_step": festival.setup_step,
        "activities": festival.modules.count(),
        "jobs": jobs,
        "groups": groups,
        "people": MemberProfile.objects.filter(
            Q(pk__in=entries.values("member")) | Q(pk__in=entries.values("team__members__member"))
        ).count(),
        "no_time": matches.filter(
            scheduled_at__isnull=True, schedule_blocks__isnull=True, status=Match.Status.SCHEDULED
        ).count(),
        "changes": last_changes(festival),
    }
