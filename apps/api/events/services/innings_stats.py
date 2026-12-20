"""Spec 018 Part D: player figures and leaders from full innings scorecards (computed when asked),
and award suggestions. Only completed matches with a full card in published events count."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from events.models import ActivityModule, Festival, Match
from events.services.innings import balls, lineups_of, overs_text, player_names

NOT_OUT = ("not_out", "retired_hurt")
FIELDING = {"caught": "catches", "stumped": "stumpings", "run_out": "run_outs"}
MIN_BALLS = 30  # for the strike-rate leaders
TOP = 5


def _empty() -> dict[str, Any]:
    return {
        "matches": set(),
        "innings": 0,
        "not_outs": 0,
        "runs": 0,
        "balls": 0,
        "fours": 0,
        "sixes": 0,
        "fifties": 0,
        "hundreds": 0,
        "highest": 0,
        "highest_not_out": False,
        "bowl_balls": 0,
        "bowl_runs": 0,
        "wickets": 0,
        "maidens": 0,
        "best_wickets": -1,
        "best_runs": 0,
        "catches": 0,
        "stumpings": 0,
        "run_outs": 0,
    }


def card_matches(festival: Festival | None = None, year: int | None = None):  # noqa: ANN201
    """Completed matches with a full scorecard in published events."""
    qs = Match.objects.filter(
        status=Match.Status.COMPLETED,
        category__module__template_type=ActivityModule.TemplateType.CRICKET_INNINGS,
        category__module__festival__is_published=True,
        category__module__festival__is_casual_bucket=False,
        score_payload__mode="FULL",
    ).select_related("category__module__festival", "side_a_registration", "side_b_registration")
    if festival is not None:
        qs = qs.filter(category__module__festival=festival)
    if year:
        qs = qs.filter(category__module__festival__start_date__year=year)
    return qs.prefetch_related("lineups").order_by("scheduled_at", "created_at")


def collect(matches: Any) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    """Raw counts per member id, and the names seen."""
    figures: dict[str, dict[str, Any]] = defaultdict(_empty)
    names: dict[str, str] = {}
    for match in matches:
        names.update(player_names(match))
        mid = str(match.pk)
        for ids in lineups_of(match).values():
            for pid in ids:
                figures[pid]["matches"].add(mid)
        for inn in (match.score_payload or {}).get("innings") or []:
            for b in inn.get("batting") or []:
                pid = str(b.get("member_id") or "")
                if not pid:
                    continue
                f = figures[pid]
                f["matches"].add(mid)
                how = b.get("how_out") or "not_out"
                if how == "did_not_bat":
                    continue
                runs = int(b.get("runs") or 0)
                f["innings"] += 1
                f["runs"] += runs
                f["balls"] += int(b.get("balls") or 0)
                f["fours"] += int(b.get("fours") or 0)
                f["sixes"] += int(b.get("sixes") or 0)
                if how in NOT_OUT:
                    f["not_outs"] += 1
                if runs >= 100:
                    f["hundreds"] += 1
                elif runs >= 50:
                    f["fifties"] += 1
                if runs > f["highest"] or (runs == f["highest"] and how in NOT_OUT):
                    f["highest"] = runs
                    f["highest_not_out"] = how in NOT_OUT
                fielder = str(b.get("fielder_id") or "")
                if fielder:
                    key = {"caught": "catches", "stumped": "stumpings", "run_out": "run_outs"}.get(
                        how
                    )
                    if key:
                        figures[fielder][key] += 1
                        figures[fielder]["matches"].add(mid)
            for row in inn.get("bowling") or []:
                pid = str(row.get("member_id") or "")
                if not pid:
                    continue
                f = figures[pid]
                f["matches"].add(mid)
                wickets = int(row.get("wickets") or 0)
                runs = int(row.get("runs") or 0)
                f["bowl_balls"] += balls(row.get("overs"))
                f["bowl_runs"] += runs
                f["wickets"] += wickets
                f["maidens"] += int(row.get("maidens") or 0)
                if wickets > f["best_wickets"] or (
                    wickets == f["best_wickets"] and runs < f["best_runs"]
                ):
                    f["best_wickets"], f["best_runs"] = wickets, runs
    return figures, names


def _ratio(a: float, b: float, digits: int = 2) -> float | None:
    return round(a / b, digits) if b else None


def shape(member_id: str, f: dict[str, Any], name: str = "") -> dict[str, Any]:
    """The figures as shown (spec US4)."""
    outs = f["innings"] - f["not_outs"]
    return {
        "member_id": member_id,
        "name": name,
        "matches": len(f["matches"]),
        "innings": f["innings"],
        "not_outs": f["not_outs"],
        "runs": f["runs"],
        "balls": f["balls"],
        "highest": f"{f['highest']}{'*' if f['highest_not_out'] else ''}" if f["innings"] else "",
        "average": _ratio(f["runs"], outs),
        "strike_rate": _ratio(f["runs"] * 100, f["balls"], 1),
        "fifties": f["fifties"],
        "hundreds": f["hundreds"],
        "fours": f["fours"],
        "sixes": f["sixes"],
        "overs": overs_text(f["bowl_balls"]),
        "maidens": f["maidens"],
        "runs_conceded": f["bowl_runs"],
        "wickets": f["wickets"],
        "best_bowling": f"{f['best_wickets']}/{f['best_runs']}" if f["best_wickets"] >= 0 else "",
        "economy": _ratio(f["bowl_runs"] * 6, f["bowl_balls"]),
        "bowling_average": _ratio(f["bowl_runs"], f["wickets"]),
        "catches": f["catches"],
        "stumpings": f["stumpings"],
        "run_outs": f["run_outs"],
    }


def all_figures(festival: Festival | None = None, year: int | None = None) -> list[dict[str, Any]]:
    figures, names = collect(card_matches(festival, year))
    return [shape(pid, f, names.get(pid, "")) for pid, f in figures.items() if names.get(pid)]


def member_figures(member: Any) -> dict[str, Any] | None:
    pid = str(member.pk)
    matches = [
        m
        for m in card_matches()
        if pid in {p for ids in lineups_of(m).values() for p in ids} or pid in str(m.score_payload)
    ]
    figures, _ = collect(matches)
    if pid not in figures:
        return None
    return shape(pid, figures[pid], member.full_name)


def _top(rows: list[dict[str, Any]], key: Any, value: Any) -> list[dict[str, Any]]:
    ranked = sorted(rows, key=key)[:TOP]
    return [{"member_id": r["member_id"], "name": r["name"], "value": value(r)} for r in ranked]


def leaders(festival: Festival | None = None, year: int | None = None) -> dict[str, Any]:
    """Most runs, most wickets, highest score, best bowling, most catches, best strike rate."""
    rows = all_figures(festival, year)
    batted = [r for r in rows if r["innings"]]
    bowled = [r for r in rows if r["overs"] != "0.0"]

    def high(r: dict[str, Any]) -> int:
        return int(r["highest"].rstrip("*") or 0)

    def best(r: dict[str, Any]) -> tuple[int, int]:
        w, _, runs = r["best_bowling"].partition("/")
        return -int(w or 0), int(runs or 0)

    with_wickets = [r for r in bowled if r["wickets"]]
    return {
        "most_runs": _top(
            [r for r in batted if r["runs"]],
            lambda r: (-r["runs"], r["name"]),
            lambda r: str(r["runs"]),
        ),
        "most_wickets": _top(
            with_wickets,
            lambda r: (-r["wickets"], r["economy"] or 0, r["name"]),
            lambda r: str(r["wickets"]),
        ),
        "highest_score": _top(
            batted,
            lambda r: (-high(r), not r["highest"].endswith("*"), r["name"]),
            lambda r: r["highest"],
        ),
        "best_bowling": _top(
            with_wickets,
            lambda r: (*best(r), r["name"]),
            lambda r: r["best_bowling"],
        ),
        "most_catches": _top(
            [r for r in rows if r["catches"]],
            lambda r: (-r["catches"], r["name"]),
            lambda r: str(r["catches"]),
        ),
        "best_strike_rate": _top(
            [r for r in batted if r["balls"] >= MIN_BALLS],
            lambda r: (-(r["strike_rate"] or 0), r["name"]),
            lambda r: f"{r['strike_rate']:.1f}",
        ),
        "min_balls": MIN_BALLS,
    }


def suggestions(festival: Festival) -> list[dict[str, Any]]:
    """FR-007: who the figures point to for each award; the Organizer chooses."""
    rows = all_figures(festival)
    if not rows:
        return []

    def dismissals(r: dict[str, Any]) -> int:
        return r["catches"] + r["stumpings"] + r["run_outs"]

    def points(r: dict[str, Any]) -> int:
        return r["runs"] + 20 * r["wickets"] + 10 * dismissals(r)

    picks = [
        ("player_of_tournament", max(rows, key=lambda r: (points(r), r["runs"]))),
        ("best_batter", max(rows, key=lambda r: (r["runs"], r["strike_rate"] or 0))),
        ("best_bowler", max(rows, key=lambda r: (r["wickets"], -(r["economy"] or 99)))),
        ("best_fielder", max(rows, key=lambda r: (dismissals(r), r["catches"]))),
    ]
    out = []
    for code, r in picks:
        if code == "best_bowler" and not r["wickets"]:
            continue
        if code == "best_fielder" and not dismissals(r):
            continue
        out.append(
            {
                "code": code,
                "member_id": r["member_id"],
                "name": r["name"],
                "runs": r["runs"],
                "wickets": r["wickets"],
                "dismissals": dismissals(r),
                "points": points(r),
            }
        )
    return out


def stats_events() -> list[Festival]:
    """Published events that have at least one full scorecard (for the filter)."""
    ids = card_matches().values_list("category__module__festival_id", flat=True).distinct()
    return list(Festival.objects.filter(pk__in=list(ids)).order_by("-start_date", "-created_at"))


def players(festival: Festival) -> list[dict[str, str]]:
    """Everyone with figures in the event, by name (for choosing an award's winner)."""
    rows = sorted(all_figures(festival), key=lambda r: r["name"].lower())
    return [{"member_id": r["member_id"], "name": r["name"]} for r in rows]
