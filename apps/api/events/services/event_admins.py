"""ADR 0016: trusted people run one event, and the tasks they give to volunteers."""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Q, QuerySet
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from core.history import record
from core.models import HistoryEntry
from events.models import ActivityModule, Festival, PushSubscription
from events.services import push
from events.services.event_days import (
    WHOLE_EVENT,
    day_count,
    event_days,
    half_day_hours,
)

Role = RoleAssignment.Role
TEXTS = {
    "en": {
        "admin": "You are event admin now",
        "admin_body": "Tap to see what you can do.",
    },
    "hi": {
        "admin": "अब आप आयोजन एडमिन हैं",
        "admin_body": "आप क्या कर सकते हैं, यह देखने के लिए दबाएँ।",
    },
}


class EventAdminError(Exception):
    def __init__(self, code: str, http_status: int = 400) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status


def _title(festival: Festival) -> str:
    return festival.title or festival.title_hi


# ---- The event admins ------------------------------------------------------------------------


def team(festival: Festival) -> QuerySet[RoleAssignment]:
    """Everybody the owner chose, also while they are stopped or before their first day."""
    return RoleAssignment.everything.filter(
        role=Role.EVENT_ADMIN, scope_festival_id=festival.pk
    ).select_related("member")


def _days_of(festival: Festival) -> Any:
    days = event_days(festival)
    if days is None:
        raise EventAdminError("event_needs_date", 409)
    if timezone.now() >= days.ends_at:
        raise EventAdminError("event_over", 409)
    return days


@transaction.atomic
def choose(festival: Festival, member_id: UUID, area: str, actor: MemberProfile) -> RoleAssignment:
    """Name an event admin, or change what they get the alerts for."""
    days = _days_of(festival)
    Festival.objects.select_for_update().get(pk=festival.pk)
    row = team(festival).filter(member_id=member_id).first()
    if row is not None:
        if row.area != area:
            before, row.area = row.area, area
            row.save(update_fields=["area"])
            record(
                actor,
                "event_admin.area",
                "member",
                row.member_id,
                row.member.full_name,
                {"area": [before, area]},
            )
        return row
    member = MemberProfile.objects.filter(
        pk=member_id, user__isnull=False, deleted_at__isnull=True
    ).first()
    if member is None:
        raise EventAdminError("must_sign_in_first", 409)
    others = team(festival)
    row = RoleAssignment.everything.create(
        member=member,
        role=Role.EVENT_ADMIN,
        scope_festival_id=festival.pk,
        area=area,
        half_day=WHOLE_EVENT,
        # From now on (spec 071). `event_admin_phase` opens the games on the first event day.
        starts_at=None,
        ends_at=days.ends_at,
        # Somebody added while all are stopped is stopped too.
        paused_at=others.filter(paused_at__isnull=False)
        .values_list("paused_at", flat=True)
        .first(),
        given_by=actor,
    )
    record(
        actor,
        "event_admin.add",
        "member",
        member.pk,
        member.full_name,
        {"event": _title(festival), "area": area},
    )
    _tell(festival, member, "admin", "admin_body", f"/work/events/{festival.slug}/control")
    return row


def remove(festival: Festival, role_id: UUID, actor: MemberProfile) -> None:
    row = team(festival).filter(pk=role_id).first()
    if row is None:
        return
    row.delete()
    record(
        actor,
        "event_admin.remove",
        "member",
        row.member_id,
        row.member.full_name,
        {"event": _title(festival)},
    )


def phone_of(festival: Festival, role_id: UUID, actor: MemberProfile) -> str:
    """For the owner, when an event admin does not answer. The call is kept."""
    row = team(festival).filter(pk=role_id).first()
    if row is None:
        raise EventAdminError("not_found", 404)
    if not row.member.phone:
        raise EventAdminError("no_number", 409)
    record(actor, "event_admin.call", "member", row.member_id, row.member.full_name)
    return row.member.phone


@transaction.atomic
def stop(festival: Festival, stopped: bool, actor: MemberProfile) -> None:
    """The one switch: all event admins of this event stop at once, or go on."""
    rows = team(festival).filter(paused_at__isnull=stopped)
    names = [r.member.full_name for r in rows]
    if not names:
        return
    RoleAssignment.everything.filter(pk__in=[r.pk for r in rows]).update(
        paused_at=timezone.now() if stopped else None
    )
    record(
        actor,
        "event_admin.stop" if stopped else "event_admin.go_on",
        "festival",
        festival.pk,
        _title(festival),
        {"people": names},
    )


# What a tap in Control writes down besides itself, in the same moment and just before it.
SIDE_NOTES = {
    "module.live_status_changed",
    "festival.auto_live",
    "event.performance.stage_status",
    "event.podium.save",
}
SAME_TAP = timedelta(seconds=1)


def did(festival: Festival, limit: int = 40) -> list[HistoryEntry]:
    """What the event admins did, newest first."""
    since = Q(pk__in=[])
    for row in team(festival):
        since |= Q(actor_id=row.member_id, created_at__gte=row.created_at)
    rows = HistoryEntry.objects.filter(since)
    # One tap in Control also notes the game or performance it changed. The tap says it all.
    out: list[HistoryEntry] = []
    taps: dict[Any, datetime] = {}
    for row in rows[: limit * 3]:
        if row.action.startswith("control."):
            taps[row.actor_id] = row.created_at
        elif (
            row.action in SIDE_NOTES
            and row.actor_id in taps
            and taps[row.actor_id] - row.created_at < SAME_TAP
        ):
            continue
        out.append(row)
    return out[:limit]


# ---- The jobs of volunteers -----------------------------------------------------------------


def drop_jobs(festival: Festival, member_id: UUID, actor: MemberProfile) -> None:
    """Somebody who is not in the team any more has no job either."""
    from events.services import volunteer_controls
    from events.services.scoring_jobs import drop_all

    drop_all(festival, member_id)
    volunteer_controls.drop(festival, member_id, actor)


@receiver(post_save, sender=Festival)
def _follow_the_dates(sender: type[Festival], instance: Festival, **_kwargs: Any) -> None:
    """The dates of the event moved: the rights begin and end with it."""
    games = ActivityModule.objects.filter(festival=instance).values("pk")
    rows = RoleAssignment.everything.exclude(half_day="")
    rows = rows.filter(scope_festival_id=instance.pk) | rows.filter(scope_module_id__in=games)
    days = event_days(instance)
    for row in rows:
        known = row.half_day == WHOLE_EVENT or int(row.half_day[:-1]) <= day_count(instance)
        hours = half_day_hours(instance, row.half_day) if known else None
        if hours is None or days is None:
            # Without a day there is no right. The page shows it, and somebody gives it again.
            hours = (row.starts_at, min(row.ends_at or timezone.now(), timezone.now()))
        if row.role == Role.EVENT_ADMIN:
            hours = (None, hours[1])
        if (row.starts_at, row.ends_at) != hours:
            row.starts_at, row.ends_at = hours
            row.save(update_fields=["starts_at", "ends_at"])


# ---- Alerts --------------------------------------------------------------------------------


def _send(festival: Festival, member_id: UUID, key: str, build: Any) -> None:
    if not push.enabled():
        return
    push._run_later(
        lambda: push.deliver(
            PushSubscription.objects.filter(festival=festival, member_id=member_id),
            f"{key}:{time.time_ns()}",
            build,
        )
    )


def _tell(festival: Festival, member: MemberProfile, title: str, body: str, path: str) -> None:
    def build(language: str) -> dict[str, Any]:
        return {
            "title": TEXTS[language][title],
            "body": TEXTS[language][body],
            "url": f"{'/hi' if language == 'hi' else ''}{path}",
            "tag": f"{title}:{festival.pk}",
        }

    _send(festival, member.pk, title, build)
