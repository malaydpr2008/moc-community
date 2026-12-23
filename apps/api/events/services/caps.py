"""Spec 024: canonical sport-vs-cultural cap checks and registration lifecycle transitions."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from django.db import transaction
from django.db.models import Q

from accounts.models import MemberProfile
from core.history import diff, record
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    RegistrationRequest,
)

ACTIVE_STATUSES = (EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN)
CULTURAL_KINDS = (ActivityModule.Kind.CULTURAL, ActivityModule.Kind.OTHER)
CULTURAL_TEMPLATES = (
    ActivityModule.TemplateType.JUDGE_RUBRIC,
    ActivityModule.TemplateType.PARTICIPATION,
)
CapBucket = Literal["sports", "cultural", "total"]
# "total" is main games and cultural events together (spec 033).
BUCKETS: tuple[CapBucket, ...] = ("sports", "cultural", "total")


class CapError(Exception):
    """Domain error for invalid festival registration lifecycle transitions."""

    def __init__(self, code: str, *, http_status: int = 409, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status
        self.params = params

    def to_payload(self) -> dict[str, Any]:
        return {"code": self.code, "detail": self.code, **self.params}


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def is_fun_module(module: ActivityModule) -> bool:
    """Spec 032 FR-011: open to everyone, never counted, no limit on places."""
    return module.kind == ActivityModule.Kind.FUN


def counts_toward_limit(module: ActivityModule) -> bool:
    """A fun game never counts, whatever ``counts_toward_cap`` says."""
    return bool(module.counts_toward_cap) and not is_fun_module(module)


def place_limit(category: EventCategory) -> int | None:
    """How many entries the group takes; ``None`` when there is no limit (always in fun games)."""
    if is_fun_module(category.module):
        return None
    return category.max_participants or None


def is_cultural_module(module: ActivityModule) -> bool:
    """Return True if the activity counts toward the cultural bucket (else sports)."""
    if is_fun_module(module):
        return False  # Spec 032: a fun game may use a no-marks style and still isn't cultural.
    return module.kind in CULTURAL_KINDS or module.template_type in CULTURAL_TEMPLATES


def _bucket_for_module(module: ActivityModule) -> CapBucket:
    return "cultural" if is_cultural_module(module) else "sports"


def _bucket_limit(festival: Festival, bucket: CapBucket) -> int | None:
    if bucket == "total":
        return festival.max_total_per_person
    if bucket == "cultural":
        return festival.max_cultural_per_person
    return festival.max_sports_per_person


def _split_distinct_modules(
    festival: Festival, modules: Iterable[ActivityModule]
) -> dict[CapBucket, set[UUID]]:
    buckets: dict[CapBucket, set[UUID]] = {"sports": set(), "cultural": set(), "total": set()}
    for module in modules:
        if module is None or module.festival_id != festival.id:
            continue
        if not counts_toward_limit(module):
            continue
        buckets[_bucket_for_module(module)].add(module.id)
        buckets["total"].add(module.id)
    return buckets


def _new_violations(
    festival: Festival,
    before: dict[CapBucket, set[UUID]],
    after: dict[CapBucket, set[UUID]],
) -> list[dict[str, Any]]:
    """Limits broken by the step from ``before`` to ``after``; what was there already is left."""
    return [
        {
            "code": "entry_limit_exceeded",
            "bucket": bucket,
            "current": len(before[bucket]),
            "combined": len(after[bucket]),
            "limit": limit,
        }
        for bucket in BUCKETS
        if (limit := _bucket_limit(festival, bucket)) is not None
        and after[bucket] - before[bucket]
        and len(after[bucket]) > limit
    ]


def evaluate_selection_caps(
    festival: Festival, modules: Iterable[ActivityModule]
) -> dict[str, Any]:
    """Validate distinct activity counts in a single selection against festival limits.

    Multiple categories under the same ActivityModule count as 1 distinct activity (Q1: A).
    A ``None`` limit means unlimited.
    """
    buckets = _split_distinct_modules(festival, modules)
    sports_limit = festival.max_sports_per_person
    cultural_limit = festival.max_cultural_per_person
    violations: list[dict[str, Any]] = []

    for bucket in BUCKETS:
        limit = _bucket_limit(festival, bucket)
        selected = len(buckets[bucket])
        if limit is not None and selected > limit:
            violations.append(
                {
                    "code": "entry_limit_exceeded",
                    "bucket": bucket,
                    "selected": selected,
                    "limit": limit,
                }
            )

    return {
        "ok": not violations,
        "sports_count": len(buckets["sports"]),
        "cultural_count": len(buckets["cultural"]),
        "sports_limit": sports_limit,
        "cultural_limit": cultural_limit,
        "sports_module_ids": buckets["sports"],
        "cultural_module_ids": buckets["cultural"],
        "violations": violations,
    }


def _existing_modules_for_member(
    festival: Festival,
    member: MemberProfile,
    *,
    exclude_request_id: Any = None,
    include_waiting_requests: bool = True,
) -> list[ActivityModule]:
    """Return distinct modules occupied by active registrations and pending WAITING requests."""
    modules_by_id: dict[UUID, ActivityModule] = {}

    reg_modules = (
        ActivityModule.objects.filter(festival=festival)
        .filter(
            Q(
                categories__registrations__member=member,
                categories__registrations__status__in=ACTIVE_STATUSES,
            )
            | Q(
                categories__registrations__team__members__member=member,
                categories__registrations__status__in=ACTIVE_STATUSES,
            )
        )
        .distinct()
    )
    for mod in reg_modules:
        modules_by_id[mod.id] = mod

    if include_waiting_requests:
        from accounts.services.member_import import (
            _key as normalize_text_key,
        )
        from accounts.services.member_import import (
            _same_identity_with_namesake_isolation,
        )
        from accounts.services.phones import normalize_phone

        waiting_qs = RegistrationRequest.objects.filter(
            festival=festival,
            status=RegistrationRequest.Status.WAITING,
        ).filter(Q(matched_member=member) | Q(matched_member__isnull=True))
        if exclude_request_id is not None:
            waiting_qs = waiting_qs.exclude(pk=exclude_request_id)

        m_name = normalize_text_key(member.full_name)
        m_father = normalize_text_key(member.father_or_spouse_name)
        m_village = normalize_text_key(member.village_unit)
        m_phone = (normalize_phone(member.phone) or member.phone or "") if member.phone else ""

        cat_ids: set[str] = set()
        for req in waiting_qs.only(
            "matched_member_id",
            "full_name",
            "father_or_spouse_name",
            "village_unit",
            "phone",
            "items",
        ):
            if req.matched_member_id is None:
                r_phone = (normalize_phone(req.phone) or req.phone or "") if req.phone else ""
                if not _same_identity_with_namesake_isolation(
                    m_name,
                    m_father,
                    m_village,
                    m_phone,
                    normalize_text_key(req.full_name),
                    normalize_text_key(req.father_or_spouse_name),
                    normalize_text_key(req.village_unit),
                    r_phone,
                ):
                    continue
            for item in req.items or []:
                cid = item.get("category_id") if isinstance(item, dict) else None
                if cid:
                    cat_ids.add(str(cid))
        if cat_ids:
            for mod in (
                ActivityModule.objects.filter(festival=festival, categories__id__in=cat_ids)
                .distinct()
                .all()
            ):
                modules_by_id[mod.id] = mod

    return list(modules_by_id.values())


def evaluate_member_combined_caps(
    festival: Festival,
    member: MemberProfile | None,
    incoming_modules: Iterable[ActivityModule],
    *,
    exclude_request_id: Any = None,
    extra_existing_modules: Iterable[ActivityModule] = (),
    include_waiting_requests: bool = True,
) -> dict[str, Any]:
    """Check a participant's existing + incoming distinct activities against festival limits.

    Adding another category inside an already-entered ActivityModule never triggers a new
    distinct-module violation (Q1: A). A ``None`` limit means unlimited.
    """
    existing_list: list[ActivityModule] = list(extra_existing_modules)
    if member is not None:
        existing_list.extend(
            _existing_modules_for_member(
                festival,
                member,
                exclude_request_id=exclude_request_id,
                include_waiting_requests=include_waiting_requests,
            )
        )

    existing_buckets = _split_distinct_modules(festival, existing_list)
    incoming_buckets = _split_distinct_modules(festival, incoming_modules)

    sports_limit = festival.max_sports_per_person
    cultural_limit = festival.max_cultural_per_person
    combined_buckets = {b: existing_buckets[b] | incoming_buckets[b] for b in BUCKETS}
    violations = _new_violations(festival, existing_buckets, combined_buckets)

    return {
        "ok": not violations,
        "sports_current": len(existing_buckets["sports"]),
        "sports_combined": len(combined_buckets["sports"]),
        "sports_limit": sports_limit,
        "cultural_current": len(existing_buckets["cultural"]),
        "cultural_combined": len(combined_buckets["cultural"]),
        "cultural_limit": cultural_limit,
        "total_combined": len(combined_buckets["total"]),
        "total_limit": festival.max_total_per_person,
        "violations": violations,
    }


def limit_problems(
    festival: Festival, current: Iterable[ActivityModule], incoming: Iterable[ActivityModule] = ()
) -> list[dict[str, Any]]:
    """The one rule, for callers that already know a person's games (sheets, the people list).

    With ``incoming`` only what the new games break is returned; without it, whether what the
    person has now is too much.
    """
    now, new = list(current), list(incoming)
    before = _split_distinct_modules(festival, now if new else [])
    after = _split_distinct_modules(festival, [*now, *new])
    return _new_violations(festival, before, after)


def assert_ready_to_open(festival: Festival) -> None:
    """Spec 032 FR-028: a game nobody could join must be fixed or taken off the form first."""
    from events.services.readiness import BLOCK, check

    blocking = [i for i in check(festival)["items"] if i["level"] == BLOCK]
    if blocking:
        raise CapError(
            "not_ready_to_open",
            http_status=409,
            games=[
                {"name": i["module_name"], "name_hi": i["module_name_hi"], "code": i["code"]}
                for i in blocking
            ],
        )


def set_festival_registration_state(
    festival: Festival,
    action: str,
    *,
    publish_if_draft: bool = True,
    actor: MemberProfile | None,
) -> dict[str, Any]:
    """Atomically open or close registration for a festival and record history."""
    if action not in ("open", "close"):
        raise ValueError(f"Unsupported registration state action: {action!r}")

    with transaction.atomic():
        locked = Festival.objects.select_for_update().get(pk=festival.pk)
        before = {
            "status": locked.status,
            "is_published": locked.is_published,
            "public_intake_open": locked.public_intake_open,
        }
        now_iso = _now_iso()
        stamps = dict(locked.field_updated_at or {})
        changed_fields: list[str] = []

        if action == "open":
            if locked.status in (Festival.Status.COMPLETED, Festival.Status.ARCHIVED):
                raise CapError(
                    "invalid_registration_transition",
                    http_status=409,
                    status=locked.status,
                    action=action,
                )
            if locked.is_practice:
                raise CapError("practice_hidden", action=action)
            assert_ready_to_open(locked)
            if not locked.public_intake_open:
                locked.public_intake_open = True
                stamps["public_intake_open"] = now_iso
                changed_fields.append("public_intake_open")
            if publish_if_draft and not locked.is_published:
                locked.is_published = True
                stamps["is_published"] = now_iso
                changed_fields.append("is_published")
            if locked.status in (
                Festival.Status.DRAFT,
                Festival.Status.REGISTRATION_CLOSED,
            ):
                locked.status = Festival.Status.OPEN_FOR_REGISTRATION
                stamps["status"] = now_iso
                changed_fields.append("status")
            history_action = "festival.registration_opened"
        else:
            if locked.status == Festival.Status.DRAFT:
                raise CapError(
                    "invalid_registration_transition",
                    http_status=409,
                    status=locked.status,
                    action=action,
                )
            if locked.public_intake_open:
                locked.public_intake_open = False
                stamps["public_intake_open"] = now_iso
                changed_fields.append("public_intake_open")
            if locked.status not in (
                Festival.Status.LIVE,
                Festival.Status.COMPLETED,
                Festival.Status.ARCHIVED,
                Festival.Status.REGISTRATION_CLOSED,
            ):
                locked.status = Festival.Status.REGISTRATION_CLOSED
                stamps["status"] = now_iso
                changed_fields.append("status")
            history_action = "festival.registration_closed"

        if changed_fields:
            locked.field_updated_at = stamps
            locked.version += 1
            locked.save(
                update_fields=[
                    *changed_fields,
                    "field_updated_at",
                    "version",
                    "updated_at",
                ]
            )
            after = {
                "status": locked.status,
                "is_published": locked.is_published,
                "public_intake_open": locked.public_intake_open,
            }
            record(
                actor,
                history_action,
                "festival",
                locked.pk,
                locked.display_title,
                diff(before, after),
            )

        waiting_requests_count = RegistrationRequest.objects.filter(
            festival=locked,
            status=RegistrationRequest.Status.WAITING,
        ).count()
        unpaired_doubles_count = EventRegistration.objects.filter(
            category__module__festival=locked,
            category__entry_type=EventCategory.EntryType.DOUBLES,
            needs_partner=True,
            status__in=ACTIVE_STATUSES,
        ).count()

        return {
            "festival_id": locked.id,
            "slug": locked.slug,
            "status": locked.status,
            "is_published": locked.is_published,
            "public_intake_open": locked.public_intake_open,
            "waiting_requests_count": waiting_requests_count,
            "unpaired_doubles_count": unpaired_doubles_count,
            "version": locked.version,
        }
