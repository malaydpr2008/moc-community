"""Spec 032 Release C: point by point for games played in sets (FR-034).

The Scorer's phone keeps a list of points in the match's `score_payload` (`points`: who won each
one, and `rally_setup`: the match's rules and who served first), and saves it through the usual
match sync, like the balls of an innings game (spec 031). From the points, this module and web
`lib/rally.ts` work out the same sets, serve and result; both replay
`tests/fixtures/rally_scripts.json`.

The rules are copied into `rally_setup` when a match starts, so changing the game's settings
later never changes the score of a match already played.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.db.models import Q

from events.models import ActivityModule

MAX_POINTS = 1200
# Who serves after a point, and who begins the next set. RALLY: whoever won the point; the sides
# take turns to begin. RALLY_WINNER: the same, but the winner of a set also begins the next one.
# TWO_EACH: two serves for each side in turn, and one each once both are a point away from the end.
SERVE_RULES = ("RALLY", "RALLY_WINNER", "TWO_EACH")


def default_last_points(points: int) -> int:
    """A 25-point game has a 15-point deciding set; other games play every set the same."""
    return 15 if points == 25 else points


def default_cap(config: dict[str, Any], points: int) -> int:
    """Games to 21 for one or two players end at 30–29 at the latest; others go on. 0: no end."""
    return 30 if points == 21 and config.get("allow_doubles", True) else 0


def default_serve(config: dict[str, Any], points: int) -> str:
    """The usual rule for games of this length, until the settings of the game say otherwise."""
    if points == 11:
        return "TWO_EACH"
    return "RALLY_WINNER" if points == 21 and config.get("allow_doubles", True) else "RALLY"


def rules_from(config: dict[str, Any] | None) -> dict[str, Any]:
    config = config or {}
    points = int(config.get("points_to_win") or 25)
    return {
        "best_of": int(config.get("best_of") or 3),
        "points": points,
        "last_points": int(config.get("last_set_points") or default_last_points(points)),
        "win_by_two": bool(config.get("win_by_two", True)),
        "cap": default_cap(config, points)
        if config.get("points_cap") in (None, "")
        else int(config["points_cap"]),
        "serve_rule": config.get("serve_rule")
        if config.get("serve_rule") in SERVE_RULES
        else default_serve(config, points),
    }


def is_rally(payload: Any) -> bool:
    return isinstance(payload, dict) and isinstance(payload.get("rally_setup"), dict)


def may_go_live(payload: Any, saved: Any, config: dict[str, Any] | None) -> bool:
    """A game in sets shows a live score only when it is scored point by point. A match already
    started stays live when the setting is switched off, so no point is lost."""
    return is_rally(payload) and (bool((config or {}).get("rally_scoring")) or is_rally(saved))


def live_scored() -> Q:
    """Matches with a live score: innings games, and games in sets scored point by point."""
    styles = ActivityModule.TemplateType
    return Q(category__module__template_type=styles.CRICKET_INNINGS) | Q(
        category__module__template_type=styles.SETS_POINTS, score_payload__has_key="rally_setup"
    )


def _whole(value: Any, field: str, low: int, high: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field} must be a whole number.") from exc
    if number < low or number > high:
        raise ValidationError(f"{field} must be between {low} and {high}.")
    return number


def clean_setup(raw: dict[str, Any], config: dict[str, Any] | None = None) -> dict[str, Any]:
    rules = {**rules_from(config), **{k: v for k, v in raw.items() if v is not None}}
    best_of = _whole(rules["best_of"], "best_of", 1, 9)
    serves = raw.get("serves")
    serves = serves if isinstance(serves, list) else []
    return {
        "best_of": best_of,
        "points": _whole(rules["points"], "points", 1, 200),
        "last_points": _whole(rules["last_points"], "last_points", 1, 200),
        "win_by_two": bool(rules["win_by_two"]),
        # Only from the match itself: one that began before there was such an end has none.
        "cap": _whole(raw.get("cap") or 0, "cap", 0, 400),
        # The same: a match that began before there were such rules goes on as it began.
        "serve_rule": raw["serve_rule"] if raw.get("serve_rule") in SERVE_RULES else "RALLY",
        "serves": [s if s in ("A", "B") else "" for s in serves[:best_of]],
    }


def clean_points(raw: Any) -> list[dict[str, str]]:
    if raw in (None, ""):
        return []
    if not isinstance(raw, list):
        raise ValidationError("points must be a list.")
    if len(raw) > MAX_POINTS:
        raise ValidationError(f"At most {MAX_POINTS} points can be saved.")
    out: list[dict[str, str]] = []
    for row in raw:
        if not isinstance(row, dict) or row.get("side") not in ("A", "B"):
            raise ValidationError("Each point needs the side that won it.")
        point_id = str(row.get("id") or "").strip()[:64]
        if not point_id:
            raise ValidationError("Each point needs an id.")
        out.append({"id": point_id, "side": row["side"]})
    if len({p["id"] for p in out}) != len(out):
        raise ValidationError("A point is listed twice.")
    return out


def _other(side: str) -> str:
    return "B" if side == "A" else "A"


def _first_server(serves: list[str], index: int, winners: list[str], rule: str) -> str:
    """The side chosen for this set. Or else the sides take turns, or the winner of the last one."""
    side = "A"
    for i in range(index + 1):
        chosen = serves[i] if i < len(serves) else ""
        if chosen:
            side = chosen
        elif i:
            side = winners[i - 1] if rule == "RALLY_WINNER" else _other(side)
    return side


def _next_server(first: str, score: dict[str, int], target: int) -> str:
    """Two serves for each side in turn, and one each once both are a point away from the end."""
    played, both = score["A"] + score["B"], 2 * (target - 1)
    turns = played // 2 if min(score.values()) < target - 1 else both // 2 + played - both
    return first if turns % 2 == 0 else _other(first)


def replay(points: list[dict[str, str]], setup: dict[str, Any]) -> dict[str, Any]:
    best_of = setup["best_of"]
    need = best_of // 2 + 1
    rule = setup.get("serve_rule") or "RALLY"

    def target(index: int) -> int:
        return setup["last_points"] if best_of > 1 and index == best_of - 1 else setup["points"]

    def won(mine: int, theirs: int, index: int) -> bool:
        if mine < target(index):
            return False
        cap = setup.get("cap") or 0
        if not setup["win_by_two"] or (cap > target(index) and mine >= cap):
            return mine > theirs
        return mine - theirs >= 2

    sets: list[dict[str, int]] = []
    sets_won = {"A": 0, "B": 0}
    winners: list[str] = []
    index = 0
    score = {"A": 0, "B": 0}
    began = serving = _first_server(setup["serves"], 0, winners, rule)
    over = False
    for point in points:
        if over:
            break
        side = point["side"]
        score[side] += 1
        serving = _next_server(began, score, target(index)) if rule == "TWO_EACH" else side
        if not won(score[side], score[_other(side)], index):
            continue
        sets_won[side] += 1
        winners.append(side)
        sets.append({"a": score["A"], "b": score["B"]})
        if sets_won[side] == need or len(sets) == best_of:
            over = True
            serving = ""
        else:
            index += 1
            score = {"A": 0, "B": 0}
            began = serving = _first_server(setup["serves"], index, winners, rule)
    if not over and (score["A"] or score["B"]):
        sets.append({"a": score["A"], "b": score["B"]})

    set_point = ""
    match_point = ""
    if not over:
        for side in ("A", "B"):
            if won(score[side] + 1, score[_other(side)], index):
                set_point += side
                if sets_won[side] + 1 == need:
                    match_point += side
    a, b = sets_won["A"], sets_won["B"]
    parts = ", ".join(f"{s['a']}-{s['b']}" for s in sets)
    return {
        "sets": sets,
        "sets_won_a": a,
        "sets_won_b": b,
        "summary": f"{a}–{b} ({parts})" if parts else "",
        "live": {
            "set": index + 1,
            "a": score["A"],
            "b": score["B"],
            "target": target(index),
            "serving": serving,
            "set_point": set_point,
            "match_point": match_point,
            "match_over": over,
            "winner": ("A" if a > b else "B" if b > a else "") if over else "",
        },
    }


def normalize(
    payload: dict[str, Any], config: dict[str, Any] | None, status: str
) -> tuple[dict[str, Any], str, bool]:
    """(payload to save, winner side, draw) worked out from the points alone."""
    if payload.get("points_omitted") and not payload.get("points"):
        # A copy from a match list: saving it would drop the points (as for balls, spec 031).
        raise ValidationError("balls_left_out")
    setup = clean_setup(payload["rally_setup"], config)
    points = clean_points(payload.get("points"))
    out = replay(points, setup)
    live = out["live"]
    if status == "COMPLETED" and not live["match_over"]:
        raise ValidationError("rally_not_finished")
    saved = {"points": points, "rally_setup": setup, **out}
    return saved, live["winner"], live["match_over"] and not live["winner"]


def live_view(payload: dict[str, Any]) -> dict[str, Any] | None:
    """The public live block: scores only, no names or ids (FR-036)."""
    if not is_rally(payload):
        return None
    live = payload.get("live") or {}
    return {
        "sets": [{"a": s["a"], "b": s["b"]} for s in payload.get("sets") or []],
        "sets_won_a": int(payload.get("sets_won_a") or 0),
        "sets_won_b": int(payload.get("sets_won_b") or 0),
        "best_of": int(payload["rally_setup"].get("best_of") or 1),
        **{k: int(live.get(k) or 0) for k in ("set", "a", "b", "target")},
        **{k: str(live.get(k) or "") for k in ("serving", "set_point", "match_point", "winner")},
        "match_over": bool(live.get("match_over")),
    }
