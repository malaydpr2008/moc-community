"""Spec 012 Part D: Admins copy and change bracket templates (starters stay as they are)."""

from __future__ import annotations

from typing import Any

from django.db import transaction

from core.history import record
from events.models import BracketTemplate, Draw
from events.services.draws import LETTERS, DrawError, standard_seed_order

POWERS = [2, 4, 8, 16, 32, 64]
MAX_ROUND_NAMES = 6


def make_crossover(groups: int, advance: int) -> list[list[str]]:
    """First-round pairs from the group places: group winners meet the lowest places, apart.

    The places are ranked A1, B1, C1, ..., A2, B2, ...; the standard seed order then pairs
    them (1 v last), so two players from one group never meet in the first round.
    """
    codes = [f"{LETTERS[g]}{rank}" for rank in range(1, advance + 1) for g in range(groups)]
    order = standard_seed_order(len(codes))
    return [[codes[order[i] - 1], codes[order[i + 1] - 1]] for i in range(0, len(order), 2)]


def _int(data: dict[str, Any], key: str, default: int) -> int:
    value = data.get(key, default)
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise DrawError("bad_number", field=key) from exc


def clean_structure(kind: str, data: dict[str, Any], old: dict[str, Any]) -> dict[str, Any]:
    """Check the editable shape and return the structure to store."""
    merged = {**old, **{k: v for k, v in data.items() if k != "round_names"}}
    out: dict[str, Any] = {}
    low = _int(merged, "min_entries", 2)
    high = _int(merged, "max_entries", 64)
    if kind == BracketTemplate.Kind.KNOCKOUT:
        places = merged.get("places")
        if places in ("", None):
            out["places"] = None
        else:
            places = _int(merged, "places", 0)
            if places not in POWERS:
                raise DrawError("bad_places")
            out["places"] = places
            high = min(high, places)
            low = max(low, places // 2 + 1)
        out["third_place"] = bool(merged.get("third_place"))
        if out["third_place"]:
            low = max(low, 4)
    elif kind == BracketTemplate.Kind.LEAGUE:
        out["places"] = None
        high = min(high, 30)
    else:
        groups = _int(merged, "groups", 2)
        advance = _int(merged, "advance", 2)
        if groups not in (2, 4, 8) or advance not in (1, 2, 4) or groups * advance > 64:
            raise DrawError("bad_groups")
        out.update(
            groups=groups,
            advance=advance,
            crossover=make_crossover(groups, advance),
            third_place=bool(merged.get("third_place")) and groups * advance >= 4,
        )
        low = max(low, groups * max(advance + 1, 2))
    if not 2 <= low <= high <= 64:
        raise DrawError("bad_range")
    out["min_entries"], out["max_entries"] = low, high

    names = data.get("round_names", old.get("round_names") or [])
    if not isinstance(names, list) or len(names) > MAX_ROUND_NAMES:
        raise DrawError("bad_round_names")
    clean_names = []
    for item in names:
        if not isinstance(item, dict):
            raise DrawError("bad_round_names")
        clean_names.append(
            {
                "en": str(item.get("en") or "").strip()[:40],
                "hi": str(item.get("hi") or "").strip()[:40],
            }
        )
    out["round_names"] = clean_names
    return out


def in_use(template: BracketTemplate) -> int:
    return Draw.objects.filter(template=template).count()


@transaction.atomic
def copy_template(source: BracketTemplate, actor: Any) -> BracketTemplate:
    copy = BracketTemplate.objects.create(
        name=f"Copy of {source.name}"[:120],
        name_hi=f"{source.name_hi} (प्रति)"[:120] if source.name_hi else "",
        kind=source.kind,
        structure=dict(source.structure or {}),
        is_starter=False,
        active=True,
        display_order=source.display_order + 1,
        created_by=actor,
    )
    record(actor, "bracket_template.copy", "bracket_template", copy.pk, copy.name, {})
    return copy


@transaction.atomic
def update_template(template: BracketTemplate, data: dict[str, Any], actor: Any) -> BracketTemplate:
    """Only an Admin's own copies change; a running draw keeps its own copy of the shape."""
    if template.is_starter:
        raise DrawError("starter")
    if "name" in data:
        name = str(data.get("name") or "").strip()
        if not name:
            raise DrawError("name_needed")
        template.name = name[:120]
    if "name_hi" in data:
        template.name_hi = str(data.get("name_hi") or "").strip()[:120]
    if "active" in data:
        template.active = bool(data["active"])
    shape = {k: v for k, v in data.items() if k not in {"name", "name_hi", "active"}}
    if shape:
        template.structure = clean_structure(template.kind, shape, template.structure or {})
    template.save()
    record(actor, "bracket_template.edit", "bracket_template", template.pk, template.name, {})
    return template


@transaction.atomic
def remove_template(template: BracketTemplate, actor: Any) -> bool:
    """Delete an unused copy; a copy a draw came from is hidden instead. True when deleted."""
    if template.is_starter:
        raise DrawError("starter")
    if in_use(template):
        template.active = False
        template.save(update_fields=["active", "updated_at"])
        record(actor, "bracket_template.hide", "bracket_template", template.pk, template.name, {})
        return False
    record(actor, "bracket_template.delete", "bracket_template", template.pk, template.name, {})
    template.delete()
    return True
