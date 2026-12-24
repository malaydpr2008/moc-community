"""Spec 062: who is on stage now. For the scorer of the programme and the admins."""

from __future__ import annotations

from uuid import UUID

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAuthenticatedMember
from events.models import Festival
from events.serializers_stage import StageProgrammeSerializer, StageTapSerializer
from events.services import stage
from events.views_intake import _request_profile
from events.views_people import FORBIDDEN, _private


def _refused(exc: stage.StageError) -> Response:
    return Response({"code": exc.code, "detail": exc.code}, status=exc.http_status)


class StageProgrammeView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getStageProgramme",
        summary="Everybody on the list of a stage programme, and who is on stage now",
        tags=["Stage"],
        responses={200: StageProgrammeSerializer},
    )
    def get(self, request: Request, slug: str, category_id: UUID) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        member = _request_profile(request)
        try:
            programme = stage.find(festival, category_id)
        except stage.StageError as exc:
            return _refused(exc)
        if member is None or not stage.may_see(member, programme):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        return _private(StageProgrammeSerializer(stage.page(programme, member)).data)

    @extend_schema(
        operation_id="tapStageProgramme",
        summary="Start, on stage, done, back, over, open again",
        tags=["Stage"],
        request=StageTapSerializer,
        responses={200: StageProgrammeSerializer},
    )
    def post(self, request: Request, slug: str, category_id: UUID) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        member = _request_profile(request)
        if member is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        body = StageTapSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        tap = body.validated_data
        try:
            stage.act(festival, category_id, member, tap["action"], tap.get("entry_id"))
        except stage.StageError as exc:
            return _refused(exc)
        programme = stage.find(festival, category_id)
        return _private(StageProgrammeSerializer(stage.page(programme, member)).data)
