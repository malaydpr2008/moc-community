"""Spec 011 Part A: the library of activities, groups and event types (Admins manage it)."""

from __future__ import annotations

import re
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from drf_spectacular.utils import OpenApiParameter, PolymorphicProxySerializer, extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.services.roles import member_is_global_admin
from core.history import record
from events.models import ActivityType, CategoryModule, Division, EventType
from events.services import library
from events.services.templates import DEFAULT_TEMPLATE_CONFIGS, normalize_template_config

COLOUR = re.compile(r"^#[0-9a-fA-F]{6}$")


class LibraryProblemSerializer(serializers.Serializer):
    detail = serializers.CharField(
        help_text="A code: forbidden, name_needed, same_name, bad_colour, bad_ages, "
        "bad_rules, in_use."
    )
    message = serializers.CharField(required=False)


class ActivityTypeSerializer(serializers.ModelSerializer):
    uses = serializers.IntegerField(read_only=True, help_text="Event activities made from it.")

    class Meta:
        model = ActivityType
        fields = [
            "id",
            "slug",
            "name",
            "name_hi",
            "icon",
            "colour",
            "kind",
            "template_type",
            "template_config",
            "rules_summary",
            "rules_summary_hi",
            "entry_kind",
            "active",
            "display_order",
            "uses",
        ]
        read_only_fields = ["id", "slug", "uses"]
        extra_kwargs = {
            "name": {"required": False, "allow_blank": True},
            "template_config": {"required": False},
        }


class DivisionSerializer(serializers.ModelSerializer):
    uses = serializers.IntegerField(read_only=True, help_text="Event groups linked to it.")

    class Meta:
        model = Division
        fields = [
            "id",
            "slug",
            "name",
            "name_hi",
            "age_min",
            "age_max",
            "gender",
            "active",
            "display_order",
            "uses",
        ]
        read_only_fields = ["id", "slug", "uses"]
        extra_kwargs = {"name": {"required": False, "allow_blank": True}}


class EventTypeSerializer(serializers.ModelSerializer):
    uses = serializers.IntegerField(read_only=True, help_text="Events of this type.")

    class Meta:
        model = EventType
        fields = ["id", "slug", "name", "name_hi", "icon", "active", "display_order", "uses"]
        read_only_fields = ["id", "slug", "uses"]
        extra_kwargs = {"name": {"required": False, "allow_blank": True}}


class CategoryModuleSerializer(serializers.ModelSerializer):
    uses = serializers.IntegerField(
        read_only=True, help_text="Event game lists built using this module."
    )

    class Meta:
        model = CategoryModule
        fields = [
            "id",
            "dimension",
            "slug",
            "name",
            "name_hi",
            "youth_name",
            "youth_name_hi",
            "doubles_name",
            "doubles_name_hi",
            "entry_type",
            "gender",
            "age_min",
            "age_max",
            "is_default_neutral",
            "active",
            "display_order",
            "uses",
        ]
        read_only_fields = ["id", "slug", "uses"]
        extra_kwargs = {
            "name": {"required": False, "allow_blank": True},
            "youth_name": {"required": False, "allow_blank": True},
            "youth_name_hi": {"required": False, "allow_blank": True},
            "doubles_name": {"required": False, "allow_blank": True},
            "doubles_name_hi": {"required": False, "allow_blank": True},
            "entry_type": {"required": False, "allow_blank": True},
            "gender": {"required": False, "allow_blank": True},
        }


class StarterResultSerializer(serializers.Serializer):
    activities = serializers.IntegerField()
    divisions = serializers.IntegerField()
    event_types = serializers.IntegerField()
    category_modules = serializers.IntegerField()
    linked_activities = serializers.IntegerField()
    linked_groups = serializers.IntegerField()


KINDS: dict[str, dict[str, Any]] = {
    "activities": {
        "model": ActivityType,
        "serializer": ActivityTypeSerializer,
        "uses": "modules",
        "target": "activity_type",
        "label": "activity",
    },
    "divisions": {
        "model": Division,
        "serializer": DivisionSerializer,
        "uses": "categories",
        "target": "division",
        "label": "group",
    },
    "event-types": {
        "model": EventType,
        "serializer": EventTypeSerializer,
        "uses": "festivals",
        "target": "event_type",
        "label": "event type",
    },
    "category-modules": {
        "model": CategoryModule,
        "serializer": CategoryModuleSerializer,
        "uses": "categories",
        "target": "category_module",
        "label": "category module",
    },
}


class LibraryError(Exception):
    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.message = message


def _problem(code: str, message: str = "") -> Response:
    http = {"forbidden": 403, "in_use": 409}.get(code, 400)
    body = {"detail": code}
    if message:
        body["message"] = message
    return Response(body, status=http)


def _profile(request: Request):
    if not request.user or not request.user.is_authenticated:
        return None
    return getattr(request.user, "member_profile", None)


def _is_admin(request: Request) -> bool:
    member = _profile(request)
    return member is not None and member_is_global_admin(member)


def _slug_for(model, name: str, scope: dict[str, Any] | None = None) -> str:
    base = slugify(name)[:50] or model.__name__.lower()
    candidate, n = base, 2
    filters = dict(scope or {})
    while model.objects.filter(slug=candidate, **filters).exists():
        candidate, n = f"{base}-{n}", n + 1
    return candidate


def _clean(kind: str, data: dict[str, Any], obj: Any = None) -> dict[str, Any]:
    """Check and tidy the fields an Admin sent. Raises LibraryError."""
    for key in ("name", "name_hi"):
        if key in data:
            data[key] = (data[key] or "").strip()
    name = data.get("name", obj.name if obj else "")
    name_hi = data.get("name_hi", obj.name_hi if obj else "")
    if not (name or name_hi):
        raise LibraryError("name_needed")
    if not name:
        data["name"] = name_hi

    if kind == "activities":
        if data.get("colour") and not COLOUR.match(data["colour"]):
            raise LibraryError("bad_colour")
        style = data.get("template_type", obj.template_type if obj else "")
        if (
            obj is not None
            and "template_type" in data
            and data["template_type"] != obj.template_type
        ):
            data.setdefault("template_config", dict(DEFAULT_TEMPLATE_CONFIGS.get(style, {})))
        if "template_config" in data or obj is None:
            try:
                data["template_config"] = normalize_template_config(
                    style, dict(data.get("template_config") or {})
                )
            except DjangoValidationError as exc:
                raise LibraryError("bad_rules", exc.messages[0]) from exc
        same = ActivityType.objects.filter(name__iexact=data["name"] if "name" in data else name)
        if obj is not None:
            same = same.exclude(pk=obj.pk)
        if same.filter(template_type=style).exists():
            raise LibraryError("same_name")
    elif kind == "divisions":
        lo = data.get("age_min", obj.age_min if obj else None)
        hi = data.get("age_max", obj.age_max if obj else None)
        if lo is not None and hi is not None and lo > hi:
            raise LibraryError("bad_ages")
    elif kind == "category-modules":
        dim = data.get("dimension", obj.dimension if obj else "")
        if obj is not None and "dimension" in data and data["dimension"] != obj.dimension:
            raise LibraryError("bad_dimension")
        label_fields = ("youth_name", "youth_name_hi", "doubles_name", "doubles_name_hi")
        for key in label_fields:
            if key in data:
                data[key] = (data[key] or "").strip()
        if dim != CategoryModule.Dimension.GROUP and any(data.get(key) for key in label_fields):
            raise LibraryError(
                "bad_fields",
                "Youth and doubles display names are only allowed for Group modules.",
            )
        if dim != CategoryModule.Dimension.AGE_TIER and data.get("is_default_neutral"):
            raise LibraryError(
                "bad_fields",
                "Default neutral flag is only allowed for Age tier modules.",
            )
        if dim == CategoryModule.Dimension.FORMAT:
            entry_type = data.get("entry_type", obj.entry_type if obj else "")
            if not entry_type:
                raise LibraryError("entry_type_needed")
            data["gender"] = ""
            data["age_min"] = None
            data["age_max"] = None
        elif dim == CategoryModule.Dimension.GROUP:
            data["entry_type"] = ""
            data["age_min"] = None
            data["age_max"] = None
        elif dim == CategoryModule.Dimension.AGE_TIER:
            lo = data.get("age_min", obj.age_min if obj else None)
            hi = data.get("age_max", obj.age_max if obj else None)
            if lo is not None and hi is not None and lo > hi:
                raise LibraryError("bad_ages")
            data["entry_type"] = ""
            data["gender"] = ""
        else:
            raise LibraryError("bad_dimension")
    return data


def _with_uses(kind: str):
    spec = KINDS[kind]
    # GROUP BY drops Meta.ordering, so order again.
    order = (
        ("dimension", "display_order", "name")
        if kind == "category-modules"
        else ("display_order", "name")
    )
    return spec["model"].objects.annotate(uses=Count(spec["uses"])).order_by(*order)


KIND_PARAM = OpenApiParameter(
    name="kind",
    type=str,
    location=OpenApiParameter.PATH,
    enum=list(KINDS),
    description="activities, divisions (groups), event-types, or category-modules",
)


LIBRARY_ITEM_SERIALIZERS = [
    ActivityTypeSerializer,
    DivisionSerializer,
    EventTypeSerializer,
    CategoryModuleSerializer,
]
LIBRARY_ITEM_SCHEMA = PolymorphicProxySerializer(
    component_name="LibraryItem",
    serializers=LIBRARY_ITEM_SERIALIZERS,
    resource_type_field_name=None,
)
LIBRARY_ITEM_LIST_SCHEMA = PolymorphicProxySerializer(
    component_name="LibraryItem",
    serializers=LIBRARY_ITEM_SERIALIZERS,
    resource_type_field_name=None,
    many=True,
)


class LibraryListView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="listLibrary",
        summary="Library items, active ones (Admins: all with ?all=1)",
        tags=["Library"],
        parameters=[
            KIND_PARAM,
            OpenApiParameter(name="all", type=bool, required=False),
            OpenApiParameter(
                name="dimension",
                type=str,
                required=False,
                enum=list(CategoryModule.Dimension.values),
                description="Filter category-modules by FORMAT, GROUP, or AGE_TIER",
            ),
        ],
        responses={200: LIBRARY_ITEM_LIST_SCHEMA},
    )
    def get(self, request: Request, kind: str) -> Response:
        if kind not in KINDS:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        qs = _with_uses(kind)
        if kind == "category-modules":
            dim = (request.query_params.get("dimension") or "").strip().upper()
            if dim:
                qs = qs.filter(dimension=dim)
        if not (request.query_params.get("all") and _is_admin(request)):
            qs = qs.filter(active=True)
        return Response(KINDS[kind]["serializer"](qs, many=True).data)

    @extend_schema(
        operation_id="createLibraryItem",
        summary="Add a library item (Admin)",
        tags=["Library"],
        parameters=[KIND_PARAM],
        request=LIBRARY_ITEM_SCHEMA,
        responses={
            201: LIBRARY_ITEM_SCHEMA,
            400: LibraryProblemSerializer,
            403: LibraryProblemSerializer,
        },
    )
    def post(self, request: Request, kind: str) -> Response:
        if kind not in KINDS:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        if not _is_admin(request):
            return _problem("forbidden")
        spec = KINDS[kind]
        s = spec["serializer"](data=request.data)
        s.is_valid(raise_exception=True)
        try:
            data = _clean(kind, dict(s.validated_data))
        except LibraryError as exc:
            return _problem(exc.code, exc.message)
        scope = {"dimension": data["dimension"]} if kind == "category-modules" else None
        data["slug"] = _slug_for(spec["model"], data["name"], scope)
        obj = spec["model"].objects.create(**data)
        record(
            _profile(request), f"library.{spec['target']}.create", spec["target"], obj.pk, obj.name
        )
        return Response(
            spec["serializer"](_with_uses(kind).get(pk=obj.pk)).data,
            status=status.HTTP_201_CREATED,
        )


class LibraryDetailView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="updateLibraryItem",
        summary="Change a library item or switch it off (Admin). Past events keep their copy.",
        tags=["Library"],
        parameters=[KIND_PARAM],
        request=LIBRARY_ITEM_SCHEMA,
        responses={
            200: LIBRARY_ITEM_SCHEMA,
            400: LibraryProblemSerializer,
            403: LibraryProblemSerializer,
        },
    )
    def patch(self, request: Request, kind: str, item_id: str) -> Response:
        if kind not in KINDS:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        if not _is_admin(request):
            return _problem("forbidden")
        spec = KINDS[kind]
        obj = get_object_or_404(spec["model"], pk=item_id)
        s = spec["serializer"](obj, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        try:
            data = _clean(kind, dict(s.validated_data), obj)
        except LibraryError as exc:
            return _problem(exc.code, exc.message)
        for key, value in data.items():
            setattr(obj, key, value)
        obj.save()
        record(
            _profile(request),
            f"library.{spec['target']}.edit",
            spec["target"],
            obj.pk,
            obj.name,
            {"fields": sorted(data)},
        )
        return Response(spec["serializer"](_with_uses(kind).get(pk=obj.pk)).data)

    @extend_schema(
        operation_id="deleteLibraryItem",
        summary="Delete a library item (Admin); refused while it is used: switch it off instead",
        tags=["Library"],
        parameters=[KIND_PARAM],
        responses={204: None, 403: LibraryProblemSerializer, 409: LibraryProblemSerializer},
    )
    def delete(self, request: Request, kind: str, item_id: str) -> Response:
        if kind not in KINDS:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        if not _is_admin(request):
            return _problem("forbidden")
        spec = KINDS[kind]
        obj = get_object_or_404(spec["model"], pk=item_id)
        if library.in_use(obj):
            return _problem("in_use")
        record(
            _profile(request), f"library.{spec['target']}.delete", spec["target"], obj.pk, obj.name
        )
        obj.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class LibraryStarterView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="loadLibraryStarter",
        summary="Add the starter list's missing items and link older events to it (Admin)",
        tags=["Library"],
        request=None,
        responses={200: StarterResultSerializer, 403: LibraryProblemSerializer},
    )
    def post(self, request: Request) -> Response:
        if not _is_admin(request):
            return _problem("forbidden")
        out = library.load_and_link()
        record(_profile(request), "library.starter", "library", "", "", out)
        return Response(
            {
                "activities": out["activities"],
                "divisions": out["divisions"],
                "event_types": out["event_types"],
                "category_modules": out.get("category_modules", 0),
                "linked_activities": out["activities_linked"],
                "linked_groups": out["groups"],
            }
        )
