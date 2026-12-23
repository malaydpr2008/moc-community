"""Spec 022 US1: modular category building blocks and one-step combination builder."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.db import transaction

from core.history import record
from events.models import ActivityModule, CategoryModule, EventCategory
from events.services.caps import is_fun_module


@dataclass(frozen=True)
class ResolvedCombination:
    format_mod: CategoryModule | None
    group_mod: CategoryModule | None
    age_mod: CategoryModule | None
    name: str
    name_hi: str
    entry_type: str
    gender_filter: str
    age_min: int | None
    age_max: int | None
    signature: str
    bracket_format: str

    @property
    def modules(self) -> list[CategoryModule]:
        return [m for m in (self.format_mod, self.group_mod, self.age_mod) if m is not None]


def build_signature(
    format_mod: CategoryModule | None,
    group_mod: CategoryModule | None,
    age_mod: CategoryModule | None,
) -> str:
    """Canonical key for idempotent deduplication within an activity module."""
    parts: list[str] = []
    if age_mod is not None:
        parts.append(f"age:{age_mod.slug}")
    if format_mod is not None:
        parts.append(f"format:{format_mod.slug}")
    if group_mod is not None:
        parts.append(f"group:{group_mod.slug}")
    return "|".join(sorted(parts))


def _module_labels(
    mod: CategoryModule,
    *,
    is_group: bool,
    format_mod: CategoryModule | None,
    age_mod: CategoryModule | None,
) -> tuple[str, str]:
    en = (mod.name or "").strip()
    hi = (mod.name_hi or "").strip()
    if is_group:
        youth_en = (getattr(mod, "youth_name", "") or "").strip()
        youth_hi = (getattr(mod, "youth_name_hi", "") or "").strip()
        doubles_en = (getattr(mod, "doubles_name", "") or "").strip()
        doubles_hi = (getattr(mod, "doubles_name_hi", "") or "").strip()
        if (
            age_mod is not None
            and age_mod.age_max is not None
            and age_mod.age_max <= 18
            and (youth_en or youth_hi)
        ):
            en, hi = youth_en, youth_hi
        elif (
            format_mod is not None
            and format_mod.entry_type == EventCategory.EntryType.DOUBLES
            and (doubles_en or doubles_hi)
        ):
            en, hi = doubles_en, doubles_hi
    return (en or hi, hi or en)


def combine_names(
    format_mod: CategoryModule | None,
    group_mod: CategoryModule | None,
    age_mod: CategoryModule | None,
) -> tuple[str, str]:
    """Build plain bilingual names in order [Group] [Age tier] [Play format].

    Neutral age tiers are omitted when combined with other modules, and kept if
    selected alone. Group youth/doubles display overrides apply when configured.
    """
    ordered = [m for m in (group_mod, age_mod, format_mod) if m is not None]
    if not ordered:
        return ("", "")
    non_neutral = [m for m in ordered if not (m is age_mod and m.is_default_neutral)]
    chosen = non_neutral or ordered

    en_parts: list[str] = []
    hi_parts: list[str] = []
    for mod in chosen:
        en, hi = _module_labels(
            mod,
            is_group=mod is group_mod,
            format_mod=format_mod,
            age_mod=age_mod,
        )
        if en:
            en_parts.append(en)
        if hi:
            hi_parts.append(hi)
    return (" ".join(en_parts)[:120], " ".join(hi_parts)[:120])


def default_bracket_format(module: ActivityModule) -> str:
    if is_fun_module(module):
        return EventCategory.Format.DIRECT_PODIUM
    if module.template_type in (
        ActivityModule.TemplateType.JUDGE_RUBRIC,
        ActivityModule.TemplateType.PARTICIPATION,
    ):
        return EventCategory.Format.MANUAL
    return EventCategory.Format.KNOCKOUT


def default_entry_type(module: ActivityModule) -> str:
    if module.activity_type_id and module.activity_type and module.activity_type.entry_kind:
        return module.activity_type.entry_kind
    return EventCategory.EntryType.SOLO


def resolve_combination(
    module: ActivityModule,
    *,
    format_mod: CategoryModule | None = None,
    group_mod: CategoryModule | None = None,
    age_mod: CategoryModule | None = None,
    name: str = "",
    name_hi: str = "",
    bracket_format: str = "",
) -> ResolvedCombination:
    auto_en, auto_hi = combine_names(format_mod, group_mod, age_mod)
    final_en = (name or "").strip() or auto_en
    final_hi = (name_hi or "").strip() or auto_hi
    if not final_en:
        final_en = final_hi
    entry_type = (
        format_mod.entry_type
        if format_mod is not None and format_mod.entry_type
        else default_entry_type(module)
    )
    gender_filter = group_mod.gender if group_mod is not None else ""
    age_min = age_mod.age_min if age_mod is not None else None
    age_max = age_mod.age_max if age_mod is not None else None
    sig = build_signature(format_mod, group_mod, age_mod)
    fmt = bracket_format or default_bracket_format(module)
    return ResolvedCombination(
        format_mod=format_mod,
        group_mod=group_mod,
        age_mod=age_mod,
        name=final_en[:120],
        name_hi=final_hi[:120],
        entry_type=entry_type,
        gender_filter=gender_filter,
        age_min=age_min,
        age_max=age_max,
        signature=sig,
        bracket_format=fmt,
    )


@transaction.atomic
def combine_categories(
    module: ActivityModule,
    combinations: list[dict[str, Any]],
    actor: Any = None,
) -> tuple[list[EventCategory], int]:
    """Create EventCategories for the chosen module combinations, skipping duplicates."""
    wanted_ids = {
        uid
        for row in combinations
        for key in ("format_id", "group_id", "age_tier_id")
        if (uid := row.get(key)) is not None
    }
    by_id = CategoryModule.objects.in_bulk(wanted_ids)
    existing_sigs = set(
        EventCategory.objects.filter(module=module)
        .exclude(module_signature="")
        .values_list("module_signature", flat=True)
    )
    existing_names: set[str] = set()
    for existing_en, existing_hi in EventCategory.objects.filter(module=module).values_list(
        "name", "name_hi"
    ):
        for val in (existing_en, existing_hi):
            norm = (val or "").strip().lower()
            if norm:
                existing_names.add(norm)

    created: list[EventCategory] = []
    skipped = 0
    seen_sigs: set[str] = set()
    seen_names: set[str] = set()

    for row in combinations:
        fmt_mod = by_id.get(row.get("format_id"))
        grp_mod = by_id.get(row.get("group_id"))
        age_mod = by_id.get(row.get("age_tier_id"))

        if fmt_mod is not None and fmt_mod.dimension != CategoryModule.Dimension.FORMAT:
            raise ValueError("format_id must reference a FORMAT module.")
        if grp_mod is not None and grp_mod.dimension != CategoryModule.Dimension.GROUP:
            raise ValueError("group_id must reference a GROUP module.")
        if age_mod is not None and age_mod.dimension != CategoryModule.Dimension.AGE_TIER:
            raise ValueError("age_tier_id must reference an AGE_TIER module.")

        resolved = resolve_combination(
            module,
            format_mod=fmt_mod,
            group_mod=grp_mod,
            age_mod=age_mod,
            name=str(row.get("name") or ""),
            name_hi=str(row.get("name_hi") or ""),
            bracket_format=str(row.get("format") or ""),
        )
        if not resolved.name and not resolved.name_hi:
            skipped += 1
            continue

        if resolved.signature and (
            resolved.signature in existing_sigs or resolved.signature in seen_sigs
        ):
            skipped += 1
            continue
        en_key = (resolved.name or "").strip().lower()
        hi_key = (resolved.name_hi or "").strip().lower()
        row_keys = {k for k in (en_key, hi_key) if k}
        if row_keys & (existing_names | seen_names):
            skipped += 1
            continue

        cat = EventCategory.objects.create(
            module=module,
            name=resolved.name,
            name_hi=resolved.name_hi,
            entry_type=resolved.entry_type,
            format=resolved.bracket_format,
            gender_filter=resolved.gender_filter,
            age_min=resolved.age_min,
            age_max=resolved.age_max,
            module_signature=resolved.signature,
            registration_open=True,
        )
        if resolved.modules:
            cat.source_modules.set(resolved.modules)
        created.append(cat)
        if resolved.signature:
            seen_sigs.add(resolved.signature)
            existing_sigs.add(resolved.signature)
        seen_names.update(row_keys)
        existing_names.update(row_keys)

    if created and actor is not None:
        record(
            actor,
            "event.categories.combine",
            "module",
            module.pk,
            module.display_name,
            {"created": len(created), "skipped": skipped},
        )
    return created, skipped
