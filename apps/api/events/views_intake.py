"""Spec 023: REST views for public pre-registration intake, staff review, pairing & summary."""

from __future__ import annotations

from typing import Any

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.models import MemberProfile, community_today
from accounts.permissions import IsAuthenticatedMember
from events.models import EventCategory, EventRegistration, Festival, RegistrationRequest
from events.permissions import can_enter_people, can_manage_festival
from events.serializers import EventRegistrationWithWarningsSerializer
from events.serializers_intake import (
    ApplyCorrectionSerializer,
    ApproveRequestSerializer,
    FestivalRequestsResponseSerializer,
    IntakeDuplicateCheckResponseSerializer,
    IntakeDuplicateCheckSerializer,
    IntakeOptionsSerializer,
    IntakeReceiptSerializer,
    IntakeSubmitSerializer,
    MergeRequestSerializer,
    PairCombineSerializer,
    RegistrationRequestStaffSerializer,
    RejectUndoRequestSerializer,
    VerificationSummarySerializer,
    build_receipt_payload,
)
from events.services import eligibility
from events.services import intake as svc
from events.services.caps import is_cultural_module


def _request_profile(request: Request) -> MemberProfile | None:
    if not request.user or not request.user.is_authenticated:
        return None
    return getattr(request.user, "member_profile", None)


def _can_review_intake(profile: MemberProfile | None, festival: Festival) -> bool:
    if profile is None:
        return False
    if can_manage_festival(profile, festival.id):
        return True
    # Only global/unscoped MEMBER_MANAGER (not another festival's scoped ORGANIZER).
    from accounts.models import RoleAssignment

    return RoleAssignment.objects.filter(
        member=profile,
        role=RoleAssignment.Role.MEMBER_MANAGER,
        scope_festival_id__isnull=True,
        scope_module_id__isnull=True,
    ).exists()


def _intake_error_response(exc: svc.IntakeError) -> Response:
    return Response(
        {"code": exc.code, "detail": exc.code, **exc.params},
        status=exc.http_status,
    )


class IntakeOptionsView(APIView):
    """Public form options for a published event (no login, zero private data)."""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getIntakeOptions",
        summary="Public pre-registration form options for an event",
        tags=["Pre-Registration"],
        responses={200: IntakeOptionsSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(
            Festival.objects.filter(is_published=True, is_casual_bucket=False).prefetch_related(
                "modules__categories__division"
            ),
            slug=slug,
        )
        active_counts = {
            str(row["category_id"]): row["cnt"]
            for row in EventRegistration.objects.filter(
                category__module__festival=festival,
                status__in=svc.ACTIVE_STATUSES,
            )
            .values("category_id")
            .annotate(cnt=Count("id"))
        }
        locked_ids = svc.locked_category_ids_for_festival(festival)
        modules_out = []
        for mod in festival.modules.all().order_by("display_order", "name"):
            cats_out = []
            for cat in mod.categories.all().order_by("created_at", "name"):
                has_modular = (
                    cat.age_min is not None or cat.age_max is not None or bool(cat.module_signature)
                )
                div = cat.division if not has_modular else None
                age_min = cat.age_min if cat.age_min is not None else (div.age_min if div else None)
                age_max = cat.age_max if cat.age_max is not None else (div.age_max if div else None)
                gender_filter = cat.gender_filter or (div.gender if div else "")
                cats_out.append(
                    {
                        "id": cat.id,
                        "name": cat.name,
                        "name_hi": cat.name_hi,
                        "entry_type": cat.entry_type,
                        "age_min": age_min,
                        "age_max": age_max,
                        "age_group_filter": cat.age_group_filter,
                        "gender_filter": gender_filter,
                        "registration_open": cat.registration_open,
                        "is_locked": cat.id in locked_ids,
                        "max_participants": cat.max_participants,
                        "active_count": active_counts.get(str(cat.id), 0),
                    }
                )
            modules_out.append(
                {
                    "id": mod.id,
                    "name": mod.name,
                    "name_hi": mod.name_hi,
                    "kind": mod.kind,
                    "template_type": mod.template_type,
                    "is_cultural": is_cultural_module(mod),
                    "live_status": mod.live_status,
                    "categories": cats_out,
                }
            )
        return Response(
            {
                "festival": {
                    "id": festival.id,
                    "slug": festival.slug,
                    "title": festival.title,
                    "title_hi": festival.title_hi,
                    "start_date": festival.start_date,
                    "end_date": festival.end_date,
                    "venue": festival.venue,
                    "venue_hi": festival.venue_hi,
                    "public_intake_open": festival.public_intake_open,
                    "max_sports_per_person": festival.max_sports_per_person,
                    "max_cultural_per_person": festival.max_cultural_per_person,
                },
                "modules": modules_out,
                "age_on": festival.start_date or community_today(),
            }
        )


class IntakeDuplicateCheckView(APIView):
    """Privacy-safe duplicate pre-check returning only {possible_match: bool}."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "intake_duplicate_check"

    @extend_schema(
        operation_id="checkIntakeDuplicate",
        summary="Privacy-safe duplicate pre-check (returns boolean only)",
        tags=["Pre-Registration"],
        request=IntakeDuplicateCheckSerializer,
        responses={200: IntakeDuplicateCheckResponseSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        get_object_or_404(Festival, slug=slug, is_published=True, is_casual_bucket=False)
        serializer = IntakeDuplicateCheckSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        matched = svc.check_duplicate_boolean(
            full_name=d["full_name"],
            father_or_spouse_name=d.get("father_or_spouse_name", ""),
            village_unit=d.get("village_unit", ""),
            phone=d.get("phone", ""),
        )
        return Response({"possible_match": matched})


class IntakeSubmitView(APIView):
    """Public no-login multi-event registration, add-event, or correction submission."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "intake_submit"

    @extend_schema(
        operation_id="submitIntakeRequest",
        summary="Submit a public pre-registration, add-event, or correction request",
        tags=["Pre-Registration"],
        request=IntakeSubmitSerializer,
        responses={200: IntakeReceiptSerializer, 201: IntakeReceiptSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_published=True, is_casual_bucket=False)
        serializer = IntakeSubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            req, is_replay = svc.submit_intake(festival=festival, data=serializer.validated_data)
        except svc.IntakeError as exc:
            return _intake_error_response(exc)

        if req is None:
            # Honeypot triggered — return harmless dummy receipt without writing anything.
            return Response(
                {
                    "reference_code": "REG-000000",
                    "request_type": serializer.validated_data.get("request_type", "NEW"),
                    "status": RegistrationRequest.Status.WAITING,
                    "full_name": serializer.validated_data.get("full_name", ""),
                    "village_unit": serializer.validated_data.get("village_unit", ""),
                    "items": [],
                    "created_at": timezone.now(),
                    "has_warnings": False,
                },
                status=status.HTTP_201_CREATED,
            )
        return Response(
            build_receipt_payload(req),
            status=status.HTTP_200_OK if is_replay else status.HTTP_201_CREATED,
        )


class IntakeStatusView(APIView):
    """Privacy-safe reference-code-only receipt status checker (zero phone/email lookup)."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "intake_status"

    @extend_schema(
        operation_id="getIntakeStatus",
        summary="Check registration request status strictly by reference code",
        tags=["Pre-Registration"],
        responses={200: IntakeReceiptSerializer},
    )
    def get(self, request: Request, slug: str, reference_code: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_published=True, is_casual_bucket=False)
        code = reference_code.strip().upper()
        req = get_object_or_404(RegistrationRequest, festival=festival, reference_code=code)
        return Response(build_receipt_payload(req, include_updated=True))


class FestivalRequestsListView(APIView):
    """Staff review inbox list & status counts (Admin / scoped Organizer / Member Manager)."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="listFestivalIntakeRequests",
        summary="List pre-registration intake requests for staff review",
        tags=["Pre-Registration"],
        parameters=[
            OpenApiParameter(name="status", type=str, required=False),
            OpenApiParameter(name="type", type=str, required=False),
            OpenApiParameter(name="q", type=str, required=False),
        ],
        responses={200: FestivalRequestsResponseSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        if not _can_review_intake(_request_profile(request), festival):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)

        raw_counts = {
            row["status"]: row["cnt"]
            for row in RegistrationRequest.objects.filter(festival=festival)
            .values("status")
            .annotate(cnt=Count("id"))
        }
        counts = {
            "waiting": raw_counts.get(RegistrationRequest.Status.WAITING, 0),
            "auto_added": raw_counts.get(RegistrationRequest.Status.AUTO_ADDED, 0),
            "approved": raw_counts.get(RegistrationRequest.Status.APPROVED, 0),
            "merged": raw_counts.get(RegistrationRequest.Status.MERGED, 0),
            "rejected": raw_counts.get(RegistrationRequest.Status.REJECTED, 0),
            "undone": raw_counts.get(RegistrationRequest.Status.UNDONE, 0),
        }

        qs = (
            RegistrationRequest.objects.filter(festival=festival)
            .select_related("matched_member", "reviewed_by")
            .order_by("-created_at")
        )
        status_filter = (request.query_params.get("status") or "").strip().upper()
        if status_filter:
            qs = qs.filter(status=status_filter)
        type_filter = (request.query_params.get("type") or "").strip().upper()
        if type_filter:
            qs = qs.filter(request_type=type_filter)
        q = (request.query_params.get("q") or "").strip()
        if q:
            qs = qs.filter(
                Q(full_name__icontains=q)
                | Q(father_or_spouse_name__icontains=q)
                | Q(district__icontains=q)
                | Q(reference_code__icontains=q)
                | Q(village_unit__icontains=q)
                | Q(phone__icontains=q)
                | Q(phone_raw__icontains=q)
            )
        requests_list = list(qs)
        serializer_context: dict[str, object] = {}
        if any(
            r.status in (RegistrationRequest.Status.WAITING, RegistrationRequest.Status.AUTO_ADDED)
            for r in requests_list
        ):
            active_by_member: dict[str, set[str]] = {}
            for row in EventRegistration.objects.filter(
                category__module__festival=festival,
                status__in=svc.ACTIVE_STATUSES,
            ).values("member_id", "team__members__member_id", "category_id"):
                cat_str = str(row["category_id"])
                for mid in (row["member_id"], row["team__members__member_id"]):
                    if mid is not None:
                        active_by_member.setdefault(str(mid), set()).add(cat_str)
            serializer_context["member_index"] = svc.build_member_match_index()
            serializer_context["active_categories_by_member"] = active_by_member
        return Response(
            {
                "counts": counts,
                "results": RegistrationRequestStaffSerializer(
                    requests_list, many=True, context=serializer_context
                ).data,
            }
        )


def _get_staff_request(
    request: Request, request_id: str
) -> tuple[RegistrationRequest | None, Response | None]:
    req_obj = get_object_or_404(
        RegistrationRequest.objects.select_related("festival", "matched_member", "reviewed_by"),
        pk=request_id,
    )
    if not _can_review_intake(_request_profile(request), req_obj.festival):
        return None, Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
    return req_obj, None


class RequestApproveView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="approveIntakeRequest",
        summary="Approve a waiting request as a new participant and add entries",
        tags=["Pre-Registration"],
        request=ApproveRequestSerializer,
        responses={200: RegistrationRequestStaffSerializer},
    )
    def post(self, request: Request, request_id: str) -> Response:
        req_obj, denied = _get_staff_request(request, request_id)
        if denied or req_obj is None:
            return denied or Response(status=status.HTTP_403_FORBIDDEN)
        serializer = ApproveRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        profile = _request_profile(request)
        assert profile is not None
        override_cap = bool(d.get("override_cap", False))
        if override_cap and not can_manage_festival(profile, req_obj.festival_id):
            return Response(
                {
                    "code": "override_cap_forbidden",
                    "detail": "Only Festival Organizers or Admins can override entry limits.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            updated = svc.approve_request(
                req_obj.id,
                actor=profile,
                base_version=d.get("base_version"),
                category_ids=[str(x) for x in d["category_ids"]]
                if d.get("category_ids") is not None
                else None,
                partner_links={str(k): str(v) for k, v in (d.get("partner_links") or {}).items()},
                allow_non_new=bool(d.get("allow_non_new", False)),
                review_note=d.get("review_note", ""),
                override_cap=override_cap,
            )
        except svc.IntakeError as exc:
            return _intake_error_response(exc)
        return Response(RegistrationRequestStaffSerializer(updated).data)


class RequestMergeView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="mergeIntakeRequest",
        summary="Merge a waiting or auto-added request into an existing participant",
        tags=["Pre-Registration"],
        request=MergeRequestSerializer,
        responses={200: RegistrationRequestStaffSerializer},
    )
    def post(self, request: Request, request_id: str) -> Response:
        req_obj, denied = _get_staff_request(request, request_id)
        if denied or req_obj is None:
            return denied or Response(status=status.HTTP_403_FORBIDDEN)
        serializer = MergeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        profile = _request_profile(request)
        assert profile is not None
        override_cap = bool(d.get("override_cap", False))
        if override_cap and not can_manage_festival(profile, req_obj.festival_id):
            return Response(
                {
                    "code": "override_cap_forbidden",
                    "detail": "Only Festival Organizers or Admins can override entry limits.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            updated = svc.merge_request(
                req_obj.id,
                actor=profile,
                target_member_id=d["target_member_id"],
                field_choices=d.get("field_choices", {}),
                add_items=d.get("add_items", True),
                base_version=d.get("base_version"),
                review_note=d.get("review_note", ""),
                override_cap=override_cap,
            )
        except MemberProfile.DoesNotExist:
            return Response({"detail": "target_not_found"}, status=status.HTTP_404_NOT_FOUND)
        except svc.IntakeError as exc:
            return _intake_error_response(exc)
        return Response(RegistrationRequestStaffSerializer(updated).data)


class RequestApplyCorrectionView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="applyIntakeCorrection",
        summary="Apply a waiting correction or add-events request to an existing participant",
        tags=["Pre-Registration"],
        request=ApplyCorrectionSerializer,
        responses={200: RegistrationRequestStaffSerializer},
    )
    def post(self, request: Request, request_id: str) -> Response:
        req_obj, denied = _get_staff_request(request, request_id)
        if denied or req_obj is None:
            return denied or Response(status=status.HTTP_403_FORBIDDEN)
        serializer = ApplyCorrectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        profile = _request_profile(request)
        assert profile is not None
        override_cap = bool(d.get("override_cap", False))
        if override_cap and not can_manage_festival(profile, req_obj.festival_id):
            return Response(
                {
                    "code": "override_cap_forbidden",
                    "detail": "Only Festival Organizers or Admins can override entry limits.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            updated = svc.apply_correction(
                req_obj.id,
                actor=profile,
                target_member_id=d["target_member_id"],
                field_choices=d.get("field_choices", {}),
                add_category_ids=[str(x) for x in d["add_category_ids"]]
                if d.get("add_category_ids") is not None
                else None,
                remove_registration_ids=[str(x) for x in d.get("remove_registration_ids", [])],
                base_version=d.get("base_version"),
                review_note=d.get("review_note", ""),
                override_cap=override_cap,
            )
        except MemberProfile.DoesNotExist:
            return Response({"detail": "target_not_found"}, status=status.HTTP_404_NOT_FOUND)
        except EventRegistration.DoesNotExist:
            return Response({"detail": "registration_not_found"}, status=status.HTTP_404_NOT_FOUND)
        except svc.IntakeError as exc:
            return _intake_error_response(exc)
        return Response(RegistrationRequestStaffSerializer(updated).data)


class RequestRejectView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="rejectIntakeRequest",
        summary="Reject a waiting pre-registration request",
        tags=["Pre-Registration"],
        request=RejectUndoRequestSerializer,
        responses={200: RegistrationRequestStaffSerializer},
    )
    def post(self, request: Request, request_id: str) -> Response:
        req_obj, denied = _get_staff_request(request, request_id)
        if denied or req_obj is None:
            return denied or Response(status=status.HTTP_403_FORBIDDEN)
        serializer = RejectUndoRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        profile = _request_profile(request)
        assert profile is not None
        try:
            updated = svc.reject_request(
                req_obj.id,
                actor=profile,
                base_version=d.get("base_version"),
                review_note=d.get("review_note", ""),
            )
        except svc.IntakeError as exc:
            return _intake_error_response(exc)
        return Response(RegistrationRequestStaffSerializer(updated).data)


class RequestUndoView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="undoAutoAddedIntakeRequest",
        summary="Reverse an auto-added registration request (respecting locked brackets)",
        tags=["Pre-Registration"],
        request=RejectUndoRequestSerializer,
        responses={200: RegistrationRequestStaffSerializer},
    )
    def post(self, request: Request, request_id: str) -> Response:
        req_obj, denied = _get_staff_request(request, request_id)
        if denied or req_obj is None:
            return denied or Response(status=status.HTTP_403_FORBIDDEN)
        serializer = RejectUndoRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        profile = _request_profile(request)
        assert profile is not None
        try:
            updated = svc.undo_auto_added(
                req_obj.id,
                actor=profile,
                base_version=d.get("base_version"),
                review_note=d.get("review_note", ""),
            )
        except svc.IntakeError as exc:
            return _intake_error_response(exc)
        return Response(RegistrationRequestStaffSerializer(updated).data)


class CategoryPairCombineView(APIView):
    """Spec 023 US5: combine two unpaired needs_partner=True entries into one Team pair."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="combineCategoryPair",
        summary="Combine two unpaired Doubles entries into one pair",
        tags=["Events"],
        request=PairCombineSerializer,
        responses={201: EventRegistrationWithWarningsSerializer},
    )
    def post(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"), pk=category_id
        )
        profile = _request_profile(request)
        if profile is None or not can_enter_people(profile, category.module):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        serializer = PairCombineSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        try:
            combined = svc.combine_pair(
                category,
                registration_a_id=d["registration_a_id"],
                registration_b_id=d["registration_b_id"],
                pair_name=d.get("pair_name", ""),
                actor=profile,
            )
        except svc.IntakeError as exc:
            return _intake_error_response(exc)
        warnings: list[dict[str, Any]] = []
        if combined.team is not None:
            pair_members = [tm.member for tm in combined.team.members.select_related("member")]
            if len(pair_members) == 2:
                warning = eligibility.check_mixed_doubles_warning(
                    category, pair_members[0], pair_members[1]
                )
                if warning is not None:
                    warnings.append(warning)
        payload = dict(
            EventRegistrationWithWarningsSerializer(combined, context={"request": request}).data
        )
        payload["warnings"] = warnings
        return Response(payload, status=status.HTTP_201_CREATED)


class FestivalVerificationSummaryView(APIView):
    """Spec 023 US6: privacy-safe pre-event verification summary for staff."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getFestivalVerificationSummary",
        summary="Privacy-safe pre-event verification summary grouped by activity and village/unit",
        tags=["Pre-Registration"],
        responses={200: VerificationSummarySerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        if not _can_review_intake(_request_profile(request), festival):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        return Response(svc.build_verification_summary(festival))
