"""Spec 027: private EXIF-stripped payment receipt uploads & organizer verification."""

from __future__ import annotations

import io
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from PIL import Image, ImageOps, UnidentifiedImageError

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.guests import CLAIM_ALPHABET
from accounts.services.phones import normalize_phone
from core.history import record
from events.models import (
    ActivityModule,
    EntryPaymentStatus,
    EventCategory,
    EventRegistration,
    Festival,
    ParticipantPaymentStatus,
    PaymentReceipt,
    PaymentReceiptTarget,
    TeamMember,
)
from events.permissions import can_manage_festival
from events.services.caps import ACTIVE_STATUSES
from events.services.member_payments import profile_for_team_member

MAX_RECEIPT_BYTES = 5 * 1024 * 1024
MAX_RECEIPT_DIM = 2000
MAX_RECEIPT_REGISTRATIONS = 20
ALLOWED_IMAGE_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})
VALID_RECEIPT_FILTERS = ("PENDING", "VERIFIED", "REJECTED", "VOIDED", "ALL")
VALID_REGISTER_GROUP_BY = ("player", "village", "activity")

DISPLAY_STATUS_FREE = "FREE"
DISPLAY_PAYMENT_STATUS_CHOICES = [
    (DISPLAY_STATUS_FREE, "Free"),
    (EntryPaymentStatus.Status.UNVERIFIED, "Unverified"),
    (EntryPaymentStatus.Status.PENDING, "Pending"),
    (EntryPaymentStatus.Status.VERIFIED, "Verified"),
    (EntryPaymentStatus.Status.REJECTED, "Rejected"),
]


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


def sanitize_private_image(uploaded_file: Any) -> ContentFile:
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


def sanitize_receipt_image(uploaded_file: Any) -> ContentFile:
    """Backward-compatible alias for the shared private image sanitizer."""
    return sanitize_private_image(uploaded_file)


def has_kept_payments(owner: ActivityModule | EventCategory) -> bool:
    """True when deleting this game or list would lose a pending or verified payment.

    Withdrawn entries count too: they stay so that their payment can still be traced.
    """
    if isinstance(owner, ActivityModule):
        whose = Q(module=owner) | Q(registration__category__module=owner)
    else:
        whose = Q(registration__category=owner)
    return (
        EntryPaymentStatus.objects.filter(
            whose,
            status__in=(EntryPaymentStatus.Status.PENDING, EntryPaymentStatus.Status.VERIFIED),
        ).exists()
        or PaymentReceiptTarget.objects.filter(
            whose,
            receipt__status__in=(PaymentReceipt.Status.PENDING, PaymentReceipt.Status.VERIFIED),
        ).exists()
    )


def effective_fee_billing_basis(festival: Festival, module: ActivityModule) -> str:
    """Resolve effective billing basis (PER_ACTIVITY default unless overridden)."""
    override = (module.fee_billing_basis_override or "").strip()
    if override in Festival.FeeBillingBasis.values:
        return override
    basis = (festival.fee_billing_basis or "").strip()
    if basis in Festival.FeeBillingBasis.values:
        return basis
    return Festival.FeeBillingBasis.PER_ACTIVITY


_UNSET: Any = object()

# Bases whose payable unit is one entry (the status row names the registration).
ENTRY_UNIT_BASES = (Festival.FeeBillingBasis.PER_ENTRY, Festival.FeeBillingBasis.PER_TEAM)


def is_team_fee(basis: str, reg: EventRegistration | None) -> bool:
    """Spec 031: one fee for the whole team entry, owed by its payer only."""
    return (
        basis == Festival.FeeBillingBasis.PER_TEAM and reg is not None and reg.team_id is not None
    )


def team_payer_id(reg: EventRegistration) -> uuid.UUID | None:
    """The team entry's payer: its captain when on the squad, else its first player with a card.

    Uses ``reg.team.members`` (prefetch it on lists). A single-player entry pays for itself.
    """
    if reg.team_id is None:
        return reg.member_id
    places = [tm for tm in reg.team.members.all() if tm.member_id is not None]
    if not places:
        return None
    captain = reg.team.captain_member_id
    if captain is not None and any(tm.member_id == captain for tm in places):
        return captain
    places.sort(key=lambda tm: ((tm.member.full_name or "").casefold(), str(tm.member_id)))
    return places[0].member_id


def team_payers(regs: list[EventRegistration]) -> dict[uuid.UUID, uuid.UUID | None]:
    """``{registration id: payer id}`` for team entries; prefetch ``team__members__member``."""
    return {r.id: team_payer_id(r) for r in regs if r.team_id is not None}


def payer_for_entry(registration_id: uuid.UUID) -> uuid.UUID | None:
    reg = (
        EventRegistration.objects.filter(pk=registration_id)
        .select_related("team")
        .prefetch_related("team__members__member")
        .first()
    )
    return team_payer_id(reg) if reg is not None else None


def festival_has_configured_fees(festival: Festival) -> bool:
    """True when at least one activity module in the festival configures a positive fee."""
    return ActivityModule.objects.filter(festival=festival, entry_fee_amount__gt=0).exists()


def _uses_entry_payment_tracking(festival: Festival) -> bool:
    """False only for legacy pre-028 zero-fee festivals with zero EntryPaymentStatus rows."""
    return (
        festival_has_configured_fees(festival)
        or EntryPaymentStatus.objects.filter(festival=festival).exists()
    )


def override_changes_paid_basis(module: ActivityModule, new_override: str | None) -> bool:
    """True when a new override changes how this activity is billed although people have paid."""
    if new_override is None:
        return False
    current = effective_fee_billing_basis(module.festival, module)
    proposed = effective_fee_billing_basis(
        module.festival, ActivityModule(fee_billing_basis_override=new_override)
    )
    return (
        current != proposed
        and EntryPaymentStatus.objects.filter(
            module=module, status=EntryPaymentStatus.Status.VERIFIED
        ).exists()
    )


def _status_time(ps: ParticipantPaymentStatus) -> datetime:
    """When the per-person payment status was last set."""
    raw = (ps.field_updated_at or {}).get("status")
    parsed = parse_datetime(raw) if isinstance(raw, str) else None
    if parsed is None:
        return ps.updated_at
    return parsed if timezone.is_aware(parsed) else timezone.make_aware(parsed)


def carry_over_before_first_fee(
    festival: Festival, new_fee: int | None, *, actor: MemberProfile | None
) -> int:
    """Spec 028 (FR-002): keep Spec 027 payments when an event gets its first activity fee.

    Until then payment is one status per person. Each status is copied to the entries that person
    already had when it was set, so nobody who paid is asked again, and games entered later are
    not marked paid. Waiting receipts from before Spec 028, which kept only one entry per person,
    are widened to the entries that existed when they were sent. Runs once, before the fee is
    saved; returns the number of payment statuses copied.
    """
    if not new_fee or int(new_fee) <= 0:
        return 0
    with transaction.atomic():
        Festival.objects.select_for_update().get(pk=festival.pk)
        if _uses_entry_payment_tracking(festival):
            return 0
        legacy = list(
            ParticipantPaymentStatus.objects.filter(festival=festival).exclude(
                status=ParticipantPaymentStatus.Status.UNVERIFIED
            )
        )
        pending_targets = list(
            PaymentReceiptTarget.objects.filter(
                receipt__festival=festival,
                receipt__status=PaymentReceipt.Status.PENDING,
                member__isnull=False,
            ).select_related("receipt", "registration__category__module", "module")
        )
        member_ids = {ps.member_id for ps in legacy} | {t.member_id for t in pending_targets}
        if not member_ids:
            return 0

        regs_by_member: dict[uuid.UUID, list[EventRegistration]] = {}
        regs = (
            EventRegistration.objects.filter(
                category__module__festival=festival, status__in=ACTIVE_STATUSES
            )
            .select_related("category__module", "team")
            .prefetch_related("team__members")
            .order_by("created_at")
        )
        for reg in regs:
            people = {reg.member_id}
            if reg.team is not None:
                people |= {tm.member_id for tm in reg.team.members.all()}
            for mid in people & member_ids:
                regs_by_member.setdefault(mid, []).append(reg)

        rows: dict[tuple[uuid.UUID, uuid.UUID, uuid.UUID | None], EntryPaymentStatus] = {}
        for ps in legacy:
            cutoff = _status_time(ps)
            for reg in regs_by_member.get(ps.member_id, []):
                if reg.created_at > cutoff:
                    continue
                module = reg.category.module
                key = _payable_unit_key(festival, module, ps.member_id, reg.id)
                if key in rows:
                    continue
                rows[key] = EntryPaymentStatus(
                    festival=festival,
                    member_id=ps.member_id,
                    module=module,
                    registration_id=key[2],
                    status=ps.status,
                    fee_amount_snapshot=0,
                    verified_receipt_id=ps.verified_receipt_id,
                    updated_by_id=ps.updated_by_id,
                    note=ps.note,
                    field_updated_at=dict(ps.field_updated_at or {}),
                )
        EntryPaymentStatus.objects.bulk_create(rows.values())

        now_iso = _now_iso()
        known = {(t.receipt_id, t.member_id, t.registration_id) for t in pending_targets}
        for target in list(pending_targets):
            if target.module_id is not None or target.registration is None:
                continue  # Spec 028 receipts already name every activity they cover.
            target.module = target.registration.category.module
            target.save(update_fields=["module"])
            for reg in regs_by_member.get(target.member_id, []):
                key3 = (target.receipt_id, target.member_id, reg.id)
                if key3 in known or reg.created_at > target.receipt.created_at:
                    continue
                known.add(key3)
                pending_targets.append(
                    PaymentReceiptTarget.objects.create(
                        receipt=target.receipt,
                        member_id=target.member_id,
                        module=reg.category.module,
                        registration=reg,
                        participant_name_snapshot=target.participant_name_snapshot,
                        participant_name_hi_snapshot=target.participant_name_hi_snapshot,
                    )
                )
        for target in pending_targets:
            if target.module is None or target.registration_id is None:
                continue
            unit = _payable_unit_key(
                festival, target.module, target.member_id, target.registration_id
            )
            _upsert_pending_entry_status(
                festival, target.member_id, target.module, unit[2], now_iso=now_iso
            )

        record(
            actor,
            "event.payments.carried_over",
            "festival",
            festival.pk,
            festival.title or festival.title_hi,
            {"carried_over_count": len(rows)},
        )
        return len(rows)


def _payable_unit_key(
    festival: Festival,
    module: ActivityModule,
    member_id: uuid.UUID,
    registration_id: uuid.UUID,
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID | None]:
    basis = effective_fee_billing_basis(festival, module)
    if basis in ENTRY_UNIT_BASES:
        return (member_id, module.id, registration_id)
    return (member_id, module.id, None)


def index_entry_payment_statuses(
    statuses: list[EntryPaymentStatus],
) -> tuple[
    dict[tuple[uuid.UUID, uuid.UUID], EntryPaymentStatus],
    dict[tuple[uuid.UUID, uuid.UUID], EntryPaymentStatus],
]:
    """Split EntryPaymentStatus rows into PER_ACTIVITY and PER_ENTRY lookup maps."""
    by_member_module: dict[tuple[uuid.UUID, uuid.UUID], EntryPaymentStatus] = {}
    by_member_reg: dict[tuple[uuid.UUID, uuid.UUID], EntryPaymentStatus] = {}
    for row in statuses:
        if row.registration_id is None:
            by_member_module[(row.member_id, row.module_id)] = row
        else:
            by_member_reg[(row.member_id, row.registration_id)] = row
    return by_member_module, by_member_reg


def resolve_entry_payment_display(
    festival: Festival,
    module: ActivityModule,
    member_id: uuid.UUID | None,
    registration_id: uuid.UUID,
    *,
    by_member_module: dict[tuple[uuid.UUID, uuid.UUID], EntryPaymentStatus],
    by_member_reg: dict[tuple[uuid.UUID, uuid.UUID], EntryPaymentStatus],
    legacy_fallback: bool = False,
    legacy_by_member_id: dict[uuid.UUID, ParticipantPaymentStatus] | None = None,
    team_payer: Any = _UNSET,
) -> tuple[str, int, str]:
    """Return (display_status, fee_due, payment_note) for one member's entry.

    Under ``PER_TEAM`` every player shows the team's payment (the payer's row) and only the
    payer owes the fee. Pass ``team_payer`` (from :func:`team_payers`) on lists to save a query.
    """
    fee = int(module.entry_fee_amount or 0)
    basis = effective_fee_billing_basis(festival, module)
    eps = None
    if basis == Festival.FeeBillingBasis.PER_TEAM and not legacy_fallback:
        payer = payer_for_entry(registration_id) if team_payer is _UNSET else team_payer
        eps = by_member_reg.get((payer, registration_id)) if payer is not None else None
        if fee == 0:
            return DISPLAY_STATUS_FREE, 0, (eps.note or "") if eps is not None else ""
        owes = member_id == payer
        if eps is None:
            return EntryPaymentStatus.Status.UNVERIFIED, fee if owes else 0, ""
        due = fee if owes and eps.status != EntryPaymentStatus.Status.VERIFIED else 0
        return eps.status, due, eps.note or ""
    if member_id is not None:
        eps = (
            by_member_reg.get((member_id, registration_id))
            if basis in ENTRY_UNIT_BASES
            else by_member_module.get((member_id, module.id))
        )
    if legacy_fallback:
        if member_id is None or not legacy_by_member_id:
            return ParticipantPaymentStatus.Status.UNVERIFIED, 0, ""
        ps = legacy_by_member_id.get(member_id)
        if ps is None:
            return ParticipantPaymentStatus.Status.UNVERIFIED, 0, ""
        return ps.status, 0, ps.note or ""

    if fee == 0:
        # A note can say what the person paid for the game they moved from.
        return DISPLAY_STATUS_FREE, 0, (eps.note or "") if eps is not None else ""

    if eps is None:
        return EntryPaymentStatus.Status.UNVERIFIED, fee, ""
    due = 0 if eps.status == EntryPaymentStatus.Status.VERIFIED else fee
    return eps.status, due, eps.note or ""


def compute_expected_receipt_fee(
    festival: Festival,
    targets: list[PaymentReceiptTarget],
    *,
    use_snapshot: bool = False,
) -> tuple[int, int]:
    """Return (expected_total_fee, payable_units_count) deduplicated by payable unit."""
    seen_units: set[tuple[Any, uuid.UUID, uuid.UUID | None]] = set()
    total = 0
    for t in targets:
        reg = t.registration
        mod = t.module or (reg.category.module if reg is not None else None)
        if mod is None:
            continue
        live_fee = int(mod.entry_fee_amount or 0)
        fee = (
            int(t.fee_amount_snapshot)
            if use_snapshot and int(t.fee_amount_snapshot or 0) > 0
            else live_fee
        )
        if fee <= 0:
            continue
        basis = effective_fee_billing_basis(festival, mod)
        reg_id = reg.id if reg is not None else None
        subject_key: Any = t.member_id if t.member_id is not None else ("anon", reg_id or t.id)
        if is_team_fee(basis, reg):
            subject_key = ("team", reg_id)  # One fee for the whole team entry.
        unit_key = (
            subject_key,
            mod.id,
            reg_id if basis in ENTRY_UNIT_BASES else None,
        )
        if unit_key in seen_units:
            continue
        seen_units.add(unit_key)
        total += fee
    return total, len(seen_units)


def compute_member_fee_summary(
    festival: Festival,
    member: MemberProfile,
    *,
    entry_regs: list[EventRegistration] | None = None,
    entry_statuses: list[EntryPaymentStatus] | None = None,
) -> dict[str, int]:
    """Compute a member's private fee summary deduplicated by payable unit."""
    if entry_regs is None:
        entry_regs = list(
            EventRegistration.objects.filter(
                category__module__festival=festival,
                status__in=ACTIVE_STATUSES,
            )
            .filter(Q(member=member) | Q(team__members__member=member))
            .select_related("category__module", "team")
            .prefetch_related("team__members__member")
            .distinct()
        )
    if entry_statuses is None:
        entry_statuses = list(EntryPaymentStatus.objects.filter(festival=festival, member=member))
    by_member_module, by_member_reg = index_entry_payment_statuses(entry_statuses)

    units: dict[tuple[uuid.UUID, uuid.UUID, uuid.UUID | None], tuple[int, str]] = {}
    for reg in entry_regs:
        mod = reg.category.module
        fee = int(mod.entry_fee_amount or 0)
        if fee <= 0:
            continue
        if is_team_fee(effective_fee_billing_basis(festival, mod), reg) and (
            team_payer_id(reg) != member.id
        ):
            continue  # Paid with the team: only the team's payer owes this fee.
        unit_key = _payable_unit_key(festival, mod, member.id, reg.id)
        if unit_key in units:
            continue
        status_val, _due, _note = resolve_entry_payment_display(
            festival,
            mod,
            member.id,
            reg.id,
            by_member_module=by_member_module,
            by_member_reg=by_member_reg,
            legacy_fallback=False,
        )
        units[unit_key] = (fee, status_val)

    total_payable = 0
    verified_amount = 0
    pending_amount = 0
    paid_units_count = 0
    unpaid_units_count = 0
    for fee, status_val in units.values():
        total_payable += fee
        if status_val == EntryPaymentStatus.Status.VERIFIED:
            verified_amount += fee
            paid_units_count += 1
        else:
            unpaid_units_count += 1
            if status_val == EntryPaymentStatus.Status.PENDING:
                pending_amount += fee

    return {
        "total_payable": total_payable,
        "verified_amount": verified_amount,
        "pending_amount": pending_amount,
        "balance_due": total_payable - verified_amount,
        "paid_units_count": paid_units_count,
        "unpaid_units_count": unpaid_units_count,
    }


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


def _upsert_pending_entry_status(
    festival: Festival,
    member_id: uuid.UUID,
    module: ActivityModule,
    registration_id: uuid.UUID | None,
    *,
    now_iso: str,
) -> None:
    existing = (
        EntryPaymentStatus.objects.select_for_update()
        .filter(
            festival=festival,
            member_id=member_id,
            module=module,
            registration_id=registration_id,
        )
        .first()
    )
    fee_snapshot = int(module.entry_fee_amount or 0)
    if existing is None:
        EntryPaymentStatus.objects.create(
            festival=festival,
            member_id=member_id,
            module=module,
            registration_id=registration_id,
            status=EntryPaymentStatus.Status.PENDING,
            fee_amount_snapshot=fee_snapshot,
            note="",
            version=1,
            field_updated_at={"status": now_iso},
        )
        return
    if existing.status in (
        EntryPaymentStatus.Status.UNVERIFIED,
        EntryPaymentStatus.Status.REJECTED,
    ):
        stamps = dict(existing.field_updated_at or {})
        stamps["status"] = now_iso
        if existing.status == EntryPaymentStatus.Status.REJECTED:
            stamps["note"] = now_iso
            existing.note = ""  # The reason for the rejection no longer applies.
        existing.status = EntryPaymentStatus.Status.PENDING
        existing.fee_amount_snapshot = fee_snapshot
        existing.version += 1
        existing.field_updated_at = stamps
        existing.save(
            update_fields=[
                "status",
                "fee_amount_snapshot",
                "note",
                "version",
                "field_updated_at",
                "updated_at",
            ]
        )


@dataclass
class _Share:
    """One person's part of one entry that a receipt pays for."""

    registration: EventRegistration
    member: MemberProfile | None
    team_member: TeamMember | None = None
    team_fee: bool = False  # Spec 031: this one share pays for the whole team.

    @property
    def names(self) -> tuple[str, str]:
        if self.member is not None:
            return self.member.full_name or "", self.member.full_name_hi or ""
        if self.team_member is not None:
            return self.team_member.guest_name, ""
        team = self.registration.team
        return self.registration.display_name or "", (team.name_hi if team else "") or ""

    def is_for(self, person_id: uuid.UUID) -> bool:
        """``person_id`` is the member's id, or the team place's id for someone known by name."""
        return (self.member is not None and self.member.id == person_id) or (
            self.team_member is not None and self.team_member.id == person_id
        )


def _shares_of_entry(reg: EventRegistration, festival: Festival | None = None) -> list[_Share]:
    if reg.member is not None:
        return [_Share(reg, reg.member)]
    places = list(reg.team.members.all()) if reg.team is not None else []
    if (
        festival is not None
        and places
        and is_team_fee(effective_fee_billing_basis(festival, reg.category.module), reg)
    ):
        # Spec 031: one receipt line for the team, in the payer's name.
        payer = team_payer_id(reg)
        place = next((p for p in places if payer is not None and p.member_id == payer), places[0])
        return [_Share(reg, place.member, place, team_fee=True)]
    if places:
        return [_Share(reg, place.member, place) for place in places]
    return [_Share(reg, None)] if reg.team is not None else []


def _parse_entry_people(raw: Any, reg_ids: list[uuid.UUID]) -> dict[uuid.UUID, set[uuid.UUID]]:
    """Read ``{entry id: [person ids]}``; an entry that is not listed covers everybody on it."""
    if not raw:
        return {}
    if not isinstance(raw, dict):
        raise PaymentReceiptError("invalid_members", http_status=400)
    chosen: dict[uuid.UUID, set[uuid.UUID]] = {}
    for raw_reg, raw_people in raw.items():
        reg_id = _try_parse_uuid(raw_reg)
        if reg_id not in reg_ids or not isinstance(raw_people, list) or not raw_people:
            raise PaymentReceiptError("invalid_members", http_status=400)
        people = {_try_parse_uuid(p) for p in raw_people}
        if None in people:
            raise PaymentReceiptError("invalid_members", http_status=400)
        chosen[reg_id] = people
    return chosen


def submit_payment_receipt(
    festival: Festival,
    *,
    actor: MemberProfile | None,
    image_file: Any,
    registration_ids: list[Any],
    member_ids: list[Any] | None = None,
    entry_people: dict[str, list[Any]] | None = None,
    amount_text: str = "",
    transaction_note: str = "",
    submitter_name: str = "",
    submitter_phone: str = "",
) -> tuple[PaymentReceipt, int]:
    """Sanitize and store a private payment receipt covering 1..20 festival registrations."""
    if festival.payment_mode == Festival.PaymentMode.CASH_AT_VENUE:
        # Spec 032 FR-008: the fee is paid in cash; photos sent earlier stay with staff.
        raise PaymentReceiptError("cash_at_venue", http_status=409)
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
        .select_related("member", "team", "category__module")
        .prefetch_related("team__members__member")
    )
    if len(regs) != len(parsed_reg_ids):
        raise PaymentReceiptError("invalid_registrations", http_status=400)
    reg_by_id = {r.id: r for r in regs}
    ordered_regs = [reg_by_id[rid] for rid in parsed_reg_ids]

    chosen_people = _parse_entry_people(entry_people, parsed_reg_ids)
    shares: list[_Share] = []
    for reg in ordered_regs:
        entry_shares = _shares_of_entry(reg, festival)
        wanted = chosen_people.get(reg.id)
        if wanted is not None and is_team_fee(
            effective_fee_billing_basis(festival, reg.category.module), reg
        ):
            wanted = None  # A team fee covers the whole team, whoever is ticked.
        if wanted is not None:
            entry_shares = [s for s in entry_shares if any(s.is_for(p) for p in wanted)]
            if len(entry_shares) != len(wanted):
                raise PaymentReceiptError("invalid_members", http_status=400)
        shares.extend(entry_shares)

    if member_ids:
        requested = {_try_parse_uuid(raw) for raw in member_ids}

        def _covered(s: _Share) -> set[Any]:
            people = {s.member.id} if s.member is not None else set()
            if s.team_fee and s.registration.team is not None:
                people |= {tm.member_id for tm in s.registration.team.members.all()}
            return people - {None}

        known = set().union(*(_covered(s) for s in shares)) if shares else set()
        if not requested <= known:
            raise PaymentReceiptError("invalid_members", http_status=400)
        shares = [s for s in shares if _covered(s) & requested]

    # The same person listed twice on one entry is still one share.
    seen: set[tuple[uuid.UUID, uuid.UUID]] = set()
    unique: list[_Share] = []
    for share in shares:
        if share.member is not None:
            key = (share.registration.id, share.member.id)
            if key in seen:
                continue
            seen.add(key)
        unique.append(share)
    shares = unique

    if not shares:
        raise PaymentReceiptError("invalid_registrations", http_status=400)

    has_fees = festival_has_configured_fees(festival)
    if has_fees and not any(
        int(reg.category.module.entry_fee_amount or 0) > 0
        for reg in {s.registration for s in shares}
    ):
        raise PaymentReceiptError("no_payable_entries_selected", http_status=400)

    use_entry_tracking = has_fees or EntryPaymentStatus.objects.filter(festival=festival).exists()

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
    sanitized_file = sanitize_private_image(image_file)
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
        seen_entry_units: set[tuple[uuid.UUID, uuid.UUID, uuid.UUID | None]] = set()
        seen_legacy_members: set[uuid.UUID] = set()
        for share in shares:
            reg, mem = share.registration, share.member
            snap_en, snap_hi = (name[:150] for name in share.names)
            mod = reg.category.module
            # Someone known only by name needs a profile before their payment can be recorded.
            if (
                mem is None
                and share.team_member is not None
                and (int(mod.entry_fee_amount or 0) > 0 or not has_fees)
            ):
                mem = profile_for_team_member(share.team_member)
            PaymentReceiptTarget.objects.create(
                receipt=receipt,
                member=mem,
                module=mod,
                registration=reg,
                participant_name_snapshot=snap_en,
                participant_name_hi_snapshot=snap_hi,
                module_name_snapshot=(mod.display_name or "")[:120],
                module_name_hi_snapshot=(mod.name_hi or "")[:120],
                category_name_snapshot=(reg.category.display_name or "")[:120],
                village_snapshot=(
                    ((mem.village_unit or mem.village_unit_hi) if mem is not None else "")[:120]
                ),
                village_hi_snapshot=((mem.village_unit_hi if mem is not None else "")[:120]),
                fee_amount_snapshot=int(mod.entry_fee_amount or 0),
            )
            if mem is None:
                continue
            if use_entry_tracking:
                if int(mod.entry_fee_amount or 0) <= 0:
                    continue
                basis = effective_fee_billing_basis(festival, mod)
                unit_reg_id = reg.id if basis in ENTRY_UNIT_BASES else None
                unit_key = (mem.id, mod.id, unit_reg_id)
                if unit_key in seen_entry_units:
                    continue
                seen_entry_units.add(unit_key)
                _upsert_pending_entry_status(festival, mem.id, mod, unit_reg_id, now_iso=now_iso)
            else:
                if mem.id in seen_legacy_members:
                    continue
                seen_legacy_members.add(mem.id)
                _upsert_pending_status(festival, mem, now_iso=now_iso)

    return receipt, len(shares)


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
    targets = list(receipt.targets.all())
    is_official = receipt.status in (
        PaymentReceipt.Status.VERIFIED,
        PaymentReceipt.Status.VOIDED,
    )
    expected_total_fee, payable_units_count = compute_expected_receipt_fee(
        receipt.festival,
        targets,
        use_snapshot=is_official,
    )
    targets_out: list[dict[str, Any]] = []
    for t in targets:
        mem = t.member
        reg = t.registration
        mod = t.module or (reg.category.module if reg is not None else None)
        # After a move, the entry's group belongs to another game than the one paid for.
        cat = reg.category if reg is not None and not _entry_changed_game(t) else None
        if mem is not None:
            activities = activities_map.get(mem.id, [])
            name = (
                (t.participant_name_snapshot or mem.full_name)
                if is_official
                else (mem.full_name or t.participant_name_snapshot)
            )
            name_hi = (
                (t.participant_name_hi_snapshot or mem.full_name_hi)
                if is_official
                else (mem.full_name_hi or t.participant_name_hi_snapshot)
            )
            village = (
                (t.village_snapshot or mem.village_unit or mem.village_unit_hi)
                if is_official
                else (mem.village_unit or mem.village_unit_hi or t.village_snapshot)
            )
            village_hi = (
                (t.village_hi_snapshot or mem.village_unit_hi)
                if is_official
                else (mem.village_unit_hi or t.village_hi_snapshot)
            )
        else:
            name = t.participant_name_snapshot
            name_hi = t.participant_name_hi_snapshot
            village = t.village_snapshot
            village_hi = t.village_hi_snapshot
            activities = (
                [
                    {
                        "registration_id": str(reg.id),
                        "module_slug": mod.slug if mod is not None else "",
                        "activity_name": mod.display_name if mod is not None else "",
                        "activity_name_hi": mod.name_hi if mod is not None else "",
                        "category_name": cat.display_name if cat is not None else "",
                        "category_name_hi": cat.name_hi if cat is not None else "",
                    }
                ]
                if reg is not None
                else []
            )
        live_mod_name = mod.display_name if mod is not None else ""
        live_mod_name_hi = mod.name_hi if mod is not None else ""
        live_cat_name = cat.display_name if cat is not None else ""
        live_fee = int(mod.entry_fee_amount or 0) if mod is not None else 0
        targets_out.append(
            {
                "member_id": str(mem.id) if mem is not None else None,
                "registration_id": str(reg.id) if reg is not None else None,
                "module_id": str(mod.id) if mod is not None else None,
                "module_name": (
                    (t.module_name_snapshot or live_mod_name)
                    if is_official
                    else (live_mod_name or t.module_name_snapshot)
                ),
                "module_name_hi": (
                    (t.module_name_hi_snapshot or live_mod_name_hi)
                    if is_official
                    else (live_mod_name_hi or t.module_name_hi_snapshot)
                ),
                "category_name": (
                    (t.category_name_snapshot or live_cat_name)
                    if is_official
                    else (live_cat_name or t.category_name_snapshot)
                ),
                "category_name_hi": cat.name_hi if cat is not None else "",
                "entry_fee_amount": live_fee,
                "fee_amount_snapshot": int(t.fee_amount_snapshot or 0),
                "name": name,
                "name_hi": name_hi,
                "village": village,
                "village_hi": village_hi,
                "activities": activities,
            }
        )
    return {
        "id": str(receipt.id),
        "reference_code": receipt.reference_code,
        "status": receipt.status,
        "amount_text": receipt.amount_text,
        "verified_amount": receipt.verified_amount,
        "expected_total_fee": expected_total_fee,
        "payable_units_count": payable_units_count,
        "transaction_note": receipt.transaction_note,
        "submitter_name": receipt.submitter_name,
        "submitter_phone": receipt.submitter_phone,
        "uploaded_by_member_name": (
            receipt.uploaded_by_member.full_name if receipt.uploaded_by_member else ""
        ),
        "targets": targets_out,
        "image_url": f"/api/v1/payment-receipts/{receipt.id}/image/",
        "official_receipt_url": (
            f"/api/v1/payment-receipts/{receipt.id}/official/" if is_official else None
        ),
        "reviewed_by_name": receipt.reviewed_by.full_name if receipt.reviewed_by else "",
        "reviewed_at": receipt.reviewed_at,
        "review_note": receipt.review_note,
        "voided_by_name": receipt.voided_by.full_name if receipt.voided_by else "",
        "voided_at": receipt.voided_at,
        "void_reason": receipt.void_reason or "",
        "created_at": receipt.created_at,
    }


def _load_receipt_for_staff(receipt_id: uuid.UUID) -> dict[str, Any]:
    refreshed = (
        PaymentReceipt.objects.select_related(
            "festival", "uploaded_by_member", "reviewed_by", "voided_by"
        )
        .prefetch_related(
            "targets__member",
            "targets__module",
            "targets__registration__category__module",
        )
        .get(pk=receipt_id)
    )
    member_ids = {t.member_id for t in refreshed.targets.all() if t.member_id is not None}
    activities_map = _member_activities_map(refreshed.festival, member_ids)
    return _serialize_receipt_staff_item(refreshed, activities_map)


def list_festival_payment_receipts(
    festival: Festival,
    *,
    status_filter: str = "PENDING",
    village: str | None = None,
) -> dict[str, Any]:
    """List private payment receipts for staff review (batched, zero N+1)."""
    normalized_status = (status_filter or "PENDING").strip().upper()
    if normalized_status not in VALID_RECEIPT_FILTERS:
        normalized_status = "PENDING"

    agg = PaymentReceipt.objects.filter(festival=festival).aggregate(
        pending=Count("id", filter=Q(status=PaymentReceipt.Status.PENDING)),
        verified=Count("id", filter=Q(status=PaymentReceipt.Status.VERIFIED)),
        rejected=Count("id", filter=Q(status=PaymentReceipt.Status.REJECTED)),
        voided=Count("id", filter=Q(status=PaymentReceipt.Status.VOIDED)),
    )
    counts = {
        "pending": int(agg["pending"] or 0),
        "verified": int(agg["verified"] or 0),
        "rejected": int(agg["rejected"] or 0),
        "voided": int(agg["voided"] or 0),
    }

    qs = (
        PaymentReceipt.objects.filter(festival=festival)
        .select_related("festival", "uploaded_by_member", "reviewed_by", "voided_by")
        .prefetch_related(
            "targets__member",
            "targets__module",
            "targets__registration__category__module",
        )
        .order_by("-created_at")
    )
    if normalized_status != "ALL":
        qs = qs.filter(status=normalized_status)

    receipts = list(qs)
    normalized_village = (village or "").strip().casefold()
    if normalized_village:

        def _matches_village(rcpt: PaymentReceipt) -> bool:
            for t in rcpt.targets.all():
                candidates = (
                    t.village_snapshot,
                    t.village_hi_snapshot,
                    t.member.village_unit if t.member is not None else "",
                    t.member.village_unit_hi if t.member is not None else "",
                )
                if any((c or "").strip().casefold() == normalized_village for c in candidates):
                    return True
            return False

        receipts = [r for r in receipts if _matches_village(r)]

    member_ids = {t.member_id for r in receipts for t in r.targets.all() if t.member_id is not None}
    activities_map = _member_activities_map(festival, member_ids)
    return {
        "counts": counts,
        "results": [_serialize_receipt_staff_item(r, activities_map) for r in receipts],
    }


def _entry_changed_game(target: PaymentReceiptTarget) -> bool:
    """True when the entry has moved to another game since this receipt was sent."""
    return (
        target.registration is not None
        and target.module_id is not None
        and target.registration.category.module_id != target.module_id
    )


def _collect_payable_units_from_targets(
    festival: Festival,
    targets: list[PaymentReceiptTarget],
) -> list[tuple[uuid.UUID, ActivityModule, uuid.UUID | None]]:
    """Return sorted unique (member_id, module, registration_id_or_none) for paid targets."""
    units: dict[tuple[uuid.UUID, uuid.UUID, uuid.UUID | None], ActivityModule] = {}
    for t in targets:
        if t.member_id is None:
            continue
        reg = t.registration
        mod = t.module or (reg.category.module if reg is not None else None)
        if mod is None or int(mod.entry_fee_amount or 0) <= 0:
            continue
        basis = effective_fee_billing_basis(festival, mod)
        if basis in ENTRY_UNIT_BASES and (reg is None or _entry_changed_game(t)):
            continue  # Removed or moved to another game; never create an entry-less status.
        unit_reg_id = reg.id if basis in ENTRY_UNIT_BASES else None
        key = (t.member_id, mod.id, unit_reg_id)
        units.setdefault(key, mod)
    return [
        (mid, units[(mid, mod_id, reg_id)], reg_id)
        for mid, mod_id, reg_id in sorted(
            units.keys(), key=lambda x: (str(x[0]), str(x[1]), str(x[2] or ""))
        )
    ]


def _freeze_target_snapshots(targets: list[PaymentReceiptTarget]) -> None:
    """Freeze itemized display & fee snapshots on receipt targets at verification time."""
    for t in targets:
        update_fields: list[str] = []
        reg = t.registration
        mod = t.module or (reg.category.module if reg is not None else None)
        cat = reg.category if reg is not None and not _entry_changed_game(t) else None
        mem = t.member
        if not t.module_name_snapshot and mod is not None:
            t.module_name_snapshot = (mod.display_name or "")[:120]
            update_fields.append("module_name_snapshot")
        if not t.module_name_hi_snapshot and mod is not None and mod.name_hi:
            t.module_name_hi_snapshot = mod.name_hi[:120]
            update_fields.append("module_name_hi_snapshot")
        if not t.category_name_snapshot and cat is not None:
            t.category_name_snapshot = (cat.display_name or "")[:120]
            update_fields.append("category_name_snapshot")
        if not t.village_snapshot and mem is not None and (mem.village_unit or mem.village_unit_hi):
            t.village_snapshot = (mem.village_unit or mem.village_unit_hi)[:120]
            update_fields.append("village_snapshot")
        if not t.village_hi_snapshot and mem is not None and mem.village_unit_hi:
            t.village_hi_snapshot = mem.village_unit_hi[:120]
            update_fields.append("village_hi_snapshot")
        if not t.participant_name_snapshot and mem is not None and mem.full_name:
            t.participant_name_snapshot = mem.full_name[:150]
            update_fields.append("participant_name_snapshot")
        if not t.participant_name_hi_snapshot and mem is not None and mem.full_name_hi:
            t.participant_name_hi_snapshot = mem.full_name_hi[:150]
            update_fields.append("participant_name_hi_snapshot")
        if mod is not None:
            live_fee = int(mod.entry_fee_amount or 0)
            if t.fee_amount_snapshot != live_fee and live_fee > 0:
                t.fee_amount_snapshot = live_fee
                update_fields.append("fee_amount_snapshot")
        if update_fields:
            t.save(update_fields=update_fields)


def approve_payment_receipt(
    receipt_id: uuid.UUID | str,
    *,
    actor: MemberProfile,
    review_note: str = "",
    verified_amount: int | None = None,
) -> dict[str, Any]:
    """Verify a PENDING receipt and mark strictly covered payable units VERIFIED privately."""
    parsed_id = _try_parse_uuid(receipt_id)
    if parsed_id is None:
        raise PaymentReceiptError("receipt_not_found", http_status=404)

    if verified_amount is not None:
        if isinstance(verified_amount, bool) or not isinstance(verified_amount, int):
            raise PaymentReceiptError("invalid_verified_amount", http_status=400)
        if verified_amount < 0:
            raise PaymentReceiptError("invalid_verified_amount", http_status=400)

    cleaned_note = (review_note or "").strip()[:300]
    now = timezone.now()
    now_iso = _now_iso()

    with transaction.atomic():
        receipt = (
            PaymentReceipt.objects.select_for_update(of=("self",))
            .select_related("festival")
            .prefetch_related(
                "targets__member",
                "targets__module",
                "targets__registration__category__module",
            )
            .filter(pk=parsed_id)
            .first()
        )
        if receipt is None:
            raise PaymentReceiptError("receipt_not_found", http_status=404)
        if receipt.status != PaymentReceipt.Status.PENDING:
            raise PaymentReceiptError("already_reviewed", http_status=409)

        targets = list(receipt.targets.all())
        expected_total_fee, _ = compute_expected_receipt_fee(receipt.festival, targets)
        resolved_verified_amount = (
            verified_amount if verified_amount is not None else expected_total_fee
        )

        _freeze_target_snapshots(targets)

        receipt.status = PaymentReceipt.Status.VERIFIED
        receipt.verified_amount = resolved_verified_amount
        receipt.reviewed_by = actor
        receipt.reviewed_at = now
        receipt.review_note = cleaned_note
        receipt.save(
            update_fields=[
                "status",
                "verified_amount",
                "reviewed_by",
                "reviewed_at",
                "review_note",
                "updated_at",
            ]
        )

        if _uses_entry_payment_tracking(receipt.festival):
            covered_units = _collect_payable_units_from_targets(receipt.festival, targets)
            for mid, mod, unit_reg_id in covered_units:
                fee_snapshot = int(mod.entry_fee_amount or 0)
                eps = (
                    EntryPaymentStatus.objects.select_for_update()
                    .filter(
                        festival=receipt.festival,
                        member_id=mid,
                        module=mod,
                        registration_id=unit_reg_id,
                    )
                    .first()
                )
                if eps is None:
                    EntryPaymentStatus.objects.create(
                        festival=receipt.festival,
                        member_id=mid,
                        module=mod,
                        registration_id=unit_reg_id,
                        status=EntryPaymentStatus.Status.VERIFIED,
                        fee_amount_snapshot=fee_snapshot,
                        verified_receipt=receipt,
                        updated_by=actor,
                        note=cleaned_note,
                        version=1,
                        field_updated_at={"status": now_iso, "note": now_iso},
                    )
                else:
                    stamps = dict(eps.field_updated_at or {})
                    stamps["status"] = now_iso
                    stamps["note"] = now_iso
                    eps.status = EntryPaymentStatus.Status.VERIFIED
                    eps.fee_amount_snapshot = fee_snapshot
                    eps.verified_receipt = receipt
                    eps.updated_by = actor
                    eps.note = cleaned_note
                    eps.version += 1
                    eps.field_updated_at = stamps
                    eps.save(
                        update_fields=[
                            "status",
                            "fee_amount_snapshot",
                            "verified_receipt",
                            "updated_by",
                            "note",
                            "version",
                            "field_updated_at",
                            "updated_at",
                        ]
                    )
        else:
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
                "verified_amount": resolved_verified_amount,
                "review_note": cleaned_note,
            },
        )
        return _load_receipt_for_staff(receipt.id)


def build_official_payment_receipt(
    receipt_id: uuid.UUID | str,
    *,
    actor: MemberProfile | None,
) -> dict[str, Any]:
    """Return the private Official Payment Receipt projection (zero phone or raw image URL)."""
    parsed_id = _try_parse_uuid(receipt_id)
    if parsed_id is None:
        raise PaymentReceiptError("receipt_not_found", http_status=404)

    receipt = (
        PaymentReceipt.objects.select_related("festival", "reviewed_by", "voided_by")
        .prefetch_related(
            "targets__member",
            "targets__module",
            "targets__registration__category__module",
        )
        .filter(pk=parsed_id)
        .first()
    )
    if receipt is None:
        raise PaymentReceiptError("receipt_not_found", http_status=404)
    if not can_view_payment_receipt(actor, receipt):
        raise PaymentReceiptError("forbidden", http_status=403)
    if receipt.status not in (PaymentReceipt.Status.VERIFIED, PaymentReceipt.Status.VOIDED):
        raise PaymentReceiptError("receipt_not_verified", http_status=409)

    festival = receipt.festival
    targets = list(receipt.targets.all())
    expected_total_fee, _ = compute_expected_receipt_fee(festival, targets, use_snapshot=True)

    items: list[dict[str, Any]] = []
    for t in targets:
        mem = t.member
        reg = t.registration
        mod = t.module or (reg.category.module if reg is not None else None)
        cat = reg.category if reg is not None and not _entry_changed_game(t) else None
        live_fee = int(mod.entry_fee_amount or 0) if mod is not None else 0
        items.append(
            {
                "participant_name": t.participant_name_snapshot
                or (mem.full_name if mem is not None else ""),
                "participant_name_hi": t.participant_name_hi_snapshot
                or (mem.full_name_hi if mem is not None else ""),
                "village_unit": t.village_snapshot
                or ((mem.village_unit or mem.village_unit_hi) if mem is not None else ""),
                "village_unit_hi": t.village_hi_snapshot
                or (mem.village_unit_hi if mem is not None else ""),
                "module_name": t.module_name_snapshot
                or (mod.display_name if mod is not None else ""),
                "module_name_hi": t.module_name_hi_snapshot
                or (mod.name_hi if mod is not None else ""),
                "category_name": t.category_name_snapshot
                or (cat.display_name if cat is not None else ""),
                "fee_amount": (
                    int(t.fee_amount_snapshot) if int(t.fee_amount_snapshot or 0) > 0 else live_fee
                ),
            }
        )

    return {
        "id": str(receipt.id),
        "reference_code": receipt.reference_code,
        "status": receipt.status,
        "festival": {
            "slug": festival.slug,
            "title": festival.title,
            "title_hi": festival.title_hi or "",
            "start_date": festival.start_date,
            "end_date": festival.end_date,
            "venue": festival.venue or "",
            "venue_hi": festival.venue_hi or "",
        },
        "verified_amount": (
            receipt.verified_amount if receipt.verified_amount is not None else expected_total_fee
        ),
        "expected_total_fee": expected_total_fee,
        "transaction_note": receipt.transaction_note or "",
        "verified_by_name": receipt.reviewed_by.full_name if receipt.reviewed_by else "",
        "verified_at": receipt.reviewed_at,
        "voided_by_name": receipt.voided_by.full_name if receipt.voided_by else "",
        "voided_at": receipt.voided_at,
        "void_reason": receipt.void_reason or "",
        "items": items,
    }


def reject_payment_receipt(
    receipt_id: uuid.UUID | str,
    *,
    actor: MemberProfile,
    review_note: str = "",
) -> dict[str, Any]:
    """Reject a PENDING receipt without downgrading already-VERIFIED payable units."""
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
            .prefetch_related("targets__module", "targets__registration__category__module")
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
        if _uses_entry_payment_tracking(receipt.festival):
            covered_units = _collect_payable_units_from_targets(receipt.festival, targets)
            for mid, mod, unit_reg_id in covered_units:
                eps = (
                    EntryPaymentStatus.objects.select_for_update()
                    .filter(
                        festival=receipt.festival,
                        member_id=mid,
                        module=mod,
                        registration_id=unit_reg_id,
                    )
                    .first()
                )
                if eps is not None and eps.status == EntryPaymentStatus.Status.VERIFIED:
                    continue
                other_pending_q = PaymentReceiptTarget.objects.filter(
                    receipt__festival=receipt.festival,
                    receipt__status=PaymentReceipt.Status.PENDING,
                    member_id=mid,
                ).exclude(receipt_id=receipt.id)
                if unit_reg_id is not None:
                    has_other_pending = other_pending_q.filter(
                        Q(module_id=mod.id) | Q(module__isnull=True),
                        registration_id=unit_reg_id,
                    ).exists()
                else:
                    has_other_pending = other_pending_q.filter(
                        Q(module_id=mod.id)
                        | Q(module__isnull=True, registration__category__module_id=mod.id)
                    ).exists()
                next_status = (
                    EntryPaymentStatus.Status.PENDING
                    if has_other_pending
                    else EntryPaymentStatus.Status.REJECTED
                )
                next_note = "" if next_status == EntryPaymentStatus.Status.PENDING else cleaned_note
                fee_snapshot = int(mod.entry_fee_amount or 0)
                if eps is None:
                    EntryPaymentStatus.objects.create(
                        festival=receipt.festival,
                        member_id=mid,
                        module=mod,
                        registration_id=unit_reg_id,
                        status=next_status,
                        fee_amount_snapshot=fee_snapshot,
                        updated_by=actor,
                        note=next_note,
                        version=1,
                        field_updated_at={"status": now_iso, "note": now_iso},
                    )
                else:
                    stamps = dict(eps.field_updated_at or {})
                    stamps["status"] = now_iso
                    stamps["note"] = now_iso
                    eps.status = next_status
                    eps.fee_amount_snapshot = fee_snapshot
                    eps.updated_by = actor
                    eps.note = next_note
                    eps.version += 1
                    eps.field_updated_at = stamps
                    eps.save(
                        update_fields=[
                            "status",
                            "fee_amount_snapshot",
                            "updated_by",
                            "note",
                            "version",
                            "field_updated_at",
                            "updated_at",
                        ]
                    )
        else:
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


def _allocate_proportional_amount(
    amount: int, weights: dict[uuid.UUID, int]
) -> dict[uuid.UUID, int]:
    """Allocate integer ``amount`` across module weights via largest-remainder rounding."""
    if not weights:
        return {}
    total_weight = sum(weights.values())
    if total_weight <= 0:
        return {mid: 0 for mid in weights}
    if amount == total_weight:
        return dict(weights)

    base: dict[uuid.UUID, int] = {}
    remainders: list[tuple[int, str, uuid.UUID]] = []
    allocated_sum = 0
    for mid, w in weights.items():
        numer = amount * w
        share, rem = divmod(numer, total_weight)
        base[mid] = share
        allocated_sum += share
        remainders.append((rem, str(mid), mid))

    leftover = amount - allocated_sum
    remainders.sort(key=lambda item: (-item[0], item[1]))
    for i in range(leftover):
        _, _, mid = remainders[i % len(remainders)]
        base[mid] += 1
    return base


def _receipt_module_snapshot_weights(
    festival: Festival,
    targets: list[PaymentReceiptTarget],
) -> dict[uuid.UUID, int]:
    """Deduplicated payable-unit fee weights per ActivityModule for a verified receipt."""
    seen_units: set[tuple[Any, uuid.UUID, uuid.UUID | None]] = set()
    weights: dict[uuid.UUID, int] = {}
    for t in targets:
        reg = t.registration
        mod = t.module or (reg.category.module if reg is not None else None)
        if mod is None:
            continue
        snap_fee = int(t.fee_amount_snapshot or 0)
        fee = snap_fee if snap_fee > 0 else int(mod.entry_fee_amount or 0)
        if fee <= 0:
            continue
        basis = effective_fee_billing_basis(festival, mod)
        reg_id = reg.id if reg is not None else None
        subject_key: Any = t.member_id if t.member_id is not None else ("anon", reg_id or t.id)
        if is_team_fee(basis, reg):
            subject_key = ("team", reg_id)  # One fee for the whole team entry.
        unit_key = (
            subject_key,
            mod.id,
            reg_id if basis in ENTRY_UNIT_BASES else None,
        )
        if unit_key in seen_units:
            continue
        seen_units.add(unit_key)
        weights[mod.id] = weights.get(mod.id, 0) + fee
    return weights


def void_payment_receipt(
    receipt_id: uuid.UUID | str,
    *,
    actor: MemberProfile | None,
    void_reason: str,
) -> dict[str, Any]:
    """Atomically revoke a VERIFIED receipt (Organizer/Admin only) and recalculate statuses."""
    parsed_id = _try_parse_uuid(receipt_id)
    if parsed_id is None:
        raise PaymentReceiptError("receipt_not_found", http_status=404)

    cleaned_reason = (void_reason or "").strip()
    now = timezone.now()
    now_iso = _now_iso()

    with transaction.atomic():
        receipt = (
            PaymentReceipt.objects.select_for_update(of=("self",))
            .select_related("festival")
            .prefetch_related(
                "targets__member",
                "targets__module",
                "targets__registration__category__module",
            )
            .filter(pk=parsed_id)
            .first()
        )
        if receipt is None:
            raise PaymentReceiptError("receipt_not_found", http_status=404)
        if not can_manage_festival(actor, receipt.festival_id):
            raise PaymentReceiptError("forbidden", http_status=403)
        if receipt.status != PaymentReceipt.Status.VERIFIED:
            raise PaymentReceiptError("receipt_not_verified", http_status=409)
        if not (3 <= len(cleaned_reason) <= 300):
            raise PaymentReceiptError("invalid_void_reason", http_status=400)

        receipt.status = PaymentReceipt.Status.VOIDED
        receipt.voided_by = actor
        receipt.voided_at = now
        receipt.void_reason = cleaned_reason
        receipt.save(
            update_fields=[
                "status",
                "voided_by",
                "voided_at",
                "void_reason",
                "updated_at",
            ]
        )

        targets = list(receipt.targets.all())
        recalculated_count = 0

        if _uses_entry_payment_tracking(receipt.festival):
            covered_units = _collect_payable_units_from_targets(receipt.festival, targets)
            units_by_key: dict[tuple[uuid.UUID, uuid.UUID, uuid.UUID | None], ActivityModule] = {
                (mid, mod.id, reg_id): mod for mid, mod, reg_id in covered_units
            }
            linked_eps = list(
                EntryPaymentStatus.objects.select_for_update()
                .select_related("module")
                .filter(festival=receipt.festival, verified_receipt=receipt)
            )
            for row in linked_eps:
                units_by_key.setdefault(
                    (row.member_id, row.module_id, row.registration_id), row.module
                )

            for mid, mod_id, unit_reg_id in sorted(
                units_by_key.keys(), key=lambda x: (str(x[0]), str(x[1]), str(x[2] or ""))
            ):
                eps = (
                    EntryPaymentStatus.objects.select_for_update()
                    .filter(
                        festival=receipt.festival,
                        member_id=mid,
                        module_id=mod_id,
                        registration_id=unit_reg_id,
                    )
                    .first()
                )
                if eps is None:
                    continue
                if (
                    eps.verified_receipt_id != receipt.id
                    and eps.status != EntryPaymentStatus.Status.VERIFIED
                ):
                    continue

                other_q = PaymentReceiptTarget.objects.filter(
                    receipt__festival=receipt.festival,
                    member_id=mid,
                ).exclude(receipt_id=receipt.id)
                if unit_reg_id is not None:
                    unit_filter = Q(registration_id=unit_reg_id) & (
                        Q(module_id=mod_id) | Q(module__isnull=True)
                    )
                else:
                    unit_filter = Q(module_id=mod_id) | Q(
                        module__isnull=True,
                        registration__category__module_id=mod_id,
                    )

                other_verified = (
                    other_q.filter(receipt__status=PaymentReceipt.Status.VERIFIED)
                    .filter(unit_filter)
                    .select_related("receipt")
                    .order_by("-receipt__reviewed_at", "-receipt__created_at", "-receipt__id")
                    .first()
                )
                stamps = dict(eps.field_updated_at or {})
                if other_verified is not None:
                    eps.status = EntryPaymentStatus.Status.VERIFIED
                    eps.verified_receipt = other_verified.receipt
                    stamps["status"] = now_iso
                    update_fields = [
                        "status",
                        "verified_receipt",
                        "updated_by",
                        "version",
                        "field_updated_at",
                        "updated_at",
                    ]
                else:
                    has_other_pending = (
                        other_q.filter(receipt__status=PaymentReceipt.Status.PENDING)
                        .filter(unit_filter)
                        .exists()
                    )
                    eps.status = (
                        EntryPaymentStatus.Status.PENDING
                        if has_other_pending
                        else EntryPaymentStatus.Status.UNVERIFIED
                    )
                    eps.verified_receipt = None
                    eps.note = ""
                    stamps["status"] = now_iso
                    stamps["note"] = now_iso
                    update_fields = [
                        "status",
                        "verified_receipt",
                        "note",
                        "updated_by",
                        "version",
                        "field_updated_at",
                        "updated_at",
                    ]
                eps.updated_by = actor
                eps.version += 1
                eps.field_updated_at = stamps
                eps.save(update_fields=update_fields)
                recalculated_count += 1
        else:
            covered_member_ids = {t.member_id for t in targets if t.member_id is not None}
            linked_ps = list(
                ParticipantPaymentStatus.objects.select_for_update().filter(
                    festival=receipt.festival, verified_receipt=receipt
                )
            )
            covered_member_ids.update(row.member_id for row in linked_ps)
            for mid in sorted(covered_member_ids, key=str):
                ps = (
                    ParticipantPaymentStatus.objects.select_for_update()
                    .filter(festival=receipt.festival, member_id=mid)
                    .first()
                )
                if ps is None:
                    continue
                if (
                    ps.verified_receipt_id != receipt.id
                    and ps.status != ParticipantPaymentStatus.Status.VERIFIED
                ):
                    continue
                other_q = PaymentReceiptTarget.objects.filter(
                    receipt__festival=receipt.festival,
                    member_id=mid,
                ).exclude(receipt_id=receipt.id)
                other_verified = (
                    other_q.filter(receipt__status=PaymentReceipt.Status.VERIFIED)
                    .select_related("receipt")
                    .order_by("-receipt__reviewed_at", "-receipt__created_at", "-receipt__id")
                    .first()
                )
                stamps = dict(ps.field_updated_at or {})
                if other_verified is not None:
                    ps.status = ParticipantPaymentStatus.Status.VERIFIED
                    ps.verified_receipt = other_verified.receipt
                    stamps["status"] = now_iso
                    update_fields = [
                        "status",
                        "verified_receipt",
                        "updated_by",
                        "version",
                        "field_updated_at",
                        "updated_at",
                    ]
                else:
                    has_other_pending = other_q.filter(
                        receipt__status=PaymentReceipt.Status.PENDING
                    ).exists()
                    ps.status = (
                        ParticipantPaymentStatus.Status.PENDING
                        if has_other_pending
                        else ParticipantPaymentStatus.Status.UNVERIFIED
                    )
                    ps.verified_receipt = None
                    ps.note = ""
                    stamps["status"] = now_iso
                    stamps["note"] = now_iso
                    update_fields = [
                        "status",
                        "verified_receipt",
                        "note",
                        "updated_by",
                        "version",
                        "field_updated_at",
                        "updated_at",
                    ]
                ps.updated_by = actor
                ps.version += 1
                ps.field_updated_at = stamps
                ps.save(update_fields=update_fields)
                recalculated_count += 1

        record(
            actor,
            "event.payment_receipt.voided",
            "payment_receipt",
            receipt.id,
            receipt.reference_code,
            {
                "reference_code": receipt.reference_code,
                "festival_id": str(receipt.festival_id),
                "verified_amount": receipt.verified_amount,
                "covered_count": len(targets),
                "recalculated_units_count": recalculated_count,
                "void_reason": cleaned_reason,
            },
        )
        return _load_receipt_for_staff(receipt.id)


def build_payment_reconciliation(
    festival: Festival,
    *,
    status_filter: str = "ALL",
    module_id: uuid.UUID | str | None = None,
    q: str = "",
) -> dict[str, Any]:
    """Batched Organizer/Admin payment reconciliation summary, breakdowns, and receipt ledger."""
    normalized_status = (status_filter or "ALL").strip().upper()
    if normalized_status not in VALID_RECEIPT_FILTERS:
        normalized_status = "ALL"

    parsed_module_id = _try_parse_uuid(module_id) if module_id else None
    needle = (q or "").strip().casefold()

    paid_modules = list(
        ActivityModule.objects.filter(festival=festival, entry_fee_amount__gt=0).order_by(
            "display_order", "name"
        )
    )
    active_regs = list(
        EventRegistration.objects.filter(
            category__module__festival=festival,
            category__module__entry_fee_amount__gt=0,
            status__in=ACTIVE_STATUSES,
        )
        .select_related("category__module", "member", "team")
        .prefetch_related("team__members__member")
    )
    entry_statuses = list(EntryPaymentStatus.objects.filter(festival=festival))
    by_member_module, by_member_reg = index_entry_payment_statuses(entry_statuses)

    # Deduplicate payable units across all active paid registrations.
    units_map: dict[
        tuple[tuple[str, uuid.UUID], uuid.UUID, uuid.UUID | None],
        tuple[ActivityModule, tuple[str, uuid.UUID], uuid.UUID | None],
    ] = {}
    for reg in active_regs:
        mod = reg.category.module
        basis = effective_fee_billing_basis(festival, mod)
        unit_reg_id = reg.id if basis in ENTRY_UNIT_BASES else None
        subjects: list[tuple[str, uuid.UUID]] = []
        if reg.member_id is not None:
            subjects.append(("member", reg.member_id))
        elif reg.team_id is not None and is_team_fee(basis, reg):
            # Spec 031: one unit per team, owed by its payer.
            payer = team_payer_id(reg)
            subjects.append(("member", payer) if payer is not None else ("team", reg.team_id))
        elif reg.team_id is not None:
            places = list(reg.team.members.all())
            if places:
                for tm in places:
                    if tm.member_id is not None:
                        subjects.append(("member", tm.member_id))
                    else:
                        subjects.append(("guest", tm.id))
            else:
                subjects.append(("team", reg.team_id))
        for subj in subjects:
            unit_key = (subj, mod.id, unit_reg_id)
            units_map.setdefault(unit_key, (mod, subj, unit_reg_id))

    activity_stats: dict[uuid.UUID, dict[str, Any]] = {
        m.id: {
            "module_id": str(m.id),
            "module_name": m.display_name,
            "module_name_hi": m.name_hi or "",
            "entry_fee_amount": int(m.entry_fee_amount or 0),
            "paid_units": 0,
            "pending_units": 0,
            "unpaid_units": 0,
            "expected_total": 0,
            "verified_total": 0,
        }
        for m in paid_modules
    }

    total_expected_fee = 0
    paid_units_count = 0
    pending_units_count = 0
    unpaid_units_count = 0
    marked_by_hand = 0  # Spec 032: cash and other money noted without a photo.
    for mod, subj, unit_reg_id in units_map.values():
        fee = int(mod.entry_fee_amount or 0)
        eps = None
        if subj[0] == "member":
            eps = (
                by_member_reg.get((subj[1], unit_reg_id))
                if unit_reg_id is not None
                else by_member_module.get((subj[1], mod.id))
            )
        row = activity_stats[mod.id]
        row["expected_total"] += fee
        total_expected_fee += fee
        if eps is not None and eps.status == EntryPaymentStatus.Status.VERIFIED:
            row["paid_units"] += 1
            paid_units_count += 1
            if eps.verified_receipt_id is None:
                marked_by_hand += int(eps.fee_amount_snapshot or 0) or fee
        elif eps is not None and eps.status == EntryPaymentStatus.Status.PENDING:
            row["pending_units"] += 1
            pending_units_count += 1
        else:
            row["unpaid_units"] += 1
            unpaid_units_count += 1

    all_receipts = list(
        PaymentReceipt.objects.filter(festival=festival)
        .select_related("festival", "uploaded_by_member", "reviewed_by", "voided_by")
        .prefetch_related(
            "targets__member",
            "targets__module",
            "targets__registration__category__module",
        )
        .order_by("-created_at")
    )

    verified_receipts_count = 0
    pending_receipts_count = 0
    rejected_receipts_count = 0
    voided_receipts_count = 0
    total_verified_amount = 0
    verifier_stats: dict[uuid.UUID | None, dict[str, Any]] = {}

    for r in all_receipts:
        if r.status == PaymentReceipt.Status.VERIFIED:
            verified_receipts_count += 1
            targets = list(r.targets.all())
            expected_rcpt_fee, _ = compute_expected_receipt_fee(
                festival, targets, use_snapshot=True
            )
            amt = (
                int(r.verified_amount) if r.verified_amount is not None else int(expected_rcpt_fee)
            )
            total_verified_amount += amt

            vid = r.reviewed_by_id
            if vid not in verifier_stats:
                verifier_stats[vid] = {
                    "verifier_id": str(vid) if vid is not None else None,
                    "verifier_name": r.reviewed_by.full_name if r.reviewed_by else "",
                    "receipts_count": 0,
                    "total_verified_amount": 0,
                }
            verifier_stats[vid]["receipts_count"] += 1
            verifier_stats[vid]["total_verified_amount"] += amt

            weights = _receipt_module_snapshot_weights(festival, targets)
            allocated = _allocate_proportional_amount(amt, weights)
            for mid, mod_amt in allocated.items():
                if mid in activity_stats:
                    activity_stats[mid]["verified_total"] += mod_amt
        elif r.status == PaymentReceipt.Status.PENDING:
            pending_receipts_count += 1
        elif r.status == PaymentReceipt.Status.REJECTED:
            rejected_receipts_count += 1
        elif r.status == PaymentReceipt.Status.VOIDED:
            voided_receipts_count += 1

    filtered_receipts: list[PaymentReceipt] = []
    for r in all_receipts:
        if normalized_status != "ALL" and r.status != normalized_status:
            continue
        targets = list(r.targets.all())
        if parsed_module_id is not None:
            has_module = False
            for t in targets:
                mod_id = t.module_id or (
                    t.registration.category.module_id if t.registration is not None else None
                )
                if mod_id == parsed_module_id:
                    has_module = True
                    break
            if not has_module:
                continue
        if needle:
            haystacks = [
                r.reference_code,
                r.submitter_name,
                r.transaction_note,
            ]
            for t in targets:
                haystacks.extend(
                    [
                        t.participant_name_snapshot,
                        t.participant_name_hi_snapshot,
                        t.village_snapshot,
                        t.village_hi_snapshot,
                    ]
                )
                if t.member is not None:
                    haystacks.extend(
                        [
                            t.member.full_name,
                            t.member.full_name_hi,
                            t.member.village_unit,
                            t.member.village_unit_hi,
                        ]
                    )
            if not any(needle in (h or "").casefold() for h in haystacks):
                continue
        filtered_receipts.append(r)

    member_ids = {
        t.member_id for r in filtered_receipts for t in r.targets.all() if t.member_id is not None
    }
    activities_map = _member_activities_map(festival, member_ids)

    by_verifier = sorted(
        verifier_stats.values(),
        key=lambda item: (-item["total_verified_amount"], item["verifier_name"]),
    )

    return {
        "summary": {
            "total_verified_amount": total_verified_amount,
            "total_expected_fee": total_expected_fee,
            "balance_remaining": max(
                0, total_expected_fee - total_verified_amount - marked_by_hand
            ),
            "verified_receipts_count": verified_receipts_count,
            "pending_receipts_count": pending_receipts_count,
            "rejected_receipts_count": rejected_receipts_count,
            "voided_receipts_count": voided_receipts_count,
            "paid_units_count": paid_units_count,
            "pending_units_count": pending_units_count,
            "unpaid_units_count": unpaid_units_count,
        },
        "by_activity": [activity_stats[m.id] for m in paid_modules],
        "by_verifier": by_verifier,
        "receipts": [_serialize_receipt_staff_item(r, activities_map) for r in filtered_receipts],
    }


def build_fee_verification_register(
    festival: Festival,
    *,
    group_by: str = "player",
    module_id: uuid.UUID | str | None = None,
) -> dict[str, Any]:
    """Batched staff-only offline entry-desk Fee Verification Register (zero N+1)."""
    normalized_group_by = (group_by or "player").strip().lower()
    if normalized_group_by not in VALID_REGISTER_GROUP_BY:
        raise PaymentReceiptError("invalid_group_by", http_status=400)

    parsed_module_id: uuid.UUID | None = None
    if module_id not in (None, ""):
        parsed_module_id = _try_parse_uuid(module_id)
        if parsed_module_id is None:
            raise PaymentReceiptError("invalid_module_id", http_status=400)

    regs_qs = (
        EventRegistration.objects.filter(
            category__module__festival=festival,
            status__in=ACTIVE_STATUSES,
        )
        .select_related("category", "category__module", "member", "team")
        .prefetch_related("team__members__member")
        .order_by(
            "category__module__display_order",
            "category__module__name",
            "category__created_at",
            "category__name",
            "created_at",
            "id",
        )
    )
    if parsed_module_id is not None:
        regs_qs = regs_qs.filter(category__module_id=parsed_module_id)
    active_regs = list(regs_qs)
    reg_payers = {r.id: team_payer_id(r) for r in active_regs}

    entry_status_rows = list(
        EntryPaymentStatus.objects.filter(festival=festival).select_related("verified_receipt")
    )
    by_member_module, by_member_reg = index_entry_payment_statuses(entry_status_rows)
    has_fees = festival_has_configured_fees(festival)
    legacy_fallback = (not has_fees) and (not entry_status_rows)
    legacy_by_member_id: dict[uuid.UUID, ParticipantPaymentStatus] = {}
    if legacy_fallback:
        for ps in ParticipantPaymentStatus.objects.filter(festival=festival).select_related(
            "verified_receipt"
        ):
            legacy_by_member_id[ps.member_id] = ps

    # Active VERIFIED receipt codes only; VOIDED / REJECTED / PENDING are strictly excluded.
    verified_code_by_unit: dict[tuple[uuid.UUID, uuid.UUID, uuid.UUID | None], str] = {}
    verified_targets = (
        PaymentReceiptTarget.objects.filter(
            receipt__festival=festival,
            receipt__status=PaymentReceipt.Status.VERIFIED,
            member_id__isnull=False,
        )
        .select_related("receipt", "module", "registration__category__module")
        .order_by("receipt__reviewed_at", "receipt__created_at", "receipt__id")
    )
    for t in verified_targets:
        if t.member_id is None:
            continue
        mod = t.module or (t.registration.category.module if t.registration is not None else None)
        if mod is None:
            continue
        basis = effective_fee_billing_basis(festival, mod)
        unit_reg_id = t.registration_id if basis in ENTRY_UNIT_BASES else None
        if basis in ENTRY_UNIT_BASES and unit_reg_id is None:
            continue
        verified_code_by_unit[(t.member_id, mod.id, unit_reg_id)] = t.receipt.reference_code

    # Group active registrations per member and per activity module.
    members_by_id: dict[uuid.UUID, MemberProfile] = {}
    member_module_regs: dict[uuid.UUID, dict[uuid.UUID, list[EventRegistration]]] = {}
    module_by_id: dict[uuid.UUID, ActivityModule] = {}
    module_order: dict[uuid.UUID, tuple[int, str]] = {}
    seen_member_reg: set[tuple[uuid.UUID, uuid.UUID]] = set()

    for reg in active_regs:
        mod = reg.category.module
        module_by_id.setdefault(mod.id, mod)
        module_order.setdefault(mod.id, (int(mod.display_order or 0), (mod.display_name or "")))
        participants: list[MemberProfile] = []
        if reg.member is not None:
            participants.append(reg.member)
        elif reg.team is not None:
            team_fee = int(mod.entry_fee_amount or 0) > 0 and is_team_fee(
                effective_fee_billing_basis(festival, mod), reg
            )
            payer = team_payer_id(reg) if team_fee else None
            for tm in reg.team.members.all():
                if tm.member is not None and (not team_fee or tm.member_id == payer):
                    participants.append(tm.member)  # A team fee: one line, the payer's.
        for mem in participants:
            pair = (mem.id, reg.id)
            if pair in seen_member_reg:
                continue
            seen_member_reg.add(pair)
            members_by_id.setdefault(mem.id, mem)
            member_module_regs.setdefault(mem.id, {}).setdefault(mod.id, []).append(reg)

    rows: list[dict[str, Any]] = []
    fully_paid_count = 0
    partial_or_unpaid_count = 0
    free_only_count = 0

    for mem_id, mod_map in member_module_regs.items():
        mem = members_by_id[mem_id]
        sorted_mod_ids = sorted(
            mod_map.keys(),
            key=lambda mid: (module_order[mid][0], module_order[mid][1].casefold(), str(mid)),
        )
        games: list[dict[str, Any]] = []
        total_due = 0
        total_verified = 0
        has_paid_game = False

        for mid in sorted_mod_ids:
            mod = module_by_id[mid]
            regs_for_mod = mod_map[mid]
            cat_names: list[str] = []
            seen_cats: set[str] = set()
            for r in regs_for_mod:
                cname = r.category.display_name
                if cname and cname not in seen_cats:
                    seen_cats.add(cname)
                    cat_names.append(cname)

            fee = int(mod.entry_fee_amount or 0)
            if fee <= 0:
                games.append(
                    {
                        "module_id": str(mod.id),
                        "module_name": mod.display_name,
                        "module_name_hi": mod.name_hi or "",
                        "category_names": cat_names,
                        "entry_fee_amount": 0,
                        "payment_status": DISPLAY_STATUS_FREE,
                        "fee_due": 0,
                        "receipt_code": "",
                    }
                )
                continue

            has_paid_game = True
            basis = effective_fee_billing_basis(festival, mod)
            if basis in ENTRY_UNIT_BASES:
                unit_statuses: list[str] = []
                unit_codes: list[str] = []
                game_due = 0
                game_verified = 0
                for r in regs_for_mod:
                    p_status, due, _note = resolve_entry_payment_display(
                        festival,
                        mod,
                        mem.id,
                        r.id,
                        by_member_module=by_member_module,
                        by_member_reg=by_member_reg,
                        legacy_fallback=legacy_fallback,
                        legacy_by_member_id=legacy_by_member_id,
                        team_payer=reg_payers.get(r.id),
                    )
                    unit_statuses.append(p_status)
                    if p_status == EntryPaymentStatus.Status.VERIFIED:
                        game_verified += fee
                        eps = by_member_reg.get((mem.id, r.id))
                        code = ""
                        if (
                            eps is not None
                            and eps.verified_receipt is not None
                            and eps.verified_receipt.status == PaymentReceipt.Status.VERIFIED
                        ):
                            code = eps.verified_receipt.reference_code
                        else:
                            code = verified_code_by_unit.get((mem.id, mod.id, r.id), "")
                        if code:
                            unit_codes.append(code)
                    else:
                        game_due += due

                if unit_statuses and all(
                    s == EntryPaymentStatus.Status.VERIFIED for s in unit_statuses
                ):
                    game_status = EntryPaymentStatus.Status.VERIFIED
                    receipt_code = ", ".join(dict.fromkeys(unit_codes))
                elif EntryPaymentStatus.Status.PENDING in unit_statuses:
                    game_status = EntryPaymentStatus.Status.PENDING
                    receipt_code = ""
                elif EntryPaymentStatus.Status.REJECTED in unit_statuses:
                    game_status = EntryPaymentStatus.Status.REJECTED
                    receipt_code = ""
                else:
                    game_status = EntryPaymentStatus.Status.UNVERIFIED
                    receipt_code = ""
            else:
                p_status, game_due, _note = resolve_entry_payment_display(
                    festival,
                    mod,
                    mem.id,
                    regs_for_mod[0].id,
                    by_member_module=by_member_module,
                    by_member_reg=by_member_reg,
                    legacy_fallback=legacy_fallback,
                    legacy_by_member_id=legacy_by_member_id,
                )
                game_status = p_status
                if game_status == EntryPaymentStatus.Status.VERIFIED:
                    game_verified = fee
                    game_due = 0
                    eps = by_member_module.get((mem.id, mod.id))
                    if (
                        eps is not None
                        and eps.verified_receipt is not None
                        and eps.verified_receipt.status == PaymentReceipt.Status.VERIFIED
                    ):
                        receipt_code = eps.verified_receipt.reference_code
                    else:
                        receipt_code = verified_code_by_unit.get((mem.id, mod.id, None), "")
                else:
                    game_verified = 0
                    receipt_code = ""

            total_due += game_due
            total_verified += game_verified
            games.append(
                {
                    "module_id": str(mod.id),
                    "module_name": mod.display_name,
                    "module_name_hi": mod.name_hi or "",
                    "category_names": cat_names,
                    "entry_fee_amount": fee,
                    "payment_status": game_status,
                    "fee_due": game_due,
                    "receipt_code": receipt_code,
                }
            )

        if not has_paid_game:
            free_only_count += 1
        elif total_due == 0:
            fully_paid_count += 1
        else:
            partial_or_unpaid_count += 1

        rows.append(
            {
                "member_id": str(mem.id),
                "team_member_id": "",
                "display_name": mem.full_name or "",
                "display_name_hi": mem.full_name_hi or "",
                "father_or_spouse_name": mem.father_or_spouse_name or "",
                "village_unit": mem.village_unit or "",
                "village_unit_hi": mem.village_unit_hi or "",
                "phone": mem.phone or "",
                "games": games,
                "total_due": total_due,
                "total_verified": total_verified,
            }
        )

    # Spec 032 (FR-030): players known only by name owe the fee too.
    for reg in active_regs:
        if reg.team is None:
            continue
        mod = reg.category.module
        fee = int(mod.entry_fee_amount or 0)
        by_team = fee > 0 and is_team_fee(effective_fee_billing_basis(festival, mod), reg)
        if by_team and reg_payers[reg.id] is not None:
            continue
        named = [tm for tm in reg.team.members.all() if tm.member_id is None]
        for tm in named[:1] if by_team else named:
            if fee:
                partial_or_unpaid_count += 1
            else:
                free_only_count += 1
            rows.append(
                {
                    "member_id": "",
                    "team_member_id": str(tm.id),
                    "display_name": tm.guest_name,
                    "display_name_hi": "",
                    "father_or_spouse_name": "",
                    "village_unit": "",
                    "village_unit_hi": "",
                    "phone": "",
                    "games": [
                        {
                            "module_id": str(mod.id),
                            "module_name": mod.display_name,
                            "module_name_hi": mod.name_hi or "",
                            "category_names": [reg.category.display_name],
                            "entry_fee_amount": fee,
                            "payment_status": EntryPaymentStatus.Status.UNVERIFIED
                            if fee
                            else DISPLAY_STATUS_FREE,
                            "fee_due": fee,
                            "receipt_code": "",
                        }
                    ],
                    "total_due": fee,
                    "total_verified": 0,
                }
            )

    if normalized_group_by == "village":
        rows.sort(
            key=lambda r: (
                0 if (r["village_unit"] or r["village_unit_hi"]) else 1,
                (r["village_unit"] or r["village_unit_hi"]).casefold(),
                (r["display_name"] or r["display_name_hi"]).casefold(),
                r["member_id"],
            )
        )
    elif normalized_group_by == "activity":
        rows.sort(
            key=lambda r: (
                (r["games"][0]["module_name"] if r["games"] else "").casefold(),
                (r["display_name"] or r["display_name_hi"]).casefold(),
                r["member_id"],
            )
        )
    else:
        rows.sort(
            key=lambda r: (
                (r["display_name"] or r["display_name_hi"]).casefold(),
                r["member_id"],
            )
        )

    return {
        "festival": {
            "slug": festival.slug,
            "title": festival.title,
            "title_hi": festival.title_hi or "",
            "start_date": festival.start_date,
            "end_date": festival.end_date,
            "venue": festival.venue or "",
            "venue_hi": festival.venue_hi or "",
        },
        "generated_at": _now_iso(),
        "summary": {
            "total_participants": len(rows),
            "fully_paid_count": fully_paid_count,
            "partial_or_unpaid_count": partial_or_unpaid_count,
            "free_only_count": free_only_count,
        },
        "rows": rows,
    }


def set_entry_payment_status_direct(
    festival: Festival,
    member: MemberProfile,
    module: ActivityModule,
    registration: EventRegistration | None = None,
    *,
    status_value: str | None = None,
    note: str | None = None,
    actor: MemberProfile | None = None,
) -> EntryPaymentStatus:
    """Entry-scoped direct upsert helper for Site Admin edits (strictly private, versioned)."""
    if status_value is not None and status_value not in EntryPaymentStatus.Status.values:
        raise PaymentReceiptError("invalid_payment_status", http_status=400)

    basis = effective_fee_billing_basis(festival, module)
    unit_reg = registration if basis in ENTRY_UNIT_BASES else None
    if basis in ENTRY_UNIT_BASES and unit_reg is None:
        raise PaymentReceiptError("registration_required_for_per_entry", http_status=400)
    if is_team_fee(basis, unit_reg):
        # Spec 031: the team's payment lives on its payer's row, whoever's line staff edit.
        payer_id = payer_for_entry(unit_reg.id)
        if payer_id is not None and payer_id != member.id:
            member = MemberProfile.objects.get(pk=payer_id)

    fee_snapshot = int(module.entry_fee_amount or 0)
    now_iso = _now_iso()
    with transaction.atomic():
        eps = (
            EntryPaymentStatus.objects.select_for_update()
            .filter(
                festival=festival,
                member=member,
                module=module,
                registration=unit_reg,
            )
            .first()
        )
        if eps is None:
            initial_status = status_value or EntryPaymentStatus.Status.UNVERIFIED
            initial_note = (note or "").strip()[:300]
            return EntryPaymentStatus.objects.create(
                festival=festival,
                member=member,
                module=module,
                registration=unit_reg,
                status=initial_status,
                fee_amount_snapshot=fee_snapshot,
                updated_by=actor,
                note=initial_note,
                version=1,
                field_updated_at={"status": now_iso, "note": now_iso},
            )

        stamps = dict(eps.field_updated_at or {})
        update_fields: list[str] = []
        if status_value is not None and eps.status != status_value:
            eps.status = status_value
            eps.clear_paid_mark()
            stamps["status"] = now_iso
            update_fields += ["status", "paid_by", "paper_receipt_number", "paid_at"]
        if note is not None:
            cleaned_note = note.strip()[:300]
            if eps.note != cleaned_note:
                eps.note = cleaned_note
                stamps["note"] = now_iso
                update_fields.append("note")
        if update_fields:
            eps.fee_amount_snapshot = fee_snapshot
            eps.updated_by = actor
            eps.version += 1
            eps.field_updated_at = stamps
            eps.save(
                update_fields=[
                    *update_fields,
                    "fee_amount_snapshot",
                    "updated_by",
                    "version",
                    "field_updated_at",
                    "updated_at",
                ]
            )
        return eps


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
