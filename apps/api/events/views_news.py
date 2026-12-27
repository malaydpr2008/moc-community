"""Spec 013 story 7, spec 080: write news, look at it, post it, read it."""

from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from django.db.models.fields.files import FieldFile
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle, ScopedRateThrottle
from rest_framework.views import APIView

from accounts.models import MemberProfile
from accounts.permissions import IsAuthenticatedMember
from events.models import Festival, NewsKind, NewsPhoto, NewsPost, PunchLine
from events.permissions import can_post_notice, can_send_news, can_view_festival
from events.serializers_news import (
    NewsCaptionSerializer,
    NewsChangeSerializer,
    NewsDecideSerializer,
    NewsDeskPostSerializer,
    NewsDeskSerializer,
    NewsFirstPhotoSerializer,
    NewsMorePhotoSerializer,
    NewsPageSerializer,
    NewsPeopleSerializer,
    NewsPinSerializer,
    NewsPostSerializer,
    NewsReadSerializer,
    NewsSendSerializer,
    NewsWritingSerializer,
    PunchLineChangeSerializer,
    PunchLineNewSerializer,
    PunchLineSerializer,
)
from events.services import news, news_facts, news_photos
from events.views_intake import _request_profile
from events.views_people import FORBIDDEN, NOT_FOUND, _private
from events.views_photos import public_picture

SLUG = re.compile(r"[-\w]{1,100}", re.ASCII)
SMALL = OpenApiParameter("size", str, enum=["small"], description="640 px")
PICTURE = {(200, "image/jpeg"): OpenApiResponse(response=OpenApiTypes.BINARY)}


def _refused(exc: news.NewsError) -> Response:
    return Response({"code": exc.code, "detail": exc.code}, status=exc.http_status)


def _event(slug: str) -> Festival:
    return get_object_or_404(Festival, slug=slug, is_casual_bucket=False)


def _post(post_id: UUID) -> NewsPost:
    return get_object_or_404(NewsPost.objects.select_related("festival"), pk=post_id)


def _checked(serializer: Any, data: Any) -> dict[str, Any]:
    body = serializer(data=data)
    body.is_valid(raise_exception=True)
    return dict(body.validated_data)


# ---- An event ----------------------------------------------------------------------------------


class FestivalNewsView(APIView):
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    throttle_scope = "news_send"

    def get_permissions(self) -> list[BasePermission]:
        return [AllowAny() if self.request.method == "GET" else IsAuthenticatedMember()]

    def get_throttles(self) -> list[BaseThrottle]:
        return [ScopedRateThrottle()] if self.request.method == "POST" else []

    @extend_schema(
        operation_id="listNews",
        summary="The news of an event, newest first",
        tags=["News"],
        parameters=[
            OpenApiParameter("page", int, description="From 1."),
            OpenApiParameter("kind", str, enum=NewsKind.values, description="Only this kind."),
            OpenApiParameter("game", str, description="Only about this game: its short name."),
        ],
        responses={200: NewsPageSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = _event(slug)
        if not can_view_festival(_request_profile(request), festival):
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        asked = request.query_params
        page = asked.get("page", "1")
        kind, game = asked.get("kind", ""), asked.get("game", "")
        payload = news.page(
            festival,
            min(max(int(page), 1), 10_000) if page.isdecimal() else 1,
            kind=kind if kind in NewsKind.values else "",
            game=game if SLUG.fullmatch(game) else "",
        )
        return Response(NewsPageSerializer(payload).data)

    @extend_schema(
        operation_id="sendNews",
        summary="Send news: what it is about, a photo, a ready line, and words if wanted",
        tags=["News"],
        request={"multipart/form-data": NewsSendSerializer},
        responses={201: NewsPostSerializer, 200: NewsPostSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival, profile = _event(slug), _request_profile(request)
        if profile is None or not can_send_news(profile, festival.pk):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        data = _checked(NewsSendSerializer, request.data)
        photo = data.pop("photo", None)
        try:
            post, new = news.send(festival, profile, data, photo)
        except news.NewsError as exc:
            return _refused(exc)
        return _private(
            NewsPostSerializer(news.shown(post)).data,
            status.HTTP_201_CREATED if new else status.HTTP_200_OK,
        )


class NewsWritingView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getNewsWriting",
        summary="What news can be about, with the story written already, and the ready lines",
        tags=["News"],
        parameters=[
            OpenApiParameter(name, UUID, description=f"Start with the story about this {name}.")
            for name in ("match", "group", "photo")
        ],
        responses={200: NewsWritingSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival, profile = _event(slug), _request_profile(request)
        if profile is None or not can_send_news(profile, festival.pk):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        asked = {}
        for name in ("match", "group", "photo"):
            try:
                asked[name] = UUID(request.query_params.get(name, ""))
            except ValueError:
                continue
        return _private(NewsWritingSerializer(news.writing(festival, profile, asked)).data)


class NewsPeopleView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="findNewsPeople",
        summary="Participants by name or village, for news about one of them",
        tags=["News"],
        parameters=[OpenApiParameter("q", str, required=True)],
        responses={200: NewsPeopleSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival, profile = _event(slug), _request_profile(request)
        if profile is None or not can_send_news(profile, festival.pk):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        search = request.query_params.get("q", "")[:80].replace("\x00", "")
        return _private(NewsPeopleSerializer(news.people(festival, search)).data)


class NewsDeskView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getNewsDesk",
        summary="Organizers: all news of the event. Others: the news they sent",
        tags=["News"],
        responses={200: NewsDeskSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival, profile = _event(slug), _request_profile(request)
        if profile is None or not can_send_news(profile, festival.pk):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        return _private(NewsDeskSerializer(news.desk(festival, profile)).data)


# ---- One story ---------------------------------------------------------------------------------


class NewsPostView(APIView):
    def get_permissions(self) -> list[BasePermission]:
        return [AllowAny() if self.request.method == "GET" else IsAuthenticatedMember()]

    @extend_schema(
        operation_id="getNewsPost",
        summary="One posted story, with its photos and the facts of now",
        tags=["News"],
        responses={200: NewsReadSerializer},
    )
    def get(self, request: Request, post_id: UUID) -> Response:
        post = _post(post_id)
        visible = can_view_festival(_request_profile(request), post.festival)
        if post.state != NewsPost.State.POSTED or not visible:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        return Response(NewsReadSerializer(news_facts.cached(post)).data)

    @extend_schema(
        operation_id="changeNews",
        summary="Correct words, or choose who sees the photos",
        tags=["News"],
        request=NewsChangeSerializer,
        responses={200: NewsDeskSerializer},
    )
    def patch(self, request: Request, post_id: UUID) -> Response:
        post, profile = _post(post_id), _request_profile(request)
        if profile is None or not news.rights_of(profile, post.festival_id).change(post):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        data = _checked(NewsChangeSerializer, request.data)
        version = data.pop("version")
        try:
            news.change(post, data, version, profile)
        except news.NewsError as exc:
            return _refused(exc)
        return _private(NewsDeskSerializer(news.desk(post.festival, profile)).data)


class NewsDecideView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="decideNews",
        summary="Post, refuse, take down or show again. Whoever sent it can take it back",
        tags=["News"],
        request=NewsDecideSerializer,
        responses={200: NewsDeskSerializer},
    )
    def post(self, request: Request, post_id: UUID) -> Response:
        post, profile = _post(post_id), _request_profile(request)
        data = _checked(NewsDecideSerializer, request.data)
        rights = news.rights_of(profile, post.festival_id)
        if profile is None or not rights.decide(post, data["decision"]):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        try:
            news.decide(post, data["decision"], data["version"], profile)
        except news.NewsError as exc:
            return _refused(exc)
        return _private(NewsDeskSerializer(news.desk(post.festival, profile)).data)


class NewsPinView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="pinNews",
        summary="Keep a story on top of the news for some time (organizers)",
        tags=["News"],
        request=NewsPinSerializer,
        responses={200: NewsDeskSerializer},
    )
    def post(self, request: Request, post_id: UUID) -> Response:
        post, profile = _post(post_id), _request_profile(request)
        if profile is None or not can_post_notice(profile, post.festival_id):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        data = _checked(NewsPinSerializer, request.data)
        try:
            news.pin(post, data["until"], data["version"], profile)
        except news.NewsError as exc:
            return _refused(exc)
        return _private(NewsDeskSerializer(news.desk(post.festival, profile)).data)


# ---- Its photos --------------------------------------------------------------------------------


def _picture(request: Request, post: NewsPost, file: FieldFile) -> Response | HttpResponse:
    # One answer for "not there" and "not for you", so that it tells nothing about hidden news.
    if not file or not news.may_see_photo(_request_profile(request), post):
        return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
    if news.may_see_photo(None, post):
        # By its file and not by its story: a photo can be changed for another one.
        return public_picture(request, file, f'"{file.name.rsplit("/", 1)[-1].partition(".")[0]}"')
    try:
        opened = file.open("rb")
    except OSError:
        return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
    response = FileResponse(opened, content_type="image/jpeg")
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


class _PhotoView(APIView):
    """Everybody may ask for a photo. Whoever may correct the story adds, changes and removes."""

    parser_classes = [MultiPartParser, FormParser, JSONParser]
    throttle_scope = "news_photo"

    def get_permissions(self) -> list[BasePermission]:
        return [AllowAny() if self.request.method == "GET" else IsAuthenticatedMember()]

    def get_throttles(self) -> list[BaseThrottle]:
        return [ScopedRateThrottle()] if self.request.method == "POST" else []

    def _writer(self, request: Request, post: NewsPost) -> MemberProfile | None:
        profile = _request_profile(request)
        if profile is None or not news.rights_of(profile, post.festival_id).change(post):
            return None
        return profile

    def _new(self, post: NewsPost, data: dict[str, Any]) -> news_photos.Picture:
        """The photo that was sent. `data` keeps the words below it."""
        upload, entry_photo = data.pop("photo", None), data.pop("entry_photo", None)
        new = news_photos.picture(post.festival, upload, entry_photo)
        if new is None:
            raise news.NewsError("photo_missing")
        return new


def _row(post: NewsPost, member: MemberProfile) -> Response:
    return _private(NewsDeskPostSerializer(news.desk_one(post, member)).data)


class NewsPhotoView(_PhotoView):
    @extend_schema(
        operation_id="getNewsPhoto",
        summary="The first photo of a story, for those who may see it",
        tags=["News"],
        parameters=[SMALL],
        responses=PICTURE,
    )
    def get(self, request: Request, post_id: UUID) -> Response | HttpResponse:
        post = _post(post_id)
        small = request.query_params.get("size") == "small"
        return _picture(request, post, post.photo_small if small else post.photo)

    @extend_schema(
        operation_id="changeNewsPhoto",
        summary="Another first photo, or the first one. The old one is deleted",
        tags=["News"],
        request={"multipart/form-data": NewsFirstPhotoSerializer},
        responses={200: NewsDeskPostSerializer},
    )
    def post(self, request: Request, post_id: UUID) -> Response:
        post = _post(post_id)
        writer = self._writer(request, post)
        if writer is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        data = _checked(NewsFirstPhotoSerializer, request.data)
        version = data.pop("version")
        try:
            news_photos.change_first(post, self._new(post, data), version, writer, data)
        except news.NewsError as exc:
            return _refused(exc)
        return _row(post, writer)

    @extend_schema(
        operation_id="removeNewsPhoto",
        summary="Remove the first photo for good. The next one takes its place",
        tags=["News"],
        parameters=[OpenApiParameter("version", int, required=True)],
        responses={200: NewsDeskPostSerializer},
    )
    def delete(self, request: Request, post_id: UUID) -> Response:
        post = _post(post_id)
        writer = self._writer(request, post)
        if writer is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        version = request.query_params.get("version", "")
        try:
            if not version.isdecimal():
                raise news.NewsError("changed", 409)
            news_photos.remove_first(post, int(version), writer)
        except news.NewsError as exc:
            return _refused(exc)
        return _row(post, writer)


class NewsPhotosView(_PhotoView):
    @extend_schema(
        operation_id="addNewsPhoto",
        summary="One more photo of a story",
        tags=["News"],
        request={"multipart/form-data": NewsMorePhotoSerializer},
        responses={200: NewsDeskPostSerializer},
    )
    def post(self, request: Request, post_id: UUID) -> Response:
        post = _post(post_id)
        writer = self._writer(request, post)
        if writer is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        data = _checked(NewsMorePhotoSerializer, request.data)
        photo_id = data.pop("id")
        try:
            news_photos.add(post, photo_id, self._new(post, data), data, writer)
        except news.NewsError as exc:
            return _refused(exc)
        return _row(post, writer)


class NewsMorePhotoView(_PhotoView):
    @extend_schema(
        operation_id="getNewsMorePhoto",
        summary="One more photo of a story, for those who may see the first one",
        tags=["News"],
        parameters=[SMALL],
        responses=PICTURE,
    )
    def get(self, request: Request, post_id: UUID, photo_id: UUID) -> Response | HttpResponse:
        photo = self._photo(post_id, photo_id)
        small = request.query_params.get("size") == "small"
        return _picture(request, photo.post, photo.photo_small if small else photo.photo)

    @extend_schema(
        operation_id="changeNewsMorePhoto",
        summary="The words below this photo",
        tags=["News"],
        request=NewsCaptionSerializer,
        responses={200: NewsDeskPostSerializer},
    )
    def patch(self, request: Request, post_id: UUID, photo_id: UUID) -> Response:
        photo = self._photo(post_id, photo_id)
        writer = self._writer(request, photo.post)
        if writer is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        data = _checked(NewsCaptionSerializer, request.data)
        try:
            news_photos.change_words(photo, data, writer)
        except news.NewsError as exc:
            return _refused(exc)
        return _row(photo.post, writer)

    @extend_schema(
        operation_id="removeNewsMorePhoto",
        summary="Remove this photo for good",
        tags=["News"],
        responses={200: NewsDeskPostSerializer},
    )
    def delete(self, request: Request, post_id: UUID, photo_id: UUID) -> Response:
        photo = self._photo(post_id, photo_id)
        writer = self._writer(request, photo.post)
        if writer is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        try:
            news_photos.remove(photo, writer)
        except news.NewsError as exc:
            return _refused(exc)
        return _row(photo.post, writer)

    def _photo(self, post_id: UUID, photo_id: UUID) -> NewsPhoto:
        photos = NewsPhoto.objects.select_related("post__festival")
        return get_object_or_404(photos, pk=photo_id, post=post_id)


# ---- The ready lines ---------------------------------------------------------------------------


class PunchLinesView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="listPunchLines",
        summary="All ready lines, also the hidden ones (admins and editors of the site)",
        tags=["News"],
        responses={200: PunchLineSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        if not can_post_notice(_request_profile(request), None):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        return _private(PunchLineSerializer(PunchLine.objects.all(), many=True).data)

    @extend_schema(
        operation_id="addPunchLine",
        summary="Add a ready line in both languages",
        tags=["News"],
        request=PunchLineNewSerializer,
        responses={201: PunchLineSerializer},
    )
    def post(self, request: Request) -> Response:
        return _save_line(request, None, PunchLineNewSerializer)


class PunchLineView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="changePunchLine",
        summary="Change, hide or show a ready line. News already sent stays as it is",
        tags=["News"],
        request=PunchLineChangeSerializer,
        responses={200: PunchLineSerializer},
    )
    def patch(self, request: Request, line_id: UUID) -> Response:
        return _save_line(request, line_id, PunchLineChangeSerializer)


def _save_line(request: Request, line_id: UUID | None, serializer: Any) -> Response:
    profile = _request_profile(request)
    if profile is None or not can_post_notice(profile, None):
        return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
    line = get_object_or_404(PunchLine, pk=line_id) if line_id else None
    data = _checked(serializer, request.data)
    try:
        saved = news.save_line(line, data, profile)
    except news.NewsError as exc:
        return _refused(exc)
    return _private(
        PunchLineSerializer(saved).data,
        status.HTTP_200_OK if line else status.HTTP_201_CREATED,
    )
