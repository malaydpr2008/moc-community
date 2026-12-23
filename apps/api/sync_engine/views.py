"""REST API views for Sync Push, Delta Pull, and Admin/Organizer Conflict Review."""

from __future__ import annotations

import threading

from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdminOrOrganizer, IsAuthenticatedMember
from sync_engine.models import SyncConflict
from sync_engine.serializers import (
    ConflictResolveRequestSerializer,
    SyncConflictSerializer,
    SyncPullResponseSerializer,
    SyncPushRequestSerializer,
    SyncPushResponseSerializer,
)
from sync_engine.services import build_pull_delta, process_push_batch, resolve_conflict


class SyncPushView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="syncPushMutations",
        summary="Push up to 50 ordered offline mutations with idempotency and LWW merge",
        tags=["Sync"],
        request=SyncPushRequestSerializer,
        responses={200: SyncPushResponseSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = SyncPushRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        results = process_push_batch(
            request.user.member_profile,
            serializer.validated_data["mutations"],
        )
        return Response({"results": results})


# The first download of a phone is big. Each server process makes one at a time, so that many people
# who open the site together cannot fill its memory or hold up scores and pages. The others are
# asked to come back in a moment, which the phone does by itself.
_one_first_download = threading.BoundedSemaphore(1)


class SyncPullView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="syncPullDelta",
        summary="Pull authorized server changes since cursor respecting field-level privacy",
        tags=["Sync"],
        parameters=[OpenApiParameter(name="since", type=str, required=False)],
        responses={
            200: SyncPullResponseSerializer,
            503: OpenApiResponse(description="Busy with other first downloads; ask again soon"),
        },
    )
    def get(self, request: Request) -> Response:
        since = request.query_params.get("since")
        if since:
            return Response(build_pull_delta(request.user.member_profile, since))
        if not _one_first_download.acquire(blocking=False):
            return Response(
                {"code": "busy", "detail": "Many phones are loading now. Try again in a moment."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
                headers={"Retry-After": "3"},
            )
        try:
            return Response(build_pull_delta(request.user.member_profile, None))
        finally:
            _one_first_download.release()


class ConflictListView(APIView):
    # Strictly global (unscoped) Admin/Organizer: prevents cross-festival notes/PII leaks.
    permission_classes = [IsAdminOrOrganizer]

    @extend_schema(
        operation_id="listSyncConflicts",
        summary="List SyncConflict records (Admin and Organizer only)",
        tags=["Conflicts"],
        parameters=[
            OpenApiParameter(
                name="status",
                type=str,
                required=False,
                enum=["OPEN", "ACCEPTED", "REVERTED", "MANUALLY_EDITED", "ALL"],
            ),
            OpenApiParameter(name="entity_type", type=str, required=False),
        ],
        responses={200: SyncConflictSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        status_filter = (request.query_params.get("status") or "OPEN").upper()
        entity_type = (request.query_params.get("entity_type") or "").strip()

        qs = SyncConflict.objects.select_related("incoming_actor", "reviewed_by").all()
        if status_filter != "ALL":
            qs = qs.filter(resolution_status=status_filter)
        if entity_type:
            qs = qs.filter(entity_type=entity_type)
        return Response(SyncConflictSerializer(qs, many=True).data)


class ConflictResolveView(APIView):
    # Strictly global (unscoped) Admin/Organizer: prevents cross-festival notes/PII access.
    permission_classes = [IsAdminOrOrganizer]

    @extend_schema(
        operation_id="resolveSyncConflict",
        summary="Resolve an OPEN SyncConflict via ACCEPTED, REVERTED, or MANUALLY_EDITED",
        tags=["Conflicts"],
        request=ConflictResolveRequestSerializer,
        responses={200: SyncConflictSerializer},
    )
    def post(self, request: Request, conflict_id: str) -> Response:
        conflict = get_object_or_404(SyncConflict, pk=conflict_id)
        serializer = ConflictResolveRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            resolved = resolve_conflict(
                conflict=conflict,
                reviewer=request.user.member_profile,
                action=serializer.validated_data["action"],
                manual_overrides=serializer.validated_data["manual_overrides"],
            )
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(SyncConflictSerializer(resolved).data)
