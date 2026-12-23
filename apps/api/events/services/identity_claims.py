"""Linking a card to an account: "this is me", "this is my child", and the status strip."""

from __future__ import annotations

import secrets
import uuid
from datetime import timedelta
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Count, Q, QuerySet
from django.utils import timezone

from accounts.models import GuardianLink, MemberProfile, community_today
from accounts.services import auto_approval
from accounts.services.guests import CLAIM_ALPHABET, merge_guest_into_profile
from core.history import record
from events.models import (
    ActivityModule,
    Draw,
    EventCategory,
    EventRegistration,
    Festival,
    IdentityClaimRequest,
    PerformanceEntry,
    RegistrationEditSuggestion,
)
from events.services.intake import ACTIVE_STATUSES
from events.services.participant_sheet import project_custom_intake_responses

ANSWER_SHOWN_FOR = timedelta(days=3)
AUTO_REJECT_AFTER_MERGE_NOTE = "Already claimed and verified"
Relation = IdentityClaimRequest.Relation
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
        "email": guest.email,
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
        "relation": claim.relation,
        "auto_approved": claim.auto_approved,
        "is_linked": claim.guardian_link_id is not None,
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
    relation: str = Relation.SELF,
) -> IdentityClaimRequest:
    """Ask to join a card to one's account, or to link a child's card to it.

    Approved at once when the phone number and email both match (ADR 0005), else PENDING. The
    caller is told only which of the two it was.
    """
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
    if (
        relation == Relation.CHILD
        and GuardianLink.objects.filter(guardian=actor, child=target).exists()
    ):
        raise IdentityClaimError("already_linked", http_status=409)

    clear_case = _approves_itself(actor, target, relation)
    cleaned_note = (verification_note or "").strip()[:500]
    try:
        with transaction.atomic():
            claim = (
                IdentityClaimRequest.objects.select_for_update()
                .filter(
                    requester=actor,
                    target_guest=target,
                    status=IdentityClaimRequest.Status.PENDING,
                )
                .first()
            )
            if claim is not None:
                if claim.relation == relation and not clear_case:
                    raise IdentityClaimError("duplicate_pending_claim", http_status=409)
                # They chose the wrong one first, or have filled in their phone number since.
                claim.relation = relation
                claim.verification_note = cleaned_note or claim.verification_note
                claim.save(update_fields=["relation", "verification_note", "updated_at"])
            else:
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
                    relation=relation,
                    status=IdentityClaimRequest.Status.PENDING,
                )
            if clear_case:
                claim = _approve(claim.pk, actor=None)
    except IntegrityError as exc:
        raise IdentityClaimError("duplicate_pending_claim", http_status=409) from exc

    return claim


def _approves_itself(account: MemberProfile, card: MemberProfile, relation: str) -> bool:
    if relation == Relation.CHILD:
        return auto_approval.may_link_child(account, card)
    if not auto_approval.may_join_self(account, card):
        return False
    from events.services.people import PeopleError, refuse_clashes

    try:
        refuse_clashes(account, card)
    except PeopleError:
        return False  # Partners of each other, or opponents: these are two people.
    return True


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
    """Staff approve a claim: the card is joined to the account, or linked as a child."""
    return _serialize_claim_staff_item(_approve(claim_id, actor=actor, review_note=review_note), {})


def _approve(
    claim_id: uuid.UUID | str, *, actor: MemberProfile | None, review_note: str = ""
) -> IdentityClaimRequest:
    """Joining also rejects other claims on the card. ``actor`` is None when the site approves."""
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

        automatic = actor is None
        # Asked again with both cards locked: a detail may have changed since.
        if automatic and not _approves_itself(requester, target_guest, claim.relation):
            return claim

        if claim.relation == Relation.CHILD:
            link, _ = GuardianLink.objects.get_or_create(
                guardian=requester,
                child=target_guest,
                defaults={"approved_by": actor, "auto_approved": automatic},
            )
            claim.guardian_link = link
            claim.status = IdentityClaimRequest.Status.APPROVED
            claim.auto_approved = automatic
            claim.reviewed_by = actor
            claim.reviewed_at = now
            claim.review_note = cleaned_note
            claim.save()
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
                    "linked_child_id": str(target_guest.id),
                    "automatic": automatic,
                },
            )
            return _claim_for_staff(claim)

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
        claim.auto_approved = automatic
        claim.reviewed_by = actor
        claim.reviewed_at = now
        claim.review_note = cleaned_note
        claim.save(
            update_fields=[
                "auto_approved",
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
                "automatic": automatic,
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

        return _claim_for_staff(claim)


def _claim_for_staff(claim: IdentityClaimRequest) -> IdentityClaimRequest:
    return IdentityClaimRequest.objects.select_related(
        "requester", "target_guest", "reviewed_by"
    ).get(pk=claim.pk)


@transaction.atomic
def remove_link(link: GuardianLink, *, actor: MemberProfile) -> None:
    """The parent or staff take a link back. The child's entries stay as they are."""
    child, guardian = link.child, link.guardian
    record(
        actor,
        "member.child_unlinked",
        "member",
        child.pk,
        child.full_name,
        {"guardian_id": str(guardian.pk)},
    )
    link.delete()


def cards_that_fit(actor: MemberProfile) -> list[dict[str, Any]]:
    """Unclaimed cards in an event where phone number and email both match, to link with a tap."""
    linked = set(GuardianLink.objects.filter(guardian=actor).values_list("child_id", flat=True))
    cards = [c for c in auto_approval.matching_cards(actor) if c.id not in linked]
    out: list[dict[str, Any]] = []
    for card in cards:
        regs = list(
            EventRegistration.objects.filter(
                status__in=ACTIVE_STATUSES,
                category__module__festival__is_casual_bucket=False,
                category__module__festival__is_published=True,
            )
            .filter(Q(member=card) | Q(team__members__member=card))
            .select_related("category__module__festival")
            .order_by("-category__module__festival__start_date", "category__module__display_order")
            .distinct()
        )
        if not regs:
            continue
        festival = regs[0].category.module.festival
        games = {
            r.category.module_id: {
                "name": r.category.module.name,
                "name_hi": r.category.module.name_hi,
            }
            for r in regs
            if r.category.module.festival_id == festival.id
        }
        out.append(
            {
                "member_id": card.id,
                "name": card.full_name,
                "name_hi": card.full_name_hi or "",
                "village_unit": card.village_unit,
                "village_unit_hi": card.village_unit_hi or "",
                "event_slug": festival.slug,
                "event_title": festival.title,
                "event_title_hi": festival.title_hi,
                "games": list(games.values()),
                "maybe_me": auto_approval.names_alike(actor, card),
            }
        )
    return out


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


def _news_for(asked: QuerySet[Any]) -> QuerySet[Any]:
    """What still waits, and answers of the last days. Nobody is told the same thing for ever."""
    recent = timezone.now() - ANSWER_SHOWN_FOR
    return asked.filter(Q(status="PENDING") | Q(reviewed_at__gte=recent))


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
            "relation": c.relation,
            "review_note": c.review_note,
            "created_at": c.created_at,
        }
        for c in _news_for(IdentityClaimRequest.objects.filter(festival=festival, requester=actor))
        .select_related("target_guest")
        .order_by("-created_at")
    ]

    suggestion_qs = (
        _news_for(
            RegistrationEditSuggestion.objects.filter(festival=festival, submitted_by_member=actor)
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

    return {
        "member_id": str(actor.id),
        "display_name": actor.full_name,
        "display_name_hi": actor.full_name_hi or actor.full_name,
        "my_entries": my_entries,
        "my_claims": my_claims,
        "my_edit_suggestions": my_edit_suggestions,
    }
