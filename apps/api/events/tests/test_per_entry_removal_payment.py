"""Spec 028 T071: keep per-entry payments traceable when an entry is removed."""

from __future__ import annotations

import io
import tempfile
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment, User
from accounts.services.roles import assign_role
from events.models import (
    ActivityModule,
    Draw,
    EntryPaymentStatus,
    EventCategory,
    EventRegistration,
    Festival,
    PaymentReceipt,
    PaymentReceiptTarget,
)
from events.services.payment_receipts import approve_payment_receipt


def _make_member(email: str, name: str) -> tuple[User, MemberProfile]:
    user = User.objects.create_user(email=email)
    profile = MemberProfile.objects.create(
        user=user,
        full_name=name,
        village_unit="North Ward",
        email=email,
    )
    return user, profile


def _sample_jpeg() -> SimpleUploadedFile:
    buf = io.BytesIO()
    Image.new("RGB", (60, 40), color=(90, 140, 200)).save(buf, format="JPEG")
    return SimpleUploadedFile("receipt.jpg", buf.getvalue(), content_type="image/jpeg")


@pytest.fixture
def per_entry_env() -> dict[str, Any]:
    org_user, org = _make_member("t071-org@example.com", "Event Lead")
    fest = Festival.objects.create(
        title="Annual Meet",
        is_published=True,
        public_intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
        fee_billing_basis=Festival.FeeBillingBasis.PER_ENTRY,
    )
    assign_role(org, RoleAssignment.Role.ORGANIZER, scope_festival_id=fest.id)
    mod_paid = ActivityModule.objects.create(
        festival=fest,
        name="Track Event",
        slug="track-event",
        entry_fee_amount=200,
    )
    cat_solo = EventCategory.objects.create(
        module=mod_paid,
        name="Open Singles",
        entry_type=EventCategory.EntryType.SOLO,
    )
    org_client = APIClient()
    org_client.force_authenticate(user=org_user)
    return {
        "org": org,
        "org_client": org_client,
        "fest": fest,
        "mod": mod_paid,
        "cat": cat_solo,
    }


@pytest.mark.django_db
def test_remove_verified_per_entry_warns_then_withdraws_and_reclaims_on_readd(
    per_entry_env: dict[str, Any],
) -> None:
    fest = per_entry_env["fest"]
    mod = per_entry_env["mod"]
    cat = per_entry_env["cat"]
    org = per_entry_env["org"]
    client = per_entry_env["org_client"]

    _, player = _make_member("p-ver@example.com", "Verified Player")
    reg = EventRegistration.objects.create(category=cat, member=player)
    draw = Draw.objects.create(
        category=cat,
        kind="KNOCKOUT",
        state=Draw.State.DRAFT,
        slots=[str(reg.id), None],
    )

    with tempfile.TemporaryDirectory() as media_dir:
        with override_settings(MEDIA_ROOT=media_dir):
            receipt = PaymentReceipt.objects.create(
                festival=fest,
                reference_code="PAY-T071A1",
                image=_sample_jpeg(),
                status=PaymentReceipt.Status.VERIFIED,
                reviewed_by=org,
            )
            PaymentReceiptTarget.objects.create(
                receipt=receipt,
                member=player,
                registration=reg,
                module=mod,
                participant_name_snapshot=player.full_name,
            )
            eps = EntryPaymentStatus.objects.create(
                festival=fest,
                member=player,
                module=mod,
                registration=reg,
                status=EntryPaymentStatus.Status.VERIFIED,
                fee_amount_snapshot=200,
                verified_receipt=receipt,
            )

            # First DELETE warns staff with 409 payment_exists.
            warn_res = client.delete(f"/api/v1/registrations/{reg.id}/")
            assert warn_res.status_code == 409
            assert warn_res.data["code"] == "payment_exists"
            assert warn_res.data["has_verified"] is True
            reg.refresh_from_db()
            assert reg.status == EventRegistration.Status.REGISTERED

            # Confirmed DELETE withdraws the entry, prunes draft draw, keeps payment traceable.
            ok_res = client.delete(f"/api/v1/registrations/{reg.id}/?confirm_payment=1")
            assert ok_res.status_code == 204
            reg.refresh_from_db()
            assert reg.status == EventRegistration.Status.WITHDRAWN
            draw.refresh_from_db()
            assert str(reg.id) not in (draw.slots or [])
            eps.refresh_from_db()
            assert eps.registration_id == reg.id
            assert eps.status == EntryPaymentStatus.Status.VERIFIED

            # Re-adding the same person reclaims the verified payment onto the new entry.
            readd_res = client.post(
                f"/api/v1/categories/{cat.id}/registrations/",
                {"member_id": str(player.id)},
                format="json",
            )
            assert readd_res.status_code == 201
            new_reg_id = readd_res.data["id"]
            assert new_reg_id != str(reg.id)
            eps.refresh_from_db()
            assert str(eps.registration_id) == new_reg_id
            assert eps.status == EntryPaymentStatus.Status.VERIFIED
            assert (
                PaymentReceiptTarget.objects.filter(
                    receipt=receipt,
                    member=player,
                    registration_id=new_reg_id,
                ).count()
                == 1
            )
            # Never creates an entry-less payment status row under PER_ENTRY billing.
            assert not EntryPaymentStatus.objects.filter(
                festival=fest, member=player, registration__isnull=True
            ).exists()


@pytest.mark.django_db
def test_remove_pending_per_entry_then_approve_never_creates_entryless_status_and_reclaims(
    per_entry_env: dict[str, Any],
) -> None:
    fest = per_entry_env["fest"]
    mod = per_entry_env["mod"]
    cat = per_entry_env["cat"]
    org = per_entry_env["org"]
    client = per_entry_env["org_client"]

    _, player = _make_member("p-pend@example.com", "Pending Player")
    reg = EventRegistration.objects.create(category=cat, member=player)

    with tempfile.TemporaryDirectory() as media_dir:
        with override_settings(MEDIA_ROOT=media_dir):
            receipt = PaymentReceipt.objects.create(
                festival=fest,
                reference_code="PAY-T071B1",
                image=_sample_jpeg(),
                status=PaymentReceipt.Status.PENDING,
            )
            PaymentReceiptTarget.objects.create(
                receipt=receipt,
                member=player,
                registration=reg,
                module=mod,
                participant_name_snapshot=player.full_name,
            )
            EntryPaymentStatus.objects.create(
                festival=fest,
                member=player,
                module=mod,
                registration=reg,
                status=EntryPaymentStatus.Status.PENDING,
                fee_amount_snapshot=200,
            )

            # Unconfirmed DELETE warns with 409 payment_exists.
            warn_res = client.delete(f"/api/v1/registrations/{reg.id}/")
            assert warn_res.status_code == 409
            assert warn_res.data["code"] == "payment_exists"
            assert warn_res.data["has_pending"] is True

            # Confirmed DELETE keeps registration as WITHDRAWN.
            ok_res = client.delete(f"/api/v1/registrations/{reg.id}/?confirm_payment=1")
            assert ok_res.status_code == 204
            reg.refresh_from_db()
            assert reg.status == EventRegistration.Status.WITHDRAWN

            # Approving the pending receipt marks the withdrawn entry VERIFIED, no reg=None row.
            approve_payment_receipt(receipt.id, actor=org, review_note="Checked")
            assert not EntryPaymentStatus.objects.filter(
                festival=fest, member=player, registration__isnull=True
            ).exists()
            eps = EntryPaymentStatus.objects.get(festival=fest, member=player, registration=reg)
            assert eps.status == EntryPaymentStatus.Status.VERIFIED

            # Re-adding the person reclaims the now-VERIFIED payment.
            readd_res = client.post(
                f"/api/v1/categories/{cat.id}/registrations/",
                {"member_id": str(player.id)},
                format="json",
            )
            assert readd_res.status_code == 201
            eps.refresh_from_db()
            assert str(eps.registration_id) == readd_res.data["id"]
            assert eps.status == EntryPaymentStatus.Status.VERIFIED


@pytest.mark.django_db
def test_approve_receipt_with_orphaned_per_entry_target_never_creates_entryless_status(
    per_entry_env: dict[str, Any],
) -> None:
    fest = per_entry_env["fest"]
    mod = per_entry_env["mod"]
    org = per_entry_env["org"]

    _, player = _make_member("p-orph@example.com", "Orphan Target")
    with tempfile.TemporaryDirectory() as media_dir:
        with override_settings(MEDIA_ROOT=media_dir):
            receipt = PaymentReceipt.objects.create(
                festival=fest,
                reference_code="PAY-T071C1",
                image=_sample_jpeg(),
                status=PaymentReceipt.Status.PENDING,
            )
            PaymentReceiptTarget.objects.create(
                receipt=receipt,
                member=player,
                registration=None,
                module=mod,
                participant_name_snapshot=player.full_name,
            )
            approve_payment_receipt(receipt.id, actor=org)
            assert not EntryPaymentStatus.objects.filter(
                festival=fest, member=player, registration__isnull=True
            ).exists()


@pytest.mark.django_db
def test_remove_unpaid_entry_still_hard_deletes_without_confirmation(
    per_entry_env: dict[str, Any],
) -> None:
    cat = per_entry_env["cat"]
    client = per_entry_env["org_client"]
    _, player = _make_member("p-free@example.com", "Unpaid Player")
    reg = EventRegistration.objects.create(category=cat, member=player)

    res = client.delete(f"/api/v1/registrations/{reg.id}/")
    assert res.status_code == 204
    assert not EventRegistration.objects.filter(pk=reg.id).exists()
