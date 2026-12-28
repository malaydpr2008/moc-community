"""Result styles (scoring templates): defaults, config and score_payload validation.

The games themselves are library data (spec 011), not code."""

from __future__ import annotations

import logging
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError

from events.models import ActivityModule
from events.services.rally import SERVE_RULES, is_rally
from events.services.rally import normalize as rally_normalize

logger = logging.getLogger(__name__)

GAME_TEMPLATE_TYPES = {
    ActivityModule.TemplateType.SETS_POINTS,
    ActivityModule.TemplateType.WIN_DRAW_LOSS,
    ActivityModule.TemplateType.CRICKET_INNINGS,
    ActivityModule.TemplateType.GENERIC_SCORE,
}

DEFAULT_TEMPLATE_CONFIGS: dict[str, dict[str, Any]] = {
    ActivityModule.TemplateType.SETS_POINTS: {
        "unit_label": "Set",
        "best_of": 3,
        "points_to_win": 21,
        "allow_doubles": True,
        "track_queen": False,
        "points_win": 2.0,
        "points_draw": 1.0,
        "points_loss": 0.0,
    },
    ActivityModule.TemplateType.WIN_DRAW_LOSS: {
        "allow_draw": True,
        "points_win": 1.0,
        "points_draw": 0.5,
        "points_loss": 0.0,
        "default_time_control": "10+5",
    },
    ActivityModule.TemplateType.CRICKET_INNINGS: {
        "overs_per_side": 10,
        "players_per_team": 11,
        "points_win": 2.0,
        "points_draw": 1.0,
        "points_loss": 0.0,
        "points_no_result": 1.0,
    },
    ActivityModule.TemplateType.GENERIC_SCORE: {
        "score_unit": "Points",
        "higher_is_better": True,
        "allow_draw": True,
        "points_win": 2.0,
        "points_draw": 1.0,
        "points_loss": 0.0,
    },
    ActivityModule.TemplateType.JUDGE_RUBRIC: {
        "criteria": [
            {
                "key": "overall",
                "label": "Overall Performance",
                "max_score": 10,
                "weight": 1.0,
            },
        ],
        "show_individual_judge_scores_publicly": False,
    },
    ActivityModule.TemplateType.PARTICIPATION: {},
}

OVERS_PATTERN = re.compile(r"^\d+(\.[0-5])?$")


def normalize_template_config(
    template_type: str, raw_config: dict[str, Any] | None
) -> dict[str, Any]:
    if template_type not in DEFAULT_TEMPLATE_CONFIGS:
        return dict(raw_config or {})

    merged = dict(DEFAULT_TEMPLATE_CONFIGS[template_type])
    if raw_config:
        merged.update(raw_config)

    if template_type == ActivityModule.TemplateType.SETS_POINTS:
        best_of = int(merged.get("best_of", 3))
        points_to_win = int(merged.get("points_to_win", 21))
        if best_of < 1 or best_of > 9:
            raise ValidationError("best_of must be between 1 and 9.")
        if points_to_win < 1 or points_to_win > 200:
            raise ValidationError("points_to_win must be between 1 and 200.")
        merged["best_of"] = best_of
        merged["points_to_win"] = points_to_win
        merged["unit_label"] = str(merged.get("unit_label") or "Set").strip()[:24]
        merged["allow_doubles"] = bool(merged.get("allow_doubles", True))
        merged["track_queen"] = bool(merged.get("track_queen", False))
        # Spec 032 Release C: score point by point, with a shorter deciding set if asked for.
        merged["rally_scoring"] = bool(merged.get("rally_scoring", False))
        merged["win_by_two"] = bool(merged.get("win_by_two", True))
        if merged.get("last_set_points") in (None, ""):
            merged.pop("last_set_points", None)
        else:
            last = int(merged["last_set_points"])
            if last < 1 or last > 200:
                raise ValidationError("last_set_points must be between 1 and 200.")
            merged["last_set_points"] = last
        if merged.get("points_cap") in (None, ""):
            merged.pop("points_cap", None)
        else:
            cap = int(merged["points_cap"])
            if cap < 0 or cap > 400:
                raise ValidationError("points_cap must be between 0 and 400.")
            merged["points_cap"] = cap
        if merged.get("serve_rule") not in SERVE_RULES:
            merged.pop("serve_rule", None)  # The usual rule for games of this length.
    elif template_type == ActivityModule.TemplateType.WIN_DRAW_LOSS:
        merged["allow_draw"] = bool(merged.get("allow_draw", True))
        merged["points_win"] = float(merged.get("points_win", 1.0))
        merged["points_draw"] = float(merged.get("points_draw", 0.5))
        merged["points_loss"] = float(merged.get("points_loss", 0.0))
        merged["default_time_control"] = str(merged.get("default_time_control") or "10+5").strip()[
            :24
        ]
    elif template_type == ActivityModule.TemplateType.CRICKET_INNINGS:
        overs = int(merged.get("overs_per_side", 10))
        players = int(merged.get("players_per_team", 11))
        if overs < 1 or overs > 50:
            raise ValidationError("overs_per_side must be between 1 and 50.")
        if players < 2 or players > 15:
            raise ValidationError("players_per_team must be between 2 and 15.")
        merged["overs_per_side"] = overs
        merged["players_per_team"] = players
    elif template_type == ActivityModule.TemplateType.GENERIC_SCORE:
        merged["score_unit"] = str(merged.get("score_unit") or "Points").strip()[:32]
        merged["higher_is_better"] = bool(merged.get("higher_is_better", True))
        merged["allow_draw"] = bool(merged.get("allow_draw", True))
    elif template_type == ActivityModule.TemplateType.JUDGE_RUBRIC:
        raw_criteria = merged.get("criteria")
        if not isinstance(raw_criteria, list) or len(raw_criteria) == 0:
            raise ValidationError("JUDGE_RUBRIC must define at least one rubric criterion.")
        seen_keys: set[str] = set()
        cleaned_criteria: list[dict[str, Any]] = []
        for idx, item in enumerate(raw_criteria):
            if not isinstance(item, dict):
                raise ValidationError(f"Criterion {idx + 1} must be an object.")
            key = str(item.get("key") or "").strip()[:48]
            label = str(item.get("label") or "").strip()[:80]
            if not key:
                raise ValidationError(f"Criterion {idx + 1} requires a non-empty key.")
            if key in seen_keys:
                raise ValidationError(f"Duplicate criterion key '{key}'.")
            if not label:
                raise ValidationError(f"Criterion '{key}' requires a display label.")
            try:
                max_score = float(item.get("max_score", 0))
                weight = float(item.get("weight", 1.0))
            except (TypeError, ValueError) as exc:
                raise ValidationError(
                    f"Criterion '{key}' max_score and weight must be numbers."
                ) from exc
            if max_score <= 0 or max_score > 1000:
                raise ValidationError(f"Criterion '{key}' max_score must be between 0 and 1000.")
            if weight <= 0 or weight > 100:
                raise ValidationError(f"Criterion '{key}' weight must be greater than 0.")
            seen_keys.add(key)
            cleaned_criteria.append(
                {
                    "key": key,
                    "label": label,
                    "max_score": max_score,
                    "weight": weight,
                }
            )
        merged = {
            "criteria": cleaned_criteria,
            "show_individual_judge_scores_publicly": bool(
                merged.get("show_individual_judge_scores_publicly", False)
            ),
        }
    elif template_type == ActivityModule.TemplateType.PARTICIPATION:
        merged = {}

    return merged


def _to_decimal(value: Any, field_name: str) -> Decimal:
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValidationError(f"Invalid numeric value for '{field_name}'.") from exc
    if not dec.is_finite():
        raise ValidationError(f"Invalid numeric value for '{field_name}'.")
    return dec


def _points(value: Any) -> int:
    """The points of one side in a set. A field that was left empty counts as none."""
    try:
        number = int(value or 0)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValidationError("Set scores must be whole numbers.") from exc
    if number < 0:
        raise ValidationError("Set scores cannot be negative.")
    if number > 999:
        raise ValidationError("Set scores must be below 1000.")
    return number


def validate_and_normalize_score_payload(**score: Any) -> tuple[dict[str, Any], str, bool]:
    """The one gate for every score that is saved: (score as it is kept, winner side, level).
    Whatever is broken in it is a refusal with a reason, never an error of the server."""
    try:
        return _checked_score(**score)
    except (TypeError, ValueError, KeyError, AttributeError, OverflowError) as exc:
        logger.warning("A score of the wrong shape was refused: %s", type(exc).__name__)
        raise ValidationError("broken_score") from exc


def _played_so_far(**score: Any) -> dict[str, Any]:
    """What stood on the card when one side stopped. Whatever is broken in it is left out."""
    try:
        kept, _, _ = _checked_score(**score)
    except (ValidationError, TypeError, ValueError, KeyError, AttributeError, OverflowError):
        return {}
    return {k: v for k, v in kept.items() if k not in ("summary", "result_text", "quick")}


def _words_only(payload: dict[str, Any]) -> dict[str, Any]:
    said = payload.get("summary")
    return {"summary": said.strip()[:120]} if isinstance(said, str) and said.strip() else {}


def _checked_score(
    *,
    template_type: str,
    template_config: dict[str, Any] | None,
    score_payload: dict[str, Any] | None,
    side_a_name: str = "Side A",
    side_b_name: str = "Side B",
    is_knockout: bool = False,
    status: str = "IN_PROGRESS",
    explicit_winner_side: str = "",
    explicit_is_draw: bool = False,
    lineups: dict[str, list[str]] | None = None,
    must_be_final: bool = True,
) -> tuple[dict[str, Any], str, bool]:
    """Validate score_payload and return (normalized_payload, inferred_winner_side, is_draw).
    `must_be_final`: typed sets of a finished match must end it (spec 057 FR-021)."""
    config = normalize_template_config(template_type, template_config)
    payload = dict(score_payload or {})
    rally = template_type == ActivityModule.TemplateType.SETS_POINTS and is_rally(payload)

    if payload.get("result_later") and status == "COMPLETED":
        return {"result_later": True, "summary": ""}, "", False
    payload.pop("result_later", None)

    if payload.get("bye"):
        return {"bye": True, "summary": "BYE"}, explicit_winner_side or "A", False

    if status == "WALKOVER":
        if explicit_winner_side not in ("A", "B"):
            raise ValidationError("Walkover matches must specify winner_side ('A' or 'B').")
        winner_name = side_a_name if explicit_winner_side == "A" else side_b_name
        note = str(payload.get("summary") or "").strip()[:120]
        if rally:
            # The points played before the walkover stay on the card.
            payload, _, _ = rally_normalize(payload, config, status)
            note = ""
        else:
            payload = _played_so_far(
                template_type=template_type,
                template_config=template_config,
                score_payload=payload,
                side_a_name=side_a_name,
                side_b_name=side_b_name,
                lineups=lineups,
            )
        payload["summary"] = note or f"Walkover — {winner_name}"
        return payload, explicit_winner_side, False

    if status in ("SCHEDULED", "CANCELLED") and (not payload or payload.get("quick")):
        return {}, "", False

    # Spec 022 FR-005: direct Win / Lose / Draw quick result for non-innings games.
    if payload.get("quick") and template_type != ActivityModule.TemplateType.CRICKET_INNINGS:
        note = str(payload.get("summary") or "").strip()[:120]
        if explicit_is_draw:
            if is_knockout:
                raise ValidationError("draw_not_allowed")
            return {"quick": True, "summary": note or "Draw"}, "", True
        if explicit_winner_side in ("A", "B"):
            winner_name = side_a_name if explicit_winner_side == "A" else side_b_name
            return (
                {"quick": True, "summary": note or f"{winner_name} won"},
                explicit_winner_side,
                False,
            )
        if status == "COMPLETED":
            raise ValidationError("Choose a winner or Draw to complete this match.")
        return ({"quick": True, "summary": note} if note else {"quick": True}), "", False

    # Whoever is ahead has not won. A match that goes on has a winner only when its rules say so.
    winner_side = explicit_winner_side if status == "COMPLETED" else ""
    is_draw = False

    if rally:
        payload, winner_side, is_draw = rally_normalize(payload, config, status)

    elif template_type == ActivityModule.TemplateType.SETS_POINTS:
        raw_sets = payload.get("sets") or []
        if not isinstance(raw_sets, list):
            raise ValidationError("sets must be a list of {a, b} score objects.")
        from events.services.final_score import rules_of, sets_problem, still_running

        cleaned_sets: list[dict[str, Any]] = []
        sets_won_a = 0
        sets_won_b = 0
        for idx, s in enumerate(raw_sets):
            if not isinstance(s, dict):
                raise ValidationError(f"Set {idx + 1} must be an object.")
            a, b = _points(s.get("a")), _points(s.get("b"))
            entry: dict[str, Any] = {"a": a, "b": b}
            if config.get("track_queen") and s.get("queen") in ("A", "B", "", None):
                if s.get("queen"):
                    entry["queen"] = s["queen"]
            cleaned_sets.append(entry)
            if a > b:
                sets_won_a += 1
            elif b > a:
                sets_won_b += 1

        if status == "COMPLETED" and must_be_final and cleaned_sets:
            if code := sets_problem(cleaned_sets, rules_of(config)):
                raise ValidationError(code)

        # Spec 073: the set that is being played belongs to nobody yet.
        if status == "IN_PROGRESS" and still_running(cleaned_sets, rules_of(config)):
            sets_won_a -= cleaned_sets[-1]["a"] > cleaned_sets[-1]["b"]
            sets_won_b -= cleaned_sets[-1]["b"] > cleaned_sets[-1]["a"]

        set_parts = ", ".join(f"{s['a']}-{s['b']}" for s in cleaned_sets)
        summary = f"{sets_won_a}–{sets_won_b}" + (f" ({set_parts})" if set_parts else "")
        payload = {
            "sets": cleaned_sets,
            "sets_won_a": sets_won_a,
            "sets_won_b": sets_won_b,
            "summary": summary,
        }
        if cleaned_sets:
            ahead = "" if sets_won_a == sets_won_b else "A" if sets_won_a > sets_won_b else "B"
            over = status == "COMPLETED" or not sets_problem(cleaned_sets, rules_of(config))
            winner_side = ahead if over else ""
            is_draw = status == "COMPLETED" and not ahead

    elif template_type == ActivityModule.TemplateType.WIN_DRAW_LOSS:
        result = str(payload.get("result") or "").strip()
        if status == "COMPLETED" and result not in ("1-0", "0-1", "0.5-0.5"):
            raise ValidationError("Result must be '1-0', '0-1', or '0.5-0.5'.")
        if result == "0.5-0.5" and not config.get("allow_draw", True):
            raise ValidationError("draw_not_allowed")
        white_side = "B" if payload.get("white_side") == "B" else "A"
        termination = str(payload.get("termination") or "").strip()[:48]
        time_control = str(
            payload.get("time_control") or config.get("default_time_control", "")
        ).strip()[:24]

        if result == "1-0":
            winner_side = "A" if white_side == "A" else "B"
        elif result == "0-1":
            winner_side = "B" if white_side == "A" else "A"
        elif result == "0.5-0.5":
            winner_side = ""
            is_draw = True

        pretty_result = "½–½" if result == "0.5-0.5" else result.replace("-", "–")
        summary = f"{pretty_result} ({termination})" if termination else pretty_result
        payload = {
            "result": result,
            "white_side": white_side,
            "time_control": time_control,
            "termination": termination,
            "summary": summary,
        }

    elif template_type == ActivityModule.TemplateType.CRICKET_INNINGS:
        # Spec 018: quick totals or a full scorecard; the result comes from the innings.
        from events.services.innings import normalize as innings_normalize

        payload, derived, is_draw = innings_normalize(
            payload,
            config=config,
            side_a_name=side_a_name,
            side_b_name=side_b_name,
            status=status,
            lineups=lineups,
        )
        if derived or is_draw or payload.get("no_result") or len(payload["innings"]) == 2:
            winner_side = derived

    elif template_type == ActivityModule.TemplateType.GENERIC_SCORE:
        score_a = payload.get("score_a")
        score_b = payload.get("score_b")
        if score_a is not None and score_b is not None:
            num_a = float(_to_decimal(score_a, "score_a"))
            num_b = float(_to_decimal(score_b, "score_b"))
            if num_a < 0 or num_b < 0:
                raise ValidationError("Scores cannot be negative.")
            if max(num_a, num_b) > 1_000_000:
                raise ValidationError("Scores must be below a million.")
            higher = bool(config.get("higher_is_better", True))
            if num_a == num_b:
                if status == "COMPLETED" and not config.get("allow_draw", True):
                    raise ValidationError("draw_not_allowed")
                if status == "COMPLETED":
                    is_draw = True
                    winner_side = ""
            elif status == "COMPLETED":
                winner_side = "A" if (num_a > num_b) == higher else "B"

            unit = config.get("score_unit", "Points")
            fmt_a = int(num_a) if num_a.is_integer() else num_a
            fmt_b = int(num_b) if num_b.is_integer() else num_b
            payload = {
                "score_a": fmt_a,
                "score_b": fmt_b,
                "summary": f"{fmt_a} – {fmt_b} {unit}".strip(),
            }
        else:
            payload = _words_only(payload)

    else:
        payload = _words_only(payload)  # These have places, and no points in a match.

    if is_knockout and status == "COMPLETED":
        if is_draw or winner_side not in ("A", "B"):
            raise ValidationError("draw_not_allowed")

    return payload, winner_side, is_draw
