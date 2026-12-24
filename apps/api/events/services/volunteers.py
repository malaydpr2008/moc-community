"""Spec 051, stories 1 and 2: members offer to help, organizers say yes or no.

An approved request gives no rights. Rights begin with a task (event_admins.give_task, ADR 0016).
"""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Iterable
from typing import Any
from uuid import UUID

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from core.history import diff, record
from core.whatsapp import LinkError, group_link
from events.models import (
    EventRegistration,
    Festival,
    PushSubscription,
    TeamMember,
    VolunteerRequest,
)
from events.permissions import is_global_admin
from events.services import push, scoring_jobs
from events.services.caps import ACTIVE_STATUSES
from events.services.current import phase_of, today
from events.services.eligibility import effective_age
from events.services.event_days import day_count, known_half_days

Task = VolunteerRequest.Task
Status = VolunteerRequest.Status
Area = RoleAssignment.Area
TELL_EVERY = 15 * 60
RENEW_EVERY = 30  # An alert about a request that is gone is put right at most this often.
UNDO_SECONDS = 10

TASK_WORDS = {
    "en": {
        Task.SCORER: "scorer",
        Task.MEDIA: "photos and news",
        Task.PLACE: "keep matches up to date",
        Task.STAGE: "keep the stage list up to date",
        Task.HELP: "help people with the website",
    },
    "hi": {
        Task.SCORER: "स्कोरर",
        Task.MEDIA: "फ़ोटो और समाचार",
        Task.PLACE: "मैच की ताज़ा जानकारी",
        Task.STAGE: "मंच की सूची",
        Task.HELP: "वेबसाइट में लोगों की मदद",
    },
}
TEXTS = {
    "en": {
        "one": "{name} wants to help",
        "score": "{name} wants to score",
        "many": "{count} people want to help",
        "many_body": "Tap to approve them.",
        "left": "Nobody waits to score any more",
        "left_body": "The request was changed or taken back.",
        "yes": "Thank you, you are in the team",
        "yes_body": "You were approved for: {tasks}. The organizer tells you where and when.",
        "gone": "{name} cannot help any more",
        "gone_group": "Please take them out of the WhatsApp group too.",
        "group": "The volunteers’ WhatsApp group is open",
        "group_body": "Tap to join. The organizer lets you in.",
    },
    "hi": {
        "one": "{name} सेवा देना चाहते हैं",
        "score": "{name} स्कोर रखना चाहते हैं",
        "many": "{count} लोग सेवा देना चाहते हैं",
        "many_body": "मंज़ूरी देने के लिए दबाएँ।",
        "left": "अब स्कोर रखने के लिए कोई इंतज़ार में नहीं है",
        "left_body": "अनुरोध बदला गया या वापस लिया गया।",
        "yes": "धन्यवाद, आप टीम में हैं",
        "yes_body": "आपको यह काम मिला है: {tasks}। कहाँ और कब, यह आयोजक बताएँगे।",
        "gone": "{name} अब सेवा नहीं दे पाएँगे",
        "gone_group": "कृपया उन्हें WhatsApp ग्रुप से भी हटा दें।",
        "group": "सेवा टीम का WhatsApp ग्रुप खुल गया है",
        "group_body": "जुड़ने के लिए दबाएँ। आयोजक आपको ग्रुप में लेंगे।",
    },
}


class VolunteerError(Exception):
    def __init__(self, code: str, http_status: int = 400) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status


def offered(festival: Festival) -> list[str]:
    """The tasks people can choose. Empty when the event is over or needs nobody."""
    if phase_of(festival) == "after" or festival.status in (
        Festival.Status.COMPLETED,
        Festival.Status.ARCHIVED,
    ):
        return []
    off = set(festival.volunteer_tasks_off or [])
    return [t for t in Task.values if t not in off]


def _event(festival: Festival) -> dict[str, Any]:
    return {
        "title": festival.title,
        "title_hi": festival.title_hi,
        "start_date": festival.start_date,
        "days": day_count(festival),
    }


def _half_days(festival: Festival, wanted: Iterable[str]) -> list[str]:
    known = known_half_days(festival)
    if set(wanted) - set(known):
        raise VolunteerError("bad_half_day")
    return [h for h in known if h in set(wanted)]


def _games_of(festival: Festival, member_ids: Iterable[UUID]) -> dict[UUID, list[dict[str, str]]]:
    """The games each person plays in, so that nobody is asked to help during their match."""
    ids = list(member_ids)
    active = Q(status__in=ACTIVE_STATUSES, category__module__festival=festival)
    names = ("category__module__name", "category__module__name_hi")
    rows = list(
        EventRegistration.objects.filter(active, member_id__in=ids).values_list("member_id", *names)
    )
    teams = TeamMember.objects.filter(
        member_id__in=ids,
        team__registrations__status__in=ACTIVE_STATUSES,
        team__category__module__festival=festival,
    )
    rows += teams.values_list(
        "member_id", "team__category__module__name", "team__category__module__name_hi"
    )
    out: dict[UUID, list[dict[str, str]]] = defaultdict(list)
    for member_id, name, name_hi in sorted(set(rows), key=lambda r: (str(r[0]), r[1])):
        out[member_id].append({"name": name, "name_hi": name_hi})
    return out


def _in_team(row: VolunteerRequest | None) -> bool:
    """Approved for something. A new task that waits does not take the earlier yes away."""
    return row is not None and row.status != Status.DECLINED and bool(row.approved_tasks)


def _young(festival: Festival, member: MemberProfile) -> tuple[bool, bool]:
    """(under 18 on the first day, whether the age is known at all)."""
    age = effective_age(member, festival.start_date or today())
    if age is not None:
        return age < 18, True
    bands = MemberProfile.AgeGroup
    young = member.age_group in (bands.UNDER_12, bands.UNDER_16)
    return young, young


def mine(festival: Festival, member: MemberProfile | None) -> dict[str, Any]:
    """What the Volunteer page shows to this person. The group link is only for the team."""
    row = (
        VolunteerRequest.objects.filter(festival=festival, member=member).first()
        if member
        else None
    )
    in_team = member is not None and _in_team(row)
    young = in_team and _young(festival, member)[0]
    return {
        "group_link": festival.volunteer_group_link if in_team and not young else "",
        "ask_parents": young,
        **_event(festival),
        "offered": offered(festival),
        "status": row.status if row else "",
        "tasks": row.tasks if row else [],
        "approved_tasks": row.approved_tasks if row else [],
        "half_days": row.half_days if row else [],
        "plays": _games_of(festival, [member.pk])[member.pk] if member else [],
    }


@transaction.atomic
def offer(
    festival: Festival,
    member: MemberProfile,
    tasks: Iterable[str],
    half_days: Iterable[str],
    *,
    invited: bool = False,
) -> None:
    """Set the tasks a person offers. No tasks: the offer is taken back."""
    from events.services import volunteer_controls
    from events.services.event_admins import drop_tasks

    # One person, two taps: the second waits for the first.
    MemberProfile.objects.select_for_update().get(pk=member.pk)
    # An admin may approve this person at the same moment.
    row = (
        VolunteerRequest.objects.select_for_update()
        .filter(festival=festival, member=member)
        .first()
    )
    if row is not None and row.status == Status.DECLINED:
        raise VolunteerError("already_answered", 409)
    old = row.tasks if row else []
    wanted = set(tasks)
    if not invited and wanted - set(old) - set(offered(festival)):
        raise VolunteerError("task_closed", 409)
    days = _half_days(festival, half_days)
    chosen = [t for t in Task.values if t in wanted]
    if not chosen:
        if row is not None:
            # A new task that still waits does not hide that they are in the team.
            in_team = row.status == Status.APPROVED or _in_team(row)
            row.delete()
            if in_team:
                drop_tasks(festival, member.pk)
                _tell_gone(festival, member)
            else:
                scoring_jobs.drop_all(festival, member.pk)
        return
    now = timezone.now()
    new = set(chosen) - set(old)
    if row is None:
        row = VolunteerRequest(festival=festival, member=member, asked_at=now)
    row.tasks, row.half_days = chosen, days
    row.approved_tasks = [t for t in row.approved_tasks if t in chosen]
    if new:
        row.status, row.asked_at, row.before = Status.WAITING, now, {}
    elif row.status == Status.WAITING and set(chosen) == set(row.approved_tasks):
        row.status = Status.APPROVED
    row.save()
    if Task.SCORER in old and Task.SCORER not in chosen:
        scoring_jobs.drop_all(festival, member.pk)
    volunteer_controls.drop(festival, member.pk, set(old) - set(chosen))
    if new:
        push.something_new("volunteers", festival)
        tell_organizers(festival)


def offer_scoring(festival: Festival, member: MemberProfile) -> bool:
    """Somebody scanned the code of a match: scoring joins what they offer already. The code comes
    from an admin, so it also counts when the event looks for no more people on its page. True when
    the offer is new: then the admins hear of it already."""
    row = VolunteerRequest.objects.filter(festival=festival, member=member).first()
    if row is not None and row.status != Status.DECLINED and Task.SCORER in row.tasks:
        return False
    offer(
        festival,
        member,
        [*(row.tasks if row else []), Task.SCORER],
        row.half_days if row else [],
        invited=True,
    )
    return True


def listed(festival: Festival, viewer: MemberProfile, *, manages: bool) -> dict[str, Any]:
    """Who waits, who is in the team, who was told no. Only Organizers (`manages`) see and change
    the settings of the page: the group link and the tasks nobody is needed for."""
    from events.services import volunteer_controls
    from events.services.event_admins import tasks

    rows = list(
        VolunteerRequest.objects.filter(
            festival=festival, member__deleted_at__isnull=True
        ).select_related("member")
    )
    games = _games_of(festival, [r.member_id for r in rows])
    modules = list(festival.modules.order_by("display_order", "name"))
    names = {m.pk: (m.name, m.name_hi) for m in modules}
    given: dict[UUID, list[dict[str, Any]]] = defaultdict(list)
    for task in tasks(festival).order_by("starts_at", "created_at"):
        place, place_hi = names.get(task.scope_module_id, ("", ""))
        given[task.member_id].append(
            {
                "id": task.pk,
                "role": task.role,
                "place": place,
                "place_hi": place_hi,
                "half_day": task.half_day,
            }
        )
    controls = volunteer_controls.of_people(festival, [r.member_id for r in rows])
    people = [
        {
            **_person(festival, r, games[r.member_id]),
            "given": given[r.member_id],
            "controls": controls.get(r.member_id, []),
            "is_me": r.member_id == viewer.pk,
        }
        for r in rows
    ]
    return {
        **_event(festival),
        "people": people,
        "waiting": sum(1 for r in rows if r.status == Status.WAITING),
        "tasks_off": [t for t in Task.values if t in (festival.volunteer_tasks_off or [])],
        "group_link": festival.volunteer_group_link if manages else "",
        "manages": manages,
        "is_owner": is_global_admin(viewer),
        "lasting": is_global_admin(viewer) and not festival.is_practice,
        "games": [{"id": m.pk, "name": m.name, "name_hi": m.name_hi} for m in modules],
    }


def _person(
    festival: Festival, row: VolunteerRequest, plays: list[dict[str, str]]
) -> dict[str, Any]:
    member = row.member
    young, age_known = _young(festival, member)
    return {
        "id": row.pk,
        "name": member.full_name,
        "name_hi": member.full_name_hi,
        "village_unit": member.village_unit,
        "village_unit_hi": member.village_unit_hi,
        "tasks": row.tasks,
        "approved_tasks": row.approved_tasks,
        "half_days": row.half_days,
        "status": row.status,
        "plays": plays,
        "under_18": young,
        "age_known": age_known,
    }


@transaction.atomic
def decide(festival: Festival, ids: Iterable[UUID], decision: str, actor: MemberProfile) -> int:
    """Approve or decline requests, or undo the last decision. Returns how many changed."""
    from events.services.event_admins import drop_tasks

    rows = VolunteerRequest.objects.select_for_update(of=("self",)).select_related("member")
    changed: list[VolunteerRequest] = []
    for row in rows.filter(festival=festival, pk__in=list(ids)):
        if decision == "UNDO":
            if not row.before:
                continue
            row.status = row.before["status"]
            # The person may have changed their tasks since.
            row.approved_tasks = [t for t in row.before["approved_tasks"] if t in row.tasks]
            row.before = {}
        elif decision == "APPROVE" and row.status != Status.APPROVED:
            row.before = {"status": row.status, "approved_tasks": row.approved_tasks}
            row.status, row.approved_tasks = Status.APPROVED, row.tasks
        elif decision == "DECLINE" and row.status != Status.DECLINED:
            row.before = {"status": row.status, "approved_tasks": row.approved_tasks}
            # No to an added task leaves the earlier yes as it was.
            keep = row.status == Status.WAITING and bool(row.approved_tasks)
            row.status = Status.APPROVED if keep else Status.DECLINED
            row.approved_tasks = row.approved_tasks if keep else []
        else:
            continue
        row.decided_by, row.decided_at = actor, timezone.now()
        row.save()
        changed.append(row)
        record(
            actor,
            f"volunteer.{decision.lower()}",
            "volunteer",
            row.pk,
            row.member.full_name,
            {"tasks": row.tasks},
        )
        if row.status != Status.APPROVED:
            drop_tasks(festival, row.member_id)
        if decision == "APPROVE":
            _tell_approved(festival, row)
    return len(changed)


def set_tasks_off(festival: Festival, off: Iterable[str], actor: MemberProfile) -> None:
    before = list(festival.volunteer_tasks_off or [])
    festival.volunteer_tasks_off = [t for t in Task.values if t in set(off)]
    if festival.volunteer_tasks_off == before:
        return
    festival.save(update_fields=["volunteer_tasks_off", "updated_at"])
    record(
        actor,
        "volunteer.tasks",
        "festival",
        festival.pk,
        festival.title or festival.title_hi,
        {"tasks_off": [before, festival.volunteer_tasks_off]},
    )


def set_group_link(festival: Festival, raw: str, actor: MemberProfile) -> None:
    """Save or remove the link of the volunteers' group. The first link tells the team once."""
    try:
        link = group_link(raw)
    except LinkError as exc:
        raise VolunteerError(exc.code) from exc
    before = festival.volunteer_group_link
    if link == before:
        return
    festival.volunteer_group_link = link
    festival.save(update_fields=["volunteer_group_link", "updated_at"])
    record(
        actor,
        "volunteer.group",
        "festival",
        festival.pk,
        festival.title or festival.title_hi,
        diff({"volunteer_group_link": before}, {"volunteer_group_link": link}),
    )
    if link and not before:
        _tell_group(festival)


# ---- Alerts --------------------------------------------------------------------------------


def _page(festival: Festival, language: str, staff: bool) -> str:
    prefix = "/hi" if language == "hi" else ""
    if staff:
        return f"{prefix}/work/events/{festival.slug}/volunteers"
    return f"{prefix}/events/{festival.slug}/volunteer"


def _words(tasks: Iterable[str], language: str) -> str:
    return ", ".join(TASK_WORDS[language][Task(t)] for t in tasks)


def tell_organizers(festival: Festival) -> None:
    """One alert for all new requests, at most every 15 minutes. The live page calls it too, so
    that requests which came right after an alert are not forgotten."""
    if push.time_to_tell("volunteers", festival, TELL_EVERY):
        _tell_waiting(festival)


def _shown(festival: Festival) -> str:
    return f"moc_community:volunteers-shown:{festival.pk}"


def request_left(festival: Festival, member_id: UUID, items: Iterable[UUID]) -> bool:
    """Somebody changed or took back a request to score. If the alert on the admins' phones names
    it, the alert is replaced by what is true now. True when that happens."""
    named = cache.get(_shown(festival)) or []
    if not push.enabled() or not any(f"{member_id}:{item}" in named for item in items):
        return False
    if not cache.add(f"moc_community:volunteers-renewed:{festival.pk}", 1, RENEW_EVERY):
        return False
    cache.add(f"moc_community:volunteers-told:{festival.pk}", 1, TELL_EVERY)
    _tell_waiting(festival, renew=True)
    return True


def _tell_waiting(festival: Festival, *, renew: bool = False) -> None:
    def job() -> None:
        waiting = list(
            VolunteerRequest.objects.filter(
                festival=festival, status=Status.WAITING
            ).select_related("member")
        )
        # Also who is in the team already and asks for the next match (ADR 0021).
        wanted = scoring_jobs.wanted_now(festival)
        chose = {member.pk for member, _, _ in wanted}
        people = chose | {r.member_id for r in waiting}
        cache.set(_shown(festival), [f"{p.pk}:{item}" for p, item, _ in wanted], 6 * 3600)
        if not people:
            # Nobody was told of anything, so the next request need not wait 15 minutes.
            cache.delete(f"moc_community:volunteers-told:{festival.pk}")
            if not renew:
                return

        def build(language: str) -> dict[str, Any]:
            text = TEXTS[language]
            if not people:
                return {
                    "title": text["left"],
                    "body": text["left_body"],
                    "url": scoring_jobs._url(scoring_jobs.admin_page(festival), language),
                    "tag": f"volunteers:{festival.pk}",
                }
            if len(people) == len(wanted) == 1:
                member, item_id, match = wanted[0]
                name = push._pick(language, member.full_name, member.full_name_hi)
                return {
                    "title": text["score"].format(name=name),
                    "body": match,
                    "url": scoring_jobs._url(scoring_jobs.scorer_page(festival, item_id), language),
                    "tag": f"volunteers:{festival.pk}",
                }
            if len(people) == 1:
                member = waiting[0].member
                name = push._pick(language, member.full_name, member.full_name_hi)
                title = text["one"].format(name=name)
                body = _words(waiting[0].tasks, language)
            else:
                title = text["many"].format(count=len(people))
                lines = [
                    f"{push._pick(language, p.full_name, p.full_name_hi)}: {match}"
                    for p, _, match in wanted[:3]
                ]
                body = "\n".join(lines) or text["many_body"]
            url = _page(festival, language, True)
            if all(set(r.tasks) - set(r.approved_tasks) == {Task.SCORER} for r in waiting):
                url = scoring_jobs._url(scoring_jobs.admin_page(festival), language)
            return {
                "title": title,
                "body": body,
                "url": url,
                "tag": f"volunteers:{festival.pk}",
            }

        push.deliver(
            push.first_phones(festival, Area.PEOPLE), f"volunteers:{time.time_ns()}", build
        )

    push._run_later(job)


def _tell_gone(festival: Festival, member: MemberProfile) -> None:
    if not push.enabled():
        return
    name, name_hi = member.full_name, member.full_name_hi
    # Someone under 18 never got the link, so there is nothing to take them out of.
    in_group = bool(festival.volunteer_group_link) and not _young(festival, member)[0]

    def build(language: str) -> dict[str, Any]:
        return {
            "title": TEXTS[language]["gone"].format(name=push._pick(language, name, name_hi)),
            "body": TEXTS[language]["gone_group"] if in_group else "",
            "url": _page(festival, language, True),
            "tag": f"volunteer:{member.pk}",
        }

    push._run_later(
        lambda: push.deliver(
            push.first_phones(festival, Area.PEOPLE),
            f"volunteer-gone:{member.pk}:{time.time_ns()}",
            build,
        )
    )


def _tell_group(festival: Festival) -> None:
    """One alert for everyone who can see the link. The fixed key: never twice for one event."""
    if not push.enabled():
        return
    rows = VolunteerRequest.objects.filter(
        festival=festival, member__deleted_at__isnull=True
    ).select_related("member")
    team = [r.member_id for r in rows if _in_team(r) and not _young(festival, r.member)[0]]

    def build(language: str) -> dict[str, Any]:
        return {
            "title": TEXTS[language]["group"],
            "body": TEXTS[language]["group_body"],
            "url": _page(festival, language, False),
            "tag": f"volunteers-group:{festival.pk}",
        }

    push._run_later(
        lambda: push.deliver(
            PushSubscription.objects.filter(festival=festival, member_id__in=team),
            f"volunteers-group:{festival.pk}",
            build,
        )
    )


def _tell_approved(festival: Festival, row: VolunteerRequest) -> None:
    if not push.enabled():
        return
    decided_at = row.decided_at

    def job() -> None:
        if not settings.WEBPUSH_INLINE:
            time.sleep(UNDO_SECONDS)  # A wrong tap that was undone sends nothing.
        now = VolunteerRequest.objects.filter(
            pk=row.pk, status=Status.APPROVED, decided_at=decided_at
        ).first()
        if now is None:
            return

        def build(language: str) -> dict[str, Any]:
            text = TEXTS[language]
            return {
                "title": text["yes"],
                "body": text["yes_body"].format(tasks=_words(now.approved_tasks, language)),
                "url": _page(festival, language, False),
                "tag": f"volunteer:{row.pk}",
            }

        push.deliver(
            PushSubscription.objects.filter(festival=festival, member_id=row.member_id),
            f"volunteer-yes:{row.pk}:{time.time_ns()}",
            build,
        )

    push._run_later(job)
