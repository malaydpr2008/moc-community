"""Spec 039: the last changes of one event, for "Today" of its organizers."""

from __future__ import annotations

from collections import defaultdict
from typing import Any
from uuid import UUID

from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    ControlAction,
    Draw,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    RegistrationRequest,
)

# How far back it looks. Older changes are found in the whole history.
LOOK_AT = 200

_OF_EVENT = {
    "module": (ActivityModule, "festival"),
    "category": (EventCategory, "module__festival"),
    "draw": (Draw, "category__module__festival"),
    "match": (Match, "category__module__festival"),
    "registration": (EventRegistration, "category__module__festival"),
    "intake": (RegistrationRequest, "festival"),
    "control": (ControlAction, "festival"),
}


def _uuid(text: str) -> UUID | None:
    try:
        return UUID(text)
    except ValueError:
        return None


def last_changes(festival: Festival, limit: int = 5) -> list[dict[str, Any]]:
    """Newest first, without changes of deleted things: their event is not known."""
    entries = list(
        HistoryEntry.objects.filter(target_type__in=("festival", *_OF_EVENT)).order_by(
            "-created_at", "-pk"
        )[:LOOK_AT]
    )
    asked: dict[str, set[UUID]] = defaultdict(set)
    for entry in entries:
        if (pk := _uuid(entry.target_id)) is not None:
            asked[entry.target_type].add(pk)
    here: dict[str, set[UUID]] = {"festival": {festival.pk}}
    for kind, (model, path) in _OF_EVENT.items():
        if asked[kind]:
            found = model._default_manager.filter(pk__in=asked[kind], **{path: festival})
            here[kind] = set(found.values_list("pk", flat=True))
    out = []
    for entry in entries:
        if _uuid(entry.target_id) in here.get(entry.target_type, set()):
            out.append(
                {
                    "id": entry.pk,
                    "action": entry.action,
                    "label": "" if entry.target_type == "festival" else entry.target_label,
                    "who": entry.actor_name,
                    "at": entry.created_at,
                }
            )
        if len(out) == limit:
            break
    return out
