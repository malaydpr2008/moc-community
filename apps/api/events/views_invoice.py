"""Spec 032: invoices of a person and for staff, the ready check and building teams."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.models import GuardianLink, MemberProfile
from accounts.permissions import IsAuthenticatedMember
from events.models import EventCategory, Festival, RegistrationImport
from events.permissions import (
    can_enter_people,
    can_manage_festival,
    can_view_festival,
    is_global_admin,
)
from events.serializers import EventRegistrationWithWarningsSerializer
from events.serializers_invoice import (
    BuildTeamSerializer,
    CardsMadeSerializer,
    CashSheetSerializer,
    EventPeopleSerializer,
    GiveWaiverSerializer,
    HideEmptyGroupsSerializer,
    ImportUndoneSerializer,
    InvoiceSerializer,
    MyInvoicesSerializer,
    PairDecisionSerializer,
    PastImportSerializer,
    ReadinessSerializer,
    StaffInvoiceListSerializer,
)
from events.services import cash_sheet as cash_svc
from events.services import identity_claims as claim_svc
from events.services import intake as intake_svc
from events.services import invoices as svc
from events.services import people as people_svc
from events.services import readiness
from events.services.import_undo import recent_imports, undo_import
from events.services.people_list import people_list_xlsx
from events.views_intake import _can_review_intake, _intake_error_response, _request_profile

FORBIDDEN = {"code": "forbidden", "detail": "forbidden"}
NOT_FOUND = {"code": "not_found", "detail": "not_found"}
XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _private(payload: Any, http_status: int = status.HTTP_200_OK) -> Response:
    response = Response(payload, status=http_status)
    response["Cache-Control"] = "private, no-store"
    response["Referrer-Policy"] = "no-referrer"
    response["X-Robots-Tag"] = "noindex"
    return response


class FestivalInvoicesView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="listFestivalInvoices",
        summary="Invoices of an event for staff to print",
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


class CashSheetView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getCashSheet",
        summary="Everyone who has a fee, for the printed sheet at the cash counter",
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
        return _private(CashSheetSerializer(cash_svc.cash_sheet(festival, module_ids)).data)


class MyInvoicesView(APIView):
    """The profile page: my events and my children's with the amount, and cards that fit us."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="listMyInvoices",
        summary="My invoices and those of my linked children, and cards that fit me",
        tags=["Invoices"],
        responses={200: MyInvoicesSerializer},
    )
    def get(self, request: Request) -> Response:
        profile = _request_profile(request)
        assert profile is not None
        payload = {"people": svc.my_invoices(profile), "cards": claim_svc.cards_that_fit(profile)}
        return _private(MyInvoicesSerializer(payload).data)


class PublicInvoiceView(APIView):
    """ADR 0007: anyone may open and print it. It holds what the public list shows, and amounts."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "public_invoice"

    @extend_schema(
        operation_id="getPublicInvoice",
        summary="The invoice of a person or team on the public list of an event",
        tags=["Invoices"],
        parameters=[
            OpenApiParameter("person", str, description="Person number, such as P-0427"),
            OpenApiParameter("registration_id", OpenApiTypes.UUID, description="A team's entry"),
        ],
        responses={200: InvoiceSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = Festival.objects.filter(slug=slug, is_casual_bucket=False).first()
        payload = None
        if festival is not None and can_view_festival(_request_profile(request), festival):
            raw = request.query_params.get("registration_id")
            try:
                payload = svc.public_invoice(
                    festival,
                    person=str(request.query_params.get("person") or "")[:20],
                    registration_id=UUID(raw) if raw else None,
                )
            except ValueError:
                payload = None
        if payload is None:
            return _private(NOT_FOUND, status.HTTP_404_NOT_FOUND)
        return _private(InvoiceSerializer(payload).data)


class MyInvoiceView(APIView):
    """Only the person and a parent linked to them; anyone else is told that it does not exist."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getMyInvoice",
        summary="My invoice for an event, my child's, or the one of a team we lead",
        tags=["Invoices"],
        parameters=[
            OpenApiParameter("member_id", OpenApiTypes.UUID, description="A linked child"),
            OpenApiParameter("registration_id", OpenApiTypes.UUID, description="A team's entry"),
        ],
        responses={200: InvoiceSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        try:
            ids = {
                name: UUID(raw) if (raw := request.query_params.get(name)) else None
                for name in ("member_id", "registration_id")
            }
        except ValueError:
            return _private(NOT_FOUND, status.HTTP_404_NOT_FOUND)
        payload = svc.my_invoice(festival, profile, **ids) if profile is not None else None
        if payload is None:
            return _private(NOT_FOUND, status.HTTP_404_NOT_FOUND)
        return _private(InvoiceSerializer(payload).data)


class MyChildView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="unlinkMyChild",
        summary="Remove a child from my profile; the child's entries stay",
        tags=["Invoices"],
        responses={204: None},
    )
    def delete(self, request: Request, link_id: UUID) -> Response:
        profile = _request_profile(request)
        assert profile is not None
        link = get_object_or_404(
            GuardianLink.objects.select_related("child", "guardian"), pk=link_id, guardian=profile
        )
        claim_svc.remove_link(link, actor=profile)
        return Response(status=status.HTTP_204_NO_CONTENT)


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


def _people(festival: Festival, viewer: MemberProfile | None) -> Any:
    can_free = viewer is not None and can_manage_festival(viewer, festival.id)
    return EventPeopleSerializer(people_svc.people_of(festival) | {"can_free": can_free}).data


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
        profile = _request_profile(request)
        if not _can_review_intake(profile, festival):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        return _private(_people(festival, profile))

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
        return _private(_people(festival, profile))


class FestivalFeeWaiversView(APIView):
    """Spec 035: free someone honored for studies or achievements from every fee of the event."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="giveFeeWaiver",
        summary="Free a person from all fees of an event (organizers only)",
        tags=["Event people"],
        request=GiveWaiverSerializer,
        responses={200: EventPeopleSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        if profile is None or not can_manage_festival(profile, festival.id):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        serializer = GiveWaiverSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        try:
            people_svc.free_from_fees(
                festival, d["member_id"], actor=profile, reason=d["reason"], note=d["note"]
            )
        except people_svc.PeopleError as exc:
            return _private({"code": exc.code, "detail": exc.code}, exc.http_status)
        return _private(_people(festival, profile))


class FestivalFeeWaiverView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="takeBackFeeWaiver",
        summary="Take back a waiver that staff gave (organizers only)",
        tags=["Event people"],
        responses={200: EventPeopleSerializer},
    )
    def delete(self, request: Request, slug: str, member_id: UUID) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        if profile is None or not can_manage_festival(profile, festival.id):
            return Response(FORBIDDEN, status=status.HTTP_403_FORBIDDEN)
        try:
            people_svc.charge_again(festival, member_id, actor=profile)
        except people_svc.PeopleError as exc:
            return _private({"code": exc.code, "detail": exc.code}, exc.http_status)
        return _private(_people(festival, profile))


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
