"""Stats & rankings (spec 015 US6): friendly leaderboards per game and year, from casual matches.

Spec 016 adds player records, ranking rules and event matches; this is the first, simple form.
"""

from __future__ import annotations

from typing import Any

from django.db.models.functions import ExtractYear

from events.models import EventCategory, Match
from events.services.current import today
from events.services.templates import normalize_template_config


def _casual_categories():  # noqa: ANN202
    return (
        EventCategory.objects.filter(module__festival__is_casual_bucket=True)
        .select_related("module")
        .order_by("module__display_order", "module__name")
    )


def ranking_years() -> list[int]:
    years = (
        Match.objects.filter(category__module__festival__is_casual_bucket=True)
        .annotate(y=ExtractYear("created_at"))
        .values_list("y", flat=True)
        .distinct()
    )
    found = sorted({y for y in years if y}, reverse=True)
    return found or [today().year]


def _tally(category: EventCategory, year: int) -> list[dict[str, Any]]:
    """Played, won, drawn, lost and points per player for one game's casual matches in a year.

    Unlike a league table, a match counts for a player even when the other side is a typed name.
    """
    module = category.module
    config = normalize_template_config(module.template_type, module.template_config)
    points = {
        "won": float(config.get("points_win", 2.0)),
        "drawn": float(config.get("points_draw", 1.0)),
        "lost": float(config.get("points_loss", 0.0)),
    }
    matches = Match.objects.filter(
        category=category,
        status__in=[Match.Status.COMPLETED, Match.Status.WALKOVER],
        created_at__year=year,
    )
    matches = matches.exclude(score_payload__has_key="result_later").select_related(
        "side_a_registration__member",
        "side_a_registration__team",
        "side_b_registration__member",
        "side_b_registration__team",
    )
    rows: dict[str, dict[str, Any]] = {}
    for match in matches:
        for side, reg in (
            (Match.Side.A, match.side_a_registration),
            (Match.Side.B, match.side_b_registration),
        ):
            if reg is None:
                continue
            row = rows.setdefault(
                str(reg.id),
                {
                    "registration_id": str(reg.id),
                    "display_name": reg.display_name,
                    "played": 0,
                    "won": 0,
                    "drawn": 0,
                    "lost": 0,
                    "score_diff": 0.0,
                    "points": 0.0,
                },
            )
            if match.is_draw:
                outcome = "drawn"
            elif match.winner_side == side:
                outcome = "won"
            elif match.winner_side:
                outcome = "lost"
            else:
                continue
            row["played"] += 1
            row[outcome] += 1
            row["points"] = round(row["points"] + points[outcome], 2)
    return list(rows.values())


def game_ranking(category: EventCategory, year: int, limit: int | None = None) -> dict[str, Any]:
    rows = _tally(category, year)
    rows.sort(key=lambda r: (-r["points"], -r["won"], -r["score_diff"], r["display_name"]))
    if limit is not None:
        rows = rows[:limit]
    return {
        "module_slug": category.module.slug,
        "module_name": category.module.name,
        "module_name_hi": category.module.name_hi,
        "template_type": category.module.template_type,
        "year": year,
        "rows": [
            {
                "position": index,
                "registration_id": str(r["registration_id"]),
                "display_name": r["display_name"],
                "played": r["played"],
                "won": r["won"],
                "drawn": r["drawn"],
                "lost": r["lost"],
                "points": r["points"],
            }
            for index, r in enumerate(rows, start=1)
        ],
    }


def rankings(year: int | None = None, limit: int | None = None) -> dict[str, Any]:
    year = year or today().year
    games = [game_ranking(c, year, limit) for c in _casual_categories()]
    return {"year": year, "years": ranking_years(), "games": [g for g in games if g["rows"]]}


def ranking_for(module_slug: str, year: int | None = None) -> dict[str, Any] | None:
    category = _casual_categories().filter(module__slug=module_slug).first()
    if category is None:
        return None
    return game_ranking(category, year or today().year)
