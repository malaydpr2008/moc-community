"""Live Round-Robin standings calculator across all 4 game templates."""

from __future__ import annotations

from typing import Any

from events.models import ActivityModule, EventCategory, EventRegistration, Match
from events.services.templates import normalize_template_config


def _extract_score_for_against(
    template_type: str,
    template_config: dict[str, Any],
    score_payload: dict[str, Any],
) -> tuple[float, float]:
    """Return (side_a_metric, side_b_metric) for score difference computation."""
    if not score_payload or score_payload.get("bye"):
        return 0.0, 0.0

    if template_type == ActivityModule.TemplateType.SETS_POINTS:
        return (
            float(score_payload.get("sets_won_a", 0)),
            float(score_payload.get("sets_won_b", 0)),
        )

    if template_type == ActivityModule.TemplateType.CRICKET_INNINGS:
        runs_a = 0.0
        runs_b = 0.0
        for inn in score_payload.get("innings") or []:
            if inn.get("side") == "A":
                runs_a = float(inn.get("runs", 0))
            elif inn.get("side") == "B":
                runs_b = float(inn.get("runs", 0))
        return runs_a, runs_b

    if template_type == ActivityModule.TemplateType.GENERIC_SCORE:
        a = float(score_payload.get("score_a", 0) or 0)
        b = float(score_payload.get("score_b", 0) or 0)
        if not template_config.get("higher_is_better", True):
            return b, a
        return a, b

    return 0.0, 0.0


def compute_category_standings(
    category: EventCategory, *, group: str = "", members: list[str] | None = None
) -> list[dict[str, Any]]:
    """The league table; with `group`, only that group's entries and matches (spec 012)."""
    module = category.module
    config = normalize_template_config(module.template_type, module.template_config)
    pts_win = float(config.get("points_win", 2.0))
    pts_draw = float(config.get("points_draw", 1.0))
    pts_loss = float(config.get("points_loss", 0.0))

    regs = (
        EventRegistration.objects.filter(
            category=category,
            status__in=[
                EventRegistration.Status.REGISTERED,
                EventRegistration.Status.CHECKED_IN,
            ],
        )
        .select_related("member", "team")
        .order_by("seed_number", "created_at")
    )
    if members is not None:
        regs = regs.filter(pk__in=members)

    rows: dict[str, dict[str, Any]] = {}
    for reg in regs:
        rows[str(reg.id)] = {
            "registration_id": str(reg.id),
            "display_name": reg.display_name,
            "age_group": reg.member.age_group if reg.member else "",
            "played": 0,
            "won": 0,
            "drawn": 0,
            "lost": 0,
            "score_for": 0.0,
            "score_against": 0.0,
            "score_diff": 0.0,
            "points": 0.0,
        }

    matches = Match.objects.filter(
        category=category,
        status__in=[Match.Status.COMPLETED, Match.Status.WALKOVER],
    ).select_related("side_a_registration", "side_b_registration")
    if group:
        matches = matches.filter(stage="GROUP", group_label=group)

    for match in matches:
        if (match.score_payload or {}).get("bye"):
            continue
        if not match.side_a_registration_id or not match.side_b_registration_id:
            continue
        id_a = str(match.side_a_registration_id)
        id_b = str(match.side_b_registration_id)
        if id_a not in rows or id_b not in rows:
            continue

        row_a = rows[id_a]
        row_b = rows[id_b]
        row_a["played"] += 1
        row_b["played"] += 1

        sf_a, sf_b = _extract_score_for_against(
            module.template_type, config, match.score_payload or {}
        )
        row_a["score_for"] += sf_a
        row_a["score_against"] += sf_b
        row_b["score_for"] += sf_b
        row_b["score_against"] += sf_a

        if match.is_draw:
            row_a["drawn"] += 1
            row_b["drawn"] += 1
            row_a["points"] += pts_draw
            row_b["points"] += pts_draw
        elif match.winner_side == Match.Side.A:
            row_a["won"] += 1
            row_b["lost"] += 1
            row_a["points"] += pts_win
            row_b["points"] += pts_loss
        elif match.winner_side == Match.Side.B:
            row_b["won"] += 1
            row_a["lost"] += 1
            row_b["points"] += pts_win
            row_a["points"] += pts_loss

    result = list(rows.values())
    for row in result:
        row["score_diff"] = round(row["score_for"] - row["score_against"], 2)
        row["score_for"] = round(row["score_for"], 2)
        row["score_against"] = round(row["score_against"], 2)
        row["points"] = round(row["points"], 2)

    result.sort(
        key=lambda r: (-r["points"], -r["score_diff"], -r["won"], r["display_name"].lower())
    )
    return result
