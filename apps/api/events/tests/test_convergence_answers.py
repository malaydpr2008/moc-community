"""Spec 028 Phase 14: readable answers and what a repeated entry leaves behind."""

from __future__ import annotations

from typing import Any

import pytest
from django.utils import timezone

from events.models import (
    EventRegistration,
    RegistrationRequest,
)
from events.services import intake
from events.tests.intake_client import IntakeClient
from events.tests.test_moves_and_rejoins import (
    PER_ENTRY,
    PROMPT,
    _entry,
    _guest,
    _row,
)
from events.tests.test_offline_copies import _cat, _open, _pair, _sign_up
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


# --- T074: taking back a sign-up ----------------------------------------------------------------


def test_undo_needs_no_extra_step(env: dict[str, Any]) -> None:
    request = _sign_up(env, _cat(env, "SOLO"))
    res = env["client"].post(f"/api/v1/requests/{request.id}/undo/", {}, format="json")
    assert res.status_code == 200, res.content
    assert not EventRegistration.objects.filter(pk=request.created_registration_ids[0]).exists()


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
