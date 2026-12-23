"""Spec 056: one place where a site admin gives and takes the rights of a person.

It only brings together what the event admins', the volunteers' and the roles page do; each right
keeps its own rules there.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.roles import assign_role, revoke_role
from core.history import record
from events.models import Festival, VolunteerRequest
from events.services import event_admins, volunteer_controls
from events.services.event_admins import EventAdminError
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
    ("EVENT_ADMIN", "Event admin"),
    ("ORGANIZER", "Organizer of this event"),
    ("MEMBER_MANAGER", "Member manager"),
    ("ADMIN", "Site admin"),
]
SITE_WIDE = (Role.MEMBER_MANAGER, Role.ADMIN)
# Given elsewhere. They are named, so that nobody thinks the list is complete without them.
OTHERS = (Role.SCORER, Role.JUDGE, Role.EDITOR, Role.TEAM_MANAGER)


def _roles(festival: Festival) -> Any:
    """Roles of this event, of its games, and of the whole site; also those that begin later."""
    games = festival.modules.values("pk")
    return RoleAssignment.everything.filter(
        Q(scope_festival_id=festival.pk)
        | Q(scope_module_id__in=games)
        | Q(scope_festival_id__isnull=True, scope_module_id__isnull=True)
    )


def listed(festival: Festival, text: str, viewer: MemberProfile) -> dict[str, Any]:
    """Without a search: who waits for an answer, and everybody who has a right now."""
    if text.strip():
        return {"waiting": [], "people": _people(festival, find(text, signed_in=True), viewer)}
    has = _roles(festival).filter(role__in=[r for r, _ in RIGHTS] + list(OTHERS))
    team = MemberProfile.objects.filter(
        pk__in=has.values("member_id"), deleted_at__isnull=True
    ).order_by("full_name", "pk")
    asking = [
        r.member
        for r in VolunteerRequest.objects.filter(
            festival=festival,
            status=VolunteerRequest.Status.WAITING,
            member__deleted_at__isnull=True,
        ).select_related("member")
        if _wants(r)
    ]
    return {
        "waiting": _people(festival, asking, viewer),
        "people": _people(festival, list(team), viewer),
    }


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
    ids = [p.pk for p in people]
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
            {"right": c["control"], "lasting": c["lasting"], "area": ""}
            for c in controls.get(person.pk, [])
        ]
        for right in (Role.EVENT_ADMIN, Role.ORGANIZER, *SITE_WIDE):
            rows = [r for r in roles[person.pk] if r.role == right]
            if right in SITE_WIDE:
                rows = [r for r in rows if r.scope_festival_id is None]
            if rows:
                lasting = any(r.scope_festival_id is None for r in rows)
                rights.append({"right": right, "lasting": lasting, "area": rows[0].area})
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
                "request_id": request.pk if request and wants else None,
            }
        )
    return out


@transaction.atomic
def switch(
    festival: Festival, member_id: UUID, right: str, on: bool, area: str, actor: MemberProfile
) -> None:
    """Two admins, or two quick taps, wait for each other at the card of the person."""
    member = _member(member_id, lock=True)
    if on and member.user_id is None:
        raise EventAdminError("must_sign_in_first", 409)
    if right in volunteer_controls.CONTROLS:
        give, take = ([right], []) if on else ([], [right])
        volunteer_controls.switch_member(festival, member, give, take, actor)
    elif right == Role.EVENT_ADMIN:
        if on:
            event_admins.choose(festival, member.pk, area or "GAMES", actor)
        elif row := event_admins.team(festival).filter(member=member).first():
            event_admins.remove(festival, row.pk, actor)
    else:
        _site_role(festival, member, right, on, actor)


def _site_role(
    festival: Festival, member: MemberProfile, right: str, on: bool, actor: MemberProfile
) -> None:
    if right == Role.ADMIN and member.pk == actor.pk:
        raise EventAdminError("not_yourself", 403)
    has = RoleAssignment.everything.filter(member=member, role=right, scope_module_id__isnull=True)
    if right in SITE_WIDE:
        has, where = has.filter(scope_festival_id__isnull=True), None
    else:
        where = festival.pk
        has = has.filter(Q(scope_festival_id=where) | Q(scope_festival_id__isnull=True))
    rows = list(has)
    if on == bool(rows):
        return
    if on:
        assign_role(member, right, scope_festival_id=where)
        scopes: list[Any] = [where]
    else:
        scopes = [r.scope_festival_id for r in rows]
        try:
            for row in rows:
                revoke_role(row)
        except ValidationError as exc:
            raise EventAdminError("last_admin", 409) from exc
    for scope in scopes:
        record(
            actor,
            "role.add" if on else "role.remove",
            "member",
            member.pk,
            member.full_name,
            {"role": right, "event": str(scope or "")},
        )
