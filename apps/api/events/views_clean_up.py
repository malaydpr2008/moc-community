"""Deleting an event and starting fresh: Admins only (ADR 0011)."""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.generics import get_object_or_404
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsGlobalAdmin
from events.models import EventCategory, Festival
from events.serializers_clean_up import (
    CleanUpPreviewSerializer,
    DeleteEventSerializer,
    EmptyListsPreviewSerializer,
    EmptyListsQuerySerializer,
    EmptyListsSerializer,
    FreshStartQuerySerializer,
    FreshStartSerializer,
    PracticeEventSerializer,
)
from events.services import clean_up, empty_lists, practice
from events.views_people import _private


def _refused(error: clean_up.CleanUpError) -> Response:
    return Response({"code": error.code, "detail": error.code}, status=error.http_status)


def _event(slug: str) -> Festival:
    return get_object_or_404(Festival, slug=slug, is_casual_bucket=False)


class EventDeleteView(APIView):
    permission_classes = [IsGlobalAdmin]

    @extend_schema(
        operation_id="previewEventDelete",
        summary="What deleting this event takes along (Admin)",
        tags=["Admin"],
        responses={200: CleanUpPreviewSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        return Response(clean_up.preview_event(_event(slug)))

    @extend_schema(
        operation_id="deleteEvent",
        summary="Delete an event with its games, entries, results and its own people (Admin)",
        tags=["Admin"],
        request=DeleteEventSerializer,
        responses={200: CleanUpPreviewSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        body = DeleteEventSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        try:
            gone = clean_up.delete_event(
                _event(slug), actor=request.user.member_profile, **body.validated_data
            )
        except clean_up.CleanUpError as error:
            return _refused(error)
        return Response(gone, status=status.HTTP_200_OK)


class EmptyListsView(APIView):
    """Spec 077: after a wrong file. The games, the groups and their rules stay."""

    permission_classes = [IsGlobalAdmin]

    @staticmethod
    def _place(slug: str, asked: dict[str, Any]) -> Festival:
        """The event, if the game or the group is one of it."""
        festival = _event(slug)
        if asked["game"] is not None:
            get_object_or_404(festival.modules, pk=asked["game"])
        if asked["group"] is not None:
            get_object_or_404(EventCategory, pk=asked["group"], module__festival=festival)
        return festival

    @extend_schema(
        operation_id="previewEmptyLists",
        summary="What goes with all names of a group, a game or the whole event (Admin)",
        tags=["Admin"],
        parameters=[EmptyListsQuerySerializer],
        responses={200: EmptyListsPreviewSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        query = EmptyListsQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        asked = dict(query.validated_data)
        return _private(empty_lists.preview(self._place(slug, asked), **asked))

    @extend_schema(
        operation_id="emptyLists",
        summary="Remove all names of a group, a game or the whole event (Admin)",
        tags=["Admin"],
        request=EmptyListsSerializer,
        responses={200: EmptyListsPreviewSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        body = EmptyListsSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        asked = dict(body.validated_data)
        festival = self._place(slug, asked)
        try:
            gone = empty_lists.empty(festival, actor=request.user.member_profile, **asked)
        except clean_up.CleanUpError as error:
            return _refused(error)
        return _private(gone)


class FreshStartView(APIView):
    permission_classes = [IsGlobalAdmin]

    @extend_schema(
        operation_id="previewFreshStart",
        summary="What a fresh start deletes, keeping one event (Admin)",
        tags=["Admin"],
        parameters=[FreshStartQuerySerializer],
        responses={200: CleanUpPreviewSerializer},
    )
    def get(self, request: Request) -> Response:
        query = FreshStartQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        asked = dict(query.validated_data)
        keep = _event(asked.pop("keep"))
        actor = request.user.member_profile
        return Response(clean_up.preview_fresh_start(keep, actor=actor, **asked))

    @extend_schema(
        operation_id="freshStart",
        summary="Delete entries, results, teams, other events and cards without account (Admin)",
        tags=["Admin"],
        request=FreshStartSerializer,
        responses={200: CleanUpPreviewSerializer},
    )
    def post(self, request: Request) -> Response:
        body = FreshStartSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        asked = dict(body.validated_data)
        keep = _event(asked.pop("keep"))
        try:
            gone = clean_up.fresh_start(keep, actor=request.user.member_profile, **asked)
        except clean_up.CleanUpError as error:
            return _refused(error)
        return Response(gone)


class PracticeEventView(APIView):
    """Spec 054 story 5. Made again as often as wanted; it never touches the real event."""

    permission_classes = [IsGlobalAdmin]

    @extend_schema(
        operation_id="getPracticeEvent",
        summary="The hidden practice event, if there is one (Admin)",
        tags=["Admin"],
        responses={200: PracticeEventSerializer},
    )
    def get(self, request: Request) -> Response:
        return Response(PracticeEventSerializer(practice.summary()).data)

    @extend_schema(
        operation_id="makePracticeEvent",
        summary="Make the practice event, or fill it again from the start (Admin)",
        tags=["Admin"],
        request=None,
        responses={200: PracticeEventSerializer},
    )
    def post(self, request: Request) -> Response:
        practice.make(request.user.member_profile)
        return Response(PracticeEventSerializer(practice.summary()).data)

    @extend_schema(
        operation_id="removePracticeEvent",
        summary="Remove the practice event with its made-up people (Admin)",
        tags=["Admin"],
        responses={200: PracticeEventSerializer},
    )
    def delete(self, request: Request) -> Response:
        practice.remove(request.user.member_profile)
        return Response(PracticeEventSerializer(practice.summary()).data)
