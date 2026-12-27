"""Spec 078: what the picture of a link says about a participant, a programme, a match or winners.

The picture goes into chats and stays there. So it has only what everybody may read: names,
villages, games, places and times. A photo that the site picks by itself is one that an admin or a
journalist took or chose (ADR 0027). Only the link to one photo shows that photo whoever took it:
whoever sends the link has picked it (ADR 0032).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db.models import Q
from django.utils import timezone

from accounts.models import MemberProfile
from accounts.services.person_numbers import find_person, person_number
from core.kept import kept
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    NewsKind,
    PerformanceEntry,
)
from events.services import entry_photos, news
from events.services.caps import ACTIVE_STATUSES
from events.services.control_board import Planned, court_of, planned_items, planned_start
from events.services.front_photos import on_front
from events.services.names import entry_name
from events.services.winners import podiums

KEPT_SECONDS = 10
PLAN_SECONDS = 60  # The plan of an event has hundreds of lines, and changes seldom.
PHOTOS = 3
WINNERS = 4  # Two can share the third place.
Picture = dict[str, Any]
Timed = tuple[datetime, Picture]


# ---- Photos ------------------------------------------------------------------------------------


def _news(festival: Festival, about: Q) -> list[Timed]:
    """Photos of news that everybody may see, the newest first."""
    posts = news.posted(festival).filter(about, photo_public=True).exclude(photo="")
    rows = posts.order_by("-posted_at").values_list("posted_at", "pk")[:PHOTOS]
    return [(at, {"kind": "NEWS", "id": pk}) for at, pk in rows if at]


def _chosen(festival: Festival, about: Q) -> list[Timed]:
    """Photos of participants that admins and journalists took or chose, one of each entry."""
    rows = on_front(festival).filter(about).order_by("-front_at")
    found: dict[UUID, Timed] = {}
    for at, pk, entry in rows.values_list("front_at", "pk", "registration")[:30]:
        found.setdefault(entry, (at, {"kind": "ENTRY", "id": pk}))
    return list(found.values())[:PHOTOS]


def _newest(rows: Iterable[Timed], limit: int) -> list[Picture]:
    return [picture for _, picture in sorted(rows, key=lambda r: r[0], reverse=True)[:limit]]


def of_winners(festival: Festival, category_id: UUID, card: dict[str, Any]) -> Picture | None:
    """The photo beside the names of the winners: from the news about it, else one of the first."""
    firsts = [p["registration_id"] for p in card["places"] if p["rank"] == 1]
    about = Q(category=category_id, kind=NewsKind.WINNER)
    if card["final"]:
        about |= Q(match=card["final"]["id"], kind=NewsKind.WINNER)
    about |= Q(performance__registration__in=firsts)
    found = _news(festival, about) or _chosen(festival, Q(registration__in=firsts))
    return found[0][1] if found else None


def of_match(match: Match) -> Picture | None:
    """The photo of the news about how a match ended."""
    if match.status not in (Match.Status.COMPLETED, Match.Status.WALKOVER):
        return None
    about = Q(match=match.pk, kind__in=(NewsKind.WINNER, NewsKind.CLOSE))
    found = _news(match.category.module.festival, about)
    return found[0][1] if found else None


def rank_of(entry: EventRegistration) -> int | None:
    """1 to 3 once the winners of the group are known."""
    places = podiums([entry.category]).get(entry.category_id, [])
    return next((p["rank"] for p in places if p["registration_id"] == str(entry.pk)), None)


# ---- When and where ----------------------------------------------------------------------------


def _plan(festival: Festival) -> dict[UUID, Planned]:
    key = f"moc_community:card:{festival.pk}:plan"
    return kept(key, PLAN_SECONDS, lambda: planned_items(festival, timezone.now()))


def _next(
    festival: Festival, groups: Iterable[EventCategory], matches: Iterable[Match]
) -> dict[str, Any] | None:
    """What of these comes first. What should have begun already is left out: nobody knows when it
    does."""
    now, plan = timezone.now(), _plan(festival)
    coming: list[tuple[datetime, str, str]] = []
    for match in matches:
        planned = plan.get(match.pk)
        at = planned_start(match, planned)
        if at and at >= now:
            coming.append((at, *court_of(match, planned)))
    for group in groups:
        planned = plan.get(group.pk)
        over = group.stage_over_at is not None or group.winners_published
        if planned and planned.start and planned.start >= now and not over:
            place = (planned.track_title, planned.track_title_hi)
            named_like_game = place[0] in (group.module.name, group.module.name_hi)
            coming.append((planned.start, *(("", "") if named_like_game else place)))
    if not coming:
        return None
    at, place, place_hi = min(coming)
    return {"at": at, "place": place, "place_hi": place_hi}


def _waiting(about: Q) -> list[Match]:
    rows = Match.objects.filter(about, status=Match.Status.SCHEDULED)
    return list(rows.exclude(score_payload__has_key="bye").select_related("category__module"))


# ---- One participant ---------------------------------------------------------------------------


def person_card(festival: Festival, person: MemberProfile) -> dict[str, Any] | None:
    """Everything they are entered in. None when that is nothing."""
    entries = list(
        entry_photos.entries(festival)
        .filter(Q(member=person) | Q(team__members__member=person))
        .order_by("category__module__display_order", "category__module__name", "created_at")
        .distinct()
    )
    if not entries:
        return None
    ids = [e.pk for e in entries]
    groups = entry_photos.groups_with_entries(festival)
    places = podiums({e.category_id: e.category for e in entries}.values())
    ranks = {p["registration_id"]: p["rank"] for rows in places.values() for p in rows}
    sides = Q(side_a_registration__in=ids) | Q(side_b_registration__in=ids)
    # The photo of a match that a team won may show another player.
    alone = [e.pk for e in entries if e.member_id is not None]
    photos = _newest(
        [
            *_chosen(festival, Q(registration__in=ids)),
            *_news(
                festival,
                Q(performance__registration__in=ids)
                | Q(kind=NewsKind.WINNER, match__winner_registration__in=alone),
            ),
        ],
        1,
    )
    return {
        "number": person_number(person),
        "name": person.full_name,
        "name_hi": person.full_name_hi,
        "village": person.village_unit,
        "village_hi": person.village_unit_hi,
        "entries": [
            {
                **entry_photos.programme(e.category, groups),
                "team": e.team.name if e.team else "",
                "team_hi": e.team.name_hi if e.team else "",
                "rank": ranks.get(str(e.pk)),
            }
            for e in entries
        ],
        "on_now": Match.objects.filter(sides, status=Match.Status.IN_PROGRESS).exists()
        or PerformanceEntry.objects.filter(
            registration__in=ids, status=PerformanceEntry.Status.PERFORMING
        ).exists(),
        "next": _next(festival, [e.category for e in entries], _waiting(sides)),
        "photo": photos[0] if photos else None,
    }


def cached_person(festival: Festival, number: str) -> dict[str, Any] | None:
    """An old number leads to the person too."""
    person = find_person(number)
    if person is None:
        return None
    return _kept(festival, f"person:{person.pk}", lambda: person_card(festival, person))


# ---- One programme or game ---------------------------------------------------------------------


def _winners(groups: list[EventCategory], names: dict[UUID, dict[str, str]]) -> list[dict]:
    """The places of the group when only one has its winners, else the first of each group."""
    places = podiums(groups)
    decided = [g.pk for g in groups if g.pk in places]
    last = 3 if len(decided) == 1 else 1
    rows = [(pk, place) for pk in decided for place in places[pk] if place["rank"] <= last]
    rows = rows[:WINNERS]
    entries = EventRegistration.objects.select_related("member", "team").in_bulk(
        [UUID(place["registration_id"]) for _, place in rows]
    )
    return [
        {
            "rank": place["rank"],
            "name": place["name"],
            "name_hi": entry_name(entries.get(UUID(place["registration_id"])))[1],
            "group": names[pk]["group"],
            "group_hi": names[pk]["group_hi"],
        }
        for pk, place in rows
    ]


def programme_card(festival: Festival, module: ActivityModule) -> dict[str, Any]:
    groups = list(
        EventCategory.objects.filter(module=module).select_related("module").order_by("name", "pk")
    )
    used = entry_photos.groups_with_entries(festival)
    names = {g.pk: entry_photos.programme(g, used) for g in groups}
    here = Q(category__module=module)
    on_stage = (
        PerformanceEntry.objects.filter(here, status=PerformanceEntry.Status.PERFORMING)
        .select_related("registration__member", "registration__team")
        .first()
    )
    name, name_hi = entry_name(on_stage.registration) if on_stage else ("", "")
    going_on = any(g.stage_started_at and not g.stage_over_at for g in groups if g.is_stage)
    photos = [
        *_chosen(festival, Q(registration__category__module=module)),
        *_news(
            festival,
            here | Q(match__category__module=module) | Q(performance__category__module=module),
        ),
    ]
    return {
        "game": module.name,
        "game_hi": module.name_hi,
        "about": module.rules_summary,
        "about_hi": module.rules_summary_hi,
        "entries": EventRegistration.objects.filter(here, status__in=ACTIVE_STATUSES).count(),
        "on_now": on_stage is not None
        or going_on
        or Match.objects.filter(here, status=Match.Status.IN_PROGRESS).exists(),
        "on_stage": name,
        "on_stage_hi": name_hi,
        "next": _next(festival, groups, _waiting(here)),
        "winners": _winners(groups, names),
        "photos": _newest(photos, PHOTOS),
    }


def cached_programme(festival: Festival, module_slug: str) -> dict[str, Any] | None:
    module = ActivityModule.objects.filter(festival=festival, slug=module_slug).first()
    if module is None:
        return None
    return _kept(festival, f"programme:{module.pk}", lambda: programme_card(festival, module))


def _kept(festival: Festival, what: str, make: Callable[[], Any]) -> Any:
    """A link in a large chat is opened by many at the same time."""
    return kept(f"moc_community:card:{festival.pk}:{what}", KEPT_SECONDS, make)
