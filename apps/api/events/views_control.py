"""Spec 046 and ADR 0016: Control, help for a missing or late player, and the owner's three."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle, ScopedRateThrottle
from rest_framework.views import APIView

from accounts.models import MemberProfile, RoleAssignment
from accounts.permissions import IsAuthenticatedMember, IsGlobalAdmin
from events.models import ActivityModule, ControlAction, Festival, ScheduleBreak
from events.permissions import (
    LIVE,
    can_decide_volunteers,
    can_manage_festival,
    can_move_times,
    can_post_notice,
    can_run_event,
    can_score_module,
    event_admin_phase,
    stage_modules,
    startable_modules,
)
from events.serializers_admins import (
    CallPlayerSerializer,
    ChooseEventAdminSerializer,
    EventAdminTeamSerializer,
    FoundPersonSerializer,
    LateGroupSerializer,
    LatePlayerResultSerializer,
    LatePlayerSerializer,
    MatchPlayerSerializer,
    PlayerPhoneSerializer,
    StopEventAdminsSerializer,
)
from events.serializers_control import (
    ControlBoardSerializer,
    ControlCountSerializer,
    ControlLimitsSerializer,
    ControlMatchesSerializer,
)
from events.services import (
    event_admins,
    match_day,
    match_steps,
    needs,
    news,
    scoring_jobs,
    volunteers,
)
from events.services.control_board import places_of
from events.services.control_matches import games_of, matches_of
from events.services.current import phase_of
from events.services.event_days import event_days
from events.services.find_people import find
from events.services.needs import needs_of
from events.views_intake import _request_profile
from events.views_people import FORBIDDEN, _private

LAST_ACTIONS = 30


def _event(slug: str) -> Festival:
    return get_object_or_404(Festival, slug=slug, is_casual_bucket=False)


def _refused(exc: Any) -> Response:
    return Response({"code": exc.code, "detail": exc.code}, status=exc.http_status)


def _forbidden() -> Response:
    return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)


def _person(member: MemberProfile) -> dict[str, Any]:
    return {
        "id": member.pk,
        "name": member.full_name,
        "name_hi": member.full_name_hi,
        "village_unit": member.village_unit,
        "village_unit_hi": member.village_unit_hi,
    }


# ---- Control ---------------------------------------------------------------------------------


def _tell(festival: Festival) -> None:
    """The live page does this too, but nobody may be looking at it, or it is hidden."""
    volunteers.tell_organizers(festival)
    news.tell_waiting(festival)
    needs.tick(festival)


def _leads(festival: Festival, member: MemberProfile) -> bool:
    return can_manage_festival(member, festival.pk) or bool(event_admin_phase(member, festival.pk))


def needs_count(festival: Festival, member: MemberProfile, now: datetime) -> int | None:
    """What needs this person now; None for people without any work here. Only event admins are
    asked for something (spec 057: nobody is asked because of the time)."""
    if not _leads(festival, member):
        works = _games_of(member, festival) or scoring_jobs.items_of(member, festival)
        return 0 if works else None
    area = _area(festival, member)
    return sum(1 for n in needs_of(festival, now) if not area or n["area"] == area)


def _games_of(member: MemberProfile, festival: Festival) -> set[str]:
    """Games this person starts matches of, and games whose stage list they keep."""
    found = startable_modules(member, festival) | stage_modules(member, festival)
    return {str(pk) for pk in found}


def _only_mine(
    places: list[dict[str, Any]], mine: set[str], jobs: set[str]
) -> list[dict[str, Any]]:
    """Whole games for those who have them, else only the matches that are this person's job."""
    out = []
    for place in places:
        if place["module_id"] in mine:
            out.append(place)
        elif items := [i for i in place["items"] if i["id"] in jobs]:
            out.append({**place, "items": items, "left": len(items), "done": 0})
    return out


def _with_scorers(
    festival: Festival,
    member: MemberProfile,
    places: list[dict[str, Any]],
    leads: bool,
    jobs: set[str],
) -> list[dict[str, Any]]:
    """Who scores each match, and how many asked for it: only for the admins."""
    shown = {p["module_id"] for p in places}
    counts = {
        str(game.pk)
        for game in ActivityModule.objects.filter(pk__in=shown)
        if can_score_module(member, game)
    }
    ids = [i["id"] for p in places for i in p["items"] if i["kind"] in ("MATCH", "RACE")]
    taken = scoring_jobs.holders(ids) if leads else {}
    waiting = scoring_jobs.asked(festival) if leads else {}
    # Names of who moved a match are for the event admins and the owner only (spec 057 FR-014).
    steps = (
        match_steps.of(UUID(i["id"]) for p in places for i in p["items"] if i["kind"] == "MATCH")
        if leads
        else {}
    )
    return [
        {
            **p,
            "items": [
                {
                    **i,
                    "scorer": scoring_jobs.person(taken[i["id"]].member)
                    if i["id"] in taken
                    else None,
                    "asked": len(waiting.get(i["id"], [])),
                    "last": match_steps.last_of(steps.get(UUID(i["id"]), [])),
                    "may_count": i["kind"] == "MATCH"
                    and (p["module_id"] in counts or i["id"] in jobs),
                    # A volunteer who starts matches enters no results (ADR 0021).
                    "may_finish": i["kind"] not in ("MATCH", "RACE") or leads or i["id"] in jobs,
                }
                for i in p["items"]
            ],
        }
        for p in places
    ]


def _area(festival: Festival, member: MemberProfile) -> str:
    role = RoleAssignment.objects.filter(
        member=member, role=RoleAssignment.Role.EVENT_ADMIN, scope_festival_id=festival.pk
    ).first()
    return role.area if role else ""


def board(festival: Festival, member: MemberProfile) -> dict[str, Any] | None:
    """Only what this person works with; None for people without any work here."""
    manages = can_manage_festival(member, festival.pk)
    phase = event_admin_phase(member, festival.pk)
    leads = manages or bool(phase)
    mine = _games_of(member, festival)
    jobs = scoring_jobs.items_of(member, festival)
    if not (leads or mine or jobs or scoring_jobs.had_any(member, festival)):
        return None  # Whoever scored a match keeps an empty page, with Undo and a thank you.
    now = timezone.now()
    days = event_days(festival)
    event_runs = days is not None and days.live_from <= now < days.live_until
    places, numbers = places_of(festival)
    waiting = needs_of(festival, now) if leads else []
    actions = ControlAction.objects.filter(festival=festival).select_related("made_by")
    if not leads:
        places = _only_mine(places, mine, jobs)
        actions = actions.filter(made_by=member)
    places = _with_scorers(festival, member, places, leads, jobs)
    pause = ScheduleBreak.objects.filter(
        festival=festival, state=ScheduleBreak.State.ACTIVE
    ).first()
    return {
        "festival_id": festival.pk,
        "practice": festival.is_practice,
        "title": festival.title,
        "title_hi": festival.title_hi,
        "start_date": festival.start_date,
        "event_phase": phase_of(festival),
        "server_now": now,
        "rights": {
            "manages": manages,
            "phase": phase,
            "area": _area(festival, member),
            "start": manages or (event_runs and (phase == LIVE or bool(mine or jobs))),
            "times": can_move_times(member, festival.pk),
            "people": can_decide_volunteers(member, festival.pk),
            "news": can_post_notice(member, festival.pk),
            "call": can_run_event(member, festival.pk),
        },
        "limits": {
            "late_minutes": festival.late_minutes,
            "long_percent": festival.long_percent,
        },
        "scoring": scoring_jobs.waiting_people(festival)
        if leads
        else {"waiting": 0, "no_match": 0},
        "games": games_of(
            festival.modules.filter(
                pk__in={p["module_id"] for p in places if p["kind"] == "MATCHES"}
            )
        ),
        "places": places,
        "needs": waiting,
        "pause": {
            "title": pause.title,
            "title_hi": pause.title_hi,
            "since": pause.actual_started_at,
        }
        if pause
        else None,
        "live": sum(1 for p in places if any(i["status"] == "LIVE" for i in p["items"])),
        "done": numbers["done"] if leads else sum(p["done"] for p in places),
        "missing": numbers["missing"] if leads else 0,
        "actions": [
            {
                "id": a.pk,
                "kind": a.kind,
                "label": a.label,
                "data": a.data,
                "who": a.made_by.full_name if a.made_by else "",
                "at": a.made_at,
                "undone": a.undone_at is not None,
            }
            for a in actions[:LAST_ACTIONS]
        ],
    }


class ControlBoardView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getControlBoard",
        summary="Quick control: every place, what needs somebody, and what was done last",
        tags=["Control"],
        responses={200: ControlBoardSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = _event(slug)
        profile = _request_profile(request)
        payload = board(festival, profile) if profile else None
        if payload is not None:
            _tell(festival)
        if payload is None:
            return _forbidden()
        return _private(ControlBoardSerializer(payload).data)


class ControlMatchesView(APIView):
    """With the names of who moved each match: for event admins and the owner, nobody else."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="listControlMatches",
        summary="Every match with its state, what is missing and who moved it (event admins)",
        tags=["Control"],
        responses={200: ControlMatchesSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = _event(slug)
        member = _request_profile(request)
        if member is None or not _leads(festival, member):
            return _forbidden()
        return _private(ControlMatchesSerializer(matches_of(festival, member)).data)


class ControlCountView(APIView):
    """For the button on every page: small, because each phone of the staff asks once a minute."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="countControlNeeds",
        summary="How many things need this person now",
        tags=["Control"],
        responses={200: ControlCountSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = _event(slug)
        member = _request_profile(request)
        if member is None:
            return _forbidden()
        count = needs_count(festival, member, timezone.now())
        if count is None:
            return _forbidden()
        _tell(festival)
        return _private({"count": count})


class ControlLimitsView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="setControlLimits",
        summary="When something is late, and when a match takes too long (Organizer)",
        tags=["Control"],
        request=ControlLimitsSerializer,
        responses={200: ControlLimitsSerializer},
    )
    def put(self, request: Request, slug: str) -> Response:
        festival = _event(slug)
        member = _request_profile(request)
        if member is None or not can_manage_festival(member, festival.pk):
            return _forbidden()
        body = ControlLimitsSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        match_day.set_limits(festival, **body.validated_data, actor=member)
        return _private(body.validated_data)


# ---- A player is missing, a player is late -----------------------------------------------------


class _DayView(APIView):
    """Organizers always, event admins on the event days."""

    permission_classes = [IsAuthenticatedMember]
    throttle_scope = "control_people"

    def get_throttles(self) -> list[BaseThrottle]:
        return [ScopedRateThrottle()]

    def allowed(self, request: Request, slug: str) -> tuple[Festival, MemberProfile] | None:
        festival = _event(slug)
        profile = _request_profile(request)
        if profile is None or not can_run_event(profile, festival.pk):
            return None
        return festival, profile


class MatchPlayersView(_DayView):
    @extend_schema(
        operation_id="listMatchPlayers",
        summary="The players of a match, and whether they can be called; never a number",
        tags=["Control"],
        responses={200: MatchPlayerSerializer(many=True)},
    )
    def get(self, request: Request, slug: str, match_id: UUID) -> Response:
        found = self.allowed(request, slug)
        if found is None:
            return _forbidden()
        try:
            rows = match_day.players_of(found[0], match_id)
        except match_day.MatchDayError as exc:
            return _refused(exc)
        payload: list[Any] = [
            {**_person(r["person"]), "side": r["side"], "can_call": r["can_call"]} for r in rows
        ]
        return _private(MatchPlayerSerializer(payload, many=True).data)


class CallPlayerView(_DayView):
    throttle_scope = "control_call"

    @extend_schema(
        operation_id="callPlayer",
        summary="The number of one missing player, for this call; every call is kept",
        tags=["Control"],
        request=CallPlayerSerializer,
        responses={200: PlayerPhoneSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        found = self.allowed(request, slug)
        if found is None:
            return _forbidden()
        body = CallPlayerSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        try:
            phone = match_day.phone_of(found[0], data["match_id"], data["member_id"], found[1])
        except match_day.MatchDayError as exc:
            return _refused(exc)
        return _private({"phone": phone})


class LatePlayerView(_DayView):
    @extend_schema(
        operation_id="listLateGroups",
        summary="Groups for one person, and whether a place is free",
        tags=["Control"],
        responses={200: LateGroupSerializer(many=True)},
    )
    def get(self, request: Request, slug: str) -> Response:
        found = self.allowed(request, slug)
        if found is None:
            return _forbidden()
        rows: list[Any] = match_day.late_groups(*found)
        return _private(LateGroupSerializer(rows, many=True).data)

    @extend_schema(
        operation_id="addLatePlayer",
        summary="Add a late player while a place is free",
        tags=["Control"],
        request=LatePlayerSerializer,
        responses={201: LatePlayerResultSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        found = self.allowed(request, slug)
        if found is None:
            return _forbidden()
        body = LatePlayerSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        try:
            entry = match_day.add_late(found[0], body.validated_data, found[1])
        except match_day.MatchDayError as exc:
            return _refused(exc)
        return _private(
            {"registration_id": entry.pk, "name": entry.display_name}, status.HTTP_201_CREATED
        )


class ControlPeopleView(_DayView):
    @extend_schema(
        operation_id="findPerson",
        summary="Find a person by name or village; only name and village come back",
        tags=["Control"],
        parameters=[OpenApiParameter("q", str)],
        responses={200: FoundPersonSerializer(many=True)},
    )
    def get(self, request: Request, slug: str) -> Response:
        if self.allowed(request, slug) is None:
            return _forbidden()
        rows: list[Any] = [_person(p) for p in find(request.query_params.get("q", ""))]
        return _private(FoundPersonSerializer(rows, many=True).data)


# ---- The owner's page --------------------------------------------------------------------------


def _team_payload(festival: Festival) -> dict[str, Any]:
    rows = list(event_admins.team(festival).order_by("created_at"))
    days = event_days(festival)
    did = event_admins.did(festival)
    undone = set(
        ControlAction.objects.filter(festival=festival, undone_at__isnull=False).values_list(
            "pk", flat=True
        )
    )
    tasks = {str(pk) for pk in event_admins.tasks(festival).values_list("pk", flat=True)}

    def line(row: Any) -> dict[str, Any]:
        control = UUID(row.target_id) if row.target_type == "control" else None
        task = row.changes.get("task") if row.action == "task.give" else None
        return {
            "id": row.pk,
            "at": row.created_at,
            "who": row.actor_name,
            "action": row.action,
            "about": row.target_label,
            "detail": row.changes,
            "undo_control": control
            if control and control not in undone and row.action != "control.undo"
            else None,
            "undo_task": task if task in tasks else None,
        }

    return {
        "title": festival.title,
        "title_hi": festival.title_hi,
        "stopped": bool(rows) and all(r.paused_at for r in rows),
        "prepare_from": days.prepare_from if days else None,
        "live_from": days.live_from if days else None,
        "ends_at": days.ends_at if days else None,
        "people": [
            {
                **_person(r.member),
                "id": r.pk,
                "member_id": r.member_id,
                "area": r.area,
                "can_call": bool(r.member.phone),
            }
            for r in rows
        ],
        "did": [line(r) for r in did],
    }


class _OwnerView(APIView):
    permission_classes = [IsGlobalAdmin]

    def answer(self, festival: Festival) -> Response:
        return _private(EventAdminTeamSerializer(_team_payload(festival)).data)


class EventAdminsView(_OwnerView):
    @extend_schema(
        operation_id="listEventAdmins",
        summary="The event admins of an event and what they did (site admin only)",
        tags=["Event admins"],
        responses={200: EventAdminTeamSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        return self.answer(_event(slug))

    @extend_schema(
        operation_id="chooseEventAdmin",
        summary="Make a member event admin of this event, or change their area",
        tags=["Event admins"],
        request=ChooseEventAdminSerializer,
        responses={200: EventAdminTeamSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        body = ChooseEventAdminSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        festival, owner = _event(slug), _owner(request)
        try:
            event_admins.choose(
                festival, body.validated_data["member_id"], body.validated_data["area"], owner
            )
        except event_admins.EventAdminError as exc:
            return _refused(exc)
        return self.answer(festival)

    @extend_schema(
        operation_id="stopEventAdmins",
        summary="Stop all event admins of this event at once, or let them go on",
        tags=["Event admins"],
        request=StopEventAdminsSerializer,
        responses={200: EventAdminTeamSerializer},
    )
    def put(self, request: Request, slug: str) -> Response:
        body = StopEventAdminsSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        festival = _event(slug)
        event_admins.stop(festival, body.validated_data["stopped"], _owner(request))
        return self.answer(festival)


class EventAdminView(_OwnerView):
    @extend_schema(
        operation_id="removeEventAdmin",
        summary="Take the role of an event admin away",
        tags=["Event admins"],
        responses={200: EventAdminTeamSerializer},
    )
    def delete(self, request: Request, slug: str, role_id: UUID) -> Response:
        festival = _event(slug)
        event_admins.remove(festival, role_id, _owner(request))
        return self.answer(festival)


class EventAdminCallView(_OwnerView):
    throttle_scope = "control_call"

    def get_throttles(self) -> list[BaseThrottle]:
        return [ScopedRateThrottle()]

    @extend_schema(
        operation_id="callEventAdmin",
        summary="The number of an event admin who does not answer, for this call",
        tags=["Event admins"],
        request=None,
        responses={200: PlayerPhoneSerializer},
    )
    def post(self, request: Request, slug: str, role_id: UUID) -> Response:
        try:
            phone = event_admins.phone_of(_event(slug), role_id, _owner(request))
        except event_admins.EventAdminError as exc:
            return _refused(exc)
        return _private({"phone": phone})


class EventAdminPeopleView(_OwnerView):
    @extend_schema(
        operation_id="findFutureEventAdmin",
        summary="Members who have signed in, by name or village",
        tags=["Event admins"],
        parameters=[OpenApiParameter("q", str)],
        responses={200: FoundPersonSerializer(many=True)},
    )
    def get(self, request: Request, slug: str) -> Response:
        _event(slug)
        rows: list[Any] = [
            _person(p) for p in find(request.query_params.get("q", ""), signed_in=True)
        ]
        return _private(FoundPersonSerializer(rows, many=True).data)


def _owner(request: Request) -> MemberProfile:
    profile = _request_profile(request)
    if profile is None:
        raise Http404
    return profile
