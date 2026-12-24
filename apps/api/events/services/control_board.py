"""Spec 046: what Control shows. Each place with what runs there and what comes next."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from django.core.cache import cache
from django.utils import timezone

from accounts.models import RoleAssignment
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    PerformanceEntry,
    ScheduleBlock,
    ScoringRequest,
    TeamMember,
)
from events.services.brackets import needs_winner
from events.services.caps import ACTIVE_STATUSES
from events.services.final_score import counted, is_missing, problem
from events.services.schedule import project_festival_schedule

FINISHED = (Match.Status.COMPLETED, Match.Status.WALKOVER)
DONE = (*FINISHED, Match.Status.CANCELLED)
ITEMS = 12  # What one place shows; more than one phone needs without internet.
RACE_ENTRIES = 120
CACHE_SECONDS = 3

MATCH_RELATED = (
    "category__module",
    "side_a_registration__member",
    "side_a_registration__team",
    "side_b_registration__member",
    "side_b_registration__team",
)


@dataclass(frozen=True)
class Planned:
    """From the schedule: when it should start, how long it takes, and on which track."""

    start: datetime | None
    minutes: int
    track_id: UUID
    order: int
    track_title: str
    track_title_hi: str


def planned_items(festival: Festival, now: datetime) -> dict[UUID, Planned]:
    """By match, performance and (for games without either) group id."""
    out: dict[UUID, Planned] = {}
    for track in project_festival_schedule(festival, now=now)["tracks"]:
        for block in track["blocks"]:
            key = block["match_id"] or block["performance_id"] or block["category_id"]
            if key is None or block["state"] == ScheduleBlock.State.SKIPPED:
                continue
            out[key] = Planned(
                start=block["projected_start_at"],
                minutes=block["duration_minutes"] or track["default_item_minutes"],
                track_id=track["id"],
                order=block["order_index"],
                track_title=track["title"],
                track_title_hi=track["title_hi"],
            )
    return out


def court_of(match: Match, plan: Planned | None) -> tuple[str, str]:
    """The court, table or ground. A track named like its game is no place of its own."""
    if match.court_or_table:
        same = plan and plan.track_title == match.court_or_table
        return match.court_or_table, plan.track_title_hi if same else ""
    module = match.category.module
    if plan and plan.track_title and plan.track_title not in (module.name, module.name_hi):
        return plan.track_title, plan.track_title_hi
    return "", ""


def place_key(match: Match, plan: Planned | None) -> str:
    return f"{match.category.module_id}:{court_of(match, plan)[0]}"


def planned_start(match: Match, plan: Planned | None) -> datetime | None:
    return match.scheduled_at or (plan.start if plan else None)


def sides_known(match: Match) -> bool:
    return bool(match.side_a_registration_id and match.side_b_registration_id)


def has_points(match: Match) -> bool:
    payload = match.score_payload or {}
    return bool(
        payload.get("innings") or payload.get("sets") or payload.get("rally_setup") is not None
    )


def state_of(match: Match) -> str:
    """Spec 057: Scoring and Results follow from the points; the rest are taps of people."""
    if match.status in DONE:
        return "FINISHED"
    if match.status != Match.Status.IN_PROGRESS:
        return "UPCOMING"
    if not counted(match.score_payload):
        return "LIVE"
    module = match.category.module
    over = not problem(module.template_type, module.template_config, match.score_payload)
    return "RESULTS" if over else "SCORING"


def _names(category: EventCategory) -> dict[str, str]:
    return {"group_name": category.name, "group_name_hi": category.name_hi}


def _item(kind: str, pk: Any, **more: Any) -> dict[str, Any]:
    return {
        "kind": kind,
        "id": str(pk),
        "category_id": None,
        "group_name": "",
        "group_name_hi": "",
        "round_label": "",
        "round_label_hi": "",
        "side_a": "",
        "side_b": "",
        "status": "READY",
        "state": "UPCOMING",
        "version": 0,
        "planned_at": None,
        "started_at": None,
        "ready_at": None,
        "soon_at": None,
        "also_playing": [],
        "needs_winner": False,
        "sides_known": True,
        "live_points": False,
        "entries": [],
        **more,
    }


def _match_item(match: Match, plan: Planned | None) -> dict[str, Any]:
    return _item(
        "MATCH",
        match.pk,
        category_id=str(match.category_id),
        **_names(match.category),
        round_label=match.round_label,
        round_label_hi=match.round_label_hi,
        side_a=match.side_a_name,
        side_b=match.side_b_name,
        status="LIVE"
        if match.status == Match.Status.IN_PROGRESS
        else ("ASIDE" if match.aside_at else "READY"),
        version=match.version,
        planned_at=planned_start(match, plan),
        started_at=match.started_at,
        ready_at=match.ready_at,
        soon_at=match.soon_at,
        state=state_of(match),
        needs_winner=needs_winner(match),
        sides_known=sides_known(match),
        live_points=has_points(match),
    )


def _order(item: dict[str, Any], far: datetime) -> tuple[Any, ...]:
    rank = {"LIVE": 0, "READY": 1, "ASIDE": 2}[item["status"]]
    # What was announced comes before what is only planned.
    begins = item["soon_at"] or item["planned_at"] or far
    return (rank, not item["sides_known"], item["soon_at"] is None, begins)


def _places(festival: Festival, now: datetime) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Everything that is not over, however long the list of a place is."""
    modules = list(festival.modules.order_by("display_order", "name"))
    plans = planned_items(festival, now)
    matches = list(
        Match.objects.filter(category__module__festival=festival)
        .exclude(score_payload__has_key="bye")
        .select_related(*MATCH_RELATED)
        .order_by("round_number", "bracket_position", "created_at")
    )
    performances = list(
        PerformanceEntry.objects.filter(category__module__festival=festival)
        .select_related("category__module", "registration__member", "registration__team")
        .order_by("category__created_at", "order_number", "created_at")
    )
    races = list(
        EventCategory.objects.filter(
            module__festival=festival, format=EventCategory.Format.DIRECT_PODIUM
        )
        .select_related("module")
        .prefetch_related("manual_podium")
    )
    entries: dict[UUID, list[dict[str, str]]] = defaultdict(list)
    for reg in EventRegistration.objects.filter(
        category__in=[c.pk for c in races], status__in=ACTIVE_STATUSES
    ).select_related("member", "team"):
        entries[reg.category_id].append({"id": str(reg.pk), "name": reg.display_name})

    places: dict[UUID, dict[str, dict[str, Any]]] = {m.pk: {} for m in modules}
    done = 0

    def place(module: ActivityModule, key: str, kind: str, name: str, name_hi: str) -> dict:
        return places[module.pk].setdefault(
            key,
            {
                "key": key,
                "kind": kind,
                "module_id": str(module.pk),
                "module_name": module.name,
                "module_name_hi": module.name_hi,
                "module_slug": module.slug,
                "module_live": module.live_status,
                "name": name,
                "name_hi": name_hi,
                "items": [],
                "done": 0,
                "winners_ready": False,
                "takes_marks": False,
                "category_id": None,
            },
        )

    by_id = {m.pk: m for m in modules}
    for match in matches:
        plan = plans.get(match.pk)
        spot = place(
            by_id[match.category.module_id],
            place_key(match, plan),
            "MATCHES",
            *court_of(match, plan),
        )
        if match.status in DONE:
            spot["done"] += 1
            done += 1
        else:
            spot["items"].append(_match_item(match, plan))

    missing = sum(1 for m in matches if m.status in FINISHED and is_missing(m.score_payload))
    judged: dict[UUID, bool] = {}
    for entry in performances:
        category = entry.category
        spot = place(
            by_id[category.module_id],
            f"{category.module_id}:{category.pk}",
            "STAGE",
            category.name,
            category.name_hi,
        )
        judged[category.pk] = (
            category.module.template_type == ActivityModule.TemplateType.JUDGE_RUBRIC
            and not category.winners_published
        )
        if entry.status in (PerformanceEntry.Status.COMPLETED, PerformanceEntry.Status.ABSENT):
            spot["done"] += 1
            done += 1
            continue
        plan = plans.get(entry.pk)
        start = plan.start if plan else None
        slot = category.calling_slot_duration_minutes
        if start is None and category.calling_session_starts_at and slot:
            start = category.calling_session_starts_at + timedelta(
                minutes=slot * (entry.order_number - 1)
            )
        spot["items"].append(
            _item(
                "PERFORMANCE",
                entry.pk,
                category_id=str(category.pk),
                **_names(category),
                side_a=entry.performer_name,
                side_b=entry.title_or_topic,
                round_label=str(entry.order_number),
                status="LIVE" if entry.status == PerformanceEntry.Status.PERFORMING else "READY",
                version=entry.version,
                planned_at=start,
            )
        )
    for spots in places.values():
        for spot in spots.values():
            if spot["kind"] == "STAGE":
                category_id = UUID(spot["key"].split(":")[1])
                spot["winners_ready"] = judged.get(category_id, False) and not spot["items"]
                spot["takes_marks"] = judged.get(category_id, False)
                spot["category_id"] = str(category_id)

    for category in races:
        if not entries[category.pk] and not category.manual_podium.all():
            continue  # Nobody can win it: a person added on the day brings it back.
        if f"{category.module_id}:{category.pk}" in places[category.module_id]:
            continue
        spot = place(
            by_id[category.module_id],
            f"{category.module_id}:{category.pk}",
            "RACE",
            category.name,
            category.name_hi,
        )
        if category.winners_published and list(category.manual_podium.all()):
            spot["done"] += 1
            done += 1
            continue
        plan = plans.get(category.pk)
        names = sorted(entries[category.pk], key=lambda e: e["name"].casefold())
        spot["items"].append(
            _item(
                "RACE",
                category.pk,
                category_id=str(category.pk),
                **_names(category),
                status="LIVE"
                if category.module.live_status == ActivityModule.LiveStatus.LIVE
                else "READY",
                version=category.version,
                planned_at=plan.start if plan else None,
                started_at=category.module.live_started_at,
                entries=names[:RACE_ENTRIES],
            )
        )

    for module in modules:
        if places[module.pk]:
            continue
        # Nothing drawn and no list yet: the game as a whole can still be shown as going on.
        spot = place(module, f"{module.pk}:", "GAME", "", "")
        if module.live_status == ActivityModule.LiveStatus.COMPLETED:
            spot["done"] = 1
            continue
        spot["items"].append(
            _item(
                "GAME",
                module.pk,
                status="LIVE" if module.live_status == ActivityModule.LiveStatus.LIVE else "READY",
                version=module.version,
                started_at=module.live_started_at,
            )
        )

    far = now + timedelta(days=3650)
    rows = []
    for module in modules:
        for spot in sorted(places[module.pk].values(), key=lambda s: (s["name"], s["key"])):
            spot["items"].sort(key=lambda i: _order(i, far))
            spot["left"] = len(spot["items"])
            rows.append(spot)
    regs = {m.pk: (m.side_a_registration, m.side_b_registration) for m in matches}
    regs |= {p.pk: (p.registration,) for p in performances}
    _mark_people_in_two_places(rows, regs)
    return rows, {"done": done, "missing": missing}


def _mark_people_in_two_places(
    rows: list[dict[str, Any]], regs: dict[UUID, tuple[EventRegistration | None, ...]]
) -> None:
    """Whoever plays or performs right now, on their other matches: Start works, with a warning."""
    shown = [
        (row, item)
        for row in rows
        for item in row["items"]
        if item["kind"] in ("MATCH", "PERFORMANCE")
    ]
    if not any(item["status"] == "LIVE" for _, item in shown):
        return
    sides = {item["id"]: [r for r in regs[UUID(item["id"])] if r] for _, item in shown}
    squads: dict[UUID, dict[UUID, tuple[str, str]]] = defaultdict(dict)
    teams = {r.team_id for found in sides.values() for r in found if r.team_id}
    for team_id, *person in TeamMember.objects.filter(
        team__in=teams, member__isnull=False
    ).values_list("team_id", "member_id", "member__full_name", "member__full_name_hi"):
        squads[team_id][person[0]] = (person[1], person[2])

    def people(item: dict[str, Any]) -> dict[UUID, tuple[str, str]]:
        out: dict[UUID, tuple[str, str]] = {}
        for reg in sides[item["id"]]:
            if reg.member_id and reg.member:
                out[reg.member_id] = (reg.member.full_name, reg.member.full_name_hi)
            if reg.team_id:
                out |= squads[reg.team_id]
        return out

    of = {item["id"]: people(item) for _, item in shown}
    playing: dict[UUID, list[tuple[dict[str, Any], str]]] = defaultdict(list)
    for row, item in shown:
        if item["status"] == "LIVE":
            for pk in of[item["id"]]:
                playing[pk].append((row, item["id"]))
    for _, item in shown:
        found = [
            {
                "name": names[0],
                "name_hi": names[1],
                "place": _spot_name(row, ""),
                "place_hi": _spot_name(row, "_hi"),
            }
            for pk, names in of[item["id"]].items()
            for row, other in playing.get(pk, [])
            if other != item["id"]
        ]
        item["also_playing"] = found[:3]


def _spot_name(row: dict[str, Any], suffix: str) -> str:
    game = row[f"module_name{suffix}"] or row["module_name"] or row["module_name_hi"]
    return " · ".join(p for p in (game, row[f"name{suffix}"] or row["name"]) if p)


def all_places_of(festival: Festival) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """With every open match: to find one, ask for one or give one, wherever it stands."""
    key = f"moc_community:control:{festival.pk}"
    found = cache.get(key)
    if found is None:
        found = _places(festival, timezone.now())
        cache.set(key, found, CACHE_SECONDS)
    return found


def places_of(festival: Festival) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """What a phone gets: the next few of each place, and every match that has a scorer or that
    somebody asked for. Otherwise that person would wait and no admin would know."""
    rows, numbers = all_places_of(festival)
    if all(len(row["items"]) <= ITEMS for row in rows):
        return rows, numbers
    people = {
        str(pk)
        for pk in (
            *ScoringRequest.objects.filter(festival=festival).values_list("item_id", flat=True),
            *RoleAssignment.objects.filter(
                role=RoleAssignment.Role.MATCH_SCORER, scope_festival_id=festival.pk
            ).values_list("scope_item_id", flat=True),
        )
    }
    out = []
    for row in rows:
        later = row["items"][ITEMS:]
        kept = [i for i in later if i["id"] in people]
        out.append({**row, "items": row["items"][:ITEMS] + kept})
    return out, numbers


def forget(festival_id: UUID) -> None:
    cache.delete(f"moc_community:control:{festival_id}")
    cache.delete(f"moc_community:live:{festival_id}")
