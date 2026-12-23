"""Spec 055, FR-007: two different results for one match. The first stays public, the other one is
kept, and an admin sees both side by side. Nothing is dropped and nothing is replaced silently."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.models import MemberProfile
from accounts.role_time import acting_time
from events.models import ControlAction, Festival, Match, OtherResult
from events.services.brackets import needs_winner
from events.services.final_score import is_missing
from events.services.innings import ScorecardError, lineups_of
from events.services.templates import validate_and_normalize_score_payload
from sync_engine.models import SyncMutationLog

FINISHED = (Match.Status.COMPLETED, Match.Status.WALKOVER)
Kind = ControlAction.Kind


def last_by(match: Match) -> tuple[MemberProfile | None, datetime | None]:
    """Who changed this match last, in Control or in live scoring."""
    tap = (
        ControlAction.objects.filter(
            match=match, kind__in=(Kind.RESULT, Kind.NOT_HERE), undone_at__isnull=True
        )
        .select_related("made_by")
        .order_by("-created_at")
        .first()
    )
    sent = (
        SyncMutationLog.objects.filter(entity_type="Match", entity_id=match.pk)
        .select_related("actor_member")
        .order_by("-applied_at")
        .first()
    )
    if tap and (sent is None or tap.created_at >= sent.applied_at):
        return tap.made_by, tap.made_at
    if sent:
        return sent.actor_member, match.ended_at or sent.applied_at
    return match.recorded_by, match.ended_at or match.updated_at


def keep(
    match: Match,
    member: MemberProfile,
    winner: str,
    *,
    walkover: bool = False,
    score: dict[str, Any] | None = None,
    made_at: datetime | None = None,
) -> bool:
    """Keep a result that was not taken. True when it differs from the one that counts."""
    row = OtherResult.objects.filter(match=match, member=member).first()
    values = {"winner_side": winner, "walkover": walkover, "score_payload": score or {}}
    if row is None or any(getattr(row, k) != v for k, v in values.items()):
        OtherResult.objects.update_or_create(
            match=match,
            member=member,
            defaults={
                **values,
                "made_at": made_at or acting_time(),
                "came_at": timezone.now(),
                "settled_at": None,
            },
        )
    return match.status in FINISHED and match.winner_side != winner


def keep_tap(action: ControlAction, member: MemberProfile) -> bool:
    """From a tap in Control: who won, or who did not come."""
    match, data = action.match, action.data
    if match is None:
        return False
    if action.kind == Kind.RESULT:
        winner = str(data.get("winner") or "")
        if winner not in ("", "A", "B") or data.get("other") or data.get("later"):
            return False
        if data.get("score"):
            sent = {"status": Match.Status.COMPLETED, "score_payload": data["score"]}
            return keep_sent(match, member, sent, made_at=action.made_at)
        return keep(match, member, winner, made_at=action.made_at)
    if action.kind == Kind.NOT_HERE and data.get("side") in ("A", "B"):
        winner = "B" if data["side"] == "A" else "A"
        return keep(match, member, winner, walkover=True, made_at=action.made_at)
    return False


def _read(match: Match, payload: dict[str, Any]) -> tuple[str, bool, dict[str, Any]] | None:
    """(winner, walkover, points) of a finished match as a phone sent it."""
    status = str(payload.get("status") or "").upper()
    if status not in FINISHED or match.category.module.festival.is_casual_bucket:
        return None
    score = payload.get("score_payload")
    try:
        points, winner, _ = validate_and_normalize_score_payload(
            template_type=match.category.module.template_type,
            template_config=match.category.module.template_config,
            score_payload=score if isinstance(score, dict) else {},
            side_a_name=match.side_a_name,
            side_b_name=match.side_b_name,
            is_knockout=needs_winner(match),
            status=status,
            explicit_winner_side=str(payload.get("winner_side") or ""),
            explicit_is_draw=bool(payload.get("is_draw")),
            lineups=lineups_of(match),
        )
    except (ValidationError, ScorecardError):
        return None
    return winner, status == Match.Status.WALKOVER, points


def keep_sent(
    match: Match,
    member: MemberProfile,
    payload: dict[str, Any],
    made_at: datetime | None = None,
) -> bool:
    """From live scoring: the whole match with its points. Or a score typed in Control."""
    found = _read(match, payload)
    return found is not None and keep(
        match, member, found[0], walkover=found[1], score=found[2], made_at=made_at
    )


def says_something_else(match: Match, payload: dict[str, Any]) -> bool:
    """A finished match, and a phone that did not know of it sends another winner."""
    if match.status not in FINISHED:
        return False
    found = _read(match, payload)
    return found is not None and found[0] != match.winner_side


# ---- For the admins ----------------------------------------------------------------------------


def _text(payload: dict[str, Any] | None) -> str:
    """The points in short, when somebody counted them. "Won" alone says nothing new."""
    found = payload or {}
    return (
        ""
        if found.get("quick") or found.get("mode") == "QUICK"
        else str(found.get("summary") or "")
    )


def waiting(festival: Festival) -> dict[UUID, list[OtherResult]]:
    """Matches with a result that differs from the public one and was not looked at yet."""
    out: dict[UUID, list[OtherResult]] = defaultdict(list)
    rows = OtherResult.objects.filter(
        match__category__module__festival=festival,
        match__status__in=FINISHED,
        settled_at__isnull=True,
    ).select_related(
        "member",
        "match__category__module",
        "match__recorded_by",
        "match__side_a_registration__member",
        "match__side_a_registration__team",
        "match__side_b_registration__member",
        "match__side_b_registration__team",
    )
    for row in rows:
        if row.winner_side != row.match.winner_side:
            out[row.match_id].append(row)
    return out


def side_by_side(rows: list[OtherResult]) -> list[dict[str, Any]]:
    """The one that counts first, then the others. Only for the admins: it names who sent it."""
    match = rows[0].match
    who, at = last_by(match)

    def line(row: Match | OtherResult, member: MemberProfile | None, at: Any) -> dict[str, Any]:
        is_match = isinstance(row, Match)
        side = row.winner_side
        return {
            "id": None if is_match else row.pk,
            "winner": side,
            "winner_name": {"A": match.side_a_name, "B": match.side_b_name}.get(side, ""),
            "missing": is_missing(row.score_payload),
            "walkover": row.status == Match.Status.WALKOVER if is_match else row.walkover,
            "score": _text(row.score_payload),
            "who": member.full_name if member else "",
            "who_hi": (member.full_name_hi or "") if member else "",
            "at": at,
        }

    return [
        line(match, who, at),
        *(line(r, r.member, r.made_at) for r in rows),
    ]


def settle(match: Match) -> list[str]:
    """An admin looked at all results of this match. Gives the ids, for Undo."""
    rows = OtherResult.objects.filter(match=match, settled_at__isnull=True)
    ids = [str(pk) for pk in rows.values_list("pk", flat=True)]
    rows.update(settled_at=timezone.now())
    return ids


def unsettle(ids: list[str]) -> None:
    OtherResult.objects.filter(pk__in=ids).update(settled_at=None)
