"""Spec 018: scorecards for the "Cricket innings" result style. The quick totals stay; a full
scorecard per innings (batting, bowling, extras, fall of wickets) is cleaned and checked here, and
the result is worked out.

The same checks run on the phone (web `lib/innings.ts`) so the Scorer sees them before saving.
"""

from __future__ import annotations

import re
from typing import Any

from django.core.exceptions import ValidationError

OVERS = re.compile(r"^\d+(\.[0-5])?$")
HOW_OUT = (
    "not_out",
    "bowled",
    "caught",
    "lbw",
    "run_out",
    "stumped",
    "hit_wicket",
    "retired_hurt",
    "retired_out",
    "did_not_bat",
)
BOWLER_WICKETS = ("bowled", "caught", "lbw", "stumped", "hit_wicket")
OUT = (*BOWLER_WICKETS, "run_out", "retired_out")
NEEDS_FIELDER = ("caught", "run_out", "stumped")
EXTRAS = ("byes", "leg_byes", "wides", "no_balls", "penalties")


class ScorecardError(ValidationError):
    """The scorecard does not add up; `problems` says how, with the numbers."""

    def __init__(self, problems: list[dict[str, Any]]) -> None:
        super().__init__("scorecard_problems")
        self.problems = problems


def balls(overs: str | int | float | None) -> int:
    """'3.4' -> 22 balls."""
    text = str(overs if overs not in (None, "") else "0").strip()
    if not OVERS.match(text):
        raise ValidationError("Overs must be like 10.0 or 9.4.")
    whole, _, part = text.partition(".")
    return int(whole) * 6 + int(part or 0)


def overs_text(count: int) -> str:
    return f"{count // 6}.{count % 6}"


def _int(value: Any, field: str, low: int = 0, high: int = 10_000) -> int:
    try:
        number = int(value or 0)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field} must be a whole number.") from exc
    if number < low or number > high:
        raise ValidationError(f"{field} must be between {low} and {high}.")
    return number


def _id(value: Any) -> str:
    return str(value or "").strip()[:64]


def clean_innings_card(inn: dict[str, Any]) -> dict[str, Any]:
    """The batting, bowling, extras and fall of wickets of one innings, cleaned (no checks)."""
    batting = []
    for row in list(inn.get("batting") or [])[:15]:
        if not isinstance(row, dict):
            raise ValidationError("Each batter must be an object.")
        how = str(row.get("how_out") or "not_out")
        if how not in HOW_OUT:
            raise ValidationError("Unknown way out.")
        batting.append(
            {
                "member_id": _id(row.get("member_id")),
                "runs": _int(row.get("runs"), "Runs", high=500),
                "balls": _int(row.get("balls"), "Balls", high=600),
                "fours": _int(row.get("fours"), "Fours", high=150),
                "sixes": _int(row.get("sixes"), "Sixes", high=150),
                "how_out": how,
                "fielder_id": _id(row.get("fielder_id")) if how in NEEDS_FIELDER else "",
                "fielder_name": str(row.get("fielder_name") or "").strip()[:60]
                if how in NEEDS_FIELDER
                else "",
                "bowler_id": _id(row.get("bowler_id")) if how in BOWLER_WICKETS else "",
            }
        )
    bowling = []
    for row in list(inn.get("bowling") or [])[:15]:
        if not isinstance(row, dict):
            raise ValidationError("Each bowler must be an object.")
        bowling.append(
            {
                "member_id": _id(row.get("member_id")),
                "overs": overs_text(balls(row.get("overs"))),
                "maidens": _int(row.get("maidens"), "Maidens", high=50),
                "runs": _int(row.get("runs"), "Runs", high=500),
                "wickets": _int(row.get("wickets"), "Wickets", high=10),
                "wides": _int(row.get("wides"), "Wides", high=100),
                "no_balls": _int(row.get("no_balls"), "No-balls", high=100),
            }
        )
    raw_extras = inn.get("extras") if isinstance(inn.get("extras"), dict) else {}
    extras = {
        k: _int(raw_extras.get(k), k.replace("_", " ").capitalize(), high=200) for k in EXTRAS
    }
    falls = []
    for row in list(inn.get("fall_of_wickets") or [])[:10]:
        if not isinstance(row, dict):
            continue
        falls.append(
            {
                "score": _int(row.get("score"), "Score", high=1000),
                "over": overs_text(balls(row.get("over"))),
                "batter_id": _id(row.get("batter_id")),
            }
        )
    return {"batting": batting, "bowling": bowling, "extras": extras, "fall_of_wickets": falls}


def has_card(inn: dict[str, Any]) -> bool:
    return bool(inn.get("batting") or inn.get("bowling"))


def check_innings(
    inn: dict[str, Any],
    *,
    over_limit: int,
    batting_side: list[str] | None,
    fielding_side: list[str] | None,
) -> list[dict[str, Any]]:
    """What does not add up in one innings with a card (US1). Empty when all is well."""
    side = inn["side"]
    problems: list[dict[str, Any]] = []
    extras_total = sum(inn["extras"].values())
    card = sum(b["runs"] for b in inn["batting"]) + extras_total
    if card != inn["runs"]:
        problems.append(
            {"code": "total_mismatch", "side": side, "card": card, "total": inn["runs"]}
        )
    out = sum(1 for b in inn["batting"] if b["how_out"] in OUT)
    if out != inn["wickets"]:
        problems.append(
            {"code": "wickets_mismatch", "side": side, "out": out, "total": inn["wickets"]}
        )
    for_bowlers = sum(1 for b in inn["batting"] if b["how_out"] in BOWLER_WICKETS)
    by_bowlers = sum(b["wickets"] for b in inn["bowling"])
    if by_bowlers > for_bowlers:
        problems.append(
            {"code": "bowler_wickets", "side": side, "bowlers": by_bowlers, "allowed": for_bowlers}
        )
    innings_balls = balls(inn["overs"])
    if innings_balls > over_limit * 6:
        problems.append(
            {"code": "overs_limit", "side": side, "overs": inn["overs"], "limit": over_limit}
        )
    if inn["bowling"]:
        bowled = sum(balls(b["overs"]) for b in inn["bowling"])
        if bowled != innings_balls:
            problems.append(
                {
                    "code": "bowling_overs",
                    "side": side,
                    "bowled": overs_text(bowled),
                    "overs": inn["overs"],
                }
            )
    seen: set[str] = set()
    for b in inn["batting"]:
        if b["member_id"] in seen:
            problems.append({"code": "twice", "side": side, "member_id": b["member_id"]})
        seen.add(b["member_id"])
    seen = set()
    for b in inn["bowling"]:
        if b["member_id"] in seen:
            problems.append({"code": "twice", "side": side, "member_id": b["member_id"]})
        seen.add(b["member_id"])
    if batting_side is None or fielding_side is None:
        problems.append({"code": "no_lineup", "side": side})
        return problems
    for b in inn["batting"]:
        if b["member_id"] not in batting_side:
            problems.append({"code": "not_in_lineup", "side": side, "member_id": b["member_id"]})
        for key in ("fielder_id", "bowler_id"):
            if b[key] and b[key] not in fielding_side:
                problems.append({"code": "not_in_lineup", "side": side, "member_id": b[key]})
    for b in inn["bowling"]:
        if b["member_id"] not in fielding_side:
            problems.append({"code": "not_in_lineup", "side": side, "member_id": b["member_id"]})
    return problems


# Spec 031: how a tied or unfinished knockout match was decided. A super over is worked out from
# its two innings; the others are an Organizer's call.
DECIDED_BY = ("SUPER_OVER", "BOWL_OUT", "TOSS", "ORGANIZER")
ORGANIZER_DECISIONS = ("BOWL_OUT", "TOSS", "ORGANIZER")
SUPER_OVER_WICKETS = 2


def clean_decision(payload: dict[str, Any]) -> dict[str, str] | None:
    by = str(payload.get("decided_by") or "").upper()
    if not by:
        return None
    if by not in ORGANIZER_DECISIONS:
        raise ValidationError("decided_by must be BOWL_OUT, TOSS or ORGANIZER.")
    winner = str(payload.get("decided_winner") or "").upper()
    if winner not in ("A", "B"):
        raise ValidationError("decided_winner must be 'A' or 'B'.")
    return {"by": by, "winner": winner, "reason": str(payload.get("decided_reason") or "")[:200]}


def _decision_key(payload: Any) -> tuple[str, str, str] | None:
    p = payload if isinstance(payload, dict) else {}
    by = str(p.get("decided_by") or "").upper()
    if by not in ORGANIZER_DECISIONS:
        return None
    winner = str(p.get("decided_winner") or "").upper()
    return by, winner, str(p.get("decided_reason") or "")[:200]


def decision_changed(old_payload: Any, new_payload: Any) -> bool:
    """True when a save sets, changes or clears an Organizer's decision (Organizers only)."""
    return _decision_key(old_payload) != _decision_key(new_payload)


def clean_super_over(raw: Any) -> list[dict[str, Any]]:
    """Quick super over totals: up to two ``{side, runs, wickets}`` (one over each)."""
    if raw in (None, "", []):
        return []
    if not isinstance(raw, list) or len(raw) > 2:
        raise ValidationError("super_over must be a list of up to 2 innings.")
    out: list[dict[str, Any]] = []
    for inn in raw:
        if not isinstance(inn, dict):
            raise ValidationError("Each super over innings must be an object.")
        side = str(inn.get("side") or "").upper()
        if side not in ("A", "B") or any(o["side"] == side for o in out):
            raise ValidationError("Super over side must be 'A' or 'B', once each.")
        overs = str(inn.get("overs", "1.0")).strip() or "1.0"
        if not OVERS.match(overs) or balls(overs) > 6:
            raise ValidationError("A super over is one over.")
        card_keys = ("batting", "bowling", "extras", "fall_of_wickets")
        kept = {k: v for k, v in inn.items() if k in card_keys}
        out.append(
            {
                **kept,
                "side": side,
                "runs": _int(inn.get("runs"), "Runs", high=200),
                "wickets": _int(inn.get("wickets"), "Wickets", high=SUPER_OVER_WICKETS),
                "overs": overs,
            }
        )
    return out


def _super_over_winner(super_over: list[dict[str, Any]], status: str) -> tuple[str, bool]:
    """(winner side, finished) of a super over; level after both innings means still tied."""
    if len(super_over) < 2:
        return "", False
    first, second = super_over
    need = first["runs"] + 1
    if second["runs"] >= need:
        return second["side"], True
    done = (
        status == "COMPLETED"
        or second["wickets"] >= SUPER_OVER_WICKETS
        or balls(second["overs"]) >= 6
    )
    if not done:
        return "", False
    return ("", True) if second["runs"] == first["runs"] else (first["side"], True)


def derive_result(
    innings: list[dict[str, Any]],
    *,
    names: dict[str, str],
    all_out: dict[str, int],
    target: int | None,
    no_result: bool,
    status: str,
    super_over: list[dict[str, Any]] | None = None,
    decision: dict[str, str] | None = None,
) -> tuple[str, bool, str]:
    """(winner side, tie, result line) from the innings (FR-003), then the super over or an
    Organizer's decision when the match is tied or could not finish (spec 031)."""
    winner, tie, line = _main_result(
        innings, names=names, all_out=all_out, target=target, no_result=no_result, status=status
    )
    if winner:
        return winner, tie, line
    if tie and super_over:
        so_winner, so_done = _super_over_winner(super_over, status)
        if so_winner:
            return so_winner, False, f"Match tied; {names[so_winner]} won the super over"
        if so_done:
            line = "Match tied; super over tied"
    if decision is not None and (tie or no_result or status == "COMPLETED"):
        who = names[decision["winner"]]
        reason = f": {decision['reason']}" if decision["reason"] else ""
        how = {
            "BOWL_OUT": f"{who} won the bowl-out",
            "TOSS": f"{who} won the toss",
            "ORGANIZER": f"{who} go through (Organizer's decision{reason})",
        }[decision["by"]]
        if decision["by"] != "ORGANIZER" and reason:
            how += f" ({decision['reason']})"
        return decision["winner"], False, f"{line}; {how}" if line else how
    return winner, tie, line


def _main_result(
    innings: list[dict[str, Any]],
    *,
    names: dict[str, str],
    all_out: dict[str, int],
    target: int | None,
    no_result: bool,
    status: str,
) -> tuple[str, bool, str]:
    if no_result:
        return "", False, "No result"
    if len(innings) < 2:
        return "", False, ""
    first, second = innings[0], innings[1]
    need = target or first["runs"] + 1
    if second["runs"] >= need:
        left = max(1, all_out[second["side"]] - second["wickets"])
        word = "wicket" if left == 1 else "wickets"
        return second["side"], False, f"{names[second['side']]} won by {left} {word}"
    chase_over = status == "COMPLETED" or second["wickets"] >= all_out[second["side"]]
    if not chase_over:
        return "", False, ""
    if second["runs"] == need - 1:
        return "", True, "Match tied"
    margin = need - 1 - second["runs"]
    word = "run" if margin == 1 else "runs"
    return first["side"], False, f"{names[first['side']]} won by {margin} {word}"


# The lines that this module writes itself. They come back with the next save of a typed score, and
# then they are worked out again: after a correction the old one would be wrong.
OWN_LINE = re.compile(
    r"^(.+ won by \d+ (runs?|wickets?)|(Match tied|No result)\b.*|.+ won the (bowl-out|toss)\b.*"
    r"|.+ go through \(Organizer's decision.*)$",
    re.I | re.S,
)


def not_begun(inn: dict[str, Any]) -> bool:
    return not inn["runs"] and not inn["wickets"] and not balls(inn["overs"])


def _one_of(value: Any, allowed: tuple[str, ...]) -> str:
    text = str(value or "").upper()
    return text if text in allowed else ""


def normalize(
    payload: dict[str, Any],
    *,
    config: dict[str, Any],
    side_a_name: str,
    side_b_name: str,
    status: str,
    lineups: dict[str, list[str]] | None = None,
) -> tuple[dict[str, Any], str, bool]:
    """The innings score: quick totals, or a full scorecard (checked). Returns
    (payload, winner side, tie)."""
    players = int(config.get("players_per_team", 11))
    lineups = lineups or {}
    all_out = {s: max(1, (len(lineups[s]) if lineups.get(s) else players) - 1) for s in ("A", "B")}
    over_limit = int(config.get("overs_per_side", 10))
    reduced = payload.get("reduced_overs")
    reduced_overs = (
        _int(reduced, "Reduced overs", 1, over_limit) if reduced not in (None, "") else None
    )
    raw_target = payload.get("target")
    target = _int(raw_target, "Target", 1, 2000) if raw_target not in (None, "") else None
    no_result = bool(payload.get("no_result"))
    limit = reduced_overs or over_limit

    # Spec 031: with balls, the innings are worked out from them (the phone does the same).
    from events.services.balls import clean_balls, clean_setup, replay

    if payload.get("balls_omitted") and not payload.get("balls"):
        # A copy from a match list (spec 031 T040): saving it would drop the balls.
        raise ValidationError("balls_left_out")
    ball_rows = clean_balls(payload.get("balls"))
    ball_setup = clean_setup(payload.get("ball_setup"))
    live: dict[str, Any] | None = None
    if ball_rows:
        replayed = replay(ball_rows, ball_setup, over_limit=limit, all_out=all_out, target=target)
        payload = {
            **payload,
            "mode": "FULL",
            "innings": replayed["innings"],
            "super_over": replayed["super_over"],
        }
        live = replayed["live"]
    super_over = clean_super_over(payload.get("super_over"))
    decision = clean_decision(payload)

    raw_innings = payload.get("innings") or []
    if not isinstance(raw_innings, list) or len(raw_innings) > 2:
        raise ValidationError("innings must be a list of up to 2 innings objects.")
    innings: list[dict[str, Any]] = []
    problems: list[dict[str, Any]] = []
    sides_seen: set[str] = set()
    full = str(payload.get("mode") or "").upper() == "FULL"
    for inn in raw_innings:
        if not isinstance(inn, dict):
            raise ValidationError("Each innings must be an object.")
        side = str(inn.get("side") or "").upper()
        if side not in ("A", "B") or side in sides_seen:
            raise ValidationError("Innings side must be 'A' or 'B', once each.")
        sides_seen.add(side)
        wickets = _int(inn.get("wickets"), "Wickets")
        if wickets > all_out[side]:
            raise ValidationError(f"Wickets must be between 0 and {all_out[side]}.")
        overs = str(inn.get("overs", "0.0")).strip() or "0.0"
        if not OVERS.match(overs):
            raise ValidationError("Overs must be like 10.0 or 9.4.")
        runs_raw = inn.get("runs")
        cleaned: dict[str, Any] = {"side": side, "wickets": wickets, "overs": overs}
        if full:
            cleaned.update(clean_innings_card(inn))
            if runs_raw in (None, ""):
                runs_raw = sum(b["runs"] for b in cleaned["batting"]) + sum(
                    cleaned["extras"].values()
                )
        runs = _int(runs_raw, "Runs", low=-1_000_000, high=2000)
        if runs < 0:
            raise ValidationError("Runs cannot be negative.")
        cleaned["runs"] = runs
        if not full and inn.get("closed") is True:
            cleaned["closed"] = True  # The scorer says so: all are out, or no over is left.
        if full and has_card(cleaned):
            other = "B" if side == "A" else "A"
            problems.extend(
                check_innings(
                    cleaned,
                    # Shortened after the first innings: that one was played to its full overs.
                    over_limit=over_limit if not innings else limit,
                    batting_side=lineups.get(side),
                    fielding_side=lineups.get(other),
                )
            )
        innings.append(cleaned)
    if problems:
        raise ScorecardError(problems)
    typed_pair = len(innings) == 2 and not ball_rows
    if typed_pair and not_begun(innings[0]) and not not_begun(innings[1]):
        innings.reverse()  # Whoever has runs already bats first.

    names = {"A": side_a_name, "B": side_b_name}
    winner, tie, line = derive_result(
        innings,
        names=names,
        all_out=all_out,
        target=target,
        no_result=no_result,
        status=status,
        super_over=super_over,
        decision=decision,
    )
    said = str(payload.get("result_text") or "").strip()[:200]
    if len(innings) == 2 and OWN_LINE.match(said):
        said = ""
    result_text = said or line
    summary_parts = [
        f"{names[i['side']]} {i['runs']}/{i['wickets']} ({i['overs']})" for i in innings
    ]
    out = {
        "mode": "FULL" if full else "QUICK",
        "toss_winner": _one_of(payload.get("toss_winner"), ("A", "B")),
        "toss_decision": _one_of(payload.get("toss_decision"), ("BAT", "BOWL")),
        "innings": innings,
        "reduced_overs": reduced_overs,
        "target": target,
        "no_result": no_result,
        "result_text": result_text,
        "player_of_the_match_member_id": payload.get("player_of_the_match_member_id"),
        "top_performers": [
            row for row in payload.get("top_performers") or [] if isinstance(row, dict)
        ][:6],
        "summary": result_text or " vs ".join(summary_parts),
    }
    if super_over:
        out["super_over"] = super_over  # Not in "innings": it counts in no player figures.
    if decision is not None:
        out.update(
            decided_by=decision["by"],
            decided_winner=decision["winner"],
            decided_reason=decision["reason"],
        )
    elif winner and super_over and not tie:
        out["decided_by"] = "SUPER_OVER"
    if ball_rows:
        out.update(balls=ball_rows, ball_setup=ball_setup, live=live)
    return out, winner, tie


# Whole-match lists that only the phone holding the match may change.
SCORED_LISTS = ("balls", "points")


def slim_score(payload: Any) -> Any:
    """Spec 031 T040: a match's score without its ball list (spec 032: or point list), for lists
    and the live feed. The card, sets and ``live`` block stay; the match detail and the sync pull
    keep the whole list."""
    if not isinstance(payload, dict):
        return payload
    out = payload
    for key in SCORED_LISTS:
        if payload.get(key):
            out = {k: v for k, v in out.items() if k != key}
            # Phones must not keep this copy as the match's score: they fetch the match itself.
            out[f"{key}_omitted"] = len(payload[key])
    return out


def lineups_of(match: Any) -> dict[str, list[str]]:
    """The playing players of each side (spec 017), as member id strings."""
    return {
        lineup.side: [str(p) for p in (lineup.players or [])]
        for lineup in match.lineups.all()
        if lineup.players
    }


HOLD_MINUTES = 30


def take_scoring(match: Any, member: Any, take_over: bool = False) -> dict[str, Any]:
    """FR-006: the Scorer who opens the scorecard holds it; another may take it over (asked
    first). A hold older than 30 minutes is free."""
    from datetime import timedelta

    from django.utils import timezone

    now = timezone.now()
    holder = match.scoring_by
    fresh = match.scoring_at is not None and now - match.scoring_at < timedelta(
        minutes=HOLD_MINUTES
    )
    if holder is not None and holder.pk != member.pk and fresh and not take_over:
        return {"ok": False, "holder_name": holder.full_name, "since": match.scoring_at}
    match.scoring_by = member
    match.scoring_at = now
    match.save(update_fields=["scoring_by", "scoring_at", "updated_at"])
    return {"ok": True, "holder_name": member.full_name, "since": now}


def balls_held_by_other(match: Any, member: Any, new_payload: Any) -> bool:
    """Spec 031: balls (spec 032: or points) are one list per match, so only the phone holding the
    match may change them. A late save from a phone whose hold was taken over is refused, not
    merged. Set scores typed by hand would replace the points, so they count as a change."""
    from datetime import timedelta

    from django.utils import timezone

    new, saved = (p if isinstance(p, dict) else {} for p in (new_payload, match.score_payload))
    balls_changed = new.get("balls") is not None and new["balls"] != saved.get("balls")
    rally_changed = any(new.get(k) != saved.get(k) for k in ("points", "rally_setup"))
    if not balls_changed and not rally_changed:
        return False
    holder = match.scoring_by_id
    fresh = match.scoring_at is not None and timezone.now() - match.scoring_at < timedelta(
        minutes=HOLD_MINUTES
    )
    return holder is not None and holder != member.pk and fresh


def let_go(match: Any, member: Any) -> None:
    if match.scoring_by_id == member.pk:
        match.scoring_by = None
        match.scoring_at = None
        match.save(update_fields=["scoring_by", "scoring_at", "updated_at"])


def run_rate_parts(
    payload: dict[str, Any], config: dict[str, Any], lineups: dict[str, list[str]] | None = None
) -> dict[str, tuple[int, int]] | None:
    """Spec 018 Part B: (runs, balls faced) of each side for net run rate, or None when the
    match does not count (no result, or not both innings). A side bowled out counts the full
    overs of the innings, as usual."""
    if not payload or payload.get("bye") or payload.get("no_result"):
        return None
    innings = [i for i in payload.get("innings") or [] if isinstance(i, dict)]
    sides = {str(i.get("side") or "").upper(): i for i in innings}
    if set(sides) != {"A", "B"}:
        return None
    players = int(config.get("players_per_team", 11) or 11)
    limit = int(payload.get("reduced_overs") or config.get("overs_per_side", 10) or 10)
    lineups = lineups or {}
    out: dict[str, tuple[int, int]] = {}
    for side, inn in sides.items():
        try:
            runs = int(inn.get("runs") or 0)
            wickets = int(inn.get("wickets") or 0)
            faced = balls(inn.get("overs"))
        except (TypeError, ValueError, ValidationError):
            return None
        all_out = max(1, (len(lineups[side]) if lineups.get(side) else players) - 1)
        if wickets >= all_out:
            faced = limit * 6
        out[side] = (runs, faced)
    return out


def net_run_rate(
    runs_for: int, balls_faced: int, runs_against: int, balls_bowled: int
) -> float | None:
    if not balls_faced or not balls_bowled:
        return None
    return round(runs_for * 6 / balls_faced - runs_against * 6 / balls_bowled, 3)


def player_names(match: Any) -> dict[str, str]:
    """Spec 018 Part C: the names of both sides' players for the public scorecard (names only)."""
    from events.models import TeamMember

    teams = [
        reg.team_id
        for reg in (match.side_a_registration, match.side_b_registration)
        if reg is not None and reg.team_id
    ]
    rows = TeamMember.objects.filter(team_id__in=teams, member__isnull=False).select_related(
        "member"
    )
    return {str(row.member_id): row.member.full_name for row in rows}
