"""Spec 024: views for lifecycle, Excel I/O, parallel dynamic schedule, and Mark Live."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import UUID

from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import MemberProfile, RoleAssignment
from accounts.permissions import IsAuthenticatedMember
from events.models import (
    ActivityModule,
    EventCategory,
    Festival,
    Match,
    PerformanceEntry,
    ScheduleBlock,
    ScheduleBreak,
    ScheduleTrack,
)
from events.permissions import can_enter_people, can_manage_festival, can_view_festival
from events.serializers_ops import (
    BracketImportPreviewSerializer,
    BracketImportUploadSerializer,
    FestivalScheduleResponseSerializer,
    ModuleLiveStatusRequestSerializer,
    ModuleLiveStatusResponseSerializer,
    RegistrationImportCommitSerializer,
    RegistrationImportResultSerializer,
    RegistrationImportUploadSerializer,
    RegistrationStateRequestSerializer,
    RegistrationStateResponseSerializer,
    ScheduleActionRequestSerializer,
    ScheduleBlockSerializer,
    ScheduleBlockWriteSerializer,
    ScheduleBootstrapRequestSerializer,
    ScheduleBreakSerializer,
    ScheduleBreakWriteSerializer,
    ScheduleTrackSerializer,
    ScheduleTrackWriteSerializer,
)
from events.services import payment_receipts as receipt_svc
from events.services.caps import CapError, set_festival_registration_state
from events.services.excel_io import (
    VALID_EXPORT_MODES,
    ExcelImportError,
    commit_draw_import,
    export_brackets_xlsx,
    export_draw_template_xlsx,
    export_payment_reconciliation_workbook,
    export_registrations_xlsx,
    preview_draw_import,
)
from events.services.live_guard import LiveGuardError, set_module_live_status
from events.services.registration_excel import (
    RegistrationImportError,
    commit_festival_registration_import,
    export_registration_template_xlsx,
    held_rows_xlsx,
    preview_festival_registration_import,
)
from events.services.schedule import (
    ScheduleError,
    apply_schedule_action,
    bootstrap_schedule,
    project_festival_schedule,
    sync_tracks_for_break_transition,
)
from events.views_draws import DrawSerializer, _draw_data

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _request_profile(request: Request) -> MemberProfile | None:
    if not request.user or not request.user.is_authenticated:
        return None
    return getattr(request.user, "member_profile", None)


def _can_export_registrations(profile: MemberProfile | None, festival: Festival) -> bool:
    if profile is None:
        return False
    if can_manage_festival(profile, festival.id):
        return True
    return RoleAssignment.objects.filter(
        member=profile,
        role=RoleAssignment.Role.MEMBER_MANAGER,
        scope_festival_id__isnull=True,
        scope_module_id__isnull=True,
    ).exists()


def _can_export_festival_brackets(profile: MemberProfile | None, festival: Festival) -> bool:
    if profile is None:
        return False
    if can_manage_festival(profile, festival.id):
        return True
    return (
        RoleAssignment.objects.filter(
            member=profile,
            role__in=[RoleAssignment.Role.MEMBER_MANAGER, RoleAssignment.Role.SCORER],
            scope_module_id__isnull=True,
        )
        .filter(Q(scope_festival_id__isnull=True) | Q(scope_festival_id=festival.id))
        .exists()
    )


def _parse_day_param(raw: str | None) -> tuple[int | None, Response | None]:
    if raw in (None, ""):
        return None, None
    try:
        day = int(raw)
        if day < 1:
            raise ValueError
        return day, None
    except ValueError:
        return None, Response(
            {"code": "invalid_day_number", "detail": "day must be a positive integer."},
            status=status.HTTP_400_BAD_REQUEST,
        )


def _single_track_payload(festival: Festival, track_id: UUID) -> dict:
    projected = project_festival_schedule(festival)
    for t in projected["tracks"]:
        if t["id"] == track_id:
            return t
    return {}


def _single_block_payload(festival: Festival, block_id: UUID) -> dict:
    projected = project_festival_schedule(festival)
    for t in projected["tracks"]:
        for b in t["blocks"]:
            if b["id"] == block_id:
                return b
    return {}


def _single_break_payload(festival: Festival, break_id: UUID) -> dict:
    projected = project_festival_schedule(festival)
    for b in projected["breaks"]:
        if b["id"] == break_id:
            return b
    return {}


# --- Wave 1: Lifecycle & Registrations Excel -------------------------------------------------


class FestivalRegistrationStateView(APIView):
    """One-tap open/close registration lifecycle transition for an event."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="setFestivalRegistrationState",
        summary="Open or close registration for a festival",
        tags=["Events Operations"],
        request=RegistrationStateRequestSerializer,
        responses={200: RegistrationStateResponseSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival.objects.filter(is_casual_bucket=False), slug=slug)
        profile = _request_profile(request)
        if not can_manage_festival(profile, festival.id):
            raise PermissionDenied("You do not have permission to manage this festival.")

        serializer = RegistrationStateRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            result = set_festival_registration_state(
                festival,
                serializer.validated_data["action"],
                publish_if_draft=serializer.validated_data.get("publish_if_draft", True),
                actor=profile,
            )
        except CapError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        return Response(
            RegistrationStateResponseSerializer(result).data,
            status=status.HTTP_200_OK,
        )


class FestivalExportRegistrationsView(APIView):
    """Download festival (or single-category) registrations as an Excel workbook."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="exportFestivalRegistrations",
        summary="Export event registrations as .xlsx (public, staff, or translation mode)",
        tags=["Events Operations"],
        parameters=[
            OpenApiParameter(
                name="mode",
                type=str,
                required=False,
                enum=list(VALID_EXPORT_MODES),
                description=(
                    "Export mode: 'public' (no PII), 'staff' (full staff columns), "
                    "or 'translation' (staff-only bilingual enrichment sheet with IDs)."
                ),
            ),
            OpenApiParameter(
                name="bilingual",
                type=bool,
                required=False,
                description=(
                    "When 1/true on 'public' or 'staff' exports, include Player Name (HI) "
                    "and Village / Unit (HI) columns alongside English columns."
                ),
            ),
            OpenApiParameter(
                name="category",
                type=str,
                required=False,
                description="Optional category UUID to export a single group (preferred).",
            ),
            OpenApiParameter(
                name="category_id",
                type=str,
                required=False,
                description="Legacy alias for 'category' UUID query parameter.",
            ),
            OpenApiParameter(
                name="module",
                type=str,
                required=False,
                description="Optional activity module UUID to export a single activity.",
            ),
        ],
        responses={(200, XLSX_CONTENT_TYPE): bytes},
    )
    def get(self, request: Request, slug: str) -> HttpResponse | Response:
        festival = get_object_or_404(Festival.objects.filter(is_casual_bucket=False), slug=slug)
        profile = _request_profile(request)
        if not _can_export_registrations(profile, festival):
            raise PermissionDenied("You do not have permission to export these registrations.")

        mode = (request.query_params.get("mode") or "public").strip().lower()
        if mode not in VALID_EXPORT_MODES:
            return Response(
                {
                    "code": "invalid_mode",
                    "detail": "mode must be 'public', 'staff', or 'translation'.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        bilingual = _parse_bool_flag(request.query_params.get("bilingual"))

        raw_category_id = (
            request.query_params.get("category_id") or request.query_params.get("category") or ""
        ).strip()
        category_id: UUID | None = None
        if raw_category_id:
            try:
                category_id = UUID(raw_category_id)
            except ValueError:
                return Response(
                    {"code": "invalid_category_id", "detail": "category_id must be a valid UUID."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            get_object_or_404(EventCategory, id=category_id, module__festival=festival)

        raw_module_id = (
            request.query_params.get("module") or request.query_params.get("module_id") or ""
        ).strip()
        module_id: UUID | None = None
        if raw_module_id:
            try:
                module_id = UUID(raw_module_id)
            except ValueError:
                return Response(
                    {"code": "invalid_module_id", "detail": "module must be a valid UUID."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            get_object_or_404(ActivityModule, id=module_id, festival=festival)

        payload = export_registrations_xlsx(
            festival,
            mode=mode,
            category_id=category_id,
            module_id=module_id,
            bilingual=bilingual,
        )
        response = HttpResponse(payload, content_type=XLSX_CONTENT_TYPE)
        suffix = f"{mode}-bilingual" if bilingual and mode != "translation" else mode
        response["Content-Disposition"] = (
            f'attachment; filename="{festival.slug}-registrations-{suffix}.xlsx"'
        )
        return response


def _parse_bool_flag(raw: object) -> bool:
    return str(raw or "").strip().lower() in ("true", "1", "yes", "on")


class FestivalPaymentReconciliationExportView(APIView):
    """Organizer/Admin-only private accounting Excel export (2 sheets, formula-safe)."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="exportFestivalPaymentReconciliation",
        summary="Export payment reconciliation workbook (.xlsx) for organizers and admins",
        tags=["Events Operations"],
        parameters=[
            OpenApiParameter(name="status", type=str, required=False),
            OpenApiParameter(name="module", type=str, required=False),
            OpenApiParameter(name="q", type=str, required=False),
        ],
        responses={(200, XLSX_CONTENT_TYPE): bytes},
    )
    def get(self, request: Request, slug: str) -> HttpResponse | Response:
        festival = get_object_or_404(Festival.objects.filter(is_casual_bucket=False), slug=slug)
        profile = _request_profile(request)
        if not can_manage_festival(profile, festival.id):
            raise PermissionDenied("You do not have permission to export reconciliation data.")

        status_param = (request.query_params.get("status") or "ALL").strip().upper()
        if status_param not in receipt_svc.VALID_RECEIPT_FILTERS:
            return Response(
                {"code": "invalid_status", "detail": "invalid_status"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        raw_module = (request.query_params.get("module") or "").strip()
        module_id: UUID | None = None
        if raw_module:
            try:
                module_id = UUID(raw_module)
            except ValueError:
                return Response(
                    {"code": "invalid_module_id", "detail": "module must be a valid UUID."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        reconciliation = receipt_svc.build_payment_reconciliation(
            festival,
            status_filter=status_param,
            module_id=module_id,
            q=request.query_params.get("q") or "",
        )
        payload = export_payment_reconciliation_workbook(festival, reconciliation)
        response = HttpResponse(payload, content_type=XLSX_CONTENT_TYPE)
        response["Content-Disposition"] = (
            f'attachment; filename="{festival.slug}-payment-reconciliation.xlsx"'
        )
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response


def _parse_optional_module_id(
    festival: Festival, raw_module_id: str | None
) -> tuple[UUID | None, Response | None]:
    cleaned = (raw_module_id or "").strip()
    if not cleaned:
        return None, None
    try:
        mid = UUID(cleaned)
    except ValueError:
        return None, Response(
            {"code": "invalid_module_id", "detail": "module_id must be a valid UUID."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    get_object_or_404(ActivityModule, id=mid, festival=festival)
    return mid, None


def _parse_skip_row_keys(raw: object) -> tuple[set[str], Response | None]:
    if raw is None or raw == "":
        return set(), None
    if isinstance(raw, (list, tuple, set)):
        return {str(k) for k in raw if str(k).strip()}, None
    text = str(raw).strip()
    if not text:
        return set(), None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return set(), Response(
            {"code": "bad_file", "detail": "skip_row_keys must be a JSON array."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not isinstance(parsed, list):
        return set(), Response(
            {"code": "bad_file", "detail": "skip_row_keys must be a JSON array."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return {str(k) for k in parsed if str(k).strip()}, None


class FestivalRegistrationTemplateView(APIView):
    """Download a guided 2-sheet Excel registration import template with dropdown validations."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="downloadFestivalRegistrationTemplate",
        summary="Download guided registration import .xlsx template with Reference dropdowns",
        tags=["Events Operations"],
        parameters=[
            OpenApiParameter(
                name="module",
                type=str,
                required=False,
                description="Optional activity module UUID to pre-fill sample rows.",
            ),
        ],
        responses={(200, XLSX_CONTENT_TYPE): bytes},
    )
    def get(self, request: Request, slug: str) -> HttpResponse | Response:
        festival = get_object_or_404(Festival.objects.filter(is_casual_bucket=False), slug=slug)
        profile = _request_profile(request)
        if not _can_export_registrations(profile, festival):
            raise PermissionDenied("You do not have permission to download this template.")

        module_id, err = _parse_optional_module_id(
            festival,
            request.query_params.get("module") or request.query_params.get("module_id"),
        )
        if err is not None:
            return err

        payload = export_registration_template_xlsx(festival, module_id=module_id)
        response = HttpResponse(payload, content_type=XLSX_CONTENT_TYPE)
        response["Content-Disposition"] = (
            f'attachment; filename="{festival.slug}-registration-template.xlsx"'
        )
        return response


class FestivalRegistrationImportPreviewView(APIView):
    """Preview and validate a forgiving .xlsx/.csv registration upload without saving."""

    permission_classes = [IsAuthenticatedMember]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        operation_id="previewFestivalRegistrationImport",
        summary="Preview a forgiving registration or bilingual enrich Excel/CSV upload",
        description=(
            "Optional form field 'mode' accepts 'import' (default, additive/update) or "
            "'enrich' (duplicate-safe bilingual update matching Registration ID -> Member ID -> "
            "Mobile No. + category -> Serial No + category). Unmatched/ambiguous rows in enrich "
            "mode report registration_action='unmatched'/'ambiguous' with warnings "
            "'enrich_unmatched'/'enrich_ambiguous'."
        ),
        tags=["Events Operations"],
        request=RegistrationImportUploadSerializer,
        responses={200: RegistrationImportResultSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival.objects.filter(is_casual_bucket=False), slug=slug)
        profile = _request_profile(request)
        if not _can_export_registrations(profile, festival):
            raise PermissionDenied("You do not have permission to import registrations.")

        upload = request.FILES.get("file")
        if upload is None:
            return Response(
                {"code": "bad_file", "detail": "Upload an .xlsx or .csv file in the 'file' field."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        module_id, err = _parse_optional_module_id(
            festival,
            str(request.data.get("module_id") or request.data.get("module") or ""),
        )
        if err is not None:
            return err

        skip_row_keys, skip_err = _parse_skip_row_keys(request.data.get("skip_row_keys"))
        if skip_err is not None:
            return skip_err

        mode = str(request.data.get("mode") or "import").strip().lower()
        if mode not in ("import", "enrich"):
            return Response(
                {"code": "invalid_mode", "detail": "mode must be 'import' or 'enrich'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        on_match = str(request.data.get("on_match") or "update").strip().lower()
        if on_match not in ("update", "skip"):
            on_match = "update"

        try:
            result = preview_festival_registration_import(
                festival,
                upload,
                module_id=module_id,
                on_match=on_match,
                skip_row_keys=skip_row_keys,
                mode=mode,
            )
        except RegistrationImportError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        return Response(
            RegistrationImportResultSerializer(result).data,
            status=status.HTTP_200_OK,
        )


class FestivalRegistrationImportHeldView(APIView):
    """Give back the rows that were left out, so they can be corrected and uploaded again."""

    permission_classes = [IsAuthenticatedMember]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        operation_id="downloadHeldRegistrationRows",
        summary="Download only the left-out rows of an uploaded sheet, with the reasons",
        tags=["Events Operations"],
        request={
            "multipart/form-data": {
                "type": "object",
                "properties": {
                    "file": {"type": "string", "format": "binary"},
                    "reasons": {
                        "type": "string",
                        "description": "JSON object: row number to the reason shown beside it.",
                    },
                },
                "required": ["file", "reasons"],
            }
        },
        responses={(200, XLSX_CONTENT_TYPE): OpenApiTypes.BINARY},
    )
    def post(self, request: Request, slug: str) -> HttpResponse:
        festival = get_object_or_404(Festival.objects.filter(is_casual_bucket=False), slug=slug)
        if not _can_export_registrations(_request_profile(request), festival):
            raise PermissionDenied("You do not have permission to import registrations.")
        upload = request.FILES.get("file")
        try:
            raw = json.loads(str(request.data.get("reasons") or ""))
            reasons = {int(k): str(v) for k, v in raw.items()}
        except (ValueError, AttributeError):
            reasons = {}
        if upload is None or not reasons:
            return Response(
                {"code": "bad_file", "detail": "bad_file"}, status=status.HTTP_400_BAD_REQUEST
            )
        try:
            payload = held_rows_xlsx(upload, reasons)
        except RegistrationImportError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        response = HttpResponse(payload, content_type=XLSX_CONTENT_TYPE)
        response["Content-Disposition"] = f'attachment; filename="{festival.slug}-left-out.xlsx"'
        response["Cache-Control"] = "private, no-store"
        return response


class FestivalRegistrationImportCommitView(APIView):
    """Atomically commit a validated registration Excel/CSV upload (additive/update-only)."""

    permission_classes = [IsAuthenticatedMember]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        operation_id="commitFestivalRegistrationImport",
        summary="Atomically import or enrich a registration Excel/CSV upload",
        description=(
            "Optional form field 'mode' accepts 'import' (default, additive/update) or "
            "'enrich' (duplicate-safe bilingual update; never creates new members, teams, "
            "categories, or registrations)."
        ),
        tags=["Events Operations"],
        request=RegistrationImportCommitSerializer,
        responses={200: RegistrationImportResultSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival.objects.filter(is_casual_bucket=False), slug=slug)
        profile = _request_profile(request)
        if not _can_export_registrations(profile, festival):
            raise PermissionDenied("You do not have permission to import registrations.")

        upload = request.FILES.get("file")
        if upload is None:
            return Response(
                {"code": "bad_file", "detail": "Upload an .xlsx or .csv file in the 'file' field."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        module_id, err = _parse_optional_module_id(
            festival,
            str(request.data.get("module_id") or request.data.get("module") or ""),
        )
        if err is not None:
            return err

        skip_row_keys, skip_err = _parse_skip_row_keys(request.data.get("skip_row_keys"))
        if skip_err is not None:
            return skip_err

        mode = str(request.data.get("mode") or "import").strip().lower()
        if mode not in ("import", "enrich"):
            return Response(
                {"code": "invalid_mode", "detail": "mode must be 'import' or 'enrich'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        on_match = str(request.data.get("on_match") or "update").strip().lower()
        if on_match not in ("update", "skip"):
            on_match = "update"

        create_missing_categories = _parse_bool_flag(request.data.get("create_missing_categories"))
        override_cap = _parse_bool_flag(request.data.get("override_cap"))
        if override_cap and not can_manage_festival(profile, festival.id):
            return Response(
                {
                    "code": "override_cap_forbidden",
                    "detail": "Only Festival Organizers or Admins can override entry limits.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            result = commit_festival_registration_import(
                festival,
                upload,
                actor=profile,
                module_id=module_id,
                on_match=on_match,
                create_missing_categories=create_missing_categories,
                override_cap=override_cap,
                skip_row_keys=skip_row_keys,
                mode=mode,
            )
        except RegistrationImportError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        return Response(
            RegistrationImportResultSerializer(result).data,
            status=status.HTTP_200_OK,
        )


# --- Wave 2: Bracket Excel Export, Template & Validated Import -------------------------------


class FestivalExportBracketsView(APIView):
    """Download all brackets in an event as a multi-sheet .xlsx workbook (zero PII)."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="exportFestivalBrackets",
        summary="Export all event brackets as a multi-sheet .xlsx workbook (zero PII)",
        tags=["Events Operations"],
        responses={(200, XLSX_CONTENT_TYPE): bytes},
    )
    def get(self, request: Request, slug: str) -> HttpResponse:
        festival = get_object_or_404(Festival.objects.filter(is_casual_bucket=False), slug=slug)
        profile = _request_profile(request)
        if not _can_export_festival_brackets(profile, festival):
            raise PermissionDenied("You do not have permission to export brackets.")

        payload = export_brackets_xlsx(festival)
        response = HttpResponse(payload, content_type=XLSX_CONTENT_TYPE)
        response["Content-Disposition"] = f'attachment; filename="{festival.slug}-brackets.xlsx"'
        return response


class CategoryExportBracketView(APIView):
    """Download a single category's bracket/draw as an .xlsx workbook (zero PII)."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="exportCategoryBracket",
        summary="Export one category bracket/draw as .xlsx (zero PII)",
        tags=["Events Operations"],
        responses={(200, XLSX_CONTENT_TYPE): bytes},
    )
    def get(self, request: Request, category_id: UUID) -> HttpResponse:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"),
            pk=category_id,
            module__festival__is_casual_bucket=False,
        )
        profile = _request_profile(request)
        if not can_enter_people(profile, category.module):
            raise PermissionDenied("You do not have permission to export this bracket.")

        payload = export_brackets_xlsx(category.module.festival, category_id=category.id)
        response = HttpResponse(payload, content_type=XLSX_CONTENT_TYPE)
        response["Content-Disposition"] = (
            f'attachment; filename="{category.module.slug}-{category.id}-bracket.xlsx"'
        )
        return response


class CategoryDrawTemplateView(APIView):
    """Download an Excel draw import template with a Registered Entries reference sheet."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="downloadDrawTemplate",
        summary="Download draw import .xlsx template with Registered Entries reference sheet",
        tags=["Events Operations"],
        responses={(200, XLSX_CONTENT_TYPE): bytes},
    )
    def get(self, request: Request, category_id: UUID) -> HttpResponse:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"),
            pk=category_id,
            module__festival__is_casual_bucket=False,
        )
        profile = _request_profile(request)
        if not can_enter_people(profile, category.module):
            raise PermissionDenied("You do not have permission to download this template.")

        payload = export_draw_template_xlsx(category)
        response = HttpResponse(payload, content_type=XLSX_CONTENT_TYPE)
        response["Content-Disposition"] = (
            f'attachment; filename="{category.module.slug}-{category.id}-draw-template.xlsx"'
        )
        return response


class CategoryDrawImportPreviewView(APIView):
    """Upload a bracket .xlsx file to preview pairings, validation errors, and warnings."""

    permission_classes = [IsAuthenticatedMember]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        operation_id="previewDrawImport",
        summary="Preview and validate a bracket Excel (.xlsx) upload without saving",
        tags=["Events Operations"],
        request=BracketImportUploadSerializer,
        responses={200: BracketImportPreviewSerializer},
    )
    def post(self, request: Request, category_id: UUID) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"),
            pk=category_id,
            module__festival__is_casual_bucket=False,
        )
        profile = _request_profile(request)
        if not can_manage_festival(profile, category.module.festival_id):
            raise PermissionDenied("You do not have permission to import this bracket.")

        upload = request.FILES.get("file")
        if upload is None:
            return Response(
                {"code": "file_required", "detail": "Upload an .xlsx file in the 'file' field."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            result = preview_draw_import(category, upload)
        except ExcelImportError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        return Response(BracketImportPreviewSerializer(result).data, status=status.HTTP_200_OK)


class CategoryDrawImportCommitView(APIView):
    """Re-validate and commit a bracket .xlsx upload into the category's Draw."""

    permission_classes = [IsAuthenticatedMember]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        operation_id="commitDrawImport",
        summary="Commit a validated bracket Excel (.xlsx) upload into the draw",
        tags=["Events Operations"],
        request=BracketImportUploadSerializer,
        responses={200: DrawSerializer},
    )
    def post(self, request: Request, category_id: UUID) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"),
            pk=category_id,
            module__festival__is_casual_bucket=False,
        )
        profile = _request_profile(request)
        if not can_manage_festival(profile, category.module.festival_id):
            raise PermissionDenied("You do not have permission to import this bracket.")

        upload = request.FILES.get("file")
        if upload is None:
            return Response(
                {"code": "file_required", "detail": "Upload an .xlsx file in the 'file' field."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        raw_lock = str(request.data.get("lock_draw") or "").strip().lower()
        lock_draw = raw_lock in ("true", "1", "yes", "on")
        try:
            draw = commit_draw_import(category, upload, actor=profile, lock_draw=lock_draw)
        except ExcelImportError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        return Response(DrawSerializer(_draw_data(draw)).data, status=status.HTTP_200_OK)


# --- Wave 2: Parallel Dynamic Schedule -------------------------------------------------------


class FestivalScheduleView(APIView):
    """Public live parallel dynamic schedule (zero PII; published festivals only for anon)."""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getFestivalSchedule",
        summary="Get dynamic parallel event-day schedule with projected times (zero PII)",
        tags=["Schedule & Live"],
        parameters=[
            OpenApiParameter(
                name="day",
                type=int,
                required=False,
                description="Optional day number filter (1, 2, ...).",
            )
        ],
        responses={200: FestivalScheduleResponseSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival.objects.filter(is_casual_bucket=False), slug=slug)
        profile = _request_profile(request)
        if not can_view_festival(profile, festival):
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        day_number, err = _parse_day_param(request.query_params.get("day"))
        if err is not None:
            return err
        payload = project_festival_schedule(festival, day_number=day_number)
        return Response(
            FestivalScheduleResponseSerializer(payload).data,
            status=status.HTTP_200_OK,
        )


class FestivalScheduleBootstrapView(APIView):
    """Idempotently generate parallel tracks, queued blocks, and default Lunch Break."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="bootstrapFestivalSchedule",
        summary="Auto-generate parallel schedule tracks, queued blocks, and optional Lunch Break",
        tags=["Schedule & Live"],
        request=ScheduleBootstrapRequestSerializer,
        responses={200: FestivalScheduleResponseSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival.objects.filter(is_casual_bucket=False), slug=slug)
        profile = _request_profile(request)
        if not can_manage_festival(profile, festival.id):
            raise PermissionDenied("You do not have permission to manage this schedule.")

        serializer = ScheduleBootstrapRequestSerializer(data=request.data or {})
        serializer.is_valid(raise_exception=True)
        try:
            payload = bootstrap_schedule(
                festival,
                day_number=serializer.validated_data.get("day_number", 1),
                default_minutes=serializer.validated_data.get("default_minutes", 15),
                include_lunch=serializer.validated_data.get("include_lunch", True),
                actor=profile,
            )
        except ScheduleError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        return Response(
            FestivalScheduleResponseSerializer(payload).data,
            status=status.HTTP_200_OK,
        )


class ScheduleTrackListCreateView(APIView):
    """List parallel schedule tracks or add a new court/station track (Q2: A)."""

    def get_permissions(self):
        if self.request.method == "GET":
            return [AllowAny()]
        return [IsAuthenticatedMember()]

    @extend_schema(
        operation_id="listScheduleTracks",
        summary="List parallel schedule tracks for a festival",
        tags=["Schedule & Live"],
        responses={200: ScheduleTrackSerializer(many=True)},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival.objects.filter(is_casual_bucket=False), slug=slug)
        profile = _request_profile(request)
        if not can_view_festival(profile, festival):
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        day_number, err = _parse_day_param(request.query_params.get("day"))
        if err is not None:
            return err
        payload = project_festival_schedule(festival, day_number=day_number)
        return Response(ScheduleTrackSerializer(payload["tracks"], many=True).data)

    @extend_schema(
        operation_id="createScheduleTrack",
        summary="Create a parallel schedule track (e.g. extra court/station under an activity)",
        tags=["Schedule & Live"],
        request=ScheduleTrackWriteSerializer,
        responses={201: ScheduleTrackSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival.objects.filter(is_casual_bucket=False), slug=slug)
        profile = _request_profile(request)
        if not can_manage_festival(profile, festival.id):
            raise PermissionDenied("You do not have permission to manage this schedule.")

        serializer = ScheduleTrackWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        title = (data.get("title") or "").strip()
        if not title:
            return Response(
                {"code": "title_required", "detail": "title is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        activity_module = None
        if data.get("activity_module_id") is not None:
            activity_module = get_object_or_404(
                ActivityModule, pk=data["activity_module_id"], festival=festival
            )

        now_iso = _now_iso()
        track = ScheduleTrack.objects.create(
            festival=festival,
            activity_module=activity_module,
            title=title,
            title_hi=(data.get("title_hi") or "").strip(),
            day_number=data.get("day_number", 1),
            default_item_minutes=data.get("default_item_minutes", 15),
            state=data.get("state", ScheduleTrack.State.NOT_STARTED),
            planned_start_time=data.get("planned_start_time"),
            anchor_started_at=data.get("anchor_started_at"),
            active_offset_minutes=data.get("active_offset_minutes", 0),
            display_order=data.get("display_order", 0),
            version=1,
            field_updated_at={"title": now_iso, "state": now_iso},
        )
        return Response(
            ScheduleTrackSerializer(_single_track_payload(festival, track.id)).data,
            status=status.HTTP_201_CREATED,
        )


class ScheduleTrackDetailView(APIView):
    """Update or delete a parallel schedule track."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="updateScheduleTrack",
        summary="Update a parallel schedule track",
        tags=["Schedule & Live"],
        request=ScheduleTrackWriteSerializer,
        responses={200: ScheduleTrackSerializer},
    )
    def patch(self, request: Request, track_id: UUID) -> Response:
        track = get_object_or_404(ScheduleTrack.objects.select_related("festival"), pk=track_id)
        profile = _request_profile(request)
        if not can_manage_festival(profile, track.festival_id):
            raise PermissionDenied("You do not have permission to manage this schedule.")

        serializer = ScheduleTrackWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        stamps = dict(track.field_updated_at or {})
        now_iso = _now_iso()
        changed: list[str] = []

        if "activity_module_id" in data:
            mod_id = data["activity_module_id"]
            track.activity_module = (
                get_object_or_404(ActivityModule, pk=mod_id, festival=track.festival)
                if mod_id is not None
                else None
            )
            stamps["activity_module_id"] = now_iso
            changed.append("activity_module")
        for field_name in (
            "title",
            "title_hi",
            "day_number",
            "default_item_minutes",
            "state",
            "planned_start_time",
            "anchor_started_at",
            "active_offset_minutes",
            "display_order",
        ):
            if field_name in data:
                setattr(track, field_name, data[field_name])
                stamps[field_name] = now_iso
                changed.append(field_name)

        if changed:
            track.field_updated_at = stamps
            track.version += 1
            track.save(update_fields=[*changed, "field_updated_at", "version", "updated_at"])

        return Response(
            ScheduleTrackSerializer(_single_track_payload(track.festival, track.id)).data
        )

    @extend_schema(
        operation_id="deleteScheduleTrack",
        summary="Delete a parallel schedule track",
        tags=["Schedule & Live"],
        responses={204: None},
    )
    def delete(self, request: Request, track_id: UUID) -> Response:
        track = get_object_or_404(ScheduleTrack.objects.select_related("festival"), pk=track_id)
        profile = _request_profile(request)
        if not can_manage_festival(profile, track.festival_id):
            raise PermissionDenied("You do not have permission to manage this schedule.")
        track.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ScheduleBlockListCreateView(APIView):
    """Add an ordered timed block to a parallel schedule track."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="createScheduleBlock",
        summary="Add a timed block to a parallel schedule track",
        tags=["Schedule & Live"],
        request=ScheduleBlockWriteSerializer,
        responses={201: ScheduleBlockSerializer},
    )
    def post(self, request: Request, track_id: UUID) -> Response:
        track = get_object_or_404(ScheduleTrack.objects.select_related("festival"), pk=track_id)
        profile = _request_profile(request)
        if not can_manage_festival(profile, track.festival_id):
            raise PermissionDenied("You do not have permission to manage this schedule.")

        serializer = ScheduleBlockWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        category = (
            get_object_or_404(
                EventCategory, pk=data["category_id"], module__festival=track.festival
            )
            if data.get("category_id") is not None
            else None
        )
        match = (
            get_object_or_404(Match, pk=data["match_id"], category__module__festival=track.festival)
            if data.get("match_id") is not None
            else None
        )
        performance = (
            get_object_or_404(
                PerformanceEntry,
                pk=data["performance_id"],
                category__module__festival=track.festival,
            )
            if data.get("performance_id") is not None
            else None
        )
        after_break = (
            get_object_or_404(ScheduleBreak, pk=data["after_break_id"], festival=track.festival)
            if data.get("after_break_id") is not None
            else None
        )

        next_order = data.get("order_index")
        if next_order is None:
            last = (
                ScheduleBlock.objects.filter(track=track)
                .order_by("-order_index")
                .values_list("order_index", flat=True)
                .first()
            )
            next_order = (last + 1) if last is not None else 0

        now_iso = _now_iso()
        block = ScheduleBlock.objects.create(
            track=track,
            category=category,
            match=match,
            performance=performance,
            title=(data.get("title") or "").strip(),
            title_hi=(data.get("title_hi") or "").strip(),
            order_index=next_order,
            duration_minutes=data.get("duration_minutes", track.default_item_minutes),
            state=data.get("state", ScheduleBlock.State.QUEUED),
            actual_started_at=data.get("actual_started_at"),
            actual_ended_at=data.get("actual_ended_at"),
            after_break=after_break,
            version=1,
            field_updated_at={"state": now_iso},
        )
        return Response(
            ScheduleBlockSerializer(_single_block_payload(track.festival, block.id)).data,
            status=status.HTTP_201_CREATED,
        )


class ScheduleBlockDetailView(APIView):
    """Update or delete a timed block inside a schedule track."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="updateScheduleBlock",
        summary="Update a timed schedule block (reorder, duration, complete/skip)",
        tags=["Schedule & Live"],
        request=ScheduleBlockWriteSerializer,
        responses={200: ScheduleBlockSerializer},
    )
    def patch(self, request: Request, block_id: UUID) -> Response:
        block = get_object_or_404(
            ScheduleBlock.objects.select_related("track__festival"), pk=block_id
        )
        festival = block.track.festival
        profile = _request_profile(request)
        if not can_manage_festival(profile, festival.id):
            raise PermissionDenied("You do not have permission to manage this schedule.")

        serializer = ScheduleBlockWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        stamps = dict(block.field_updated_at or {})
        now = timezone.now()
        now_iso = _now_iso()
        changed: list[str] = []
        completed_now = False

        fk_specs = (
            ("category_id", "category", EventCategory, {"module__festival": festival}),
            ("match_id", "match", Match, {"category__module__festival": festival}),
            (
                "performance_id",
                "performance",
                PerformanceEntry,
                {"category__module__festival": festival},
            ),
            ("after_break_id", "after_break", ScheduleBreak, {"festival": festival}),
        )
        for key, attr, model_cls, extra_filter in fk_specs:
            if key in data:
                val = data[key]
                setattr(
                    block,
                    attr,
                    get_object_or_404(model_cls, pk=val, **extra_filter)
                    if val is not None
                    else None,
                )
                stamps[key] = now_iso
                changed.append(attr)

        for field_name in (
            "title",
            "title_hi",
            "order_index",
            "duration_minutes",
            "state",
            "actual_started_at",
            "actual_ended_at",
        ):
            if field_name in data:
                if (
                    field_name == "state"
                    and data[field_name] == ScheduleBlock.State.COMPLETED
                    and block.state != ScheduleBlock.State.COMPLETED
                ):
                    completed_now = True
                setattr(block, field_name, data[field_name])
                stamps[field_name] = now_iso
                changed.append(field_name)

        if completed_now and block.actual_ended_at is None and "actual_ended_at" not in data:
            block.actual_ended_at = now
            stamps["actual_ended_at"] = now_iso
            changed.append("actual_ended_at")

        if changed:
            block.field_updated_at = stamps
            block.version += 1
            block.save(update_fields=[*changed, "field_updated_at", "version", "updated_at"])

        if completed_now and block.track.active_offset_minutes != 0:
            track = block.track
            t_stamps = dict(track.field_updated_at or {})
            track.active_offset_minutes = 0
            t_stamps["active_offset_minutes"] = now_iso
            track.field_updated_at = t_stamps
            track.version += 1
            track.save(
                update_fields=["active_offset_minutes", "field_updated_at", "version", "updated_at"]
            )

        return Response(ScheduleBlockSerializer(_single_block_payload(festival, block.id)).data)

    @extend_schema(
        operation_id="deleteScheduleBlock",
        summary="Delete a timed schedule block",
        tags=["Schedule & Live"],
        responses={204: None},
    )
    def delete(self, request: Request, block_id: UUID) -> Response:
        block = get_object_or_404(
            ScheduleBlock.objects.select_related("track__festival"), pk=block_id
        )
        profile = _request_profile(request)
        if not can_manage_festival(profile, block.track.festival_id):
            raise PermissionDenied("You do not have permission to manage this schedule.")
        block.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ScheduleBreakListCreateView(APIView):
    """List or create shared event-wide breaks (e.g. Lunch Break)."""

    def get_permissions(self):
        if self.request.method == "GET":
            return [AllowAny()]
        return [IsAuthenticatedMember()]

    @extend_schema(
        operation_id="listScheduleBreaks",
        summary="List shared schedule breaks for a festival",
        tags=["Schedule & Live"],
        responses={200: ScheduleBreakSerializer(many=True)},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival.objects.filter(is_casual_bucket=False), slug=slug)
        profile = _request_profile(request)
        if not can_view_festival(profile, festival):
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        day_number, err = _parse_day_param(request.query_params.get("day"))
        if err is not None:
            return err
        payload = project_festival_schedule(festival, day_number=day_number)
        return Response(ScheduleBreakSerializer(payload["breaks"], many=True).data)

    @extend_schema(
        operation_id="createScheduleBreak",
        summary="Create a shared event-wide schedule break",
        tags=["Schedule & Live"],
        request=ScheduleBreakWriteSerializer,
        responses={201: ScheduleBreakSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival.objects.filter(is_casual_bucket=False), slug=slug)
        profile = _request_profile(request)
        if not can_manage_festival(profile, festival.id):
            raise PermissionDenied("You do not have permission to manage this schedule.")

        serializer = ScheduleBreakWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        now = timezone.now()
        now_iso = _now_iso()
        state = data.get("state", ScheduleBreak.State.PLANNED)
        actual_started_at = data.get("actual_started_at")
        actual_resumed_at = data.get("actual_resumed_at")
        stamps = {"state": now_iso}
        if state == ScheduleBreak.State.ACTIVE and actual_started_at is None:
            actual_started_at = now
            stamps["actual_started_at"] = now_iso
        elif state == ScheduleBreak.State.RESUMED and actual_resumed_at is None:
            actual_resumed_at = now
            stamps["actual_resumed_at"] = now_iso
        with transaction.atomic():
            brk = ScheduleBreak.objects.create(
                festival=festival,
                day_number=data.get("day_number", 1),
                title=(data.get("title") or "Lunch Break").strip(),
                title_hi=(data["title_hi"].strip() if "title_hi" in data else "भोजन अवकाश"),
                planned_duration_minutes=data.get("planned_duration_minutes", 60),
                state=state,
                actual_started_at=actual_started_at,
                actual_resumed_at=actual_resumed_at,
                display_order=data.get("display_order", 0),
                version=1,
                field_updated_at=stamps,
            )
            if brk.state in (ScheduleBreak.State.ACTIVE, ScheduleBreak.State.RESUMED):
                sync_tracks_for_break_transition(
                    brk, prev_state=None, now_iso=now_iso, actor=profile
                )
        return Response(
            ScheduleBreakSerializer(_single_break_payload(festival, brk.id)).data,
            status=status.HTTP_201_CREATED,
        )


class ScheduleBreakDetailView(APIView):
    """Update or delete a shared event-wide break."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="updateScheduleBreak",
        summary="Update a shared schedule break",
        tags=["Schedule & Live"],
        request=ScheduleBreakWriteSerializer,
        responses={200: ScheduleBreakSerializer},
    )
    def patch(self, request: Request, break_id: UUID) -> Response:
        with transaction.atomic():
            brk = get_object_or_404(
                ScheduleBreak.objects.select_for_update().select_related("festival"), pk=break_id
            )
            profile = _request_profile(request)
            if not can_manage_festival(profile, brk.festival_id):
                raise PermissionDenied("You do not have permission to manage this schedule.")

            serializer = ScheduleBreakWriteSerializer(data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            data = serializer.validated_data
            prev_state = brk.state
            stamps = dict(brk.field_updated_at or {})
            now = timezone.now()
            now_iso = _now_iso()
            changed: list[str] = []
            for field_name in (
                "day_number",
                "title",
                "title_hi",
                "planned_duration_minutes",
                "state",
                "actual_started_at",
                "actual_resumed_at",
                "display_order",
            ):
                if field_name in data:
                    setattr(brk, field_name, data[field_name])
                    stamps[field_name] = now_iso
                    changed.append(field_name)

            if "state" in changed and prev_state != brk.state:
                if (
                    brk.state == ScheduleBreak.State.ACTIVE
                    and "actual_started_at" not in data
                    and brk.actual_started_at is None
                ):
                    brk.actual_started_at = now
                    stamps["actual_started_at"] = now_iso
                    changed.append("actual_started_at")
                elif (
                    brk.state == ScheduleBreak.State.RESUMED
                    and "actual_resumed_at" not in data
                    and brk.actual_resumed_at is None
                ):
                    brk.actual_resumed_at = now
                    stamps["actual_resumed_at"] = now_iso
                    changed.append("actual_resumed_at")

            if changed:
                brk.field_updated_at = stamps
                brk.version += 1
                brk.save(update_fields=[*changed, "field_updated_at", "version", "updated_at"])
                if "state" in changed and brk.state in (
                    ScheduleBreak.State.ACTIVE,
                    ScheduleBreak.State.RESUMED,
                ):
                    sync_tracks_for_break_transition(
                        brk,
                        prev_state=prev_state,
                        now_iso=now_iso,
                        actor=profile,
                    )

        return Response(ScheduleBreakSerializer(_single_break_payload(brk.festival, brk.id)).data)

    @extend_schema(
        operation_id="deleteScheduleBreak",
        summary="Delete a shared schedule break",
        tags=["Schedule & Live"],
        responses={204: None},
    )
    def delete(self, request: Request, break_id: UUID) -> Response:
        brk = get_object_or_404(ScheduleBreak.objects.select_related("festival"), pk=break_id)
        profile = _request_profile(request)
        if not can_manage_festival(profile, brk.festival_id):
            raise PermissionDenied("You do not have permission to manage this schedule.")
        brk.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class FestivalScheduleActionView(APIView):
    """Dynamic live triggers: start_event, start_track, start_break, resume_break, shift_track."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="runFestivalScheduleAction",
        summary="Run a live dynamic schedule action (start, pause/resume lunch, shift track)",
        tags=["Schedule & Live"],
        request=ScheduleActionRequestSerializer,
        responses={200: FestivalScheduleResponseSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival.objects.filter(is_casual_bucket=False), slug=slug)
        profile = _request_profile(request)
        if not can_manage_festival(profile, festival.id):
            raise PermissionDenied("You do not have permission to control this schedule.")

        serializer = ScheduleActionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            payload = apply_schedule_action(
                festival,
                data["action"],
                actor=profile,
                day_number=data.get("day_number", 1),
                track_id=data.get("track_id"),
                break_id=data.get("break_id"),
                delta_minutes=data.get("delta_minutes", 0),
                at=data.get("at"),
            )
        except ScheduleError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        return Response(
            FestivalScheduleResponseSerializer(payload).data,
            status=status.HTTP_200_OK,
        )


# --- Wave 2: Mark Live Operational Switch ----------------------------------------------------


class ModuleLiveStatusView(APIView):
    """Toggle an activity module between UPCOMING, LIVE, and COMPLETED."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="setModuleLiveStatus",
        summary="Mark an activity module Upcoming, LIVE, or Completed",
        tags=["Schedule & Live"],
        request=ModuleLiveStatusRequestSerializer,
        responses={200: ModuleLiveStatusResponseSerializer},
    )
    def post(self, request: Request, module_id: UUID) -> Response:
        module = get_object_or_404(ActivityModule.objects.select_related("festival"), pk=module_id)
        profile = _request_profile(request)
        if not can_manage_festival(profile, module.festival_id):
            raise PermissionDenied("You do not have permission to update this activity.")

        serializer = ModuleLiveStatusRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            result = set_module_live_status(
                module,
                serializer.validated_data["live_status"],
                actor=profile,
                base_version=serializer.validated_data.get("base_version"),
            )
        except LiveGuardError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        return Response(
            ModuleLiveStatusResponseSerializer(result).data,
            status=status.HTTP_200_OK,
        )
