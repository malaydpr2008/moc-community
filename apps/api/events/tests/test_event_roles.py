"""Spec 019 Part D: Editors keep the info desk; Organizers can be limited to one event."""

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
def test_editor_and_event_organizer_edit_info_but_not_other_events():
    one, two = _events()
    editor_user, _ = _member("editor@samaj.test", "Editor", RoleAssignment.Role.EDITOR)
    org_user, org = _member("org@samaj.test", "Event Organizer")
    assign_role(org, RoleAssignment.Role.ORGANIZER, scope_festival_id=one.id)
    scorer_user, _ = _member("scorer@samaj.test", "Scorer", RoleAssignment.Role.SCORER)

    url = f"/api/v1/festivals/{one.slug}/info/"
    assert _client(editor_user).get(url).data["can_edit"] is True
    assert _client(editor_user).put(url, INFO, format="json").status_code == 200
    assert _client(org_user).put(url, INFO, format="json").status_code == 200
    assert _client(scorer_user).put(url, INFO, format="json").status_code == 403
    # The event-only Organizer cannot touch the other event.
    other = f"/api/v1/festivals/{two.slug}/info/"
    assert _client(org_user).get(other).data["can_edit"] is False
    assert _client(org_user).put(other, INFO, format="json").status_code == 403
    assert (
        _client(org_user)
        .patch(f"/api/v1/festivals/{two.slug}/", {"title": "Changed"}, format="json")
        .status_code
        == 403
    )


@pytest.mark.django_db
def test_admin_limits_roles_to_one_event():
    one, _ = _events()
    admin_user, _ = _member("admin@samaj.test", "Admin", RoleAssignment.Role.ADMIN)
    _, helper = _member("helper@samaj.test", "Helper")
    client = _client(admin_user)

    def assign(role: str, scope=None):  # noqa: ANN001, ANN202
        body = {"member_id": str(helper.id), "role": role, "scope_festival_id": scope}
        return client.post("/api/v1/admin/roles/", body, format="json")

    res = assign("ORGANIZER", str(one.id))
    assert res.status_code == 201
    assert res.data["scope_festival_id"] == str(one.id)
    assert assign("EDITOR", str(one.id)).status_code == 201  # sends news only (spec 013)
    assert assign("ADMIN", str(one.id)).status_code == 400
    assert assign("JUDGE", "00000000-0000-0000-0000-000000000000").status_code == 400
    assert assign("SCORER", str(one.id)).status_code == 201
    # The member page shows the scope on each role.
    member = next(m for m in client.get("/api/v1/admin/members/").data if m["id"] == str(helper.id))
    assert {r["scope_festival_id"] for r in member["roles"]} == {str(one.id)}
