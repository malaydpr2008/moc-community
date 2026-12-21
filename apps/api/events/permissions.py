"""Scoped RBAC permission helpers driven exclusively by RoleAssignment."""

from __future__ import annotations

from uuid import UUID

from django.db.models import Q

from accounts.models import MemberProfile, RoleAssignment
from events.models import ActivityModule, Festival, Match


def is_global_admin(member: MemberProfile | None) -> bool:
    """Strictly true only for global (unscoped) ADMIN role."""
    if member is None:
        return False
    return RoleAssignment.objects.filter(
        member=member,
        role=RoleAssignment.Role.ADMIN,
        scope_festival_id__isnull=True,
        scope_module_id__isnull=True,
    ).exists()


def is_global_admin_or_organizer(member: MemberProfile | None) -> bool:
    if member is None:
        return False
    return RoleAssignment.objects.filter(
        member=member,
        role__in=[RoleAssignment.Role.ADMIN, RoleAssignment.Role.ORGANIZER],
        scope_festival_id__isnull=True,
        scope_module_id__isnull=True,
    ).exists()


def can_manage_festival(member: MemberProfile | None, festival_id: UUID | None) -> bool:
    """True for global Admin/Organizer, or Organizer scoped to this festival."""
    if member is None:
        return False
    q = Q(
        member=member,
        role__in=[RoleAssignment.Role.ADMIN, RoleAssignment.Role.ORGANIZER],
        scope_festival_id__isnull=True,
        scope_module_id__isnull=True,
    )
    if festival_id is not None:
        q |= Q(
            member=member,
            role__in=[RoleAssignment.Role.ADMIN, RoleAssignment.Role.ORGANIZER],
            scope_festival_id=festival_id,
            scope_module_id__isnull=True,
        )
    return RoleAssignment.objects.filter(q).exists()


def can_post_notice(member: MemberProfile | None, festival_id: UUID | None) -> bool:
    """Spec 019: the event's Organizers, Admins, and the site's Editors post live notices."""
    if member is None:
        return False
    if can_manage_festival(member, festival_id):
        return True
    return RoleAssignment.objects.filter(
        member=member,
        role=RoleAssignment.Role.EDITOR,
        scope_festival_id__isnull=True,
        scope_module_id__isnull=True,
    ).exists()


def can_edit_event_info(member: MemberProfile | None, festival_id: UUID | None) -> bool:
    """Spec 019: the info desk is kept by the people who post notices (incl. Editors)."""
    return can_post_notice(member, festival_id)


def can_score_module(member: MemberProfile | None, module: ActivityModule) -> bool:
    """True for global Admin/Organizer, festival Organizer/Scorer, or module Scorer."""
    if member is None:
        return False
    if can_manage_festival(member, module.festival_id):
        return True
    return (
        RoleAssignment.objects.filter(
            member=member,
            role=RoleAssignment.Role.SCORER,
        )
        .filter(
            Q(scope_festival_id__isnull=True, scope_module_id__isnull=True)
            | Q(scope_festival_id=module.festival_id, scope_module_id__isnull=True)
            | Q(scope_module_id=module.id)
        )
        .exists()
    )


def can_enter_people(member: MemberProfile | None, module: ActivityModule) -> bool:
    """Spec 021: who may put people into a game's groups (staff paths, ignoring capacity)."""
    if member is None:
        return False
    if can_score_module(member, module):
        return True
    return RoleAssignment.objects.filter(
        member=member,
        role=RoleAssignment.Role.MEMBER_MANAGER,
        scope_festival_id__isnull=True,
        scope_module_id__isnull=True,
    ).exists()


def can_view_festival(member: MemberProfile | None, festival: Festival) -> bool:
    if festival.is_published:
        return True
    if member is None:
        return False
    if can_manage_festival(member, festival.id):
        return True
    return (
        RoleAssignment.objects.filter(
            member=member,
            role__in=[RoleAssignment.Role.SCORER, RoleAssignment.Role.JUDGE],
        )
        .filter(
            Q(scope_festival_id__isnull=True, scope_module_id__isnull=True)
            | Q(scope_festival_id=festival.id)
            | Q(scope_module_id__in=festival.modules.values_list("id", flat=True))
        )
        .exists()
    )


def can_edit_match(member: MemberProfile | None, match: Match) -> bool:
    if member is None:
        return False
    festival = match.category.module.festival
    if festival.is_casual_bucket:
        if match.recorded_by_id == member.id:
            return True
        return is_global_admin_or_organizer(member)
    return can_score_module(member, match.category.module)


def can_judge_module(member: MemberProfile | None, module: ActivityModule) -> bool:
    """True for global Admin/Organizer, festival Organizer, or scoped JUDGE role."""
    if member is None:
        return False
    if can_manage_festival(member, module.festival_id):
        return True
    return (
        RoleAssignment.objects.filter(
            member=member,
            role=RoleAssignment.Role.JUDGE,
        )
        .filter(
            Q(scope_festival_id__isnull=True, scope_module_id__isnull=True)
            | Q(scope_festival_id=module.festival_id, scope_module_id__isnull=True)
            | Q(scope_module_id=module.id)
        )
        .exists()
    )
