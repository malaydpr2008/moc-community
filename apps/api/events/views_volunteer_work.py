"""Spec 055 story 4: the record of volunteers. Only site admins, and never kept anywhere else."""

from __future__ import annotations

from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import VolunteerWork
from accounts.permissions import IsGlobalAdmin
from events.services import volunteer_work
from events.views_people import XLSX_CONTENT_TYPE, _private


class VolunteerWorkLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = VolunteerWork
        fields = [
            "id",
            "work",
            "event_name",
            "event_name_hi",
            "game_name",
            "game_name_hi",
            "what",
            "points",
            "undone",
            "done_at",
        ]


class VolunteerRecordSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField(allow_blank=True)
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)
    points = serializers.IntegerField()
    scored = serializers.IntegerField()
    live = serializers.IntegerField()
    started = serializers.IntegerField()
    performances = serializers.IntegerField()
    news = serializers.IntegerField()
    taken_over = serializers.IntegerField()
    last_at = serializers.DateTimeField()
    lines = VolunteerWorkLineSerializer(many=True)


class VolunteerRecordView(APIView):
    permission_classes = [IsGlobalAdmin]

    @extend_schema(
        operation_id="getVolunteerRecord",
        summary="What each volunteer did, for site admins only",
        tags=["Admin"],
        responses={200: VolunteerRecordSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        return _private(VolunteerRecordSerializer(volunteer_work.people(), many=True).data)


class VolunteerRecordSheetView(APIView):
    permission_classes = [IsGlobalAdmin]

    @extend_schema(
        operation_id="getVolunteerRecordSheet",
        summary="The same record as a sheet (.xlsx)",
        tags=["Admin"],
        responses={(200, XLSX_CONTENT_TYPE): bytes},
    )
    def get(self, request: Request) -> HttpResponse:
        response = HttpResponse(volunteer_work.sheet(), content_type=XLSX_CONTENT_TYPE)
        response["Content-Disposition"] = 'attachment; filename="volunteer-record.xlsx"'
        response["Cache-Control"] = "private, no-store"
        return response
