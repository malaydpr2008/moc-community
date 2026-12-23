"""Spec 051, stories 1 and 2: volunteer with one tap, approve quickly."""

from __future__ import annotations

from typing import Any

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle, ScopedRateThrottle
from rest_framework.views import APIView

from accounts.models import MemberProfile
from accounts.permissions import IsAuthenticatedMember
from events.models import Festival
from events.permissions import can_decide_volunteers, can_manage_festival, can_view_festival
from events.serializers_volunteers import (
    DecideVolunteersSerializer,
    GiveTaskSerializer,
    MyVolunteeringSerializer,
    OfferHelpSerializer,
    SwitchControlsSerializer,
    VolunteerGroupSerializer,
    VolunteerListSerializer,
    VolunteerTasksOffSerializer,
)
from events.services import event_admins, volunteer_controls, volunteers
from events.views_intake import _request_profile
from events.views_people import FORBIDDEN, NOT_FOUND, _private


class MyVolunteeringView(APIView):
    throttle_scope = "volunteer"

    def get_permissions(self) -> list[BasePermission]:
        return [AllowAny() if self.request.method == "GET" else IsAuthenticatedMember()]

    def get_throttles(self) -> list[BaseThrottle]:
        return [ScopedRateThrottle()] if self.request.method == "PUT" else []

    @extend_schema(
        operation_id="getMyVolunteering",
        summary="The tasks of an event, and what I offered to do",
        tags=["Volunteers"],
        responses={200: MyVolunteeringSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        if not can_view_festival(profile, festival):
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        return _private(MyVolunteeringSerializer(volunteers.mine(festival, profile)).data)

    @extend_schema(
        operation_id="offerHelp",
        summary="Offer to help with these tasks; no tasks takes the offer back",
        tags=["Volunteers"],
        request=OfferHelpSerializer,
        responses={200: MyVolunteeringSerializer},
    )
    def put(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        assert profile is not None
        if not can_view_festival(profile, festival):
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        body = OfferHelpSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        try:
            volunteers.offer(festival, profile, **body.validated_data)
        except volunteers.VolunteerError as exc:
            return Response({"code": exc.code, "detail": exc.code}, status=exc.http_status)
        return _private(MyVolunteeringSerializer(volunteers.mine(festival, profile)).data)


class _OrganizerView(APIView):
    permission_classes = [IsAuthenticatedMember]
    may = staticmethod(can_manage_festival)

    def allowed(self, request: Request, slug: str) -> tuple[Festival, MemberProfile] | None:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        if profile is None or not type(self).may(profile, festival.id):
            return None
        return festival, profile

    def listed(self, festival: Festival, viewer: MemberProfile) -> Response:
        payload: dict[str, Any] = volunteers.listed(
            festival, viewer, manages=can_manage_festival(viewer, festival.id)
        )
        return _private(VolunteerListSerializer(payload).data)


class _TeamView(_OrganizerView):
    """Also for event admins (ADR 0016)."""

    may = staticmethod(can_decide_volunteers)


class VolunteerListView(_TeamView):
    @extend_schema(
        operation_id="listVolunteers",
        summary="Who wants to help at an event (organizers and event admins)",
        tags=["Volunteers"],
        responses={200: VolunteerListSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        found = self.allowed(request, slug)
        if found is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        return self.listed(*found)


class DecideVolunteersView(_TeamView):
    @extend_schema(
        operation_id="decideVolunteers",
        summary="Approve or decline requests to help, or undo it",
        tags=["Volunteers"],
        request=DecideVolunteersSerializer,
        responses={200: VolunteerListSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        found = self.allowed(request, slug)
        if found is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        body = DecideVolunteersSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        festival, profile = found
        data = body.validated_data
        volunteers.decide(festival, data["ids"], data["decision"], profile)
        return self.listed(festival, profile)


class GiveTaskView(_TeamView):
    @extend_schema(
        operation_id="giveVolunteerTask",
        summary="Approve a volunteer and give them a task with an end, in one step",
        tags=["Volunteers"],
        request=GiveTaskSerializer,
        responses={200: VolunteerListSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        found = self.allowed(request, slug)
        if found is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        body = GiveTaskSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        festival, profile = found
        data = body.validated_data
        try:
            event_admins.give_task(
                festival, data["id"], data["role"], data["module_id"], data["half_day"], profile
            )
        except event_admins.EventAdminError as exc:
            return Response({"code": exc.code, "detail": exc.code}, status=exc.http_status)
        return self.listed(festival, profile)


class SwitchControlsView(_TeamView):
    @extend_schema(
        operation_id="switchVolunteerControls",
        summary="Switch permanent controls of a volunteer on or off; approves them if needed",
        tags=["Volunteers"],
        request=SwitchControlsSerializer,
        responses={200: VolunteerListSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        found = self.allowed(request, slug)
        if found is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        body = SwitchControlsSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        festival, profile = found
        data = body.validated_data
        try:
            volunteer_controls.switch(festival, data["id"], data["on"], data["off"], profile)
        except event_admins.EventAdminError as exc:
            return Response({"code": exc.code, "detail": exc.code}, status=exc.http_status)
        return self.listed(festival, profile)


class TakeTaskView(_TeamView):
    @extend_schema(
        operation_id="takeVolunteerTask",
        summary="Take a task back; the person stays in the team",
        tags=["Volunteers"],
        responses={200: VolunteerListSerializer},
    )
    def delete(self, request: Request, slug: str, task_id: str) -> Response:
        found = self.allowed(request, slug)
        if found is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        event_admins.take_task(found[0], task_id, found[1])  # type: ignore[arg-type]
        return self.listed(*found)


class VolunteerTasksView(_OrganizerView):
    @extend_schema(
        operation_id="setVolunteerTasks",
        summary="Hide tasks nobody is needed for; hiding all closes volunteering",
        tags=["Volunteers"],
        request=VolunteerTasksOffSerializer,
        responses={200: VolunteerListSerializer},
    )
    def put(self, request: Request, slug: str) -> Response:
        found = self.allowed(request, slug)
        if found is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        body = VolunteerTasksOffSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        volunteers.set_tasks_off(found[0], body.validated_data["tasks_off"], found[1])
        return self.listed(*found)


class VolunteerGroupView(_OrganizerView):
    @extend_schema(
        operation_id="setVolunteerGroup",
        summary="Save the link of the volunteers' WhatsApp group; empty removes it",
        tags=["Volunteers"],
        request=VolunteerGroupSerializer,
        responses={200: VolunteerListSerializer},
    )
    def put(self, request: Request, slug: str) -> Response:
        found = self.allowed(request, slug)
        if found is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        body = VolunteerGroupSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        try:
            volunteers.set_group_link(found[0], body.validated_data["link"], found[1])
        except volunteers.VolunteerError as exc:
            return Response({"code": exc.code, "detail": exc.code}, status=exc.http_status)
        return self.listed(*found)
