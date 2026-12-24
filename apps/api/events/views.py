"""REST API views for Festivals, Modules, Categories, Registrations, Fixtures, Matches & Casual."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime
from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import MemberProfile, RoleAssignment
from accounts.permissions import IsAuthenticatedMember
from core.history import diff, record
from events.models import (
    ActivityModule,
    ActivityType,
    DirectPodiumHeat,
    Draw,
    EventAward,
    EventCategory,
    EventInfo,
    EventNotice,
    EventRegistration,
    Festival,
    Follow,
    JudgeScore,
    Match,
    MatchFollow,
    PerformanceEntry,
    PushSubscription,
    RegistrationRequest,
    Team,
    TeamMember,
)
from events.permissions import (
    can_edit_event_info,
    can_edit_match,
    can_enter_people,
    can_enter_places,
    can_judge_module,
    can_keep_stage,
    can_manage_festival,
    can_post_notice,
    can_score_module,
    can_view_festival,
    event_admin_phase,
    has_control,
    is_global_admin,
    is_global_admin_or_organizer,
)
from events.serializers import (
    ActivityModuleSerializer,
    BracketLockedErrorSerializer,
    BulkEntryRequestSerializer,
    BulkEntryResultSerializer,
    CallingQueueConfigSerializer,
    CallingQueueResponseSerializer,
    CasualMatchCreateSerializer,
    CategoryCulturalResultsSerializer,
    CategoryDetailSerializer,
    CategoryPodiumPullSerializer,
    CategoryWinnersSerializer,
    CombineCategoriesResultSerializer,
    CombineCategoriesSerializer,
    CurrentFestivalSerializer,
    DirectPodiumHeatAdvanceSerializer,
    DirectPodiumHeatCreateOrGenerateSerializer,
    DirectPodiumHeatListResponseSerializer,
    DirectPodiumHeatSerializer,
    DirectPodiumHeatUpdateSerializer,
    EventAwardSerializer,
    EventAwardsPageSerializer,
    EventCategorySerializer,
    EventDashboardSerializer,
    EventInfoSerializer,
    EventNoticeListSerializer,
    EventNoticeSerializer,
    EventNoticeWriteSerializer,
    EventRegistrationCreateSerializer,
    EventRegistrationPublicSerializer,
    EventRegistrationStaffSerializer,
    EventRegistrationUpdateSerializer,
    FestivalDetailSerializer,
    FestivalListSerializer,
    FestivalSectionsSerializer,
    FixtureGenerateRequestSerializer,
    FollowChangeSerializer,
    FollowStateSerializer,
    GameRankingSerializer,
    HomeSerializer,
    InningsFiguresSerializer,
    InningsStatsPageSerializer,
    JoinCheckSerializer,
    JudgeScoreSerializer,
    JudgeScoreUpsertSerializer,
    JudgeSheetResponseSerializer,
    LiveFeedSerializer,
    MakeCurrentSerializer,
    ManualMatchCreateSerializer,
    MatchLiveSerializer,
    MatchPublicSerializer,
    MatchScorecardSerializer,
    MatchUpdateSerializer,
    MemberMedalsSerializer,
    MyEntrySerializer,
    OfflineBundleSerializer,
    PairEntryResultSerializer,
    PairEntrySerializer,
    PerformanceEntrySerializer,
    PerformanceEntryWriteSerializer,
    PerformanceStageStatusResponseSerializer,
    PerformanceStageStatusSerializer,
    PopulateLineupResponseSerializer,
    PublishWinnersRequestSerializer,
    PushKeySerializer,
    PushResultSerializer,
    PushSubscribeSerializer,
    PushUnsubscribeSerializer,
    QuickPodiumResponseSerializer,
    QuickPodiumWriteSerializer,
    RankingsSerializer,
    ScoringHoldSerializer,
    ScoringTakeSerializer,
    SetActivitiesSerializer,
    SetGroupsSerializer,
    SetupResultSerializer,
    StageListFilledSerializer,
    StandingsRowSerializer,
    UnpublishWinnersResponseSerializer,
    WinnersPageSerializer,
    WorkAssignmentsResponseSerializer,
)
from events.serializers_news import NewsPostSerializer
from events.services import (
    category_modules,
    draws,
    eligibility,
    innings_stats,
    match_rules,
    match_steps,
    needs,
    news,
    push,
    scoring_jobs,
    setup,
    volunteer_work,
    volunteers,
)
from events.services import innings as innings_svc
from events.services import intake as intake_svc
from events.services import nominations as nominations_svc
from events.services.brackets import (
    NextMatchDecidedError,
    RegenerationBlockedError,
    RegenerationConfirmationRequiredError,
    advance_knockout_winner,
    assert_can_clear_match_result,
    clear_knockout_advance,
    generate_knockout_bracket,
    generate_round_robin_schedule,
    needs_winner,
)
from events.services.caps import (
    ACTIVE_STATUSES,
    CapError,
    assert_ready_to_open,
    evaluate_member_combined_caps,
)
from events.services.casual import create_casual_match, get_or_create_casual_festival
from events.services.cultural import (
    WINNERS_PUBLISHED_LOCK_MESSAGE,
    CallingQueueError,
    bring_entries_to_stage,
    build_cultural_results_summary,
    calling_queue_live_slots,
    configure_calling_queue,
    populate_category_lineup,
    publish_category_winners,
    recompute_module_scores,
    recompute_performance_score,
    unpublish_category_winners,
    update_performance_stage_status,
)
from events.services.current import (
    current_festival,
    live_counts,
    sections_of,
    set_current,
    today,
)
from events.services.direct_podium import (
    DirectPodiumError,
    advance_podium_heats,
    create_podium_heat,
    delete_podium_heat,
    generate_balanced_heats,
    update_podium_heat,
)
from events.services.final_lists import is_day_work, need_unlocked
from events.services.library import find_activity, module_values
from events.services.live import _MATCH_RELATED, cached_feed, match_item, notice_item
from events.services.live_guard import LiveGuardError, assert_activity_editable
from events.services.live_score import live_summary
from events.services.loading import with_groups, with_numbers
from events.services.participant_sheet import has_active_registration_conflict
from events.services.rally import may_go_live
from events.services.schedule import mark_linked_blocks_completed
from events.services.standings import compute_category_standings
from events.services.stats import ranking_for
from events.services.stats import rankings as stats_rankings
from events.services.team_entries import card_for_team_name
from events.services.templates import (
    validate_and_normalize_score_payload,
    validate_criterion_scores,
)
from events.services.winners import (
    PodiumError,
    all_winners,
    category_podium,
    clear_quick_podium,
    festival_winners,
    latest_winners,
    member_medals,
    save_quick_podium,
)
from events.services.winners import _place as _podium_place

# Spec 032 FR-040: changes to limits and dates say who made them and when.
FESTIVAL_RULE_FIELDS = (
    "organizer_name",
    "organizer_name_hi",
    "max_sports_per_person",
    "max_cultural_per_person",
    "max_total_per_person",
    "entries_open_at",
    "entries_close_at",
    "public_intake_open",
    "lists_locked",
)
MODULE_RULE_FIELDS = (
    "kind",
    "entries_close_at",
    "counts_toward_cap",
    "on_entry_form",
)


def _record_rule_changes(
    actor: MemberProfile | None,
    action: str,
    target_type: str,
    target: Festival | ActivityModule,
    before: dict[str, Any],
    after: dict[str, Any],
) -> None:
    changes = diff(before, after)
    if not changes:
        return
    label = target.display_title if isinstance(target, Festival) else target.display_name
    record(actor, action, target_type, target.pk, label, changes)


def _request_profile(request: Request) -> MemberProfile | None:
    if not request.user or not request.user.is_authenticated:
        return None
    return getattr(request.user, "member_profile", None)


class FestivalListCreateView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="listFestivals",
        summary="List formal festivals (published only; include_drafts for Admin/Organizer)",
        tags=["Events"],
        parameters=[
            OpenApiParameter(name="include_drafts", type=bool, required=False),
        ],
        responses={200: FestivalListSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        profile = _request_profile(request)
        include_drafts = str(request.query_params.get("include_drafts", "")).lower() in (
            "1",
            "true",
            "yes",
        )
        qs = Festival.objects.filter(is_casual_bucket=False).select_related("event_type")
        if include_drafts and profile is not None:
            if is_global_admin_or_organizer(profile):
                pass
            else:
                managed_ids = RoleAssignment.objects.filter(
                    member=profile,
                    role__in=[
                        RoleAssignment.Role.ADMIN,
                        RoleAssignment.Role.ORGANIZER,
                    ],
                ).values_list("scope_festival_id", flat=True)
                qs = qs.filter(Q(is_published=True) | Q(id__in=managed_ids))
        else:
            qs = qs.filter(is_published=True)
        qs = qs.prefetch_related("modules")
        return Response(FestivalListSerializer(qs, many=True).data)

    @extend_schema(
        operation_id="createFestival",
        summary="Create a new formal festival (Global Admin or Organizer)",
        tags=["Events"],
        request=FestivalListSerializer,
        responses={201: FestivalDetailSerializer},
    )
    def post(self, request: Request) -> Response:
        profile = _request_profile(request)
        if not is_global_admin_or_organizer(profile):
            return Response(
                {"detail": "Only global Admins or Organizers can create festivals."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = FestivalListSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        festival = serializer.save(created_by=profile, is_casual_bucket=False, lists_locked=False)
        return Response(FestivalDetailSerializer(festival).data, status=status.HTTP_201_CREATED)


class FestivalDetailView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getFestivalDetail",
        summary="Retrieve festival details and nested modules",
        tags=["Events"],
        responses={200: FestivalDetailSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(
            Festival.objects.prefetch_related(
                Prefetch(
                    "modules",
                    queryset=with_groups(ActivityModule.objects.all()),
                )
            ),
            slug=slug,
        )
        if not can_view_festival(_request_profile(request), festival):
            return Response({"detail": "Festival not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(FestivalDetailSerializer(festival).data)

    @extend_schema(
        operation_id="updateFestival",
        summary="Update festival metadata, status, or publish visibility",
        tags=["Events"],
        request=FestivalListSerializer,
        responses={200: FestivalDetailSerializer},
    )
    def patch(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug)
        profile = _request_profile(request)
        if not can_manage_festival(profile, festival.id):
            return Response(
                {"detail": "You do not have permission to manage this festival."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = FestivalListSerializer(festival, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data
        prev_status = festival.status

        has_pub = "is_published" in validated
        has_status = "status" in validated
        has_intake = "public_intake_open" in validated
        if validated.get("lists_locked", festival.lists_locked) != festival.lists_locked:
            if not is_global_admin(profile):
                return Response(
                    {"code": "admins_only", "detail": "Only Admins lock or open the final lists."},
                    status=status.HTTP_403_FORBIDDEN,
                )
        next_pub = validated.get("is_published", festival.is_published)
        next_status = validated.get("status", prev_status)
        next_intake = validated.get("public_intake_open", festival.public_intake_open)

        if festival.is_practice and (next_pub or next_intake):
            return Response(
                {"code": "practice_hidden", "detail": "The practice event always stays hidden."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if festival.is_casual_bucket and (
            (has_intake and next_intake)
            or (has_status and next_status == Festival.Status.OPEN_FOR_REGISTRATION)
        ):
            return Response(
                {
                    "code": "casual_bucket_forbidden",
                    "detail": "Public digitization cannot be opened on the casual matches bucket.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if prev_status in (Festival.Status.COMPLETED, Festival.Status.ARCHIVED) and (
            (has_intake and next_intake)
            or (has_status and next_status == Festival.Status.OPEN_FOR_REGISTRATION)
        ):
            return Response(
                {
                    "code": "invalid_registration_transition",
                    "detail": "Cannot reopen digitization for a completed or archived festival.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        extra_save: dict[str, Any] = {}
        if has_pub and not next_pub:
            extra_save["public_intake_open"] = False
            if not has_status and next_status == Festival.Status.OPEN_FOR_REGISTRATION:
                extra_save["status"] = Festival.Status.DRAFT
        elif has_status and next_status == Festival.Status.OPEN_FOR_REGISTRATION:
            if not has_intake:
                extra_save["public_intake_open"] = True
        elif has_status and next_status in (
            Festival.Status.DRAFT,
            Festival.Status.REGISTRATION_CLOSED,
            Festival.Status.COMPLETED,
            Festival.Status.ARCHIVED,
        ):
            if not has_intake:
                extra_save["public_intake_open"] = False
        elif has_intake and not next_intake:
            if not has_status and next_status == Festival.Status.OPEN_FOR_REGISTRATION:
                extra_save["status"] = Festival.Status.REGISTRATION_CLOSED
        elif has_intake and next_intake:
            if not has_status and next_status in (
                Festival.Status.DRAFT,
                Festival.Status.REGISTRATION_CLOSED,
            ):
                extra_save["status"] = Festival.Status.OPEN_FOR_REGISTRATION

        opens = (
            extra_save.get("public_intake_open", next_intake) and not festival.public_intake_open
        )
        if opens:
            try:
                assert_ready_to_open(festival)
            except CapError as exc:
                return Response(exc.to_payload(), status=exc.http_status)

        before = {f: getattr(festival, f) for f in FESTIVAL_RULE_FIELDS}
        with transaction.atomic():
            festival = serializer.save(version=festival.version + 1, **extra_save)
            _record_rule_changes(
                profile,
                "festival.settings_changed",
                "festival",
                festival,
                before,
                {f: getattr(festival, f) for f in FESTIVAL_RULE_FIELDS},
            )
        return Response(FestivalDetailSerializer(festival).data)


class FestivalOfflineBundleView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getFestivalOfflineBundle",
        summary="Download privacy-safe festival tree for offline viewing and scoring",
        tags=["Events"],
        responses={200: OfflineBundleSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug)
        if not can_view_festival(_request_profile(request), festival):
            return Response({"detail": "Festival not found."}, status=status.HTTP_404_NOT_FOUND)

        modules = list(with_groups(festival.modules.all()))
        categories = list(with_numbers(EventCategory.objects.filter(module__festival=festival)))
        registrations = list(
            EventRegistration.objects.filter(category__module__festival=festival)
            .select_related("member", "team__lasting_team__game", "category__module")
            .prefetch_related("team__members__member", "performance_entries__category")
        )
        matches = list(
            Match.objects.filter(category__module__festival=festival)
            .select_related(
                "category__module__festival",
                "side_a_registration__member",
                "side_a_registration__team",
                "side_b_registration__member",
                "side_b_registration__team",
                "winner_registration__member",
                "winner_registration__team",
            )
            .order_by("round_number", "bracket_position", "-updated_at")
        )
        performances = list(
            PerformanceEntry.objects.filter(category__module__festival=festival)
            .select_related(
                "category__module__festival",
                "registration__member",
                "registration__team",
            )
            .prefetch_related("judge_scores")
            .order_by("order_number", "created_at")
        )

        profile = _request_profile(request)
        if profile is not None and can_manage_festival(profile, festival.id):
            judge_scores = list(
                JudgeScore.objects.filter(
                    entry__category__module__festival=festival
                ).select_related("entry")
            )
        elif profile is not None:
            judge_scores = list(
                JudgeScore.objects.filter(
                    entry__category__module__festival=festival,
                    judge_member=profile,
                ).select_related("entry")
            )
        else:
            judge_scores = []

        # Spec 030 (C1 privacy gate): podium_heats (with staff notes) and unpublished
        # category_podiums are emitted strictly for modules where caller satisfies can_score_module.
        scorable_mod_ids = (
            {m.id for m in modules if can_score_module(profile, m)}
            if profile is not None
            else set()
        )
        # A race that is this person's job (ADR 0021).
        own_races = scoring_jobs.items_of(profile, festival) if profile is not None else set()
        podium_heats = list(
            DirectPodiumHeat.objects.filter(
                Q(category__module_id__in=scorable_mod_ids) | Q(category_id__in=own_races)
            ).order_by("round_number", "heat_number", "created_at")
        )
        podium_cats = list(
            EventCategory.objects.filter(module__festival=festival)
            .filter(
                Q(winners_published=True) | Q(module_id__in=scorable_mod_ids) | Q(pk__in=own_races)
            )
            .prefetch_related(
                "manual_podium__registration__member",
                "manual_podium__registration__team",
            )
        )
        category_podiums = []
        for cat in podium_cats:
            manual_rows = list(cat.manual_podium.all())
            if not manual_rows and not cat.winners_published:
                continue
            category_podiums.append(
                {
                    "category_id": cat.id,
                    "winners_published": cat.winners_published,
                    "winners_published_at": cat.winners_published_at,
                    "version": cat.version,
                    "field_updated_at": dict(cat.field_updated_at or {}),
                    "updated_at": cat.updated_at,
                    "podium_places": [
                        p
                        for r in sorted(manual_rows, key=lambda x: (x.rank, x.created_at))
                        if (
                            p := _podium_place(
                                r.rank, r.registration, request, result_note=r.result_note
                            )
                        )
                    ],
                }
            )

        return Response(
            {
                "downloaded_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "festival": FestivalListSerializer(festival).data,
                "modules": ActivityModuleSerializer(
                    modules,
                    many=True,
                    context={"request": request, "scorable_module_ids": scorable_mod_ids},
                ).data,
                "categories": EventCategorySerializer(
                    categories,
                    many=True,
                    context={"request": request, "scorable_module_ids": scorable_mod_ids},
                ).data,
                "registrations": EventRegistrationPublicSerializer(
                    registrations, many=True, context={"request": request}
                ).data,
                "matches": MatchPublicSerializer(
                    matches, many=True, context={"request": request}
                ).data,
                "performances": PerformanceEntrySerializer(
                    performances, many=True, context={"request": request}
                ).data,
                "judge_scores": JudgeScoreSerializer(judge_scores, many=True).data,
                "podium_heats": DirectPodiumHeatSerializer(podium_heats, many=True).data,
                "category_podiums": CategoryPodiumPullSerializer(category_podiums, many=True).data,
            }
        )


class FestivalModuleCreateView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="createFestivalModule",
        summary="Add a game module to a festival (from starter preset or custom template config)",
        tags=["Events"],
        request=ActivityModuleSerializer,
        responses={201: ActivityModuleSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug)
        profile = _request_profile(request)
        if not can_manage_festival(profile, festival.id):
            return Response(
                {"detail": "You do not have permission to add modules to this festival."},
                status=status.HTTP_403_FORBIDDEN,
            )

        data = dict(request.data)
        activity = None
        activity_id = data.pop("activity_type_id", None)
        if activity_id:
            activity = ActivityType.objects.filter(pk=activity_id).first()
            if activity is None:
                return Response(
                    {"detail": "Activity not found."}, status=status.HTTP_400_BAD_REQUEST
                )
        elif data.get("preset_key"):
            activity = find_activity(str(data["preset_key"]))
        if activity is not None:
            # FR-003: the event keeps its own copy of the rules.
            copied = module_values(activity)
            if isinstance(data.get("template_config"), dict):
                copied["template_config"].update(data["template_config"])
                data.pop("template_config")
            for field, value in copied.items():
                data.setdefault(field, value)

        serializer = ActivityModuleSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        serializer.validated_data.pop("preset_key", None)
        with transaction.atomic():
            module = serializer.save(festival=festival, activity_type=activity)
            setup.ensure_fun_group(module)
        return Response(ActivityModuleSerializer(module).data, status=status.HTTP_201_CREATED)


class FestivalModuleDetailView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getFestivalModuleDetail",
        summary="Retrieve a module and its categories inside a festival",
        tags=["Events"],
        responses={200: ActivityModuleSerializer},
    )
    def get(self, request: Request, slug: str, module_slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug)
        if not can_view_festival(_request_profile(request), festival):
            return Response({"detail": "Festival not found."}, status=status.HTTP_404_NOT_FOUND)
        module = get_object_or_404(
            ActivityModule.objects.select_related(
                "activity_type", "festival__info"
            ).prefetch_related("categories"),
            festival=festival,
            slug=module_slug,
        )
        return Response(ActivityModuleSerializer(module, context={"request": request}).data)


class ModuleDetailUpdateDeleteView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="updateModule",
        summary="Update module configuration, rules summary, or display order",
        tags=["Events"],
        request=ActivityModuleSerializer,
        responses={200: ActivityModuleSerializer},
    )
    def patch(self, request: Request, module_id: str) -> Response:
        module = get_object_or_404(ActivityModule.objects.select_related("festival"), pk=module_id)
        profile = _request_profile(request)
        if not can_manage_festival(profile, module.festival_id):
            return Response(
                {"detail": "You do not have permission to edit this module."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = ActivityModuleSerializer(module, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.validated_data.pop("preset_key", None)
        serializer.validated_data.pop("activity_type_id", None)
        with transaction.atomic():
            before = {f: getattr(module, f) for f in MODULE_RULE_FIELDS}
            module = serializer.save(version=module.version + 1)
            setup.ensure_fun_group(module)
            _record_rule_changes(
                profile,
                "module.settings_changed",
                "module",
                module,
                before,
                {f: getattr(module, f) for f in MODULE_RULE_FIELDS},
            )
        if module.template_type == ActivityModule.TemplateType.JUDGE_RUBRIC:
            recompute_module_scores(module)
        return Response(ActivityModuleSerializer(module, context={"request": request}).data)

    @extend_schema(
        operation_id="deleteModule",
        summary="Delete a game unless a match was played or a performance recorded",
        tags=["Events"],
        responses={204: None},
    )
    def delete(self, request: Request, module_id: str) -> Response:
        module = get_object_or_404(ActivityModule, pk=module_id)
        if not can_manage_festival(_request_profile(request), module.festival_id):
            return Response(
                {"detail": "You do not have permission to delete this module."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if EventRegistration.objects.filter(
            category__module=module, status__in=ACTIVE_STATUSES
        ).exists():
            need_unlocked(_request_profile(request), module.festival)
        # Spec 021: a bracket that was only drawn (no match started) goes with the game.
        played = Match.objects.filter(category__module=module).exclude(
            status__in=[Match.Status.SCHEDULED, Match.Status.CANCELLED]
        )
        if played.exists():
            return Response(
                {
                    "detail": "Cannot delete a game that already has played matches.",
                    "code": "played",
                },
                status=status.HTTP_409_CONFLICT,
            )
        if PerformanceEntry.objects.filter(category__module=module).exists():
            return Response(
                {"detail": "Cannot delete a module that already has performance entries."},
                status=status.HTTP_409_CONFLICT,
            )
        module.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ModuleCategoryCreateView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="createEventCategory",
        summary="Create an EventCategory under an ActivityModule",
        tags=["Events"],
        request=EventCategorySerializer,
        responses={201: EventCategorySerializer},
    )
    def post(self, request: Request, module_id: str) -> Response:
        module = get_object_or_404(ActivityModule, pk=module_id)
        if not can_manage_festival(_request_profile(request), module.festival_id):
            return Response(
                {"detail": "You do not have permission to add categories to this module."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = EventCategorySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category = serializer.save(module=module)
        return Response(EventCategorySerializer(category).data, status=status.HTTP_201_CREATED)


class CategoryDetailView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getEventCategoryDetail",
        summary="Retrieve category details, privacy-safe registrations, matches, and standings",
        tags=["Events"],
        responses={200: CategoryDetailSerializer},
    )
    def get(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"),
            pk=category_id,
        )
        if not can_view_festival(_request_profile(request), category.module.festival):
            return Response({"detail": "Category not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(CategoryDetailSerializer(category, context={"request": request}).data)

    @extend_schema(
        operation_id="updateEventCategory",
        summary="Update category settings or registration open state",
        tags=["Events"],
        request=EventCategorySerializer,
        responses={200: EventCategorySerializer},
    )
    def patch(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(EventCategory.objects.select_related("module"), pk=category_id)
        if not can_manage_festival(_request_profile(request), category.module.festival_id):
            return Response(
                {"detail": "You do not have permission to edit this category."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = EventCategorySerializer(category, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        category = serializer.save(version=category.version + 1)
        return Response(EventCategorySerializer(category).data)

    @extend_schema(
        operation_id="deleteEventCategory",
        summary="Delete an empty category/list from an activity",
        tags=["Events"],
        responses={204: None},
    )
    def delete(self, request: Request, category_id: str) -> Response:
        profile = _request_profile(request)
        if profile is None:
            return Response(
                {"detail": "Authentication required."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"),
            pk=category_id,
        )
        module = category.module
        if not can_manage_festival(profile, module.festival_id):
            return Response(
                {"detail": "You do not have permission to delete this category."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if module.live_status in (
            ActivityModule.LiveStatus.LIVE,
            ActivityModule.LiveStatus.COMPLETED,
        ):
            return Response(
                {
                    "code": "activity_live_locked",
                    "detail": "Cannot delete a list while this activity is live or completed.",
                },
                status=status.HTTP_409_CONFLICT,
            )
        if EventRegistration.objects.filter(category=category, status__in=ACTIVE_STATUSES).exists():
            return Response(
                {
                    "code": "has_entries",
                    "detail": "Cannot delete a list that already has participants.",
                },
                status=status.HTTP_409_CONFLICT,
            )
        if (
            Match.objects.filter(category=category).exists()
            or Draw.objects.filter(category=category, state=Draw.State.LOCKED).exists()
        ):
            return Response(
                {
                    "code": "has_matches",
                    "detail": "Cannot delete a list that already has matches or a locked draw.",
                },
                status=status.HTTP_409_CONFLICT,
            )
        if PerformanceEntry.objects.filter(category=category).exists():
            return Response(
                {
                    "code": "has_performances",
                    "detail": "Cannot delete a list that already has performance entries.",
                },
                status=status.HTTP_409_CONFLICT,
            )
        cat_id_str = str(category.id)
        has_waiting = any(
            isinstance(item, dict) and str(item.get("category_id") or "") == cat_id_str
            for items in RegistrationRequest.objects.filter(
                festival_id=module.festival_id,
                status=RegistrationRequest.Status.WAITING,
            ).values_list("items", flat=True)
            for item in (items or [])
        )
        if has_waiting:
            return Response(
                {
                    "code": "has_waiting_requests",
                    "detail": "Cannot delete a list that has entries waiting for review.",
                },
                status=status.HTTP_409_CONFLICT,
            )

        cat_name = category.display_name
        category.delete()
        record(
            profile,
            "event.category.deleted",
            "module",
            module.pk,
            module.display_name,
            {"category_id": cat_id_str, "category_name": cat_name},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class CategoryRegistrationListCreateView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="listCategoryRegistrations",
        summary="List participant/team registrations in a category (staff also receive notes)",
        tags=["Events"],
        responses={200: EventRegistrationStaffSerializer(many=True)},
    )
    def get(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"), pk=category_id
        )
        profile = _request_profile(request)
        if not can_view_festival(profile, category.module.festival):
            return Response({"detail": "Category not found."}, status=status.HTTP_404_NOT_FOUND)
        qs = list(
            category.registrations.select_related("member", "team").prefetch_related(
                "team__members__member"
            )
        )
        data = EventRegistrationPublicSerializer(qs, many=True, context={"request": request}).data
        if profile is not None and can_enter_people(profile, category.module):
            return Response(
                [{**item, "notes": reg.notes} for item, reg in zip(data, qs, strict=True)]
            )
        return Response(data)

    @extend_schema(
        operation_id="createCategoryRegistration",
        summary="Register a Member (Solo) or Team (Doubles/Team) in a category",
        tags=["Events"],
        request=EventRegistrationCreateSerializer,
        responses={201: EventRegistrationStaffSerializer},
    )
    @transaction.atomic
    def post(self, request: Request, category_id: str) -> Response:
        profile = _request_profile(request)
        if profile is None:
            return Response(
                {"detail": "Authentication required."}, status=status.HTTP_401_UNAUTHORIZED
            )
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"), pk=category_id
        )
        # Spec 032 FR-019: like the public form, so two people cannot take the last place.
        Festival.objects.select_for_update().filter(pk=category.module.festival_id).first()
        is_staff_scorer = can_enter_people(profile, category.module)
        if can_view_festival(profile, category.module.festival):
            need_unlocked(profile, category.module.festival)

        if not is_staff_scorer:
            if not category.module.festival.is_published:
                return Response({"detail": "Category not found."}, status=status.HTTP_404_NOT_FOUND)
            # Spec 011 Part B: entries must be open, and a member joining alone must fit.
            check = eligibility.join_check(profile, category)
            if check["state"] == "joined":
                return Response({"detail": "already_joined"}, status=status.HTTP_409_CONFLICT)
            if (
                check["state"] in ("open", "not_fit")
                and not category.module.festival.is_casual_bucket
            ):
                cap = evaluate_member_combined_caps(
                    category.module.festival, profile, [category.module]
                )
                if not cap["ok"]:
                    violation = cap["violations"][0]
                    return Response(
                        {
                            "code": "entry_limit_exceeded",
                            "detail": "entry_limit_exceeded",
                            **violation,
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            if check["state"] != "open":
                code = check["state"]
                return Response(
                    {"detail": code, "problems": check["problems"]},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        serializer = EventRegistrationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        reg_status = (
            data.get("status", EventRegistration.Status.REGISTERED)
            if is_staff_scorer
            else EventRegistration.Status.REGISTERED
        )
        seed_number = data.get("seed_number") if is_staff_scorer else None
        can_override_cap = can_manage_festival(profile, category.module.festival_id)
        if is_staff_scorer and bool(data.get("override_cap", False)) and not can_override_cap:
            return Response(
                {
                    "code": "override_cap_forbidden",
                    "detail": "Only Festival Organizers or Admins can override entry limits.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        override_cap = bool(data.get("override_cap", False)) and can_override_cap
        performance_title = str(data.get("performance_title") or "").strip()[:200]
        notes = str(data.get("notes") or "").strip()[:500] if is_staff_scorer else ""
        now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        initial_ts = {"status": now_iso, **({"notes": now_iso} if notes else {})}
        overridden_entries: list[dict[str, Any]] = []
        warnings: list[dict[str, Any]] = []
        custom_responses: dict[str, str] = {}
        rules_accepted_at: datetime | None = None
        if not is_staff_scorer:
            # Spec 028 (FR-010): a member joining answers the same questions as the public form.
            try:
                custom_responses, rules_accepted, _ = intake_svc.validate_module_intake_extras(
                    category.module, data, now_iso=now_iso
                )
            except intake_svc.IntakeError as exc:
                return Response(
                    {"code": exc.code, "detail": exc.code, **exc.params},
                    status=exc.http_status,
                )
            rules_accepted_at = timezone.now() if rules_accepted else None

        try:
            with transaction.atomic():
                if category.entry_type == EventCategory.EntryType.SOLO or (
                    category.entry_type == EventCategory.EntryType.DOUBLES
                    and data.get("needs_partner")
                ):
                    target_member_id = data.get("member_id") or profile.id
                    if not is_staff_scorer and target_member_id != profile.id:
                        return Response(
                            {"detail": "You can only enter yourself in Solo categories."},
                            status=status.HTTP_403_FORBIDDEN,
                        )
                    target_member = get_object_or_404(MemberProfile, pk=target_member_id)
                    if (
                        TeamMember.objects.filter(
                            team__category=category,
                            team__registrations__status__in=[
                                EventRegistration.Status.REGISTERED,
                                EventRegistration.Status.CHECKED_IN,
                            ],
                            member=target_member,
                        ).exists()
                        or EventRegistration.objects.filter(
                            category=category,
                            member=target_member,
                            status__in=[
                                EventRegistration.Status.REGISTERED,
                                EventRegistration.Status.CHECKED_IN,
                            ],
                        ).exists()
                    ):
                        return Response(
                            {
                                "code": "already_entered",
                                "detail": "This participant is already in this list.",
                            },
                            status=status.HTTP_409_CONFLICT,
                        )
                    if (
                        is_staff_scorer
                        and reg_status
                        in (
                            EventRegistration.Status.REGISTERED,
                            EventRegistration.Status.CHECKED_IN,
                        )
                        and not category.module.festival.is_casual_bucket
                    ):
                        cap = evaluate_member_combined_caps(
                            category.module.festival, target_member, [category.module]
                        )
                        if not cap["ok"]:
                            if not override_cap:
                                return Response(
                                    {
                                        "code": "entry_limit_exceeded",
                                        "detail": "entry_limit_exceeded",
                                        "member_id": str(target_member.id),
                                        **cap["violations"][0],
                                    },
                                    status=status.HTTP_409_CONFLICT,
                                )
                            overridden_entries.append(
                                {
                                    "member_id": str(target_member.id),
                                    "violations": cap["violations"],
                                }
                            )
                    registration = EventRegistration.objects.create(
                        category=category,
                        member=target_member,
                        status=reg_status,
                        seed_number=seed_number,
                        performance_title=performance_title,
                        needs_partner=bool(
                            category.entry_type == EventCategory.EntryType.DOUBLES
                            and data.get("needs_partner")
                        ),
                        requested_partner_name=str(
                            data.get("requested_partner_name") or ""
                        ).strip()[:150],
                        notes=notes,
                        custom_intake_responses=custom_responses,
                        rules_declaration_accepted_at=rules_accepted_at,
                        registered_by=profile,
                        version=1,
                        field_updated_at=initial_ts,
                    )
                else:
                    team_name = str(data.get("team_name") or "").strip()
                    if not team_name:
                        return Response(
                            {"detail": "team_name is required for Doubles/Team categories."},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    teammates = list(data.get("teammates") or [])
                    if not is_staff_scorer:
                        # Always include the registering member if not already in teammates
                        if not any(tm.get("member_id") == profile.id for tm in teammates):
                            teammates.insert(0, {"member_id": profile.id, "role_label": "Captain"})
                    tm_member_ids = [tm["member_id"] for tm in teammates if tm.get("member_id")]
                    if tm_member_ids and (
                        TeamMember.objects.filter(
                            team__category=category,
                            team__registrations__status__in=[
                                EventRegistration.Status.REGISTERED,
                                EventRegistration.Status.CHECKED_IN,
                            ],
                            member_id__in=tm_member_ids,
                        ).exists()
                        or EventRegistration.objects.filter(
                            category=category,
                            member_id__in=tm_member_ids,
                            status__in=[
                                EventRegistration.Status.REGISTERED,
                                EventRegistration.Status.CHECKED_IN,
                            ],
                        ).exists()
                    ):
                        return Response(
                            {
                                "code": "already_entered",
                                "detail": "One of the selected players is already in this list.",
                            },
                            status=status.HTTP_409_CONFLICT,
                        )
                    resolved_teammates: list[tuple[MemberProfile | None, str, str]] = []
                    seen_checked_ids: set[uuid.UUID] = set()
                    for tm in teammates:
                        tm_member_id = tm.get("member_id")
                        tm_guest_name = str(tm.get("guest_name") or "").strip()
                        tm_role = str(tm.get("role_label") or "").strip()
                        tm_member = None
                        if tm_member_id:
                            if is_staff_scorer or tm_member_id == profile.id:
                                tm_member = get_object_or_404(MemberProfile, pk=tm_member_id)
                            else:
                                tm_member = MemberProfile.objects.filter(
                                    pk=tm_member_id, directory_opt_in=True
                                ).first()
                                if tm_member is None:
                                    raise DjangoValidationError(
                                        "Selected teammate is not opted into the Directory."
                                    )
                        if tm_member is None and not tm_guest_name:
                            continue
                        if (
                            tm_member is not None
                            and tm_member.id not in seen_checked_ids
                            and reg_status
                            in (
                                EventRegistration.Status.REGISTERED,
                                EventRegistration.Status.CHECKED_IN,
                            )
                            and not category.module.festival.is_casual_bucket
                        ):
                            seen_checked_ids.add(tm_member.id)
                            cap = evaluate_member_combined_caps(
                                category.module.festival, tm_member, [category.module]
                            )
                            if not cap["ok"]:
                                if not override_cap:
                                    return Response(
                                        {
                                            "code": "entry_limit_exceeded",
                                            "detail": "entry_limit_exceeded",
                                            "member_id": str(tm_member.id),
                                            **cap["violations"][0],
                                        },
                                        status=status.HTTP_409_CONFLICT,
                                    )
                                overridden_entries.append(
                                    {
                                        "member_id": str(tm_member.id),
                                        "violations": cap["violations"],
                                    }
                                )
                        resolved_teammates.append((tm_member, tm_guest_name, tm_role))

                    team = Team.objects.create(
                        category=category,
                        name=team_name,
                        captain_member=profile,
                    )
                    for tm_member, tm_guest_name, tm_role in resolved_teammates:
                        if is_staff_scorer:
                            # Spec 031: a name staff type becomes a guest card, so the player
                            # can be picked for the XI.
                            tm_member, tm_guest_name = card_for_team_name(
                                category, tm_member, tm_guest_name
                            )
                        TeamMember.objects.create(
                            team=team,
                            member=tm_member,
                            guest_name=tm_guest_name,
                            role_label=tm_role,
                        )

                    registration = EventRegistration.objects.create(
                        category=category,
                        team=team,
                        status=reg_status,
                        seed_number=seed_number,
                        performance_title=performance_title,
                        notes=notes,
                        custom_intake_responses=custom_responses,
                        rules_declaration_accepted_at=rules_accepted_at,
                        registered_by=profile,
                        version=1,
                        field_updated_at=initial_ts,
                    )
                    if is_staff_scorer:
                        distinct_members: dict[uuid.UUID, MemberProfile] = {}
                        for tm_member, _, _ in resolved_teammates:
                            if tm_member is not None and tm_member.id not in distinct_members:
                                distinct_members[tm_member.id] = tm_member
                        if len(distinct_members) == 2:
                            member_a, member_b = distinct_members.values()
                            warning = eligibility.check_mixed_doubles_warning(
                                category, member_a, member_b
                            )
                            if warning is not None:
                                warnings.append(warning)
                if overridden_entries:
                    record(
                        profile,
                        "registration.cap_overridden",
                        "category",
                        category.pk,
                        category.display_name,
                        {
                            "override_cap": True,
                            "registration_id": str(registration.id),
                            "member_ids": [e["member_id"] for e in overridden_entries],
                            "violations": overridden_entries,
                        },
                    )
        except IntegrityError:
            return Response(
                {"detail": "This participant or team already has an entry in this category."},
                status=status.HTTP_409_CONFLICT,
            )
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)

        payload = dict(
            EventRegistrationPublicSerializer(registration, context={"request": request}).data
        )
        if is_staff_scorer:
            payload["notes"] = registration.notes
        payload["warnings"] = warnings
        return Response(payload, status=status.HTTP_201_CREATED)


class RegistrationUpdateView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="updateEventRegistration",
        summary="Update registration status, seed number, or team roster",
        tags=["Events"],
        request=EventRegistrationUpdateSerializer,
        responses={200: EventRegistrationStaffSerializer},
    )
    def patch(self, request: Request, registration_id: str) -> Response:
        registration = get_object_or_404(
            EventRegistration.objects.select_related(
                "category__module__festival", "member", "team"
            ),
            pk=registration_id,
        )
        profile = _request_profile(request)
        is_staff_scorer = can_enter_people(profile, registration.category.module)
        is_self = registration.member_id == (profile.id if profile else None) or (
            profile is not None
            and registration.team is not None
            and registration.team.captain_member_id == profile.id
        )

        if not is_staff_scorer and not is_self:
            return Response(
                {"detail": "You do not have permission to update this entry."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = EventRegistrationUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if not (is_staff_scorer and is_day_work(registration, data)):
            need_unlocked(profile, registration.category.module.festival)

        if not is_staff_scorer:
            if data.get("status") != EventRegistration.Status.WITHDRAWN:
                return Response(
                    {"detail": "Members can only withdraw their own entry."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if eligibility.draw_made(registration.category):
                return Response({"detail": "draw_made"}, status=status.HTTP_400_BAD_REQUEST)
            data = {"status": EventRegistration.Status.WITHDRAWN}

        override_cap = bool(data.get("override_cap", False)) if is_staff_scorer else False
        if override_cap and not can_manage_festival(
            profile, registration.category.module.festival_id
        ):
            return Response(
                {
                    "code": "override_cap_forbidden",
                    "detail": "Only Festival Organizers or Admins can override entry limits.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        prev_status = registration.status
        new_status = data.get("status", prev_status)
        is_reactivating = prev_status not in ACTIVE_STATUSES and new_status in ACTIVE_STATUSES
        resolved_teammates: list[tuple[MemberProfile | None, str, str]] | None = None
        if registration.team is not None and is_staff_scorer and "teammates" in data:
            resolved_teammates = [
                (
                    get_object_or_404(MemberProfile, pk=tm["member_id"])
                    if tm.get("member_id")
                    else None,
                    str(tm.get("guest_name") or "").strip(),
                    str(tm.get("role_label") or "").strip(),
                )
                for tm in data["teammates"]
            ]

        if is_reactivating:
            roster_member_ids = (
                [tm_member.id for tm_member, _, _ in resolved_teammates if tm_member is not None]
                if resolved_teammates is not None
                else None
            )
            if has_active_registration_conflict(
                registration,
                registration.category_id,
                team_member_ids=roster_member_ids,
            ):
                return Response(
                    {
                        "code": "restore_conflict_active_entry",
                        "detail": "restore_conflict_active_entry",
                        "category_id": str(registration.category_id),
                    },
                    status=status.HTTP_409_CONFLICT,
                )

        overridden_entries: list[dict[str, Any]] = []
        members_to_check: list[MemberProfile] = []
        if not registration.category.module.festival.is_casual_bucket:
            if is_reactivating:
                if registration.member is not None:
                    members_to_check.append(registration.member)
                elif registration.team is not None:
                    if resolved_teammates is not None:
                        members_to_check.extend(
                            tm_member
                            for tm_member, _, _ in resolved_teammates
                            if tm_member is not None
                        )
                    else:
                        members_to_check.extend(
                            tm.member
                            for tm in registration.team.members.select_related("member").filter(
                                member__isnull=False
                            )
                        )
            elif (
                new_status in ACTIVE_STATUSES
                and registration.team is not None
                and resolved_teammates is not None
            ):
                existing_member_ids = set(
                    registration.team.members.filter(member__isnull=False).values_list(
                        "member_id", flat=True
                    )
                )
                members_to_check.extend(
                    tm_member
                    for tm_member, _, _ in resolved_teammates
                    if tm_member is not None and tm_member.id not in existing_member_ids
                )
        if members_to_check:
            seen_ids: set[uuid.UUID] = set()
            for member in members_to_check:
                if member.id in seen_ids:
                    continue
                seen_ids.add(member.id)
                cap = evaluate_member_combined_caps(
                    registration.category.module.festival,
                    member,
                    [registration.category.module],
                )
                if not cap["ok"]:
                    if not override_cap:
                        return Response(
                            {
                                "code": "entry_limit_exceeded",
                                "detail": "entry_limit_exceeded",
                                "member_id": str(member.id),
                                **cap["violations"][0],
                            },
                            status=status.HTTP_409_CONFLICT,
                        )
                    overridden_entries.append(
                        {"member_id": str(member.id), "violations": cap["violations"]}
                    )

        now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        timestamps = dict(registration.field_updated_at or {})

        if "status" in data:
            registration.status = data["status"]
            timestamps["status"] = now_iso
        if "seed_number" in data:
            registration.seed_number = data["seed_number"]
            timestamps["seed_number"] = now_iso
        if "performance_title" in data:
            registration.performance_title = str(data["performance_title"] or "").strip()[:200]
            timestamps["performance_title"] = now_iso
        if is_staff_scorer and "notes" in data:
            registration.notes = str(data["notes"] or "").strip()[:500]
            timestamps["notes"] = now_iso

        with transaction.atomic():
            if registration.team is not None and is_staff_scorer:
                if "team_name" in data:
                    registration.team.name = data["team_name"]
                    registration.team.save(update_fields=["name", "updated_at"])
                if resolved_teammates is not None:
                    registration.team.members.all().delete()
                    for tm_member, tm_guest, tm_role in resolved_teammates:
                        if tm_member is None and not tm_guest:
                            continue
                        tm_member, tm_guest = card_for_team_name(
                            registration.category, tm_member, tm_guest
                        )
                        TeamMember.objects.create(
                            team=registration.team,
                            member=tm_member,
                            guest_name=tm_guest,
                            role_label=tm_role,
                        )

            registration.version += 1
            registration.field_updated_at = timestamps
            registration.save()
            if overridden_entries:
                record(
                    profile,
                    "registration.cap_overridden",
                    "category",
                    registration.category_id,
                    registration.category.display_name,
                    {
                        "override_cap": True,
                        "registration_id": str(registration.id),
                        "member_ids": [e["member_id"] for e in overridden_entries],
                        "violations": overridden_entries,
                    },
                )
        warnings: list[dict[str, Any]] = []
        if is_staff_scorer and registration.team is not None and resolved_teammates is not None:
            distinct_members: dict[uuid.UUID, MemberProfile] = {}
            for tm_member, _, _ in resolved_teammates:
                if tm_member is not None and tm_member.id not in distinct_members:
                    distinct_members[tm_member.id] = tm_member
            if len(distinct_members) == 2:
                member_a, member_b = distinct_members.values()
                warning = eligibility.check_mixed_doubles_warning(
                    registration.category, member_a, member_b
                )
                if warning is not None:
                    warnings.append(warning)
        payload = dict(
            EventRegistrationPublicSerializer(registration, context={"request": request}).data
        )
        if is_staff_scorer:
            payload["notes"] = registration.notes
        if warnings:
            payload["warnings"] = warnings
        return Response(payload)

    @extend_schema(
        operation_id="deleteEventRegistration",
        summary="Remove an entry from a game list (refused with 409 if bracket is locked)",
        tags=["Events"],
        responses={204: None, 403: None, 409: BracketLockedErrorSerializer},
    )
    def delete(self, request: Request, registration_id: str) -> Response:
        registration = get_object_or_404(
            EventRegistration.objects.select_related(
                "category__module__festival", "member", "team"
            ),
            pk=registration_id,
        )
        profile = _request_profile(request)
        if not can_enter_people(profile, registration.category.module):
            return Response(
                {"detail": "You do not have permission to remove entries from this list."},
                status=status.HTTP_403_FORBIDDEN,
            )
        need_unlocked(profile, registration.category.module.festival)
        try:
            draws.remove_registration(registration, actor=profile)
        except draws.DrawError as exc:
            if exc.code == "bracket_locked":
                return Response(
                    {
                        "code": "bracket_locked",
                        "detail": "This entry is already in a locked bracket.",
                        "match_ids": exc.params.get("match_ids", []),
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            return Response({"detail": exc.code}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CategoryPairCreateView(APIView):
    """Spec 022 US2: add a Doubles pair from two people or a quick pair label."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="createCategoryPair",
        summary="Add a Doubles pair entry to a game list",
        tags=["Events"],
        request=PairEntrySerializer,
        responses={201: PairEntryResultSerializer},
    )
    def post(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"), pk=category_id
        )
        profile = _request_profile(request)
        if not can_enter_people(profile, category.module):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        need_unlocked(profile, category.module.festival)
        if category.entry_type != EventCategory.EntryType.DOUBLES:
            return Response(
                {"detail": "Pairs can only be added to a Doubles list."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = PairEntrySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        mem_a = (
            get_object_or_404(MemberProfile, pk=data["member_a_id"], deleted_at__isnull=True)
            if data.get("member_a_id")
            else None
        )
        mem_b = (
            get_object_or_404(MemberProfile, pk=data["member_b_id"], deleted_at__isnull=True)
            if data.get("member_b_id") and not data.get("needs_partner")
            else None
        )
        selected_members = [m for m in (mem_a, mem_b) if m is not None]

        # Reject duplicate member already entered in an active pair OR unpaired solo row here.
        if selected_members:
            sel_ids = [m.id for m in selected_members]
            existing_team_member_ids = set(
                TeamMember.objects.filter(
                    team__category=category,
                    team__registrations__status__in=[
                        EventRegistration.Status.REGISTERED,
                        EventRegistration.Status.CHECKED_IN,
                    ],
                    member_id__in=sel_ids,
                ).values_list("member_id", flat=True)
            )
            existing_solo_ids = set(
                EventRegistration.objects.filter(
                    category=category,
                    member_id__in=sel_ids,
                    status__in=[
                        EventRegistration.Status.REGISTERED,
                        EventRegistration.Status.CHECKED_IN,
                    ],
                ).values_list("member_id", flat=True)
            )
            if existing_team_member_ids or existing_solo_ids:
                return Response(
                    {
                        "code": "already_entered",
                        "detail": "One of the selected players is already in this list.",
                    },
                    status=status.HTTP_409_CONFLICT,
                )

        override_cap = bool(data.get("override_cap", False))
        if override_cap and not can_manage_festival(profile, category.module.festival_id):
            return Response(
                {
                    "code": "override_cap_forbidden",
                    "detail": "Only Festival Organizers or Admins can override entry limits.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        overridden_entries: list[dict[str, Any]] = []
        if selected_members and not category.module.festival.is_casual_bucket:
            for member in selected_members:
                cap = evaluate_member_combined_caps(
                    category.module.festival, member, [category.module]
                )
                if not cap["ok"]:
                    if not override_cap:
                        return Response(
                            {
                                "code": "entry_limit_exceeded",
                                "detail": "entry_limit_exceeded",
                                "member_id": str(member.id),
                                **cap["violations"][0],
                            },
                            status=status.HTTP_409_CONFLICT,
                        )
                    overridden_entries.append(
                        {"member_id": str(member.id), "violations": cap["violations"]}
                    )

        if data.get("needs_partner") and mem_a is not None:
            now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
            with transaction.atomic():
                registration = EventRegistration.objects.create(
                    category=category,
                    member=mem_a,
                    status=EventRegistration.Status.REGISTERED,
                    needs_partner=True,
                    requested_partner_name=str(data.get("requested_partner_name") or "").strip()[
                        :150
                    ],
                    registered_by=profile,
                    version=1,
                    field_updated_at={"status": now_iso},
                )
            if overridden_entries:
                record(
                    profile,
                    "registration.cap_overridden",
                    "category",
                    category.pk,
                    category.display_name,
                    {
                        "override_cap": True,
                        "registration_id": str(registration.id),
                        "member_ids": [e["member_id"] for e in overridden_entries],
                        "violations": overridden_entries,
                    },
                )
            fit = eligibility.fits(mem_a, category)
            misfits = (
                [
                    {
                        "member_id": str(mem_a.id),
                        "name": mem_a.full_name,
                        "problems": fit.problems,
                        "unknown": fit.unknown,
                    }
                ]
                if (not fit.ok or fit.unknown)
                else []
            )
            return Response(
                {
                    "registration": EventRegistrationPublicSerializer(
                        registration, context={"request": request}
                    ).data,
                    "misfits": misfits,
                    "warnings": [],
                },
                status=status.HTTP_201_CREATED,
            )

        name_a = mem_a.full_name if mem_a is not None else data["guest_a_name"]
        name_b = mem_b.full_name if mem_b is not None else data["guest_b_name"]
        pair_name = data["pair_name"] or f"{name_a} & {name_b}"
        now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")

        with transaction.atomic():
            team = Team.objects.create(
                category=category,
                name=pair_name[:120],
                captain_member=mem_a,
            )
            if mem_a is not None or data["guest_a_name"]:
                TeamMember.objects.create(
                    team=team,
                    member=mem_a,
                    guest_name="" if mem_a is not None else data["guest_a_name"],
                )
            if mem_b is not None or data["guest_b_name"]:
                TeamMember.objects.create(
                    team=team,
                    member=mem_b,
                    guest_name="" if mem_b is not None else data["guest_b_name"],
                )
            if not team.members.exists():
                TeamMember.objects.create(team=team, guest_name=pair_name[:120])

            registration = EventRegistration.objects.create(
                category=category,
                team=team,
                status=EventRegistration.Status.REGISTERED,
                registered_by=profile,
                version=1,
                field_updated_at={"status": now_iso},
            )
            if overridden_entries:
                record(
                    profile,
                    "registration.cap_overridden",
                    "category",
                    category.pk,
                    category.display_name,
                    {
                        "override_cap": True,
                        "registration_id": str(registration.id),
                        "member_ids": [e["member_id"] for e in overridden_entries],
                        "violations": overridden_entries,
                    },
                )

        misfits = []
        for m in selected_members:
            fit = eligibility.fits(m, category)
            if not fit.ok or fit.unknown:
                misfits.append(
                    {
                        "member_id": str(m.id),
                        "name": m.full_name,
                        "problems": fit.problems,
                        "unknown": fit.unknown,
                    }
                )

        warnings: list[dict[str, Any]] = []
        if mem_a is not None and mem_b is not None:
            warning = eligibility.check_mixed_doubles_warning(category, mem_a, mem_b)
            if warning is not None:
                warnings.append(warning)

        return Response(
            {
                "registration": EventRegistrationPublicSerializer(
                    registration, context={"request": request}
                ).data,
                "misfits": misfits,
                "warnings": warnings,
            },
            status=status.HTTP_201_CREATED,
        )


class CategoryGenerateBracketView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="generateKnockoutBracket",
        summary="Auto-generate Knockout bracket with BYEs and next-match links",
        tags=["Events"],
        request=FixtureGenerateRequestSerializer,
        responses={200: MatchPublicSerializer(many=True)},
    )
    def post(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(EventCategory.objects.select_related("module"), pk=category_id)
        if not can_manage_festival(_request_profile(request), category.module.festival_id):
            return Response(
                {"detail": "Only Festival Organizers or Admins can generate brackets."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = FixtureGenerateRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            matches = generate_knockout_bracket(
                category,
                checked_in_only=serializer.validated_data["checked_in_only"],
                confirm_replace=serializer.validated_data["confirm_replace"],
            )
        except RegenerationBlockedError as exc:
            return Response(
                {"detail": str(exc), "code": "REGENERATION_BLOCKED"},
                status=status.HTTP_409_CONFLICT,
            )
        except RegenerationConfirmationRequiredError as exc:
            return Response(
                {"detail": str(exc), "code": "CONFIRM_REPLACE_REQUIRED"},
                status=status.HTTP_409_CONFLICT,
            )
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            MatchPublicSerializer(matches, many=True, context={"request": request}).data
        )


class CategoryGenerateRoundRobinView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="generateRoundRobinSchedule",
        summary="Auto-generate Round-Robin league schedule",
        tags=["Events"],
        request=FixtureGenerateRequestSerializer,
        responses={200: MatchPublicSerializer(many=True)},
    )
    def post(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(EventCategory.objects.select_related("module"), pk=category_id)
        if not can_manage_festival(_request_profile(request), category.module.festival_id):
            return Response(
                {"detail": "Only Festival Organizers or Admins can generate schedules."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = FixtureGenerateRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            matches = generate_round_robin_schedule(
                category,
                checked_in_only=serializer.validated_data["checked_in_only"],
                confirm_replace=serializer.validated_data["confirm_replace"],
            )
        except RegenerationBlockedError as exc:
            return Response(
                {"detail": str(exc), "code": "REGENERATION_BLOCKED"},
                status=status.HTTP_409_CONFLICT,
            )
        except RegenerationConfirmationRequiredError as exc:
            return Response(
                {"detail": str(exc), "code": "CONFIRM_REPLACE_REQUIRED"},
                status=status.HTTP_409_CONFLICT,
            )
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            MatchPublicSerializer(matches, many=True, context={"request": request}).data
        )


class CategoryStandingsView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getCategoryStandings",
        summary="Compute live Round-Robin standings table for a category",
        tags=["Events"],
        responses={200: StandingsRowSerializer(many=True)},
    )
    def get(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"), pk=category_id
        )
        if not can_view_festival(_request_profile(request), category.module.festival):
            return Response({"detail": "Category not found."}, status=status.HTTP_404_NOT_FOUND)
        rows = compute_category_standings(category)
        return Response(StandingsRowSerializer(rows, many=True).data)


class CategoryMatchCreateView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="createManualMatch",
        summary="Create a manual match in a category (Organizer or event admin)",
        tags=["Events"],
        request=ManualMatchCreateSerializer,
        responses={201: MatchPublicSerializer},
    )
    def post(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"), pk=category_id
        )
        profile = _request_profile(request)
        if not can_score_module(profile, category.module):
            return Response(
                {"detail": "You do not have permission to create matches in this module."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = ManualMatchCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            assert_activity_editable(
                profile,
                category.module,
                override_not_live=bool(data.get("override_not_live", False)),
                action_label="match.create",
            )
        except LiveGuardError as exc:
            return Response(exc.to_payload(), status=exc.http_status)

        if data["side_a_registration_id"] == data["side_b_registration_id"]:
            return Response(
                {"detail": "Side A and Side B must be different entries."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        reg_a = get_object_or_404(
            EventRegistration, pk=data["side_a_registration_id"], category=category
        )
        reg_b = get_object_or_404(
            EventRegistration, pk=data["side_b_registration_id"], category=category
        )
        now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        match = Match.objects.create(
            category=category,
            round_label=data["round_label"],
            round_number=data["round_number"],
            court_or_table=data["court_or_table"],
            scheduled_at=data.get("scheduled_at"),
            side_a_registration=reg_a,
            side_b_registration=reg_b,
            notes=data["notes"],
            status=Match.Status.SCHEDULED,
            recorded_by=profile,
            version=1,
            field_updated_at={"status": now_iso},
        )
        return Response(
            MatchPublicSerializer(match, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


def match_delete_problem(match: Match) -> str | None:
    """Spec 021: why a match cannot be deleted, or None. Only unplayed, hand-added matches go."""
    if match.status not in (Match.Status.SCHEDULED, Match.Status.CANCELLED):
        return "played"
    if match.next_match_id or match.previous_matches.exists():
        return "bracket"
    return None


class MatchDetailUpdateView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getMatchDetail",
        summary="Retrieve match details and scoring template configuration",
        tags=["Events"],
        responses={200: MatchPublicSerializer},
    )
    def get(self, request: Request, match_id: str) -> Response:
        match = get_object_or_404(
            Match.objects.select_related(
                "category__module__festival",
                "side_a_registration__member",
                "side_a_registration__team",
                "side_b_registration__member",
                "side_b_registration__team",
                "winner_registration__member",
                "winner_registration__team",
            ),
            pk=match_id,
        )
        if not can_view_festival(_request_profile(request), match.category.module.festival):
            return Response({"detail": "Match not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(MatchPublicSerializer(match, context={"request": request}).data)

    @extend_schema(
        operation_id="updateMatchScore",
        summary="Update match scores, status, or metadata (with Knockout winner auto-advance)",
        tags=["Events"],
        request=MatchUpdateSerializer,
        responses={200: MatchPublicSerializer},
    )
    def patch(self, request: Request, match_id: str) -> Response:
        profile = _request_profile(request)
        if profile is None:
            return Response(
                {"detail": "Authentication required."}, status=status.HTTP_401_UNAUTHORIZED
            )
        match = get_object_or_404(
            Match.objects.select_related(
                "category__module__festival",
                "side_a_registration__member",
                "side_a_registration__team",
                "side_b_registration__member",
                "side_b_registration__team",
            ),
            pk=match_id,
        )
        if not can_edit_match(profile, match):
            return Response(
                {"detail": "You do not have permission to score or edit this match."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = MatchUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            assert_activity_editable(
                profile,
                match.category.module,
                override_not_live=bool(data.get("override_not_live", False)),
                action_label="match.update",
            )
        except LiveGuardError as exc:
            return Response(exc.to_payload(), status=exc.http_status)

        prev_status = match.status
        new_status = data.get("status", match.status)
        raw_payload = data.get("score_payload", match.score_payload)
        explicit_winner = data.get("winner_side", match.winner_side)
        explicit_draw = data.get("is_draw", match.is_draw)

        # Spec 031: a bowl-out, toss or other decision of a tied match is an Organizer's call.
        if innings_svc.decision_changed(match.score_payload, raw_payload) and not (
            can_manage_festival(profile, match.category.module.festival_id)
        ):
            return Response(
                {
                    "code": "organizer_decision_only",
                    "detail": "Only an Organizer can decide a tied or unfinished match.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        if innings_svc.balls_held_by_other(match, profile, raw_payload):
            return Response(
                {
                    "code": "scoring_taken_over",
                    "detail": "Another Scorer is scoring this match now.",
                },
                status=status.HTTP_409_CONFLICT,
            )

        if (
            new_status == Match.Status.IN_PROGRESS
            and match.category.module.template_type != ActivityModule.TemplateType.CRICKET_INNINGS
            # Spec 046: started in Control, a match is live without points.
            and not (prev_status == Match.Status.IN_PROGRESS and match.started_at)
            and not may_go_live(
                raw_payload, match.score_payload, match.category.module.template_config
            )
        ):
            return Response(
                {
                    "code": "live_innings_only",
                    "detail": "Live tracking is only available for innings games.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        before = match_steps.look(match)
        clearing = prev_status in match_rules.FINISHED and new_status not in match_rules.FINISHED
        if clearing:
            try:
                assert_can_clear_match_result(match)
            except NextMatchDecidedError:
                return Response(
                    {
                        "code": "next_match_decided",
                        "detail": "The next round match is already decided.",
                    },
                    status=status.HTTP_409_CONFLICT,
                )

        try:
            normalized_payload, inferred_winner, is_draw = validate_and_normalize_score_payload(
                template_type=match.category.module.template_type,
                template_config=match.category.module.template_config,
                score_payload=raw_payload,
                side_a_name=match.side_a_name,
                side_b_name=match.side_b_name,
                is_knockout=needs_winner(match),
                status=new_status,
                explicit_winner_side=explicit_winner,
                explicit_is_draw=explicit_draw,
                lineups=innings_svc.lineups_of(match),
                must_be_final=match_rules.must_be_final(match, raw_payload),
            )
            match_rules.check(profile, match, new_status, normalized_payload, inferred_winner)
        except match_rules.MatchRuleError as exc:
            return Response({"code": exc.code, "detail": exc.code}, status=exc.http_status)
        except innings_svc.ScorecardError as exc:
            # Spec 018: the scorecard does not add up; the phone shows each problem in plain words.
            return Response(
                {"detail": "scorecard_problems", "problems": exc.problems},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except DjangoValidationError as exc:
            msg = exc.messages[0]
            if msg == "rally_not_finished":
                return Response(
                    {
                        "code": msg,
                        "detail": "The match is not over yet: play the remaining points first.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if msg in ("score_needed", "score_not_final"):
                return Response(
                    {"code": msg, "detail": "This score does not end the match yet."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if msg == "draw_not_allowed":
                return Response(
                    {
                        "code": "draw_not_allowed",
                        "detail": "Knockout matches cannot end in a draw.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)

        now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        timestamps = dict(match.field_updated_at or {})

        with transaction.atomic():
            match.score_payload = normalized_payload
            match.status = new_status
            match.winner_side = inferred_winner
            match.is_draw = is_draw
            if inferred_winner == Match.Side.A:
                match.winner_registration = match.side_a_registration
            elif inferred_winner == Match.Side.B:
                match.winner_registration = match.side_b_registration
            else:
                match.winner_registration = None

            if "court_or_table" in data:
                match.court_or_table = data["court_or_table"]
                timestamps["court_or_table"] = now_iso
            if "round_label" in data:
                match.round_label = data["round_label"]
                timestamps["round_label"] = now_iso
            if "scheduled_at" in data:
                match.scheduled_at = data["scheduled_at"]
                timestamps["scheduled_at"] = now_iso
            if "notes" in data:
                match.notes = data["notes"]
                timestamps["notes"] = now_iso

            timestamps["score_payload"] = now_iso
            timestamps["status"] = now_iso
            timestamps["winner_side"] = now_iso
            match_rules.stamp(match, prev_status)
            match.recorded_by = profile
            match.version += 1
            match.field_updated_at = timestamps
            match.save()

            if clearing:
                clear_knockout_advance(match)
            elif match.category.format in (
                EventCategory.Format.KNOCKOUT,
                EventCategory.Format.GROUPS_KNOCKOUT,
            ):
                advance_knockout_winner(match)

        if prev_status not in (
            Match.Status.COMPLETED,
            Match.Status.WALKOVER,
        ) and new_status in (Match.Status.COMPLETED, Match.Status.WALKOVER):
            mark_linked_blocks_completed(match_id=match.id, ended_at=timezone.now())
        volunteer_work.match_changed(profile, match, prev_status)
        match_steps.changed(match, profile, before)

        return Response(MatchPublicSerializer(match, context={"request": request}).data)

    @extend_schema(
        operation_id="deleteMatch",
        summary="Delete a match added by mistake (not started, not part of a drawn bracket)",
        tags=["Events"],
        responses={204: None},
    )
    def delete(self, request: Request, match_id: str) -> Response:
        match = get_object_or_404(Match.objects.select_related("category__module"), pk=match_id)
        if not can_manage_festival(_request_profile(request), match.category.module.festival_id):
            return Response(
                {"detail": "You do not have permission to delete this match."},
                status=status.HTTP_403_FORBIDDEN,
            )
        problem = match_delete_problem(match)
        if problem:
            return Response(
                {"detail": "This match cannot be deleted.", "code": problem},
                status=status.HTTP_409_CONFLICT,
            )
        match.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CasualMatchListCreateView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="listCasualMatches",
        summary="List recent standalone casual matches (public, zero PII)",
        tags=["Casual"],
        parameters=[
            OpenApiParameter(name="game", type=str, required=False),
        ],
        responses={200: MatchPublicSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        festival = get_or_create_casual_festival()
        qs = (
            Match.objects.filter(category__module__festival=festival)
            .exclude(status=Match.Status.CANCELLED)
            .select_related(
                "category__module__festival",
                "side_a_registration__member",
                "side_a_registration__team",
                "side_b_registration__member",
                "side_b_registration__team",
                "winner_registration__member",
                "winner_registration__team",
            )
            .order_by("-updated_at")
        )
        game_slug = (request.query_params.get("game") or "").strip().lower()
        if game_slug:
            qs = qs.filter(category__module__slug=game_slug)
        return Response(
            MatchPublicSerializer(qs[:60], many=True, context={"request": request}).data
        )

    @extend_schema(
        operation_id="createCasualMatch",
        summary="Log a standalone casual match (any authenticated Member)",
        tags=["Casual"],
        request=CasualMatchCreateSerializer,
        responses={201: MatchPublicSerializer},
    )
    def post(self, request: Request) -> Response:
        profile = _request_profile(request)
        if profile is None:
            return Response(
                {"detail": "Authentication required."}, status=status.HTTP_401_UNAUTHORIZED
            )
        serializer = CasualMatchCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            match = create_casual_match(
                actor=profile,
                game_preset=data["game_preset"],
                opponent_member_id=data.get("opponent_member_id"),
                opponent_name=data.get("opponent_name", ""),
                score_payload=data.get("score_payload"),
                winner_side=data.get("winner_side", ""),
                status=data.get("status", Match.Status.COMPLETED),
                notes=data.get("notes", ""),
            )
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            MatchPublicSerializer(match, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class CasualMatchDetailUpdateView(MatchDetailUpdateView):
    http_method_names = ["get", "patch", "head", "options"]

    @extend_schema(
        operation_id="getCasualMatchDetail",
        summary="Retrieve casual match details",
        tags=["Casual"],
        responses={200: MatchPublicSerializer},
    )
    def get(self, request: Request, match_id: str) -> Response:
        return super().get(request, match_id)

    @extend_schema(
        operation_id="updateCasualMatch",
        summary="Update or cancel a casual match (Creator or Admin/Organizer)",
        tags=["Casual"],
        request=MatchUpdateSerializer,
        responses={200: MatchPublicSerializer},
    )
    def patch(self, request: Request, match_id: str) -> Response:
        return super().patch(request, match_id)


class WorkAssignmentsView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getWorkAssignments",
        summary="Return assigned festivals and matches for the Workspace dashboard",
        tags=["Events"],
        responses={200: WorkAssignmentsResponseSerializer},
    )
    def get(self, request: Request) -> Response:
        profile = _request_profile(request)
        assert profile is not None

        # Made-up matches do not stand among the real ones, but for people with a task there.
        hide_practice = is_global_admin_or_organizer(profile)
        if hide_practice:
            festivals = Festival.objects.filter(is_casual_bucket=False)
            matches = Match.objects.filter(category__module__festival__is_casual_bucket=False)
        else:
            roles = RoleAssignment.objects.filter(
                member=profile,
                role__in=[
                    RoleAssignment.Role.ADMIN,
                    RoleAssignment.Role.ORGANIZER,
                    RoleAssignment.Role.JUDGE,
                    # Only to find the event they send news of (spec 013): no matches come with it.
                    RoleAssignment.Role.EDITOR,
                    # The same for these two: their matches are on the Control page.
                    RoleAssignment.Role.EVENT_ADMIN,
                    RoleAssignment.Role.MATCH_STARTER,
                    RoleAssignment.Role.MATCH_SCORER,
                    RoleAssignment.Role.JOURNALIST,
                    RoleAssignment.Role.TRUSTED_WRITER,
                    RoleAssignment.Role.STAGE,
                ],
            )
            runs_every_event = roles.filter(
                role__in=[
                    RoleAssignment.Role.ADMIN,
                    RoleAssignment.Role.ORGANIZER,
                ],
                scope_festival_id__isnull=True,
                scope_module_id__isnull=True,
            ).exists()
            has_global_judge = roles.filter(
                role=RoleAssignment.Role.JUDGE,
                scope_festival_id__isnull=True,
                scope_module_id__isnull=True,
            ).exists()
            hide_practice = runs_every_event or has_global_judge
            if hide_practice:
                festivals = Festival.objects.filter(is_casual_bucket=False)
                matches = (
                    Match.objects.filter(category__module__festival__is_casual_bucket=False)
                    if runs_every_event
                    else Match.objects.none()
                )
            else:
                fest_ids = list(
                    roles.filter(scope_festival_id__isnull=False).values_list(
                        "scope_festival_id", flat=True
                    )
                )
                mod_ids = list(
                    roles.filter(scope_module_id__isnull=False).values_list(
                        "scope_module_id", flat=True
                    )
                )
                festivals = (
                    Festival.objects.filter(is_casual_bucket=False)
                    .filter(Q(id__in=fest_ids) | Q(modules__id__in=mod_ids))
                    .distinct()
                )
                manager_roles = roles.filter(
                    role__in=[
                        RoleAssignment.Role.ADMIN,
                        RoleAssignment.Role.ORGANIZER,
                    ]
                )
                manager_fest_ids = list(
                    manager_roles.filter(scope_festival_id__isnull=False).values_list(
                        "scope_festival_id", flat=True
                    )
                )
                manager_mod_ids = list(
                    manager_roles.filter(scope_module_id__isnull=False).values_list(
                        "scope_module_id", flat=True
                    )
                )
                matches = Match.objects.filter(
                    category__module__festival__is_casual_bucket=False
                ).filter(
                    Q(category__module__festival_id__in=manager_fest_ids)
                    | Q(category__module_id__in=manager_mod_ids)
                )

        if hide_practice:
            matches = matches.filter(category__module__festival__is_practice=False)
        matches = (
            matches.select_related(
                "category__module__festival",
                "side_a_registration__member",
                "side_a_registration__team",
                "side_b_registration__member",
                "side_b_registration__team",
                "winner_registration__member",
                "winner_registration__team",
            )
            .exclude(score_payload__has_key="bye")
            .order_by("-updated_at")[:50]
        )

        # Build assigned JUDGE_RUBRIC cultural categories for Judges & Organizers
        cultural_categories = (
            EventCategory.objects.filter(
                module__festival__is_casual_bucket=False,
                module__template_type=ActivityModule.TemplateType.JUDGE_RUBRIC,
            )
            .select_related("module__festival")
            .annotate(
                n_performances=Count("performances", distinct=True),
                n_scored=Count(
                    "performances__judge_scores",
                    filter=Q(
                        performances__judge_scores__judge_member=profile,
                        performances__judge_scores__is_submitted=True,
                    ),
                    distinct=True,
                ),
            )
            .order_by("-module__festival__start_date", "module__display_order", "name", "id")
        )
        if hide_practice:
            cultural_categories = cultural_categories.filter(module__festival__is_practice=False)
        assigned_cultural: list[dict] = []
        may_judge: dict[Any, bool] = {}
        for cat in cultural_categories:
            if cat.module_id not in may_judge:
                may_judge[cat.module_id] = can_judge_module(profile, cat.module)
            if not may_judge[cat.module_id]:
                continue
            assigned_cultural.append(
                {
                    "category_id": cat.id,
                    "category_name": cat.name,
                    "category_name_hi": cat.name_hi,
                    "module_id": cat.module_id,
                    "module_name": cat.module.name,
                    "module_name_hi": cat.module.name_hi,
                    "module_slug": cat.module.slug,
                    "festival_id": cat.module.festival_id,
                    "festival_slug": cat.module.festival.slug,
                    "festival_title": cat.module.festival.title,
                    "festival_title_hi": cat.module.festival.title_hi,
                    "winners_published": cat.winners_published,
                    "scored_count": cat.n_scored,
                    "total_performances_count": cat.n_performances,
                }
            )

        return Response(
            {
                "festivals": FestivalListSerializer(
                    festivals.select_related("event_type").prefetch_related("modules"), many=True
                ).data,
                "matches": MatchPublicSerializer(
                    matches, many=True, context={"request": request}
                ).data,
                "assigned_cultural_categories": assigned_cultural,
            }
        )


# ---------------------------------------------------------------------------
# Slice 04: Cultural Performance Lineup, Judge Rubric & Winner Publication
# ---------------------------------------------------------------------------


class CategoryPerformanceListCreateView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="listCategoryPerformances",
        summary="List privacy-safe stage performance lineup for a cultural/other category",
        tags=["Cultural"],
        responses={200: PerformanceEntrySerializer(many=True)},
    )
    def get(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"),
            pk=category_id,
        )
        if not can_view_festival(_request_profile(request), category.module.festival):
            return Response({"detail": "Category not found."}, status=status.HTTP_404_NOT_FOUND)
        entries = (
            PerformanceEntry.objects.filter(category=category)
            .select_related(
                "category__module__festival",
                "registration__member",
                "registration__team",
            )
            .prefetch_related("judge_scores")
            .order_by("order_number", "created_at")
        )
        return Response(
            PerformanceEntrySerializer(entries, many=True, context={"request": request}).data
        )

    @extend_schema(
        operation_id="createCategoryPerformance",
        summary="Add a performance entry to a cultural/other category lineup",
        tags=["Cultural"],
        request=PerformanceEntryWriteSerializer,
        responses={201: PerformanceEntrySerializer},
    )
    def post(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"),
            pk=category_id,
        )
        profile = _request_profile(request)
        if not can_manage_festival(profile, category.module.festival_id):
            return Response(
                {"detail": "Only Festival Organizers or Admins can manage performance lineups."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = PerformanceEntryWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            assert_activity_editable(
                profile,
                category.module,
                override_not_live=bool(data.get("override_not_live", False)),
                action_label="performance.create",
            )
        except LiveGuardError as exc:
            return Response(exc.to_payload(), status=exc.http_status)

        reg_id = data.get("registration_id")
        if not reg_id:
            return Response(
                {"detail": "registration_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        registration = get_object_or_404(EventRegistration, pk=reg_id, category=category)

        next_order = data.get("order_number")
        if next_order is None:
            last = (
                PerformanceEntry.objects.filter(category=category).order_by("-order_number").first()
            )
            next_order = (last.order_number + 1) if last else 1

        now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        create_kwargs = {
            "category": category,
            "registration": registration,
            "title_or_topic": data.get("title_or_topic", registration.performance_title or ""),
            "order_number": next_order,
            "status": data.get("status", PerformanceEntry.Status.SCHEDULED),
            "award_label": data.get("award_label", ""),
            "remarks": data.get("remarks", ""),
            "version": 1,
            "field_updated_at": {"order_number": now_iso, "status": now_iso},
        }
        if data.get("id"):
            create_kwargs["id"] = data["id"]

        try:
            entry = PerformanceEntry.objects.create(**create_kwargs)
        except IntegrityError:
            return Response(
                {"detail": "This entry already has a performance entry in this category."},
                status=status.HTTP_409_CONFLICT,
            )

        return Response(
            PerformanceEntrySerializer(entry, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class CategoryPopulateLineupView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="populateCategoryLineup",
        summary="Populate stage lineup from active registrations carrying over performance titles",
        tags=["Cultural"],
        request=None,
        responses={200: PopulateLineupResponseSerializer},
    )
    def post(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"),
            pk=category_id,
        )
        if not can_manage_festival(_request_profile(request), category.module.festival_id):
            return Response(
                {"detail": "Only Festival Organizers or Admins can populate lineups."},
                status=status.HTTP_403_FORBIDDEN,
            )
        override_not_live = (
            bool(request.data.get("override_not_live")) if isinstance(request.data, dict) else False
        )
        try:
            assert_activity_editable(
                _request_profile(request),
                category.module,
                override_not_live=override_not_live,
                action_label="lineup.populate",
            )
        except LiveGuardError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        try:
            created_count, entries = populate_category_lineup(category)
        except CallingQueueError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        return Response(
            {
                "created_count": created_count,
                "performances": PerformanceEntrySerializer(
                    entries, many=True, context={"request": request}
                ).data,
            }
        )


class PerformanceDetailUpdateDeleteView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="updatePerformanceEntry",
        summary="Update performance order, title/topic, stage status, award label, or remarks",
        tags=["Cultural"],
        request=PerformanceEntryWriteSerializer,
        responses={200: PerformanceEntrySerializer},
    )
    def patch(self, request: Request, entry_id: str) -> Response:
        entry = get_object_or_404(
            PerformanceEntry.objects.select_related(
                "category__module__festival",
                "registration__member",
                "registration__team",
            ),
            pk=entry_id,
        )
        if not can_manage_festival(_request_profile(request), entry.category.module.festival_id):
            return Response(
                {"detail": "Only Festival Organizers or Admins can edit performance entries."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = PerformanceEntryWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            assert_activity_editable(
                _request_profile(request),
                entry.category.module,
                override_not_live=bool(data.get("override_not_live", False)),
                action_label="performance.update",
            )
        except LiveGuardError as exc:
            return Response(exc.to_payload(), status=exc.http_status)

        if (
            "order_number" in data
            and data["order_number"] != entry.order_number
            and entry.category.calling_queue_locked
        ):
            return Response(
                {
                    "code": "calling_queue_locked",
                    "detail": (
                        "Unlock the calling queue or reorder through the calling queue editor."
                    ),
                },
                status=status.HTTP_409_CONFLICT,
            )

        prev_status = entry.status
        now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        timestamps = dict(entry.field_updated_at or {})
        for field in ("title_or_topic", "order_number", "status", "award_label", "remarks"):
            if field in data:
                setattr(entry, field, data[field])
                timestamps[field] = now_iso

        entry.version += 1
        entry.field_updated_at = timestamps
        entry.save()
        if (
            prev_status != PerformanceEntry.Status.COMPLETED
            and entry.status == PerformanceEntry.Status.COMPLETED
        ):
            mark_linked_blocks_completed(performance_id=entry.id, ended_at=timezone.now())
        return Response(PerformanceEntrySerializer(entry, context={"request": request}).data)

    @extend_schema(
        operation_id="deletePerformanceEntry",
        summary="Remove a performance entry from the lineup",
        tags=["Cultural"],
        responses={204: None},
    )
    def delete(self, request: Request, entry_id: str) -> Response:
        entry = get_object_or_404(
            PerformanceEntry.objects.select_related("category__module"),
            pk=entry_id,
        )
        if not can_manage_festival(_request_profile(request), entry.category.module.festival_id):
            return Response(
                {"detail": "Only Festival Organizers or Admins can delete performance entries."},
                status=status.HTTP_403_FORBIDDEN,
            )
        entry.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CategoryCallingQueueView(APIView):
    """Spec 030: Organizer/Admin setup, atomic reorder, and lock/unlock of Stage Calling Queue."""

    permission_classes = [IsAuthenticatedMember]

    @staticmethod
    def _keeps_order(profile: MemberProfile | None, event_id: Any) -> bool:
        """Spec 055: whoever keeps the stage list changes the order, and nothing else of it."""
        return has_control(profile, RoleAssignment.Role.STAGE, event_id) or bool(
            event_admin_phase(profile, event_id)
        )

    @extend_schema(
        operation_id="bringEntriesToStage",
        summary="Fit the stage list to the entries, for whoever keeps the order",
        tags=["Cultural"],
        request=None,
        responses={200: StageListFilledSerializer},
    )
    def post(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"), pk=category_id
        )
        profile = _request_profile(request)
        event_id = category.module.festival_id
        if not (can_manage_festival(profile, event_id) or self._keeps_order(profile, event_id)):
            return Response(
                {"detail": "Only people who keep the stage list can fill it."},
                status=status.HTTP_403_FORBIDDEN,
            )
        added, waiting, entries = bring_entries_to_stage(category, actor=profile)
        return Response(
            {
                "added": added,
                "waiting": waiting,
                "performances": PerformanceEntrySerializer(
                    entries, many=True, context={"request": request}
                ).data,
            }
        )

    @extend_schema(
        operation_id="configureCategoryCallingQueue",
        summary="Configure, reorder, and lock/unlock a category's Stage Calling Queue",
        tags=["Cultural"],
        request=CallingQueueConfigSerializer,
        responses={200: CallingQueueResponseSerializer},
    )
    def put(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"),
            pk=category_id,
        )
        profile = _request_profile(request)
        manages = can_manage_festival(profile, category.module.festival_id)
        only_order = isinstance(request.data, dict) and set(request.data) == {"ordered_entry_ids"}
        keeps = only_order and self._keeps_order(profile, category.module.festival_id)
        if not (manages or keeps):
            return Response(
                {"detail": "Only Festival Organizers or Admins can configure the calling queue."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = CallingQueueConfigSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        kwargs: dict[str, Any] = {"actor": profile}
        if "ordered_entry_ids" in data:
            kwargs["ordered_entry_ids"] = data["ordered_entry_ids"]
        if "calling_queue_locked" in data:
            kwargs["calling_queue_locked"] = data["calling_queue_locked"]
        if "calling_session_starts_at" in data:
            kwargs["calling_session_starts_at"] = data["calling_session_starts_at"]
        if "calling_slot_duration_minutes" in data:
            kwargs["calling_slot_duration_minutes"] = data["calling_slot_duration_minutes"]
        if "calling_stage_label" in data:
            kwargs["calling_stage_label"] = data["calling_stage_label"]
        if "calling_stage_label_hi" in data:
            kwargs["calling_stage_label_hi"] = data["calling_stage_label_hi"]

        try:
            updated_cat, entries = configure_calling_queue(category, **kwargs)
        except CallingQueueError as exc:
            return Response(exc.to_payload(), status=exc.http_status)

        now_slot, up_next_slot = calling_queue_live_slots(updated_cat)
        return Response(
            {
                "category_id": updated_cat.id,
                "calling_queue_locked": updated_cat.calling_queue_locked,
                "calling_queue_locked_at": updated_cat.calling_queue_locked_at,
                "calling_session_starts_at": updated_cat.calling_session_starts_at,
                "calling_slot_duration_minutes": updated_cat.calling_slot_duration_minutes,
                "calling_stage_label": updated_cat.calling_stage_label,
                "calling_stage_label_hi": updated_cat.calling_stage_label_hi,
                "now_on_stage_slot": now_slot,
                "up_next_slot": up_next_slot,
                "category_version": updated_cat.version,
                "performances": PerformanceEntrySerializer(
                    entries, many=True, context={"request": request}
                ).data,
            }
        )


class PerformanceStageStatusView(APIView):
    """Spec 030: One-tap backstage stage status stepping for Scorers, Organizers, and Admins."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="updatePerformanceStageStatus",
        summary="Update a performance's backstage stage status (Up Next/On Stage/Done/Absent)",
        tags=["Cultural"],
        request=PerformanceStageStatusSerializer,
        responses={200: PerformanceStageStatusResponseSerializer},
    )
    def post(self, request: Request, entry_id: str) -> Response:
        entry = get_object_or_404(
            PerformanceEntry.objects.select_related(
                "category__module__festival",
                "registration__member",
                "registration__team",
            ),
            pk=entry_id,
        )
        profile = _request_profile(request)
        if not can_keep_stage(profile, entry.category.module):
            return Response(
                {"detail": "You do not have permission to update stage status for this activity."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = PerformanceStageStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            assert_activity_editable(
                profile,
                entry.category.module,
                override_not_live=bool(data.get("override_not_live", False)),
                action_label="performance.stage_status",
            )
        except LiveGuardError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        try:
            updated, now_slot, up_next_slot = update_performance_stage_status(
                entry,
                status=data["status"],
                auto_complete_current=bool(data.get("auto_complete_current", True)),
                actor=profile,
            )
        except CallingQueueError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        return Response(
            {
                "performance": PerformanceEntrySerializer(
                    updated, context={"request": request}
                ).data,
                "now_on_stage_slot": now_slot,
                "up_next_slot": up_next_slot,
            }
        )


class CategoryJudgeSheetView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getCategoryJudgeSheet",
        summary="Load category lineup and ONLY the signed-in Judge's own scores (strict isolation)",
        tags=["Cultural"],
        responses={200: JudgeSheetResponseSerializer},
    )
    def get(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"),
            pk=category_id,
        )
        profile = _request_profile(request)
        if not can_judge_module(profile, category.module):
            return Response(
                {"detail": "You are not assigned as a Judge for this module."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if category.module.template_type != ActivityModule.TemplateType.JUDGE_RUBRIC:
            return Response(
                {"detail": "This module does not use Judge Rubric scoring."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        performances = list(
            PerformanceEntry.objects.filter(category=category)
            .select_related(
                "category__module__festival",
                "registration__member",
                "registration__team",
            )
            .order_by("order_number", "created_at")
        )
        # Strict Judge isolation: ALWAYS filter strictly to judge_member=profile
        my_scores = list(
            JudgeScore.objects.filter(
                entry__category=category,
                judge_member=profile,
            ).select_related("entry")
        )
        return Response(
            {
                "category": EventCategorySerializer(category).data,
                "module": ActivityModuleSerializer(category.module).data,
                "festival": FestivalListSerializer(category.module.festival).data,
                "performances": PerformanceEntrySerializer(
                    performances, many=True, context={"request": request}
                ).data,
                "my_scores": JudgeScoreSerializer(my_scores, many=True).data,
            }
        )


class PerformanceJudgeScoreUpsertView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="upsertJudgeScore",
        summary="Create or update the signed-in Judge's own rubric score for a performance",
        tags=["Cultural"],
        request=JudgeScoreUpsertSerializer,
        responses={200: JudgeScoreSerializer},
    )
    def put(self, request: Request, entry_id: str) -> Response:
        entry = get_object_or_404(
            PerformanceEntry.objects.select_related("category__module__festival"),
            pk=entry_id,
        )
        profile = _request_profile(request)
        assert profile is not None
        module = entry.category.module

        if not can_judge_module(profile, module):
            return Response(
                {"detail": "You are not assigned as a Judge for this module."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if module.template_type != ActivityModule.TemplateType.JUDGE_RUBRIC:
            return Response(
                {"detail": "This module does not use Judge Rubric scoring."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if entry.category.winners_published:
            return Response(
                {"detail": WINNERS_PUBLISHED_LOCK_MESSAGE},
                status=status.HTTP_409_CONFLICT,
            )

        serializer = JudgeScoreUpsertSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            assert_activity_editable(
                profile,
                module,
                override_not_live=bool(data.get("override_not_live", False)),
                action_label="judge_score.upsert",
            )
        except LiveGuardError as exc:
            return Response(exc.to_payload(), status=exc.http_status)

        is_submitted = bool(data.get("is_submitted", False))
        try:
            cleaned_scores, total_score = validate_criterion_scores(
                template_config=module.template_config,
                criterion_scores=data.get("criterion_scores", {}),
                is_submitted=is_submitted,
            )
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)

        now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        with transaction.atomic():
            score = JudgeScore.objects.filter(entry=entry, judge_member=profile).first()
            if score is None:
                create_kwargs = {
                    "entry": entry,
                    "judge_member": profile,
                    "criterion_scores": cleaned_scores,
                    "total_score": total_score,
                    "comment": str(data.get("comment") or "").strip()[:1000],
                    "is_submitted": is_submitted,
                    "version": 1,
                    "field_updated_at": {
                        "criterion_scores": now_iso,
                        "comment": now_iso,
                        "is_submitted": now_iso,
                    },
                }
                if data.get("id"):
                    create_kwargs["id"] = data["id"]
                score = JudgeScore.objects.create(**create_kwargs)
            else:
                timestamps = dict(score.field_updated_at or {})
                score.criterion_scores = cleaned_scores
                score.total_score = total_score
                score.comment = str(data.get("comment") or "").strip()[:1000]
                score.is_submitted = is_submitted
                timestamps["criterion_scores"] = now_iso
                timestamps["comment"] = now_iso
                timestamps["is_submitted"] = now_iso
                score.version += 1
                score.field_updated_at = timestamps
                score.save()

            recompute_performance_score(entry)

        return Response(JudgeScoreSerializer(score).data)


class CategoryCulturalResultsView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getCategoryCulturalResults",
        summary="Organizer/Admin multi-judge tally, tie indicators & suggested rankings",
        tags=["Cultural"],
        responses={200: CategoryCulturalResultsSerializer},
    )
    def get(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"),
            pk=category_id,
        )
        if not can_manage_festival(_request_profile(request), category.module.festival_id):
            return Response(
                {"detail": "Only Festival Organizers or Admins can view multi-judge tallies."},
                status=status.HTTP_403_FORBIDDEN,
            )
        summary = build_cultural_results_summary(category)
        return Response(
            CategoryCulturalResultsSerializer(summary, context={"request": request}).data
        )


class CategoryPublishWinnersView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="publishCategoryWinners",
        summary="Confirm final ranks/awards and publish winners (locks Judge edits)",
        tags=["Cultural"],
        request=PublishWinnersRequestSerializer,
        responses={200: CategoryCulturalResultsSerializer},
    )
    def post(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"),
            pk=category_id,
        )
        if not can_manage_festival(_request_profile(request), category.module.festival_id):
            return Response(
                {"detail": "Only Festival Organizers or Admins can publish winners."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = PublishWinnersRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        summary = publish_category_winners(category, serializer.validated_data["rankings"])
        return Response(
            CategoryCulturalResultsSerializer(summary, context={"request": request}).data
        )


class CategoryUnpublishWinnersView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="unpublishCategoryWinners",
        summary="Re-open judging for a cultural category (allows late Judge syncs/edits)",
        tags=["Cultural"],
        request=None,
        responses={200: UnpublishWinnersResponseSerializer},
    )
    def post(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"),
            pk=category_id,
        )
        if not can_manage_festival(_request_profile(request), category.module.festival_id):
            return Response(
                {"detail": "Only Festival Organizers or Admins can re-open judging."},
                status=status.HTTP_403_FORBIDDEN,
            )
        cat = unpublish_category_winners(category)
        return Response({"winners_published": cat.winners_published})


# ── Spec 015: current event, sections, winners, home page, stats & rankings ────────────────────


class CurrentFestivalView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getCurrentFestival",
        summary="The current event (flagged, else live today, else next upcoming) and its sections",
        tags=["Events"],
        responses={200: CurrentFestivalSerializer},
    )
    def get(self, request: Request) -> Response:
        return Response(_current_payload(request))


def _current_payload(request: Request) -> dict[str, Any]:
    festival = current_festival()
    if festival is None:
        return {"festival": None, "sections": None, "live": None}
    return {
        "festival": FestivalListSerializer(festival, context={"request": request}).data,
        "sections": sections_of(festival),
        "live": live_counts(festival),
    }


class FestivalMakeCurrentView(APIView):
    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="setFestivalCurrent",
        summary="Make this event the current one (or remove the flag); Organizers and Admins",
        tags=["Events"],
        request=MakeCurrentSerializer,
        responses={200: FestivalListSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        if not can_manage_festival(_request_profile(request), festival.id):
            return Response(
                {"detail": "You do not have permission to manage this festival."},
                status=status.HTTP_403_FORBIDDEN,
            )
        body = MakeCurrentSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        if body.validated_data["is_current"] and not festival.is_published:
            return Response(
                {"detail": "Publish the event before making it the current one."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        set_current(festival, body.validated_data["is_current"])
        return Response(FestivalListSerializer(festival, context={"request": request}).data)


class FestivalSectionsView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getFestivalSections",
        summary="Which of the event mini-site's sub-pages have content",
        tags=["Events"],
        responses={200: FestivalSectionsSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        if not can_view_festival(_request_profile(request), festival):
            return Response({"detail": "Festival not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(sections_of(festival))


class FestivalWinnersView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getFestivalWinners",
        summary="The event's winners per activity group",
        tags=["Events"],
        responses={200: CategoryWinnersSerializer(many=True)},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        if not can_view_festival(_request_profile(request), festival):
            return Response({"detail": "Festival not found."}, status=status.HTTP_404_NOT_FOUND)
        podiums = festival_winners(festival, request)
        return Response(CategoryWinnersSerializer(podiums, many=True).data)


class HomeView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getHome",
        summary="Everything the home page shows, in one call",
        tags=["Site"],
        responses={200: HomeSerializer},
    )
    def get(self, request: Request) -> Response:
        on = today()
        public = (
            Festival.objects.filter(is_published=True, is_casual_bucket=False)
            .select_related("event_type")
            .prefetch_related("modules")
        )
        live_now = (
            public.filter(start_date__lte=on)
            .filter(Q(end_date__gte=on) | Q(end_date__isnull=True, start_date=on))
            .order_by("start_date", "slug")
        )
        upcoming = public.filter(start_date__gt=on).order_by("start_date", "slug")[:3]
        finished = public.filter(
            Q(end_date__lt=on) | Q(end_date__isnull=True, start_date__lt=on)
        ).order_by("-start_date", "slug")[:3]
        ctx = {"request": request}
        payload = {
            "current": _current_payload(request),
            "live_now": FestivalListSerializer(live_now, many=True, context=ctx).data,
            "upcoming": FestivalListSerializer(upcoming, many=True, context=ctx).data,
            "finished": FestivalListSerializer(finished, many=True, context=ctx).data,
            "latest_winners": CategoryWinnersSerializer(latest_winners(6, request), many=True).data,
            "latest_news": NewsPostSerializer(news.latest(3), many=True).data,
            # Spec 019 US8: "4 matches live" on the events index.
            "live_counts": [{"slug": f.slug, **live_counts(f)} for f in live_now],
            "rankings": stats_rankings(limit=3)["games"],
        }
        return Response(payload)


class StatsRankingsView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getRankings",
        summary="Friendly leaderboards per game for a year",
        tags=["Stats"],
        parameters=[OpenApiParameter(name="year", type=int, required=False)],
        responses={200: RankingsSerializer},
    )
    def get(self, request: Request) -> Response:
        return Response(stats_rankings(year=_year_param(request), limit=10))


class StatsGameRankingView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getGameRanking",
        summary="One game's full friendly leaderboard for a year",
        tags=["Stats"],
        parameters=[OpenApiParameter(name="year", type=int, required=False)],
        responses={200: GameRankingSerializer},
    )
    def get(self, request: Request, module_slug: str) -> Response:
        found = ranking_for(module_slug, _year_param(request))
        if found is None:
            return Response({"detail": "Game not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(found)


def _year_param(request: Request) -> int | None:
    raw = request.query_params.get("year")
    return int(raw) if raw and raw.isdigit() and 2000 <= int(raw) <= 2100 else None


# ---- Spec 019: live hub ----


def _published_event(request: Request, slug: str) -> Festival | None:
    festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
    if not can_view_festival(_request_profile(request), festival):
        return None
    return festival


class FestivalLiveFeedView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getFestivalLiveFeed",
        summary="The event's live feed: notices, live now, up next, just finished, highlights",
        tags=["Events"],
        parameters=[
            OpenApiParameter(
                "v", str, description="The version the phone has; unchanged reply when equal"
            )
        ],
        responses={200: LiveFeedSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = _published_event(request, slug)
        if festival is None:
            return Response({"detail": "Festival not found."}, status=status.HTTP_404_NOT_FOUND)
        feed = cached_feed(festival)
        volunteers.tell_organizers(festival)
        news.tell_waiting(festival)
        needs.tick(festival)
        live_mods = list(
            ActivityModule.objects.filter(
                festival=festival,
                live_status=ActivityModule.LiveStatus.LIVE,
            ).order_by("display_order", "name")
        )
        live_sig = (
            hashlib.sha1(
                "|".join(f"{m.id}:{m.live_status}:{m.version}" for m in live_mods).encode()
            ).hexdigest()[:8]
            if live_mods
            else "none"
        )
        version = f"{feed['version']}-{live_sig}"
        if request.query_params.get("v") == version:
            return Response({"version": version, "unchanged": True})
        return Response(
            {
                **feed,
                "version": version,
                "live_modules": [
                    {
                        "id": str(m.id),
                        "name": m.name,
                        "name_hi": m.name_hi,
                        "slug": m.slug,
                        "kind": m.kind,
                        "template_type": m.template_type,
                        "live_status": m.live_status,
                        "live_started_at": m.live_started_at,
                        "live_ended_at": m.live_ended_at,
                    }
                    for m in live_mods
                ],
            }
        )


class FestivalNoticeListCreateView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="listFestivalNotices",
        summary="The event's notices, and whether the signed-in person may post",
        tags=["Events"],
        responses={200: EventNoticeListSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = _published_event(request, slug)
        if festival is None:
            return Response({"detail": "Festival not found."}, status=status.HTTP_404_NOT_FOUND)
        notices = EventNotice.objects.filter(festival=festival, is_removed=False).select_related(
            "module"
        )
        return Response(
            {
                "can_post": can_post_notice(_request_profile(request), festival.id),
                "notices": [notice_item(n) for n in notices[:100]],
            }
        )

    @extend_schema(
        operation_id="createFestivalNotice",
        summary="Post a notice (the event's Organizers and Editors)",
        tags=["Events"],
        request=EventNoticeWriteSerializer,
        responses={201: EventNoticeSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        profile = _request_profile(request)
        if not can_post_notice(profile, festival.id):
            return Response(
                {"detail": "Only the event's Organizers and Editors can post notices."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = EventNoticeWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        module = _notice_module(festival, data.get("module_id"))
        notice = EventNotice.objects.create(
            festival=festival,
            circular_number=data.get("circular_number", "").strip(),
            title=data.get("title", "").strip(),
            title_hi=data.get("title_hi", "").strip(),
            text=data.get("text", "").strip(),
            text_hi=data.get("text_hi", "").strip(),
            important=data.get("important", False),
            module=module,
            author=profile,
        )
        _forget_feed(festival)
        push.notify_notice(notice)
        return Response(notice_item(notice), status=status.HTTP_201_CREATED)


def _notice_module(festival: Festival, module_id: Any) -> ActivityModule | None:
    if not module_id:
        return None
    return ActivityModule.objects.filter(festival=festival, pk=module_id).first()


def _forget_feed(festival: Festival) -> None:
    from django.core.cache import cache

    cache.delete(f"moc_community:live:{festival.id}")


class NoticeDetailView(APIView):
    permission_classes = [IsAuthenticatedMember]

    def _load(self, request: Request, notice_id: str) -> tuple[EventNotice | None, Response | None]:
        notice = get_object_or_404(
            EventNotice.objects.select_related("festival", "module"), pk=notice_id
        )
        if notice.is_removed or not can_post_notice(_request_profile(request), notice.festival_id):
            return None, Response(
                {"detail": "Only the event's Organizers and Editors can change notices."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return notice, None

    @extend_schema(
        operation_id="updateNotice",
        summary="Edit a notice",
        tags=["Events"],
        request=EventNoticeWriteSerializer,
        responses={200: EventNoticeSerializer},
    )
    def patch(self, request: Request, notice_id: str) -> Response:
        notice, denied = self._load(request, notice_id)
        if denied is not None:
            return denied
        serializer = EventNoticeWriteSerializer(notice, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        for field in ("circular_number", "title", "title_hi", "text", "text_hi"):
            if field in data:
                setattr(notice, field, data[field].strip())
        if "important" in data:
            notice.important = data["important"]
        if "module_id" in data:
            notice.module = _notice_module(notice.festival, data["module_id"])
        notice.edited_at = timezone.now()
        notice.save()
        _forget_feed(notice.festival)
        push.notify_notice(notice)
        return Response(notice_item(notice))

    @extend_schema(
        operation_id="removeNotice",
        summary="Remove a notice",
        tags=["Events"],
        responses={204: None},
    )
    def delete(self, request: Request, notice_id: str) -> Response:
        notice, denied = self._load(request, notice_id)
        if denied is not None:
            return denied
        notice.is_removed = True
        notice.save(update_fields=["is_removed", "updated_at"])
        _forget_feed(notice.festival)
        return Response(status=status.HTTP_204_NO_CONTENT)


INFO_FIELDS = (
    "how_to_reach",
    "how_to_reach_hi",
    "map_link",
    "timings",
    "timings_hi",
    "facilities",
    "facilities_hi",
    "places",
    "qa",
    "contacts",
)


def _info_payload(info: EventInfo | None, can_edit: bool) -> dict[str, Any]:
    data: dict[str, Any] = {
        f: getattr(info, f) if info else ([] if f in ("places", "qa", "contacts") else "")
        for f in INFO_FIELDS
    }
    contacts = []
    for c in data["contacts"]:
        contact = dict(c)
        # Constitution II: a phone is public only when the person agreed to show it.
        if not can_edit and not contact.get("show_phone"):
            contact["phone"] = ""
        contacts.append(contact)
    data["contacts"] = contacts
    data["can_edit"] = can_edit
    return data


class FestivalInfoView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getFestivalInfo",
        summary="The event's info desk: how to reach, places, timings, facilities, Q&A, contacts",
        tags=["Events"],
        responses={200: EventInfoSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = _published_event(request, slug)
        if festival is None:
            return Response({"detail": "Festival not found."}, status=status.HTTP_404_NOT_FOUND)
        info = EventInfo.objects.filter(festival=festival).first()
        can_edit = can_edit_event_info(_request_profile(request), festival.id)
        return Response(_info_payload(info, can_edit))

    @extend_schema(
        operation_id="updateFestivalInfo",
        summary="Save the event's info desk (the event's Organizers and the site's Editors)",
        tags=["Events"],
        request=EventInfoSerializer,
        responses={200: EventInfoSerializer},
    )
    def put(self, request: Request, slug: str) -> Response:
        festival = get_object_or_404(Festival, slug=slug, is_casual_bucket=False)
        if not can_edit_event_info(_request_profile(request), festival.id):
            return Response(
                {"detail": "Only the event's Organizers and Editors can change its info."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = EventInfoSerializer(data=request.data, context={"festival": festival})
        serializer.is_valid(raise_exception=True)
        info, _ = EventInfo.objects.get_or_create(festival=festival)
        for field in INFO_FIELDS:
            setattr(info, field, serializer.validated_data.get(field, getattr(info, field)))
        info.save()
        return Response(_info_payload(info, True))


# --- follows and phone alerts (spec 019, Part C) --------------------------------------------------


def _follow_items(festival: Festival, ids: set[str]) -> list[dict[str, Any]]:
    """Followed players' matches: live and coming ones first, then the last few results."""
    if not ids:
        return []
    now = timezone.now()
    mine = (
        Match.objects.filter(category__module__festival=festival)
        .filter(Q(side_a_registration_id__in=ids) | Q(side_b_registration_id__in=ids))
        .select_related(*_MATCH_RELATED)
    )
    coming = list(
        mine.filter(status__in=[Match.Status.IN_PROGRESS, Match.Status.SCHEDULED]).order_by(
            "-status", "scheduled_at", "round_number"
        )[:8]
    )
    coming.sort(key=lambda m: (m.status != Match.Status.IN_PROGRESS, m.scheduled_at or now))
    done = list(
        mine.filter(status__in=[Match.Status.COMPLETED, Match.Status.WALKOVER])
        .exclude(side_a_registration__isnull=True)
        .exclude(side_b_registration__isnull=True)
        .order_by("-updated_at")[:4]
    )
    return [match_item(m, now) for m in coming + done]


def _festival_registration_ids(festival: Festival, ids: list[Any]) -> list[Any]:
    return list(
        EventRegistration.objects.filter(
            id__in=ids, category__module__festival=festival
        ).values_list("id", flat=True)
    )


def _festival_match_ids(festival: Festival, ids: list[Any]) -> list[Any]:
    return list(
        Match.objects.filter(id__in=ids, category__module__festival=festival).values_list(
            "id", flat=True
        )
    )


def _uuids(text: str) -> list[uuid.UUID]:
    out = []
    for value in [i.strip() for i in text.split(",") if i.strip()][:200]:
        try:
            out.append(uuid.UUID(value))
        except ValueError:
            continue
    return out


class FestivalFollowsView(APIView):
    """Followed players and teams of one event, with their matches (My event)."""

    permission_classes = [AllowAny]

    def _state(
        self, request: Request, festival: Festival, device: set[str], matches: set[str]
    ) -> dict[str, Any]:
        profile = _request_profile(request)
        followed = push.member_follow_ids(profile, festival) | device
        own = push.own_registration_ids(profile, festival)
        return {
            "signed_in": profile is not None,
            "followed": sorted(followed),
            "own": sorted(own),
            "matches": sorted(push.member_match_ids(profile, festival) | matches),
            "items": _follow_items(festival, followed | own),
        }

    @extend_schema(
        operation_id="getFestivalFollows",
        summary="Followed players and teams of an event and their matches",
        tags=["Events"],
        parameters=[
            OpenApiParameter("ids", str, description="Comma-separated ids followed on the device"),
            OpenApiParameter("matches", str, description="Comma-separated matches of the device"),
        ],
        responses={200: FollowStateSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival = _published_event(request, slug)
        if festival is None:
            return Response({"detail": "Festival not found."}, status=status.HTTP_404_NOT_FOUND)
        params = request.query_params
        ids = _festival_registration_ids(festival, _uuids(params.get("ids", "")))
        matches = _festival_match_ids(festival, _uuids(params.get("matches", "")))
        device, waits = {str(i) for i in ids}, {str(i) for i in matches}
        return Response(self._state(request, festival, device, waits))

    @extend_schema(
        operation_id="changeFestivalFollows",
        summary="Follow or unfollow players and teams (signed-in members)",
        tags=["Events"],
        request=FollowChangeSerializer,
        responses={200: FollowStateSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival = _published_event(request, slug)
        if festival is None:
            return Response({"detail": "Festival not found."}, status=status.HTTP_404_NOT_FOUND)
        profile = _request_profile(request)
        if profile is None:
            return Response(
                {"detail": "Sign in to save follows."}, status=status.HTTP_403_FORBIDDEN
            )
        serializer = FollowChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        for reg_id in _festival_registration_ids(festival, data["add"]):
            Follow.objects.get_or_create(member=profile, registration_id=reg_id)
        if data["remove"]:
            Follow.objects.filter(
                member=profile,
                registration_id__in=data["remove"],
                registration__category__module__festival=festival,
            ).delete()
        for match_id in _festival_match_ids(festival, data["add_matches"]):
            MatchFollow.objects.get_or_create(member=profile, match_id=match_id)
        if data["remove_matches"]:
            MatchFollow.objects.filter(
                member=profile,
                match_id__in=data["remove_matches"],
                match__category__module__festival=festival,
            ).delete()
        return Response(self._state(request, festival, set(), set()))


class PushKeyView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getPushKey",
        summary="The public key phones need to turn alerts on",
        tags=["Events"],
        responses={200: PushKeySerializer},
    )
    def get(self, request: Request) -> Response:
        on = push.enabled()
        return Response(
            {"enabled": on, "public_key": settings.WEBPUSH_VAPID_PUBLIC_KEY if on else ""}
        )


class PushSubscribeView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="subscribePush",
        summary="Turn phone alerts on (or update the device's follows) for one event",
        tags=["Events"],
        request=PushSubscribeSerializer,
        responses={200: PushResultSerializer},
    )
    def post(self, request: Request) -> Response:
        if not push.enabled():
            return Response(
                {"detail": "Alerts are off."}, status=status.HTTP_503_SERVICE_UNAVAILABLE
            )
        serializer = PushSubscribeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        festival = _published_event(request, data["festival"])
        if festival is None:
            return Response({"detail": "Festival not found."}, status=status.HTTP_404_NOT_FOUND)
        follows = [str(i) for i in _festival_registration_ids(festival, data["follows"])]
        defaults: dict[str, Any] = {
            "p256dh": data["keys"]["p256dh"],
            "auth": data["keys"]["auth"],
            "language": data["language"],
            "follows": follows,
            "matches": [str(i) for i in _festival_match_ids(festival, data["matches"])],
        }
        profile = _request_profile(request)
        if profile is not None:
            defaults["member"] = profile
        PushSubscription.objects.update_or_create(
            festival=festival, endpoint=data["endpoint"], defaults=defaults
        )
        return Response({"ok": True})


class PushUnsubscribeView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="unsubscribePush",
        summary="Turn phone alerts off for one event on this device",
        tags=["Events"],
        request=PushUnsubscribeSerializer,
        responses={200: PushResultSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = PushUnsubscribeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        PushSubscription.objects.filter(
            festival__slug=data["festival"], endpoint=data["endpoint"]
        ).delete()
        return Response({"ok": True})


# --- spec 021: enter many people into a group ---------------------------------------------------

ACTIVE_ENTRY = [EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN]


class _BulkCapExceededError(Exception):
    def __init__(self, payload: dict[str, Any]) -> None:
        super().__init__("entry_limit_exceeded")
        self.payload = payload


def enter_people(
    category: EventCategory,
    member_ids: list[Any],
    actor: Any,
    *,
    override_cap: bool = False,
) -> dict[str, int]:
    """Solo entries for the given cards; people already in (or deleted cards) are not added."""
    wanted = list(dict.fromkeys(str(i) for i in member_ids))
    cards = {
        str(m.pk): m for m in MemberProfile.objects.filter(pk__in=wanted, deleted_at__isnull=True)
    }
    already = {
        str(i)
        for i in category.registrations.filter(
            member_id__in=list(cards), status__in=ACTIVE_ENTRY
        ).values_list("member_id", flat=True)
    }
    to_add = [cards[mid] for mid in wanted if mid in cards and mid not in already]
    overridden_entries: list[dict[str, Any]] = []
    if to_add and not category.module.festival.is_casual_bucket:
        for card in to_add:
            cap = evaluate_member_combined_caps(category.module.festival, card, [category.module])
            if not cap["ok"]:
                overridden_entries.append(
                    {"member_id": str(card.id), "violations": cap["violations"]}
                )
        if overridden_entries and not override_cap:
            first = overridden_entries[0]
            raise _BulkCapExceededError(
                {
                    "code": "entry_limit_exceeded",
                    "detail": "entry_limit_exceeded",
                    "member_id": first["member_id"],
                    **first["violations"][0],
                    "exceeded_member_ids": [e["member_id"] for e in overridden_entries],
                }
            )

    now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    added = 0
    misfits = 0  # spec 011: staff may enter people who do not fit; they are told how many
    with transaction.atomic():
        entries = []
        for card in to_add:
            entries.append(
                EventRegistration.objects.create(
                    category=category,
                    member=card,
                    status=EventRegistration.Status.REGISTERED,
                    registered_by=actor,
                    version=1,
                    field_updated_at={"status": now_iso},
                )
            )
            added += 1
            if not eligibility.fits(card, category).ok:
                misfits += 1
        if overridden_entries:
            record(
                actor,
                "registration.cap_overridden",
                "category",
                category.pk,
                category.display_name,
                {
                    "override_cap": True,
                    "member_ids": [e["member_id"] for e in overridden_entries],
                    "count": len(overridden_entries),
                },
            )
    return {
        "added": added,
        "misfits": misfits,
        "already": len([i for i in wanted if i in already]),
        "skipped": len([i for i in wanted if i not in cards]),
    }


class CategoryBulkEntryView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="enterManyInCategory",
        summary="Enter many people into a singles group at once (staff)",
        tags=["Events"],
        request=BulkEntryRequestSerializer,
        responses={200: BulkEntryResultSerializer},
    )
    def post(self, request: Request, category_id: str) -> Response:
        profile = _request_profile(request)
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"), pk=category_id
        )
        if not can_enter_people(profile, category.module):
            return Response(
                {"detail": "Only the event's staff can enter people."},
                status=status.HTTP_403_FORBIDDEN,
            )
        need_unlocked(profile, category.module.festival)
        if category.entry_type != EventCategory.EntryType.SOLO:
            return Response(
                {"detail": "Pairs and teams are entered one by one with their players."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = BulkEntryRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        override_cap = bool(serializer.validated_data.get("override_cap", False))
        if override_cap and not can_manage_festival(profile, category.module.festival_id):
            return Response(
                {
                    "code": "override_cap_forbidden",
                    "detail": "Only Festival Organizers or Admins can override entry limits.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            result = enter_people(
                category,
                serializer.validated_data["member_ids"],
                profile,
                override_cap=override_cap,
            )
        except _BulkCapExceededError as exc:
            return Response(exc.payload, status=status.HTTP_409_CONFLICT)
        return Response(result)


class CategoryJoinCheckView(APIView):
    """Spec 011 Part B: can I join this group? Open to all; signed-out people see sign_in."""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="checkCategoryJoin",
        summary="What the Join button says for the person asking",
        tags=["Events"],
        responses={200: JoinCheckSerializer},
    )
    def get(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival", "division"), pk=category_id
        )
        profile = _request_profile(request)
        if not can_view_festival(profile, category.module.festival):
            return Response({"detail": "Category not found."}, status=status.HTTP_404_NOT_FOUND)
        check = eligibility.join_check(profile, category)
        if (
            profile is not None
            and check["state"] != "joined"
            and not category.module.festival.is_casual_bucket
        ):
            cap = evaluate_member_combined_caps(
                category.module.festival, profile, [category.module]
            )
            if not cap["ok"]:
                if "entry_limit_exceeded" not in check["problems"]:
                    check["problems"].append("entry_limit_exceeded")
                if check["state"] == "open":
                    check["state"] = "not_fit"
        return Response(JoinCheckSerializer(check).data)


class MyEntriesView(APIView):
    """Spec 011 Part B: the groups I am entered in (alone, in a pair or in a team)."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="listMyEntries",
        summary="My entries in events",
        tags=["Events"],
        responses={200: MyEntrySerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        profile = _request_profile(request)
        regs = list(
            EventRegistration.objects.filter(status__in=eligibility.ACTIVE)
            .filter(Q(member=profile) | Q(team__members__member=profile))
            .filter(category__module__festival__is_casual_bucket=False)
            .select_related("category__module__festival", "category__module__activity_type", "team")
            .distinct()
            .order_by("-category__module__festival__start_date", "created_at")
        )
        # Spec 030 (Q3: A): batch-load confirmed calling slots for locked categories only.
        locked_queue_cat_ids = {r.category_id for r in regs if r.category.calling_queue_locked}
        perf_by_reg_id: dict[uuid.UUID, PerformanceEntry] = {}
        now_on_stage_by_cat_id: dict[uuid.UUID, int | None] = {}
        if locked_queue_cat_ids:
            for perf in PerformanceEntry.objects.filter(
                category_id__in=locked_queue_cat_ids,
                registration_id__in=[r.id for r in regs],
            ):
                perf_by_reg_id[perf.registration_id] = perf
            for cat_id, slot in (
                PerformanceEntry.objects.filter(
                    category_id__in=locked_queue_cat_ids,
                    status=PerformanceEntry.Status.PERFORMING,
                )
                .order_by("order_number", "created_at")
                .values_list("category_id", "order_number")
            ):
                if cat_id not in now_on_stage_by_cat_id:
                    now_on_stage_by_cat_id[cat_id] = slot
        rows = []
        for r in regs:
            cat = r.category
            mod = cat.module
            fest = mod.festival
            perf = perf_by_reg_id.get(r.id) if cat.calling_queue_locked else None
            rows.append(
                {
                    "registration_id": r.pk,
                    "status": r.status,
                    "team_name": r.team.name if r.team else "",
                    "festival_slug": fest.slug,
                    "festival_title": fest.title,
                    "festival_title_hi": fest.title_hi,
                    "start_date": fest.start_date,
                    "end_date": fest.end_date,
                    "module_slug": mod.slug,
                    "module_name": mod.name,
                    "module_name_hi": mod.name_hi,
                    "icon": mod.activity_type.icon if mod.activity_type else "",
                    "category_id": cat.pk,
                    "category_name": cat.name,
                    "category_name_hi": cat.name_hi,
                    "can_withdraw": eligibility.can_withdraw(profile, r),
                    "lists_locked": fest.lists_locked,
                    "calling_slot_number": perf.order_number if perf is not None else None,
                    "calling_session_starts_at": (
                        cat.calling_session_starts_at if perf is not None else None
                    ),
                    "calling_stage_label": (cat.calling_stage_label if perf is not None else ""),
                    "calling_stage_label_hi": (
                        cat.calling_stage_label_hi if perf is not None else ""
                    ),
                    "calling_entry_status": perf.status if perf is not None else None,
                    "calling_now_on_stage_slot": (
                        now_on_stage_by_cat_id.get(cat.id) if perf is not None else None
                    ),
                }
            )
        return Response(MyEntrySerializer(rows, many=True).data)


class WinnersListView(APIView):
    """Spec 011 Part C: winners of all published events (filters: year, activity, group)."""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="listAllWinners",
        summary="Winners of all events, newest first",
        tags=["Events"],
        parameters=[
            OpenApiParameter("year", int, required=False),
            OpenApiParameter("activity", str, required=False),
            OpenApiParameter("group", str, required=False),
        ],
        responses={200: WinnersPageSerializer},
    )
    def get(self, request: Request) -> Response:
        try:
            year = int(request.query_params.get("year") or 0) or None
        except ValueError:
            year = None
        data = all_winners(
            request,
            year=year,
            activity=str(request.query_params.get("activity") or ""),
            group=str(request.query_params.get("group") or ""),
        )
        return Response(WinnersPageSerializer(data).data)


class MemberMedalsView(APIView):
    """Spec 011 Part C: a member's medals. Signed-in members see people in the directory and
    themselves; only the name, photo and places are given."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getMemberMedals",
        summary="A member's medals (name, photo and places only)",
        tags=["Events"],
        responses={200: MemberMedalsSerializer},
    )
    def get(self, request: Request, member_id: str) -> Response:
        viewer = _request_profile(request)
        member = MemberProfile.objects.filter(pk=member_id, deleted_at__isnull=True).first()
        visible = member is not None and (
            member.pk == getattr(viewer, "pk", None)
            or (member.directory_opt_in and not member.is_guest_profile)
        )
        if not visible:
            return Response({"detail": "Member not found."}, status=status.HTTP_404_NOT_FOUND)
        avatar = None
        if member.avatar:
            avatar = request.build_absolute_uri(member.avatar.url)
        data = {
            "id": member.pk,
            "full_name": member.full_name,
            "avatar_url": avatar,
            "medals": member_medals(member),
        }
        return Response(MemberMedalsSerializer(data).data)


def _managed_festival(request: Request, slug: str) -> tuple[Festival | None, Response | None]:
    festival = Festival.objects.filter(slug=slug, is_casual_bucket=False).first()
    if festival is None:
        return None, Response({"detail": "Event not found."}, status=status.HTTP_404_NOT_FOUND)
    if not can_manage_festival(_request_profile(request), festival.id):
        return None, Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
    return festival, None


class FestivalSetActivitiesView(APIView):
    """Spec 011 Part D, helper step 2: the event's activities are the ticked library ones."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="setEventActivities",
        summary="Set the event's activities from the library",
        tags=["Events"],
        request=SetActivitiesSerializer,
        responses={200: SetupResultSerializer},
    )
    def put(self, request: Request, slug: str) -> Response:
        festival, refusal = _managed_festival(request, slug)
        if refusal is not None:
            return refusal
        serializer = SetActivitiesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = setup.set_activities(festival, serializer.validated_data["activity_type_ids"])
        return Response(SetupResultSerializer(result).data)


class ModuleSetGroupsView(APIView):
    """Spec 011 Part D, helper step 3: the activity's groups are the ticked library ones."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="setActivityGroups",
        summary="Set an activity's groups from the library",
        tags=["Events"],
        request=SetGroupsSerializer,
        responses={200: SetupResultSerializer},
    )
    def put(self, request: Request, module_id: str) -> Response:
        module = get_object_or_404(
            ActivityModule.objects.select_related("activity_type"), pk=module_id
        )
        if not can_manage_festival(_request_profile(request), module.festival_id):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        serializer = SetGroupsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = setup.set_groups(module, serializer.validated_data["division_ids"])
        return Response(SetupResultSerializer(result).data)


class ModuleCombineCategoriesView(APIView):
    """Spec 022 US1: combine Play format, Group, and Age tier modules into game lists."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="combineModuleCategories",
        summary="Create game lists from selected category module combinations",
        tags=["Events"],
        request=CombineCategoriesSerializer,
        responses={200: CombineCategoriesResultSerializer},
    )
    def post(self, request: Request, module_id: str) -> Response:
        module = get_object_or_404(
            ActivityModule.objects.select_related("activity_type"), pk=module_id
        )
        profile = _request_profile(request)
        if not can_manage_festival(profile, module.festival_id):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        serializer = CombineCategoriesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            created, skipped = category_modules.combine_categories(
                module,
                serializer.validated_data["combinations"],
                actor=profile,
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {
                "created": EventCategorySerializer(created, many=True).data,
                "skipped": skipped,
            }
        )


class CategoryPodiumView(APIView):
    """Spec 022 / Spec 030: pick and publish 1st/2nd/3rd winners (with ties & notes)."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getCategoryPodium",
        summary="Read current explicit or computed 1st/2nd/3rd winners for a category",
        tags=["Events"],
        responses={200: QuickPodiumResponseSerializer},
    )
    def get(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"), pk=category_id
        )
        if not can_enter_places(_request_profile(request), category):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        manual_rows = list(
            category.manual_podium.select_related(
                "registration__member", "registration__team"
            ).order_by("rank", "created_at")
        )
        if manual_rows:
            places = [
                p
                for r in manual_rows
                if (p := _podium_place(r.rank, r.registration, request, result_note=r.result_note))
            ]
        else:
            places = category_podium(category, request)
        return Response(
            {
                "places": places,
                "winners_published": category.winners_published,
                "category_version": category.version,
            }
        )

    @extend_schema(
        operation_id="saveCategoryPodium",
        summary="Save and publish explicit 1st/2nd/3rd winners picked from a category's list",
        tags=["Events"],
        request=QuickPodiumWriteSerializer,
        responses={200: QuickPodiumResponseSerializer},
    )
    def put(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"), pk=category_id
        )
        profile = _request_profile(request)
        if not can_enter_places(profile, category):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        serializer = QuickPodiumWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            assert_activity_editable(
                profile,
                category.module,
                override_not_live=serializer.validated_data.get("override_not_live", False),
                action_label="podium.save",
            )
        except LiveGuardError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        try:
            places = save_quick_podium(
                category,
                serializer.validated_data["places"],
                publish=serializer.validated_data["publish"],
                actor=profile,
                request=request,
            )
        except ValueError as exc:
            code = exc.code if isinstance(exc, PodiumError) else "invalid_podium_places"
            return Response({"code": code, "detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {
                "places": places,
                "winners_published": category.winners_published,
                "category_version": category.version,
            }
        )

    @extend_schema(
        operation_id="clearCategoryPodium",
        summary="Clear explicit quick podium winners for a category",
        tags=["Events"],
        responses={204: None},
    )
    def delete(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"), pk=category_id
        )
        profile = _request_profile(request)
        if not can_enter_places(profile, category):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        override_not_live = str(request.query_params.get("override_not_live") or "").lower() in (
            "1",
            "true",
            "yes",
        )
        try:
            assert_activity_editable(
                profile,
                category.module,
                override_not_live=override_not_live,
                action_label="podium.clear",
            )
        except LiveGuardError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        clear_quick_podium(category, actor=profile)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CategoryPodiumHeatListCreateView(APIView):
    """Spec 030: list, manually create, or auto-generate balanced Direct Podium heats."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="listCategoryPodiumHeats",
        summary="List Direct Podium heats for a category",
        tags=["Events"],
        responses={200: DirectPodiumHeatListResponseSerializer},
    )
    def get(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"), pk=category_id
        )
        if not can_enter_places(_request_profile(request), category):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        heats = list(category.podium_heats.order_by("round_number", "heat_number", "created_at"))
        return Response({"heats": DirectPodiumHeatSerializer(heats, many=True).data})

    @extend_schema(
        operation_id="createOrGenerateCategoryPodiumHeats",
        summary="Create a single heat or auto-generate balanced heats for a category",
        tags=["Events"],
        request=DirectPodiumHeatCreateOrGenerateSerializer,
        responses={201: DirectPodiumHeatListResponseSerializer},
    )
    def post(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"), pk=category_id
        )
        profile = _request_profile(request)
        if not can_enter_places(profile, category):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        serializer = DirectPodiumHeatCreateOrGenerateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            assert_activity_editable(
                profile,
                category.module,
                override_not_live=data.get("override_not_live", False),
                action_label=f"podium_heat.{data['action']}",
            )
        except LiveGuardError as exc:
            return Response(exc.to_payload(), status=exc.http_status)

        try:
            if data["action"] == "generate":
                heats = generate_balanced_heats(
                    category,
                    round_number=data["round_number"],
                    heat_size=data["heat_size"],
                    heat_count=data["heat_count"],
                    only_checked_in=data["only_checked_in"],
                    replace_existing_round=data["replace_existing_round"],
                    actor=profile,
                )
            else:
                create_podium_heat(
                    category,
                    heat_id=data.get("id"),
                    round_number=data["round_number"],
                    heat_number=data.get("heat_number"),
                    label=data.get("label", ""),
                    is_final=data.get("is_final", False),
                    status=data.get("status", DirectPodiumHeat.Status.PENDING),
                    participant_registration_ids=[
                        str(uid) for uid in data.get("participant_registration_ids", [])
                    ],
                    qualifier_registration_ids=[
                        str(uid) for uid in data.get("qualifier_registration_ids", [])
                    ],
                    notes=data.get("notes", ""),
                    actor=profile,
                )
                heats = list(
                    category.podium_heats.order_by("round_number", "heat_number", "created_at")
                )
        except DirectPodiumError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        return Response(
            {"heats": DirectPodiumHeatSerializer(heats, many=True).data},
            status=status.HTTP_201_CREATED,
        )


class DirectPodiumHeatDetailView(APIView):
    """Spec 030: update or delete a single Direct Podium heat."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="updateDirectPodiumHeat",
        summary="Update a Direct Podium heat (participants, qualifiers, status, notes)",
        tags=["Events"],
        request=DirectPodiumHeatUpdateSerializer,
        responses={200: DirectPodiumHeatSerializer},
    )
    def patch(self, request: Request, heat_id: str) -> Response:
        heat = get_object_or_404(
            DirectPodiumHeat.objects.select_related("category__module__festival"),
            pk=heat_id,
        )
        profile = _request_profile(request)
        if not can_enter_places(profile, heat.category):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        serializer = DirectPodiumHeatUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        override_not_live = data.pop("override_not_live", False)
        try:
            assert_activity_editable(
                profile,
                heat.category.module,
                override_not_live=override_not_live,
                action_label="podium_heat.update",
            )
        except LiveGuardError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        for key in ("participant_registration_ids", "qualifier_registration_ids"):
            if key in data:
                data[key] = [str(uid) for uid in data[key]]
        try:
            updated = update_podium_heat(heat, actor=profile, **data)
        except DirectPodiumError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        return Response(DirectPodiumHeatSerializer(updated).data)

    @extend_schema(
        operation_id="deleteDirectPodiumHeat",
        summary="Delete a Direct Podium heat",
        tags=["Events"],
        responses={204: None},
    )
    def delete(self, request: Request, heat_id: str) -> Response:
        heat = get_object_or_404(
            DirectPodiumHeat.objects.select_related("category__module__festival"),
            pk=heat_id,
        )
        profile = _request_profile(request)
        if not can_enter_places(profile, heat.category):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        override_not_live = str(request.query_params.get("override_not_live") or "").lower() in (
            "1",
            "true",
            "yes",
        )
        try:
            assert_activity_editable(
                profile,
                heat.category.module,
                override_not_live=override_not_live,
                action_label="podium_heat.delete",
            )
        except LiveGuardError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        delete_podium_heat(heat, actor=profile)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CategoryPodiumHeatAdvanceView(APIView):
    """Spec 030: advance deduplicated qualifiers from one round into the next round / Final."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="advanceCategoryPodiumHeats",
        summary="Advance qualifiers from a round into the next round or Final heat",
        tags=["Events"],
        request=DirectPodiumHeatAdvanceSerializer,
        responses={201: DirectPodiumHeatListResponseSerializer},
    )
    def post(self, request: Request, category_id: str) -> Response:
        category = get_object_or_404(
            EventCategory.objects.select_related("module__festival"), pk=category_id
        )
        profile = _request_profile(request)
        if not can_enter_places(profile, category):
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        serializer = DirectPodiumHeatAdvanceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            assert_activity_editable(
                profile,
                category.module,
                override_not_live=data.get("override_not_live", False),
                action_label="podium_heat.advance",
            )
        except LiveGuardError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        try:
            heats = advance_podium_heats(
                category,
                from_round_number=data["from_round_number"],
                as_final=data["as_final"],
                heat_size=data["heat_size"],
                label=data.get("label", ""),
                actor=profile,
            )
        except DirectPodiumError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        return Response(
            {"heats": DirectPodiumHeatSerializer(heats, many=True).data},
            status=status.HTTP_201_CREATED,
        )


class FestivalDashboardView(APIView):
    """Spec 011 Part D: the event's jobs in order (for the event's managers)."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getEventDashboard",
        summary="The event's jobs in order",
        tags=["Events"],
        responses={200: EventDashboardSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival, refusal = _managed_festival(request, slug)
        if refusal is not None:
            return refusal
        return Response(EventDashboardSerializer(setup.dashboard(festival)).data)


class MatchScorecardView(APIView):
    """Spec 018 Part C: the public scorecard of a match (names only, no contact details)."""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getMatchScorecard",
        summary="A match's scorecard with its players' names",
        tags=["Events"],
        responses={200: MatchScorecardSerializer},
    )
    def get(self, request: Request, match_id: str) -> Response:
        match = get_object_or_404(
            Match.objects.select_related(
                "category__module__festival",
                "side_a_registration__member",
                "side_a_registration__team",
                "side_b_registration__member",
                "side_b_registration__team",
                "winner_registration__member",
                "winner_registration__team",
            ),
            pk=match_id,
        )
        festival = match.category.module.festival
        if not can_view_festival(_request_profile(request), festival):
            return Response({"detail": "Match not found."}, status=status.HTTP_404_NOT_FOUND)
        data = {
            "match": match,
            "players": innings_svc.player_names(match),
            "festival_title": festival.title,
            "festival_title_hi": festival.title_hi,
        }
        return Response(MatchScorecardSerializer(data, context={"request": request}).data)


class MatchLiveView(APIView):
    """Spec 031 Part D: the live score of a match scored ball by ball, for polling."""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getMatchLive",
        summary="A live match's score; just 'unchanged' when ?v= is the current version",
        tags=["Events"],
        parameters=[OpenApiParameter("v", str, required=False)],
        responses={200: MatchLiveSerializer},
    )
    def get(self, request: Request, match_id: str) -> Response:
        match = get_object_or_404(
            Match.objects.select_related(
                "category__module__festival",
                "side_a_registration__team",
                "side_b_registration__team",
            ),
            pk=match_id,
        )
        if not can_view_festival(_request_profile(request), match.category.module.festival):
            return Response({"detail": "Match not found."}, status=status.HTTP_404_NOT_FOUND)
        version = str(match.version)
        if request.query_params.get("v") == version:
            response = Response({"version": version, "unchanged": True})
        else:
            body = live_summary(match, innings_svc.player_names(match))
            response = Response(MatchLiveSerializer(body).data)
        response["Cache-Control"] = "no-cache"
        return response


class MatchScoringView(APIView):
    """Spec 018 FR-006: take (or take over) the scorecard; let it go."""

    permission_classes = [IsAuthenticatedMember]

    def _match(self, request: Request, match_id: str) -> tuple[Match | None, Response | None]:
        match = get_object_or_404(
            Match.objects.select_related("category__module", "scoring_by"), pk=match_id
        )
        if not can_edit_match(_request_profile(request), match):
            return None, Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        return match, None

    @extend_schema(
        operation_id="takeMatchScoring",
        summary="Take the scorecard (or take it over)",
        tags=["Events"],
        request=ScoringTakeSerializer,
        responses={200: ScoringHoldSerializer},
    )
    def post(self, request: Request, match_id: str) -> Response:
        match, refusal = self._match(request, match_id)
        if refusal is not None:
            return refusal
        serializer = ScoringTakeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            assert_activity_editable(
                _request_profile(request),
                match.category.module,
                override_not_live=bool(serializer.validated_data.get("override_not_live", False)),
                action_label="match.scoring.take",
            )
        except LiveGuardError as exc:
            return Response(exc.to_payload(), status=exc.http_status)
        result = innings_svc.take_scoring(
            match, _request_profile(request), serializer.validated_data["take_over"]
        )
        # ok is false (still 200) when someone else holds it: the phone asks before taking over.
        return Response(ScoringHoldSerializer(result).data)

    @extend_schema(
        operation_id="releaseMatchScoring",
        summary="Let the scorecard go",
        tags=["Events"],
        responses={204: None},
    )
    def delete(self, request: Request, match_id: str) -> Response:
        match, refusal = self._match(request, match_id)
        if refusal is not None:
            return refusal
        innings_svc.let_go(match, _request_profile(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- Spec 018 Part D: figures, leaders and awards ---


class InningsStatsView(APIView):
    """Leaders from full scorecards (public; names only). Filters: event slug, year."""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getInningsStats",
        summary="Innings-game leaders (most runs, wickets, ...)",
        tags=["Events"],
        parameters=[
            OpenApiParameter("event", str, required=False),
            OpenApiParameter("year", int, required=False),
        ],
        responses={200: InningsStatsPageSerializer},
    )
    def get(self, request: Request) -> Response:
        try:
            year = int(request.query_params.get("year") or 0) or None
        except ValueError:
            year = None
        events = innings_stats.stats_events()
        slug = str(request.query_params.get("event") or "")
        festival = next((f for f in events if f.slug == slug), None)
        if slug and festival is None:
            return Response({"detail": "Event not found."}, status=status.HTTP_404_NOT_FOUND)
        data = {
            "leaders": innings_stats.leaders(festival, None if festival else year),
            "events": [
                {
                    "slug": f.slug,
                    "title": f.title,
                    "title_hi": f.title_hi,
                    "year": f.start_date.year if f.start_date else None,
                }
                for f in events
            ],
            "years": sorted({f.start_date.year for f in events if f.start_date}, reverse=True),
        }
        return Response(InningsStatsPageSerializer(data).data)


class MemberInningsFiguresView(APIView):
    """A member's figures; the same people as their medals (directory or yourself)."""

    permission_classes = [IsAuthenticatedMember]

    @extend_schema(
        operation_id="getMemberInningsFigures",
        summary="A member's innings-game figures (204 when there are none)",
        tags=["Events"],
        responses={200: InningsFiguresSerializer, 204: None},
    )
    def get(self, request: Request, member_id: str) -> Response:
        viewer = _request_profile(request)
        member = MemberProfile.objects.filter(pk=member_id, deleted_at__isnull=True).first()
        visible = member is not None and (
            member.pk == getattr(viewer, "pk", None)
            or (member.directory_opt_in and not member.is_guest_profile)
        )
        if not visible:
            return Response({"detail": "Member not found."}, status=status.HTTP_404_NOT_FOUND)
        figures = innings_stats.member_figures(member)
        if figures is None:
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(InningsFiguresSerializer(figures).data)


class FestivalAwardsView(APIView):
    """FR-007: everyone sees the published awards; the event's managers see all, with
    suggestions from the figures, and add awards."""

    permission_classes = [AllowAny]

    def _festival(self, request: Request, slug: str) -> tuple[Festival | None, bool]:
        festival = Festival.objects.filter(slug=slug, is_casual_bucket=False).first()
        viewer = _request_profile(request)
        if festival is None or not can_view_festival(viewer, festival):
            return None, False
        return festival, can_manage_festival(viewer, festival.id)

    @extend_schema(
        operation_id="listEventAwards",
        summary="The event's awards",
        tags=["Events"],
        responses={200: EventAwardsPageSerializer},
    )
    def get(self, request: Request, slug: str) -> Response:
        festival, can_edit = self._festival(request, slug)
        if festival is None:
            return Response({"detail": "Event not found."}, status=status.HTTP_404_NOT_FOUND)
        awards = festival.awards.select_related("member")
        if not can_edit:
            awards = awards.filter(published=True)
        data = {
            "awards": list(awards),
            "can_edit": can_edit,
            "suggestions": innings_stats.suggestions(festival) if can_edit else [],
            "players": innings_stats.players(festival) if can_edit else [],
        }
        return Response(EventAwardsPageSerializer(data).data)

    @extend_schema(
        operation_id="createEventAward",
        summary="Add an award (the event's managers)",
        tags=["Events"],
        request=EventAwardSerializer,
        responses={201: EventAwardSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        festival, can_edit = self._festival(request, slug)
        if festival is None:
            return Response({"detail": "Event not found."}, status=status.HTTP_404_NOT_FOUND)
        if not can_edit:
            return Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        serializer = EventAwardSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        award = serializer.save(festival=festival)
        return Response(EventAwardSerializer(award).data, status=status.HTTP_201_CREATED)


class EventAwardDetailView(APIView):
    permission_classes = [IsAuthenticatedMember]

    def _award(self, request: Request, award_id: str) -> tuple[EventAward | None, Response | None]:
        award = get_object_or_404(EventAward.objects.select_related("festival"), pk=award_id)
        if not can_manage_festival(_request_profile(request), award.festival_id):
            return None, Response({"detail": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        return award, None

    @extend_schema(
        operation_id="updateEventAward",
        summary="Change or publish an award",
        tags=["Events"],
        request=EventAwardSerializer,
        responses={200: EventAwardSerializer},
    )
    def patch(self, request: Request, award_id: str) -> Response:
        award, refusal = self._award(request, award_id)
        if refusal is not None:
            return refusal
        serializer = EventAwardSerializer(award, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        award = serializer.save()
        if "published" in serializer.validated_data:
            nominations_svc.sync_award_visibility(award)
        return Response(EventAwardSerializer(award).data)

    @extend_schema(
        operation_id="deleteEventAward",
        summary="Remove an award",
        tags=["Events"],
        responses={204: None},
    )
    def delete(self, request: Request, award_id: str) -> Response:
        award, refusal = self._award(request, award_id)
        if refusal is not None:
            return refusal
        nominations_svc.delete_award(award)
        return Response(status=status.HTTP_204_NO_CONTENT)
