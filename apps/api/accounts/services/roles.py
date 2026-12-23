"""RoleAssignment service with synced Django admin flags and last-Admin guard."""

from __future__ import annotations

from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.models import MemberProfile, RoleAssignment, User

ELEVATED_WORKSPACE_ROLES = {
    RoleAssignment.Role.ADMIN,
    RoleAssignment.Role.ORGANIZER,
    RoleAssignment.Role.SCORER,
    RoleAssignment.Role.JUDGE,
    RoleAssignment.Role.EDITOR,
    RoleAssignment.Role.MEMBER_MANAGER,
    RoleAssignment.Role.EVENT_ADMIN,
    RoleAssignment.Role.MATCH_STARTER,
    RoleAssignment.Role.MATCH_SCORER,
    RoleAssignment.Role.JOURNALIST,
    RoleAssignment.Role.STAGE,
    RoleAssignment.Role.TRUSTED_WRITER,
}

# Only the event's pages give these: a person's rights for an event, or a volunteer's controls.
TIMED_ROLES = {
    RoleAssignment.Role.EVENT_ADMIN,
    RoleAssignment.Role.MATCH_STARTER,
    RoleAssignment.Role.MATCH_SCORER,
    RoleAssignment.Role.JOURNALIST,
    RoleAssignment.Role.STAGE,
    RoleAssignment.Role.TRUSTED_WRITER,
    RoleAssignment.Role.TRUSTED_SCORER,
}

# Spec 010: who may see private member details and add, edit, delete or import member cards.
MEMBER_STAFF_ROLES = {
    RoleAssignment.Role.ADMIN,
    RoleAssignment.Role.ORGANIZER,
    RoleAssignment.Role.MEMBER_MANAGER,
}


def member_is_global_admin(member: MemberProfile) -> bool:
    return RoleAssignment.objects.filter(
        member=member,
        role=RoleAssignment.Role.ADMIN,
        scope_festival_id__isnull=True,
        scope_module_id__isnull=True,
    ).exists()


def member_has_any_role(member: MemberProfile, roles: set[str]) -> bool:
    return RoleAssignment.objects.filter(member=member, role__in=roles).exists()


def member_is_member_staff(member: MemberProfile | None) -> bool:
    return member is not None and member_has_any_role(member, MEMBER_STAFF_ROLES)


def member_has_workspace_access(member: MemberProfile) -> bool:
    return member_has_any_role(member, ELEVATED_WORKSPACE_ROLES)


def sync_django_admin_flags(user: User | None) -> None:
    if user is None:
        return
    profile = getattr(user, "member_profile", None)
    is_admin = profile is not None and member_is_global_admin(profile)
    if user.is_staff != is_admin or user.is_superuser != is_admin:
        user.is_staff = is_admin
        user.is_superuser = is_admin
        user.save(update_fields=["is_staff", "is_superuser"])


@transaction.atomic
def assign_role(
    member: MemberProfile,
    role: str,
    scope_festival_id: UUID | None = None,
    scope_module_id: UUID | None = None,
) -> RoleAssignment:
    existing = RoleAssignment.everything.filter(
        member=member,
        role=role,
        scope_festival_id=scope_festival_id,
        scope_module_id=scope_module_id,
    ).first()
    if existing is not None:
        # An Admin gives a role without an end, also when the person had it as a task.
        existing.starts_at = existing.ends_at = existing.paused_at = None
        existing.half_day = ""
        existing.save(update_fields=["starts_at", "ends_at", "paused_at", "half_day"])
        sync_django_admin_flags(member.user)
        return existing

    assignment = RoleAssignment.objects.create(
        member=member,
        role=role,
        scope_festival_id=scope_festival_id,
        scope_module_id=scope_module_id,
    )
    sync_django_admin_flags(member.user)
    return assignment


@transaction.atomic
def revoke_role(assignment: RoleAssignment) -> None:
    is_global_admin_role = (
        assignment.role == RoleAssignment.Role.ADMIN
        and assignment.scope_festival_id is None
        and assignment.scope_module_id is None
    )
    if is_global_admin_role:
        global_admin_count = (
            RoleAssignment.objects.filter(
                role=RoleAssignment.Role.ADMIN,
                scope_festival_id__isnull=True,
                scope_module_id__isnull=True,
            )
            .values("member_id")
            .distinct()
            .count()
        )
        if global_admin_count <= 1:
            raise ValidationError("Cannot revoke the final global Admin role.")

    user = assignment.member.user
    assignment.delete()
    sync_django_admin_flags(user)
