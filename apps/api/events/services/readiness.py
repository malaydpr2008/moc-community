"""Spec 032 FR-028: what is not ready yet, before the sign-up link goes to the public."""

from __future__ import annotations

from datetime import time
from typing import Any
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from accounts.models import MemberProfile, community_today
from core.history import record
from events.models import ActivityModule, EventCategory, EventInfo, EventRegistration, Festival
from events.services.people import open_questions

BLOCK = "BLOCK"
WARN = "WARN"
ACTIVE = (EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN)
DAY_ENDS_AFTER = time(23, 0)


def _item(
    code: str, level: str, target: str, module: ActivityModule | None = None, value: str = ""
) -> dict[str, Any]:
    return {
        "code": code,
        "level": level,
        "target": target,
        "module_id": module.id if module else None,
        "module_slug": module.slug if module else "",
        "module_name": module.name if module else "",
        "module_name_hi": module.name_hi if module else "",
        "value": value,
    }


def _last_date_items(closes_at: Any, module: ActivityModule | None = None) -> list[dict[str, Any]]:
    target = "games" if module else "settings"
    local = closes_at.astimezone(ZoneInfo(settings.COMMUNITY_TIME_ZONE))
    if closes_at <= timezone.now():
        return [_item("last_date_past", WARN, target, module, local.isoformat())]
    if local.time() < DAY_ENDS_AFTER:
        # FR-029: "last date 23 December" means the whole of that day.
        return [_item("last_date_part_day", WARN, target, module, local.isoformat())]
    return []


def check(festival: Festival) -> dict[str, Any]:
    """Every missing item with the screen that fixes it. Only missing groups block opening."""
    items: list[dict[str, Any]] = []
    modules = list(festival.modules.filter(on_entry_form=True).prefetch_related("categories"))
    if not modules:
        items.append(_item("no_games", BLOCK, "games"))
    for module in modules:
        if module.live_status != ActivityModule.LiveStatus.UPCOMING:
            continue
        if not any(c.registration_open for c in module.categories.all()):
            items.append(_item("no_open_group", BLOCK, "games", module))
        if module.entries_close_at is not None:
            items.extend(_last_date_items(module.entries_close_at, module))
    if not festival.organizer_name and not festival.organizer_name_hi:
        items.append(_item("no_organizer_name", WARN, "settings"))
    if festival.entries_close_at is not None:
        items.extend(_last_date_items(festival.entries_close_at))
    if festival.start_date is None:
        items.append(_item("no_event_date", WARN, "settings"))
    elif festival.start_date < community_today():
        items.append(_item("event_date_past", WARN, "settings"))
    if not festival.venue and not festival.venue_hi:
        items.append(_item("no_venue", WARN, "settings"))
    if festival.max_cultural_per_person is not None and festival.max_total_per_person is None:
        value = str(festival.max_cultural_per_person)
        items.append(_item("cultural_limit", WARN, "settings", value=value))
    info = EventInfo.objects.filter(festival=festival).only("contacts").first()
    contacts = info.contacts if info is not None and isinstance(info.contacts, list) else []
    if not any(isinstance(c, dict) and c.get("show_phone") and c.get("phone") for c in contacts):
        items.append(_item("no_contact", WARN, "contacts"))
    # Spec 065: teams that were entered by their name and still have no players.
    empty = (
        EventRegistration.objects.filter(
            category__module__festival=festival,
            category__entry_type=EventCategory.EntryType.TEAM,
            status__in=ACTIVE,
            team__isnull=False,
            team__members__isnull=True,
        )
        .values("category__module")
        .annotate(n=Count("id"))
    )
    waiting = {row["category__module"]: row["n"] for row in empty}
    for module in festival.modules.filter(pk__in=waiting):
        items.append(
            _item("teams_no_players", WARN, "games", module, value=str(waiting[module.pk]))
        )
    # Spec 033: settle these before the final lists are printed.
    people = open_questions(festival)
    for code, key in (("people_same", "maybe_same"), ("people_over_limit", "over_limit")):
        if people[key]:
            items.append(_item(code, WARN, "people", value=str(people[key])))
    items.sort(key=lambda i: i["level"] != BLOCK)
    return {"can_open": all(i["level"] != BLOCK for i in items), "items": items}


@transaction.atomic
def hide_empty_groups(festival: Festival, *, actor: MemberProfile) -> dict[str, Any]:
    """FR-015: close every group nobody joined, so the form shows only what is played.

    A game where no group has an entry keeps its groups: hiding them would hide the game.
    """
    open_groups = (
        EventCategory.objects.filter(module__festival=festival, registration_open=True)
        .select_related("module")
        .annotate(
            entries=Count("registrations", filter=Q(registrations__status__in=ACTIVE)),
        )
    )
    by_module: dict[Any, list[EventCategory]] = {}
    for category in open_groups:
        by_module.setdefault(category.module_id, []).append(category)
    hidden: list[EventCategory] = []
    skipped: list[str] = []
    for groups in by_module.values():
        if not any(c.entries for c in groups):
            skipped.append(groups[0].module.display_name)
            continue
        hidden += [c for c in groups if not c.entries]
    for category in hidden:
        category.registration_open = False
        category.version += 1
        category.save(update_fields=["registration_open", "version", "updated_at"])
    if hidden:
        record(
            actor,
            "festival.empty_groups_hidden",
            "festival",
            festival.pk,
            festival.display_title,
            {"groups": [f"{c.module.display_name} — {c.display_name}" for c in hidden]},
        )
    return {"hidden": len(hidden), "games_left_open": skipped}
