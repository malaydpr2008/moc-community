"""ADR 0016: up to a few trusted people run one event, and the tasks they give to volunteers."""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import QuerySet
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from core.history import record
from core.models import HistoryEntry
from events.models import ActivityModule, Festival, PushSubscription, VolunteerRequest
from events.services import push
from events.services.event_days import (
    WHOLE_EVENT,
    day_count,
    event_days,
    half_day_hours,
    known_half_days,
)

Role = RoleAssignment.Role
MOST = 5
# A volunteer's task is one of these roles, always with an end.
TASK_ROLES = (Role.SCORER, Role.JUDGE, Role.EDITOR, Role.MATCH_STARTER)
# Scoring is given match by match (scoring_jobs.py, ADR 0019), so that nobody gets the same one.
GIVEN = (Role.JUDGE, Role.EDITOR, Role.MATCH_STARTER)

TEXTS = {
    "en": {
        "admin": "You are event admin now",
        "admin_body": "Tap to see what you can do.",
        "task": "You have a task: {role}",
        "roles": {
            Role.SCORER: "scorer",
            Role.JUDGE: "judge",
            Role.EDITOR: "journalist",
            Role.MATCH_STARTER: "match starter",
        },
        "all": "The whole event",
        "M": "Day {day}, morning",
        "A": "Day {day}, afternoon",
        "both": "All days",
    },
    "hi": {
        "admin": "अब आप आयोजन एडमिन हैं",
        "admin_body": "आप क्या कर सकते हैं, यह देखने के लिए दबाएँ।",
        "task": "आपका काम: {role}",
        "roles": {
            Role.SCORER: "स्कोरर",
            Role.JUDGE: "निर्णायक",
            Role.EDITOR: "पत्रकार",
            Role.MATCH_STARTER: "मैच शुरू करना",
        },
        "all": "पूरा आयोजन",
        "M": "दिन {day}, सुबह",
        "A": "दिन {day}, दोपहर बाद",
        "both": "सभी दिन",
    },
}


class EventAdminError(Exception):
    def __init__(self, code: str, http_status: int = 400) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status


def _title(festival: Festival) -> str:
    return festival.title or festival.title_hi


# ---- The three -----------------------------------------------------------------------------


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
    if others.count() >= MOST:
        raise EventAdminError("too_many", 409)
    row = RoleAssignment.everything.create(
        member=member,
        role=Role.EVENT_ADMIN,
        scope_festival_id=festival.pk,
        area=area,
        half_day=WHOLE_EVENT,
        starts_at=days.prepare_from,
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
    ids = [r.member_id for r in team(festival)]
    since = event_days(festival)
    rows = HistoryEntry.objects.filter(actor_id__in=ids)
    if since is not None:
        rows = rows.filter(created_at__gte=since.prepare_from)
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


# ---- Tasks for volunteers ------------------------------------------------------------------


def tasks(festival: Festival) -> QuerySet[RoleAssignment]:
    """Tasks that hold now or begin later. Roles an Admin gave without an end are not tasks."""
    games = ActivityModule.objects.filter(festival=festival).values("pk")
    of_event = RoleAssignment.everything.filter(scope_festival_id=festival.pk)
    of_game = RoleAssignment.everything.filter(scope_module_id__in=games)
    return (
        (of_event | of_game)
        .filter(role__in=TASK_ROLES, ends_at__gt=timezone.now())
        .select_related("member")
    )


@transaction.atomic
def give_task(
    festival: Festival,
    request_id: UUID,
    role: str,
    module_id: UUID | None,
    half_day: str,
    actor: MemberProfile,
) -> RoleAssignment:
    """Approve a volunteer, if nobody did yet, and make them scorer, judge, journalist or match
    starter of the event or of one game."""
    from events.services import volunteers

    days = _days_of(festival)
    if role not in GIVEN or half_day not in (WHOLE_EVENT, *known_half_days(festival)):
        raise EventAdminError("bad_task")
    row = (
        VolunteerRequest.objects.select_for_update(of=("self",))
        .select_related("member")
        .filter(pk=request_id, festival=festival, member__deleted_at__isnull=True)
        .first()
    )
    if row is None:
        raise EventAdminError("not_a_volunteer", 404)
    if row.member_id == actor.pk:
        raise EventAdminError("not_yourself", 403)
    module = None
    if module_id is not None:
        module = ActivityModule.objects.filter(pk=module_id, festival=festival).first()
        if module is None:
            raise EventAdminError("bad_task")
    if role == Role.EDITOR:
        module = None  # News is about the whole event.
    if row.status != VolunteerRequest.Status.APPROVED:
        volunteers.decide(festival, [row.pk], "APPROVE", actor)
    where = {
        "scope_festival_id": None if module else festival.pk,
        "scope_module_id": module.pk if module else None,
    }
    hours = half_day_hours(festival, half_day)
    assert hours is not None
    if hours[1] <= timezone.now():
        raise EventAdminError("time_over", 409)
    same = RoleAssignment.everything.filter(member=row.member, role=role, **where)
    lasting = same.filter(ends_at__isnull=True).first()
    if lasting is not None:
        return lasting  # An Admin gave it already, without an end.
    task, _ = RoleAssignment.everything.update_or_create(
        member=row.member,
        role=role,
        half_day=half_day,
        **where,
        defaults={
            "starts_at": hours[0],
            "ends_at": min(hours[1], days.ends_at),
            "given_by": actor,
        },
    )
    place = (module.name or module.name_hi) if module else _title(festival)
    record(
        actor,
        "task.give",
        "member",
        row.member_id,
        row.member.full_name,
        {"role": role, "place": place, "half_day": half_day, "task": str(task.pk)},
    )
    _tell_task(festival, row.member, task, module)
    return task


def take_task(festival: Festival, task_id: UUID, actor: MemberProfile) -> None:
    task = tasks(festival).filter(pk=task_id).first()
    if task is None:
        return
    task.delete()
    record(
        actor,
        "task.take",
        "member",
        task.member_id,
        task.member.full_name,
        {"role": task.role, "half_day": task.half_day},
    )


def drop_tasks(festival: Festival, member_id: UUID) -> int:
    """Somebody who is not in the team any more has no task either."""
    from events.services.scoring_jobs import drop_all

    drop_all(festival, member_id)
    return tasks(festival).filter(member_id=member_id).delete()[0]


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


def _tell_task(
    festival: Festival, member: MemberProfile, task: RoleAssignment, module: ActivityModule | None
) -> None:
    def build(language: str) -> dict[str, Any]:
        text: dict[str, Any] = TEXTS[language]
        half = task.half_day
        when = text["both"] if half == WHOLE_EVENT else text[half[-1]].format(day=half[:-1])
        place = push._pick(language, module.name, module.name_hi) if module else text["all"]
        return {
            "title": text["task"].format(role=text["roles"][task.role]),
            "body": f"{place} · {when}",
            "url": f"{'/hi' if language == 'hi' else ''}/work",
            "tag": f"task:{task.pk}",
        }

    _send(festival, member.pk, f"task:{task.pk}", build)
