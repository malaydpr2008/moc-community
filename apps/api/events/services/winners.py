"""Winners (podiums) per activity group, from results that are already public (spec 015).

Games: a knockout's final (1st, 2nd; the semi-final losers share 3rd) once the final is played;
a league's top three once every match is played. Stage events: the published final ranks 1–3.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Max
from django.db.models.functions import Coalesce
from django.utils import timezone

from core.history import diff, record
from events.models import (
    ActivityModule,
    CategoryPodium,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
)
from events.services.standings import compute_category_standings

DONE = [Match.Status.COMPLETED, Match.Status.WALKOVER]
# When a match was over. Those finished before quick control have only the second one.
ENDED = Coalesce("ended_at", "updated_at")
ACTIVE_PODIUM_REG_STATUSES = (
    EventRegistration.Status.REGISTERED,
    EventRegistration.Status.CHECKED_IN,
)
MAX_TIED_PER_RANK = 4
MAX_PODIUM_TOTAL = 12


class PodiumError(ValueError):
    """A refused podium save: a stable ``code`` for the web to translate, plus English text."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _place(
    rank: int,
    reg: EventRegistration | None,
    request: Any,
    *,
    result_note: str = "",
) -> dict[str, Any] | None:
    if reg is None:
        return None
    avatar = None
    if reg.member is not None and reg.member.avatar:
        url = reg.member.avatar.url
        avatar = request.build_absolute_uri(url) if request is not None else url
    return {
        "rank": rank,
        "registration_id": str(reg.id),
        "name": reg.display_name,
        "avatar_url": avatar,
        "result_note": result_note or "",
    }


def category_podium_snapshot(category: EventCategory) -> dict[str, Any]:
    """Normalized podium snapshot used for sync conflict detection and history diffs."""
    places = [
        {
            "rank": row.rank,
            "registration_id": str(row.registration_id),
            "result_note": row.result_note or "",
        }
        for row in category.manual_podium.all()
    ]
    places.sort(key=lambda r: (r["rank"], r["registration_id"], r["result_note"]))
    return {
        "podium_places": places,
        "winners_published": bool(category.winners_published),
    }


def _loser(match: Match) -> EventRegistration | None:
    if match.winner_registration_id is None:
        return None
    if match.winner_registration_id == match.side_a_registration_id:
        return match.side_b_registration
    return match.side_a_registration


def _knockout_places(category: EventCategory, request: Any) -> list[dict[str, Any]]:
    matches = list(
        Match.objects.filter(category=category)
        .exclude(score_payload__has_key="bye")
        .select_related(
            "winner_registration__member",
            "winner_registration__team",
            "side_a_registration__member",
            "side_a_registration__team",
            "side_b_registration__member",
            "side_b_registration__team",
        )
    )
    if not matches:
        return []
    third = next((m for m in matches if m.stage == "THIRD"), None)
    tree = [m for m in matches if m.stage not in ("THIRD", "GROUP")]
    if not tree:
        return []
    last_round = max(m.round_number for m in tree)
    finals = [m for m in tree if m.round_number == last_round and m.next_match_id is None]
    if len(finals) != 1 or finals[0].status not in DONE or finals[0].winner_registration is None:
        return []
    final = finals[0]
    places = [_place(1, final.winner_registration, request), _place(2, _loser(final), request)]
    if third is not None:
        # Spec 012: with a 3rd-place match, only its winner is third.
        if third.status in DONE and third.winner_registration is not None:
            places.append(_place(3, third.winner_registration, request))
    else:
        for semi in (m for m in tree if m.next_match_id == final.id and m.status in DONE):
            places.append(_place(3, _loser(semi), request))
    return [p for p in places if p is not None]


def _league_places(category: EventCategory, request: Any) -> list[dict[str, Any]]:
    matches = Match.objects.filter(category=category).exclude(score_payload__has_key="bye")
    if (
        not matches.exists()
        or matches.exclude(status__in=DONE).exists()
        or matches.filter(score_payload__has_key="result_later").exists()
    ):
        return []
    rows = compute_category_standings(category)[:3]
    found = EventRegistration.objects.select_related("member", "team").in_bulk(
        [r["registration_id"] for r in rows]
    )
    regs = {str(key): value for key, value in found.items()}
    places = [
        _place(index, regs.get(str(row["registration_id"])), request)
        for index, row in enumerate(rows, start=1)
    ]
    return [p for p in places if p is not None]


def _stage_places(category: EventCategory, request: Any) -> list[dict[str, Any]]:
    if not category.winners_published:
        return []
    entries = (
        category.performances.filter(final_rank__isnull=False, final_rank__lte=3)
        .select_related("registration__member", "registration__team")
        .order_by("final_rank")
    )
    return [p for e in entries if (p := _place(e.final_rank, e.registration, request))]


def _manual_places(category: EventCategory, request: Any) -> list[dict[str, Any]]:
    if not category.winners_published:
        return []
    rows = category.manual_podium.select_related(
        "registration__member", "registration__team"
    ).order_by("rank", "created_at")
    return [
        p for r in rows if (p := _place(r.rank, r.registration, request, result_note=r.result_note))
    ]


def category_podium(category: EventCategory, request: Any = None) -> list[dict[str, Any]]:
    # Spec 022 FR-006: explicit quick podium wins when published.
    manual = _manual_places(category, request)
    if manual:
        return manual
    module = category.module
    if module.template_type in (
        ActivityModule.TemplateType.JUDGE_RUBRIC,
        ActivityModule.TemplateType.PARTICIPATION,
    ):
        return _stage_places(category, request)
    if category.format in (
        EventCategory.Format.KNOCKOUT,
        EventCategory.Format.GROUPS_KNOCKOUT,
    ):
        return _knockout_places(category, request)
    if category.format == EventCategory.Format.ROUND_ROBIN:
        return _league_places(category, request)
    return []


@transaction.atomic
def save_quick_podium(
    category: EventCategory,
    places: list[dict[str, Any]],
    *,
    publish: bool = True,
    actor: Any = None,
    request: Any = None,
    field_timestamps: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Spec 022 / Spec 030: save explicit 1st/2nd/3rd places with ties and result notes."""
    if not places:
        raise PodiumError(
            "podium_empty", "At least one winner is required (use DELETE to clear the podium)."
        )
    if len(places) > MAX_PODIUM_TOTAL:
        raise PodiumError(
            "podium_too_many_places",
            f"At most {MAX_PODIUM_TOTAL} total podium places are allowed.",
        )

    rank_counts = {1: 0, 2: 0, 3: 0}
    seen_regs: set[str] = set()
    reg_ids: list[UUID] = []
    parsed_rows: list[tuple[int, UUID, str]] = []
    for row in places:
        try:
            rank = int(row["rank"])
        except (KeyError, TypeError, ValueError) as exc:
            raise PodiumError("invalid_podium_rank", "Rank must be 1, 2, or 3.") from exc
        if rank not in (1, 2, 3):
            raise PodiumError("invalid_podium_rank", "Rank must be 1, 2, or 3.")
        try:
            reg_uuid = UUID(str(row["registration_id"]))
        except (KeyError, ValueError, TypeError) as exc:
            raise PodiumError(
                "invalid_registration_id", "Every winner must have a valid registration_id UUID."
            ) from exc
        result_note = str(row.get("result_note") or "").strip()[:120]
        reg_ids.append(reg_uuid)
        parsed_rows.append((rank, reg_uuid, result_note))

    regs_by_id = EventRegistration.objects.filter(
        category=category,
        pk__in=reg_ids,
        status__in=ACTIVE_PODIUM_REG_STATUSES,
    ).in_bulk()

    cleaned: list[tuple[int, EventRegistration, str]] = []
    for rank, reg_uuid, result_note in parsed_rows:
        reg = regs_by_id.get(reg_uuid)
        if reg is None:
            raise PodiumError(
                "podium_entry_not_active", "Every winner must be an active entry in this list."
            )
        reg_key = str(reg.pk)
        if reg_key in seen_regs:
            raise PodiumError("podium_duplicate_entry", "The same entry cannot hold two places.")
        seen_regs.add(reg_key)
        rank_counts[rank] += 1
        if rank_counts[rank] > MAX_TIED_PER_RANK:
            raise PodiumError(
                "podium_too_many_tied",
                f"At most {MAX_TIED_PER_RANK} tied entries are allowed per rank.",
            )
        cleaned.append((rank, reg, result_note))

    before = category_podium_snapshot(category)
    ts = _now_iso()
    cat_stamps = dict(
        field_timestamps if field_timestamps is not None else (category.field_updated_at or {})
    )
    if field_timestamps is None:
        cat_stamps["podium_places"] = ts
        cat_stamps["winners_published"] = ts

    category.version += 1
    category.winners_published = bool(publish and cleaned)
    category.winners_published_at = timezone.now() if category.winners_published else None
    category.field_updated_at = cat_stamps
    category.save(
        update_fields=[
            "winners_published",
            "winners_published_at",
            "version",
            "field_updated_at",
            "updated_at",
        ]
    )

    category.manual_podium.all().delete()
    row_stamps = {"rank": ts, "registration_id": ts, "result_note": ts}
    for rank, reg, result_note in cleaned:
        CategoryPodium.objects.create(
            category=category,
            rank=rank,
            registration=reg,
            result_note=result_note,
            recorded_by=actor,
            version=category.version,
            field_updated_at=row_stamps,
        )

    after = category_podium_snapshot(category)
    if actor is not None:
        changes = diff(before, after)
        record(
            actor,
            "event.podium.save",
            "category",
            category.pk,
            category.display_name,
            changes or {"count": len(cleaned), "published": category.winners_published},
        )
    return [
        p
        for r in category.manual_podium.select_related(
            "registration__member", "registration__team"
        ).order_by("rank", "created_at")
        if (p := _place(r.rank, r.registration, request, result_note=r.result_note))
    ]


@transaction.atomic
def clear_quick_podium(category: EventCategory, actor: Any = None) -> None:
    before = category_podium_snapshot(category)
    ts = _now_iso()
    cat_stamps = dict(category.field_updated_at or {})
    cat_stamps["podium_places"] = ts
    cat_stamps["winners_published"] = ts

    category.manual_podium.all().delete()
    category.winners_published = False
    category.winners_published_at = None
    category.version += 1
    category.field_updated_at = cat_stamps
    category.save(
        update_fields=[
            "winners_published",
            "winners_published_at",
            "version",
            "field_updated_at",
            "updated_at",
        ]
    )
    after = category_podium_snapshot(category)
    if actor is not None:
        changes = diff(before, after)
        record(actor, "event.podium.clear", "category", category.pk, category.display_name, changes)


def last_ends(festival: Festival) -> dict[UUID, datetime]:
    """When the last match of each group was over. The final decides a knockout, and no tap says
    "posted" there."""
    return dict(
        Match.objects.filter(category__module__festival=festival, status__in=DONE)
        .exclude(score_payload__has_key="bye")
        .order_by()
        .values_list("category")
        .annotate(at=Max(ENDED))
    )


def festival_winners(festival: Festival, request: Any = None) -> list[dict[str, Any]]:
    """Every activity group of the event that has its winners, in activity order."""
    result = []
    ends = last_ends(festival)
    categories = (
        EventCategory.objects.filter(module__festival=festival)
        .select_related("module__activity_type", "division")
        .order_by("module__display_order", "module__name", "created_at")
    )
    for category in categories:
        places = category_podium(category, request)
        if places:
            activity = category.module.activity_type
            result.append(
                {
                    # Spec 011 Part C: for the Winners page filters.
                    "activity_slug": activity.slug if activity else category.module.slug,
                    "activity_icon": activity.icon if activity else "",
                    "division_slug": category.division.slug if category.division else "",
                    "year": festival.start_date.year if festival.start_date else None,
                    "category_id": str(category.id),
                    "category_name": category.name,
                    "category_name_hi": category.name_hi,
                    "module_name": category.module.name,
                    "module_name_hi": category.module.name_hi,
                    "module_slug": category.module.slug,
                    "festival_slug": festival.slug,
                    "festival_title": festival.title,
                    "festival_title_hi": festival.title_hi,
                    "decided_at": category.winners_published_at
                    or ends.get(category.pk, category.updated_at),
                    "places": places,
                }
            )
    return result


def festival_has_winners(festival: Festival) -> bool:
    return any(
        category_podium(c)
        for c in EventCategory.objects.filter(module__festival=festival).select_related("module")
    )


def latest_winners(limit: int = 6, request: Any = None) -> list[dict[str, Any]]:
    """Podiums across published events, the most recently decided first."""
    items: list[dict[str, Any]] = []
    for festival in Festival.objects.filter(is_published=True, is_casual_bucket=False).order_by(
        "-start_date", "-created_at"
    )[:10]:
        items.extend(festival_winners(festival, request))
    items.sort(key=lambda w: w["decided_at"], reverse=True)
    return items[:limit]


def public_festivals():  # noqa: ANN201
    return Festival.objects.filter(is_published=True, is_casual_bucket=False).order_by(
        "-start_date", "-created_at"
    )


def all_winners(
    request: Any = None, year: int | None = None, activity: str = "", group: str = ""
) -> dict[str, Any]:
    """Spec 011 Part C: winners of every published event, newest first, with the filter choices."""
    rows: list[dict[str, Any]] = []
    for festival in public_festivals():
        if year and (festival.start_date is None or festival.start_date.year != year):
            continue
        rows.extend(festival_winners(festival, request))
    activities: dict[str, dict[str, str]] = {}
    groups: dict[str, dict[str, str]] = {}
    years: set[int] = set()
    for row in rows:
        activities.setdefault(
            row["activity_slug"],
            {
                "slug": row["activity_slug"],
                "name": row["module_name"],
                "name_hi": row["module_name_hi"],
                "icon": row["activity_icon"],
            },
        )
        if row["division_slug"]:
            groups.setdefault(
                row["division_slug"],
                {
                    "slug": row["division_slug"],
                    "name": row["category_name"],
                    "name_hi": row["category_name_hi"],
                },
            )
    for festival in public_festivals():
        if festival.start_date:
            years.add(festival.start_date.year)
    if activity:
        rows = [r for r in rows if r["activity_slug"] == activity]
    if group:
        rows = [r for r in rows if r["division_slug"] == group]
    return {
        "items": rows,
        "years": sorted(years, reverse=True),
        "activities": list(activities.values()),
        "groups": list(groups.values()),
    }


def member_medals(member: Any) -> list[dict[str, Any]]:
    """Spec 011 Part C: the places a member won (alone, in a pair or a team), newest first."""
    mine = set(
        str(i) for i in EventRegistration.objects.filter(member=member).values_list("id", flat=True)
    ) | set(
        str(i)
        for i in EventRegistration.objects.filter(team__members__member=member).values_list(
            "id", flat=True
        )
    )
    if not mine:
        return []
    festivals = (
        public_festivals().filter(modules__categories__registrations__id__in=list(mine)).distinct()
    )
    medals = []
    for festival in festivals:
        for row in festival_winners(festival):
            for place in row["places"]:
                if place["registration_id"] in mine:
                    medals.append(
                        {
                            "rank": place["rank"],
                            "team_name": place["name"]
                            if place["name"] != getattr(member, "full_name", None)
                            else "",
                            "festival_slug": row["festival_slug"],
                            "festival_title": row["festival_title"],
                            "festival_title_hi": row["festival_title_hi"],
                            "year": row["year"],
                            "module_slug": row["module_slug"],
                            "module_name": row["module_name"],
                            "module_name_hi": row["module_name_hi"],
                            "activity_icon": row["activity_icon"],
                            "category_name": row["category_name"],
                            "category_name_hi": row["category_name_hi"],
                        }
                    )
    return medals
