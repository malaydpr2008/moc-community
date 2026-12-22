"""Spec 027: 'It's Me' player identity claims and personal sheet status strip."""

from __future__ import annotations

import secrets
import uuid
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone

from accounts.models import MemberProfile, community_today
from accounts.services.guests import CLAIM_ALPHABET, merge_guest_into_profile
from core.history import record
from events.models import (
    ActivityModule,
    Draw,
    EntryPaymentStatus,
    EventCategory,
    EventRegistration,
    Festival,
    IdentityClaimRequest,
    ParticipantPaymentStatus,
    PaymentReceipt,
    PerformanceEntry,
    RegistrationEditSuggestion,
)
from events.services.intake import ACTIVE_STATUSES
from events.services.participant_sheet import project_custom_intake_responses
from events.services.payment_receipts import (
    compute_member_fee_summary,
    effective_fee_billing_basis,
    festival_has_configured_fees,
    index_entry_payment_statuses,
    resolve_entry_payment_display,
)

AUTO_REJECT_AFTER_MERGE_NOTE = "Already claimed and verified"
VALID_CLAIM_FILTERS = ("PENDING", "APPROVED", "REJECTED", "ALL")


class IdentityClaimError(Exception):
    """Domain error carrying a machine code, HTTP status, and optional extra details."""

    def __init__(self, code: str, *, http_status: int = 400, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status
        self.params = params

    def to_payload(self) -> dict[str, Any]:
        return {"code": self.code, "detail": self.code, **self.params}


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


def _generate_claim_code() -> str:
    for _ in range(30):
        suffix = "".join(secrets.choice(CLAIM_ALPHABET) for _ in range(6))
        code = f"CLM-{suffix}"
        if not IdentityClaimRequest.objects.filter(reference_code=code).exists():
            return code
    raise RuntimeError("Unable to generate a unique identity claim reference code.")


def _locked_category_ids(festival: Festival) -> set[uuid.UUID]:
    locked: set[uuid.UUID] = set(
        Draw.objects.filter(
            category__module__festival=festival,
            state=Draw.State.LOCKED,
        ).values_list("category_id", flat=True)
    )
    locked.update(
        EventCategory.objects.filter(
            module__festival=festival,
            module__live_status__in=(
                ActivityModule.LiveStatus.LIVE,
                ActivityModule.LiveStatus.COMPLETED,
            ),
        ).values_list("id", flat=True)
    )
    return locked


def _member_activities_map(
    festival: Festival,
    member_ids: set[uuid.UUID],
) -> dict[uuid.UUID, list[dict[str, str]]]:
    """Return active festival activity summaries keyed by member UUID (1 batched query)."""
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
    seen_pairs: set[tuple[uuid.UUID, uuid.UUID]] = set()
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
            if key in seen_pairs:
                continue
            seen_pairs.add(key)
            out.setdefault(mid, []).append(summary)
    return out


def _compute_age(member: MemberProfile | None) -> int | None:
    if member is None:
        return None
    if member.date_of_birth is not None:
        today = community_today()
        dob = member.date_of_birth
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    if member.approx_age is not None:
        return int(member.approx_age)
    return None


def _serialize_requester_profile(member: MemberProfile) -> dict[str, Any]:
    return {
        "member_id": str(member.id),
        "full_name": member.full_name,
        "full_name_hi": member.full_name_hi,
        "email": member.email,
        "phone": member.phone,
        "village_unit": member.village_unit,
        "village_unit_hi": member.village_unit_hi,
        "date_of_birth": member.date_of_birth.isoformat() if member.date_of_birth else "",
        "age": _compute_age(member),
        "gender": member.gender,
    }


def _serialize_guest_profile(
    claim: IdentityClaimRequest,
    activities_map: dict[uuid.UUID, list[dict[str, str]]],
) -> dict[str, Any]:
    guest = claim.target_guest
    if guest is None:
        return {
            "member_id": None,
            "full_name": claim.target_guest_name_snapshot,
            "full_name_hi": claim.target_guest_name_hi_snapshot,
            "phone": "",
            "village_unit": claim.target_guest_village_snapshot,
            "village_unit_hi": "",
            "date_of_birth": "",
            "age": None,
            "gender": "",
            "father_or_spouse_name": "",
            "district": "",
            "activities": [],
        }
    return {
        "member_id": str(guest.id),
        "full_name": guest.full_name,
        "full_name_hi": guest.full_name_hi,
        "phone": guest.phone,
        "village_unit": guest.village_unit,
        "village_unit_hi": guest.village_unit_hi,
        "date_of_birth": guest.date_of_birth.isoformat() if guest.date_of_birth else "",
        "age": _compute_age(guest),
        "gender": guest.gender,
        "father_or_spouse_name": guest.father_or_spouse_name,
        "district": guest.district,
        "activities": activities_map.get(guest.id, []),
    }


def _serialize_claim_staff_item(
    claim: IdentityClaimRequest,
    activities_map: dict[uuid.UUID, list[dict[str, str]]],
) -> dict[str, Any]:
    return {
        "id": str(claim.id),
        "reference_code": claim.reference_code,
        "status": claim.status,
        "requester_profile": _serialize_requester_profile(claim.requester),
        "target_guest_profile": _serialize_guest_profile(claim, activities_map),
        "verification_note": claim.verification_note,
        "reviewed_by_name": claim.reviewed_by.full_name if claim.reviewed_by else "",
        "reviewed_at": claim.reviewed_at,
        "review_note": claim.review_note,
        "created_at": claim.created_at,
    }


def submit_identity_claim(
    festival: Festival,
    *,
    actor: MemberProfile | None,
    target_member_id: Any,
    verification_note: str = "",
) -> IdentityClaimRequest:
    """Create a PENDING 'It's Me' identity claim for an unclaimed festival guest."""
    if actor is None or actor.user_id is None or actor.is_guest_profile:
        raise IdentityClaimError("login_required", http_status=401)

    target_uuid = _try_parse_uuid(target_member_id)
    if target_uuid is None:
        raise IdentityClaimError("target_not_found", http_status=404)

    target = MemberProfile.objects.filter(pk=target_uuid, deleted_at__isnull=True).first()
    if target is None:
        raise IdentityClaimError("target_not_found", http_status=404)

    if target.id == actor.id or not target.is_guest_profile or target.user_id is not None:
        raise IdentityClaimError("already_claimed", http_status=409)

    participates = (
        EventRegistration.objects.filter(
            category__module__festival=festival,
            status__in=ACTIVE_STATUSES,
        )
        .filter(Q(member=target) | Q(team__members__member=target))
        .exists()
    )
    if not participates:
        raise IdentityClaimError("target_not_found", http_status=404)

    if IdentityClaimRequest.objects.filter(
        requester=actor,
        target_guest=target,
        status=IdentityClaimRequest.Status.PENDING,
    ).exists():
        raise IdentityClaimError("duplicate_pending_claim", http_status=409)

    cleaned_note = (verification_note or "").strip()[:500]
    try:
        with transaction.atomic():
            claim = IdentityClaimRequest.objects.create(
                reference_code=_generate_claim_code(),
                festival=festival,
                requester=actor,
                target_guest=target,
                target_guest_name_snapshot=(target.full_name or "")[:150],
                target_guest_name_hi_snapshot=(target.full_name_hi or "")[:150],
                target_guest_village_snapshot=(
                    (target.village_unit or target.village_unit_hi or "")[:120]
                ),
                verification_note=cleaned_note,
                status=IdentityClaimRequest.Status.PENDING,
            )
    except IntegrityError as exc:
        raise IdentityClaimError("duplicate_pending_claim", http_status=409) from exc

    return claim


def list_festival_identity_claims(
    festival: Festival,
    *,
    status_filter: str = "PENDING",
) -> dict[str, Any]:
    """List side-by-side staff 'It's Me' claims for a festival (batched, zero N+1)."""
    normalized_status = (status_filter or "PENDING").strip().upper()
    if normalized_status not in VALID_CLAIM_FILTERS:
        normalized_status = "PENDING"

    agg = IdentityClaimRequest.objects.filter(festival=festival).aggregate(
        pending=Count("id", filter=Q(status=IdentityClaimRequest.Status.PENDING)),
        approved=Count("id", filter=Q(status=IdentityClaimRequest.Status.APPROVED)),
        rejected=Count("id", filter=Q(status=IdentityClaimRequest.Status.REJECTED)),
    )
    counts = {
        "pending": int(agg["pending"] or 0),
        "approved": int(agg["approved"] or 0),
        "rejected": int(agg["rejected"] or 0),
    }

    qs = (
        IdentityClaimRequest.objects.filter(festival=festival)
        .select_related("requester", "target_guest", "reviewed_by")
        .order_by("-created_at")
    )
    if normalized_status != "ALL":
        qs = qs.filter(status=normalized_status)

    claims = list(qs)
    guest_ids = {c.target_guest_id for c in claims if c.target_guest_id is not None}
    activities_map = _member_activities_map(festival, guest_ids)
    return {
        "counts": counts,
        "results": [_serialize_claim_staff_item(c, activities_map) for c in claims],
    }


def approve_identity_claim(
    claim_id: uuid.UUID | str,
    *,
    actor: MemberProfile,
    review_note: str = "",
) -> dict[str, Any]:
    """Atomically approve an identity claim, merge guest profile, and auto-reject conflicts."""
    parsed_id = _try_parse_uuid(claim_id)
    if parsed_id is None:
        raise IdentityClaimError("claim_not_found", http_status=404)

    cleaned_note = (review_note or "").strip()[:300]
    now = timezone.now()

    with transaction.atomic():
        claim = (
            IdentityClaimRequest.objects.select_for_update(of=("self",))
            .select_related("festival")
            .filter(pk=parsed_id)
            .first()
        )
        if claim is None:
            raise IdentityClaimError("claim_not_found", http_status=404)
        if claim.status != IdentityClaimRequest.Status.PENDING:
            raise IdentityClaimError("already_reviewed", http_status=409)
        if claim.target_guest_id is None:
            raise IdentityClaimError("already_claimed", http_status=409)

        pair_ids = sorted({claim.target_guest_id, claim.requester_id}, key=str)
        locked_members = {
            m.id: m
            for m in MemberProfile.objects.select_for_update()
            .filter(pk__in=pair_ids)
            .order_by("id")
        }
        target_guest = locked_members.get(claim.target_guest_id)
        requester = locked_members.get(claim.requester_id)
        if (
            target_guest is None
            or target_guest.deleted_at is not None
            or not target_guest.is_guest_profile
            or target_guest.user_id is not None
        ):
            raise IdentityClaimError("already_claimed", http_status=409)
        if (
            requester is None
            or requester.deleted_at is not None
            or requester.is_guest_profile
            or requester.user_id is None
        ):
            raise IdentityClaimError("already_claimed", http_status=409)

        guest_id = target_guest.id
        guest_name = (target_guest.full_name or "")[:150]
        guest_name_hi = (target_guest.full_name_hi or "")[:150]
        guest_village = (target_guest.village_unit or target_guest.village_unit_hi or "")[:120]

        conflicts = list(
            IdentityClaimRequest.objects.select_for_update()
            .filter(
                target_guest_id=guest_id,
                status=IdentityClaimRequest.Status.PENDING,
            )
            .exclude(pk=claim.pk)
        )

        # Snapshot guest display metadata before merge deletes the guest profile.
        claim.target_guest_name_snapshot = guest_name
        claim.target_guest_name_hi_snapshot = guest_name_hi
        claim.target_guest_village_snapshot = guest_village
        for other in conflicts:
            other.target_guest_name_snapshot = guest_name
            other.target_guest_name_hi_snapshot = guest_name_hi
            other.target_guest_village_snapshot = guest_village
            other.save(
                update_fields=[
                    "target_guest_name_snapshot",
                    "target_guest_name_hi_snapshot",
                    "target_guest_village_snapshot",
                    "updated_at",
                ]
            )

        merge_guest_into_profile(target_guest, requester)

        claim.target_guest = None
        claim.status = IdentityClaimRequest.Status.APPROVED
        claim.reviewed_by = actor
        claim.reviewed_at = now
        claim.review_note = cleaned_note
        claim.save(
            update_fields=[
                "target_guest",
                "target_guest_name_snapshot",
                "target_guest_name_hi_snapshot",
                "target_guest_village_snapshot",
                "status",
                "reviewed_by",
                "reviewed_at",
                "review_note",
                "updated_at",
            ]
        )

        record(
            actor,
            "event.identity_claim.approved",
            "identity_claim",
            claim.id,
            claim.reference_code,
            {
                "reference_code": claim.reference_code,
                "festival_id": str(claim.festival_id),
                "requester_id": str(requester.id),
                "merged_guest_name": guest_name,
                "review_note": cleaned_note,
            },
        )

        for other in conflicts:
            other.target_guest = None
            other.status = IdentityClaimRequest.Status.REJECTED
            other.reviewed_by = actor
            other.reviewed_at = now
            other.review_note = AUTO_REJECT_AFTER_MERGE_NOTE
            other.save(
                update_fields=[
                    "target_guest",
                    "status",
                    "reviewed_by",
                    "reviewed_at",
                    "review_note",
                    "updated_at",
                ]
            )
            record(
                actor,
                "event.identity_claim.rejected",
                "identity_claim",
                other.id,
                other.reference_code,
                {
                    "reference_code": other.reference_code,
                    "festival_id": str(other.festival_id),
                    "auto_rejected_after_merge": True,
                    "review_note": AUTO_REJECT_AFTER_MERGE_NOTE,
                },
            )

        refreshed = IdentityClaimRequest.objects.select_related(
            "requester", "target_guest", "reviewed_by"
        ).get(pk=claim.pk)
        return _serialize_claim_staff_item(refreshed, {})


def reject_identity_claim(
    claim_id: uuid.UUID | str,
    *,
    actor: MemberProfile,
    review_note: str = "",
) -> dict[str, Any]:
    """Reject a PENDING identity claim while leaving the guest profile unclaimed."""
    parsed_id = _try_parse_uuid(claim_id)
    if parsed_id is None:
        raise IdentityClaimError("claim_not_found", http_status=404)

    cleaned_note = (review_note or "").strip()[:300]
    now = timezone.now()

    with transaction.atomic():
        claim = (
            IdentityClaimRequest.objects.select_for_update(of=("self",))
            .select_related("festival")
            .filter(pk=parsed_id)
            .first()
        )
        if claim is None:
            raise IdentityClaimError("claim_not_found", http_status=404)
        if claim.status != IdentityClaimRequest.Status.PENDING:
            raise IdentityClaimError("already_reviewed", http_status=409)

        claim.status = IdentityClaimRequest.Status.REJECTED
        claim.reviewed_by = actor
        claim.reviewed_at = now
        claim.review_note = cleaned_note
        claim.save(
            update_fields=["status", "reviewed_by", "reviewed_at", "review_note", "updated_at"]
        )

        record(
            actor,
            "event.identity_claim.rejected",
            "identity_claim",
            claim.id,
            claim.reference_code,
            {
                "reference_code": claim.reference_code,
                "festival_id": str(claim.festival_id),
                "review_note": cleaned_note,
            },
        )

        refreshed = IdentityClaimRequest.objects.select_related(
            "requester", "target_guest", "reviewed_by"
        ).get(pk=claim.pk)
        activities_map = (
            _member_activities_map(refreshed.festival, {refreshed.target_guest_id})
            if refreshed.target_guest_id is not None
            else {}
        )
        return _serialize_claim_staff_item(refreshed, activities_map)


def build_my_sheet_status(festival: Festival, actor: MemberProfile) -> dict[str, Any]:
    """Build the signed-in member's private 'My Entries & Status' strip for one festival."""
    locked_cat_ids = _locked_category_ids(festival)

    entry_regs = list(
        EventRegistration.objects.filter(
            category__module__festival=festival,
            status__in=ACTIVE_STATUSES,
        )
        .filter(Q(member=actor) | Q(team__members__member=actor))
        .select_related("category", "category__module", "member", "team")
        .prefetch_related("team__members__member")
        .distinct()
        .order_by(
            "category__module__display_order",
            "category__module__name",
            "category__created_at",
            "category__name",
        )
    )
    # Spec 030 (Q3: A): batch-load confirmed calling slots for locked categories only.
    locked_queue_cat_ids = {
        reg.category_id for reg in entry_regs if reg.category.calling_queue_locked
    }
    perf_by_reg_id: dict[uuid.UUID, PerformanceEntry] = {}
    now_on_stage_by_cat_id: dict[uuid.UUID, int | None] = {}
    if locked_queue_cat_ids:
        for perf in PerformanceEntry.objects.filter(
            category_id__in=locked_queue_cat_ids,
            registration_id__in=[r.id for r in entry_regs],
        ):
            perf_by_reg_id[perf.registration_id] = perf
        for cat_id, slot in (
            PerformanceEntry.objects.filter(
                category_id__in=locked_queue_cat_ids,
                status=PerformanceEntry.Status.PERFORMING,
            )
            .order_by("order_number", "created_at")
            .values_list("category_id", "order_number")
        ):
            if cat_id not in now_on_stage_by_cat_id:
                now_on_stage_by_cat_id[cat_id] = slot
    entry_status_rows = list(EntryPaymentStatus.objects.filter(festival=festival, member=actor))
    by_member_module, by_member_reg = index_entry_payment_statuses(entry_status_rows)
    has_fees = festival_has_configured_fees(festival)
    legacy_fallback = (not has_fees) and (not entry_status_rows)
    legacy_by_member_id: dict[uuid.UUID, ParticipantPaymentStatus] = {}
    pay_status = None
    if legacy_fallback:
        pay_status = ParticipantPaymentStatus.objects.filter(
            festival=festival, member=actor
        ).first()
        if pay_status is not None:
            legacy_by_member_id[actor.id] = pay_status

    my_entries: list[dict[str, Any]] = []
    for reg in entry_regs:
        cat = reg.category
        mod = cat.module
        if reg.member is not None:
            partner_team = (
                (reg.requested_partner_name or "Looking for a partner") if reg.needs_partner else ""
            )
            partner_team_hi = partner_team
        else:
            team = reg.team
            team_members = list(team.members.all()) if team is not None else []
            sep = " & " if cat.entry_type == EventCategory.EntryType.DOUBLES else ", "
            member_names = sep.join(tm.display_name for tm in team_members if tm.display_name)
            member_names_hi = sep.join(
                (tm.member.full_name_hi or tm.member.full_name)
                if tm.member is not None
                else tm.guest_name
                for tm in team_members
                if tm.display_name
            )
            partner_team = (team.name if team is not None and team.name else "") or member_names
            partner_team_hi = (
                (team.name_hi if team is not None and team.name_hi else "")
                or member_names_hi
                or partner_team
            )
        p_status, fee_due, p_note = resolve_entry_payment_display(
            festival,
            mod,
            actor.id,
            reg.id,
            by_member_module=by_member_module,
            by_member_reg=by_member_reg,
            legacy_fallback=legacy_fallback,
            legacy_by_member_id=legacy_by_member_id,
        )
        perf = perf_by_reg_id.get(reg.id) if cat.calling_queue_locked else None
        my_entries.append(
            {
                "registration_id": str(reg.id),
                "module_id": str(mod.id),
                "module_slug": mod.slug,
                "activity_name": mod.display_name,
                "activity_name_hi": mod.name_hi,
                "category_name": cat.display_name,
                "category_name_hi": cat.name_hi,
                "partner_team": partner_team,
                "partner_team_hi": partner_team_hi,
                "needs_partner": bool(reg.needs_partner),
                "is_locked_for_draw": cat.id in locked_cat_ids,
                "entry_fee_amount": int(mod.entry_fee_amount or 0),
                "effective_fee_billing_basis": effective_fee_billing_basis(festival, mod),
                "payment_status": p_status,
                "fee_due": fee_due,
                "payment_note": p_note,
                # A pair or team holds one set of answers, and nobody can tell whose each one is:
                # everybody on it sees only what the public sheet shows.
                "custom_intake_responses": [
                    answer
                    for answer in project_custom_intake_responses(
                        mod, reg.custom_intake_responses, public_only=False
                    )
                    if reg.team_id is None or answer["is_public"]
                ],
                "rules_declaration_accepted_at": (
                    reg.rules_declaration_accepted_at.isoformat()
                    if reg.rules_declaration_accepted_at is not None
                    else None
                ),
                "calling_slot_number": perf.order_number if perf is not None else None,
                "calling_session_starts_at": (
                    cat.calling_session_starts_at if perf is not None else None
                ),
                "calling_stage_label": (cat.calling_stage_label if perf is not None else ""),
                "calling_stage_label_hi": (cat.calling_stage_label_hi if perf is not None else ""),
                "calling_entry_status": perf.status if perf is not None else None,
                "calling_now_on_stage_slot": (
                    now_on_stage_by_cat_id.get(cat.id) if perf is not None else None
                ),
            }
        )

    my_claims = [
        {
            "id": str(c.id),
            "reference_code": c.reference_code,
            "target_guest_id": str(c.target_guest_id) if c.target_guest_id is not None else None,
            "target_guest_name": (
                c.target_guest.full_name
                if c.target_guest is not None
                else c.target_guest_name_snapshot
            ),
            "target_guest_name_hi": (
                (c.target_guest.full_name_hi or c.target_guest.full_name)
                if c.target_guest is not None
                else (c.target_guest_name_hi_snapshot or c.target_guest_name_snapshot)
            ),
            "target_guest_village": (
                (c.target_guest.village_unit or c.target_guest.village_unit_hi)
                if c.target_guest is not None
                else c.target_guest_village_snapshot
            ),
            "status": c.status,
            "review_note": c.review_note,
            "created_at": c.created_at,
        }
        for c in IdentityClaimRequest.objects.filter(festival=festival, requester=actor)
        .select_related("target_guest")
        .order_by("-created_at")
    ]

    suggestion_qs = (
        RegistrationEditSuggestion.objects.filter(
            festival=festival,
            submitted_by_member=actor,
        )
        .select_related("registration__member", "registration__team")
        .order_by("-created_at")[:20]
    )
    my_edit_suggestions: list[dict[str, Any]] = []
    for s in suggestion_qs:
        reg = s.registration
        snap = s.before_snapshot or {}
        if reg is not None and reg.member is not None:
            player_name = reg.member.full_name
        elif reg is not None and reg.team is not None:
            player_name = reg.team.name
        else:
            player_name = str(snap.get("full_name") or "")
        my_edit_suggestions.append(
            {
                "id": str(s.id),
                "reference_code": s.reference_code,
                "player_name": player_name,
                "status": s.status,
                "review_note": s.review_note,
                "created_at": s.created_at,
            }
        )

    fee_summary = compute_member_fee_summary(
        festival,
        actor,
        entry_regs=entry_regs,
        entry_statuses=entry_status_rows,
    )
    if legacy_fallback:
        my_payment_status = (
            pay_status.status
            if pay_status is not None
            else ParticipantPaymentStatus.Status.UNVERIFIED
        )
        my_payment_note = pay_status.note if pay_status is not None else ""
    else:
        entry_statuses_display = [e["payment_status"] for e in my_entries]
        if fee_summary["unpaid_units_count"] == 0 and fee_summary["paid_units_count"] > 0:
            my_payment_status = ParticipantPaymentStatus.Status.VERIFIED
        elif fee_summary["pending_amount"] > 0:
            my_payment_status = ParticipantPaymentStatus.Status.PENDING
        elif EntryPaymentStatus.Status.REJECTED in entry_statuses_display:
            my_payment_status = ParticipantPaymentStatus.Status.REJECTED
        else:
            my_payment_status = ParticipantPaymentStatus.Status.UNVERIFIED
        my_payment_note = next(
            (e["payment_note"] for e in my_entries if e["payment_note"]),
            "",
        )

    receipts = (
        PaymentReceipt.objects.filter(festival=festival)
        .filter(Q(uploaded_by_member=actor) | Q(targets__member=actor))
        .prefetch_related("targets__member")
        .distinct()
        .order_by("-created_at")
    )
    my_payment_receipts = [
        {
            "id": str(r.id),
            "reference_code": r.reference_code,
            "status": r.status,
            "amount_text": r.amount_text,
            "verified_amount": r.verified_amount,
            "void_reason": r.void_reason or "",
            "has_official_receipt": r.status
            in (PaymentReceipt.Status.VERIFIED, PaymentReceipt.Status.VOIDED),
            "transaction_note": r.transaction_note,
            "review_note": r.review_note,
            "covered_names": [
                (t.member.full_name if t.member is not None else t.participant_name_snapshot)
                for t in r.targets.all()
                if (t.member is not None and t.member.full_name) or t.participant_name_snapshot
            ],
            "image_url": f"/api/v1/payment-receipts/{r.id}/image/",
            "created_at": r.created_at,
        }
        for r in receipts
    ]

    return {
        "member_id": str(actor.id),
        "display_name": actor.full_name,
        "display_name_hi": actor.full_name_hi or actor.full_name,
        "my_entries": my_entries,
        "my_claims": my_claims,
        "my_edit_suggestions": my_edit_suggestions,
        "my_payment_status": my_payment_status,
        "my_payment_note": my_payment_note,
        "my_payment_receipts": my_payment_receipts,
        "fee_summary": fee_summary,
    }
