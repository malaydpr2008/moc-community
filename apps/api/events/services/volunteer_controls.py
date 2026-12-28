"""Spec 055, story 3: permanent controls of volunteers, each a switch that opens one thing.

A control of an event ends with the event. One that a site admin gives stays for later events too,
until they take it back. In the practice event nothing stays: it is only for trying.
"""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Iterable
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Q, QuerySet

from accounts.models import MemberProfile, RoleAssignment
from core.history import record
from events.models import Festival, PushSubscription, VolunteerRequest
from events.permissions import is_global_admin
from events.services import push, volunteers
from events.services.event_admins import EventAdminError, _days_of, _title
from events.services.event_days import WHOLE_EVENT

Role = RoleAssignment.Role
Task = VolunteerRequest.Task
CONTROLS = (
    Role.JOURNALIST,
    Role.TRUSTED_WRITER,
)
ONLY_OWNER = {Role.TRUSTED_WRITER}
# Whoever does not offer a task any more has no control for it either.
OF_TASK: dict[str, tuple[str, ...]] = {
    Task.SCORER: (),
    Task.MEDIA: (Role.JOURNALIST, Role.TRUSTED_WRITER),
    Task.PLACE: (),
    Task.STAGE: (),
    Task.HELP: (),
}
TEXTS: dict[str, dict[str, Any]] = {
    "en": {
        "title": "You can do more now",
        Role.JOURNALIST: "write news",
        Role.TRUSTED_WRITER: "post news yourself",
    },
    "hi": {
        "title": "अब आप और भी काम कर सकते हैं",
        Role.JOURNALIST: "समाचार लिखना",
        Role.TRUSTED_WRITER: "समाचार ख़ुद प्रकाशित करना",
    },
}


def rows(festival: Festival) -> QuerySet[RoleAssignment]:
    """Controls for the whole event, and those that hold for every event."""
    return RoleAssignment.everything.filter(role__in=CONTROLS, scope_module_id__isnull=True).filter(
        Q(scope_festival_id=festival.pk, half_day=WHOLE_EVENT) | Q(scope_festival_id__isnull=True)
    )


def of_people(festival: Festival, member_ids: Iterable[UUID]) -> dict[UUID, list[dict[str, Any]]]:
    found: dict[UUID, dict[str, bool]] = defaultdict(dict)
    for row in rows(festival).filter(member_id__in=list(member_ids)):
        lasting = row.scope_festival_id is None
        found[row.member_id][row.role] = lasting or found[row.member_id].get(row.role, False)
    return {
        pk: [{"control": c, "lasting": on[c]} for c in CONTROLS if c in on]
        for pk, on in found.items()
    }


def _wanted(on: Iterable[str], off: Iterable[str]) -> tuple[set[str], set[str]]:
    give, take = set(on), set(off)
    if (give | take) - set(CONTROLS) or give & take:
        raise EventAdminError("bad_task")
    if Role.TRUSTED_WRITER in give:
        give.add(Role.JOURNALIST)
    if Role.JOURNALIST in take:
        take.add(Role.TRUSTED_WRITER)
    if give & take:
        raise EventAdminError("bad_task")
    return give, take


@transaction.atomic
def switch(
    festival: Festival,
    request_id: UUID,
    on: Iterable[str],
    off: Iterable[str],
    actor: MemberProfile,
) -> None:
    """Switch controls of one volunteer, who is approved with it if nobody did that yet. Two admins
    who tap together wait for each other here, so a control is on once."""
    _wanted(on, off)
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
    _check(festival, row.member_id, on, off, actor)
    if row.status != VolunteerRequest.Status.APPROVED:
        volunteers.decide(festival, [row.pk], "APPROVE", actor)
    _apply(festival, row.member, on, off, actor)


def switch_member(
    festival: Festival,
    member: MemberProfile,
    on: Iterable[str],
    off: Iterable[str],
    actor: MemberProfile,
) -> None:
    """The same for anybody, whether they offered to help or not (spec 056: site admins). The
    caller has locked the card of the person."""
    if member.pk == actor.pk:
        raise EventAdminError("not_yourself", 403)
    _check(festival, member.pk, on, off, actor)
    _apply(festival, member, on, off, actor)


def _check(
    festival: Festival, member_id: UUID, on: Iterable[str], off: Iterable[str], actor: MemberProfile
) -> None:
    give, take = _wanted(on, off)
    owner = is_global_admin(actor)
    has = rows(festival).filter(member_id=member_id)
    if not owner and (
        give & ONLY_OWNER
        or has.filter(role__in=take)
        .filter(Q(role__in=ONLY_OWNER) | Q(scope_festival_id__isnull=True))
        .exists()
    ):
        raise EventAdminError("only_owner", 403)


def _apply(
    festival: Festival,
    member: MemberProfile,
    on: Iterable[str],
    off: Iterable[str],
    actor: MemberProfile,
) -> None:
    give, take = _wanted(on, off)
    # Two ways lead here, the Volunteers page and the owner's panel: one after the other.
    MemberProfile.objects.select_for_update(of=("self",)).get(pk=member.pk)
    has = rows(festival).filter(member=member)
    new = give - set(has.values_list("role", flat=True))
    gone = take & set(has.values_list("role", flat=True))
    if new:
        where = _where(festival, is_global_admin(actor))
        # A half day of the same work is part of it now.
        RoleAssignment.everything.filter(
            member=member, role__in=new, scope_festival_id=festival.pk
        ).delete()
        for role in new:
            RoleAssignment.everything.create(member=member, role=role, given_by=actor, **where)
    has.filter(role__in=gone).delete()
    if not new and not gone:
        return
    record(
        actor,
        "volunteer.controls",
        "member",
        member.pk,
        member.full_name,
        {"on": sorted(new), "off": sorted(gone), "event": _title(festival)},
    )
    if new:
        transaction.on_commit(lambda: _tell(festival, member.pk, new))


def _where(festival: Festival, owner: bool) -> dict[str, Any]:
    if owner and not festival.is_practice:
        return {}
    days = _days_of(festival)
    return {
        "scope_festival_id": festival.pk,
        "half_day": WHOLE_EVENT,
        "starts_at": days.prepare_from,
        "ends_at": days.ends_at,
    }


def drop(
    festival: Festival,
    member_id: UUID,
    actor: MemberProfile,
    tasks: Iterable[str] | None = None,
) -> None:
    """Out of the team, or a task is not offered any more: the controls of this event end at once.
    What holds for every event ends only through a site admin, who gave it, or the person
    themself; never through the practice event."""
    roles = CONTROLS if tasks is None else [r for t in tasks for r in OF_TASK[t]]
    gone = rows(festival).filter(member_id=member_id, role__in=roles)
    if festival.is_practice or not (actor.pk == member_id or is_global_admin(actor)):
        gone = gone.filter(scope_festival_id=festival.pk)
    gone.delete()


def _tell(festival: Festival, member_id: UUID, new: set[str]) -> None:
    if not push.enabled():
        return
    shown = [c for c in CONTROLS if c in new]
    if Role.TRUSTED_WRITER in new and Role.JOURNALIST in new:
        shown.remove(Role.JOURNALIST)

    def build(language: str) -> dict[str, Any]:
        text = TEXTS[language]
        body = ", ".join(text[c] for c in shown)
        return {
            "title": text["title"],
            "body": body[:1].upper() + body[1:],
            "url": f"{'/hi' if language == 'hi' else ''}/work",
            "tag": f"controls:{festival.pk}",
        }

    push._run_later(
        lambda: push.deliver(
            PushSubscription.objects.filter(festival=festival, member_id=member_id),
            f"controls:{member_id}:{time.time_ns()}",
            build,
        )
    )
