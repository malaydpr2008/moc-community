"""Spec 028: what happens to an entry's answers when it moves to another game."""

from __future__ import annotations

from typing import Any
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from events.models import (
    ActivityModule,
    EventRegistration,
)
from events.services.pairing import answer_text


def _restart_answers(
    registration: EventRegistration, old: ActivityModule, stamps: dict[str, Any], now_iso: str
) -> None:
    lines = [
        answer_text(old, key, str(value))
        for key, value in (registration.custom_intake_responses or {}).items()
        if value not in (None, "")
    ]
    accepted = registration.rules_declaration_accepted_at
    if accepted is not None:
        day = timezone.localtime(accepted, ZoneInfo(settings.COMMUNITY_TIME_ZONE)).date()
        lines.append(f"rules accepted on {day.isoformat()}")
    registration.custom_intake_responses = {}
    registration.rules_declaration_accepted_at = None
    if lines:
        line = f"Moved from {old.display_name}: {'; '.join(lines)}"
        registration.notes = "\n".join(part for part in (registration.notes, line) if part)
        stamps["notes"] = now_iso


@transaction.atomic
def restart_for_new_activity(
    registration: EventRegistration,
    old: ActivityModule,
    *,
    stamps: dict[str, Any],
    now_iso: str,
) -> bool:
    """After a move to another game its questions are unanswered.

    Call it once ``registration.category`` is the new group. What the person answered for
    ``old`` stays readable to staff in the entry's notes. Changes
    ``registration`` and ``stamps`` in memory; the caller saves the entry. Returns False, and
    changes nothing, when the entry stays in the same activity.
    """
    if registration.category.module_id == old.pk:
        return False
    _restart_answers(registration, old, stamps, now_iso)
    return True
