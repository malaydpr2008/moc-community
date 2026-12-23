"""Spec 017 Part D: what a team's public page shows (names, photos and team roles only)."""

from __future__ import annotations

from typing import Any

from django.db.models import Q

from events.models import EventRegistration, LastingTeam, Match
from events.services.final_score import is_missing
from events.services.team_entries import ACTIVE
from events.services.teams import manager_of, squad
from events.services.winners import category_podium

DONE = (Match.Status.COMPLETED, Match.Status.WALKOVER)


def _url(field: Any) -> str | None:
    return field.url if field else None


def _record(entry: EventRegistration) -> dict[str, int]:
    played = won = lost = drawn = 0
    matches = Match.objects.filter(
        Q(side_a_registration=entry) | Q(side_b_registration=entry), status__in=DONE
    )
    for m in matches:
        if m.score_payload and (m.score_payload.get("bye") or is_missing(m.score_payload)):
            continue
        played += 1
        side = "A" if m.side_a_registration_id == entry.pk else "B"
        if m.is_draw:
            drawn += 1
        elif m.winner_side == side:
            won += 1
        elif m.winner_side:
            lost += 1
    return {"played": played, "won": won, "lost": lost, "drawn": drawn}


def _place(entry: EventRegistration) -> int | None:
    for place in category_podium(entry.category):
        if place and place.get("registration_id") == str(entry.pk):
            return int(place["rank"])
    return None


def public_team(team: LastingTeam) -> dict[str, Any]:
    manager = manager_of(team)
    entries = (
        EventRegistration.objects.filter(
            team__lasting_team=team,
            status__in=ACTIVE,
            category__module__festival__is_published=True,
        )
        .select_related("category__module__festival", "team")
        .prefetch_related("team__members__member")
        .order_by("-category__module__festival__start_date", "-created_at")
    )
    events = []
    medals = {"gold": 0, "silver": 0, "bronze": 0}
    for entry in entries:
        category = entry.category
        festival = category.module.festival
        place = _place(entry)
        if place in (1, 2, 3):
            medals[("gold", "silver", "bronze")[place - 1]] += 1
        events.append(
            {
                "festival_slug": festival.slug,
                "festival_title": festival.title,
                "festival_title_hi": festival.title_hi,
                "start_date": festival.start_date,
                "module_name": category.module.name,
                "module_name_hi": category.module.name_hi,
                "module_slug": category.module.slug,
                "category_id": category.pk,
                "category_name": category.name,
                "category_name_hi": category.name_hi,
                "place": place,
                **_record(entry),
                # The squad as it was for that event (a copy): players who moved on still show.
                "players": [m.display_name for m in entry.team.members.all()],
            }
        )
    return {
        "slug": team.slug,
        "name": team.name,
        "name_hi": team.name_hi,
        "short_name": team.short_name,
        "colour": team.colour,
        "area": team.area,
        "logo_url": _url(team.logo),
        "game_name": team.game.name,
        "game_name_hi": team.game.name_hi,
        "roles": team.game.roles or [],
        "manager_name": manager.full_name if manager else "",
        "players": [
            {
                "full_name": p.member.full_name,
                "avatar_url": _url(p.member.avatar),
                "roles": p.roles or [],
            }
            for p in squad(team)
        ],
        "events": events,
        "medals": medals,
    }
