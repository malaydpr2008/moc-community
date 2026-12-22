"""Spec 027 Phases 6–8 tests: Identity Claims, Payment Receipts & Site Admin Direct Edit."""

from __future__ import annotations

import datetime
import io
import tempfile
from typing import Any

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment, User
from accounts.services.roles import assign_role
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    Draw,
    EventCategory,
    EventRegistration,
    Festival,
    IdentityClaimRequest,
    ParticipantPaymentStatus,
    PaymentReceipt,
    RegistrationEditSuggestion,
    Team,
    TeamMember,
)

pytestmark = pytest.mark.usefixtures("photo_payments")


def _make_member(
    email: str,
    full_name: str,
    *,
    full_name_hi: str = "",
    village: str = "Sagwara",
    village_hi: str = "",
    phone: str = "+919876543210",
    dob: datetime.date | None = datetime.date(1998, 5, 10),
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
        gender=gender,
    )
    return user, profile


def _make_guest(
    full_name: str,
    *,
    full_name_hi: str = "",
    village: str = "Gariyata",
    village_hi: str = "",
    phone: str = "",
    claim_code: str = "",
) -> MemberProfile:
    return MemberProfile.objects.create(
        user=None,
        full_name=full_name,
        full_name_hi=full_name_hi,
        village_unit=village,
        village_unit_hi=village_hi,
        phone=phone,
        is_guest_profile=True,
        claim_code=claim_code or None,
    )


def _make_jpeg_with_gps_exif(size: tuple[int, int] = (2400, 1200)) -> bytes:
    """Create a valid JPEG carrying GPS IFD tags so tests prove EXIF/GPS stripping."""
    img = Image.new("RGB", size, color=(40, 120, 200))
    exif = Image.Exif()
    # Tag 0x010F = Make, 0x013B = Artist, 0x8825 = GPSInfo IFD pointer
    exif[0x010F] = "TestPhone"
    exif[0x013B] = "Secret User"
    exif_bytes = exif.tobytes()
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif_bytes, quality=90)
    return buf.getvalue()


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    cache.clear()


@pytest.fixture
def seed_env() -> dict[str, Any]:
    admin_user, admin = _make_member("s27-admin@samaj.test", "Site Admin", phone="+919100000001")
    assign_role(admin, RoleAssignment.Role.ADMIN)

    org_user, org = _make_member("s27-org@samaj.test", "Fest Organizer", phone="+919100000002")
    mm_user, mm = _make_member("s27-mm@samaj.test", "Member Manager", phone="+919100000003")
    assign_role(mm, RoleAssignment.Role.MEMBER_MANAGER)
    scorer_user, scorer = _make_member(
        "s27-scorer@samaj.test", "Fest Scorer", phone="+919100000004"
    )

    fest = Festival.objects.create(
        title="Spec 027 Fest",
        title_hi="स्पेक 027 उत्सव",
        is_published=True,
        public_intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
    )
    assign_role(org, RoleAssignment.Role.ORGANIZER, scope_festival_id=fest.id)
    assign_role(scorer, RoleAssignment.Role.SCORER, scope_festival_id=fest.id)

    mod_badm = ActivityModule.objects.create(
        festival=fest, name="Badminton", name_hi="बैडमिंटन", slug="badminton"
    )
    cat_solo = EventCategory.objects.create(
        module=mod_badm,
        name="Men Singles",
        name_hi="पुरुष एकल",
        entry_type=EventCategory.EntryType.SOLO,
    )
    cat_solo_2 = EventCategory.objects.create(
        module=mod_badm,
        name="Open Singles",
        name_hi="ओपन एकल",
        entry_type=EventCategory.EntryType.SOLO,
    )
    cat_dbl = EventCategory.objects.create(
        module=mod_badm,
        name="Men Doubles",
        name_hi="पुरुष युगल",
        entry_type=EventCategory.EntryType.DOUBLES,
    )

    return {
        "admin_user": admin_user,
        "admin": admin,
        "org_user": org_user,
        "org": org,
        "mm_user": mm_user,
        "scorer_user": scorer_user,
        "fest": fest,
        "mod_badm": mod_badm,
        "cat_solo": cat_solo,
        "cat_solo_2": cat_solo_2,
        "cat_dbl": cat_dbl,
    }


@pytest.mark.django_db
def test_identity_claims_lifecycle_and_my_sheet_status(seed_env: dict[str, Any]) -> None:
    fest = seed_env["fest"]
    cat_solo = seed_env["cat_solo"]

    guest = _make_guest("राजू पटेल", village="सागवाड़ा", phone="+919876540001", claim_code="MOC-CLM1")
    reg_guest = EventRegistration.objects.create(category=cat_solo, member=guest)

    u1, m1 = _make_member("claim-u1@samaj.test", "Raju Patel", village="Sagwara", phone="")
    u2, m2 = _make_member("claim-u2@samaj.test", "Raju Imp", village="Other", phone="+919876540099")
    _, m_other = _make_member("claim-other@samaj.test", "Bystander", phone="+919876540088")

    claims_url = f"/api/v1/festivals/{fest.slug}/identity-claims/"
    my_status_url = f"/api/v1/festivals/{fest.slug}/my-sheet-status/"
    sheet_url = f"/api/v1/festivals/{fest.slug}/participant-sheet/"

    anon = APIClient()
    c1 = APIClient()
    c1.force_authenticate(user=u1)
    c2 = APIClient()
    c2.force_authenticate(user=u2)
    org_c = APIClient()
    org_c.force_authenticate(user=seed_env["org_user"])

    # Auth isolation on my-sheet-status & identity-claims
    assert anon.get(my_status_url).status_code in (401, 403)
    assert anon.post(
        claims_url, {"target_member_id": str(guest.id)}, format="json"
    ).status_code in (
        401,
        403,
    )
    assert c1.get(claims_url).status_code == 403

    # Cannot claim non-guest signed-in member
    EventRegistration.objects.create(category=cat_solo, member=m_other)
    already_res = c1.post(claims_url, {"target_member_id": str(m_other.id)}, format="json")
    assert already_res.status_code == 409
    assert already_res.data["code"] == "already_claimed"

    # Submit two competing claims (u1 & u2) with private verification_note
    sub1 = c1.post(
        claims_url,
        {
            "target_member_id": str(guest.id),
            "verification_note": "Secret family reference 111",
        },
        format="json",
    )
    assert sub1.status_code == 201
    assert sub1.data["reference_code"].startswith("CLM-")
    assert "Secret family reference 111" not in str(sub1.data)

    # Duplicate pending claim by u1 -> 409
    dup = c1.post(claims_url, {"target_member_id": str(guest.id)}, format="json")
    assert dup.status_code == 409
    assert dup.data["code"] == "duplicate_pending_claim"

    sub2 = c2.post(
        claims_url,
        {"target_member_id": str(guest.id), "verification_note": "Wrong claim"},
        format="json",
    )
    assert sub2.status_code == 201

    # Sheet flags scoped strictly to caller; zero verification_note leakage
    anon_sheet = anon.get(sheet_url)
    g_anon = next(r for r in anon_sheet.data["rows"] if r["registration_id"] == str(reg_guest.id))
    assert g_anon["members"][0]["is_unclaimed_guest"] is True
    assert g_anon["members"][0]["is_current_user"] is False
    assert g_anon["members"][0]["has_my_pending_claim"] is False
    assert "Secret family reference 111" not in str(anon_sheet.data)

    c1_sheet = c1.get(sheet_url)
    g_c1 = next(r for r in c1_sheet.data["rows"] if r["registration_id"] == str(reg_guest.id))
    assert g_c1["members"][0]["has_my_pending_claim"] is True

    c1_status = c1.get(my_status_url)
    assert c1_status.status_code == 200
    assert len(c1_status.data["my_claims"]) == 1
    assert "Secret family reference 111" not in str(c1_status.data)

    # Staff review inbox shows side-by-side profiles & verification_note
    inbox = org_c.get(claims_url)
    assert inbox.status_code == 200
    assert inbox.data["counts"]["pending"] == 2
    claim1_item = next(r for r in inbox.data["results"] if r["id"] == sub1.data["id"])
    assert claim1_item["verification_note"] == "Secret family reference 111"
    assert isinstance(claim1_item["requester_profile"]["age"], int)
    assert "age" in claim1_item["target_guest_profile"]
    assert claim1_item["target_guest_profile"]["activities"][0]["activity_name"] == "Badminton"

    # Reject a throwaway claim leaves guest unclaimed
    guest_rej = _make_guest("Reject Guest", village="Village X")
    EventRegistration.objects.create(category=cat_solo, member=guest_rej)
    sub_rej = c2.post(claims_url, {"target_member_id": str(guest_rej.id)}, format="json")
    assert sub_rej.status_code == 201
    rej_res = org_c.post(
        f"/api/v1/identity-claims/{sub_rej.data['id']}/reject/",
        {"review_note": "Could not verify"},
        format="json",
    )
    assert rej_res.status_code == 200 and rej_res.data["status"] == "REJECTED"
    assert MemberProfile.objects.filter(pk=guest_rej.id, is_guest_profile=True).exists()

    # Approve u1's claim -> merges guest into u1, preserves Devanagari, auto-rejects u2
    app_res = org_c.post(
        f"/api/v1/identity-claims/{sub1.data['id']}/approve/",
        {"review_note": "Verified on phone"},
        format="json",
    )
    assert app_res.status_code == 200 and app_res.data["status"] == "APPROVED"

    m1.refresh_from_db()
    assert m1.full_name == "Raju Patel"
    assert m1.full_name_hi == "राजू पटेल"
    assert m1.village_unit_hi == "सागवाड़ा"
    assert m1.phone == "+919876540001"
    assert not MemberProfile.objects.filter(pk=guest.id).exists()

    claim2_obj = IdentityClaimRequest.objects.get(pk=sub2.data["id"])
    assert claim2_obj.status == IdentityClaimRequest.Status.REJECTED
    assert "Already claimed" in claim2_obj.review_note

    # Verify HistoryEntry masks verification_note
    hist = HistoryEntry.objects.filter(
        action="event.identity_claim.approved", target_id=sub1.data["id"]
    ).first()
    assert hist is not None
    assert "Secret family reference 111" not in str(hist.changes)

    # Top personal status strip now shows u1's merged entry & sheet marks "is_current_user": True
    c1_status_after = c1.get(my_status_url)
    assert len(c1_status_after.data["my_entries"]) == 1
    assert c1_status_after.data["my_claims"][0]["status"] == "APPROVED"
    c1_sheet_after = c1.get(sheet_url)
    g_after = next(
        r for r in c1_sheet_after.data["rows"] if r["registration_id"] == str(reg_guest.id)
    )
    assert g_after["members"][0]["is_current_user"] is True
    assert g_after["members"][0]["is_unclaimed_guest"] is False


@pytest.mark.django_db
def test_payment_receipts_exif_strip_privacy_and_verification(seed_env: dict[str, Any]) -> None:
    fest = seed_env["fest"]
    cat_solo = seed_env["cat_solo"]
    cat_dbl = seed_env["cat_dbl"]

    u_fam1, m_fam1 = _make_member("fam1@samaj.test", "Family One", phone="+919876550001")
    _, m_fam2 = _make_member("fam2@samaj.test", "Family Two", phone="+919876550002")
    u_other, _ = _make_member("unrel@samaj.test", "Unrelated", phone="+919876550003")

    r1 = EventRegistration.objects.create(category=cat_solo, member=m_fam1)
    r2 = EventRegistration.objects.create(category=cat_solo, member=m_fam2)

    # Guest-only team registration (fallback PaymentReceiptTarget with member=None)
    g_team = Team.objects.create(category=cat_dbl, name="Guest Duo")
    TeamMember.objects.create(team=g_team, guest_name="Guest One")
    TeamMember.objects.create(team=g_team, guest_name="Guest Two")
    r_guest_team = EventRegistration.objects.create(category=cat_dbl, team=g_team)

    receipts_url = f"/api/v1/festivals/{fest.slug}/payment-receipts/"
    sheet_url = f"/api/v1/festivals/{fest.slug}/participant-sheet/"
    anon = APIClient()
    fam1_c = APIClient()
    fam1_c.force_authenticate(user=u_fam1)
    other_c = APIClient()
    other_c.force_authenticate(user=u_other)
    org_c = APIClient()
    org_c.force_authenticate(user=seed_env["org_user"])

    with tempfile.TemporaryDirectory() as media_dir:
        with override_settings(MEDIA_ROOT=media_dir):
            # Reject corrupt & oversized > 5MB files
            bad_file = SimpleUploadedFile("bad.jpg", b"not-an-image", content_type="image/jpeg")
            bad_res = anon.post(
                receipts_url,
                {"image": bad_file, "registration_ids": [str(r1.id)]},
                format="multipart",
            )
            assert bad_res.status_code == 400 and bad_res.data["code"] == "invalid_image"

            big_file = SimpleUploadedFile(
                "big.jpg", b"x" * (5 * 1024 * 1024 + 10), content_type="image/jpeg"
            )
            big_res = anon.post(
                receipts_url,
                {"image": big_file, "registration_ids": [str(r1.id)]},
                format="multipart",
            )
            assert big_res.status_code == 400 and big_res.data["code"] == "file_too_large"

            # Guest multi-member receipt upload with GPS/EXIF metadata & >2000px width
            jpeg_bytes = _make_jpeg_with_gps_exif(size=(2400, 1200))
            upload = SimpleUploadedFile("receipt.jpg", jpeg_bytes, content_type="image/jpeg")
            ok_res = anon.post(
                receipts_url,
                {
                    "image": upload,
                    "registration_ids": [str(r1.id), str(r2.id)],
                    "amount_text": "Rs 500",
                    "transaction_note": "UTR123456",
                    "submitter_name": "Dad",
                    "submitter_phone": "9829099999",
                },
                format="multipart",
            )
            assert ok_res.status_code == 201
            assert ok_res.data["reference_code"].startswith("PAY-")
            assert ok_res.data["covered_count"] == 2
            assert "image_url" not in ok_res.data
            assert "9829099999" not in str(ok_res.data)
            receipt_id = ok_res.data["id"]

            # Saved JPEG has dimensions <= 2000 and ZERO EXIF metadata!
            receipt_obj = PaymentReceipt.objects.get(pk=receipt_id)
            assert receipt_obj.image.name.startswith(f"private/receipts/{fest.id}/")
            with receipt_obj.image.open("rb") as fh:
                saved_img = Image.open(fh)
                saved_img.load()
                assert max(saved_img.size) <= 2000
                assert len(saved_img.getexif()) == 0

            # Guest-only team upload works via snapshot target fallback
            g_upload = SimpleUploadedFile("g.jpg", jpeg_bytes, content_type="image/jpeg")
            g_res = anon.post(
                receipts_url,
                {"image": g_upload, "registration_ids": [str(r_guest_team.id)]},
                format="multipart",
            )
            # Two people known only by name: each has a share to pay (spec 028 FR-003).
            assert g_res.status_code == 201 and g_res.data["covered_count"] == 2

            # Zero payment_status / payment_note leaked publicly on Participant Sheet
            pub_sheet = anon.get(sheet_url)
            assert "payment_status" not in str(pub_sheet.data)
            assert "payment_note" not in str(pub_sheet.data)
            # Staff sees PENDING payment status inside staff_fields
            staff_sheet = org_c.get(sheet_url)
            row1 = next(r for r in staff_sheet.data["rows"] if r["registration_id"] == str(r1.id))
            assert row1["staff_fields"]["payment_status"] == "PENDING"

            # Direct /media/private/* blocked (404 in DEBUG mode)
            with override_settings(DEBUG=True):
                import importlib

                from config import urls as root_urls

                importlib.reload(root_urls)
                assert anon.get(f"/media/{receipt_obj.image.name}").status_code == 404
            importlib.reload(root_urls)

            # Permission-checked /image/ endpoint
            img_url = f"/api/v1/payment-receipts/{receipt_id}/image/"
            assert anon.get(img_url).status_code in (401, 403)
            assert other_c.get(img_url).status_code == 403
            org_img = org_c.get(img_url)
            assert org_img.status_code == 200
            assert org_img["Cache-Control"] == "private, no-store"
            assert org_img["X-Content-Type-Options"] == "nosniff"
            # Read body instead of calling close() (close() fires Django's
            # request_finished signal, closing psycopg connections under Postgres).
            assert org_img.getvalue()
            # Covered family member can view their receipt image too
            fam_img = fam1_c.get(img_url)
            assert fam_img.status_code == 200
            assert fam_img.getvalue()

            # Approve receipt -> marks BOTH covered family members VERIFIED
            app_res = org_c.post(
                f"/api/v1/payment-receipts/{receipt_id}/approve/",
                {"review_note": "Confirmed in bank"},
                format="json",
            )
            assert app_res.status_code == 200 and app_res.data["status"] == "VERIFIED"
            assert (
                ParticipantPaymentStatus.objects.get(festival=fest, member=m_fam1).status
                == "VERIFIED"
            )
            assert (
                ParticipantPaymentStatus.objects.get(festival=fest, member=m_fam2).status
                == "VERIFIED"
            )

            # Second receipt for m_fam1 (rejected) NEVER downgrades VERIFIED!
            second_upload = SimpleUploadedFile("r2.jpg", jpeg_bytes, content_type="image/jpeg")
            r2_res = fam1_c.post(
                receipts_url,
                {"image": second_upload, "registration_ids": [str(r1.id)]},
                format="multipart",
            )
            assert r2_res.status_code == 201
            assert (
                ParticipantPaymentStatus.objects.get(festival=fest, member=m_fam1).status
                == "VERIFIED"
            )
            rej_res = org_c.post(
                f"/api/v1/payment-receipts/{r2_res.data['id']}/reject/",
                {"review_note": "Blurry screenshot"},
                format="json",
            )
            assert rej_res.status_code == 200 and rej_res.data["status"] == "REJECTED"
            assert (
                ParticipantPaymentStatus.objects.get(festival=fest, member=m_fam1).status
                == "VERIFIED"
            )

            # Two pending receipts for a fresh member: rejecting one keeps PENDING
            _, m_fresh = _make_member("fresh@samaj.test", "Fresh Player", phone="+919876550099")
            r_fresh = EventRegistration.objects.create(category=cat_solo, member=m_fresh)
            p_a = anon.post(
                receipts_url,
                {
                    "image": SimpleUploadedFile("a.jpg", jpeg_bytes, content_type="image/jpeg"),
                    "registration_ids": [str(r_fresh.id)],
                },
                format="multipart",
            )
            p_b = anon.post(
                receipts_url,
                {
                    "image": SimpleUploadedFile("b.jpg", jpeg_bytes, content_type="image/jpeg"),
                    "registration_ids": [str(r_fresh.id)],
                },
                format="multipart",
            )
            assert p_a.status_code == 201 and p_b.status_code == 201
            org_c.post(
                f"/api/v1/payment-receipts/{p_a.data['id']}/reject/",
                {"review_note": "Retry"},
                format="json",
            )
            assert (
                ParticipantPaymentStatus.objects.get(festival=fest, member=m_fresh).status
                == "PENDING"
            )
            org_c.post(
                f"/api/v1/payment-receipts/{p_b.data['id']}/reject/",
                {"review_note": "Still blurry"},
                format="json",
            )
            assert (
                ParticipantPaymentStatus.objects.get(festival=fest, member=m_fresh).status
                == "REJECTED"
            )


@pytest.mark.django_db
def test_site_admin_direct_edit_rbac_locks_and_audit(seed_env: dict[str, Any]) -> None:
    fest = seed_env["fest"]
    cat_solo = seed_env["cat_solo"]
    cat_solo_2 = seed_env["cat_solo_2"]
    member_user, member = _make_member(
        "de-p1@samaj.test",
        "मोहित जोशी",
        village="गरियता",
        phone="+919876560001",
    )
    reg = EventRegistration.objects.create(category=cat_solo, member=member)

    sheet_url = f"/api/v1/festivals/{fest.slug}/participant-sheet/"
    edit_url = f"/api/v1/festivals/{fest.slug}/participant-sheet/{reg.id}/direct-edit/"

    anon = APIClient()
    mem_c = APIClient()
    mem_c.force_authenticate(user=member_user)
    org_c = APIClient()
    org_c.force_authenticate(user=seed_env["org_user"])
    mm_c = APIClient()
    mm_c.force_authenticate(user=seed_env["mm_user"])
    scorer_c = APIClient()
    scorer_c.force_authenticate(user=seed_env["scorer_user"])
    admin_c = APIClient()
    admin_c.force_authenticate(user=seed_env["admin_user"])

    # Strict RBAC: ONLY global Admin gets can_direct_edit=True and 200 on PATCH
    assert anon.get(sheet_url).data["can_direct_edit"] is False
    assert org_c.get(sheet_url).data["can_direct_edit"] is False
    assert admin_c.get(sheet_url).data["can_direct_edit"] is True

    for client in (anon, mem_c, scorer_c, mm_c, org_c):
        assert client.patch(edit_url, {"notes": "Denied"}, format="json").status_code == 403

    # Instant bilingual + private + payment save with ZERO pending suggestions
    res = admin_c.patch(
        edit_url,
        {
            "full_name": "Mohit Joshi",
            "village_unit": "Gariyata",
            "phone": "9876560099",
            "date_of_birth": "2012-03-10",
            "notes": "Verified directly",
            "payment_status": "VERIFIED",
            "payment_note": "Cash received secret ref",
        },
        format="json",
    )
    assert res.status_code == 200
    assert res.data["updated"] is True
    assert RegistrationEditSuggestion.objects.filter(festival=fest).count() == 0

    member.refresh_from_db()
    reg.refresh_from_db()
    assert member.full_name == "Mohit Joshi"
    assert member.full_name_hi == "मोहित जोशी"
    assert member.village_unit == "Gariyata"
    assert member.village_unit_hi == "गरियता"
    assert member.phone == "+919876560099"
    assert member.age_group == MemberProfile.AgeGroup.UNDER_16
    assert reg.notes == "Verified directly"
    ps = ParticipantPaymentStatus.objects.get(festival=fest, member=member)
    assert ps.status == "VERIFIED" and ps.note == "Cash received secret ref"

    # HistoryEntry masks phone, DOB, and payment_note
    hist = HistoryEntry.objects.filter(
        action="event.participant.direct_edited", target_id=str(reg.id)
    ).first()
    assert hist is not None
    assert hist.changes["member"]["phone"] == "changed"
    assert hist.changes["member"]["date_of_birth"] == "changed"
    assert hist.changes["payment"]["payment_note"] == "changed"
    assert "Cash received secret ref" not in str(hist.changes)

    # Lock draw: descriptive edit still succeeds directly; structural requires confirmation
    Draw.objects.create(category=cat_solo, kind="KNOCKOUT", state=Draw.State.LOCKED)
    desc_ok = admin_c.patch(edit_url, {"notes": "Updated on locked row"}, format="json")
    assert desc_ok.status_code == 200

    move_blocked = admin_c.patch(edit_url, {"category_id": str(cat_solo_2.id)}, format="json")
    assert move_blocked.status_code == 409
    assert move_blocked.data["code"] == "locked_structural_confirmation_required"

    wd_blocked = admin_c.patch(edit_url, {"status": "WITHDRAWN"}, format="json")
    assert wd_blocked.status_code == 409
    assert wd_blocked.data["code"] == "locked_structural_confirmation_required"

    wd_confirmed = admin_c.patch(
        edit_url,
        {"status": "WITHDRAWN", "confirm_locked_structural": True},
        format="json",
    )
    assert wd_confirmed.status_code == 200
    reg.refresh_from_db()
    assert reg.status == EventRegistration.Status.WITHDRAWN

    # include_withdrawn=1 ignored for non-Admin, honored for global Admin (enabling restore)
    assert org_c.get(sheet_url, {"include_withdrawn": "1"}).data["counts"]["total_rows"] == 0
    assert admin_c.get(sheet_url, {"include_withdrawn": "1"}).data["counts"]["total_rows"] == 1
    restore = admin_c.patch(
        edit_url,
        {"status": "REGISTERED", "confirm_locked_structural": True},
        format="json",
    )
    assert restore.status_code == 200
    reg.refresh_from_db()
    assert reg.status == EventRegistration.Status.REGISTERED

    # Invalid email rejected with 400 invalid_email
    bad_email = admin_c.patch(edit_url, {"email": "not-an-email"}, format="json")
    assert bad_email.status_code == 400 and bad_email.data["code"] == "invalid_email"

    # Instant pairing on a draw-locked Doubles category requires confirm_locked_structural=True
    cat_dbl = seed_env["cat_dbl"]
    _, p_a = _make_member("lk-a@samaj.test", "Locked A", phone="+919876561001")
    _, p_b = _make_member("lk-b@samaj.test", "Locked B", phone="+919876561002")
    r_a = EventRegistration.objects.create(category=cat_dbl, member=p_a, needs_partner=True)
    r_b = EventRegistration.objects.create(category=cat_dbl, member=p_b, needs_partner=True)
    Draw.objects.create(category=cat_dbl, kind="KNOCKOUT", state=Draw.State.LOCKED)
    pair_url = f"/api/v1/festivals/{fest.slug}/participant-sheet/{r_a.id}/direct-edit/"
    pair_blocked = admin_c.patch(pair_url, {"partner_registration_id": str(r_b.id)}, format="json")
    assert pair_blocked.status_code == 409
    assert pair_blocked.data["code"] == "locked_structural_confirmation_required"
    pair_confirmed = admin_c.patch(
        pair_url,
        {"partner_registration_id": str(r_b.id), "confirm_locked_structural": True},
        format="json",
    )
    assert pair_confirmed.status_code == 200

    # T055: Guest-only team row (no linked MemberProfile) returns 400 member_not_editable
    guest_only_team = Team.objects.create(category=cat_dbl, name="Walk-in Pair")
    TeamMember.objects.create(team=guest_only_team, guest_name="Guest One")
    TeamMember.objects.create(team=guest_only_team, guest_name="Guest Two")
    guest_team_reg = EventRegistration.objects.create(category=cat_dbl, team=guest_only_team)
    guest_team_url = (
        f"/api/v1/festivals/{fest.slug}/participant-sheet/{guest_team_reg.id}/direct-edit/"
    )
    pay_status_err = admin_c.patch(guest_team_url, {"payment_status": "VERIFIED"}, format="json")
    assert pay_status_err.status_code == 400
    assert pay_status_err.data["code"] == "member_not_editable"
    pay_note_err = admin_c.patch(guest_team_url, {"payment_note": "Cash received"}, format="json")
    assert pay_note_err.status_code == 400
    assert pay_note_err.data["code"] == "member_not_editable"
