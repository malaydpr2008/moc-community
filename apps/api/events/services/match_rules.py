"""Spec 057: what somebody may do with the score and the end of a match. For live scoring, the
match form and the offline queue; Control asks the same questions (services/control.py)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from accounts.models import MemberProfile
from accounts.role_time import acting_time
from events.models import Match
from events.permissions import can_manage_festival, event_admin_phase
from events.services import other_results
from events.services.brackets import begun_after
from events.services.final_score import is_missing, problem
from events.services.innings import lineups_of

FINISHED = (Match.Status.COMPLETED, Match.Status.WALKOVER)
# A wrong tap can be put right by the same person for a moment. After that, event admins do it.
MOMENT = timedelta(minutes=2)
ASK = "ask_event_admin"


class MatchRuleError(Exception):
    def __init__(self, code: str, http_status: int = 400) -> None:
        super().__init__(code)
        self.code, self.http_status = code, http_status


def leads(member: MemberProfile, festival_id: Any) -> bool:
    """The owner, the Organizers and the event admins of this event."""
    return can_manage_festival(member, festival_id) or bool(event_admin_phase(member, festival_id))


def own_moment(member: MemberProfile, match: Match) -> bool:
    """They finished it themselves a moment ago."""
    return (
        match.ended_at is not None
        and acting_time() - match.ended_at <= MOMENT
        and other_results.last_by(match)[0] == member
    )


def must_be_final(member: MemberProfile, match: Match, payload: Any) -> bool:
    """A score that is on a finished match already is not judged again, nor one between friends.
    Whoever leads the event may end typed sets early, and says so with `end_early` (spec 073)."""
    if match.category.module.festival.is_casual_bucket:
        return False
    if isinstance(payload, dict) and payload.get("end_early") is True:
        if leads(member, match.category.module.festival_id):
            return False
    old = (match.score_payload or {}).get("sets")
    same = isinstance(payload, dict) and payload.get("sets") == old
    return not (same and match.status in FINISHED)


def check(
    member: MemberProfile, match: Match, status: str, payload: dict[str, Any], winner: str
) -> None:
    """Before a change is saved: `match` is still as it was, the rest is what it should become."""
    module = match.category.module
    if module.festival.is_casual_bucket:
        return
    if is_missing(payload) and not is_missing(match.score_payload):
        raise MatchRuleError("bad_action")  # "Result later" is a tap in Control.
    was, now = match.status in FINISHED, status in FINISHED
    if was and now and winner != match.winner_side and begun_after(match) is not None:
        raise MatchRuleError("next_match_started", 409)
    if leads(member, module.festival_id):
        return
    if was:
        other = not now or winner != match.winner_side or status != match.status
        if other and not own_moment(member, match):
            raise MatchRuleError(ASK, 403)
    if status == Match.Status.COMPLETED and not is_missing(payload):
        if code := problem(
            module.template_type, module.template_config, payload, lineups_of(match)
        ):
            raise MatchRuleError(code)


def stamp(match: Match, before: str) -> None:
    """When it began and ended, for matches that nobody started or finished in Control."""
    if match.status == Match.Status.IN_PROGRESS and match.started_at is None:
        match.started_at = acting_time()
    if match.status in FINISHED:
        if before not in FINISHED or match.ended_at is None:
            match.ended_at = acting_time()
    else:
        match.ended_at = None
