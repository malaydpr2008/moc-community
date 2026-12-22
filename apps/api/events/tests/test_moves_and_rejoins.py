"""Spec 028 (T066): answers when an entry changes game."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.guests import create_guest_profile
from events.models import (
    EventRegistration,
    Festival,
    RegistrationEditSuggestion,
)
from events.tests.test_registration_excel import (
    _setup_excel_festival,
    _user_client,
)

PER_ACTIVITY = Festival.FeeBillingBasis.PER_ACTIVITY
PER_ENTRY = Festival.FeeBillingBasis.PER_ENTRY
MOVES = ["direct", "site_form", "suggestion"]
PROMPT = {
    "key": "size",
    "label": "Kit size",
    "label_hi": "किट का नाप",
    "kind": "choice",
    "choices": [
        {"value": "s", "label": "Small", "label_hi": "छोटा"},
        {"value": "l", "label": "Large", "label_hi": "बड़ा"},
    ],
    "required": True,
    "is_public": False,
}


def _env(basis: str = PER_ENTRY) -> dict[str, Any]:
    env = _setup_excel_festival(slug="move-meet")
    fest = env["festival"]
    fest.fee_billing_basis = basis
    fest.save()
    for name, fee in (("chess", 100), ("carrom", 250), ("badminton", 100)):
        env[name].entry_fee_amount = fee
        env[name].save()
    client, admin = _user_client("mover@samaj.test", "Move Admin", RoleAssignment.Role.ADMIN)
    env.update(client=client, admin=admin)
    return env


def _guest(name: str, phone: str) -> MemberProfile:
    return create_guest_profile(full_name=name, phone=f"+91{phone}", gender="MALE")


def _entry(env: dict[str, Any], cat: str, member: MemberProfile, **extra: Any) -> EventRegistration:
    return EventRegistration.objects.create(category=env["cats"][cat], member=member, **extra)


def _row(env: dict[str, Any], reg: EventRegistration) -> dict[str, Any]:
    res = env["client"].get(f"/api/v1/festivals/{env['festival'].slug}/participant-sheet/")
    assert res.status_code == 200, res.content
    return next(r for r in res.json()["rows"] if r["registration_id"] == str(reg.id))


def _edit(env: dict[str, Any], reg: EventRegistration, payload: dict[str, Any]) -> None:
    res = env["client"].patch(
        f"/api/v1/festivals/{env['festival'].slug}/participant-sheet/{reg.id}/direct-edit/",
        payload,
        format="json",
    )
    assert res.status_code == 200, res.content


def _move(env: dict[str, Any], route: str, reg: EventRegistration, to: str) -> dict[str, Any]:
    target = str(env["cats"][to].id)
    if route == "suggestion":
        suggestion = RegistrationEditSuggestion.objects.create(
            reference_code=uuid.uuid4().hex[:10],
            festival=env["festival"],
            registration=reg,
            target_member=reg.member,
            proposed_changes={"category_id": target},
        )
        res = env["client"].post(
            f"/api/v1/edit-suggestions/{suggestion.id}/approve/", {}, format="json"
        )
        assert res.status_code == 200, res.content
    else:
        payload: dict[str, Any] = {"category_id": target}
        if route == "site_form":  # The form sends back every field it was opened with.
            staff = _row(env, reg)["staff_fields"]
            payload["notes"] = staff["notes"]
        _edit(env, reg, payload)
    reg.refresh_from_db()
    assert str(reg.category_id) == target
    return _row(env, reg)["staff_fields"]


# --- T066: another game asks its own questions ---------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("route", MOVES)
def test_answers_and_rules_do_not_carry_to_another_game(route: str) -> None:
    env = _env()
    env["chess"].intake_prompts = [PROMPT]
    env["chess"].save()
    # The new game uses the same question key, but shows its answers to everyone.
    env["carrom"].intake_prompts = [{**PROMPT, "label": "Table side", "is_public": True}]
    env["carrom"].save()
    reg = _entry(
        env,
        "c_mix_open_s",
        _guest("Mover One", "9876821001"),
        custom_intake_responses={"size": "l"},
        rules_declaration_accepted_at=timezone.now(),
        notes="Needs an early slot",
    )
    staff = _move(env, route, reg, "ca_mix_open_s")
    assert reg.rules_declaration_accepted_at is None and reg.custom_intake_responses == {}
    assert staff["custom_intake_responses"] == []
    for part in ("Needs an early slot", "Chess", "Kit size: Large", "rules accepted"):
        assert part in staff["notes"]
    public = APIClient().get(f"/api/v1/festivals/{env['festival'].slug}/participant-sheet/")
    text = public.content.decode()
    assert str(reg.id) in text
    for private in ("Kit size", "Large", "Table side", "rules accepted", "early slot"):
        assert private not in text


@pytest.mark.django_db
@pytest.mark.parametrize("route", MOVES)
def test_answers_and_rules_stay_inside_the_same_game(route: str) -> None:
    env = _env()
    env["chess"].intake_prompts = [PROMPT]
    env["chess"].save()
    accepted = timezone.now()
    reg = _entry(
        env,
        "c_mix_open_s",
        _guest("Mover One", "9876821001"),
        custom_intake_responses={"size": "l"},
        rules_declaration_accepted_at=accepted,
    )
    _move(env, route, reg, "c_men_open_s")
    assert reg.custom_intake_responses == {"size": "l"}
    assert reg.rules_declaration_accepted_at == accepted
    assert reg.notes == ""
