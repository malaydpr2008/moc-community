"""Spec 028 US4: community Talent Felicitation nominations & explicit Honors publishing."""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.guests import CLAIM_ALPHABET
from accounts.services.member_import import _key as normalize_text_key
from accounts.services.phones import normalize_phone
from core.history import diff, record
from core.private_images import PrivateImageError, sanitize_private_image
from events.models import EventAward, Festival, TalentNomination
from events.permissions import can_manage_festival
from events.services.fee_waivers import follow_nomination

VALID_NOMINATION_FILTERS = ("PENDING", "SHORTLISTED", "APPROVED", "REJECTED", "ALL")


class NominationError(Exception):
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


def _generate_nomination_code() -> str:
    for _ in range(30):
        suffix = "".join(secrets.choice(CLAIM_ALPHABET) for _ in range(6))
        code = f"NOM-{suffix}"
        if not TalentNomination.objects.filter(reference_code=code).exists():
            return code
    raise RuntimeError("Unable to generate a unique talent nomination reference code.")


def _can_review_nominations(actor: MemberProfile | None, festival: Festival) -> bool:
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


def can_view_nomination_proof(actor: MemberProfile | None, nomination: TalentNomination) -> bool:
    """Strictly allow viewing private proof images only to staff or the submitter."""
    if actor is None:
        return False
    if _can_review_nominations(actor, nomination.festival):
        return True
    return bool(nomination.submitted_by_member_id and actor.id == nomination.submitted_by_member_id)


def _normalize_categories(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        slug = str(item.get("slug") or "").strip()
        if not slug:
            continue
        out.append(
            {
                "slug": slug,
                "name": str(item.get("name") or "").strip(),
                "name_hi": str(item.get("name_hi") or "").strip(),
            }
        )
    return out


def is_nominations_closed(festival: Festival, *, now: datetime | None = None) -> bool:
    if not festival.nominations_open:
        return True
    current = now or timezone.now()
    if festival.nominations_close_at is not None and festival.nominations_close_at <= current:
        return True
    return False


def get_nomination_options(festival: Festival) -> dict[str, Any]:
    """Public options payload for the Talent Felicitation nomination form."""
    return {
        "nominations_open": festival.nominations_open,
        "nominations_close_at": festival.nominations_close_at,
        "is_closed": is_nominations_closed(festival),
        "instructions": festival.nomination_instructions,
        "instructions_hi": festival.nomination_instructions_hi,
        "categories": _normalize_categories(festival.nomination_categories),
    }


def _clean_optional_phone(raw: str | None, field: str) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    norm = normalize_phone(text)
    if norm is None:
        raise NominationError("invalid_phone", http_status=400, field=field)
    return norm


def _serialize_staff_nomination(
    nom: TalentNomination,
    *,
    possible_duplicate_ids: list[str] | None = None,
) -> dict[str, Any]:
    has_proof = bool(nom.proof_image and nom.proof_image.name)
    return {
        "id": nom.id,
        "reference_code": nom.reference_code,
        "festival_id": nom.festival_id,
        "nominee_name": nom.nominee_name,
        "nominee_name_hi": nom.nominee_name_hi,
        "father_or_spouse_name": nom.father_or_spouse_name,
        "village_unit": nom.village_unit,
        "village_unit_hi": nom.village_unit_hi,
        "nominee_phone": nom.nominee_phone,
        "category_slug": nom.category_slug,
        "category_label": nom.category_label,
        "category_label_hi": nom.category_label_hi,
        "achievement_title": nom.achievement_title,
        "achievement_summary": nom.achievement_summary,
        "has_proof_image": has_proof,
        "proof_image_url": f"/api/v1/talent-nominations/{nom.id}/proof/" if has_proof else None,
        "is_self_nomination": nom.is_self_nomination,
        "nominator_name": nom.nominator_name,
        "nominator_phone": nom.nominator_phone,
        "submitted_by_member_id": nom.submitted_by_member_id,
        "linked_member_id": nom.linked_member_id,
        "linked_member_name": nom.linked_member.full_name if nom.linked_member else "",
        "linked_award_id": nom.linked_award_id,
        "status": nom.status,
        "is_published_to_honors": nom.is_published_to_honors,
        "ceremony_order": nom.ceremony_order,
        "reviewed_by_name": nom.reviewed_by.full_name if nom.reviewed_by else "",
        "reviewed_at": nom.reviewed_at,
        "review_note": nom.review_note,
        "possible_duplicate_ids": possible_duplicate_ids or [],
        "version": nom.version,
        "created_at": nom.created_at,
        "updated_at": nom.updated_at,
    }


def _compute_duplicate_map(nominations: list[TalentNomination]) -> dict[uuid.UUID, list[str]]:
    """Flag potential duplicate nominations in one batched pass by normalized name + village."""
    buckets: dict[tuple[str, str], list[uuid.UUID]] = {}
    for nom in nominations:
        name_k = normalize_text_key(nom.nominee_name or nom.nominee_name_hi)
        if not name_k:
            continue
        village_k = normalize_text_key(nom.village_unit or nom.village_unit_hi)
        buckets.setdefault((name_k, village_k), []).append(nom.id)
    out: dict[uuid.UUID, list[str]] = {}
    for ids in buckets.values():
        if len(ids) < 2:
            continue
        for nid in ids:
            out[nid] = [str(other) for other in ids if other != nid]
    return out


def submit_talent_nomination(
    festival: Festival,
    *,
    actor: MemberProfile | None,
    data: dict[str, Any],
    proof_file: Any = None,
) -> TalentNomination:
    """Create a private Talent Felicitation nomination with optional EXIF-stripped proof image."""
    if is_nominations_closed(festival):
        raise NominationError("nominations_closed", http_status=409)

    nominee_name = str(data.get("nominee_name") or "").strip()[:150]
    nominee_name_hi = str(data.get("nominee_name_hi") or "").strip()[:150]
    if not nominee_name and not nominee_name_hi:
        raise NominationError("nominee_name_required", http_status=400)

    achievement_title = str(data.get("achievement_title") or "").strip()[:160]
    if not achievement_title:
        raise NominationError("achievement_title_required", http_status=400)

    nominee_phone = _clean_optional_phone(data.get("nominee_phone"), "nominee_phone")
    is_self = bool(data.get("is_self_nomination", False))
    nominator_name = str(data.get("nominator_name") or "").strip()[:150] if not is_self else ""
    nominator_phone = (
        "" if is_self else _clean_optional_phone(data.get("nominator_phone"), "nominator_phone")
    )

    category_slug = str(data.get("category_slug") or "").strip()[:60]
    categories = _normalize_categories(festival.nomination_categories)
    category_label = ""
    category_label_hi = ""
    if category_slug and categories:
        matched = next((c for c in categories if c["slug"] == category_slug), None)
        if matched is None:
            raise NominationError("invalid_category_slug", http_status=400)
        category_label = matched["name"][:120]
        category_label_hi = matched["name_hi"][:120]
    elif category_slug:
        category_label = category_slug[:120]

    sanitized_proof = None
    if proof_file is not None:
        try:
            sanitized_proof = sanitize_private_image(proof_file)
        except PrivateImageError as exc:
            raise NominationError(exc.code, http_status=exc.http_status, **exc.params) from exc

    now_iso = _now_iso()
    with transaction.atomic():
        nom = TalentNomination(
            reference_code=_generate_nomination_code(),
            festival=festival,
            nominee_name=nominee_name,
            nominee_name_hi=nominee_name_hi,
            father_or_spouse_name=str(data.get("father_or_spouse_name") or "").strip()[:150],
            village_unit=str(data.get("village_unit") or "").strip()[:120],
            village_unit_hi=str(data.get("village_unit_hi") or "").strip()[:120],
            nominee_phone=nominee_phone,
            category_slug=category_slug,
            category_label=category_label,
            category_label_hi=category_label_hi,
            achievement_title=achievement_title,
            achievement_summary=str(data.get("achievement_summary") or "").strip()[:1000],
            proof_image_content_type="image/jpeg" if sanitized_proof is not None else "",
            is_self_nomination=is_self,
            nominator_name=nominator_name,
            nominator_phone=nominator_phone,
            submitted_by_member=actor,
            linked_member=actor if is_self else None,
            status=TalentNomination.Status.PENDING,
            is_published_to_honors=False,
            version=1,
            field_updated_at={"status": now_iso},
        )
        if sanitized_proof is not None:
            nom.proof_image.save(sanitized_proof.name, sanitized_proof, save=False)
        nom.save()

    audit_changes = {
        "reference_code": nom.reference_code,
        "category_slug": nom.category_slug,
        "is_self_nomination": nom.is_self_nomination,
        "has_proof_image": bool(sanitized_proof is not None),
        **diff(
            {"nominee_phone": "", "nominator_name": "", "nominator_phone": ""},
            {
                "nominee_phone": nom.nominee_phone,
                "nominator_name": nom.nominator_name,
                "nominator_phone": nom.nominator_phone,
            },
        ),
    }
    record(
        actor,
        "nomination.submitted",
        "talent_nomination",
        nom.pk,
        nom.reference_code,
        audit_changes,
    )
    return nom


def list_festival_nominations(
    festival: Festival,
    *,
    status_filter: str = "PENDING",
) -> dict[str, Any]:
    """Return staff nomination list with status counts and batched duplicate hints."""
    raw_counts = {
        row["status"]: row["cnt"]
        for row in TalentNomination.objects.filter(festival=festival)
        .values("status")
        .annotate(cnt=Count("id"))
    }
    published_count = TalentNomination.objects.filter(
        festival=festival, is_published_to_honors=True
    ).count()
    counts = {
        "pending": raw_counts.get(TalentNomination.Status.PENDING, 0),
        "shortlisted": raw_counts.get(TalentNomination.Status.SHORTLISTED, 0),
        "approved": raw_counts.get(TalentNomination.Status.APPROVED, 0),
        "rejected": raw_counts.get(TalentNomination.Status.REJECTED, 0),
        "published": published_count,
    }

    # Compute duplicate hints across all festival nominations so cross-status duplicates show up.
    all_for_dups = list(
        TalentNomination.objects.filter(festival=festival).only(
            "id", "nominee_name", "nominee_name_hi", "village_unit", "village_unit_hi"
        )
    )
    dup_map = _compute_duplicate_map(all_for_dups)

    qs = (
        TalentNomination.objects.filter(festival=festival)
        .select_related("reviewed_by", "linked_member", "linked_award")
        .order_by("ceremony_order", "-created_at")
    )
    norm_filter = (status_filter or "PENDING").strip().upper()
    if norm_filter != "ALL":
        qs = qs.filter(status=norm_filter)

    results = [
        _serialize_staff_nomination(nom, possible_duplicate_ids=dup_map.get(nom.id, []))
        for nom in qs
    ]
    return {"counts": counts, "results": results}


@transaction.atomic
def review_talent_nomination(
    nomination_id: uuid.UUID | str,
    *,
    actor: MemberProfile,
    new_status: str,
    review_note: str = "",
    ceremony_order: int | None = None,
    linked_member_id: uuid.UUID | str | None = None,
    update_linked_member: bool = False,
) -> dict[str, Any]:
    """Shortlist, approve, or reject a nomination. Approving NEVER auto-publishes to Honors."""
    if new_status not in (
        TalentNomination.Status.SHORTLISTED,
        TalentNomination.Status.APPROVED,
        TalentNomination.Status.REJECTED,
    ):
        raise NominationError("invalid_status", http_status=400)

    nom = (
        TalentNomination.objects.select_for_update(of=("self",))
        .select_related("festival", "reviewed_by", "linked_award", "linked_member")
        .get(pk=nomination_id)
    )
    before_status = nom.status
    before_public = (nom.ceremony_order, nom.linked_member_id)
    nom.status = new_status
    nom.review_note = (review_note or "").strip()[:300]
    nom.reviewed_by = actor
    nom.reviewed_at = timezone.now()
    if ceremony_order is not None:
        nom.ceremony_order = max(0, int(ceremony_order))
    if update_linked_member:
        if linked_member_id:
            member = MemberProfile.objects.filter(
                pk=linked_member_id, deleted_at__isnull=True
            ).first()
            if member is None:
                raise NominationError("member_not_found", http_status=404)
            nom.linked_member = member
        else:
            nom.linked_member = None

    # Q3: A — approving never sets is_published_to_honors=True automatically.
    # If a previously published nomination is downgraded away from APPROVED, unpublish its award.
    if new_status != TalentNomination.Status.APPROVED and nom.is_published_to_honors:
        nom.is_published_to_honors = False
        if nom.linked_award_id is not None and nom.linked_award is not None:
            nom.linked_award.published = False
            nom.linked_award.save(update_fields=["published", "updated_at"])
    elif (
        nom.is_published_to_honors
        and nom.linked_award is not None
        and before_public != (nom.ceremony_order, nom.linked_member_id)
    ):
        _fill_public_award(nom.linked_award, nom)
        nom.linked_award.save()

    nom.version += 1
    nom.field_updated_at = {**(nom.field_updated_at or {}), "status": _now_iso()}
    nom.save()

    record(
        actor,
        f"nomination.{new_status.lower()}",
        "talent_nomination",
        nom.pk,
        nom.reference_code,
        {
            "reference_code": nom.reference_code,
            "status": [before_status, new_status],
            "ceremony_order": nom.ceremony_order,
        },
    )
    follow_nomination(nom, actor=actor)
    return _serialize_staff_nomination(nom)


def _fill_public_award(award: EventAward, nom: TalentNomination) -> None:
    """Copy strictly public-safe fields: no phones, father/spouse name or proof photo."""
    # The achievement has one text, as the nominator typed it; Hindi readers see it too.
    award.title = nom.achievement_title or nom.category_label
    award.title_hi = "" if nom.achievement_title else nom.category_label_hi
    award.member = nom.linked_member
    award.name = "" if nom.linked_member_id else nom.nominee_name
    award.name_hi = "" if nom.linked_member_id else nom.nominee_name_hi
    award.note = " — ".join(p for p in (nom.category_label, nom.village_unit) if p)[:200]
    award.note_hi = " — ".join(
        p
        for p in (
            nom.category_label_hi or nom.category_label,
            nom.village_unit_hi or nom.village_unit,
        )
        if p
    )[:200]
    award.order = nom.ceremony_order


@transaction.atomic
def delete_award(award: EventAward) -> None:
    """Delete an award; a nomination published through it is no longer in the public honours."""
    _set_published_for_award(award, published=False)
    award.delete()


@transaction.atomic
def sync_award_visibility(award: EventAward) -> None:
    """The award was shown or hidden on the Awards page: keep its nomination's flag the same."""
    _set_published_for_award(award, published=award.published)


def _set_published_for_award(award: EventAward, *, published: bool) -> None:
    for nom in TalentNomination.objects.select_for_update().filter(
        linked_award=award,
        status=TalentNomination.Status.APPROVED,
        is_published_to_honors=not published,
    ):
        nom.is_published_to_honors = published
        nom.version += 1
        nom.field_updated_at = {
            **(nom.field_updated_at or {}),
            "is_published_to_honors": _now_iso(),
        }
        nom.save(
            update_fields=["is_published_to_honors", "version", "field_updated_at", "updated_at"]
        )


@transaction.atomic
def publish_talent_nomination(
    nomination_id: uuid.UUID | str,
    *,
    actor: MemberProfile,
) -> dict[str, Any]:
    """Explicitly publish an APPROVED nomination to Honors as a public-safe EventAward."""
    nom = (
        TalentNomination.objects.select_for_update(of=("self",))
        .select_related("festival", "reviewed_by", "linked_award", "linked_member")
        .get(pk=nomination_id)
    )
    if nom.status != TalentNomination.Status.APPROVED:
        raise NominationError("nomination_not_approved", http_status=409)

    award = nom.linked_award or EventAward(festival=nom.festival)
    _fill_public_award(award, nom)
    award.published = True
    award.save()
    nom.linked_award = award

    nom.is_published_to_honors = True
    nom.version += 1
    nom.field_updated_at = {**(nom.field_updated_at or {}), "is_published_to_honors": _now_iso()}
    nom.save(
        update_fields=[
            "linked_award",
            "is_published_to_honors",
            "version",
            "field_updated_at",
            "updated_at",
        ]
    )

    record(
        actor,
        "nomination.published",
        "talent_nomination",
        nom.pk,
        nom.reference_code,
        {"reference_code": nom.reference_code, "award_id": str(award.id)},
    )
    return {
        "id": nom.id,
        "reference_code": nom.reference_code,
        "status": nom.status,
        "is_published_to_honors": nom.is_published_to_honors,
        "linked_award_id": award.id,
        "item": _serialize_staff_nomination(nom),
    }


@transaction.atomic
def unpublish_talent_nomination(
    nomination_id: uuid.UUID | str,
    *,
    actor: MemberProfile,
) -> dict[str, Any]:
    """Unpublish a nomination from public Honors (keeps status APPROVED)."""
    nom = (
        TalentNomination.objects.select_for_update(of=("self",))
        .select_related("festival", "linked_award")
        .get(pk=nomination_id)
    )
    if nom.status != TalentNomination.Status.APPROVED:
        raise NominationError("nomination_not_approved", http_status=409)

    if nom.linked_award is not None and nom.linked_award.published:
        nom.linked_award.published = False
        nom.linked_award.save(update_fields=["published", "updated_at"])

    nom.is_published_to_honors = False
    nom.version += 1
    nom.field_updated_at = {**(nom.field_updated_at or {}), "is_published_to_honors": _now_iso()}
    nom.save(update_fields=["is_published_to_honors", "version", "field_updated_at", "updated_at"])

    record(
        actor,
        "nomination.unpublished",
        "talent_nomination",
        nom.pk,
        nom.reference_code,
        {"reference_code": nom.reference_code, "award_id": str(nom.linked_award_id or "")},
    )
    return {
        "id": nom.id,
        "reference_code": nom.reference_code,
        "status": nom.status,
        "is_published_to_honors": nom.is_published_to_honors,
        "linked_award_id": nom.linked_award_id,
        "item": _serialize_staff_nomination(nom),
    }
