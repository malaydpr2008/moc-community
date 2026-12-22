"""Specs 027/028: offline copies, merged sign-ups, late edits, named partners and shared entries."""

from __future__ import annotations

import io
import json
import re
from datetime import date
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import get_resolver
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import MemberProfile
from core.offline_copies import MAY_KEEP, NEVER_KEEP, SAME_FOR_EVERYONE, VISITORS_ONLY
from events.models import (
    EntryPaymentStatus,
    EventRegistration,
    PaymentReceipt,
    PaymentReceiptTarget,
    RegistrationEditSuggestion,
    Team,
    TeamMember,
)
from events.services import intake
from events.services.payment_receipts import (
    approve_payment_receipt,
    list_festival_payment_receipts,
)
from events.tests.test_moves_and_rejoins import (
    BASES,
    PER_ACTIVITY,
    PER_ENTRY,
    _entry,
    _env,
    _guest,
    _pay,
    _row,
)
from events.tests.test_registration_excel import _user_client

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("photo_payments")]


@pytest.fixture(autouse=True)
def _media(settings: Any, tmp_path: Any) -> None:
    settings.MEDIA_ROOT = tmp_path


def _cat(env: dict[str, Any], entry_type: str) -> str:
    return next(k for k, c in env["cats"].items() if c.entry_type == entry_type)


def _open(basis: str = PER_ACTIVITY) -> dict[str, Any]:
    env = _env(basis)
    env["festival"].public_intake_open = True
    env["festival"].is_published = True
    env["festival"].save()
    return env


def _sign_up(env: dict[str, Any], cat: str, **item: Any) -> Any:
    request, _ = intake.submit_intake(
        festival=env["festival"],
        data={
            "full_name": "Zed First",
            "phone": "9876500011",
            "gender": "MALE",
            "approx_age": 30,
            "village_unit": "Village One",
            "father_or_spouse_name": "Father First",
            "items": [{"category_id": str(env["cats"][cat].id), **item}],
        },
    )
    assert request.status == "AUTO_ADDED", request.warnings
    return request


def _pair(env: dict[str, Any], *people: MemberProfile | str) -> EventRegistration:
    cat = env["cats"][_cat(env, "DOUBLES")]
    team = Team.objects.create(category=cat, name="The pair")
    for person in people:
        if isinstance(person, str):
            TeamMember.objects.create(team=team, guest_name=person)
        else:
            TeamMember.objects.create(team=team, member=person)
    return EventRegistration.objects.create(category=cat, team=team)


def _upload(env: dict[str, Any], *regs: EventRegistration, client: Any = None, **extra: Any) -> Any:
    buf = io.BytesIO()
    Image.new("RGB", (30, 30), "red").save(buf, "JPEG")
    return (client or APIClient()).post(
        f"/api/v1/festivals/{env['festival'].slug}/payment-receipts/",
        {
            "image": SimpleUploadedFile("a.jpg", buf.getvalue(), "image/jpeg"),
            "registration_ids": json.dumps([str(r.id) for r in regs]),
            **{k: json.dumps(v) for k, v in extra.items()},
        },
        format="multipart",
    )


def _shown(env: dict[str, Any], reg: EventRegistration) -> dict[str, str]:
    return {m["display_name"]: m["payment_status"] for m in _row(env, reg)["staff_members"]}


def _direct_edit(env: dict[str, Any], reg: EventRegistration, payload: dict[str, Any]) -> Any:
    return env["client"].patch(
        f"/api/v1/festivals/{env['festival'].slug}/participant-sheet/{reg.id}/direct-edit/",
        payload,
        format="json",
    )


# --- offline copies (027 FR-026/FR-035) ---------------------------------------------------------


def _api_paths() -> list[tuple[str, str]]:
    def walk(patterns: Any, prefix: str = "") -> Any:
        for p in patterns:
            path = prefix + str(p.pattern)
            if hasattr(p, "url_patterns"):
                yield from walk(p.url_patterns, path)
            else:
                view = getattr(p.callback, "view_class", None) or getattr(p.callback, "cls", None)
                yield path, getattr(view, "__name__", "")

    return [(p, v) for p, v in walk(get_resolver().url_patterns) if p.startswith("api/")]


def test_every_view_on_the_keep_lists_exists() -> None:
    known = {view for _, view in _api_paths()}
    assert (SAME_FOR_EVERYONE | VISITORS_ONLY) - known == set()
    assert SAME_FOR_EVERYONE.isdisjoint(VISITORS_ONLY)


@pytest.mark.parametrize("who", ["visitor", "member", "admin"])
def test_answers_a_phone_may_keep_hold_no_private_details(who: str) -> None:
    env = _open()
    fest, cat = env["festival"], env["cats"][_cat(env, "SOLO")]
    person = _guest("Ax One", "9876500013")
    person.father_or_spouse_name = "SECRET-father"
    person.district = "SECRET-district"
    person.address = "SECRET-address"
    person.email = "secret@example.test"
    person.date_of_birth = date(1991, 2, 3)
    person.save()
    reg = _entry(env, _cat(env, "SOLO"), person, notes="SECRET-notes")
    receipt = _pay(env, reg, "PAY-SECRET")
    receipt.transaction_note = "SECRET-transaction"
    receipt.save()

    client = {
        "visitor": APIClient,
        "member": lambda: _user_client("plain@example.test", "Plain Member", None)[0],
        "admin": lambda: env["client"],
    }[who]()
    client.raise_request_exception = False
    ids = {
        "slug": fest.slug,
        "category_id": str(cat.id),
        "registration_id": str(reg.id),
        "module_slug": cat.module.slug,
        "module_id": str(cat.module_id),
        "member_id": str(person.id),
        "receipt_id": str(receipt.id),
        "festival_id": str(fest.id),
    }
    kept = 0
    for path, _view in _api_paths():
        url = re.sub(r"<(?:\w+:)?(\w+)>", lambda m: ids.get(m.group(1), "zz"), path)
        res = client.get(f"/{url}")
        rule = res.headers.get("Cache-Control", "")
        assert rule, url
        if "public" not in rule:
            assert "no-store" in rule, (url, rule)
            continue
        kept += 1
        body = res.content.decode()
        for private in ("SECRET", "9876500013", "secret@", "1991-02-03"):
            assert private not in body, (url, private)
    assert kept > 15


def test_the_shared_sheet_address_is_kept_for_visitors_only() -> None:
    env = _open()
    url = f"/api/v1/festivals/{env['festival'].slug}/participant-sheet/"
    assert APIClient().get(url)["Cache-Control"] == MAY_KEEP
    assert env["client"].get(url)["Cache-Control"] == NEVER_KEEP
    assert APIClient().get("/api/v1/festivals/not-there/")["Cache-Control"] == NEVER_KEEP


# --- merged sign-ups (028 FR-002) ---------------------------------------------------------------


@pytest.mark.parametrize("basis", BASES)
@pytest.mark.parametrize("status", ["VERIFIED", "PENDING"])
@pytest.mark.parametrize("already_entered", [False, True])
def test_payment_follows_a_merged_sign_up(basis: str, status: str, already_entered: bool) -> None:
    env = _open(basis)
    solo = _cat(env, "SOLO")
    request = _sign_up(env, solo)
    reg = EventRegistration.objects.get(pk=request.created_registration_ids[0])
    receipt = _pay(env, reg, "PAY-A", status)
    suggestion = RegistrationEditSuggestion.objects.create(
        reference_code="EDIT-1",
        festival=env["festival"],
        registration=reg,
        target_member=reg.member,
        proposed_changes={"full_name": "Zed Real"},
    )
    person = _guest("Zed Real", "9876500012")
    kept = _entry(env, solo, person) if already_entered else reg

    intake.merge_request(request.pk, actor=env["admin"], target_member_id=person.pk)

    kept.refresh_from_db()
    assert kept.member_id == person.pk
    assert _row(env, kept)["staff_fields"]["payment_status"] == status
    suggestion.refresh_from_db()
    assert (suggestion.registration_id, suggestion.target_member_id) == (kept.pk, person.pk)
    if status == "PENDING":
        approve_payment_receipt(receipt.pk, actor=env["admin"])
        assert _row(env, kept)["staff_fields"]["payment_status"] == "VERIFIED"
    assert set(EntryPaymentStatus.objects.values_list("member_id", flat=True)) == {person.pk}


@pytest.mark.parametrize("basis", BASES)
def test_payment_follows_a_merged_pair_sign_up(basis: str) -> None:
    env = _open(basis)
    request = _sign_up(env, _cat(env, "DOUBLES"), partner_mode="NAMED", partner_name="Pb Two")
    reg = EventRegistration.objects.get(pk=request.created_registration_ids[0])
    _pay(env, reg, "PAY-A", member=request.matched_member)
    person = _guest("Zed Real", "9876500012")
    intake.merge_request(request.pk, actor=env["admin"], target_member_id=person.pk)
    assert _shown(env, reg) == {"Zed Real": "VERIFIED", "Pb Two": "UNVERIFIED"}


def test_a_better_payment_of_the_member_is_not_replaced() -> None:
    env = _open(PER_ACTIVITY)
    solo = _cat(env, "SOLO")
    request = _sign_up(env, solo)
    reg = EventRegistration.objects.get(pk=request.created_registration_ids[0])
    _pay(env, reg, "PAY-A", "REJECTED")
    person = _guest("Zed Real", "9876500012")
    kept = _entry(env, solo, person)
    _pay(env, kept, "PAY-B")
    intake.merge_request(request.pk, actor=env["admin"], target_member_id=person.pk)
    assert _row(env, kept)["staff_fields"]["payment_status"] == "VERIFIED"


# --- edit forms opened before an approval (028 FR-002) ------------------------------------------


@pytest.mark.parametrize("basis", BASES)
def test_a_late_payment_edit_is_refused_and_saves_nothing(basis: str) -> None:
    env = _open(basis)
    person = _guest("Ax One", "9876500013")
    reg = _entry(env, _cat(env, "SOLO"), person)
    receipt = _pay(env, reg, "PAY-A", "PENDING")
    approve_payment_receipt(receipt.pk, actor=env["admin"])

    late = _direct_edit(
        env,
        reg,
        {"full_name": "Changed", "payment_status": "REJECTED", "payment_status_seen": "PENDING"},
    )
    assert late.status_code == 409
    assert late.json()["code"] == "payment_changed"
    person.refresh_from_db()
    assert person.full_name == "Ax One"
    assert _row(env, reg)["staff_fields"]["payment_status"] == "VERIFIED"

    # A name fix sends no payment fields, so the approval stays.
    assert _direct_edit(env, reg, {"full_name": "Ax Fixed"}).status_code == 200
    assert _row(env, reg)["staff_fields"]["payment_status"] == "VERIFIED"

    known = {"payment_status": "REJECTED", "payment_status_seen": "VERIFIED"}
    assert _direct_edit(env, reg, known).status_code == 200
    assert _row(env, reg)["staff_fields"]["payment_status"] == "REJECTED"


# --- partners known only by name (028 FR-002, FR-003) -------------------------------------------


@pytest.mark.parametrize("basis", BASES)
def test_a_partner_known_only_by_name_can_be_paid_for(basis: str) -> None:
    env = _open(basis)
    request = _sign_up(env, _cat(env, "DOUBLES"), partner_mode="NAMED", partner_name="Pb Two")
    reg = EventRegistration.objects.get(pk=request.created_registration_ids[0])
    fee = reg.category.module.entry_fee_amount
    assert _row(env, reg)["staff_fields"]["fee_due"] == 2 * fee

    res = _upload(env, reg)
    assert res.status_code == 201, res.content
    assert res.json()["covered_count"] == 2
    item = list_festival_payment_receipts(env["festival"])["results"][0]
    assert item["expected_total_fee"] == 2 * fee
    assert _shown(env, reg) == {"Zed First": "PENDING", "Pb Two": "PENDING"}

    approve_payment_receipt(item["id"], actor=env["admin"])
    assert _shown(env, reg) == {"Zed First": "VERIFIED", "Pb Two": "VERIFIED"}
    assert _row(env, reg)["staff_fields"]["fee_due"] == 0

    # A second receipt uses the same profile again.
    people = MemberProfile.objects.count()
    assert _upload(env, reg).status_code == 201
    assert MemberProfile.objects.count() == people


def test_a_pair_is_not_verified_while_the_named_partner_still_owes() -> None:
    env = _open()
    person = _guest("Pa One", "9876500013")
    reg = _pair(env, person, "Pb Two")
    _pay(env, reg, "PAY-A", member=person)
    staff = _row(env, reg)["staff_fields"]
    assert staff["payment_status"] == "UNVERIFIED"
    assert staff["fee_due"] == reg.category.module.entry_fee_amount


def test_staff_can_record_the_payment_of_a_named_partner() -> None:
    env = _open()
    reg = _pair(env, _guest("Pa One", "9876500013"), "Pb Two")
    place = TeamMember.objects.get(guest_name="Pb Two")
    shown = _row(env, reg)["members"]
    assert [m["team_member_id"] for m in shown if m["member_id"] is None] == [str(place.id)]
    payload = {"payment_status": "VERIFIED", "payment_status_seen": "UNVERIFIED"}
    res = _direct_edit(env, reg, {**payload, "target_team_member_id": str(place.id)})
    assert res.status_code == 200, res.content
    assert _shown(env, reg) == {"Pa One": "UNVERIFIED", "Pb Two": "VERIFIED"}
    elsewhere = Team.objects.create(category=reg.category, name="Other")
    other = TeamMember.objects.create(team=elsewhere, guest_name="X")
    res = _direct_edit(env, reg, {**payload, "target_team_member_id": str(other.id)})
    assert res.status_code == 400


def test_a_free_entry_does_not_create_a_profile_for_the_named_partner() -> None:
    env = _open()
    reg = _pair(env, _guest("Pa One", "9876500013"), "Pb Two")
    module = reg.category.module
    module.entry_fee_amount = 0
    module.save()
    paid_cat = next(
        k for k, c in env["cats"].items() if c.entry_type == "SOLO" and c.module_id != module.id
    )
    paid = _entry(env, paid_cat, _guest("Qa Paid", "9876500019"))
    people = MemberProfile.objects.count()
    assert _upload(env, reg, paid).status_code == 201
    assert MemberProfile.objects.count() == people


# --- who in a pair paid (027 FR-024) ------------------------------------------------------------


@pytest.mark.parametrize("basis", BASES)
@pytest.mark.parametrize("signed_in", [False, True])
def test_a_receipt_covers_only_the_chosen_people(basis: str, signed_in: bool) -> None:
    env = _open(basis)
    client, member = _user_client("payer@example.test", "Pa One", None)
    reg = _pair(env, member, _guest("Pb Two", "9876500014"))
    res = _upload(
        env,
        reg,
        client=client if signed_in else None,
        entry_people={str(reg.id): [str(member.id)]},
    )
    assert res.status_code == 201, res.content
    item = list_festival_payment_receipts(env["festival"])["results"][0]
    assert item["expected_total_fee"] == reg.category.module.entry_fee_amount
    approve_payment_receipt(item["id"], actor=env["admin"])
    assert _shown(env, reg) == {"Pa One": "VERIFIED", "Pb Two": "UNVERIFIED"}


def test_the_choice_is_per_entry_and_can_name_a_partner_without_a_profile() -> None:
    env = _open(PER_ENTRY)
    person = _guest("Pa One", "9876500013")
    reg = _pair(env, person, "Pb Two")
    solo = _entry(env, _cat(env, "SOLO"), person)
    place = TeamMember.objects.get(guest_name="Pb Two")
    res = _upload(env, reg, solo, entry_people={str(reg.id): [str(place.id)]})
    assert res.status_code == 201, res.content
    covered = PaymentReceiptTarget.objects.values_list(
        "registration_id", "participant_name_snapshot"
    )
    assert set(covered) == {(reg.id, "Pb Two"), (solo.id, "Pa One")}
    assert _shown(env, reg) == {"Pa One": "UNVERIFIED", "Pb Two": "PENDING"}


def test_a_wrong_choice_of_people_is_refused() -> None:
    env = _open()
    person = _guest("Pa One", "9876500013")
    stranger = _guest("Stranger", "9876500018")
    reg = _pair(env, person, "Pb Two")
    wrong: list[Any] = [
        {str(reg.id): [str(stranger.id)]},
        {str(reg.id): []},
        {str(stranger.id): [str(person.id)]},
        {str(reg.id): "all"},
        [str(person.id)],
    ]
    for choice in wrong:
        res = _upload(env, reg, entry_people=choice)
        assert (res.status_code, res.json()["code"]) == (400, "invalid_members"), choice
    assert not PaymentReceipt.objects.exists()
    assert TeamMember.objects.filter(guest_name="Pb Two").exists()
