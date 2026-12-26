"""Spec 076: import and export of games, groups, teams and people, for site admins."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.models import MemberProfile
from accounts.permissions import IsAuthenticatedMember
from core.files import MAX_BYTES, FileError
from events.models import Festival
from events.permissions import can_manage_festival
from events.serializers_files import (
    LANGUAGES,
    FileCheckSerializer,
    FileNotSavedSerializer,
    FileSavedSerializer,
    FileSaveSerializer,
    FileUploadSerializer,
)
from events.services.files import takeout, writing
from events.services.files.bring import NotSaved, Source, check_file, save_file
from events.services.files.guide import guide_for
from events.views_intake import _request_profile
from events.views_people import _private

LANG = OpenApiParameter("lang", str, enum=LANGUAGES, description="For headings and fixed words.")
KIND = OpenApiParameter(
    "kind", str, OpenApiParameter.PATH, enum=list(writing.CONTENT_TYPES), description="The file."
)
FILE = {
    (200, writing.CONTENT_TYPES["xlsx"]): OpenApiTypes.BINARY,
    (200, "text/csv"): OpenApiTypes.BINARY,
    (200, "text/markdown"): OpenApiTypes.BINARY,
}


class _OfAnEvent(APIView):
    permission_classes: list[type[BasePermission]] = [IsAuthenticatedMember]

    def festival(self, slug: str) -> Festival:
        """The event, for somebody who may manage it."""
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        if not can_manage_festival(self.profile, festival.id):
            raise PermissionDenied({"code": "forbidden", "detail": "forbidden"})
        return festival

    @property
    def profile(self) -> MemberProfile | None:
        return _request_profile(self.request)

    @property
    def lang(self) -> str:
        return "hi" if self.request.query_params.get("lang") == "hi" else "en"

    def id_of(self, name: str) -> UUID | None:
        raw = self.request.query_params.get(name)
        try:
            return UUID(raw) if raw else None
        except ValueError:
            raise NotFound({"code": "not_found", "detail": "not_found"}) from None


def _file(content: bytes, name: str, kind: str) -> HttpResponse:
    response = HttpResponse(content, content_type=writing.CONTENT_TYPES[kind])
    response["Content-Disposition"] = f'attachment; filename="{name}.{kind}"'
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


def _written(table: takeout.Table, festival: Festival, kind: str, lang: str) -> bytes:
    if kind == "xlsx":
        return writing.excel(table, lang)
    if kind == "csv":
        return writing.comma_text(table, lang)
    if kind == "md":
        return writing.headed_text(table, festival, lang)
    raise NotFound({"code": "not_found", "detail": "not_found"})


# --- Bringing a file in ---------------------------------------------------------------------------


class _Upload(_OfAnEvent):
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "files"

    def source(self, given: dict[str, Any]) -> Source:
        upload = given.get("file")
        return Source(
            name=(upload.name or "") if upload is not None else "",
            content=upload.read(MAX_BYTES + 1) if upload is not None else b"",
            text=given.get("text") or "",
            game_id=str(given.get("game") or ""),
        )


def _cannot_read(exc: FileError) -> Response:
    return _private(
        {"code": exc.code, "detail": exc.code, **exc.params}, status.HTTP_400_BAD_REQUEST
    )


class FestivalFileCheckView(_Upload):
    @extend_schema(
        operation_id="checkFile",
        summary="What a file or pasted text would do; nothing is saved",
        tags=["Import and export"],
        request={"multipart/form-data": FileUploadSerializer},
        responses={200: FileCheckSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = self.festival(slug)
        form = FileUploadSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        given = form.validated_data
        try:
            check = check_file(
                festival,
                self.source(given),
                actor=self.profile,
                answers=given.get("answers"),
                lang=given["lang"],
            )
        except FileError as exc:
            return _cannot_read(exc)
        return _private(FileCheckSerializer(check).data)


class FestivalFilesView(_Upload):
    @extend_schema(
        operation_id="saveFile",
        summary="Save what a check has shown",
        tags=["Import and export"],
        request={"multipart/form-data": FileSaveSerializer},
        responses={200: FileSavedSerializer, 409: FileNotSavedSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = self.festival(slug)
        form = FileSaveSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        given = form.validated_data
        try:
            saved = save_file(
                festival,
                self.source(given),
                actor=self.profile,
                seal=given["seal"],
                answers=given.get("answers"),
                lang=given["lang"],
            )
        except FileError as exc:
            return _cannot_read(exc)
        except NotSaved as exc:
            answer = {"code": exc.code, "detail": exc.code, "check": exc.check}
            return _private(FileNotSavedSerializer(answer).data, status.HTTP_409_CONFLICT)
        return _private(FileSavedSerializer(saved).data)


# --- Taking a file out ----------------------------------------------------------------------------


class FestivalFileEntriesView(_OfAnEvent):
    @extend_schema(
        operation_id="downloadEntriesFile",
        summary="The entries of an event, one line for each person",
        tags=["Import and export"],
        parameters=[
            KIND,
            LANG,
            OpenApiParameter(
                "for", str, enum=["all", "staff"], description="Private details only for staff."
            ),
            OpenApiParameter("hindi", bool, description="Also the names in Hindi."),
            OpenApiParameter("game", OpenApiTypes.UUID),
            OpenApiParameter("group", OpenApiTypes.UUID),
        ],
        responses=FILE,
    )
    def get(self, request: Request, slug: str, kind: str) -> HttpResponse:
        festival = self.festival(slug)
        staff = request.query_params.get("for") == "staff"
        table = takeout.entries(
            festival,
            staff=staff,
            hindi=request.query_params.get("hindi") in ("1", "true"),
            game=self.id_of("game"),
            group=self.id_of("group"),
            lang=self.lang,
        )
        name = f"{festival.slug}-entries{'-staff' if staff else ''}"
        return _file(_written(table, festival, kind, self.lang), name, kind)


class FestivalFileGamesView(_OfAnEvent):
    @extend_schema(
        operation_id="downloadGamesFile",
        summary="The games and groups of an event with their settings",
        tags=["Import and export"],
        parameters=[KIND, LANG, OpenApiParameter("game", OpenApiTypes.UUID)],
        responses=FILE,
    )
    def get(self, request: Request, slug: str, kind: str) -> HttpResponse:
        festival = self.festival(slug)
        table = takeout.games(festival, game=self.id_of("game"), lang=self.lang)
        written = _written(table, festival, kind, self.lang)
        return _file(written, f"{festival.slug}-games", kind)


class FestivalFileEmptyView(_OfAnEvent):
    @extend_schema(
        operation_id="downloadEmptySheet",
        summary="An empty sheet with the event's games and groups to choose from",
        tags=["Import and export"],
        parameters=[LANG],
        responses={(200, writing.CONTENT_TYPES["xlsx"]): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, slug: str) -> HttpResponse:
        festival = self.festival(slug)
        return _file(writing.empty_sheet(festival, self.lang), f"{festival.slug}-empty", "xlsx")


class FestivalFileGuideView(_OfAnEvent):
    @extend_schema(
        operation_id="downloadFilesGuide",
        summary="For an AI model: how to write files for this event",
        tags=["Import and export"],
        responses={(200, "text/markdown"): OpenApiTypes.STR},
    )
    def get(self, request: Request, slug: str) -> HttpResponse:
        festival = self.festival(slug)
        return _file(guide_for(festival).encode(), f"{festival.slug}-guide-for-ai", "md")
