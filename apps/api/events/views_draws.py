"""Spec 012: the draw API (templates that fit, placing entries, fill, lock, unlock, swap, quick)."""

from __future__ import annotations

from typing import Any

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from events.models import BracketTemplate, Draw, EventCategory, Match
from events.permissions import can_manage_festival, can_run_event
from events.serializers import EventRegistrationPublicSerializer, LevelSidesSerializer
from events.services import draws as svc

# --- serializers -----------------------------------------------------------------------------


class DrawTemplateOptionSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField(allow_blank=True)
    kind = serializers.ChoiceField(choices=BracketTemplate.Kind.choices)
    is_starter = serializers.BooleanField()
    third_place = serializers.BooleanField()
    groups = serializers.IntegerField()
    advance = serializers.IntegerField()
    fits = serializers.BooleanField()
    reason = serializers.CharField(allow_blank=True)
    value = serializers.IntegerField(allow_null=True)
    places = serializers.IntegerField()
    byes = serializers.IntegerField()
    matches = serializers.IntegerField()


class DrawTemplateListSerializer(serializers.Serializer):
    entries = serializers.IntegerField()
    bracket = serializers.BooleanField(help_text="False for judged and taking-part activities.")
    templates = DrawTemplateOptionSerializer(many=True)


class DrawFillSerializer(serializers.Serializer):
    how = serializers.CharField()
    by = serializers.CharField(allow_blank=True)
    at = serializers.CharField()
    order = serializers.ListField(child=serializers.CharField())


class DrawSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    template_id = serializers.UUIDField(allow_null=True)
    kind = serializers.ChoiceField(choices=BracketTemplate.Kind.choices)
    template_name = serializers.CharField(allow_blank=True)
    template_name_hi = serializers.CharField(allow_blank=True)
    third_place = serializers.BooleanField()
    advance = serializers.IntegerField(help_text="Groups kind: how many of each group go through.")
    places = serializers.IntegerField()
    slots = serializers.ListField(
        child=serializers.CharField(allow_null=True), help_text='Entry id, "BYE", or null.'
    )
    fills = DrawFillSerializer(many=True)
    state = serializers.ChoiceField(choices=Draw.State.choices)
    locked_by_name = serializers.CharField(allow_blank=True)
    locked_at = serializers.DateTimeField(allow_null=True)
    version = serializers.IntegerField()


class DrawStateSerializer(serializers.Serializer):
    draw = DrawSerializer(allow_null=True)
    entries = EventRegistrationPublicSerializer(many=True)
    started = serializers.BooleanField(help_text="A match of this group has started.")
    has_matches = serializers.BooleanField()
    group_size = serializers.IntegerField(help_text="Places in each group (groups kind only).")
    groups_done = serializers.BooleanField(help_text="Every group match is finished.")
    knockout_filled = serializers.BooleanField(help_text="The knockout's first round has players.")
    level = LevelSidesSerializer(many=True, help_text="Spec 081: a name must not decide.")
    unpaired_count = serializers.IntegerField(
        help_text="Spec 023: active Doubles entries needing a partner (excluded from draw)."
    )


class DrawStartSerializer(serializers.Serializer):
    template_id = serializers.UUIDField()


class DrawSaveSerializer(serializers.Serializer):
    slots = serializers.ListField(child=serializers.CharField(allow_null=True, allow_blank=True))
    version = serializers.IntegerField(required=False)


class DrawFillRequestSerializer(serializers.Serializer):
    how = serializers.ChoiceField(choices=["seeding", "lots"])


class DrawSwapSerializer(serializers.Serializer):
    a = serializers.IntegerField(min_value=0)
    b = serializers.IntegerField(min_value=0)


class DrawAheadSerializer(serializers.Serializer):
    letter = serializers.CharField(max_length=4)
    registration_id = serializers.UUIDField(
        allow_null=True, help_text="Who is ahead. Null: decide this group again."
    )
    shown = serializers.ListField(
        child=serializers.UUIDField(), help_text="Who was ahead already on the person's screen."
    )


class DrawProblemSerializer(serializers.Serializer):
    detail = serializers.CharField()
    code = serializers.CharField()
    value = serializers.IntegerField(allow_null=True, required=False)


# --- helpers ---------------------------------------------------------------------------------


def _profile(request: Request) -> Any:
    if not request.user or not request.user.is_authenticated:
        return None
    return getattr(request.user, "member_profile", None)


def _category(
    request: Request, category_id: str, *, event_admins: bool = False
) -> tuple[EventCategory | None, Response | None]:
    category = get_object_or_404(
        EventCategory.objects.select_related("module__festival"), pk=category_id
    )
    allowed = can_run_event if event_admins else can_manage_festival
    if not allowed(_profile(request), category.module.festival_id):
        return None, Response(
            {"detail": "Only the event's Organizers can make the draw.", "code": "forbidden"},
            status=status.HTTP_403_FORBIDDEN,
        )
    return category, None


def _problem(exc: svc.DrawError) -> Response:
    conflict = {
        "locked",
        "stale",
        "started",
        "not_locked",
        "swap_started",
        "groups_not_done",
        "not_level",
    }
    return Response(
        {"detail": exc.code, "code": exc.code, "value": exc.params.get("value")},
        status=status.HTTP_409_CONFLICT if exc.code in conflict else status.HTTP_400_BAD_REQUEST,
    )


def _draw_data(draw: Draw | None) -> dict[str, Any] | None:
    if draw is None:
        return None
    return {
        "id": draw.pk,
        "template_id": draw.template_id,
        "kind": draw.kind,
        "template_name": draw.template_name,
        "template_name_hi": draw.template_name_hi,
        "third_place": bool((draw.structure or {}).get("third_place")),
        "advance": int((draw.structure or {}).get("advance") or 0),
        "places": draw.places,
        "slots": draw.slots,
        "fills": draw.fills or [],
        "state": draw.state,
        "locked_by_name": draw.locked_by.full_name if draw.locked_by else "",
        "locked_at": draw.locked_at,
        "version": draw.version,
    }


def _state(request: Request, category: EventCategory) -> Response:
    draw = Draw.objects.select_related("locked_by").filter(category=category).first()
    entries = svc.active_entries(category)
    return Response(
        {
            "draw": _draw_data(draw),
            "entries": EventRegistrationPublicSerializer(
                entries, many=True, context={"request": request}
            ).data,
            "started": svc._started(category),
            "has_matches": Match.objects.filter(category=category).exists(),
            "group_size": svc.group_size(draw) if draw and draw.kind == "GROUPS_KNOCKOUT" else 0,
            "unpaired_count": svc.unpaired_count(category),
            **svc.groups_progress(draw),
            "level": LevelSidesSerializer(svc.level_sides(draw), many=True).data,
        }
    )


STATE_RESPONSES = {200: DrawStateSerializer, 400: DrawProblemSerializer, 409: DrawProblemSerializer}


# --- views -----------------------------------------------------------------------------------


class DrawTemplatesView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="listDrawTemplates",
        summary="Bracket templates for this group, with what fits its number of entries",
        tags=["Draws"],
        responses={200: DrawTemplateListSerializer},
    )
    def get(self, request: Request, category_id: str) -> Response:
        category, denied = _category(request, category_id)
        if denied:
            return denied
        assert category is not None
        entries = len(svc.active_entries(category))
        bracket = category.module.template_type not in svc.NO_BRACKET_TEMPLATES
        rows = []
        for template in BracketTemplate.objects.filter(active=True):
            fit = svc.template_fit(template, entries)
            s = template.structure or {}
            rows.append(
                {
                    "id": template.pk,
                    "name": template.name,
                    "name_hi": template.name_hi,
                    "kind": template.kind,
                    "is_starter": template.is_starter,
                    "third_place": bool(s.get("third_place")),
                    "groups": int(s.get("groups") or 0),
                    "advance": int(s.get("advance") or 0),
                    "value": fit.get("value"),
                    **{k: fit[k] for k in ("fits", "reason", "places", "byes", "matches")},
                }
            )
        return Response({"entries": entries, "bracket": bracket, "templates": rows})


class DrawView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getDraw",
        summary="The group's draw (draft or locked) and its entries (Organizers)",
        tags=["Draws"],
        responses={200: DrawStateSerializer},
    )
    def get(self, request: Request, category_id: str) -> Response:
        category, denied = _category(request, category_id)
        if denied:
            return denied
        assert category is not None
        return _state(request, category)

    @extend_schema(
        operation_id="startDraw",
        summary="Start (or restart) a draft draw with a template",
        tags=["Draws"],
        request=DrawStartSerializer,
        responses=STATE_RESPONSES,
    )
    def post(self, request: Request, category_id: str) -> Response:
        category, denied = _category(request, category_id)
        if denied:
            return denied
        assert category is not None
        data = DrawStartSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        template = get_object_or_404(
            BracketTemplate, pk=data.validated_data["template_id"], active=True
        )
        try:
            svc.start_draw(category, template, _profile(request))
        except svc.DrawError as exc:
            return _problem(exc)
        return _state(request, category)

    @extend_schema(
        operation_id="saveDraw",
        summary="Save the draft's slots (place, swap, clear, BYE)",
        tags=["Draws"],
        request=DrawSaveSerializer,
        responses=STATE_RESPONSES,
    )
    def patch(self, request: Request, category_id: str) -> Response:
        category, denied = _category(request, category_id)
        if denied:
            return denied
        assert category is not None
        draw = get_object_or_404(Draw, category=category)
        data = DrawSaveSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            svc.save_slots(draw, data.validated_data["slots"], data.validated_data.get("version"))
        except svc.DrawError as exc:
            return _problem(exc)
        return _state(request, category)


def _action(name: str, summary: str, request_serializer: Any = None) -> type[APIView]:
    class _View(APIView):
        permission_classes = [AllowAny]

        @extend_schema(
            operation_id=name,
            summary=summary,
            tags=["Draws"],
            request=request_serializer,
            responses=STATE_RESPONSES,
        )
        def post(self, request: Request, category_id: str) -> Response:
            # ADR 0016: event admins make no draw, but let the winners of the groups go on.
            goes_on = name in ("advanceDraw", "putAhead")
            category, denied = _category(request, category_id, event_admins=goes_on)
            if denied:
                return denied
            assert category is not None
            actor = _profile(request)
            try:
                if name == "quickDraw":
                    svc.quick_draw(category, actor)
                    return _state(request, category)
                draw = Draw.objects.filter(category=category).first()
                if draw is None:
                    raise svc.DrawError("no_draw")
                if name == "fillDraw":
                    body = DrawFillRequestSerializer(data=request.data)
                    body.is_valid(raise_exception=True)
                    svc.fill_draw(draw, body.validated_data["how"], actor)
                elif name == "lockDraw":
                    svc.lock_draw(draw, actor)
                elif name == "unlockDraw":
                    svc.unlock_draw(draw, actor)
                elif name == "swapDraw":
                    body = DrawSwapSerializer(data=request.data)
                    body.is_valid(raise_exception=True)
                    svc.swap_locked(draw, body.validated_data["a"], body.validated_data["b"], actor)
                elif name == "advanceDraw":
                    svc.advance_groups(draw, actor)
                elif name == "putAhead":
                    body = DrawAheadSerializer(data=request.data)
                    body.is_valid(raise_exception=True)
                    said = body.validated_data
                    svc.put_ahead(
                        draw,
                        said["letter"],
                        str(said["registration_id"]) if said["registration_id"] else None,
                        [str(pk) for pk in said["shown"]],
                        actor,
                    )
            except svc.DrawError as exc:
                return _problem(exc)
            return _state(request, category)

    _View.__name__ = f"{name[0].upper()}{name[1:]}View"
    return _View


DrawFillView = _action(
    "fillDraw", "Fill the empty slots by seeding or by drawing lots", DrawFillRequestSerializer
)
DrawLockView = _action("lockDraw", "Lock the draw: create the matches and advance BYEs")
DrawUnlockView = _action("unlockDraw", "Unlock the draw while no match has started")
DrawSwapView = _action(
    "swapDraw",
    "Swap two first-round entries after the lock (unplayed matches only)",
    DrawSwapSerializer,
)
DrawAdvanceView = _action(
    "advanceDraw", "Groups are done: put the top of each group into the knockout"
)
DrawAheadView = _action(
    "putAhead",
    "Say who is ahead of those who are level on everything in a group",
    DrawAheadSerializer,
)
DrawQuickView = _action("quickDraw", "Fill all by seeding and lock (the plain template)")
