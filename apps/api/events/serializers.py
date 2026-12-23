"""DRF serializers for Festivals, Modules, Categories, Teams, Registrations, Matches & Casual."""

from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Exists, OuterRef, Q
from drf_spectacular.extensions import OpenApiSerializerExtension
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from accounts.models import MemberProfile, community_day_end
from events.models import (
    ActivityModule,
    DirectPodiumHeat,
    Division,
    EventAward,
    EventCategory,
    EventRegistration,
    EventType,
    Festival,
    JudgeScore,
    Match,
    PerformanceEntry,
    TeamMember,
)
from events.permissions import can_manage_festival, can_score_module
from events.serializers_intake import PublicCoordinatorOptionSerializer
from events.serializers_news import NewsPostSerializer
from events.services import eligibility, volunteers
from events.services.loading import groups_with_numbers
from events.services.templates import normalize_template_config

ONE_OF_TWO_MESSAGE = "Fill at least one: English or Hindi."


def require_one_of(attrs: dict[str, Any], instance: Any, en: str, hi: str) -> None:
    """Spec 020: a required text may be given in English, Hindi or both, but not left empty."""
    values = [
        str(attrs.get(key, getattr(instance, key, "") if instance is not None else "") or "")
        for key in (en, hi)
    ]
    if not any(v.strip() for v in values):
        raise serializers.ValidationError({en: ONE_OF_TWO_MESSAGE, hi: ONE_OF_TWO_MESSAGE})


class LastDateField(serializers.DateTimeField):
    """Spec 032 FR-029: a bare date (``2026-12-23``) means the whole of that day."""

    def to_internal_value(self, value: Any) -> Any:
        if isinstance(value, str) and len(value.strip()) == 10:
            try:
                return community_day_end(date.fromisoformat(value.strip()))
            except ValueError:
                pass
        return super().to_internal_value(value)


def _member_avatar_url(member: MemberProfile | None, request: Any = None) -> str | None:
    if member is None or not member.avatar:
        return None
    url = member.avatar.url
    if request is not None:
        return request.build_absolute_uri(url)
    return url


class CategoryDivisionSerializer(serializers.Serializer):
    """Spec 011: the library group a group follows (who fits)."""

    id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    age_min = serializers.IntegerField(allow_null=True)
    age_max = serializers.IntegerField(allow_null=True)
    gender = serializers.CharField()


class EventCategorySerializer(serializers.ModelSerializer):
    module_id = serializers.UUIDField(read_only=True)
    division_id = serializers.UUIDField(required=False, allow_null=True)
    division = serializers.SerializerMethodField()
    age_on = serializers.SerializerMethodField()
    registrations_count = serializers.SerializerMethodField()
    matches_count = serializers.SerializerMethodField()
    performances_count = serializers.SerializerMethodField()
    calling_slot_duration_minutes = serializers.SerializerMethodField()

    class Meta:
        model = EventCategory
        fields = [
            "id",
            "module_id",
            "name",
            "name_hi",
            "entry_type",
            "format",
            "age_group_filter",
            "gender_filter",
            "age_min",
            "age_max",
            "module_signature",
            "division_id",
            "division",
            "age_on",
            "max_participants",
            "squad_min",
            "squad_max",
            "playing",
            "registration_open",
            "winners_published",
            "winners_published_at",
            "calling_queue_locked",
            "calling_queue_locked_at",
            "calling_session_starts_at",
            "calling_slot_duration_minutes",
            "calling_stage_label",
            "calling_stage_label_hi",
            "registrations_count",
            "matches_count",
            "performances_count",
            "version",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "module_id",
            "module_signature",
            "winners_published",
            "winners_published_at",
            "calling_queue_locked",
            "calling_queue_locked_at",
            "calling_session_starts_at",
            "calling_slot_duration_minutes",
            "calling_stage_label",
            "calling_stage_label_hi",
            "version",
            "updated_at",
        ]

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_calling_slot_duration_minutes(self, obj: EventCategory) -> int | None:
        """Staff-only planning estimate (Q3: A): never exposed to public/non-staff callers."""
        member = self.context.get("member")
        if member is None:
            req = self.context.get("request")
            user = getattr(req, "user", None) if req is not None else None
            if user is not None and getattr(user, "is_authenticated", False):
                member = getattr(user, "member_profile", None)
        if member is None:
            return None
        scorable_mod_ids = self.context.get("scorable_module_ids")
        if scorable_mod_ids is not None:
            return obj.calling_slot_duration_minutes if obj.module_id in scorable_mod_ids else None
        if can_score_module(member, obj.module):
            return obj.calling_slot_duration_minutes
        return None

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        require_one_of(attrs, self.instance, "name", "name_hi")
        division_id = attrs.get("division_id")
        if division_id and not Division.objects.filter(pk=division_id).exists():
            raise serializers.ValidationError({"division_id": "Group not found."})
        return attrs

    @extend_schema_field(CategoryDivisionSerializer(allow_null=True))
    def get_division(self, obj: EventCategory) -> dict[str, Any] | None:
        d = obj.division
        if d is None:
            return None
        return {
            "id": d.pk,
            "name": d.name,
            "name_hi": d.name_hi,
            "age_min": d.age_min,
            "age_max": d.age_max,
            "gender": d.gender,
        }

    def get_age_on(self, obj: EventCategory) -> date | None:
        """The day ages are counted on (the event's first day)."""
        return obj.module.festival.start_date

    def get_registrations_count(self, obj: EventCategory) -> int:
        if hasattr(obj, "n_entries"):  # Lists count them all at once (services/loading.py).
            return obj.n_entries
        return obj.registrations.filter(
            status__in=[
                EventRegistration.Status.REGISTERED,
                EventRegistration.Status.CHECKED_IN,
            ]
        ).count()

    def get_matches_count(self, obj: EventCategory) -> int:
        return obj.n_matches if hasattr(obj, "n_matches") else obj.matches.count()

    def get_performances_count(self, obj: EventCategory) -> int:
        return obj.n_performances if hasattr(obj, "n_performances") else obj.performances.count()


class OnlyCategorySerializer(serializers.Serializer):
    name = serializers.CharField()
    name_hi = serializers.CharField(allow_blank=True)
    entry_type = serializers.ChoiceField(choices=EventCategory.EntryType.choices)


class ActivityModuleSerializer(serializers.ModelSerializer):
    festival_id = serializers.UUIDField(read_only=True)
    entry_kind = serializers.SerializerMethodField(
        help_text="Default entry style copied from the linked library activity (default: SOLO)."
    )
    categories = EventCategorySerializer(many=True, read_only=True)
    categories_count = serializers.SerializerMethodField()
    open_categories_count = serializers.SerializerMethodField(
        help_text="Groups visitors should hear about: open for entries, or with entries."
    )
    only_open_category = serializers.SerializerMethodField(
        help_text="The group, when there is only one to hear about."
    )
    registrations_count = serializers.SerializerMethodField()
    has_existing_scores = serializers.SerializerMethodField()
    coordinators = serializers.SerializerMethodField()
    entries_close_at = LastDateField(required=False, allow_null=True)
    preset_key = serializers.CharField(
        write_only=True,
        required=False,
        allow_blank=True,
        help_text="A library activity's short code (old name; prefer activity_type_id).",
    )
    activity_type_id = serializers.UUIDField(
        required=False,
        allow_null=True,
        help_text="The library activity it is made from; its rules are copied when added.",
    )

    class Meta:
        model = ActivityModule
        fields = [
            "id",
            "festival_id",
            "name",
            "name_hi",
            "slug",
            "kind",
            "entry_kind",
            "template_type",
            "template_config",
            "rules_summary",
            "rules_summary_hi",
            "entries_close_at",
            "counts_toward_cap",
            "on_entry_form",
            "intake_prompts",
            "rules_declaration_required",
            "rules_declaration_text",
            "rules_declaration_text_hi",
            "display_order",
            "live_status",
            "live_started_at",
            "live_ended_at",
            "categories_count",
            "open_categories_count",
            "only_open_category",
            "registrations_count",
            "has_existing_scores",
            "coordinators",
            "categories",
            "preset_key",
            "activity_type_id",
            "version",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "festival_id",
            "live_status",
            "live_started_at",
            "live_ended_at",
            "version",
            "updated_at",
        ]
        extra_kwargs = {
            "slug": {"required": False, "allow_blank": True},
            "counts_toward_cap": {"required": False},
            "on_entry_form": {"required": False},
            "intake_prompts": {"required": False},
            "rules_declaration_required": {"required": False},
            "rules_declaration_text": {"required": False, "allow_blank": True, "max_length": 300},
            "rules_declaration_text_hi": {
                "required": False,
                "allow_blank": True,
                "max_length": 300,
            },
        }

    def get_entry_kind(self, obj: ActivityModule) -> str:
        if obj.activity_type_id and obj.activity_type and obj.activity_type.entry_kind:
            return obj.activity_type.entry_kind
        return EventCategory.EntryType.SOLO

    def get_categories_count(self, obj: ActivityModule) -> int:
        groups = groups_with_numbers(obj)
        return obj.categories.count() if groups is None else len(groups)

    def _open_categories(self, obj: ActivityModule) -> list[dict[str, Any]]:
        groups = groups_with_numbers(obj)
        if groups is not None:
            return [
                {"name": g.name, "name_hi": g.name_hi, "entry_type": g.entry_type}
                for g in groups
                if g.registration_open or g.n_entries
            ]
        if not hasattr(obj, "_open_categories"):
            entered = EventRegistration.objects.filter(
                category=OuterRef("pk"), status__in=eligibility.ACTIVE
            )
            obj._open_categories = list(
                obj.categories.filter(Q(registration_open=True) | Exists(entered)).values(
                    "name", "name_hi", "entry_type"
                )
            )
        return obj._open_categories

    def get_open_categories_count(self, obj: ActivityModule) -> int:
        return len(self._open_categories(obj))

    @extend_schema_field(OnlyCategorySerializer(allow_null=True))
    def get_only_open_category(self, obj: ActivityModule) -> dict[str, Any] | None:
        found = self._open_categories(obj)
        return found[0] if len(found) == 1 else None

    def get_registrations_count(self, obj: ActivityModule) -> int:
        groups = groups_with_numbers(obj)
        if groups is not None:
            return sum(g.n_entries for g in groups)
        return EventRegistration.objects.filter(
            category__module=obj,
            status__in=[
                EventRegistration.Status.REGISTERED,
                EventRegistration.Status.CHECKED_IN,
            ],
        ).count()

    def get_has_existing_scores(self, obj: ActivityModule) -> bool:
        if obj.template_type != ActivityModule.TemplateType.JUDGE_RUBRIC:
            return False
        if hasattr(obj, "has_scores"):
            return obj.has_scores
        return JudgeScore.objects.filter(entry__category__module=obj).exists()

    @extend_schema_field(PublicCoordinatorOptionSerializer(many=True))
    def get_coordinators(self, obj: ActivityModule) -> list[dict[str, Any]]:
        """Public-safe coordinators for this activity (phone stripped unless show_phone=True)."""
        from events.services.intake import public_coordinators_for_module

        info = getattr(obj.festival, "info", None)
        contacts = info.contacts if info is not None and isinstance(info.contacts, list) else []
        return public_coordinators_for_module(contacts, obj.id)

    def validate_intake_prompts(self, value: Any) -> list[dict[str, Any]]:
        import re

        if value is None:
            return []
        if not isinstance(value, list):
            raise serializers.ValidationError("intake_prompts must be a list.")
        if len(value) > 10:
            raise serializers.ValidationError("At most 10 custom intake prompts are allowed.")

        key_re = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
        seen_keys: set[str] = set()
        normalized: list[dict[str, Any]] = []
        for idx, raw_item in enumerate(value):
            if not isinstance(raw_item, dict):
                raise serializers.ValidationError(f"Prompt #{idx + 1} must be an object.")
            key = str(raw_item.get("key") or "").strip().lower()
            if not key or not key_re.match(key):
                raise serializers.ValidationError(
                    f"Prompt #{idx + 1} key must be 1-40 chars (lowercase letters, digits, _ or -)."
                )
            if key in seen_keys:
                raise serializers.ValidationError(f"Duplicate prompt key: {key}.")
            seen_keys.add(key)

            label = str(raw_item.get("label") or "").strip()
            label_hi = str(raw_item.get("label_hi") or "").strip()
            if not label and not label_hi:
                raise serializers.ValidationError(
                    f"Prompt '{key}' requires at least one of label or label_hi."
                )
            if len(label) > 160 or len(label_hi) > 160:
                raise serializers.ValidationError(
                    f"Prompt '{key}' label must be 160 characters or fewer."
                )

            kind = str(raw_item.get("kind") or "").strip().lower()
            if kind not in ("text", "choice"):
                raise serializers.ValidationError(
                    f"Prompt '{key}' kind must be 'text' or 'choice'."
                )

            choices_out: list[dict[str, str]] = []
            if kind == "choice":
                raw_choices = raw_item.get("choices")
                if not isinstance(raw_choices, list) or not raw_choices:
                    raise serializers.ValidationError(
                        f"Choice prompt '{key}' requires a non-empty choices list."
                    )
                if len(raw_choices) > 20:
                    raise serializers.ValidationError(
                        f"Choice prompt '{key}' supports at most 20 choices."
                    )
                seen_choice_vals: set[str] = set()
                for c_idx, raw_choice in enumerate(raw_choices):
                    if not isinstance(raw_choice, dict):
                        raise serializers.ValidationError(
                            f"Prompt '{key}' choice #{c_idx + 1} must be an object."
                        )
                    c_val = str(raw_choice.get("value") or "").strip()
                    c_label = str(raw_choice.get("label") or "").strip()
                    c_label_hi = str(raw_choice.get("label_hi") or "").strip()
                    if not c_val or len(c_val) > 60:
                        raise serializers.ValidationError(
                            f"Prompt '{key}' choice #{c_idx + 1} requires value (1-60 chars)."
                        )
                    if c_val in seen_choice_vals:
                        raise serializers.ValidationError(
                            f"Prompt '{key}' has duplicate choice value: {c_val}."
                        )
                    seen_choice_vals.add(c_val)
                    if not c_label and not c_label_hi:
                        raise serializers.ValidationError(
                            f"Prompt '{key}' choice '{c_val}' requires label or label_hi."
                        )
                    if len(c_label) > 120 or len(c_label_hi) > 120:
                        raise serializers.ValidationError(
                            f"Prompt '{key}' choice '{c_val}' label max 120 chars."
                        )
                    choices_out.append({"value": c_val, "label": c_label, "label_hi": c_label_hi})

            normalized.append(
                {
                    "key": key,
                    "label": label,
                    "label_hi": label_hi,
                    "kind": kind,
                    "choices": choices_out,
                    "required": bool(raw_item.get("required", False)),
                    "is_public": bool(raw_item.get("is_public", False)),
                }
            )
        return normalized

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        require_one_of(attrs, self.instance, "name", "name_hi")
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


class FestivalActivitySerializer(serializers.Serializer):
    slug = serializers.CharField()
    name = serializers.CharField()
    name_hi = serializers.CharField()


class FestivalEventTypeSerializer(serializers.Serializer):
    slug = serializers.CharField()
    name = serializers.CharField(allow_blank=True)
    name_hi = serializers.CharField(allow_blank=True)
    icon = serializers.CharField(allow_blank=True)


class FestivalListSerializer(serializers.ModelSerializer):
    modules_count = serializers.SerializerMethodField()
    event_type = serializers.SerializerMethodField()
    event_type_id = serializers.UUIDField(required=False, allow_null=True)
    activities = serializers.SerializerMethodField()
    cover = serializers.ImageField(write_only=True, required=False, allow_null=True)
    cover_url = serializers.SerializerMethodField()
    phase = serializers.SerializerMethodField()
    volunteers_open = serializers.SerializerMethodField()
    entries_close_at = LastDateField(required=False, allow_null=True)

    class Meta:
        model = Festival
        fields = [
            "id",
            "title",
            "title_hi",
            "slug",
            "short_name",
            "short_name_hi",
            "description",
            "description_hi",
            "start_date",
            "end_date",
            "venue",
            "venue_hi",
            "cover",
            "cover_url",
            "is_published",
            "is_casual_bucket",
            "is_practice",
            "is_current",
            "phase",
            "status",
            "event_type",
            "event_type_id",
            "who_can_join",
            "public_intake_open",
            "entries_open_at",
            "entries_close_at",
            "lists_locked",
            "max_sports_per_person",
            "max_cultural_per_person",
            "max_total_per_person",
            "organizer_name",
            "organizer_name_hi",
            "nominations_open",
            "volunteers_open",
            "nominations_close_at",
            "nomination_instructions",
            "nomination_instructions_hi",
            "nomination_categories",
            "setup_step",
            "modules_count",
            "activities",
            "version",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "is_casual_bucket",
            "is_practice",
            "is_current",
            "version",
            "updated_at",
        ]
        extra_kwargs = {
            "slug": {"required": False, "allow_blank": True},
        }

    def get_modules_count(self, obj: Festival) -> int:
        return len(obj.modules.all())

    @extend_schema_field(FestivalEventTypeSerializer(allow_null=True))
    def get_event_type(self, obj: Festival) -> dict[str, str] | None:
        """Spec 011 Part C: the kind of event, shown on the events list."""
        e = obj.event_type
        if e is None:
            return None
        return {"slug": e.slug, "name": e.name, "name_hi": e.name_hi, "icon": e.icon}

    def validate_setup_step(self, value: int) -> int:
        if value > 5:
            raise serializers.ValidationError("bad_step")
        return value

    def validate_event_type_id(self, value: Any) -> Any:
        if value and not EventType.objects.filter(pk=value).exists():
            raise serializers.ValidationError("Event type not found.")
        return value

    @extend_schema_field(FestivalActivitySerializer(many=True))
    def get_activities(self, obj: Festival) -> list[dict[str, str]]:
        """Spec 019 US8: the events index filters by activity."""
        return [{"slug": m.slug, "name": m.name, "name_hi": m.name_hi} for m in obj.modules.all()]

    def get_cover_url(self, obj: Festival) -> str | None:
        if not obj.cover:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(obj.cover.url) if request is not None else obj.cover.url

    def get_volunteers_open(self, obj: Festival) -> bool:
        return bool(volunteers.offered(obj))

    def get_phase(self, obj: Festival) -> str:
        from events.services.current import phase_of

        return phase_of(obj)

    def validate_cover(self, value: Any) -> Any:
        if value is not None and value.size > 5 * 1024 * 1024:
            raise serializers.ValidationError("The picture must be 5 MB or smaller.")
        return value

    def validate_nomination_categories(self, value: Any) -> list[dict[str, str]]:
        import re

        if value is None:
            return []
        if not isinstance(value, list):
            raise serializers.ValidationError("nomination_categories must be a list.")
        if len(value) > 30:
            raise serializers.ValidationError("At most 30 nomination categories are allowed.")
        slug_re = re.compile(r"^[a-z0-9][a-z0-9-]{0,59}$")
        seen_slugs: set[str] = set()
        out: list[dict[str, str]] = []
        for idx, raw in enumerate(value):
            if not isinstance(raw, dict):
                raise serializers.ValidationError(f"Category #{idx + 1} must be an object.")
            slug = str(raw.get("slug") or "").strip().lower()
            if not slug or not slug_re.match(slug):
                raise serializers.ValidationError(
                    f"Category #{idx + 1} slug must be 1-60 chars ([a-z0-9-])."
                )
            if slug in seen_slugs:
                raise serializers.ValidationError(f"Duplicate category slug: {slug}.")
            seen_slugs.add(slug)
            name = str(raw.get("name") or "").strip()
            name_hi = str(raw.get("name_hi") or "").strip()
            if not name and not name_hi:
                raise serializers.ValidationError(f"Category '{slug}' requires name or name_hi.")
            if len(name) > 120 or len(name_hi) > 120:
                raise serializers.ValidationError(
                    f"Category '{slug}' name must be 120 characters or fewer."
                )
            out.append({"slug": slug, "name": name, "name_hi": name_hi})
        return out

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        require_one_of(attrs, self.instance, "title", "title_hi")
        start = attrs.get("start_date", self.instance.start_date if self.instance else None)
        end = attrs.get("end_date", self.instance.end_date if self.instance else None)
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "End date cannot be before start date."})
        opens = attrs.get(
            "entries_open_at", self.instance.entries_open_at if self.instance else None
        )
        closes = attrs.get(
            "entries_close_at", self.instance.entries_close_at if self.instance else None
        )
        if opens and closes and closes < opens:
            raise serializers.ValidationError({"entries_close_at": "close_before_open"})
        return attrs


class FestivalDetailSerializer(FestivalListSerializer):
    modules = ActivityModuleSerializer(many=True, read_only=True)

    class Meta(FestivalListSerializer.Meta):
        fields = [*FestivalListSerializer.Meta.fields, "modules"]


class TeamMemberPublicSerializer(serializers.ModelSerializer):
    member_id = serializers.UUIDField(read_only=True, allow_null=True)
    display_name = serializers.CharField(read_only=True)
    age_group = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()
    village_unit = serializers.SerializerMethodField()

    class Meta:
        model = TeamMember
        fields = [
            "id",
            "member_id",
            "display_name",
            "guest_name",
            "role_label",
            "roles",
            "age_group",
            "avatar_url",
            "village_unit",
        ]

    def get_age_group(self, obj: TeamMember) -> str:
        return obj.member.age_group if obj.member else ""

    def get_avatar_url(self, obj: TeamMember) -> str | None:
        return _member_avatar_url(obj.member, self.context.get("request"))

    def get_village_unit(self, obj: TeamMember) -> str:
        return obj.member.village_unit if obj.member else ""


class EventRegistrationPublicSerializer(serializers.ModelSerializer):
    """Privacy-safe registration view (no phone, email, address, DOB, age, father, or district)."""

    category_id = serializers.UUIDField(read_only=True)
    member_id = serializers.UUIDField(read_only=True, allow_null=True)
    team_id = serializers.UUIDField(read_only=True, allow_null=True)
    display_name = serializers.CharField(read_only=True)
    age_group = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()
    village_unit = serializers.SerializerMethodField()
    is_guest = serializers.SerializerMethodField()
    team_members = serializers.SerializerMethodField()
    team_roles = serializers.SerializerMethodField(help_text="Spec 017: the team game's roles.")
    lasting_team_id = serializers.SerializerMethodField(help_text="Spec 017: the lasting team.")
    lineup_size = serializers.SerializerMethodField(
        help_text="Spec 017: how many play in a match (the group's number, else the team game's)."
    )
    squad_max = serializers.SerializerMethodField(
        help_text="Spec 031: most players in the squad, so a phone can check it offline."
    )
    performance_summary = serializers.SerializerMethodField()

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
            "village_unit",
            "needs_partner",
            "is_guest",
            "team_members",
            "team_roles",
            "lineup_size",
            "squad_max",
            "lasting_team_id",
            "status",
            "seed_number",
            "performance_title",
            "performance_summary",
            "version",
            "updated_at",
        ]

    def get_age_group(self, obj: EventRegistration) -> str:
        return obj.member.age_group if obj.member else ""

    def get_avatar_url(self, obj: EventRegistration) -> str | None:
        return _member_avatar_url(obj.member, self.context.get("request"))

    def get_village_unit(self, obj: EventRegistration) -> str:
        return obj.member.village_unit if obj.member else ""

    def get_is_guest(self, obj: EventRegistration) -> bool:
        return bool(obj.member and obj.member.is_guest_profile)

    def get_team_members(self, obj: EventRegistration) -> list[dict[str, Any]]:
        if obj.team is None:
            return []
        loaded = "members" in getattr(obj.team, "_prefetched_objects_cache", {})
        members = obj.team.members.all()
        return TeamMemberPublicSerializer(
            members if loaded else members.select_related("member"),
            many=True,
            context=self.context,
        ).data

    def _game(self, obj: EventRegistration) -> Any:
        lasting = obj.team.lasting_team if obj.team is not None else None
        return lasting.game if lasting is not None else None

    def get_lasting_team_id(self, obj: EventRegistration) -> str | None:
        if obj.team is None or obj.team.lasting_team_id is None:
            return None
        return str(obj.team.lasting_team_id)

    def get_team_roles(self, obj: EventRegistration) -> list[dict[str, Any]]:
        game = self._game(obj)
        return list(game.roles or []) if game else []

    def get_lineup_size(self, obj: EventRegistration) -> int | None:
        if obj.team is None:
            return None
        if obj.category.playing:
            return obj.category.playing
        game = self._game(obj)
        if game is not None and game.playing:
            return game.playing
        # Spec 031: else the game's players per side (the XI may start smaller and grow).
        per_side = (obj.category.module.template_config or {}).get("players_per_team")
        try:
            return int(per_side) if per_side else None
        except (TypeError, ValueError):
            return None

    def get_squad_max(self, obj: EventRegistration) -> int | None:
        if obj.team is None:
            return None
        game = self._game(obj)
        return obj.category.squad_max or (game.squad_max if game is not None else None)

    def get_performance_summary(self, obj: EventRegistration) -> dict[str, Any] | None:
        # Lists load these ahead: .first() would ask the database again for every entry.
        perf = next(iter(obj.performance_entries.all()), None)
        if perf is None:
            return None
        published = perf.category.winners_published
        return {
            "entry_id": str(perf.id),
            "title_or_topic": perf.title_or_topic,
            "order_number": perf.order_number,
            "status": perf.status,
            "final_rank": perf.final_rank if published else None,
            "award_label": perf.award_label,
            "winners_published": published,
        }


class EventRegistrationWithWarningsSerializer(EventRegistrationPublicSerializer):
    """Public registration shape plus non-blocking pairing warnings (never includes notes)."""

    warnings = serializers.ListField(
        child=serializers.DictField(),
        read_only=True,
        required=False,
        default=list,
    )

    class Meta(EventRegistrationPublicSerializer.Meta):
        fields = [*EventRegistrationPublicSerializer.Meta.fields, "warnings"]


class EventRegistrationStaffSerializer(EventRegistrationPublicSerializer):
    """Staff registration response schema (adds optional staff-only notes and warnings)."""

    notes = serializers.CharField(
        read_only=True,
        required=False,
        allow_blank=True,
    )
    warnings = serializers.ListField(
        child=serializers.DictField(),
        read_only=True,
        required=False,
        default=list,
    )

    class Meta(EventRegistrationPublicSerializer.Meta):
        fields = [*EventRegistrationPublicSerializer.Meta.fields, "notes", "warnings"]


class _EventRegistrationStaffSchema(OpenApiSerializerExtension):
    """Mark notes and warnings optional in OpenAPI to match conditional runtime omission."""

    target_class = EventRegistrationStaffSerializer

    def map_serializer(self, auto_schema: Any, direction: str) -> dict[str, Any]:
        schema = auto_schema._map_serializer(self.target_class, direction, bypass_extensions=True)
        required = [f for f in schema.get("required", []) if f not in ("notes", "warnings")]
        if required:
            schema["required"] = required
        else:
            schema.pop("required", None)
        return schema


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
    performance_title = serializers.CharField(
        required=False, allow_blank=True, max_length=200, default=""
    )
    needs_partner = serializers.BooleanField(required=False, default=False)
    requested_partner_name = serializers.CharField(
        required=False, allow_blank=True, max_length=150, default=""
    )
    status = serializers.ChoiceField(
        choices=EventRegistration.Status.choices,
        required=False,
        default=EventRegistration.Status.REGISTERED,
    )
    notes = serializers.CharField(required=False, allow_blank=True, max_length=500, default="")
    override_cap = serializers.BooleanField(required=False, default=False)
    custom_responses = serializers.DictField(
        child=serializers.CharField(allow_blank=True, allow_null=True),
        required=False,
        default=dict,
        help_text="A member joining: answers to the activity's own questions, by question key.",
    )
    rules_declaration_accepted = serializers.BooleanField(required=False, default=False)


class EventRegistrationUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=EventRegistration.Status.choices, required=False)
    seed_number = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=256
    )
    performance_title = serializers.CharField(required=False, allow_blank=True, max_length=200)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=500)
    team_name = serializers.CharField(required=False, allow_blank=False, max_length=120)
    teammates = TeamRosterInputSerializer(many=True, required=False)
    override_cap = serializers.BooleanField(required=False, default=False)


class MatchPublicSerializer(serializers.ModelSerializer):
    """Privacy-safe Match serializer for public brackets, standings, casual board & touch scorer.

    In a list (``many=True``) the ball-by-ball list is left out of ``score_payload`` (spec 031),
    unless the context asks for ``full_score`` (the offline sync pull does).
    """

    def to_representation(self, instance: Any) -> dict[str, Any]:
        data = super().to_representation(instance)
        if self.parent is not None and not self.context.get("full_score"):
            from events.services.innings import slim_score

            data["score_payload"] = slim_score(data.get("score_payload"))
        return data

    category_id = serializers.UUIDField(read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    category_name_hi = serializers.CharField(source="category.name_hi", read_only=True)
    module_id = serializers.UUIDField(source="category.module_id", read_only=True)
    module_name = serializers.CharField(source="category.module.name", read_only=True)
    module_name_hi = serializers.CharField(source="category.module.name_hi", read_only=True)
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
    festival_title_hi = serializers.CharField(
        source="category.module.festival.title_hi", read_only=True
    )
    is_casual = serializers.BooleanField(
        source="category.module.festival.is_casual_bucket", read_only=True
    )
    category_format = serializers.CharField(source="category.format", read_only=True)
    side_a_registration_id = serializers.UUIDField(read_only=True, allow_null=True)
    side_b_registration_id = serializers.UUIDField(read_only=True, allow_null=True)
    winner_registration_id = serializers.UUIDField(read_only=True, allow_null=True)
    next_match_id = serializers.UUIDField(read_only=True, allow_null=True)
    recorded_by_id = serializers.SerializerMethodField()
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
            "category_name_hi",
            "category_format",
            "module_id",
            "module_name",
            "module_name_hi",
            "module_slug",
            "module_template_type",
            "module_template_config",
            "festival_id",
            "festival_slug",
            "festival_title",
            "festival_title_hi",
            "is_casual",
            "round_label",
            "round_label_hi",
            "stage",
            "group_label",
            "round_number",
            "bracket_position",
            "next_match_id",
            "next_match_slot",
            "scheduled_at",
            "soon_at",
            "started_at",
            "ended_at",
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

    def get_recorded_by_id(self, obj: Match) -> UUID | None:
        """Only for games between friends. In an event the event admins see who did what, and
        nobody else (spec 057 FR-014)."""
        return obj.recorded_by_id if obj.category.module.festival.is_casual_bucket else None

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
    override_not_live = serializers.BooleanField(required=False, default=False)


class MatchUpdateSerializer(serializers.Serializer):
    score_payload = serializers.JSONField(required=False)
    status = serializers.ChoiceField(choices=Match.Status.choices, required=False)
    winner_side = serializers.ChoiceField(choices=Match.Side.choices, required=False)
    is_draw = serializers.BooleanField(required=False)
    court_or_table = serializers.CharField(max_length=64, required=False, allow_blank=True)
    round_label = serializers.CharField(max_length=64, required=False)
    scheduled_at = serializers.DateTimeField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True)
    override_not_live = serializers.BooleanField(required=False, default=False)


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
    no_result = serializers.IntegerField(help_text="Spec 018: innings games abandoned.")
    nrr = serializers.FloatField(
        allow_null=True, help_text="Spec 018: net run rate (innings games), else null."
    )
    overs_faced = serializers.CharField(help_text="Spec 018: overs batted, all out = full overs.")
    overs_bowled = serializers.CharField()


class GroupStandingsRowSerializer(StandingsRowSerializer):
    tie_break = serializers.CharField(
        help_text=(
            "Why this row is above the next on equal points: score_diff, nrr, won, name or empty."
        )
    )


class GroupStandingsSerializer(serializers.Serializer):
    label = serializers.CharField(help_text="The group's letter: A, B, ...")
    rows = GroupStandingsRowSerializer(many=True)


class PublicJudgeBreakdownSerializer(serializers.Serializer):
    judge_label = serializers.CharField()
    criterion_scores = serializers.DictField(child=serializers.FloatField())
    total_score = serializers.FloatField()


class PerformanceEntrySerializer(serializers.ModelSerializer):
    """Privacy-safe PerformanceEntry projection (zero PII, zero private judge remarks)."""

    category_id = serializers.UUIDField(read_only=True)
    registration_id = serializers.UUIDField(read_only=True)
    performer_name = serializers.CharField(read_only=True)
    performer_age_group = serializers.SerializerMethodField()
    performer_avatar_url = serializers.SerializerMethodField()
    is_group = serializers.SerializerMethodField()
    computed_total_score = serializers.SerializerMethodField()
    final_rank = serializers.SerializerMethodField()
    remarks = serializers.SerializerMethodField()
    public_judge_breakdown = serializers.SerializerMethodField()

    class Meta:
        model = PerformanceEntry
        fields = [
            "id",
            "category_id",
            "registration_id",
            "performer_name",
            "performer_age_group",
            "performer_avatar_url",
            "is_group",
            "title_or_topic",
            "order_number",
            "status",
            "computed_total_score",
            "final_rank",
            "award_label",
            "remarks",
            "public_judge_breakdown",
            "version",
            "updated_at",
        ]

    def _is_organizer(self, obj: PerformanceEntry) -> bool:
        request = self.context.get("request")
        if request is None or not getattr(request.user, "is_authenticated", False):
            return False
        profile = getattr(request.user, "member_profile", None)
        return can_manage_festival(profile, obj.category.module.festival_id)

    def get_performer_age_group(self, obj: PerformanceEntry) -> str:
        return obj.registration.member.age_group if obj.registration.member else ""

    def get_performer_avatar_url(self, obj: PerformanceEntry) -> str | None:
        return _member_avatar_url(obj.registration.member, self.context.get("request"))

    def get_is_group(self, obj: PerformanceEntry) -> bool:
        return obj.registration.team_id is not None

    def get_computed_total_score(self, obj: PerformanceEntry) -> float | None:
        if obj.computed_total_score is None:
            return None
        if obj.category.winners_published or self._is_organizer(obj):
            return float(obj.computed_total_score)
        return None

    def get_final_rank(self, obj: PerformanceEntry) -> int | None:
        if obj.category.winners_published or self._is_organizer(obj):
            return obj.final_rank
        return None

    def get_remarks(self, obj: PerformanceEntry) -> str:
        if obj.category.winners_published or self._is_organizer(obj):
            return obj.remarks
        return ""

    def get_public_judge_breakdown(self, obj: PerformanceEntry) -> list[dict[str, Any]]:
        module = obj.category.module
        if module.template_type != ActivityModule.TemplateType.JUDGE_RUBRIC:
            return []
        if not obj.category.winners_published:
            return []
        if not bool((module.template_config or {}).get("show_individual_judge_scores_publicly")):
            return []

        # Deterministic anonymous Judge labels sorted stably by judge_member_id across the category
        label_map: dict[Any, str] | None = self.context.get("judge_label_map")
        if label_map is None:
            judge_ids = sorted(
                {
                    str(jid)
                    for jid in JudgeScore.objects.filter(
                        entry__category_id=obj.category_id, is_submitted=True
                    ).values_list("judge_member_id", flat=True)
                }
            )
            label_map = {jid: f"Judge {idx + 1}" for idx, jid in enumerate(judge_ids)}

        submitted = sorted(
            [s for s in obj.judge_scores.all() if s.is_submitted],
            key=lambda s: str(s.judge_member_id),
        )
        return [
            {
                "judge_label": label_map.get(str(s.judge_member_id), "Judge"),
                "criterion_scores": {k: float(v) for k, v in (s.criterion_scores or {}).items()},
                "total_score": float(s.total_score),
            }
            for s in submitted
        ]


class PerformanceEntryWriteSerializer(serializers.Serializer):
    id = serializers.UUIDField(required=False)
    registration_id = serializers.UUIDField(required=False)
    title_or_topic = serializers.CharField(required=False, allow_blank=True, max_length=200)
    order_number = serializers.IntegerField(required=False, min_value=1, max_value=5000)
    status = serializers.ChoiceField(choices=PerformanceEntry.Status.choices, required=False)
    award_label = serializers.CharField(required=False, allow_blank=True, max_length=120)
    remarks = serializers.CharField(required=False, allow_blank=True, max_length=1000)
    override_not_live = serializers.BooleanField(required=False, default=False)


class PopulateLineupResponseSerializer(serializers.Serializer):
    created_count = serializers.IntegerField()
    performances = PerformanceEntrySerializer(many=True)


class StageListFilledSerializer(serializers.Serializer):
    added = serializers.IntegerField()
    waiting = serializers.IntegerField(help_text="Entries that a locked order keeps out")
    performances = PerformanceEntrySerializer(many=True)


class JudgeScoreSerializer(serializers.ModelSerializer):
    """Judge's own rubric score (strictly isolated to judge_member == actor)."""

    entry_id = serializers.UUIDField(read_only=True)
    category_id = serializers.UUIDField(source="entry.category_id", read_only=True)
    judge_member_id = serializers.UUIDField(read_only=True)
    total_score = serializers.FloatField(read_only=True)

    class Meta:
        model = JudgeScore
        fields = [
            "id",
            "entry_id",
            "category_id",
            "judge_member_id",
            "criterion_scores",
            "total_score",
            "comment",
            "is_submitted",
            "version",
            "updated_at",
        ]


class JudgeScoreUpsertSerializer(serializers.Serializer):
    id = serializers.UUIDField(required=False)
    criterion_scores = serializers.DictField(
        child=serializers.FloatField(), required=False, default=dict
    )
    comment = serializers.CharField(required=False, allow_blank=True, max_length=1000, default="")
    is_submitted = serializers.BooleanField(required=False, default=False)
    override_not_live = serializers.BooleanField(required=False, default=False)


class JudgeSheetResponseSerializer(serializers.Serializer):
    category = EventCategorySerializer()
    module = ActivityModuleSerializer()
    festival = FestivalListSerializer()
    performances = PerformanceEntrySerializer(many=True)
    my_scores = JudgeScoreSerializer(many=True)


class OrganizerJudgeScoreDetailSerializer(serializers.ModelSerializer):
    entry_id = serializers.UUIDField(read_only=True)
    judge_member_id = serializers.UUIDField(read_only=True)
    judge_name = serializers.CharField(source="judge_member.full_name", read_only=True)
    total_score = serializers.FloatField(read_only=True)

    class Meta:
        model = JudgeScore
        fields = [
            "id",
            "entry_id",
            "judge_member_id",
            "judge_name",
            "criterion_scores",
            "total_score",
            "comment",
            "is_submitted",
            "version",
            "updated_at",
        ]


class CulturalResultEntrySerializer(serializers.Serializer):
    performance = PerformanceEntrySerializer()
    submitted_judges_count = serializers.IntegerField()
    draft_judges_count = serializers.IntegerField()
    computed_total_score = serializers.FloatField(allow_null=True)
    suggested_rank = serializers.IntegerField(allow_null=True)
    is_tied = serializers.BooleanField()
    judge_scores = OrganizerJudgeScoreDetailSerializer(many=True)


class CategoryCulturalResultsSerializer(serializers.Serializer):
    category_id = serializers.UUIDField()
    winners_published = serializers.BooleanField()
    winners_published_at = serializers.DateTimeField(allow_null=True)
    assigned_judges_count = serializers.IntegerField()
    entries = CulturalResultEntrySerializer(many=True)


class PublishWinnerRankItemSerializer(serializers.Serializer):
    entry_id = serializers.UUIDField()
    final_rank = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=500
    )
    award_label = serializers.CharField(required=False, allow_blank=True, max_length=120)
    remarks = serializers.CharField(required=False, allow_blank=True, max_length=1000)


class PublishWinnersRequestSerializer(serializers.Serializer):
    rankings = PublishWinnerRankItemSerializer(many=True)


class UnpublishWinnersResponseSerializer(serializers.Serializer):
    winners_published = serializers.BooleanField()


class AssignedCulturalCategorySerializer(serializers.Serializer):
    category_id = serializers.UUIDField()
    category_name = serializers.CharField()
    category_name_hi = serializers.CharField()
    module_id = serializers.UUIDField()
    module_name = serializers.CharField()
    module_name_hi = serializers.CharField()
    module_slug = serializers.CharField()
    festival_id = serializers.UUIDField()
    festival_slug = serializers.CharField()
    festival_title = serializers.CharField()
    festival_title_hi = serializers.CharField()
    winners_published = serializers.BooleanField()
    scored_count = serializers.IntegerField()
    total_performances_count = serializers.IntegerField()


class PodiumPlaceSerializer(serializers.Serializer):
    rank = serializers.IntegerField()
    registration_id = serializers.CharField()
    name = serializers.CharField()
    avatar_url = serializers.CharField(allow_null=True)
    result_note = serializers.CharField(required=False, allow_blank=True, default="")


class CategoryDetailSerializer(EventCategorySerializer):
    registrations = serializers.SerializerMethodField()
    matches = serializers.SerializerMethodField()
    standings = serializers.SerializerMethodField()
    group_standings = serializers.SerializerMethodField()
    performances = serializers.SerializerMethodField()
    podium = serializers.SerializerMethodField()
    unpaired_count = serializers.SerializerMethodField()
    now_on_stage_slot = serializers.SerializerMethodField()
    up_next_slot = serializers.SerializerMethodField()

    class Meta(EventCategorySerializer.Meta):
        fields = [
            *EventCategorySerializer.Meta.fields,
            "unpaired_count",
            "now_on_stage_slot",
            "up_next_slot",
            "registrations",
            "matches",
            "standings",
            "group_standings",
            "performances",
            "podium",
        ]

    def _live_slots(self, obj: EventCategory) -> tuple[int | None, int | None]:
        cached = getattr(self, "_cached_live_slots", None)
        if cached is not None and cached[0] == obj.id:
            return cached[1]
        from events.services.cultural import calling_queue_live_slots

        slots = calling_queue_live_slots(obj)
        self._cached_live_slots = (obj.id, slots)
        return slots

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_now_on_stage_slot(self, obj: EventCategory) -> int | None:
        return self._live_slots(obj)[0]

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_up_next_slot(self, obj: EventCategory) -> int | None:
        return self._live_slots(obj)[1]

    @extend_schema_field(PodiumPlaceSerializer(many=True))
    def get_podium(self, obj: EventCategory) -> list[dict[str, Any]]:
        if not obj.winners_published:
            return []
        from events.services.winners import category_podium

        return category_podium(obj, self.context.get("request"))

    def get_unpaired_count(self, obj: EventCategory) -> int:
        from events.services.draws import unpaired_count

        return unpaired_count(obj)

    def get_registrations(self, obj: EventCategory) -> list[dict[str, Any]]:
        qs = obj.registrations.select_related("member", "team").prefetch_related(
            "team__members__member", "performance_entries__category"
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

    @extend_schema_field(GroupStandingsSerializer(many=True))
    def get_group_standings(self, obj: EventCategory) -> list[dict[str, Any]]:
        """Spec 012: each group's league table, for groups-then-knockout."""
        if obj.format != EventCategory.Format.GROUPS_KNOCKOUT:
            return []
        from events.models import Draw
        from events.services.draws import group_tables

        draw = Draw.objects.filter(category=obj).first()
        if draw is None:
            return []
        return [{"label": k, "rows": v} for k, v in group_tables(draw).items()]

    def get_performances(self, obj: EventCategory) -> list[dict[str, Any]]:
        qs = (
            obj.performances.select_related(
                "category__module__festival",
                "registration__member",
                "registration__team",
            )
            .prefetch_related("judge_scores")
            .order_by("order_number", "created_at")
        )
        return PerformanceEntrySerializer(qs, many=True, context=self.context).data


class DirectPodiumHeatSerializer(serializers.ModelSerializer):
    category_id = serializers.UUIDField(read_only=True)
    participant_registration_ids = serializers.ListField(child=serializers.UUIDField())
    qualifier_registration_ids = serializers.ListField(child=serializers.UUIDField())

    class Meta:
        model = DirectPodiumHeat
        fields = [
            "id",
            "category_id",
            "round_number",
            "heat_number",
            "label",
            "is_final",
            "status",
            "participant_registration_ids",
            "qualifier_registration_ids",
            "notes",
            "version",
            "field_updated_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class DirectPodiumHeatListResponseSerializer(serializers.Serializer):
    heats = DirectPodiumHeatSerializer(many=True)


class DirectPodiumHeatCreateOrGenerateSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["generate", "create"], default="create")
    # Generate mode fields
    round_number = serializers.IntegerField(min_value=1, max_value=20, required=False, default=1)
    heat_size = serializers.IntegerField(
        min_value=1, max_value=500, required=False, allow_null=True, default=None
    )
    heat_count = serializers.IntegerField(
        min_value=1, max_value=100, required=False, allow_null=True, default=None
    )
    only_checked_in = serializers.BooleanField(required=False, default=False)
    replace_existing_round = serializers.BooleanField(required=False, default=True)
    # Create mode fields
    id = serializers.UUIDField(required=False, allow_null=True, default=None)
    heat_number = serializers.IntegerField(
        min_value=1, max_value=100, required=False, allow_null=True, default=None
    )
    label = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    is_final = serializers.BooleanField(required=False, default=False)
    status = serializers.ChoiceField(
        choices=DirectPodiumHeat.Status.choices,
        required=False,
        default=DirectPodiumHeat.Status.PENDING,
    )
    participant_registration_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list
    )
    qualifier_registration_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list
    )
    notes = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    override_not_live = serializers.BooleanField(required=False, default=False)


class DirectPodiumHeatUpdateSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=80, required=False, allow_blank=True)
    is_final = serializers.BooleanField(required=False)
    status = serializers.ChoiceField(choices=DirectPodiumHeat.Status.choices, required=False)
    participant_registration_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False
    )
    qualifier_registration_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False
    )
    notes = serializers.CharField(max_length=300, required=False, allow_blank=True)
    override_not_live = serializers.BooleanField(required=False, default=False)


class DirectPodiumHeatAdvanceSerializer(serializers.Serializer):
    from_round_number = serializers.IntegerField(min_value=1, max_value=19)
    as_final = serializers.BooleanField(required=False, default=True)
    heat_size = serializers.IntegerField(
        min_value=1, max_value=500, required=False, allow_null=True, default=None
    )
    label = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    override_not_live = serializers.BooleanField(required=False, default=False)


class CategoryPodiumPullSerializer(serializers.Serializer):
    category_id = serializers.UUIDField()
    winners_published = serializers.BooleanField()
    winners_published_at = serializers.DateTimeField(allow_null=True)
    version = serializers.IntegerField()
    field_updated_at = serializers.DictField()
    updated_at = serializers.DateTimeField()
    podium_places = PodiumPlaceSerializer(many=True)


class OfflineBundleSerializer(serializers.Serializer):
    downloaded_at = serializers.DateTimeField()
    festival = FestivalListSerializer()
    modules = ActivityModuleSerializer(many=True)
    categories = EventCategorySerializer(many=True)
    registrations = EventRegistrationPublicSerializer(many=True)
    matches = MatchPublicSerializer(many=True)
    performances = PerformanceEntrySerializer(many=True)
    judge_scores = JudgeScoreSerializer(many=True)
    podium_heats = DirectPodiumHeatSerializer(many=True, default=list)
    category_podiums = CategoryPodiumPullSerializer(many=True, default=list)


class CasualMatchCreateSerializer(serializers.Serializer):
    game_preset = serializers.CharField(max_length=60)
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
    assigned_cultural_categories = AssignedCulturalCategorySerializer(many=True)


# ── Spec 015: the current event, event sections, winners, home page, stats ─────────────────────


class FestivalSectionsSerializer(serializers.Serializer):
    games = serializers.BooleanField()
    has_innings = serializers.BooleanField()
    activities = serializers.BooleanField()
    schedule = serializers.BooleanField()
    draws = serializers.BooleanField()
    results = serializers.BooleanField()
    winners = serializers.BooleanField()
    photos = serializers.BooleanField()
    news = serializers.BooleanField()
    info = serializers.BooleanField()
    people_count = serializers.IntegerField()


class LiveCountsSerializer(serializers.Serializer):
    matches_live = serializers.IntegerField()
    performances_live = serializers.IntegerField()


class CurrentFestivalSerializer(serializers.Serializer):
    festival = FestivalListSerializer(allow_null=True)
    sections = FestivalSectionsSerializer(allow_null=True)
    live = LiveCountsSerializer(allow_null=True)


class MakeCurrentSerializer(serializers.Serializer):
    is_current = serializers.BooleanField()


class CategoryWinnersSerializer(serializers.Serializer):
    category_id = serializers.CharField()
    category_name = serializers.CharField()
    category_name_hi = serializers.CharField()
    module_name = serializers.CharField()
    module_name_hi = serializers.CharField()
    module_slug = serializers.CharField()
    festival_slug = serializers.CharField()
    festival_title = serializers.CharField()
    festival_title_hi = serializers.CharField()
    decided_at = serializers.DateTimeField()
    places = PodiumPlaceSerializer(many=True)
    activity_slug = serializers.CharField()
    activity_icon = serializers.CharField(allow_blank=True)
    division_slug = serializers.CharField(allow_blank=True)
    year = serializers.IntegerField(allow_null=True)


class WinnersFilterOptionSerializer(serializers.Serializer):
    slug = serializers.CharField()
    name = serializers.CharField(allow_blank=True)
    name_hi = serializers.CharField(allow_blank=True)
    icon = serializers.CharField(allow_blank=True, required=False)


class WinnersPageSerializer(serializers.Serializer):
    """Spec 011 Part C: winners of all events, with the filter choices."""

    items = CategoryWinnersSerializer(many=True)
    years = serializers.ListField(child=serializers.IntegerField())
    activities = WinnersFilterOptionSerializer(many=True)
    groups = WinnersFilterOptionSerializer(many=True)


class MedalSerializer(serializers.Serializer):
    rank = serializers.IntegerField()
    team_name = serializers.CharField(allow_blank=True)
    festival_slug = serializers.CharField()
    festival_title = serializers.CharField(allow_blank=True)
    festival_title_hi = serializers.CharField(allow_blank=True)
    year = serializers.IntegerField(allow_null=True)
    module_slug = serializers.CharField()
    module_name = serializers.CharField(allow_blank=True)
    module_name_hi = serializers.CharField(allow_blank=True)
    activity_icon = serializers.CharField(allow_blank=True)
    category_name = serializers.CharField(allow_blank=True)
    category_name_hi = serializers.CharField(allow_blank=True)


class MemberMedalsSerializer(serializers.Serializer):
    """Spec 011 Part C: public fields only (name, photo, places)."""

    id = serializers.UUIDField()
    full_name = serializers.CharField()
    avatar_url = serializers.CharField(allow_null=True)
    medals = MedalSerializer(many=True)


class RankingRowSerializer(serializers.Serializer):
    position = serializers.IntegerField()
    registration_id = serializers.CharField()
    display_name = serializers.CharField()
    played = serializers.IntegerField()
    won = serializers.IntegerField()
    drawn = serializers.IntegerField()
    lost = serializers.IntegerField()
    points = serializers.FloatField()


class GameRankingSerializer(serializers.Serializer):
    module_slug = serializers.CharField()
    module_name = serializers.CharField()
    module_name_hi = serializers.CharField()
    template_type = serializers.CharField()
    year = serializers.IntegerField()
    rows = RankingRowSerializer(many=True)


class RankingsSerializer(serializers.Serializer):
    year = serializers.IntegerField()
    years = serializers.ListField(child=serializers.IntegerField())
    games = GameRankingSerializer(many=True)


class EventLiveCountSerializer(serializers.Serializer):
    slug = serializers.CharField()
    matches_live = serializers.IntegerField()
    performances_live = serializers.IntegerField()


class HomeSerializer(serializers.Serializer):
    current = CurrentFestivalSerializer()
    live_now = FestivalListSerializer(many=True)
    upcoming = FestivalListSerializer(many=True)
    finished = FestivalListSerializer(many=True)
    latest_winners = CategoryWinnersSerializer(many=True)
    latest_news = NewsPostSerializer(many=True, help_text="The newest three of all events.")
    rankings = GameRankingSerializer(many=True)
    live_counts = EventLiveCountSerializer(many=True)


# ---- Spec 019: live hub ----


class LiveItemSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["match", "performance"])
    id = serializers.CharField()
    module_name = serializers.CharField()
    module_name_hi = serializers.CharField()
    module_slug = serializers.CharField()
    category_id = serializers.CharField()
    category_name = serializers.CharField()
    category_name_hi = serializers.CharField()
    category_format = serializers.CharField()
    template_type = serializers.CharField()
    round_label = serializers.CharField()
    round_label_hi = serializers.CharField(allow_blank=True)
    place = serializers.CharField()
    scheduled_at = serializers.CharField(allow_null=True)
    status = serializers.CharField()
    delayed = serializers.BooleanField()
    stale = serializers.BooleanField()
    side_a_name = serializers.CharField()
    side_b_name = serializers.CharField()
    side_a_registration_id = serializers.CharField(allow_null=True)
    side_b_registration_id = serializers.CharField(allow_null=True)
    side_a_avatar_url = serializers.CharField(allow_null=True)
    side_b_avatar_url = serializers.CharField(allow_null=True)
    score_summary = serializers.CharField()
    score_payload = serializers.JSONField()
    winner_side = serializers.CharField()
    is_draw = serializers.BooleanField()
    performer_name = serializers.CharField()
    title_or_topic = serializers.CharField()
    order_number = serializers.IntegerField(allow_null=True)
    final_rank = serializers.IntegerField(allow_null=True)
    updated_at = serializers.CharField()


class EventNoticeSerializer(serializers.Serializer):
    id = serializers.CharField()
    circular_number = serializers.CharField(allow_blank=True, required=False, default="")
    title = serializers.CharField(allow_blank=True, required=False, default="")
    title_hi = serializers.CharField(allow_blank=True, required=False, default="")
    text = serializers.CharField()
    text_hi = serializers.CharField()
    important = serializers.BooleanField()
    module_slug = serializers.CharField(allow_null=True)
    module_name = serializers.CharField()
    module_name_hi = serializers.CharField()
    created_at = serializers.CharField()
    edited_at = serializers.CharField(allow_null=True)


class EventNoticeWriteSerializer(serializers.Serializer):
    circular_number = serializers.CharField(max_length=40, required=False, allow_blank=True)
    title = serializers.CharField(max_length=160, required=False, allow_blank=True)
    title_hi = serializers.CharField(max_length=160, required=False, allow_blank=True)
    text = serializers.CharField(max_length=3000, required=False, allow_blank=True)
    text_hi = serializers.CharField(max_length=3000, required=False, allow_blank=True)
    important = serializers.BooleanField(required=False)
    module_id = serializers.UUIDField(required=False, allow_null=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        require_one_of(attrs, self.instance, "text", "text_hi")
        return attrs


class EventNoticeListSerializer(serializers.Serializer):
    can_post = serializers.BooleanField()
    notices = EventNoticeSerializer(many=True)


class LiveModuleSerializer(serializers.Serializer):
    """Spec 024: non-PII summary of an activity currently marked LIVE."""

    id = serializers.CharField()
    name = serializers.CharField()
    name_hi = serializers.CharField(allow_blank=True)
    slug = serializers.CharField()
    kind = serializers.CharField()
    template_type = serializers.CharField()
    live_status = serializers.CharField()
    live_started_at = serializers.DateTimeField(allow_null=True)
    live_ended_at = serializers.DateTimeField(allow_null=True)


class LiveFeedSerializer(serializers.Serializer):
    version = serializers.CharField()
    unchanged = serializers.BooleanField()
    phase = serializers.CharField(required=False)
    generated_at = serializers.CharField(required=False)
    notices = EventNoticeSerializer(many=True, required=False)
    live = LiveItemSerializer(many=True, required=False)
    live_modules = LiveModuleSerializer(many=True, required=False)
    up_next = LiveItemSerializer(many=True, required=False)
    just_finished = LiveItemSerializer(many=True, required=False)
    highlights = CategoryWinnersSerializer(many=True, required=False)


class InfoPlaceSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=64, allow_blank=True, required=False, default="")
    name_hi = serializers.CharField(max_length=64, allow_blank=True, required=False, default="")
    where = serializers.CharField(max_length=300, allow_blank=True, required=False, default="")
    where_hi = serializers.CharField(max_length=300, allow_blank=True, required=False, default="")


class InfoQaSerializer(serializers.Serializer):
    q = serializers.CharField(max_length=300, allow_blank=True, required=False, default="")
    q_hi = serializers.CharField(max_length=300, allow_blank=True, required=False, default="")
    a = serializers.CharField(max_length=2000, allow_blank=True, required=False, default="")
    a_hi = serializers.CharField(max_length=2000, allow_blank=True, required=False, default="")


class InfoContactSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    name_hi = serializers.CharField(max_length=120, allow_blank=True, required=False, default="")
    role = serializers.CharField(max_length=120, allow_blank=True, required=False, default="")
    role_hi = serializers.CharField(max_length=120, allow_blank=True, required=False, default="")
    village_unit = serializers.CharField(
        max_length=120, allow_blank=True, required=False, default=""
    )
    village_unit_hi = serializers.CharField(
        max_length=120, allow_blank=True, required=False, default=""
    )
    phone = serializers.CharField(max_length=20, allow_blank=True, required=False, default="")
    show_phone = serializers.BooleanField(required=False, default=False)
    module_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list, max_length=50
    )


def _info_text() -> serializers.CharField:
    return serializers.CharField(allow_blank=True, required=False, default="", max_length=3000)


class EventInfoSerializer(serializers.Serializer):
    """Spec 019 US7. Read: a contact's phone only when they agreed to show it. Write: Organizers."""

    how_to_reach = _info_text()
    how_to_reach_hi = _info_text()
    map_link = serializers.URLField(allow_blank=True, required=False, default="", max_length=500)
    timings = _info_text()
    timings_hi = _info_text()
    facilities = _info_text()
    facilities_hi = _info_text()
    places = InfoPlaceSerializer(many=True, required=False, default=list)
    qa = InfoQaSerializer(many=True, required=False, default=list)
    contacts = InfoContactSerializer(many=True, required=False, default=list)
    can_edit = serializers.BooleanField(read_only=True)

    def validate_places(self, value: list[dict[str, str]]) -> list[dict[str, str]]:
        return [p for p in value if (p.get("name") or p.get("name_hi") or "").strip()][:50]

    def validate_qa(self, value: list[dict[str, str]]) -> list[dict[str, str]]:
        return [x for x in value if (x.get("q") or x.get("q_hi") or "").strip()][:50]

    def validate_contacts(self, value: list[dict[str, Any]]) -> list[dict[str, Any]]:
        festival = self.context.get("festival")
        valid_module_ids: set[str] | None = None
        if festival is not None:
            valid_module_ids = {str(mid) for mid in festival.modules.values_list("id", flat=True)}
        out: list[dict[str, Any]] = []
        for idx, contact in enumerate(value[:20]):
            item = dict(contact)
            raw_ids = item.get("module_ids") or []
            norm_ids: list[str] = []
            seen: set[str] = set()
            for mid in raw_ids:
                mid_str = str(mid)
                if valid_module_ids is not None and mid_str not in valid_module_ids:
                    raise serializers.ValidationError(
                        f"Contact #{idx + 1} references unknown module_id {mid_str}."
                    )
                if mid_str not in seen:
                    seen.add(mid_str)
                    norm_ids.append(mid_str)
            item["module_ids"] = norm_ids
            out.append(item)
        return out


class PushKeySerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
    public_key = serializers.CharField(allow_blank=True)


class PushKeysSerializer(serializers.Serializer):
    p256dh = serializers.CharField(max_length=200)
    auth = serializers.CharField(max_length=100)


class PushSubscribeSerializer(serializers.Serializer):
    festival = serializers.SlugField()
    endpoint = serializers.URLField(max_length=1000)
    keys = PushKeysSerializer()
    language = serializers.ChoiceField(choices=["en", "hi"], default="en")
    follows = serializers.ListField(
        child=serializers.UUIDField(), max_length=200, required=False, default=list
    )
    matches = serializers.ListField(
        child=serializers.UUIDField(),
        max_length=200,
        required=False,
        default=list,
        help_text="Matches this device waits for; members keep theirs with the follows.",
    )


class PushUnsubscribeSerializer(serializers.Serializer):
    festival = serializers.SlugField()
    endpoint = serializers.URLField(max_length=1000)


class PushResultSerializer(serializers.Serializer):
    ok = serializers.BooleanField()


class FollowChangeSerializer(serializers.Serializer):
    add = serializers.ListField(
        child=serializers.UUIDField(), max_length=200, required=False, default=list
    )
    remove = serializers.ListField(
        child=serializers.UUIDField(), max_length=200, required=False, default=list
    )
    add_matches = serializers.ListField(
        child=serializers.UUIDField(), max_length=200, required=False, default=list
    )
    remove_matches = serializers.ListField(
        child=serializers.UUIDField(), max_length=200, required=False, default=list
    )


class FollowStateSerializer(serializers.Serializer):
    signed_in = serializers.BooleanField()
    followed = serializers.ListField(child=serializers.CharField())
    matches = serializers.ListField(
        child=serializers.CharField(), help_text="Matches to hear of when they go live."
    )
    own = serializers.ListField(child=serializers.CharField())
    items = LiveItemSerializer(many=True)


class BulkEntryRequestSerializer(serializers.Serializer):
    member_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=500)
    override_cap = serializers.BooleanField(required=False, default=False)


class BulkEntryResultSerializer(serializers.Serializer):
    added = serializers.IntegerField()
    misfits = serializers.IntegerField()
    already = serializers.IntegerField()
    skipped = serializers.IntegerField()


class MatchLineupSerializer(serializers.Serializer):
    """Spec 017: a side's playing players (member ids in order), captain and wicket-keeper."""

    id = serializers.UUIDField()
    match_id = serializers.UUIDField()
    side = serializers.CharField()
    players = serializers.ListField(child=serializers.CharField())
    captain = serializers.CharField(allow_blank=True)
    keeper = serializers.CharField(allow_blank=True)
    version = serializers.IntegerField()
    updated_at = serializers.DateTimeField()

    def to_representation(self, instance: Any) -> dict[str, Any]:
        return {
            "id": str(instance.id),
            "match_id": str(instance.match_id),
            "side": instance.side,
            "players": [str(p) for p in instance.players or []],
            "captain": str(instance.captain) if instance.captain else "",
            "keeper": str(instance.keeper) if instance.keeper else "",
            "version": instance.version,
            "updated_at": instance.updated_at.isoformat().replace("+00:00", "Z"),
        }


class JoinCheckSerializer(serializers.Serializer):
    """Spec 011 Part B: what the Join button says for the person asking."""

    state = serializers.ChoiceField(
        choices=["open", "joined", "not_fit", "sign_in", "staff_only", "not_yet", "closed", "full"]
    )
    problems = serializers.ListField(child=serializers.CharField())
    unknown = serializers.ListField(child=serializers.CharField())
    registration_id = serializers.UUIDField(allow_null=True)
    can_withdraw = serializers.BooleanField()
    lists_locked = serializers.BooleanField()
    opens_at = serializers.DateTimeField(allow_null=True)
    closes_at = serializers.DateTimeField(allow_null=True)


class MyEntrySerializer(serializers.Serializer):
    """Spec 011 Part B: one of my entries, for My entries on the profile page."""

    registration_id = serializers.UUIDField()
    status = serializers.CharField()
    team_name = serializers.CharField(allow_blank=True)
    festival_slug = serializers.CharField()
    festival_title = serializers.CharField(allow_blank=True)
    festival_title_hi = serializers.CharField(allow_blank=True)
    start_date = serializers.DateField(allow_null=True)
    end_date = serializers.DateField(allow_null=True)
    module_slug = serializers.CharField()
    module_name = serializers.CharField(allow_blank=True)
    module_name_hi = serializers.CharField(allow_blank=True)
    icon = serializers.CharField(allow_blank=True)
    category_id = serializers.UUIDField()
    category_name = serializers.CharField(allow_blank=True)
    category_name_hi = serializers.CharField(allow_blank=True)
    can_withdraw = serializers.BooleanField()
    lists_locked = serializers.BooleanField()
    # Spec 030 (Q3: A): confirmed calling queue slot fields (no auto-calculated clock times).
    calling_slot_number = serializers.IntegerField(allow_null=True, required=False, default=None)
    calling_session_starts_at = serializers.DateTimeField(
        allow_null=True, required=False, default=None
    )
    calling_stage_label = serializers.CharField(allow_blank=True, required=False, default="")
    calling_stage_label_hi = serializers.CharField(allow_blank=True, required=False, default="")
    calling_entry_status = serializers.ChoiceField(
        choices=PerformanceEntry.Status.choices,
        allow_null=True,
        required=False,
        default=None,
    )
    calling_now_on_stage_slot = serializers.IntegerField(
        allow_null=True, required=False, default=None
    )


class SetActivitiesSerializer(serializers.Serializer):
    activity_type_ids = serializers.ListField(child=serializers.UUIDField(), max_length=100)


class SetGroupsSerializer(serializers.Serializer):
    division_ids = serializers.ListField(child=serializers.UUIDField(), max_length=100)


class SetupResultSerializer(serializers.Serializer):
    """Spec 011 Part D: what changed; `kept` are unticked items that already have people in them."""

    added = serializers.IntegerField()
    removed = serializers.IntegerField()
    kept = serializers.ListField(child=serializers.CharField())


class DashboardJobSerializer(serializers.Serializer):
    key = serializers.ChoiceField(
        choices=["entries", "draws", "schedule", "staff", "results", "winners"]
    )
    count = serializers.IntegerField()
    total = serializers.IntegerField()
    done = serializers.BooleanField()


class DashboardGroupSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField(allow_blank=True)
    name_hi = serializers.CharField(allow_blank=True)
    module_name = serializers.CharField(allow_blank=True)
    module_name_hi = serializers.CharField(allow_blank=True)
    module_slug = serializers.CharField()
    entries = serializers.IntegerField()
    stage = serializers.BooleanField()
    needs_draw = serializers.BooleanField()
    drawn = serializers.BooleanField()
    has_winners = serializers.BooleanField()


class EventChangeSerializer(serializers.Serializer):
    """Spec 039: one of the last changes, with who made it. Never the values."""

    id = serializers.IntegerField()
    action = serializers.CharField()
    label = serializers.CharField(allow_blank=True)
    who = serializers.CharField(allow_blank=True)
    at = serializers.DateTimeField()


class EventDashboardSerializer(serializers.Serializer):
    """Spec 011 Part D: the event's jobs in order."""

    slug = serializers.CharField()
    title = serializers.CharField(allow_blank=True)
    title_hi = serializers.CharField(allow_blank=True)
    is_published = serializers.BooleanField()
    setup_step = serializers.IntegerField()
    activities = serializers.IntegerField()
    jobs = DashboardJobSerializer(many=True)
    groups = DashboardGroupSerializer(many=True)
    people = serializers.IntegerField()
    no_time = serializers.IntegerField()
    changes = EventChangeSerializer(many=True)


class MatchLiveBatterSerializer(serializers.Serializer):
    name = serializers.CharField(allow_blank=True)
    runs = serializers.IntegerField()
    balls = serializers.IntegerField()


class MatchLiveBowlerSerializer(serializers.Serializer):
    name = serializers.CharField(allow_blank=True)
    overs = serializers.CharField()
    runs = serializers.IntegerField()
    wickets = serializers.IntegerField()


class MatchLiveSetSerializer(serializers.Serializer):
    a = serializers.IntegerField()
    b = serializers.IntegerField()


class MatchLiveRallySerializer(serializers.Serializer):
    """Spec 032 Release C: a match scored point by point. ``set_point`` and ``match_point`` name
    the side (A, B or AB) that wins with the next point."""

    sets = MatchLiveSetSerializer(many=True)
    sets_won_a = serializers.IntegerField()
    sets_won_b = serializers.IntegerField()
    best_of = serializers.IntegerField()
    set = serializers.IntegerField()
    a = serializers.IntegerField()
    b = serializers.IntegerField()
    target = serializers.IntegerField()
    serving = serializers.CharField(allow_blank=True)
    set_point = serializers.CharField(allow_blank=True)
    match_point = serializers.CharField(allow_blank=True)
    winner = serializers.CharField(allow_blank=True)
    match_over = serializers.BooleanField()


class MatchLiveSerializer(serializers.Serializer):
    """Spec 031 Part D: a live match's score for the match page (names only). With
    ``unchanged`` true only ``version`` is sent."""

    version = serializers.CharField()
    unchanged = serializers.BooleanField()
    status = serializers.CharField(required=False)
    has_balls = serializers.BooleanField(required=False)
    rally = MatchLiveRallySerializer(required=False, allow_null=True)
    innings = serializers.IntegerField(required=False)
    super_over = serializers.BooleanField(required=False)
    batting_side = serializers.CharField(required=False, allow_blank=True)
    runs = serializers.IntegerField(required=False)
    wickets = serializers.IntegerField(required=False)
    overs = serializers.CharField(required=False)
    run_rate = serializers.FloatField(required=False, allow_null=True)
    target = serializers.IntegerField(required=False, allow_null=True)
    need_runs = serializers.IntegerField(required=False, allow_null=True)
    balls_left = serializers.IntegerField(required=False, allow_null=True)
    striker = MatchLiveBatterSerializer(required=False, allow_null=True)
    non_striker = MatchLiveBatterSerializer(required=False, allow_null=True)
    bowler = MatchLiveBowlerSerializer(required=False, allow_null=True)
    this_over = serializers.ListField(child=serializers.CharField(), required=False)
    recent_balls = serializers.ListField(child=serializers.CharField(), required=False)
    match_over = serializers.BooleanField(required=False)
    result_text = serializers.CharField(required=False, allow_blank=True)
    summary = serializers.CharField(required=False, allow_blank=True)


class MatchScorecardSerializer(serializers.Serializer):
    """Spec 018 Part C: a match with the names of its players, for the public scorecard."""

    match = MatchPublicSerializer()
    players = serializers.DictField(
        child=serializers.CharField(), help_text="member id -> name, both sides."
    )
    festival_title = serializers.CharField()
    festival_title_hi = serializers.CharField()


class ScoringHoldSerializer(serializers.Serializer):
    """Spec 018: who is entering this match's scorecard."""

    ok = serializers.BooleanField()
    holder_name = serializers.CharField()
    since = serializers.DateTimeField()


class ScoringTakeSerializer(serializers.Serializer):
    take_over = serializers.BooleanField(required=False, default=False)
    override_not_live = serializers.BooleanField(required=False, default=False)


# --- Spec 018 Part D: figures, leaders, awards ---


class InningsFiguresSerializer(serializers.Serializer):
    member_id = serializers.CharField()
    name = serializers.CharField()
    matches = serializers.IntegerField()
    innings = serializers.IntegerField()
    not_outs = serializers.IntegerField()
    runs = serializers.IntegerField()
    balls = serializers.IntegerField()
    highest = serializers.CharField(help_text="'45*' when not out; empty if never batted.")
    average = serializers.FloatField(allow_null=True)
    strike_rate = serializers.FloatField(allow_null=True)
    fifties = serializers.IntegerField()
    hundreds = serializers.IntegerField()
    fours = serializers.IntegerField()
    sixes = serializers.IntegerField()
    overs = serializers.CharField()
    maidens = serializers.IntegerField()
    runs_conceded = serializers.IntegerField()
    wickets = serializers.IntegerField()
    best_bowling = serializers.CharField(help_text="'3/24'; empty if never bowled.")
    economy = serializers.FloatField(allow_null=True)
    bowling_average = serializers.FloatField(allow_null=True)
    catches = serializers.IntegerField()
    stumpings = serializers.IntegerField()
    run_outs = serializers.IntegerField()


class LeaderSerializer(serializers.Serializer):
    member_id = serializers.CharField()
    name = serializers.CharField()
    value = serializers.CharField()


class InningsLeadersSerializer(serializers.Serializer):
    most_runs = LeaderSerializer(many=True)
    most_wickets = LeaderSerializer(many=True)
    highest_score = LeaderSerializer(many=True)
    best_bowling = LeaderSerializer(many=True)
    most_catches = LeaderSerializer(many=True)
    best_strike_rate = LeaderSerializer(many=True)
    min_balls = serializers.IntegerField()


class StatsEventSerializer(serializers.Serializer):
    slug = serializers.CharField()
    title = serializers.CharField()
    title_hi = serializers.CharField()
    year = serializers.IntegerField(allow_null=True)


class InningsStatsPageSerializer(serializers.Serializer):
    leaders = InningsLeadersSerializer()
    events = StatsEventSerializer(many=True)
    years = serializers.ListField(child=serializers.IntegerField())


class AwardSuggestionSerializer(serializers.Serializer):
    code = serializers.ChoiceField(
        choices=["player_of_tournament", "best_batter", "best_bowler", "best_fielder"]
    )
    member_id = serializers.CharField()
    name = serializers.CharField()
    runs = serializers.IntegerField()
    wickets = serializers.IntegerField()
    dismissals = serializers.IntegerField()
    points = serializers.IntegerField()


class EventAwardSerializer(serializers.ModelSerializer):
    member_id = serializers.PrimaryKeyRelatedField(
        source="member",
        queryset=MemberProfile.objects.filter(deleted_at__isnull=True),
        allow_null=True,
        required=False,
    )
    winner_name = serializers.CharField(read_only=True)
    winner_name_hi = serializers.CharField(read_only=True)

    class Meta:
        model = EventAward
        fields = [
            "id",
            "title",
            "title_hi",
            "member_id",
            "name",
            "name_hi",
            "winner_name",
            "winner_name_hi",
            "note",
            "note_hi",
            "published",
            "order",
        ]
        read_only_fields = ["id", "winner_name", "winner_name_hi"]

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        title = attrs.get("title", getattr(self.instance, "title", ""))
        title_hi = attrs.get("title_hi", getattr(self.instance, "title_hi", ""))
        if not (title or "").strip() and not (title_hi or "").strip():
            raise serializers.ValidationError({"title": "Give the award a name."})
        member = attrs.get("member", getattr(self.instance, "member", None))
        name = attrs.get("name", getattr(self.instance, "name", ""))
        name_hi = attrs.get("name_hi", getattr(self.instance, "name_hi", ""))
        if member is None and not (name or "").strip() and not (name_hi or "").strip():
            raise serializers.ValidationError({"member_id": "Choose who gets the award."})
        return attrs


class AwardPlayerSerializer(serializers.Serializer):
    member_id = serializers.CharField()
    name = serializers.CharField()


class EventAwardsPageSerializer(serializers.Serializer):
    awards = EventAwardSerializer(many=True)
    can_edit = serializers.BooleanField()
    suggestions = AwardSuggestionSerializer(many=True)
    players = AwardPlayerSerializer(many=True, help_text="Managers: everyone with figures.")


class CombineCategoryItemSerializer(serializers.Serializer):
    format_id = serializers.UUIDField(required=False, allow_null=True)
    group_id = serializers.UUIDField(required=False, allow_null=True)
    age_tier_id = serializers.UUIDField(required=False, allow_null=True)
    name = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    name_hi = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    format = serializers.ChoiceField(
        choices=EventCategory.Format.choices,
        required=False,
        allow_blank=True,
        default="",
    )


class CombineCategoriesSerializer(serializers.Serializer):
    combinations = CombineCategoryItemSerializer(many=True, min_length=1, max_length=100)


class CombineCategoriesResultSerializer(serializers.Serializer):
    created = EventCategorySerializer(many=True)
    skipped = serializers.IntegerField()


class PairEntrySerializer(serializers.Serializer):
    """Spec 022 US2: add a Doubles pair by picking two people or typing a quick pair name."""

    member_a_id = serializers.UUIDField(required=False, allow_null=True)
    guest_a_name = serializers.CharField(
        max_length=120, required=False, allow_blank=True, default=""
    )
    member_b_id = serializers.UUIDField(required=False, allow_null=True)
    guest_b_name = serializers.CharField(
        max_length=120, required=False, allow_blank=True, default=""
    )
    pair_name = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    needs_partner = serializers.BooleanField(required=False, default=False)
    requested_partner_name = serializers.CharField(
        max_length=150, required=False, allow_blank=True, default=""
    )
    override_cap = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        pair_name = (attrs.get("pair_name") or "").strip()
        guest_a = (attrs.get("guest_a_name") or "").strip()
        guest_b = (attrs.get("guest_b_name") or "").strip()
        mem_a = attrs.get("member_a_id")
        mem_b = attrs.get("member_b_id")
        needs_partner = bool(attrs.get("needs_partner", False))
        attrs["pair_name"] = pair_name
        attrs["guest_a_name"] = guest_a
        attrs["guest_b_name"] = guest_b
        attrs["requested_partner_name"] = (attrs.get("requested_partner_name") or "").strip()

        if needs_partner:
            if not mem_a:
                raise serializers.ValidationError(
                    {"member_a_id": "Pick a player looking for a partner."}
                )
            return attrs

        has_a = bool(mem_a or guest_a)
        has_b = bool(mem_b or guest_b)
        if not pair_name and not (has_a and has_b):
            raise serializers.ValidationError(
                {"pair_name": "Pick two players or enter a pair name."}
            )
        if mem_a and mem_b and mem_a == mem_b:
            raise serializers.ValidationError(
                {"member_b_id": "Choose two different players for a pair."}
            )
        return attrs


class PairEntryMisfitSerializer(serializers.Serializer):
    member_id = serializers.CharField()
    name = serializers.CharField()
    problems = serializers.ListField(child=serializers.CharField())
    unknown = serializers.ListField(child=serializers.CharField())


class PairEntryResultSerializer(serializers.Serializer):
    registration = EventRegistrationPublicSerializer()
    misfits = PairEntryMisfitSerializer(many=True)
    warnings = serializers.ListField(
        child=serializers.DictField(),
        read_only=True,
        required=False,
        default=list,
    )


class BracketLockedErrorSerializer(serializers.Serializer):
    code = serializers.CharField()
    detail = serializers.CharField()
    match_ids = serializers.ListField(child=serializers.CharField())


class QuickPodiumPlaceInputSerializer(serializers.Serializer):
    rank = serializers.IntegerField(min_value=1, max_value=3)
    registration_id = serializers.UUIDField()
    result_note = serializers.CharField(
        max_length=120, required=False, allow_blank=True, default=""
    )


class QuickPodiumWriteSerializer(serializers.Serializer):
    places = QuickPodiumPlaceInputSerializer(many=True, min_length=1, max_length=12)
    publish = serializers.BooleanField(default=True)
    override_not_live = serializers.BooleanField(required=False, default=False)


class QuickPodiumResponseSerializer(serializers.Serializer):
    places = PodiumPlaceSerializer(many=True)
    winners_published = serializers.BooleanField()
    category_version = serializers.IntegerField()


class CallingQueueConfigSerializer(serializers.Serializer):
    ordered_entry_ids = serializers.ListField(child=serializers.UUIDField(), required=False)
    calling_queue_locked = serializers.BooleanField(required=False)
    calling_session_starts_at = serializers.DateTimeField(required=False, allow_null=True)
    calling_slot_duration_minutes = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=180
    )
    calling_stage_label = serializers.CharField(max_length=120, required=False, allow_blank=True)
    calling_stage_label_hi = serializers.CharField(max_length=120, required=False, allow_blank=True)


class CallingQueueResponseSerializer(serializers.Serializer):
    category_id = serializers.UUIDField()
    calling_queue_locked = serializers.BooleanField()
    calling_queue_locked_at = serializers.DateTimeField(allow_null=True)
    calling_session_starts_at = serializers.DateTimeField(allow_null=True)
    calling_slot_duration_minutes = serializers.IntegerField(allow_null=True)
    calling_stage_label = serializers.CharField(allow_blank=True)
    calling_stage_label_hi = serializers.CharField(allow_blank=True)
    now_on_stage_slot = serializers.IntegerField(allow_null=True)
    up_next_slot = serializers.IntegerField(allow_null=True)
    category_version = serializers.IntegerField()
    performances = PerformanceEntrySerializer(many=True)


class PerformanceStageStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=PerformanceEntry.Status.choices)
    auto_complete_current = serializers.BooleanField(required=False, default=True)
    override_not_live = serializers.BooleanField(required=False, default=False)


class PerformanceStageStatusResponseSerializer(serializers.Serializer):
    performance = PerformanceEntrySerializer()
    now_on_stage_slot = serializers.IntegerField(allow_null=True)
    up_next_slot = serializers.IntegerField(allow_null=True)
