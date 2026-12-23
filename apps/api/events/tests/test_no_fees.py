"""Spec 045: the site does not mention fees, and forgets what it stored about them."""

from __future__ import annotations

import importlib
import json
import re
from typing import Any

import pytest
from django.apps import apps
from drf_spectacular.generators import SchemaGenerator
from openpyxl import load_workbook
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from core.models import HistoryEntry, SiteSettings
from events.models import (
    ActivityModule,
    EventRegistration,
    Festival,
    RegistrationRequest,
    TalentNomination,
)
from events.services.paperwork import VALID_DOC_TYPES
from events.services.people_list import people_list_xlsx
from events.services.registration_excel import export_registration_template_xlsx
from events.tests.test_registration_release_a import (  # noqa: F401
    SOLO,
    _clear_cache,
    _client,
    _game,
    _send,
    fest,
)

pytestmark = pytest.mark.django_db
MONEY = re.compile(
    r"(?<![a-z])(fees?|payments?|paid|payable|cash|money|amounts?|rupees?|waive[a-z]*)(?![a-z])"
    r"|₹|शुल्क|भुगतान|नकद|राशि|रुपये",
    re.IGNORECASE,
)


ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def _words(text: str) -> set[str]:
    """Without the ids of records, which are random and now and then hold "fee"."""
    return {m.group(0) for m in MONEY.finditer(ID.sub("", text))}


def test_no_answer_and_no_field_of_the_server_is_about_money() -> None:
    schema = SchemaGenerator().get_schema(request=None, public=True)
    assert _words(json.dumps(schema, ensure_ascii=False, default=str)) == set()


def test_the_pages_of_an_event_say_nothing_about_money(fest: Festival) -> None:  # noqa: F811
    staff, me = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    cat = _game(fest, "Alpha")[SOLO]
    sent = _send(fest, cat)
    assert sent.status_code == 201
    EventRegistration.objects.create(category=cat, member=me)
    base = f"/api/v1/festivals/{fest.slug}/"
    everyone = ["", "offline-bundle/", "participant-sheet/", "intake/options/"]
    code = sent.json()["reference_code"]
    for client, paths in (
        (APIClient(), [*everyone, f"intake/status/{code}/"]),
        (staff, [*everyone, "my-sheet-status/", "people/", "readiness/", "intake/people/"]),
    ):
        for path in paths:
            res = client.get(base + path)
            assert res.status_code == 200, path
            assert _words(res.content.decode()) == set(), path
    assert _words(sent.content.decode()) == set()
    for doc_type in VALID_DOC_TYPES:
        res = staff.get(f"{base}paperwork-pack/", {"doc_type": doc_type})
        assert res.status_code == 200 and _words(res.content.decode()) == set(), doc_type


def test_the_excel_sheets_have_no_money_column(fest: Festival) -> None:  # noqa: F811
    import io

    _send(fest, _game(fest, "Alpha")[SOLO])
    for data in (people_list_xlsx(fest), export_registration_template_xlsx(fest)):
        for sheet in load_workbook(io.BytesIO(data)):
            for row in sheet.iter_rows(values_only=True):
                assert _words(" ".join(str(v) for v in row if v is not None)) == set(), sheet.title


def test_the_old_addresses_are_gone(fest: Festival) -> None:  # noqa: F811
    staff, me = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    base = f"/api/v1/festivals/{fest.slug}"
    assert staff.get(f"{base}/cash-sheet/").status_code == 404
    assert staff.post(f"{base}/people/fee-waivers/", {}, format="json").status_code == 404
    assert staff.delete(f"{base}/people/fee-waivers/{me.pk}/").status_code == 404


def test_a_page_opened_before_the_update_can_still_save(fest: Festival) -> None:  # noqa: F811
    """FR-005: an old fee value is ignored, and the rest is saved."""
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    module = _game(fest, "Alpha")[SOLO].module
    old: dict[str, Any] = {"entry_fee_amount": 150, "fee_billing_basis_override": "PER_ENTRY"}
    res = staff.patch(f"/api/v1/modules/{module.pk}/", {**old, "name": "Alpha Two"}, format="json")
    assert (res.status_code, res.json()["name"]) == (200, "Alpha Two")
    res = staff.patch(
        f"/api/v1/festivals/{fest.slug}/",
        {"fee_instructions": "Pay at the desk", "venue": "New ground"},
        format="json",
    )
    assert (res.status_code, res.json()["venue"]) == (200, "New ground")
    assert "desk" not in res.content.decode()


def test_the_history_forgets_amounts_and_reasons() -> None:
    def entry(action: str, changes: dict[str, Any]) -> HistoryEntry:
        return HistoryEntry.objects.create(action=action, target_type="module", changes=changes)

    entry("fee_waiver.given", {"festival": "Meet", "reason": "STUDIES"})
    entry("module.settings_changed", {"entry_fee_amount": [100, 150]})
    both = entry(
        "module.settings_changed", {"entry_fee_amount": [100, 150], "on_entry_form": [True, False]}
    )
    untouched = entry("people.joined", {"names": ["A", "B"]})
    old = entry("invoice.marked_paid", {"amount": 100, "number": "X"})

    site = SiteSettings.objects.get_or_create(pk=1)[0]
    site.purpose_en = (
        "Hello. The platform does not collect any fees and does not decide anything about an event."
    )
    site.purpose_hi = "यह मंच कोई शुल्क नहीं लेता और आयोजन से जुड़ा कोई निर्णय नहीं करता।"
    site.save()

    importlib.import_module("core.migrations.0005_no_fees").forward(apps, None)

    left = {h.pk: h.changes for h in HistoryEntry.objects.all()}
    assert left == {
        both.pk: {"on_entry_form": [True, False]},
        untouched.pk: {"names": ["A", "B"]},
        old.pk: {"number": "X"},
    }
    site.refresh_from_db()
    assert site.purpose_en == "Hello. The platform does not decide anything about an event."
    assert _words(site.purpose_hi) == set() and site.purpose_hi.startswith("यह मंच आयोजन")


def test_the_note_about_an_old_fee_change_is_removed(fest: Festival) -> None:  # noqa: F811
    module = _game(fest, "Alpha")[SOLO].module
    ActivityModule.objects.filter(pk=module.pk).update(
        field_updated_at={"entry_fee_amount": "2026-12-01T00:00:00Z", "name": "x"}
    )
    importlib.import_module("events.migrations.0043_no_fees").forget_fee_stamps(apps, None)
    module.refresh_from_db()
    assert module.field_updated_at == {"name": "x"}


def test_a_nomination_follows_the_person_when_a_sign_up_joins_them(
    fest: Festival,  # noqa: F811
) -> None:
    """This used to travel with the "no fee" mark."""
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    assert _send(fest, _game(fest, "Alpha")[SOLO]).status_code == 201
    guest = MemberProfile.objects.get(full_name="Asha Rao")
    known = MemberProfile.objects.create(full_name="Asha R. Rao")
    nom = TalentNomination.objects.create(
        festival=fest, reference_code="N1", achievement_title="First", linked_member=guest
    )
    req = RegistrationRequest.objects.get()
    res = staff.post(
        f"/api/v1/requests/{req.pk}/merge/", {"target_member_id": str(known.pk)}, format="json"
    )
    assert res.status_code == 200, res.content
    nom.refresh_from_db()
    assert nom.linked_member_id == known.pk
