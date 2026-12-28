"""Spec 057 FR-021: is this score the end of the match? The phone asks the same question before it
sends anything (web `lib/final-score.ts`); both read `tests/fixtures/final_scores.json`."""

from __future__ import annotations

from typing import Any

from events.models import ActivityModule
from events.services.rally import is_rally, rules_from

NEEDED = "score_needed"
NOT_FINAL = "score_not_final"
Style = ActivityModule.TemplateType


def set_is_over(a: int, b: int, target: int, rules: dict[str, Any]) -> bool:
    """One set as it stands at its last point: 21–15 and 24–22, but not 25–3 in a game to 21."""
    high, low = max(a, b), min(a, b)
    if high < target or high == low:
        return False
    if rules.get("open_end"):
        return True  # The last board can bring more points than are needed.
    if not rules["win_by_two"]:
        return high == target
    cap = rules["cap"] if rules["cap"] > target else 0
    if cap and high >= cap:
        return high == cap and low >= cap - 2
    return high - low >= 2 if high == target else high - low == 2


def sets_problem(sets: list[dict[str, Any]], rules: dict[str, Any]) -> str:
    """Empty when these sets end the match."""
    if not sets:
        return NEEDED
    best_of = rules["best_of"]
    need = best_of // 2 + 1
    won = {"A": 0, "B": 0}
    for index, row in enumerate(sets):
        if index >= best_of or need in won.values():
            return NOT_FINAL  # Somebody had won before this set.
        last = best_of > 1 and index == best_of - 1
        a, b = int(row["a"]), int(row["b"])
        if not set_is_over(a, b, rules["last_points" if last else "points"], rules):
            return NOT_FINAL
        won["A" if a > b else "B"] += 1
    return "" if need in won.values() or len(sets) == best_of else NOT_FINAL


def still_running(sets: list[dict[str, Any]], rules: dict[str, Any]) -> bool:
    """The last set is not over by the rules of the game. Earlier ones are: play went on."""
    if not sets:
        return False
    last = rules["best_of"] > 1 and len(sets) == rules["best_of"]
    a, b = int(sets[-1]["a"]), int(sets[-1]["b"])
    return not set_is_over(a, b, rules["last_points" if last else "points"], rules)


def rules_of(config: dict[str, Any] | None) -> dict[str, Any]:
    config = {"points_to_win": 21, **(config or {})}  # As in `normalize_template_config`.
    rules = {**rules_from(config), "open_end": bool(config.get("track_queen"))}
    if rules["open_end"]:  # Boards are all alike: no shorter last one, and no lead of two.
        rules |= {
            "last_points": int(config.get("last_set_points") or rules["points"]),
            "win_by_two": False,
        }
    return rules


def innings_problem(payload: dict[str, Any], config: dict[str, Any] | None, lineups: Any) -> str:
    """Two innings of which the second is over: the runs are there, all are out, or the overs."""
    from events.services.innings import balls

    if payload.get("no_result") or payload.get("decided_by"):
        return ""
    if (payload.get("live") or {}).get("match_over"):
        return ""
    innings = payload.get("innings") or []
    if not innings:
        return NEEDED
    if len(innings) < 2:
        return NOT_FINAL
    config = config or {}
    first, second = innings
    size = len((lineups or {}).get(second["side"]) or []) or int(config.get("players_per_team", 11))
    overs = payload.get("reduced_overs") or int(config.get("overs_per_side", 10))
    over = (
        second["runs"] >= (payload.get("target") or first["runs"] + 1)
        or second["wickets"] >= max(1, size - 1)
        or balls(second["overs"]) >= overs * 6
        or bool(second.get("closed"))
    )
    return "" if over else NOT_FINAL


def problem(
    style: str, config: dict[str, Any] | None, payload: dict[str, Any] | None, lineups: Any = None
) -> str:
    """For somebody who may finish only with a final score. `payload` as it is saved."""
    payload = payload or {}
    if style == Style.WIN_DRAW_LOSS:
        return ""  # Who won is the whole score.
    if payload.get("quick"):
        return NEEDED
    if style == Style.SETS_POINTS:
        if is_rally(payload):
            return "" if (payload.get("live") or {}).get("match_over") else NOT_FINAL
        return sets_problem(payload.get("sets") or [], rules_of(config))
    if style == Style.CRICKET_INNINGS:
        return innings_problem(payload, config, lineups)
    if style == Style.GENERIC_SCORE:
        # No rule can tell that the time is up: the phone asks once (FR-022).
        given = payload.get("score_a") is not None and payload.get("score_b") is not None
        return "" if given else NEEDED
    return ""


def counted(payload: dict[str, Any] | None) -> bool:
    """Points or balls that somebody counted one by one."""
    payload = payload or {}
    card = payload.get("mode") == "FULL" and payload.get("innings")
    return bool(card or any(payload.get(k) for k in ("points", "balls", "points_omitted")))


def is_missing(payload: dict[str, Any] | None) -> bool:
    """Finished with "Result later", and the result did not come yet (FR-009)."""
    return bool((payload or {}).get("result_later"))
