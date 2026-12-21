"""Role-based DRF permission classes driven exclusively by RoleAssignment."""

from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.roles import (
    member_has_any_role,
    member_is_global_admin,
    member_is_member_staff,
)


def _get_member_profile(request: Request) -> MemberProfile | None:
    if not request.user or not request.user.is_authenticated:
        return None
    return getattr(request.user, "member_profile", None)


class IsAuthenticatedMember(BasePermission):
    def has_permission(self, request: Request, view: APIView) -> bool:
        return _get_member_profile(request) is not None


class IsGlobalAdmin(BasePermission):
    def has_permission(self, request: Request, view: APIView) -> bool:
        profile = _get_member_profile(request)
        return profile is not None and member_is_global_admin(profile)


class IsAdminOrOrganizer(BasePermission):
    """Global (unscoped) Admin or Organizer only."""

    def has_permission(self, request: Request, view: APIView) -> bool:
        profile = _get_member_profile(request)
        if profile is None:
            return False
        return RoleAssignment.objects.filter(
            member=profile,
            role__in=[RoleAssignment.Role.ADMIN, RoleAssignment.Role.ORGANIZER],
            scope_festival_id__isnull=True,
            scope_module_id__isnull=True,
        ).exists()


class IsMemberStaff(BasePermission):
    """Spec 010: Admin, Organizer or Member manager (private member details, member cards)."""

    def has_permission(self, request: Request, view: APIView) -> bool:
        return member_is_member_staff(_get_member_profile(request))


class IsScorerOrAbove(BasePermission):
    def has_permission(self, request: Request, view: APIView) -> bool:
        profile = _get_member_profile(request)
        return profile is not None and member_has_any_role(
            profile,
            {
                RoleAssignment.Role.ADMIN,
                RoleAssignment.Role.ORGANIZER,
                RoleAssignment.Role.SCORER,
            },
        )
