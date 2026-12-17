"""DRF serializers for Festivals, Modules, Categories, Teams, Registrations, Matches & Casual."""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from accounts.models import MemberProfile
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    TeamMember,
)
from events.services.templates import normalize_template_config


def _member_avatar_url(member: MemberProfile | None, request: Any = None) -> str | None:
    if member is None or not member.avatar:
        return None
    url = member.avatar.url
    if request is not None:
        return request.build_absolute_uri(url)
    return url


class ModulePresetSerializer(serializers.Serializer):
    key = serializers.CharField()
    name = serializers.CharField()
    kind = serializers.CharField()
    template_type = serializers.CharField()
    template_config = serializers.JSONField()
    rules_summary = serializers.CharField()


class EventCategorySerializer(serializers.ModelSerializer):
    module_id = serializers.UUIDField(read_only=True)
    registrations_count = serializers.SerializerMethodField()
    matches_count = serializers.SerializerMethodField()

    class Meta:
        model = EventCategory
        fields = [
            "id",
            "module_id",
            "name",
            "entry_type",
            "format",
            "age_group_filter",
            "gender_filter",
            "max_participants",
            "registration_open",
            "registrations_count",
            "matches_count",
            "version",
            "updated_at",
        ]
        read_only_fields = ["id", "module_id", "version", "updated_at"]

    def get_registrations_count(self, obj: EventCategory) -> int:
        return obj.registrations.filter(
            status__in=[
                EventRegistration.Status.REGISTERED,
                EventRegistration.Status.CHECKED_IN,
            ]
        ).count()

    def get_matches_count(self, obj: EventCategory) -> int:
        return obj.matches.count()


class ActivityModuleSerializer(serializers.ModelSerializer):
    festival_id = serializers.UUIDField(read_only=True)
    categories = EventCategorySerializer(many=True, read_only=True)
    categories_count = serializers.SerializerMethodField()
    preset_key = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = ActivityModule
        fields = [
            "id",
            "festival_id",
            "name",
            "slug",
            "kind",
            "template_type",
            "template_config",
            "rules_summary",
            "display_order",
            "categories_count",
            "categories",
            "preset_key",
            "version",
            "updated_at",
        ]
        read_only_fields = ["id", "festival_id", "version", "updated_at"]
        extra_kwargs = {
            "slug": {"required": False, "allow_blank": True},
        }

    def get_categories_count(self, obj: ActivityModule) -> int:
        return obj.categories.count()

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        template_type = attrs.get(
            "template_type",
            self.instance.template_type
            if self.instance
            else ActivityModule.TemplateType.SETS_POINTS,
        )
        raw_config = attrs.get(
            "template_config",
            self.instance.template_config if self.instance else {},
        )
        try:
            attrs["template_config"] = normalize_template_config(template_type, raw_config)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"template_config": exc.messages[0]}) from exc
        return attrs


class FestivalListSerializer(serializers.ModelSerializer):
    modules_count = serializers.SerializerMethodField()

    class Meta:
        model = Festival
        fields = [
            "id",
            "title",
            "slug",
            "description",
            "start_date",
            "end_date",
            "venue",
            "is_published",
            "is_casual_bucket",
            "status",
            "modules_count",
            "version",
            "updated_at",
        ]
        read_only_fields = ["id", "is_casual_bucket", "version", "updated_at"]
        extra_kwargs = {
            "slug": {"required": False, "allow_blank": True},
        }

    def get_modules_count(self, obj: Festival) -> int:
        return obj.modules.count()

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        start = attrs.get("start_date", self.instance.start_date if self.instance else None)
        end = attrs.get("end_date", self.instance.end_date if self.instance else None)
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "End date cannot be before start date."})
        return attrs


class FestivalDetailSerializer(FestivalListSerializer):
    modules = ActivityModuleSerializer(many=True, read_only=True)

    class Meta(FestivalListSerializer.Meta):
        fields = [*FestivalListSerializer.Meta.fields, "modules"]


class TeamMemberPublicSerializer(serializers.ModelSerializer):
    member_id = serializers.UUIDField(read_only=True, allow_null=True)
    display_name = serializers.CharField(read_only=True)
    age_group = serializers.SerializerMethodField()

    class Meta:
        model = TeamMember
        fields = ["id", "member_id", "display_name", "guest_name", "role_label", "age_group"]

    def get_age_group(self, obj: TeamMember) -> str:
        return obj.member.age_group if obj.member else ""


class EventRegistrationPublicSerializer(serializers.ModelSerializer):
    """Privacy-safe registration projection (omits phone, email, address, DOB, claim_code)."""

    category_id = serializers.UUIDField(read_only=True)
    member_id = serializers.UUIDField(read_only=True, allow_null=True)
    team_id = serializers.UUIDField(read_only=True, allow_null=True)
    display_name = serializers.CharField(read_only=True)
    age_group = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()
    is_guest = serializers.SerializerMethodField()
    team_members = serializers.SerializerMethodField()

    class Meta:
        model = EventRegistration
        fields = [
            "id",
            "category_id",
            "member_id",
            "team_id",
            "display_name",
            "age_group",
            "avatar_url",
            "is_guest",
            "team_members",
            "status",
            "seed_number",
            "version",
            "updated_at",
        ]

    def get_age_group(self, obj: EventRegistration) -> str:
        return obj.member.age_group if obj.member else ""

    def get_avatar_url(self, obj: EventRegistration) -> str | None:
        return _member_avatar_url(obj.member, self.context.get("request"))

    def get_is_guest(self, obj: EventRegistration) -> bool:
        return bool(obj.member and obj.member.is_guest_profile)

    def get_team_members(self, obj: EventRegistration) -> list[dict[str, Any]]:
        if obj.team is None:
            return []
        return TeamMemberPublicSerializer(
            obj.team.members.select_related("member").all(), many=True
        ).data


class TeamRosterInputSerializer(serializers.Serializer):
    member_id = serializers.UUIDField(required=False, allow_null=True)
    guest_name = serializers.CharField(required=False, allow_blank=True, max_length=120)
    role_label = serializers.CharField(required=False, allow_blank=True, max_length=60)


class EventRegistrationCreateSerializer(serializers.Serializer):
    member_id = serializers.UUIDField(required=False, allow_null=True)
    team_name = serializers.CharField(required=False, allow_blank=True, max_length=120)
    teammates = TeamRosterInputSerializer(many=True, required=False)
    seed_number = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=256
    )
    status = serializers.ChoiceField(
        choices=EventRegistration.Status.choices,
        required=False,
        default=EventRegistration.Status.REGISTERED,
    )


class EventRegistrationUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=EventRegistration.Status.choices, required=False)
    seed_number = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=256
    )
    team_name = serializers.CharField(required=False, allow_blank=False, max_length=120)
    teammates = TeamRosterInputSerializer(many=True, required=False)


class MatchPublicSerializer(serializers.ModelSerializer):
    """Privacy-safe Match serializer for public brackets, standings, casual board & touch scorer."""

    category_id = serializers.UUIDField(read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    module_id = serializers.UUIDField(source="category.module_id", read_only=True)
    module_name = serializers.CharField(source="category.module.name", read_only=True)
    module_slug = serializers.CharField(source="category.module.slug", read_only=True)
    module_template_type = serializers.CharField(
        source="category.module.template_type", read_only=True
    )
    module_template_config = serializers.JSONField(
        source="category.module.template_config", read_only=True
    )
    festival_id = serializers.UUIDField(source="category.module.festival_id", read_only=True)
    festival_slug = serializers.CharField(source="category.module.festival.slug", read_only=True)
    festival_title = serializers.CharField(source="category.module.festival.title", read_only=True)
    is_casual = serializers.BooleanField(
        source="category.module.festival.is_casual_bucket", read_only=True
    )
    category_format = serializers.CharField(source="category.format", read_only=True)
    side_a_registration_id = serializers.UUIDField(read_only=True, allow_null=True)
    side_b_registration_id = serializers.UUIDField(read_only=True, allow_null=True)
    winner_registration_id = serializers.UUIDField(read_only=True, allow_null=True)
    next_match_id = serializers.UUIDField(read_only=True, allow_null=True)
    recorded_by_id = serializers.UUIDField(read_only=True, allow_null=True)
    side_a_name = serializers.CharField(read_only=True)
    side_b_name = serializers.CharField(read_only=True)
    side_a_seed = serializers.SerializerMethodField()
    side_b_seed = serializers.SerializerMethodField()

    class Meta:
        model = Match
        fields = [
            "id",
            "category_id",
            "category_name",
            "category_format",
            "module_id",
            "module_name",
            "module_slug",
            "module_template_type",
            "module_template_config",
            "festival_id",
            "festival_slug",
            "festival_title",
            "is_casual",
            "round_label",
            "round_number",
            "bracket_position",
            "next_match_id",
            "next_match_slot",
            "scheduled_at",
            "court_or_table",
            "side_a_registration_id",
            "side_b_registration_id",
            "side_a_name",
            "side_b_name",
            "side_a_seed",
            "side_b_seed",
            "score_payload",
            "winner_registration_id",
            "winner_side",
            "is_draw",
            "status",
            "notes",
            "recorded_by_id",
            "version",
            "updated_at",
        ]

    def get_side_a_seed(self, obj: Match) -> int | None:
        return obj.side_a_registration.seed_number if obj.side_a_registration else None

    def get_side_b_seed(self, obj: Match) -> int | None:
        return obj.side_b_registration.seed_number if obj.side_b_registration else None


class ManualMatchCreateSerializer(serializers.Serializer):
    side_a_registration_id = serializers.UUIDField()
    side_b_registration_id = serializers.UUIDField()
    round_label = serializers.CharField(max_length=64, default="Match")
    round_number = serializers.IntegerField(min_value=1, max_value=50, default=1)
    court_or_table = serializers.CharField(
        max_length=64, required=False, allow_blank=True, default=""
    )
    scheduled_at = serializers.DateTimeField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class MatchUpdateSerializer(serializers.Serializer):
    score_payload = serializers.JSONField(required=False)
    status = serializers.ChoiceField(choices=Match.Status.choices, required=False)
    winner_side = serializers.ChoiceField(choices=Match.Side.choices, required=False)
    is_draw = serializers.BooleanField(required=False)
    court_or_table = serializers.CharField(max_length=64, required=False, allow_blank=True)
    round_label = serializers.CharField(max_length=64, required=False)
    scheduled_at = serializers.DateTimeField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True)


class FixtureGenerateRequestSerializer(serializers.Serializer):
    checked_in_only = serializers.BooleanField(required=False, default=False)
    confirm_replace = serializers.BooleanField(required=False, default=False)


class StandingsRowSerializer(serializers.Serializer):
    registration_id = serializers.UUIDField()
    display_name = serializers.CharField()
    age_group = serializers.CharField()
    played = serializers.IntegerField()
    won = serializers.IntegerField()
    drawn = serializers.IntegerField()
    lost = serializers.IntegerField()
    score_for = serializers.FloatField()
    score_against = serializers.FloatField()
    score_diff = serializers.FloatField()
    points = serializers.FloatField()


class CategoryDetailSerializer(EventCategorySerializer):
    registrations = serializers.SerializerMethodField()
    matches = serializers.SerializerMethodField()
    standings = serializers.SerializerMethodField()

    class Meta(EventCategorySerializer.Meta):
        fields = [*EventCategorySerializer.Meta.fields, "registrations", "matches", "standings"]

    def get_registrations(self, obj: EventCategory) -> list[dict[str, Any]]:
        qs = obj.registrations.select_related("member", "team").prefetch_related(
            "team__members__member"
        )
        return EventRegistrationPublicSerializer(qs, many=True, context=self.context).data

    def get_matches(self, obj: EventCategory) -> list[dict[str, Any]]:
        qs = obj.matches.select_related(
            "category__module__festival",
            "side_a_registration__member",
            "side_a_registration__team",
            "side_b_registration__member",
            "side_b_registration__team",
            "winner_registration__member",
            "winner_registration__team",
        ).order_by("round_number", "bracket_position", "-updated_at")
        return MatchPublicSerializer(qs, many=True, context=self.context).data

    def get_standings(self, obj: EventCategory) -> list[dict[str, Any]]:
        if obj.format != EventCategory.Format.ROUND_ROBIN:
            return []
        from events.services.standings import compute_category_standings

        return compute_category_standings(obj)


class OfflineBundleSerializer(serializers.Serializer):
    downloaded_at = serializers.DateTimeField()
    festival = FestivalListSerializer()
    modules = ActivityModuleSerializer(many=True)
    categories = EventCategorySerializer(many=True)
    registrations = EventRegistrationPublicSerializer(many=True)
    matches = MatchPublicSerializer(many=True)


class CasualMatchCreateSerializer(serializers.Serializer):
    game_preset = serializers.CharField(max_length=32, default="carrom")
    opponent_member_id = serializers.UUIDField(required=False, allow_null=True)
    opponent_name = serializers.CharField(
        max_length=120, required=False, allow_blank=True, default=""
    )
    score_payload = serializers.JSONField(required=False, default=dict)
    winner_side = serializers.ChoiceField(choices=Match.Side.choices, required=False, default="")
    status = serializers.ChoiceField(
        choices=[Match.Status.IN_PROGRESS, Match.Status.COMPLETED],
        required=False,
        default=Match.Status.COMPLETED,
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class WorkAssignmentsResponseSerializer(serializers.Serializer):
    festivals = FestivalListSerializer(many=True)
    matches = MatchPublicSerializer(many=True)
