"""Game scoring template registry, starter presets, config & score_payload validation."""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError

from events.models import ActivityModule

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

MODULE_PRESETS: list[dict[str, Any]] = [
    {
        "key": "carrom",
        "name": "Carrom",
        "name_hi": "कैरम",
        "kind": ActivityModule.Kind.GAME,
        "template_type": ActivityModule.TemplateType.SETS_POINTS,
        "template_config": {
            "unit_label": "Board",
            "best_of": 3,
            "points_to_win": 25,
            "allow_doubles": True,
            "track_queen": True,
            "points_win": 2.0,
            "points_draw": 1.0,
            "points_loss": 0.0,
        },
        "rules_summary": "Best of 3 boards to 25 points (Queen tracking enabled).",
        "rules_summary_hi": (
            "3 में से 2 बोर्ड जीतने वाला विजेता, हर बोर्ड 25 अंक तक (क्वीन का हिसाब रखा जाता है)।"
        ),
    },
    {
        "key": "badminton",
        "name": "Badminton",
        "name_hi": "बैडमिंटन",
        "kind": ActivityModule.Kind.GAME,
        "template_type": ActivityModule.TemplateType.SETS_POINTS,
        "template_config": {
            "unit_label": "Set",
            "best_of": 3,
            "points_to_win": 21,
            "allow_doubles": True,
            "track_queen": False,
            "points_win": 2.0,
            "points_draw": 1.0,
            "points_loss": 0.0,
        },
        "rules_summary": "Best of 3 sets to 21 points (Singles & Doubles).",
        "rules_summary_hi": "3 में से 2 सेट जीतने वाला विजेता, हर सेट 21 अंक तक (एकल और युगल)।",
    },
    {
        "key": "table_tennis",
        "name": "Table Tennis",
        "name_hi": "टेबल टेनिस",
        "kind": ActivityModule.Kind.GAME,
        "template_type": ActivityModule.TemplateType.SETS_POINTS,
        "template_config": {
            "unit_label": "Game",
            "best_of": 5,
            "points_to_win": 11,
            "allow_doubles": True,
            "track_queen": False,
            "points_win": 2.0,
            "points_draw": 1.0,
            "points_loss": 0.0,
        },
        "rules_summary": "Best of 5 games to 11 points.",
        "rules_summary_hi": "5 में से 3 गेम जीतने वाला विजेता, हर गेम 11 अंक तक।",
    },
    {
        "key": "chess",
        "name": "Chess",
        "name_hi": "शतरंज",
        "kind": ActivityModule.Kind.GAME,
        "template_type": ActivityModule.TemplateType.WIN_DRAW_LOSS,
        "template_config": {
            "allow_draw": True,
            "points_win": 1.0,
            "points_draw": 0.5,
            "points_loss": 0.0,
            "default_time_control": "10+5",
        },
        "rules_summary": "Standard Chess scoring (1 Win, 0.5 Draw, 0 Loss).",
        "rules_summary_hi": "शतरंज के सामान्य अंक (जीत 1, बराबरी 0.5, हार 0)।",
    },
    {
        "key": "cricket",
        "name": "Cricket",
        "name_hi": "क्रिकेट",
        "kind": ActivityModule.Kind.GAME,
        "template_type": ActivityModule.TemplateType.CRICKET_INNINGS,
        "template_config": {
            "overs_per_side": 10,
            "players_per_team": 11,
            "points_win": 2.0,
            "points_draw": 1.0,
            "points_loss": 0.0,
        },
        "rules_summary": "10 overs per side community cricket innings summary.",
        "rules_summary_hi": "हर टीम के 10 ओवर; पारी का सारांश।",
    },
    {
        "key": "generic",
        "name": "Custom Game",
        "name_hi": "अन्य खेल",
        "kind": ActivityModule.Kind.GAME,
        "template_type": ActivityModule.TemplateType.GENERIC_SCORE,
        "template_config": {
            "score_unit": "Points",
            "higher_is_better": True,
            "allow_draw": True,
            "points_win": 2.0,
            "points_draw": 1.0,
            "points_loss": 0.0,
        },
        "rules_summary": "Configurable score unit and win direction for any community game.",
        "rules_summary_hi": "किसी भी खेल के लिए: अंक की इकाई और जीत का नियम खुद तय करें।",
    },
    {
        "key": "singing",
        "name": "Singing",
        "name_hi": "गायन",
        "kind": ActivityModule.Kind.CULTURAL,
        "template_type": ActivityModule.TemplateType.JUDGE_RUBRIC,
        "template_config": {
            "criteria": [
                {"key": "sur_pitch", "label": "Sur / Pitch", "max_score": 10, "weight": 1.0},
                {"key": "taal_rhythm", "label": "Taal / Rhythm", "max_score": 10, "weight": 1.0},
                {
                    "key": "expression",
                    "label": "Expression & Confidence",
                    "max_score": 10,
                    "weight": 1.0,
                },
            ],
            "show_individual_judge_scores_publicly": False,
        },
        "rules_summary": "Judged on Sur/Pitch (10), Taal/Rhythm (10), and Expression (10).",
        "rules_summary_hi": "सुर (10), ताल (10) और भाव (10) पर निर्णय।",
    },
    {
        "key": "poetry",
        "name": "Poetry",
        "name_hi": "कविता पाठ",
        "kind": ActivityModule.Kind.CULTURAL,
        "template_type": ActivityModule.TemplateType.JUDGE_RUBRIC,
        "template_config": {
            "criteria": [
                {
                    "key": "content",
                    "label": "Content & Originality",
                    "max_score": 10,
                    "weight": 1.0,
                },
                {
                    "key": "delivery",
                    "label": "Delivery & Voice Modulation",
                    "max_score": 10,
                    "weight": 1.0,
                },
                {"key": "expression", "label": "Expression", "max_score": 10, "weight": 1.0},
            ],
            "show_individual_judge_scores_publicly": False,
        },
        "rules_summary": "Judged on Content & Originality, Delivery, and Expression.",
        "rules_summary_hi": "विषय और मौलिकता, प्रस्तुति और भाव पर निर्णय।",
    },
    {
        "key": "speech",
        "name": "Speech",
        "name_hi": "भाषण",
        "kind": ActivityModule.Kind.CULTURAL,
        "template_type": ActivityModule.TemplateType.JUDGE_RUBRIC,
        "template_config": {
            "criteria": [
                {
                    "key": "content",
                    "label": "Content & Structure",
                    "max_score": 10,
                    "weight": 1.0,
                },
                {
                    "key": "clarity",
                    "label": "Clarity & Delivery",
                    "max_score": 10,
                    "weight": 1.0,
                },
                {
                    "key": "stage_presence",
                    "label": "Stage Presence & Time Adherence",
                    "max_score": 10,
                    "weight": 1.0,
                },
            ],
            "show_individual_judge_scores_publicly": False,
        },
        "rules_summary": "Judged on Content & Structure, Clarity, and Stage Presence.",
        "rules_summary_hi": "विषय और क्रम, स्पष्टता और मंच पर आत्मविश्वास पर निर्णय।",
    },
    {
        "key": "custom_cultural",
        "name": "Custom Cultural Event",
        "name_hi": "अन्य सांस्कृतिक कार्यक्रम",
        "kind": ActivityModule.Kind.CULTURAL,
        "template_type": ActivityModule.TemplateType.JUDGE_RUBRIC,
        "template_config": {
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
        "rules_summary": "Customizable judge rubric criteria for any cultural competition.",
        "rules_summary_hi": "किसी भी सांस्कृतिक प्रतियोगिता के लिए: निर्णय के मापदंड खुद तय करें।",
    },
    {
        "key": "participation",
        "name": "Showcase / Participation",
        "name_hi": "प्रस्तुति / भागीदारी",
        "kind": ActivityModule.Kind.OTHER,
        "template_type": ActivityModule.TemplateType.PARTICIPATION,
        "template_config": {},
        "rules_summary": "Non-scored showcase, open mic, or felicitation session.",
        "rules_summary_hi": "बिना अंक की प्रस्तुति, खुला मंच या सम्मान समारोह।",
    },
]

PRESET_BY_KEY: dict[str, dict[str, Any]] = {p["key"]: p for p in MODULE_PRESETS}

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


def validate_criterion_scores(
    *,
    template_config: dict[str, Any] | None,
    criterion_scores: dict[str, Any] | None,
    is_submitted: bool = False,
) -> tuple[dict[str, float], Decimal]:
    """Validate criterion_scores against JUDGE_RUBRIC config; return (cleaned, total_score)."""
    config = normalize_template_config(ActivityModule.TemplateType.JUDGE_RUBRIC, template_config)
    criteria = config["criteria"]
    raw = dict(criterion_scores or {})

    criteria_by_key = {c["key"]: c for c in criteria}
    cleaned: dict[str, float] = {}
    total = Decimal("0.00")

    for key, val in raw.items():
        if key not in criteria_by_key:
            continue
        if val is None or val == "":
            continue
        crit = criteria_by_key[key]
        dec_val = _to_decimal(val, key)
        max_dec = _to_decimal(crit["max_score"], f"{key}.max_score")
        if dec_val < Decimal("0") or dec_val > max_dec:
            raise ValidationError(f"Score for '{crit['label']}' must be between 0 and {max_dec}.")
        doubled = dec_val * Decimal("2")
        if doubled != doubled.to_integral_value():
            raise ValidationError(f"Score for '{crit['label']}' must be in 0.5 increments.")
        cleaned[key] = float(dec_val)
        weight_dec = _to_decimal(crit["weight"], f"{key}.weight")
        total += dec_val * weight_dec

    if is_submitted:
        missing = [c["label"] for c in criteria if c["key"] not in cleaned]
        if missing:
            raise ValidationError(
                f"All criteria must be scored before submitting: {', '.join(missing)}."
            )

    quantized_total = total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return cleaned, quantized_total


def compute_judge_total_score(
    *,
    template_config: dict[str, Any] | None,
    criterion_scores: dict[str, Any] | None,
) -> Decimal:
    """Safely recompute total_score for existing criterion_scores against current rubric config."""
    config = normalize_template_config(ActivityModule.TemplateType.JUDGE_RUBRIC, template_config)
    raw = dict(criterion_scores or {})
    total = Decimal("0.00")
    for crit in config["criteria"]:
        key = crit["key"]
        if key not in raw or raw[key] is None or raw[key] == "":
            continue
        try:
            dec_val = _to_decimal(raw[key], key)
            max_dec = _to_decimal(crit["max_score"], key)
            clamped = min(max(dec_val, Decimal("0")), max_dec)
            weight_dec = _to_decimal(crit["weight"], key)
            total += clamped * weight_dec
        except ValidationError:
            continue
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def validate_and_normalize_score_payload(
    *,
    template_type: str,
    template_config: dict[str, Any] | None,
    score_payload: dict[str, Any] | None,
    side_a_name: str = "Side A",
    side_b_name: str = "Side B",
    is_knockout: bool = False,
    status: str = "IN_PROGRESS",
    explicit_winner_side: str = "",
) -> tuple[dict[str, Any], str, bool]:
    """Validate score_payload and return (normalized_payload, inferred_winner_side, is_draw)."""
    config = normalize_template_config(template_type, template_config)
    payload = dict(score_payload or {})

    if payload.get("bye"):
        return {"bye": True, "summary": "BYE"}, explicit_winner_side or "A", False

    if status == "WALKOVER":
        if explicit_winner_side not in ("A", "B"):
            raise ValidationError("Walkover matches must specify winner_side ('A' or 'B').")
        winner_name = side_a_name if explicit_winner_side == "A" else side_b_name
        payload["summary"] = payload.get("summary") or f"Walkover — {winner_name}"
        return payload, explicit_winner_side, False

    if status in ("SCHEDULED", "CANCELLED") and not payload:
        return {}, "", False

    winner_side = explicit_winner_side
    is_draw = False

    if template_type == ActivityModule.TemplateType.SETS_POINTS:
        raw_sets = payload.get("sets") or []
        if not isinstance(raw_sets, list):
            raise ValidationError("sets must be a list of {a, b} score objects.")
        cleaned_sets: list[dict[str, Any]] = []
        sets_won_a = 0
        sets_won_b = 0
        for idx, s in enumerate(raw_sets):
            if not isinstance(s, dict):
                raise ValidationError(f"Set {idx + 1} must be an object.")
            a = int(s.get("a", 0))
            b = int(s.get("b", 0))
            if a < 0 or b < 0:
                raise ValidationError("Set scores cannot be negative.")
            entry: dict[str, Any] = {"a": a, "b": b}
            if config.get("track_queen") and s.get("queen") in ("A", "B", "", None):
                if s.get("queen"):
                    entry["queen"] = s["queen"]
            cleaned_sets.append(entry)
            if a > b:
                sets_won_a += 1
            elif b > a:
                sets_won_b += 1

        set_parts = ", ".join(f"{s['a']}-{s['b']}" for s in cleaned_sets)
        summary = f"{sets_won_a}–{sets_won_b}" + (f" ({set_parts})" if set_parts else "")
        payload = {
            "sets": cleaned_sets,
            "sets_won_a": sets_won_a,
            "sets_won_b": sets_won_b,
            "summary": summary,
        }
        if sets_won_a > sets_won_b:
            winner_side = "A"
        elif sets_won_b > sets_won_a:
            winner_side = "B"
        elif cleaned_sets and status == "COMPLETED":
            is_draw = True

    elif template_type == ActivityModule.TemplateType.WIN_DRAW_LOSS:
        result = str(payload.get("result") or "").strip()
        if status == "COMPLETED" and result not in ("1-0", "0-1", "0.5-0.5"):
            raise ValidationError("Result must be '1-0', '0-1', or '0.5-0.5'.")
        if result == "0.5-0.5" and not config.get("allow_draw", True):
            raise ValidationError("Draws are not allowed for this module.")
        white_side = payload.get("white_side") or "A"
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
        max_wickets = max(1, int(config.get("players_per_team", 11)) - 1)
        raw_innings = payload.get("innings") or []
        if not isinstance(raw_innings, list) or len(raw_innings) > 2:
            raise ValidationError("innings must be a list of up to 2 innings objects.")
        cleaned_innings: list[dict[str, Any]] = []
        runs_by_side: dict[str, int] = {}
        wickets_by_side: dict[str, int] = {}
        for inn in raw_innings:
            if not isinstance(inn, dict):
                raise ValidationError("Each innings must be an object.")
            side = str(inn.get("side") or "").upper()
            if side not in ("A", "B"):
                raise ValidationError("Innings side must be 'A' or 'B'.")
            runs = int(inn.get("runs", 0))
            wickets = int(inn.get("wickets", 0))
            overs_str = str(inn.get("overs", "0.0")).strip()
            if runs < 0:
                raise ValidationError("Cricket runs cannot be negative.")
            if wickets < 0 or wickets > max_wickets:
                raise ValidationError(f"Cricket wickets must be between 0 and {max_wickets}.")
            if overs_str and not OVERS_PATTERN.match(overs_str):
                raise ValidationError("Overs must use valid cricket notation (e.g., 10.0 or 9.4).")
            cleaned_innings.append(
                {"side": side, "runs": runs, "wickets": wickets, "overs": overs_str}
            )
            runs_by_side[side] = runs
            wickets_by_side[side] = wickets

        result_text = str(payload.get("result_text") or "").strip()
        if "A" in runs_by_side and "B" in runs_by_side:
            runs_a = runs_by_side["A"]
            runs_b = runs_by_side["B"]
            if runs_a > runs_b:
                winner_side = "A"
                if not result_text:
                    result_text = f"{side_a_name} won by {runs_a - runs_b} runs"
            elif runs_b > runs_a:
                winner_side = "B"
                if not result_text:
                    if cleaned_innings and cleaned_innings[1]["side"] == "B":
                        wkts_left = max(1, max_wickets - wickets_by_side["B"])
                        result_text = f"{side_b_name} won by {wkts_left} wickets"
                    else:
                        result_text = f"{side_b_name} won by {runs_b - runs_a} runs"
            elif status == "COMPLETED":
                is_draw = True
                winner_side = ""
                if not result_text:
                    result_text = "Match Tied"

        summary_parts = [
            (
                f"{(side_a_name if i['side'] == 'A' else side_b_name)} "
                f"{i['runs']}/{i['wickets']} ({i['overs']})"
            )
            for i in cleaned_innings
        ]
        summary = result_text or " vs ".join(summary_parts)

        payload = {
            "toss_winner": payload.get("toss_winner", ""),
            "toss_decision": payload.get("toss_decision", ""),
            "innings": cleaned_innings,
            "result_text": result_text,
            "player_of_the_match_member_id": payload.get("player_of_the_match_member_id"),
            "top_performers": list(payload.get("top_performers") or [])[:6],
            "summary": summary,
        }

    elif template_type == ActivityModule.TemplateType.GENERIC_SCORE:
        score_a = payload.get("score_a")
        score_b = payload.get("score_b")
        if score_a is not None and score_b is not None:
            num_a = float(score_a)
            num_b = float(score_b)
            if num_a < 0 or num_b < 0:
                raise ValidationError("Scores cannot be negative.")
            higher = bool(config.get("higher_is_better", True))
            if num_a == num_b:
                if status == "COMPLETED" and not config.get("allow_draw", True):
                    raise ValidationError("Draws are not allowed for this module.")
                if status == "COMPLETED":
                    is_draw = True
                    winner_side = ""
            elif (num_a > num_b and higher) or (num_a < num_b and not higher):
                winner_side = "A"
            else:
                winner_side = "B"

            unit = config.get("score_unit", "Points")
            fmt_a = int(num_a) if num_a.is_integer() else num_a
            fmt_b = int(num_b) if num_b.is_integer() else num_b
            payload = {
                "score_a": fmt_a,
                "score_b": fmt_b,
                "summary": f"{fmt_a} – {fmt_b} {unit}".strip(),
            }

    if is_knockout and status == "COMPLETED":
        if is_draw or winner_side not in ("A", "B"):
            raise ValidationError("Knockout matches cannot end in a draw; a winner is required.")

    return payload, winner_side, is_draw
