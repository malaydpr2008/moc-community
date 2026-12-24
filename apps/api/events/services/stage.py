"""Spec 062: a stage programme. Its scorer marks from the uploaded list who is on stage and who is
done, in any order, and ends the programme. Nothing is judged, and there is no "next" (ADR 0024)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Max, Q, QuerySet
from django.utils import timezone

from accounts.models import MemberProfile
from accounts.role_time import acting_time
from core.history import record
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    PerformanceEntry,
    ScheduleBlock,
)
from events.permissions import (
    can_manage_festival,
    can_score_module,
    event_admin_phase,
    scores_item,
)
from events.services import volunteer_work
from events.services.caps import ACTIVE_STATUSES
from events.services.control_board import forget
from events.services.event_days import event_days
from events.services.live_guard import set_module_live_status
from events.services.schedule import mark_linked_blocks_completed

Status = PerformanceEntry.Status
Live = ActivityModule.LiveStatus
ACTIONS = ("START", "LIVE", "DONE", "BACK", "OVER", "REOPEN")
ABOUT_ONE = ("LIVE", "DONE", "BACK")


class StageError(Exception):
    def __init__(self, code: str, http_status: int = 409) -> None:
        super().__init__(code)
        self.code, self.http_status = code, http_status


def find(festival: Festival, category_id: UUID, *, lock: bool = False) -> EventCategory:
    rows = EventCategory.objects.select_related("module__festival")
    if lock:
        rows = rows.select_for_update(of=("self",))
    found = rows.filter(pk=category_id, module__festival=festival).first()
    if found is None or not found.is_stage:
        raise StageError("not_found", 404)
    return found


# ---- Who may ----------------------------------------------------------------------------------


def _refusal(member: MemberProfile, programme: EventCategory, action: str) -> str:
    """Empty when they may. An event admin on the event days, or whose job it is (ADR 0024)."""
    from events.services import scoring_jobs

    festival = programme.module.festival
    if can_manage_festival(member, festival.pk):
        return ""
    mine = scores_item(member, programme.pk) or (
        action == "REOPEN" and scoring_jobs.just_done(member, programme.pk)
    )
    if not mine and not event_admin_phase(member, festival.pk):
        return "not_your_match" if scoring_jobs.had(member, programme.pk) else "forbidden"
    days, now = event_days(festival), acting_time()
    if days is None or now < days.live_from:
        return "not_yet"
    return "event_over" if now >= days.live_until else ""


def may_see(member: MemberProfile | None, programme: EventCategory) -> bool:
    from events.services import scoring_jobs

    return member is not None and (
        can_score_module(member, programme.module)
        or bool(event_admin_phase(member, programme.module.festival_id))
        or scoring_jobs.had(member, programme.pk)
    )


# ---- The list -----------------------------------------------------------------------------------


def _entries(programme: EventCategory) -> QuerySet[EventRegistration]:
    """Who is entered now, and whoever has been on stage already, even if they left since."""
    been = PerformanceEntry.objects.filter(
        category=programme, status__in=(Status.PERFORMING, Status.COMPLETED)
    )
    return (
        EventRegistration.objects.filter(category=programme)
        .filter(Q(status__in=ACTIVE_STATUSES) | Q(pk__in=been.values("registration_id")))
        .select_related("member", "team")
        .order_by("created_at", "pk")
    )


def page(programme: EventCategory, member: MemberProfile) -> dict[str, Any]:
    """Names only. No phone, no age, nothing that the public list does not show."""
    been = {p.registration_id: p for p in programme.performances.all()}
    rows = []
    for entry in _entries(programme):
        row = been.get(entry.pk)
        state = "WAITING"
        if row is not None and row.status == Status.PERFORMING:
            state = "LIVE"
        elif row is not None and row.status == Status.COMPLETED:
            state = "DONE"
        person = entry.member
        rows.append(
            {
                "id": entry.pk,
                "name": entry.display_name,
                "name_hi": (person.full_name_hi if person else entry.team and entry.team.name_hi)
                or "",
                "village_unit": person.village_unit if person else "",
                "village_unit_hi": (person.village_unit_hi if person else "") or "",
                "title": (row and row.title_or_topic) or entry.performance_title or "",
                "state": state,
            }
        )
    module = programme.module
    return {
        "id": programme.pk,
        "game": module.name,
        "game_hi": module.name_hi or "",
        "name": programme.name,
        "name_hi": programme.name_hi or "",
        "started_at": programme.stage_started_at,
        "over_at": programme.stage_over_at,
        "refused": _refusal(member, programme, "REOPEN" if programme.stage_over_at else "LIVE"),
        "entries": rows,
    }


# ---- Taps ---------------------------------------------------------------------------------------


@transaction.atomic
def act(
    festival: Festival,
    category_id: UUID,
    member: MemberProfile,
    action: str,
    entry_id: UUID | None = None,
) -> EventCategory:
    """Every tap says how it should be, not what to change. So the same tap twice does no harm."""
    programme = find(festival, category_id, lock=True)
    if code := _refusal(member, programme, action):
        raise StageError(code, 403)
    now = timezone.now()
    if action == "REOPEN":
        _reopen(programme, member)
    elif action == "OVER":
        _end(programme, member, now)
    else:
        if programme.stage_over_at is not None:
            raise StageError("programme_over")
        if action in ABOUT_ONE:
            entry = _entries(programme).filter(pk=entry_id).first()
            if entry is None:
                raise StageError("entry_gone", 404)
            if action == "LIVE":
                _begin(programme, member, now)
            _mark(programme, entry, action, member, now)
        else:
            _begin(programme, member, now)
    transaction.on_commit(lambda: forget(festival.pk))
    return programme


def _save(programme: EventCategory, *fields: str) -> None:
    programme.version += 1
    programme.save(update_fields=[*fields, "version", "updated_at"])


def _note(programme: EventCategory, member: MemberProfile, what: str, **more: Any) -> None:
    record(member, f"stage.{what}", "category", programme.pk, programme.display_name, more)


def _blocks(programme: EventCategory) -> QuerySet[ScheduleBlock]:
    """The line of the programme as a whole, not of one entry."""
    return ScheduleBlock.objects.filter(
        category=programme, match__isnull=True, performance__isnull=True
    )


def _set_block(block: ScheduleBlock, state: str, **times: datetime | None) -> None:
    block.state = state
    for name, value in times.items():
        setattr(block, name, value)
    block.version += 1
    block.save(update_fields=["state", *times, "version", "updated_at"])


def _begin(programme: EventCategory, member: MemberProfile, now: datetime) -> None:
    if programme.module.live_status != Live.LIVE:
        set_module_live_status(programme.module, Live.LIVE, actor=member)
    if programme.stage_started_at is not None:
        return
    programme.stage_started_at = now
    _save(programme, "stage_started_at")
    for block in _blocks(programme).filter(state=ScheduleBlock.State.QUEUED):
        _set_block(block, ScheduleBlock.State.IN_PROGRESS, actual_started_at=now)
    _note(programme, member, "start")


def _mark(
    programme: EventCategory,
    entry: EventRegistration,
    action: str,
    member: MemberProfile,
    now: datetime,
) -> None:
    """One is on stage at most: whoever was there before is done with it."""
    wanted = {"LIVE": Status.PERFORMING, "DONE": Status.COMPLETED, "BACK": Status.SCHEDULED}[action]
    rows = PerformanceEntry.objects.filter(category=programme)
    row = rows.filter(registration=entry).first()
    if row is None:
        last = rows.aggregate(last=Max("order_number"))["last"] or 0
        row = PerformanceEntry.objects.create(
            category=programme,
            registration=entry,
            title_or_topic=entry.performance_title or "",
            order_number=last + 1,
        )
    if action == "LIVE":
        for other in rows.filter(status=Status.PERFORMING).exclude(pk=row.pk):
            _set(other, Status.COMPLETED, now)
    if row.status == wanted:
        return
    _set(row, wanted, now)
    if action == "BACK":
        volunteer_work.undone("performance", row.pk, (volunteer_work.Work.PERFORMANCE,))
    else:
        volunteer_work.performance_done(member, row)
    _note(programme, member, action.lower(), entry=row.performer_name)


def _set(row: PerformanceEntry, status: str, now: datetime) -> None:
    row.status = status
    row.version += 1
    row.save(update_fields=["status", "version", "updated_at"])
    # Schedules made before spec 062 have a line for each entry.
    if status == Status.COMPLETED:
        mark_linked_blocks_completed(performance_id=row.pk, ended_at=now)
        return
    state = ScheduleBlock.State
    for block in ScheduleBlock.objects.filter(performance=row).exclude(state=state.SKIPPED):
        live = status == Status.PERFORMING
        _set_block(
            block,
            state.IN_PROGRESS if live else state.QUEUED,
            actual_started_at=now if live else None,
            actual_ended_at=None,
        )


def _end(programme: EventCategory, member: MemberProfile, now: datetime) -> None:
    if programme.stage_over_at is not None:
        return
    for row in programme.performances.filter(status=Status.PERFORMING):
        _set(row, Status.COMPLETED, now)
    # Whoever was not on stage is not named as absent anywhere. "Open again" brings them back.
    programme.stage_started_at = programme.stage_started_at or now
    programme.stage_over_at = now
    _save(programme, "stage_started_at", "stage_over_at")  # Ends the job of its scorer.
    for block in _blocks(programme).exclude(
        state__in=(ScheduleBlock.State.COMPLETED, ScheduleBlock.State.SKIPPED)
    ):
        _set_block(block, ScheduleBlock.State.COMPLETED, actual_ended_at=now)
    _note(programme, member, "over")
    module = programme.module
    if module.live_status == Live.LIVE and not _still_to_come(module):
        set_module_live_status(module, Live.COMPLETED, actor=member)


def _still_to_come(module: ActivityModule) -> bool:
    """Another programme of this game that has people and is not over."""
    entered = EventRegistration.objects.filter(status__in=ACTIVE_STATUSES)
    return module.categories.filter(
        stage_over_at__isnull=True, pk__in=entered.values("category_id")
    ).exists()


def _reopen(programme: EventCategory, member: MemberProfile) -> None:
    if programme.stage_over_at is None:
        return
    programme.stage_over_at = None
    _save(programme, "stage_over_at")  # The scorer gets the job back.
    for block in _blocks(programme).filter(state=ScheduleBlock.State.COMPLETED):
        _set_block(block, ScheduleBlock.State.IN_PROGRESS, actual_ended_at=None)
    if programme.module.live_status != Live.LIVE:
        set_module_live_status(programme.module, Live.LIVE, actor=member)
    _note(programme, member, "reopen")
