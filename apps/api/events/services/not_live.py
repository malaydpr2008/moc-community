"""Spec 068: a match was started by mistake, and points may be in it already.

"Undo" of a start is refused once somebody counted. This says it plainly: the match did not begin.
Everything is as before the start. Only the lineup, the scorer and the points of volunteers stay.
"""

from __future__ import annotations

from uuid import UUID

from django.db import transaction
from django.utils import timezone

from accounts.models import MemberProfile
from core.history import record
from events.models import ControlAction, Festival, Match, MatchStep, ScheduleBlock, ScheduleTrack
from events.services import match_steps, other_results
from events.services.control import MATCH_FIELDS, _save, rest
from events.services.control_board import MATCH_RELATED, forget


class NotLiveError(Exception):
    def __init__(self, code: str, http_status: int = 409) -> None:
        super().__init__(code)
        self.code, self.http_status = code, http_status


def take_back(festival: Festival, match_id: UUID, actor: MemberProfile, version: int) -> None:
    """The view checked who may do it. `version`: the match as the admin saw it, so that nobody
    clears points they did not know of."""
    now = timezone.now()
    with transaction.atomic():
        # The same order as every tap of Control: first the event, then the match.
        Festival.objects.select_for_update(no_key=True).get(pk=festival.pk)
        match = (
            Match.objects.select_for_update(of=("self",))
            .select_related(*MATCH_RELATED)
            .filter(pk=match_id, category__module__festival=festival)
            .first()
        )
        if match is None:
            raise NotLiveError("not_found", 404)
        if match.status == Match.Status.SCHEDULED:
            return  # Two admins tapped, or the first answer got lost.
        if match.status != Match.Status.IN_PROGRESS:
            raise NotLiveError("already_done")
        if match.version != version:
            raise NotLiveError("changed_meanwhile")
        module = match.category.module
        score = str((match.score_payload or {}).get("summary") or "")
        match.status, match.score_payload = Match.Status.SCHEDULED, {}
        match.winner_side, match.winner_registration, match.is_draw = "", None, False
        match.started_at = match.ended_at = match.aside_at = None
        match.ready_at = match.soon_at = None
        match.scoring_by = match.scoring_at = None
        match._push_quiet = True  # type: ignore[attr-defined]
        match._keeps_points = True  # type: ignore[attr-defined]
        _save(match, (*MATCH_FIELDS, "scoring_by", "scoring_at"), now)
        other_results.settle(match)
        _plan_again(match)
        # These starts did not count, so there is nothing left to undo.
        ControlAction.objects.filter(
            match=match, kind=ControlAction.Kind.START, undone_at__isnull=True
        ).update(undone_at=now, undone_by=actor, updated_at=now)
        match_steps.add(match, MatchStep.Kind.REOPEN, actor, now, match_steps.MISTAKE)
        rest(module, actor, now, sure=True)
        record(
            actor,
            "match.not_live",
            "match",
            match.pk,
            f"{module.name or module.name_hi}: {match.side_a_name} – {match.side_b_name}"[:200],
            {"score": [score, ""]},
        )
    forget(festival.pk)


def _plan_again(match: Match) -> None:
    """Its place in the plan waits again, and so does a place where nothing else began."""
    now = timezone.now()
    queued = ScheduleBlock.State.QUEUED
    for block in ScheduleBlock.objects.filter(match=match).exclude(state=queued):
        block.state, block.actual_started_at, block.actual_ended_at = queued, None, None
        _save(block, ("state", "actual_started_at", "actual_ended_at"), now)
        track = ScheduleTrack.objects.get(pk=block.track_id)
        if track.state == ScheduleTrack.State.RUNNING and not track.blocks.exclude(state=queued):
            track.state = ScheduleTrack.State.NOT_STARTED
            _save(track, ("state",), now)
