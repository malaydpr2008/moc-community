"""Spec 023: Public intake, smart routing, staff review/merge, pairing & verification summary."""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone

from accounts.models import MemberProfile, community_today, derive_age_group
from accounts.services import auto_approval
from accounts.services.family import people_of_account
from accounts.services.guests import (
    CLAIM_ALPHABET,
    create_guest_profile,
    generate_claim_code,
)
from accounts.services.member_import import _key as normalize_text_key
from accounts.services.name_match import Card, card_of, why_alike
from accounts.services.phones import normalize_phone
from core.history import diff, record
from events.models import (
    ActivityModule,
    Draw,
    EventCategory,
    EventInfo,
    EventRegistration,
    Festival,
    Match,
    PerformanceEntry,
    RegistrationEditSuggestion,
    RegistrationRequest,
    TalentNomination,
    Team,
    TeamMember,
)
from events.permissions import can_manage_festival
from events.services import draws, eligibility, entry_photos
from events.services.caps import (
    BUCKETS,
    counts_toward_limit,
    evaluate_member_combined_caps,
    evaluate_selection_caps,
    is_cultural_module,
    place_limit,
)
from events.services.final_lists import need_unlocked
from events.services.pairing import carry_from_repeated, carry_into_pair
from events.services.partner_requests import settle_partner_requests

ACTIVE_STATUSES = (EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN)
IDENTITY_MERGE_FIELDS = (
    "full_name",
    "father_or_spouse_name",
    "gender",
    "date_of_birth",
    "approx_age",
    "village_unit",
    "district",
    "phone",
)
DATE_INPUT_FORMATS = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y")
TEAM_ENTRY_TYPES = (EventCategory.EntryType.TEAM, EventCategory.EntryType.GROUP)
MAX_TEAM_PLAYERS = 30

# Whether people can send the form now (spec 032 FR-029).
OPEN = "OPEN"
NOT_YET = "NOT_YET"
LATE = "LATE"  # Late requests only: staff decide about each one.
CLOSED = "CLOSED"


class IntakeError(Exception):
    """Domain error carrying a machine code, HTTP status hint, and safe details."""

    def __init__(self, code: str, *, http_status: int = 400, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status
        self.params = params


# A sign-up that went to a person who was already here, without staff (ADR 0008).
SAME_PERSON = "same_person"


def joined_someone_known(req: RegistrationRequest) -> bool:
    return any(w.get("code") == SAME_PERSON for w in req.warnings or [] if isinstance(w, dict))


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def generate_reference_code() -> str:
    for _ in range(30):
        suffix = "".join(secrets.choice(CLAIM_ALPHABET) for _ in range(6))
        code = f"DIG-{suffix}"
        if not RegistrationRequest.objects.filter(reference_code=code).exists():
            return code
    raise RuntimeError("Unable to generate a unique entry reference code.")


def parse_dob(raw: Any) -> date | None:
    """Parse strict calendar date (rejecting impossible dates like 31-09-2000 or future dates)."""
    if raw in (None, ""):
        return None
    if isinstance(raw, datetime):
        parsed = raw.date()
    elif isinstance(raw, date):
        parsed = raw
    else:
        text = str(raw).strip()
        if not text:
            return None
        parsed = None
        for fmt in DATE_INPUT_FORMATS:
            try:
                parsed = datetime.strptime(text, fmt).date()
                break
            except ValueError:
                continue
        if parsed is None:
            raise IntakeError("invalid_date_of_birth")
    if parsed > community_today() or parsed.year < 1900:
        raise IntakeError("invalid_date_of_birth")
    return parsed


def is_category_locked(category: EventCategory) -> bool:
    if Draw.objects.filter(category=category, state=Draw.State.LOCKED).exists():
        return True
    return eligibility.draw_made(category)


def locked_category_ids_for_festival(festival: Festival) -> set[uuid.UUID]:
    """Batch equivalent of is_category_locked() for all categories in a festival (3 queries)."""
    locked: set[uuid.UUID] = set(
        Draw.objects.filter(
            category__module__festival=festival,
            state=Draw.State.LOCKED,
        ).values_list("category_id", flat=True)
    )
    locked.update(
        Match.objects.filter(category__module__festival=festival).values_list(
            "category_id", flat=True
        )
    )
    locked.update(
        PerformanceEntry.objects.filter(category__module__festival=festival).values_list(
            "category_id", flat=True
        )
    )
    return locked


@dataclass(frozen=True)
class MemberMatchIndex:
    """Pre-indexed active member profiles for O(1) duplicate matching across a batch of requests."""

    by_phone: dict[str, list[MemberProfile]]
    by_name: dict[str, list[MemberProfile]]


def build_member_match_index() -> MemberMatchIndex:
    """Load active member profiles once and index by phone and normalized full_name."""
    by_phone: dict[str, list[MemberProfile]] = {}
    by_name: dict[str, list[MemberProfile]] = {}
    for m in MemberProfile.objects.filter(deleted_at__isnull=True).only(
        "id",
        "full_name",
        "father_or_spouse_name",
        "village_unit",
        "district",
        "phone",
        "date_of_birth",
        "approx_age",
        "gender",
        "user_id",
    ):
        if m.phone:
            by_phone.setdefault(m.phone, []).append(m)
        name_k = normalize_text_key(m.full_name)
        if name_k:
            by_name.setdefault(name_k, []).append(m)
    return MemberMatchIndex(by_phone=by_phone, by_name=by_name)


def intake_state(festival: Festival, *, now: datetime | None = None) -> str:
    """Whether the form is open, not open yet, taking late requests only, or closed.

    Who may see an unpublished event at all is decided by the views.
    """
    if festival.status in (
        Festival.Status.COMPLETED,
        Festival.Status.ARCHIVED,
    ):
        return CLOSED
    if festival.lists_locked:
        return LATE  # ADR 0017: people can still ask, and an Admin decides.
    if not festival.public_intake_open:
        # Closed by an organizer after it was open: a late person can still ask.
        return LATE if festival.status == Festival.Status.REGISTRATION_CLOSED else CLOSED
    current = now or timezone.now()
    if festival.entries_open_at is not None and current < festival.entries_open_at:
        return NOT_YET
    return OPEN


def module_intake_state(
    festival: Festival, module: ActivityModule, *, now: datetime | None = None
) -> str:
    """The same for one game; its own last date comes before the event's."""
    state = intake_state(festival, now=now)
    if state in (CLOSED, NOT_YET):
        return state
    if module.live_status != ActivityModule.LiveStatus.UPCOMING or not module.on_entry_form:
        return CLOSED
    if state == LATE:
        return LATE
    closes_at = module.entries_close_at or festival.entries_close_at
    return LATE if closes_at is not None and closes_at <= (now or timezone.now()) else OPEN


def module_is_registration_closed(
    festival: Festival,
    module: ActivityModule,
    *,
    now: datetime | None = None,
) -> bool:
    """Return True when registration for a module is closed (module deadline overrides festival)."""
    return module_intake_state(festival, module, now=now) != OPEN


def taken_places(category: EventCategory) -> int:
    """Entries that use a place. Players still looking for a team do not."""
    active = EventRegistration.objects.filter(category=category, status__in=ACTIVE_STATUSES)
    if category.entry_type in TEAM_ENTRY_TYPES:
        active = active.filter(needs_partner=False)
    return active.count()


def public_coordinators_for_module(
    contacts: list[dict[str, Any]],
    module_id: uuid.UUID | str,
) -> list[dict[str, Any]]:
    """Filter EventInfo contacts for a module, stripping phone unless show_phone is True."""
    mod_str = str(module_id)
    out: list[dict[str, Any]] = []
    for raw in contacts:
        if not isinstance(raw, dict):
            continue
        raw_mod_ids = raw.get("module_ids") or []
        mod_ids = [str(x) for x in raw_mod_ids if x]
        if mod_ids and mod_str not in mod_ids:
            continue
        show_phone = raw.get("show_phone") is True
        out.append(
            {
                "name": str(raw.get("name") or ""),
                "name_hi": str(raw.get("name_hi") or ""),
                "role": str(raw.get("role") or ""),
                "role_hi": str(raw.get("role_hi") or ""),
                "village_unit": str(raw.get("village_unit") or ""),
                "village_unit_hi": str(raw.get("village_unit_hi") or ""),
                # Constitution II: phone is public strictly with explicit opt-in.
                "phone": str(raw.get("phone") or "") if show_phone else "",
                "show_phone": show_phone,
            }
        )
    return out


def normalize_intake_prompts(raw_prompts: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_prompts, list):
        return []
    out: list[dict[str, Any]] = []
    for p in raw_prompts:
        if not isinstance(p, dict):
            continue
        key = str(p.get("key") or "").strip()
        if not key:
            continue
        kind = str(p.get("kind") or "text").lower()
        choices_out: list[dict[str, str]] = []
        if kind == "choice" and isinstance(p.get("choices"), list):
            for c in p["choices"]:
                if not isinstance(c, dict):
                    continue
                val = str(c.get("value") or "").strip()
                if not val:
                    continue
                choices_out.append(
                    {
                        "value": val,
                        "label": str(c.get("label") or ""),
                        "label_hi": str(c.get("label_hi") or ""),
                    }
                )
        out.append(
            {
                "key": key,
                "label": str(p.get("label") or ""),
                "label_hi": str(p.get("label_hi") or ""),
                "kind": "choice" if kind == "choice" else "text",
                "choices": choices_out,
                "required": bool(p.get("required", False)),
                "is_public": bool(p.get("is_public", False)),
            }
        )
    return out


def build_intake_options(festival: Festival) -> dict[str, Any]:
    """Build public intake options payload for a published event (zero private data)."""
    now = timezone.now()
    active_counts = {
        str(row["category_id"]): row["cnt"]
        for row in EventRegistration.objects.filter(
            category__module__festival=festival,
            status__in=ACTIVE_STATUSES,
        )
        .exclude(category__entry_type__in=TEAM_ENTRY_TYPES, needs_partner=True)
        .values("category_id")
        .annotate(cnt=Count("id"))
    }
    locked_ids = locked_category_ids_for_festival(festival)
    info = EventInfo.objects.filter(festival=festival).only("contacts").first()
    contacts = list(info.contacts) if (info and isinstance(info.contacts, list)) else []

    modules_out: list[dict[str, Any]] = []
    for mod in festival.modules.filter(on_entry_form=True).order_by("display_order", "name"):
        cats_out = []
        for cat in mod.categories.all().order_by("created_at", "name"):
            has_modular = (
                cat.age_min is not None or cat.age_max is not None or bool(cat.module_signature)
            )
            div = cat.division if not has_modular else None
            age_min = cat.age_min if cat.age_min is not None else (div.age_min if div else None)
            age_max = cat.age_max if cat.age_max is not None else (div.age_max if div else None)
            gender_filter = cat.gender_filter or (div.gender if div else "")
            cats_out.append(
                {
                    "id": cat.id,
                    "name": cat.name,
                    "name_hi": cat.name_hi,
                    "entry_type": cat.entry_type,
                    "age_min": age_min,
                    "age_max": age_max,
                    "age_group_filter": cat.age_group_filter,
                    "gender_filter": gender_filter,
                    "registration_open": cat.registration_open,
                    "is_locked": cat.id in locked_ids,
                    "max_participants": place_limit(cat),
                    "active_count": active_counts.get(str(cat.id), 0),
                }
            )
        modules_out.append(
            {
                "id": mod.id,
                "name": mod.name,
                "name_hi": mod.name_hi,
                "kind": mod.kind,
                "template_type": mod.template_type,
                "is_cultural": is_cultural_module(mod),
                "live_status": mod.live_status,
                "entries_close_at": mod.entries_close_at,
                "is_registration_closed": module_is_registration_closed(festival, mod, now=now),
                "intake_state": module_intake_state(festival, mod, now=now),
                "counts_toward_cap": counts_toward_limit(mod),
                "intake_prompts": normalize_intake_prompts(mod.intake_prompts),
                "rules_declaration_required": mod.rules_declaration_required,
                "rules_declaration_text": mod.rules_declaration_text,
                "rules_declaration_text_hi": mod.rules_declaration_text_hi,
                "coordinators": public_coordinators_for_module(contacts, mod.id),
                "categories": cats_out,
            }
        )
    return {
        "festival": {
            "id": festival.id,
            "slug": festival.slug,
            "title": festival.title,
            "title_hi": festival.title_hi,
            "start_date": festival.start_date,
            "end_date": festival.end_date,
            "venue": festival.venue,
            "venue_hi": festival.venue_hi,
            "public_intake_open": festival.public_intake_open,
            "max_sports_per_person": festival.max_sports_per_person,
            "max_cultural_per_person": festival.max_cultural_per_person,
            "max_total_per_person": festival.max_total_per_person,
            "entries_open_at": festival.entries_open_at,
            "entries_close_at": festival.entries_close_at,
            "intake_state": intake_state(festival, now=now),
            "organizer_name": festival.organizer_name,
            "organizer_name_hi": festival.organizer_name_hi,
        },
        "modules": modules_out,
        "age_on": festival.start_date or community_today(),
    }


def validate_module_intake_extras(
    module: ActivityModule,
    raw_item: dict[str, Any],
    *,
    now_iso: str,
    enforce_required: bool = True,
) -> tuple[dict[str, str], bool, str | None]:
    """Validate custom intake prompts and mandatory rules declaration for one activity.

    Corrections pass ``enforce_required=False``: answers given are still checked, but nothing is
    demanded again from someone who has already entered.
    """
    raw_responses = raw_item.get("custom_responses")
    provided = raw_responses if isinstance(raw_responses, dict) else {}
    cleaned: dict[str, str] = {}

    for prompt in normalize_intake_prompts(module.intake_prompts):
        key = prompt["key"]
        raw_val = provided.get(key)
        val = "" if raw_val is None else str(raw_val).strip()
        if not val:
            if prompt["required"] and enforce_required:
                raise IntakeError(
                    "intake_prompt_required",
                    http_status=400,
                    module_id=str(module.id),
                    prompt_key=key,
                )
            continue
        if len(val) > 200:
            raise IntakeError(
                "invalid_intake_prompt_value",
                http_status=400,
                module_id=str(module.id),
                prompt_key=key,
            )
        if prompt["kind"] == "choice":
            allowed_values = {c["value"] for c in prompt["choices"]}
            if val not in allowed_values:
                raise IntakeError(
                    "invalid_intake_prompt_value",
                    http_status=400,
                    module_id=str(module.id),
                    prompt_key=key,
                )
        cleaned[key] = val

    accepted = raw_item.get("rules_declaration_accepted") is True
    if module.rules_declaration_required and enforce_required and not accepted:
        raise IntakeError(
            "rules_declaration_required",
            http_status=400,
            module_id=str(module.id),
        )
    accepted_at = now_iso if accepted else None
    return cleaned, accepted, accepted_at


def _norm_phone_pair(raw: str | None) -> tuple[str, str, bool]:
    """Return (normalized_e164, raw_trimmed_on_error, is_valid)."""
    text = str(raw or "").strip()
    if not text:
        return "", "", True
    norm = normalize_phone(text)
    if norm is None:
        return "", text[:40], False
    return norm, "", True


def find_member_matches(
    *,
    full_name: str,
    father_or_spouse_name: str = "",
    village_unit: str = "",
    phone: str = "",
    exclude_member_id: Any = None,
    require_name_match: bool = False,
    limit: int = 8,
    index: MemberMatchIndex | None = None,
) -> list[dict[str, Any]]:
    """Find probable existing participants using normalized Devanagari/English matching."""
    name_k = normalize_text_key(full_name)
    father_k = normalize_text_key(father_or_spouse_name)
    village_k = normalize_text_key(village_unit)
    norm_phone = normalize_phone(phone) if phone else ""
    if norm_phone is None:
        norm_phone = ""

    if not name_k and (require_name_match or not norm_phone):
        return []

    seen_pks: set[Any] = set()
    pool: list[MemberProfile] = []
    if index is not None:
        if norm_phone:
            for m in index.by_phone.get(norm_phone, ()):
                if exclude_member_id and m.pk == exclude_member_id:
                    continue
                if m.pk not in seen_pks:
                    seen_pks.add(m.pk)
                    pool.append(m)
        if name_k:
            for m in index.by_name.get(name_k, ()):
                if exclude_member_id and m.pk == exclude_member_id:
                    continue
                if m.pk not in seen_pks:
                    seen_pks.add(m.pk)
                    pool.append(m)
    else:
        qs = MemberProfile.objects.filter(deleted_at__isnull=True)
        if exclude_member_id:
            qs = qs.exclude(pk=exclude_member_id)

        # T067/T105/T112: load exact phone hits unconditionally, and scan all active profiles
        # when matching by name (matching member_import.py) so neither >200 common-first-token pools
        # nor NFC/NFD Devanagari differences can miss duplicates.
        if norm_phone:
            for m in qs.filter(phone=norm_phone)[:50]:
                if m.pk not in seen_pks:
                    seen_pks.add(m.pk)
                    pool.append(m)
        if name_k:
            for m in qs.only(
                "id",
                "full_name",
                "full_name_hi",
                "father_or_spouse_name",
                "village_unit",
                "village_unit_hi",
                "district",
                "phone",
                "email",
                "date_of_birth",
                "approx_age",
                "gender",
                "user_id",
            ):
                if m.pk not in seen_pks:
                    seen_pks.add(m.pk)
                    pool.append(m)
    if not pool:
        return []

    # Spec 033 FR-014: the same name in Hindi or English letters, or spelled a little differently.
    asked = Card(ref=None, name=full_name, father=father_or_spouse_name, village=village_unit)
    candidates: list[dict[str, Any]] = []
    for member in pool:
        reasons: list[str] = []
        m_name = normalize_text_key(member.full_name)
        m_father = normalize_text_key(member.father_or_spouse_name)
        m_village = normalize_text_key(member.village_unit)
        name_matched = bool(name_k and m_name == name_k)
        if require_name_match and not name_matched:
            continue
        if norm_phone and member.phone == norm_phone:
            reasons.append("phone")
        if name_matched:
            if father_k and m_father and father_k == m_father:
                reasons.append("name_father")
            elif village_k and m_village and village_k == m_village:
                reasons.append("name_village")
            elif (
                (father_k and m_father and father_k != m_father)
                and (village_k and m_village and village_k != m_village)
                and "phone" not in reasons
            ):
                # Distinct father AND distinct village with no phone match -> likely namesake
                continue
            else:
                reasons.append("name")
        else:
            alike = why_alike(asked, card_of(member))
            # A like name in the same village with another phone is too weak to hold a sign-up:
            # staff still see that pair on the people page.
            other_phone = bool(norm_phone and member.phone and member.phone != norm_phone)
            if alike == "father" or (alike == "village" and not other_phone):
                reasons.append("name_like")
        if reasons:
            candidates.append({"member": member, "reasons": reasons})

    candidates.sort(
        key=lambda c: (
            0
            if ("phone" in c["reasons"] or "name_father" in c["reasons"])
            else (1 if "name_village" in c["reasons"] else 2),
            c["member"].full_name.lower(),
        )
    )
    return candidates[:limit]


def _matching_waiting_request_modules(
    festival: Festival,
    *,
    full_name: str,
    father_or_spouse_name: str = "",
    village_unit: str = "",
    phone: str = "",
) -> list[ActivityModule]:
    """Return distinct modules from pending WAITING requests matching this identity.

    Uses the same namesake-isolation rule as ``member_import.py``: distinct father OR
    distinct village with no phone match never block each other.
    """
    name_k = normalize_text_key(full_name)
    father_k = normalize_text_key(father_or_spouse_name)
    village_k = normalize_text_key(village_unit)
    norm_phone = normalize_phone(phone) if phone else ""
    if norm_phone is None:
        norm_phone = ""
    if not name_k and not norm_phone:
        return []

    cat_ids: set[str] = set()
    waiting_qs = RegistrationRequest.objects.filter(
        festival=festival, status=RegistrationRequest.Status.WAITING
    ).only("full_name", "father_or_spouse_name", "village_unit", "phone", "items")
    for req in waiting_qs:
        r_name = normalize_text_key(req.full_name)
        r_father = normalize_text_key(req.father_or_spouse_name)
        r_village = normalize_text_key(req.village_unit)
        phone_matched = bool(norm_phone and req.phone == norm_phone)
        name_matched = bool(name_k and r_name == name_k)
        if not phone_matched:
            if not name_matched:
                continue
            if (father_k and r_father and father_k != r_father) or (
                village_k and r_village and village_k != r_village
            ):
                continue
        for item in req.items or []:
            cid = item.get("category_id") if isinstance(item, dict) else None
            if cid:
                cat_ids.add(str(cid))

    if not cat_ids:
        return []
    return list(
        ActivityModule.objects.filter(festival=festival, categories__id__in=cat_ids).distinct()
    )


def _same_person_is_waiting(
    festival: Festival, *, full_name: str, father_or_spouse_name: str, village_unit: str, phone: str
) -> bool:
    """Spec 032: this person already has a request that staff have not decided.

    The name must match, so a family that shares one phone is not mixed up.
    """
    name_k = normalize_text_key(full_name)
    father_k = normalize_text_key(father_or_spouse_name)
    village_k = normalize_text_key(village_unit)
    for req in RegistrationRequest.objects.filter(
        festival=festival, status=RegistrationRequest.Status.WAITING
    ).only("full_name", "father_or_spouse_name", "village_unit", "phone"):
        if normalize_text_key(req.full_name) != name_k:
            continue
        if phone and req.phone == phone:
            return True
        r_father = normalize_text_key(req.father_or_spouse_name)
        r_village = normalize_text_key(req.village_unit)
        if (father_k and r_father and father_k != r_father) or (
            village_k and r_village and village_k != r_village
        ):
            continue
        return True
    return False


def _check_required_details(
    *,
    request_type: str,
    father_or_spouse_name: str,
    village_unit: str,
    phone: str,
    submitted_by_phone: str,
    dob: date | None,
    approx_age: int | None,
    gender: str,
    categories: list[EventCategory],
) -> None:
    """FR-022: what staff need to know who it is. Age and gender only where a group needs them."""
    if request_type == RegistrationRequest.RequestType.CORRECTION:
        return
    missing: list[str] = []
    if not father_or_spouse_name:
        missing.append("father_or_spouse_name")
    if not village_unit:
        missing.append("village_unit")
    if not phone and not submitted_by_phone:
        missing.append("phone")
    for category in categories:
        codes = _category_age_eligibility(
            dob=dob, approx_age=approx_age, gender=gender, category=category
        )
        if "missing_dob" in codes and "age" not in missing:
            missing.append("age")
        if "missing_gender" in codes and "gender" not in missing:
            missing.append("gender")
    if missing:
        raise IntakeError("details_required", http_status=400, fields=missing)


def _team_of_item(
    raw_item: dict[str, Any], category: EventCategory, *, own_name: str
) -> dict[str, Any]:
    """FR-014: "I have a team" (its name and players) or "Find me a team"."""
    if category.entry_type not in TEAM_ENTRY_TYPES:
        return {"team_mode": "NONE", "team_name": "", "team_players": []}
    mode = str(raw_item.get("team_mode") or "").upper()
    if mode != "HAVE_TEAM":
        return {"team_mode": "FIND_TEAM", "team_name": "", "team_players": []}
    name = str(raw_item.get("team_name") or "").strip()[:120]
    players: list[str] = []
    # The person signing up is the captain already; listed again they would be charged twice.
    seen: set[str] = {normalize_text_key(own_name)}
    for raw in raw_item.get("team_players") or []:
        player = str(raw or "").strip()[:150]
        key = normalize_text_key(player)
        if player and key not in seen:
            seen.add(key)
            players.append(player)
    if not name:
        raise IntakeError("team_name_required", category_id=str(category.id))
    if not players:
        raise IntakeError("team_players_required", category_id=str(category.id))
    if len(players) > MAX_TEAM_PLAYERS:
        raise IntakeError("team_too_big", category_id=str(category.id), limit=MAX_TEAM_PLAYERS)
    return {"team_mode": "HAVE_TEAM", "team_name": name, "team_players": players}


def _category_age_eligibility(
    *,
    dob: date | None,
    approx_age: int | None,
    gender: str,
    category: EventCategory,
) -> list[str]:
    """Return warning codes for a candidate participant against one EventCategory."""
    temp = MemberProfile(date_of_birth=dob, approx_age=approx_age, gender=gender or "")
    fit = eligibility.fits(temp, category)
    codes: list[str] = []
    if "age" in fit.unknown:
        codes.append("missing_dob")
    if "age" in fit.problems:
        codes.append("age_mismatch")
    if "gender" in fit.unknown:
        codes.append("missing_gender")
    if "gender" in fit.problems:
        codes.append("gender_mismatch")
    return codes


def evaluate_intake(
    *,
    festival: Festival,
    request_type: str,
    full_name: str,
    father_or_spouse_name: str = "",
    gender: str = "",
    date_of_birth: date | None = None,
    approx_age: int | None = None,
    village_unit: str = "",
    district: str = "",
    phone_raw_input: str = "",
    submitted_by_phone_raw_input: str = "",
    items_input: list[dict[str, Any]] | None = None,
    member: MemberProfile | None = None,
    email: str = "",
) -> dict[str, Any]:
    """Validate and classify a public intake submission into AUTO_ADDED vs WAITING."""
    phone_norm, phone_raw, phone_ok = _norm_phone_pair(phone_raw_input)
    sub_phone_norm, sub_phone_raw, sub_phone_ok = _norm_phone_pair(submitted_by_phone_raw_input)

    warnings: list[dict[str, Any]] = []
    if not phone_ok:
        warnings.append({"code": "invalid_phone", "field": "phone"})
    if not sub_phone_ok:
        warnings.append({"code": "invalid_phone", "field": "submitted_by_phone"})
    if request_type != RegistrationRequest.RequestType.NEW:
        warnings.append({"code": "request_type_needs_review"})

    matches = find_member_matches(
        full_name=full_name,
        father_or_spouse_name=father_or_spouse_name,
        village_unit=village_unit,
        phone=phone_norm,
        exclude_member_id=member.pk if member is not None else None,
        limit=5,
    )
    if member is not None:
        # Signed in: we know who it is. Only a card that is surely the same person matters.
        matches = [m for m in matches if len(m["reasons"]) > 1 or "name_father" in m["reasons"]]
    # ADR 0008: the birth date and enough other details agree, so no staff are needed to say who
    # it is. Limits and entries are still checked, now with what this person already has.
    known = None
    if member is None and request_type == RegistrationRequest.RequestType.NEW:
        known = auto_approval.person_already_here(
            Card(
                ref=None,
                name=full_name,
                father=father_or_spouse_name,
                village=village_unit,
                phone=phone_norm or sub_phone_norm,
                gender=gender,
                born=date_of_birth,
                email=email,
            )
        )
    if known is not None:
        matches = [{"member": known, "reasons": ["birth_date"]}]
    if matches and known is None:
        warnings.append({"code": "possible_duplicate", "count": len(matches)})
    elif request_type == RegistrationRequest.RequestType.NEW and _same_person_is_waiting(
        festival,
        full_name=full_name,
        father_or_spouse_name=father_or_spouse_name,
        village_unit=village_unit,
        phone=phone_norm,
    ):
        warnings.append({"code": "already_waiting"})

    items_input = items_input or []
    cat_ids = [item["category_id"] for item in items_input if item.get("category_id")]
    categories = {
        str(c.id): c
        for c in EventCategory.objects.filter(
            module__festival=festival, id__in=cat_ids
        ).select_related("module", "division")
    }

    _check_required_details(
        request_type=request_type,
        father_or_spouse_name=father_or_spouse_name,
        village_unit=village_unit,
        phone=phone_norm or phone_raw,
        submitted_by_phone=sub_phone_norm or sub_phone_raw,
        dob=date_of_birth,
        approx_age=approx_age,
        gender=gender,
        categories=list(categories.values()),
    )

    is_late = False
    normalized_items: list[dict[str, Any]] = []
    resolved_categories: list[tuple[dict[str, Any], EventCategory]] = []
    seen_cat_ids: set[str] = set()
    now_dt = timezone.now()
    now_iso = _now_iso()

    for raw_item in items_input:
        cat_id = str(raw_item.get("category_id") or "")
        if cat_id in seen_cat_ids:
            continue
        category = categories.get(cat_id)
        if category is None:
            raise IntakeError("category_not_found")
        seen_cat_ids.add(cat_id)

        if request_type != RegistrationRequest.RequestType.CORRECTION:
            state = module_intake_state(festival, category.module, now=now_dt)
            if state in (CLOSED, NOT_YET):
                raise IntakeError(
                    "activity_registration_closed",
                    http_status=409,
                    module_id=str(category.module_id),
                )
            if state == LATE:
                is_late = True

        custom_responses, rules_accepted, rules_accepted_at = validate_module_intake_extras(
            category.module,
            raw_item,
            now_iso=now_iso,
            enforce_required=request_type != RegistrationRequest.RequestType.CORRECTION,
        )

        partner_mode = str(raw_item.get("partner_mode") or "NONE").upper()
        partner_name = str(raw_item.get("partner_name") or "").strip()[:150]
        p_phone_norm, p_phone_raw, p_phone_ok = _norm_phone_pair(raw_item.get("partner_phone"))
        perf_title = str(raw_item.get("performance_title") or "").strip()[:200]

        if category.entry_type == EventCategory.EntryType.DOUBLES:
            if partner_mode == "NAMED" and not partner_name:
                raise IntakeError("partner_name_required")
            if partner_mode not in {"NAMED", "LOOKING"}:
                partner_mode = "LOOKING"
        else:
            partner_mode = "NONE"
            partner_name = ""
            p_phone_norm = ""
            p_phone_raw = ""
            p_phone_ok = True

        team = _team_of_item(raw_item, category, own_name=full_name)

        item_warnings: list[str] = []
        if not category.registration_open:
            item_warnings.append("category_closed")
            warnings.append({"code": "category_closed", "category_id": cat_id})
        if is_category_locked(category):
            item_warnings.append("bracket_locked")
            warnings.append({"code": "bracket_locked", "category_id": cat_id})
        if not p_phone_ok:
            item_warnings.append("partner_phone_invalid")
            warnings.append({"code": "partner_phone_invalid", "category_id": cat_id})

        elig_warnings = _category_age_eligibility(
            dob=date_of_birth,
            approx_age=approx_age,
            gender=gender,
            category=category,
        )
        if known is not None and eligibility.my_entry(known, category) is not None:
            elig_warnings.append("already_entered")
        for code in elig_warnings:
            item_warnings.append(code)
            warnings.append({"code": code, "category_id": cat_id})

        if partner_mode == "NAMED" and partner_name:
            partner_matches = find_member_matches(
                full_name=partner_name,
                village_unit=village_unit,
                phone=p_phone_norm,
                limit=1,
            )
            if partner_matches:
                matched_partner = partner_matches[0]["member"]
                # Whoever still looks for a partner here can be linked, with their own entry.
                already_in = (
                    EventRegistration.objects.filter(category=category, status__in=ACTIVE_STATUSES)
                    .filter(Q(member=matched_partner) | Q(team__members__member=matched_partner))
                    .exclude(member=matched_partner, needs_partner=True)
                    .exists()
                )
                if already_in:
                    item_warnings.append("partner_already_entered")
                    warnings.append({"code": "partner_already_entered", "category_id": cat_id})
                else:
                    # Spec 033 FR-013: staff link the partner's card, so nobody gets a second one.
                    item_warnings.append("partner_maybe_known")
                    warnings.append({"code": "partner_maybe_known", "category_id": cat_id})

        if team["team_mode"] == "HAVE_TEAM":
            item_warnings.append("team_needs_review")
            warnings.append({"code": "team_needs_review", "category_id": cat_id})

        limit = place_limit(category)
        if limit is not None and team["team_mode"] != "FIND_TEAM":
            if taken_places(category) >= limit:
                item_warnings.append("category_full")
                warnings.append({"code": "category_full", "category_id": cat_id})

        item_dict = {
            "category_id": cat_id,
            "module_label": category.module.display_name,
            "module_label_hi": category.module.name_hi,
            "category_label": category.display_name,
            "category_label_hi": category.name_hi,
            "partner_mode": partner_mode,
            "partner_name": partner_name,
            "partner_phone": p_phone_norm,
            "partner_phone_raw": p_phone_raw,
            **team,
            "performance_title": perf_title,
            "custom_responses": custom_responses,
            "rules_declaration_accepted": rules_accepted,
            "rules_declaration_accepted_at": rules_accepted_at,
            "warnings": item_warnings,
        }
        normalized_items.append(item_dict)
        resolved_categories.append((item_dict, category))

    if request_type == RegistrationRequest.RequestType.NEW and not normalized_items:
        raise IntakeError("no_activities_selected")

    if resolved_categories and not festival.is_casual_bucket:
        incoming_modules = [cat.module for _, cat in resolved_categories]
        sel_caps = evaluate_selection_caps(festival, incoming_modules)
        if not sel_caps["ok"]:
            violation = sel_caps["violations"][0]
            raise IntakeError(
                "entry_limit_exceeded",
                http_status=400,
                bucket=violation["bucket"],
                selected=violation["selected"],
                limit=violation["limit"],
            )
        if member is not None:
            own = evaluate_member_combined_caps(festival, member, incoming_modules)
            if not own["ok"]:
                violation = own["violations"][0]
                raise IntakeError(
                    "entry_limit_exceeded",
                    http_status=400,
                    bucket=violation["bucket"],
                    selected=violation["combined"],
                    limit=violation["limit"],
                )

        waiting_modules = _matching_waiting_request_modules(
            festival,
            full_name=full_name,
            father_or_spouse_name=father_or_spouse_name,
            village_unit=village_unit,
            phone=phone_norm,
        )
        cap_warnings_by_bucket: dict[str, dict[str, Any]] = {}
        if matches:
            for match in matches:
                comb = evaluate_member_combined_caps(
                    festival,
                    match["member"],
                    incoming_modules,
                    extra_existing_modules=waiting_modules,
                )
                for violation in comb["violations"]:
                    bucket = violation["bucket"]
                    prev = cap_warnings_by_bucket.get(bucket)
                    if prev is None or violation["combined"] > prev["combined"]:
                        cap_warnings_by_bucket[bucket] = violation
        elif waiting_modules:
            comb = evaluate_member_combined_caps(
                festival,
                None,
                incoming_modules,
                extra_existing_modules=waiting_modules,
            )
            for violation in comb["violations"]:
                cap_warnings_by_bucket[violation["bucket"]] = violation
        for bucket in BUCKETS:
            if bucket in cap_warnings_by_bucket:
                warnings.append(cap_warnings_by_bucket[bucket])

    if is_late:
        warnings.append({"code": "late_request"})

    can_auto_add = (
        request_type == RegistrationRequest.RequestType.NEW
        and len(normalized_items) > 0
        and len(warnings) == 0
    )
    if known is not None and not can_auto_add:
        warnings.append({"code": "possible_duplicate", "count": 1})

    return {
        "phone": phone_norm,
        "phone_raw": phone_raw,
        "submitted_by_phone": sub_phone_norm,
        "submitted_by_phone_raw": sub_phone_raw,
        "items": normalized_items,
        "resolved_categories": resolved_categories,
        "warnings": warnings,
        "can_auto_add": can_auto_add,
        "known": known if can_auto_add else None,
        "is_late": is_late,
    }


def _create_registration_for_item(
    *,
    category: EventCategory,
    member: MemberProfile,
    item: dict[str, Any],
    actor: MemberProfile | None,
    partner_member: MemberProfile | None = None,
    player_members: dict[int, MemberProfile] | None = None,
) -> EventRegistration | None:
    """Create one EventRegistration (skipping silently if member is already active here)."""
    already = (
        EventRegistration.objects.filter(category=category, status__in=ACTIVE_STATUSES)
        .filter(Q(member=member) | Q(team__members__member=member))
        .exists()
    )
    if already:
        return None

    now = _now_iso()
    perf_title = str(item.get("performance_title") or "")[:200]
    partner_mode = str(item.get("partner_mode") or "NONE").upper()
    partner_name = str(item.get("partner_name") or "").strip()[:150]
    raw_custom = item.get("custom_responses")
    custom_responses = (
        {str(k): str(v) for k, v in raw_custom.items() if v is not None}
        if isinstance(raw_custom, dict)
        else {}
    )
    rules_accepted_at: datetime | None = None
    accepted_at_raw = item.get("rules_declaration_accepted_at")
    if accepted_at_raw:
        try:
            rules_accepted_at = datetime.fromisoformat(str(accepted_at_raw).replace("Z", "+00:00"))
        except ValueError:
            rules_accepted_at = timezone.now()
    elif item.get("rules_declaration_accepted") is True:
        rules_accepted_at = timezone.now()

    if category.entry_type == EventCategory.EntryType.DOUBLES:
        looking = (
            EventRegistration.objects.filter(
                category=category,
                status__in=ACTIVE_STATUSES,
                member=partner_member,
                needs_partner=True,
            ).first()
            if partner_mode == "NAMED" and partner_member is not None
            else None
        )
        if looking is not None and actor is not None:
            own = EventRegistration.objects.create(
                category=category,
                member=member,
                status=EventRegistration.Status.REGISTERED,
                needs_partner=True,
                performance_title=perf_title,
                custom_intake_responses=custom_responses,
                rules_declaration_accepted_at=rules_accepted_at,
                registered_by=actor,
                version=1,
                field_updated_at={"status": now},
            )
            return combine_pair(
                category, registration_a_id=own.pk, registration_b_id=looking.pk, actor=actor
            )
        if partner_mode == "NAMED" and (partner_member is not None or partner_name):
            p_label = partner_member.full_name if partner_member is not None else partner_name
            team = Team.objects.create(
                category=category,
                name=f"{member.full_name} & {p_label}"[:120],
                captain_member=member,
            )
            TeamMember.objects.create(team=team, member=member)
            # Spec 033 FR-013: a partner gets a card, so their limit is counted. The
            # phone they gave is on that card, which only staff see.
            TeamMember.objects.create(
                team=team,
                member=partner_member
                or create_guest_profile(
                    full_name=partner_name, phone=str(item.get("partner_phone") or "")
                ),
            )
            return EventRegistration.objects.create(
                category=category,
                team=team,
                status=EventRegistration.Status.REGISTERED,
                performance_title=perf_title,
                custom_intake_responses=custom_responses,
                rules_declaration_accepted_at=rules_accepted_at,
                registered_by=actor,
                version=1,
                field_updated_at={"status": now},
            )
        return EventRegistration.objects.create(
            category=category,
            member=member,
            status=EventRegistration.Status.REGISTERED,
            needs_partner=True,
            requested_partner_name=partner_name,
            performance_title=perf_title,
            custom_intake_responses=custom_responses,
            rules_declaration_accepted_at=rules_accepted_at,
            registered_by=actor,
            version=1,
            field_updated_at={"status": now},
        )

    if category.entry_type in TEAM_ENTRY_TYPES:
        if item.get("team_mode") != "HAVE_TEAM":
            # "Find me a team": a player without a team, never a team of one.
            return EventRegistration.objects.create(
                category=category,
                member=member,
                status=EventRegistration.Status.REGISTERED,
                needs_partner=True,
                performance_title=perf_title,
                custom_intake_responses=custom_responses,
                rules_declaration_accepted_at=rules_accepted_at,
                registered_by=actor,
                version=1,
                field_updated_at={"status": now},
            )
        team = Team.objects.create(
            category=category,
            name=str(item.get("team_name") or member.full_name)[:120],
            captain_member=member,
        )
        TeamMember.objects.create(team=team, member=member)
        for index, player_name in enumerate(item.get("team_players") or []):
            linked = (player_members or {}).get(index)
            TeamMember.objects.create(
                team=team,
                # Like players staff type in (spec 031 FR-005): a card they can claim later.
                member=linked or create_guest_profile(full_name=str(player_name)[:150]),
            )
        return EventRegistration.objects.create(
            category=category,
            team=team,
            status=EventRegistration.Status.REGISTERED,
            performance_title=perf_title,
            custom_intake_responses=custom_responses,
            rules_declaration_accepted_at=rules_accepted_at,
            registered_by=actor,
            version=1,
            field_updated_at={"status": now},
        )

    return EventRegistration.objects.create(
        category=category,
        member=member,
        status=EventRegistration.Status.REGISTERED,
        performance_title=perf_title,
        custom_intake_responses=custom_responses,
        rules_declaration_accepted_at=rules_accepted_at,
        registered_by=actor,
        version=1,
        field_updated_at={"status": now},
    )


def _find_replay(festival: Festival, idempotency_key: str) -> RegistrationRequest | None:
    # Match permanent DB constraint unique_intake_idempotency_per_festival.
    if not idempotency_key:
        return None
    return RegistrationRequest.objects.filter(
        festival=festival, idempotency_key=idempotency_key
    ).first()


def _own_details(member: MemberProfile, data: dict[str, Any]) -> dict[str, Any]:
    """FR-023: a signed-in person's own profile comes first; the form fills what it lacks."""
    out = dict(data)
    out["full_name"] = member.full_name or data.get("full_name")
    for field in ("father_or_spouse_name", "gender", "village_unit", "district", "phone"):
        out[field] = getattr(member, field) or data.get(field) or ""
    out["date_of_birth"] = member.date_of_birth or data.get("date_of_birth")
    out["approx_age"] = member.approx_age or data.get("approx_age")
    out["is_on_behalf"] = False
    return out


def people_to_register(festival: Festival, account: MemberProfile) -> list[dict[str, Any]]:
    """Spec 038: the signed-in person and their linked children, with what their cards lack."""
    people = [person for person, _ in people_of_account(account)]
    ids = [p.pk for p in people]
    entered: dict[Any, set[Any]] = {pk: set() for pk in ids}
    entries = EventRegistration.objects.filter(
        category__module__festival=festival, status__in=eligibility.ACTIVE
    )
    for pk, category_id in entries.filter(member__in=ids).values_list("member", "category"):
        entered[pk].add(category_id)
    for pk, category_id in entries.filter(team__members__member__in=ids).values_list(
        "team__members__member", "category"
    ):
        if pk in entered:
            entered[pk].add(category_id)
    day = festival.start_date or community_today()
    out = []
    for person in people:
        age = eligibility.effective_age(person, day)
        lacks = {
            "full_name": not person.full_name,
            "father_or_spouse_name": not person.father_or_spouse_name,
            "village_unit": not person.village_unit,
            "phone": not person.phone,
            "age": age is None,
            "gender": not person.gender,
        }
        out.append(
            {
                "member_id": person.pk,
                "is_me": person.pk == account.pk,
                "full_name": person.full_name,
                "full_name_hi": person.full_name_hi,
                "village_unit": person.village_unit,
                "village_unit_hi": person.village_unit_hi,
                "gender": person.gender,
                "age": age,
                "missing": [field for field, empty in lacks.items() if empty],
                "entered_category_ids": sorted(entered[person.pk], key=str),
            }
        )
    return out


def submit_intake(
    *,
    festival: Festival,
    data: dict[str, Any],
    member: MemberProfile | None = None,
    actor: MemberProfile | None = None,
) -> tuple[RegistrationRequest, bool]:
    """Save one public sign-up. Returns ``(request, is_replay)``.

    ``member`` is the signed-in person signing up themselves, or a child linked to them; then
    ``actor`` is the parent. The event's row stays locked while
    limits are checked and the sign-up is saved, so two people cannot take the last place and a
    repeated tap finds the first sign-up (FR-018, FR-019).
    """
    idempotency_key = str(data.get("idempotency_key") or "").strip()[:64]
    existing = _find_replay(festival, idempotency_key)
    if existing is not None:
        return existing, True
    try:
        with transaction.atomic():
            locked = Festival.objects.select_for_update().get(pk=festival.pk)
            existing = _find_replay(locked, idempotency_key)
            if existing is not None:
                return existing, True
            return _save_intake(locked, data, idempotency_key, member, actor or member), False
    except IntegrityError:
        existing = _find_replay(festival, idempotency_key)
        if existing is not None:
            return existing, True
        raise


def _save_intake(
    festival: Festival,
    data: dict[str, Any],
    idempotency_key: str,
    member: MemberProfile | None,
    actor: MemberProfile | None,
) -> RegistrationRequest:
    state = intake_state(festival)
    if state == NOT_YET:
        opens_at = festival.entries_open_at
        raise IntakeError(
            "intake_not_open_yet",
            http_status=403,
            opens_at=opens_at.isoformat() if opens_at else None,
        )
    if state == CLOSED:
        raise IntakeError("intake_closed", http_status=403)

    request_type = str(data.get("request_type") or RegistrationRequest.RequestType.NEW)
    if request_type == RegistrationRequest.RequestType.CORRECTION:
        member = None  # Staff compare a correction with the list by hand.
    if member is not None:
        data = _own_details(member, data)
        request_type = RegistrationRequest.RequestType.NEW

    dob = parse_dob(data.get("date_of_birth"))
    approx_age = data.get("approx_age")
    if approx_age is not None and not (1 <= int(approx_age) <= 120):
        raise IntakeError("invalid_approx_age")
    full_name = str(data.get("full_name") or "").strip()[:150]
    if not full_name:
        raise IntakeError("full_name_required")

    is_on_behalf = bool(data.get("is_on_behalf", False))
    person: dict[str, Any] = {
        "full_name": full_name,
        "father_or_spouse_name": str(data.get("father_or_spouse_name") or "").strip()[:150],
        "gender": str(data.get("gender") or "").strip(),
        "date_of_birth": dob,
        "approx_age": int(approx_age) if approx_age is not None else None,
        "village_unit": str(data.get("village_unit") or "").strip()[:120],
        "district": str(data.get("district") or "").strip()[:120],
    }
    evaluated = evaluate_intake(
        festival=festival,
        request_type=request_type,
        phone_raw_input=str(data.get("phone") or ""),
        submitted_by_phone_raw_input=(
            str(data.get("submitted_by_phone") or "") if is_on_behalf else ""
        ),
        items_input=list(data.get("items") or []),
        member=member,
        email=str(data.get("email") or "").strip().casefold(),
        **person,
    )
    if member is not None and not any(
        eligibility.my_entry(member, category) is None
        for _, category in evaluated["resolved_categories"]
    ):
        raise IntakeError("already_entered", http_status=409)
    if str(data.get("website") or "").strip():
        # FR-021: the hidden box was filled, by a robot or by a phone's automatic filling.
        # Nobody is told a false "done": it is kept for staff to look at.
        evaluated["warnings"].append({"code": "robot_check"})
        evaluated["can_auto_add"] = False
        evaluated["known"] = None

    now = _now_iso()
    known: MemberProfile | None = evaluated["known"]
    # Only for the card this sign-up makes itself, never for one it is matched with (ADR 0005).
    email = str(data.get("email") or "").strip().lower() if member is None and not known else ""
    created_reg_ids: list[str] = []
    status_val = RegistrationRequest.Status.WAITING
    entrant = member or known
    if known is not None:
        # For staff: nobody looked at this. The person's own card is left as it was.
        evaluated["warnings"].append({"code": SAME_PERSON})
    if evaluated["can_auto_add"]:
        if entrant is None:
            entrant = MemberProfile.objects.create(
                user=None,
                **person,
                age_group=derive_age_group(dob) if dob else "",
                # A child often has no phone: the parent's number is on the card, for staff.
                phone=evaluated["phone"] or evaluated["submitted_by_phone"],
                email=email,
                is_guest_profile=True,
                directory_opt_in=False,
                claim_code=generate_claim_code(),
                version=1,
                field_updated_at={"full_name": now},
            )
        for item_dict, category in evaluated["resolved_categories"]:
            reg = _create_registration_for_item(
                category=category, member=entrant, item=item_dict, actor=actor
            )
            if reg is not None:
                created_reg_ids.append(str(reg.id))
        status_val = RegistrationRequest.Status.AUTO_ADDED

    req = RegistrationRequest.objects.create(
        festival=festival,
        reference_code=generate_reference_code(),
        request_type=request_type,
        status=status_val,
        **person,
        phone=evaluated["phone"],
        phone_raw=evaluated["phone_raw"],
        is_on_behalf=is_on_behalf,
        submitted_by_name=(
            str(data.get("submitted_by_name") or "").strip()[:150] if is_on_behalf else ""
        ),
        submitted_by_phone=evaluated["submitted_by_phone"],
        submitted_by_phone_raw=evaluated["submitted_by_phone_raw"],
        email=email,
        items=evaluated["items"],
        correction_note=str(data.get("correction_note") or "").strip()[:1000],
        warnings=evaluated["warnings"],
        matched_member=entrant,
        created_registration_ids=created_reg_ids,
        idempotency_key=idempotency_key,
        is_late=evaluated["is_late"],
        version=1,
        field_updated_at={"status": now},
    )
    if member is not None:
        locked_member = MemberProfile.objects.select_for_update().get(pk=member.pk)
        filled = any(
            getattr(locked_member, f) in ("", None) and getattr(req, f) not in ("", None)
            for f in IDENTITY_MERGE_FIELDS
        )
        if filled:
            _apply_field_choices(locked_member, req, {}, now)

    if status_val == RegistrationRequest.Status.AUTO_ADDED:
        record(
            actor,
            "intake.auto_added",
            "intake",
            req.pk,
            req.full_name,
            {
                "reference_code": req.reference_code,
                "registrations_count": len(created_reg_ids),
                **({"known_person": True} if known is not None else {}),
            },
        )
    return req


def _assert_may_decide(
    actor: MemberProfile, request_id: uuid.UUID | str, override_cap: bool
) -> None:
    festival = Festival.objects.filter(registration_requests=request_id).first()
    if festival is None:
        return
    need_unlocked(actor, festival)
    if override_cap and not can_manage_festival(actor, festival.pk):
        raise IntakeError("override_cap_forbidden", http_status=403)


def _lock_and_check_version(
    request_id: uuid.UUID | str,
    *,
    allowed_statuses: set[str],
    base_version: int | None = None,
) -> RegistrationRequest:
    req = (
        RegistrationRequest.objects.select_for_update(of=("self",))
        .select_related("festival", "reviewed_by", "matched_member")
        .get(pk=request_id)
    )
    if req.status not in allowed_statuses or (
        base_version is not None and req.version != base_version
    ):
        raise IntakeError(
            "already_reviewed",
            http_status=409,
            reviewed_by_name=req.reviewed_by.full_name if req.reviewed_by else "",
            reviewed_at=req.reviewed_at.isoformat() if req.reviewed_at else None,
            current_status=req.status,
        )
    return req


def _snapshot_member(member: MemberProfile) -> dict[str, Any]:
    return {f: getattr(member, f) for f in IDENTITY_MERGE_FIELDS}


def _apply_field_choices(
    member: MemberProfile,
    req: RegistrationRequest,
    field_choices: dict[str, str],
    now_iso: str,
) -> dict[str, Any]:
    before = _snapshot_member(member)
    timestamps = dict(member.field_updated_at or {})
    dob_changed = False
    for field in IDENTITY_MERGE_FIELDS:
        incoming_val = getattr(req, field)
        choice = field_choices.get(field)
        if choice == "incoming":
            if field in ("date_of_birth", "approx_age") and incoming_val is None:
                continue
            if field == "full_name" and not str(incoming_val or "").strip():
                continue
            if field == "phone" and not str(incoming_val or "").strip() and member.phone:
                continue
            setattr(member, field, incoming_val)
            timestamps[field] = now_iso
            if field == "date_of_birth":
                dob_changed = True
        elif (
            choice is None
            and getattr(member, field) in ("", None)
            and incoming_val not in ("", None)
        ):
            # Fill blanks safely even when caller omitted an explicit choice.
            setattr(member, field, incoming_val)
            timestamps[field] = now_iso
            if field == "date_of_birth":
                dob_changed = True
    if member.date_of_birth and (dob_changed or not member.age_group):
        member.age_group = derive_age_group(member.date_of_birth)
        timestamps["age_group"] = now_iso
    member.version += 1
    member.field_updated_at = timestamps
    member.save()
    return diff(before, _snapshot_member(member))


def _linked_players(
    req: RegistrationRequest,
    cats: dict[str, EventCategory],
    links: dict[str, dict[str, str]],
    *,
    override_cap: bool,
) -> tuple[dict[str, dict[int, MemberProfile]], bool]:
    """The people staff picked for the names in a team sign-up; each keeps to the limits."""
    out: dict[str, dict[int, MemberProfile]] = {}
    over_cap = False
    seen: set[tuple[str, Any]] = set()
    for cid, chosen in links.items():
        category = cats.get(str(cid))
        if category is None:
            continue
        for raw_index, member_id in (chosen or {}).items():
            player = MemberProfile.objects.filter(pk=member_id, deleted_at__isnull=True).first()
            if player is None:
                raise IntakeError("partner_not_found", http_status=400)
            if (str(cid), player.pk) in seen or eligibility.my_entry(player, category) is not None:
                raise IntakeError(
                    "already_entered",
                    http_status=409,
                    category_id=str(cid),
                    partner_member_id=str(player.pk),
                    name=player.full_name,
                )
            seen.add((str(cid), player.pk))
            if not req.festival.is_casual_bucket:
                caps = evaluate_member_combined_caps(
                    req.festival, player, [category.module], exclude_request_id=req.pk
                )
                if not caps["ok"]:
                    if not override_cap:
                        violation = caps["violations"][0]
                        raise IntakeError(
                            "entry_limit_exceeded",
                            http_status=409,
                            name=player.full_name,
                            bucket=violation["bucket"],
                            current=violation["current"],
                            combined=violation["combined"],
                            limit=violation["limit"],
                        )
                    over_cap = True
            out.setdefault(str(cid), {})[int(raw_index)] = player
    return out, over_cap


@transaction.atomic
def approve_request(
    request_id: uuid.UUID | str,
    *,
    actor: MemberProfile,
    base_version: int | None = None,
    category_ids: list[str] | None = None,
    partner_links: dict[str, str] | None = None,
    allow_non_new: bool = False,
    review_note: str = "",
    override_cap: bool = False,
    player_links: dict[str, dict[str, str]] | None = None,
    confirm_draw_made: bool = False,
) -> RegistrationRequest:
    _assert_may_decide(actor, request_id, override_cap)
    req = _lock_and_check_version(
        request_id,
        allowed_statuses={RegistrationRequest.Status.WAITING},
        base_version=base_version,
    )
    if req.request_type != RegistrationRequest.RequestType.NEW and not allow_non_new:
        raise IntakeError("use_merge_or_correction", http_status=400)
    selected_set = {str(x) for x in category_ids} if category_ids is not None else None
    items = [
        item
        for item in (req.items or [])
        if selected_set is None or str(item.get("category_id")) in selected_set
    ]
    cats = {
        str(c.id): c
        for c in EventCategory.objects.filter(
            module__festival=req.festival,
            id__in=[i.get("category_id") for i in items if i.get("category_id")],
        ).select_related("module")
    }
    locked_ids = [cid for cid, cat in cats.items() if is_category_locked(cat)]
    if locked_ids and not confirm_draw_made:
        raise IntakeError("bracket_locked", http_status=409, category_ids=locked_ids)

    cap_overridden = False
    if cats and not req.festival.is_casual_bucket:
        # Someone who signed up while signed in is already known.
        sel_caps = evaluate_member_combined_caps(
            req.festival,
            req.matched_member,
            [cat.module for cat in cats.values()],
            exclude_request_id=req.pk,
        )
        if not sel_caps["ok"]:
            if not override_cap:
                violation = sel_caps["violations"][0]
                raise IntakeError(
                    "entry_limit_exceeded",
                    http_status=409,
                    bucket=violation["bucket"],
                    current=violation["current"],
                    combined=violation["combined"],
                    limit=violation["limit"],
                )
            cap_overridden = True

    links = partner_links or {}
    partner_members_by_cat: dict[str, MemberProfile] = {}
    for item in items:
        cid = str(item.get("category_id"))
        cat = cats.get(cid)
        if cat is None or not links.get(cid):
            continue
        partner_member = MemberProfile.objects.filter(
            pk=links[cid], deleted_at__isnull=True
        ).first()
        if partner_member is None:
            raise IntakeError("partner_not_found", http_status=400)
        entries_here = EventRegistration.objects.filter(
            category=cat, status__in=ACTIVE_STATUSES
        ).filter(Q(member=partner_member) | Q(team__members__member=partner_member))
        # Whoever looks for a partner here becomes the pair with the entry they have.
        looks_here = entries_here.filter(member=partner_member, needs_partner=True).exists()
        if not looks_here and entries_here.exists():
            raise IntakeError(
                "already_entered",
                http_status=409,
                category_id=cid,
                partner_member_id=str(partner_member.pk),
            )
        if not looks_here and not req.festival.is_casual_bucket:
            partner_caps = evaluate_member_combined_caps(
                req.festival, partner_member, [cat.module], exclude_request_id=req.pk
            )
            if not partner_caps["ok"]:
                if not override_cap:
                    violation = partner_caps["violations"][0]
                    raise IntakeError(
                        "entry_limit_exceeded",
                        http_status=409,
                        bucket=violation["bucket"],
                        current=violation["current"],
                        combined=violation["combined"],
                        limit=violation["limit"],
                    )
                cap_overridden = True
        partner_members_by_cat[cid] = partner_member

    team_players, players_over_cap = _linked_players(
        req, cats, player_links or {}, override_cap=override_cap
    )
    cap_overridden = cap_overridden or players_over_cap

    now_iso = _now_iso()
    member = req.matched_member or MemberProfile.objects.create(
        user=None,
        full_name=req.full_name,
        father_or_spouse_name=req.father_or_spouse_name,
        gender=req.gender,
        date_of_birth=req.date_of_birth,
        approx_age=req.approx_age,
        age_group=derive_age_group(req.date_of_birth) if req.date_of_birth else "",
        village_unit=req.village_unit,
        district=req.district,
        phone=req.phone or req.submitted_by_phone,
        email=req.email,
        is_guest_profile=True,
        directory_opt_in=False,
        claim_code=generate_claim_code(),
        added_by=actor,
        version=1,
        field_updated_at={"full_name": now_iso},
    )
    created_ids: list[str] = []
    for item in items:
        cid = str(item.get("category_id"))
        cat = cats.get(cid)
        if cat is None:
            continue
        reg = _create_registration_for_item(
            category=cat,
            member=member,
            item=item,
            actor=actor,
            partner_member=partner_members_by_cat.get(cid),
            player_members=team_players.get(cid),
        )
        if reg is not None:
            created_ids.append(str(reg.id))

    req.status = RegistrationRequest.Status.APPROVED
    req.matched_member = member
    req.created_registration_ids = created_ids
    req.reviewed_by = actor
    req.reviewed_at = timezone.now()
    req.review_note = review_note[:300]
    req.version += 1
    req.field_updated_at = {**(req.field_updated_at or {}), "status": now_iso}
    req.save()
    audit_changes: dict[str, Any] = {
        "reference_code": req.reference_code,
        "registrations_count": len(created_ids),
    }
    if cap_overridden:
        audit_changes["override_cap"] = True
    if locked_ids:
        audit_changes["after_draw"] = True
    record(
        actor,
        "intake.approved",
        "intake",
        req.pk,
        req.full_name,
        audit_changes,
    )
    return req


def _remove_entry(reg: EventRegistration, *, actor: MemberProfile) -> None:
    try:
        draws.remove_registration(reg, actor=actor)
    except draws.DrawError as exc:
        if exc.code == "bracket_locked":
            raise IntakeError(
                "bracket_locked", http_status=409, match_ids=exc.params.get("match_ids", [])
            ) from exc
        raise IntakeError(exc.code, http_status=400) from exc


def _carry_repeated_entry(
    repeated: EventRegistration, kept: EventRegistration, person: MemberProfile
) -> None:
    """Before a repeated entry is removed, hand what it holds to the kept one."""
    carry_from_repeated(repeated, kept, person.full_name)
    RegistrationEditSuggestion.objects.filter(registration=repeated).update(registration=kept)


@transaction.atomic
def merge_request(
    request_id: uuid.UUID | str,
    *,
    actor: MemberProfile,
    target_member_id: uuid.UUID | str,
    field_choices: dict[str, str] | None = None,
    add_items: bool = True,
    base_version: int | None = None,
    review_note: str = "",
    override_cap: bool = False,
    player_links: dict[str, dict[str, str]] | None = None,
    confirm_draw_made: bool = False,
) -> RegistrationRequest:
    _assert_may_decide(actor, request_id, override_cap)
    req = _lock_and_check_version(
        request_id,
        allowed_statuses={
            RegistrationRequest.Status.WAITING,
            RegistrationRequest.Status.AUTO_ADDED,
        },
        base_version=base_version,
    )
    target = MemberProfile.objects.select_for_update().get(
        pk=target_member_id, deleted_at__isnull=True
    )
    now_iso = _now_iso()
    old_guest = req.matched_member if req.status == RegistrationRequest.Status.AUTO_ADDED else None
    created_ids = list(req.created_registration_ids or [])
    transfer_regs: list[EventRegistration] = []

    if old_guest is not None and old_guest.pk != target.pk:
        transfer_regs = list(
            EventRegistration.objects.filter(pk__in=created_ids).select_related(
                "team", "category__module"
            )
        )
        for reg in transfer_regs:
            if is_category_locked(reg.category) and not confirm_draw_made:
                raise IntakeError(
                    "bracket_locked",
                    http_status=409,
                    category_ids=[str(reg.category_id)],
                )
        cats = {}
        incoming_modules = [reg.category.module for reg in transfer_regs]
    elif add_items and req.status == RegistrationRequest.Status.WAITING:
        cat_ids = [i.get("category_id") for i in (req.items or []) if i.get("category_id")]
        cats = {
            str(c.id): c
            for c in EventCategory.objects.filter(
                module__festival=req.festival, id__in=cat_ids
            ).select_related("module")
        }
        locked_ids = [cid for cid, cat in cats.items() if is_category_locked(cat)]
        if locked_ids and not confirm_draw_made:
            raise IntakeError("bracket_locked", http_status=409, category_ids=locked_ids)
        incoming_modules = [cat.module for cat in cats.values()]
    else:
        cats = {}
        incoming_modules = []

    cap_overridden = False
    if incoming_modules and not req.festival.is_casual_bucket:
        comb = evaluate_member_combined_caps(
            req.festival, target, incoming_modules, exclude_request_id=req.pk
        )
        if not comb["ok"]:
            if not override_cap:
                violation = comb["violations"][0]
                raise IntakeError(
                    "entry_limit_exceeded",
                    http_status=409,
                    bucket=violation["bucket"],
                    current=violation["current"],
                    combined=violation["combined"],
                    limit=violation["limit"],
                )
            cap_overridden = True

    team_players, players_over_cap = _linked_players(
        req, cats, player_links or {}, override_cap=override_cap
    )
    cap_overridden = cap_overridden or players_over_cap
    changes = _apply_field_choices(target, req, field_choices or {}, now_iso)

    if old_guest is not None and old_guest.pk != target.pk:
        removed_ids: set[str] = set()
        kept_ids: list[uuid.UUID] = []
        for reg in transfer_regs:
            reg_id_str = str(reg.pk)
            if reg.member_id == old_guest.pk:
                dup = (
                    EventRegistration.objects.filter(
                        category_id=reg.category_id, status__in=ACTIVE_STATUSES
                    )
                    .filter(Q(member=target) | Q(team__members__member=target))
                    .exclude(pk=reg.pk)
                    .first()
                )
                if dup is not None:
                    _carry_repeated_entry(reg, dup, old_guest)
                    kept_ids.append(dup.pk)
                    _remove_entry(reg, actor=actor)
                    removed_ids.add(reg_id_str)
                else:
                    reg.member = target
                    reg.version += 1
                    reg.save(update_fields=["member", "version", "updated_at"])
            elif reg.team is not None:
                kept = (
                    EventRegistration.objects.filter(
                        category_id=reg.category_id, status__in=ACTIVE_STATUSES
                    )
                    .filter(Q(member=target) | Q(team__members__member=target))
                    .exclude(pk=reg.pk)
                    .first()
                )
                if kept is not None:
                    _carry_repeated_entry(reg, kept, old_guest)
                    kept_ids.append(kept.pk)
                    _remove_entry(reg, actor=actor)
                    removed_ids.add(reg_id_str)
                    continue
                TeamMember.objects.filter(team=reg.team, member=old_guest).update(member=target)
                update_team_fields = ["updated_at"]
                if reg.team.captain_member_id == old_guest.pk:
                    reg.team.captain_member = target
                    update_team_fields.append("captain_member")
                if old_guest.full_name and old_guest.full_name in reg.team.name:
                    reg.team.name = reg.team.name.replace(old_guest.full_name, target.full_name, 1)[
                        :120
                    ]
                    update_team_fields.append("name")
                reg.team.save(update_fields=update_team_fields)
        if removed_ids:
            created_ids = [cid for cid in created_ids if cid not in removed_ids]
        RegistrationEditSuggestion.objects.filter(
            target_member=old_guest, registration__in=[*created_ids, *kept_ids]
        ).update(target_member=target)
        has_other_activity = (
            EventRegistration.objects.filter(member=old_guest).exists()
            or TeamMember.objects.filter(member=old_guest).exists()
        )
        if not has_other_activity and old_guest.is_guest_profile and old_guest.user_id is None:
            TalentNomination.objects.filter(linked_member=old_guest).update(linked_member=target)
            old_guest.deleted_at = timezone.now()
            old_guest.claim_code = None
            old_guest.version += 1
            old_guest.save(update_fields=["deleted_at", "claim_code", "version", "updated_at"])
    elif add_items:
        for item in req.items or []:
            cat = cats.get(str(item.get("category_id")))
            if cat is None:
                continue
            reg = _create_registration_for_item(
                category=cat,
                member=target,
                item=item,
                actor=actor,
                player_members=team_players.get(str(cat.id)),
            )
            if reg is not None:
                created_ids.append(str(reg.id))

    req.status = RegistrationRequest.Status.MERGED
    req.matched_member = target
    req.created_registration_ids = created_ids
    req.reviewed_by = actor
    req.reviewed_at = timezone.now()
    req.review_note = review_note[:300]
    req.version += 1
    req.field_updated_at = {**(req.field_updated_at or {}), "status": now_iso}
    req.save()
    merge_changes: dict[str, Any] = {
        "reference_code": req.reference_code,
        "fields_changed": changes,
    }
    if cap_overridden:
        merge_changes["override_cap"] = True
    record(
        actor,
        "intake.merged",
        "intake",
        req.pk,
        target.full_name,
        merge_changes,
    )
    return req


@transaction.atomic
def apply_correction(
    request_id: uuid.UUID | str,
    *,
    actor: MemberProfile,
    target_member_id: uuid.UUID | str,
    field_choices: dict[str, str] | None = None,
    add_category_ids: list[str] | None = None,
    remove_registration_ids: list[str] | None = None,
    base_version: int | None = None,
    review_note: str = "",
    override_cap: bool = False,
    confirm_draw_made: bool = False,
) -> RegistrationRequest:
    _assert_may_decide(actor, request_id, override_cap)
    req = _lock_and_check_version(
        request_id,
        allowed_statuses={RegistrationRequest.Status.WAITING},
        base_version=base_version,
    )
    target = MemberProfile.objects.select_for_update().get(
        pk=target_member_id, deleted_at__isnull=True
    )
    now_iso = _now_iso()

    # Check removals first so locked brackets fail loudly before mutating anything.
    for reg_id in remove_registration_ids or []:
        reg = (
            EventRegistration.objects.select_related("category__module")
            .filter(
                pk=reg_id,
                category__module__festival=req.festival,
            )
            .filter(Q(member=target) | Q(team__members__member=target))
            .first()
        )
        if reg is None:
            raise IntakeError("registration_not_found", http_status=404)
        _remove_entry(reg, actor=actor)

    to_add_ids = (
        {str(x) for x in add_category_ids}
        if add_category_ids is not None
        else {str(i.get("category_id")) for i in (req.items or []) if i.get("category_id")}
    )
    cats = {
        str(c.id): c
        for c in EventCategory.objects.filter(
            module__festival=req.festival, id__in=to_add_ids
        ).select_related("module")
    }
    locked_add = [cid for cid, cat in cats.items() if is_category_locked(cat)]
    if locked_add and not confirm_draw_made:
        raise IntakeError("bracket_locked", http_status=409, category_ids=locked_add)

    cap_overridden = False
    if cats and not req.festival.is_casual_bucket:
        comb = evaluate_member_combined_caps(
            req.festival,
            target,
            [cat.module for cat in cats.values()],
            exclude_request_id=req.pk,
        )
        if not comb["ok"]:
            if not override_cap:
                violation = comb["violations"][0]
                raise IntakeError(
                    "entry_limit_exceeded",
                    http_status=409,
                    bucket=violation["bucket"],
                    current=violation["current"],
                    combined=violation["combined"],
                    limit=violation["limit"],
                )
            cap_overridden = True

    changes = _apply_field_choices(target, req, field_choices or {}, now_iso)
    created_ids: list[str] = []
    item_by_cat = {str(i.get("category_id")): i for i in (req.items or [])}
    for cid, cat in cats.items():
        reg = _create_registration_for_item(
            category=cat,
            member=target,
            item=item_by_cat.get(cid, {"category_id": cid, "partner_mode": "NONE"}),
            actor=actor,
        )
        if reg is not None:
            created_ids.append(str(reg.id))

    req.status = RegistrationRequest.Status.APPROVED
    req.matched_member = target
    req.created_registration_ids = created_ids
    req.reviewed_by = actor
    req.reviewed_at = timezone.now()
    req.review_note = review_note[:300]
    req.version += 1
    req.field_updated_at = {**(req.field_updated_at or {}), "status": now_iso}
    req.save()
    correction_changes: dict[str, Any] = {
        "reference_code": req.reference_code,
        "fields_changed": changes,
    }
    if cap_overridden:
        correction_changes["override_cap"] = True
    record(
        actor,
        "intake.corrected",
        "intake",
        req.pk,
        target.full_name,
        correction_changes,
    )
    return req


@transaction.atomic
def reject_request(
    request_id: uuid.UUID | str,
    *,
    actor: MemberProfile,
    base_version: int | None = None,
    review_note: str = "",
) -> RegistrationRequest:
    req = _lock_and_check_version(
        request_id,
        allowed_statuses={RegistrationRequest.Status.WAITING},
        base_version=base_version,
    )
    now_iso = _now_iso()
    req.status = RegistrationRequest.Status.REJECTED
    req.reviewed_by = actor
    req.reviewed_at = timezone.now()
    req.review_note = review_note[:300]
    req.version += 1
    req.field_updated_at = {**(req.field_updated_at or {}), "status": now_iso}
    req.save()
    record(
        actor,
        "intake.rejected",
        "intake",
        req.pk,
        req.full_name,
        {"reference_code": req.reference_code, "has_note": bool(req.review_note)},
    )
    return req


@transaction.atomic
def undo_auto_added(
    request_id: uuid.UUID | str,
    *,
    actor: MemberProfile,
    base_version: int | None = None,
    review_note: str = "",
) -> RegistrationRequest:
    req = _lock_and_check_version(
        request_id,
        allowed_statuses={RegistrationRequest.Status.AUTO_ADDED},
        base_version=base_version,
    )
    need_unlocked(actor, req.festival)
    removed = 0
    regs = list(
        EventRegistration.objects.filter(
            pk__in=(req.created_registration_ids or [])
        ).select_related("category__module")
    )
    for reg in regs:
        _remove_entry(reg, actor=actor)
        removed += 1

    auto_guest = req.matched_member
    if (
        auto_guest is not None
        and auto_guest.is_guest_profile
        and auto_guest.user_id is None
        and not joined_someone_known(req)  # That card was here before the sign-up.
    ):
        has_other = (
            EventRegistration.objects.filter(member=auto_guest).exists()
            or TeamMember.objects.filter(member=auto_guest).exists()
        )
        if not has_other:
            auto_guest.deleted_at = timezone.now()
            auto_guest.claim_code = None
            auto_guest.version += 1
            auto_guest.save(update_fields=["deleted_at", "claim_code", "version", "updated_at"])

    now_iso = _now_iso()
    req.status = RegistrationRequest.Status.UNDONE
    req.reviewed_by = actor
    req.reviewed_at = timezone.now()
    req.review_note = review_note[:300]
    req.version += 1
    req.field_updated_at = {**(req.field_updated_at or {}), "status": now_iso}
    req.save()
    record(
        actor,
        "intake.undone",
        "intake",
        req.pk,
        req.full_name,
        {"reference_code": req.reference_code, "removed_registrations": removed},
    )
    return req


@transaction.atomic
def combine_pair(
    category: EventCategory,
    *,
    registration_a_id: uuid.UUID | str,
    registration_b_id: uuid.UUID | str,
    pair_name: str = "",
    suggestion_id: uuid.UUID | str | None = None,
    actor: MemberProfile,
) -> EventRegistration:
    """Combine two active needs_partner=True DOUBLES registrations into one Team pair.

    ``suggestion_id``: the request of a visitor that this pair answers.
    """
    need_unlocked(actor, category.module.festival)
    if category.entry_type != EventCategory.EntryType.DOUBLES:
        raise IntakeError("not_doubles_category")
    if str(registration_a_id) == str(registration_b_id):
        raise IntakeError("same_registration")

    reg_a = (
        EventRegistration.objects.select_for_update(of=("self",))
        .select_related("member")
        .filter(
            pk=registration_a_id,
            category=category,
            status__in=ACTIVE_STATUSES,
            needs_partner=True,
            member__isnull=False,
        )
        .first()
    )
    reg_b = (
        EventRegistration.objects.select_for_update(of=("self",))
        .select_related("member")
        .filter(
            pk=registration_b_id,
            category=category,
            status__in=ACTIVE_STATUSES,
            needs_partner=True,
            member__isnull=False,
        )
        .first()
    )
    if reg_a is None or reg_b is None or reg_a.member is None or reg_b.member is None:
        raise IntakeError("unpaired_entry_not_found")

    name = pair_name.strip()[:120] or f"{reg_a.member.full_name} & {reg_b.member.full_name}"[:120]
    member_a, member_b = reg_a.member, reg_b.member
    merged_notes_parts: list[str] = []
    for raw_note in (reg_a.notes, reg_b.notes):
        cleaned_note = (raw_note or "").strip()
        if cleaned_note and cleaned_note not in merged_notes_parts:
            merged_notes_parts.append(cleaned_note)
    merged_notes = "; ".join(merged_notes_parts)[:500]
    now_iso = _now_iso()

    team = Team.objects.create(category=category, name=name, captain_member=member_a)
    TeamMember.objects.create(team=team, member=member_a)
    TeamMember.objects.create(team=team, member=member_b)
    field_ts = {"status": now_iso}
    if merged_notes:
        field_ts["notes"] = now_iso
    combined = EventRegistration.objects.create(
        category=category,
        team=team,
        status=EventRegistration.Status.REGISTERED,
        needs_partner=False,
        notes=merged_notes,
        registered_by=actor,
        version=1,
        field_updated_at=field_ts,
    )
    carry_into_pair(combined, [reg_a, reg_b], stamps=field_ts, now_iso=now_iso)
    combined.save()
    for single in (reg_a, reg_b):
        entry_photos.move_all(single, combined)
    settle_partner_requests([reg_a, reg_b], combined, actor=actor, answered_id=suggestion_id)
    reg_a.delete()
    reg_b.delete()
    record(
        actor,
        "pair.combined",
        "category",
        category.pk,
        name,
        {
            "category": category.display_name,
            "member_a": member_a.full_name,
            "member_b": member_b.full_name,
        },
    )
    return combined


@transaction.atomic
def give_partner(
    category: EventCategory,
    *,
    registration_id: uuid.UUID | str,
    member_id: uuid.UUID | str | None = None,
    name: str = "",
    pair_name: str = "",
    override_cap: bool = False,
    suggestion_id: uuid.UUID | str | None = None,
    actor: MemberProfile,
) -> EventRegistration:
    """A pair with somebody who is not in the group yet: a person of the site, or a new name.

    Somebody who looks for a partner here too is taken with their own entry. A repeated request
    finds the first entry gone, so it makes nobody twice.
    """
    festival = category.module.festival
    need_unlocked(actor, festival)
    if category.entry_type != EventCategory.EntryType.DOUBLES:
        raise IntakeError("not_doubles_category")
    here = EventRegistration.objects.filter(category=category, status__in=ACTIVE_STATUSES)
    single = (
        here.select_for_update(of=("self",))
        .filter(pk=registration_id, needs_partner=True, member__isnull=False)
        .first()
    )
    if single is None:
        raise IntakeError("unpaired_entry_not_found", http_status=409)
    if member_id is None:
        name = " ".join(name.split())
        if not name:
            raise IntakeError("name_needed")
        partner = create_guest_profile(full_name=name[:120])
    else:
        # Two people may choose the same partner in the same moment.
        found = (
            MemberProfile.objects.select_for_update(of=("self",))
            .filter(pk=member_id, deleted_at__isnull=True)
            .first()
        )
        if found is None:
            raise IntakeError("person_not_found", http_status=404)
        partner = found
    if partner.pk == single.member_id:
        raise IntakeError("same_registration")
    if here.filter(team__members__member=partner).exists():
        raise IntakeError("already_entered", http_status=409)
    entry = here.filter(member=partner).first()
    if entry is not None and not entry.needs_partner:
        raise IntakeError("already_entered", http_status=409)
    if entry is None:
        if not festival.is_casual_bucket:
            cap = evaluate_member_combined_caps(festival, partner, [category.module])
            if not cap["ok"]:
                if not (override_cap and can_manage_festival(actor, festival.pk)):
                    raise IntakeError("entry_limit_exceeded", http_status=409)
                record(
                    actor,
                    "registration.cap_overridden",
                    "category",
                    category.pk,
                    category.display_name,
                    {
                        "override_cap": True,
                        "member_ids": [str(partner.pk)],
                        "violations": cap["violations"],
                    },
                )
        entry = EventRegistration.objects.create(
            category=category,
            member=partner,
            needs_partner=True,
            registered_by=actor,
            version=1,
            field_updated_at={"status": _now_iso()},
        )
    return combine_pair(
        category,
        registration_a_id=single.pk,
        registration_b_id=entry.pk,
        pair_name=pair_name,
        suggestion_id=suggestion_id,
        actor=actor,
    )


@transaction.atomic
def build_team(
    category: EventCategory,
    *,
    registration_ids: list[uuid.UUID | str],
    actor: MemberProfile,
    team_name: str = "",
    captain_member_id: uuid.UUID | str | None = None,
    team_registration_id: uuid.UUID | str | None = None,
) -> EventRegistration:
    """Spec 032 FR-014: players looking for a team become one team, or join an existing one.

    They were checked against the limits when they signed up for this game, so nothing about
    limits changes here.
    """
    need_unlocked(actor, category.module.festival)
    if category.entry_type not in TEAM_ENTRY_TYPES:
        raise IntakeError("not_team_category")
    wanted = {str(x) for x in registration_ids}
    singles = list(
        EventRegistration.objects.select_for_update(of=("self",))
        .select_related("member", "category__module")
        .filter(
            pk__in=wanted,
            category=category,
            status__in=ACTIVE_STATUSES,
            needs_partner=True,
            member__isnull=False,
        )
        .order_by("created_at")
    )
    if not wanted or len(singles) != len(wanted):
        raise IntakeError("unpaired_entry_not_found", http_status=409)
    members = [r.member for r in singles if r.member is not None]
    now_iso = _now_iso()

    if team_registration_id is not None:
        entry = (
            EventRegistration.objects.select_for_update(of=("self",))
            .select_related("team")
            .filter(
                pk=team_registration_id,
                category=category,
                status__in=ACTIVE_STATUSES,
                team__isnull=False,
            )
            .first()
        )
        if entry is None or entry.team is None:
            raise IntakeError("team_not_found", http_status=404)
        team = entry.team
        size = team.members.count() + len(members)
    else:
        name = team_name.strip()[:120]
        if not name:
            raise IntakeError("team_name_required")
        size = len(members)
    if category.squad_max and size > category.squad_max:
        raise IntakeError("team_too_big", http_status=409, limit=category.squad_max)

    if team_registration_id is None:
        captain = next((m for m in members if str(m.pk) == str(captain_member_id)), members[0])
        team = Team.objects.create(category=category, name=name, captain_member=captain)
        entry = EventRegistration.objects.create(
            category=category,
            team=team,
            status=EventRegistration.Status.REGISTERED,
            registered_by=actor,
            version=1,
            field_updated_at={"status": now_iso},
        )
    for player in members:
        TeamMember.objects.create(team=team, member=player)
    stamps = dict(entry.field_updated_at or {})
    carry_into_pair(entry, singles, stamps=stamps, now_iso=now_iso)
    entry.field_updated_at = stamps
    entry.version += 1
    entry.save()
    for single in singles:
        single.delete()
    record(
        actor,
        "team.built",
        "category",
        category.pk,
        team.name,
        {"category": category.display_name, "players": [m.full_name for m in members]},
    )
    return entry


def build_verification_summary(festival: Festival) -> dict[str, Any]:
    """Build privacy-safe pre-event verification summary (zero phone/email/DOB/father/district)."""
    regs = list(
        EventRegistration.objects.filter(
            category__module__festival=festival,
            status__in=ACTIVE_STATUSES,
        )
        .select_related("category__module", "member", "team")
        .prefetch_related("team__members__member")
    )
    categories = list(
        EventCategory.objects.filter(module__festival=festival)
        .select_related("module")
        .order_by("module__display_order", "module__name", "created_at", "name")
    )
    regs_by_cat: dict[str, list[EventRegistration]] = {}
    for r in regs:
        regs_by_cat.setdefault(str(r.category_id), []).append(r)

    unique_members: dict[str, MemberProfile] = {}
    unpaired_doubles = 0
    by_activity: list[dict[str, Any]] = []
    village_map: dict[str, dict[str, dict[str, Any]]] = {}

    for cat in categories:
        cat_regs = regs_by_cat.get(str(cat.id), [])
        cat_unpaired = sum(1 for r in cat_regs if r.needs_partner)
        unpaired_doubles += cat_unpaired
        entries_out: list[dict[str, Any]] = []
        activity_label = f"{cat.module.display_name} — {cat.display_name}"
        activity_label_hi = (
            f"{cat.module.name_hi or cat.module.display_name} — {cat.name_hi or cat.display_name}"
        )
        for r in cat_regs:
            team_members_out: list[dict[str, str]] = []
            if r.team is not None:
                for tm in r.team.members.all():
                    tm_village = tm.member.village_unit if tm.member else ""
                    team_members_out.append(
                        {"display_name": tm.display_name, "village_unit": tm_village}
                    )
                    if tm.member is not None:
                        unique_members[str(tm.member_id)] = tm.member
                        v_key = tm.member.village_unit.strip() or "Unspecified"
                        slot = village_map.setdefault(v_key, {}).setdefault(
                            str(tm.member_id),
                            {
                                "display_name": tm.member.full_name,
                                "activities": [],
                                "activities_hi": [],
                            },
                        )
                        if activity_label not in slot["activities"]:
                            slot["activities"].append(activity_label)
                            slot["activities_hi"].append(activity_label_hi)
            elif r.member is not None:
                unique_members[str(r.member_id)] = r.member
                v_key = r.member.village_unit.strip() or "Unspecified"
                slot = village_map.setdefault(v_key, {}).setdefault(
                    str(r.member_id),
                    {
                        "display_name": r.member.full_name,
                        "activities": [],
                        "activities_hi": [],
                    },
                )
                if activity_label not in slot["activities"]:
                    slot["activities"].append(activity_label)
                    slot["activities_hi"].append(activity_label_hi)

            entries_out.append(
                {
                    "display_name": r.display_name,
                    "village_unit": r.member.village_unit if r.member else "",
                    "needs_partner": r.needs_partner,
                    "team_members": team_members_out,
                }
            )
        by_activity.append(
            {
                "module_id": str(cat.module_id),
                "module_name": cat.module.name,
                "module_name_hi": cat.module.name_hi,
                "category_id": str(cat.id),
                "category_name": cat.name,
                "category_name_hi": cat.name_hi,
                "entry_type": cat.entry_type,
                "entry_count": len(cat_regs),
                "unpaired_count": cat_unpaired,
                "entries": entries_out,
            }
        )

    missing_dob = sum(
        1 for m in unique_members.values() if m.date_of_birth is None and m.approx_age is None
    )
    missing_phone = sum(1 for m in unique_members.values() if not m.phone)
    missing_village = sum(1 for m in unique_members.values() if not m.village_unit.strip())

    req_counts = {
        row["status"]: row["cnt"]
        for row in RegistrationRequest.objects.filter(festival=festival)
        .values("status")
        .annotate(cnt=Count("id"))
    }

    by_village = [
        {
            "village_unit": v_name,
            "people_count": len(people),
            "entries": sorted(people.values(), key=lambda x: x["display_name"].lower()),
        }
        for v_name, people in sorted(
            village_map.items(),
            key=lambda kv: (kv[0] == "Unspecified", kv[0].lower()),
        )
    ]

    return {
        "counts": {
            "approved_entries": len(regs),
            "waiting_requests": req_counts.get(RegistrationRequest.Status.WAITING, 0),
            "auto_added_requests": req_counts.get(RegistrationRequest.Status.AUTO_ADDED, 0),
            "unpaired_doubles": unpaired_doubles,
            "missing_dob": missing_dob,
            "missing_phone": missing_phone,
            "missing_village": missing_village,
        },
        "by_activity": by_activity,
        "by_village": by_village,
        "share_links": {
            "list_url": f"/events/{festival.slug}",
            "register_url": f"/events/{festival.slug}/digitize",
        },
    }
