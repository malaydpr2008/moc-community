"""Spec 012 Part D: the Admin's bracket templates (list, copy, change, hide)."""

from __future__ import annotations

from typing import Any

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.services.roles import member_is_global_admin
from events.models import BracketTemplate
from events.services import bracket_templates as svc
from events.services.draws import DrawError
from events.views_draws import DrawProblemSerializer


class RoundNameSerializer(serializers.Serializer):
    en = serializers.CharField(allow_blank=True)
    hi = serializers.CharField(allow_blank=True)


class BracketTemplateSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField(allow_blank=True)
    kind = serializers.ChoiceField(choices=BracketTemplate.Kind.choices)
    is_starter = serializers.BooleanField()
    active = serializers.BooleanField()
    places = serializers.IntegerField(allow_null=True, help_text="Knockout: fixed places, or null.")
    min_entries = serializers.IntegerField()
    max_entries = serializers.IntegerField()
    third_place = serializers.BooleanField()
    groups = serializers.IntegerField()
    advance = serializers.IntegerField()
    crossover = serializers.ListField(child=serializers.ListField(child=serializers.CharField()))
    round_names = RoundNameSerializer(many=True, help_text="Counted back from the final.")
    in_use = serializers.IntegerField(help_text="Draws made from this template.")


class BracketTemplateCopySerializer(serializers.Serializer):
    copy_from = serializers.UUIDField()


class BracketTemplateUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(required=False, allow_blank=True)
    name_hi = serializers.CharField(required=False, allow_blank=True)
    active = serializers.BooleanField(required=False)
    places = serializers.IntegerField(required=False, allow_null=True)
    min_entries = serializers.IntegerField(required=False)
    max_entries = serializers.IntegerField(required=False)
    third_place = serializers.BooleanField(required=False)
    groups = serializers.IntegerField(required=False)
    advance = serializers.IntegerField(required=False)
    round_names = RoundNameSerializer(many=True, required=False)


def _data(t: BracketTemplate) -> dict[str, Any]:
    s = t.structure or {}
    return {
        "id": t.pk,
        "name": t.name,
        "name_hi": t.name_hi,
        "kind": t.kind,
        "is_starter": t.is_starter,
        "active": t.active,
        "places": s.get("places"),
        "min_entries": int(s.get("min_entries") or 2),
        "max_entries": int(s.get("max_entries") or 64),
        "third_place": bool(s.get("third_place")),
        "groups": int(s.get("groups") or 0),
        "advance": int(s.get("advance") or 0),
        "crossover": s.get("crossover") or [],
        "round_names": s.get("round_names") or [],
        "in_use": svc.in_use(t),
    }


def _admin(request: Request) -> tuple[Any, Response | None]:
    member = None
    if request.user and request.user.is_authenticated:
        member = getattr(request.user, "member_profile", None)
    ok = member is not None and member_is_global_admin(member)
    if not ok:
        return None, Response(
            {"detail": "Only Admins can change bracket templates.", "code": "forbidden"},
            status=status.HTTP_403_FORBIDDEN,
        )
    return member, None


def _problem(exc: DrawError) -> Response:
    return Response(
        {"detail": exc.code, "code": exc.code, "value": exc.params.get("value")},
        status=status.HTTP_409_CONFLICT if exc.code == "starter" else status.HTTP_400_BAD_REQUEST,
    )


class BracketTemplateListView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="listBracketTemplates",
        summary="All bracket templates, hidden ones too (Admin)",
        tags=["Draws"],
        responses={200: BracketTemplateSerializer(many=True), 403: DrawProblemSerializer},
    )
    def get(self, request: Request) -> Response:
        _, denied = _admin(request)
        if denied:
            return denied
        return Response([_data(t) for t in BracketTemplate.objects.all()])

    @extend_schema(
        operation_id="copyBracketTemplate",
        summary="Copy a template to make your own (Admin)",
        tags=["Draws"],
        request=BracketTemplateCopySerializer,
        responses={201: BracketTemplateSerializer, 403: DrawProblemSerializer},
    )
    def post(self, request: Request) -> Response:
        actor, denied = _admin(request)
        if denied:
            return denied
        body = BracketTemplateCopySerializer(data=request.data)
        body.is_valid(raise_exception=True)
        source = get_object_or_404(BracketTemplate, pk=body.validated_data["copy_from"])
        return Response(_data(svc.copy_template(source, actor)), status=status.HTTP_201_CREATED)


class BracketTemplateDetailView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="updateBracketTemplate",
        summary="Change your own template: names, shape, round names, hide (Admin)",
        tags=["Draws"],
        request=BracketTemplateUpdateSerializer,
        responses={
            200: BracketTemplateSerializer,
            400: DrawProblemSerializer,
            403: DrawProblemSerializer,
            409: DrawProblemSerializer,
        },
    )
    def patch(self, request: Request, template_id: str) -> Response:
        actor, denied = _admin(request)
        if denied:
            return denied
        template = get_object_or_404(BracketTemplate, pk=template_id)
        body = BracketTemplateUpdateSerializer(data=request.data, partial=True)
        body.is_valid(raise_exception=True)
        try:
            svc.update_template(template, dict(body.validated_data), actor)
        except DrawError as exc:
            return _problem(exc)
        return Response(_data(template))

    @extend_schema(
        operation_id="deleteBracketTemplate",
        summary="Delete your own template; one a draw came from is hidden instead (Admin)",
        tags=["Draws"],
        responses={
            200: BracketTemplateSerializer,
            204: None,
            403: DrawProblemSerializer,
            409: DrawProblemSerializer,
        },
    )
    def delete(self, request: Request, template_id: str) -> Response:
        actor, denied = _admin(request)
        if denied:
            return denied
        template = get_object_or_404(BracketTemplate, pk=template_id)
        try:
            deleted = svc.remove_template(template, actor)
        except DrawError as exc:
            return _problem(exc)
        if deleted:
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(_data(template))
