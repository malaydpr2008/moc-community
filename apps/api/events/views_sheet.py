"""Spec 026: REST views for Participant Sheet, Edit Suggestions & Member Feedback."""

from __future__ import annotations

import json
from typing import Any

from django.http import FileResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.permissions import IsAuthenticatedMember
from events.models import (
    EventFeedbackNote,
    Festival,
    IdentityClaimRequest,
    PaymentReceipt,
    RegistrationEditSuggestion,
    TalentNomination,
)
from events.permissions import can_manage_festival, can_view_festival, is_global_admin
from events.serializers_sheet import (
    AdminDirectEditResponseSerializer,
    AdminDirectEditSerializer,
    EditSuggestionApproveSerializer,
    EditSuggestionListResponseSerializer,
    EditSuggestionRejectSerializer,
    EventFeedbackCreateSerializer,
    EventFeedbackListResponseSerializer,
    EventFeedbackModerateSerializer,
    EventFeedbackNoteSerializer,
    EventFeedbackReplySerializer,
    EventFeedbackUpdateSerializer,
    FeeVerificationRegisterResponseSerializer,
    IdentityClaimCreateSerializer,
    IdentityClaimDecisionSerializer,
    IdentityClaimListResponseSerializer,
    IdentityClaimReceiptSerializer,
    IdentityClaimStaffSerializer,
    MySheetStatusResponseSerializer,
    OfficialPaymentReceiptSerializer,
    ParticipantSheetResponseSerializer,
    PaymentReceiptApproveSerializer,
    PaymentReceiptDecisionSerializer,
    PaymentReceiptListResponseSerializer,
    PaymentReceiptReceiptSerializer,
    PaymentReceiptStaffSerializer,
    PaymentReceiptVoidSerializer,
    PaymentReconciliationResponseSerializer,
    RegistrationEditSuggestionCreateSerializer,
    RegistrationEditSuggestionReceiptSerializer,
    RegistrationEditSuggestionStaffSerializer,
    TalentNominationListResponseSerializer,
    TalentNominationOptionsSerializer,
    TalentNominationPublishResponseSerializer,
    TalentNominationReceiptSerializer,
    TalentNominationReviewSerializer,
    TalentNominationStaffItemSerializer,
    TalentNominationSubmitSerializer,
)
from events.services import feedback as feedback_svc
from events.services import identity_claims as claim_svc
from events.services import nominations as nom_svc
from events.services import participant_sheet as sheet_svc
from events.services import payment_receipts as receipt_svc
from events.views_intake import _can_review_intake, _request_profile


def _parse_id_list(data: Any, key: str) -> list[str]:
    """Accept repeated multipart fields (`registration_ids=...`) or JSON array strings."""
    if hasattr(data, "getlist"):
        raw_values = data.getlist(key)
    else:
        val = data.get(key)
        if val is None:
            raw_values = []
        elif isinstance(val, list):
            raw_values = val
        else:
            raw_values = [val]
    out: list[str] = []
    for item in raw_values:
        if isinstance(item, str):
            text = item.strip()
            if not text:
                continue
            if text.startswith("["):
                try:
                    parsed = json.loads(text)
                except ValueError:
                    out.append(text)
                    continue
                if isinstance(parsed, list):
                    out.extend(str(x).strip() for x in parsed if str(x).strip())
                    continue
            out.append(text)
        elif item is not None:
            out.append(str(item).strip())
    return out


def _claim_error_response(exc: claim_svc.IdentityClaimError) -> Response:
    return Response(exc.to_payload(), status=exc.http_status)


def _receipt_error_response(exc: receipt_svc.PaymentReceiptError) -> Response:
    return Response(exc.to_payload(), status=exc.http_status)


def _nomination_error_response(exc: nom_svc.NominationError) -> Response:
    return Response(exc.to_payload(), status=exc.http_status)


def _sheet_error_response(exc: sheet_svc.ParticipantSheetError) -> Response:
    return Response(
        {"code": exc.code, "detail": exc.code, **exc.params},
        status=exc.http_status,
    )


def _feedback_error_response(exc: feedback_svc.FeedbackError) -> Response:
    return Response(
        {"code": exc.code, "detail": exc.code, **exc.params},
        status=exc.http_status,
    )


def _get_visible_festival(request: Request, slug: str) -> Festival | None:
    festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
    if not can_view_festival(_request_profile(request), festival):
        return None
    return festival


class FestivalParticipantSheetView(APIView):
    """Privacy-enforced Participant Sheet for an event (9 public fields vs 17 staff fields)."""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getFestivalParticipantSheet",
        summary="Interactive Participant Sheet for a festival (public-safe or staff view)",
        tags=["Participant Sheet"],
        parameters=[
            OpenApiParameter(name="module", type=str, required=False),
            OpenApiParameter(name="category", type=str, required=False),
            OpenApiParameter(name="village", type=str, required=False),
            OpenApiParameter(name="q", type=str, required=False),
            OpenApiParameter(name="include_withdrawn", type=str, required=False),
        ],
        responses={200: ParticipantSheetResponseSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = _get_visible_festival(request, slug)
        if festival is None:
            return Response({"detail": "not_found"}, status=status.HTTP_404_NOT_FOUND)
        include_withdrawn = str(
            request.query_params.get("include_withdrawn") or ""
        ).strip().lower() in {"1", "true", "yes"}
        payload = sheet_svc.build_festival_participant_sheet(
            festival,
            _request_profile(request),
            module_filter=request.query_params.get("module"),
            category_id=request.query_params.get("category"),
            village=request.query_params.get("village"),
            q=request.query_params.get("q"),
            include_withdrawn=include_withdrawn,
        )
        serializer = ParticipantSheetResponseSerializer(
            payload,
            context={"is_staff_view": payload["is_staff_view"]},
        )
        return Response(serializer.data)


class FestivalEditSuggestionListCreateView(APIView):
    """AllowAny POST (rate-limited) to suggest row edits; staff-only GET review list."""

    throttle_scope = "edit_suggestions"

    def get_permissions(self):
        if self.request.method == "POST":
            return [AllowAny()]
        return [IsAuthenticatedMember()]

    def get_throttles(self):
        if self.request.method == "POST":
            return [ScopedRateThrottle()]
        return []

    @extend_schema(
        operation_id="listFestivalEditSuggestions",
        summary="List Participant Sheet edit suggestions for staff review",
        tags=["Participant Sheet"],
        parameters=[
            OpenApiParameter(name="status", type=str, required=False),
        ],
        responses={200: EditSuggestionListResponseSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        if not _can_review_intake(_request_profile(request), festival):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        status_param = (request.query_params.get("status") or "PENDING").strip().upper()
        if status_param not in {"PENDING", "APPROVED", "REJECTED", "ALL"}:
            return Response(
                {"code": "invalid_status", "detail": "invalid_status"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        payload = sheet_svc.list_festival_edit_suggestions(festival, status_filter=status_param)
        return Response(EditSuggestionListResponseSerializer(payload).data)

    @extend_schema(
        operation_id="submitRegistrationEditSuggestion",
        summary="Submit a row edit suggestion for organizer review (no login required)",
        tags=["Participant Sheet"],
        request=RegistrationEditSuggestionCreateSerializer,
        responses={201: RegistrationEditSuggestionReceiptSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = _get_visible_festival(request, slug)
        if festival is None:
            return Response({"detail": "not_found"}, status=status.HTTP_404_NOT_FOUND)
        serializer = RegistrationEditSuggestionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        try:
            suggestion = sheet_svc.submit_edit_suggestion(
                festival,
                actor=_request_profile(request),
                registration_id=d["registration_id"],
                target_member_id=d.get("target_member_id"),
                proposed_changes=d.get("proposed_changes", {}),
                reason_note=d.get("reason_note", ""),
                submitter_name=d.get("submitter_name", ""),
                submitter_phone=d.get("submitter_phone", ""),
            )
        except sheet_svc.ParticipantSheetError as exc:
            return _sheet_error_response(exc)
        receipt = {
            "id": suggestion.id,
            "reference_code": suggestion.reference_code,
            "status": suggestion.status,
            "registration_id": suggestion.registration_id,
            "created_at": suggestion.created_at,
        }
        return Response(
            RegistrationEditSuggestionReceiptSerializer(receipt).data,
            status=status.HTTP_201_CREATED,
        )


class EditSuggestionApproveView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="approveRegistrationEditSuggestion",
        summary="Approve a pending edit suggestion and update the official participant list",
        tags=["Participant Sheet"],
        request=EditSuggestionApproveSerializer,
        responses={200: RegistrationEditSuggestionStaffSerializer},
    )
    def post(self, request: Request, suggestion_id: str) -> Response:
        suggestion = get_object_or_404(
            RegistrationEditSuggestion.objects.select_related("festival"),
            pk=suggestion_id,
        )
        profile = _request_profile(request)
        if not _can_review_intake(profile, suggestion.festival):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        assert profile is not None
        serializer = EditSuggestionApproveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        override_cap = bool(d.get("override_cap", False))
        if override_cap and not can_manage_festival(profile, suggestion.festival_id):
            return Response(
                {
                    "code": "override_cap_forbidden",
                    "detail": "override_cap_forbidden",
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            updated = sheet_svc.approve_edit_suggestion(
                suggestion.id,
                actor=profile,
                review_note=d.get("review_note", ""),
                override_cap=override_cap,
            )
        except sheet_svc.ParticipantSheetError as exc:
            return _sheet_error_response(exc)
        return Response(RegistrationEditSuggestionStaffSerializer(updated).data)


class EditSuggestionRejectView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="rejectRegistrationEditSuggestion",
        summary="Reject a pending edit suggestion without modifying the official list",
        tags=["Participant Sheet"],
        request=EditSuggestionRejectSerializer,
        responses={200: RegistrationEditSuggestionStaffSerializer},
    )
    def post(self, request: Request, suggestion_id: str) -> Response:
        suggestion = get_object_or_404(
            RegistrationEditSuggestion.objects.select_related("festival"),
            pk=suggestion_id,
        )
        profile = _request_profile(request)
        if not _can_review_intake(profile, suggestion.festival):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        assert profile is not None
        serializer = EditSuggestionRejectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = sheet_svc.reject_edit_suggestion(
                suggestion.id,
                actor=profile,
                review_note=serializer.validated_data.get("review_note", ""),
            )
        except sheet_svc.ParticipantSheetError as exc:
            return _sheet_error_response(exc)
        return Response(RegistrationEditSuggestionStaffSerializer(updated).data)


class FestivalFeedbackListCreateView(APIView):
    """Publicly readable community feedback board; signed-in members only for POST."""

    throttle_scope = "feedback_post"

    def get_permissions(self):
        if self.request.method == "GET":
            return [AllowAny()]
        return [IsAuthenticatedMember()]

    def get_throttles(self):
        if self.request.method == "POST":
            return [ScopedRateThrottle()]
        return []

    @extend_schema(
        operation_id="listFestivalFeedbackNotes",
        summary="List visible community feedback notes for a festival or activity",
        tags=["Feedback"],
        parameters=[
            OpenApiParameter(name="module", type=str, required=False),
            OpenApiParameter(name="topic", type=str, required=False),
            OpenApiParameter(name="include_hidden", type=str, required=False),
        ],
        responses={200: EventFeedbackListResponseSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = _get_visible_festival(request, slug)
        if festival is None:
            return Response({"detail": "not_found"}, status=status.HTTP_404_NOT_FOUND)
        include_hidden = str(request.query_params.get("include_hidden") or "").strip().lower() in {
            "1",
            "true",
            "yes",
        }
        try:
            payload = feedback_svc.list_festival_feedback(
                festival,
                _request_profile(request),
                module_filter=request.query_params.get("module"),
                topic=request.query_params.get("topic"),
                include_hidden=include_hidden,
            )
        except feedback_svc.FeedbackError as exc:
            return _feedback_error_response(exc)
        serializer = EventFeedbackListResponseSerializer(
            payload,
            context={"can_moderate": payload["can_moderate"]},
        )
        return Response(serializer.data)

    @extend_schema(
        operation_id="createFestivalFeedbackNote",
        summary="Post a member feedback note, critique, question, or appreciation",
        tags=["Feedback"],
        request=EventFeedbackCreateSerializer,
        responses={201: EventFeedbackNoteSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = _get_visible_festival(request, slug)
        if festival is None:
            return Response({"detail": "not_found"}, status=status.HTTP_404_NOT_FOUND)
        serializer = EventFeedbackCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        profile = _request_profile(request)
        try:
            payload = feedback_svc.create_feedback_note(
                festival,
                profile,
                module_id=d.get("module_id"),
                topic=d.get("topic", EventFeedbackNote.Topic.IMPROVEMENT),
                body=d["body"],
            )
        except feedback_svc.FeedbackError as exc:
            return _feedback_error_response(exc)
        can_moderate = can_manage_festival(profile, festival.id)
        return Response(
            EventFeedbackNoteSerializer(payload, context={"can_moderate": can_moderate}).data,
            status=status.HTTP_201_CREATED,
        )


class FeedbackDetailView(APIView):
    """Author-only edit/delete endpoint for community feedback notes."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="updateFestivalFeedbackNote",
        summary="Edit your own community feedback note",
        tags=["Feedback"],
        request=EventFeedbackUpdateSerializer,
        responses={200: EventFeedbackNoteSerializer},
    )
    def patch(self, request: Request, note_id: str) -> Response:
        note = get_object_or_404(
            EventFeedbackNote.objects.select_related("festival", "module", "author", "replied_by"),
            pk=note_id,
        )
        profile = _request_profile(request)
        serializer = EventFeedbackUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        try:
            payload = feedback_svc.update_feedback_note(
                note,
                profile,
                body=d["body"] if "body" in d else None,
                topic=d["topic"] if "topic" in d else None,
            )
        except feedback_svc.FeedbackError as exc:
            return _feedback_error_response(exc)
        can_moderate = can_manage_festival(profile, note.festival_id)
        return Response(
            EventFeedbackNoteSerializer(payload, context={"can_moderate": can_moderate}).data
        )

    @extend_schema(
        operation_id="deleteFestivalFeedbackNote",
        summary="Delete your own community feedback note",
        tags=["Feedback"],
        responses={204: None},
    )
    def delete(self, request: Request, note_id: str) -> Response:
        note = get_object_or_404(EventFeedbackNote, pk=note_id)
        try:
            feedback_svc.delete_feedback_note(note, _request_profile(request))
        except feedback_svc.FeedbackError as exc:
            return _feedback_error_response(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class FeedbackReplyView(APIView):
    """Organizer/Admin official reply endpoint."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="replyFestivalFeedbackNote",
        summary="Post or clear an official Organizer reply on a feedback note",
        tags=["Feedback"],
        request=EventFeedbackReplySerializer,
        responses={200: EventFeedbackNoteSerializer},
    )
    def post(self, request: Request, note_id: str) -> Response:
        note = get_object_or_404(
            EventFeedbackNote.objects.select_related("festival", "module", "author", "replied_by"),
            pk=note_id,
        )
        serializer = EventFeedbackReplySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            payload = feedback_svc.reply_feedback_note(
                note,
                _request_profile(request),
                organizer_reply=serializer.validated_data.get("organizer_reply", ""),
            )
        except feedback_svc.FeedbackError as exc:
            return _feedback_error_response(exc)
        return Response(EventFeedbackNoteSerializer(payload, context={"can_moderate": True}).data)


class FeedbackModerateView(APIView):
    """Organizer/Admin hide/restore moderation endpoint."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="moderateFestivalFeedbackNote",
        summary="Hide or restore a community feedback note (Organizer/Admin only)",
        tags=["Feedback"],
        request=EventFeedbackModerateSerializer,
        responses={200: EventFeedbackNoteSerializer},
    )
    def post(self, request: Request, note_id: str) -> Response:
        note = get_object_or_404(
            EventFeedbackNote.objects.select_related("festival", "module", "author", "replied_by"),
            pk=note_id,
        )
        serializer = EventFeedbackModerateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        try:
            payload = feedback_svc.moderate_feedback_note(
                note,
                _request_profile(request),
                new_status=d["status"],
                reason=d.get("reason", ""),
            )
        except feedback_svc.FeedbackError as exc:
            return _feedback_error_response(exc)
        return Response(EventFeedbackNoteSerializer(payload, context={"can_moderate": True}).data)


# Spec 027: My Entries & Status Strip, Identity Claims, Payment Receipts & Admin Direct Edit


class FestivalMySheetStatusView(APIView):
    """Signed-in member's personal entries, claims, edit suggestions, and payment status."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getFestivalMySheetStatus",
        summary="Signed-in member's personal status strip on a festival Participant Sheet",
        tags=["Participant Sheet"],
        responses={200: MySheetStatusResponseSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = _get_visible_festival(request, slug)
        if festival is None:
            return Response({"detail": "not_found"}, status=status.HTTP_404_NOT_FOUND)
        profile = _request_profile(request)
        assert profile is not None
        payload = claim_svc.build_my_sheet_status(festival, profile)
        return Response(MySheetStatusResponseSerializer(payload).data)


class FestivalIdentityClaimListCreateView(APIView):
    """Authenticated POST ('It's Me', throttled) and staff-only GET review inbox."""

    permission_classes = [IsAuthenticatedMember]
    throttle_scope = "identity_claims"

    def get_throttles(self):
        if self.request.method == "POST":
            return [ScopedRateThrottle()]
        return []

    @extend_schema(
        operation_id="listFestivalIdentityClaims",
        summary="List 'It's Me' player identity claims for staff review",
        tags=["Participant Sheet"],
        parameters=[OpenApiParameter(name="status", type=str, required=False)],
        responses={200: IdentityClaimListResponseSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        if not _can_review_intake(_request_profile(request), festival):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        status_param = (request.query_params.get("status") or "PENDING").strip().upper()
        if status_param not in {"PENDING", "APPROVED", "REJECTED", "ALL"}:
            return Response(
                {"code": "invalid_status", "detail": "invalid_status"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        payload = claim_svc.list_festival_identity_claims(festival, status_filter=status_param)
        return Response(IdentityClaimListResponseSerializer(payload).data)

    @extend_schema(
        operation_id="submitIdentityClaim",
        summary="Submit an 'It's Me' claim linking your account to an unclaimed guest player",
        tags=["Participant Sheet"],
        request=IdentityClaimCreateSerializer,
        responses={201: IdentityClaimReceiptSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = _get_visible_festival(request, slug)
        if festival is None:
            return Response({"detail": "not_found"}, status=status.HTTP_404_NOT_FOUND)
        profile = _request_profile(request)
        assert profile is not None
        serializer = IdentityClaimCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        try:
            claim = claim_svc.submit_identity_claim(
                festival,
                actor=profile,
                target_member_id=d["target_member_id"],
                verification_note=d.get("verification_note", ""),
            )
        except claim_svc.IdentityClaimError as exc:
            return _claim_error_response(exc)
        receipt = {
            "id": claim.id,
            "reference_code": claim.reference_code,
            "status": claim.status,
            "target_member_id": claim.target_guest_id,
            "created_at": claim.created_at,
        }
        return Response(
            IdentityClaimReceiptSerializer(receipt).data,
            status=status.HTTP_201_CREATED,
        )


class IdentityClaimApproveView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="approveIdentityClaim",
        summary="Approve an 'It's Me' identity claim and merge guest into member account",
        tags=["Participant Sheet"],
        request=IdentityClaimDecisionSerializer,
        responses={200: IdentityClaimStaffSerializer},
    )
    def post(self, request: Request, claim_id: str) -> Response:
        claim = get_object_or_404(
            IdentityClaimRequest.objects.select_related("festival"), pk=claim_id
        )
        profile = _request_profile(request)
        if not _can_review_intake(profile, claim.festival):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        assert profile is not None
        serializer = IdentityClaimDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = claim_svc.approve_identity_claim(
                claim.id,
                actor=profile,
                review_note=serializer.validated_data.get("review_note", ""),
            )
        except claim_svc.IdentityClaimError as exc:
            return _claim_error_response(exc)
        return Response(IdentityClaimStaffSerializer(updated).data)


class IdentityClaimRejectView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="rejectIdentityClaim",
        summary="Reject a pending 'It's Me' identity claim",
        tags=["Participant Sheet"],
        request=IdentityClaimDecisionSerializer,
        responses={200: IdentityClaimStaffSerializer},
    )
    def post(self, request: Request, claim_id: str) -> Response:
        claim = get_object_or_404(
            IdentityClaimRequest.objects.select_related("festival"), pk=claim_id
        )
        profile = _request_profile(request)
        if not _can_review_intake(profile, claim.festival):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        assert profile is not None
        serializer = IdentityClaimDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = claim_svc.reject_identity_claim(
                claim.id,
                actor=profile,
                review_note=serializer.validated_data.get("review_note", ""),
            )
        except claim_svc.IdentityClaimError as exc:
            return _claim_error_response(exc)
        return Response(IdentityClaimStaffSerializer(updated).data)


class FestivalPaymentReceiptListCreateView(APIView):
    """AllowAny multipart upload (throttled, EXIF-stripped); staff-only GET review inbox."""

    parser_classes = [MultiPartParser, FormParser]
    throttle_scope = "payment_receipt_upload"

    def get_permissions(self):
        if self.request.method == "POST":
            return [AllowAny()]
        return [IsAuthenticatedMember()]

    def get_throttles(self):
        if self.request.method == "POST":
            return [ScopedRateThrottle()]
        return []

    @extend_schema(
        operation_id="listFestivalPaymentReceipts",
        summary="List private offline payment receipts for staff verification",
        tags=["Participant Sheet"],
        parameters=[
            OpenApiParameter(name="status", type=str, required=False),
            OpenApiParameter(name="village", type=str, required=False),
        ],
        responses={200: PaymentReceiptListResponseSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        if not _can_review_intake(_request_profile(request), festival):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        status_param = (request.query_params.get("status") or "PENDING").strip().upper()
        if status_param not in receipt_svc.VALID_RECEIPT_FILTERS:
            return Response(
                {"code": "invalid_status", "detail": "invalid_status"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        payload = receipt_svc.list_festival_payment_receipts(
            festival,
            status_filter=status_param,
            village=request.query_params.get("village"),
        )
        response = Response(PaymentReceiptListResponseSerializer(payload).data)
        response["Cache-Control"] = "private, no-store"
        return response

    @extend_schema(
        operation_id="submitPaymentReceipt",
        summary="Upload a private payment receipt screenshot covering 1..20 event entries",
        tags=["Participant Sheet"],
        request={
            "multipart/form-data": {
                "type": "object",
                "properties": {
                    "image": {"type": "string", "format": "binary"},
                    "registration_ids": {"type": "string"},
                    "member_ids": {"type": "string"},
                    "entry_people": {"type": "string"},
                    "amount_text": {"type": "string"},
                    "transaction_note": {"type": "string"},
                    "submitter_name": {"type": "string"},
                    "submitter_phone": {"type": "string"},
                },
                "required": ["image", "registration_ids"],
            }
        },
        responses={201: PaymentReceiptReceiptSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = _get_visible_festival(request, slug)
        if festival is None:
            return Response({"detail": "not_found"}, status=status.HTTP_404_NOT_FOUND)
        image_file = request.FILES.get("image")
        if image_file is None:
            return Response(
                {"code": "image_required", "detail": "image_required"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        reg_ids = _parse_id_list(request.data, "registration_ids")
        member_ids = _parse_id_list(request.data, "member_ids") or None
        try:
            entry_people = json.loads(str(request.data.get("entry_people") or "{}"))
        except ValueError:
            entry_people = "invalid"
        try:
            receipt, covered_count = receipt_svc.submit_payment_receipt(
                festival,
                actor=_request_profile(request),
                image_file=image_file,
                registration_ids=reg_ids,
                member_ids=member_ids,
                entry_people=entry_people,
                amount_text=str(request.data.get("amount_text") or ""),
                transaction_note=str(request.data.get("transaction_note") or ""),
                submitter_name=str(request.data.get("submitter_name") or ""),
                submitter_phone=str(request.data.get("submitter_phone") or ""),
            )
        except receipt_svc.PaymentReceiptError as exc:
            return _receipt_error_response(exc)
        payload = {
            "id": receipt.id,
            "reference_code": receipt.reference_code,
            "status": receipt.status,
            "covered_count": covered_count,
            "created_at": receipt.created_at,
        }
        return Response(
            PaymentReceiptReceiptSerializer(payload).data,
            status=status.HTTP_201_CREATED,
        )


class PaymentReceiptImageView(APIView):
    """Strictly permission-checked streaming endpoint for EXIF-stripped payment receipts."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getPaymentReceiptImage",
        summary="Stream a private payment receipt image (staff, uploader, or covered member only)",
        tags=["Participant Sheet"],
        responses={
            (200, "image/jpeg"): OpenApiResponse(
                response=OpenApiTypes.BINARY,
                description="Private EXIF-stripped JPEG payment receipt image.",
            )
        },
    )
    def get(self, request: Request, receipt_id: str) -> Response | FileResponse:
        receipt = get_object_or_404(
            PaymentReceipt.objects.select_related("festival"), pk=receipt_id
        )
        profile = _request_profile(request)
        if not receipt_svc.can_view_payment_receipt(profile, receipt):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        if not receipt.image or not receipt.image.storage.exists(receipt.image.name):
            return Response({"detail": "not_found"}, status=status.HTTP_404_NOT_FOUND)
        try:
            fh = receipt.image.open("rb")
        except (FileNotFoundError, OSError):
            return Response({"detail": "not_found"}, status=status.HTTP_404_NOT_FOUND)
        response = FileResponse(
            fh,
            content_type=receipt.image_content_type or "image/jpeg",
        )
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class OfficialPaymentReceiptView(APIView):
    """Strictly permission-checked Official Payment Receipt (zero phone or screenshot URL)."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getOfficialPaymentReceipt",
        summary=(
            "Get a verified or voided Official Payment Receipt "
            "(staff, uploader, or covered member only)"
        ),
        tags=["Participant Sheet"],
        responses={200: OfficialPaymentReceiptSerializer},
    )
    def get(self, request: Request, receipt_id: str) -> Response:
        try:
            payload = receipt_svc.build_official_payment_receipt(
                receipt_id,
                actor=_request_profile(request),
            )
        except receipt_svc.PaymentReceiptError as exc:
            return _receipt_error_response(exc)
        response = Response(OfficialPaymentReceiptSerializer(payload).data)
        response["Cache-Control"] = "private, no-store"
        return response


class PaymentReceiptApproveView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="approvePaymentReceipt",
        summary="Approve a payment receipt and mark covered participants VERIFIED",
        tags=["Participant Sheet"],
        request=PaymentReceiptApproveSerializer,
        responses={200: PaymentReceiptStaffSerializer},
    )
    def post(self, request: Request, receipt_id: str) -> Response:
        receipt = get_object_or_404(
            PaymentReceipt.objects.select_related("festival"), pk=receipt_id
        )
        profile = _request_profile(request)
        if not _can_review_intake(profile, receipt.festival):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        assert profile is not None
        serializer = PaymentReceiptApproveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = receipt_svc.approve_payment_receipt(
                receipt.id,
                actor=profile,
                review_note=serializer.validated_data.get("review_note", ""),
                verified_amount=serializer.validated_data.get("verified_amount"),
            )
        except receipt_svc.PaymentReceiptError as exc:
            return _receipt_error_response(exc)
        return Response(PaymentReceiptStaffSerializer(updated).data)


class PaymentReceiptRejectView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="rejectPaymentReceipt",
        summary="Reject a pending payment receipt with an optional reason",
        tags=["Participant Sheet"],
        request=PaymentReceiptDecisionSerializer,
        responses={200: PaymentReceiptStaffSerializer},
    )
    def post(self, request: Request, receipt_id: str) -> Response:
        receipt = get_object_or_404(
            PaymentReceipt.objects.select_related("festival"), pk=receipt_id
        )
        profile = _request_profile(request)
        if not _can_review_intake(profile, receipt.festival):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        assert profile is not None
        serializer = PaymentReceiptDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = receipt_svc.reject_payment_receipt(
                receipt.id,
                actor=profile,
                review_note=serializer.validated_data.get("review_note", ""),
            )
        except receipt_svc.PaymentReceiptError as exc:
            return _receipt_error_response(exc)
        return Response(PaymentReceiptStaffSerializer(updated).data)


class PaymentReceiptVoidView(APIView):
    """Organizer/Admin-only auditable revocation (VERIFIED -> VOIDED)."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="voidPaymentReceipt",
        summary="Revoke a verified payment receipt and recalculate entry statuses",
        tags=["Participant Sheet"],
        request=PaymentReceiptVoidSerializer,
        responses={200: PaymentReceiptStaffSerializer},
    )
    def post(self, request: Request, receipt_id: str) -> Response:
        receipt = get_object_or_404(
            PaymentReceipt.objects.select_related("festival"), pk=receipt_id
        )
        profile = _request_profile(request)
        if not can_manage_festival(profile, receipt.festival_id):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        assert profile is not None
        serializer = PaymentReceiptVoidSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = receipt_svc.void_payment_receipt(
                receipt.id,
                actor=profile,
                void_reason=serializer.validated_data["void_reason"],
            )
        except receipt_svc.PaymentReceiptError as exc:
            return _receipt_error_response(exc)
        response = Response(PaymentReceiptStaffSerializer(updated).data)
        response["Cache-Control"] = "private, no-store"
        return response


class FestivalPaymentReconciliationView(APIView):
    """Organizer/Admin-only live payment reconciliation dashboard endpoint."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getFestivalPaymentReconciliation",
        summary="Payment reconciliation totals, breakdowns, and receipt ledger",
        tags=["Participant Sheet"],
        parameters=[
            OpenApiParameter(name="status", type=str, required=False),
            OpenApiParameter(name="module", type=str, required=False),
            OpenApiParameter(name="q", type=str, required=False),
        ],
        responses={200: PaymentReconciliationResponseSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        if not can_manage_festival(profile, festival.id):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        status_param = (request.query_params.get("status") or "ALL").strip().upper()
        if status_param not in receipt_svc.VALID_RECEIPT_FILTERS:
            return Response(
                {"code": "invalid_status", "detail": "invalid_status"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        raw_module = (request.query_params.get("module") or "").strip()
        module_id = None
        if raw_module:
            module_id = receipt_svc._try_parse_uuid(raw_module)
            if module_id is None:
                return Response(
                    {"code": "invalid_module_id", "detail": "invalid_module_id"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        payload = receipt_svc.build_payment_reconciliation(
            festival,
            status_filter=status_param,
            module_id=module_id,
            q=request.query_params.get("q") or "",
        )
        response = Response(PaymentReconciliationResponseSerializer(payload).data)
        response["Cache-Control"] = "private, no-store"
        return response


class FestivalFeeVerificationRegisterView(APIView):
    """Staff-only (_can_review_intake) offline-ready printable Fee Verification Register."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getFestivalFeeVerificationRegister",
        summary="Offline-ready printable Fee Verification Register (intake staff only)",
        tags=["Participant Sheet"],
        parameters=[
            OpenApiParameter(
                name="group_by",
                type=str,
                required=False,
                enum=list(receipt_svc.VALID_REGISTER_GROUP_BY),
            ),
            OpenApiParameter(name="module", type=str, required=False),
        ],
        responses={200: FeeVerificationRegisterResponseSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        if not _can_review_intake(_request_profile(request), festival):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        group_by = (request.query_params.get("group_by") or "player").strip().lower()
        if group_by not in receipt_svc.VALID_REGISTER_GROUP_BY:
            return Response(
                {"code": "invalid_group_by", "detail": "invalid_group_by"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        raw_module = (request.query_params.get("module") or "").strip()
        module_id = None
        if raw_module:
            module_id = receipt_svc._try_parse_uuid(raw_module)
            if module_id is None:
                return Response(
                    {"code": "invalid_module_id", "detail": "invalid_module_id"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        try:
            payload = receipt_svc.build_fee_verification_register(
                festival,
                group_by=group_by,
                module_id=module_id,
            )
        except receipt_svc.PaymentReceiptError as exc:
            return _receipt_error_response(exc)
        response = Response(FeeVerificationRegisterResponseSerializer(payload).data)
        response["Cache-Control"] = "private, no-store"
        return response


class AdminDirectEditParticipantRowView(APIView):
    """Spec 027 (Q3: A): strict global Site Admin instant edit endpoint."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="directEditParticipantSheetRow",
        summary="Site Admin instant direct edit of a Participant Sheet row (no approval queue)",
        tags=["Participant Sheet"],
        request=AdminDirectEditSerializer,
        responses={200: AdminDirectEditResponseSerializer},
    )
    def patch(self, request: Request, slug: str, registration_id: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        if not is_global_admin(profile):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        serializer = AdminDirectEditSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        # Preserve only keys explicitly supplied by the caller so clearing works accurately.
        supplied = {
            k: serializer.validated_data[k] for k in serializer.validated_data if k in request.data
        }
        try:
            result = sheet_svc.direct_edit_participant_sheet_row(
                festival,
                actor=profile,
                registration_id=registration_id,
                payload=supplied,
            )
        except sheet_svc.ParticipantSheetError as exc:
            return _sheet_error_response(exc)
        return Response(AdminDirectEditResponseSerializer(result).data)


# Spec 028 (US4): Community Talent Felicitation Nominations


class FestivalTalentNominationOptionsView(APIView):
    """Public form configuration for Talent Felicitation nominations."""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getTalentNominationOptions",
        summary="Public Talent Felicitation nomination form options for an event",
        tags=["Talent Nominations"],
        responses={200: TalentNominationOptionsSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = _get_visible_festival(request, slug)
        if festival is None:
            return Response({"detail": "not_found"}, status=status.HTTP_404_NOT_FOUND)
        payload = nom_svc.get_nomination_options(festival)
        return Response(TalentNominationOptionsSerializer(payload).data)


class FestivalTalentNominationListCreateView(APIView):
    """AllowAny throttled multipart POST for nominations; staff-only GET review inbox."""

    parser_classes = [MultiPartParser, FormParser]
    throttle_scope = "talent_nominations"

    def get_permissions(self):
        if self.request.method == "POST":
            return [AllowAny()]
        return [IsAuthenticatedMember()]

    def get_throttles(self):
        if self.request.method == "POST":
            return [ScopedRateThrottle()]
        return []

    @extend_schema(
        operation_id="listFestivalTalentNominations",
        summary="List Talent Felicitation nominations for staff review",
        tags=["Talent Nominations"],
        parameters=[OpenApiParameter(name="status", type=str, required=False)],
        responses={200: TalentNominationListResponseSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        if not _can_review_intake(_request_profile(request), festival):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        status_param = (request.query_params.get("status") or "PENDING").strip().upper()
        if status_param not in nom_svc.VALID_NOMINATION_FILTERS:
            return Response(
                {"code": "invalid_status", "detail": "invalid_status"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        payload = nom_svc.list_festival_nominations(festival, status_filter=status_param)
        return Response(TalentNominationListResponseSerializer(payload).data)

    @extend_schema(
        operation_id="submitTalentNomination",
        summary="Submit a private Talent Felicitation nomination with optional proof photo",
        tags=["Talent Nominations"],
        request={
            "multipart/form-data": {
                "type": "object",
                "properties": {
                    "nominee_name": {"type": "string"},
                    "nominee_name_hi": {"type": "string"},
                    "father_or_spouse_name": {"type": "string"},
                    "village_unit": {"type": "string"},
                    "village_unit_hi": {"type": "string"},
                    "nominee_phone": {"type": "string"},
                    "category_slug": {"type": "string"},
                    "achievement_title": {"type": "string"},
                    "achievement_summary": {"type": "string"},
                    "proof_image": {"type": "string", "format": "binary"},
                    "is_self_nomination": {"type": "boolean"},
                    "nominator_name": {"type": "string"},
                    "nominator_phone": {"type": "string"},
                },
                "required": ["achievement_title"],
            }
        },
        responses={201: TalentNominationReceiptSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = _get_visible_festival(request, slug)
        if festival is None:
            return Response({"detail": "not_found"}, status=status.HTTP_404_NOT_FOUND)
        serializer = TalentNominationSubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            nom = nom_svc.submit_talent_nomination(
                festival,
                actor=_request_profile(request),
                data=serializer.validated_data,
                proof_file=request.FILES.get("proof_image"),
            )
        except nom_svc.NominationError as exc:
            return _nomination_error_response(exc)
        receipt = {
            "id": nom.id,
            "reference_code": nom.reference_code,
            "status": nom.status,
            "created_at": nom.created_at,
        }
        return Response(
            TalentNominationReceiptSerializer(receipt).data,
            status=status.HTTP_201_CREATED,
        )


class TalentNominationProofView(APIView):
    """Strictly permission-checked streaming endpoint for EXIF-stripped nomination proofs."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getTalentNominationProof",
        summary="Stream a private talent nomination proof image (staff or submitter only)",
        tags=["Talent Nominations"],
        responses={
            (200, "image/jpeg"): OpenApiResponse(
                response=OpenApiTypes.BINARY,
                description="Private EXIF-stripped JPEG nomination proof image.",
            )
        },
    )
    def get(self, request: Request, nomination_id: str) -> Response | FileResponse:
        nom = get_object_or_404(
            TalentNomination.objects.select_related("festival"), pk=nomination_id
        )
        profile = _request_profile(request)
        if not nom_svc.can_view_nomination_proof(profile, nom):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        if not nom.proof_image or not nom.proof_image.storage.exists(nom.proof_image.name):
            return Response({"detail": "not_found"}, status=status.HTTP_404_NOT_FOUND)
        try:
            fh = nom.proof_image.open("rb")
        except (FileNotFoundError, OSError):
            return Response({"detail": "not_found"}, status=status.HTTP_404_NOT_FOUND)
        response = FileResponse(
            fh,
            content_type=nom.proof_image_content_type or "image/jpeg",
        )
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class TalentNominationReviewView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="reviewTalentNomination",
        summary="Shortlist, approve (kept private), or reject a talent nomination",
        tags=["Talent Nominations"],
        request=TalentNominationReviewSerializer,
        responses={200: TalentNominationStaffItemSerializer},
    )
    def post(self, request: Request, nomination_id: str) -> Response:
        nom = get_object_or_404(
            TalentNomination.objects.select_related("festival"), pk=nomination_id
        )
        profile = _request_profile(request)
        if not _can_review_intake(profile, nom.festival):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        assert profile is not None
        serializer = TalentNominationReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        try:
            updated = nom_svc.review_talent_nomination(
                nom.id,
                actor=profile,
                new_status=d["status"],
                review_note=d.get("review_note", ""),
                ceremony_order=d.get("ceremony_order"),
                linked_member_id=d.get("linked_member_id"),
                update_linked_member="linked_member_id" in request.data,
            )
        except nom_svc.NominationError as exc:
            return _nomination_error_response(exc)
        return Response(TalentNominationStaffItemSerializer(updated).data)


class TalentNominationPublishView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="publishTalentNomination",
        summary="Explicitly publish an APPROVED talent nomination to Honors (public-safe fields)",
        tags=["Talent Nominations"],
        request=None,
        responses={200: TalentNominationPublishResponseSerializer},
    )
    def post(self, request: Request, nomination_id: str) -> Response:
        nom = get_object_or_404(
            TalentNomination.objects.select_related("festival"), pk=nomination_id
        )
        profile = _request_profile(request)
        if not _can_review_intake(profile, nom.festival):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        assert profile is not None
        try:
            result = nom_svc.publish_talent_nomination(nom.id, actor=profile)
        except nom_svc.NominationError as exc:
            return _nomination_error_response(exc)
        return Response(TalentNominationPublishResponseSerializer(result).data)


class TalentNominationUnpublishView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="unpublishTalentNomination",
        summary="Unpublish a talent nomination from Honors (keeps nomination APPROVED)",
        tags=["Talent Nominations"],
        request=None,
        responses={200: TalentNominationPublishResponseSerializer},
    )
    def post(self, request: Request, nomination_id: str) -> Response:
        nom = get_object_or_404(
            TalentNomination.objects.select_related("festival"), pk=nomination_id
        )
        profile = _request_profile(request)
        if not _can_review_intake(profile, nom.festival):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        assert profile is not None
        try:
            result = nom_svc.unpublish_talent_nomination(nom.id, actor=profile)
        except nom_svc.NominationError as exc:
            return _nomination_error_response(exc)
        return Response(TalentNominationPublishResponseSerializer(result).data)
