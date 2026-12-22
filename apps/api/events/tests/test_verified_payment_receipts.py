"""Spec 029 (Phases 1-2, T007): verified payment receipts, snapshots, official view & filters."""

from __future__ import annotations

import datetime
import io
import json
import tempfile
import uuid
from typing import Any

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from openpyxl import load_workbook
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment, User
from accounts.services.roles import assign_role
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    EntryPaymentStatus,
    EventCategory,
    EventRegistration,
    Festival,
    PaymentReceipt,
    PaymentReceiptTarget,
    Team,
    TeamMember,
)
from events.services.payment_receipts import (
    PaymentReceiptError,
    approve_payment_receipt,
)
from events.views_sheet import PaymentReceiptApproveView, PaymentReceiptRejectView

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("photo_payments")]


def _make_member(
    email: str,
    full_name: str,
    *,
    full_name_hi: str = "",
    village: str = "Village North",
    village_hi: str = "गांव उत्तर",
    phone: str = "+919800000001",
    dob: datetime.date | None = datetime.date(1996, 4, 12),
    father_or_spouse_name: str = "Guardian Private Name",
    district: str = "Private District",
    address: str = "123 Private Lane",
    gender: str = MemberProfile.Gender.MALE,
) -> tuple[User, MemberProfile]:
    user = User.objects.create_user(email=email)
    profile = MemberProfile.objects.create(
        user=user,
        full_name=full_name,
        full_name_hi=full_name_hi,
        village_unit=village,
        village_unit_hi=village_hi,
        phone=phone,
        email=email,
        date_of_birth=dob,
        father_or_spouse_name=father_or_spouse_name,
        district=district,
        address=address,
        gender=gender,
    )
    return user, profile


def _make_guest(
    full_name: str,
    *,
    full_name_hi: str = "",
    village: str = "Village East",
    village_hi: str = "गांव पूर्व",
    phone: str = "+919800009991",
) -> MemberProfile:
    return MemberProfile.objects.create(
        user=None,
        full_name=full_name,
        full_name_hi=full_name_hi,
        village_unit=village,
        village_unit_hi=village_hi,
        phone=phone,
        is_guest_profile=True,
    )


def _client_for(user: User | None) -> APIClient:
    client = APIClient()
    if user is not None:
        client.force_authenticate(user=user)
    return client


def _make_image(name: str = "slip.jpg") -> SimpleUploadedFile:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(50, 120, 180)).save(buf, format="JPEG", quality=85)
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


def _upload_receipt(
    client: APIClient,
    festival: Festival,
    registrations: list[EventRegistration],
    *,
    member_ids: list[uuid.UUID] | None = None,
    submitter_name: str = "Family Payer",
    submitter_phone: str = "+919811112222",
    transaction_note: str = "UTR-TEST-001",
    amount_text: str = "200",
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "image": _make_image(),
        "registration_ids": [str(r.id) for r in registrations],
        "submitter_name": submitter_name,
        "submitter_phone": submitter_phone,
        "transaction_note": transaction_note,
        "amount_text": amount_text,
    }
    if member_ids is not None:
        payload["member_ids"] = json.dumps([str(m) for m in member_ids])
    res = client.post(
        f"/api/v1/festivals/{festival.slug}/payment-receipts/",
        payload,
        format="multipart",
    )
    assert res.status_code == 201, res.content
    return res.data


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    cache.clear()


@pytest.fixture(autouse=True)
def _isolated_media() -> Any:
    with tempfile.TemporaryDirectory() as media_dir, override_settings(MEDIA_ROOT=media_dir):
        yield media_dir


@pytest.fixture
def env() -> dict[str, Any]:
    admin_user, admin = _make_member("s29-admin@example.test", "Site Admin", phone="+919100000001")
    assign_role(admin, RoleAssignment.Role.ADMIN)

    org_user, org = _make_member("s29-org@example.test", "Event Organizer", phone="+919100000002")
    mm_user, mm = _make_member("s29-mm@example.test", "Member Manager", phone="+919100000003")
    assign_role(mm, RoleAssignment.Role.MEMBER_MANAGER)

    scorer_user, scorer = _make_member(
        "s29-scorer@example.test", "Event Scorer", phone="+919100000004"
    )

    festival = Festival.objects.create(
        title="Annual Meet 2026",
        title_hi="वार्षिक मिलन 2026",
        start_date=datetime.date(2026, 12, 26),
        end_date=datetime.date(2026, 12, 27),
        venue="Central Ground",
        venue_hi="केंद्रीय मैदान",
        is_published=True,
        public_intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
        fee_billing_basis=Festival.FeeBillingBasis.PER_ACTIVITY,
    )
    assign_role(org, RoleAssignment.Role.ORGANIZER, scope_festival_id=festival.id)
    assign_role(scorer, RoleAssignment.Role.SCORER, scope_festival_id=festival.id)

    mod_one = ActivityModule.objects.create(
        festival=festival,
        name="Activity Alpha",
        name_hi="गतिविधि अल्फा",
        slug="activity-alpha",
        entry_fee_amount=100,
    )
    cat_a_solo = EventCategory.objects.create(
        module=mod_one,
        name="Open Solo",
        name_hi="ओपन एकल",
        entry_type=EventCategory.EntryType.SOLO,
    )
    cat_a_pair = EventCategory.objects.create(
        module=mod_one,
        name="Open Pair",
        name_hi="ओपन युगल",
        entry_type=EventCategory.EntryType.DOUBLES,
    )

    mod_two = ActivityModule.objects.create(
        festival=festival,
        name="Activity Beta",
        name_hi="गतिविधि बीटा",
        slug="activity-beta",
        entry_fee_amount=150,
    )
    cat_b_solo = EventCategory.objects.create(
        module=mod_two,
        name="Senior Solo",
        name_hi="सीनियर एकल",
        entry_type=EventCategory.EntryType.SOLO,
    )

    mod_free = ActivityModule.objects.create(
        festival=festival,
        name="Activity Free",
        name_hi="निशुल्क गतिविधि",
        slug="activity-free",
        entry_fee_amount=0,
    )
    cat_free = EventCategory.objects.create(
        module=mod_free,
        name="Demo Group",
        name_hi="डेमो समूह",
        entry_type=EventCategory.EntryType.SOLO,
    )

    return {
        "festival": festival,
        "admin_user": admin_user,
        "admin": admin,
        "org_user": org_user,
        "org": org,
        "mm_user": mm_user,
        "mm": mm,
        "scorer_user": scorer_user,
        "scorer": scorer,
        "mod_one": mod_one,
        "cat_a_solo": cat_a_solo,
        "cat_a_pair": cat_a_pair,
        "mod_two": mod_two,
        "cat_b_solo": cat_b_solo,
        "mod_free": mod_free,
        "cat_free": cat_free,
    }


# --- 1. verified_amount defaults, custom values, 0 & negative validation ------------------------


def test_approve_verified_amount_defaults_for_single_and_deduplicated_family_receipts(
    env: dict[str, Any],
) -> None:
    fest = env["festival"]
    org_c = _client_for(env["org_user"])

    u1, p1 = _make_member(
        "s29-p1@example.test",
        "Player One",
        full_name_hi="खिलाड़ी एक",
        village="Village North",
        village_hi="गांव उत्तर",
    )
    _, p2 = _make_member(
        "s29-p2@example.test",
        "Player Two",
        full_name_hi="खिलाड़ी दो",
        village="Village North",
        village_hi="गांव उत्तर",
    )

    # Single-game receipt (100)
    r_single = EventRegistration.objects.create(category=env["cat_a_solo"], member=p1)
    single_sub = _upload_receipt(_client_for(u1), fest, [r_single])
    single_app = org_c.post(
        f"/api/v1/payment-receipts/{single_sub['id']}/approve/",
        {"review_note": "Exact match"},
        format="json",
    )
    assert single_app.status_code == 200
    assert single_app.data["verified_amount"] == 100
    assert single_app.data["expected_total_fee"] == 100
    assert single_app.data["official_receipt_url"] == (
        f"/api/v1/payment-receipts/{single_sub['id']}/official/"
    )

    # Family multi-game receipt under PER_ACTIVITY:
    # p1 enters Activity Alpha Solo (100) AND Activity Alpha Pair with p2 (100)
    # p1 also enters Activity Beta Solo (150)
    # Deduplicated payable units:
    #   (p1, Activity Alpha) = 100 (NOT 200)
    #   (p2, Activity Alpha) = 100
    #   (p1, Activity Beta)  = 150
    # Total expected = 350.
    team = Team.objects.create(category=env["cat_a_pair"], name="North Duo")
    TeamMember.objects.create(team=team, member=p1)
    TeamMember.objects.create(team=team, member=p2)
    r_pair = EventRegistration.objects.create(category=env["cat_a_pair"], team=team)
    r_beta = EventRegistration.objects.create(category=env["cat_b_solo"], member=p1)
    r_free = EventRegistration.objects.create(category=env["cat_free"], member=p1)

    fam_sub = _upload_receipt(_client_for(u1), fest, [r_single, r_pair, r_beta, r_free])
    fam_app = org_c.post(
        f"/api/v1/payment-receipts/{fam_sub['id']}/approve/",
        {"review_note": "Family transfer confirmed"},
        format="json",
    )
    assert fam_app.status_code == 200
    assert fam_app.data["expected_total_fee"] == 350
    assert fam_app.data["verified_amount"] == 350

    hist = HistoryEntry.objects.filter(
        action="event.payment_receipt.approved", target_id=fam_sub["id"]
    ).first()
    assert hist is not None
    assert hist.changes["verified_amount"] == 350


def test_approve_custom_verified_amount_zero_and_rejects_negative(env: dict[str, Any]) -> None:
    fest = env["festival"]
    org_c = _client_for(env["org_user"])
    u1, p1 = _make_member("s29-cust@example.test", "Player Custom")
    r1 = EventRegistration.objects.create(category=env["cat_a_solo"], member=p1)
    r2 = EventRegistration.objects.create(category=env["cat_b_solo"], member=p1)

    # Custom numeric verified_amount (partial/adjusted override)
    sub_custom = _upload_receipt(_client_for(u1), fest, [r1, r2])
    res_custom = org_c.post(
        f"/api/v1/payment-receipts/{sub_custom['id']}/approve/",
        {"review_note": "Approved with committee discount", "verified_amount": 175},
        format="json",
    )
    assert res_custom.status_code == 200
    assert res_custom.data["expected_total_fee"] == 250
    assert res_custom.data["verified_amount"] == 175
    assert PaymentReceipt.objects.get(pk=sub_custom["id"]).verified_amount == 175

    # Explicit verified_amount=0 (fee waiver) is allowed and preserved on /official/
    sub_zero = _upload_receipt(_client_for(u1), fest, [r1])
    res_zero = org_c.post(
        f"/api/v1/payment-receipts/{sub_zero['id']}/approve/",
        {"review_note": "Waived", "verified_amount": 0},
        format="json",
    )
    assert res_zero.status_code == 200
    assert res_zero.data["verified_amount"] == 0
    official_zero = _client_for(u1).get(f"/api/v1/payment-receipts/{sub_zero['id']}/official/")
    assert official_zero.status_code == 200
    assert official_zero.data["verified_amount"] == 0
    assert official_zero.data["expected_total_fee"] == 100

    # Negative verified_amount rejected with 400 on HTTP API
    sub_neg = _upload_receipt(_client_for(u1), fest, [r1])
    res_neg = org_c.post(
        f"/api/v1/payment-receipts/{sub_neg['id']}/approve/",
        {"review_note": "Bad", "verified_amount": -1},
        format="json",
    )
    assert res_neg.status_code == 400
    assert "verified_amount" in res_neg.data
    assert PaymentReceipt.objects.get(pk=sub_neg["id"]).status == PaymentReceipt.Status.PENDING

    # Negative verified_amount rejected at service layer too
    with pytest.raises(PaymentReceiptError) as exc_info:
        approve_payment_receipt(sub_neg["id"], actor=env["org"], verified_amount=-50)
    assert exc_info.value.code == "invalid_verified_amount"
    assert exc_info.value.http_status == 400


# --- 2. PaymentReceiptRejectView stays cleanly without verified_amount leakage ------------------


def test_reject_view_ignores_verified_amount_and_keeps_clean_serializer(
    env: dict[str, Any],
) -> None:
    # Verify OpenAPI / serializer separation directly
    assert PaymentReceiptApproveView is not PaymentReceiptRejectView
    fest = env["festival"]
    org_c = _client_for(env["org_user"])
    u1, p1 = _make_member("s29-rej@example.test", "Player Reject")
    reg = EventRegistration.objects.create(category=env["cat_a_solo"], member=p1)
    sub = _upload_receipt(_client_for(u1), fest, [reg])

    # Even if a client sends verified_amount to /reject/, it must not be accepted/persisted.
    res = org_c.post(
        f"/api/v1/payment-receipts/{sub['id']}/reject/",
        {"review_note": "Unclear screenshot", "verified_amount": 999},
        format="json",
    )
    assert res.status_code == 200
    assert res.data["status"] == PaymentReceipt.Status.REJECTED
    assert res.data["verified_amount"] is None
    assert res.data["official_receipt_url"] is None
    assert PaymentReceipt.objects.get(pk=sub["id"]).verified_amount is None

    # Verify reject endpoint's request schema does not expose verified_amount
    from drf_spectacular.generators import SchemaGenerator

    schema = SchemaGenerator().get_schema(public=True)
    reject_op = schema["paths"]["/api/v1/payment-receipts/{receipt_id}/reject/"]["post"]
    ref = reject_op["requestBody"]["content"]["application/json"]["schema"]["$ref"].split("/")[-1]
    assert "verified_amount" not in schema["components"]["schemas"][ref].get("properties", {})

    approve_op = schema["paths"]["/api/v1/payment-receipts/{receipt_id}/approve/"]["post"]
    app_ref = approve_op["requestBody"]["content"]["application/json"]["schema"]["$ref"].split("/")[
        -1
    ]
    assert "verified_amount" in schema["components"]["schemas"][app_ref].get("properties", {})


# --- 3. Frozen itemized target snapshots preserved after later edits ----------------------------


def test_target_snapshots_frozen_on_approve_and_preserved_after_renames(
    env: dict[str, Any],
) -> None:
    fest = env["festival"]
    mod_one = env["mod_one"]
    cat_solo = env["cat_a_solo"]
    cat_other = env["cat_b_solo"]
    org_c = _client_for(env["org_user"])

    u1, p1 = _make_member(
        "s29-snap@example.test",
        "Original Player",
        full_name_hi="मूल खिलाड़ी",
        village="Village Old",
        village_hi="पुराना गांव",
    )
    reg = EventRegistration.objects.create(category=cat_solo, member=p1)
    sub = _upload_receipt(_client_for(u1), fest, [reg])

    # Confirm initial snapshots captured on submit
    target = PaymentReceiptTarget.objects.get(receipt_id=sub["id"])
    assert target.module_name_snapshot == "Activity Alpha"
    assert target.module_name_hi_snapshot == "गतिविधि अल्फा"
    assert target.category_name_snapshot == "Open Solo"
    assert target.village_snapshot == "Village Old"
    assert target.village_hi_snapshot == "पुराना गांव"
    assert target.fee_amount_snapshot == 100

    # Approve receipt to lock verified_amount and snapshots
    app_res = org_c.post(
        f"/api/v1/payment-receipts/{sub['id']}/approve/",
        {"review_note": "Locked"},
        format="json",
    )
    assert app_res.status_code == 200

    # Mutate live module, category, fee, member profile, and entry category after verification
    mod_one.name = "Renamed Activity"
    mod_one.name_hi = "नया नाम"
    mod_one.entry_fee_amount = 500
    mod_one.save()

    cat_solo.name = "Renamed Category"
    cat_solo.save()

    p1.full_name = "Changed Player Name"
    p1.full_name_hi = "बदला नाम"
    p1.village_unit = "Village New"
    p1.village_unit_hi = "नया गांव"
    p1.save()

    reg.category = cat_other
    reg.save()

    official = org_c.get(f"/api/v1/payment-receipts/{sub['id']}/official/")
    assert official.status_code == 200
    assert official.data["verified_amount"] == 100
    assert official.data["expected_total_fee"] == 100
    assert len(official.data["items"]) == 1
    item = official.data["items"][0]
    assert item == {
        "participant_name": "Original Player",
        "participant_name_hi": "मूल खिलाड़ी",
        "village_unit": "Village Old",
        "village_unit_hi": "पुराना गांव",
        "module_name": "Activity Alpha",
        "module_name_hi": "गतिविधि अल्फा",
        "category_name": "Open Solo",
        "fee_amount": 100,
    }


def test_approve_backfills_blank_target_snapshots(env: dict[str, Any]) -> None:
    """Legacy PENDING targets created without snapshot strings get frozen on approve."""
    fest = env["festival"]
    org_c = _client_for(env["org_user"])
    u1, p1 = _make_member(
        "s29-backfill@example.test",
        "Legacy Player",
        full_name_hi="पुराने खिलाड़ी",
        village="Village West",
        village_hi="गांव पश्चिम",
    )
    reg = EventRegistration.objects.create(category=env["cat_a_solo"], member=p1)
    receipt = PaymentReceipt.objects.create(
        festival=fest,
        reference_code="PAY-LEG001",
        status=PaymentReceipt.Status.PENDING,
        uploaded_by_member=p1,
    )
    PaymentReceiptTarget.objects.create(
        receipt=receipt,
        member=p1,
        registration=reg,
        module=env["mod_one"],
    )

    res = org_c.post(f"/api/v1/payment-receipts/{receipt.id}/approve/", {}, format="json")
    assert res.status_code == 200
    assert res.data["verified_amount"] == 100

    target = PaymentReceiptTarget.objects.get(receipt=receipt)
    assert target.participant_name_snapshot == "Legacy Player"
    assert target.participant_name_hi_snapshot == "पुराने खिलाड़ी"
    assert target.village_snapshot == "Village West"
    assert target.village_hi_snapshot == "गांव पश्चिम"
    assert target.module_name_snapshot == "Activity Alpha"
    assert target.module_name_hi_snapshot == "गतिविधि अल्फा"
    assert target.category_name_snapshot == "Open Solo"
    assert target.fee_amount_snapshot == 100

    # Ensure Official view preserves them even after renaming
    env["mod_one"].name = "Post Rename"
    env["mod_one"].save()
    official = _client_for(u1).get(f"/api/v1/payment-receipts/{receipt.id}/official/")
    assert official.status_code == 200
    assert official.data["items"][0]["module_name"] == "Activity Alpha"


# --- 4. GET /api/v1/payment-receipts/<id>/official/ RBAC, state, guest merge, privacy, voided ---


def test_official_receipt_state_guards_rbac_privacy_and_voided(env: dict[str, Any]) -> None:
    fest = env["festival"]
    org_c = _client_for(env["org_user"])
    mm_c = _client_for(env["mm_user"])
    admin_c = _client_for(env["admin_user"])
    scorer_c = _client_for(env["scorer_user"])
    anon_c = _client_for(None)

    u_uploader, m_uploader = _make_member(
        "s29-up@example.test",
        "Uploader Member",
        phone="+919822223333",
        father_or_spouse_name="SecretUploaderFather",
        district="SecretUploaderDistrict",
        address="SecretUploaderAddress",
    )
    u_covered, m_covered = _make_member(
        "s29-cov@example.test",
        "Covered Member",
        full_name_hi="शामिल सदस्य",
        phone="+919822224444",
        father_or_spouse_name="SecretCoveredFather",
        district="SecretCoveredDistrict",
        address="SecretCoveredAddress",
        dob=datetime.date(1992, 8, 15),
    )
    u_unrelated, _ = _make_member(
        "s29-unrel@example.test", "Unrelated Member", phone="+919822225555"
    )

    reg_covered = EventRegistration.objects.create(category=env["cat_a_solo"], member=m_covered)
    sub = _upload_receipt(
        _client_for(u_uploader),
        fest,
        [reg_covered],
        submitter_phone="+919899990000",
        transaction_note="UTR-PRIV-777",
    )
    rid = sub["id"]
    official_url = f"/api/v1/payment-receipts/{rid}/official/"

    # Unknown UUID -> 404
    assert org_c.get(f"/api/v1/payment-receipts/{uuid.uuid4()}/official/").status_code == 404

    # PENDING -> 409 receipt_not_verified for authorized viewer
    pending_res = org_c.get(official_url)
    assert pending_res.status_code == 409
    assert pending_res.data["code"] == "receipt_not_verified"

    # PENDING -> still 403 for anon and unrelated (never leaks existence/status)
    assert anon_c.get(official_url).status_code == 403
    assert _client_for(u_unrelated).get(official_url).status_code == 403
    assert scorer_c.get(official_url).status_code == 403

    # REJECTED -> 409 receipt_not_verified
    sub_rej = _upload_receipt(_client_for(u_uploader), fest, [reg_covered])
    org_c.post(f"/api/v1/payment-receipts/{sub_rej['id']}/reject/", {}, format="json")
    rej_res = org_c.get(f"/api/v1/payment-receipts/{sub_rej['id']}/official/")
    assert rej_res.status_code == 409
    assert rej_res.data["code"] == "receipt_not_verified"

    # Approve the main receipt
    app_res = org_c.post(
        f"/api/v1/payment-receipts/{rid}/approve/",
        {"review_note": "Approved"},
        format="json",
    )
    assert app_res.status_code == 200

    # Strict 403 for anonymous, unrelated signed-in member, and SCORER
    for blocked_client in (anon_c, _client_for(u_unrelated), scorer_c):
        res = blocked_client.get(official_url)
        assert res.status_code == 403

    # 200 for intake review staff (MM, Organizer, Admin), uploader, and covered member
    for allowed_client in (mm_c, org_c, admin_c, _client_for(u_uploader), _client_for(u_covered)):
        res = allowed_client.get(official_url)
        assert res.status_code == 200
        assert res["Cache-Control"] == "private, no-store"
        assert res.data["reference_code"].startswith("PAY-")
        assert res.data["status"] == PaymentReceipt.Status.VERIFIED
        assert res.data["verified_amount"] == 100
        assert res.data["expected_total_fee"] == 100
        assert res.data["verified_by_name"] == "Event Organizer"
        assert res.data["verified_at"] is not None
        assert res.data["transaction_note"] == "UTR-PRIV-777"
        assert res.data["festival"]["slug"] == fest.slug
        assert res.data["festival"]["venue"] == "Central Ground"
        assert res.data["festival"]["venue_hi"] == "केंद्रीय मैदान"

        # Zero submitter_phone, zero raw image_url, zero unrelated private PII in JSON payload
        raw = json.dumps(res.data, default=str)
        assert "submitter_phone" not in res.data
        assert "image_url" not in res.data
        for secret in (
            "9899990000",
            "9822223333",
            "9822224444",
            "s29-up@example.test",
            "s29-cov@example.test",
            "SecretUploaderFather",
            "SecretUploaderDistrict",
            "SecretUploaderAddress",
            "SecretCoveredFather",
            "SecretCoveredDistrict",
            "SecretCoveredAddress",
            "1992-08-15",
            "private/receipts/",
        ):
            assert secret not in raw, f"Leaked private value: {secret}"

    # VOIDED receipt still serves /official/ with status VOIDED and void audit fields
    void_time = timezone.now()
    PaymentReceipt.objects.filter(pk=rid).update(
        status=PaymentReceipt.Status.VOIDED,
        voided_by=env["admin"],
        voided_at=void_time,
        void_reason="Duplicate bank transfer screenshot",
    )
    void_res = _client_for(u_covered).get(official_url)
    assert void_res.status_code == 200
    assert void_res.data["status"] == PaymentReceipt.Status.VOIDED
    assert void_res.data["void_reason"] == "Duplicate bank transfer screenshot"
    assert void_res.data["voided_by_name"] == "Site Admin"
    assert void_res.data["voided_at"] is not None


def test_guest_unlocks_official_receipt_after_its_me_claim_merge(env: dict[str, Any]) -> None:
    fest = env["festival"]
    org_c = _client_for(env["org_user"])
    guest = _make_guest(
        "Guest Player",
        full_name_hi="अतिथि खिलाड़ी",
        village="Village South",
        village_hi="गांव दक्षिण",
        phone="+919833331111",
    )
    reg = EventRegistration.objects.create(category=env["cat_a_solo"], member=guest)

    # Receipt uploaded anonymously on behalf of unclaimed guest
    sub = _upload_receipt(
        _client_for(None),
        fest,
        [reg],
        submitter_name="Guest Guardian",
        submitter_phone="+919833332222",
    )
    rid = sub["id"]
    org_c.post(f"/api/v1/payment-receipts/{rid}/approve/", {}, format="json")

    # Fresh signed-in member CANNOT view receipt before claiming guest profile
    u_claimant, m_claimant = _make_member(
        "s29-claimant@example.test",
        "Guest Player",
        village="Village South",
        phone="+919833339999",
    )
    claimant_c = _client_for(u_claimant)
    official_url = f"/api/v1/payment-receipts/{rid}/official/"
    assert claimant_c.get(official_url).status_code == 403

    # Submit and approve "It's Me" identity claim
    claim_sub = claimant_c.post(
        f"/api/v1/festivals/{fest.slug}/identity-claims/",
        {"target_member_id": str(guest.id), "verification_note": "Family check"},
        format="json",
    )
    assert claim_sub.status_code == 201
    claim_app = org_c.post(
        f"/api/v1/identity-claims/{claim_sub.data['id']}/approve/",
        {"review_note": "Verified identity"},
        format="json",
    )
    assert claim_app.status_code == 200

    # After merge, claimant can view /official/ AND sees receipt in my-sheet-status/
    assert not MemberProfile.objects.filter(pk=guest.id).exists()
    assert PaymentReceiptTarget.objects.filter(receipt_id=rid, member=m_claimant).exists()

    official_after = claimant_c.get(official_url)
    assert official_after.status_code == 200
    assert official_after.data["status"] == PaymentReceipt.Status.VERIFIED
    assert official_after.data["verified_amount"] == 100
    assert official_after.data["items"][0]["participant_name_hi"] == "अतिथि खिलाड़ी"

    sheet_status = claimant_c.get(f"/api/v1/festivals/{fest.slug}/my-sheet-status/")
    assert sheet_status.status_code == 200
    receipts = sheet_status.data["my_payment_receipts"]
    assert len(receipts) == 1
    assert receipts[0]["id"] == rid
    assert receipts[0]["has_official_receipt"] is True
    assert receipts[0]["verified_amount"] == 100


# --- 5. my-sheet-status fields ------------------------------------------------------------------


def test_my_sheet_status_emits_verified_amount_void_reason_and_has_official_receipt(
    env: dict[str, Any],
) -> None:
    fest = env["festival"]
    org_c = _client_for(env["org_user"])
    u1, p1 = _make_member("s29-ms@example.test", "Sheet Player")
    p1_c = _client_for(u1)
    reg = EventRegistration.objects.create(category=env["cat_a_solo"], member=p1)

    r_pending = _upload_receipt(p1_c, fest, [reg], transaction_note="P")
    r_rejected = _upload_receipt(p1_c, fest, [reg], transaction_note="R")
    r_verified = _upload_receipt(p1_c, fest, [reg], transaction_note="V")
    r_voided = _upload_receipt(p1_c, fest, [reg], transaction_note="X")

    org_c.post(f"/api/v1/payment-receipts/{r_rejected['id']}/reject/", {}, format="json")
    org_c.post(
        f"/api/v1/payment-receipts/{r_verified['id']}/approve/",
        {"verified_amount": 100},
        format="json",
    )
    org_c.post(
        f"/api/v1/payment-receipts/{r_voided['id']}/approve/",
        {"verified_amount": 80},
        format="json",
    )
    PaymentReceipt.objects.filter(pk=r_voided["id"]).update(
        status=PaymentReceipt.Status.VOIDED,
        voided_by=env["admin"],
        voided_at=timezone.now(),
        void_reason="Wrong participant",
    )

    res = p1_c.get(f"/api/v1/festivals/{fest.slug}/my-sheet-status/")
    assert res.status_code == 200
    by_id = {r["id"]: r for r in res.data["my_payment_receipts"]}

    assert by_id[r_pending["id"]]["has_official_receipt"] is False
    assert by_id[r_pending["id"]]["verified_amount"] is None
    assert by_id[r_pending["id"]]["void_reason"] == ""

    assert by_id[r_rejected["id"]]["has_official_receipt"] is False
    assert by_id[r_rejected["id"]]["verified_amount"] is None
    assert by_id[r_rejected["id"]]["void_reason"] == ""

    assert by_id[r_verified["id"]]["has_official_receipt"] is True
    assert by_id[r_verified["id"]]["verified_amount"] == 100
    assert by_id[r_verified["id"]]["void_reason"] == ""

    assert by_id[r_voided["id"]]["has_official_receipt"] is True
    assert by_id[r_voided["id"]]["verified_amount"] == 80
    assert by_id[r_voided["id"]]["void_reason"] == "Wrong participant"


# --- 6 & 7. Staff list counts.voided, ?village= filter, N+1 check, staff serializer fields ------


def test_staff_receipt_list_voided_counts_village_filter_and_serializer_fields(
    env: dict[str, Any],
) -> None:
    fest = env["festival"]
    org_c = _client_for(env["org_user"])
    list_url = f"/api/v1/festivals/{fest.slug}/payment-receipts/"

    _, p_alpha = _make_member(
        "s29-va@example.test",
        "Alpha Member",
        village="Village Alpha",
        village_hi="गांव अल्फा",
    )
    _, p_beta = _make_member(
        "s29-vb@example.test",
        "Beta Member",
        village="Village Beta",
        village_hi="गांव बीटा",
    )
    reg_a = EventRegistration.objects.create(category=env["cat_a_solo"], member=p_alpha)
    reg_b = EventRegistration.objects.create(category=env["cat_b_solo"], member=p_beta)

    r_pending = _upload_receipt(_client_for(None), fest, [reg_a])
    r_rejected = _upload_receipt(_client_for(None), fest, [reg_a])
    r_verified = _upload_receipt(_client_for(None), fest, [reg_a])
    r_voided = _upload_receipt(_client_for(None), fest, [reg_b])

    org_c.post(f"/api/v1/payment-receipts/{r_rejected['id']}/reject/", {}, format="json")
    org_c.post(
        f"/api/v1/payment-receipts/{r_verified['id']}/approve/",
        {"verified_amount": 100},
        format="json",
    )
    org_c.post(
        f"/api/v1/payment-receipts/{r_voided['id']}/approve/",
        {"verified_amount": 150},
        format="json",
    )
    void_ts = timezone.now()
    PaymentReceipt.objects.filter(pk=r_voided["id"]).update(
        status=PaymentReceipt.Status.VOIDED,
        voided_by=env["admin"],
        voided_at=void_ts,
        void_reason="Revoked for test",
    )

    # Counts include voided
    all_res = org_c.get(list_url, {"status": "ALL"})
    assert all_res.status_code == 200
    assert all_res["Cache-Control"] == "private, no-store"
    assert all_res.data["counts"] == {
        "pending": 1,
        "verified": 1,
        "rejected": 1,
        "voided": 1,
    }

    by_id = {r["id"]: r for r in all_res.data["results"]}

    # Pending serializer fields
    pend = by_id[r_pending["id"]]
    assert pend["verified_amount"] is None
    assert pend["official_receipt_url"] is None
    assert pend["voided_by_name"] == ""
    assert pend["voided_at"] is None
    assert pend["void_reason"] == ""
    assert pend["targets"][0]["village_hi"] == "गांव अल्फा"
    assert pend["targets"][0]["fee_amount_snapshot"] == 100

    # Voided filter & serializer fields
    void_list = org_c.get(list_url, {"status": "VOIDED"})
    assert void_list.status_code == 200
    assert len(void_list.data["results"]) == 1
    v_item = void_list.data["results"][0]
    assert v_item["id"] == r_voided["id"]
    assert v_item["verified_amount"] == 150
    assert v_item["voided_by_name"] == "Site Admin"
    assert v_item["voided_at"] is not None
    assert v_item["void_reason"] == "Revoked for test"
    assert v_item["official_receipt_url"] == f"/api/v1/payment-receipts/{r_voided['id']}/official/"
    assert v_item["targets"][0]["village_hi"] == "गांव बीटा"
    assert v_item["targets"][0]["fee_amount_snapshot"] == 150

    # Mutate p_alpha's live village — ?village= filter must still match frozen snapshot
    p_alpha.village_unit = "Village Moved"
    p_alpha.village_unit_hi = "बदला गांव"
    p_alpha.save()

    # Exact case-folded EN filter
    en_res = org_c.get(list_url, {"status": "VERIFIED", "village": "  village alpha  "})
    assert en_res.status_code == 200
    assert [r["id"] for r in en_res.data["results"]] == [r_verified["id"]]

    # Exact HI filter
    hi_res = org_c.get(list_url, {"status": "VOIDED", "village": "गांव बीटा"})
    assert hi_res.status_code == 200
    assert [r["id"] for r in hi_res.data["results"]] == [r_voided["id"]]

    # Non-matching village returns empty list
    none_res = org_c.get(list_url, {"status": "VERIFIED", "village": "Village Nonexistent"})
    assert none_res.status_code == 200
    assert none_res.data["results"] == []


def test_staff_receipt_list_village_filter_has_no_n_plus_one(env: dict[str, Any]) -> None:
    fest = env["festival"]
    org_c = _client_for(env["org_user"])
    list_url = f"/api/v1/festivals/{fest.slug}/payment-receipts/"

    def _add_verified_member(idx: int, village: str, village_hi: str) -> None:
        _, member = _make_member(
            f"s29-n1-{idx}@example.test",
            f"Batch Player {idx}",
            village=village,
            village_hi=village_hi,
        )
        reg = EventRegistration.objects.create(category=env["cat_a_solo"], member=member)
        sub = _upload_receipt(_client_for(None), fest, [reg])
        org_c.post(f"/api/v1/payment-receipts/{sub['id']}/approve/", {}, format="json")
        assert EntryPaymentStatus.objects.filter(member=member, status="VERIFIED").exists()

    # Baseline: 1 verified receipt
    _add_verified_member(0, "Village Batch", "गांव बैच")
    with CaptureQueriesContext(connection) as ctx_one:
        res_one = org_c.get(list_url, {"status": "VERIFIED", "village": "village batch"})
    assert res_one.status_code == 200
    assert len(res_one.data["results"]) == 1

    # Add 5 more verified receipts across matching and non-matching villages
    for i in range(1, 5):
        _add_verified_member(i, "Village Batch", "गांव बैच")
    _add_verified_member(5, "Village Other", "गांव अन्य")

    with CaptureQueriesContext(connection) as ctx_many:
        res_many = org_c.get(list_url, {"status": "VERIFIED", "village": "village batch"})
    assert res_many.status_code == 200
    assert len(res_many.data["results"]) == 5
    # Query count must stay constant (no per-receipt or per-target N+1 queries)
    assert len(ctx_many) == len(ctx_one), (
        f"Expected constant query count, got {len(ctx_one)} for 1 vs {len(ctx_many)} for 5"
    )


# --- Phase 3 (T012): Reconciliation Dashboard, Void/Revoke & Accounting Export -------------------


def test_phase3_rbac_organizer_and_admin_only(env: dict[str, Any]) -> None:
    fest = env["festival"]
    org_c = _client_for(env["org_user"])
    admin_c = _client_for(env["admin_user"])
    mm_c = _client_for(env["mm_user"])
    scorer_c = _client_for(env["scorer_user"])
    anon_c = _client_for(None)
    u_member, p_member = _make_member("s29-rbac-mem@example.test", "Regular Member")
    mem_c = _client_for(u_member)

    reg = EventRegistration.objects.create(category=env["cat_a_solo"], member=p_member)
    r_org = _upload_receipt(mem_c, fest, [reg])
    r_admin = _upload_receipt(mem_c, fest, [reg])
    org_c.post(f"/api/v1/payment-receipts/{r_org['id']}/approve/", {}, format="json")
    admin_c.post(f"/api/v1/payment-receipts/{r_admin['id']}/approve/", {}, format="json")

    recon_url = f"/api/v1/festivals/{fest.slug}/payment-reconciliation/"
    export_url = f"/api/v1/festivals/{fest.slug}/exports/payment-reconciliation.xlsx"
    void_org_url = f"/api/v1/payment-receipts/{r_org['id']}/void/"
    void_admin_url = f"/api/v1/payment-receipts/{r_admin['id']}/void/"

    # Strict 403 for MEMBER_MANAGER, SCORER, MEMBER, and anonymous on all three endpoints
    for blocked in (mm_c, scorer_c, mem_c, anon_c):
        assert blocked.get(recon_url).status_code == 403
        assert blocked.get(export_url).status_code == 403
        assert (
            blocked.post(void_org_url, {"void_reason": "Denied attempt"}, format="json").status_code
            == 403
        )

    # 200 for Festival Organizer and Site Admin on reconciliation & export
    for allowed in (org_c, admin_c):
        recon_res = allowed.get(recon_url)
        assert recon_res.status_code == 200
        assert recon_res["Cache-Control"] == "private, no-store"

        exp_res = allowed.get(export_url)
        assert exp_res.status_code == 200
        assert exp_res["Cache-Control"] == "private, no-store"
        assert exp_res["X-Content-Type-Options"] == "nosniff"

    # Organizer voids r_org, Site Admin voids r_admin -> both 200
    v1 = org_c.post(void_org_url, {"void_reason": "Duplicate upload"}, format="json")
    assert v1.status_code == 200
    assert v1["Cache-Control"] == "private, no-store"
    assert v1.data["status"] == PaymentReceipt.Status.VOIDED

    v2 = admin_c.post(void_admin_url, {"void_reason": "Admin reversal"}, format="json")
    assert v2.status_code == 200
    assert v2.data["status"] == PaymentReceipt.Status.VOIDED


def test_void_validation_state_guards_and_official_sync(env: dict[str, Any]) -> None:
    fest = env["festival"]
    org_c = _client_for(env["org_user"])
    u1, p1 = _make_member(
        "s29-voidval@example.test",
        "Void Validation Player",
        phone="+919844441111",
    )
    p1_c = _client_for(u1)
    reg = EventRegistration.objects.create(category=env["cat_a_solo"], member=p1)

    r_pending = _upload_receipt(p1_c, fest, [reg])
    r_rejected = _upload_receipt(p1_c, fest, [reg])
    r_verified = _upload_receipt(p1_c, fest, [reg], submitter_phone="+919844442222")

    org_c.post(f"/api/v1/payment-receipts/{r_rejected['id']}/reject/", {}, format="json")
    org_c.post(
        f"/api/v1/payment-receipts/{r_verified['id']}/approve/",
        {"verified_amount": 100},
        format="json",
    )

    void_url = f"/api/v1/payment-receipts/{r_verified['id']}/void/"

    # Invalid void_reason: blank, <3 chars, >300 chars -> 400
    for bad_reason in ("", "  ", "ab", "x" * 301):
        res = org_c.post(void_url, {"void_reason": bad_reason}, format="json")
        assert res.status_code == 400, (bad_reason, res.data)

    # Cannot void PENDING or REJECTED -> 409 receipt_not_verified
    for non_verified in (r_pending, r_rejected):
        res = org_c.post(
            f"/api/v1/payment-receipts/{non_verified['id']}/void/",
            {"void_reason": "Valid reason"},
            format="json",
        )
        assert res.status_code == 409
        assert res.data["code"] == "receipt_not_verified"

    # Void VERIFIED -> 200 and /official/ immediately shows VOIDED + reason
    res_ok = org_c.post(
        void_url,
        {"void_reason": "  Wrong transfer reference  "},
        format="json",
    )
    assert res_ok.status_code == 200
    assert res_ok.data["status"] == PaymentReceipt.Status.VOIDED
    assert res_ok.data["void_reason"] == "Wrong transfer reference"
    assert res_ok.data["voided_by_name"] == "Event Organizer"
    assert res_ok.data["voided_at"] is not None

    official = p1_c.get(f"/api/v1/payment-receipts/{r_verified['id']}/official/")
    assert official.status_code == 200
    assert official.data["status"] == PaymentReceipt.Status.VOIDED
    assert official.data["void_reason"] == "Wrong transfer reference"
    assert official.data["voided_by_name"] == "Event Organizer"
    assert official.data["voided_at"] is not None

    # Voiding an already VOIDED receipt -> 409 receipt_not_verified
    res_again = org_c.post(void_url, {"void_reason": "Second void"}, format="json")
    assert res_again.status_code == 409
    assert res_again.data["code"] == "receipt_not_verified"

    # Audit log recorded with zero PII leakage
    hist = HistoryEntry.objects.filter(
        action="event.payment_receipt.voided", target_id=r_verified["id"]
    ).first()
    assert hist is not None
    assert hist.changes["reference_code"] == r_verified["reference_code"]
    assert hist.changes["verified_amount"] == 100
    assert hist.changes["void_reason"] == "Wrong transfer reference"
    raw_changes = json.dumps(hist.changes, default=str)
    for secret in ("9844441111", "9844442222", "s29-voidval@example.test"):
        assert secret not in raw_changes


def test_void_recalculates_single_and_multi_receipt_entry_statuses(env: dict[str, Any]) -> None:
    fest = env["festival"]
    org_c = _client_for(env["org_user"])

    # Case A: Single verified receipt -> void reverts EntryPaymentStatus to UNVERIFIED
    u_a, p_a = _make_member("s29-recalc-a@example.test", "Player Recalc A")
    reg_a = EventRegistration.objects.create(category=env["cat_a_solo"], member=p_a)
    r_a = _upload_receipt(_client_for(u_a), fest, [reg_a])
    org_c.post(
        f"/api/v1/payment-receipts/{r_a['id']}/approve/",
        {"review_note": "Initial confirm"},
        format="json",
    )
    eps_a_before = EntryPaymentStatus.objects.get(festival=fest, member=p_a, module=env["mod_one"])
    assert eps_a_before.status == EntryPaymentStatus.Status.VERIFIED
    assert str(eps_a_before.verified_receipt_id) == r_a["id"]
    v_before_a = eps_a_before.version
    ts_before_a = eps_a_before.field_updated_at.get("status")

    org_c.post(
        f"/api/v1/payment-receipts/{r_a['id']}/void/",
        {"void_reason": "Single receipt reversed"},
        format="json",
    )
    eps_a_after = EntryPaymentStatus.objects.get(festival=fest, member=p_a, module=env["mod_one"])
    assert eps_a_after.status == EntryPaymentStatus.Status.UNVERIFIED
    assert eps_a_after.verified_receipt_id is None
    assert eps_a_after.note == ""
    assert eps_a_after.version > v_before_a
    assert eps_a_after.field_updated_at.get("status") != ts_before_a

    # Case B: Two active VERIFIED receipts -> voiding latest relinks to remaining VERIFIED
    u_b, p_b = _make_member("s29-recalc-b@example.test", "Player Recalc B")
    reg_b = EventRegistration.objects.create(category=env["cat_a_solo"], member=p_b)
    r_b1 = _upload_receipt(_client_for(u_b), fest, [reg_b], transaction_note="FIRST")
    r_b2 = _upload_receipt(_client_for(u_b), fest, [reg_b], transaction_note="SECOND")
    org_c.post(f"/api/v1/payment-receipts/{r_b1['id']}/approve/", {}, format="json")
    org_c.post(f"/api/v1/payment-receipts/{r_b2['id']}/approve/", {}, format="json")

    org_c.post(
        f"/api/v1/payment-receipts/{r_b2['id']}/void/",
        {"void_reason": "Duplicate second slip"},
        format="json",
    )
    eps_b = EntryPaymentStatus.objects.get(festival=fest, member=p_b, module=env["mod_one"])
    assert eps_b.status == EntryPaymentStatus.Status.VERIFIED
    assert str(eps_b.verified_receipt_id) == r_b1["id"]

    # Case C: One VERIFIED + one PENDING -> voiding VERIFIED reverts to PENDING
    u_c, p_c = _make_member("s29-recalc-c@example.test", "Player Recalc C")
    reg_c = EventRegistration.objects.create(category=env["cat_a_solo"], member=p_c)
    r_c_ver = _upload_receipt(_client_for(u_c), fest, [reg_c], transaction_note="VER")
    _upload_receipt(_client_for(u_c), fest, [reg_c], transaction_note="PEND")
    org_c.post(f"/api/v1/payment-receipts/{r_c_ver['id']}/approve/", {}, format="json")

    org_c.post(
        f"/api/v1/payment-receipts/{r_c_ver['id']}/void/",
        {"void_reason": "Re-checking new slip"},
        format="json",
    )
    eps_c = EntryPaymentStatus.objects.get(festival=fest, member=p_c, module=env["mod_one"])
    assert eps_c.status == EntryPaymentStatus.Status.PENDING
    assert eps_c.verified_receipt_id is None


def test_payment_reconciliation_math_filters_and_no_n_plus_one(env: dict[str, Any]) -> None:
    fest = env["festival"]
    org_c = _client_for(env["org_user"])
    admin_c = _client_for(env["admin_user"])
    recon_url = f"/api/v1/festivals/{fest.slug}/payment-reconciliation/"

    # p1: Alpha Solo + Alpha Pair (deduplicated = 100) + Beta Solo (150) + Free (0)
    #     Verified by Event Organizer with adjusted amount 200 (proportional: 80 + 120)
    u1, p1 = _make_member("s29-rm1@example.test", "Alpha Player", village="Village North")
    # p2: Alpha Pair (100) -> Verified by Site Admin for 100
    _, p2 = _make_member("s29-rm2@example.test", "Beta Partner", village="Village East")
    # p3: Alpha Solo (100) -> PENDING receipt (also has a VOIDED receipt excluded from totals)
    u3, p3 = _make_member("s29-rm3@example.test", "Gamma Pending", village="Village South")
    # p4: Beta Solo (150) -> UNPAID (no receipt)
    _, p4 = _make_member("s29-rm4@example.test", "Delta Unpaid", village="Village West")

    r_p1_a_solo = EventRegistration.objects.create(category=env["cat_a_solo"], member=p1)
    team = Team.objects.create(category=env["cat_a_pair"], name="Recon Duo")
    TeamMember.objects.create(team=team, member=p1)
    TeamMember.objects.create(team=team, member=p2)
    r_pair = EventRegistration.objects.create(category=env["cat_a_pair"], team=team)
    r_p1_b = EventRegistration.objects.create(category=env["cat_b_solo"], member=p1)
    r_p1_free = EventRegistration.objects.create(category=env["cat_free"], member=p1)
    r_p3_a = EventRegistration.objects.create(category=env["cat_a_solo"], member=p3)
    EventRegistration.objects.create(category=env["cat_b_solo"], member=p4)

    rcpt_p1 = _upload_receipt(
        _client_for(u1),
        fest,
        [r_p1_a_solo, r_pair, r_p1_b, r_p1_free],
        member_ids=[p1.id],
        transaction_note="UTR-P1",
    )
    org_c.post(
        f"/api/v1/payment-receipts/{rcpt_p1['id']}/approve/",
        {"verified_amount": 200},
        format="json",
    )

    rcpt_p2 = _upload_receipt(
        _client_for(None),
        fest,
        [r_pair],
        member_ids=[p2.id],
        transaction_note="UTR-P2",
    )
    admin_c.post(
        f"/api/v1/payment-receipts/{rcpt_p2['id']}/approve/",
        {"verified_amount": 100},
        format="json",
    )

    rcpt_p3_void = _upload_receipt(_client_for(u3), fest, [r_p3_a], transaction_note="UTR-VOID")
    org_c.post(f"/api/v1/payment-receipts/{rcpt_p3_void['id']}/approve/", {}, format="json")
    org_c.post(
        f"/api/v1/payment-receipts/{rcpt_p3_void['id']}/void/",
        {"void_reason": "Superseded slip"},
        format="json",
    )

    rcpt_p3_pend = _upload_receipt(_client_for(u3), fest, [r_p3_a], transaction_note="UTR-PEND")
    rcpt_p3_rej = _upload_receipt(_client_for(u3), fest, [r_p3_a], transaction_note="UTR-REJ")
    org_c.post(f"/api/v1/payment-receipts/{rcpt_p3_rej['id']}/reject/", {}, format="json")

    # Expected units (free activity excluded!):
    #   Activity Alpha (100): p1 (VERIFIED), p2 (VERIFIED), p3 (PENDING) -> 3 units, expected 300
    #   Activity Beta  (150): p1 (VERIFIED), p4 (UNVERIFIED)             -> 2 units, expected 300
    # Totals: expected=600, verified=300 (200+100; VOIDED excluded), balance=300
    # Proportional allocation for rcpt_p1 (200 across 100:150) => Alpha 80, Beta 120
    #   Alpha verified_total = 80 + 100 = 180; Beta verified_total = 120 (sum = 300)
    res = org_c.get(recon_url)
    assert res.status_code == 200
    assert res.data["summary"] == {
        "total_verified_amount": 300,
        "total_expected_fee": 600,
        "balance_remaining": 300,
        "verified_receipts_count": 2,
        "pending_receipts_count": 1,
        "rejected_receipts_count": 1,
        "voided_receipts_count": 1,
        "paid_units_count": 3,
        "pending_units_count": 1,
        "unpaid_units_count": 1,
    }

    # Free activity omitted from by_activity
    by_act = {a["module_name"]: a for a in res.data["by_activity"]}
    assert set(by_act.keys()) == {"Activity Alpha", "Activity Beta"}
    assert by_act["Activity Alpha"]["paid_units"] == 2
    assert by_act["Activity Alpha"]["pending_units"] == 1
    assert by_act["Activity Alpha"]["unpaid_units"] == 0
    assert by_act["Activity Alpha"]["expected_total"] == 300
    assert by_act["Activity Alpha"]["verified_total"] == 180

    assert by_act["Activity Beta"]["paid_units"] == 1
    assert by_act["Activity Beta"]["pending_units"] == 0
    assert by_act["Activity Beta"]["unpaid_units"] == 1
    assert by_act["Activity Beta"]["expected_total"] == 300
    assert by_act["Activity Beta"]["verified_total"] == 120

    # Multiple verifiers breakdown (VOIDED receipt excluded!)
    by_ver = {v["verifier_name"]: v for v in res.data["by_verifier"]}
    assert by_ver["Event Organizer"]["receipts_count"] == 1
    assert by_ver["Event Organizer"]["total_verified_amount"] == 200
    assert by_ver["Site Admin"]["receipts_count"] == 1
    assert by_ver["Site Admin"]["total_verified_amount"] == 100

    # Ledger filters: status, module, q (reference code, participant, village)
    f_void = org_c.get(recon_url, {"status": "VOIDED"})
    assert [r["id"] for r in f_void.data["receipts"]] == [rcpt_p3_void["id"]]

    f_mod = org_c.get(recon_url, {"module": str(env["mod_two"].id)})
    assert [r["id"] for r in f_mod.data["receipts"]] == [rcpt_p1["id"]]

    f_q_code = org_c.get(recon_url, {"q": rcpt_p3_pend["reference_code"]})
    assert [r["id"] for r in f_q_code.data["receipts"]] == [rcpt_p3_pend["id"]]

    f_q_village = org_c.get(recon_url, {"q": "village east"})
    assert [r["id"] for r in f_q_village.data["receipts"]] == [rcpt_p2["id"]]

    # Invalid query params -> 400
    assert org_c.get(recon_url, {"status": "BOGUS"}).status_code == 400
    assert org_c.get(recon_url, {"module": "not-a-uuid"}).status_code == 400

    # Query count stays constant when adding more receipts (no N+1)
    with CaptureQueriesContext(connection) as ctx_before:
        org_c.get(recon_url)
    for i in range(4):
        _, extra = _make_member(f"s29-rn1-{i}@example.test", f"Extra Recon {i}")
        ex_reg = EventRegistration.objects.create(category=env["cat_a_solo"], member=extra)
        ex_sub = _upload_receipt(_client_for(None), fest, [ex_reg])
        org_c.post(f"/api/v1/payment-receipts/{ex_sub['id']}/approve/", {}, format="json")
    with CaptureQueriesContext(connection) as ctx_after:
        org_c.get(recon_url)
    assert len(ctx_after) == len(ctx_before), (
        f"Expected constant query count, got {len(ctx_before)} vs {len(ctx_after)}"
    )


def test_reconciliation_excel_export_two_sheets_and_formula_safety(env: dict[str, Any]) -> None:
    fest = env["festival"]
    org_c = _client_for(env["org_user"])
    _, p1 = _make_member("s29-xls@example.test", "=SUM(1,2)")
    reg = EventRegistration.objects.create(category=env["cat_a_solo"], member=p1)
    sub = _upload_receipt(
        _client_for(None),
        fest,
        [reg],
        submitter_name="+cmd|' /C calc'!A0",
        transaction_note="@FORMULA-NOTE",
    )
    org_c.post(f"/api/v1/payment-receipts/{sub['id']}/approve/", {}, format="json")
    org_c.post(
        f"/api/v1/payment-receipts/{sub['id']}/void/",
        {"void_reason": "-1+2"},
        format="json",
    )

    exp_res = org_c.get(f"/api/v1/festivals/{fest.slug}/exports/payment-reconciliation.xlsx")
    assert exp_res.status_code == 200
    assert exp_res["Cache-Control"] == "private, no-store"
    assert exp_res["X-Content-Type-Options"] == "nosniff"
    assert (
        exp_res["Content-Type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

    wb = load_workbook(io.BytesIO(exp_res.content))
    assert wb.sheetnames == ["Receipts", "Activity Summary"]

    r_sheet = wb["Receipts"]
    assert r_sheet.freeze_panes == "A2"
    headers = [cell.value for cell in r_sheet[1]]
    assert headers == [
        "Receipt Code",
        "Status",
        "Verified Amount",
        "Expected Fee",
        "Covered Participants",
        "Covered Games",
        "Transaction Note",
        "Submitter",
        "Verified By",
        "Verified At",
        "Voided By",
        "Void Reason",
    ]
    row = [cell.value for cell in r_sheet[2]]
    by_col = dict(zip(headers, row, strict=True))
    assert by_col["Receipt Code"] == sub["reference_code"]
    assert by_col["Status"] == "VOIDED"
    assert by_col["Verified Amount"] == 100
    assert by_col["Expected Fee"] == 100
    # Formula-leading strings neutralized with leading apostrophe
    assert by_col["Covered Participants"] == "'=SUM(1,2)"
    assert by_col["Transaction Note"] == "'@FORMULA-NOTE"
    assert by_col["Submitter"] == "'+cmd|' /C calc'!A0"
    assert by_col["Void Reason"] == "'-1+2"

    a_sheet = wb["Activity Summary"]
    assert a_sheet.freeze_panes == "A2"
    a_headers = [cell.value for cell in a_sheet[1]]
    assert a_headers == [
        "Activity",
        "Fee",
        "Paid Entries",
        "Pending Entries",
        "Unpaid Entries",
        "Expected Total",
        "Verified Total",
    ]
    act_rows = [
        dict(zip(a_headers, [c.value for c in r], strict=True))
        for r in a_sheet.iter_rows(min_row=2)
    ]
    assert {r["Activity"] for r in act_rows} == {"Activity Alpha", "Activity Beta"}


# --- Phase 4 (T015): Offline-Ready Printable Fee Verification Register ---------------------------


def test_fee_register_rbac_and_no_store_header(env: dict[str, Any]) -> None:
    fest = env["festival"]
    org_c = _client_for(env["org_user"])
    admin_c = _client_for(env["admin_user"])
    mm_c = _client_for(env["mm_user"])
    scorer_c = _client_for(env["scorer_user"])
    anon_c = _client_for(None)
    u_member, p_member = _make_member("s29-reg-mem@example.test", "Register Member")
    mem_c = _client_for(u_member)
    EventRegistration.objects.create(category=env["cat_a_solo"], member=p_member)

    url = f"/api/v1/festivals/{fest.slug}/fee-verification-register/"

    # 200 for Organizer, Site Admin, AND Member Manager (_can_review_intake)
    for allowed in (org_c, admin_c, mm_c):
        res = allowed.get(url)
        assert res.status_code == 200
        assert res["Cache-Control"] == "private, no-store"
        assert res.data["festival"]["slug"] == fest.slug
        assert res.data["generated_at"]

    # Strict 403 for SCORER, MEMBER, and anonymous
    for blocked in (scorer_c, mem_c, anon_c):
        assert blocked.get(url).status_code == 403


def test_fee_register_receipt_codes_voided_omitted_free_and_summary(env: dict[str, Any]) -> None:
    fest = env["festival"]
    org_c = _client_for(env["org_user"])
    mm_c = _client_for(env["mm_user"])

    u_paid, p_paid = _make_member(
        "s29-fr-paid@example.test",
        "Paid Player",
        full_name_hi="भुगतान खिलाड़ी",
        father_or_spouse_name="Guardian Paid",
        village="Village Alpha",
        village_hi="गांव अल्फा",
        phone="+919855550001",
    )
    u_part, p_part = _make_member(
        "s29-fr-part@example.test",
        "Partial Player",
        father_or_spouse_name="Guardian Partial",
        village="Village Beta",
        village_hi="गांव बीटा",
        phone="+919855550002",
    )
    u_pend, p_pend = _make_member(
        "s29-fr-pend@example.test",
        "Pending Player",
        village="Village Alpha",
        phone="+919855550003",
    )
    u_rej, p_rej = _make_member(
        "s29-fr-rej@example.test",
        "Rejected Player",
        village="Village Gamma",
        phone="+919855550004",
    )
    _, p_free = _make_member(
        "s29-fr-free@example.test",
        "Free Only Player",
        village="Village Alpha",
        phone="+919855550005",
    )

    # p_paid: Activity Alpha Solo + Pair (deduplicated 100 under PER_ACTIVITY) + Free (0)
    r_paid_a = EventRegistration.objects.create(category=env["cat_a_solo"], member=p_paid)
    team = Team.objects.create(category=env["cat_a_pair"], name="Register Pair")
    TeamMember.objects.create(team=team, member=p_paid)
    r_paid_pair = EventRegistration.objects.create(category=env["cat_a_pair"], team=team)
    EventRegistration.objects.create(category=env["cat_free"], member=p_paid)

    rcpt_paid = _upload_receipt(_client_for(u_paid), fest, [r_paid_a, r_paid_pair])
    org_c.post(f"/api/v1/payment-receipts/{rcpt_paid['id']}/approve/", {}, format="json")

    # p_part: Activity Alpha VERIFIED + Activity Beta VOIDED (voided code must be omitted)
    r_part_a = EventRegistration.objects.create(category=env["cat_a_solo"], member=p_part)
    r_part_b = EventRegistration.objects.create(category=env["cat_b_solo"], member=p_part)
    rcpt_part_a = _upload_receipt(_client_for(u_part), fest, [r_part_a])
    org_c.post(f"/api/v1/payment-receipts/{rcpt_part_a['id']}/approve/", {}, format="json")
    rcpt_part_b_void = _upload_receipt(_client_for(u_part), fest, [r_part_b])
    org_c.post(f"/api/v1/payment-receipts/{rcpt_part_b_void['id']}/approve/", {}, format="json")
    org_c.post(
        f"/api/v1/payment-receipts/{rcpt_part_b_void['id']}/void/",
        {"void_reason": "Wrong bank slip"},
        format="json",
    )

    # p_pend: Activity Alpha PENDING (code must be omitted)
    r_pend_a = EventRegistration.objects.create(category=env["cat_a_solo"], member=p_pend)
    rcpt_pend = _upload_receipt(_client_for(u_pend), fest, [r_pend_a])

    # p_rej: Activity Alpha REJECTED (code must be omitted)
    r_rej_a = EventRegistration.objects.create(category=env["cat_a_solo"], member=p_rej)
    rcpt_rej = _upload_receipt(_client_for(u_rej), fest, [r_rej_a])
    org_c.post(f"/api/v1/payment-receipts/{rcpt_rej['id']}/reject/", {}, format="json")

    # p_free: Activity Free only
    EventRegistration.objects.create(category=env["cat_free"], member=p_free)

    res = mm_c.get(f"/api/v1/festivals/{fest.slug}/fee-verification-register/")
    assert res.status_code == 200
    assert res.data["summary"] == {
        "total_participants": 5,
        "fully_paid_count": 1,
        "partial_or_unpaid_count": 3,
        "free_only_count": 1,
    }

    by_name = {r["display_name"]: r for r in res.data["rows"]}

    paid_row = by_name["Paid Player"]
    assert paid_row["display_name_hi"] == "भुगतान खिलाड़ी"
    assert paid_row["father_or_spouse_name"] == "Guardian Paid"
    assert paid_row["village_unit"] == "Village Alpha"
    assert paid_row["village_unit_hi"] == "गांव अल्फा"
    assert paid_row["phone"] == "+919855550001"
    assert paid_row["total_due"] == 0
    assert paid_row["total_verified"] == 100
    paid_games = {g["module_name"]: g for g in paid_row["games"]}
    assert paid_games["Activity Alpha"]["payment_status"] == "VERIFIED"
    assert paid_games["Activity Alpha"]["fee_due"] == 0
    assert paid_games["Activity Alpha"]["receipt_code"] == rcpt_paid["reference_code"]
    assert set(paid_games["Activity Alpha"]["category_names"]) == {"Open Solo", "Open Pair"}
    assert paid_games["Activity Free"]["payment_status"] == "FREE"
    assert paid_games["Activity Free"]["fee_due"] == 0
    assert paid_games["Activity Free"]["receipt_code"] == ""

    part_row = by_name["Partial Player"]
    assert part_row["total_due"] == 150
    assert part_row["total_verified"] == 100
    part_games = {g["module_name"]: g for g in part_row["games"]}
    assert part_games["Activity Alpha"]["payment_status"] == "VERIFIED"
    assert part_games["Activity Alpha"]["receipt_code"] == rcpt_part_a["reference_code"]
    assert part_games["Activity Beta"]["payment_status"] == "UNVERIFIED"
    assert part_games["Activity Beta"]["fee_due"] == 150
    assert part_games["Activity Beta"]["receipt_code"] == ""
    assert rcpt_part_b_void["reference_code"] not in json.dumps(res.data, default=str)

    pend_row = by_name["Pending Player"]
    assert pend_row["total_due"] == 100
    assert pend_row["total_verified"] == 0
    assert pend_row["games"][0]["payment_status"] == "PENDING"
    assert pend_row["games"][0]["receipt_code"] == ""
    assert rcpt_pend["reference_code"] not in json.dumps(res.data, default=str)

    rej_row = by_name["Rejected Player"]
    assert rej_row["total_due"] == 100
    assert rej_row["total_verified"] == 0
    assert rej_row["games"][0]["payment_status"] == "REJECTED"
    assert rej_row["games"][0]["receipt_code"] == ""
    assert rcpt_rej["reference_code"] not in json.dumps(res.data, default=str)

    free_row = by_name["Free Only Player"]
    assert free_row["total_due"] == 0
    assert free_row["total_verified"] == 0
    assert free_row["games"][0]["payment_status"] == "FREE"
    assert free_row["games"][0]["fee_due"] == 0
    assert free_row["games"][0]["receipt_code"] == ""


def test_fee_register_grouping_module_filter_validation_and_no_n_plus_one(
    env: dict[str, Any],
) -> None:
    fest = env["festival"]
    org_c = _client_for(env["org_user"])
    url = f"/api/v1/festivals/{fest.slug}/fee-verification-register/"

    _, p_z = _make_member("s29-fg-z@example.test", "Zara Beta", village="Village Alpha")
    _, p_a = _make_member("s29-fg-a@example.test", "Aarav Alpha", village="Village Zulu")
    _, p_blank = _make_member("s29-fg-b@example.test", "Blank Village", village="")

    EventRegistration.objects.create(category=env["cat_b_solo"], member=p_z)
    EventRegistration.objects.create(category=env["cat_a_solo"], member=p_a)
    EventRegistration.objects.create(category=env["cat_a_solo"], member=p_blank)

    # group_by=player (default): alphabetical by display_name
    by_player = org_c.get(url, {"group_by": "player"})
    assert by_player.status_code == 200
    assert [r["display_name"] for r in by_player.data["rows"]] == [
        "Aarav Alpha",
        "Blank Village",
        "Zara Beta",
    ]

    # group_by=village: non-empty village sorted, blanks last
    by_village = org_c.get(url, {"group_by": "village"})
    assert by_village.status_code == 200
    assert [r["display_name"] for r in by_village.data["rows"]] == [
        "Zara Beta",
        "Aarav Alpha",
        "Blank Village",
    ]

    # group_by=activity: sorted by first matching module name then participant name
    by_activity = org_c.get(url, {"group_by": "activity"})
    assert by_activity.status_code == 200
    assert [r["display_name"] for r in by_activity.data["rows"]] == [
        "Aarav Alpha",
        "Blank Village",
        "Zara Beta",
    ]

    # Optional module filter restricts both rows and games
    only_beta = org_c.get(url, {"module": str(env["mod_two"].id)})
    assert only_beta.status_code == 200
    assert [r["display_name"] for r in only_beta.data["rows"]] == ["Zara Beta"]
    assert [g["module_name"] for g in only_beta.data["rows"][0]["games"]] == ["Activity Beta"]

    # Validation errors -> 400
    bad_group = org_c.get(url, {"group_by": "invalid"})
    assert bad_group.status_code == 400
    assert bad_group.data["code"] == "invalid_group_by"

    bad_mod = org_c.get(url, {"module": "not-a-uuid"})
    assert bad_mod.status_code == 400
    assert bad_mod.data["code"] == "invalid_module_id"

    # Query count stays constant when adding more participants & verified receipts (no N+1)
    with CaptureQueriesContext(connection) as ctx_before:
        org_c.get(url)
    for i in range(5):
        _, extra = _make_member(f"s29-fgn1-{i}@example.test", f"Extra Reg {i}")
        ex_reg = EventRegistration.objects.create(category=env["cat_a_solo"], member=extra)
        ex_sub = _upload_receipt(_client_for(None), fest, [ex_reg])
        org_c.post(f"/api/v1/payment-receipts/{ex_sub['id']}/approve/", {}, format="json")
    with CaptureQueriesContext(connection) as ctx_after:
        org_c.get(url)
    assert len(ctx_after) == len(ctx_before), (
        f"Expected constant query count, got {len(ctx_before)} vs {len(ctx_after)}"
    )


def test_fee_register_per_entry_multiple_receipt_codes_dedup_and_exclusion(
    env: dict[str, Any],
) -> None:
    fest = env["festival"]
    mod_one = env["mod_one"]
    mod_one.fee_billing_basis_override = Festival.FeeBillingBasis.PER_ENTRY
    mod_one.save(update_fields=["fee_billing_basis_override"])

    org_c = _client_for(env["org_user"])
    mm_c = _client_for(env["mm_user"])

    # Player 1: 2 entries paid via 2 distinct active VERIFIED receipts -> both codes joined.
    u_multi, p_multi = _make_member("s29-pe-multi@example.test", "Per Entry Multi")
    r_m1 = EventRegistration.objects.create(category=env["cat_a_solo"], member=p_multi)
    team_m = Team.objects.create(category=env["cat_a_pair"], name="PE Multi Pair")
    TeamMember.objects.create(team=team_m, member=p_multi)
    r_m2 = EventRegistration.objects.create(category=env["cat_a_pair"], team=team_m)

    rcpt_m1 = _upload_receipt(_client_for(u_multi), fest, [r_m1], transaction_note="PE-1")
    rcpt_m2 = _upload_receipt(_client_for(u_multi), fest, [r_m2], transaction_note="PE-2")
    org_c.post(f"/api/v1/payment-receipts/{rcpt_m1['id']}/approve/", {}, format="json")
    org_c.post(f"/api/v1/payment-receipts/{rcpt_m2['id']}/approve/", {}, format="json")

    # Player 2: 2 entries sharing the same active VERIFIED receipt -> deduplicated to 1 code.
    u_shared, p_shared = _make_member("s29-pe-shared@example.test", "Per Entry Shared")
    r_s1 = EventRegistration.objects.create(category=env["cat_a_solo"], member=p_shared)
    team_s = Team.objects.create(category=env["cat_a_pair"], name="PE Shared Pair")
    TeamMember.objects.create(team=team_s, member=p_shared)
    r_s2 = EventRegistration.objects.create(category=env["cat_a_pair"], team=team_s)

    rcpt_shared = _upload_receipt(
        _client_for(u_shared), fest, [r_s1, r_s2], transaction_note="PE-S"
    )
    org_c.post(f"/api/v1/payment-receipts/{rcpt_shared['id']}/approve/", {}, format="json")

    # Player 3: 1 entry VERIFIED, 1 entry VOIDED -> UNVERIFIED and empty receipt_code.
    u_void, p_void = _make_member("s29-pe-void@example.test", "Per Entry Void")
    r_v1 = EventRegistration.objects.create(category=env["cat_a_solo"], member=p_void)
    team_v = Team.objects.create(category=env["cat_a_pair"], name="PE Void Pair")
    TeamMember.objects.create(team=team_v, member=p_void)
    r_v2 = EventRegistration.objects.create(category=env["cat_a_pair"], team=team_v)

    rcpt_v1 = _upload_receipt(_client_for(u_void), fest, [r_v1], transaction_note="PE-V1")
    rcpt_v2 = _upload_receipt(_client_for(u_void), fest, [r_v2], transaction_note="PE-V2")
    org_c.post(f"/api/v1/payment-receipts/{rcpt_v1['id']}/approve/", {}, format="json")
    org_c.post(f"/api/v1/payment-receipts/{rcpt_v2['id']}/approve/", {}, format="json")
    org_c.post(
        f"/api/v1/payment-receipts/{rcpt_v2['id']}/void/",
        {"void_reason": "Bounced transfer"},
        format="json",
    )

    # Player 4: 1 entry VERIFIED, 1 entry PENDING -> PENDING and empty receipt_code.
    u_pend, p_pend = _make_member("s29-pe-pend@example.test", "Per Entry Pending")
    r_p1 = EventRegistration.objects.create(category=env["cat_a_solo"], member=p_pend)
    team_p = Team.objects.create(category=env["cat_a_pair"], name="PE Pending Pair")
    TeamMember.objects.create(team=team_p, member=p_pend)
    r_p2 = EventRegistration.objects.create(category=env["cat_a_pair"], team=team_p)

    rcpt_p1 = _upload_receipt(_client_for(u_pend), fest, [r_p1], transaction_note="PE-P1")
    rcpt_p2 = _upload_receipt(_client_for(u_pend), fest, [r_p2], transaction_note="PE-P2")
    org_c.post(f"/api/v1/payment-receipts/{rcpt_p1['id']}/approve/", {}, format="json")

    res = mm_c.get(f"/api/v1/festivals/{fest.slug}/fee-verification-register/")
    assert res.status_code == 200
    assert res["Cache-Control"] == "private, no-store"

    by_name = {r["display_name"]: r for r in res.data["rows"]}

    multi_game = by_name["Per Entry Multi"]["games"][0]
    assert multi_game["payment_status"] == "VERIFIED"
    assert multi_game["fee_due"] == 0
    expected_multi_order = sorted(
        [(r_m1, rcpt_m1["reference_code"]), (r_m2, rcpt_m2["reference_code"])],
        key=lambda pair: (
            pair[0].category.created_at,
            pair[0].category.name,
            pair[0].created_at,
            pair[0].id,
        ),
    )
    assert multi_game["receipt_code"] == ", ".join(code for _, code in expected_multi_order)
    assert by_name["Per Entry Multi"]["total_verified"] == 200
    assert by_name["Per Entry Multi"]["total_due"] == 0

    shared_game = by_name["Per Entry Shared"]["games"][0]
    assert shared_game["payment_status"] == "VERIFIED"
    assert shared_game["fee_due"] == 0
    assert shared_game["receipt_code"] == rcpt_shared["reference_code"]
    assert by_name["Per Entry Shared"]["total_verified"] == 200

    void_game = by_name["Per Entry Void"]["games"][0]
    assert void_game["payment_status"] == "UNVERIFIED"
    assert void_game["fee_due"] == 100
    assert void_game["receipt_code"] == ""
    assert by_name["Per Entry Void"]["total_verified"] == 100
    assert by_name["Per Entry Void"]["total_due"] == 100

    pend_game = by_name["Per Entry Pending"]["games"][0]
    assert pend_game["payment_status"] == "PENDING"
    assert pend_game["fee_due"] == 100
    assert pend_game["receipt_code"] == ""
    assert by_name["Per Entry Pending"]["total_verified"] == 100
    assert by_name["Per Entry Pending"]["total_due"] == 100

    raw_json = json.dumps(res.data, default=str)
    assert rcpt_v2["reference_code"] not in raw_json
    assert rcpt_p2["reference_code"] not in raw_json
