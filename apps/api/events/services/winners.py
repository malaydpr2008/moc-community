"""Winners (podiums) per activity group, from results that are already public (spec 015).

Games: a knockout's final (1st, 2nd; the semi-final losers share 3rd) once the final is played;
a league's top three once every match is played. Stage events: the published final ranks 1–3.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Max, Q
from django.db.models.functions import Coalesce
from django.utils import timezone

from core.history import diff, record
from core.kept import kept
from events.models import (
    ActivityModule,
    CategoryPodium,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    PerformanceEntry,
)
from events.services.names import entry_name
from events.services.standings import compute_category_standings

DONE = [Match.Status.COMPLETED, Match.Status.WALKOVER]
# When a match was over. Those finished before quick control have only the second one.
ENDED = Coalesce("ended_at", "updated_at")
ACTIVE_PODIUM_REG_STATUSES = (
    EventRegistration.Status.REGISTERED,
    EventRegistration.Status.CHECKED_IN,
)
# Whose places are the ranks that the judges or the organizer posted.
STAGED = (ActivityModule.TemplateType.JUDGE_RUBRIC, ActivityModule.TemplateType.PARTICIPATION)
KNOCKOUTS = (EventCategory.Format.KNOCKOUT, EventCategory.Format.GROUPS_KNOCKOUT)
# What of a match says who won a group. Its points can be long and are not needed.
OF_MATCH = ("category", "stage", "round_number", "next_match", "status")
OF_MATCH += ("winner_registration", "side_a_registration", "side_b_registration")
MAX_TIED_PER_RANK = 4
MAX_PODIUM_TOTAL = 12
KEPT_SECONDS = 5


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
        "name_hi": entry_name(reg)[1],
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


# A place before the entry is read: its rank, the entry and the note of the organizer.
Spot = tuple[int, UUID | None, str]


def _loser(match: Match) -> UUID | None:
    if match.winner_registration_id is None:
        return None
    if match.winner_registration_id == match.side_a_registration_id:
        return match.side_b_registration_id
    return match.side_a_registration_id


def _knockout_spots(matches: list[Match]) -> list[Spot]:
    third = next((m for m in matches if m.stage == "THIRD"), None)
    tree = [m for m in matches if m.stage not in ("THIRD", "GROUP")]
    if not tree:
        return []
    last_round = max(m.round_number for m in tree)
    finals = [m for m in tree if m.round_number == last_round and m.next_match_id is None]
    if len(finals) != 1 or finals[0].status not in DONE or not finals[0].winner_registration_id:
        return []
    final = finals[0]
    if third is not None:
        # Spec 012: with a 3rd-place match, only its winner is third.
        thirds = [third.winner_registration_id] if third.status in DONE else []
    else:
        thirds = [_loser(m) for m in tree if m.next_match_id == final.pk and m.status in DONE]
    first_two: list[Spot] = [(1, final.winner_registration_id, ""), (2, _loser(final), "")]
    return first_two + [(3, entry, "") for entry in thirds]


def _league_spots(category: EventCategory, matches: list[Match]) -> list[Spot]:
    if any(m.status not in DONE or m.later for m in matches):  # type: ignore[attr-defined]
        return []
    spots: list[Spot] = []
    rank, above = 1, ""
    for place, row in enumerate(compute_category_standings(category), start=1):
        # Level on everything: they share the place, for a name must not decide who has won. The
        # organizers can enter the winners themselves, by lot or after one more match.
        if above != "name":
            rank = place
        if rank > 3:
            break
        spots.append((rank, UUID(str(row["registration_id"])), ""))
        above = row["tie_break"]
    return spots


def podiums(
    categories: Iterable[EventCategory], request: Any = None
) -> dict[UUID, list[dict[str, Any]]]:
    """The places of each group that has its winners; the others are not in the answer.

    The database is asked for all groups together. An event has a hundred of them, and the live
    list and the front page are made anew every few seconds. Only a league that is over still asks
    for its own table.
    """
    groups = {category.pk: category for category in categories}
    spots: dict[UUID, list[Spot]] = defaultdict(list)
    # Spec 022 FR-006: explicit quick podium wins when published.
    posted = [pk for pk, category in groups.items() if category.winners_published]
    rows = CategoryPodium.objects.filter(category__in=posted)
    for row in rows.order_by("rank", "created_at", "pk"):
        spots[row.category_id].append((row.rank, row.registration_id, row.result_note))
    rest = [category for pk, category in groups.items() if pk not in spots]
    staged = [c.pk for c in rest if c.winners_published and c.module.template_type in STAGED]
    ranked = PerformanceEntry.objects.filter(category__in=staged, final_rank__lte=3)
    for entry in ranked.order_by("final_rank", "order_number", "pk"):
        spots[entry.category_id].append((entry.final_rank or 0, entry.registration_id, ""))
    drawn = [
        category.pk
        for category in rest
        if category.module.template_type not in STAGED
        and category.format in (*KNOCKOUTS, EventCategory.Format.ROUND_ROBIN)
    ]
    matches: dict[UUID, list[Match]] = defaultdict(list)
    for match in (
        Match.objects.filter(category__in=drawn)
        # A final or a match for the third place that somebody won because nobody else came counts.
        .exclude(score_payload__has_key="bye", next_match__isnull=False)
        .annotate(later=Q(score_payload__has_key="result_later"))
        .only(*OF_MATCH)
    ):
        matches[match.category_id].append(match)
    for pk, own in matches.items():
        knockout = groups[pk].format in KNOCKOUTS
        spots[pk] = _knockout_spots(own) if knockout else _league_spots(groups[pk], own)
    entries = EventRegistration.objects.select_related("member", "team").in_bulk(
        {entry for own in spots.values() for _, entry, _ in own if entry}
    )
    found = {}
    for pk, own in spots.items():
        places = [
            place
            for rank, entry, note in own
            if (place := _place(rank, entries.get(entry), request, result_note=note))
        ]
        if places:
            found[pk] = places
    return found


def category_podium(category: EventCategory, request: Any = None) -> list[dict[str, Any]]:
    return podiums([category], request).get(category.pk, [])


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
    places_of = podiums(categories, request)
    for category in categories:
        if places := places_of.get(category.pk):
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


def kept_winners(festival: Festival) -> list[dict[str, Any]]:
    """The same for a crowd: each open page of the winners asks for them twice a minute. `forget` of
    the control board throws it away, so whoever saved the names sees them at once."""
    key = f"moc_community:winners:{festival.pk}"
    return kept(key, KEPT_SECONDS, lambda: festival_winners(festival))


def festival_has_winners(festival: Festival) -> bool:
    groups = EventCategory.objects.filter(module__festival=festival).select_related("module")
    return bool(podiums(groups))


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
