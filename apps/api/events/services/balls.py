"""Spec 031 Part B: ball by ball for the "Cricket innings" result style.

The Scorer's phone keeps the balls of a match in its `score_payload` (`balls`, plus `ball_setup`)
and saves them through the usual match sync, so the one-Scorer hold, offline saving and the
conflict log all work as for the hand-filled card. From the balls, this module (and the same
rules in web `lib/balls.ts`) works out each innings in the spec 018 scorecard shape, and a small
`live` block: who is batting and bowling, this over, and what is needed.

Both sides run the same scripted matches (`tests/fixtures/cricket_scripts.json`), so they agree.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError

from events.services.innings import BOWLER_WICKETS, HOW_OUT, NEEDS_FIELDER, OUT, overs_text

EXTRA_KINDS = ("", "wide", "no_ball", "bye", "leg_bye")
RETIRE_HOW = ("retired_hurt", "retired_out")
MAX_BALLS = 1200


def _id(value: Any) -> str:
    return str(value or "").strip()[:64]


def _small(value: Any, field: str, high: int = 7) -> int:
    try:
        number = int(value or 0)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field} must be a whole number.") from exc
    if number < 0 or number > high:
        raise ValidationError(f"{field} must be between 0 and {high}.")
    return number


def clean_balls(raw: Any) -> list[dict[str, Any]]:
    """The balls as saved: known fields only, checked one by one."""
    if raw in (None, ""):
        return []
    if not isinstance(raw, list):
        raise ValidationError("balls must be a list.")
    if len(raw) > MAX_BALLS:
        raise ValidationError(f"At most {MAX_BALLS} balls can be saved.")
    out: list[dict[str, Any]] = []
    for row in raw:
        if not isinstance(row, dict):
            raise ValidationError("Each ball must be an object.")
        kind = str(row.get("kind") or "ball")
        inn = row.get("inn")
        if inn not in (1, 2, 3, 4):
            raise ValidationError("A ball's innings must be 1 to 4 (3 and 4: super over).")
        how = str(row.get("how") or "")
        out_id = _id(row.get("out"))
        ball = {
            "id": _id(row.get("id")),
            "inn": inn,
            "kind": kind,
            "striker": _id(row.get("striker")),
            "non_striker": _id(row.get("non_striker")),
            "bowler": _id(row.get("bowler")),
            "runs": _small(row.get("runs"), "Runs"),
            "extra": str(row.get("extra") or ""),
            "extra_runs": _small(row.get("extra_runs"), "Extra runs"),
            "out": out_id,
            "how": how if out_id else "",
            "fielder": _id(row.get("fielder")) if how in NEEDS_FIELDER else "",
        }
        if kind == "retire":
            if not out_id or how not in RETIRE_HOW:
                raise ValidationError("A retirement needs the batter and how they retired.")
            ball.update(bowler="", runs=0, extra="", extra_runs=0, fielder="")
        elif kind == "ball":
            if ball["extra"] not in EXTRA_KINDS:
                raise ValidationError("Unknown extra.")
            if not ball["striker"] or not ball["non_striker"] or not ball["bowler"]:
                raise ValidationError("Each ball needs the two batters and the bowler.")
            if ball["striker"] == ball["non_striker"]:
                raise ValidationError("The two batters must be different players.")
            if ball["extra"] in ("wide", "bye", "leg_bye") and ball["runs"]:
                raise ValidationError("No runs off the bat on a wide, bye or leg bye.")
            if out_id and (how not in HOW_OUT or how in (*RETIRE_HOW, "not_out", "did_not_bat")):
                raise ValidationError("Unknown way out.")
            if out_id and out_id not in (ball["striker"], ball["non_striker"]):
                raise ValidationError("The batter out must be one of the two batting.")
        else:
            raise ValidationError("Unknown ball kind.")
        if not ball["id"]:
            raise ValidationError("Each ball needs an id.")
        out.append(ball)
    if len({b["id"] for b in out}) != len(out):
        raise ValidationError("A ball is listed twice.")
    return out


def clean_setup(raw: Any) -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    first = str(raw.get("first") or "A").upper()
    ended = raw.get("closed") if isinstance(raw.get("closed"), list) else []
    out: dict[str, Any] = {"first": first if first in ("A", "B") else "A"}
    out["closed"] = [i for i in (1, 2, 3, 4) if i in ended]
    if raw.get("super_over"):
        out["super_over"] = True  # Spec 031: the Scorer started a super over after a tie.
    return out


def _label(b: dict[str, Any]) -> str:
    """How a ball shows in 'this over': 0, 4, Wd, Wd+1, Nb+4, B2, Lb1, W."""
    extra = b["extra"]
    if extra == "wide":
        text = "Wd" + (f"+{b['extra_runs']}" if b["extra_runs"] else "")
    elif extra == "no_ball":
        more = b["runs"] + b["extra_runs"]
        text = "Nb" + (f"+{more}" if more else "")
    elif extra == "bye":
        text = f"B{b['extra_runs']}"
    elif extra == "leg_bye":
        text = f"Lb{b['extra_runs']}"
    else:
        text = str(b["runs"])
    return text + ("W" if b["out"] and b["how"] in OUT else "")


def _innings(
    balls: list[dict[str, Any]], side: str, *, over_limit: int, all_out: int, target: int | None
) -> dict[str, Any]:
    order: list[str] = []
    bat: dict[str, dict[str, Any]] = {}
    bowl_order: list[str] = []
    bowl: dict[str, dict[str, Any]] = {}
    overs: dict[int, dict[str, Any]] = {}
    extras = {"byes": 0, "leg_byes": 0, "wides": 0, "no_balls": 0, "penalties": 0}
    falls: list[dict[str, Any]] = []
    runs = wickets = legal = 0
    striker = non_striker = bowler = ""
    this_over: list[str] = []
    over_done = False

    def batter(member_id: str) -> dict[str, Any]:
        row = bat.get(member_id)
        if row is None:
            row = bat[member_id] = {
                "member_id": member_id,
                "runs": 0,
                "balls": 0,
                "fours": 0,
                "sixes": 0,
                "how_out": "not_out",
                "fielder_id": "",
                "fielder_name": "",
                "bowler_id": "",
            }
            order.append(member_id)
        elif row["how_out"] == "retired_hurt":
            row["how_out"] = "not_out"  # Back after retiring hurt.
        return row

    for b in balls:
        if b["kind"] == "retire":
            # Somebody who came in and has not faced a ball yet stays there all the same.
            striker, non_striker = b["striker"] or striker, b["non_striker"] or non_striker
            for there in filter(None, (striker, non_striker)):
                batter(there)
            row = batter(b["out"])
            row["how_out"] = b["how"]
            if b["how"] == "retired_out":
                wickets += 1
                falls.append({"score": runs, "over": overs_text(legal), "batter_id": b["out"]})
            striker = "" if striker == b["out"] else striker
            non_striker = "" if non_striker == b["out"] else non_striker
            continue
        if over_done:
            this_over = []
            over_done = False
        s_row = batter(b["striker"])
        batter(b["non_striker"])
        if b["bowler"] not in bowl:
            bowl[b["bowler"]] = {
                "member_id": b["bowler"],
                "balls": 0,
                "maidens": 0,
                "runs": 0,
                "wickets": 0,
                "wides": 0,
                "no_balls": 0,
            }
            bowl_order.append(b["bowler"])
        w_row = bowl[b["bowler"]]
        over = overs.setdefault(legal // 6, {"bowler": b["bowler"], "charged": 0, "legal": 0})
        if over["bowler"] != b["bowler"]:
            over["bowler"] = ""  # Two bowlers shared this over: it is nobody's maiden.
        extra, bat_runs, more = b["extra"], b["runs"], b["extra_runs"]
        is_legal = extra not in ("wide", "no_ball")
        if extra == "wide":
            extras["wides"] += 1 + more
            charged = 1 + more
            w_row["wides"] += 1
            ran = more
        elif extra == "no_ball":
            extras["no_balls"] += 1
            extras["byes"] += more
            charged = 1 + bat_runs
            w_row["no_balls"] += 1
            ran = bat_runs + more
        elif extra in ("bye", "leg_bye"):
            extras["byes" if extra == "bye" else "leg_byes"] += more
            charged = 0
            ran = more
        else:
            charged = bat_runs
            ran = bat_runs
        if extra in ("", "no_ball"):
            s_row["runs"] += bat_runs
            s_row["fours"] += 1 if bat_runs == 4 else 0
            s_row["sixes"] += 1 if bat_runs == 6 else 0
        if extra != "wide":
            s_row["balls"] += 1
        runs += charged + (more if extra in ("bye", "leg_bye", "no_ball") else 0)
        w_row["runs"] += charged
        over["charged"] += charged
        if is_legal:
            legal += 1
            w_row["balls"] += 1
            over["legal"] += 1
        striker, non_striker, bowler = b["striker"], b["non_striker"], b["bowler"]
        if ran % 2 == 1:
            striker, non_striker = non_striker, striker
        if b["out"]:
            row = bat[b["out"]]
            row["how_out"] = b["how"]
            if b["how"] in NEEDS_FIELDER:
                row["fielder_id"] = b["fielder"]
            if b["how"] in BOWLER_WICKETS:
                row["bowler_id"] = b["bowler"]
                w_row["wickets"] += 1
            wickets += 1
            falls.append({"score": runs, "over": overs_text(legal), "batter_id": b["out"]})
            striker = "" if striker == b["out"] else striker
            non_striker = "" if non_striker == b["out"] else non_striker
        this_over.append(_label(b))
        if is_legal and legal % 6 == 0:
            striker, non_striker = non_striker, striker
            bowler = ""
            over_done = True

    for over in overs.values():
        if over["legal"] == 6 and over["charged"] == 0 and over["bowler"]:
            bowl[over["bowler"]]["maidens"] += 1

    chased = target is not None and runs >= target
    complete = wickets >= all_out or legal >= over_limit * 6 or chased
    card = {
        "side": side,
        "runs": runs,
        "wickets": wickets,
        "overs": overs_text(legal),
        "batting": [bat[m] for m in order],
        "bowling": [
            {
                "member_id": r["member_id"],
                "overs": overs_text(r["balls"]),
                "maidens": r["maidens"],
                "runs": r["runs"],
                "wickets": r["wickets"],
                "wides": r["wides"],
                "no_balls": r["no_balls"],
            }
            for r in (bowl[m] for m in bowl_order)
        ],
        "extras": extras,
        "fall_of_wickets": falls,
    }
    live = {
        "striker": striker,
        "non_striker": non_striker,
        "bowler": bowler,
        "this_over": this_over,
        "legal_balls": legal,
        "complete": complete,
    }
    return {"card": card, "live": live}


def replay(
    balls: list[dict[str, Any]],
    setup: dict[str, Any],
    *,
    over_limit: int,
    all_out: dict[str, int],
    target: int | None = None,
) -> dict[str, Any]:
    """The innings cards (spec 018 shape) and the `live` block, from the balls."""
    first = setup.get("first", "A")
    second = "B" if first == "A" else "A"
    closed = set(setup.get("closed") or [])
    one = _innings(
        [b for b in balls if b["inn"] == 1],
        first,
        over_limit=over_limit,
        all_out=all_out[first],
        target=None,
    )
    innings = [one["card"]]
    one["live"]["complete"] = one["live"]["complete"] or 1 in closed
    current, live = 1, one["live"]
    need = target or one["card"]["runs"] + 1
    two_balls = [b for b in balls if b["inn"] == 2]
    if two_balls or one["live"]["complete"]:
        two = _innings(
            two_balls, second, over_limit=over_limit, all_out=all_out[second], target=need
        )
        two["live"]["complete"] = two["live"]["complete"] or 2 in closed
        if two_balls:
            innings.append(two["card"])
        current, live = 2, two["live"]
    batting = first if current == 1 else second
    super_over: list[dict[str, Any]] = []
    so_need = None
    if setup.get("super_over") or any(b["inn"] >= 3 for b in balls):
        # The side that batted second bats first in the super over; two wickets end it.
        three_balls = [b for b in balls if b["inn"] == 3]
        three = _innings(
            three_balls, second, over_limit=1, all_out=min(2, all_out[second]), target=None
        )
        three["live"]["complete"] = three["live"]["complete"] or 3 in closed
        super_over.append(three["card"])
        current, live, batting = 3, three["live"], second
        four_balls = [b for b in balls if b["inn"] == 4]
        if four_balls or three["live"]["complete"]:
            so_need = three["card"]["runs"] + 1
            four = _innings(
                four_balls, first, over_limit=1, all_out=min(2, all_out[first]), target=so_need
            )
            four["live"]["complete"] = four["live"]["complete"] or 4 in closed
            if four_balls:
                super_over.append(four["card"])
            current, live, batting = 4, four["live"], first
    block: dict[str, Any] = {"innings": current, "batting_side": batting, **live}
    if current in (2, 4):
        chase_need = need if current == 2 else so_need or 0
        chased = (innings[1] if current == 2 and len(innings) > 1 else None) or (
            super_over[1] if current == 4 and len(super_over) > 1 else None
        )
        block["target"] = chase_need
        block["need_runs"] = max(0, chase_need - (chased["runs"] if chased else 0))
        block["balls_left"] = max(0, (over_limit if current == 2 else 1) * 6 - live["legal_balls"])
    block["match_over"] = current in (2, 4) and live["complete"]
    return {"innings": innings, "super_over": super_over, "live": block}
