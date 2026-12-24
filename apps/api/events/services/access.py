"""One place where rights are given and taken (spec 056 for site admins, spec 060 for event admins
too, who give only what a volunteer needs).

It only brings together what the event admins', the volunteers' and the roles page do; each right
keeps its own rules there.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.roles import assign_role, revoke_role
from core.history import record
from events.models import ActivityModule, Festival, VolunteerRequest
from events.permissions import is_global_admin
from events.services import event_admins, volunteer_controls
from events.services.event_admins import EventAdminError
from events.services.event_days import WHOLE_EVENT
from events.services.find_people import find
from events.services.volunteers import _young

Role = RoleAssignment.Role
Task = VolunteerRequest.Task
# In the order they are shown: small ones first.
RIGHTS = [
    ("JOURNALIST", "Journalist"),
    ("TRUSTED_WRITER", "Trusted journalist"),
    ("MATCH_STARTER", "Match starter"),
    ("STAGE", "Stage list"),
    ("JUDGE", "Judge"),
    ("EVENT_ADMIN", "Event admin"),
    ("MEMBER_MANAGER", "Member manager"),
    ("ADMIN", "Site admin"),
]
SITE_WIDE = (Role.MEMBER_MANAGER, Role.ADMIN)
# Given elsewhere. They are named, so that nobody thinks the list is complete without them.
OTHERS = (Role.ORGANIZER, Role.TEAM_MANAGER)
# What event admins and Organizers may give and take. The rest is for site admins.
FOR_VOLUNTEERS = (Role.JOURNALIST, Role.MATCH_STARTER, Role.STAGE, Role.JUDGE)


def _roles(festival: Festival) -> Any:
    """Roles of this event, of its games, and of the whole site; also those that begin later."""
    games = festival.modules.values("pk")
    return RoleAssignment.everything.filter(
        Q(scope_festival_id=festival.pk)
        | Q(scope_module_id__in=games)
        | Q(scope_festival_id__isnull=True, scope_module_id__isnull=True)
    )


def listed(festival: Festival, text: str, viewer: MemberProfile) -> dict[str, Any]:
    """Without a search: who waits for an answer, and everybody who helps or has a right now."""
    if text.strip():
        found = _people(festival, find(text, signed_in=True), viewer)
        return {"waiting": [], "people": found, **_may(festival, viewer)}
    has = _roles(festival).filter(role__in=[r for r, _ in RIGHTS] + list(OTHERS))
    if not is_global_admin(viewer):
        has = has.exclude(role__in=SITE_WIDE)
    asked = VolunteerRequest.objects.filter(festival=festival)
    helpers = asked.filter(status=VolunteerRequest.Status.APPROVED)
    team = MemberProfile.objects.filter(
        Q(pk__in=has.values("member_id")) | Q(pk__in=helpers.values("member_id")),
        deleted_at__isnull=True,
    ).order_by("full_name", "pk")
    asking = [
        r.member
        for r in asked.filter(
            status=VolunteerRequest.Status.WAITING,
            member__deleted_at__isnull=True,
        ).select_related("member")
        if _wants(r)
    ]
    return {
        "waiting": _people(festival, asking, viewer),
        "people": _people(festival, list(team), viewer),
        **_may(festival, viewer),
    }


def _may(festival: Festival, viewer: MemberProfile) -> dict[str, Any]:
    owner = is_global_admin(viewer)
    return {
        "may_give": [r for r, _ in RIGHTS if owner or r in FOR_VOLUNTEERS],
        "games": [
            {"id": g.pk, "name": g.name, "name_hi": g.name_hi} for g in judged_games(festival)
        ],
    }


def judged_games(festival: Festival) -> Any:
    kind = ActivityModule.TemplateType.JUDGE_RUBRIC
    return festival.modules.filter(template_type=kind).order_by("display_order", "name")


def _wants(row: VolunteerRequest) -> list[str]:
    """What still waits. Scoring is not part of it: that is answered match by match (055)."""
    if row.status != VolunteerRequest.Status.WAITING:
        return []
    open_tasks = set(row.tasks) - set(row.approved_tasks) - {Task.SCORER}
    return [t for t in Task.values if t in open_tasks]


def one(festival: Festival, member_id: UUID, viewer: MemberProfile) -> dict[str, Any]:
    return _people(festival, [_member(member_id)], viewer)[0]


def _member(member_id: UUID, *, lock: bool = False) -> MemberProfile:
    people = MemberProfile.objects.filter(deleted_at__isnull=True)
    if lock:
        people = people.select_for_update(of=("self",))
    found = people.filter(pk=member_id).first()
    if found is None:
        raise EventAdminError("not_found", 404)
    return found


def _people(
    festival: Festival, people: list[MemberProfile], viewer: MemberProfile
) -> list[dict[str, Any]]:
    ids, owner = [p.pk for p in people], is_global_admin(viewer)
    controls = volunteer_controls.of_people(festival, ids)
    roles: dict[UUID, list[RoleAssignment]] = defaultdict(list)
    for row in _roles(festival).filter(member_id__in=ids):
        roles[row.member_id].append(row)
    asked = {
        r.member_id: r for r in VolunteerRequest.objects.filter(festival=festival, member__in=ids)
    }
    out = []
    for person in people:
        rights = [
            {"right": c["control"], "lasting": c["lasting"], "area": "", "games": []}
            for c in controls.get(person.pk, [])
        ]
        judge = [r for r in roles[person.pk] if r.role == Role.JUDGE]
        if judge:
            games = {r.scope_module_id for r in judge}
            rights.append(
                {
                    "right": Role.JUDGE,
                    "lasting": any(_everywhere(r) for r in judge),
                    "area": "",
                    "games": [] if None in games else sorted(games, key=str),
                }
            )
        for right in (Role.EVENT_ADMIN, *(SITE_WIDE if owner else ())):
            rows = [r for r in roles[person.pk] if r.role == right]
            if right in SITE_WIDE:
                rows = [r for r in rows if r.scope_festival_id is None]
            if rows:
                lasting = any(r.scope_festival_id is None for r in rows)
                rights.append(
                    {"right": right, "lasting": lasting, "area": rows[0].area, "games": []}
                )
        for held in rights:
            held["begins_at"] = _begins(r for r in roles[person.pk] if r.role == held["right"])
        request = asked.get(person.pk)
        wants = _wants(request) if request else []
        out.append(
            {
                "id": person.pk,
                "name": person.full_name,
                "name_hi": person.full_name_hi or "",
                "village_unit": person.village_unit or "",
                "village_unit_hi": person.village_unit_hi or "",
                "under_18": _young(festival, person)[0],
                "is_me": person.pk == viewer.pk,
                "rights": rights,
                "others": [o for o in OTHERS if any(r.role == o for r in roles[person.pk])],
                "wants": wants,
                "in_team": bool(request and request.approved_tasks),
                "request_id": request.pk if request else None,
            }
        )
    return out


def _begins(rows: Iterable[RoleAssignment]) -> datetime | None:
    """When a right begins that cannot be used yet. Else the switch is on, and nothing opens."""
    starts = [r.starts_at for r in rows]
    if not starts or None in starts:
        return None
    first = min(s for s in starts if s)
    return first if first > timezone.now() else None


@transaction.atomic
def switch(
    festival: Festival,
    member_id: UUID,
    right: str,
    on: bool,
    area: str,
    actor: MemberProfile,
    games: Iterable[UUID] = (),
) -> None:
    """Two admins, or two quick taps, wait for each other at the card of the person."""
    if right not in FOR_VOLUNTEERS and not is_global_admin(actor):
        raise EventAdminError("only_owner", 403)
    member = _member(member_id, lock=True)
    if on and member.user_id is None:
        raise EventAdminError("must_sign_in_first", 409)
    if right in volunteer_controls.CONTROLS:
        give, take = ([right], []) if on else ([], [right])
        volunteer_controls.switch_member(festival, member, give, take, actor)
    elif right == Role.JUDGE:
        _judge(festival, member, set(games) if on else None, actor)
    elif right == Role.EVENT_ADMIN:
        if on:
            event_admins.choose(festival, member.pk, area or "GAMES", actor)
        elif row := event_admins.team(festival).filter(member=member).first():
            event_admins.remove(festival, row.pk, actor)
    else:
        _site_role(member, right, on, actor)


def _everywhere(row: RoleAssignment) -> bool:
    return row.scope_festival_id is None and row.scope_module_id is None


def _judge(
    festival: Festival, member: MemberProfile, games: set[UUID] | None, actor: MemberProfile
) -> None:
    """Judge of exactly these games until the event ends; no game named is the whole event, and
    None takes it away. The marks of all judges of a game are waited for, so the games matter."""
    if member.pk == actor.pk:
        raise EventAdminError("not_yourself", 403)
    rows = list(_roles(festival).filter(member=member, role=Role.JUDGE))
    if any(_everywhere(r) for r in rows) and games is not None:
        return  # Judge of every event already.
    modules = {g.pk: g for g in judged_games(festival)}
    if games is not None and games - modules.keys():
        raise EventAdminError("bad_task")
    wanted: set[UUID | None] = set() if games is None else set(games or {None})
    keep = [
        r
        for r in rows
        if r.scope_module_id in wanted and (r.ends_at is None or r.half_day == WHOLE_EVENT)
    ]
    gone = [r for r in rows if r not in keep]
    # One without an end came from a site admin (as in `event_admins.give_task`).
    if any(r.ends_at is None for r in gone) and not is_global_admin(actor):
        raise EventAdminError("only_owner", 403)
    for row in gone:
        revoke_role(row)
        _note(actor, "task.take", member, {"role": Role.JUDGE, "half_day": row.half_day})
    days = event_admins._days_of(festival)
    for pk in sorted(wanted - {r.scope_module_id for r in keep}, key=str):
        module = modules.get(pk) if pk else None
        task = RoleAssignment.everything.create(
            member=member,
            role=Role.JUDGE,
            scope_festival_id=None if module else festival.pk,
            scope_module_id=pk,
            half_day=WHOLE_EVENT,
            starts_at=days.prepare_from,
            ends_at=days.ends_at,
            given_by=actor,
        )
        place = (module.name or module.name_hi) if module else event_admins._title(festival)
        given = {"role": Role.JUDGE, "place": place, "half_day": WHOLE_EVENT, "task": str(task.pk)}
        _note(actor, "task.give", member, given)
        event_admins._tell_task(festival, member, task, module)


def _note(actor: MemberProfile, action: str, member: MemberProfile, about: dict[str, Any]) -> None:
    record(actor, action, "member", member.pk, member.full_name, about)


def _site_role(member: MemberProfile, right: str, on: bool, actor: MemberProfile) -> None:
    if right == Role.ADMIN and member.pk == actor.pk:
        raise EventAdminError("not_yourself", 403)
    rows = list(
        RoleAssignment.everything.filter(
            member=member, role=right, scope_module_id__isnull=True, scope_festival_id__isnull=True
        )
    )
    if on == bool(rows):
        return
    if on:
        assign_role(member, right)
    try:
        for row in rows:
            revoke_role(row)
    except ValidationError as exc:
        raise EventAdminError("last_admin", 409) from exc
    _note(actor, "role.add" if on else "role.remove", member, {"role": right, "event": ""})
