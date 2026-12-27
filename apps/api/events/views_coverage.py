"""Spec 075: the coverage of an event day, and the photos that stand in it."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import MemberProfile
from accounts.permissions import IsAuthenticatedMember
from events.models import Festival
from events.permissions import can_send_news, can_view_festival
from events.serializers_coverage import (
    CoverageLinkSerializer,
    CoverageSerializer,
    FrontPhotosChooseSerializer,
    FrontPhotosCountSerializer,
    FrontPhotosSerializer,
    PersonCardSerializer,
    ProgrammeCardSerializer,
)
from events.services import coverage, front_photos, link_cards
from events.views_intake import _request_profile
from events.views_people import FORBIDDEN, NOT_FOUND, _private

MAX_CARDS = 500


def _event(slug: str) -> Festival:
    return get_object_or_404(Festival, slug=slug, is_casual_bucket=False)


def _day(text: str | None) -> date | None:
    try:
        return date.fromisoformat(text or "")
    except ValueError:
        return None


class CoverageView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getCoverage",
        summary="Photos, winners, results, news and notices of one event day, newest first",
        tags=["Coverage"],
        parameters=[
            OpenApiParameter("day", date, description="Without it the newest day with something."),
            OpenApiParameter("limit", int, description="Only the newest cards."),
            OpenApiParameter(
                "v", str, description="The version the phone has; unchanged reply when equal"
            ),
        ],
        responses={200: CoverageSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = _event(slug)
        if not can_view_festival(_request_profile(request), festival):
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        found = coverage.cached(festival, _day(request.query_params.get("day")))
        asked = request.query_params.get("limit", "")
        limit = min(int(asked), MAX_CARDS) if asked.isdecimal() and int(asked) else MAX_CARDS
        # The same cards, cut somewhere else, are another answer.
        version = f"{found['version']}-{limit}"
        if request.query_params.get("v") == version:
            return Response({"version": version, "unchanged": True})
        answer = {
            **found,
            "version": version,
            "unchanged": False,
            "more": len(found["cards"]) > limit,
            "cards": found["cards"][:limit],
        }
        return Response(CoverageSerializer(answer).data)


class CoverageLinkView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getCoverageLink",
        summary="What a link to one photo, or to the winners of one group, shows on top",
        tags=["Coverage"],
        parameters=[
            OpenApiParameter("kind", str, OpenApiParameter.PATH, enum=list(coverage.LINKS)),
            OpenApiParameter("item_id", UUID, OpenApiParameter.PATH, description="Photo or group."),
        ],
        responses={200: CoverageLinkSerializer},
    )
    def get(self, request: Request, slug: str, kind: str, item_id: UUID) -> Response:
        festival = _event(slug)
        sees = kind in coverage.LINKS and can_view_festival(_request_profile(request), festival)
        found = coverage.cached_card(festival, kind, item_id) if sees else None
        if found is None:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        return Response(CoverageLinkSerializer(found).data)


class PersonCardView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getPersonCard",
        summary="What the picture of a link to a participant says",
        tags=["Coverage"],
        responses={200: PersonCardSerializer},
    )
    def get(self, request: Request, slug: str, number: str) -> Response:
        festival = _event(slug)
        sees = can_view_festival(_request_profile(request), festival)
        found = link_cards.cached_person(festival, number) if sees else None
        if found is None:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        return Response(PersonCardSerializer(found).data)


class ProgrammeCardView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getProgrammeCard",
        summary="What the picture of a link to a programme or a game says",
        tags=["Coverage"],
        responses={200: ProgrammeCardSerializer},
    )
    def get(self, request: Request, slug: str, module_slug: str) -> Response:
        festival = _event(slug)
        sees = can_view_festival(_request_profile(request), festival)
        found = link_cards.cached_programme(festival, module_slug) if sees else None
        if found is None:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        return Response(ProgrammeCardSerializer(found).data)


def _chooser(request: Request, slug: str) -> tuple[Festival, MemberProfile] | Response:
    """Admins and journalists of this event (ADR 0027)."""
    festival, profile = _event(slug), _request_profile(request)
    if profile is None or not can_send_news(profile, festival.pk):
        return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
    return festival, profile


class FrontPhotosView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getFrontPhotos",
        summary="Photos to choose from for the front page (admins and journalists)",
        tags=["Coverage"],
        responses={200: FrontPhotosSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        chooser = _chooser(request, slug)
        if isinstance(chooser, Response):
            return chooser
        return _private(FrontPhotosSerializer(front_photos.desk(chooser[0])).data)

    @extend_schema(
        operation_id="chooseFrontPhotos",
        summary="Put photos on the front page, take them off, or undo that",
        tags=["Coverage"],
        request=FrontPhotosChooseSerializer,
        responses={200: FrontPhotosSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        chooser = _chooser(request, slug)
        if isinstance(chooser, Response):
            return chooser
        festival, profile = chooser
        body = FrontPhotosChooseSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        front_photos.choose(festival, body.validated_data["photos"], profile)
        return _private(FrontPhotosSerializer(front_photos.desk(festival)).data)


class FrontPhotosCountView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="countFrontPhotos",
        summary="How many photos nobody has looked at yet (admins and journalists)",
        tags=["Coverage"],
        responses={200: FrontPhotosCountSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        chooser = _chooser(request, slug)
        if isinstance(chooser, Response):
            return chooser
        return _private({"new": front_photos.new_count(chooser[0])})
