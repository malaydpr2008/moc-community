"""Spec 057: every match of the event for the event admins, with its state, what is missing, and who
moved it. Names are in here, so only event admins and the owner may read it (FR-014)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from django.utils import timezone

from accounts.models import MemberProfile
from events.models import ActivityModule, Festival, Match
from events.permissions import can_score_module
from events.services import match_steps, scoring_jobs
from events.services.control_board import (
    FINISHED,
    MATCH_RELATED,
    _match_item,
    court_of,
    place_key,
    planned_items,
)
from events.services.final_score import counted, is_missing, rules_of


def games_of(games: Iterable[ActivityModule]) -> list[dict[str, Any]]:
    return [
        {"id": game.pk, "name": game.name, "name_hi": game.name_hi, **rules_for(game)}
        for game in sorted(games, key=lambda g: (g.display_order, g.name))
    ]


def rules_for(module: ActivityModule) -> dict[str, Any]:
    """What the phone needs to say whether a typed score ends the match, before it is sent."""
    config = module.template_config or {}
    sets = module.template_type == ActivityModule.TemplateType.SETS_POINTS
    return {
        "style": module.template_type,
        "rules": rules_of(config) if sets else None,
        "unit": str(config.get("unit_label") or config.get("score_unit") or ""),
        "may_draw": config.get("allow_draw") is not False,
        "higher_wins": config.get("higher_is_better") is not False,
        "overs": int(config.get("overs_per_side") or 10),
        "players": int(config.get("players_per_team") or 11),
    }


def _score(match: Match) -> str:
    payload = match.score_payload or {}
    return "" if _without_score(payload) else str(payload.get("summary") or "")


def _without_score(payload: dict[str, Any]) -> bool:
    """Only who won, or that it was level."""
    return bool(
        payload.get("quick") or payload.get("mode") == "QUICK" and not payload.get("innings")
    )


def own_words(match: Match) -> str:
    """What an event admin wrote instead of a score. "X won" alone says nothing new."""
    payload = match.score_payload or {}
    text = str(payload.get("summary") or "") if _without_score(payload) else ""
    return "" if text in (f"{match.side_a_name} won", f"{match.side_b_name} won", "Draw") else text


def matches_of(festival: Festival, member: MemberProfile) -> dict[str, Any]:
    now = timezone.now()
    plans = planned_items(festival, now)
    matches = list(
        Match.objects.filter(category__module__festival=festival)
        .exclude(score_payload__has_key="bye")
        .exclude(status=Match.Status.CANCELLED)
        .select_related(*MATCH_RELATED)
        .order_by("round_number", "bracket_position", "created_at")
    )
    games = {m.category.module_id: m.category.module for m in matches}
    may_count = {pk for pk, game in games.items() if can_score_module(member, game)}
    steps = match_steps.of(m.pk for m in matches)
    taken = scoring_jobs.holders(m.pk for m in matches if m.status not in FINISHED)
    asked = scoring_jobs.asked(festival)
    jobs = scoring_jobs.items_of(member, festival)
    after = _after(matches)
    rows = []
    for match in matches:
        key = str(match.pk)
        plan = plans.get(match.pk)
        item = _match_item(match, plan)
        court = court_of(match, plan)
        done = match.status in FINISHED
        blocked = next((m for m in after(match) if m.status not in (Match.Status.SCHEDULED,)), None)
        rows.append(
            {
                **item,
                "status": "DONE" if done else item["status"],
                "scorer": scoring_jobs.person(taken[key].member) if key in taken else None,
                "asked": len(asked.get(key, [])),
                "may_count": match.category.module_id in may_count or key in jobs,
                "may_finish": True,  # Only the admins read this list.
                "last": match_steps.last_of(steps[match.pk]),
                "module_id": match.category.module_id,
                "place_key": place_key(match, plan),
                "place": court[0],
                "place_hi": court[1],
                "missing": done and is_missing(match.score_payload),
                "winner": match.winner_side,
                "level": match.is_draw,
                "walkover": match.status == Match.Status.WALKOVER,
                "score": _score(match),
                "reason": own_words(match),
                "counted": counted(match.score_payload),
                "ended_at": match.ended_at or (match.updated_at if done else None),
                "blocked_by": f"{blocked.side_a_name} – {blocked.side_b_name}"
                if done and blocked
                else "",
                "posted": match.category.winners_published,
                "steps": steps[match.pk],
            }
        )
    return {
        "server_now": now,
        "games": games_of(games.values()),
        "matches": rows,
    }


def _after(matches: list[Match]) -> Any:
    """`brackets.matches_after` for a whole list, without asking the database for each match."""
    by_id: dict[UUID, Match] = {m.pk: m for m in matches}
    thirds = {m.draw_id: m for m in matches if m.draw_id and m.stage == "THIRD"}

    def after(match: Match) -> list[Match]:
        following = by_id.get(match.next_match_id) if match.next_match_id else None
        if following is None:
            return []
        third = (
            thirds.get(match.draw_id)
            if match.stage == "KNOCKOUT" and following.next_match_id is None
            else None
        )
        return [following, *([third] if third else [])]

    return after
