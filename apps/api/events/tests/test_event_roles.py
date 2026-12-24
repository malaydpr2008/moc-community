"""Spec 019 Part D: site admins keep the info desk; a role can be limited to one event."""

from __future__ import annotations

import pytest

from accounts.models import RoleAssignment
from accounts.services.roles import assign_role
from events.models import Festival
from events.tests.test_site_layout import _client, _days, _member

INFO = {"how_to_reach": "Main road", "places": [], "qa": [], "contacts": []}


def _events():  # noqa: ANN202
    one = Festival.objects.create(title="One", is_published=True, start_date=_days(1))
    two = Festival.objects.create(title="Two", is_published=True, start_date=_days(5))
    return one, two


@pytest.mark.django_db
def test_only_a_site_admin_edits_the_info():
    one, _ = _events()
    org_user, org = _member("org@samaj.test", "Site Admin")
    assign_role(org, RoleAssignment.Role.ADMIN)
    scorer_user, _ = _member("scorer@samaj.test", "Scorer", RoleAssignment.Role.EVENT_ADMIN)

    url = f"/api/v1/festivals/{one.slug}/info/"
    assert _client(org_user).get(url).data["can_edit"] is True
    assert _client(org_user).put(url, INFO, format="json").status_code == 200
    assert _client(scorer_user).put(url, INFO, format="json").status_code == 403
    # An event admin changes nothing of the event itself.
    assert (
        _client(scorer_user)
        .patch(f"/api/v1/festivals/{one.slug}/", {"title": "Changed"}, format="json")
        .status_code
        == 403
    )


@pytest.mark.django_db
def test_here_only_site_admins_are_made():
    one, _ = _events()
    admin_user, _ = _member("admin@samaj.test", "Admin", RoleAssignment.Role.ADMIN)
    _, helper = _member("helper@samaj.test", "Helper")
    client = _client(admin_user)

    def assign(role: str, scope=None):  # noqa: ANN001, ANN202
        body = {"member_id": str(helper.id), "role": role, "scope_festival_id": scope}
        return client.post("/api/v1/admin/roles/", body, format="json")

    assert assign("ADMIN", str(one.id)).status_code == 400
    for role in ("ORGANIZER", "JUDGE", "MEMBER_MANAGER", "EDITOR", "EVENT_ADMIN", "STAGE"):
        assert assign(role).status_code == assign(role, str(one.id)).status_code == 400, role
    assert not helper.role_assignments.exists()
    assert assign("ADMIN").status_code == 201
