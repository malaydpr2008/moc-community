"""Spec 032: the private invoice page, staff invoices, the ready check and building teams."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.models import MemberProfile
from accounts.permissions import IsAuthenticatedMember
from events.models import EventCategory, Festival, RegistrationImport
from events.permissions import can_enter_people, can_manage_festival, is_global_admin
from events.serializers import EventRegistrationWithWarningsSerializer
from events.serializers_invoice import (
    BuildTeamSerializer,
    CardsMadeSerializer,
    CashSheetSerializer,
    EventPeopleSerializer,
    GiveInvoiceSerializer,
    HideEmptyGroupsSerializer,
    ImportUndoneSerializer,
    InvoiceLinkSerializer,
    InvoicePhotoSentSerializer,
    InvoiceSerializer,
    MarkedPaidSerializer,
    MarkInvoicesPaidSerializer,
    MoneyTotalsSerializer,
    PairDecisionSerializer,
    PastImportSerializer,
    ReadinessSerializer,
    StaffInvoiceListSerializer,
    UndonePaidSerializer,
    UndoPaidSerializer,
)
from events.services import cash_desk, payment_receipts, readiness
from events.services import intake as intake_svc
from events.services import invoices as svc
from events.services import people as people_svc
from events.services.import_undo import recent_imports, undo_import
from events.services.people_list import people_list_xlsx
from events.views_intake import _can_review_intake, _intake_error_response, _request_profile

FORBIDDEN = {"code": "forbidden", "detail": "forbidden"}
NOT_FOUND = {"code": "not_found", "detail": "not_found"}
XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _cash_error(exc: cash_desk.CashDeskError) -> Response:
    return _private({"code": exc.code, "detail": exc.code, **exc.params}, exc.http_status)


def _private(payload: Any, http_status: int = status.HTTP_200_OK) -> Response:
    response = Response(payload, status=http_status)
    response["Cache-Control"] = "private, no-store"
    response["Referrer-Policy"] = "no-referrer"
    response["X-Robots-Tag"] = "noindex"
    return response


class InvoiceByTokenView(APIView):
    """The link itself is the key: it cannot be guessed, and nothing else opens an invoice."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "invoice_view"

    @extend_schema(
        operation_id="getInvoice",
        summary="Open an invoice by its private link",
        tags=["Invoices"],
        responses={200: InvoiceSerializer},
    )
    def get(self, request: Request, token: str) -> Response:
        invoice = svc.find_by_token(token)
        if invoice is None:
            return _private(NOT_FOUND, status.HTTP_404_NOT_FOUND)
        return _private(InvoiceSerializer(svc.build_invoice(invoice)).data)


class InvoicePhotoView(APIView):
    """Spec 033: "I have already paid": the photo goes with everything still due on the invoice."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "payment_receipt_upload"
    parser_classes = [MultiPartParser]

    @extend_schema(
        operation_id="sendInvoicePhoto",
        summary="Send a payment photo for everything still due on an invoice",
        tags=["Invoices"],
        request={
            "multipart/form-data": {
                "type": "object",
                "properties": {
                    "image": {"type": "string", "format": "binary"},
                    "transaction_note": {"type": "string"},
                },
                "required": ["image"],
            }
        },
        responses={201: InvoicePhotoSentSerializer},
    )
    def post(self, request: Request, token: str) -> Response:
        invoice = svc.find_by_token(token)
        if invoice is None:
            return _private(NOT_FOUND, status.HTTP_404_NOT_FOUND)
        image = request.FILES.get("image")
        if image is None:
            return _private(
                {"code": "image_required", "detail": "image_required"},
                status.HTTP_400_BAD_REQUEST,
            )
        festival = invoice.festival
        try:
            if festival.payment_mode == Festival.PaymentMode.CASH_AT_VENUE:
                raise cash_desk.CashDeskError("cash_at_venue", 409)
            shown = svc.build_invoice(invoice)
            if shown["photo_state"] == "WAITING":
                raise cash_desk.CashDeskError("photo_waiting", 409)
            due = cash_desk.due_entries(festival, invoice)
            if not due:
                raise cash_desk.CashDeskError("already_paid", 409)
            receipt, _ = payment_receipts.submit_payment_receipt(
                festival,
                actor=None,
                image_file=image,
                registration_ids=list(due),
                entry_people=due,
                amount_text=str(shown["balance_due"]),
                transaction_note=str(request.data.get("transaction_note") or ""),
                submitter_name=str(shown["name"]),
            )
        except cash_desk.CashDeskError as exc:
            return _cash_error(exc)
        except payment_receipts.PaymentReceiptError as exc:
            return _private({"code": exc.code, "detail": exc.code}, exc.http_status)
        return _private({"reference_code": receipt.reference_code}, status.HTTP_201_CREATED)


class FestivalInvoicesView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="listFestivalInvoices",
        summary="Invoices of an event for staff to print (without the private links)",
        tags=["Invoices"],
        parameters=[
            OpenApiParameter(name="kind", type=str, enum=["PERSON", "TEAM"], required=False),
            OpenApiParameter(name="module_id", type=str, required=False),
            OpenApiParameter(
                name="q", type=str, required=False, description="Name, village, phone or number"
            ),
        ],
        responses={200: StaffInvoiceListSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        if not _can_review_intake(_request_profile(request), festival):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        module_id = None
        raw_module = request.query_params.get("module_id")
        if raw_module:
            module_id = get_object_or_404(festival.modules, pk=raw_module).pk
        kind = "TEAM" if request.query_params.get("kind") == "TEAM" else "PERSON"
        rows = svc.list_invoices(
            festival,
            kind=kind,
            module_id=module_id,
            words=str(request.query_params.get("q") or "")[:80],
        )
        payload = {"event": svc.event_payload(festival), "results": rows}
        return _private(StaffInvoiceListSerializer(payload).data)

    @extend_schema(
        operation_id="giveInvoiceAgain",
        summary="Give a person their private invoice link again (recorded in the history)",
        tags=["Invoices"],
        request=GiveInvoiceSerializer,
        responses={200: InvoiceLinkSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        if profile is None or not _can_review_intake(profile, festival):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        serializer = GiveInvoiceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        member = None
        if d["member_id"] is not None:
            member = get_object_or_404(MemberProfile, pk=d["member_id"], deleted_at__isnull=True)
        invoice = svc.give_again(festival, actor=profile, member=member, number=d["number"].strip())
        if invoice is None:
            return _private(NOT_FOUND, status.HTTP_404_NOT_FOUND)
        return _private({"number": invoice.number, "token": invoice.token})


class InvoicesPaidView(APIView):
    """Organizers, Admins and Member Managers note the money; only organizers take it back."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="markInvoicesPaid",
        summary="Mark everything still due on one or more invoices as paid",
        tags=["Invoices"],
        request=MarkInvoicesPaidSerializer,
        responses={200: MarkedPaidSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        if profile is None or not _can_review_intake(profile, festival):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        serializer = MarkInvoicesPaidSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            done = cash_desk.mark_paid(festival, actor=profile, **serializer.validated_data)
        except cash_desk.CashDeskError as exc:
            return _cash_error(exc)
        return _private(done)


class InvoicePaidUndoView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="undoInvoicePaid",
        summary="Take back a paid mark, with a reason",
        tags=["Invoices"],
        request=UndoPaidSerializer,
        responses={200: UndonePaidSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        if profile is None or not can_manage_festival(profile, festival.id):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        serializer = UndoPaidSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            amount = cash_desk.undo_paid(festival, actor=profile, **serializer.validated_data)
        except cash_desk.CashDeskError as exc:
            return _cash_error(exc)
        return _private({"amount": amount})


class MoneyTotalsView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getMoneyTotals",
        summary="Fees expected, paid and due, for the event, each game and each day",
        tags=["Invoices"],
        responses={200: MoneyTotalsSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        if not _can_review_intake(_request_profile(request), festival):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        return _private(MoneyTotalsSerializer(cash_desk.money_totals(festival)).data)


class CashSheetView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getCashSheet",
        summary="Everyone who still has to pay, for the printed sheet at the cash counter",
        tags=["Invoices"],
        parameters=[OpenApiParameter("module_id", OpenApiTypes.UUID, many=True)],
        responses={200: CashSheetSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        if not _can_review_intake(_request_profile(request), festival):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        try:
            module_ids = {UUID(v) for v in request.query_params.getlist("module_id") if v}
        except ValueError:
            return Response(
                {"code": "invalid_module_id", "detail": "invalid_module_id"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return _private(CashSheetSerializer(cash_desk.cash_sheet(festival, module_ids)).data)


class MyInvoiceView(APIView):
    """A signed-in member opens their own invoice from My Entries."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getMyInvoice",
        summary="My invoice link for an event",
        tags=["Invoices"],
        responses={200: InvoiceLinkSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        if profile is None or not svc.is_entered(festival, profile):
            return _private(NOT_FOUND, status.HTTP_404_NOT_FOUND)
        invoice = svc.invoice_for_member(festival, profile)
        return _private({"number": invoice.number, "token": invoice.token})


class FestivalReadinessView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getFestivalReadiness",
        summary="What is missing before registration can open",
        tags=["Events Operations"],
        responses={200: ReadinessSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        if not can_manage_festival(_request_profile(request), festival.id):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        return Response(ReadinessSerializer(readiness.check(festival)).data)


class HideEmptyGroupsView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="hideEmptyGroups",
        summary="Take groups that nobody joined off the sign-up form",
        tags=["Events Operations"],
        request=None,
        responses={200: HideEmptyGroupsSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        if profile is None or not can_manage_festival(profile, festival.id):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        return Response(readiness.hide_empty_groups(festival, actor=profile))


class CategoryBuildTeamView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="buildCategoryTeam",
        summary="Make a team from players looking for one, or add them to a team",
        tags=["Events"],
        request=BuildTeamSerializer,
        responses={201: EventRegistrationWithWarningsSerializer},
    )
    def post(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"), pk=category_id
        )
        profile = _request_profile(request)
        if profile is None or not can_enter_people(profile, category.module):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        serializer = BuildTeamSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            entry = intake_svc.build_team(category, actor=profile, **serializer.validated_data)
        except intake_svc.IntakeError as exc:
            return _intake_error_response(exc)
        data = EventRegistrationWithWarningsSerializer(entry, context={"request": request}).data
        return Response({**data, "warnings": []}, status=status.HTTP_201_CREATED)


class FestivalPeopleView(APIView):
    """Spec 033: everyone entered, once each, and the people who may be one person."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="listFestivalPeople",
        summary="Every person in an event with their games, limit and fee (staff only)",
        tags=["Event people"],
        responses={200: EventPeopleSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        if not _can_review_intake(_request_profile(request), festival):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        return _private(EventPeopleSerializer(people_svc.people_of(festival)).data)

    @extend_schema(
        operation_id="decideFestivalPair",
        summary="Say that two cards are one person (joins them) or two people",
        tags=["Event people"],
        request=PairDecisionSerializer,
        responses={200: EventPeopleSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        if profile is None or not can_manage_festival(profile, festival.id):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        serializer = PairDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        try:
            if d["decision"] == "SAME":
                people_svc.join_people(
                    festival,
                    actor=profile,
                    a=d["a"],
                    b=d["b"],
                    actor_is_admin=is_global_admin(profile),
                )
            else:
                people_svc.say_different(festival, actor=profile, a=d["a"], b=d["b"])
        except people_svc.PeopleError as exc:
            return _private({"code": exc.code, "detail": exc.code, **exc.params}, exc.http_status)
        return _private(EventPeopleSerializer(people_svc.people_of(festival)).data)


class FestivalPeopleCardsView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="makeFestivalPeopleCards",
        summary="Give a card to every partner or player known only by a typed name",
        tags=["Event people"],
        request=None,
        responses={200: CardsMadeSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        if profile is None or not can_manage_festival(profile, festival.id):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        return _private({"made": people_svc.give_cards(festival, actor=profile)})


class FestivalPeopleListFileView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="downloadFestivalPeopleList",
        summary="One row per person with games, limit and fee, as an Excel sheet (staff only)",
        tags=["Event people"],
        responses={(200, XLSX_CONTENT_TYPE): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, slug: str) -> HttpResponse:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        if not _can_review_intake(_request_profile(request), festival):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        response = HttpResponse(people_list_xlsx(festival), content_type=XLSX_CONTENT_TYPE)
        response["Content-Disposition"] = f'attachment; filename="{festival.slug}-people.xlsx"'
        response["Cache-Control"] = "private, no-store"
        return response


class FestivalPastImportsView(APIView):
    """Spec 033 FR-024: the last sheets uploaded, so a wrong one can be taken back."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="listRegistrationImports",
        summary="The last uploaded registration sheets of an event (organizers only)",
        tags=["Events Operations"],
        responses={200: PastImportSerializer(many=True)},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        if profile is None or not can_manage_festival(profile, festival.id):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        return _private(PastImportSerializer(recent_imports(festival), many=True).data)


class FestivalUndoImportView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="undoRegistrationImport",
        summary="Take back what an uploaded sheet added, except what is already in use",
        tags=["Events Operations"],
        request=None,
        responses={200: ImportUndoneSerializer},
    )
    def post(self, request: Request, slug: str, import_id: UUID) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        if profile is None or not can_manage_festival(profile, festival.id):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        try:
            result = undo_import(festival, import_id, actor=profile)
        except RegistrationImport.DoesNotExist:
            return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        return _private(ImportUndoneSerializer(result).data)
