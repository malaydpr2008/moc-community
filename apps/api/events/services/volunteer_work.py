"""Spec 055 story 4: a short record of what volunteers did, only for the site admins.

The lines live in `accounts.VolunteerWork` and point at nothing but the person, so no deletion of a
match, a game or an event takes them away (ADR 0019). Nothing here may stop the work itself.
"""

from __future__ import annotations

from collections import defaultdict
from io import BytesIO
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Exists, OuterRef, QuerySet
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font

from accounts.models import MemberProfile, RoleAssignment, VolunteerWork
from accounts.services.roles import member_is_global_admin
from events.models import (
    ActivityModule,
    EventCategory,
    Festival,
    Match,
    NewsPost,
    PerformanceEntry,
    VolunteerRequest,
)

Work = VolunteerWork.Work
POINTS = {
    Work.STARTED: 1,
    Work.RESULT: 2,
    Work.LIVE: 5,
    Work.PERFORMANCE: 1,
    Work.NEWS: 3,
    Work.TAKEN_OVER: 0,
    Work.GAVE_BACK: 0,
}
Role = RoleAssignment.Role
LASTING = (Role.JOURNALIST, Role.TRUSTED_WRITER)
RESULTS = (Work.RESULT, Work.LIVE)
FINISHED = (Match.Status.COMPLETED, Match.Status.WALKOVER)
LINES = 60


def _counts(member: MemberProfile, festival: Festival) -> bool:
    """Volunteers of a real event. Site admins and the practice event are left out (FR-013)."""
    if festival.is_practice or festival.is_casual_bucket or member_is_global_admin(member):
        return False
    row = VolunteerRequest.objects.filter(festival=festival, member=member).first()
    if row and row.approved_tasks and row.status != VolunteerRequest.Status.DECLINED:
        return True
    # Controls that hold for every event need no new request.
    return RoleAssignment.objects.filter(
        member=member, role__in=LASTING, scope_festival_id__isnull=True
    ).exists()


def _note(
    member: MemberProfile,
    festival: Festival,
    work: str,
    key: str,
    what: str,
    module: ActivityModule | None = None,
) -> None:
    if not _counts(member, festival):
        return
    VolunteerWork.objects.update_or_create(
        member=member,
        work=work,
        key=key,
        defaults={
            "event_id": festival.pk,
            "event_name": festival.title,
            "event_name_hi": festival.title_hi,
            "game_name": module.name if module else "",
            "game_name_hi": module.name_hi if module else "",
            "what": what[:200],
            "points": POINTS[Work(work)],
            "undone": False,
            "done_at": timezone.now(),
        },
    )


def _where(match: Match) -> str:
    """Group, round and court. The record holds no names of players (FR-014)."""
    return ", ".join(x for x in (match.category.name, match.round_label, match.court_or_table) if x)


def match_changed(member: MemberProfile, match: Match, before: str) -> None:
    """Whoever started it or confirmed its result. Later corrections by others change nothing."""
    module = match.category.module
    key = f"match:{match.pk}"
    if match.status == before:
        return
    if match.status == Match.Status.IN_PROGRESS and before == Match.Status.SCHEDULED:
        _note(member, module.festival, Work.STARTED, key, _where(match), module)
    elif match.status in FINISHED and before not in FINISHED:
        payload = match.score_payload or {}
        live = payload.get("innings") or payload.get("rally_setup") is not None
        work = Work.LIVE if live and match.status == Match.Status.COMPLETED else Work.RESULT
        _note(member, module.festival, work, key, _where(match), module)


@receiver(post_save, sender=Match)
def _result_undone(sender: type[Match], instance: Match, created: bool, **_kwargs: Any) -> None:
    if getattr(instance, "_keeps_points", False):
        return  # Spec 063: played again because of a mistake. Their work still counts.
    if not created and instance.status not in FINISHED:
        _undo(f"match:{instance.pk}", RESULTS)


def race_done(member: MemberProfile, race: EventCategory) -> None:
    _note(member, race.module.festival, Work.RESULT, f"race:{race.pk}", race.name, race.module)


def performance_done(member: MemberProfile, entry: PerformanceEntry) -> None:
    module = entry.category.module
    _note(
        member,
        module.festival,
        Work.PERFORMANCE,
        f"performance:{entry.pk}",
        f"{entry.category.name}, {entry.order_number}",
        module,
    )


def news_decided(post: NewsPost) -> None:
    if post.author is None:
        return
    if post.state == NewsPost.State.POSTED:
        _note(post.author, post.festival, Work.NEWS, f"news:{post.pk}", "")
    elif post.state == NewsPost.State.HIDDEN:
        _undo(f"news:{post.pk}", (Work.NEWS,))


def job_left(member: MemberProfile, item: Match | EventCategory, *, own: bool) -> None:
    """An admin took over, or the person could not do it. It costs no points."""
    is_match = isinstance(item, Match)
    module = item.category.module if is_match else item.module
    _note(
        member,
        module.festival,
        Work.GAVE_BACK if own else Work.TAKEN_OVER,
        f"{'match' if is_match else 'race'}:{item.pk}",
        _where(item) if is_match else item.name,
        module,
    )


def _undo(key: str, works: tuple[str, ...]) -> None:
    VolunteerWork.objects.filter(key=key, work__in=works, undone=False).update(undone=True)


def undone(kind: str, pk: UUID, works: tuple[str, ...]) -> None:
    _undo(f"{kind}:{pk}", works)


@transaction.atomic
def move(old: MemberProfile, new: MemberProfile) -> None:
    """Two cards of one person are joined: so are their lines."""
    same = VolunteerWork.objects.filter(member=new, work=OuterRef("work"), key=OuterRef("key"))
    rows = VolunteerWork.objects.filter(member=old).annotate(double=Exists(same))
    doubles = list(rows.filter(double=True).values_list("pk", flat=True))
    VolunteerWork.objects.filter(pk__in=doubles).delete()
    VolunteerWork.objects.filter(member=old).update(member=new)


# ---- For the owner -----------------------------------------------------------------------------


def _rows() -> QuerySet[VolunteerWork]:
    return VolunteerWork.objects.select_related("member").order_by("-done_at")


def people() -> list[dict[str, Any]]:
    """One line for each person, most points first, with what they did."""
    found: dict[UUID, list[VolunteerWork]] = defaultdict(list)
    for row in _rows():
        found[row.member_id].append(row)
    out = []
    for rows in found.values():
        member = rows[0].member
        good = [r for r in rows if not r.undone]
        number = lambda *works, good=good: sum(1 for r in good if r.work in works)  # noqa: E731
        out.append(
            {
                "id": member.pk,
                "name": member.full_name,
                "name_hi": member.full_name_hi or "",
                "village_unit": member.village_unit,
                "village_unit_hi": member.village_unit_hi or "",
                "points": sum(r.points for r in good),
                "scored": number(*RESULTS),
                "live": number(Work.LIVE),
                "started": number(Work.STARTED),
                "performances": number(Work.PERFORMANCE),
                "news": number(Work.NEWS),
                "taken_over": number(Work.TAKEN_OVER),
                "last_at": rows[0].done_at,
                "lines": rows[:LINES],
            }
        )
    out.sort(key=lambda p: (-p["points"], p["name"].casefold()))
    return out


def sheet() -> bytes:
    """All lines, to keep outside of the site."""
    from events.services.excel_io import _append_safe_row

    book = Workbook()
    page = book.active
    page.title = "Volunteer record"
    page.append(
        ["Name", "Village", "Event", "Game", "Work", "What", "Points", "Taken back", "When"]
    )
    for cell in page[1]:
        cell.font = Font(bold=True)
    for row in _rows().iterator():
        _append_safe_row(
            page,
            [
                row.member.full_name,
                row.member.village_unit,
                row.event_name or row.event_name_hi,
                row.game_name or row.game_name_hi,
                Work(row.work).label,
                row.what,
                0 if row.undone else row.points,
                "yes" if row.undone else "",
                timezone.localtime(row.done_at).strftime("%Y-%m-%d %H:%M"),
            ],
        )
    for column, width in zip("ABCDEFGHI", (26, 18, 24, 20, 26, 40, 8, 11, 17), strict=True):
        page.column_dimensions[column].width = width
    out = BytesIO()
    book.save(out)
    return out.getvalue()
