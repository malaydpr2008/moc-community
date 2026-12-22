"""Spec 028 (US1 & US3) tests: fees, receipts, privacy, merge, deadlines, caps & prompts."""

from __future__ import annotations

import datetime
import io
import tempfile
import uuid
from typing import Any

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment, User
from accounts.services.guests import merge_guest_into_profile
from accounts.services.roles import assign_role
from core.history import CHANGED
from core.history import diff as history_diff
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    EntryPaymentStatus,
    EventCategory,
    EventInfo,
    EventRegistration,
    Festival,
    ParticipantPaymentStatus,
    PaymentReceipt,
    PaymentReceiptTarget,
    RegistrationRequest,
    Team,
    TeamMember,
)
from events.services.caps import evaluate_member_combined_caps, evaluate_selection_caps
from events.tests.intake_client import IntakeClient

pytestmark = pytest.mark.usefixtures("photo_payments")


def _make_member(
    email: str,
    full_name: str,
    *,
    full_name_hi: str = "",
    village: str = "Village A",
    phone: str = "+919800000001",
    dob: datetime.date | None = datetime.date(1998, 5, 10),
    gender: str = MemberProfile.Gender.MALE,
) -> tuple[User, MemberProfile]:
    user = User.objects.create_user(email=email)
    profile = MemberProfile.objects.create(
        user=user,
        full_name=full_name,
        full_name_hi=full_name_hi,
        village_unit=village,
        phone=phone,
        email=email,
        date_of_birth=dob,
        gender=gender,
    )
    return user, profile


def _make_guest(
    full_name: str,
    *,
    village: str = "Village B",
    phone: str = "",
) -> MemberProfile:
    return MemberProfile.objects.create(
        user=None,
        full_name=full_name,
        village_unit=village,
        phone=phone,
        is_guest_profile=True,
    )


def _make_jpeg_bytes(size: tuple[int, int] = (400, 300)) -> bytes:
    img = Image.new("RGB", size, color=(60, 140, 210))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


def _upload_image(name: str = "receipt.jpg") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, _make_jpeg_bytes(), content_type="image/jpeg")


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    cache.clear()


@pytest.fixture
def seed_env() -> dict[str, Any]:
    admin_user, admin = _make_member("s28-admin@example.test", "Site Admin", phone="+919100000001")
    assign_role(admin, RoleAssignment.Role.ADMIN)

    org_user, org = _make_member("s28-org@example.test", "Fest Organizer", phone="+919100000002")

    fest = Festival.objects.create(
        title="Spec 028 Fee Fest",
        title_hi="स्पेक 028 शुल्क उत्सव",
        is_published=True,
        public_intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
        fee_billing_basis=Festival.FeeBillingBasis.PER_ACTIVITY,
        fee_instructions="Pay at registration desk.",
        fee_instructions_hi="पंजीकरण काउंटर पर भुगतान करें।",
    )
    assign_role(org, RoleAssignment.Role.ORGANIZER, scope_festival_id=fest.id)

    mod_g1 = ActivityModule.objects.create(
        festival=fest,
        name="Game One",
        name_hi="खेल एक",
        slug="game-one",
        entry_fee_amount=100,
    )
    g1_singles = EventCategory.objects.create(
        module=mod_g1,
        name="Singles",
        name_hi="एकल",
        entry_type=EventCategory.EntryType.SOLO,
    )
    g1_doubles = EventCategory.objects.create(
        module=mod_g1,
        name="Doubles",
        name_hi="युगल",
        entry_type=EventCategory.EntryType.DOUBLES,
    )

    mod_g2 = ActivityModule.objects.create(
        festival=fest,
        name="Game Two",
        name_hi="खेल दो",
        slug="game-two",
        entry_fee_amount=100,
    )
    g2_solo = EventCategory.objects.create(
        module=mod_g2,
        name="Open",
        name_hi="ओपन",
        entry_type=EventCategory.EntryType.SOLO,
    )

    mod_free = ActivityModule.objects.create(
        festival=fest,
        name="Game Three Free",
        name_hi="खेल तीन निशुल्क",
        slug="game-three-free",
        entry_fee_amount=0,
    )
    g3_free = EventCategory.objects.create(
        module=mod_free,
        name="Showcase",
        name_hi="प्रस्तुति",
        entry_type=EventCategory.EntryType.SOLO,
    )

    return {
        "admin_user": admin_user,
        "admin": admin,
        "org_user": org_user,
        "org": org,
        "fest": fest,
        "mod_g1": mod_g1,
        "g1_singles": g1_singles,
        "g1_doubles": g1_doubles,
        "mod_g2": mod_g2,
        "g2_solo": g2_solo,
        "mod_free": mod_free,
        "g3_free": g3_free,
    }


@pytest.mark.django_db
def test_per_activity_vs_per_entry_billing_and_module_override(seed_env: dict[str, Any]) -> None:
    fest = seed_env["fest"]
    mod_g1 = seed_env["mod_g1"]
    mod_g2 = seed_env["mod_g2"]

    u1, p1 = _make_member("s28-p1@example.test", "Player Alpha", phone="+919800000011")
    _, partner = _make_member("s28-p1b@example.test", "Player Partner", phone="+919800000012")

    reg_s = EventRegistration.objects.create(category=seed_env["g1_singles"], member=p1)
    team = Team.objects.create(category=seed_env["g1_doubles"], name="Alpha Duo")
    TeamMember.objects.create(team=team, member=p1)
    TeamMember.objects.create(team=team, member=partner)
    reg_d = EventRegistration.objects.create(category=seed_env["g1_doubles"], team=team)
    reg_g2 = EventRegistration.objects.create(category=seed_env["g2_solo"], member=p1)

    p1_client = IntakeClient()
    p1_client.force_authenticate(user=u1)
    org_client = IntakeClient()
    org_client.force_authenticate(user=seed_env["org_user"])

    receipts_url = f"/api/v1/festivals/{fest.slug}/payment-receipts/"
    my_status_url = f"/api/v1/festivals/{fest.slug}/my-sheet-status/"

    # Under PER_ACTIVITY default: Singles + Doubles in Game One count as 1 unit (₹100),
    # plus Game Two (₹100) => total_payable = 200 (NOT 300).
    status_before = p1_client.get(my_status_url)
    assert status_before.status_code == 200
    assert status_before.data["fee_summary"] == {
        "total_payable": 200,
        "verified_amount": 0,
        "pending_amount": 0,
        "balance_due": 200,
        "paid_units_count": 0,
        "unpaid_units_count": 2,
    }

    with tempfile.TemporaryDirectory() as media_dir, override_settings(MEDIA_ROOT=media_dir):
        # Submit receipt covering ONLY p1 for BOTH Singles and Doubles in Game One.
        sub = p1_client.post(
            receipts_url,
            {
                "image": _upload_image("g1.jpg"),
                "registration_ids": [str(reg_s.id), str(reg_d.id)],
                "member_ids": [str(p1.id)],
                "amount_text": "100",
            },
            format="multipart",
        )
        assert sub.status_code == 201
        receipt_id = sub.data["id"]

        # Staff inbox deduplicates expected_total_fee for Singles + Doubles under PER_ACTIVITY.
        inbox = org_client.get(receipts_url, {"status": "PENDING"})
        assert inbox.status_code == 200
        item = next(r for r in inbox.data["results"] if r["id"] == receipt_id)
        assert item["expected_total_fee"] == 100
        assert item["payable_units_count"] == 1
        assert len(item["targets"]) == 2

        # Approve receipt -> single PER_ACTIVITY EntryPaymentStatus row covers both entries.
        app = org_client.post(
            f"/api/v1/payment-receipts/{receipt_id}/approve/",
            {"review_note": "Verified Game One"},
            format="json",
        )
        assert app.status_code == 200
        eps_rows = EntryPaymentStatus.objects.filter(festival=fest, member=p1, module=mod_g1)
        assert eps_rows.count() == 1
        assert eps_rows.first().registration_id is None
        assert eps_rows.first().status == EntryPaymentStatus.Status.VERIFIED

        # Check my-sheet-status: both Game One entries VERIFIED; Game Two UNVERIFIED.
        status_after = p1_client.get(my_status_url)
        assert status_after.status_code == 200
        assert status_after.data["fee_summary"] == {
            "total_payable": 200,
            "verified_amount": 100,
            "pending_amount": 0,
            "balance_due": 100,
            "paid_units_count": 1,
            "unpaid_units_count": 1,
        }
        by_reg = {e["registration_id"]: e for e in status_after.data["my_entries"]}
        assert by_reg[str(reg_s.id)]["payment_status"] == "VERIFIED"
        assert by_reg[str(reg_d.id)]["payment_status"] == "VERIFIED"
        assert by_reg[str(reg_g2.id)]["payment_status"] == "UNVERIFIED"
        assert by_reg[str(reg_g2.id)]["fee_due"] == 100

        # Partner in Doubles was NOT selected in member_ids -> stays UNVERIFIED!
        staff_sheet = org_client.get(f"/api/v1/festivals/{fest.slug}/participant-sheet/")
        dbl_row = next(r for r in staff_sheet.data["rows"] if r["registration_id"] == str(reg_d.id))
        staff_members_by_id = {m["member_id"]: m for m in dbl_row["staff_members"]}
        assert staff_members_by_id[str(p1.id)]["payment_status"] == "VERIFIED"
        assert staff_members_by_id[str(p1.id)]["fee_due"] == 0
        assert staff_members_by_id[str(partner.id)]["payment_status"] == "UNVERIFIED"
        assert staff_members_by_id[str(partner.id)]["fee_due"] == 100

    # Module-level override: set Game One to PER_ENTRY while festival stays PER_ACTIVITY.
    mod_patch = org_client.patch(
        f"/api/v1/modules/{mod_g1.id}/",
        {"fee_billing_basis_override": "PER_ENTRY", "confirm_billing_basis_change": True},
        format="json",
    )
    assert mod_patch.status_code == 200
    assert mod_patch.data["fee_billing_basis_override"] == "PER_ENTRY"

    # Under PER_ENTRY override, Singles + Doubles in Game One become 2 separate ₹100 units,
    # while Game Two remains PER_ACTIVITY (1 unit ₹100) => total_payable = 300.
    override_status = p1_client.get(my_status_url)
    assert override_status.status_code == 200
    assert override_status.data["fee_summary"]["total_payable"] == 300
    assert override_status.data["fee_summary"]["unpaid_units_count"] == 3
    by_reg_override = {e["registration_id"]: e for e in override_status.data["my_entries"]}
    assert by_reg_override[str(reg_s.id)]["effective_fee_billing_basis"] == "PER_ENTRY"
    assert by_reg_override[str(reg_g2.id)]["effective_fee_billing_basis"] == "PER_ACTIVITY"

    # Verify PER_ENTRY receipt charges ₹200 for Singles + Doubles, and paying only Singles
    # leaves Doubles UNVERIFIED.
    mod_g2.fee_billing_basis_override = "PER_ACTIVITY"
    mod_g2.save(update_fields=["fee_billing_basis_override"])
    with tempfile.TemporaryDirectory() as media_dir, override_settings(MEDIA_ROOT=media_dir):
        sub_s = p1_client.post(
            receipts_url,
            {
                "image": _upload_image("s-only.jpg"),
                "registration_ids": [str(reg_s.id)],
                "member_ids": [str(p1.id)],
            },
            format="multipart",
        )
        assert sub_s.status_code == 201
        org_client.post(
            f"/api/v1/payment-receipts/{sub_s.data['id']}/approve/",
            {"review_note": "Singles only"},
            format="json",
        )
        after_s = p1_client.get(my_status_url)
        by_reg_s = {e["registration_id"]: e for e in after_s.data["my_entries"]}
        assert by_reg_s[str(reg_s.id)]["payment_status"] == "VERIFIED"
        assert by_reg_s[str(reg_d.id)]["payment_status"] == "UNVERIFIED"
        assert by_reg_s[str(reg_d.id)]["fee_due"] == 100
        assert after_s.data["fee_summary"]["verified_amount"] == 100
        assert after_s.data["fee_summary"]["balance_due"] == 200

        # Selecting both Singles + Doubles under PER_ENTRY shows expected_total_fee = 200 (2 units).
        sub_both = p1_client.post(
            receipts_url,
            {
                "image": _upload_image("both.jpg"),
                "registration_ids": [str(reg_s.id), str(reg_d.id)],
                "member_ids": [str(p1.id)],
            },
            format="multipart",
        )
        assert sub_both.status_code == 201
        inbox_both = org_client.get(receipts_url, {"status": "PENDING"})
        item_both = next(r for r in inbox_both.data["results"] if r["id"] == sub_both.data["id"])
        assert item_both["expected_total_fee"] == 200
        assert item_both["payable_units_count"] == 2


@pytest.mark.django_db
def test_partial_payment_isolation_and_rejection_rules(seed_env: dict[str, Any]) -> None:
    fest = seed_env["fest"]
    u1, p1 = _make_member("s28-iso@example.test", "Player Iso", phone="+919800000021")

    reg_g1 = EventRegistration.objects.create(category=seed_env["g1_singles"], member=p1)
    reg_g2 = EventRegistration.objects.create(category=seed_env["g2_solo"], member=p1)
    reg_free = EventRegistration.objects.create(category=seed_env["g3_free"], member=p1)

    p1_client = IntakeClient()
    p1_client.force_authenticate(user=u1)
    org_client = IntakeClient()
    org_client.force_authenticate(user=seed_env["org_user"])

    receipts_url = f"/api/v1/festivals/{fest.slug}/payment-receipts/"
    my_status_url = f"/api/v1/festivals/{fest.slug}/my-sheet-status/"

    with tempfile.TemporaryDirectory() as media_dir, override_settings(MEDIA_ROOT=media_dir):
        # Pay & approve Game One only.
        r1 = p1_client.post(
            receipts_url,
            {"image": _upload_image("g1.jpg"), "registration_ids": [str(reg_g1.id)]},
            format="multipart",
        )
        assert r1.status_code == 201
        org_client.post(
            f"/api/v1/payment-receipts/{r1.data['id']}/approve/",
            {"review_note": "Cash verified"},
            format="json",
        )

        # Submit two pending receipts for Game Two.
        r2a = p1_client.post(
            receipts_url,
            {"image": _upload_image("g2a.jpg"), "registration_ids": [str(reg_g2.id)]},
            format="multipart",
        )
        r2b = p1_client.post(
            receipts_url,
            {"image": _upload_image("g2b.jpg"), "registration_ids": [str(reg_g2.id)]},
            format="multipart",
        )
        assert r2a.status_code == 201 and r2b.status_code == 201

        st_pending = p1_client.get(my_status_url)
        assert st_pending.data["fee_summary"] == {
            "total_payable": 200,
            "verified_amount": 100,
            "pending_amount": 100,
            "balance_due": 100,
            "paid_units_count": 1,
            "unpaid_units_count": 1,
        }

        # Rejecting r2a keeps Game Two PENDING because r2b is still pending.
        org_client.post(
            f"/api/v1/payment-receipts/{r2a.data['id']}/reject/",
            {"review_note": "Blurry"},
            format="json",
        )
        by_reg = {e["registration_id"]: e for e in p1_client.get(my_status_url).data["my_entries"]}
        assert by_reg[str(reg_g1.id)]["payment_status"] == "VERIFIED"
        assert by_reg[str(reg_g2.id)]["payment_status"] == "PENDING"
        assert by_reg[str(reg_free.id)]["payment_status"] == "FREE"
        assert by_reg[str(reg_free.id)]["fee_due"] == 0

        # Rejecting r2b marks Game Two REJECTED without affecting Game One VERIFIED.
        org_client.post(
            f"/api/v1/payment-receipts/{r2b.data['id']}/reject/",
            {"review_note": "Wrong screenshot"},
            format="json",
        )
        by_reg2 = {e["registration_id"]: e for e in p1_client.get(my_status_url).data["my_entries"]}
        assert by_reg2[str(reg_g1.id)]["payment_status"] == "VERIFIED"
        assert by_reg2[str(reg_g2.id)]["payment_status"] == "REJECTED"
        assert by_reg2[str(reg_g2.id)]["fee_due"] == 100
        assert by_reg2[str(reg_g2.id)]["payment_note"] == "Wrong screenshot"
        assert by_reg2[str(reg_free.id)]["payment_status"] == "FREE"


@pytest.mark.django_db
def test_multi_game_and_family_receipt_deduplication(seed_env: dict[str, Any]) -> None:
    fest = seed_env["fest"]
    _, p1 = _make_member("s28-fam1@example.test", "Family Member One", phone="+919800000031")
    _, p2 = _make_member("s28-fam2@example.test", "Family Member Two", phone="+919800000032")

    # p1 enters Game One (Singles + Doubles) and Game Two => 2 units (₹200)
    r_p1_g1s = EventRegistration.objects.create(category=seed_env["g1_singles"], member=p1)
    team = Team.objects.create(category=seed_env["g1_doubles"], name="Family Pair")
    TeamMember.objects.create(team=team, member=p1)
    TeamMember.objects.create(team=team, member=p2)
    r_dbl = EventRegistration.objects.create(category=seed_env["g1_doubles"], team=team)
    r_p1_g2 = EventRegistration.objects.create(category=seed_env["g2_solo"], member=p1)
    # p2 enters Game Two + Free Showcase => 1 paid unit (₹100) + Game One via Doubles (₹100) = ₹200
    r_p2_g2 = EventRegistration.objects.create(category=seed_env["g2_solo"], member=p2)
    r_p2_free = EventRegistration.objects.create(category=seed_env["g3_free"], member=p2)

    anon = IntakeClient()
    org_client = IntakeClient()
    org_client.force_authenticate(user=seed_env["org_user"])
    receipts_url = f"/api/v1/festivals/{fest.slug}/payment-receipts/"

    with tempfile.TemporaryDirectory() as media_dir, override_settings(MEDIA_ROOT=media_dir):
        # Single player selecting 2 distinct paid games in 1 receipt.
        single_multi = anon.post(
            receipts_url,
            {
                "image": _upload_image("p1-multi.jpg"),
                "registration_ids": [str(r_p1_g1s.id), str(r_p1_g2.id)],
            },
            format="multipart",
        )
        assert single_multi.status_code == 201
        assert single_multi.data["covered_count"] == 2
        assert (
            PaymentReceiptTarget.objects.filter(
                receipt_id=single_multi.data["id"], member=p1
            ).count()
            == 2
        )

        # Combined family receipt covering p1 (G1S + G1D + G2) + p2 (G1D + G2 + Free)
        # => 4 unique paid payable units (₹400 total; Free excluded).
        fam_res = anon.post(
            receipts_url,
            {
                "image": _upload_image("family.jpg"),
                "registration_ids": [
                    str(r_p1_g1s.id),
                    str(r_dbl.id),
                    str(r_p1_g2.id),
                    str(r_p2_g2.id),
                    str(r_p2_free.id),
                ],
                "amount_text": "400",
            },
            format="multipart",
        )
        assert fam_res.status_code == 201
        fam_id = fam_res.data["id"]

        inbox = org_client.get(receipts_url, {"status": "PENDING"})
        fam_item = next(r for r in inbox.data["results"] if r["id"] == fam_id)
        assert fam_item["expected_total_fee"] == 400
        assert fam_item["payable_units_count"] == 4
        # Per-target metadata populated for staff inbox.
        g1_target = next(t for t in fam_item["targets"] if t["registration_id"] == str(r_p1_g1s.id))
        assert g1_target["module_name"] == "Game One"
        assert g1_target["module_name_hi"] == "खेल एक"
        assert g1_target["category_name"] == "Singles"
        assert g1_target["entry_fee_amount"] == 100

        # Approving creates no EntryPaymentStatus for the free game.
        org_client.post(
            f"/api/v1/payment-receipts/{fam_id}/approve/",
            {"review_note": "Family verified"},
            format="json",
        )
        assert not EntryPaymentStatus.objects.filter(
            festival=fest, module=seed_env["mod_free"]
        ).exists()
        assert (
            EntryPaymentStatus.objects.filter(
                festival=fest, status=EntryPaymentStatus.Status.VERIFIED
            ).count()
            == 4
        )


@pytest.mark.django_db
def test_zero_fee_only_receipt_rejected_when_fees_configured(seed_env: dict[str, Any]) -> None:
    fest = seed_env["fest"]
    _, p1 = _make_member("s28-free@example.test", "Player Free", phone="+919800000041")
    reg_free = EventRegistration.objects.create(category=seed_env["g3_free"], member=p1)
    reg_paid = EventRegistration.objects.create(category=seed_env["g1_singles"], member=p1)

    anon = IntakeClient()
    receipts_url = f"/api/v1/festivals/{fest.slug}/payment-receipts/"

    with tempfile.TemporaryDirectory() as media_dir, override_settings(MEDIA_ROOT=media_dir):
        # Exclusively zero-fee selection rejected with 400 no_payable_entries_selected.
        bad = anon.post(
            receipts_url,
            {"image": _upload_image("free-only.jpg"), "registration_ids": [str(reg_free.id)]},
            format="multipart",
        )
        assert bad.status_code == 400
        assert bad.data["code"] == "no_payable_entries_selected"
        assert PaymentReceipt.objects.filter(festival=fest).count() == 0

        # Mixing paid + free succeeds; only paid unit tracked in EntryPaymentStatus.
        mixed = anon.post(
            receipts_url,
            {
                "image": _upload_image("mixed.jpg"),
                "registration_ids": [str(reg_free.id), str(reg_paid.id)],
            },
            format="multipart",
        )
        assert mixed.status_code == 201
        assert EntryPaymentStatus.objects.filter(
            festival=fest, member=p1, module=seed_env["mod_g1"]
        ).exists()
        assert not EntryPaymentStatus.objects.filter(
            festival=fest, member=p1, module=seed_env["mod_free"]
        ).exists()


@pytest.mark.django_db
def test_legacy_zero_fee_festival_backward_compatibility() -> None:
    org_user, org = _make_member("s28-leg-org@example.test", "Legacy Org", phone="+919100000050")
    p_user, p1 = _make_member("s28-leg-p1@example.test", "Legacy Player", phone="+919800000051")
    fest = Festival.objects.create(
        title="Legacy Zero Fee Fest",
        is_published=True,
        public_intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
    )
    assign_role(org, RoleAssignment.Role.ORGANIZER, scope_festival_id=fest.id)
    mod = ActivityModule.objects.create(
        festival=fest, name="Legacy Game", slug="legacy-game", entry_fee_amount=0
    )
    cat = EventCategory.objects.create(
        module=mod, name="Open", entry_type=EventCategory.EntryType.SOLO
    )
    reg = EventRegistration.objects.create(category=cat, member=p1)

    p_client = IntakeClient()
    p_client.force_authenticate(user=p_user)
    org_client = IntakeClient()
    org_client.force_authenticate(user=org_user)
    receipts_url = f"/api/v1/festivals/{fest.slug}/payment-receipts/"

    with tempfile.TemporaryDirectory() as media_dir, override_settings(MEDIA_ROOT=media_dir):
        # Legacy zero-fee festival accepts receipt upload cleanly without 400 error.
        sub = p_client.post(
            receipts_url,
            {"image": _upload_image("legacy.jpg"), "registration_ids": [str(reg.id)]},
            format="multipart",
        )
        assert sub.status_code == 201
        assert ParticipantPaymentStatus.objects.get(festival=fest, member=p1).status == "PENDING"
        assert EntryPaymentStatus.objects.filter(festival=fest).count() == 0

        org_client.post(
            f"/api/v1/payment-receipts/{sub.data['id']}/approve/",
            {"review_note": "Legacy verified"},
            format="json",
        )
        assert ParticipantPaymentStatus.objects.get(festival=fest, member=p1).status == "VERIFIED"

        staff_sheet = org_client.get(f"/api/v1/festivals/{fest.slug}/participant-sheet/")
        row = next(r for r in staff_sheet.data["rows"] if r["registration_id"] == str(reg.id))
        assert row["staff_fields"]["payment_status"] == "VERIFIED"
        assert row["staff_fields"]["fee_due"] == 0

        my_st = p_client.get(f"/api/v1/festivals/{fest.slug}/my-sheet-status/")
        assert my_st.status_code == 200
        assert my_st.data["my_entries"][0]["payment_status"] == "VERIFIED"
        assert my_st.data["fee_summary"]["total_payable"] == 0
        assert my_st.data["fee_summary"]["balance_due"] == 0


@pytest.mark.django_db
def test_billing_basis_change_confirmation_and_validation(seed_env: dict[str, Any]) -> None:
    fest = seed_env["fest"]
    mod_g1 = seed_env["mod_g1"]
    _, p1 = _make_member("s28-basis@example.test", "Player Basis", phone="+919800000061")

    org_client = IntakeClient()
    org_client.force_authenticate(user=seed_env["org_user"])
    fest_url = f"/api/v1/festivals/{fest.slug}/"
    mod_url = f"/api/v1/modules/{mod_g1.id}/"

    # Reject negative fee and invalid override.
    assert org_client.patch(mod_url, {"entry_fee_amount": -50}, format="json").status_code == 400
    assert (
        org_client.patch(
            mod_url, {"fee_billing_basis_override": "BOGUS"}, format="json"
        ).status_code
        == 400
    )

    # Without any verified EntryPaymentStatus rows, basis switch succeeds without confirmation.
    ok_free = org_client.patch(fest_url, {"fee_billing_basis": "PER_ENTRY"}, format="json")
    assert ok_free.status_code == 200
    assert ok_free.data["fee_billing_basis"] == "PER_ENTRY"

    # Switch back to PER_ACTIVITY and add a verified EntryPaymentStatus row.
    org_client.patch(fest_url, {"fee_billing_basis": "PER_ACTIVITY"}, format="json")
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=p1,
        module=mod_g1,
        registration=None,
        status=EntryPaymentStatus.Status.VERIFIED,
        fee_amount_snapshot=100,
    )

    # Switching now returns 409 billing_basis_change_confirmation_required.
    blocked = org_client.patch(fest_url, {"fee_billing_basis": "PER_ENTRY"}, format="json")
    assert blocked.status_code == 409
    assert blocked.data["code"] == "billing_basis_change_confirmation_required"
    fest.refresh_from_db()
    assert fest.fee_billing_basis == Festival.FeeBillingBasis.PER_ACTIVITY

    # Confirming succeeds with 200.
    confirmed = org_client.patch(
        fest_url,
        {"fee_billing_basis": "PER_ENTRY", "confirm_billing_basis_change": True},
        format="json",
    )
    assert confirmed.status_code == 200
    fest.refresh_from_db()
    assert fest.fee_billing_basis == Festival.FeeBillingBasis.PER_ENTRY


@pytest.mark.django_db
def test_entry_scoped_site_admin_direct_edit(seed_env: dict[str, Any]) -> None:
    fest = seed_env["fest"]
    mod_g1 = seed_env["mod_g1"]
    mod_g2 = seed_env["mod_g2"]
    _, p1 = _make_member("s28-de@example.test", "Player Admin Edit", phone="+919800000071")

    reg_g1 = EventRegistration.objects.create(category=seed_env["g1_singles"], member=p1)
    reg_g2 = EventRegistration.objects.create(category=seed_env["g2_solo"], member=p1)

    admin_client = IntakeClient()
    admin_client.force_authenticate(user=seed_env["admin_user"])
    edit_g1_url = f"/api/v1/festivals/{fest.slug}/participant-sheet/{reg_g1.id}/direct-edit/"

    # Invalid payment_status (FREE is computed display-only, not writable) rejected by serializer.
    bad = admin_client.patch(edit_g1_url, {"payment_status": "FREE"}, format="json")
    assert bad.status_code == 400
    assert "payment_status" in bad.data

    # Update Game One -> VERIFIED; Game Two stays untouched / UNVERIFIED.
    res = admin_client.patch(
        edit_g1_url,
        {"payment_status": "VERIFIED", "payment_note": "Desk cash #42"},
        format="json",
    )
    assert res.status_code == 200

    eps_g1 = EntryPaymentStatus.objects.get(festival=fest, member=p1, module=mod_g1)
    assert eps_g1.status == EntryPaymentStatus.Status.VERIFIED
    assert eps_g1.note == "Desk cash #42"
    assert not EntryPaymentStatus.objects.filter(festival=fest, member=p1, module=mod_g2).exists()

    # Staff sheet confirms Game One VERIFIED / fee_due=0, Game Two UNVERIFIED / fee_due=100.
    sheet = admin_client.get(f"/api/v1/festivals/{fest.slug}/participant-sheet/")
    rows_by_id = {r["registration_id"]: r for r in sheet.data["rows"]}
    assert rows_by_id[str(reg_g1.id)]["staff_fields"]["payment_status"] == "VERIFIED"
    assert rows_by_id[str(reg_g1.id)]["staff_fields"]["fee_due"] == 0
    assert rows_by_id[str(reg_g2.id)]["staff_fields"]["payment_status"] == "UNVERIFIED"
    assert rows_by_id[str(reg_g2.id)]["staff_fields"]["fee_due"] == 100

    # Under PER_ENTRY override, direct-editing Singles does NOT overwrite Doubles in same game.
    mod_g1.fee_billing_basis_override = Festival.FeeBillingBasis.PER_ENTRY
    mod_g1.save(update_fields=["fee_billing_basis_override"])
    team = Team.objects.create(category=seed_env["g1_doubles"], name="Edit Duo")
    TeamMember.objects.create(team=team, member=p1)
    reg_g1_dbl = EventRegistration.objects.create(category=seed_env["g1_doubles"], team=team)
    pe_res = admin_client.patch(
        edit_g1_url,
        {"payment_status": "VERIFIED", "payment_note": "Singles cash #99"},
        format="json",
    )
    assert pe_res.status_code == 200
    assert (
        EntryPaymentStatus.objects.get(
            festival=fest, member=p1, module=mod_g1, registration=reg_g1
        ).status
        == EntryPaymentStatus.Status.VERIFIED
    )
    assert not EntryPaymentStatus.objects.filter(
        festival=fest, member=p1, module=mod_g1, registration=reg_g1_dbl
    ).exists()

    # HistoryEntry masks payment_note.
    hist = HistoryEntry.objects.filter(
        action="event.participant.direct_edited", target_id=str(reg_g1.id)
    ).first()
    assert hist is not None
    assert hist.changes["payment"]["payment_note"] == CHANGED
    assert "Desk cash #42" not in str(hist.changes)


@pytest.mark.django_db
def test_guest_merge_preserves_highest_rank_entry_payment_status(seed_env: dict[str, Any]) -> None:
    fest = seed_env["fest"]
    mod_g1 = seed_env["mod_g1"]
    mod_g2 = seed_env["mod_g2"]

    guest = _make_guest("Guest Player", village="Village B")
    _, target = _make_member("s28-target@example.test", "Target Player", phone="+919800000081")

    # PER_ACTIVITY collision on mod_g1: guest has VERIFIED, target has PENDING => keep VERIFIED.
    receipt = PaymentReceipt.objects.create(
        reference_code="PAY-MRG001",
        festival=fest,
        image="private/receipts/dummy.jpg",
        image_content_type="image/jpeg",
        status=PaymentReceipt.Status.VERIFIED,
    )
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=guest,
        module=mod_g1,
        registration=None,
        status=EntryPaymentStatus.Status.VERIFIED,
        fee_amount_snapshot=100,
        verified_receipt=receipt,
        note="Verified guest receipt",
    )
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=target,
        module=mod_g1,
        registration=None,
        status=EntryPaymentStatus.Status.PENDING,
        fee_amount_snapshot=100,
    )

    # PER_ACTIVITY collision on mod_g2: guest has REJECTED, target has PENDING => keep PENDING.
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=guest,
        module=mod_g2,
        registration=None,
        status=EntryPaymentStatus.Status.REJECTED,
        fee_amount_snapshot=100,
        note="Rejected guest receipt",
    )
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=target,
        module=mod_g2,
        registration=None,
        status=EntryPaymentStatus.Status.PENDING,
        fee_amount_snapshot=100,
    )

    # PER_ENTRY duplicate registration collision in mod_g1 Singles:
    # guest has PENDING, target has UNVERIFIED => keep PENDING with zero duplicate rows.
    g_reg = EventRegistration.objects.create(category=seed_env["g1_singles"], member=guest)
    t_reg = EventRegistration.objects.create(category=seed_env["g1_singles"], member=target)
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=guest,
        module=mod_g1,
        registration=g_reg,
        status=EntryPaymentStatus.Status.PENDING,
        fee_amount_snapshot=100,
    )
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=target,
        module=mod_g1,
        registration=t_reg,
        status=EntryPaymentStatus.Status.UNVERIFIED,
        fee_amount_snapshot=100,
    )

    # Non-duplicate PER_ENTRY registration only on guest transfers cleanly to target.
    g_only_reg = EventRegistration.objects.create(category=seed_env["g2_solo"], member=guest)
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=guest,
        module=mod_g2,
        registration=g_only_reg,
        status=EntryPaymentStatus.Status.REJECTED,
        fee_amount_snapshot=100,
    )

    merge_guest_into_profile(guest, target)

    # Guest retired; no duplicate EntryPaymentStatus rows exist.
    assert not MemberProfile.objects.filter(pk=guest.id).exists()

    g1_pa = EntryPaymentStatus.objects.filter(
        festival=fest, member=target, module=mod_g1, registration__isnull=True
    )
    assert g1_pa.count() == 1
    assert g1_pa.first().status == EntryPaymentStatus.Status.VERIFIED
    assert g1_pa.first().verified_receipt_id == receipt.id

    g2_pa = EntryPaymentStatus.objects.filter(
        festival=fest, member=target, module=mod_g2, registration__isnull=True
    )
    assert g2_pa.count() == 1
    assert g2_pa.first().status == EntryPaymentStatus.Status.PENDING

    g1_pe = EntryPaymentStatus.objects.filter(festival=fest, member=target, registration=t_reg)
    assert g1_pe.count() == 1
    assert g1_pe.first().status == EntryPaymentStatus.Status.PENDING

    g2_pe = EntryPaymentStatus.objects.filter(festival=fest, member=target, registration=g_only_reg)
    assert g2_pe.count() == 1
    assert g2_pe.first().status == EntryPaymentStatus.Status.REJECTED


@pytest.mark.django_db
def test_strict_payment_privacy_and_history_masking(seed_env: dict[str, Any]) -> None:
    fest = seed_env["fest"]
    u_owner, owner = _make_member("s28-own@example.test", "Owner Player", phone="+919800000091")
    u_other, _ = _make_member("s28-oth@example.test", "Unrelated Player", phone="+919800000092")

    reg = EventRegistration.objects.create(category=seed_env["g1_singles"], member=owner)

    anon = IntakeClient()
    owner_c = IntakeClient()
    owner_c.force_authenticate(user=u_owner)
    other_c = IntakeClient()
    other_c.force_authenticate(user=u_other)
    org_c = IntakeClient()
    org_c.force_authenticate(user=seed_env["org_user"])

    sheet_url = f"/api/v1/festivals/{fest.slug}/participant-sheet/"
    receipts_url = f"/api/v1/festivals/{fest.slug}/payment-receipts/"
    my_status_url = f"/api/v1/festivals/{fest.slug}/my-sheet-status/"

    with tempfile.TemporaryDirectory() as media_dir, override_settings(MEDIA_ROOT=media_dir):
        sub = owner_c.post(
            receipts_url,
            {
                "image": _upload_image("priv.jpg"),
                "registration_ids": [str(reg.id)],
                "transaction_note": "SECRET-UTR-999",
            },
            format="multipart",
        )
        assert sub.status_code == 201
        receipt_id = sub.data["id"]

        org_c.post(
            f"/api/v1/payment-receipts/{receipt_id}/approve/",
            {"review_note": "SECRET-REVIEW-NOTE"},
            format="json",
        )

        # Public sheet exposes fee rules but ZERO private payment fields.
        pub = anon.get(sheet_url)
        assert pub.status_code == 200
        assert pub.data["festival"]["fee_billing_basis"] == "PER_ACTIVITY"
        assert pub.data["festival"]["fee_instructions"] == "Pay at registration desk."
        assert pub.data["festival"]["fee_instructions_hi"] == "पंजीकरण काउंटर पर भुगतान करें।"
        pub_row = next(r for r in pub.data["rows"] if r["registration_id"] == str(reg.id))
        assert pub_row["entry_fee_amount"] == 100
        pub_dump = str(pub.data)
        for forbidden in (
            "payment_status",
            "fee_due",
            "fee_summary",
            "payment_note",
            "staff_fields",
            "staff_members",
            "SECRET-UTR-999",
            "SECRET-REVIEW-NOTE",
        ):
            assert forbidden not in pub_dump

        # Unrelated signed-in member also sees zero payment data for owner and 403 on receipts.
        other_sheet = other_c.get(sheet_url)
        assert other_sheet.status_code == 200
        other_dump = str(other_sheet.data)
        for forbidden in ("payment_status", "fee_due", "fee_summary", "SECRET-REVIEW-NOTE"):
            assert forbidden not in other_dump
        assert other_c.get(receipts_url).status_code == 403
        assert other_c.get(f"/api/v1/payment-receipts/{receipt_id}/image/").status_code == 403

        # Unrelated member's my-sheet-status shows empty entries and zero fee_summary.
        other_my = other_c.get(my_status_url)
        assert other_my.status_code == 200
        assert other_my.data["my_entries"] == []
        assert other_my.data["fee_summary"]["total_payable"] == 0

        # Owner's my-sheet-status shows private entry status & fee summary accurately.
        own_my = owner_c.get(my_status_url)
        assert own_my.status_code == 200
        assert own_my.data["fee_summary"] == {
            "total_payable": 100,
            "verified_amount": 100,
            "pending_amount": 0,
            "balance_due": 0,
            "paid_units_count": 1,
            "unpaid_units_count": 0,
        }
        assert own_my.data["my_entries"][0]["payment_status"] == "VERIFIED"

    # Quick sanity check on Spec 028 PRIVATE_FIELDS history masking.
    masked = history_diff(
        {
            "nominee_phone": "",
            "nominator_phone": "",
            "nominator_name": "",
            "payment_note": "",
            "public_label": "old",
        },
        {
            "nominee_phone": "+919999999991",
            "nominator_phone": "+919999999992",
            "nominator_name": "Secret Nominator",
            "payment_note": "Secret Note",
            "public_label": "new",
        },
    )
    assert masked["nominee_phone"] == CHANGED
    assert masked["nominator_phone"] == CHANGED
    assert masked["nominator_name"] == CHANGED
    assert masked["payment_note"] == CHANGED
    assert masked["public_label"] == ["old", "new"]


# ---------------------------------------------------------------------------
# Spec 028 Phase 5 (US3 / T022): Deadlines, Cap Exemption & Custom Prompts
# ---------------------------------------------------------------------------


def _us3_intake_payload(
    *,
    full_name: str,
    phone: str,
    items: list[dict[str, Any]],
    village: str = "Village A",
    father_or_spouse_name: str = "Parent Alpha",
    gender: str = "MALE",
    approx_age: int = 24,
) -> dict[str, Any]:
    return {
        "idempotency_key": str(uuid.uuid4()),
        "request_type": "NEW",
        "full_name": full_name,
        "father_or_spouse_name": father_or_spouse_name,
        "gender": gender,
        "approx_age": approx_age,
        "village_unit": village,
        "phone": phone,
        "items": items,
    }


@pytest.mark.django_db
def test_us3_staggered_per_activity_deadlines() -> None:
    now = timezone.now()
    past = now - datetime.timedelta(days=2)
    future = now + datetime.timedelta(days=2)

    fest = Festival.objects.create(
        title="Staggered Deadline Fest",
        is_published=True,
        public_intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
        entries_close_at=past,
    )
    mod_closed = ActivityModule.objects.create(
        festival=fest,
        name="Closed Activity",
        slug="closed-activity",
        entries_close_at=past,
    )
    cat_closed = EventCategory.objects.create(
        module=mod_closed, name="Open", entry_type=EventCategory.EntryType.SOLO
    )
    mod_open = ActivityModule.objects.create(
        festival=fest,
        name="Extended Activity",
        slug="extended-activity",
        entries_close_at=future,
    )
    cat_open = EventCategory.objects.create(
        module=mod_open, name="Open", entry_type=EventCategory.EntryType.SOLO
    )
    mod_inherit = ActivityModule.objects.create(
        festival=fest,
        name="Inherited Closed Activity",
        slug="inherited-closed",
        entries_close_at=None,
    )
    cat_inherit = EventCategory.objects.create(
        module=mod_inherit, name="Open", entry_type=EventCategory.EntryType.SOLO
    )

    anon = IntakeClient()
    opts = anon.get(f"/api/v1/festivals/{fest.slug}/intake/options/")
    assert opts.status_code == 200
    mods_by_id = {str(m["id"]): m for m in opts.data["modules"]}
    assert mods_by_id[str(mod_closed.id)]["is_registration_closed"] is True
    assert mods_by_id[str(mod_inherit.id)]["is_registration_closed"] is True
    assert mods_by_id[str(mod_open.id)]["is_registration_closed"] is False

    submit_url = f"/api/v1/festivals/{fest.slug}/intake/"

    # After the last date only a late request is saved, for staff to decide (spec 032 FR-029).
    res_closed = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Player Late",
            phone="9800001001",
            items=[{"category_id": str(cat_closed.id)}],
        ),
        format="json",
    )
    assert res_closed.status_code == 201
    assert res_closed.data["status"] == "WAITING"
    assert res_closed.data["is_late"] is True

    # Module inheriting past festival.entries_close_at: the same.
    res_inherit = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Player Inherit Late",
            phone="9800001002",
            items=[{"category_id": str(cat_inherit.id)}],
        ),
        format="json",
    )
    assert res_inherit.status_code == 201
    assert res_inherit.data["is_late"] is True
    assert not EventRegistration.objects.filter(category__in=[cat_closed, cat_inherit]).exists()

    # Module with later override stays open even though festival.entries_close_at is in the past.
    res_open = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Player On Time",
            phone="9800001003",
            items=[{"category_id": str(cat_open.id)}],
        ),
        format="json",
    )
    assert res_open.status_code == 201
    assert EventRegistration.objects.filter(category=cat_open).count() == 1


@pytest.mark.django_db
def test_us3_cap_enforcement_and_cap_exemption() -> None:
    fest = Festival.objects.create(
        title="Cap Exemption Fest",
        is_published=True,
        public_intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
        max_sports_per_person=2,
        max_cultural_per_person=1,
    )
    sport_1 = ActivityModule.objects.create(
        festival=fest, name="Sport One", slug="sport-one", counts_toward_cap=True
    )
    sport_2 = ActivityModule.objects.create(
        festival=fest, name="Sport Two", slug="sport-two", counts_toward_cap=True
    )
    cult_1 = ActivityModule.objects.create(
        festival=fest,
        name="Cultural One",
        slug="cult-one",
        kind=ActivityModule.Kind.CULTURAL,
        counts_toward_cap=True,
    )
    cult_2 = ActivityModule.objects.create(
        festival=fest,
        name="Cultural Two",
        slug="cult-two",
        kind=ActivityModule.Kind.CULTURAL,
        counts_toward_cap=True,
    )
    showcase = ActivityModule.objects.create(
        festival=fest,
        name="Open Showcase",
        slug="open-showcase",
        kind=ActivityModule.Kind.CULTURAL,
        counts_toward_cap=False,
    )

    c_s1 = EventCategory.objects.create(
        module=sport_1, name="Open", entry_type=EventCategory.EntryType.SOLO
    )
    c_s2 = EventCategory.objects.create(
        module=sport_2, name="Open", entry_type=EventCategory.EntryType.SOLO
    )
    c_c1 = EventCategory.objects.create(
        module=cult_1, name="Open", entry_type=EventCategory.EntryType.SOLO
    )
    c_c2 = EventCategory.objects.create(
        module=cult_2, name="Open", entry_type=EventCategory.EntryType.SOLO
    )
    c_show = EventCategory.objects.create(
        module=showcase, name="Showcase", entry_type=EventCategory.EntryType.SOLO
    )

    # Selection cap helper: 2 Sports + 1 Cultural + 1 exempt Showcase passes.
    ok_eval = evaluate_selection_caps(fest, [sport_1, sport_2, cult_1, showcase])
    assert ok_eval["ok"] is True
    assert ok_eval["sports_count"] == 2
    assert ok_eval["cultural_count"] == 1

    # Adding a 2nd competitive Cultural violates max_cultural_per_person=1.
    bad_eval = evaluate_selection_caps(fest, [sport_1, sport_2, cult_1, cult_2])
    assert bad_eval["ok"] is False
    assert bad_eval["violations"][0]["bucket"] == "cultural"

    # Combined member cap check also ignores cap-exempt showcase.
    _, member = _make_member("s28-cap@example.test", "Cap Player", phone="+919800001010")
    EventRegistration.objects.create(category=c_s1, member=member)
    EventRegistration.objects.create(category=c_s2, member=member)
    EventRegistration.objects.create(category=c_c1, member=member)
    assert evaluate_member_combined_caps(fest, member, [showcase])["ok"] is True
    assert evaluate_member_combined_caps(fest, member, [cult_2])["ok"] is False

    # Intake API allows 2 Sports + 1 competitive Cultural + cap-exempt Showcase in one submit.
    anon = IntakeClient()
    submit_url = f"/api/v1/festivals/{fest.slug}/intake/"
    ok_res = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Cap Allowed Player",
            phone="9800001011",
            items=[
                {"category_id": str(c_s1.id)},
                {"category_id": str(c_s2.id)},
                {"category_id": str(c_c1.id)},
                {"category_id": str(c_show.id)},
            ],
        ),
        format="json",
    )
    assert ok_res.status_code == 201
    assert ok_res.data["status"] == RegistrationRequest.Status.AUTO_ADDED

    # Intake API flags/blocks 2nd competitive Cultural via entry_limit_exceeded.
    bad_res = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Cap Blocked Player",
            phone="9800001012",
            items=[
                {"category_id": str(c_s1.id)},
                {"category_id": str(c_s2.id)},
                {"category_id": str(c_c1.id)},
                {"category_id": str(c_c2.id)},
            ],
        ),
        format="json",
    )
    assert bad_res.status_code == 400
    assert bad_res.data["code"] == "entry_limit_exceeded"


@pytest.mark.django_db
def test_us3_intake_prompts_and_rules_declaration_validation() -> None:
    org_user, org = _make_member("s28-us3-org@example.test", "Prompt Org", phone="+919100001020")
    fest = Festival.objects.create(
        title="Prompt Validation Fest",
        is_published=True,
        public_intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
    )
    assign_role(org, RoleAssignment.Role.ORGANIZER, scope_festival_id=fest.id)
    mod = ActivityModule.objects.create(
        festival=fest,
        name="Creative Contest",
        slug="creative-contest",
        intake_prompts=[
            {
                "key": "medium",
                "label": "Medium",
                "label_hi": "माध्यम",
                "kind": "choice",
                "choices": [
                    {"value": "paper", "label": "Paper", "label_hi": "कागज़"},
                    {"value": "canvas", "label": "Canvas", "label_hi": "कैनवास"},
                ],
                "required": True,
                "is_public": False,
            },
            {
                "key": "theme_note",
                "label": "Theme Note",
                "label_hi": "विषय नोट",
                "kind": "text",
                "choices": [],
                "required": False,
                "is_public": True,
            },
        ],
        rules_declaration_required=True,
        rules_declaration_text="I confirm this is original work.",
        rules_declaration_text_hi="मैं पुष्टि करता हूँ कि यह मौलिक कार्य है।",
    )
    cat = EventCategory.objects.create(
        module=mod, name="Open", entry_type=EventCategory.EntryType.SOLO
    )

    org_c = IntakeClient()
    org_c.force_authenticate(user=org_user)
    anon = IntakeClient()
    submit_url = f"/api/v1/festivals/{fest.slug}/intake/"

    # ActivityModuleSerializer rejects >10 prompts and duplicate keys.
    too_many = [
        {"key": f"k{i}", "label": f"L{i}", "kind": "text", "required": False} for i in range(11)
    ]
    assert (
        org_c.patch(
            f"/api/v1/modules/{mod.id}/", {"intake_prompts": too_many}, format="json"
        ).status_code
        == 400
    )
    dup_keys = [
        {"key": "dup", "label": "One", "kind": "text", "required": False},
        {"key": "dup", "label": "Two", "kind": "text", "required": False},
    ]
    assert (
        org_c.patch(
            f"/api/v1/modules/{mod.id}/", {"intake_prompts": dup_keys}, format="json"
        ).status_code
        == 400
    )

    # Missing required prompt -> 400 intake_prompt_required.
    r_req = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Prompt Player One",
            phone="9800001021",
            items=[
                {
                    "category_id": str(cat.id),
                    "custom_responses": {},
                    "rules_declaration_accepted": True,
                }
            ],
        ),
        format="json",
    )
    assert r_req.status_code == 400
    assert r_req.data["code"] == "intake_prompt_required"
    assert r_req.data["prompt_key"] == "medium"
    assert str(r_req.data["module_id"]) == str(mod.id)

    # Invalid choice value -> 400 invalid_intake_prompt_value.
    r_choice = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Prompt Player Two",
            phone="9800001022",
            items=[
                {
                    "category_id": str(cat.id),
                    "custom_responses": {"medium": "stone"},
                    "rules_declaration_accepted": True,
                }
            ],
        ),
        format="json",
    )
    assert r_choice.status_code == 400
    assert r_choice.data["code"] == "invalid_intake_prompt_value"
    assert r_choice.data["prompt_key"] == "medium"

    # Text > 200 chars -> 400 invalid_intake_prompt_value.
    r_long = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Prompt Player Three",
            phone="9800001023",
            items=[
                {
                    "category_id": str(cat.id),
                    "custom_responses": {"medium": "paper", "theme_note": "a" * 201},
                    "rules_declaration_accepted": True,
                }
            ],
        ),
        format="json",
    )
    assert r_long.status_code == 400
    assert r_long.data["code"] == "invalid_intake_prompt_value"
    assert r_long.data["prompt_key"] == "theme_note"

    # Missing rules declaration -> 400 rules_declaration_required.
    r_decl = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Prompt Player Four",
            phone="9800001024",
            items=[
                {
                    "category_id": str(cat.id),
                    "custom_responses": {"medium": "paper"},
                    "rules_declaration_accepted": False,
                }
            ],
        ),
        format="json",
    )
    assert r_decl.status_code == 400
    assert r_decl.data["code"] == "rules_declaration_required"
    assert str(r_decl.data["module_id"]) == str(mod.id)

    # Valid submission ignores unknown keys cleanly.
    r_ok = anon.post(
        submit_url,
        _us3_intake_payload(
            full_name="Prompt Player Five",
            phone="9800001025",
            items=[
                {
                    "category_id": str(cat.id),
                    "custom_responses": {
                        "medium": "canvas",
                        "theme_note": "Village Sunrise",
                        "unknown_key": "ignored",
                    },
                    "rules_declaration_accepted": True,
                }
            ],
        ),
        format="json",
    )
    assert r_ok.status_code == 201
    reg = EventRegistration.objects.get(category=cat)
    assert reg.custom_intake_responses == {"medium": "canvas", "theme_note": "Village Sunrise"}
    assert reg.rules_declaration_accepted_at is not None


@pytest.mark.django_db
def test_us3_intake_responses_propagation_and_privacy() -> None:
    org_user, org = _make_member("s28-priv-org@example.test", "Privacy Org", phone="+919100001030")
    u_owner, owner = _make_member(
        "s28-priv-own@example.test",
        "Existing Owner",
        village="Village A",
        phone="+919800001031",
    )
    u_other, _ = _make_member("s28-priv-oth@example.test", "Other Member", phone="+919800001032")

    fest = Festival.objects.create(
        title="Prompt Privacy Fest",
        is_published=True,
        public_intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
    )
    assign_role(org, RoleAssignment.Role.ORGANIZER, scope_festival_id=fest.id)
    mod = ActivityModule.objects.create(
        festival=fest,
        name="Writing Contest",
        slug="writing-contest",
        intake_prompts=[
            {
                "key": "school_secret",
                "label": "School Name",
                "label_hi": "विद्यालय का नाम",
                "kind": "text",
                "choices": [],
                "required": True,
                "is_public": False,
            },
            {
                "key": "topic_public",
                "label": "Topic",
                "label_hi": "विषय",
                "kind": "text",
                "choices": [],
                "required": True,
                "is_public": True,
            },
        ],
        rules_declaration_required=True,
        rules_declaration_text="Original self-authored entry.",
        rules_declaration_text_hi="मौलिक स्व-रचित प्रविष्टि।",
    )
    cat = EventCategory.objects.create(
        module=mod, name="Open", entry_type=EventCategory.EntryType.SOLO
    )

    # Coordinators on EventInfo: one opted-in, one NOT opted-in.
    EventInfo.objects.create(
        festival=fest,
        contacts=[
            {
                "name": "Hidden Coord",
                "role": "Coordinator",
                "phone": "+919900001111",
                "show_phone": False,
                "module_ids": [str(mod.id)],
            },
            {
                "name": "Public Coord",
                "role": "Coordinator",
                "phone": "+919900002222",
                "show_phone": True,
                "module_ids": [str(mod.id)],
            },
        ],
    )

    anon = IntakeClient()
    org_c = IntakeClient()
    org_c.force_authenticate(user=org_user)
    owner_c = IntakeClient()
    owner_c.force_authenticate(user=u_owner)
    other_c = IntakeClient()
    other_c.force_authenticate(user=u_other)

    # Verify intake/options coordinators[] strictly strips phone when show_phone=False.
    opts = anon.get(f"/api/v1/festivals/{fest.slug}/intake/options/")
    assert opts.status_code == 200
    coords = {c["name"]: c for c in opts.data["modules"][0]["coordinators"]}
    assert coords["Hidden Coord"]["phone"] == ""
    assert coords["Hidden Coord"]["show_phone"] is False
    assert coords["Public Coord"]["phone"] == "+919900002222"
    assert coords["Public Coord"]["show_phone"] is True

    # Submit matching existing owner's phone/name so it routes to NEEDS_REVIEW (approval path).
    sub = anon.post(
        f"/api/v1/festivals/{fest.slug}/intake/",
        _us3_intake_payload(
            full_name=owner.full_name,
            village=owner.village_unit,
            phone="9800001031",
            items=[
                {
                    "category_id": str(cat.id),
                    "custom_responses": {
                        "school_secret": "TOP-SECRET-SCHOOL",
                        "topic_public": "Public Essay Title",
                    },
                    "rules_declaration_accepted": True,
                }
            ],
        ),
        format="json",
    )
    assert sub.status_code == 201
    req_obj = RegistrationRequest.objects.get(reference_code=sub.data["reference_code"])
    req_id = str(req_obj.id)

    # Staff requests list exposes custom_responses & rules_declaration_accepted_at.
    reqs = org_c.get(f"/api/v1/festivals/{fest.slug}/requests/")
    assert reqs.status_code == 200
    req_item = next(r for r in reqs.data["results"] if str(r["id"]) == req_id)
    assert req_item["items"][0]["custom_responses"] == {
        "school_secret": "TOP-SECRET-SCHOOL",
        "topic_public": "Public Essay Title",
    }
    assert req_item["items"][0]["rules_declaration_accepted_at"] is not None

    # Approve/link into existing owner if not already auto-added.
    if sub.data["status"] != RegistrationRequest.Status.AUTO_ADDED:
        app = org_c.post(
            f"/api/v1/requests/{req_id}/approve/",
            {"target_member_id": str(owner.id)},
            format="json",
        )
        assert app.status_code == 200

    # Verify propagation onto EventRegistration.
    reg = EventRegistration.objects.get(category=cat)
    assert reg.custom_intake_responses == {
        "school_secret": "TOP-SECRET-SCHOOL",
        "topic_public": "Public Essay Title",
    }
    assert reg.rules_declaration_accepted_at is not None

    # Public participant sheet exposes ONLY is_public=True response; zero private leakage.
    sheet_url = f"/api/v1/festivals/{fest.slug}/participant-sheet/"
    pub_sheet = anon.get(sheet_url)
    assert pub_sheet.status_code == 200
    pub_row = next(r for r in pub_sheet.data["rows"] if r["registration_id"] == str(reg.id))
    assert pub_row["public_intake_responses"] == [
        {
            "key": "topic_public",
            "label": "Topic",
            "label_hi": "विषय",
            "value": "Public Essay Title",
            "value_label": "",
            "value_label_hi": "",
        }
    ]
    assert "TOP-SECRET-SCHOOL" not in str(pub_sheet.data)
    assert "custom_intake_responses" not in str(pub_sheet.data)
    assert "rules_declaration_accepted_at" not in str(pub_sheet.data)

    # Unrelated signed-in member also sees zero private prompt answers.
    other_sheet = other_c.get(sheet_url)
    assert "TOP-SECRET-SCHOOL" not in str(other_sheet.data)
    assert "custom_intake_responses" not in str(other_sheet.data)

    # Staff view sees full custom_intake_responses & rules_declaration_accepted_at.
    staff_sheet = org_c.get(sheet_url)
    staff_row = next(r for r in staff_sheet.data["rows"] if r["registration_id"] == str(reg.id))
    staff_answers = {a["key"]: a for a in staff_row["staff_fields"]["custom_intake_responses"]}
    assert staff_answers["school_secret"]["value"] == "TOP-SECRET-SCHOOL"
    assert staff_answers["school_secret"]["is_public"] is False
    assert staff_answers["topic_public"]["is_public"] is True
    assert staff_row["staff_fields"]["rules_declaration_accepted_at"] is not None

    # Owner's my-sheet-status sees full answers & declaration timestamp when linked to owner.
    if reg.member_id == owner.id:
        my_st = owner_c.get(f"/api/v1/festivals/{fest.slug}/my-sheet-status/")
        assert my_st.status_code == 200
        owner_answers = {
            a["key"]: a for a in my_st.data["my_entries"][0]["custom_intake_responses"]
        }
        assert owner_answers["school_secret"]["value"] == "TOP-SECRET-SCHOOL"
        assert my_st.data["my_entries"][0]["rules_declaration_accepted_at"] is not None


# Convergence (T037 - T040, T043, T051).


def _joiner(seed_env: dict[str, Any]) -> tuple[APIClient, MemberProfile, EventCategory]:
    """A member on an event where members join themselves."""
    fest = seed_env["fest"]
    fest.who_can_join = Festival.WhoCanJoin.MEMBERS
    fest.save(update_fields=["who_can_join"])
    user, member = _make_member("s28-joiner@example.test", "Joining Member", phone="+919100000088")
    client = IntakeClient()
    client.force_authenticate(user=user)
    category = EventCategory.objects.get(
        module__festival=fest, name="Singles", module__name="Game One"
    )
    return client, member, category


def _organizer(seed_env: dict[str, Any]) -> APIClient:
    client = IntakeClient()
    client.force_authenticate(user=User.objects.get(email="s28-org@example.test"))
    return client


@pytest.mark.django_db
def test_self_join_closes_at_the_activitys_own_deadline(seed_env: dict[str, Any]) -> None:
    client, member, category = _joiner(seed_env)
    module = category.module
    closed_at = timezone.now() - datetime.timedelta(hours=1)
    module.entries_close_at = closed_at
    module.save(update_fields=["entries_close_at"])

    check = client.get(f"/api/v1/categories/{category.id}/join/")
    assert check.data["state"] == "closed"
    assert check.data["closes_at"] is not None
    url = f"/api/v1/categories/{category.id}/registrations/"
    refused = client.post(url, {}, format="json")
    assert refused.status_code == 400
    assert refused.data["detail"] == "closed"
    # Staff can still enter someone late.
    late = _organizer(seed_env).post(url, {"member_id": str(member.id)}, format="json")
    assert late.status_code == 201


@pytest.mark.django_db
def test_self_join_stays_open_past_the_events_deadline(seed_env: dict[str, Any]) -> None:
    client, _member, category = _joiner(seed_env)
    fest = seed_env["fest"]
    fest.entries_close_at = timezone.now() - datetime.timedelta(days=1)
    fest.save(update_fields=["entries_close_at"])
    category.module.entries_close_at = timezone.now() + datetime.timedelta(days=2)
    category.module.save(update_fields=["entries_close_at"])

    assert client.get(f"/api/v1/categories/{category.id}/join/").data["state"] == "open"
    res = client.post(f"/api/v1/categories/{category.id}/registrations/", {}, format="json")
    assert res.status_code == 201


@pytest.mark.django_db
def test_self_join_asks_the_questions_and_the_rules(seed_env: dict[str, Any]) -> None:
    client, member, category = _joiner(seed_env)
    module = category.module
    module.intake_prompts = [
        {"key": "style", "label": "Style", "kind": "text", "required": True, "is_public": False}
    ]
    module.rules_declaration_required = True
    module.save()
    url = f"/api/v1/categories/{category.id}/registrations/"

    missing = client.post(url, {}, format="json")
    assert missing.status_code == 400
    assert missing.data["code"] == "intake_prompt_required"
    answers = {"custom_responses": {"style": "Secret style"}}
    no_rules = client.post(url, answers, format="json")
    assert no_rules.status_code == 400
    assert no_rules.data["code"] == "rules_declaration_required"
    assert not EventRegistration.objects.filter(category=category, member=member).exists()

    done = client.post(url, {**answers, "rules_declaration_accepted": True}, format="json")
    assert done.status_code == 201
    # A staff-only answer is stored, and never sent back publicly.
    assert "Secret style" not in str(done.data)
    entry = EventRegistration.objects.get(category=category, member=member)
    assert entry.custom_intake_responses == {"style": "Secret style"}
    assert entry.rules_declaration_accepted_at is not None
    fest = seed_env["fest"]
    public = IntakeClient().get(f"/api/v1/festivals/{fest.slug}/participant-sheet/")
    assert "Secret style" not in str(public.data)


@pytest.mark.django_db
def test_correction_request_is_not_asked_for_the_rules_again(seed_env: dict[str, Any]) -> None:
    category = EventCategory.objects.get(name="Singles", module__name="Game One")
    category.module.rules_declaration_required = True
    category.module.intake_prompts = [
        {
            "key": "style",
            "label": "Style",
            "kind": "choice",
            "choices": [{"value": "a", "label": "A"}],
            "required": True,
        }
    ]
    category.module.save()
    url = f"/api/v1/festivals/{seed_env['fest'].slug}/intake/"

    def body(**item: Any) -> dict[str, Any]:
        return {
            "idempotency_key": str(uuid.uuid4()),
            "request_type": "CORRECTION",
            "full_name": "Correcting Person",
            "village_unit": "Village A",
            "gender": "MALE",
            "phone": "9829012345",
            "approx_age": 25,
            "correction_note": "Please fix my name",
            "items": [{"category_id": str(category.id), **item}],
        }

    assert IntakeClient().post(url, body(), format="json").status_code == 201
    wrong = IntakeClient().post(url, body(custom_responses={"style": "zzz"}), format="json")
    assert wrong.status_code == 400
    assert wrong.data["code"] == "invalid_intake_prompt_value"


@pytest.fixture
def legacy_env(seed_env: dict[str, Any]) -> dict[str, Any]:
    """An event from before Spec 028: no fees, one payment status per person."""
    fest = seed_env["fest"]
    ActivityModule.objects.filter(festival=fest).update(entry_fee_amount=0)
    _user, member = _make_member("s28-old@example.test", "Paid Earlier", phone="+919100000099")
    first = EventCategory.objects.get(name="Singles", module__name="Game One")
    other_module = ActivityModule.objects.create(festival=fest, name="Old Game", slug="old-game")
    other = EventCategory.objects.create(module=other_module, name="Open")
    entry = EventRegistration.objects.create(category=first, member=member)
    return {**seed_env, "member": member, "first": first, "other": other, "entry": entry}


def _enter_later(category: EventCategory, member: MemberProfile) -> None:
    """An entry made an hour from now, so the order does not depend on the clock's precision."""
    entry = EventRegistration.objects.create(category=category, member=member)
    later = timezone.now() + datetime.timedelta(hours=1)
    EventRegistration.objects.filter(pk=entry.pk).update(created_at=later)


def _staff_status(env: dict[str, Any]) -> dict[str, str]:
    data = _organizer(env).get(f"/api/v1/festivals/{env['fest'].slug}/participant-sheet/").data
    return {
        row["activity_name"]: str(row["staff_fields"]["payment_status"])
        for row in data["rows"]
        if row["player_name"] == "Paid Earlier"
    }


def _set_fee(env: dict[str, Any], category: EventCategory, fee: int = 100) -> None:
    res = _organizer(env).patch(
        f"/api/v1/modules/{category.module_id}/", {"entry_fee_amount": fee}, format="json"
    )
    assert res.status_code == 200


@pytest.mark.django_db
def test_old_verified_payment_is_kept_when_fees_start(legacy_env: dict[str, Any]) -> None:
    env = legacy_env
    ParticipantPaymentStatus.objects.create(
        festival=env["fest"], member=env["member"], status="VERIFIED", note="Paid in cash"
    )
    # Entered after the payment: this game was never paid for.
    _enter_later(env["other"], env["member"])

    _set_fee(env, env["first"])
    _set_fee(env, env["other"])

    assert _staff_status(env) == {"Game One": "VERIFIED", "Old Game": "UNVERIFIED"}
    kept = EntryPaymentStatus.objects.get(festival=env["fest"], member=env["member"])
    assert kept.note == "Paid in cash"
    public = IntakeClient().get(f"/api/v1/festivals/{env['fest'].slug}/participant-sheet/")
    assert "VERIFIED" not in str(public.data)
    assert "Paid in cash" not in str(public.data)


@pytest.mark.django_db
def test_old_verified_payment_covers_every_game_it_covered(legacy_env: dict[str, Any]) -> None:
    env = legacy_env
    EventRegistration.objects.create(category=env["other"], member=env["member"])
    ParticipantPaymentStatus.objects.create(
        festival=env["fest"], member=env["member"], status="VERIFIED"
    )
    # Fees are set one activity at a time, and saving again changes nothing.
    _set_fee(env, env["first"])
    _set_fee(env, env["other"])
    _set_fee(env, env["other"], 150)
    assert _staff_status(env) == {"Game One": "VERIFIED", "Old Game": "VERIFIED"}
    assert EntryPaymentStatus.objects.filter(festival=env["fest"]).count() == 2


@pytest.mark.django_db
def test_old_waiting_receipt_covers_all_its_games_when_approved(
    legacy_env: dict[str, Any],
) -> None:
    env = legacy_env
    EventRegistration.objects.create(category=env["other"], member=env["member"])
    receipt = PaymentReceipt.objects.create(
        reference_code="PAY-OLD001", festival=env["fest"], image="private/receipts/x.jpg"
    )
    # Before Spec 028 a receipt kept only the person's first entry, and no activity.
    PaymentReceiptTarget.objects.create(
        receipt=receipt, member=env["member"], registration=env["entry"]
    )
    ParticipantPaymentStatus.objects.create(
        festival=env["fest"], member=env["member"], status="PENDING"
    )
    late_module = ActivityModule.objects.create(festival=env["fest"], name="Late", slug="late")
    late = EventCategory.objects.create(module=late_module, name="Open")
    _enter_later(late, env["member"])

    for category in (env["first"], env["other"], late):
        _set_fee(env, category)
    waiting = {"Game One": "PENDING", "Old Game": "PENDING", "Late": "UNVERIFIED"}
    assert _staff_status(env) == waiting

    res = _organizer(env).post(f"/api/v1/payment-receipts/{receipt.id}/approve/", {}, format="json")
    assert res.status_code == 200
    assert res.data["expected_total_fee"] == 200
    assert _staff_status(env) == {**waiting, "Game One": "VERIFIED", "Old Game": "VERIFIED"}


@pytest.mark.django_db
def test_new_paid_activity_also_keeps_old_payments(legacy_env: dict[str, Any]) -> None:
    env = legacy_env
    ParticipantPaymentStatus.objects.create(
        festival=env["fest"], member=env["member"], status="VERIFIED"
    )
    res = _organizer(env).post(
        f"/api/v1/festivals/{env['fest'].slug}/modules/",
        {"name": "New Paid Game", "entry_fee_amount": 50, "template_type": "GENERIC_SCORE"},
        format="json",
    )
    assert res.status_code == 201, res.data
    _set_fee(env, env["first"])
    assert _staff_status(env) == {"Game One": "VERIFIED"}


@pytest.mark.django_db
def test_changing_one_activitys_billing_rule_needs_confirming(seed_env: dict[str, Any]) -> None:
    _user, member = _make_member("s28-paid@example.test", "Paid Player", phone="+919100000066")
    category = EventCategory.objects.get(name="Singles", module__name="Game One")
    EventRegistration.objects.create(category=category, member=member)
    org = _organizer(seed_env)
    url = f"/api/v1/modules/{category.module_id}/"

    # Nobody has paid yet: no question.
    change = {"fee_billing_basis_override": "PER_ENTRY"}
    assert org.patch(url, change, format="json").status_code == 200
    assert org.patch(url, {"fee_billing_basis_override": ""}, format="json").status_code == 200

    EntryPaymentStatus.objects.create(
        festival=seed_env["fest"], member=member, module=category.module, status="VERIFIED"
    )
    refused = org.patch(url, change, format="json")
    assert refused.status_code == 409
    assert refused.data["code"] == "billing_basis_change_confirmation_required"
    category.module.refresh_from_db()
    assert category.module.fee_billing_basis_override == ""
    # Naming the rule already in use changes nothing, so it is not questioned.
    same = org.patch(url, {"fee_billing_basis_override": "PER_ACTIVITY"}, format="json")
    assert same.status_code == 200
    confirmed = org.patch(url, {**change, "confirm_billing_basis_change": True}, format="json")
    assert confirmed.status_code == 200
    assert "confirm_billing_basis_change" not in confirmed.data


@pytest.mark.django_db
def test_public_sheet_has_dates_and_venue_for_the_printout(seed_env: dict[str, Any]) -> None:
    fest = seed_env["fest"]
    fest.start_date = datetime.date(2030, 1, 5)
    fest.venue, fest.venue_hi = "Main Ground", "मुख्य मैदान"
    fest.entries_close_at = timezone.now() + datetime.timedelta(days=3)
    fest.save()
    data = (
        IntakeClient().get(f"/api/v1/festivals/{fest.slug}/participant-sheet/").json()["festival"]
    )
    assert data["start_date"] == "2030-01-05"
    assert data["end_date"] is None
    assert (data["venue"], data["venue_hi"]) == ("Main Ground", "मुख्य मैदान")
    assert data["entries_close_at"]


@pytest.mark.django_db
def test_guests_on_one_network_can_send_three_hundred_receipts_an_hour() -> None:
    from django.core.cache import cache

    cache.clear()
    fest = Festival.objects.create(title="Limit Meet", slug="limit-meet", is_published=True)
    url = f"/api/v1/festivals/{fest.slug}/payment-receipts/"
    guest = IntakeClient()
    codes = [guest.post(url, {}, format="multipart").status_code for _ in range(301)]
    cache.clear()
    assert 429 not in codes[:300]
    assert codes[300] == 429
