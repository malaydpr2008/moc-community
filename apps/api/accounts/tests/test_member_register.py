"""Spec 010 Part A: Member managers add, edit, delete and restore member cards, with history."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment, User
from accounts.services.phones import normalize_phone
from accounts.services.roles import assign_role
from core.models import HistoryEntry


def _person(email: str, name: str, role: str | None = None):  # noqa: ANN202
    user = User.objects.create_user(email=email)
    profile = MemberProfile.objects.create(user=user, full_name=name)
    if role:
        assign_role(profile, role)
    client = APIClient()
    client.force_authenticate(user=user)
    return client, profile


def _push(client: APIClient, entity_id: str, payload: dict, base_version: int = 0):  # noqa: ANN202
    mutation = {
        "mutation_id": str(uuid.uuid4()),
        "entity_type": "MemberProfile",
        "entity_id": entity_id,
        "operation": "UPSERT",
        "base_version": base_version,
        "payload": payload,
        "field_timestamps": {k: "2026-12-19T10:00:00Z" for k in payload},
    }
    res = client.post("/api/v1/sync/push/", {"mutations": [mutation]}, format="json")
    assert res.status_code == 200
    return res.json()["results"][0]


def test_phone_written_many_ways():
    for raw in ("98765 43210", "09876543210", "919876543210", "+91 98765-43210", "9876543210.0"):
        assert normalize_phone(raw, "91") == "+919876543210", raw
    assert normalize_phone("", "91") == ""
    assert normalize_phone("12345", "91") is None
    assert normalize_phone("+44 20 7946 0958", "91") == "+442079460958"


@pytest.mark.django_db
def test_member_manager_adds_full_card_offline_and_edits_it_with_history():
    manager, manager_profile = _person(
        "mm@samaj.test", "Manager", RoleAssignment.Role.MEMBER_MANAGER
    )
    card_id = str(uuid.uuid4())
    result = _push(
        manager,
        card_id,
        {
            "full_name": "Ramesh Kumar",
            "phone": "+919876543210",
            "email": "Ramesh@Example.com",
            "gender": "MALE",
            "date_of_birth": "1980-05-01",
            "address": "Main road",
            "work_occupation": "Farmer",
            "is_guest_profile": True,
        },
    )
    assert result["status"] == "APPLIED", result
    card = MemberProfile.objects.get(pk=card_id)
    assert (card.email, card.age_group, card.added_by_id) == (
        "ramesh@example.com",
        "SENIOR_45_PLUS",
        manager_profile.pk,
    )
    assert card.claim_code

    result = _push(
        manager, card_id, {"address": "New road", "work_occupation": "Teacher"}, base_version=1
    )
    assert result["status"] == "APPLIED", result
    edit = HistoryEntry.objects.get(action="member.edit")
    assert edit.changes == {"address": "changed", "work_occupation": ["Farmer", "Teacher"]}
    assert edit.actor_name == "Manager"
    assert HistoryEntry.objects.filter(action="member.add", target_id=card_id).exists()

    # The member manager sees the card with private details; a journalist cannot list members.
    listed = manager.get("/api/v1/admin/members/?q=Ramesh").json()
    assert listed[0]["phone"] == "+919876543210"
    assert listed[0]["signed_in"] is False
    writer, _ = _person("ed@samaj.test", "Writer", RoleAssignment.Role.JOURNALIST)
    assert writer.get("/api/v1/admin/members/").status_code == 403
    assert writer.get("/api/v1/admin/members/check/?phone=9876543210").status_code == 403
    # Member managers have workspace access but cannot give roles.
    assert manager.get("/api/v1/auth/session/").json()["has_workspace_access"] is True
    res = manager.post(
        "/api/v1/admin/roles/", {"member_id": card_id, "role": "SCORER"}, format="json"
    )
    assert res.status_code == 403


@pytest.mark.django_db
def test_signed_in_members_email_is_not_changed_by_staff():
    manager, _ = _person("mm@samaj.test", "Manager", RoleAssignment.Role.MEMBER_MANAGER)
    _, member = _person("member@samaj.test", "Member")
    result = _push(
        manager, str(member.pk), {"email": "other@x.test", "address": "Here"}, base_version=1
    )
    assert result["status"] == "APPLIED"
    member.refresh_from_db()
    assert (member.email, member.address) == ("member@samaj.test", "Here")


@pytest.mark.django_db
def test_duplicate_check_by_phone_or_name_and_birth_date():
    manager, _ = _person("mm@samaj.test", "Manager", RoleAssignment.Role.MEMBER_MANAGER)
    card = MemberProfile.objects.create(
        full_name="Sita Devi",
        phone="+919876543210",
        date_of_birth="1990-01-02",
        is_guest_profile=True,
    )
    found = manager.get("/api/v1/admin/members/check/?phone=098765%2043210").json()
    assert [m["id"] for m in found] == [str(card.pk)]
    found = manager.get(
        "/api/v1/admin/members/check/?name=sita%20devi&date_of_birth=1990-01-02"
    ).json()
    assert [m["id"] for m in found] == [str(card.pk)]
    assert (
        manager.get(f"/api/v1/admin/members/check/?phone=9876543210&exclude={card.pk}").json() == []
    )
    assert (
        manager.get("/api/v1/admin/members/check/?name=Sita%20Devi").json() == []
    )  # name alone is not enough


@pytest.mark.django_db
def test_delete_unlinked_card_and_admin_restores_within_30_days():
    manager, _ = _person("mm@samaj.test", "Manager", RoleAssignment.Role.MEMBER_MANAGER)
    admin, _ = _person("admin@samaj.test", "Admin", RoleAssignment.Role.ADMIN)
    _, member = _person("member@samaj.test", "Member")
    card = MemberProfile.objects.create(
        full_name="Walk In", is_guest_profile=True, phone="+919000000001"
    )

    assert manager.get(f"/api/v1/admin/members/{card.pk}/").json()["full_name"] == "Walk In"
    assert manager.delete(f"/api/v1/admin/members/{member.pk}/").status_code == 400  # signed in
    assert manager.delete(f"/api/v1/admin/members/{card.pk}/").status_code == 204
    assert all(m["id"] != str(card.pk) for m in manager.get("/api/v1/admin/members/").json())
    assert manager.get(f"/api/v1/admin/members/{card.pk}/").status_code == 404
    assert manager.get("/api/v1/admin/members/check/?phone=9000000001").json() == []
    assert manager.get("/api/v1/admin/members/?deleted=1").status_code == 403
    assert [m["id"] for m in admin.get("/api/v1/admin/members/?deleted=1").json()] == [str(card.pk)]
    # A deleted card cannot be edited through sync.
    assert (
        _push(manager, str(card.pk), {"address": "x"}, base_version=5)["status"]
        == "REJECTED_FORBIDDEN"
    )

    assert manager.post(f"/api/v1/admin/members/{card.pk}/restore/").status_code == 403
    assert admin.post(f"/api/v1/admin/members/{card.pk}/restore/").status_code == 200
    card.refresh_from_db()
    assert card.deleted_at is None

    card.deleted_at = timezone.now() - timedelta(days=31)
    card.save()
    assert admin.post(f"/api/v1/admin/members/{card.pk}/restore/").status_code == 404

    actions = [h["action"] for h in admin.get(f"/api/v1/admin/history/?target_id={card.pk}").json()]
    assert actions == ["member.restore", "member.delete"]
    assert manager.get("/api/v1/admin/history/").status_code == 403


@pytest.mark.django_db
def test_role_changes_are_recorded():
    admin, _ = _person("admin@samaj.test", "Admin", RoleAssignment.Role.ADMIN)
    _, helper = _person("helper@samaj.test", "Helper")
    res = admin.post(
        "/api/v1/admin/roles/",
        {"member_id": str(helper.pk), "role": "MEMBER_MANAGER"},
        format="json",
    )
    assert res.status_code == 201
    assert admin.delete(f"/api/v1/admin/roles/{res.json()['id']}/").status_code == 204
    entries = admin.get("/api/v1/admin/history/?action=role").json()
    assert [(e["action"], e["changes"]["role"]) for e in entries] == [
        ("role.remove", "MEMBER_MANAGER"),
        ("role.add", "MEMBER_MANAGER"),
    ]


@pytest.mark.django_db
def test_a_name_the_person_wrote_counts_even_if_it_equals_the_email():
    client, person = _person("asha@example.test", "Asha")

    def given() -> bool:
        client.force_authenticate(user=User.objects.get(pk=person.user_id))
        return client.get("/api/v1/auth/session/").json()["profile"]["name_given"]

    assert given() is False
    _push(client, str(person.pk), {"phone": "+919800000001"}, person.version)
    assert given() is False
    person.refresh_from_db()
    _push(client, str(person.pk), {"full_name": "Asha"}, person.version)
    assert given() is True
