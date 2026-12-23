"""Spec 041: plan the days. Only whoever manages the event."""

from __future__ import annotations

from typing import Any

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import MemberProfile
from accounts.permissions import IsAuthenticatedMember
from events.models import Festival
from events.permissions import can_manage_festival
from events.serializers_plan import DayPlanSerializer, PlanSettingsSerializer
from events.services import day_plan
from events.views_intake import _request_profile
from events.views_people import FORBIDDEN, _private


class DayPlanView(APIView):
    permission_classes = [IsAuthenticatedMember]

    def allowed(self, request: Request, slug: str) -> tuple[Festival, MemberProfile] | None:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        if profile is None or not can_manage_festival(profile, festival.pk):
            return None
        return festival, profile

    def answer(self, make: Any) -> Response:
        try:
            return _private(DayPlanSerializer(make()).data)
        except day_plan.PlanError as exc:
            return Response({"code": exc.code, "detail": exc.code}, status=exc.http_status)

    def chosen(self, request: Request) -> dict[str, Any]:
        body = PlanSettingsSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        return body.validated_data

    @extend_schema(
        operation_id="getDayPlan",
        summary="The plan with the last settings, and clashes in the saved schedule",
        tags=["Schedule & Live"],
        responses={200: DayPlanSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        found = self.allowed(request, slug)
        if found is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        return self.answer(lambda: day_plan.propose(found[0]))

    @extend_schema(
        operation_id="tryDayPlan",
        summary="The plan with other settings; keeps the settings, not the plan",
        tags=["Schedule & Live"],
        request=PlanSettingsSerializer,
        responses={200: DayPlanSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        found = self.allowed(request, slug)
        if found is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        chosen = self.chosen(request)
        return self.answer(lambda: day_plan.propose(found[0], chosen))

    @extend_schema(
        operation_id="saveDayPlan",
        summary="Make this plan the schedule of the event",
        tags=["Schedule & Live"],
        request=PlanSettingsSerializer,
        responses={200: DayPlanSerializer},
    )
    def put(self, request: Request, slug: str) -> Response:
        found = self.allowed(request, slug)
        if found is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        chosen = self.chosen(request)
        return self.answer(lambda: day_plan.save(found[0], chosen, found[1]))
