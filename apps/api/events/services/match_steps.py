"""Spec 057: who moved a match, for the tiny line on it. Steps are only added. Names are read by the
event admins and the owner, never by anybody else (FR-014)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime
from typing import Any
from uuid import UUID

from django.utils import timezone

from accounts.models import MemberProfile
from accounts.role_time import acting_time
from events.models import ControlAction, Match, MatchStep
from events.services.final_score import is_missing

Kind = MatchStep.Kind
Tap = ControlAction.Kind
FINISHED = (Match.Status.COMPLETED, Match.Status.WALKOVER)
# Notes of a finish that the phone puts into words. Everything else is what a person typed.
LATER, WALKOVER, NO_SCORE = "LATER", "WALKOVER", "NO_SCORE"
NOBODY = "NOBODY"
# Spec 063: a site admin changed an earlier result. This match is played again, or has other names.
AGAIN, NAMES = "AGAIN", "NAMES"
# Spec 068: it was started by mistake and is not live any more.
MISTAKE = "MISTAKE"


def add(
    match: Match,
    kind: str,
    member: MemberProfile | None,
    at: datetime | None = None,
    note: str = "",
) -> None:
    MatchStep.objects.create(
        match=match, kind=kind, member=member, made_at=at or timezone.now(), note=note[:200]
    )


def has_score(payload: dict[str, Any] | None) -> bool:
    payload = payload or {}
    return bool(
        payload.get("sets")
        or payload.get("innings")
        or payload.get("result")
        or payload.get("score_a") is not None
    )


def _same_score(old: dict[str, Any], new: dict[str, Any]) -> bool:
    """Words beside the score, such as the reason of an early end, are no counting."""
    kept = ("sets", "innings", "result", "score_a", "score_b", "super_over")
    return all(old.get(k) == new.get(k) for k in kept)


def starts_anew(match: Match) -> str:
    """For the names of alerts: one that rang for a start that did not count may ring again."""
    times = match.steps.filter(kind=Kind.REOPEN, note__in=(AGAIN, MISTAKE)).count()
    return f":{times}" if times else ""


def how(match: Match, reason: str = "") -> str:
    if is_missing(match.score_payload):
        return LATER
    if (match.score_payload or {}).get("nobody_came"):
        return NOBODY
    if match.status == Match.Status.WALKOVER:
        return WALKOVER
    return reason or ("" if has_score(match.score_payload) else NO_SCORE)


def _scored(match: Match, member: MemberProfile, at: datetime) -> None:
    """Once for each person who counted or typed the score, and again after "Open again"."""
    last = match.steps.filter(kind=Kind.REOPEN).order_by("-came_at").first()
    mine = match.steps.filter(kind=Kind.SCORED, member=member)
    if last is not None:
        mine = mine.filter(came_at__gt=last.came_at)
    if not mine.exists():
        add(match, Kind.SCORED, member, at)


def changed(
    match: Match, member: MemberProfile, before: dict[str, Any], reason: str = "", at: Any = None
) -> None:
    """After a score or a state was saved. `before` has status, winner_side and score_payload."""
    if match.category.module.festival.is_casual_bucket:
        return
    at = at or acting_time()
    was, now = before["status"] in FINISHED, match.status in FINISHED
    old, new = before["score_payload"] or {}, match.score_payload or {}
    if before["status"] == Match.Status.SCHEDULED and match.status == Match.Status.IN_PROGRESS:
        add(match, Kind.START, member, at)
    if has_score(new) and not _same_score(old, new) and not (was and not now):
        _scored(match, member, at)
    if now and not was:
        add(match, Kind.FINISH, member, at, how(match, reason))
    elif was and not now:
        add(match, Kind.REOPEN, member, at)
    elif was and is_missing(old) and not is_missing(new):
        add(match, Kind.RESULT, member, at, how(match, reason))
    elif was and (
        new != old or match.winner_side != before["winner_side"] or match.status != before["status"]
    ):
        add(match, Kind.CORRECT, member, at, how(match, reason))


def look(match: Match) -> dict[str, Any]:
    return {
        "status": match.status,
        "winner_side": match.winner_side,
        "score_payload": dict(match.score_payload or {}),
    }


def tapped(action: ControlAction, member: MemberProfile, before: dict[str, Any]) -> None:
    """After an action of Control on a match. A tap that changed nothing is no step."""
    match = action.match
    if match is None:
        return
    fields = {
        name
        for change in action.changes
        if change["model"] == "Match" and change["pk"] == str(match.pk)
        for name in change["fields"]
    }
    if not fields:
        return
    if action.kind == Tap.READY:
        add(match, Kind.SOON, member, action.made_at, str(action.data.get("minutes") or 15))
    elif action.kind == Tap.BACK:
        add(match, Kind.BACK, member, action.made_at)
    elif action.kind == Tap.NOT_HERE and match.aside_at is not None:
        add(match, Kind.ASIDE, member, action.made_at)
    else:
        changed(match, member, before, str(action.data.get("note") or "").strip(), action.made_at)


# ---- Reading -----------------------------------------------------------------------------------


def person(member: MemberProfile | None) -> dict[str, Any] | None:
    if member is None:
        return None
    return {"id": member.pk, "name": member.full_name, "name_hi": member.full_name_hi or ""}


def of(match_ids: Iterable[UUID]) -> dict[UUID, list[dict[str, Any]]]:
    out: dict[UUID, list[dict[str, Any]]] = defaultdict(list)
    for row in MatchStep.objects.filter(match_id__in=list(match_ids)).select_related("member"):
        out[row.match_id].append(
            {
                "kind": row.kind,
                "who": person(row.member),
                "note": row.note,
                "made_at": row.made_at,
                "came_at": row.came_at,
            }
        )
    return out


def last_of(steps: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The tiny line: the last step, and for a finished match also who counted (FR-023)."""
    over = (Kind.FINISH, Kind.RESULT, Kind.CORRECT)
    shown = [s for s in steps if s["kind"] != Kind.SCORER]
    if not shown:
        return None
    taps = [s for s in shown if s["kind"] != Kind.SCORED]
    # Points that arrive after the finish say nothing new about who finished.
    last = taps[-1] if taps and taps[-1]["kind"] in over else shown[-1]
    scorers: dict[Any, dict[str, Any]] = {}
    if last["kind"] in over:
        for step in steps:
            if step["kind"] == Kind.REOPEN:
                scorers = scorers if not _counted_after(steps, step) else {}
            elif step["kind"] == Kind.SCORED and step["who"]:
                scorers[step["who"]["id"]] = step["who"]
    return {**last, "scorers": list(scorers.values())}


def _counted_after(steps: list[dict[str, Any]], step: dict[str, Any]) -> bool:
    return any(s["kind"] == Kind.SCORED for s in steps[steps.index(step) :])
