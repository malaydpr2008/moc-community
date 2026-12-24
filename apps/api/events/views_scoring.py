"""Spec 055: who scores which match. One match has one scorer (ADR 0019)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle, ScopedRateThrottle
from rest_framework.views import APIView

from accounts.models import MemberProfile
from accounts.permissions import IsAuthenticatedMember
from events.models import Festival
from events.permissions import can_decide_volunteers, can_view_festival
from events.serializers_scoring import (
    AskByCodeSerializer,
    AskForMatchSerializer,
    GiveMatchSerializer,
    MatchByCodeSerializer,
    MatchGivenSerializer,
    MatchScorersSerializer,
    MyScoringSerializer,
    OpenScoringSerializer,
    TakeMatchBackSerializer,
)
from events.services import scoring_jobs
from events.views_intake import _request_profile
from events.views_people import FORBIDDEN, NOT_FOUND, _private


def _refused(exc: scoring_jobs.JobError) -> Response:
    return Response({"code": exc.code, "detail": exc.code, **exc.more}, status=exc.http_status)


class _AdminView(APIView):
    permission_classes = [IsAuthenticatedMember]
    throttle_scope = "control_people"

    def get_throttles(self) -> list[BaseThrottle]:
        return [ScopedRateThrottle()]

    def allowed(self, request: Request, slug: str) -> tuple[Festival, MemberProfile] | None:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        if profile is None or not can_decide_volunteers(profile, festival.pk):
            return None
        return festival, profile


class MatchScorerView(_AdminView):
    @extend_schema(
        operation_id="getMatchScorers",
        summary="Who scores this match, and who else could",
        tags=["Scoring"],
        responses={200: MatchScorersSerializer},
    )
    def get(self, request: Request, slug: str, item_id: UUID) -> Response:
        found = self.allowed(request, slug)
        if found is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        try:
            payload: Any = scoring_jobs.people_for(found[0], item_id)
        except scoring_jobs.JobError as exc:
            return _refused(exc)
        return _private(MatchScorersSerializer(payload).data)

    @extend_schema(
        operation_id="giveMatch",
        summary="Give the match to one person, or move it; 409 says who has it",
        tags=["Scoring"],
        request=GiveMatchSerializer,
        responses={200: MatchGivenSerializer},
    )
    def post(self, request: Request, slug: str, item_id: UUID) -> Response:
        found = self.allowed(request, slug)
        if found is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        body = GiveMatchSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        festival, actor = found
        data = body.validated_data
        try:
            scoring_jobs.give(
                festival,
                item_id,
                data.get("member_id") or actor.pk,
                actor,
                instead_of=data.get("instead_of"),
                sure=data["sure"],
                asked_for=data["asked_for"],
                appoint=data["appoint"],
            )
        except scoring_jobs.JobError as exc:
            return _refused(exc)
        return _private(MatchGivenSerializer({"item_ids": [item_id]}).data)


class OpenScoringView(_AdminView):
    """Beside the schedule, for the admins only. The public schedule never names a scorer."""

    @extend_schema(
        operation_id="listOpenScoring",
        summary="Who scores each open match, and how many asked for it (event admins)",
        tags=["Scoring"],
        responses={200: OpenScoringSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        found = self.allowed(request, slug)
        if found is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        return _private(OpenScoringSerializer(scoring_jobs.overview(found[0])).data)


class TakeMatchBackView(_AdminView):
    @extend_schema(
        operation_id="takeMatchBack",
        summary="Take the match from its scorer; it is free again",
        tags=["Scoring"],
        request=TakeMatchBackSerializer,
        responses={204: None},
    )
    def post(self, request: Request, slug: str, item_id: UUID) -> Response:
        found = self.allowed(request, slug)
        if found is None:
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        body = TakeMatchBackSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        try:
            scoring_jobs.take_back(found[0], item_id, body.validated_data["member_id"], found[1])
        except scoring_jobs.JobError as exc:
            return _refused(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class _VolunteerView(APIView):
    permission_classes = [IsAuthenticatedMember]
    throttle_scope = "control_people"

    def get_throttles(self) -> list[BaseThrottle]:
        return [ScopedRateThrottle()]

    def found(self, request: Request, slug: str) -> tuple[Festival, MemberProfile] | None:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        # As with the code of a match: volunteers try all of it in the hidden practice event.
        if profile is None or not (festival.is_practice or can_view_festival(profile, festival)):
            return None
        return festival, profile

    def mine(self, festival: Festival, profile: MemberProfile) -> Response:
        return _private(MyScoringSerializer(scoring_jobs.mine_and_free(festival, profile)).data)


class MyScoringView(_VolunteerView):
    @extend_schema(
        operation_id="getMyScoring",
        summary="The matches I score, and matches without a scorer",
        tags=["Scoring"],
        responses={200: MyScoringSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        found = self.found(request, slug)
        if found is None:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        return self.mine(*found)


class AskForMatchView(_VolunteerView):
    @extend_schema(
        operation_id="askForMatch",
        summary="I can score this match, or not after all; it reserves nothing",
        tags=["Scoring"],
        request=AskForMatchSerializer,
        responses={200: MyScoringSerializer},
    )
    def post(self, request: Request, slug: str, item_id: UUID) -> Response:
        found = self.found(request, slug)
        if found is None:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        body = AskForMatchSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        try:
            wants = body.validated_data["wants"]
            scoring_jobs.ask(found[0], item_id, found[1], wants=wants)
        except scoring_jobs.JobError as exc:
            # Volunteers never read who has a match, only that somebody has it.
            return Response({"code": exc.code, "detail": exc.code}, status=exc.http_status)
        return self.mine(*found)


class MatchByCodeView(APIView):
    """The code of a match (spec 056, story 7). It opens for visitors too, so that they see what
    they sign in for. The address gives no right: an admin still has to allow the person."""

    throttle_scope = "control_people"

    def get_permissions(self) -> list[BasePermission]:
        return [AllowAny() if self.request.method == "GET" else IsAuthenticatedMember()]

    def get_throttles(self) -> list[BaseThrottle]:
        return [ScopedRateThrottle()]

    def event(self, request: Request, item_id: UUID) -> Festival | None:
        festival = scoring_jobs.item_event(item_id)
        if festival is None:
            return None
        # The practice event is hidden, but volunteers must be able to try the code there.
        if festival.is_practice or can_view_festival(_request_profile(request), festival):
            return festival
        return None

    def answer(self, request: Request, festival: Festival, item_id: UUID) -> Response:
        payload = scoring_jobs.by_code(festival, item_id, _request_profile(request))
        return _private(MatchByCodeSerializer(payload).data)

    @extend_schema(
        operation_id="getMatchByCode",
        summary="The match behind a scanned code, and what it is to me",
        tags=["Scoring"],
        responses={200: MatchByCodeSerializer},
    )
    def get(self, request: Request, item_id: UUID) -> Response:
        festival = self.event(request, item_id)
        if festival is None:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        return self.answer(request, festival, item_id)

    @extend_schema(
        operation_id="askByCode",
        summary="I want to score this match: volunteers for scoring and asks for it",
        tags=["Scoring"],
        request=AskByCodeSerializer,
        responses={200: MatchByCodeSerializer},
    )
    def post(self, request: Request, item_id: UUID) -> Response:
        festival, profile = self.event(request, item_id), _request_profile(request)
        if festival is None or profile is None:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        body = AskByCodeSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        instead = body.validated_data["instead"]
        try:
            scoring_jobs.ask_by_code(festival, item_id, profile, instead=instead)
        except scoring_jobs.JobError as exc:
            # Taken, over, or one match already: the page says so itself, without a name.
            if exc.code not in ("already_given", "already_done", "scores_other", "asked_other"):
                return Response({"code": exc.code, "detail": exc.code}, status=exc.http_status)
        return self.answer(request, festival, item_id)


class GiveUpMatchView(_VolunteerView):
    @extend_schema(
        operation_id="giveUpMatch",
        summary="I cannot score this match; it is free again",
        tags=["Scoring"],
        request=None,
        responses={200: MyScoringSerializer},
    )
    def post(self, request: Request, slug: str, item_id: UUID) -> Response:
        found = self.found(request, slug)
        if found is None:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        try:
            scoring_jobs.take_back(found[0], item_id, found[1].pk, found[1])
        except scoring_jobs.JobError as exc:
            return _refused(exc)
        return self.mine(*found)
