"""Tests for scoped RoleAssignments, synced Django admin flags, RBAC, and promote_admin."""

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from accounts.adapters import ensure_member_profile_for_user
from accounts.models import RoleAssignment, User


@pytest.mark.django_db
def test_promote_admin_and_rbac_enforcement() -> None:
    call_command("promote_admin", "boss@example.com")
    admin_user = User.objects.get(email="boss@example.com")
    assert admin_user.is_staff is True
    assert admin_user.is_superuser is True

    member_user = User.objects.create_user(email="regular@example.com")
    member_profile = ensure_member_profile_for_user(member_user, display_name="Regular User")

    # Regular member cannot access admin endpoints
    member_client = APIClient()
    member_client.force_authenticate(user=member_user)
    assert member_client.get("/api/v1/admin/members/").status_code == 403
    assert (
        member_client.post(
            "/api/v1/admin/roles/",
            {"member_id": str(member_profile.id), "role": "ORGANIZER"},
            format="json",
        ).status_code
        == 403
    )

    # Global Admin assigns ORGANIZER role
    admin_client = APIClient()
    admin_client.force_authenticate(user=admin_user)
    res_assign = admin_client.post(
        "/api/v1/admin/roles/",
        {"member_id": str(member_profile.id), "role": "ORGANIZER"},
        format="json",
    )
    assert res_assign.status_code == 201
    role_id = res_assign.json()["id"]

    # Member now sees has_workspace_access = True and can list members
    assert member_client.get("/api/v1/auth/session/").json()["has_workspace_access"] is True
    assert member_client.get("/api/v1/admin/members/").status_code == 200

    # Revoking the last global ADMIN must fail with 400
    last_admin_role = RoleAssignment.objects.get(
        member=admin_user.member_profile, role=RoleAssignment.Role.ADMIN
    )
    res_last = admin_client.delete(f"/api/v1/admin/roles/{last_admin_role.id}/")
    assert res_last.status_code == 400

    # Revoking member's ORGANIZER role immediately revokes access
    assert admin_client.delete(f"/api/v1/admin/roles/{role_id}/").status_code == 204
    assert member_client.get("/api/v1/admin/members/").status_code == 403
