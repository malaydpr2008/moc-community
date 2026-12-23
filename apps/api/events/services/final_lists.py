"""ADR 0017: once the final lists are in, only a site Admin changes who plays what.

Everybody else, organizers included, can only send a request. Nobody takes their own name off.
Checking people in and drawing the matches are not changes to the lists.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from rest_framework import status
from rest_framework.exceptions import APIException

from accounts.models import MemberProfile
from events.models import EventRegistration, Festival
from events.permissions import is_global_admin

LOCKED = "lists_locked"
PRESENT = frozenset({EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN})


class ListsLocked(APIException):
    """Raised from services too: it ends the request, and what was half done is undone."""

    status_code = status.HTTP_409_CONFLICT
    default_code = LOCKED

    def __init__(self) -> None:
        super().__init__({"code": LOCKED, "detail": LOCKED})


def is_locked_for(actor: MemberProfile | None, festival: Festival) -> bool:
    return festival.lists_locked and not is_global_admin(actor)


def need_unlocked(actor: MemberProfile | None, festival: Festival) -> None:
    if is_locked_for(actor, festival):
        raise ListsLocked


def is_day_work(entry: EventRegistration, changes: Mapping[str, Any]) -> bool:
    """Whether somebody is here, their seed and a note: the list itself stays the same."""
    asked = {k for k in changes if k != "override_cap"}
    if not asked <= {"status", "seed_number", "notes"}:
        return False
    return "status" not in asked or {entry.status, changes["status"]} <= PRESENT
