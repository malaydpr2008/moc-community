"""Spec 011: the samaj's library of activities, groups and event types (data, not code)."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from django.db import transaction
from django.db.models import Q

from events.models import (
    ActivityModule,
    ActivityType,
    CategoryModule,
    Division,
    EventCategory,
    EventType,
    Festival,
)
from events.services.templates import GAME_TEMPLATE_TYPES, normalize_template_config

STARTER_FILE = Path(__file__).resolve().parent.parent / "starter" / "library.json"

# The old fixed age list (MemberProfile.AgeGroup codes) as age limits, to link old groups.
OLD_AGE_LIMITS: dict[str, tuple[int | None, int | None]] = {
    "UNDER_12": (None, 11),
    "UNDER_16": (None, 15),
    "UNDER_19": (None, 18),
    "OPEN": (None, None),
    "SENIOR_45_PLUS": (45, None),
}

ACTIVITY_FIELDS = (
    "name",
    "name_hi",
    "icon",
    "colour",
    "kind",
    "template_type",
    "template_config",
    "rules_summary",
    "rules_summary_hi",
    "entry_kind",
    "display_order",
)
DIVISION_FIELDS = ("name", "name_hi", "age_min", "age_max", "gender", "display_order")
EVENT_TYPE_FIELDS = ("name", "name_hi", "icon", "display_order")
CATEGORY_MODULE_LABEL_FIELDS = (
    "youth_name",
    "youth_name_hi",
    "doubles_name",
    "doubles_name_hi",
)
CATEGORY_MODULE_FIELDS = (
    "name",
    "name_hi",
    "entry_type",
    "gender",
    "age_min",
    "age_max",
    "is_default_neutral",
    *CATEGORY_MODULE_LABEL_FIELDS,
    "display_order",
)
SUPERSEDED_STARTER_CATEGORY_MODULES: tuple[tuple[str, str], ...] = (
    ("FORMAT", "mixed-doubles"),
    ("GROUP", "open"),
    ("GROUP", "boys"),
    ("GROUP", "girls"),
    ("AGE_TIER", "all-ages"),
    ("AGE_TIER", "under-12"),
    ("AGE_TIER", "under-16"),
    ("AGE_TIER", "under-19"),
    ("AGE_TIER", "senior-45"),
)


def starter_data() -> dict[str, list[dict[str, Any]]]:
    with STARTER_FILE.open(encoding="utf-8") as f:
        return json.load(f)


def sync_starter_category_modules(
    models: dict[str, Any] | None = None,
    *,
    reactivate_current: bool = False,
) -> int:
    """Idempotently sync starter category_modules without overwriting custom names/labels.

    - Creates missing starter rows (restricted to fields present on historical migration models).
    - Fills blank youth/doubles display labels on existing starter rows.
    - When `reactivate_current=True`, sets `active=True` on current starter rows.
    - Deactivates (`active=False`) superseded starter rows without deleting or altering links.
    Returns the number of newly created rows.
    """
    m = models or {"CategoryModule": CategoryModule}
    cm_model = m.get("CategoryModule")
    if cm_model is None:
        return 0
    model_fields = {f.name for f in cm_model._meta.get_fields()}
    allowed_fields = tuple(f for f in CATEGORY_MODULE_FIELDS if f in model_fields)
    allowed_label_fields = tuple(f for f in CATEGORY_MODULE_LABEL_FIELDS if f in model_fields)

    created = 0
    for row in starter_data().get("category_modules", []):
        obj, made = cm_model.objects.get_or_create(
            dimension=row["dimension"],
            slug=row["slug"],
            defaults={f: row[f] for f in allowed_fields if f in row},
        )
        if made:
            created += 1
            continue
        update_fields: list[str] = []
        if reactivate_current and "active" in model_fields and not obj.active:
            obj.active = True
            update_fields.append("active")
        for field in allowed_label_fields:
            starter_val = row.get(field) or ""
            if starter_val and not (getattr(obj, field, "") or "").strip():
                setattr(obj, field, starter_val)
                update_fields.append(field)
        if update_fields:
            obj.save(update_fields=update_fields)

    if "active" in model_fields:
        for dimension, slug in SUPERSEDED_STARTER_CATEGORY_MODULES:
            cm_model.objects.filter(dimension=dimension, slug=slug, active=True).update(
                active=False
            )
    return created


def load_starter(models: dict[str, Any] | None = None) -> dict[str, int]:
    """Add the starter items that are missing (by slug). Never duplicates, never overwrites.

    `models` lets a data migration pass its historical models.
    """
    m = models or {
        "ActivityType": ActivityType,
        "Division": Division,
        "EventType": EventType,
        "CategoryModule": CategoryModule,
    }
    data = starter_data()
    added = {"activities": 0, "divisions": 0, "event_types": 0, "category_modules": 0}
    for key, model_name, fields in (
        ("activities", "ActivityType", ACTIVITY_FIELDS),
        ("divisions", "Division", DIVISION_FIELDS),
        ("event_types", "EventType", EVENT_TYPE_FIELDS),
    ):
        model = m.get(model_name)
        if model is None:
            continue
        for row in data.get(key, []):
            _, made = model.objects.get_or_create(
                slug=row["slug"], defaults={f: row[f] for f in fields if f in row}
            )
            added[key] += int(made)
    added["category_modules"] = sync_starter_category_modules(m, reactivate_current=True)
    return added


def _base_slug(slug: str) -> str:
    return re.sub(r"-\d+$", "", slug or "")


def link_existing(models: dict[str, Any] | None = None) -> dict[str, int]:
    """Link event activities and groups made before the library to library items."""
    m = models or {
        "ActivityType": ActivityType,
        "Division": Division,
        "ActivityModule": ActivityModule,
        "EventCategory": EventCategory,
    }
    linked = {"activities": 0, "groups": 0}
    types = list(m["ActivityType"].objects.all())
    for module in m["ActivityModule"].objects.filter(activity_type__isnull=True):
        name = (module.name or "").strip().lower()
        name_hi = (module.name_hi or "").strip()
        same = [
            t
            for t in types
            if t.slug == _base_slug(module.slug)
            or (name and t.name.strip().lower() == name)
            or (name_hi and t.name_hi.strip() == name_hi)
        ]
        best = [t for t in same if t.template_type == module.template_type] or same
        if best:
            module.activity_type = best[0]
            module.save(update_fields=["activity_type"])
            linked["activities"] += 1

    divisions = list(m["Division"].objects.all())
    for cat in m["EventCategory"].objects.filter(division__isnull=True):
        gender = cat.gender_filter if cat.gender_filter in ("MALE", "FEMALE") else ""
        match = None
        if cat.age_group_filter in OLD_AGE_LIMITS or gender:
            lo, hi = OLD_AGE_LIMITS.get(cat.age_group_filter, (None, None))
            match = next(
                (
                    d
                    for d in divisions
                    if d.age_min == lo and d.age_max == hi and d.gender == gender
                ),
                None,
            )
        elif not cat.age_group_filter:
            name = (cat.name or "").strip().lower()
            match = next(
                (
                    d
                    for d in divisions
                    if d.age_min is None
                    and d.age_max is None
                    and not d.gender
                    and name
                    and d.name.strip().lower() == name
                ),
                None,
            )
        if match is not None:
            cat.division = match
            cat.save(update_fields=["division"])
            linked["groups"] += 1
    return linked


@transaction.atomic
def load_and_link() -> dict[str, int]:
    added = load_starter()
    linked = link_existing()
    added["activities_linked"] = linked["activities"]
    added["groups"] = linked["groups"]
    return added


def in_use(obj: ActivityType | Division | EventType | CategoryModule) -> bool:
    if isinstance(obj, ActivityType):
        return ActivityModule.objects.filter(activity_type=obj).exists()
    if isinstance(obj, Division):
        return EventCategory.objects.filter(division=obj).exists()
    if isinstance(obj, CategoryModule):
        return EventCategory.objects.filter(source_modules=obj).exists()
    return Festival.objects.filter(event_type=obj).exists()


def module_values(activity: ActivityType) -> dict[str, Any]:
    """What an event's activity copies from the library when it is added (FR-003)."""
    return {
        "name": activity.name,
        "name_hi": activity.name_hi,
        "kind": activity.kind,
        "template_type": activity.template_type,
        "template_config": normalize_template_config(
            activity.template_type, dict(activity.template_config or {})
        ),
        "rules_summary": activity.rules_summary,
        "rules_summary_hi": activity.rules_summary_hi,
    }


def add_missing_activities(activity_model: Any, slugs: Iterable[str]) -> int:
    """Spec 032: add these starter activities unless the library already has one like it."""
    wanted, added = set(slugs), 0
    for row in starter_data()["activities"]:
        if row["slug"] not in wanted:
            continue
        names = Q(slug=row["slug"]) | Q(name__iexact=row["name"]) | Q(name_hi=row["name_hi"])
        if not activity_model.objects.filter(names).exists():
            activity_model.objects.create(
                slug=row["slug"], **{f: row[f] for f in ACTIVITY_FIELDS if f in row}
            )
            added += 1
    return added


def find_activity(key: str) -> ActivityType | None:
    """By slug; old preset keys used `_` where slugs use `-`."""
    slug = (key or "").strip().lower().replace("_", "-")
    return ActivityType.objects.filter(slug=slug).first() if slug else None


def casual_activities():
    """Active activities with a match result style: the casual game form offers these."""
    return ActivityType.objects.filter(active=True, template_type__in=GAME_TEMPLATE_TYPES)
