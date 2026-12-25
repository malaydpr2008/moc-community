"""Spec 013 story 7: write news from ready lines, look at it, post it, read it."""

from __future__ import annotations

from typing import Any
from uuid import UUID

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

from accounts.permissions import IsAuthenticatedMember
from events.models import Festival, NewsKind, NewsPost, PunchLine
from events.permissions import can_post_notice, can_send_news, can_view_festival
from events.serializers_news import (
    NewsChangeSerializer,
    NewsDecideSerializer,
    NewsDeskSerializer,
    NewsPageSerializer,
    NewsPostSerializer,
    NewsSendSerializer,
    NewsWritingSerializer,
    PunchLineChangeSerializer,
    PunchLineNewSerializer,
    PunchLineSerializer,
)
from events.services import news
from events.views_intake import _request_profile
from events.views_people import FORBIDDEN, NOT_FOUND, _private
from events.views_photos import public_picture


def _refused(exc: news.NewsError) -> Response:
    return Response({"code": exc.code, "detail": exc.code}, status=exc.http_status)


def _event(slug: str) -> Festival:
    return get_object_or_404(Festival, slug=slug, is_casual_bucket=False)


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
        ],
        responses={200: NewsPageSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = _event(slug)
        if not can_view_festival(_request_profile(request), festival):
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        page = request.query_params.get("page", "1")
        start = (min(int(page), 10_000) - 1) * news.PAGE if page.isdecimal() and int(page) else 0
        posts = news.posted(festival)
        if request.query_params.get("kind") in NewsKind.values:
            posts = posts.filter(kind=request.query_params["kind"])
        rows = list(posts[start : start + news.PAGE + 1])
        payload = {
            "posts": [news.shown(p) for p in rows[: news.PAGE]],
            "more": len(rows) > news.PAGE,
        }
        return Response(NewsPageSerializer(payload).data)

    @extend_schema(
        operation_id="sendNews",
        summary="Send news: a ready line, a photo, and own words if wanted",
        tags=["News"],
        request={"multipart/form-data": NewsSendSerializer},
        responses={201: NewsPostSerializer, 200: NewsPostSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival, profile = _event(slug), _request_profile(request)
        if profile is None or not can_send_news(profile, festival.pk):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        body = NewsSendSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data: dict[str, Any] = dict(body.validated_data)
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
        summary="The ready lines, and what news can be about",
        tags=["News"],
        responses={200: NewsWritingSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival, profile = _event(slug), _request_profile(request)
        if profile is None or not can_send_news(profile, festival.pk):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        return _private(NewsWritingSerializer(news.writing(festival, profile)).data)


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


class NewsPostView(APIView):
    def get_permissions(self) -> list[BasePermission]:
        return [AllowAny() if self.request.method == "GET" else IsAuthenticatedMember()]

    @extend_schema(
        operation_id="getNewsPost",
        summary="One piece of posted news",
        tags=["News"],
        responses={200: NewsPostSerializer},
    )
    def get(self, request: Request, post_id: UUID) -> Response:
        post = get_object_or_404(NewsPost.objects.select_related("festival"), pk=post_id)
        visible = can_view_festival(_request_profile(request), post.festival)
        if post.state != NewsPost.State.POSTED or not visible:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        return Response(NewsPostSerializer(news.shown(post)).data)

    @extend_schema(
        operation_id="changeNews",
        summary="Correct the own words, or choose who sees the photo (organizers)",
        tags=["News"],
        request=NewsChangeSerializer,
        responses={200: NewsDeskSerializer},
    )
    def patch(self, request: Request, post_id: UUID) -> Response:
        return _organize(request, post_id, NewsChangeSerializer)


class NewsDecideView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="decideNews",
        summary="Post, refuse, take down or show again (organizers)",
        tags=["News"],
        request=NewsDecideSerializer,
        responses={200: NewsDeskSerializer},
    )
    def post(self, request: Request, post_id: UUID) -> Response:
        return _organize(request, post_id, NewsDecideSerializer)


def _organize(request: Request, post_id: UUID, serializer: Any) -> Response:
    post = get_object_or_404(NewsPost.objects.select_related("festival"), pk=post_id)
    profile = _request_profile(request)
    if profile is None or not can_post_notice(profile, post.festival_id):
        return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
    body = serializer(data=request.data)
    body.is_valid(raise_exception=True)
    data = dict(body.validated_data)
    version = data.pop("version")
    try:
        if "decision" in data:
            news.decide(post, data["decision"], version, profile)
        else:
            news.change(post, data, version, profile)
    except news.NewsError as exc:
        return _refused(exc)
    return _private(NewsDeskSerializer(news.desk(post.festival, profile)).data)


class NewsPhotoView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getNewsPhoto",
        summary="The photo of a post, for those who may see it",
        tags=["News"],
        parameters=[OpenApiParameter("size", str, enum=["small"], description="640 px")],
        responses={(200, "image/jpeg"): OpenApiResponse(response=OpenApiTypes.BINARY)},
    )
    def get(self, request: Request, post_id: UUID) -> Response | HttpResponse:
        post = get_object_or_404(NewsPost.objects.select_related("festival"), pk=post_id)
        small = request.query_params.get("size") == "small"
        file = post.photo_small if small else post.photo
        # One answer for "not there" and "not for you", so that it tells nothing about hidden news.
        if not file or not news.may_see_photo(_request_profile(request), post):
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        if news.may_see_photo(None, post):
            return public_picture(request, file, f'"{post.pk.hex}{"-s" if small else ""}"')
        try:
            opened = file.open("rb")
        except OSError:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        response = FileResponse(opened, content_type="image/jpeg")
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response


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
    body = serializer(data=request.data)
    body.is_valid(raise_exception=True)
    try:
        saved = news.save_line(line, body.validated_data, profile)
    except news.NewsError as exc:
        return _refused(exc)
    return _private(
        PunchLineSerializer(saved).data,
        status.HTTP_200_OK if line else status.HTTP_201_CREATED,
    )
