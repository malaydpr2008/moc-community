"""Spec 027: private EXIF-stripped payment receipt uploads & organizer verification."""

from __future__ import annotations

import io
import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from PIL import Image, ImageOps, UnidentifiedImageError

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.guests import CLAIM_ALPHABET
from accounts.services.phones import normalize_phone
from core.history import record
from events.models import (
    EventRegistration,
    Festival,
    ParticipantPaymentStatus,
    PaymentReceipt,
    PaymentReceiptTarget,
)
from events.permissions import can_manage_festival
from events.services.intake import ACTIVE_STATUSES

MAX_RECEIPT_BYTES = 5 * 1024 * 1024
MAX_RECEIPT_DIM = 2000
MAX_RECEIPT_REGISTRATIONS = 20
ALLOWED_IMAGE_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})
VALID_RECEIPT_FILTERS = ("PENDING", "VERIFIED", "REJECTED", "ALL")


class PaymentReceiptError(Exception):
    """Domain error carrying a machine code, HTTP status, and optional extra details."""

    def __init__(self, code: str, *, http_status: int = 400, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status
        self.params = params

    def to_payload(self) -> dict[str, Any]:
        return {"code": self.code, "detail": self.code, **self.params}


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _try_parse_uuid(raw: Any) -> uuid.UUID | None:
    if raw is None:
        return None
    if isinstance(raw, uuid.UUID):
        return raw
    text = str(raw).strip()
    if not text:
        return None
    try:
        return uuid.UUID(text)
    except ValueError:
        return None


def _generate_receipt_code() -> str:
    for _ in range(30):
        suffix = "".join(secrets.choice(CLAIM_ALPHABET) for _ in range(6))
        code = f"PAY-{suffix}"
        if not PaymentReceipt.objects.filter(reference_code=code).exists():
            return code
    raise RuntimeError("Unable to generate a unique payment receipt reference code.")


def _can_review_receipts(actor: MemberProfile | None, festival: Festival) -> bool:
    """Match ``views_intake._can_review_intake`` without creating a views->services cycle."""
    if actor is None:
        return False
    if can_manage_festival(actor, festival.id):
        return True
    return RoleAssignment.objects.filter(
        member=actor,
        role=RoleAssignment.Role.MEMBER_MANAGER,
        scope_festival_id__isnull=True,
        scope_module_id__isnull=True,
    ).exists()


def can_view_payment_receipt(actor: MemberProfile | None, receipt: PaymentReceipt) -> bool:
    """Strictly allow viewing private receipt images only to staff, uploader, or covered member."""
    if actor is None:
        return False
    if _can_review_receipts(actor, receipt.festival):
        return True
    if actor.id == receipt.uploaded_by_member_id:
        return True
    return PaymentReceiptTarget.objects.filter(receipt=receipt, member=actor).exists()


def sanitize_receipt_image(uploaded_file: Any) -> ContentFile:
    """Validate, EXIF-transpose, downscale, and strip all metadata purely in memory."""
    if uploaded_file is None:
        raise PaymentReceiptError("image_required", http_status=400)

    declared_size = getattr(uploaded_file, "size", None)
    if isinstance(declared_size, int) and declared_size > MAX_RECEIPT_BYTES:
        raise PaymentReceiptError("file_too_large", http_status=400, max_bytes=MAX_RECEIPT_BYTES)

    if hasattr(uploaded_file, "seek"):
        uploaded_file.seek(0)
    raw_bytes = uploaded_file.read(MAX_RECEIPT_BYTES + 1)
    if not raw_bytes:
        raise PaymentReceiptError("invalid_image", http_status=400)
    if len(raw_bytes) > MAX_RECEIPT_BYTES:
        raise PaymentReceiptError("file_too_large", http_status=400, max_bytes=MAX_RECEIPT_BYTES)

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fmt = (img.format or "").upper()
            if fmt not in ALLOWED_IMAGE_FORMATS:
                raise PaymentReceiptError("invalid_image", http_status=400)
            img.load()
            transposed = ImageOps.exif_transpose(img)
            if transposed.mode in ("RGBA", "LA", "PA"):
                rgba = transposed.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.split()[-1])
                rgb_img = background
            elif transposed.mode == "P":
                rgba = transposed.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.split()[-1])
                rgb_img = background
            else:
                converted = transposed.convert("RGB")
                # Rebuild a bare RGB surface so zero EXIF/GPS/XMP/ICC info bytes survive.
                rgb_img = Image.new("RGB", converted.size)
                rgb_img.paste(converted)

            rgb_img.thumbnail((MAX_RECEIPT_DIM, MAX_RECEIPT_DIM), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            rgb_img.save(out, format="JPEG", quality=85, optimize=True)
    except PaymentReceiptError:
        raise
    except (Image.DecompressionBombError, UnidentifiedImageError, OSError, ValueError) as exc:
        raise PaymentReceiptError("invalid_image", http_status=400) from exc

    return ContentFile(out.getvalue(), name=f"{uuid.uuid4().hex}.jpg")


def _upsert_pending_status(
    festival: Festival,
    member: MemberProfile,
    *,
    now_iso: str,
) -> None:
    existing = (
        ParticipantPaymentStatus.objects.select_for_update()
        .filter(festival=festival, member=member)
        .first()
    )
    if existing is None:
        ParticipantPaymentStatus.objects.create(
            festival=festival,
            member=member,
            status=ParticipantPaymentStatus.Status.PENDING,
            note="",
            version=1,
            field_updated_at={"status": now_iso},
        )
        return
    if existing.status in (
        ParticipantPaymentStatus.Status.UNVERIFIED,
        ParticipantPaymentStatus.Status.REJECTED,
    ):
        stamps = dict(existing.field_updated_at or {})
        stamps["status"] = now_iso
        existing.status = ParticipantPaymentStatus.Status.PENDING
        existing.note = ""
        stamps["note"] = now_iso
        existing.version += 1
        existing.field_updated_at = stamps
        existing.save(update_fields=["status", "note", "version", "field_updated_at", "updated_at"])


def submit_payment_receipt(
    festival: Festival,
    *,
    actor: MemberProfile | None,
    image_file: Any,
    registration_ids: list[Any],
    member_ids: list[Any] | None = None,
    amount_text: str = "",
    transaction_note: str = "",
    submitter_name: str = "",
    submitter_phone: str = "",
) -> tuple[PaymentReceipt, int]:
    """Sanitize and store a private payment receipt covering 1..20 festival registrations."""
    if not isinstance(registration_ids, (list, tuple)) or not registration_ids:
        raise PaymentReceiptError("invalid_registrations", http_status=400)

    parsed_reg_ids: list[uuid.UUID] = []
    for raw_id in registration_ids:
        uid = _try_parse_uuid(raw_id)
        if uid is None:
            raise PaymentReceiptError("invalid_registrations", http_status=400)
        if uid not in parsed_reg_ids:
            parsed_reg_ids.append(uid)
    if not (1 <= len(parsed_reg_ids) <= MAX_RECEIPT_REGISTRATIONS):
        raise PaymentReceiptError("invalid_registrations", http_status=400)

    regs = list(
        EventRegistration.objects.filter(
            id__in=parsed_reg_ids,
            category__module__festival=festival,
            status__in=ACTIVE_STATUSES,
        )
        .select_related("member", "team")
        .prefetch_related("team__members__member")
    )
    if len(regs) != len(parsed_reg_ids):
        raise PaymentReceiptError("invalid_registrations", http_status=400)
    reg_by_id = {r.id: r for r in regs}
    ordered_regs = [reg_by_id[rid] for rid in parsed_reg_ids]

    # Map eligible members across the supplied registrations.
    member_to_reg: dict[uuid.UUID, tuple[MemberProfile, EventRegistration]] = {}
    for reg in ordered_regs:
        if reg.member is not None:
            member_to_reg.setdefault(reg.member.id, (reg.member, reg))
        elif reg.team is not None:
            for tm in reg.team.members.all():
                if tm.member is not None:
                    member_to_reg.setdefault(tm.member.id, (tm.member, reg))

    targets_spec: list[tuple[MemberProfile | None, EventRegistration, str, str]] = []
    if member_ids:
        parsed_member_ids: list[uuid.UUID] = []
        for raw_mid in member_ids:
            uid = _try_parse_uuid(raw_mid)
            if uid is None:
                raise PaymentReceiptError("invalid_members", http_status=400)
            if uid not in parsed_member_ids:
                parsed_member_ids.append(uid)
        for mid in parsed_member_ids:
            entry = member_to_reg.get(mid)
            if entry is None:
                raise PaymentReceiptError("invalid_members", http_status=400)
            mem, reg = entry
            targets_spec.append(
                (mem, reg, (mem.full_name or "")[:150], (mem.full_name_hi or "")[:150])
            )
    else:
        seen_member_ids: set[uuid.UUID] = set()
        for reg in ordered_regs:
            if reg.member is not None:
                mem = reg.member
                if mem.id not in seen_member_ids:
                    seen_member_ids.add(mem.id)
                    targets_spec.append(
                        (mem, reg, (mem.full_name or "")[:150], (mem.full_name_hi or "")[:150])
                    )
            elif reg.team is not None:
                linked = [tm.member for tm in reg.team.members.all() if tm.member is not None]
                if linked:
                    for mem in linked:
                        if mem.id not in seen_member_ids:
                            seen_member_ids.add(mem.id)
                            targets_spec.append(
                                (
                                    mem,
                                    reg,
                                    (mem.full_name or "")[:150],
                                    (mem.full_name_hi or "")[:150],
                                )
                            )
                else:
                    targets_spec.append(
                        (
                            None,
                            reg,
                            (reg.display_name or "")[:150],
                            (reg.team.name_hi or "")[:150],
                        )
                    )

    if not targets_spec:
        raise PaymentReceiptError("invalid_registrations", http_status=400)

    cleaned_amount = (amount_text or "").strip()[:40]
    cleaned_note = (transaction_note or "").strip()[:300]
    cleaned_name = (submitter_name or "").strip()[:150]
    if not cleaned_name and actor is not None:
        cleaned_name = (actor.full_name or "")[:150]

    cleaned_phone = ""
    raw_phone = (submitter_phone or "").strip()
    if raw_phone:
        norm = normalize_phone(raw_phone)
        if norm is None:
            raise PaymentReceiptError("invalid_submitter_phone", http_status=400)
        cleaned_phone = norm[:20]

    # Sanitize strictly in memory BEFORE creating any DB rows or touching disk.
    sanitized_file = sanitize_receipt_image(image_file)
    now_iso = _now_iso()

    with transaction.atomic():
        receipt = PaymentReceipt.objects.create(
            reference_code=_generate_receipt_code(),
            festival=festival,
            image=sanitized_file,
            image_content_type="image/jpeg",
            amount_text=cleaned_amount,
            transaction_note=cleaned_note,
            uploaded_by_member=actor,
            submitter_name=cleaned_name,
            submitter_phone=cleaned_phone,
            status=PaymentReceipt.Status.PENDING,
        )
        for mem, reg, snap_en, snap_hi in targets_spec:
            PaymentReceiptTarget.objects.create(
                receipt=receipt,
                member=mem,
                registration=reg,
                participant_name_snapshot=snap_en,
                participant_name_hi_snapshot=snap_hi,
            )
            if mem is not None:
                _upsert_pending_status(festival, mem, now_iso=now_iso)

    return receipt, len(targets_spec)


def _member_activities_map(
    festival: Festival,
    member_ids: set[uuid.UUID],
) -> dict[uuid.UUID, list[dict[str, str]]]:
    if not member_ids:
        return {}
    regs = (
        EventRegistration.objects.filter(
            category__module__festival=festival,
            status__in=ACTIVE_STATUSES,
        )
        .filter(Q(member_id__in=member_ids) | Q(team__members__member_id__in=member_ids))
        .select_related("category", "category__module")
        .prefetch_related("team__members")
        .distinct()
        .order_by(
            "category__module__display_order",
            "category__module__name",
            "category__created_at",
            "category__name",
        )
    )
    out: dict[uuid.UUID, list[dict[str, str]]] = {}
    seen: set[tuple[uuid.UUID, uuid.UUID]] = set()
    for reg in regs:
        cat = reg.category
        mod = cat.module
        summary = {
            "registration_id": str(reg.id),
            "module_slug": mod.slug,
            "activity_name": mod.display_name,
            "activity_name_hi": mod.name_hi,
            "category_name": cat.display_name,
            "category_name_hi": cat.name_hi,
        }
        linked_ids: list[uuid.UUID] = []
        if reg.member_id is not None and reg.member_id in member_ids:
            linked_ids.append(reg.member_id)
        if reg.team_id is not None:
            for tm in reg.team.members.all():
                if tm.member_id is not None and tm.member_id in member_ids:
                    linked_ids.append(tm.member_id)
        for mid in linked_ids:
            key = (mid, reg.id)
            if key in seen:
                continue
            seen.add(key)
            out.setdefault(mid, []).append(summary)
    return out


def _serialize_receipt_staff_item(
    receipt: PaymentReceipt,
    activities_map: dict[uuid.UUID, list[dict[str, str]]],
) -> dict[str, Any]:
    targets_out: list[dict[str, Any]] = []
    for t in receipt.targets.all():
        mem = t.member
        reg = t.registration
        if mem is not None:
            activities = activities_map.get(mem.id, [])
            name = mem.full_name or t.participant_name_snapshot
            name_hi = mem.full_name_hi or t.participant_name_hi_snapshot
            village = mem.village_unit or mem.village_unit_hi
        else:
            name = t.participant_name_snapshot
            name_hi = t.participant_name_hi_snapshot
            village = ""
            activities = (
                [
                    {
                        "registration_id": str(reg.id),
                        "module_slug": reg.category.module.slug,
                        "activity_name": reg.category.module.display_name,
                        "activity_name_hi": reg.category.module.name_hi,
                        "category_name": reg.category.display_name,
                        "category_name_hi": reg.category.name_hi,
                    }
                ]
                if reg is not None
                else []
            )
        targets_out.append(
            {
                "member_id": str(mem.id) if mem is not None else None,
                "registration_id": str(reg.id) if reg is not None else None,
                "name": name,
                "name_hi": name_hi,
                "village": village,
                "activities": activities,
            }
        )
    return {
        "id": str(receipt.id),
        "reference_code": receipt.reference_code,
        "status": receipt.status,
        "amount_text": receipt.amount_text,
        "transaction_note": receipt.transaction_note,
        "submitter_name": receipt.submitter_name,
        "submitter_phone": receipt.submitter_phone,
        "uploaded_by_member_name": (
            receipt.uploaded_by_member.full_name if receipt.uploaded_by_member else ""
        ),
        "targets": targets_out,
        "image_url": f"/api/v1/payment-receipts/{receipt.id}/image/",
        "reviewed_by_name": receipt.reviewed_by.full_name if receipt.reviewed_by else "",
        "reviewed_at": receipt.reviewed_at,
        "review_note": receipt.review_note,
        "created_at": receipt.created_at,
    }


def _load_receipt_for_staff(receipt_id: uuid.UUID) -> dict[str, Any]:
    refreshed = (
        PaymentReceipt.objects.select_related("festival", "uploaded_by_member", "reviewed_by")
        .prefetch_related("targets__member", "targets__registration__category__module")
        .get(pk=receipt_id)
    )
    member_ids = {t.member_id for t in refreshed.targets.all() if t.member_id is not None}
    activities_map = _member_activities_map(refreshed.festival, member_ids)
    return _serialize_receipt_staff_item(refreshed, activities_map)


def list_festival_payment_receipts(
    festival: Festival,
    *,
    status_filter: str = "PENDING",
) -> dict[str, Any]:
    """List private payment receipts for staff review (batched, zero N+1)."""
    normalized_status = (status_filter or "PENDING").strip().upper()
    if normalized_status not in VALID_RECEIPT_FILTERS:
        normalized_status = "PENDING"

    agg = PaymentReceipt.objects.filter(festival=festival).aggregate(
        pending=Count("id", filter=Q(status=PaymentReceipt.Status.PENDING)),
        verified=Count("id", filter=Q(status=PaymentReceipt.Status.VERIFIED)),
        rejected=Count("id", filter=Q(status=PaymentReceipt.Status.REJECTED)),
    )
    counts = {
        "pending": int(agg["pending"] or 0),
        "verified": int(agg["verified"] or 0),
        "rejected": int(agg["rejected"] or 0),
    }

    qs = (
        PaymentReceipt.objects.filter(festival=festival)
        .select_related("uploaded_by_member", "reviewed_by")
        .prefetch_related("targets__member", "targets__registration__category__module")
        .order_by("-created_at")
    )
    if normalized_status != "ALL":
        qs = qs.filter(status=normalized_status)

    receipts = list(qs)
    member_ids = {t.member_id for r in receipts for t in r.targets.all() if t.member_id is not None}
    activities_map = _member_activities_map(festival, member_ids)
    return {
        "counts": counts,
        "results": [_serialize_receipt_staff_item(r, activities_map) for r in receipts],
    }


def approve_payment_receipt(
    receipt_id: uuid.UUID | str,
    *,
    actor: MemberProfile,
    review_note: str = "",
) -> dict[str, Any]:
    """Verify a PENDING receipt and mark all covered members VERIFIED privately."""
    parsed_id = _try_parse_uuid(receipt_id)
    if parsed_id is None:
        raise PaymentReceiptError("receipt_not_found", http_status=404)

    cleaned_note = (review_note or "").strip()[:300]
    now = timezone.now()
    now_iso = _now_iso()

    with transaction.atomic():
        receipt = (
            PaymentReceipt.objects.select_for_update(of=("self",))
            .select_related("festival")
            .prefetch_related("targets")
            .filter(pk=parsed_id)
            .first()
        )
        if receipt is None:
            raise PaymentReceiptError("receipt_not_found", http_status=404)
        if receipt.status != PaymentReceipt.Status.PENDING:
            raise PaymentReceiptError("already_reviewed", http_status=409)

        receipt.status = PaymentReceipt.Status.VERIFIED
        receipt.reviewed_by = actor
        receipt.reviewed_at = now
        receipt.review_note = cleaned_note
        receipt.save(
            update_fields=["status", "reviewed_by", "reviewed_at", "review_note", "updated_at"]
        )

        targets = list(receipt.targets.all())
        covered_member_ids = sorted(
            {t.member_id for t in targets if t.member_id is not None}, key=str
        )
        for mid in covered_member_ids:
            ps = (
                ParticipantPaymentStatus.objects.select_for_update()
                .filter(festival=receipt.festival, member_id=mid)
                .first()
            )
            if ps is None:
                ParticipantPaymentStatus.objects.create(
                    festival=receipt.festival,
                    member_id=mid,
                    status=ParticipantPaymentStatus.Status.VERIFIED,
                    verified_receipt=receipt,
                    updated_by=actor,
                    note=cleaned_note,
                    version=1,
                    field_updated_at={"status": now_iso, "note": now_iso},
                )
            else:
                stamps = dict(ps.field_updated_at or {})
                stamps["status"] = now_iso
                stamps["note"] = now_iso
                ps.status = ParticipantPaymentStatus.Status.VERIFIED
                ps.verified_receipt = receipt
                ps.updated_by = actor
                ps.note = cleaned_note
                ps.version += 1
                ps.field_updated_at = stamps
                ps.save(
                    update_fields=[
                        "status",
                        "verified_receipt",
                        "updated_by",
                        "note",
                        "version",
                        "field_updated_at",
                        "updated_at",
                    ]
                )

        record(
            actor,
            "event.payment_receipt.approved",
            "payment_receipt",
            receipt.id,
            receipt.reference_code,
            {
                "reference_code": receipt.reference_code,
                "festival_id": str(receipt.festival_id),
                "covered_count": len(targets),
                "review_note": cleaned_note,
            },
        )
        return _load_receipt_for_staff(receipt.id)


def reject_payment_receipt(
    receipt_id: uuid.UUID | str,
    *,
    actor: MemberProfile,
    review_note: str = "",
) -> dict[str, Any]:
    """Reject a PENDING receipt without downgrading already-VERIFIED members."""
    parsed_id = _try_parse_uuid(receipt_id)
    if parsed_id is None:
        raise PaymentReceiptError("receipt_not_found", http_status=404)

    cleaned_note = (review_note or "").strip()[:300]
    now = timezone.now()
    now_iso = _now_iso()

    with transaction.atomic():
        receipt = (
            PaymentReceipt.objects.select_for_update(of=("self",))
            .select_related("festival")
            .prefetch_related("targets")
            .filter(pk=parsed_id)
            .first()
        )
        if receipt is None:
            raise PaymentReceiptError("receipt_not_found", http_status=404)
        if receipt.status != PaymentReceipt.Status.PENDING:
            raise PaymentReceiptError("already_reviewed", http_status=409)

        receipt.status = PaymentReceipt.Status.REJECTED
        receipt.reviewed_by = actor
        receipt.reviewed_at = now
        receipt.review_note = cleaned_note
        receipt.save(
            update_fields=["status", "reviewed_by", "reviewed_at", "review_note", "updated_at"]
        )

        targets = list(receipt.targets.all())
        covered_member_ids = sorted(
            {t.member_id for t in targets if t.member_id is not None}, key=str
        )
        other_pending_member_ids = set(
            PaymentReceiptTarget.objects.filter(
                receipt__festival=receipt.festival,
                receipt__status=PaymentReceipt.Status.PENDING,
                member_id__in=covered_member_ids,
            )
            .exclude(receipt_id=receipt.id)
            .values_list("member_id", flat=True)
        )
        for mid in covered_member_ids:
            ps = (
                ParticipantPaymentStatus.objects.select_for_update()
                .filter(festival=receipt.festival, member_id=mid)
                .first()
            )
            if ps is not None and ps.status == ParticipantPaymentStatus.Status.VERIFIED:
                continue
            next_status = (
                ParticipantPaymentStatus.Status.PENDING
                if mid in other_pending_member_ids
                else ParticipantPaymentStatus.Status.REJECTED
            )
            next_note = (
                "" if next_status == ParticipantPaymentStatus.Status.PENDING else cleaned_note
            )
            if ps is None:
                ParticipantPaymentStatus.objects.create(
                    festival=receipt.festival,
                    member_id=mid,
                    status=next_status,
                    updated_by=actor,
                    note=next_note,
                    version=1,
                    field_updated_at={"status": now_iso, "note": now_iso},
                )
            else:
                stamps = dict(ps.field_updated_at or {})
                stamps["status"] = now_iso
                stamps["note"] = now_iso
                ps.status = next_status
                ps.updated_by = actor
                ps.note = next_note
                ps.version += 1
                ps.field_updated_at = stamps
                ps.save(
                    update_fields=[
                        "status",
                        "updated_by",
                        "note",
                        "version",
                        "field_updated_at",
                        "updated_at",
                    ]
                )

        record(
            actor,
            "event.payment_receipt.rejected",
            "payment_receipt",
            receipt.id,
            receipt.reference_code,
            {
                "reference_code": receipt.reference_code,
                "festival_id": str(receipt.festival_id),
                "covered_count": len(targets),
                "review_note": cleaned_note,
            },
        )
        return _load_receipt_for_staff(receipt.id)


def set_member_payment_status_direct(
    festival: Festival,
    member: MemberProfile,
    *,
    status_value: str | None = None,
    note: str | None = None,
    actor: MemberProfile | None = None,
) -> ParticipantPaymentStatus:
    """Direct upsert helper for Site Admin edits (strictly private, versioned)."""
    if status_value is not None and status_value not in ParticipantPaymentStatus.Status.values:
        raise PaymentReceiptError("invalid_payment_status", http_status=400)

    now_iso = _now_iso()
    with transaction.atomic():
        ps = (
            ParticipantPaymentStatus.objects.select_for_update()
            .filter(festival=festival, member=member)
            .first()
        )
        if ps is None:
            initial_status = status_value or ParticipantPaymentStatus.Status.UNVERIFIED
            initial_note = (note or "").strip()[:300]
            return ParticipantPaymentStatus.objects.create(
                festival=festival,
                member=member,
                status=initial_status,
                updated_by=actor,
                note=initial_note,
                version=1,
                field_updated_at={"status": now_iso, "note": now_iso},
            )

        stamps = dict(ps.field_updated_at or {})
        update_fields: list[str] = []
        if status_value is not None and ps.status != status_value:
            ps.status = status_value
            stamps["status"] = now_iso
            update_fields.append("status")
        if note is not None:
            cleaned_note = note.strip()[:300]
            if ps.note != cleaned_note:
                ps.note = cleaned_note
                stamps["note"] = now_iso
                update_fields.append("note")
        if update_fields:
            ps.updated_by = actor
            ps.version += 1
            ps.field_updated_at = stamps
            ps.save(
                update_fields=[
                    *update_fields,
                    "updated_by",
                    "version",
                    "field_updated_at",
                    "updated_at",
                ]
            )
        return ps
