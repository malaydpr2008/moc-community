"""Spec 026: Participant Sheet projection and edit-suggestion review workflow."""

from __future__ import annotations

import re
import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment, community_today, derive_age_group
from accounts.services.guests import CLAIM_ALPHABET
from accounts.services.phones import normalize_phone
from core.history import diff, record
from events.models import (
    ActivityModule,
    CategoryModule,
    Draw,
    EntryPaymentStatus,
    EventCategory,
    EventRegistration,
    Festival,
    Follow,
    IdentityClaimRequest,
    Match,
    ParticipantPaymentStatus,
    PerformanceEntry,
    RegistrationEditSuggestion,
    Team,
    TeamMember,
)
from events.permissions import can_manage_festival, is_global_admin
from events.services.caps import evaluate_member_combined_caps, place_limit
from events.services.entry_moves import (
    join_payment_notes,
    reclaim_withdrawn_payments,
    restart_for_new_activity,
)
from events.services.excel_io import (
    _build_module_fallbacks,
    _category_dimension_labels,
    _team_village_summary,
    contains_devanagari,
)
from events.services.intake import ACTIVE_STATUSES, IntakeError, parse_dob
from events.services.member_payments import profile_for_team_member
from events.services.pairing import carry_into_pair
from events.services.payment_receipts import (
    DISPLAY_STATUS_FREE,
    ENTRY_UNIT_BASES,
    effective_fee_billing_basis,
    festival_has_configured_fees,
    index_entry_payment_statuses,
    payer_for_entry,
    resolve_entry_payment_display,
    set_entry_payment_status_direct,
    set_member_payment_status_direct,
)

ALLOWED_PUBLIC_CHANGE_KEYS = frozenset(
    {
        "full_name",
        "full_name_hi",
        "village_unit",
        "village_unit_hi",
        "category_id",
        "partner_name",
        "partner_registration_id",
        "needs_partner",
        "withdraw",
    }
)
ALLOWED_MEMBER_CHANGE_KEYS = frozenset(
    {
        "full_name",
        "full_name_hi",
        "village_unit",
        "village_unit_hi",
        "phone",
        "date_of_birth",
        "approx_age",
        "gender",
        "father_or_spouse_name",
        "district",
    }
)
ALLOWED_PRIVATE_CHANGE_KEYS = frozenset(
    {"phone", "date_of_birth", "approx_age", "gender", "father_or_spouse_name", "district"}
)
ALLOWED_PROPOSED_CHANGE_KEYS = ALLOWED_PUBLIC_CHANGE_KEYS | ALLOWED_PRIVATE_CHANGE_KEYS
MAX_LEN_BY_KEY = {
    "full_name": 150,
    "full_name_hi": 150,
    "village_unit": 120,
    "village_unit_hi": 120,
    "partner_name": 150,
    "father_or_spouse_name": 150,
    "district": 120,
}


class ParticipantSheetError(Exception):
    """Domain error carrying a machine code, HTTP status, and safe extra details."""

    def __init__(self, code: str, *, http_status: int = 400, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status
        self.params = params


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _split_village_tokens(values: list[str]) -> set[str]:
    tokens: set[str] = set()
    for raw in values:
        if not raw:
            continue
        for part in re.split(r"[,/]", raw):
            cleaned = part.strip().casefold()
            if cleaned:
                tokens.add(cleaned)
    return tokens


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


def _generate_suggestion_code() -> str:
    for _ in range(30):
        suffix = "".join(secrets.choice(CLAIM_ALPHABET) for _ in range(6))
        code = f"EDT-{suffix}"
        if not RegistrationEditSuggestion.objects.filter(reference_code=code).exists():
            return code
    raise RuntimeError("Unable to generate a unique edit suggestion reference code.")


def locked_category_ids_for_sheet(festival: Festival) -> set[uuid.UUID]:
    """Return category IDs locked for draw or in LIVE/COMPLETED activities (2 queries)."""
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


def _is_category_locked_for_sheet(category: EventCategory) -> bool:
    if category.module.live_status in (
        ActivityModule.LiveStatus.LIVE,
        ActivityModule.LiveStatus.COMPLETED,
    ):
        return True
    return Draw.objects.filter(category=category, state=Draw.State.LOCKED).exists()


def _is_staff_viewer(
    actor: MemberProfile | None,
    festival: Festival,
    scoped_module: ActivityModule | None = None,
) -> bool:
    """True for staff authorized to inspect the 17-column sheet without leaking across modules."""
    if actor is None:
        return False
    if can_manage_festival(actor, festival.id):
        return True
    q = Q(
        member=actor,
        role__in=(RoleAssignment.Role.MEMBER_MANAGER, RoleAssignment.Role.SCORER),
        scope_festival_id__isnull=True,
        scope_module_id__isnull=True,
    ) | Q(
        member=actor,
        role=RoleAssignment.Role.SCORER,
        scope_festival_id=festival.id,
        scope_module_id__isnull=True,
    )
    if scoped_module is not None:
        q |= Q(
            member=actor,
            role=RoleAssignment.Role.SCORER,
            scope_module_id=scoped_module.id,
        )
    return RoleAssignment.objects.filter(q).exists()


def _member_payment_fields(
    member: MemberProfile | None,
    payment_by_member_id: dict[uuid.UUID, ParticipantPaymentStatus],
) -> tuple[str, str]:
    if member is None:
        return ParticipantPaymentStatus.Status.UNVERIFIED, ""
    ps = payment_by_member_id.get(member.id)
    if ps is None:
        return ParticipantPaymentStatus.Status.UNVERIFIED, ""
    return ps.status, ps.note or ""


def project_custom_intake_responses(
    module: ActivityModule,
    raw_responses: Any,
    *,
    public_only: bool = False,
) -> list[dict[str, Any]]:
    """Project custom_intake_responses against module.intake_prompts (private by default)."""
    if not isinstance(raw_responses, dict) or not raw_responses:
        return []
    prompts = module.intake_prompts if isinstance(module.intake_prompts, list) else []
    out: list[dict[str, Any]] = []
    for prompt in prompts:
        if not isinstance(prompt, dict):
            continue
        key = str(prompt.get("key") or "").strip()
        if not key or key not in raw_responses:
            continue
        is_public = bool(prompt.get("is_public", False))
        if public_only and not is_public:
            continue
        val = str(raw_responses.get(key) or "").strip()
        if not val:
            continue
        choice = next(
            (
                c
                for c in (prompt.get("choices") or [])
                if isinstance(c, dict) and str(c.get("value") or "").strip() == val
            ),
            {},
        )
        item: dict[str, Any] = {
            "key": key,
            "label": str(prompt.get("label") or ""),
            "label_hi": str(prompt.get("label_hi") or ""),
            "value": val,
            "value_label": str(choice.get("label") or ""),
            "value_label_hi": str(choice.get("label_hi") or ""),
        }
        if not public_only:
            item["is_public"] = is_public
        out.append(item)
    return out


def _member_staff_dict(
    member: MemberProfile | None,
    notes: str,
    *,
    payment_status: str = EntryPaymentStatus.Status.UNVERIFIED,
    fee_due: int = 0,
    payment_note: str = "",
    custom_intake_responses: list[dict[str, Any]] | None = None,
    rules_declaration_accepted_at: str | None = None,
) -> dict[str, Any]:
    responses = custom_intake_responses if custom_intake_responses is not None else []
    if member is None:
        return {
            "gender": "",
            "age": None,
            "date_of_birth": "",
            "father_or_spouse_name": "",
            "phone": "",
            "district": "",
            "email": "",
            "notes": notes,
            "payment_status": payment_status,
            "fee_due": fee_due,
            "payment_note": payment_note,
            "custom_intake_responses": responses,
            "rules_declaration_accepted_at": rules_declaration_accepted_at,
        }
    return {
        "gender": member.get_gender_display() if member.gender else "",
        "age": _compute_age(member),
        "date_of_birth": member.date_of_birth.isoformat() if member.date_of_birth else "",
        "father_or_spouse_name": member.father_or_spouse_name,
        "phone": member.phone,
        "district": member.district,
        "email": member.email,
        "notes": notes,
        "payment_status": payment_status,
        "fee_due": fee_due,
        "payment_note": payment_note,
        "custom_intake_responses": responses,
        "rules_declaration_accepted_at": rules_declaration_accepted_at,
    }


def _join_distinct(values: list[str]) -> str:
    seen: list[str] = []
    for val in values:
        text = str(val or "").strip()
        if text and text not in seen:
            seen.append(text)
    return ", ".join(seen)


def _team_staff_summary(
    team_members: list[TeamMember],
    notes: str,
    *,
    festival: Festival,
    module: ActivityModule,
    registration_id: uuid.UUID,
    by_member_module: dict[tuple[uuid.UUID, uuid.UUID], EntryPaymentStatus],
    by_member_reg: dict[tuple[uuid.UUID, uuid.UUID], EntryPaymentStatus],
    legacy_fallback: bool,
    legacy_by_member_id: dict[uuid.UUID, ParticipantPaymentStatus],
    custom_intake_responses: list[dict[str, Any]] | None = None,
    rules_declaration_accepted_at: str | None = None,
) -> dict[str, Any]:
    responses = custom_intake_responses if custom_intake_responses is not None else []
    linked = [tm.member for tm in team_members if tm.member is not None]
    # People known only by name owe their share too, so the pair is not "Verified" without them.
    owing: list[MemberProfile | None] = [tm.member for tm in team_members]
    pay_kw: dict[str, Any] = {}
    if team_members and effective_fee_billing_basis(festival, module) == "PER_TEAM":
        # Spec 031: one team fee; look its payer up once for the whole row.
        pay_kw["team_payer"] = payer_for_entry(registration_id)
    if not team_members:
        st, due, note = resolve_entry_payment_display(
            festival,
            module,
            None,
            registration_id,
            by_member_module=by_member_module,
            by_member_reg=by_member_reg,
            legacy_fallback=legacy_fallback,
            legacy_by_member_id=legacy_by_member_id,
        )
        return _member_staff_dict(
            None,
            notes,
            payment_status=st,
            fee_due=due,
            payment_note=note,
            custom_intake_responses=responses,
            rules_declaration_accepted_at=rules_declaration_accepted_at,
        )
    if len(owing) == 1 and linked:
        st, due, note = resolve_entry_payment_display(
            festival,
            module,
            linked[0].id,
            registration_id,
            by_member_module=by_member_module,
            by_member_reg=by_member_reg,
            legacy_fallback=legacy_fallback,
            legacy_by_member_id=legacy_by_member_id,
            **pay_kw,
        )
        return _member_staff_dict(
            linked[0],
            notes,
            payment_status=st,
            fee_due=due,
            payment_note=note,
            custom_intake_responses=responses,
            rules_declaration_accepted_at=rules_declaration_accepted_at,
        )
    member_pay = [
        resolve_entry_payment_display(
            festival,
            module,
            m.id if m is not None else None,
            registration_id,
            by_member_module=by_member_module,
            by_member_reg=by_member_reg,
            legacy_fallback=legacy_fallback,
            legacy_by_member_id=legacy_by_member_id,
            **pay_kw,
        )
        for m in owing
    ]
    statuses = [s for s, _, _ in member_pay]
    if all(s == DISPLAY_STATUS_FREE for s in statuses):
        agg_status = DISPLAY_STATUS_FREE
    elif all(s in (EntryPaymentStatus.Status.VERIFIED, DISPLAY_STATUS_FREE) for s in statuses):
        agg_status = EntryPaymentStatus.Status.VERIFIED
    elif any(s == EntryPaymentStatus.Status.PENDING for s in statuses):
        agg_status = EntryPaymentStatus.Status.PENDING
    elif any(s == EntryPaymentStatus.Status.REJECTED for s in statuses):
        agg_status = EntryPaymentStatus.Status.REJECTED
    else:
        agg_status = EntryPaymentStatus.Status.UNVERIFIED
    agg_fee_due = sum(d for _, d, _ in member_pay)
    agg_note = _join_distinct([n for _, _, n in member_pay])
    ages = [_compute_age(m) for m in linked]
    first_age = next((a for a in ages if a is not None), None)
    return {
        "gender": _join_distinct([m.get_gender_display() if m.gender else "" for m in linked]),
        "age": first_age,
        "date_of_birth": _join_distinct(
            [m.date_of_birth.isoformat() if m.date_of_birth else "" for m in linked]
        ),
        "father_or_spouse_name": _join_distinct([m.father_or_spouse_name for m in linked]),
        "phone": _join_distinct([m.phone for m in linked]),
        "district": _join_distinct([m.district for m in linked]),
        "email": _join_distinct([m.email for m in linked]),
        "notes": notes,
        "payment_status": agg_status,
        "fee_due": agg_fee_due,
        "payment_note": agg_note,
        "custom_intake_responses": responses,
        "rules_declaration_accepted_at": rules_declaration_accepted_at,
    }


def _team_village_summary_hi(team_members: list[TeamMember]) -> str:
    return _join_distinct(
        [
            (tm.member.village_unit_hi or tm.member.village_unit)
            for tm in team_members
            if tm.member is not None
        ]
    )


def _team_member_staff_list(
    team_members: list[TeamMember],
    notes: str,
    *,
    festival: Festival,
    module: ActivityModule,
    registration_id: uuid.UUID,
    by_member_module: dict[tuple[uuid.UUID, uuid.UUID], EntryPaymentStatus],
    by_member_reg: dict[tuple[uuid.UUID, uuid.UUID], EntryPaymentStatus],
    legacy_fallback: bool,
    legacy_by_member_id: dict[uuid.UUID, ParticipantPaymentStatus],
    custom_intake_responses: list[dict[str, Any]] | None = None,
    rules_declaration_accepted_at: str | None = None,
) -> list[dict[str, Any]]:
    responses = custom_intake_responses if custom_intake_responses is not None else []
    out: list[dict[str, Any]] = []
    for tm in team_members:
        member = tm.member
        st, due, note = resolve_entry_payment_display(
            festival,
            module,
            member.id if member is not None else None,
            registration_id,
            by_member_module=by_member_module,
            by_member_reg=by_member_reg,
            legacy_fallback=legacy_fallback,
            legacy_by_member_id=legacy_by_member_id,
        )
        out.append(
            {
                "member_id": str(member.id) if member is not None else None,
                "display_name": tm.display_name,
                "display_name_hi": (
                    (member.full_name_hi or member.full_name)
                    if member is not None
                    else tm.guest_name
                ),
                "village_unit": member.village_unit if member is not None else "",
                "village_unit_hi": (
                    (member.village_unit_hi or member.village_unit) if member is not None else ""
                ),
                **_member_staff_dict(
                    member,
                    notes,
                    payment_status=st,
                    fee_due=due,
                    payment_note=note,
                    custom_intake_responses=responses,
                    rules_declaration_accepted_at=rules_declaration_accepted_at,
                ),
            }
        )
    return out


def _resolve_module_filter(
    festival_modules: list[ActivityModule], module_filter: str | None
) -> ActivityModule | None:
    if not module_filter:
        return None
    raw = str(module_filter).strip()
    if not raw:
        return None
    parsed_uuid = _try_parse_uuid(raw)
    for mod in festival_modules:
        if parsed_uuid is not None and mod.id == parsed_uuid:
            return mod
        if mod.slug == raw:
            return mod
    return None


def build_festival_participant_sheet(
    festival: Festival,
    actor: MemberProfile | None,
    *,
    module_filter: str | None = None,
    category_id: str | None = None,
    village: str | None = None,
    q: str | None = None,
    include_withdrawn: bool = False,
) -> dict[str, Any]:
    """Build the batched, privacy-enforced Participant Sheet projection for a festival."""
    festival_modules = list(festival.modules.all().order_by("display_order", "name"))
    scoped_module = _resolve_module_filter(festival_modules, module_filter)
    module_filter_supplied = bool(module_filter and str(module_filter).strip())

    parsed_cat_id = _try_parse_uuid(category_id) if category_id else None
    cat_filter_invalid = bool(category_id and str(category_id).strip() and parsed_cat_id is None)

    can_direct_edit = is_global_admin(actor)
    is_staff_view = _is_staff_viewer(actor, festival, scoped_module=scoped_module)
    locked_cat_ids = locked_category_ids_for_sheet(festival)

    allowed_statuses: tuple[str, ...] = ACTIVE_STATUSES
    if include_withdrawn and can_direct_edit:
        allowed_statuses = (
            *ACTIVE_STATUSES,
            EventRegistration.Status.WITHDRAWN,
            EventRegistration.Status.DISQUALIFIED,
        )

    my_pending_claim_guest_ids: set[uuid.UUID] = set()
    if actor is not None:
        my_pending_claim_guest_ids = set(
            IdentityClaimRequest.objects.filter(
                festival=festival,
                requester=actor,
                status=IdentityClaimRequest.Status.PENDING,
                target_guest_id__isnull=False,
            ).values_list("target_guest_id", flat=True)
        )

    has_fees = any(int(m.entry_fee_amount or 0) > 0 for m in festival_modules)
    by_member_module: dict[tuple[uuid.UUID, uuid.UUID], EntryPaymentStatus] = {}
    by_member_reg: dict[tuple[uuid.UUID, uuid.UUID], EntryPaymentStatus] = {}
    payment_by_member_id: dict[uuid.UUID, ParticipantPaymentStatus] = {}
    legacy_fallback = False
    if is_staff_view:
        entry_status_rows = list(EntryPaymentStatus.objects.filter(festival=festival))
        by_member_module, by_member_reg = index_entry_payment_statuses(entry_status_rows)
        legacy_fallback = (not has_fees) and (not entry_status_rows)
        if legacy_fallback:
            payment_by_member_id = {
                ps.member_id: ps
                for ps in ParticipantPaymentStatus.objects.filter(festival=festival)
            }

    festival_categories = list(
        EventCategory.objects.filter(module__festival=festival)
        .select_related("module", "division")
        .prefetch_related("source_modules")
        .order_by("module__display_order", "module__name", "created_at", "name")
    )
    active_cat_modules = list(
        CategoryModule.objects.filter(active=True).order_by("display_order", "name")
    )
    fallbacks = _build_module_fallbacks(active_cat_modules)

    pending_counts = {
        row["registration_id"]: row["cnt"]
        for row in RegistrationEditSuggestion.objects.filter(
            festival=festival,
            status=RegistrationEditSuggestion.Status.PENDING,
        )
        .values("registration_id")
        .annotate(cnt=Count("id"))
    }

    registrations = list(
        EventRegistration.objects.filter(
            category__module__festival=festival,
            status__in=allowed_statuses,
        )
        .select_related("category", "category__module", "category__division", "member", "team")
        .prefetch_related("category__source_modules", "team__members__member")
        .order_by(
            "category__module__display_order",
            "category__module__name",
            "category__created_at",
            "category__name",
            "seed_number",
            "created_at",
        )
    )

    dim_by_cat_id: dict[uuid.UUID, tuple[str, str, str]] = {
        cat.id: _category_dimension_labels(cat, fallbacks) for cat in festival_categories
    }

    villages_set: set[str] = set()
    village_options_map: dict[str, dict[str, str]] = {}

    def _register_village(en_val: str, hi_val: str) -> None:
        en_clean = (en_val or "").strip()
        hi_clean = (hi_val or "").strip()
        canonical = en_clean or hi_clean
        if not canonical:
            return
        key = canonical.casefold()
        villages_set.add(canonical)
        existing = village_options_map.get(key)
        if existing is None:
            village_options_map[key] = {
                "value": canonical,
                "name": en_clean or hi_clean,
                "name_hi": hi_clean or en_clean,
            }
        else:
            if not existing["name"] and en_clean:
                existing["name"] = en_clean
            if (not existing["name_hi"] or existing["name_hi"] == existing["name"]) and hi_clean:
                existing["name_hi"] = hi_clean

    rows: list[dict[str, Any]] = []
    village_needle = (village or "").strip().casefold()
    query_needle = (q or "").strip().casefold()

    for reg in registrations:
        cat = reg.category
        mod = cat.module
        play_format, group_label, age_tier = dim_by_cat_id.get(
            cat.id, _category_dimension_labels(cat, fallbacks)
        )
        is_locked = cat.id in locked_cat_ids
        pending_count = pending_counts.get(reg.id, 0)

        if reg.member is not None:
            member = reg.member
            _register_village(member.village_unit, member.village_unit_hi)
            player_name = member.full_name
            player_name_hi = member.full_name_hi or member.full_name
            if is_staff_view:
                partner_team = (
                    (reg.requested_partner_name or "Looking for a partner")
                    if reg.needs_partner
                    else ""
                )
            else:
                partner_team = "Looking for a partner" if reg.needs_partner else ""
            partner_team_hi = partner_team
            village_unit = member.village_unit
            village_unit_hi = member.village_unit_hi or member.village_unit
            members_public = [
                {
                    "member_id": str(member.id),
                    "team_member_id": None,
                    "display_name": member.full_name,
                    "display_name_hi": member.full_name_hi or member.full_name,
                    "village_unit": member.village_unit,
                    "village_unit_hi": member.village_unit_hi or member.village_unit,
                    "is_unclaimed_guest": bool(member.is_guest_profile and member.user_id is None),
                    "is_current_user": bool(actor is not None and member.id == actor.id),
                    "has_my_pending_claim": bool(member.id in my_pending_claim_guest_ids),
                }
            ]
            member_villages = [member.village_unit, member.village_unit_hi]
            team_members: list[TeamMember] = []
        else:
            team = reg.team
            team_members = list(team.members.all()) if team is not None else []
            for tm in team_members:
                if tm.member is not None:
                    _register_village(tm.member.village_unit, tm.member.village_unit_hi)
            sep = " & " if cat.entry_type == EventCategory.EntryType.DOUBLES else ", "
            member_names = sep.join(tm.display_name for tm in team_members if tm.display_name)
            member_names_hi = sep.join(
                (tm.member.full_name_hi or tm.member.full_name)
                if tm.member is not None
                else tm.guest_name
                for tm in team_members
                if tm.display_name
            )
            player_name = (team.name if team is not None and team.name else "") or member_names
            player_name_hi = (
                (team.name_hi if team is not None and team.name_hi else "")
                or member_names_hi
                or player_name
            )
            partner_team = member_names or (team.name if team is not None else "")
            partner_team_hi = (
                member_names_hi
                or (team.name_hi if team is not None and team.name_hi else "")
                or partner_team
            )
            village_unit = _team_village_summary(team_members)
            village_unit_hi = _team_village_summary_hi(team_members)
            members_public = [
                {
                    "member_id": str(tm.member_id) if tm.member_id is not None else None,
                    "team_member_id": str(tm.id),
                    "display_name": tm.display_name,
                    "display_name_hi": (
                        (tm.member.full_name_hi or tm.member.full_name)
                        if tm.member is not None
                        else tm.guest_name
                    ),
                    "village_unit": tm.member.village_unit if tm.member is not None else "",
                    "village_unit_hi": (
                        (tm.member.village_unit_hi or tm.member.village_unit)
                        if tm.member is not None
                        else ""
                    ),
                    "is_unclaimed_guest": bool(
                        tm.member is not None
                        and tm.member.is_guest_profile
                        and tm.member.user_id is None
                    ),
                    "is_current_user": bool(
                        actor is not None and tm.member is not None and tm.member.id == actor.id
                    ),
                    "has_my_pending_claim": bool(
                        tm.member is not None and tm.member.id in my_pending_claim_guest_ids
                    ),
                }
                for tm in team_members
            ]
            member_villages = [
                val
                for tm in team_members
                if tm.member is not None
                for val in (tm.member.village_unit, tm.member.village_unit_hi)
            ]

        if module_filter_supplied and (scoped_module is None or mod.id != scoped_module.id):
            continue
        if cat_filter_invalid or (parsed_cat_id is not None and cat.id != parsed_cat_id):
            continue
        if village_needle:
            village_tokens = _split_village_tokens(
                [village_unit, village_unit_hi, *member_villages]
            )
            if village_needle not in village_tokens:
                continue

        if query_needle:
            search_parts = [
                player_name,
                player_name_hi,
                partner_team,
                partner_team_hi,
                village_unit,
                village_unit_hi,
                mod.display_name,
                mod.name_hi,
                cat.display_name,
                cat.name_hi,
                *(m["display_name"] for m in members_public),
                *(m["display_name_hi"] for m in members_public),
                *(m["village_unit"] for m in members_public),
                *(m["village_unit_hi"] for m in members_public),
            ]
            if is_staff_view:
                if reg.member is not None:
                    search_parts.extend(
                        [
                            reg.member.phone,
                            reg.member.father_or_spouse_name,
                            reg.member.district,
                            reg.member.email,
                            reg.notes,
                        ]
                    )
                else:
                    for tm in team_members:
                        if tm.member is not None:
                            search_parts.extend(
                                [
                                    tm.member.phone,
                                    tm.member.father_or_spouse_name,
                                    tm.member.district,
                                    tm.member.email,
                                ]
                            )
                    search_parts.append(reg.notes)
            if not any(query_needle in str(part or "").casefold() for part in search_parts):
                continue

        row: dict[str, Any] = {
            "registration_id": str(reg.id),
            "module_id": str(mod.id),
            "module_slug": mod.slug,
            "activity_name": mod.display_name,
            "activity_name_hi": mod.name_hi,
            "play_format": play_format,
            "group_label": group_label,
            "age_tier": age_tier,
            "category_id": str(cat.id),
            "category_name": cat.display_name,
            "category_name_hi": cat.name_hi,
            "entry_type": cat.entry_type,
            "player_name": player_name,
            "player_name_hi": player_name_hi,
            "partner_team": partner_team,
            "partner_team_hi": partner_team_hi,
            "village_unit": village_unit,
            "village_unit_hi": village_unit_hi,
            "status": reg.status,
            "status_label": reg.get_status_display(),
            "seed_number": reg.seed_number,
            "entry_fee_amount": int(mod.entry_fee_amount or 0),
            "effective_fee_billing_basis": effective_fee_billing_basis(festival, mod),
            "public_intake_responses": project_custom_intake_responses(
                mod, reg.custom_intake_responses, public_only=True
            ),
            "needs_partner": bool(reg.needs_partner),
            "is_locked_for_draw": is_locked,
            "pending_edits_count": pending_count,
            "members": members_public,
        }
        if is_staff_view:
            staff_intake_responses = project_custom_intake_responses(
                mod, reg.custom_intake_responses, public_only=False
            )
            rules_accepted_iso = (
                reg.rules_declaration_accepted_at.isoformat()
                if reg.rules_declaration_accepted_at is not None
                else None
            )
            if reg.member is not None:
                st, due, note = resolve_entry_payment_display(
                    festival,
                    mod,
                    reg.member.id,
                    reg.id,
                    by_member_module=by_member_module,
                    by_member_reg=by_member_reg,
                    legacy_fallback=legacy_fallback,
                    legacy_by_member_id=payment_by_member_id,
                )
                row["staff_fields"] = _member_staff_dict(
                    reg.member,
                    reg.notes or "",
                    payment_status=st,
                    fee_due=due,
                    payment_note=note,
                    custom_intake_responses=staff_intake_responses,
                    rules_declaration_accepted_at=rules_accepted_iso,
                )
            else:
                row["staff_fields"] = _team_staff_summary(
                    team_members,
                    reg.notes or "",
                    festival=festival,
                    module=mod,
                    registration_id=reg.id,
                    by_member_module=by_member_module,
                    by_member_reg=by_member_reg,
                    legacy_fallback=legacy_fallback,
                    legacy_by_member_id=payment_by_member_id,
                    custom_intake_responses=staff_intake_responses,
                    rules_declaration_accepted_at=rules_accepted_iso,
                )
                row["staff_members"] = _team_member_staff_list(
                    team_members,
                    reg.notes or "",
                    festival=festival,
                    module=mod,
                    registration_id=reg.id,
                    by_member_module=by_member_module,
                    by_member_reg=by_member_reg,
                    legacy_fallback=legacy_fallback,
                    legacy_by_member_id=payment_by_member_id,
                    custom_intake_responses=staff_intake_responses,
                    rules_declaration_accepted_at=rules_accepted_iso,
                )
        rows.append(row)

    locked_rows = sum(1 for r in rows if r["is_locked_for_draw"])
    looking_for_partner = sum(1 for r in rows if r["needs_partner"])

    return {
        "festival": {
            "id": str(festival.id),
            "slug": festival.slug,
            "title": festival.title,
            "title_hi": festival.title_hi,
            "status": festival.status,
            "start_date": festival.start_date,
            "end_date": festival.end_date,
            "venue": festival.venue,
            "venue_hi": festival.venue_hi,
            "entries_close_at": festival.entries_close_at,
            "public_intake_open": festival.public_intake_open,
            "fee_billing_basis": festival.fee_billing_basis,
            "fee_instructions": festival.fee_instructions,
            "fee_instructions_hi": festival.fee_instructions_hi,
            "payment_mode": festival.payment_mode,
            "nominations_open": bool(festival.nominations_open),
            "nominations_close_at": (
                festival.nominations_close_at.isoformat()
                if festival.nominations_close_at is not None
                else None
            ),
        },
        "is_staff_view": is_staff_view,
        "can_direct_edit": can_direct_edit,
        "counts": {
            "total_rows": len(rows),
            "unlocked_rows": len(rows) - locked_rows,
            "locked_rows": locked_rows,
            "looking_for_partner": looking_for_partner,
        },
        "filters": {
            "activities": [
                {
                    "id": str(mod.id),
                    "slug": mod.slug,
                    "name": mod.display_name,
                    "name_hi": mod.name_hi,
                }
                for mod in festival_modules
            ],
            "categories": [
                {
                    "id": str(cat.id),
                    "module_id": str(cat.module_id),
                    "name": cat.display_name,
                    "name_hi": cat.name_hi,
                    "entry_type": cat.entry_type,
                    "is_locked_for_draw": cat.id in locked_cat_ids,
                }
                for cat in festival_categories
            ],
            "villages": sorted(villages_set, key=lambda v: v.casefold()),
            "village_options": sorted(
                village_options_map.values(),
                key=lambda item: (item["name"] or item["name_hi"]).casefold(),
            ),
        },
        "rows": rows,
    }


def _registration_player_name(
    reg: EventRegistration,
    before_snapshot: dict[str, Any] | None = None,
) -> str:
    """Return the canonical player/team display label for a registration."""
    if reg.member is not None:
        return reg.member.full_name
    if reg.team is not None:
        if reg.team.name:
            return reg.team.name
        team_members = list(reg.team.members.all())
        sep = " & " if reg.category.entry_type == EventCategory.EntryType.DOUBLES else ", "
        joined = sep.join(tm.display_name for tm in team_members if tm.display_name)
        if joined:
            return joined
    if before_snapshot:
        return str(before_snapshot.get("full_name") or "")
    return ""


def _registration_player_name_hi(
    reg: EventRegistration,
    before_snapshot: dict[str, Any] | None = None,
) -> str:
    """Return the canonical Hindi display label (falling back to English)."""
    if reg.member is not None:
        return reg.member.full_name_hi or reg.member.full_name
    if reg.team is not None:
        if reg.team.name_hi:
            return reg.team.name_hi
        team_members = list(reg.team.members.all())
        sep = " & " if reg.category.entry_type == EventCategory.EntryType.DOUBLES else ", "
        joined = sep.join(
            (tm.member.full_name_hi or tm.member.full_name)
            if tm.member is not None
            else tm.guest_name
            for tm in team_members
            if tm.display_name
        )
        if joined:
            return joined
        if reg.team.name:
            return reg.team.name
    if before_snapshot:
        return str(before_snapshot.get("full_name_hi") or before_snapshot.get("full_name") or "")
    return ""


def _snapshot_registration(
    reg: EventRegistration,
    target_member: MemberProfile | None,
) -> dict[str, Any]:
    """Snapshot target's current values at submit time (for staff side-by-side diff)."""
    cat = reg.category
    if reg.member is not None:
        partner_team = (
            (reg.requested_partner_name or "Looking for a partner") if reg.needs_partner else ""
        )
        fallback_name = reg.member.full_name
        fallback_name_hi = reg.member.full_name_hi
        fallback_village = reg.member.village_unit
        fallback_village_hi = reg.member.village_unit_hi
    else:
        team = reg.team
        team_members = list(team.members.all()) if team is not None else []
        sep = " & " if cat.entry_type == EventCategory.EntryType.DOUBLES else ", "
        partner_team = sep.join(tm.display_name for tm in team_members if tm.display_name) or (
            team.name if team is not None else ""
        )
        fallback_name = team.name if team is not None else ""
        fallback_name_hi = team.name_hi if team is not None else ""
        fallback_village = _team_village_summary(team_members)
        fallback_village_hi = _team_village_summary_hi(team_members)

    return {
        "full_name": target_member.full_name if target_member is not None else fallback_name,
        "full_name_hi": (
            target_member.full_name_hi if target_member is not None else fallback_name_hi
        ),
        "village_unit": (
            target_member.village_unit if target_member is not None else fallback_village
        ),
        "village_unit_hi": (
            target_member.village_unit_hi if target_member is not None else fallback_village_hi
        ),
        "activity_name": cat.module.display_name,
        "activity_name_hi": cat.module.name_hi,
        "category_id": str(cat.id),
        "category_name": cat.display_name,
        "category_name_hi": cat.name_hi,
        "entry_type": cat.entry_type,
        "partner_name": partner_team,
        "needs_partner": bool(reg.needs_partner),
        "status": reg.status,
    }


def _live_values_for_staff(
    reg: EventRegistration,
    target_member: MemberProfile | None,
) -> dict[str, Any]:
    snap = _snapshot_registration(reg, target_member)
    member = target_member if target_member is not None else reg.member
    snap.update(
        {
            "phone": member.phone if member is not None else "",
            "date_of_birth": (
                member.date_of_birth.isoformat()
                if member is not None and member.date_of_birth is not None
                else ""
            ),
            "approx_age": member.approx_age if member is not None else None,
            "gender": member.gender if member is not None else "",
            "father_or_spouse_name": member.father_or_spouse_name if member is not None else "",
            "district": member.district if member is not None else "",
        }
    )
    return snap


def _validate_and_normalize_changes(raw_changes: Any) -> dict[str, Any]:
    if not isinstance(raw_changes, dict):
        raise ParticipantSheetError("invalid_proposed_changes", http_status=400)
    unknown = sorted(set(raw_changes.keys()) - ALLOWED_PROPOSED_CHANGE_KEYS)
    if unknown:
        raise ParticipantSheetError(
            "invalid_proposed_changes",
            http_status=400,
            unknown_keys=unknown,
        )

    cleaned: dict[str, Any] = {}
    for key, value in raw_changes.items():
        if value is None:
            continue
        if key == "withdraw":
            if not isinstance(value, bool):
                raise ParticipantSheetError("invalid_withdraw", http_status=400)
            if value:
                cleaned["withdraw"] = True
            continue

        if key == "needs_partner":
            if not isinstance(value, bool):
                raise ParticipantSheetError("invalid_proposed_changes", http_status=400)
            cleaned["needs_partner"] = value
            continue

        if key == "partner_registration_id":
            text = str(value).strip()
            if not text:
                continue
            parsed = _try_parse_uuid(text)
            if parsed is None:
                raise ParticipantSheetError("partner_not_available", http_status=400)
            cleaned["partner_registration_id"] = str(parsed)
            continue

        if key == "approx_age":
            if isinstance(value, bool):
                raise ParticipantSheetError("invalid_approx_age", http_status=400)
            if str(value).strip() == "":
                continue
            try:
                age_val = int(value)
            except (TypeError, ValueError) as exc:
                raise ParticipantSheetError("invalid_approx_age", http_status=400) from exc
            if not (1 <= age_val <= 120):
                raise ParticipantSheetError("invalid_approx_age", http_status=400)
            cleaned["approx_age"] = age_val
            continue

        if key == "phone":
            text = str(value).strip()
            if not text:
                continue
            norm = normalize_phone(text)
            if norm is None:
                raise ParticipantSheetError("invalid_phone", http_status=400)
            cleaned["phone"] = norm
            continue

        if key == "date_of_birth":
            text = str(value).strip()
            if not text:
                continue
            try:
                dob = parse_dob(text)
            except IntakeError as exc:
                raise ParticipantSheetError("invalid_date_of_birth", http_status=400) from exc
            if dob is None:
                continue
            today = community_today()
            age_years = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
            if age_years < 1 or age_years > 125:
                raise ParticipantSheetError("invalid_date_of_birth", http_status=400)
            cleaned["date_of_birth"] = dob.isoformat()
            continue

        if key == "gender":
            text = str(value).strip().upper()
            if not text:
                continue
            if text not in MemberProfile.Gender.values:
                raise ParticipantSheetError("invalid_gender", http_status=400)
            cleaned["gender"] = text
            continue

        if key == "category_id":
            text = str(value).strip()
            if not text:
                continue
            parsed = _try_parse_uuid(text)
            if parsed is None:
                raise ParticipantSheetError("invalid_category_id", http_status=400)
            cleaned["category_id"] = str(parsed)
            continue

        text = str(value).strip()
        if not text:
            continue
        max_len = MAX_LEN_BY_KEY[key]
        if len(text) > max_len:
            raise ParticipantSheetError(
                "field_too_long", http_status=400, field=key, max_length=max_len
            )
        cleaned[key] = text

    return cleaned


def _resolve_target_member(
    reg: EventRegistration,
    target_member_id: Any,
    cleaned_changes: dict[str, Any],
) -> MemberProfile | None:
    parsed_id = _try_parse_uuid(target_member_id)
    if target_member_id not in (None, "") and parsed_id is None:
        raise ParticipantSheetError("invalid_target_member", http_status=400)

    if reg.member_id is not None:
        if parsed_id is not None and parsed_id != reg.member_id:
            raise ParticipantSheetError("invalid_target_member", http_status=400)
        return reg.member

    team_members = (
        list(reg.team.members.select_related("member")) if reg.team_id is not None else []
    )
    linked_members = [tm.member for tm in team_members if tm.member is not None]
    if parsed_id is not None:
        for member in linked_members:
            if member.id == parsed_id:
                return member
        raise ParticipantSheetError("invalid_target_member", http_status=400)

    needs_member_target = bool(ALLOWED_MEMBER_CHANGE_KEYS & set(cleaned_changes.keys()))
    if needs_member_target:
        if len(linked_members) == 1:
            return linked_members[0]
        if len(linked_members) == 0:
            raise ParticipantSheetError("member_not_editable", http_status=400)
        raise ParticipantSheetError("target_member_required", http_status=400)
    return None


def _validate_category_move(
    festival: Festival,
    reg: EventRegistration,
    target_cat_id: str,
    *,
    check_caps: bool = False,
    override_cap: bool = False,
) -> tuple[EventCategory | None, bool]:
    """Validate a category move; returns (target_category_or_none_if_same, cap_overridden)."""
    parsed_target = _try_parse_uuid(target_cat_id)
    if parsed_target is None:
        raise ParticipantSheetError("invalid_category_id", http_status=400)
    if parsed_target == reg.category_id:
        return None, False

    target_cat = (
        EventCategory.objects.filter(pk=parsed_target, module__festival=festival)
        .select_related("module")
        .first()
    )
    if target_cat is None:
        raise ParticipantSheetError("category_not_found", http_status=400)
    if target_cat.entry_type != reg.category.entry_type:
        raise ParticipantSheetError(
            "incompatible_entry_type",
            http_status=400,
            source_entry_type=reg.category.entry_type,
            target_entry_type=target_cat.entry_type,
        )
    if _is_category_locked_for_sheet(target_cat):
        raise ParticipantSheetError(
            "category_locked_for_draw",
            http_status=409,
            category_id=str(target_cat.id),
        )

    dup_qs = EventRegistration.objects.filter(
        category=target_cat, status__in=ACTIVE_STATUSES
    ).exclude(pk=reg.pk)
    if reg.member_id is not None:
        dup_exists = dup_qs.filter(
            Q(member_id=reg.member_id) | Q(team__members__member_id=reg.member_id)
        ).exists()
    elif reg.team_id is not None:
        team_member_ids = list(
            reg.team.members.filter(member__isnull=False).values_list("member_id", flat=True)
        )
        dup_filter = Q(team_id=reg.team_id)
        if team_member_ids:
            dup_filter |= Q(member_id__in=team_member_ids) | Q(
                team__members__member_id__in=team_member_ids
            )
        dup_exists = dup_qs.filter(dup_filter).exists()
    else:
        dup_exists = False

    if dup_exists:
        raise ParticipantSheetError(
            "already_registered_in_target",
            http_status=409,
            category_id=str(target_cat.id),
        )

    cap_overridden = False
    if check_caps:
        limit = place_limit(target_cat)
        if limit is not None:
            active_cnt = dup_qs.count()
            if active_cnt >= limit:
                if not override_cap:
                    raise ParticipantSheetError(
                        "category_full",
                        http_status=409,
                        category_id=str(target_cat.id),
                    )
                cap_overridden = True

        if not festival.is_casual_bucket and target_cat.module_id != reg.category.module_id:
            members_to_check: list[MemberProfile] = []
            if reg.member is not None:
                members_to_check = [reg.member]
            elif reg.team is not None:
                members_to_check = [
                    tm.member
                    for tm in reg.team.members.select_related("member")
                    if tm.member is not None
                ]
            for member in members_to_check:
                other_mod_ids = set(
                    EventRegistration.objects.filter(
                        category__module__festival=festival,
                        status__in=ACTIVE_STATUSES,
                    )
                    .exclude(pk=reg.pk)
                    .filter(Q(member=member) | Q(team__members__member=member))
                    .values_list("category__module_id", flat=True)
                )
                other_mods = list(ActivityModule.objects.filter(id__in=other_mod_ids))
                cap_result = evaluate_member_combined_caps(
                    festival,
                    None,
                    [target_cat.module],
                    extra_existing_modules=other_mods,
                    include_waiting_requests=False,
                )
                if not cap_result["ok"]:
                    if not override_cap:
                        violation = cap_result["violations"][0]
                        raise ParticipantSheetError(
                            "entry_limit_exceeded",
                            http_status=409,
                            bucket=violation["bucket"],
                            current=violation["current"],
                            combined=violation["combined"],
                            limit=violation["limit"],
                        )
                    cap_overridden = True

    return target_cat, cap_overridden


def submit_edit_suggestion(
    festival: Festival,
    *,
    actor: MemberProfile | None,
    registration_id: Any,
    target_member_id: Any = None,
    proposed_changes: Any = None,
    reason_note: str = "",
    submitter_name: str = "",
    submitter_phone: str = "",
) -> RegistrationEditSuggestion:
    """Validate and persist a PENDING edit suggestion without altering the live list."""
    parsed_reg_id = _try_parse_uuid(registration_id)
    if parsed_reg_id is None:
        raise ParticipantSheetError("registration_not_found", http_status=404)

    reg = (
        EventRegistration.objects.filter(
            pk=parsed_reg_id,
            category__module__festival=festival,
            status__in=ACTIVE_STATUSES,
        )
        .select_related("category", "category__module", "member", "team")
        .first()
    )
    if reg is None:
        raise ParticipantSheetError("registration_not_found", http_status=404)

    if _is_category_locked_for_sheet(reg.category):
        raise ParticipantSheetError(
            "category_locked_for_draw",
            http_status=409,
            category_id=str(reg.category_id),
        )

    cleaned_changes = _validate_and_normalize_changes(proposed_changes or {})
    if cleaned_changes.get("withdraw") and actor is None:
        raise ParticipantSheetError("login_required_for_withdraw", http_status=401)
    reason = str(reason_note or "").strip()
    if len(reason) > 500:
        raise ParticipantSheetError("reason_note_too_long", http_status=400)
    if not cleaned_changes and not reason:
        raise ParticipantSheetError("empty_suggestion", http_status=400)

    if "needs_partner" in cleaned_changes:
        if reg.category.entry_type != EventCategory.EntryType.DOUBLES or reg.member_id is None:
            raise ParticipantSheetError("invalid_proposed_changes", http_status=400)

    if "partner_registration_id" in cleaned_changes:
        effective_needs_partner = (
            cleaned_changes["needs_partner"]
            if "needs_partner" in cleaned_changes
            else bool(reg.needs_partner)
        )
        if (
            reg.category.entry_type != EventCategory.EntryType.DOUBLES
            or reg.member_id is None
            or not effective_needs_partner
        ):
            raise ParticipantSheetError("partner_not_available", http_status=400)
        partner_reg_id_str = cleaned_changes["partner_registration_id"]
        if partner_reg_id_str == str(reg.id):
            raise ParticipantSheetError("self_partner_not_allowed", http_status=400)
        partner_reg = EventRegistration.objects.filter(
            pk=_try_parse_uuid(partner_reg_id_str),
            category_id=reg.category_id,
            status__in=ACTIVE_STATUSES,
            needs_partner=True,
            member__isnull=False,
        ).first()
        if partner_reg is None:
            raise ParticipantSheetError("partner_not_available", http_status=400)

    if "category_id" in cleaned_changes:
        target_cat, _ = _validate_category_move(
            festival, reg, cleaned_changes["category_id"], check_caps=False
        )
        if target_cat is None:
            cleaned_changes.pop("category_id")
            if not cleaned_changes and not reason:
                raise ParticipantSheetError("empty_suggestion", http_status=400)

    target_member = _resolve_target_member(reg, target_member_id, cleaned_changes)

    norm_submitter_phone = ""
    raw_sub_phone = str(submitter_phone or "").strip()
    if raw_sub_phone:
        norm_phone = normalize_phone(raw_sub_phone)
        if norm_phone is None:
            raise ParticipantSheetError("invalid_submitter_phone", http_status=400)
        norm_submitter_phone = norm_phone

    sub_name = str(submitter_name or "").strip()[:150]
    if not sub_name and actor is not None:
        sub_name = actor.full_name[:150]

    before_snapshot = _snapshot_registration(reg, target_member)

    return RegistrationEditSuggestion.objects.create(
        reference_code=_generate_suggestion_code(),
        festival=festival,
        registration=reg,
        target_member=target_member,
        status=RegistrationEditSuggestion.Status.PENDING,
        submitted_by_member=actor,
        submitter_name=sub_name,
        submitter_phone=norm_submitter_phone,
        before_snapshot=before_snapshot,
        proposed_changes=cleaned_changes,
        reason_note=reason,
    )


def list_festival_edit_suggestions(
    festival: Festival,
    *,
    status_filter: str = "PENDING",
) -> dict[str, Any]:
    """Return staff review inbox counts and edit suggestions with live comparison values."""
    raw_counts = {
        row["status"]: row["cnt"]
        for row in RegistrationEditSuggestion.objects.filter(festival=festival)
        .values("status")
        .annotate(cnt=Count("id"))
    }
    counts = {
        "pending": raw_counts.get(RegistrationEditSuggestion.Status.PENDING, 0),
        "approved": raw_counts.get(RegistrationEditSuggestion.Status.APPROVED, 0),
        "rejected": raw_counts.get(RegistrationEditSuggestion.Status.REJECTED, 0),
    }

    qs = (
        RegistrationEditSuggestion.objects.filter(festival=festival)
        .select_related(
            "registration",
            "registration__category",
            "registration__category__module",
            "registration__member",
            "registration__team",
            "target_member",
            "submitted_by_member",
            "reviewed_by",
        )
        .prefetch_related("registration__team__members__member")
        .order_by("-created_at")
    )
    normalized_status = (status_filter or "PENDING").strip().upper()
    if normalized_status and normalized_status != "ALL":
        qs = qs.filter(status=normalized_status)

    suggestions = list(qs)
    locked_cat_ids = locked_category_ids_for_sheet(festival)
    target_cat_ids = {
        _try_parse_uuid(s.proposed_changes.get("category_id"))
        for s in suggestions
        if isinstance(s.proposed_changes, dict) and s.proposed_changes.get("category_id")
    }
    target_cat_ids.discard(None)
    target_cats_by_id = {
        str(c.id): c
        for c in EventCategory.objects.filter(id__in=target_cat_ids, module__festival=festival)
    }

    # Batched lookup for partner target summaries & mutual partner matches (zero N+1)
    pending_partner_pairs: set[tuple[str, str]] = {
        (str(p_reg_id), str(p_changes.get("partner_registration_id")))
        for p_reg_id, p_changes in RegistrationEditSuggestion.objects.filter(
            festival=festival,
            status=RegistrationEditSuggestion.Status.PENDING,
            registration_id__isnull=False,
        ).values_list("registration_id", "proposed_changes")
        if isinstance(p_changes, dict) and p_changes.get("partner_registration_id")
    }
    partner_target_ids = {
        _try_parse_uuid(s.proposed_changes.get("partner_registration_id"))
        for s in suggestions
        if isinstance(s.proposed_changes, dict)
        and s.proposed_changes.get("partner_registration_id")
    }
    partner_target_ids.discard(None)
    partner_targets_by_id = _load_partner_target_summaries(partner_target_ids)

    results: list[dict[str, Any]] = []
    for s in suggestions:
        changes = s.proposed_changes or {}
        target_cat_id = changes.get("category_id")
        target_cat = target_cats_by_id.get(str(target_cat_id)) if target_cat_id else None
        partner_target_id = str(changes.get("partner_registration_id") or "")
        is_mutual = bool(
            s.status == RegistrationEditSuggestion.Status.PENDING
            and s.registration_id is not None
            and partner_target_id
            and (partner_target_id, str(s.registration_id)) in pending_partner_pairs
        )
        partner_summary = (
            partner_targets_by_id.get(partner_target_id) if partner_target_id else None
        )
        results.append(
            _build_staff_suggestion_payload(
                s,
                target_cat=target_cat,
                locked_cat_ids=locked_cat_ids,
                is_mutual_partner_match=is_mutual,
                partner_target_summary=partner_summary,
            )
        )

    return {"counts": counts, "results": results}


def _load_partner_target_summaries(
    partner_reg_ids: set[uuid.UUID],
) -> dict[str, dict[str, str]]:
    if not partner_reg_ids:
        return {}
    out: dict[str, dict[str, str]] = {}
    for p_reg in (
        EventRegistration.objects.filter(pk__in=partner_reg_ids)
        .select_related("member", "team", "category")
        .prefetch_related("team__members__member")
    ):
        if p_reg.member is not None:
            p_name = p_reg.member.full_name
            p_name_hi = p_reg.member.full_name_hi or p_reg.member.full_name
            p_village = p_reg.member.village_unit
            p_village_hi = p_reg.member.village_unit_hi or p_reg.member.village_unit
        else:
            t_members = list(p_reg.team.members.all()) if p_reg.team is not None else []
            p_name = _registration_player_name(p_reg)
            p_name_hi = _registration_player_name_hi(p_reg)
            p_village = _team_village_summary(t_members)
            p_village_hi = _team_village_summary_hi(t_members)
        out[str(p_reg.id)] = {
            "registration_id": str(p_reg.id),
            "player_name": p_name,
            "player_name_hi": p_name_hi,
            "village_unit": p_village,
            "village_unit_hi": p_village_hi,
        }
    return out


def _is_self_suggestion_request(s: RegistrationEditSuggestion) -> bool:
    sub_id = s.submitted_by_member_id
    if sub_id is None:
        return False
    if s.target_member_id is not None and s.target_member_id == sub_id:
        return True
    reg = s.registration
    if reg is None:
        return False
    if reg.member_id is not None and reg.member_id == sub_id:
        return True
    if reg.team_id is not None:
        return any(tm.member_id == sub_id for tm in reg.team.members.all())
    return False


def _build_staff_suggestion_payload(
    s: RegistrationEditSuggestion,
    *,
    target_cat: EventCategory | None,
    locked_cat_ids: set[uuid.UUID],
    is_mutual_partner_match: bool = False,
    partner_target_summary: dict[str, str] | None = None,
) -> dict[str, Any]:
    reg = s.registration
    snap = s.before_snapshot or {}
    if reg is not None:
        cat = reg.category
        mod = cat.module
        reg_id_str: str | None = str(reg.id)
        mod_id_str = str(mod.id)
        activity_name = mod.display_name
        activity_name_hi = mod.name_hi
        cat_id_str = str(cat.id)
        category_name = cat.display_name
        category_name_hi = cat.name_hi
        player_name = _registration_player_name(reg, snap)
        player_name_hi = _registration_player_name_hi(reg, snap)
        live_values = _live_values_for_staff(reg, s.target_member)
        source_locked = cat.id in locked_cat_ids
    else:
        reg_id_str = None
        mod_id_str = ""
        activity_name = str(snap.get("activity_name") or "")
        activity_name_hi = str(snap.get("activity_name_hi") or "")
        cat_id_str = str(snap.get("category_id") or "")
        category_name = str(snap.get("category_name") or "")
        category_name_hi = str(snap.get("category_name_hi") or "")
        player_name = str(snap.get("full_name") or "")
        player_name_hi = str(snap.get("full_name_hi") or player_name)
        live_values = dict(snap)
        source_locked = False
    return {
        "id": str(s.id),
        "reference_code": s.reference_code,
        "status": s.status,
        "registration_id": reg_id_str,
        "player_name": player_name,
        "player_name_hi": player_name_hi,
        "module_id": mod_id_str,
        "activity_name": activity_name,
        "activity_name_hi": activity_name_hi,
        "category_id": cat_id_str,
        "category_name": category_name,
        "category_name_hi": category_name_hi,
        "target_category_name": target_cat.display_name if target_cat is not None else "",
        "target_category_name_hi": target_cat.name_hi if target_cat is not None else "",
        "target_member_id": str(s.target_member_id) if s.target_member_id else None,
        "target_member_name": s.target_member.full_name if s.target_member else "",
        "before_snapshot": snap,
        "proposed_changes": s.proposed_changes or {},
        "current_live_values": live_values,
        "reason_note": s.reason_note,
        "submitter_name": s.submitter_name,
        "submitter_phone": s.submitter_phone,
        "submitted_by_member_id": (
            str(s.submitted_by_member_id) if s.submitted_by_member_id else None
        ),
        "submitted_by_member_name": (
            s.submitted_by_member.full_name if s.submitted_by_member else ""
        ),
        "is_self_request": _is_self_suggestion_request(s),
        "is_mutual_partner_match": is_mutual_partner_match,
        "partner_target_summary": partner_target_summary,
        "is_locked_for_draw": (
            source_locked or (target_cat is not None and target_cat.id in locked_cat_ids)
        ),
        "reviewed_by_name": s.reviewed_by.full_name if s.reviewed_by else "",
        "reviewed_at": s.reviewed_at,
        "review_note": s.review_note,
        "created_at": s.created_at,
    }


def _serialize_staff_suggestion_item(s: RegistrationEditSuggestion) -> dict[str, Any]:
    changes = s.proposed_changes or {}
    target_cat_id = changes.get("category_id")
    target_cat = None
    if target_cat_id:
        target_cat = EventCategory.objects.filter(
            id=_try_parse_uuid(target_cat_id), module__festival=s.festival
        ).first()
    locked_cat_ids = locked_category_ids_for_sheet(s.festival)
    partner_target_id = str(changes.get("partner_registration_id") or "")
    partner_uuid = _try_parse_uuid(partner_target_id)
    partner_summary = (
        _load_partner_target_summaries({partner_uuid}).get(partner_target_id)
        if partner_uuid is not None
        else None
    )
    is_mutual = False
    if (
        s.status == RegistrationEditSuggestion.Status.PENDING
        and s.registration_id is not None
        and partner_uuid is not None
    ):
        is_mutual = any(
            isinstance(c, dict)
            and str(c.get("partner_registration_id") or "") == str(s.registration_id)
            for c in RegistrationEditSuggestion.objects.filter(
                festival=s.festival,
                status=RegistrationEditSuggestion.Status.PENDING,
                registration_id=partner_uuid,
            ).values_list("proposed_changes", flat=True)
        )
    return _build_staff_suggestion_payload(
        s,
        target_cat=target_cat,
        locked_cat_ids=locked_cat_ids,
        is_mutual_partner_match=is_mutual,
        partner_target_summary=partner_summary,
    )


def _refresh_team_name_after_member_rename(
    reg: EventRegistration,
    renamed_member: MemberProfile,
    old_name: str,
    new_name: str,
    *,
    old_name_hi: str = "",
    new_name_hi: str = "",
) -> tuple[str, str] | None:
    """Update auto-derived Doubles/Team EN/HI names after a member rename."""
    team = reg.team
    if team is None:
        return None
    team_members = list(team.members.select_related("member"))
    sep = " & " if reg.category.entry_type == EventCategory.EntryType.DOUBLES else ", "
    update_fields: list[str] = []
    result: tuple[str, str] | None = None

    old_team_name = team.name or ""
    if old_team_name and old_name and new_name and old_name != new_name:
        old_joined = sep.join(
            (old_name if tm.member_id == renamed_member.id else tm.display_name)
            for tm in team_members
            if tm.display_name or tm.member_id == renamed_member.id
        )
        new_joined = sep.join(tm.display_name for tm in team_members if tm.display_name)
        updated_name: str | None = None
        if old_team_name == old_joined:
            updated_name = new_joined
        elif old_team_name == old_name:
            updated_name = new_name
        elif reg.category.entry_type == EventCategory.EntryType.DOUBLES:
            for delim in (" & ", " / "):
                if delim in old_team_name:
                    parts = old_team_name.split(delim)
                    if any(part.strip() == old_name for part in parts):
                        updated_name = delim.join(
                            new_name if part.strip() == old_name else part.strip() for part in parts
                        )
                        break
        if updated_name and updated_name[:120] != old_team_name:
            team.name = updated_name[:120]
            update_fields.append("name")
            result = (old_team_name, team.name)

    if new_name_hi and new_name_hi != old_name_hi:
        old_team_name_hi = team.name_hi or ""
        new_joined_hi = sep.join(
            (tm.member.full_name_hi or tm.member.full_name)
            if tm.member is not None
            else tm.guest_name
            for tm in team_members
            if tm.display_name
        )
        effective_old_hi = old_name_hi or old_name
        old_joined_hi = sep.join(
            (
                effective_old_hi
                if tm.member_id == renamed_member.id
                else (
                    (tm.member.full_name_hi or tm.member.full_name)
                    if tm.member is not None
                    else tm.guest_name
                )
            )
            for tm in team_members
            if tm.display_name or tm.member_id == renamed_member.id
        )
        if not old_team_name_hi or old_team_name_hi in (old_joined_hi, effective_old_hi):
            if new_joined_hi and new_joined_hi[:120] != old_team_name_hi:
                team.name_hi = new_joined_hi[:120]
                update_fields.append("name_hi")

    if update_fields:
        update_fields.append("updated_at")
        team.save(update_fields=update_fields)
    return result


@transaction.atomic
def approve_edit_suggestion(
    suggestion_id: uuid.UUID | str,
    *,
    actor: MemberProfile,
    review_note: str = "",
    override_cap: bool = False,
) -> dict[str, Any]:
    """Atomically apply a PENDING edit suggestion to MemberProfile & EventRegistration."""
    suggestion = (
        RegistrationEditSuggestion.objects.select_for_update(of=("self",))
        .select_related(
            "festival",
            "registration",
            "registration__category",
            "registration__category__module",
            "registration__member",
            "registration__team",
            "target_member",
        )
        .get(pk=suggestion_id)
    )
    if override_cap and not can_manage_festival(actor, suggestion.festival_id):
        raise ParticipantSheetError("override_cap_forbidden", http_status=403)
    if suggestion.status != RegistrationEditSuggestion.Status.PENDING:
        raise ParticipantSheetError(
            "already_reviewed",
            http_status=409,
            current_status=suggestion.status,
        )

    if suggestion.registration_id is None:
        raise ParticipantSheetError("registration_not_active", http_status=409)
    changes = dict(suggestion.proposed_changes or {})
    partner_reg_id_str = str(changes.get("partner_registration_id") or "").strip()
    is_withdraw = bool(changes.get("withdraw"))
    partner_reg_uuid = (
        _try_parse_uuid(partner_reg_id_str) if (partner_reg_id_str and not is_withdraw) else None
    )

    if partner_reg_uuid is not None:
        # Lock both registrations in deterministic UUID order to prevent deadlocks.
        lock_ids = sorted({suggestion.registration_id, partner_reg_uuid})
        locked_regs = {
            r.id: r
            for r in EventRegistration.objects.select_for_update(of=("self",)).filter(
                pk__in=lock_ids
            )
        }
        reg = locked_regs.get(suggestion.registration_id)
        partner_reg = locked_regs.get(partner_reg_uuid)
    else:
        reg = (
            EventRegistration.objects.select_for_update(of=("self",))
            .filter(pk=suggestion.registration_id)
            .first()
        )
        partner_reg = None

    if reg is None:
        raise ParticipantSheetError("registration_not_active", http_status=409)
    reg.category = EventCategory.objects.select_related("module").get(pk=reg.category_id)
    if reg.status not in ACTIVE_STATUSES:
        raise ParticipantSheetError(
            "registration_not_active",
            http_status=409,
            current_status=reg.status,
        )
    if _is_category_locked_for_sheet(reg.category):
        raise ParticipantSheetError(
            "category_locked_for_draw",
            http_status=409,
            category_id=str(reg.category_id),
        )

    now_iso = _now_iso()
    audit_changes: dict[str, Any] = {
        "reference_code": suggestion.reference_code,
        "registration_id": str(reg.id),
    }

    target_cat_id = changes.get("category_id")
    if partner_reg_uuid is not None:
        effective_needs_partner = (
            bool(changes["needs_partner"])
            if "needs_partner" in changes
            else bool(reg.needs_partner)
        )
        if (
            partner_reg is None
            or partner_reg.id == reg.id
            or partner_reg.status not in ACTIVE_STATUSES
            or partner_reg.category_id != reg.category_id
            or reg.category.entry_type != EventCategory.EntryType.DOUBLES
            or not effective_needs_partner
            or not partner_reg.needs_partner
            or reg.member_id is None
            or partner_reg.member_id is None
        ):
            raise ParticipantSheetError("partner_no_longer_available", http_status=409)
        if target_cat_id and str(_try_parse_uuid(target_cat_id) or "") != str(reg.category_id):
            raise ParticipantSheetError("partner_no_longer_available", http_status=409)

    cap_overridden = False
    reg_changed = False
    reg_stamps = dict(reg.field_updated_at or {})
    reg_before = {
        "status": reg.status,
        "category_id": str(reg.category_id),
        "needs_partner": bool(reg.needs_partner),
        "requested_partner_name": reg.requested_partner_name,
    }

    if target_cat_id and not is_withdraw and partner_reg_uuid is None:
        target_cat, cap_overridden = _validate_category_move(
            suggestion.festival,
            reg,
            str(target_cat_id),
            check_caps=True,
            override_cap=override_cap,
        )
        if target_cat is not None:
            old_module = reg.category.module
            reg.category = target_cat
            reg_stamps["category_id"] = now_iso
            reg_changed = True
            if reg.team_id is not None:
                team = reg.team
                team.category = target_cat
                team.save(update_fields=["category", "updated_at"])
            restart_for_new_activity(
                reg, old_module, actor=actor, stamps=reg_stamps, now_iso=now_iso
            )

    member_keys_present = ALLOWED_MEMBER_CHANGE_KEYS & set(changes.keys())
    member_to_update: MemberProfile | None = None
    if suggestion.target_member_id is not None:
        member_to_update = (
            MemberProfile.objects.select_for_update().filter(pk=suggestion.target_member_id).first()
        )
    elif reg.member_id is not None:
        member_to_update = (
            MemberProfile.objects.select_for_update().filter(pk=reg.member_id).first()
        )

    if member_keys_present and member_to_update is None:
        raise ParticipantSheetError("target_member_missing", http_status=409)

    if member_to_update is not None and member_keys_present:
        member_before = {k: getattr(member_to_update, k) for k in ALLOWED_MEMBER_CHANGE_KEYS}
        member_stamps = dict(member_to_update.field_updated_at or {})
        dob_changed = False
        # Preserve existing Devanagari value into *_hi when supplying an English twin without *_hi.
        for base_key, hi_key in (
            ("full_name", "full_name_hi"),
            ("village_unit", "village_unit_hi"),
        ):
            if base_key in member_keys_present and hi_key not in member_keys_present:
                old_base = str(member_before.get(base_key) or "").strip()
                old_hi = str(member_before.get(hi_key) or "").strip()
                new_base = str(changes.get(base_key) or "").strip()
                if (
                    old_base
                    and not old_hi
                    and contains_devanagari(old_base)
                    and not contains_devanagari(new_base)
                ):
                    setattr(member_to_update, hi_key, old_base)
                    member_stamps[hi_key] = now_iso
        for key in member_keys_present:
            val = changes[key]
            if key == "date_of_birth":
                parsed_dob = parse_dob(val)
                if parsed_dob is not None:
                    member_to_update.date_of_birth = parsed_dob
                    member_stamps["date_of_birth"] = now_iso
                    dob_changed = True
            else:
                setattr(member_to_update, key, val)
                member_stamps[key] = now_iso
        if (
            not (member_to_update.full_name or "").strip()
            and (member_to_update.full_name_hi or "").strip()
        ):
            member_to_update.full_name = member_to_update.full_name_hi.strip()
            member_stamps["full_name"] = now_iso
        if dob_changed and member_to_update.date_of_birth is not None:
            member_to_update.age_group = derive_age_group(member_to_update.date_of_birth)
            member_stamps["age_group"] = now_iso
        member_to_update.version += 1
        member_to_update.field_updated_at = member_stamps
        member_to_update.save()
        member_after = {k: getattr(member_to_update, k) for k in ALLOWED_MEMBER_CHANGE_KEYS}
        member_diff = diff(member_before, member_after)
        if member_diff:
            audit_changes["member"] = member_diff
        if ("full_name" in member_diff or "full_name_hi" in member_diff) and reg.team_id:
            team_rename = _refresh_team_name_after_member_rename(
                reg,
                member_to_update,
                str(member_before["full_name"] or "").strip(),
                str(member_to_update.full_name or "").strip(),
                old_name_hi=str(member_before.get("full_name_hi") or "").strip(),
                new_name_hi=str(member_to_update.full_name_hi or "").strip(),
            )
            if team_rename is not None:
                audit_changes["team_name"] = list(team_rename)

    if partner_reg_uuid is not None and partner_reg is not None:
        pair_meta = _pair_registrations_in_place(
            reg,
            partner_reg,
            actor=actor,
            m_a=member_to_update or MemberProfile.objects.get(pk=reg.member_id),
            auto_approve_mutual_for=suggestion,
            reg_stamps=reg_stamps,
            now_iso=now_iso,
        )
        audit_changes.update(pair_meta)
        reg_changed = True
    else:
        if changes.get("partner_name"):
            partner_text = str(changes["partner_name"]).strip()[:150]
            if reg.member_id is not None and (
                reg.needs_partner or reg.category.entry_type == EventCategory.EntryType.DOUBLES
            ):
                reg.requested_partner_name = partner_text
                reg_stamps["requested_partner_name"] = now_iso
                if not reg.needs_partner:
                    reg.needs_partner = True
                    reg_stamps["needs_partner"] = now_iso
                reg_changed = True
            else:
                note_line = f"Requested partner change: {partner_text}"
                reg.notes = f"{reg.notes}\n{note_line}".strip() if reg.notes else note_line
                reg_stamps["notes"] = now_iso
                audit_changes["partner_note_appended"] = True
                reg_changed = True

        if "needs_partner" in changes and reg.member_id is not None:
            new_np = bool(changes["needs_partner"])
            if reg.category.entry_type == EventCategory.EntryType.DOUBLES:
                if bool(reg.needs_partner) != new_np:
                    reg.needs_partner = new_np
                    reg_stamps["needs_partner"] = now_iso
                    reg_changed = True

    if is_withdraw:
        reg.status = EventRegistration.Status.WITHDRAWN
        reg_stamps["status"] = now_iso
        reg_changed = True

    if reg_changed:
        reg_stamps["updated_at"] = now_iso
        reg.version += 1
        reg.field_updated_at = reg_stamps
        reg.save()

    reg_after = {
        "status": reg.status,
        "category_id": str(reg.category_id),
        "needs_partner": bool(reg.needs_partner),
        "requested_partner_name": reg.requested_partner_name,
    }
    reg_diff = diff(reg_before, reg_after)
    if reg_diff:
        audit_changes["registration"] = reg_diff
    if cap_overridden:
        audit_changes["override_cap"] = True

    suggestion.status = RegistrationEditSuggestion.Status.APPROVED
    suggestion.reviewed_by = actor
    suggestion.reviewed_at = timezone.now()
    suggestion.review_note = str(review_note or "").strip()[:300]
    suggestion.save(
        update_fields=["status", "reviewed_by", "reviewed_at", "review_note", "updated_at"]
    )
    suggestion.registration = reg
    if member_to_update is not None:
        suggestion.target_member = member_to_update

    record(
        actor,
        "event.edit_suggestion.approved",
        "edit_suggestion",
        suggestion.pk,
        suggestion.reference_code,
        audit_changes,
    )
    return _serialize_staff_suggestion_item(suggestion)


@transaction.atomic
def reject_edit_suggestion(
    suggestion_id: uuid.UUID | str,
    *,
    actor: MemberProfile,
    review_note: str = "",
) -> dict[str, Any]:
    """Reject a PENDING edit suggestion without altering the official participant list."""
    suggestion = (
        RegistrationEditSuggestion.objects.select_for_update(of=("self",))
        .select_related(
            "festival",
            "registration",
            "registration__category",
            "registration__category__module",
            "registration__member",
            "registration__team",
            "target_member",
        )
        .get(pk=suggestion_id)
    )
    if suggestion.status != RegistrationEditSuggestion.Status.PENDING:
        raise ParticipantSheetError(
            "already_reviewed",
            http_status=409,
            current_status=suggestion.status,
        )

    suggestion.status = RegistrationEditSuggestion.Status.REJECTED
    suggestion.reviewed_by = actor
    suggestion.reviewed_at = timezone.now()
    suggestion.review_note = str(review_note or "").strip()[:300]
    suggestion.save(
        update_fields=["status", "reviewed_by", "reviewed_at", "review_note", "updated_at"]
    )

    record(
        actor,
        "event.edit_suggestion.rejected",
        "edit_suggestion",
        suggestion.pk,
        suggestion.reference_code,
        {
            "reference_code": suggestion.reference_code,
            "registration_id": str(suggestion.registration_id),
            "review_note": suggestion.review_note,
        },
    )
    return _serialize_staff_suggestion_item(suggestion)


def _pair_registrations_in_place(
    reg: EventRegistration,
    partner_reg: EventRegistration,
    *,
    actor: MemberProfile,
    m_a: MemberProfile | None = None,
    m_b: MemberProfile | None = None,
    auto_approve_mutual_for: RegistrationEditSuggestion | None = None,
    reg_stamps: dict[str, Any] | None = None,
    now_iso: str | None = None,
) -> dict[str, Any]:
    """Atomically combine two unpaired solo DOUBLES registrations into `reg` in-place."""
    ts = now_iso or _now_iso()
    member_a = m_a or MemberProfile.objects.get(pk=reg.member_id)
    member_b = m_b or MemberProfile.objects.get(pk=partner_reg.member_id)
    team_name = f"{member_a.full_name} & {member_b.full_name}"[:120]
    team_name_hi = ""
    if member_a.full_name_hi or member_b.full_name_hi:
        team_name_hi = (
            f"{member_a.full_name_hi or member_a.full_name} & "
            f"{member_b.full_name_hi or member_b.full_name}"
        )[:120]
    team = Team.objects.create(
        category=reg.category,
        name=team_name,
        name_hi=team_name_hi,
        captain_member=member_a,
    )
    TeamMember.objects.create(team=team, member=member_a)
    TeamMember.objects.create(team=team, member=member_b)

    if auto_approve_mutual_for is not None:
        reciprocal_now = timezone.now()
        for mutual in RegistrationEditSuggestion.objects.select_for_update().filter(
            festival=auto_approve_mutual_for.festival,
            status=RegistrationEditSuggestion.Status.PENDING,
            registration_id=partner_reg.id,
        ):
            m_changes = mutual.proposed_changes or {}
            if str(m_changes.get("partner_registration_id") or "") == str(reg.id):
                mutual.status = RegistrationEditSuggestion.Status.APPROVED
                mutual.reviewed_by = actor
                mutual.reviewed_at = reciprocal_now
                mutual.review_note = "Auto-approved (mutual partner match)"
                mutual.registration = reg
                mutual.save(
                    update_fields=[
                        "status",
                        "reviewed_by",
                        "reviewed_at",
                        "review_note",
                        "registration",
                        "updated_at",
                    ]
                )
                record(
                    actor,
                    "event.edit_suggestion.approved",
                    "edit_suggestion",
                    mutual.pk,
                    mutual.reference_code,
                    {
                        "reference_code": mutual.reference_code,
                        "registration_id": str(reg.id),
                        "pair_combined": True,
                        "auto_approved_mutual": True,
                    },
                )

    excl_pk = auto_approve_mutual_for.pk if auto_approve_mutual_for is not None else None
    repoint_qs = RegistrationEditSuggestion.objects.filter(registration=partner_reg)
    if excl_pk is not None:
        repoint_qs = repoint_qs.exclude(pk=excl_pk)
    repoint_qs.update(registration=reg)

    for fol in Follow.objects.filter(registration=partner_reg):
        if Follow.objects.filter(member_id=fol.member_id, registration=reg).exists():
            fol.delete()
        else:
            fol.registration = reg
            fol.save(update_fields=["registration"])
    Match.objects.filter(side_a_registration=partner_reg).update(side_a_registration=reg)
    Match.objects.filter(side_b_registration=partner_reg).update(side_b_registration=reg)
    Match.objects.filter(winner_registration=partner_reg).update(winner_registration=reg)
    for perf in PerformanceEntry.objects.filter(registration=partner_reg):
        if PerformanceEntry.objects.filter(category_id=perf.category_id, registration=reg).exists():
            perf.delete()
        else:
            perf.registration = reg
            perf.save(update_fields=["registration"])

    stamps = reg_stamps if reg_stamps is not None else {}
    if partner_reg.notes:
        note_b = partner_reg.notes.strip()
        if note_b and note_b not in (reg.notes or ""):
            reg.notes = f"{reg.notes}\n{note_b}".strip() if reg.notes else note_b
            stamps["notes"] = ts
    carry_into_pair(reg, [reg, partner_reg], stamps=stamps, now_iso=ts)
    reg.member = None
    reg.team = team
    reg.needs_partner = False
    reg.requested_partner_name = ""
    stamps["member"] = ts
    stamps["team"] = ts
    stamps["needs_partner"] = ts
    stamps["requested_partner_name"] = ts
    partner_reg.delete()
    return {
        "pair_combined": True,
        "partner_names": [member_a.full_name, member_b.full_name],
    }


DIRECT_EDIT_MEMBER_STRING_FIELDS = (
    "full_name",
    "full_name_hi",
    "village_unit",
    "village_unit_hi",
    "father_or_spouse_name",
    "district",
    "email",
)


def _payment_shown_for(
    festival: Festival, reg: EventRegistration, member: MemberProfile
) -> dict[str, str]:
    """The payment status and note the staff sheet shows for one person on one entry."""
    shown: EntryPaymentStatus | ParticipantPaymentStatus | None
    if (
        festival_has_configured_fees(festival)
        or EntryPaymentStatus.objects.filter(festival=festival).exists()
    ):
        module = reg.category.module
        basis = effective_fee_billing_basis(festival, module)
        if basis == "PER_TEAM" and reg.team_id is not None:
            member_id = payer_for_entry(reg.id) or member.id  # The team's payment is the payer's.
        else:
            member_id = member.id
        shown = EntryPaymentStatus.objects.filter(
            festival=festival,
            member_id=member_id,
            module=module,
            registration=reg if basis in ENTRY_UNIT_BASES else None,
        ).first()
    else:
        shown = ParticipantPaymentStatus.objects.filter(festival=festival, member=member).first()
    return {
        "payment_status": shown.status if shown else EntryPaymentStatus.Status.UNVERIFIED,
        "payment_note": shown.note if shown else "",
    }


def has_active_registration_conflict(
    reg: EventRegistration,
    category_id: uuid.UUID,
    *,
    team_member_ids: list[uuid.UUID] | None = None,
) -> bool:
    """True if another active entry in category already has this solo member or any team member."""
    dup_qs = EventRegistration.objects.filter(
        category_id=category_id, status__in=ACTIVE_STATUSES
    ).exclude(pk=reg.pk)
    if reg.member_id is not None:
        return dup_qs.filter(
            Q(member_id=reg.member_id) | Q(team__members__member_id=reg.member_id)
        ).exists()
    if reg.team_id is not None:
        if team_member_ids is None:
            member_ids = list(
                reg.team.members.filter(member__isnull=False).values_list("member_id", flat=True)
            )
        else:
            member_ids = list(team_member_ids)
        dup_filter = Q(team_id=reg.team_id)
        if member_ids:
            dup_filter |= Q(member_id__in=member_ids) | Q(team__members__member_id__in=member_ids)
        return dup_qs.filter(dup_filter).exists()
    return False


def _without_repeated_payment(
    festival: Festival,
    reg: EventRegistration,
    member: MemberProfile | None,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Drop payment values that only repeat what the old game showed.

    The edit form sends back every field, so an untouched "Verified" would otherwise mark the
    game the entry is moving to as paid. A value the Site Admin really changed is kept.
    """
    if member is None or not (
        festival_has_configured_fees(festival)
        or EntryPaymentStatus.objects.filter(festival=festival).exists()
    ):
        return payload
    repeated = _payment_shown_for(festival, reg, member)
    return {
        key: value
        for key, value in payload.items()
        if key not in repeated or str(value or "").strip() != repeated[key]
    }


@transaction.atomic
def direct_edit_participant_sheet_row(
    festival: Festival,
    *,
    actor: MemberProfile | None,
    registration_id: uuid.UUID | str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Spec 027 (Q3: A): Site Admin instant edit without creating a pending suggestion."""
    if actor is None or not is_global_admin(actor):
        raise ParticipantSheetError("forbidden", http_status=403)

    parsed_reg_id = _try_parse_uuid(registration_id)
    if parsed_reg_id is None:
        raise ParticipantSheetError("registration_not_found", http_status=404)

    partner_reg_raw = payload.get("partner_registration_id")
    partner_reg_uuid = (
        _try_parse_uuid(partner_reg_raw) if partner_reg_raw not in (None, "") else None
    )
    if partner_reg_raw not in (None, "") and partner_reg_uuid is None:
        raise ParticipantSheetError("partner_not_available", http_status=400)

    if partner_reg_uuid is not None:
        lock_ids = sorted({parsed_reg_id, partner_reg_uuid})
        locked_regs = {
            r.id: r
            for r in EventRegistration.objects.select_for_update(of=("self",)).filter(
                pk__in=lock_ids,
                category__module__festival=festival,
            )
        }
        reg = locked_regs.get(parsed_reg_id)
        partner_reg = locked_regs.get(partner_reg_uuid)
    else:
        reg = (
            EventRegistration.objects.select_for_update(of=("self",))
            .filter(pk=parsed_reg_id, category__module__festival=festival)
            .first()
        )
        partner_reg = None

    if reg is None:
        raise ParticipantSheetError("registration_not_found", http_status=404)

    reg.category = EventCategory.objects.select_related("module").get(pk=reg.category_id)
    is_locked = _is_category_locked_for_sheet(reg.category)
    confirm_locked = bool(payload.get("confirm_locked_structural", False))
    override_cap = bool(payload.get("override_cap", True))

    # Structural change guard on draw-locked/live rows.
    target_cat_id_raw = payload.get("category_id")
    target_cat_uuid = (
        _try_parse_uuid(target_cat_id_raw) if target_cat_id_raw not in (None, "") else None
    )
    if target_cat_id_raw not in (None, "") and target_cat_uuid is None:
        raise ParticipantSheetError("invalid_category_id", http_status=400)
    category_is_changing = bool(target_cat_uuid is not None and target_cat_uuid != reg.category_id)

    new_status = payload.get("status")
    status_is_structural = False
    if new_status is not None:
        new_status_str = str(new_status).strip().upper()
        if new_status_str not in EventRegistration.Status.values:
            raise ParticipantSheetError("invalid_status", http_status=400)
        if new_status_str != reg.status and (
            new_status_str
            in (EventRegistration.Status.WITHDRAWN, EventRegistration.Status.DISQUALIFIED)
            or reg.status
            in (EventRegistration.Status.WITHDRAWN, EventRegistration.Status.DISQUALIFIED)
        ):
            status_is_structural = True
    else:
        new_status_str = reg.status

    if (
        is_locked
        and (category_is_changing or status_is_structural or partner_reg_uuid is not None)
        and not confirm_locked
    ):
        raise ParticipantSheetError("locked_structural_confirmation_required", http_status=409)

    # Validate category move if requested (check target lock when structural).
    target_cat: EventCategory | None = None
    if category_is_changing and target_cat_uuid is not None:
        target_cat = (
            EventCategory.objects.filter(pk=target_cat_uuid, module__festival=festival)
            .select_related("module")
            .first()
        )
        if target_cat is None:
            raise ParticipantSheetError("category_not_found", http_status=400)
        if target_cat.entry_type != reg.category.entry_type:
            raise ParticipantSheetError(
                "incompatible_entry_type",
                http_status=400,
                source_entry_type=reg.category.entry_type,
                target_entry_type=target_cat.entry_type,
            )
        if _is_category_locked_for_sheet(target_cat) and not confirm_locked:
            raise ParticipantSheetError("locked_structural_confirmation_required", http_status=409)
        dup_qs = EventRegistration.objects.filter(
            category=target_cat, status__in=ACTIVE_STATUSES
        ).exclude(pk=reg.pk)
        if reg.member_id is not None:
            dup_exists = dup_qs.filter(
                Q(member_id=reg.member_id) | Q(team__members__member_id=reg.member_id)
            ).exists()
        elif reg.team_id is not None:
            team_m_ids = list(
                reg.team.members.filter(member__isnull=False).values_list("member_id", flat=True)
            )
            dup_filter = Q(team_id=reg.team_id)
            if team_m_ids:
                dup_filter |= Q(member_id__in=team_m_ids) | Q(
                    team__members__member_id__in=team_m_ids
                )
            dup_exists = dup_qs.filter(dup_filter).exists()
        else:
            dup_exists = False
        if dup_exists:
            raise ParticipantSheetError(
                "already_registered_in_target",
                http_status=409,
                category_id=str(target_cat.id),
            )
        if not override_cap:
            limit = place_limit(target_cat)
            if limit is not None and dup_qs.count() >= limit:
                raise ParticipantSheetError("category_full", http_status=409)

    if partner_reg_uuid is not None:
        effective_cat = target_cat or reg.category
        if (
            partner_reg is None
            or partner_reg.id == reg.id
            or partner_reg.status not in ACTIVE_STATUSES
            or partner_reg.category_id != effective_cat.id
            or effective_cat.entry_type != EventCategory.EntryType.DOUBLES
            or reg.member_id is None
            or partner_reg.member_id is None
        ):
            raise ParticipantSheetError("partner_no_longer_available", http_status=409)

    is_restoring = reg.status not in ACTIVE_STATUSES and new_status_str in ACTIVE_STATUSES
    if is_restoring and not category_is_changing:
        if has_active_registration_conflict(reg, reg.category_id):
            raise ParticipantSheetError(
                "restore_conflict_active_entry",
                http_status=409,
                category_id=str(reg.category_id),
            )

    # Resolve target member if any member/payment fields are present.
    member_field_keys = set(DIRECT_EDIT_MEMBER_STRING_FIELDS) | {
        "phone",
        "date_of_birth",
        "approx_age",
        "gender",
    }
    payment_keys = {"payment_status", "payment_note"}
    wants_member_update = bool(member_field_keys & set(payload.keys()))
    wants_payment_update = bool(payment_keys & set(payload.keys()))

    target_member_raw = payload.get("target_member_id")
    target_member_uuid = (
        _try_parse_uuid(target_member_raw) if target_member_raw not in (None, "") else None
    )
    if target_member_raw not in (None, "") and target_member_uuid is None:
        raise ParticipantSheetError("invalid_target_member", http_status=400)

    target_place_uuid = _try_parse_uuid(payload.get("target_team_member_id") or None)
    member_to_update: MemberProfile | None = None
    if reg.member_id is not None:
        if target_member_uuid is not None and target_member_uuid != reg.member_id:
            raise ParticipantSheetError("invalid_target_member", http_status=400)
        member_to_update = (
            MemberProfile.objects.select_for_update().filter(pk=reg.member_id).first()
        )
    elif reg.team_id is not None:
        linked_ids = list(
            reg.team.members.filter(member__isnull=False).values_list("member_id", flat=True)
        )
        if target_member_uuid is not None:
            if target_member_uuid not in linked_ids:
                raise ParticipantSheetError("invalid_target_member", http_status=400)
            member_to_update = (
                MemberProfile.objects.select_for_update().filter(pk=target_member_uuid).first()
            )
        elif target_place_uuid is not None:
            place = reg.team.members.filter(pk=target_place_uuid).first()
            if place is None:
                raise ParticipantSheetError("invalid_target_member", http_status=400)
            if wants_member_update or wants_payment_update:
                member_to_update = profile_for_team_member(place)
        elif len(linked_ids) == 1 and (wants_member_update or wants_payment_update):
            member_to_update = (
                MemberProfile.objects.select_for_update().filter(pk=linked_ids[0]).first()
            )
        elif (wants_member_update or wants_payment_update) and len(linked_ids) == 0:
            raise ParticipantSheetError("member_not_editable", http_status=400)
        elif (wants_member_update or wants_payment_update) and len(linked_ids) > 1:
            raise ParticipantSheetError("target_member_required", http_status=400)

    seen_status = payload.get("payment_status_seen")
    if seen_status and wants_payment_update and member_to_update is not None:
        current = _payment_shown_for(festival, reg, member_to_update)
        if current["payment_status"] != seen_status:
            raise ParticipantSheetError("payment_changed", http_status=409)

    now_iso = _now_iso()
    audit_changes: dict[str, Any] = {"registration_id": str(reg.id)}

    if member_to_update is not None and wants_member_update:
        all_m_keys = tuple(sorted(member_field_keys))
        m_before = {k: getattr(member_to_update, k) for k in all_m_keys}
        m_stamps = dict(member_to_update.field_updated_at or {})
        dob_changed = False

        # Preserve existing Devanagari value when supplying English twin without *_hi.
        for base_key, hi_key in (
            ("full_name", "full_name_hi"),
            ("village_unit", "village_unit_hi"),
        ):
            if base_key in payload and hi_key not in payload:
                old_base = str(m_before.get(base_key) or "").strip()
                old_hi = str(m_before.get(hi_key) or "").strip()
                new_base = str(payload.get(base_key) or "").strip()
                if (
                    old_base
                    and not old_hi
                    and contains_devanagari(old_base)
                    and not contains_devanagari(new_base)
                ):
                    setattr(member_to_update, hi_key, old_base)
                    m_stamps[hi_key] = now_iso

        for key in DIRECT_EDIT_MEMBER_STRING_FIELDS:
            if key not in payload:
                continue
            val = str(payload.get(key) or "").strip()
            max_len = 254 if key == "email" else MAX_LEN_BY_KEY[key]
            if len(val) > max_len:
                raise ParticipantSheetError(
                    "field_too_long", http_status=400, field=key, max_length=max_len
                )
            if key == "full_name" and not val:
                continue
            if key == "email" and val:
                try:
                    validate_email(val)
                except ValidationError as exc:
                    raise ParticipantSheetError("invalid_email", http_status=400) from exc
            setattr(member_to_update, key, val)
            m_stamps[key] = now_iso

        if "phone" in payload:
            raw_phone = str(payload.get("phone") or "").strip()
            if not raw_phone:
                member_to_update.phone = ""
            else:
                norm_phone = normalize_phone(raw_phone)
                if norm_phone is None:
                    raise ParticipantSheetError("invalid_phone", http_status=400)
                member_to_update.phone = norm_phone
            m_stamps["phone"] = now_iso

        if "date_of_birth" in payload:
            raw_dob = payload.get("date_of_birth")
            if raw_dob in (None, ""):
                member_to_update.date_of_birth = None
                member_to_update.age_group = ""
                m_stamps["date_of_birth"] = now_iso
                m_stamps["age_group"] = now_iso
            else:
                try:
                    parsed_dob = parse_dob(raw_dob)
                except IntakeError as exc:
                    raise ParticipantSheetError("invalid_date_of_birth", http_status=400) from exc
                if parsed_dob is not None:
                    today = community_today()
                    age_yrs = (
                        today.year
                        - parsed_dob.year
                        - ((today.month, today.day) < (parsed_dob.month, parsed_dob.day))
                    )
                    if age_yrs < 1 or age_yrs > 125:
                        raise ParticipantSheetError("invalid_date_of_birth", http_status=400)
                    member_to_update.date_of_birth = parsed_dob
                    m_stamps["date_of_birth"] = now_iso
                    dob_changed = True

        if "approx_age" in payload:
            raw_age = payload.get("approx_age")
            if raw_age in (None, ""):
                member_to_update.approx_age = None
            elif isinstance(raw_age, bool):
                raise ParticipantSheetError("invalid_approx_age", http_status=400)
            else:
                try:
                    age_val = int(raw_age)
                except (TypeError, ValueError) as exc:
                    raise ParticipantSheetError("invalid_approx_age", http_status=400) from exc
                if not (1 <= age_val <= 120):
                    raise ParticipantSheetError("invalid_approx_age", http_status=400)
                member_to_update.approx_age = age_val
            m_stamps["approx_age"] = now_iso

        if "gender" in payload:
            raw_gender = str(payload.get("gender") or "").strip().upper()
            if raw_gender and raw_gender not in MemberProfile.Gender.values:
                raise ParticipantSheetError("invalid_gender", http_status=400)
            member_to_update.gender = raw_gender
            m_stamps["gender"] = now_iso

        if dob_changed and member_to_update.date_of_birth is not None:
            member_to_update.age_group = derive_age_group(member_to_update.date_of_birth)
            m_stamps["age_group"] = now_iso

        m_after = {k: getattr(member_to_update, k) for k in all_m_keys}
        m_diff = diff(m_before, m_after)
        if m_diff:
            member_to_update.version += 1
            member_to_update.field_updated_at = m_stamps
            member_to_update.save()
            audit_changes["member"] = m_diff
            if ("full_name" in m_diff or "full_name_hi" in m_diff) and reg.team_id:
                t_rename = _refresh_team_name_after_member_rename(
                    reg,
                    member_to_update,
                    str(m_before["full_name"] or "").strip(),
                    str(member_to_update.full_name or "").strip(),
                    old_name_hi=str(m_before.get("full_name_hi") or "").strip(),
                    new_name_hi=str(member_to_update.full_name_hi or "").strip(),
                )
                if t_rename is not None:
                    audit_changes["team_name"] = list(t_rename)

    # Team EN/HI direct rename (when explicitly supplied)
    if reg.team_id is not None and ("team_name" in payload or "team_name_hi" in payload):
        team_obj = Team.objects.select_for_update().get(pk=reg.team_id)
        t_before = {"name": team_obj.name, "name_hi": team_obj.name_hi}
        t_fields: list[str] = []
        if "team_name" in payload:
            tn = str(payload.get("team_name") or "").strip()[:120]
            if tn and tn != team_obj.name:
                team_obj.name = tn
                t_fields.append("name")
        if "team_name_hi" in payload:
            tnh = str(payload.get("team_name_hi") or "").strip()[:120]
            if tnh != team_obj.name_hi:
                team_obj.name_hi = tnh
                t_fields.append("name_hi")
        if t_fields:
            team_obj.save(update_fields=[*t_fields, "updated_at"])
            audit_changes["team"] = diff(
                t_before, {"name": team_obj.name, "name_hi": team_obj.name_hi}
            )

    # Registration fields
    reg_before = {
        "category_id": str(reg.category_id),
        "status": reg.status,
        "seed_number": reg.seed_number,
        "needs_partner": bool(reg.needs_partner),
        "requested_partner_name": reg.requested_partner_name,
        "notes": reg.notes or "",
    }
    reg_stamps = dict(reg.field_updated_at or {})
    reg_changed = False
    old_module = reg.category.module
    was_active = reg.status in ACTIVE_STATUSES
    if target_cat is not None and target_cat.module_id != old_module.id:
        payload = _without_repeated_payment(festival, reg, member_to_update, payload)
        wants_payment_update = bool(payment_keys & set(payload.keys()))

    if target_cat is not None:
        reg.category = target_cat
        reg_stamps["category_id"] = now_iso
        reg_changed = True
        if reg.team_id is not None:
            team_cat = reg.team
            team_cat.category = target_cat
            team_cat.save(update_fields=["category", "updated_at"])

    if new_status is not None and new_status_str != reg.status:
        reg.status = new_status_str
        reg_stamps["status"] = now_iso
        reg_changed = True

    if "seed_number" in payload:
        raw_seed = payload.get("seed_number")
        if raw_seed in (None, ""):
            new_seed = None
        else:
            try:
                new_seed = int(raw_seed)
            except (TypeError, ValueError) as exc:
                raise ParticipantSheetError("invalid_seed_number", http_status=400) from exc
            if new_seed < 1:
                raise ParticipantSheetError("invalid_seed_number", http_status=400)
        if new_seed != reg.seed_number:
            reg.seed_number = new_seed
            reg_stamps["seed_number"] = now_iso
            reg_changed = True

    if "needs_partner" in payload and reg.member_id is not None:
        np_val = bool(payload.get("needs_partner"))
        if np_val != bool(reg.needs_partner):
            reg.needs_partner = np_val
            reg_stamps["needs_partner"] = now_iso
            reg_changed = True

    if "requested_partner_name" in payload:
        rpn = str(payload.get("requested_partner_name") or "").strip()[:150]
        if rpn != reg.requested_partner_name:
            reg.requested_partner_name = rpn
            reg_stamps["requested_partner_name"] = now_iso
            reg_changed = True

    if "notes" in payload:
        notes_val = str(payload.get("notes") or "")
        if notes_val != (reg.notes or ""):
            reg.notes = notes_val
            reg_stamps["notes"] = now_iso
            reg_changed = True

    changed_game = target_cat is not None and restart_for_new_activity(
        reg, old_module, actor=actor, stamps=reg_stamps, now_iso=now_iso
    )

    if partner_reg_uuid is not None and partner_reg is not None:
        pair_meta = _pair_registrations_in_place(
            reg,
            partner_reg,
            actor=actor,
            m_a=member_to_update,
            reg_stamps=reg_stamps,
            now_iso=now_iso,
        )
        audit_changes.update(pair_meta)
        reg_changed = True

    if reg_changed:
        reg_stamps["updated_at"] = now_iso
        reg.version += 1
        reg.field_updated_at = reg_stamps
        reg.save()
        if not was_active:
            reclaim_withdrawn_payments([reg])

    reg_diff = diff(
        reg_before,
        {
            "category_id": str(reg.category_id),
            "status": reg.status,
            "seed_number": reg.seed_number,
            "needs_partner": bool(reg.needs_partner),
            "requested_partner_name": reg.requested_partner_name,
            "notes": reg.notes or "",
        },
    )
    if reg_diff:
        audit_changes["registration"] = reg_diff

    # Payment status direct update (entry-scoped for Spec 028; legacy fallback for zero-fee)
    if wants_payment_update and member_to_update is not None:
        effective_mod = target_cat.module if target_cat is not None else reg.category.module
        use_entry_tracking = (
            int(effective_mod.entry_fee_amount or 0) > 0
            or festival_has_configured_fees(festival)
            or EntryPaymentStatus.objects.filter(festival=festival).exists()
        )
        if use_entry_tracking:
            basis = effective_fee_billing_basis(festival, effective_mod)
            unit_reg = reg if basis in ENTRY_UNIT_BASES else None
            eps_obj = EntryPaymentStatus.objects.filter(
                festival=festival,
                member_id=(
                    (payer_for_entry(reg.id) or member_to_update.id)
                    if basis == "PER_TEAM" and reg.team_id is not None
                    else member_to_update.id
                ),
                module=effective_mod,
                registration=unit_reg,
            ).first()
            ps_before = {
                "payment_status": (
                    eps_obj.status if eps_obj else EntryPaymentStatus.Status.UNVERIFIED
                ),
                "payment_note": eps_obj.note if eps_obj else "",
            }
            next_ps_status = (
                str(payload.get("payment_status") or "").strip().upper()
                if "payment_status" in payload
                else ps_before["payment_status"]
            )
            if next_ps_status not in EntryPaymentStatus.Status.values:
                raise ParticipantSheetError("invalid_payment_status", http_status=400)
            next_ps_note = (
                str(payload.get("payment_note") or "").strip()[:300]
                if "payment_note" in payload
                else ps_before["payment_note"]
            )
            if changed_game:
                next_ps_note = join_payment_notes(next_ps_note, ps_before["payment_note"])
            set_entry_payment_status_direct(
                festival,
                member_to_update,
                effective_mod,
                registration=reg,
                status_value=next_ps_status,
                note=next_ps_note,
                actor=actor,
            )
        else:
            ps_obj = ParticipantPaymentStatus.objects.filter(
                festival=festival, member=member_to_update
            ).first()
            ps_before = {
                "payment_status": ps_obj.status
                if ps_obj
                else ParticipantPaymentStatus.Status.UNVERIFIED,
                "payment_note": ps_obj.note if ps_obj else "",
            }
            next_ps_status = (
                str(payload.get("payment_status") or "").strip().upper()
                if "payment_status" in payload
                else ps_before["payment_status"]
            )
            if next_ps_status not in ParticipantPaymentStatus.Status.values:
                raise ParticipantSheetError("invalid_payment_status", http_status=400)
            next_ps_note = (
                str(payload.get("payment_note") or "").strip()[:300]
                if "payment_note" in payload
                else ps_before["payment_note"]
            )
            set_member_payment_status_direct(
                festival,
                member_to_update,
                status_value=next_ps_status,
                note=next_ps_note,
                actor=actor,
            )
        ps_diff = diff(
            ps_before,
            {"payment_status": next_ps_status, "payment_note": next_ps_note},
        )
        if ps_diff:
            audit_changes["payment"] = ps_diff

    if is_locked and (category_is_changing or status_is_structural or partner_reg_uuid is not None):
        audit_changes["confirm_locked_structural"] = True

    record(
        actor,
        "event.participant.direct_edited",
        "registration",
        reg.pk,
        reg.display_name,
        audit_changes,
    )
    return {
        "registration_id": str(reg.id),
        "category_id": str(reg.category_id),
        "status": reg.status,
        "updated": True,
    }
