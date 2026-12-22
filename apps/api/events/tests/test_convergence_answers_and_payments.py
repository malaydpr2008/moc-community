"""Spec 028 Phase 14: readable answers, payment warnings and what a repeated entry leaves behind."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.utils import timezone

from events.models import (
    ActivityModule,
    ActivityType,
    EntryPaymentStatus,
    EventCategory,
    EventRegistration,
    RegistrationRequest,
    Team,
    TeamGame,
    TeamMember,
)
from events.services import intake
from events.services import teams as teams_svc
from events.services.setup import set_activities
from events.services.sync_handlers import RegistrationRequestSyncHandler
from events.services.team_entries import change_entry_squad
from events.tests.intake_client import IntakeClient
from events.tests.test_moves_and_rejoins import (
    BASES,
    PER_ACTIVITY,
    PER_ENTRY,
    PROMPT,
    _entry,
    _guest,
    _pay,
    _row,
)
from events.tests.test_receipt_gaps import _cat, _open, _pair, _sign_up
from events.tests.test_registration_excel import _user_client

pytestmark = pytest.mark.django_db
WITHDRAWN = EventRegistration.Status.WITHDRAWN


@pytest.fixture
def env() -> dict[str, Any]:
    return _open(PER_ENTRY)


def _ask(env: dict[str, Any], cat: str, **prompt: Any) -> None:
    module = env["cats"][cat].module
    module.intake_prompts = [{**PROMPT, "required": False, **prompt}]
    module.save()


def _created(request: RegistrationRequest) -> EventRegistration:
    return EventRegistration.objects.get(pk=request.created_registration_ids[0])


# --- T073: the label of a chosen answer ----------------------------------------------------------


def test_chosen_answers_carry_both_labels_and_stay_private(env: dict[str, Any]) -> None:
    solo = _cat(env, "SOLO")
    reg = _entry(env, solo, _guest("Ax One", "9876500013"), custom_intake_responses={"size": "l"})
    url = f"/api/v1/festivals/{env['festival'].slug}/participant-sheet/"

    _ask(env, solo)
    answer = _row(env, reg)["staff_fields"]["custom_intake_responses"][0]
    assert (answer["value"], answer["value_label"], answer["value_label_hi"]) == (
        "l",
        "Large",
        "बड़ा",
    )
    public = IntakeClient().get(url).content.decode()
    assert "Large" not in public and "बड़ा" not in public

    _ask(env, solo, is_public=True)
    row = next(
        r for r in IntakeClient().get(url).json()["rows"] if r["registration_id"] == str(reg.id)
    )
    assert row["public_intake_responses"][0]["value_label_hi"] == "बड़ा"

    # The option was removed later: the stored value is all there is to show.
    _ask(env, solo, choices=[{"value": "s", "label": "Small", "label_hi": "छोटा"}])
    answer = _row(env, reg)["staff_fields"]["custom_intake_responses"][0]
    assert (answer["value"], answer["value_label"], answer["value_label_hi"]) == ("l", "", "")


# --- T074: warn before a paid entry is removed ---------------------------------------------------


@pytest.mark.parametrize("status", ["VERIFIED", "PENDING"])
def test_undo_asks_before_removing_a_paid_entry(env: dict[str, Any], status: str) -> None:
    request = _sign_up(env, _cat(env, "SOLO"))
    reg = _created(request)
    _pay(env, reg, "PAY-A", status)
    url = f"/api/v1/requests/{request.id}/undo/"

    res = env["client"].post(url, {}, format="json")
    assert res.status_code == 409
    assert res.json()["code"] == "payment_exists"
    assert res.json()["has_verified"] is (status == "VERIFIED")
    assert res.json()["entry_name"] == "Zed First"
    reg.refresh_from_db()
    request.refresh_from_db()
    assert (reg.status, request.status) == ("REGISTERED", "AUTO_ADDED")

    res = env["client"].post(url, {"confirm_payment": True}, format="json")
    assert res.status_code == 200, res.content
    reg.refresh_from_db()
    assert reg.status == WITHDRAWN
    assert EntryPaymentStatus.objects.get(registration=reg).status == status


def test_undo_of_an_unpaid_entry_needs_no_extra_step(env: dict[str, Any]) -> None:
    request = _sign_up(env, _cat(env, "SOLO"))
    res = env["client"].post(f"/api/v1/requests/{request.id}/undo/", {}, format="json")
    assert res.status_code == 200, res.content
    assert not EventRegistration.objects.filter(pk=request.created_registration_ids[0]).exists()


def _correction(env: dict[str, Any]) -> RegistrationRequest:
    return RegistrationRequest.objects.create(
        festival=env["festival"],
        reference_code=f"REG-{uuid.uuid4().hex[:6]}",
        request_type=RegistrationRequest.RequestType.CORRECTION,
        status=RegistrationRequest.Status.WAITING,
        full_name="Ax One",
        items=[],
    )


def test_a_correction_asks_before_removing_a_paid_entry(env: dict[str, Any]) -> None:
    person = _guest("Ax One", "9876500013")
    reg = _entry(env, _cat(env, "SOLO"), person)
    _pay(env, reg, "PAY-A")
    request = _correction(env)
    url = f"/api/v1/requests/{request.id}/apply-correction/"
    body = {"target_member_id": str(person.id), "remove_registration_ids": [str(reg.id)]}

    res = env["client"].post(url, body, format="json")
    assert (res.status_code, res.json()["code"]) == (409, "payment_exists")
    reg.refresh_from_db()
    assert reg.status == "REGISTERED"

    res = env["client"].post(url, {**body, "confirm_payment": True}, format="json")
    assert res.status_code == 200, res.content
    reg.refresh_from_db()
    assert reg.status == WITHDRAWN


def test_an_offline_undo_is_refused_until_confirmed(env: dict[str, Any]) -> None:
    request = _sign_up(env, _cat(env, "SOLO"))
    reg = _created(request)
    _pay(env, reg, "PAY-A")
    handler = RegistrationRequestSyncHandler()

    def push(**extra: Any) -> dict[str, Any]:
        fields = handler.validate_fields({"action": "undo", **extra})
        return handler.apply_command(env["admin"], request, uuid.uuid4(), request.version, fields)

    refused = push()
    assert (refused["status"], refused["error_code"]) == ("REJECTED_INVALID", "payment_exists")
    assert push(confirm_payment="false")["error_code"] == "payment_exists"
    assert push(confirm_payment=True)["status"] == "APPLIED"
    reg.refresh_from_db()
    assert reg.status == WITHDRAWN


def test_a_merge_asks_when_a_partners_payment_is_on_the_repeated_entry(env: dict[str, Any]) -> None:
    request = _sign_up(env, _cat(env, "DOUBLES"), partner_mode="NAMED", partner_name="Pb Two")
    reg = _created(request)
    partner = _guest("Pb Real", "9876500015")
    TeamMember.objects.filter(team=reg.team).exclude(member=request.matched_member).update(
        member=partner, guest_name=""
    )
    _pay(env, reg, "PAY-A", member=partner)
    person = _guest("Zed Real", "9876500012")
    kept = _pair(env, person, "Other Partner")
    url = f"/api/v1/requests/{request.id}/merge/"
    body = {"target_member_id": str(person.id)}

    res = env["client"].post(url, body, format="json")
    assert (res.status_code, res.json()["code"]) == (409, "payment_exists")

    res = env["client"].post(url, {**body, "confirm_payment": True}, format="json")
    assert res.status_code == 200, res.content
    reg.refresh_from_db()
    kept.refresh_from_db()
    assert (reg.status, kept.status) == (WITHDRAWN, "REGISTERED")
    assert EntryPaymentStatus.objects.get(member=partner).registration_id == reg.pk
    assert set(reg.team.members.values_list("member_id", flat=True)) == {person.pk, partner.pk}


# --- T076: answers of a repeated entry -----------------------------------------------------------


@pytest.mark.parametrize("own", ["", "s"])
def test_a_merge_keeps_the_answers_of_a_repeated_entry(env: dict[str, Any], own: str) -> None:
    solo = _cat(env, "SOLO")
    _ask(env, solo)
    request = _sign_up(env, solo)
    accepted = timezone.now()
    EventRegistration.objects.filter(pk=request.created_registration_ids[0]).update(
        custom_intake_responses={"size": "l"}, rules_declaration_accepted_at=accepted
    )
    person = _guest("Zed Real", "9876500012")
    kept = _entry(env, solo, person, custom_intake_responses={"size": own}, notes="Old note")

    intake.merge_request(request.pk, actor=env["admin"], target_member_id=person.pk)

    kept.refresh_from_db()
    assert kept.custom_intake_responses == {"size": own or "l"}
    assert kept.rules_declaration_accepted_at == accepted
    assert kept.notes.startswith("Old note")
    assert ("Zed First – Kit size: Large" in kept.notes) is bool(own)
    sheet = f"/api/v1/festivals/{env['festival'].slug}/participant-sheet/"
    assert "Kit size" not in IntakeClient().get(sheet).content.decode()


def test_a_merge_into_a_pair_keeps_answers_and_notes_who_accepted(env: dict[str, Any]) -> None:
    doubles = _cat(env, "DOUBLES")
    _ask(env, doubles)
    request = _sign_up(env, doubles, partner_mode="NAMED", partner_name="Pb Two")
    EventRegistration.objects.filter(pk=request.created_registration_ids[0]).update(
        custom_intake_responses={"size": "l"}, rules_declaration_accepted_at=timezone.now()
    )
    person = _guest("Zed Real", "9876500012")
    kept = _pair(env, person, "Other Partner")

    intake.merge_request(request.pk, actor=env["admin"], target_member_id=person.pk)

    kept.refresh_from_db()
    assert kept.custom_intake_responses == {"size": "l"}
    assert kept.rules_declaration_accepted_at is None
    assert "Rules accepted by Zed First" in kept.notes


# --- T077: a list with payments stays ------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "code"), [("VERIFIED", 409), ("PENDING", 409), ("REJECTED", 204), (None, 204)]
)
def test_a_list_with_a_withdrawn_paid_entry_is_not_deleted(
    env: dict[str, Any], status: str | None, code: int
) -> None:
    module = env["cats"][_cat(env, "SOLO")].module
    cat = EventCategory.objects.create(module=module, name="Extra list", entry_type="SOLO")
    reg = EventRegistration.objects.create(
        category=cat, member=_guest("Ax One", "9876500013"), status=WITHDRAWN
    )
    if status:
        _pay(env, reg, "PAY-A", status)
    res = env["client"].delete(f"/api/v1/categories/{cat.id}/")
    assert res.status_code == code, res.content
    if code == 409:
        assert res.json()["code"] == "has_payments"
        assert EntryPaymentStatus.objects.filter(registration=reg).exists()


# --- T081: a payment comes back when the person joins an entry that exists -----------------------


def test_payment_returns_when_staff_change_the_people_in_a_pair(env: dict[str, Any]) -> None:
    doubles = _cat(env, "DOUBLES")
    first, back = _guest("Ax One", "9876500013"), _guest("Bx Two", "9876500014")
    old = _entry(env, doubles, back, status=WITHDRAWN)
    _pay(env, old, "PAY-A")
    pair = _pair(env, first, "Someone")
    res = env["client"].patch(
        f"/api/v1/registrations/{pair.id}/",
        {"teammates": [{"member_id": str(first.id)}, {"member_id": str(back.id)}]},
        format="json",
    )
    assert res.status_code == 200, res.content
    assert EntryPaymentStatus.objects.get(member=back).registration_id == pair.pk


def test_payment_returns_when_a_team_entry_changes_its_squad(env: dict[str, Any]) -> None:
    game = TeamGame.objects.first()
    assert game is not None
    lasting = teams_svc.create_team(env["admin"], game, {"name": "Blue Side"})
    first, back = _guest("Ax One", "9876500013"), _guest("Bx Two", "9876500014")
    for person in (first, back):
        teams_svc.add_player(env["admin"], lasting, member=person)
    module = env["cats"][_cat(env, "SOLO")].module
    cat = EventCategory.objects.create(module=module, name="Team list", entry_type="TEAM")
    old = EventRegistration.objects.create(category=cat, member=back, status=WITHDRAWN)
    _pay(env, old, "PAY-A")
    team = Team.objects.create(category=cat, name="Blue Side", lasting_team=lasting)
    TeamMember.objects.create(team=team, member=first)
    entry = EventRegistration.objects.create(category=cat, team=team)

    change_entry_squad(env["admin"], entry, [{"member_id": first.pk}, {"member_id": back.pk}])
    assert EntryPaymentStatus.objects.get(member=back).registration_id == entry.pk


# --- T082: a game with payments stays ------------------------------------------------------------


@pytest.mark.parametrize("basis", BASES)
@pytest.mark.parametrize(
    ("status", "code"), [("VERIFIED", 409), ("PENDING", 409), ("REJECTED", 204)]
)
def test_a_game_with_a_payment_is_not_deleted(basis: str, status: str, code: int) -> None:
    env = _open(basis)
    solo = _cat(env, "SOLO")
    module = env["cats"][solo].module
    _pay(env, _entry(env, solo, _guest("Ax One", "9876500013")), "PAY-A", status)
    res = env["client"].delete(f"/api/v1/modules/{module.id}/")
    assert res.status_code == code, res.content
    if code == 409:
        assert res.json()["code"] == "has_payments"
        assert EntryPaymentStatus.objects.filter(module=module).exists()


@pytest.mark.parametrize("paid", [True, False])
def test_unticking_a_game_keeps_a_payment_whose_entry_is_gone(paid: bool) -> None:
    env = _open(PER_ACTIVITY)
    fest = env["festival"]
    activity = ActivityType.objects.first()
    module = ActivityModule.objects.create(festival=fest, name="Extra", activity_type=activity)
    if paid:
        EntryPaymentStatus.objects.create(
            festival=fest, member=_guest("Ax One", "9876500013"), module=module, status="VERIFIED"
        )
    result = set_activities(fest, [])
    assert ActivityModule.objects.filter(pk=module.pk).exists() is paid
    assert (module.display_name in result["kept"]) is paid


# --- T083: private answers of a shared entry -----------------------------------------------------


def test_a_partner_does_not_see_private_answers(env: dict[str, Any]) -> None:
    client, me = _user_client("partner@example.test", "Partner Member", None)
    solo, doubles = _cat(env, "SOLO"), _cat(env, "DOUBLES")
    for cat in (solo, doubles):
        module = env["cats"][cat].module
        module.intake_prompts = [
            {**PROMPT, "required": False},
            {**PROMPT, "key": "open", "label": "Open one", "required": False, "is_public": True},
        ]
        module.save()
    answers = {"size": "l", "open": "s"}
    mine = _entry(env, solo, me, custom_intake_responses=answers)
    pair = _pair(env, _guest("Ax One", "9876500013"), me)
    pair.custom_intake_responses = answers
    pair.save()

    res = client.get(f"/api/v1/festivals/{env['festival'].slug}/my-sheet-status/")
    assert res.status_code == 200
    seen = {
        e["registration_id"]: [a["key"] for a in e["custom_intake_responses"]]
        for e in res.json()["my_entries"]
    }
    assert seen == {str(mine.pk): ["size", "open"], str(pair.pk): ["open"]}
