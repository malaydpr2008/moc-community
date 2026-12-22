"""Spec 030: Mass-start / multi-heat Direct Podium services."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction

from accounts.models import MemberProfile
from core.history import diff, record
from events.models import DirectPodiumHeat, EventCategory, EventRegistration

ACTIVE_REGISTRATION_STATUSES = (
    EventRegistration.Status.REGISTERED,
    EventRegistration.Status.CHECKED_IN,
)


class DirectPodiumError(Exception):
    """Domain error raised for invalid Direct Podium heat operations."""

    def __init__(self, code: str, detail: str, *, http_status: int = 400) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.http_status = http_status

    def to_payload(self) -> dict[str, Any]:
        return {"code": self.code, "detail": self.detail}


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def normalize_uuid_list(raw_ids: Any, *, field_name: str) -> list[str]:
    """Validate and deduplicate a list of UUID strings, preserving order."""
    if raw_ids is None:
        return []
    if not isinstance(raw_ids, list):
        raise DirectPodiumError(
            f"invalid_{field_name}",
            f"{field_name} must be a list of registration UUIDs.",
            http_status=400,
        )
    deduped: list[str] = []
    seen: set[str] = set()
    for item in raw_ids:
        try:
            normalized = str(UUID(str(item)))
        except (ValueError, TypeError) as exc:
            raise DirectPodiumError(
                f"invalid_{field_name}",
                f"Invalid UUID '{item}' in {field_name}.",
                http_status=400,
            ) from exc
        if normalized not in seen:
            seen.add(normalized)
            deduped.append(normalized)
    return deduped


def validate_heat_memberships(
    category: EventCategory,
    participant_ids: list[str],
    qualifier_ids: list[str],
) -> tuple[list[str], list[str]]:
    """Ensure all participants belong to category and all qualifiers are participants."""
    clean_participants = normalize_uuid_list(
        participant_ids, field_name="participant_registration_ids"
    )
    clean_qualifiers = normalize_uuid_list(qualifier_ids, field_name="qualifier_registration_ids")

    all_ids = set(clean_participants) | set(clean_qualifiers)
    if all_ids:
        valid_ids = {
            str(pk)
            for pk in EventRegistration.objects.filter(
                category=category, pk__in=list(all_ids)
            ).values_list("id", flat=True)
        }
        missing = all_ids - valid_ids
        if missing:
            raise DirectPodiumError(
                "invalid_registration_id",
                "Every registration in a heat must belong to this category.",
                http_status=400,
            )

    participant_set = set(clean_participants)
    orphan_qualifiers = [qid for qid in clean_qualifiers if qid not in participant_set]
    if orphan_qualifiers:
        raise DirectPodiumError(
            "qualifier_not_in_heat",
            "Every qualifier must be listed in participant_registration_ids.",
            http_status=400,
        )
    return clean_participants, clean_qualifiers


def _split_balanced(items: list[str], num_buckets: int) -> list[list[str]]:
    buckets: list[list[str]] = [[] for _ in range(num_buckets)]
    for idx, item in enumerate(items):
        buckets[idx % num_buckets].append(item)
    return buckets


def _heat_snapshot(heat: DirectPodiumHeat) -> dict[str, Any]:
    return {
        "round_number": heat.round_number,
        "heat_number": heat.heat_number,
        "label": heat.label,
        "is_final": heat.is_final,
        "status": heat.status,
        "participant_registration_ids": list(heat.participant_registration_ids or []),
        "qualifier_registration_ids": list(heat.qualifier_registration_ids or []),
        "notes": heat.notes,
    }


@transaction.atomic
def generate_balanced_heats(
    category: EventCategory,
    *,
    round_number: int = 1,
    heat_size: int | None = None,
    heat_count: int | None = None,
    only_checked_in: bool = False,
    replace_existing_round: bool = True,
    actor: MemberProfile | None = None,
) -> list[DirectPodiumHeat]:
    """Auto-group eligible category registrations into balanced heats."""
    if not (1 <= round_number <= 20):
        raise DirectPodiumError(
            "invalid_round_number",
            "round_number must be between 1 and 20.",
            http_status=400,
        )
    if heat_size is not None and not (1 <= heat_size <= 500):
        raise DirectPodiumError(
            "invalid_heat_size",
            "heat_size must be between 1 and 500.",
            http_status=400,
        )
    if heat_count is not None and not (1 <= heat_count <= 100):
        raise DirectPodiumError(
            "invalid_heat_count",
            "heat_count must be between 1 and 100.",
            http_status=400,
        )

    statuses = (
        (EventRegistration.Status.CHECKED_IN,) if only_checked_in else ACTIVE_REGISTRATION_STATUSES
    )
    reg_ids = [
        str(pk)
        for pk in EventRegistration.objects.filter(category=category, status__in=statuses)
        .order_by("seed_number", "created_at")
        .values_list("id", flat=True)
    ]
    if not reg_ids:
        raise DirectPodiumError(
            "no_participants",
            "No eligible participants found to group into heats.",
            http_status=400,
        )

    if heat_count is not None:
        num_heats = min(heat_count, len(reg_ids))
    else:
        size = heat_size if heat_size is not None else 8
        num_heats = math.ceil(len(reg_ids) / size)

    if num_heats > 100:
        raise DirectPodiumError(
            "too_many_heats",
            "A round supports at most 100 heats.",
            http_status=400,
        )

    existing_qs = DirectPodiumHeat.objects.select_for_update().filter(
        category=category, round_number=round_number
    )
    if replace_existing_round:
        existing_qs.delete()
        start_heat_number = 1
    else:
        max_num = max(existing_qs.values_list("heat_number", flat=True), default=0)
        start_heat_number = max_num + 1
        if start_heat_number + num_heats - 1 > 100:
            raise DirectPodiumError(
                "too_many_heats",
                "Cannot exceed heat_number 100 in a round.",
                http_status=400,
            )

    buckets = _split_balanced(reg_ids, num_heats)
    now_iso = _now_iso()
    created_ids: list[str] = []
    for offset, participants in enumerate(buckets):
        heat_number = start_heat_number + offset
        heat = DirectPodiumHeat.objects.create(
            category=category,
            round_number=round_number,
            heat_number=heat_number,
            label=f"Heat {heat_number}",
            is_final=False,
            status=DirectPodiumHeat.Status.PENDING,
            participant_registration_ids=participants,
            qualifier_registration_ids=[],
            notes="",
            recorded_by=actor,
            version=1,
            field_updated_at={
                "label": now_iso,
                "is_final": now_iso,
                "status": now_iso,
                "participant_registration_ids": now_iso,
                "qualifier_registration_ids": now_iso,
            },
        )
        created_ids.append(str(heat.id))

    if actor is not None:
        record(
            actor,
            "event.podium_heat.generate",
            "category",
            category.pk,
            category.display_name,
            {
                "round_number": round_number,
                "heat_count": len(created_ids),
                "participant_count": len(reg_ids),
                "only_checked_in": only_checked_in,
                "replace_existing_round": replace_existing_round,
            },
        )
    return list(category.podium_heats.order_by("round_number", "heat_number", "created_at"))


@transaction.atomic
def create_podium_heat(
    category: EventCategory,
    *,
    heat_id: UUID | None = None,
    round_number: int = 1,
    heat_number: int | None = None,
    label: str = "",
    is_final: bool = False,
    status: str = DirectPodiumHeat.Status.PENDING,
    participant_registration_ids: list[str] | None = None,
    qualifier_registration_ids: list[str] | None = None,
    notes: str = "",
    field_timestamps: dict[str, str] | None = None,
    actor: MemberProfile | None = None,
) -> DirectPodiumHeat:
    """Create a single DirectPodiumHeat row with strict validation."""
    if not (1 <= round_number <= 20):
        raise DirectPodiumError(
            "invalid_round_number",
            "round_number must be between 1 and 20.",
            http_status=400,
        )
    if heat_number is None:
        max_num = max(
            DirectPodiumHeat.objects.select_for_update()
            .filter(category=category, round_number=round_number)
            .values_list("heat_number", flat=True),
            default=0,
        )
        heat_number = max_num + 1
    if not (1 <= heat_number <= 100):
        raise DirectPodiumError(
            "invalid_heat_number",
            "heat_number must be between 1 and 100.",
            http_status=400,
        )
    status_val = str(status or DirectPodiumHeat.Status.PENDING).upper()
    if status_val not in DirectPodiumHeat.Status.values:
        raise DirectPodiumError(
            "invalid_status",
            f"Invalid heat status '{status_val}'.",
            http_status=400,
        )

    clean_participants, clean_qualifiers = validate_heat_memberships(
        category,
        list(participant_registration_ids or []),
        list(qualifier_registration_ids or []),
    )

    if DirectPodiumHeat.objects.filter(
        category=category, round_number=round_number, heat_number=heat_number
    ).exists():
        raise DirectPodiumError(
            "duplicate_heat_number",
            f"Heat {heat_number} already exists in round {round_number}.",
            http_status=409,
        )

    now_iso = _now_iso()
    stamps = dict(
        field_timestamps
        or {
            "label": now_iso,
            "is_final": now_iso,
            "status": now_iso,
            "participant_registration_ids": now_iso,
            "qualifier_registration_ids": now_iso,
            "notes": now_iso,
        }
    )

    create_kwargs: dict[str, Any] = {
        "category": category,
        "round_number": round_number,
        "heat_number": heat_number,
        "label": (label or "").strip()[:80],
        "is_final": bool(is_final),
        "status": status_val,
        "participant_registration_ids": clean_participants,
        "qualifier_registration_ids": clean_qualifiers,
        "notes": (notes or "").strip()[:300],
        "recorded_by": actor,
        "version": 1,
        "field_updated_at": stamps,
    }
    if heat_id is not None:
        create_kwargs["id"] = heat_id

    try:
        heat = DirectPodiumHeat.objects.create(**create_kwargs)
    except IntegrityError as exc:
        raise DirectPodiumError(
            "duplicate_heat_number",
            "A heat with this ID or round/heat number already exists.",
            http_status=409,
        ) from exc

    if actor is not None:
        record(
            actor,
            "event.podium_heat.create",
            "direct_podium_heat",
            heat.pk,
            heat.label or f"R{heat.round_number} H{heat.heat_number}",
            _heat_snapshot(heat),
        )
    return heat


@transaction.atomic
def update_podium_heat(
    heat: DirectPodiumHeat,
    *,
    actor: MemberProfile | None = None,
    **updates: Any,
) -> DirectPodiumHeat:
    """Partially update a DirectPodiumHeat row, validating memberships and logging history."""
    locked = (
        DirectPodiumHeat.objects.select_for_update()
        .select_related("category__module__festival")
        .get(pk=heat.pk)
    )
    before = _heat_snapshot(locked)
    stamps = dict(locked.field_updated_at or {})
    now_iso = _now_iso()

    allowed = {
        "label",
        "is_final",
        "status",
        "participant_registration_ids",
        "qualifier_registration_ids",
        "notes",
    }
    filtered = {k: v for k, v in updates.items() if k in allowed}
    if not filtered:
        return locked

    if "status" in filtered:
        status_val = str(filtered["status"] or "").upper()
        if status_val not in DirectPodiumHeat.Status.values:
            raise DirectPodiumError(
                "invalid_status",
                f"Invalid heat status '{status_val}'.",
                http_status=400,
            )
        locked.status = status_val
        stamps["status"] = now_iso

    if "label" in filtered:
        locked.label = str(filtered["label"] or "").strip()[:80]
        stamps["label"] = now_iso

    if "is_final" in filtered:
        locked.is_final = bool(filtered["is_final"])
        stamps["is_final"] = now_iso

    if "notes" in filtered:
        locked.notes = str(filtered["notes"] or "").strip()[:300]
        stamps["notes"] = now_iso

    if "participant_registration_ids" in filtered or "qualifier_registration_ids" in filtered:
        next_participants = (
            filtered["participant_registration_ids"]
            if "participant_registration_ids" in filtered
            else list(locked.participant_registration_ids or [])
        )
        if "qualifier_registration_ids" in filtered:
            next_qualifiers = filtered["qualifier_registration_ids"]
        else:
            # Prune qualifiers that were removed from participants when only participants changed.
            participant_norm = set(
                normalize_uuid_list(next_participants, field_name="participant_registration_ids")
            )
            next_qualifiers = [
                str(qid)
                for qid in (locked.qualifier_registration_ids or [])
                if str(qid) in participant_norm
            ]
        clean_p, clean_q = validate_heat_memberships(
            locked.category,
            next_participants,
            next_qualifiers,
        )
        if "participant_registration_ids" in filtered:
            locked.participant_registration_ids = clean_p
            stamps["participant_registration_ids"] = now_iso
        if "qualifier_registration_ids" in filtered or clean_q != list(
            locked.qualifier_registration_ids or []
        ):
            locked.qualifier_registration_ids = clean_q
            stamps["qualifier_registration_ids"] = now_iso

    locked.recorded_by = actor
    locked.version += 1
    locked.field_updated_at = stamps
    locked.save()

    after = _heat_snapshot(locked)
    if actor is not None:
        changes = diff(before, after)
        if changes:
            record(
                actor,
                "event.podium_heat.update",
                "direct_podium_heat",
                locked.pk,
                locked.label or f"R{locked.round_number} H{locked.heat_number}",
                changes,
            )
    return locked


@transaction.atomic
def delete_podium_heat(heat: DirectPodiumHeat, *, actor: MemberProfile | None = None) -> None:
    label = heat.label or f"R{heat.round_number} H{heat.heat_number}"
    heat_id = heat.pk
    snapshot = _heat_snapshot(heat)
    heat.delete()
    if actor is not None:
        record(actor, "event.podium_heat.delete", "direct_podium_heat", heat_id, label, snapshot)


@transaction.atomic
def advance_podium_heats(
    category: EventCategory,
    *,
    from_round_number: int,
    as_final: bool = True,
    heat_size: int | None = None,
    label: str = "",
    actor: MemberProfile | None = None,
) -> list[DirectPodiumHeat]:
    """Collect deduplicated qualifiers from from_round_number into round_number + 1."""
    if not (1 <= from_round_number <= 19):
        raise DirectPodiumError(
            "invalid_round_number",
            "from_round_number must be between 1 and 19.",
            http_status=400,
        )
    if heat_size is not None and not (1 <= heat_size <= 500):
        raise DirectPodiumError(
            "invalid_heat_size",
            "heat_size must be between 1 and 500.",
            http_status=400,
        )

    source_heats = list(
        DirectPodiumHeat.objects.select_for_update()
        .filter(category=category, round_number=from_round_number)
        .order_by("heat_number", "created_at")
    )
    if not source_heats:
        raise DirectPodiumError(
            "no_heats_in_round",
            f"No heats found in round {from_round_number}.",
            http_status=400,
        )

    qualifiers: list[str] = []
    seen: set[str] = set()
    for heat in source_heats:
        participant_set = {str(pid) for pid in (heat.participant_registration_ids or [])}
        for qid in heat.qualifier_registration_ids or []:
            qid_str = str(qid)
            if qid_str in participant_set and qid_str not in seen:
                seen.add(qid_str)
                qualifiers.append(qid_str)

    if not qualifiers:
        raise DirectPodiumError(
            "no_qualifiers",
            "Mark at least one qualifier before advancing to the next round.",
            http_status=400,
        )

    next_round = from_round_number + 1
    if DirectPodiumHeat.objects.filter(category=category, round_number=next_round).exists():
        raise DirectPodiumError(
            "next_round_exists",
            f"Round {next_round} already has heats.",
            http_status=409,
        )

    now_iso = _now_iso()
    for heat in source_heats:
        if heat.status != DirectPodiumHeat.Status.COMPLETED:
            stamps = dict(heat.field_updated_at or {})
            stamps["status"] = now_iso
            heat.status = DirectPodiumHeat.Status.COMPLETED
            heat.recorded_by = actor
            heat.version += 1
            heat.field_updated_at = stamps
            heat.save(
                update_fields=["status", "recorded_by", "version", "field_updated_at", "updated_at"]
            )

    clean_label = (label or "").strip()[:80]
    if as_final:
        DirectPodiumHeat.objects.create(
            category=category,
            round_number=next_round,
            heat_number=1,
            label=clean_label or "Final",
            is_final=True,
            status=DirectPodiumHeat.Status.PENDING,
            participant_registration_ids=qualifiers,
            qualifier_registration_ids=[],
            notes="",
            recorded_by=actor,
            version=1,
            field_updated_at={
                "label": now_iso,
                "is_final": now_iso,
                "status": now_iso,
                "participant_registration_ids": now_iso,
                "qualifier_registration_ids": now_iso,
            },
        )
        created_count = 1
    else:
        size = heat_size if heat_size is not None else 8
        num_heats = math.ceil(len(qualifiers) / size)
        if num_heats > 100:
            raise DirectPodiumError(
                "too_many_heats",
                "Next round supports at most 100 heats.",
                http_status=400,
            )
        buckets = _split_balanced(qualifiers, num_heats)
        for idx, participants in enumerate(buckets, start=1):
            heat_label = f"{clean_label} {idx}".strip() if clean_label else f"Heat {idx}"
            DirectPodiumHeat.objects.create(
                category=category,
                round_number=next_round,
                heat_number=idx,
                label=heat_label[:80],
                is_final=False,
                status=DirectPodiumHeat.Status.PENDING,
                participant_registration_ids=participants,
                qualifier_registration_ids=[],
                notes="",
                recorded_by=actor,
                version=1,
                field_updated_at={
                    "label": now_iso,
                    "is_final": now_iso,
                    "status": now_iso,
                    "participant_registration_ids": now_iso,
                    "qualifier_registration_ids": now_iso,
                },
            )
        created_count = len(buckets)

    if actor is not None:
        record(
            actor,
            "event.podium_heat.advance",
            "category",
            category.pk,
            category.display_name,
            {
                "from_round_number": from_round_number,
                "next_round_number": next_round,
                "as_final": as_final,
                "qualifier_count": len(qualifiers),
                "created_heats": created_count,
            },
        )
    return list(category.podium_heats.order_by("round_number", "heat_number", "created_at"))
