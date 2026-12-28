"""Spec 055: scoring one match is a job for one person, and it ends with the result (ADR 0019).

A job is a role for one match, for the result list of a race, or for a stage programme (spec 062).
The database allows one open job for each of them, so when two admins tap together the first counts
and the second learns who has it.
"""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q, QuerySet
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from core.history import record
from events.models import (
    ControlAction,
    EventCategory,
    Festival,
    Match,
    PushSubscription,
    ScoringRequest,
    TeamMember,
    VolunteerRequest,
)
from events.permissions import can_decide_volunteers
from events.services import match_steps, push, volunteer_work
from events.services.control_board import (
    all_places_of,
    court_of,
    forget,
    planned_items,
    planned_start,
)

Role = RoleAssignment.Role
OVER = (Match.Status.COMPLETED, Match.Status.WALKOVER, Match.Status.CANCELLED)
CLOSE = timedelta(minutes=30)  # Two matches that begin this close together are at the same time.
SCORED = ("MATCH", "RACE", "PROGRAMME")  # What a volunteer can have as a job.
UNDO_FOR = timedelta(minutes=2)
# "Starts soon" looks for a scorer this long, also when the match went live meanwhile.
LOOKS_FOR = timedelta(hours=1)

TEXTS = {
    "en": {
        "given": "You score this match",
        "live": "Your match is live. Tap to score",
        "soon": "Your match starts soon. Please come",
        "needed": "Can you score this match? It starts soon",
        "can": "Somebody can score this match",
        "gone": "An admin takes care of this match now. Thank you",
    },
    "hi": {
        "given": "इस मैच का स्कोर आप रखेंगे",
        "live": "आपका मैच लाइव है। स्कोर के लिए दबाएँ",
        "soon": "आपका मैच जल्द शुरू होगा। कृपया आइए",
        "needed": "क्या आप इस मैच का स्कोर रख सकते हैं? यह जल्द शुरू होगा",
        "can": "कोई इस मैच का स्कोर रख सकते हैं",
        "gone": "अब इस मैच को एडमिन देख रहे हैं। धन्यवाद",
    },
}


class JobError(Exception):
    def __init__(self, code: str, http_status: int = 409, **more: Any) -> None:
        super().__init__(code)
        self.code, self.http_status, self.more = code, http_status, more


# ---- Who has what ------------------------------------------------------------------------------


def _open() -> QuerySet[RoleAssignment]:
    return RoleAssignment.everything.filter(
        role=Role.MATCH_SCORER, ends_at__isnull=True
    ).select_related("member", "given_by")


def holders(item_ids: Iterable[Any]) -> dict[str, RoleAssignment]:
    return {str(r.scope_item_id): r for r in _open().filter(scope_item_id__in=list(item_ids))}


def items_of(member: MemberProfile, festival: Festival) -> set[str]:
    return {
        str(pk)
        for pk in _open()
        .filter(member=member, scope_festival_id=festival.pk)
        .values_list("scope_item_id", flat=True)
    }


def had(member: MemberProfile, item_id: UUID | None) -> bool:
    """This was their job once, so the phone can say that somebody else has it now."""
    return (
        item_id is not None
        and RoleAssignment.everything.filter(
            role=Role.MATCH_SCORER, member=member, scope_item_id=item_id
        ).exists()
    )


def had_any(member: MemberProfile, festival: Festival) -> bool:
    return RoleAssignment.everything.filter(
        role=Role.MATCH_SCORER, member=member, scope_festival_id=festival.pk
    ).exists()


def just_done(member: MemberProfile, item_id: UUID | None) -> bool:
    """Whoever confirmed the result may still undo it for a moment, though the job is over. The
    moment is counted here, never by the clock of a phone."""
    return (
        item_id is not None
        and RoleAssignment.everything.filter(
            role=Role.MATCH_SCORER,
            member=member,
            scope_item_id=item_id,
            done=True,
            paused_at__isnull=True,
            ends_at__gte=timezone.now() - UNDO_FOR,
        ).exists()
    )


def jobs_in(festival: Festival) -> dict[UUID, str]:
    """Who scores something now, and what. A volunteer has one match at a time (ADR 0021)."""
    rows = _open().filter(scope_festival_id=festival.pk).order_by("-created_at")
    return {r.member_id: str(r.scope_item_id) for r in rows}


def _named(festival: Festival) -> dict[str, dict[str, Any]]:
    """How to say which match it is, for every open match and race."""
    return {
        i["id"]: {
            "id": i["id"],
            "game": p["module_name"],
            "game_hi": p["module_name_hi"],
            "group": i["group_name"],
            "group_hi": i["group_name_hi"],
            "side_a": i["side_a"] if i["kind"] == "MATCH" else "",
            "side_b": i["side_b"],
            "planned_at": i["planned_at"],
        }
        for p, i in _open_items(festival)
    }


def person(member: MemberProfile | None) -> dict[str, Any] | None:
    if member is None:
        return None
    return {"id": member.pk, "name": member.full_name, "name_hi": member.full_name_hi or ""}


def _may_score(row: VolunteerRequest) -> bool:
    """Approved for scoring, or still waiting for the answer. An admin who gives a match to somebody
    who waits approves them with it, so nobody is asked twice."""
    scorer = VolunteerRequest.Task.SCORER
    return row.status != VolunteerRequest.Status.DECLINED and (
        scorer in (row.approved_tasks or [])
        or (row.status == VolunteerRequest.Status.WAITING and scorer in (row.tasks or []))
    )


def scorers(festival: Festival) -> list[MemberProfile]:
    rows = VolunteerRequest.objects.filter(
        festival=festival, member__deleted_at__isnull=True
    ).select_related("member")
    return [r.member for r in rows if _may_score(r)]


def _approve(
    festival: Festival, member: MemberProfile, actor: MemberProfile, *, appoint: bool = False
) -> None:
    """Inside the transaction that gives the match. Whoever takes the offer back at this moment
    comes before or after it, never in between. `appoint`: the admin chose the person, who need not
    have offered it (spec 067)."""
    scorer = VolunteerRequest.Task.SCORER
    row = VolunteerRequest.objects.select_for_update().filter(festival=festival, member=member)
    found = row.first()
    if appoint and (found is None or not _may_score(found)):
        if found is None:
            found = VolunteerRequest(festival=festival, member=member, asked_at=timezone.now())
        if found.status == VolunteerRequest.Status.DECLINED:
            # The "no" of before still counts for everything else.
            found.tasks, found.approved_tasks = [], []
            found.status = VolunteerRequest.Status.WAITING
        found.tasks = [t for t in VolunteerRequest.Task.values if t in {*found.tasks, scorer}]
    if found is None or not _may_score(found):
        raise JobError("not_a_scorer")
    if scorer in found.approved_tasks:
        return
    found.approved_tasks = [t for t in found.tasks if t in {*found.approved_tasks, scorer}]
    if set(found.approved_tasks) == set(found.tasks):
        found.status = VolunteerRequest.Status.APPROVED
    found.before = {}
    found.decided_by, found.decided_at = actor, timezone.now()
    found.save()
    record(actor, "volunteer.approve", "volunteer", found.pk, member.full_name, {"tasks": [scorer]})


def waiting_people(festival: Festival) -> dict[str, int]:
    """For the alerts and the schedule: who waits, and who of them chose no match yet."""
    chose = {r.member_id for rows in asked(festival).values() for r in rows}
    new = {
        r.member_id
        for r in VolunteerRequest.objects.filter(
            festival=festival,
            status=VolunteerRequest.Status.WAITING,
            member__deleted_at__isnull=True,
        )
        if _may_score(r) and VolunteerRequest.Task.SCORER not in (r.approved_tasks or [])
    }
    return {"waiting": len(chose | new), "no_match": len(new - chose)}


def admin_page(festival: Festival) -> str:
    """Where the admins answer: the schedule, with only the matches somebody asked for (ADR 0021).
    The hidden practice event has no public pages, so there it is the list in Control."""
    if festival.is_practice:
        return f"/work/events/{festival.slug}/control#matches/asked"
    return f"/events/{festival.slug}/schedule?scorer=asked"


def scorer_page(festival: Festival, item_id: Any) -> str:
    """Where an admin answers for this one match."""
    return f"/work/events/{festival.slug}/control#scorer/{item_id}"


def wanted_now(festival: Festival) -> list[tuple[MemberProfile, str, str]]:
    """For the alert of the admins: who asks for which match, first asked first."""
    named, rows = _named(festival), []
    for key, requests in asked(festival).items():
        i = named[key]
        named_group = bool(i["side_a"] or i["side_b"])
        game = ", ".join(p for p in (i["game"] or i["game_hi"], named_group and i["group"]) if p)
        what = f"{i['side_a']} – {i['side_b']}" if i["side_a"] or i["side_b"] else i["group"]
        rows += [(r.asked_at, r.member, key, f"{game}: {what}") for r in requests]
    rows.sort(key=lambda r: r[0])
    return [(member, key, match) for _, member, key, match in rows]


def overview(festival: Festival) -> dict[str, Any]:
    """For the admins, beside the public schedule: who scores each open match, and who asks."""
    rows = [i["id"] for _, i in _open_items(festival)]
    taken, waiting = holders(rows), asked(festival)
    return {
        "no_match": waiting_people(festival)["no_match"],
        "items": [
            {
                "id": pk,
                "scorer": person(taken[pk].member) if pk in taken else None,
                "asked": len(waiting.get(pk, [])),
            }
            for pk in rows
        ],
    }


def _target(festival: Festival, item_id: UUID) -> Match | EventCategory:
    """The match or race. One that is over needs nobody any more."""
    match = (
        Match.objects.select_related("category__module")
        .filter(pk=item_id, category__module__festival=festival)
        .first()
    )
    if match is not None:
        if match.status in OVER:
            raise JobError("already_done")
        return match
    group = (
        EventCategory.objects.select_related("module")
        .filter(pk=item_id, module__festival=festival)
        .first()
    )
    if group is None or not has_scorer(group):
        raise JobError("not_found", 404)
    if is_over(group):
        raise JobError("already_done")
    return group


def has_scorer(group: EventCategory) -> bool:
    """A race or a stage programme. Other groups are scored match by match."""
    return group.format == EventCategory.Format.DIRECT_PODIUM or group.is_stage


def is_over(group: EventCategory) -> bool:
    """A race ends with its places, a stage programme with a tap."""
    return group.stage_over_at is not None if group.is_stage else group.winners_published


def _label(item: Match | EventCategory) -> str:
    if isinstance(item, Match):
        module = item.category.module
        return f"{module.name or module.name_hi}: {item.side_a_name} – {item.side_b_name}"[:200]
    return f"{item.module.name or item.module.name_hi}: {item.display_name}"[:200]


# ---- At the same time --------------------------------------------------------------------------


class _Times:
    """When each open match begins, for "does this person play then"."""

    def __init__(self, festival: Festival) -> None:
        plans = planned_items(festival, timezone.now())
        self.start: dict[str, datetime] = {}
        self.players: dict[UUID, set[str]] = defaultdict(set)
        teams: dict[UUID, set[str]] = defaultdict(set)
        rows = (
            Match.objects.filter(category__module__festival=festival)
            .exclude(status__in=OVER)
            .select_related("category", "side_a_registration", "side_b_registration")
        )
        for match in rows:
            key = str(match.pk)
            begins = planned_start(match, plans.get(match.pk))
            if begins:
                self.start[key] = begins
            for side in (match.side_a_registration, match.side_b_registration):
                if side and side.member_id:
                    self.players[side.member_id].add(key)
                if side and side.team_id:
                    teams[side.team_id].add(key)
        for team_id, member_id in TeamMember.objects.filter(
            team__in=teams, member__isnull=False
        ).values_list("team_id", "member_id"):
            self.players[member_id] |= teams[team_id]

    def together(self, one: str, two: str) -> bool:
        a, b = self.start.get(one), self.start.get(two)
        return one != two and a is not None and b is not None and abs(a - b) < CLOSE

    def plays_then(self, member_id: UUID, item: str) -> bool:
        mine = self.players.get(member_id, set())
        return item in mine or any(self.together(m, item) for m in mine)


# ---- Giving, moving, taking back ---------------------------------------------------------------


def _taken(festival: Festival, holder: RoleAssignment, code: str = "already_given") -> JobError:
    """Never only an error: who has it, since when, and what else is free (FR-002)."""
    return JobError(
        code,
        holder=person(holder.member),
        given_by=person(holder.given_by),
        given_at=holder.created_at,
        next_item=_next_free(festival, str(holder.scope_item_id)),
    )


def _open_items(festival: Festival) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    places, _ = all_places_of(festival)
    return [
        (place, item)
        for place in places
        for item in place["items"]
        if item["kind"] in SCORED and item["sides_known"]
    ]


def _next_free(festival: Festival, item_id: str) -> str | None:
    """Another match without a scorer, best at the same place."""
    rows = _open_items(festival)
    here = next((p["key"] for p, i in rows if i["id"] == item_id), "")
    taken = holders(i["id"] for _, i in rows)
    free = [(p, i) for p, i in rows if i["id"] != item_id and i["id"] not in taken]
    far = timezone.now() + timedelta(days=3650)
    free.sort(key=lambda r: (r[0]["key"] != here, r[1]["planned_at"] or far))
    return free[0][1]["id"] if free else None


def _allowed(
    festival: Festival, member_id: UUID, actor: MemberProfile, appoint: bool
) -> MemberProfile:
    """A volunteer for scoring, the admin themselves, or whoever the admin chose by name."""
    if member_id == actor.pk:
        return actor
    if appoint:
        person = MemberProfile.objects.filter(pk=member_id, deleted_at__isnull=True).first()
        if person is None:
            raise JobError("not_found", 404)
        if person.user_id is None:
            raise JobError("must_sign_in_first")
        return person
    found = next((p for p in scorers(festival) if p.pk == member_id), None)
    if found is None:
        raise JobError("not_a_scorer")
    return found


def give(
    festival: Festival,
    item_id: UUID,
    member_id: UUID,
    actor: MemberProfile,
    *,
    instead_of: UUID | None = None,
    sure: bool = False,
    asked_for: bool = False,
    appoint: bool = False,
) -> None:
    """Give a match, or move it from the person the admin saw (`instead_of`). `asked_for`: the page
    showed a request. If the person changed it meanwhile, they must not get the match they left.
    `appoint`: chosen by name in "Give a role", also without an offer to score."""
    item = _target(festival, item_id)
    member = _allowed(festival, member_id, actor, appoint)
    key = str(item.pk)
    now_has = holders([key]).get(key)
    if now_has and now_has.member_id == member.pk:
        return  # The same tap again, after a lost connection.
    if now_has and instead_of is None:
        raise _taken(festival, now_has)
    if member.pk != actor.pk:
        _one_at_a_time(festival, member)
    if not sure and _Times(festival).plays_then(member.pk, key):
        raise JobError("plays_then", person=person(member))
    with transaction.atomic():
        if member.pk != actor.pk:
            people = MemberProfile.objects.select_for_update(of=("self",))
            if appoint:
                # There may be no offer yet to wait at.
                people.get(pk=member.pk)
            _approve(festival, member, actor, appoint=appoint)
            # Two admins may give the same person two matches at this moment.
            people.get(pk=member.pk)
            if key in items_of(member, festival):
                return  # Two taps at the same moment.
            _one_at_a_time(festival, member)
            requests = ScoringRequest.objects.filter(festival=festival, member=member)
            if asked_for and not requests.filter(item_id=item_id).exists():
                raise JobError("request_gone", person=person(member))
        before = _close(festival, key, instead_of) if instead_of else None
        _create(festival, item, member, actor)
        if before is not None:
            volunteer_work.job_left(before.member, item, own=before.member_id == actor.pk)
            record(
                actor,
                "scoring.move",
                "match",
                key,
                _label(item),
                {"scorer": [before.member.full_name, member.full_name]},
            )
            if before.member_id != actor.pk:
                transaction.on_commit(lambda: _tell(festival, before.member_id, "gone", key, item))
        else:
            record(actor, "scoring.give", "match", key, _label(item), {"scorer": member.full_name})
        ScoringRequest.objects.filter(festival=festival, member=member).delete()
        if isinstance(item, Match):
            match_steps.add(item, match_steps.Kind.SCORER, actor, note=member.full_name)
        if member.pk != actor.pk:
            transaction.on_commit(lambda: _tell(festival, member.pk, "given", key, item))
        transaction.on_commit(lambda: forget(festival.pk))


def _one_at_a_time(festival: Festival, member: MemberProfile) -> None:
    """No "all the same" here: two matches of one person run into each other. The admin reads which
    match it is. Admins who score themselves are not limited, they may score every match anyway."""
    has = next(iter(items_of(member, festival)), None)
    if has:
        raise JobError(
            "scores_other",
            person=person(member),
            other_id=has,
            other=_named(festival).get(has),
        )


def _create(
    festival: Festival, item: Match | EventCategory, member: MemberProfile, actor: MemberProfile
) -> None:
    try:
        with transaction.atomic():
            RoleAssignment.everything.create(
                member=member,
                role=Role.MATCH_SCORER,
                scope_festival_id=festival.pk,
                scope_item_id=item.pk,
                given_by=actor,
            )
    except IntegrityError:
        # Somebody else was first, a moment ago.
        holder = holders([item.pk]).get(str(item.pk))
        if holder is None:
            raise JobError("changed") from None
        if holder.member_id != member.pk:
            raise _taken(festival, holder) from None


def _close(festival: Festival, item_id: str, member_id: UUID) -> RoleAssignment:
    """End the job of the person the admin saw. When it is not theirs any more, nothing happens. It
    ends at once (`paused_at`), also for what an older app on their phone sends later."""
    rows = _open().filter(scope_item_id=item_id)
    row = rows.filter(member_id=member_id).first()
    now = timezone.now()
    ended = (
        RoleAssignment.everything.filter(
            role=Role.MATCH_SCORER,
            scope_item_id=item_id,
            member_id=member_id,
            ends_at__isnull=True,
        ).update(ends_at=now, paused_at=now)
        if row
        else 0
    )
    if row is None or not ended:
        holder = rows.first()
        raise _taken(festival, holder, "changed") if holder else JobError("changed")
    _let_go([item_id], member_id)
    return row


def _let_go(item_ids: Iterable[Any], member_id: UUID) -> None:
    """The next scorer opens the points at once, and is not asked about the one who left. Nothing
    else of the match changes: not its state, its points or its time."""
    Match.objects.filter(pk__in=list(item_ids), scoring_by=member_id).update(
        scoring_by=None, scoring_at=None
    )


def take_back(festival: Festival, item_id: UUID, member_id: UUID, actor: MemberProfile) -> None:
    """An admin takes the match back, or the volunteer cannot do it (`actor` is the person)."""
    item = _target(festival, item_id)
    with transaction.atomic():
        row = _close(festival, str(item_id), member_id)
        own = actor.pk == member_id
        record(
            actor,
            "scoring.give_up" if own else "scoring.take",
            "match",
            item_id,
            _label(item),
            {"scorer": row.member.full_name},
        )
        if not own:
            transaction.on_commit(lambda: _tell(festival, member_id, "gone", str(item_id), item))
        volunteer_work.job_left(row.member, item, own=own)
        transaction.on_commit(lambda: forget(festival.pk))


def drop_all(festival: Festival, member_id: UUID) -> None:
    """Somebody who is not in the team any more scores nothing either."""
    from events.services import volunteers

    rows = _open().filter(member_id=member_id, scope_festival_id=festival.pk)
    _let_go(list(rows.values_list("scope_item_id", flat=True)), member_id)
    requests = ScoringRequest.objects.filter(festival=festival, member_id=member_id)
    left = list(requests.values_list("item_id", flat=True))
    now = timezone.now()
    jobs = RoleAssignment.everything.filter(
        role=Role.MATCH_SCORER, member_id=member_id, scope_festival_id=festival.pk
    )
    jobs.filter(ends_at__isnull=True).update(ends_at=now)
    jobs.update(paused_at=now)  # At once, as in `_close`, also for a match that is over.
    requests.delete()
    volunteers.request_left(festival, member_id, left)
    forget(festival.pk)


# ---- Asking ------------------------------------------------------------------------------------


@transaction.atomic
def ask(
    festival: Festival,
    item_id: UUID,
    member: MemberProfile,
    *,
    wants: bool = True,
    instead: bool = False,
    tell: bool = True,
) -> None:
    """It gives no right and reserves nothing (FR-006). One request at a time, and none while they
    score a match (ADR 0021). `instead`: this match and not the one they asked for before."""
    from events.services import volunteers

    mine = ScoringRequest.objects.filter(festival=festival, member=member)
    # Two quick taps, or an admin who approves at this moment.
    MemberProfile.objects.select_for_update().get(pk=member.pk)
    if not wants:
        if mine.filter(item_id=item_id).delete()[0]:
            volunteers.request_left(festival, member.pk, [item_id])
        transaction.on_commit(lambda: forget(festival.pk))
        return
    if member.pk not in {p.pk for p in scorers(festival)}:
        raise JobError("not_a_scorer", 403)
    _target(festival, item_id)
    if holders([item_id]):
        raise JobError("already_given")
    if mine.filter(item_id=item_id).exists():
        return
    waiting = set(mine.values_list("item_id", flat=True))
    still = {UUID(i["id"]) for _, i in _open_items(festival)} - {
        UUID(pk) for pk in holders(waiting)
    }
    if items_of(member, festival):
        raise JobError("scores_other")
    if waiting & still and not instead:
        raise JobError("asked_other")
    mine.delete()
    request = ScoringRequest.objects.create(festival=festival, item_id=item_id, member=member)
    transaction.on_commit(lambda: forget(festival.pk))
    renewed = volunteers.request_left(festival, member.pk, waiting)
    if not _tell_caller(festival, item_id, request.pk) and tell and not renewed:
        push.something_new("volunteers", festival)
        volunteers.tell_organizers(festival)


def item_event(item_id: UUID) -> Festival | None:
    """The event of a match, race or programme, for the code of a match: it knows nothing else."""
    match = Match.objects.select_related("category__module__festival").filter(pk=item_id).first()
    group = (
        match.category
        if match
        else EventCategory.objects.select_related("module__festival").filter(pk=item_id).first()
    )
    if group is None or not (match or has_scorer(group)):
        return None
    festival = group.module.festival
    return None if festival.is_casual_bucket else festival


def by_code(festival: Festival, item_id: UUID, member: MemberProfile | None) -> dict[str, Any]:
    """What the phone shows that scanned the code of a match. Who has it is said to nobody else."""
    match = Match.objects.select_related("category__module").filter(pk=item_id).first()
    race = None if match else EventCategory.objects.select_related("module").get(pk=item_id)
    module = match.category.module if match else race.module
    plan = planned_items(festival, timezone.now()).get(item_id)
    court = court_of(match, plan) if match else (race.name, race.name_hi)
    over = match.status in OVER if match else is_over(race)
    holder = holders([item_id]).get(str(item_id))
    if over:
        state = "OVER"
    elif holder is not None:
        state = "YOURS" if member and holder.member_id == member.pk else "TAKEN"
    elif member and ScoringRequest.objects.filter(item_id=item_id, member=member).exists():
        state = "ASKED"
    else:
        state = "FREE"
    return {
        "other": _other(festival, member) if member and state == "FREE" else None,
        "event": festival.slug,
        "practice": festival.is_practice,
        "is_match": match is not None,
        "is_stage": race is not None and race.is_stage,
        "game": module.name,
        "game_hi": module.name_hi or "",
        "place": court[0],
        "place_hi": court[1] or "",
        "side_a": match.side_a_name if match else "",
        "side_b": match.side_b_name if match else "",
        "planned_at": planned_start(match, plan) if match else (plan.start if plan else None),
        "live": match.status == Match.Status.IN_PROGRESS
        if match
        else race.stage_started_at is not None and not over,
        "state": state,
    }


def _other(festival: Festival, member: MemberProfile) -> dict[str, Any] | None:
    """What stops this person from asking for one more match: the one they score or asked for."""
    named = _named(festival)
    has = next(iter(items_of(member, festival)), None)
    if has:
        return {"scores": True, "id": has, "item": named.get(has)}
    wants = _wants(festival).get(member.pk)
    return {"scores": False, "id": wants, "item": named.get(wants)} if wants else None


def _wants(festival: Festival) -> dict[UUID, str]:
    """The match each person waits for."""
    return {r.member_id: key for key, rows in asked(festival).items() for r in rows}


@transaction.atomic
def ask_by_code(
    festival: Festival, item_id: UUID, member: MemberProfile, *, instead: bool = False
) -> None:
    """One tap after the scan: offers to score and asks for this match. An admin still decides."""
    from events.services import volunteers

    _target(festival, item_id)
    if holders([item_id]):
        raise JobError("already_given")
    try:
        told = volunteers.offer_scoring(festival, member)
    except volunteers.VolunteerError as exc:
        raise JobError(exc.code, exc.http_status) from None
    ask(festival, item_id, member, instead=instead, tell=not told)


def asked(festival: Festival) -> dict[str, list[ScoringRequest]]:
    """Requests for matches that are still without a scorer, first asked first. Whoever scores a
    match now waits for nothing."""
    busy = jobs_in(festival)
    rows: dict[str, list[ScoringRequest]] = defaultdict(list)
    for row in ScoringRequest.objects.filter(
        festival=festival, member__deleted_at__isnull=True
    ).select_related("member"):
        if row.member_id not in busy:
            rows[str(row.item_id)].append(row)
    if not rows:
        return {}
    taken = holders(rows)
    shown = {i["id"] for _, i in _open_items(festival)}
    return {k: v for k, v in rows.items() if k in shown and k not in taken}


def looking(festival: Festival, member: MemberProfile) -> list[tuple[Match, bool]]:
    """Matches that begin in a few minutes and still need a scorer, and whether this person asked
    for them. Not the ones they play in, nor while they score or wait for another one."""
    rows = list(
        Match.objects.filter(
            category__module__festival=festival,
            status__in=(Match.Status.SCHEDULED, Match.Status.IN_PROGRESS),
            ready_at__gte=timezone.now() - LOOKS_FOR,
        ).order_by("ready_at")
    )
    if not rows or member.pk not in {p.pk for p in scorers(festival)}:
        return []
    if items_of(member, festival):
        return []
    taken, wants, times = holders(r.pk for r in rows), _wants(festival), _Times(festival)
    waits_for = wants.get(member.pk)
    return [
        (r, str(r.pk) == waits_for)
        for r in rows
        if str(r.pk) not in taken
        and waits_for in (None, str(r.pk))
        and not times.plays_then(member.pk, str(r.pk))
    ]


def people_for(festival: Festival, item_id: UUID) -> dict[str, Any]:
    """Who could score this match: whoever is free then first, then who asked first."""
    from events.services.volunteers import _young

    _target(festival, item_id)
    key = str(item_id)
    times = _Times(festival)
    holder = holders([key]).get(key)
    wanted = {
        r.member_id: r.asked_at
        for r in ScoringRequest.objects.filter(festival=festival, item_id=item_id)
    }
    named, jobs, wants = _named(festival), jobs_in(festival), _wants(festival)
    rows = [
        {
            **(person(p) or {}),
            "village_unit": p.village_unit,
            "village_unit_hi": p.village_unit_hi or "",
            "asked": p.pk in wanted,
            "plays_then": times.plays_then(p.pk, key),
            "scores": p.pk in jobs,
            "scores_what": named.get(jobs.get(p.pk, "")),
            "wants_other": None if p.pk in wanted else named.get(wants.get(p.pk, "")),
            "under_18": _young(festival, p)[0],
        }
        for p in scorers(festival)
        if holder is None or p.pk != holder.member_id
    ]
    last = timezone.now() + timedelta(days=1)
    rows.sort(
        key=lambda r: (
            not r["asked"],
            r["scores"] or r["plays_then"],
            wanted.get(r["id"], last),
            r["wants_other"] is not None,
            r["name"].casefold(),
        )
    )
    return {
        "holder": person(holder.member) if holder else None,
        "given_by": person(holder.given_by) if holder else None,
        "given_at": holder.created_at if holder else None,
        "people": rows,
    }


def _line(place: dict[str, Any], item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": item["id"],
        "kind": item["kind"],
        "game": place["module_name"],
        "game_hi": place["module_name_hi"],
        "group": item["group_name"],
        "group_hi": item["group_name_hi"],
        "place": place["name"],
        "place_hi": place["name_hi"],
        # On a stage it is whoever performs now, and that changes every few minutes.
        "side_a": item["side_a"] if item["kind"] == "MATCH" else "",
        "side_b": item["side_b"],
        "planned_at": item["planned_at"],
        "live": item["status"] == "LIVE",
    }


def scores_now(festival: Festival, member_ids: Iterable[UUID]) -> dict[UUID, dict[str, Any]]:
    """What each of these people scores now, in words. An admin may have several: the last given."""
    wanted = set(member_ids)
    jobs = {pk: item for pk, item in jobs_in(festival).items() if pk in wanted}
    if not jobs:
        return {}
    named = _named(festival)
    return {pk: named[item] for pk, item in jobs.items() if item in named}


def free_for(festival: Festival, member: MemberProfile) -> list[dict[str, Any]]:
    """For an admin who chose this person: every match, race and stage programme without a scorer.
    What the person asked for comes first, then by time; without a time, matches before the rest."""
    rows = _open_items(festival)
    taken, wants, times = holders(i["id"] for _, i in rows), _wants(festival), _Times(festival)
    free = [
        {
            **_line(p, i),
            "asked": wants.get(member.pk) == i["id"],
            "plays_then": times.plays_then(member.pk, i["id"]),
        }
        for p, i in rows
        if i["id"] not in taken
    ]
    far = timezone.now() + timedelta(days=3650)
    free.sort(
        key=lambda r: (
            not r["asked"],
            not r["live"],
            r["planned_at"] or far,
            r["kind"] != "MATCH",
        )
    )
    return free


def mine_and_free(festival: Festival, member: MemberProfile) -> dict[str, Any]:
    """The volunteer's side. "Taken" is shown without a name (FR-006 of the spec)."""
    allowed = member.pk in {p.pk for p in scorers(festival)}
    rows = _open_items(festival)
    taken = holders(i["id"] for _, i in rows)
    waiting = asked(festival)

    def line(place: dict[str, Any], item: dict[str, Any]) -> dict[str, Any]:
        others = waiting.get(item["id"], [])
        return {
            **_line(place, item),
            "asked_by_me": any(r.member_id == member.pk for r in others),
            "asked_by_others": any(r.member_id != member.pk for r in others),
        }

    mine = [line(p, i) for p, i in rows if i["id"] in taken and _has(taken[i["id"]], member)]
    free = [line(p, i) for p, i in rows if i["id"] not in taken] if allowed else []
    far = timezone.now() + timedelta(days=3650)
    free.sort(key=lambda r: (not r["asked_by_me"], r["asked_by_others"], r["planned_at"] or far))
    gone = ScoringRequest.objects.filter(
        festival=festival, member=member, item_id__in=[UUID(k) for k in taken]
    )
    return {
        "practice": festival.is_practice,
        "approved": allowed,
        "may_ask": allowed and not mine and not any(r["asked_by_me"] for r in free),
        "mine": mine,
        "free": free,
        "somebody_else": gone.exists(),
    }


def _has(row: RoleAssignment, member: MemberProfile) -> bool:
    return row.member_id == member.pk


# ---- The result ends it ------------------------------------------------------------------------


def _finished(item_id: UUID, *, done: bool) -> None:
    RoleAssignment.everything.filter(
        role=Role.MATCH_SCORER, scope_item_id=item_id, ends_at__isnull=True
    ).update(ends_at=timezone.now(), done=done)


def _still_scores(row: RoleAssignment) -> bool:
    """An admin who scored it themselves, or a volunteer who was not told no and did not leave."""
    if row.given_by_id == row.member_id:
        return True
    request = VolunteerRequest.objects.filter(
        festival_id=row.scope_festival_id,
        member_id=row.member_id,
        member__deleted_at__isnull=True,
    ).first()
    return request is not None and _may_score(request)


def _reopen(item_id: UUID) -> None:
    """The result was undone: the match goes back to the same person, if nobody has it now and they
    still score here."""
    row = (
        RoleAssignment.everything.filter(role=Role.MATCH_SCORER, scope_item_id=item_id, done=True)
        .order_by("-ends_at")
        .first()
    )
    if row is None or not _still_scores(row):
        return
    try:
        with transaction.atomic():
            RoleAssignment.everything.filter(pk=row.pk).update(
                ends_at=None, paused_at=None, done=False
            )
    except IntegrityError:
        RoleAssignment.everything.filter(pk=row.pk).update(done=False)


@receiver(post_save, sender=Match)
def _match_saved(sender: type[Match], instance: Match, created: bool, **_kwargs: Any) -> None:
    if created:
        return
    if instance.status in OVER:
        _finished(instance.pk, done=instance.status != Match.Status.CANCELLED)
    else:
        _reopen(instance.pk)


@receiver(post_save, sender=EventCategory)
def _race_saved(
    sender: type[EventCategory], instance: EventCategory, created: bool, **_kwargs: Any
) -> None:
    if created or not has_scorer(instance):
        return
    if is_over(instance):
        _finished(instance.pk, done=True)
    else:
        _reopen(instance.pk)


def forget_gone(festival_id: UUID | None = None) -> None:
    """Jobs for matches, races and programmes that do not exist any more."""
    rows = RoleAssignment.everything.filter(role=Role.MATCH_SCORER)
    if festival_id:
        rows = rows.filter(scope_festival_id=festival_id)
    rows.exclude(
        Q(scope_item_id__in=Match.objects.values("pk"))
        | Q(scope_item_id__in=EventCategory.objects.values("pk"))
    ).delete()


# ---- Alerts ------------------------------------------------------------------------------------


def _url(page: str, language: str) -> str:
    return f"{'/hi' if language == 'hi' else ''}{page}"


def tell_ready(match: Match, actor: MemberProfile, *, wait: int = 0) -> None:
    """After "Starts soon" the scorer hears it. Without one, volunteers who are free then do."""
    if not push.enabled():
        return
    match_id, begins = match.pk, match.soon_at

    def job() -> None:
        if wait and not settings.WEBPUSH_INLINE:
            time.sleep(wait)
        now = Match.objects.select_related("category__module__festival").filter(pk=match_id).first()
        if now is None or now.ready_at is None or now.status != Match.Status.SCHEDULED:
            return
        if now.soon_at != begins:
            return  # Taken back, or it is on already: then its scorer gets that alert.
        festival = now.category.module.festival
        holder = holders([now.pk]).get(str(now.pk))
        if holder is not None:
            people = {holder.member_id} - {actor.pk}
            text, page = "soon", f"/work/events/{festival.slug}/control"
        else:
            asked_already = set(
                ScoringRequest.objects.filter(item_id=now.pk).values_list("member_id", flat=True)
            )
            times = _Times(festival)
            busy = {*jobs_in(festival), *_wants(festival)}
            people = {
                p.pk
                for p in scorers(festival)
                if p.pk not in asked_already
                and p.pk != actor.pk
                and p.pk not in busy
                and not times.plays_then(p.pk, str(now.pk))
            }
            text, page = "needed", f"/events/{festival.slug}/volunteer"
        push.deliver(
            PushSubscription.objects.filter(festival=festival, member_id__in=people),
            f"{text}:{now.pk}:{begins:%d%H%M}" if begins else f"{text}:{now.pk}",
            lambda language: {
                "title": TEXTS[language][text],
                "body": _label(now),
                "url": _url(page, language),
                "tag": f"scoring:{now.pk}",
            },
        )

    push._run_later(job)


def _tell_caller(festival: Festival, item_id: UUID, request_id: UUID) -> bool:
    """Somebody can score a match that begins soon: whoever announced it hears it, once for each
    request. True when that is an admin who can answer: then the others are left in peace."""
    match = Match.objects.filter(pk=item_id, ready_at__gte=timezone.now() - LOOKS_FOR).first()
    if match is None or not push.enabled():
        return False
    call = (
        ControlAction.objects.filter(
            match=match, kind=ControlAction.Kind.READY, undone_at__isnull=True
        )
        .order_by("-made_at")
        .first()
    )
    if call is None or call.made_by_id is None:
        return False
    caller, label = call.made_by_id, call.label
    page = scorer_page(festival, item_id)
    push._run_later(
        lambda: push.deliver(
            PushSubscription.objects.filter(festival=festival, member_id=caller),
            f"can-score:{request_id}",
            lambda language: {
                "title": TEXTS[language]["can"],
                "body": label,
                "url": _url(page, language),
                "tag": f"scoring:{item_id}",
            },
        )
    )
    return (
        can_decide_volunteers(call.made_by, festival.pk)
        and PushSubscription.objects.filter(festival=festival, member_id=caller).exists()
    )


def tell_live(match: Match) -> None:
    """Somebody started the match: its scorer hears it and opens the points page with one tap (spec
    056). Whoever started it themselves is there already. Runs in the background."""
    holder = holders([match.pk]).get(str(match.pk))
    if holder is None or match.scoring_by_id == holder.member_id:
        return
    started = (
        ControlAction.objects.filter(match=match, kind=ControlAction.Kind.START)
        .order_by("-made_at")
        .first()
    )
    if started is not None and started.made_by_id == holder.member_id:
        return
    festival = match.category.module.festival

    def build(language: str) -> dict[str, Any]:
        return {
            "title": TEXTS[language]["live"],
            "body": _label(match),
            "url": _url(f"/work/score/{match.pk}", language),
            "tag": f"scoring:{match.pk}",
        }

    push.deliver(
        PushSubscription.objects.filter(festival=festival, member_id=holder.member_id),
        f"score-live:{match.pk}{match_steps.starts_anew(match)}",
        build,
    )


def _tell(
    festival: Festival, member_id: UUID, text: str, item_id: str, item: Match | EventCategory
) -> None:
    """Only after the job is saved: nobody hears of a match that somebody else got (FR-003)."""
    if not push.enabled():
        return
    what = _label(item)

    def build(language: str) -> dict[str, Any]:
        return {
            "title": TEXTS[language][text],
            "body": what,
            "url": f"{'/hi' if language == 'hi' else ''}/events/{festival.slug}/volunteer",
            "tag": f"scoring:{item_id}",
        }

    push._run_later(
        lambda: push.deliver(
            PushSubscription.objects.filter(festival=festival, member_id=member_id),
            f"scoring:{item_id}:{time.time_ns()}",
            build,
        )
    )
