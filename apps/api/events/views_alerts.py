"""Spec 056: what concerns me now, and the rights of a person (site admin only)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.models import MemberProfile
from accounts.permissions import IsAuthenticatedMember, IsGlobalAdmin
from events.serializers_alerts import (
    AccessListSerializer,
    MyAlertsSerializer,
    PersonAccessSerializer,
    SwitchRightSerializer,
)
from events.services import access, my_alerts
from events.services.current import current_festival
from events.services.event_admins import EventAdminError
from events.views_control import _event, _owner, _refused, needs_count
from events.views_people import _private


def _needs(member: MemberProfile) -> int:
    festival = current_festival()
    if festival is None:
        return 0
    return needs_count(festival, member, timezone.now(), own_match=False) or 0


class MyAlertsView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="listMyAlerts",
        summary="What concerns me right now; empty for whoever only watches",
        tags=["Alerts"],
        responses={200: MyAlertsSerializer},
    )
    def get(self, request: Request) -> Response:
        member = _owner(request)
        payload: Any = my_alerts.alerts_for(member, needs=_needs(member))
        return _private(MyAlertsSerializer(payload).data)


class _AccessView(APIView):
    permission_classes = [IsGlobalAdmin]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "control_people"


class AccessListView(_AccessView):
    @extend_schema(
        operation_id="listAccess",
        summary="Who waits for an answer and who has which rights, or a search (site admin only)",
        tags=["Alerts"],
        parameters=[OpenApiParameter("q", str)],
        responses={200: AccessListSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        text = request.query_params.get("q", "")
        payload: Any = access.listed(_event(slug), text, _owner(request))
        return _private(AccessListSerializer(payload).data)


class AccessPersonView(_AccessView):
    @extend_schema(
        operation_id="switchRight",
        summary="Give or take one right of a person (site admin only)",
        tags=["Alerts"],
        request=SwitchRightSerializer,
        responses={200: PersonAccessSerializer},
    )
    def post(self, request: Request, slug: str, member_id: UUID) -> Response:
        body = SwitchRightSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        festival, actor, data = _event(slug), _owner(request), body.validated_data
        try:
            access.switch(festival, member_id, data["right"], data["on"], data["area"], actor)
            payload: Any = access.one(festival, member_id, actor)
        except EventAdminError as exc:
            return _refused(exc)
        return _private(PersonAccessSerializer(payload).data)
