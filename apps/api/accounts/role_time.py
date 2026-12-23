"""Roles that begin and end by themselves (ADR 0014, ADR 0016).

`RoleAssignment.objects` shows only roles that hold now, so that no permission check can forget the
time. A phone without internet sends its changes later; they are judged by the time they were made.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta

from django.db import models
from django.db.models import Q
from django.utils import timezone

# Spec 047 FR-013: older changes are judged as if they were made this long ago.
LATEST = timedelta(hours=12)

_acting_at: ContextVar[datetime | None] = ContextVar("role_acting_at", default=None)


def acting_time() -> datetime:
    return _acting_at.get() or timezone.now()


@contextmanager
def acting_at(when: datetime | None) -> Iterator[None]:
    """Judge roles by the time a change was made: never in the future, never older than LATEST."""
    now = timezone.now()
    token = _acting_at.set(None if when is None else min(max(when, now - LATEST), now))
    try:
        yield
    finally:
        _acting_at.reset(token)


def holding() -> Q:
    """Begun, not over, and not stopped. A stop holds at once, also for changes sent later."""
    at = acting_time()
    return (
        Q(paused_at__isnull=True)
        & (Q(starts_at__isnull=True) | Q(starts_at__lte=at))
        & (Q(ends_at__isnull=True) | Q(ends_at__gt=at))
    )


class HoldingRoles(models.Manager):
    def get_queryset(self) -> models.QuerySet:
        return super().get_queryset().filter(holding())
