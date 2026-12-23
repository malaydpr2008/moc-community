"""REST API views for Auth, Member Profiles, Directory, Roles, and Guest Profiles."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from django.contrib.auth import logout
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.http import HttpResponse, HttpResponseRedirect
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts import oidc
from accounts.adapters import ensure_member_profile_for_user
from accounts.models import MemberProfile, PersonNumber, RoleAssignment
from accounts.permissions import (
    IsAuthenticatedMember,
    IsGlobalAdmin,
    IsMemberStaff,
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
    HistoryEntrySerializer,
    LogoutResponseSerializer,
    MemberImportResultSerializer,
    MemberMatchSerializer,
    RoleAssignmentSerializer,
    RoleAssignRequestSerializer,
    ScorerGuestSerializer,
    SelfMemberProfileSerializer,
)
from accounts.services import member_import
from accounts.services.guests import (
    claim_guest_profile_by_code,
    create_guest_profile,
    merge_guest_into_profile,
)
from accounts.services.person_numbers import read_number
from accounts.services.phones import normalize_phone
from accounts.services.roles import (
    TIMED_ROLES,
    assign_role,
    member_has_workspace_access,
    member_is_global_admin,
    revoke_role,
)
from core.history import record
from core.models import HistoryEntry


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


class AuthStartView(APIView):
    """Start a sign-in through the main site (spec 007, research R2)."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        operation_id="startSignIn",
        summary="Start signing in with the shared Malay Online Classes account",
        tags=["Auth"],
        parameters=[
            OpenApiParameter("with", str, enum=["google", "email"], required=False),
            OpenApiParameter("next", str, required=False),
            OpenApiParameter("lang", str, enum=list(oidc.LANGS), required=False),
        ],
        responses={302: None},
    )
    def get(self, request: Request) -> HttpResponseRedirect:
        lang = oidc.lang_of(request.query_params.get("lang"))
        with_ = "google" if request.query_params.get("with") == "google" else "email"
        next_ = oidc.safe_next(request.query_params.get("next"))
        request.session[oidc.LANG_SESSION] = lang
        if oidc.provider_config() is None:
            return HttpResponseRedirect(oidc.login_page(lang, "unavailable"))
        return HttpResponseRedirect(oidc.start_url(with_, next_, lang))


class LogoutView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="logoutSession",
        summary="End current authenticated session",
        tags=["Auth"],
        request=None,
        responses={200: LogoutResponseSerializer},
    )
    def post(self, request: Request) -> Response:
        lang = oidc.lang_of(request.session.get(oidc.LANG_SESSION))
        logout(request)
        # the main site asks whether to sign out there too, then returns to the home page (FR-007)
        return Response({"redirect": oidc.logout_url(lang)})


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
    """Staff give the code by hand, so having it is their approval. Guessing is limited."""

    permission_classes = [IsAuthenticatedMember]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "claim_code"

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
        qs = MemberProfile.objects.filter(
            directory_opt_in=True, is_guest_profile=False, deleted_at__isnull=True
        )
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
        guests = MemberProfile.objects.filter(
            is_guest_profile=True, user__isnull=True, deleted_at__isnull=True
        )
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
    permission_classes = [IsMemberStaff]

    @extend_schema(
        operation_id="listAdminMembers",
        summary="List and search member cards (Admin, Organizer, Member manager)",
        tags=["Admin"],
        parameters=[
            OpenApiParameter(name="q", type=str, required=False),
            OpenApiParameter(
                name="kind", type=str, required=False, enum=["all", "member", "guest"]
            ),
            OpenApiParameter(
                name="deleted", type=bool, required=False, description="Recently deleted (Admin)"
            ),
        ],
        responses={200: AdminMemberProfileSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        q = (request.query_params.get("q") or "").strip()
        kind = (request.query_params.get("kind") or "all").strip().lower()
        qs = MemberProfile.objects.prefetch_related("role_assignments").all()
        if request.query_params.get("deleted") in ("1", "true"):
            if not member_is_global_admin(_profile(request)):
                return Response(
                    {"detail": "Only Admins see deleted cards."}, status=status.HTTP_403_FORBIDDEN
                )
            qs = qs.filter(deleted_at__gte=timezone.now() - RESTORE_WINDOW)
        else:
            qs = qs.filter(deleted_at__isnull=True)
        if kind == "member":
            qs = qs.filter(is_guest_profile=False)
        elif kind == "guest":
            qs = qs.filter(is_guest_profile=True)
        if q:
            qs = qs.filter(
                Q(full_name__icontains=q)
                | Q(father_or_spouse_name__icontains=q)
                | Q(village_unit__icontains=q)
                | Q(district__icontains=q)
                | Q(email__icontains=q)
                | Q(phone__icontains=q)
                | Q(claim_code__icontains=q)
                | Q(pk__in=PersonNumber.objects.filter(pk=read_number(q) or 0).values("member_id"))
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


EVENT_SCOPED_ROLES = {
    # Spec 013: limited to one event, an Editor only sends news, which waits for an organizer.
    RoleAssignment.Role.EDITOR,
    RoleAssignment.Role.ORGANIZER,
    RoleAssignment.Role.SCORER,
    RoleAssignment.Role.JUDGE,
}


def _scope_problem(role: str, festival_id: Any) -> str | None:
    """Which roles can be limited to one event; and that event must exist."""
    if role == RoleAssignment.Role.TEAM_MANAGER:
        return "Team managers are chosen on the team's page."
    if role in TIMED_ROLES:
        return "This role is given on the pages of the event."
    if festival_id is None:
        return None
    if role not in EVENT_SCOPED_ROLES:
        return "This role is for the whole site; it cannot be limited to one event."
    from events.models import Festival

    if not Festival.objects.filter(id=festival_id, is_casual_bucket=False).exists():
        return "Event not found."
    return None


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
        problem = _scope_problem(
            serializer.validated_data["role"], serializer.validated_data["scope_festival_id"]
        )
        if problem:
            return Response({"detail": problem}, status=status.HTTP_400_BAD_REQUEST)
        assignment = assign_role(
            member=member,
            role=serializer.validated_data["role"],
            scope_festival_id=serializer.validated_data["scope_festival_id"],
            scope_module_id=serializer.validated_data["scope_module_id"],
        )
        record(
            _profile(request),
            "role.add",
            "member",
            member.pk,
            member.full_name,
            {"role": assignment.role, "event": str(assignment.scope_festival_id or "")},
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
        assignment = get_object_or_404(RoleAssignment.objects.select_related("member"), pk=role_id)
        role, scope, member = assignment.role, assignment.scope_festival_id, assignment.member
        try:
            revoke_role(assignment)
            record(
                _profile(request),
                "role.remove",
                "member",
                member.pk,
                member.full_name,
                {"role": role, "event": str(scope or "")},
            )
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- spec 010: member register --------------------------------------------------------------------

RESTORE_WINDOW = timedelta(days=30)


def _profile(request: Request) -> MemberProfile | None:
    if not request.user or not request.user.is_authenticated:
        return None
    return getattr(request.user, "member_profile", None)


class MemberCheckView(APIView):
    """Cards matching phone, name+DOB, or normalized name+father/village/district."""

    permission_classes = [IsMemberStaff]

    @extend_schema(
        operation_id="checkMemberDuplicates",
        summary=(
            "Find existing cards with the same phone, name and date of birth, "
            "or normalized name with father/spouse name, village/unit, or district"
        ),
        tags=["Admin"],
        parameters=[
            OpenApiParameter(name="phone", type=str, required=False),
            OpenApiParameter(name="name", type=str, required=False),
            OpenApiParameter(name="date_of_birth", type=str, required=False),
            OpenApiParameter(name="father_or_spouse_name", type=str, required=False),
            OpenApiParameter(name="village_unit", type=str, required=False),
            OpenApiParameter(name="district", type=str, required=False),
            OpenApiParameter(name="exclude", type=str, required=False),
        ],
        responses={200: MemberMatchSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        params = request.query_params
        phone = normalize_phone(params.get("phone"))
        name = (params.get("name") or "").strip()
        dob = (params.get("date_of_birth") or "").strip()
        father_k = member_import._key(params.get("father_or_spouse_name"))
        village_k = member_import._key(params.get("village_unit"))
        district_k = member_import._key(params.get("district"))
        name_k = member_import._key(name)

        base_qs = MemberProfile.objects.filter(deleted_at__isnull=True)
        exclude = params.get("exclude")
        if exclude:
            try:
                base_qs = base_qs.exclude(pk=uuid.UUID(exclude))
            except ValueError:
                pass

        match = Q(pk__in=[])
        if phone:
            match |= Q(phone=phone)
        if name and dob:
            try:
                match |= Q(full_name__iexact=name, date_of_birth=date.fromisoformat(dob))
            except ValueError:
                pass
        matched_ids = list(base_qs.filter(match).values_list("id", flat=True)[:5])
        seen_ids = set(matched_ids)

        if len(matched_ids) < 5 and name_k and (father_k or village_k or district_k):
            for cand in base_qs.exclude(pk__in=seen_ids).only(
                "id", "full_name", "father_or_spouse_name", "village_unit", "district"
            ):
                if member_import._key(cand.full_name) != name_k:
                    continue
                if (
                    (father_k and member_import._key(cand.father_or_spouse_name) == father_k)
                    or (village_k and member_import._key(cand.village_unit) == village_k)
                    or (district_k and member_import._key(cand.district) == district_k)
                ):
                    matched_ids.append(cand.id)
                    if len(matched_ids) >= 5:
                        break

        qs = base_qs.filter(pk__in=matched_ids)
        return Response(MemberMatchSerializer(qs[:5], many=True).data)


class AdminMemberDeleteView(APIView):
    permission_classes = [IsMemberStaff]

    @extend_schema(
        operation_id="getMemberCard",
        summary="One member card with its details (member staff)",
        tags=["Admin"],
        responses={200: AdminMemberProfileSerializer},
    )
    def get(self, request: Request, member_id: str) -> Response:
        member = get_object_or_404(
            MemberProfile.objects.prefetch_related("role_assignments"),
            pk=member_id,
            deleted_at__isnull=True,
        )
        return Response(AdminMemberProfileSerializer(member).data)

    @extend_schema(
        operation_id="deleteMemberCard",
        summary="Delete a card not linked to an account (an Admin can restore it for 30 days)",
        tags=["Admin"],
        responses={204: None},
    )
    def delete(self, request: Request, member_id: str) -> Response:
        member = get_object_or_404(MemberProfile, pk=member_id, deleted_at__isnull=True)
        if member.user_id is not None:
            return Response(
                {"detail": "This member has signed in; their card cannot be deleted by staff."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if member.linked_guardians.exists():
            return Response(
                {"detail": "This card belongs to the family of a member who has signed in."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        _keep_final_lists(_profile(request), member)
        member.deleted_at = timezone.now()
        member.version += 1
        member.save(update_fields=["deleted_at", "version", "updated_at"])
        record(_profile(request), "member.delete", "member", member.pk, member.full_name)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminMemberRestoreView(APIView):
    permission_classes = [IsGlobalAdmin]

    @extend_schema(
        operation_id="restoreMemberCard",
        summary="Restore a card deleted in the last 30 days (Admin)",
        tags=["Admin"],
        request=None,
        responses={200: AdminMemberProfileSerializer},
    )
    def post(self, request: Request, member_id: str) -> Response:
        member = get_object_or_404(
            MemberProfile, pk=member_id, deleted_at__gte=timezone.now() - RESTORE_WINDOW
        )
        member.deleted_at = None
        member.version += 1
        member.save(update_fields=["deleted_at", "version", "updated_at"])
        record(_profile(request), "member.restore", "member", member.pk, member.full_name)
        return Response(AdminMemberProfileSerializer(member).data)


class HistoryListView(APIView):
    permission_classes = [IsGlobalAdmin]

    @extend_schema(
        operation_id="listHistory",
        summary="Change history, newest first (Admin)",
        tags=["Admin"],
        parameters=[
            OpenApiParameter(name="target_id", type=str, required=False),
            OpenApiParameter(name="action", type=str, required=False),
        ],
        responses={200: HistoryEntrySerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        qs = HistoryEntry.objects.all()
        if request.query_params.get("target_id"):
            qs = qs.filter(target_id=request.query_params["target_id"])
        if request.query_params.get("action"):
            qs = qs.filter(action__startswith=request.query_params["action"])
        return Response(HistoryEntrySerializer(qs[:200], many=True).data)


def _keep_final_lists(actor: MemberProfile | None, member: MemberProfile) -> None:
    """A card on a locked final list is deleted only by an Admin (ADR 0017)."""
    from events.models import Festival
    from events.services.eligibility import ACTIVE
    from events.services.final_lists import need_unlocked

    own = Q(modules__categories__registrations__member=member)
    team = Q(modules__categories__registrations__team__members__member=member)
    active = Q(modules__categories__registrations__status__in=ACTIVE)
    for festival in Festival.objects.filter(active & (own | team), lists_locked=True).distinct():
        need_unlocked(actor, festival)


def _import_event(request: Request, slug: Any) -> tuple[Any, bool]:
    """Spec 021: the event named for the Entries column, and whether this person may enter."""
    from events.models import Festival
    from events.permissions import can_manage_festival
    from events.services.final_lists import is_locked_for

    if not slug:
        return None, False
    festival = Festival.objects.filter(slug=str(slug), is_casual_bucket=False).first()
    if festival is None:
        return None, False
    profile = _profile(request)
    is_global_mm = (
        profile is not None
        and RoleAssignment.objects.filter(
            member=profile,
            role=RoleAssignment.Role.MEMBER_MANAGER,
            scope_festival_id__isnull=True,
            scope_module_id__isnull=True,
        ).exists()
    )
    allowed = can_manage_festival(profile, festival.id) or is_global_mm
    return festival, allowed and not is_locked_for(profile, festival)


class MemberImportView(APIView):
    """Spec 010 US2: preview or import a sheet of members (nothing is saved on preview)."""

    permission_classes = [IsMemberStaff]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        operation_id="importMembers",
        summary="Preview or import members from an .xlsx or .csv sheet (member staff)",
        tags=["Admin"],
        request={
            "multipart/form-data": {
                "type": "object",
                "properties": {
                    "file": {"type": "string", "format": "binary"},
                    "mode": {"type": "string", "enum": ["preview", "import"]},
                    "on_match": {"type": "string", "enum": ["update", "skip"]},
                    "festival": {
                        "type": "string",
                        "description": "Event slug for the Entries column",
                    },
                },
                "required": ["file"],
            }
        },
        responses={200: MemberImportResultSerializer},
    )
    def post(self, request: Request) -> Response:
        upload = request.FILES.get("file")
        if upload is None:
            return Response(
                {"detail": "Choose a file.", "code": "no_file"}, status=status.HTTP_400_BAD_REQUEST
            )
        mode = request.data.get("mode", "preview")
        on_match = "skip" if request.data.get("on_match") == "skip" else "update"
        if upload.size and upload.size > member_import.MAX_BYTES:
            return Response(
                {"detail": "The file is too big.", "code": "too_big"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        festival, entries_allowed = _import_event(request, request.data.get("festival"))
        try:
            sheet = member_import.read_sheet(upload.name, upload.read())
            result = member_import.preview(sheet, on_match, festival, entries_allowed)
        except member_import.ImportFileError as exc:
            return Response(
                {"detail": exc.code, "code": exc.code, **exc.params},
                status=status.HTTP_400_BAD_REQUEST,
            )
        saved = mode == "import"
        if saved:
            member_import.save(result, _profile(request), upload.name[:200])
        return Response(result.as_dict(saved))


class MemberImportSampleView(APIView):
    permission_classes = [IsMemberStaff]

    @extend_schema(
        operation_id="memberImportSample",
        summary="The sample sheet for importing members (.xlsx)",
        tags=["Admin"],
        parameters=[
            OpenApiParameter(
                "event", str, description="Event slug: adds the Entries column and entry names"
            )
        ],
        responses={
            (200, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"): bytes
        },
    )
    def get(self, request: Request) -> HttpResponse:
        festival, _ = _import_event(request, request.query_params.get("event"))
        response = HttpResponse(
            member_import.sample_workbook(festival),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="members-sample.xlsx"'
        return response
