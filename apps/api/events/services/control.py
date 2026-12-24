"""Spec 046: quick control. One tap does all that belongs to it; Undo takes back exactly that.

Each action comes through the sync queue, so it also works without internet. What it changed is kept
field by field: Undo puts the old values back only while nobody changed them again.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from accounts.models import MemberProfile, RoleAssignment
from accounts.role_time import acting_time
from core.history import record
from events.models import (
    ActivityModule,
    ControlAction,
    EventCategory,
    Festival,
    Match,
    OtherResult,
    PerformanceEntry,
    ScheduleBlock,
    ScheduleBreak,
    ScheduleTrack,
)
from events.permissions import (
    CORRECT,
    LIVE,
    can_keep_stage,
    can_manage_festival,
    can_move_times,
    can_start_module,
    event_admin_phase,
    scores_item,
)
from events.services import match_steps, other_results, push, scoring_jobs, volunteer_work
from events.services.brackets import (
    advance_knockout_winner,
    clear_knockout_advance,
    matches_after,
    needs_winner,
)
from events.services.control_board import (
    MATCH_RELATED,
    Planned,
    forget,
    has_points,
    is_final,
    place_key,
    planned_items,
    planned_start,
    sides_known,
)
from events.services.cultural import (
    build_cultural_results_summary,
    publish_category_winners,
    update_performance_stage_status,
)
from events.services.event_days import event_day_number, event_days
from events.services.final_score import counted, is_missing, problem
from events.services.innings import lineups_of
from events.services.live_guard import set_module_live_status
from events.services.match_rules import MOMENT
from events.services.schedule import apply_schedule_action, mark_linked_blocks_completed
from events.services.templates import (
    GAME_TEMPLATE_TYPES,
    validate_and_normalize_score_payload,
)
from events.services.winners import (
    PodiumError,
    category_podium_snapshot,
    clear_quick_podium,
    save_quick_podium,
)
from sync_engine.handlers import ForbiddenSyncError, InvalidSyncPayloadError
from sync_engine.meanwhile import lock_row

Kind = ControlAction.Kind
FINISHED = (Match.Status.COMPLETED, Match.Status.WALKOVER)
UNDO_SECONDS = 10
MOST_MINUTES = 180
OLDEST = timedelta(hours=24)
# Late changes of a phone: nobody should come to a court for a call that is over.
CALL_VALID = timedelta(minutes=5)
SOON_MINUTES = (15, 30)
# Announced again for nearly the same time: nothing new to tell.
SAME_TIME = timedelta(minutes=5)

MATCH_FIELDS = (
    "status",
    "winner_side",
    "winner_registration",
    "is_draw",
    "score_payload",
    "started_at",
    "ended_at",
    "aside_at",
    "ready_at",
    "soon_at",
)
SIDES = ("side_a_registration", "side_b_registration")
TARGETS = {
    Kind.READY: ("match",),
    Kind.START: ("match", "performance", "module"),
    Kind.RESULT: ("match",),
    Kind.REOPEN: ("match",),
    Kind.NOT_HERE: ("match", "performance"),
    Kind.BACK: ("match", "performance"),
    Kind.DONE: ("performance", "module"),
    Kind.PODIUM: ("category",),
    Kind.PUBLISH: ("category",),
    Kind.CALL_BOTH: ("match",),
}
# What a finished innings says about its end. After "Open again" it is worked out anew.
WORDS_OF_THE_END = (
    *("summary", "result_text", "no_result"),
    *("decided_by", "decided_winner", "decided_reason"),
)
TIMES = (Kind.SHIFT, Kind.BREAK, Kind.GO_ON)
# After the last evening only results can still be put right.
# What the scorer of one match may do with it (spec 055).
OF_ONE_MATCH = (Kind.START, Kind.RESULT, Kind.NOT_HERE, Kind.BACK, Kind.CALL_BOTH, Kind.PODIUM)
# Whoever only starts matches does none of these (ADR 0021).
RESULTS = (Kind.RESULT, Kind.PODIUM)
CORRECTIONS = (Kind.RESULT, Kind.REOPEN, Kind.NOT_HERE, Kind.PODIUM, Kind.PUBLISH)


class ControlError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


# ---- What an action changed ------------------------------------------------------------------

_MODELS: dict[str, type[models.Model]] = {
    m.__name__: m
    for m in (
        Match,
        PerformanceEntry,
        EventCategory,
        ActivityModule,
        Festival,
        ScheduleBlock,
        ScheduleTrack,
        ScheduleBreak,
    )
}


def _plain(row: models.Model, name: str) -> Any:
    value = getattr(row, row._meta.get_field(name).attname)
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value) if isinstance(value, UUID) else value


class Watch:
    """Look at rows before an action and after it, and keep the difference."""

    def __init__(self) -> None:
        self.before: dict[tuple[str, str], tuple[tuple[str, ...], dict[str, Any], bool]] = {}
        self.extra: list[dict[str, Any]] = []

    def add(self, row: models.Model | None, *fields: str, must: bool = False) -> None:
        """`must`: when somebody changed it since, Undo is refused. Others are simply left."""
        if row is None:
            return
        fresh = type(row)._default_manager.filter(pk=row.pk).first()
        if fresh is not None:
            key = (type(row).__name__, str(row.pk))
            self.before.setdefault(key, (fields, {f: _plain(fresh, f) for f in fields}, must))

    def changes(self) -> list[dict[str, Any]]:
        out = list(self.extra)
        for (model, pk), (fields, before, must) in self.before.items():
            row = _MODELS[model]._default_manager.filter(pk=pk).first()
            if row is None:
                continue
            after = {f: _plain(row, f) for f in fields}
            changed = {f: [before[f], after[f]] for f in fields if before[f] != after[f]}
            if changed:
                out.append({"model": model, "pk": pk, "fields": changed, "must": must})
        return out


def _save(row: Any, fields: Iterable[str], when: datetime) -> None:
    stamp = when.astimezone(UTC).isoformat().replace("+00:00", "Z")
    stamps = dict(row.field_updated_at or {})
    names = list(fields)
    stamps.update(dict.fromkeys(names, stamp))
    row.field_updated_at = stamps
    row.version += 1
    row.save(update_fields=[*names, "field_updated_at", "version", "updated_at"])


# ---- Doing it ----------------------------------------------------------------------------------


class _Run:
    """One action while it is carried out."""

    def __init__(self, action: ControlAction, actor: MemberProfile) -> None:
        self.action, self.actor = action, actor
        self.festival, self.data, self.at = action.festival, action.data, action.made_at
        self.watch = Watch()
        self._plans: dict[UUID, Planned] | None = None

    @property
    def plans(self) -> dict[UUID, Planned]:
        if self._plans is None:
            self._plans = planned_items(self.festival, self.at)
        return self._plans

    # Shared steps

    def go_live(self, module: ActivityModule, *, again: bool = False) -> None:
        """The game and the event day begin with the first tap (FR-003). A result that is put right
        later does not make a finished game live `again`; a new start does."""
        days = event_days(self.festival)
        over = module.live_status == ActivityModule.LiveStatus.COMPLETED or (
            days is not None and self.at >= days.live_until
        )
        if over and not again:
            return
        self.watch.add(module, "live_status", "live_started_at", "live_ended_at")
        self.watch.add(self.festival, "status")
        if module.live_status != ActivityModule.LiveStatus.LIVE:
            set_module_live_status(module, ActivityModule.LiveStatus.LIVE, actor=self.actor)

    def blocks(self, **link: Any) -> list[ScheduleBlock]:
        rows = list(ScheduleBlock.objects.filter(**link).select_related("track"))
        for block in rows:
            self.watch.add(block, "state", "actual_started_at", "actual_ended_at")
            self.watch.add(block.track, "state", "active_offset_minutes")
        return rows

    def start_blocks(self, **link: Any) -> None:
        for block in self.blocks(**link):
            if block.state == ScheduleBlock.State.QUEUED:
                block.state, block.actual_started_at = ScheduleBlock.State.IN_PROGRESS, self.at
                _save(block, ("state", "actual_started_at"), self.at)
            if block.track.state == ScheduleTrack.State.NOT_STARTED:
                block.track.state = ScheduleTrack.State.RUNNING
                _save(block.track, ("state",), self.at)

    def finish(self, match: Match) -> None:
        """Save a result, and correct the next round when the winner is another one now."""
        for other in _next_ones(match):
            self.watch.add(other, *SIDES, must=True)
        self.blocks(match_id=match.pk)
        match.winner_registration = {
            Match.Side.A: match.side_a_registration,
            Match.Side.B: match.side_b_registration,
        }.get(match.winner_side)  # type: ignore[call-overload]
        old = Match.objects.get(pk=match.pk)
        if old.status in FINISHED and old.winner_registration_id != match.winner_registration_id:
            _refuse_if_next_started(match)
            clear_knockout_advance(old)
        match.ended_at = match.ended_at or self.at
        match.aside_at = None
        match.recorded_by = self.actor
        self.save_match(match, "recorded_by")
        if match.category.format in (
            EventCategory.Format.KNOCKOUT,
            EventCategory.Format.GROUPS_KNOCKOUT,
        ):
            advance_knockout_winner(match)
        mark_linked_blocks_completed(match_id=match.pk, ended_at=self.at)

    def save_match(self, match: Match, *more: str) -> None:
        match._push_quiet = True  # type: ignore[attr-defined]
        _save(match, (*MATCH_FIELDS, *more), self.at)

    # The kinds

    def ready(self) -> None:
        """ "Starts soon" (spec 057): every member reads it in the bell, and the phones of its
        players, their followers and its scorer ring. Without a scorer, volunteers are asked."""
        match = self.action.match
        assert match is not None
        if match.status != Match.Status.SCHEDULED:
            raise ControlError("already_done")
        if not sides_known(match):
            raise ControlError("sides_unknown")
        minutes = self.data.get("minutes") or SOON_MINUTES[0]
        if minutes not in SOON_MINUTES:
            raise ControlError("bad_action")
        begins = self.at + timedelta(minutes=minutes)
        if begins <= timezone.now():
            raise ControlError("soon_over")  # The phone was offline for longer than that.
        if match.soon_at is not None and abs(match.soon_at - begins) < SAME_TIME:
            return  # Two people tapped.
        match.ready_at, match.soon_at, match.aside_at = self.at, begins, None
        self.save_match(match)
        push.notify_soon(match.pk, begins, wait=UNDO_SECONDS)
        scoring_jobs.tell_ready(match, self.actor, wait=UNDO_SECONDS)

    def start(self) -> None:
        if match := self.action.match:
            if match.status == Match.Status.IN_PROGRESS:
                return  # Two people tapped: the second tap changes nothing.
            if match.status != Match.Status.SCHEDULED:
                raise ControlError("already_done")
            if not sides_known(match):
                raise ControlError("sides_unknown")
            earlier = self.data.get("after") == "EARLIER" and can_move_times(
                self.actor, self.festival.pk
            )
            early = self._minutes_early(match) if earlier else 0
            match.status, match.started_at = Match.Status.IN_PROGRESS, self.at
            match.ended_at = match.aside_at = None
            self.save_match(match)
            self.go_live(match.category.module, again=True)
            self.start_blocks(match_id=match.pk)
            if early > 0:
                key = place_key(match, self.plans.get(match.pk))
                self.shift(-early, key, finals=False)
            push.notify_match(match.pk, "live", wait=UNDO_SECONDS)
        elif entry := self.action.performance:
            self.go_live(entry.category.module, again=True)
            for other in entry.category.performances.filter(
                status=PerformanceEntry.Status.PERFORMING
            ):
                self.watch.add(other, "status", must=True)
                self.blocks(performance_id=other.pk)
            self.start_blocks(performance_id=entry.pk)
            update_performance_stage_status(
                entry,
                status=PerformanceEntry.Status.PERFORMING,
                auto_complete_current=True,
                actor=self.actor,
            )
        else:
            assert self.action.module is not None
            self.go_live(self.action.module, again=True)

    def _minutes_early(self, match: Match) -> int:
        planned = planned_start(match, self.plans.get(match.pk))
        return round((planned - self.at).total_seconds() / 60) if planned else 0

    def result(self) -> None:
        match = self.action.match
        assert match is not None
        if match.status == Match.Status.CANCELLED:
            raise ControlError("already_done")
        if not sides_known(match):
            raise ControlError("sides_unknown")
        if self.data.get("other"):
            self.choose(match)
            return
        if self.data.get("later"):
            self.result_later(match)
            return
        winner, score, level = self._what_came_out(match)
        if level and needs_winner(match):
            raise ControlError("who_goes_on")
        if match.status in FINISHED:
            if match.status == Match.Status.COMPLETED and (
                match.winner_side == winner
                and match.is_draw == level
                and not self.data.get("note")
                and score in (None, match.score_payload)
            ):
                return
            self._may_correct(match)
        note = str(self.data.get("note") or "").strip()[:120]
        name = match.side_a_name if winner == "A" else match.side_b_name
        self.go_live(match.category.module)
        match.status, match.winner_side, match.is_draw = Match.Status.COMPLETED, winner, level
        match.score_payload = (
            score
            if score is not None
            else _payload_with_winner(
                match, note or ("Draw" if level else f"{name} won"), bool(note)
            )
        )
        self.finish(match)
        push.notify_match(match.pk, "result", wait=UNDO_SECONDS)

    def _what_came_out(self, match: Match) -> tuple[str, dict[str, Any] | None, bool]:
        """(winner, a typed score, level). Only event admins may finish without a final score."""
        winner = str(self.data.get("winner") or "")
        if winner not in ("", "A", "B"):
            raise ControlError("bad_action")
        module = match.category.module
        typed = self.data.get("score")
        if isinstance(typed, dict) and typed:
            if counted(match.score_payload) and not _leads(self.actor, self.festival):
                raise ControlError("has_points")
            score, found, level = validate_and_normalize_score_payload(
                template_type=module.template_type,
                template_config=module.template_config,
                score_payload={
                    k: v for k, v in typed.items() if k not in ("result_later", "bye", "quick")
                },
                side_a_name=match.side_a_name,
                side_b_name=match.side_b_name,
                is_knockout=False,  # `result` says it in the words of Control.
                status=Match.Status.COMPLETED,
                lineups=lineups_of(match),
            )
            if code := problem(module.template_type, module.template_config, score, None):
                raise ControlError(code)
            if winner and winner != found:
                raise ControlError("score_other_winner")
            return found, score, level
        old = match.score_payload or {}
        style, config = module.template_type, module.template_config
        # Typed on the score page, and not finished there.
        drafted = bool(old.get("sets")) and match.status not in FINISHED
        if counted(old) or drafted:
            if not problem(style, config, old, lineups_of(match)):
                _, found, level = validate_and_normalize_score_payload(
                    template_type=style,
                    template_config=config,
                    score_payload=old,
                    side_a_name=match.side_a_name,
                    side_b_name=match.side_b_name,
                    status=Match.Status.COMPLETED,
                    lineups=lineups_of(match),
                )
                # "Finish" on a final score names no winner: the points say who it is.
                if "winner" in self.data and found != winner:
                    raise ControlError("score_other_winner")
                return found, None, level
            if not _leads(self.actor, self.festival):
                raise ControlError("score_not_final")
            if counted(old) and not str(self.data.get("note") or "").strip():
                raise ControlError("say_why")
        elif (
            module.template_type != ActivityModule.TemplateType.WIN_DRAW_LOSS
            and module.template_type in GAME_TEMPLATE_TYPES
            and not _leads(self.actor, self.festival)
        ):
            raise ControlError("score_needed")
        return winner, None, not winner

    def result_later(self, match: Match) -> None:
        """Finished, and the result comes when somebody finds it. Nobody goes on until then."""
        if not _leads(self.actor, self.festival):
            raise ControlError("forbidden")
        if match.status in FINISHED:
            raise ControlError("already_done")
        if counted(match.score_payload):
            raise ControlError("has_points")
        self.go_live(match.category.module)
        match.status, match.winner_side, match.is_draw = Match.Status.COMPLETED, "", False
        match.score_payload = {"result_later": True, "summary": ""}
        self.finish(match)

    def reopen(self) -> None:
        """The way back from a wrong finish (story 4). The result, the winner's place in the next
        round and the posted winners are taken back; counted points and the scorer stay."""
        match = self.action.match
        assert match is not None
        if match.status not in FINISHED:
            raise ControlError("already_open")
        if (match.score_payload or {}).get("bye"):
            raise ControlError("bad_action")
        _refuse_if_next_started(match)
        for other in _next_ones(match):
            self.watch.add(other, *SIDES, must=True)
        clear_knockout_advance(match)
        old = match.score_payload or {}
        keeps = counted(old)
        match.score_payload = (
            {k: v for k, v in old.items() if k not in WORDS_OF_THE_END} if keeps else {}
        )
        if keeps:
            module = match.category.module
            match.score_payload, _, _ = validate_and_normalize_score_payload(
                template_type=module.template_type,
                template_config=module.template_config,
                score_payload=match.score_payload,
                side_a_name=match.side_a_name,
                side_b_name=match.side_b_name,
                status=Match.Status.IN_PROGRESS,
                lineups=lineups_of(match),
            )
        live = keeps or match.started_at is not None
        match.status = Match.Status.IN_PROGRESS if live else Match.Status.SCHEDULED
        match.winner_side, match.winner_registration, match.is_draw = "", None, False
        match.ended_at = match.aside_at = match.ready_at = match.soon_at = None
        self.save_match(match)
        state = ScheduleBlock.State.IN_PROGRESS if live else ScheduleBlock.State.QUEUED
        for block in self.blocks(match_id=match.pk):
            if block.state == ScheduleBlock.State.COMPLETED:
                block.state, block.actual_ended_at = state, None
                _save(block, ("state", "actual_ended_at"), self.at)
        days = event_days(self.festival)
        if live and (days is None or self.at < days.live_until):
            self.go_live(match.category.module, again=True)
        if match.category.winners_published:
            category = match.category
            self.watch.add(category, "winners_published")
            category.winners_published = False
            _save(category, ("winners_published",), self.at)
        self._settle(match)

    def _settle(self, match: Match) -> None:
        self.watch.extra.append(
            {
                "model": "OtherResults",
                "pk": str(match.pk),
                "fields": {"settled": [[], other_results.settle(match)]},
                "must": True,
            }
        )

    def choose(self, match: Match) -> None:
        """An admin looked at two different results (spec 055 FR-007): keep the first, or take the
        other one with the points that belong to it."""
        if not _leads(self.actor, self.festival):
            raise ControlError("forbidden")
        other = _find(OtherResult, self.data["other"])
        if other is None or other.match_id != match.pk:
            raise ControlError("not_found")
        if match.status not in FINISHED or other.settled_at is not None:
            raise ControlError("changed_since")  # Somebody else decided a moment ago.
        if not self.data.get("keep"):
            if not other.winner_side and needs_winner(match):
                raise ControlError("who_goes_on")
            match.winner_side, match.is_draw = other.winner_side, not other.winner_side
            match.status = Match.Status.WALKOVER if other.walkover else Match.Status.COMPLETED
            # Points of the first result say who won it. They do not belong to this one.
            match.score_payload = other.score_payload or {}
            if not other.score_payload:
                name = match.side_a_name if other.winner_side == "A" else match.side_b_name
                match.score_payload = _payload_with_winner(
                    match, f"{name} won" if other.winner_side else "Draw", False
                )
            self.finish(match)
            push.notify_match(match.pk, "result", wait=UNDO_SECONDS)
        self._settle(match)

    def _may_correct(self, match: Match) -> None:
        """Event admins and the Organizer put a result right; a scorer only their own one, a moment
        after it. And a phone that was offline does not overwrite a newer result."""
        last = (
            ControlAction.objects.filter(
                match=match, kind__in=(Kind.RESULT, Kind.NOT_HERE), undone_at__isnull=True
            )
            .exclude(pk=self.action.pk)
            .order_by("-made_at")
            .first()
        )
        if last is not None and last.made_at > self.at:
            raise ControlError("newer_result")
        leads = _leads(self.actor, self.festival)
        if is_missing(match.score_payload) and leads:
            return  # The first result this match gets.
        own = self.actor.pk == match.recorded_by_id or self.actor == other_results.last_by(match)[0]
        if not leads and match.ended_at and self.at - match.ended_at > MOMENT:
            own = False
        # "open": the phone still showed the match as not over. Then also an admin did not put a
        # result right, but entered a second one without knowing of the first.
        if not own and (self.data.get("open") or not leads):
            raise ControlError("already_done")

    def not_here(self) -> None:
        if entry := self.action.performance:
            self.blocks(performance_id=entry.pk)
            update_performance_stage_status(
                entry, status=PerformanceEntry.Status.ABSENT, actor=self.actor
            )
            return
        match = self.action.match
        assert match is not None
        side = str(self.data.get("side") or "")
        if side not in ("A", "B", "BOTH"):
            raise ControlError("bad_action")
        if match.status in FINISHED or match.status == Match.Status.CANCELLED:
            raise ControlError("already_done")
        if side == "BOTH":
            match.status, match.started_at, match.aside_at = Match.Status.SCHEDULED, None, self.at
            match.ready_at = match.soon_at = None
            self.save_match(match)
            return
        if not sides_known(match):
            raise ControlError("sides_unknown")
        self.go_live(match.category.module)
        match.status, match.is_draw = Match.Status.WALKOVER, False
        match.winner_side = "B" if side == "A" else "A"
        match.score_payload, _, _ = validate_and_normalize_score_payload(
            template_type=match.category.module.template_type,
            template_config=match.category.module.template_config,
            score_payload={
                k: v for k, v in (match.score_payload or {}).items() if k not in ("summary",)
            },
            side_a_name=match.side_a_name,
            side_b_name=match.side_b_name,
            status=match.status,
            explicit_winner_side=match.winner_side,
        )
        self.finish(match)
        push.notify_match(match.pk, "result", wait=UNDO_SECONDS)

    def back(self) -> None:
        if match := self.action.match:
            match.aside_at = None
            self.save_match(match)
        elif (entry := self.action.performance) and entry.status == PerformanceEntry.Status.ABSENT:
            update_performance_stage_status(
                entry, status=PerformanceEntry.Status.SCHEDULED, actor=self.actor
            )

    def done(self) -> None:
        if module := self.action.module:
            self.watch.add(module, "live_status", "live_started_at", "live_ended_at", must=True)
            set_module_live_status(module, ActivityModule.LiveStatus.COMPLETED, actor=self.actor)
            return
        entry = self.action.performance
        assert entry is not None
        self.blocks(performance_id=entry.pk)
        update_performance_stage_status(
            entry, status=PerformanceEntry.Status.COMPLETED, actor=self.actor
        )
        if not self.data.get("next"):
            return
        following = (
            entry.category.performances.filter(
                status__in=(PerformanceEntry.Status.SCHEDULED, PerformanceEntry.Status.UP_NEXT)
            )
            .order_by("order_number", "created_at")
            .first()
        )
        if following is not None:
            self.watch.add(following, "status", must=True)
            self.start_blocks(performance_id=following.pk)
            update_performance_stage_status(
                following, status=PerformanceEntry.Status.PERFORMING, actor=self.actor
            )

    def podium(self) -> None:
        category = self.action.category
        assert category is not None
        if category.performances.exists() or category.matches.exists():
            raise ControlError("bad_action")  # Their places come from the marks or the matches.
        before = category_podium_snapshot(category)
        rows = self.data.get("places")
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ControlError("bad_action")
        self.go_live(category.module)
        try:
            save_quick_podium(category, rows, publish=True, actor=self.actor)
        except PodiumError as exc:
            raise ControlError(exc.code) from exc
        self.watch.extra.append(
            {
                "model": "Podium",
                "pk": str(category.pk),
                "fields": {"podium": [before, category_podium_snapshot(category)]},
                "must": True,
            }
        )

    def publish(self) -> None:
        """Places from the marks. A tie or missing marks need a person who looks at the marks."""
        category = self.action.category
        assert category is not None
        if category.winners_published:
            return
        rows = build_cultural_results_summary(category)
        judges = rows["assigned_judges_count"]
        shown = [
            r for r in rows["entries"] if r["performance"].status != PerformanceEntry.Status.ABSENT
        ]
        if not shown or any(
            r["suggested_rank"] is None or r["submitted_judges_count"] < judges for r in shown
        ):
            raise ControlError("marks_missing")
        if any(r["is_tied"] and r["suggested_rank"] <= 3 for r in shown):
            raise ControlError("marks_equal")
        self.watch.add(category, "winners_published", "winners_published_at", must=True)
        for row in shown:
            self.watch.add(row["performance"], "final_rank", must=True)
        publish_category_winners(
            category,
            [{"entry_id": r["performance"].pk, "final_rank": r["suggested_rank"]} for r in shown],
        )

    def call_both(self) -> None:
        assert self.action.match is not None
        if timezone.now() - self.at <= CALL_VALID:
            push.notify_match(self.action.match.pk, "come", key=f"come:{self.action.pk}")

    def shift(self, minutes: int, key: str | None, *, finals: bool) -> None:
        """Move everything of today that has not begun: one place, or all of them."""
        delta = timedelta(minutes=minutes)
        day_end = _night_after(self.festival, self.at)
        tracks: set[UUID] = set()
        rows = (
            Match.objects.filter(
                category__module__festival=self.festival, status=Match.Status.SCHEDULED
            )
            .exclude(score_payload__has_key="bye")
            .select_related(*MATCH_RELATED)
        )
        moved = []
        for match in rows:
            plan = self.plans.get(match.pk)
            start = planned_start(match, plan)
            if (key and place_key(match, plan) != key) or (start and day_end and start >= day_end):
                continue
            if is_final(match) and not finals:
                continue
            if match.scheduled_at:
                self.watch.add(match, "scheduled_at")
                match.scheduled_at += delta
                _save(match, ("scheduled_at",), self.at)
                moved.append(match.pk)
            elif plan:
                tracks.add(plan.track_id)
        entries = PerformanceEntry.objects.filter(
            category__module__festival=self.festival,
            status__in=(PerformanceEntry.Status.SCHEDULED, PerformanceEntry.Status.UP_NEXT),
        ).select_related("category")
        sessions = {}
        for entry in entries:
            category = entry.category
            if key and key != f"{category.module_id}:{category.pk}":
                continue
            if plan := self.plans.get(entry.pk):
                tracks.add(plan.track_id)
            elif category.calling_session_starts_at:
                sessions[category.pk] = category
        for category in sessions.values():
            if day_end is None or category.calling_session_starts_at < day_end:
                self.watch.add(category, "calling_session_starts_at")
                category.calling_session_starts_at += delta
                _save(category, ("calling_session_starts_at",), self.at)
        day = event_day_number(self.festival, timezone.localdate(self.at, _zone()))
        for track in ScheduleTrack.objects.filter(pk__in=tracks, day_number=day):
            self.watch.add(track, "active_offset_minutes")
            offset = track.active_offset_minutes + minutes
            track.active_offset_minutes = max(-360, min(360, offset))
            _save(track, ("active_offset_minutes",), self.at)
        if self.data.get("tell"):
            push.notify_moved(self.action.pk, moved, wait=UNDO_SECONDS)

    def shift_from_data(self) -> None:
        try:
            minutes = int(self.data.get("minutes") or 0)
        except (TypeError, ValueError) as exc:
            raise ControlError("bad_action") from exc
        if not minutes or abs(minutes) > MOST_MINUTES:
            raise ControlError("bad_action")
        # Only the Organizer moves a final.
        finals = bool(self.data.get("finals")) and can_manage_festival(self.actor, self.festival.pk)
        self.shift(minutes, str(self.data.get("place") or "") or None, finals=finals)

    def pause(self) -> None:
        day = event_day_number(self.festival, timezone.localdate(self.at, _zone()))
        breaks = ScheduleBreak.objects.filter(festival=self.festival, day_number=day)
        if breaks.filter(state=ScheduleBreak.State.ACTIVE).exists():
            return
        minutes = max(5, min(240, int(self.data.get("minutes") or 30)))
        for track in ScheduleTrack.objects.filter(festival=self.festival, day_number=day):
            self.watch.add(track, "state")
        row = ScheduleBreak.objects.create(
            festival=self.festival,
            day_number=day,
            title=str(self.data.get("title") or "Break")[:120],
            title_hi=str(self.data.get("title_hi") or "विराम")[:120],
            planned_duration_minutes=minutes,
            display_order=breaks.count(),
        )
        apply_schedule_action(
            self.festival, "start_break", actor=self.actor, break_id=row.pk, at=self.at
        )
        self.watch.extra.append(
            {"model": "NewBreak", "pk": str(row.pk), "fields": {}, "must": True}
        )

    def go_on(self) -> None:
        row = ScheduleBreak.objects.filter(
            festival=self.festival, state=ScheduleBreak.State.ACTIVE
        ).first()
        if row is None:
            return
        self.watch.add(row, "state", "actual_resumed_at", must=True)
        for track in ScheduleTrack.objects.filter(
            festival=self.festival, day_number=row.day_number
        ):
            self.watch.add(track, "state")
        apply_schedule_action(
            self.festival, "resume_break", actor=self.actor, break_id=row.pk, at=self.at
        )
        # Tracks follow the break by themselves; matches with an own time are moved by its length.
        minutes = round((self.at - (row.actual_started_at or self.at)).total_seconds() / 60)
        if minutes > 0:
            delta = timedelta(minutes=minutes)
            day_end = _night_after(self.festival, self.at)
            waiting = Match.objects.filter(
                category__module__festival=self.festival,
                status=Match.Status.SCHEDULED,
                scheduled_at__gte=row.actual_started_at,
            )
            if day_end:
                waiting = waiting.filter(scheduled_at__lt=day_end)
            for match in waiting:
                self.watch.add(match, "scheduled_at")
                match.scheduled_at += delta
                _save(match, ("scheduled_at",), self.at)


_DO: dict[str, Callable[[_Run], None]] = {
    Kind.READY: _Run.ready,
    Kind.START: _Run.start,
    Kind.RESULT: _Run.result,
    Kind.REOPEN: _Run.reopen,
    Kind.NOT_HERE: _Run.not_here,
    Kind.BACK: _Run.back,
    Kind.DONE: _Run.done,
    Kind.PODIUM: _Run.podium,
    Kind.PUBLISH: _Run.publish,
    Kind.CALL_BOTH: _Run.call_both,
    Kind.SHIFT: _Run.shift_from_data,
    Kind.BREAK: _Run.pause,
    Kind.GO_ON: _Run.go_on,
}


def _count(action: ControlAction, actor: MemberProfile, before: dict[str, Any]) -> None:
    """For the record of volunteers, which only the site admins see (spec 055 story 4), and the
    names of each step for the event admins (spec 057)."""
    if action.match:
        action.match.refresh_from_db(fields=[*MATCH_FIELDS])
        volunteer_work.match_changed(actor, action.match, before["status"])
        match_steps.tapped(action, actor, before)
    elif action.kind == Kind.PODIUM and action.category:
        volunteer_work.race_done(actor, action.category)
    elif action.kind in (Kind.START, Kind.DONE) and action.performance:
        volunteer_work.performance_done(actor, action.performance)


def _count_undone(action: ControlAction) -> None:
    works = volunteer_work.Work
    if action.match_id and action.kind == Kind.START:
        volunteer_work.undone("match", action.match_id, (works.STARTED,))
    elif action.category_id and action.kind == Kind.PODIUM:
        volunteer_work.undone("race", action.category_id, (works.RESULT,))
    elif action.performance_id:
        volunteer_work.undone("performance", action.performance_id, (works.PERFORMANCE,))


def _zone() -> Any:
    from zoneinfo import ZoneInfo

    from django.conf import settings

    return ZoneInfo(settings.COMMUNITY_TIME_ZONE)


def _night_after(festival: Festival, at: datetime) -> datetime | None:
    """The end of this day, 4 in the morning, so that a late program still belongs to it."""
    local = timezone.localtime(at, _zone())
    end = local.replace(hour=4, minute=0, second=0, microsecond=0)
    return end if local < end else end + timedelta(days=1)


def _next_ones(match: Match) -> list[Match]:
    """Matches that get the winner or the loser of this one."""
    return matches_after(match)


def _refuse_if_next_started(match: Match) -> None:
    if any(m.status != Match.Status.SCHEDULED for m in _next_ones(match)):
        raise ControlError("next_match_started")


def _payload_with_winner(match: Match, summary: str, own_words: bool) -> dict[str, Any]:
    """FR-005: a winner is enough. Points and innings that were scored stay as they are."""
    old = match.score_payload or {}
    if has_points(match):
        return {**old, "summary": summary} if own_words or not old.get("summary") else dict(old)
    if match.category.module.template_type == ActivityModule.TemplateType.CRICKET_INNINGS:
        return {"mode": "QUICK", "innings": [], "result_text": summary, "summary": summary}
    return {"quick": True, "summary": summary}


def _leads(actor: MemberProfile, festival: Festival) -> bool:
    return can_manage_festival(actor, festival.pk) or bool(event_admin_phase(actor, festival.pk))


def _label(action: ControlAction) -> str:
    if match := action.match:
        module = match.category.module
        return f"{module.name or module.name_hi}: {match.side_a_name} – {match.side_b_name}"[:200]
    if entry := action.performance:
        module = entry.category.module
        return f"{module.name or module.name_hi}: {entry.performer_name}"[:200]
    if category := action.category:
        module = category.module
        return f"{module.name or module.name_hi}: {category.display_name}"[:200]
    return action.module.display_name[:200] if action.module else ""


# ---- Undo ------------------------------------------------------------------------------------


def _current(change: dict[str, Any]) -> tuple[models.Model | None, bool]:
    """The row, locked, and whether it still is as the action left it."""
    model = _MODELS[change["model"]]
    row = model._default_manager.select_for_update().filter(pk=change["pk"]).first()
    same = row is not None and all(
        _plain(row, name) == after for name, (_, after) in change["fields"].items()
    )
    return row, same


def _lock_rows(action: ControlAction) -> None:
    """A tap never works beside a score: what it reads is still true when it writes."""
    for name in ("match", "performance", "category"):
        if row := getattr(action, name):
            lock_row(row)


def _put_back(row: models.Model, change: dict[str, Any], when: datetime) -> None:
    for name, (before, _) in change["fields"].items():
        field = row._meta.get_field(name)
        target = field.target_field if field.is_relation else field
        value = before if before is None or name == "score_payload" else target.to_python(before)
        setattr(row, field.attname, value)
    if isinstance(row, Match):
        row._push_quiet = True  # type: ignore[attr-defined]
    _save(row, change["fields"], when)


def _others_live(change: dict[str, Any], festival: Festival) -> bool:
    """A game stays live while another match of it runs, and the event while a game does."""
    if change["model"] == "ActivityModule":
        return (
            Match.objects.filter(
                category__module_id=change["pk"], status=Match.Status.IN_PROGRESS
            ).exists()
            or PerformanceEntry.objects.filter(
                category__module_id=change["pk"], status=PerformanceEntry.Status.PERFORMING
            ).exists()
        )
    if change["model"] == "Festival":
        return festival.modules.filter(live_status=ActivityModule.LiveStatus.LIVE).exists()
    return False


def _undo(action: ControlAction, actor: MemberProfile, when: datetime) -> None:
    match = action.match
    if match is not None:
        if action.kind in (Kind.RESULT, Kind.NOT_HERE) and match.status in FINISHED:
            _refuse_if_next_started(match)
        if action.kind == Kind.START and action.changes and has_points(match):
            raise ControlError("has_points")
    # The match first and the event last, so that "is another one live" sees the truth.
    order = list(_MODELS)
    changes = sorted(
        action.changes, key=lambda c: order.index(c["model"]) if c["model"] in order else -1
    )
    for change in changes:
        if change["model"] == "Podium":
            category = EventCategory.objects.select_for_update().get(pk=change["pk"])
            before, after = change["fields"]["podium"]
            if category_podium_snapshot(category) != after:
                raise ControlError("changed_since")
            if before["podium_places"]:
                save_quick_podium(
                    category,
                    before["podium_places"],
                    publish=before["winners_published"],
                    actor=actor,
                )
            else:
                clear_quick_podium(category, actor)
            continue
        if change["model"] == "OtherResults":
            other_results.unsettle(change["fields"]["settled"][1])
            continue
        if change["model"] == "NewBreak":
            row = ScheduleBreak.objects.filter(pk=change["pk"]).first()
            if row is not None and row.state != ScheduleBreak.State.ACTIVE:
                raise ControlError("changed_since")
            if row is not None:
                row.delete()
            continue
        row, same = _current(change)
        if not same:
            if change["must"]:
                raise ControlError("changed_since")
            continue
        assert row is not None
        if not _others_live(change, action.festival):
            _put_back(row, change, when)


# ---- The sync queue ----------------------------------------------------------------------------


def _find(model: type[models.Model], pk: Any, *related: str) -> Any:
    try:
        return model._default_manager.select_related(*related).filter(pk=pk).first()
    except (ValueError, TypeError, ValidationError):
        return None


def gives_result(action: ControlAction) -> bool:
    """It says who won. "Not here" gives the match to the other side, unless both are missing."""
    if action.kind == Kind.NOT_HERE:
        return action.match_id is not None and (action.data or {}).get("side") != "BOTH"
    return action.kind in RESULTS


def _job(actor: MemberProfile, action: ControlAction) -> UUID | None:
    """The match or race a tap is about. A race starts with its game, so the tap names the game."""
    if action.kind == Kind.START and action.module_id:
        return (
            RoleAssignment.objects.filter(
                member=actor,
                role=RoleAssignment.Role.MATCH_SCORER,
                scope_item_id__in=EventCategory.objects.filter(
                    module_id=action.module_id, format=EventCategory.Format.DIRECT_PODIUM
                ).values("pk"),
            )
            .values_list("scope_item_id", flat=True)
            .first()
        )
    return action.match_id or action.category_id


class ControlActionSyncHandler:
    entity_type = "ControlAction"

    def get_instance(self, entity_id: UUID) -> ControlAction | None:
        return ControlAction.objects.filter(pk=entity_id).first()

    def _build(self, payload: dict[str, Any]) -> ControlAction:
        """The action as the phone sent it, with everything it points to, or a plain refusal."""
        festival = _find(Festival, payload.get("festival_id"))
        kind = str(payload.get("kind") or "")
        if festival is None or festival.is_casual_bucket or kind not in Kind.values:
            raise ForbiddenSyncError("bad_action")
        data = payload.get("data")
        action = ControlAction(
            festival=festival, kind=kind, data=data if isinstance(data, dict) else {}
        )
        if kind in TIMES:
            return action
        found: list[tuple[Any, ActivityModule]] = []
        for name in TARGETS[Kind(kind)]:
            pk = payload.get(f"{name}_id")
            if not pk:
                continue
            if name == "match":
                row = _find(Match, pk, *MATCH_RELATED, "next_match")
            elif name == "performance":
                row = _find(PerformanceEntry, pk, "category__module", "registration")
            elif name == "category":
                row = _find(EventCategory, pk, "module")
            else:
                row = _find(ActivityModule, pk)
            if row is None:
                raise ForbiddenSyncError("not_found")
            module = (
                row
                if name == "module"
                else row.module
                if name == "category"
                else row.category.module
            )
            found.append((row, module))
            setattr(action, name, row)
        if len(found) != 1 or found[0][1].festival_id != festival.pk:
            raise ForbiddenSyncError("bad_action")
        return action

    def _module(self, action: ControlAction) -> ActivityModule | None:
        row = action.match or action.performance
        if row is not None:
            return row.category.module
        return action.category.module if action.category else action.module

    def _check(self, actor: MemberProfile, action: ControlAction) -> None:
        festival = action.festival
        if can_manage_festival(actor, festival.pk):
            return
        phase = event_admin_phase(actor, festival.pk)
        if action.kind in TIMES:
            if not can_move_times(actor, festival.pk):
                raise ForbiddenSyncError("forbidden")
            return
        if action.kind == Kind.REOPEN and phase not in (LIVE, CORRECT):
            raise ForbiddenSyncError("ask_event_admin")
        module = self._module(action)
        if action.kind == Kind.PUBLISH:
            if phase not in (LIVE, CORRECT):
                raise ForbiddenSyncError("forbidden")
            return
        if module is None:
            raise ForbiddenSyncError("forbidden")
        stage = action.performance is not None and can_keep_stage(actor, module)
        starts = not gives_result(action) and can_start_module(actor, module)
        if not (phase or stage or starts):
            item = _job(actor, action)
            if action.kind not in OF_ONE_MATCH or not scores_item(actor, item):
                # They may still have this match, and only not this right. Nobody else has it then.
                had = not scores_item(actor, item) and scoring_jobs.had(actor, item)
                if had:
                    other_results.keep_tap(action, actor)
                raise ForbiddenSyncError("not_your_match" if had else "forbidden")
        days = event_days(festival)
        now = acting_time()
        if days is None or now < days.live_from:
            raise ForbiddenSyncError("not_yet")
        if now >= days.live_until and not (phase == CORRECT and action.kind in CORRECTIONS):
            raise ForbiddenSyncError("event_over")

    def check_permission(
        self, actor: MemberProfile, instance: ControlAction | None, payload: dict[str, Any]
    ) -> None:
        if instance is None:
            self._check(actor, self._build(payload))
            return
        if instance.made_by_id != actor.pk and not _leads(actor, instance.festival):
            raise ForbiddenSyncError("forbidden")
        if instance.made_by_id == actor.pk and scoring_jobs.just_done(
            actor, instance.match_id or instance.category_id
        ):
            return  # The job ended with this tap. It can still be taken back for a moment.
        if (
            instance.kind in (Kind.RESULT, Kind.NOT_HERE)
            and instance.match_id
            and timezone.now() - instance.created_at > MOMENT
            and not _leads(actor, instance.festival)
        ):
            raise ForbiddenSyncError("ask_event_admin")  # Undo would open the match again.
        self._check(actor, instance)

    def create_instance(
        self,
        entity_id: UUID,
        payload: dict[str, Any],
        field_timestamps: dict[str, str],
        actor: MemberProfile | None = None,
    ) -> ControlAction:
        assert actor is not None
        action = self._build(payload)
        now = timezone.now()
        made_at = parse_datetime(str(payload.get("made_at") or "")) or now
        if timezone.is_naive(made_at):
            made_at = made_at.replace(tzinfo=UTC)
        action.pk, action.made_by = entity_id, actor
        action.made_at = min(max(made_at, now - OLDEST), now)
        action.field_updated_at = dict(field_timestamps)
        action.label = _label(action)
        try:
            with transaction.atomic():
                # One tap after the other: two phones never work on the same match at once.
                # `no_key`: a score that adds a line to this event does not wait for the event.
                Festival.objects.select_for_update(no_key=True).get(pk=action.festival_id)
                _lock_rows(action)
                fresh = self._build(payload)
                for name in ("match", "performance", "category", "module"):
                    setattr(action, name, getattr(fresh, name))
                run = _Run(action, actor)
                if action.match:
                    run.watch.add(action.match, *MATCH_FIELDS, must=True)
                if action.performance:
                    run.watch.add(action.performance, "status", must=True)
                before = match_steps.look(action.match) if action.match else {}
                _DO[action.kind](run)
                action.changes = run.watch.changes()
                _count(action, actor, before)
                action.save(force_insert=True)
                record(
                    actor,
                    f"control.{action.kind.lower()}",
                    "control",
                    action.pk,
                    action.label,
                    {k: v for k, v in action.data.items() if k != "places"},
                )
        except ControlError as exc:
            code = exc.code
            if code in ("already_done", "newer_result"):
                action.match = _find(Match, payload.get("match_id"), *MATCH_RELATED)
                if other_results.keep_tap(action, actor):
                    code = "other_result"
            raise InvalidSyncPayloadError(code) from exc
        except ValidationError as exc:
            raise InvalidSyncPayloadError(exc.messages[0]) from exc
        forget(action.festival_id)
        return action

    def apply_command(
        self,
        actor: MemberProfile,
        instance: ControlAction,
        mutation_id: UUID,
        base_version: int,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """The only change of an action is to undo it."""
        from sync_engine.models import SyncMutationLog

        answer = {
            "mutation_id": str(mutation_id),
            "status": "APPLIED",
            "entity_id": str(instance.pk),
            "server_version": instance.version,
            "conflict_id": None,
            "detail": "",
        }
        try:
            if payload.get("undone") is not True:
                raise ControlError("bad_action")
            with transaction.atomic():
                Festival.objects.select_for_update(no_key=True).get(pk=instance.festival_id)
                _lock_rows(instance)
                action = ControlAction.objects.select_for_update().get(pk=instance.pk)
                if action.undone_at is None:
                    now = timezone.now()
                    _undo(action, actor, now)
                    _count_undone(action)
                    if action.match and any(c["model"] == "Match" for c in action.changes):
                        match_steps.add(
                            action.match, match_steps.Kind.UNDO, actor, now, action.kind
                        )
                    action.undone_at, action.undone_by = now, actor
                    action.version += 1
                    action.save(update_fields=["undone_at", "undone_by", "version", "updated_at"])
                    record(actor, "control.undo", "control", action.pk, action.label)
                SyncMutationLog.objects.create(
                    mutation_id=mutation_id,
                    actor_member=actor,
                    entity_type=self.entity_type,
                    entity_id=action.pk,
                )
                answer["server_version"] = action.version
        except ControlError as exc:
            return {
                **answer,
                "status": "REJECTED_INVALID",
                "detail": exc.code,
                "error_code": exc.code,
            }
        forget(instance.festival_id)
        return answer
