"""REST API views for Auth, Member Profiles, Directory, Roles, and Guest Profiles."""

from __future__ import annotations

from datetime import UTC, datetime

from django.contrib.auth import login, logout
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.adapters import ensure_member_profile_for_user
from accounts.models import MemberProfile, RoleAssignment
from accounts.permissions import (
    IsAdminOrOrganizer,
    IsAuthenticatedMember,
    IsGlobalAdmin,
    IsScorerOrAbove,
)
from accounts.serializers import (
    AdminMemberProfileSerializer,
    AuthSessionSerializer,
    AvatarUploadSerializer,
    ClaimCodeSerializer,
    DirectoryMemberSerializer,
    GuestCreateSerializer,
    GuestMergeSerializer,
    OTPRequestResponseSerializer,
    OTPRequestSerializer,
    OTPVerifySerializer,
    RoleAssignmentSerializer,
    RoleAssignRequestSerializer,
    ScorerGuestSerializer,
    SelfMemberProfileSerializer,
)
from accounts.services.guests import (
    claim_guest_profile_by_code,
    create_guest_profile,
    merge_guest_into_profile,
)
from accounts.services.otp import (
    OTPInvalidError,
    OTPThrottleError,
    request_email_otp,
    verify_email_otp,
)
from accounts.services.roles import (
    assign_role,
    member_has_workspace_access,
    member_is_global_admin,
    revoke_role,
)


def _build_session_payload(request: Request) -> dict[str, object]:
    if not request.user or not request.user.is_authenticated:
        return {
            "authenticated": False,
            "has_workspace_access": False,
            "is_global_admin": False,
            "profile": None,
        }
    profile = ensure_member_profile_for_user(request.user)
    return {
        "authenticated": True,
        "has_workspace_access": member_has_workspace_access(profile),
        "is_global_admin": member_is_global_admin(profile),
        "profile": SelfMemberProfileSerializer(profile).data,
    }


class AuthSessionView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getAuthSession",
        summary="Get current authenticated session, profile, and roles",
        tags=["Auth"],
        responses={200: AuthSessionSerializer},
    )
    def get(self, request: Request) -> Response:
        # Ensure CSRF cookie is issued for subsequent state-changing requests
        get_token(request)
        return Response(_build_session_payload(request))


class OTPRequestView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        operation_id="requestEmailOtp",
        summary="Send a 6-digit verification code to an email address",
        tags=["Auth"],
        request=OTPRequestSerializer,
        responses={200: OTPRequestResponseSerializer, 429: OTPRequestResponseSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = OTPRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            request_email_otp(serializer.validated_data["email"])
        except OTPThrottleError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_429_TOO_MANY_REQUESTS)
        return Response({"detail": "Verification code sent."})


class OTPVerifyView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        operation_id="verifyEmailOtp",
        summary="Verify 6-digit email code and establish session",
        tags=["Auth"],
        request=OTPVerifySerializer,
        responses={200: AuthSessionSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = OTPVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user, _ = verify_email_otp(
                serializer.validated_data["email"],
                serializer.validated_data["code"],
            )
        except OTPInvalidError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        get_token(request)
        return Response(_build_session_payload(request))


class LogoutView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="logoutSession",
        summary="End current authenticated session",
        tags=["Auth"],
        request=None,
        responses={204: None},
    )
    def post(self, request: Request) -> Response:
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MyProfileView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getMyProfile",
        summary="Retrieve current signed-in member's profile",
        tags=["Profile"],
        responses={200: SelfMemberProfileSerializer},
    )
    def get(self, request: Request) -> Response:
        profile = request.user.member_profile
        return Response(SelfMemberProfileSerializer(profile).data)

    @extend_schema(
        operation_id="updateMyProfile",
        summary="Update current signed-in member's profile and privacy opt-in",
        tags=["Profile"],
        request=SelfMemberProfileSerializer,
        responses={200: SelfMemberProfileSerializer},
    )
    def patch(self, request: Request) -> Response:
        profile = request.user.member_profile
        serializer = SelfMemberProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class MyAvatarUploadView(APIView):
    permission_classes = [IsAuthenticatedMember]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        operation_id="uploadMyAvatar",
        summary="Upload profile avatar image (JPEG/PNG/WebP, max 2 MB)",
        tags=["Profile"],
        request=AvatarUploadSerializer,
        responses={200: SelfMemberProfileSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = AvatarUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile: MemberProfile = request.user.member_profile
        profile.avatar = serializer.validated_data["avatar"]
        profile.version += 1
        timestamps = dict(profile.field_updated_at or {})
        timestamps["avatar"] = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        profile.field_updated_at = timestamps
        profile.save()
        return Response(SelfMemberProfileSerializer(profile).data)


class ClaimGuestProfileView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="claimGuestProfile",
        summary="Redeem an unclaimed Guest Claim Code into the current user's profile",
        tags=["Profile"],
        request=ClaimCodeSerializer,
        responses={200: SelfMemberProfileSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = ClaimCodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            merged = claim_guest_profile_by_code(
                request.user.member_profile,
                serializer.validated_data["claim_code"],
            )
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(SelfMemberProfileSerializer(merged).data)


class DirectoryListView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="listCommunityDirectory",
        summary="Search opt-in Community Directory (excludes email, address, and DOB)",
        tags=["Directory"],
        parameters=[OpenApiParameter(name="q", type=str, required=False)],
        responses={200: DirectoryMemberSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        q = (request.query_params.get("q") or "").strip()
        qs = MemberProfile.objects.filter(directory_opt_in=True, is_guest_profile=False)
        if q:
            q_lower = q.lower()
            matching_ids = [
                m.id
                for m in qs
                if q_lower in m.full_name.lower()
                or q_lower in (m.work_occupation or "").lower()
                or any(q_lower in str(tag).lower() for tag in (m.skills_interests or []))
            ]
            qs = qs.filter(id__in=matching_ids)
        return Response(DirectoryMemberSerializer(qs, many=True).data)


class GuestListCreateView(APIView):
    permission_classes = [IsScorerOrAbove]

    @extend_schema(
        operation_id="listWalkInGuests",
        summary="List unclaimed Guest profiles (Admin, Organizer, or Scorer)",
        tags=["Guests"],
        responses={200: ScorerGuestSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        guests = MemberProfile.objects.filter(is_guest_profile=True, user__isnull=True)
        return Response(ScorerGuestSerializer(guests, many=True).data)

    @extend_schema(
        operation_id="createGuestProfile",
        summary="Create a Guest/Offline walk-in profile with auto-generated claim_code",
        tags=["Guests"],
        request=GuestCreateSerializer,
        responses={201: ScorerGuestSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = GuestCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            guest = create_guest_profile(**serializer.validated_data)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ScorerGuestSerializer(guest).data, status=status.HTTP_201_CREATED)


class AdminMemberListView(APIView):
    permission_classes = [IsAdminOrOrganizer]

    @extend_schema(
        operation_id="listAdminMembers",
        summary="List and search all Member and Guest profiles (Admin/Organizer only)",
        tags=["Admin"],
        parameters=[
            OpenApiParameter(name="q", type=str, required=False),
            OpenApiParameter(
                name="kind", type=str, required=False, enum=["all", "member", "guest"]
            ),
        ],
        responses={200: AdminMemberProfileSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        q = (request.query_params.get("q") or "").strip()
        kind = (request.query_params.get("kind") or "all").strip().lower()
        qs = MemberProfile.objects.prefetch_related("role_assignments").all()
        if kind == "member":
            qs = qs.filter(is_guest_profile=False)
        elif kind == "guest":
            qs = qs.filter(is_guest_profile=True)
        if q:
            qs = qs.filter(
                Q(full_name__icontains=q)
                | Q(email__icontains=q)
                | Q(phone__icontains=q)
                | Q(claim_code__icontains=q)
            )
        return Response(AdminMemberProfileSerializer(qs, many=True).data)


class AdminMergeGuestView(APIView):
    permission_classes = [IsGlobalAdmin]

    @extend_schema(
        operation_id="mergeGuestProfile",
        summary="Atomically merge an unclaimed Guest profile into an existing Member account",
        tags=["Admin"],
        request=GuestMergeSerializer,
        responses={200: AdminMemberProfileSerializer},
    )
    def post(self, request: Request, guest_id: str) -> Response:
        guest = get_object_or_404(MemberProfile, pk=guest_id)
        serializer = GuestMergeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target = get_object_or_404(MemberProfile, pk=serializer.validated_data["target_member_id"])
        try:
            merged = merge_guest_into_profile(guest, target)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(AdminMemberProfileSerializer(merged).data)


class AdminRoleAssignView(APIView):
    permission_classes = [IsGlobalAdmin]

    @extend_schema(
        operation_id="assignMemberRole",
        summary="Assign a scoped or global RoleAssignment (Global Admin only)",
        tags=["Admin"],
        request=RoleAssignRequestSerializer,
        responses={201: RoleAssignmentSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = RoleAssignRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        member = get_object_or_404(MemberProfile, pk=serializer.validated_data["member_id"])
        assignment = assign_role(
            member=member,
            role=serializer.validated_data["role"],
            scope_festival_id=serializer.validated_data["scope_festival_id"],
            scope_module_id=serializer.validated_data["scope_module_id"],
        )
        return Response(RoleAssignmentSerializer(assignment).data, status=status.HTTP_201_CREATED)


class AdminRoleRevokeView(APIView):
    permission_classes = [IsGlobalAdmin]

    @extend_schema(
        operation_id="revokeMemberRole",
        summary="Revoke a RoleAssignment (protects final global Admin)",
        tags=["Admin"],
        responses={204: None},
    )
    def delete(self, request: Request, role_id: str) -> Response:
        assignment = get_object_or_404(RoleAssignment, pk=role_id)
        try:
            revoke_role(assignment)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)
