"""Spec 030: API view for the zero-PII, RBAC-scoped printable paperwork pack."""

from __future__ import annotations

from uuid import UUID

from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import MemberProfile
from accounts.permissions import IsAuthenticatedMember
from events.models import Festival
from events.serializers_paperwork import PaperworkPackResponseSerializer
from events.services.paperwork import (
    VALID_DOC_TYPES,
    PaperworkError,
    build_festival_paperwork_pack,
)


def _request_profile(request: Request) -> MemberProfile | None:
    if not request.user or not request.user.is_authenticated:
        return None
    return getattr(request.user, "member_profile", None)


def _parse_uuid_list(raw_values: list[str], param_name: str) -> tuple[list[UUID], Response | None]:
    parsed: list[UUID] = []
    for raw in raw_values:
        cleaned = (raw or "").strip()
        if not cleaned:
            continue
        try:
            parsed.append(UUID(cleaned))
        except ValueError:
            return [], Response(
                {
                    "code": f"invalid_{param_name}",
                    "detail": f"{param_name} must be a valid UUID.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
    return parsed, None


def _parse_int_param(
    raw: str | None,
    *,
    name: str,
    default: int,
    min_value: int,
    max_value: int,
) -> tuple[int, Response | None]:
    if raw is None or raw == "":
        return default, None
    try:
        value = int(raw)
    except ValueError:
        return default, Response(
            {
                "code": f"invalid_{name}",
                "detail": f"{name} must be an integer between {min_value} and {max_value}.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not (min_value <= value <= max_value):
        return default, Response(
            {
                "code": f"invalid_{name}",
                "detail": f"{name} must be between {min_value} and {max_value}.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )
    return value, None


class FestivalPaperworkPackView(APIView):
    """Return a zero-PII, RBAC-scoped printable paperwork pack for a festival."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getFestivalPaperworkPack",
        summary="Get printable offline paperwork pack for an event (zero PII, scoped RBAC)",
        tags=["Events Paperwork"],
        parameters=[
            OpenApiParameter(
                name="doc_type",
                type=str,
                required=False,
                enum=list(VALID_DOC_TYPES),
                description="Document section filter (default: 'all').",
            ),
            OpenApiParameter(
                name="module_id",
                type=OpenApiTypes.UUID,
                many=True,
                required=False,
                description="Optional repeatable activity module UUID filter.",
            ),
            OpenApiParameter(
                name="category_id",
                type=OpenApiTypes.UUID,
                many=True,
                required=False,
                description="Optional repeatable category UUID filter.",
            ),
            OpenApiParameter(
                name="blank_count",
                type=int,
                required=False,
                description="Number of blank scorecards per module / blank bracket slots (0..50).",
            ),
            OpenApiParameter(
                name="judge_copies",
                type=int,
                required=False,
                description="Number of judge rubric sheet copies (1..10).",
            ),
        ],
        responses={200: PaperworkPackResponseSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival.objects.filter(is_casual_bucket=False), slug=slug)
        profile = _request_profile(request)

        doc_type = (request.query_params.get("doc_type") or "all").strip().lower()
        module_ids, err = _parse_uuid_list(request.query_params.getlist("module_id"), "module_id")
        if err is not None:
            return err
        category_ids, err = _parse_uuid_list(
            request.query_params.getlist("category_id"), "category_id"
        )
        if err is not None:
            return err
        blank_count, err = _parse_int_param(
            request.query_params.get("blank_count"),
            name="blank_count",
            default=0,
            min_value=0,
            max_value=50,
        )
        if err is not None:
            return err
        judge_copies, err = _parse_int_param(
            request.query_params.get("judge_copies"),
            name="judge_copies",
            default=1,
            min_value=1,
            max_value=10,
        )
        if err is not None:
            return err

        try:
            payload = build_festival_paperwork_pack(
                festival,
                profile,
                doc_type=doc_type,
                module_ids=module_ids,
                category_ids=category_ids,
                blank_count=blank_count,
                judge_copies=judge_copies,
            )
        except PaperworkError as exc:
            return Response(exc.to_payload(), status=exc.http_status)

        response = Response(
            PaperworkPackResponseSerializer(payload).data,
            status=status.HTTP_200_OK,
        )
        response["Cache-Control"] = "private, no-store"
        return response
