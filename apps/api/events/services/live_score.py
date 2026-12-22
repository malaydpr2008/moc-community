"""Spec 031 Part D: the small public live view of a match scored ball by ball (spec 032: or point
by point, in ``rally``).

The match page asks for it every 12 seconds while a match is live; when nothing changed since the
version it already has, the reply is just ``{"version", "unchanged": true}``. Names only: no
contact details, ever (constitution II).
"""

from __future__ import annotations

from typing import Any

from events.services.balls import _label
from events.services.innings import overs_text
from events.services.rally import live_view

RECENT_BALLS = 12


def _line(card: dict[str, Any] | None, key: str, member_id: str) -> dict[str, Any] | None:
    if not card or not member_id:
        return None
    return next((row for row in card.get(key) or [] if row.get("member_id") == member_id), None)


def live_summary(match: Any, names: dict[str, str]) -> dict[str, Any]:
    payload = match.score_payload or {}
    live = payload.get("live") or {}
    inn_no = int(live.get("innings") or 0)
    cards = payload.get("super_over") if inn_no >= 3 else payload.get("innings")
    side = live.get("batting_side") or ""
    card = next((c for c in cards or [] if c.get("side") == side), None)
    legal = int(live.get("legal_balls") or 0)
    runs = int(card.get("runs") or 0) if card else 0

    def batter(member_id: str) -> dict[str, Any] | None:
        row = _line(card, "batting", member_id)
        if not member_id:
            return None
        return {
            "name": names.get(member_id, ""),
            "runs": int(row.get("runs") or 0) if row else 0,
            "balls": int(row.get("balls") or 0) if row else 0,
        }

    bowler_id = live.get("bowler") or ""
    bowl = _line(card, "bowling", bowler_id)
    balls = [b for b in payload.get("balls") or [] if b.get("inn") == inn_no]
    return {
        "version": str(match.version),
        "unchanged": False,
        "status": match.status,
        "has_balls": bool(payload.get("balls")),
        "rally": live_view(payload),
        "innings": inn_no,
        "super_over": inn_no >= 3,
        "batting_side": side,
        "runs": runs,
        "wickets": int(card.get("wickets") or 0) if card else 0,
        "overs": overs_text(legal),
        "run_rate": round(runs * 6 / legal, 2) if legal else None,
        "target": live.get("target"),
        "need_runs": live.get("need_runs"),
        "balls_left": live.get("balls_left"),
        "striker": batter(live.get("striker") or ""),
        "non_striker": batter(live.get("non_striker") or ""),
        "bowler": (
            {
                "name": names.get(bowler_id, ""),
                "overs": str(bowl.get("overs") or "0.0") if bowl else "0.0",
                "runs": int(bowl.get("runs") or 0) if bowl else 0,
                "wickets": int(bowl.get("wickets") or 0) if bowl else 0,
            }
            if bowler_id
            else None
        ),
        "this_over": list(live.get("this_over") or []),
        "recent_balls": [_label(b) for b in balls if b.get("kind") == "ball"][-RECENT_BALLS:],
        "match_over": bool(live.get("match_over")),
        "result_text": str(payload.get("result_text") or ""),
        "summary": str(payload.get("summary") or ""),
    }
