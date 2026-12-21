"""Spec 026: Participant Sheet projection and edit-suggestion review workflow."""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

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
    EventCategory,
    EventRegistration,
    Festival,
    RegistrationEditSuggestion,
    TeamMember,
)
from events.permissions import can_manage_festival
from events.services.caps import evaluate_member_combined_caps
from events.services.excel_io import (
    _build_module_fallbacks,
    _category_dimension_labels,
    _team_village_summary,
)
from events.services.intake import ACTIVE_STATUSES, IntakeError, parse_dob

ALLOWED_PUBLIC_CHANGE_KEYS = frozenset(
    {"full_name", "village_unit", "category_id", "partner_name", "withdraw"}
)
ALLOWED_MEMBER_CHANGE_KEYS = frozenset(
    {
        "full_name",
        "village_unit",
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
    "village_unit": 120,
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
    if member.approx_age is not None:
        return int(member.approx_age)
    if member.date_of_birth is not None:
        today = community_today()
        dob = member.date_of_birth
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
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


def _member_staff_dict(member: MemberProfile | None, notes: str) -> dict[str, Any]:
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
    }


def _join_distinct(values: list[str]) -> str:
    seen: list[str] = []
    for val in values:
        text = str(val or "").strip()
        if text and text not in seen:
            seen.append(text)
    return ", ".join(seen)


def _team_staff_summary(team_members: list[TeamMember], notes: str) -> dict[str, Any]:
    linked = [tm.member for tm in team_members if tm.member is not None]
    if not linked:
        return _member_staff_dict(None, notes)
    if len(linked) == 1:
        return _member_staff_dict(linked[0], notes)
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
    }


def _team_member_staff_list(team_members: list[TeamMember], notes: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for tm in team_members:
        member = tm.member
        out.append(
            {
                "member_id": str(member.id) if member is not None else None,
                "display_name": tm.display_name,
                "village_unit": member.village_unit if member is not None else "",
                **_member_staff_dict(member, notes),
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
) -> dict[str, Any]:
    """Build the batched, privacy-enforced Participant Sheet projection for a festival."""
    festival_modules = list(festival.modules.all().order_by("display_order", "name"))
    scoped_module = _resolve_module_filter(festival_modules, module_filter)
    module_filter_supplied = bool(module_filter and str(module_filter).strip())

    parsed_cat_id = _try_parse_uuid(category_id) if category_id else None
    cat_filter_invalid = bool(category_id and str(category_id).strip() and parsed_cat_id is None)

    is_staff_view = _is_staff_viewer(actor, festival, scoped_module=scoped_module)
    locked_cat_ids = locked_category_ids_for_sheet(festival)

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
            status__in=ACTIVE_STATUSES,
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
            if member.village_unit.strip():
                villages_set.add(member.village_unit.strip())
            player_name = member.full_name
            if is_staff_view:
                partner_team = (
                    (reg.requested_partner_name or "Looking for a partner")
                    if reg.needs_partner
                    else ""
                )
            else:
                partner_team = "Looking for a partner" if reg.needs_partner else ""
            village_unit = member.village_unit
            members_public = [
                {
                    "member_id": str(member.id),
                    "display_name": member.full_name,
                    "village_unit": member.village_unit,
                }
            ]
            member_villages = [member.village_unit]
            team_members: list[TeamMember] = []
        else:
            team = reg.team
            team_members = list(team.members.all()) if team is not None else []
            for tm in team_members:
                if tm.member is not None and tm.member.village_unit.strip():
                    villages_set.add(tm.member.village_unit.strip())
            sep = " & " if cat.entry_type == EventCategory.EntryType.DOUBLES else ", "
            member_names = sep.join(tm.display_name for tm in team_members if tm.display_name)
            player_name = (team.name if team is not None and team.name else "") or member_names
            partner_team = member_names or (team.name if team is not None else "")
            village_unit = _team_village_summary(team_members)
            members_public = [
                {
                    "member_id": str(tm.member_id) if tm.member_id is not None else None,
                    "display_name": tm.display_name,
                    "village_unit": tm.member.village_unit if tm.member is not None else "",
                }
                for tm in team_members
            ]
            member_villages = [
                tm.member.village_unit for tm in team_members if tm.member is not None
            ]

        if module_filter_supplied and (scoped_module is None or mod.id != scoped_module.id):
            continue
        if cat_filter_invalid or (parsed_cat_id is not None and cat.id != parsed_cat_id):
            continue
        if village_needle:
            village_haystack = [village_unit, *member_villages]
            if not any(village_needle in v.casefold() for v in village_haystack if v):
                continue

        if query_needle:
            search_parts = [
                player_name,
                partner_team,
                village_unit,
                mod.display_name,
                mod.name_hi,
                cat.display_name,
                cat.name_hi,
                *(m["display_name"] for m in members_public),
                *(m["village_unit"] for m in members_public),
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
            "partner_team": partner_team,
            "village_unit": village_unit,
            "status": reg.status,
            "status_label": reg.get_status_display(),
            "seed_number": reg.seed_number,
            "needs_partner": bool(reg.needs_partner),
            "is_locked_for_draw": is_locked,
            "pending_edits_count": pending_count,
            "members": members_public,
        }
        if is_staff_view:
            if reg.member is not None:
                row["staff_fields"] = _member_staff_dict(reg.member, reg.notes or "")
            else:
                row["staff_fields"] = _team_staff_summary(team_members, reg.notes or "")
                row["staff_members"] = _team_member_staff_list(team_members, reg.notes or "")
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
            "public_intake_open": festival.public_intake_open,
        },
        "is_staff_view": is_staff_view,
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
        fallback_village = reg.member.village_unit
    else:
        team = reg.team
        team_members = list(team.members.all()) if team is not None else []
        sep = " & " if cat.entry_type == EventCategory.EntryType.DOUBLES else ", "
        partner_team = sep.join(tm.display_name for tm in team_members if tm.display_name) or (
            team.name if team is not None else ""
        )
        fallback_name = team.name if team is not None else ""
        fallback_village = _team_village_summary(team_members)

    return {
        "full_name": target_member.full_name if target_member is not None else fallback_name,
        "village_unit": (
            target_member.village_unit if target_member is not None else fallback_village
        ),
        "category_id": str(cat.id),
        "category_name": cat.display_name,
        "category_name_hi": cat.name_hi,
        "entry_type": cat.entry_type,
        "partner_name": partner_team,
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
        if target_cat.max_participants:
            active_cnt = dup_qs.count()
            if active_cnt >= target_cat.max_participants:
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
    reason = str(reason_note or "").strip()
    if len(reason) > 500:
        raise ParticipantSheetError("reason_note_too_long", http_status=400)
    if not cleaned_changes and not reason:
        raise ParticipantSheetError("empty_suggestion", http_status=400)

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

    results: list[dict[str, Any]] = []
    for s in suggestions:
        target_cat_id = (s.proposed_changes or {}).get("category_id")
        target_cat = target_cats_by_id.get(str(target_cat_id)) if target_cat_id else None
        results.append(
            _build_staff_suggestion_payload(
                s,
                target_cat=target_cat,
                locked_cat_ids=locked_cat_ids,
            )
        )

    return {"counts": counts, "results": results}


def _build_staff_suggestion_payload(
    s: RegistrationEditSuggestion,
    *,
    target_cat: EventCategory | None,
    locked_cat_ids: set[uuid.UUID],
) -> dict[str, Any]:
    reg = s.registration
    cat = reg.category
    mod = cat.module
    return {
        "id": str(s.id),
        "reference_code": s.reference_code,
        "status": s.status,
        "registration_id": str(reg.id),
        "player_name": _registration_player_name(reg, s.before_snapshot),
        "module_id": str(mod.id),
        "activity_name": mod.display_name,
        "activity_name_hi": mod.name_hi,
        "category_id": str(cat.id),
        "category_name": cat.display_name,
        "category_name_hi": cat.name_hi,
        "target_category_name": target_cat.display_name if target_cat is not None else "",
        "target_category_name_hi": target_cat.name_hi if target_cat is not None else "",
        "target_member_id": str(s.target_member_id) if s.target_member_id else None,
        "target_member_name": s.target_member.full_name if s.target_member else "",
        "before_snapshot": s.before_snapshot or {},
        "proposed_changes": s.proposed_changes or {},
        "current_live_values": _live_values_for_staff(reg, s.target_member),
        "reason_note": s.reason_note,
        "submitter_name": s.submitter_name,
        "submitter_phone": s.submitter_phone,
        "submitted_by_member_id": (
            str(s.submitted_by_member_id) if s.submitted_by_member_id else None
        ),
        "submitted_by_member_name": (
            s.submitted_by_member.full_name if s.submitted_by_member else ""
        ),
        "is_locked_for_draw": (
            cat.id in locked_cat_ids or (target_cat is not None and target_cat.id in locked_cat_ids)
        ),
        "reviewed_by_name": s.reviewed_by.full_name if s.reviewed_by else "",
        "reviewed_at": s.reviewed_at,
        "review_note": s.review_note,
        "created_at": s.created_at,
    }


def _serialize_staff_suggestion_item(s: RegistrationEditSuggestion) -> dict[str, Any]:
    target_cat_id = (s.proposed_changes or {}).get("category_id")
    target_cat = None
    if target_cat_id:
        target_cat = EventCategory.objects.filter(
            id=_try_parse_uuid(target_cat_id), module__festival=s.festival
        ).first()
    locked_cat_ids = locked_category_ids_for_sheet(s.festival)
    return _build_staff_suggestion_payload(
        s,
        target_cat=target_cat,
        locked_cat_ids=locked_cat_ids,
    )


def _refresh_team_name_after_member_rename(
    reg: EventRegistration,
    renamed_member: MemberProfile,
    old_name: str,
    new_name: str,
) -> tuple[str, str] | None:
    """Update auto-derived Doubles/Team names after a member rename without altering club names."""
    team = reg.team
    if team is None or not old_name or not new_name or old_name == new_name:
        return None
    old_team_name = team.name or ""
    if not old_team_name:
        return None

    team_members = list(team.members.select_related("member"))
    sep = " & " if reg.category.entry_type == EventCategory.EntryType.DOUBLES else ", "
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
        team.save(update_fields=["name", "updated_at"])
        return old_team_name, team.name
    return None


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

    reg = EventRegistration.objects.select_for_update(of=("self",)).get(
        pk=suggestion.registration_id
    )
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

    changes = dict(suggestion.proposed_changes or {})
    now_iso = _now_iso()
    audit_changes: dict[str, Any] = {
        "reference_code": suggestion.reference_code,
        "registration_id": str(reg.id),
    }

    target_cat_id = changes.get("category_id")
    is_withdraw = bool(changes.get("withdraw"))
    cap_overridden = False
    reg_changed = False
    reg_stamps = dict(reg.field_updated_at or {})
    reg_before = {
        "status": reg.status,
        "category_id": str(reg.category_id),
        "needs_partner": bool(reg.needs_partner),
        "requested_partner_name": reg.requested_partner_name,
    }

    if target_cat_id and not is_withdraw:
        target_cat, cap_overridden = _validate_category_move(
            suggestion.festival,
            reg,
            str(target_cat_id),
            check_caps=True,
            override_cap=override_cap,
        )
        if target_cat is not None:
            reg.category = target_cat
            reg_stamps["category_id"] = now_iso
            reg_changed = True
            if reg.team_id is not None:
                team = reg.team
                team.category = target_cat
                team.save(update_fields=["category", "updated_at"])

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
        if "full_name" in member_diff and reg.team_id is not None:
            team_rename = _refresh_team_name_after_member_rename(
                reg,
                member_to_update,
                str(member_before["full_name"] or "").strip(),
                str(member_to_update.full_name or "").strip(),
            )
            if team_rename is not None:
                audit_changes["team_name"] = list(team_rename)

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
