"""Spec 064: photos of participants. Looking is for everybody, adding for whoever is signed in."""

from __future__ import annotations

from uuid import UUID

from django.db.models.fields.files import FieldFile
from django.http import FileResponse, HttpResponse, HttpResponseNotModified
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.permissions import IsAuthenticatedMember
from events.models import EntryPhoto, Festival
from events.permissions import can_post_notice, can_view_festival
from events.serializers_photos import (
    GalleryPhotoSerializer,
    PersonPhotosSerializer,
    PhotoAddedSerializer,
    PhotoAddSerializer,
    PhotoChoiceSerializer,
    PhotoDecideSerializer,
    PhotoDeskSerializer,
    PhotoStopSerializer,
)
from events.services import entry_photos, front_photos
from events.views_intake import _request_profile
from events.views_people import FORBIDDEN, NOT_FOUND, _private

# A removed or hidden photo is nowhere longer than this (FR-009).
KEEP_SECONDS = 60


def public_picture(request: Request, file: FieldFile, tag: str) -> Response | HttpResponse:
    """A photo that everybody may see (ADR 0026, 0027). Whether they still may is asked before this,
    each time a browser wants it again."""
    response: HttpResponse
    if request.headers.get("If-None-Match") == tag:
        response = HttpResponseNotModified()  # The picture of an id never changes.
    else:
        try:
            opened = file.open("rb")
        except OSError:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        response = FileResponse(opened, content_type="image/jpeg")
    response["ETag"] = tag
    response["Cache-Control"] = f"private, max-age={KEEP_SECONDS}, must-revalidate"
    response["X-Content-Type-Options"] = "nosniff"
    return response


def _refused(exc: entry_photos.PhotoError) -> Response:
    return Response({"code": exc.code, "detail": exc.code}, status=exc.http_status)


def _event(request: Request, slug: str) -> Festival | None:
    festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
    return festival if can_view_festival(_request_profile(request), festival) else None


def _photo(request: Request, photo_id: UUID) -> EntryPhoto | None:
    """None is one answer for "not there" and "not for you"."""
    photo = (
        EntryPhoto.objects.select_related(
            "registration__category__module__festival", "registration__member", "registration__team"
        )
        .filter(pk=photo_id)
        .first()
    )
    if photo is None:
        return None
    festival = photo.registration.category.module.festival
    return photo if can_view_festival(_request_profile(request), festival) else None


class PersonPhotosView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getPersonPhotos",
        summary="The photos of what a person does on a stage",
        tags=["Photos"],
        responses={200: PersonPhotosSerializer},
    )
    def get(self, request: Request, slug: str, number: str) -> Response:
        festival = _event(request, slug)
        if festival is None:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        try:
            found = entry_photos.of_person(festival, number, _request_profile(request))
        except entry_photos.PhotoError as exc:
            return _refused(exc)
        return _private(PersonPhotosSerializer(found).data)


class EntryPhotoAddView(APIView):
    permission_classes = [IsAuthenticatedMember]
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "photo_add"

    @extend_schema(
        operation_id="addEntryPhoto",
        summary="Add one photo; it is shown at once",
        tags=["Photos"],
        request={"multipart/form-data": PhotoAddSerializer},
        responses={201: PhotoAddedSerializer, 200: PhotoAddedSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival, profile = _event(request, slug), _request_profile(request)
        if festival is None:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        if profile is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        body = PhotoAddSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        try:
            photo, new = entry_photos.add(
                festival, profile, data["id"], data["entry"], data["photo"]
            )
        except entry_photos.PhotoError as exc:
            return _refused(exc)
        return _private({"id": photo.pk}, 201 if new else 200)


class EntryPhotoView(APIView):
    def get_permissions(self) -> list[BasePermission]:
        return [AllowAny() if self.request.method == "GET" else IsAuthenticatedMember()]

    @extend_schema(
        operation_id="getEntryPhoto",
        summary="One photo",
        tags=["Photos"],
        parameters=[OpenApiParameter("size", str, enum=["small"], description="640 px")],
        responses={(200, "image/jpeg"): OpenApiResponse(response=OpenApiTypes.BINARY)},
    )
    def get(self, request: Request, photo_id: UUID) -> Response | HttpResponse:
        photo = _photo(request, photo_id)
        if photo is None or not entry_photos.may_see(_request_profile(request), photo):
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        small = request.query_params.get("size") == "small"
        tag = f'"{photo.pk.hex}{"-s" if small else ""}"'
        return public_picture(request, photo.photo_small if small else photo.photo, tag)

    @extend_schema(
        operation_id="removeEntryPhoto",
        summary="Remove a photo for good: the participant, whoever added it, or an admin",
        tags=["Photos"],
        responses={204: None},
    )
    def delete(self, request: Request, photo_id: UUID) -> Response:
        photo, profile = _photo(request, photo_id), _request_profile(request)
        if photo is None:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        if profile is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        try:
            entry_photos.remove(photo, profile)
        except entry_photos.PhotoError as exc:
            return _refused(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class EntryPhotoReportView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "photo_report"

    @extend_schema(
        operation_id="reportEntryPhoto",
        summary="Something is wrong with this photo: it is hidden until an admin has looked",
        tags=["Photos"],
        request=None,
        responses={204: None},
    )
    def post(self, request: Request, photo_id: UUID) -> Response:
        photo = _photo(request, photo_id)
        if photo is None or not entry_photos.may_see(_request_profile(request), photo):
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        entry_photos.report(photo.pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class EntryPhotoDecideView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="decideEntryPhoto",
        summary="Show, hide or move a photo (admins)",
        tags=["Photos"],
        request=PhotoDecideSerializer,
        responses={200: PhotoDeskSerializer},
    )
    def post(self, request: Request, photo_id: UUID) -> Response:
        photo, profile = _photo(request, photo_id), _request_profile(request)
        if photo is None:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        festival = photo.registration.category.module.festival
        if profile is None or not can_post_notice(profile, festival.pk):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        body = PhotoDecideSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        try:
            entry_photos.decide(photo.pk, data["decision"], profile, data.get("entry"))
        except entry_photos.PhotoError as exc:
            return _refused(exc)
        return _private(PhotoDeskSerializer(entry_photos.desk(festival)).data)


def _for_admins(request: Request, slug: str) -> Festival | Response:
    festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
    if not can_post_notice(_request_profile(request), festival.pk):
        return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
    return festival


class PhotoDeskView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getPhotoDesk",
        summary="Reported and hidden photos, and where none may be added (admins)",
        tags=["Photos"],
        responses={200: PhotoDeskSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = _for_admins(request, slug)
        if isinstance(festival, Response):
            return festival
        return _private(PhotoDeskSerializer(entry_photos.desk(festival)).data)


class PhotoStopView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="stopPhotos",
        summary="Stop or allow photos of the event, a programme, an entry, or by one person",
        tags=["Photos"],
        request=PhotoStopSerializer,
        responses={200: PhotoDeskSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival, profile = _for_admins(request, slug), _request_profile(request)
        if isinstance(festival, Response):
            return festival
        assert profile is not None
        body = PhotoStopSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        try:
            entry_photos.set_stop(festival, data["kind"], data.get("target"), data["on"], profile)
        except entry_photos.PhotoError as exc:
            return _refused(exc)
        return _private(PhotoDeskSerializer(entry_photos.desk(festival)).data)


class PhotoGalleryView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="listGalleryPhotos",
        summary="The photos of the event that an admin or a journalist took or chose, newest first",
        tags=["Photos"],
        responses={200: GalleryPhotoSerializer(many=True)},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = _event(request, slug)
        if festival is None:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        return _private(GalleryPhotoSerializer(front_photos.gallery(festival), many=True).data)


class PhotoChoicesView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="listPhotoChoices",
        summary="Everybody on a stage, to choose whose photos to see or to take",
        tags=["Photos"],
        responses={200: PhotoChoiceSerializer(many=True)},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = _event(request, slug)
        if festival is None:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        return _private(PhotoChoiceSerializer(entry_photos.choices(festival), many=True).data)
