"""Spec 028 Phases 6–7 (US4 & US5) tests: nominations, honors, circulars & coordinators."""

from __future__ import annotations

import datetime
import importlib
import io
import tempfile
from typing import Any

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment, User
from accounts.services.roles import assign_role
from core.history import CHANGED
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    EventAward,
    EventInfo,
    EventNotice,
    Festival,
    TalentNomination,
)


def _make_member(
    email: str,
    full_name: str,
    *,
    phone: str = "+919800002001",
    village: str = "Village A",
) -> tuple[User, MemberProfile]:
    user = User.objects.create_user(email=email)
    profile = MemberProfile.objects.create(
        user=user,
        full_name=full_name,
        phone=phone,
        email=email,
        village_unit=village,
    )
    return user, profile


def _make_jpeg_with_gps_exif(size: tuple[int, int] = (2400, 1200)) -> bytes:
    img = Image.new("RGB", size, color=(30, 110, 190))
    exif = Image.Exif()
    exif[0x010F] = "CameraMake"
    exif[0x013B] = "PrivateAuthor"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes(), quality=90)
    return buf.getvalue()


def _read_and_close(response: Any) -> None:
    """Read a streamed file to the end: the test client hides the open file, and Windows cannot
    delete the temporary media folder while it is still open. The last piece closes the file;
    `close()` after that would also close the database connection of the test."""
    assert b"".join(response.streaming_content)


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def seed_env() -> dict[str, Any]:
    org_user, org = _make_member(
        "s28-us4-org@example.test", "Fest Organizer", phone="+919100002001"
    )
    sub_user, sub = _make_member(
        "s28-us4-sub@example.test", "Nominator Member", phone="+919100002002"
    )
    oth_user, oth = _make_member(
        "s28-us4-oth@example.test", "Unrelated Member", phone="+919100002003"
    )

    fest = Festival.objects.create(
        title="Honors Fest",
        title_hi="सम्मान उत्सव",
        is_published=True,
        public_intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
        nominations_open=True,
        nomination_instructions="Submit achievements with optional proof.",
        nomination_instructions_hi="वैकल्पिक प्रमाण के साथ उपलब्धियां भेजें।",
        nomination_categories=[
            {"slug": "education", "name": "Education", "name_hi": "शिक्षा"},
            {"slug": "sports", "name": "Sports Excellence", "name_hi": "खेल उत्कृष्टता"},
        ],
    )
    assign_role(org, RoleAssignment.Role.ORGANIZER, scope_festival_id=fest.id)

    other_fest = Festival.objects.create(
        title="Other Fest",
        is_published=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
    )
    mod_a = ActivityModule.objects.create(festival=fest, name="Activity A", slug="activity-a")
    mod_b = ActivityModule.objects.create(festival=fest, name="Activity B", slug="activity-b")
    mod_other = ActivityModule.objects.create(
        festival=other_fest, name="Foreign Activity", slug="foreign-activity"
    )

    return {
        "org_user": org_user,
        "org": org,
        "sub_user": sub_user,
        "sub": sub,
        "oth_user": oth_user,
        "oth": oth,
        "fest": fest,
        "other_fest": other_fest,
        "mod_a": mod_a,
        "mod_b": mod_b,
        "mod_other": mod_other,
    }


@pytest.mark.django_db
def test_us4_nominations_closed_and_validation(seed_env: dict[str, Any]) -> None:
    fest = seed_env["fest"]
    anon = APIClient()
    opts_url = f"/api/v1/festivals/{fest.slug}/talent-nominations/options/"
    submit_url = f"/api/v1/festivals/{fest.slug}/talent-nominations/"

    # Options expose configured categories & open status.
    opts = anon.get(opts_url)
    assert opts.status_code == 200
    assert opts.data["nominations_open"] is True
    assert opts.data["is_closed"] is False
    assert len(opts.data["categories"]) == 2

    # Closed by past nominations_close_at -> 409 nominations_closed.
    fest.nominations_close_at = timezone.now() - datetime.timedelta(hours=1)
    fest.save(update_fields=["nominations_close_at"])
    assert anon.get(opts_url).data["is_closed"] is True
    closed = anon.post(
        submit_url,
        {
            "nominee_name": "Candidate Late",
            "category_slug": "education",
            "achievement_title": "Board Topper",
        },
        format="multipart",
    )
    assert closed.status_code == 409
    assert closed.data["code"] == "nominations_closed"

    # Re-open, test invalid category slug & invalid phone.
    fest.nominations_close_at = None
    fest.nominations_open = False
    fest.save(update_fields=["nominations_close_at", "nominations_open"])
    assert (
        anon.post(
            submit_url,
            {"nominee_name": "Off", "achievement_title": "Award"},
            format="multipart",
        ).status_code
        == 409
    )

    fest.nominations_open = True
    fest.save(update_fields=["nominations_open"])
    bad_phone = anon.post(
        submit_url,
        {
            "nominee_name": "Bad Phone",
            "nominee_phone": "123",
            "category_slug": "education",
            "achievement_title": "Topper",
        },
        format="multipart",
    )
    assert bad_phone.status_code == 400
    assert bad_phone.data["code"] == "invalid_phone"


@pytest.mark.django_db
def test_us4_guest_and_member_nominations_proof_privacy_and_exif(
    seed_env: dict[str, Any],
) -> None:
    fest = seed_env["fest"]
    anon = APIClient()
    sub_c = APIClient()
    sub_c.force_authenticate(user=seed_env["sub_user"])
    oth_c = APIClient()
    oth_c.force_authenticate(user=seed_env["oth_user"])
    org_c = APIClient()
    org_c.force_authenticate(user=seed_env["org_user"])

    submit_url = f"/api/v1/festivals/{fest.slug}/talent-nominations/"

    with tempfile.TemporaryDirectory() as media_dir, override_settings(MEDIA_ROOT=media_dir):
        jpeg_bytes = _make_jpeg_with_gps_exif(size=(2400, 1200))

        # Signed-in nomination with EXIF/GPS proof photo.
        sub_res = sub_c.post(
            submit_url,
            {
                "nominee_name": "Asha Verma",
                "nominee_name_hi": "आशा वर्मा",
                "father_or_spouse_name": "Secret Parent",
                "village_unit": "Village A",
                "nominee_phone": "9829011111",
                "category_slug": "education",
                "achievement_title": "State Merit Rank 1",
                "achievement_summary": "Scored 99% in science.",
                "proof_image": SimpleUploadedFile(
                    "proof.jpg", jpeg_bytes, content_type="image/jpeg"
                ),
                "is_self_nomination": "false",
                "nominator_name": "Secret Nominator",
                "nominator_phone": "9829022222",
            },
            format="multipart",
        )
        assert sub_res.status_code == 201
        assert sub_res.data["reference_code"].startswith("NOM-")
        assert sub_res.data["status"] == "PENDING"
        assert "9829011111" not in str(sub_res.data)
        assert "Secret Nominator" not in str(sub_res.data)
        assert "proof_image_url" not in sub_res.data
        nom_id = str(sub_res.data["id"])

        # Stored proof JPEG has zero EXIF metadata and max dimension <= 2000px.
        nom_obj = TalentNomination.objects.get(pk=nom_id)
        assert nom_obj.proof_image.name.startswith(f"private/nominations/{fest.id}/")
        with nom_obj.proof_image.open("rb") as fh:
            saved = Image.open(fh)
            saved.load()
            assert max(saved.size) <= 2000
            assert len(saved.getexif()) == 0

        # Guest nomination for same normalized nominee name + village triggers duplicate hint.
        guest_res = anon.post(
            submit_url,
            {
                "nominee_name": "  asha   verma ",
                "village_unit": "village a",
                "category_slug": "education",
                "achievement_title": "Merit Scholar",
                "is_self_nomination": "true",
            },
            format="multipart",
        )
        assert guest_res.status_code == 201
        guest_nom_id = str(guest_res.data["id"])

        # Direct /media/private/nominations/* returns 404 even with DEBUG=True.
        from config import urls as root_urls

        with override_settings(DEBUG=True):
            importlib.reload(root_urls)
            assert anon.get(f"/media/{nom_obj.proof_image.name}").status_code == 404
        importlib.reload(root_urls)

        # Proof endpoint strictly gated: anon & unrelated 401/403; staff & submitter 200.
        proof_url = f"/api/v1/talent-nominations/{nom_id}/proof/"
        assert anon.get(proof_url).status_code in (401, 403)
        assert oth_c.get(proof_url).status_code == 403

        staff_proof = org_c.get(proof_url)
        assert staff_proof.status_code == 200
        assert staff_proof["Cache-Control"] == "private, no-store"
        assert staff_proof["X-Content-Type-Options"] == "nosniff"
        _read_and_close(staff_proof)

        sub_proof = sub_c.get(proof_url)
        assert sub_proof.status_code == 200
        assert sub_proof["Cache-Control"] == "private, no-store"
        _read_and_close(sub_proof)

        # Staff inbox lists both with duplicate hints; non-staff gets 403.
        assert anon.get(submit_url).status_code in (401, 403)
        assert oth_c.get(submit_url).status_code == 403
        inbox = org_c.get(submit_url, {"status": "ALL"})
        assert inbox.status_code == 200
        assert inbox.data["counts"]["pending"] == 2
        by_id = {str(r["id"]): r for r in inbox.data["results"]}
        assert guest_nom_id in by_id[nom_id]["possible_duplicate_ids"]
        assert nom_id in by_id[guest_nom_id]["possible_duplicate_ids"]
        assert by_id[nom_id]["has_proof_image"] is True
        assert by_id[nom_id]["proof_image_url"] == proof_url

        # HistoryEntry masks nominee_phone, nominator_phone, nominator_name.
        hist = HistoryEntry.objects.filter(action="nomination.submitted", target_id=nom_id).first()
        assert hist is not None
        assert hist.changes["nominee_phone"] == CHANGED
        assert hist.changes["nominator_phone"] == CHANGED
        assert hist.changes["nominator_name"] == CHANGED
        assert "9829011111" not in str(hist.changes)
        assert "Secret Nominator" not in str(hist.changes)


@pytest.mark.django_db
def test_us4_approve_stays_private_and_explicit_publish_unpublish(
    seed_env: dict[str, Any],
) -> None:
    fest = seed_env["fest"]
    anon = APIClient()
    org_c = APIClient()
    org_c.force_authenticate(user=seed_env["org_user"])

    sub = anon.post(
        f"/api/v1/festivals/{fest.slug}/talent-nominations/",
        {
            "nominee_name": "Rohan Meena",
            "father_or_spouse_name": "Private Father",
            "village_unit": "Village A",
            "nominee_phone": "9829033333",
            "nominator_name": "Private Nominator",
            "nominator_phone": "9829044444",
            "category_slug": "sports",
            "achievement_title": "National Medal",
        },
        format="multipart",
    )
    assert sub.status_code == 201
    nom_id = str(sub.data["id"])

    # Cannot publish before APPROVED -> 409 nomination_not_approved.
    early_pub = org_c.post(f"/api/v1/talent-nominations/{nom_id}/publish/")
    assert early_pub.status_code == 409
    assert early_pub.data["code"] == "nomination_not_approved"

    # Shortlist -> Approve: MUST keep is_published_to_honors=False and zero public EventAward.
    short_res = org_c.post(
        f"/api/v1/talent-nominations/{nom_id}/review/",
        {"status": "SHORTLISTED", "ceremony_order": 5},
        format="json",
    )
    assert short_res.status_code == 200
    assert short_res.data["status"] == "SHORTLISTED"

    app_res = org_c.post(
        f"/api/v1/talent-nominations/{nom_id}/review/",
        {"status": "APPROVED", "ceremony_order": 2, "review_note": "Verified certificate"},
        format="json",
    )
    assert app_res.status_code == 200
    assert app_res.data["status"] == "APPROVED"
    assert app_res.data["is_published_to_honors"] is False
    assert EventAward.objects.filter(festival=fest).count() == 0

    # Explicit Publish creates strictly public-safe EventAward.
    pub_res = org_c.post(f"/api/v1/talent-nominations/{nom_id}/publish/")
    assert pub_res.status_code == 200
    assert pub_res.data["is_published_to_honors"] is True
    assert pub_res.data["linked_award_id"] is not None

    awards_pub = anon.get(f"/api/v1/festivals/{fest.slug}/awards/")
    assert awards_pub.status_code == 200
    awards_dump = str(awards_pub.data)
    assert "Rohan Meena" in awards_dump
    assert "National Medal" in awards_dump
    for secret in (
        "9829033333",
        "9829044444",
        "Private Father",
        "Private Nominator",
        "proof_image",
    ):
        assert secret not in awards_dump

    # Explicit Unpublish hides the award again.
    unpub_res = org_c.post(f"/api/v1/talent-nominations/{nom_id}/unpublish/")
    assert unpub_res.status_code == 200
    assert unpub_res.data["is_published_to_honors"] is False
    award = EventAward.objects.get(pk=pub_res.data["linked_award_id"])
    assert award.published is False

    # Review history entry contains zero private phones.
    rev_hist = HistoryEntry.objects.filter(action="nomination.approved", target_id=nom_id).first()
    assert rev_hist is not None
    assert "9829033333" not in str(rev_hist.changes)
    assert "9829044444" not in str(rev_hist.changes)
    assert "nominee_phone" not in rev_hist.changes
    assert "nominator_phone" not in rev_hist.changes


@pytest.mark.django_db
def test_us5_numbered_long_circulars_and_short_notices(seed_env: dict[str, Any]) -> None:
    fest = seed_env["fest"]
    org_c = APIClient()
    org_c.force_authenticate(user=seed_env["org_user"])
    anon = APIClient()
    notices_url = f"/api/v1/festivals/{fest.slug}/notices/"

    # Backward-compatible short notice with no circular number or title.
    short_res = org_c.post(notices_url, {"text": "Water counter near Gate 1."}, format="json")
    assert short_res.status_code == 201
    assert short_res.data["circular_number"] == ""
    assert short_res.data["title"] == ""

    # Full 3,000-char numbered bilingual circular succeeds.
    long_en = "A" * 3000
    long_hi = "क" * 3000
    long_res = org_c.post(
        notices_url,
        {
            "circular_number": "Circular #1",
            "title": "Official Guidelines",
            "title_hi": "आधिकारिक दिशा-निर्देश",
            "text": long_en,
            "text_hi": long_hi,
            "important": True,
        },
        format="json",
    )
    assert long_res.status_code == 201
    notice_id = str(long_res.data["id"])
    assert long_res.data["circular_number"] == "Circular #1"
    assert len(long_res.data["text"]) == 3000
    assert len(long_res.data["text_hi"]) == 3000

    # >3,000 chars rejected with 400.
    too_long = org_c.post(
        notices_url,
        {"text": "B" * 3001},
        format="json",
    )
    assert too_long.status_code == 400

    # PATCH updates circular number/title cleanly.
    edit_res = org_c.patch(
        f"/api/v1/notices/{notice_id}/",
        {"circular_number": "Circular #1-Rev", "title": "Updated Guidelines"},
        format="json",
    )
    assert edit_res.status_code == 200
    assert edit_res.data["circular_number"] == "Circular #1-Rev"
    assert edit_res.data["title"] == "Updated Guidelines"

    # Public live feed returns circular fields with full 3,000-char body.
    live_res = anon.get(f"/api/v1/festivals/{fest.slug}/live/")
    assert live_res.status_code == 200
    live_notice = next(n for n in live_res.data["notices"] if n["id"] == notice_id)
    assert live_notice["circular_number"] == "Circular #1-Rev"
    assert live_notice["title_hi"] == "आधिकारिक दिशा-निर्देश"
    assert len(live_notice["text"]) == 3000
    assert EventNotice.objects.filter(festival=fest).count() == 2


@pytest.mark.django_db
def test_us5_activity_linked_coordinators_and_phone_privacy(seed_env: dict[str, Any]) -> None:
    fest = seed_env["fest"]
    mod_a = seed_env["mod_a"]
    mod_b = seed_env["mod_b"]
    mod_other = seed_env["mod_other"]

    org_c = APIClient()
    org_c.force_authenticate(user=seed_env["org_user"])
    anon = APIClient()
    info_url = f"/api/v1/festivals/{fest.slug}/info/"

    # Cross-festival module_id rejected with 400.
    bad_info = org_c.put(
        info_url,
        {
            "contacts": [
                {
                    "name": "Wrong Fest Coord",
                    "role": "Lead",
                    "phone": "+919900003333",
                    "show_phone": True,
                    "module_ids": [str(mod_other.id)],
                }
            ]
        },
        format="json",
    )
    assert bad_info.status_code == 400

    # Valid save with one opted-in coordinator (Activity A), one private (Activity B), one global.
    save_res = org_c.put(
        info_url,
        {
            "contacts": [
                {
                    "name": "Coord A Public",
                    "name_hi": "प्रभारी ए",
                    "role": "Coordinator",
                    "village_unit": "Village A",
                    "village_unit_hi": "गांव ए",
                    "phone": "+919900001001",
                    "show_phone": True,
                    "module_ids": [str(mod_a.id)],
                },
                {
                    "name": "Coord B Private",
                    "role": "Coordinator",
                    "village_unit": "Village B",
                    "phone": "+919900001002",
                    "show_phone": False,
                    "module_ids": [str(mod_b.id)],
                },
                {
                    "name": "Global Private",
                    "role": "Helpdesk",
                    "phone": "+919900001003",
                    "show_phone": False,
                    "module_ids": [],
                },
            ]
        },
        format="json",
    )
    assert save_res.status_code == 200
    assert EventInfo.objects.filter(festival=fest).exists()

    # Public info endpoint strips phones when show_phone=False.
    pub_info = anon.get(info_url)
    assert pub_info.status_code == 200
    assert "+919900001001" in str(pub_info.data)
    assert "+919900001002" not in str(pub_info.data)
    assert "+919900001003" not in str(pub_info.data)

    # Module detail filters coordinators[] to module + festival-wide, stripping private phones.
    mod_a_res = anon.get(f"/api/v1/festivals/{fest.slug}/modules/{mod_a.slug}/")
    assert mod_a_res.status_code == 200
    coords_a = {c["name"]: c for c in mod_a_res.data["coordinators"]}
    assert set(coords_a.keys()) == {"Coord A Public", "Global Private"}
    assert coords_a["Coord A Public"]["phone"] == "+919900001001"
    assert coords_a["Global Private"]["phone"] == ""

    mod_b_res = anon.get(f"/api/v1/festivals/{fest.slug}/modules/{mod_b.slug}/")
    assert mod_b_res.status_code == 200
    coords_b = {c["name"]: c for c in mod_b_res.data["coordinators"]}
    assert set(coords_b.keys()) == {"Coord B Private", "Global Private"}
    assert coords_b["Coord B Private"]["phone"] == ""
    assert coords_b["Global Private"]["phone"] == ""
    assert "+919900001002" not in str(mod_b_res.data)


# Convergence (T045, T046): what the public honours show, and keeping them in step.


def _approved_nomination(seed_env: dict[str, Any], **extra: Any) -> TalentNomination:
    values: dict[str, Any] = {
        "reference_code": "NOM-CONV01",
        "nominee_name": "Asha Verma",
        "nominee_name_hi": "आशा वर्मा",
        "category_label": "Education",
        "category_label_hi": "शिक्षा",
        "achievement_title": "State Merit Rank 1",
        "nominee_phone": "9829011111",
        "father_or_spouse_name": "Secret Parent",
        "status": TalentNomination.Status.APPROVED,
        "ceremony_order": 1,
        **extra,
    }
    return TalentNomination.objects.create(festival=seed_env["fest"], **values)


@pytest.mark.django_db
def test_published_honour_is_right_in_hindi_and_not_cut(seed_env: dict[str, Any]) -> None:
    long_title = "A" * 160
    long_name = "B" * 150
    nom = _approved_nomination(seed_env, achievement_title=long_title, nominee_name=long_name)
    org_c = APIClient()
    org_c.force_authenticate(user=seed_env["org_user"])
    assert org_c.post(f"/api/v1/talent-nominations/{nom.id}/publish/").status_code == 200

    page = APIClient().get(f"/api/v1/festivals/{seed_env['fest'].slug}/awards/")
    award = page.data["awards"][0]
    assert award["title"] == long_title
    # The category is not the achievement: with no Hindi title, readers fall back to the title.
    assert award["title_hi"] == ""
    assert award["winner_name"] == long_name
    assert award["winner_name_hi"] == "आशा वर्मा"
    assert "शिक्षा" in award["note_hi"]
    assert "9829011111" not in str(page.data)
    assert "Secret Parent" not in str(page.data)


@pytest.mark.django_db
def test_published_honour_follows_order_and_linked_member(seed_env: dict[str, Any]) -> None:
    nom = _approved_nomination(seed_env)
    member = seed_env["oth_user"].member_profile
    org_c = APIClient()
    org_c.force_authenticate(user=seed_env["org_user"])
    org_c.post(f"/api/v1/talent-nominations/{nom.id}/publish/")

    res = org_c.post(
        f"/api/v1/talent-nominations/{nom.id}/review/",
        {"status": "APPROVED", "ceremony_order": 5, "linked_member_id": str(member.id)},
        format="json",
    )
    assert res.status_code == 200
    assert res.data["linked_member_name"] == member.full_name
    nom.refresh_from_db()
    assert nom.linked_award.order == 5
    assert nom.linked_award.member_id == member.id
    assert nom.linked_award.published is True


@pytest.mark.django_db
def test_deleting_or_hiding_the_award_clears_the_published_flag(seed_env: dict[str, Any]) -> None:
    nom = _approved_nomination(seed_env)
    org_c = APIClient()
    org_c.force_authenticate(user=seed_env["org_user"])
    publish_url = f"/api/v1/talent-nominations/{nom.id}/publish/"
    award_id = org_c.post(publish_url).data["linked_award_id"]

    org_c.patch(f"/api/v1/awards/{award_id}/", {"published": False}, format="json")
    nom.refresh_from_db()
    assert nom.is_published_to_honors is False
    org_c.patch(f"/api/v1/awards/{award_id}/", {"published": True}, format="json")
    nom.refresh_from_db()
    assert nom.is_published_to_honors is True

    assert org_c.delete(f"/api/v1/awards/{award_id}/").status_code == 204
    nom.refresh_from_db()
    assert nom.is_published_to_honors is False
    assert nom.status == TalentNomination.Status.APPROVED
    # It can be published again afterwards.
    assert org_c.post(publish_url).status_code == 200
