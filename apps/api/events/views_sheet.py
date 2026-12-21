"""Spec 026: REST views for Participant Sheet, Edit Suggestions & Member Feedback."""

from __future__ import annotations

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.permissions import IsAuthenticatedMember
from events.models import EventFeedbackNote, Festival, RegistrationEditSuggestion
from events.permissions import can_manage_festival, can_view_festival
from events.serializers_sheet import (
    EditSuggestionApproveSerializer,
    EditSuggestionListResponseSerializer,
    EditSuggestionRejectSerializer,
    EventFeedbackCreateSerializer,
    EventFeedbackListResponseSerializer,
    EventFeedbackModerateSerializer,
    EventFeedbackNoteSerializer,
    EventFeedbackReplySerializer,
    EventFeedbackUpdateSerializer,
    ParticipantSheetResponseSerializer,
    RegistrationEditSuggestionCreateSerializer,
    RegistrationEditSuggestionReceiptSerializer,
    RegistrationEditSuggestionStaffSerializer,
)
from events.services import feedback as feedback_svc
from events.services import participant_sheet as sheet_svc
from events.views_intake import _can_review_intake, _request_profile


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
        ],
        responses={200: ParticipantSheetResponseSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = _get_visible_festival(request, slug)
        if festival is None:
            return Response({"detail": "not_found"}, status=status.HTTP_404_NOT_FOUND)
        payload = sheet_svc.build_festival_participant_sheet(
            festival,
            _request_profile(request),
            module_filter=request.query_params.get("module"),
            category_id=request.query_params.get("category"),
            village=request.query_params.get("village"),
            q=request.query_params.get("q"),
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
