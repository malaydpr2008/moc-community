"""Spec 024: serializers for lifecycle, bracket Excel, dynamic schedule, and Mark Live APIs."""

from __future__ import annotations

from rest_framework import serializers

from events.models import (
    ActivityModule,
    BracketTemplate,
    Festival,
    ScheduleBlock,
    ScheduleBreak,
    ScheduleTrack,
)
from events.services.schedule import SCHEDULE_ACTIONS


class RegistrationStateRequestSerializer(serializers.Serializer):
    action = serializers.ChoiceField(
        choices=[("open", "Open registration"), ("close", "Close registration")]
    )
    publish_if_draft = serializers.BooleanField(default=True, required=False)


class RegistrationStateResponseSerializer(serializers.Serializer):
    festival_id = serializers.UUIDField()
    slug = serializers.CharField()
    status = serializers.ChoiceField(choices=Festival.Status.choices)
    is_published = serializers.BooleanField()
    public_intake_open = serializers.BooleanField()
    waiting_requests_count = serializers.IntegerField()
    unpaired_doubles_count = serializers.IntegerField()
    version = serializers.IntegerField()


# --- Bracket Excel Import --------------------------------------------------------------------


class BracketImportPairingSerializer(serializers.Serializer):
    match_number = serializers.IntegerField()
    group = serializers.CharField(allow_blank=True)
    side_a = serializers.CharField(allow_blank=True)
    side_a_registration_id = serializers.UUIDField(allow_null=True)
    side_b = serializers.CharField(allow_blank=True)
    side_b_registration_id = serializers.UUIDField(allow_null=True)


class BracketImportPreviewSerializer(serializers.Serializer):
    category_id = serializers.UUIDField()
    kind = serializers.ChoiceField(choices=BracketTemplate.Kind.choices)
    is_locked = serializers.BooleanField()
    has_started_matches = serializers.BooleanField()
    places = serializers.IntegerField()
    pairings = BracketImportPairingSerializer(many=True)
    errors = serializers.ListField(child=serializers.DictField())
    warnings = serializers.ListField(child=serializers.DictField())
    can_commit = serializers.BooleanField()


class BracketImportUploadSerializer(serializers.Serializer):
    file = serializers.FileField()
    lock_draw = serializers.BooleanField(default=False, required=False)


# --- Registration Excel Import (Spec 025) ----------------------------------------------------


class RegistrationImportUploadSerializer(serializers.Serializer):
    file = serializers.FileField()
    module_id = serializers.UUIDField(required=False, allow_null=True)
    on_match = serializers.ChoiceField(
        choices=[("update", "Update existing"), ("skip", "Skip existing")],
        default="update",
        required=False,
    )
    skip_row_keys = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text="Optional JSON array of row_key strings to skip.",
    )


class RegistrationImportCommitSerializer(RegistrationImportUploadSerializer):
    create_missing_categories = serializers.BooleanField(default=False, required=False)
    override_cap = serializers.BooleanField(default=False, required=False)


class RegistrationImportColumnsSerializer(serializers.Serializer):
    matched = serializers.ListField(child=serializers.CharField())
    tick_formats = serializers.ListField(child=serializers.CharField())
    unknown = serializers.ListField(child=serializers.CharField())
    ignored_sensitive = serializers.ListField(child=serializers.CharField())


class RegistrationImportCountsSerializer(serializers.Serializer):
    source_rows = serializers.IntegerField()
    expanded_entries = serializers.IntegerField()
    members_new = serializers.IntegerField()
    members_update = serializers.IntegerField()
    registrations_new = serializers.IntegerField()
    registrations_update = serializers.IntegerField()
    registrations_same = serializers.IntegerField()
    looking_for_partner = serializers.IntegerField()
    pairs_linked = serializers.IntegerField()
    warnings = serializers.IntegerField()
    problems = serializers.IntegerField()


class RegistrationImportMissingCategorySerializer(serializers.Serializer):
    key = serializers.CharField()
    module_id = serializers.UUIDField()
    module_name = serializers.CharField()
    format_id = serializers.UUIDField(allow_null=True)
    group_id = serializers.UUIDField(allow_null=True)
    age_tier_id = serializers.UUIDField(allow_null=True)
    proposed_name = serializers.CharField()
    proposed_name_hi = serializers.CharField(allow_blank=True)
    row_count = serializers.IntegerField()


class RegistrationImportRowSerializer(serializers.Serializer):
    row_key = serializers.CharField()
    source_row = serializers.IntegerField()
    person_key = serializers.CharField(required=False, allow_blank=True)
    player_name = serializers.CharField(allow_blank=True)
    partner_name = serializers.CharField(allow_blank=True)
    split_from = serializers.CharField(allow_null=True, allow_blank=True)
    activity_name = serializers.CharField(allow_blank=True)
    category_name = serializers.CharField(allow_blank=True)
    category_id = serializers.UUIDField(allow_null=True)
    missing_category_key = serializers.CharField(allow_null=True, allow_blank=True)
    member_action = serializers.CharField()
    registration_action = serializers.CharField()
    status_target = serializers.CharField()
    parsed_age = serializers.IntegerField(allow_null=True)
    parsed_dob = serializers.CharField(allow_null=True, allow_blank=True)
    warnings = serializers.ListField(child=serializers.DictField())
    problems = serializers.ListField(child=serializers.DictField())


class RegistrationImportCreatedCategorySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField(allow_blank=True)


class RegistrationImportResultSerializer(serializers.Serializer):
    columns = RegistrationImportColumnsSerializer()
    counts = RegistrationImportCountsSerializer()
    missing_categories = RegistrationImportMissingCategorySerializer(many=True)
    rows = RegistrationImportRowSerializer(many=True)
    saved = serializers.BooleanField(required=False)
    created_categories = RegistrationImportCreatedCategorySerializer(many=True, required=False)
    import_id = serializers.UUIDField(required=False, allow_null=True)


# --- Parallel Dynamic Schedule ---------------------------------------------------------------


class ScheduleFestivalSummarySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    slug = serializers.CharField()
    title = serializers.CharField(allow_blank=True)
    title_hi = serializers.CharField(allow_blank=True)
    status = serializers.ChoiceField(choices=Festival.Status.choices)


class ScheduleBreakSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    festival_id = serializers.UUIDField()
    day_number = serializers.IntegerField()
    title = serializers.CharField()
    title_hi = serializers.CharField(allow_blank=True)
    planned_duration_minutes = serializers.IntegerField()
    state = serializers.ChoiceField(choices=ScheduleBreak.State.choices)
    actual_started_at = serializers.DateTimeField(allow_null=True)
    actual_resumed_at = serializers.DateTimeField(allow_null=True)
    display_order = serializers.IntegerField()
    version = serializers.IntegerField()


class ScheduleBlockSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    track_id = serializers.UUIDField()
    category_id = serializers.UUIDField(allow_null=True)
    match_id = serializers.UUIDField(allow_null=True)
    performance_id = serializers.UUIDField(allow_null=True)
    order_index = serializers.IntegerField()
    title = serializers.CharField(allow_blank=True)
    title_hi = serializers.CharField(allow_blank=True)
    duration_minutes = serializers.IntegerField()
    state = serializers.ChoiceField(choices=ScheduleBlock.State.choices)
    actual_started_at = serializers.DateTimeField(allow_null=True)
    actual_ended_at = serializers.DateTimeField(allow_null=True)
    projected_start_at = serializers.DateTimeField(allow_null=True)
    projected_end_at = serializers.DateTimeField(allow_null=True)
    after_break_id = serializers.UUIDField(allow_null=True)
    version = serializers.IntegerField()


class ScheduleTrackSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    festival_id = serializers.UUIDField()
    activity_module_id = serializers.UUIDField(allow_null=True)
    activity_live_status = serializers.ChoiceField(
        choices=ActivityModule.LiveStatus.choices,
        allow_null=True,
    )
    title = serializers.CharField()
    title_hi = serializers.CharField(allow_blank=True)
    day_number = serializers.IntegerField()
    default_item_minutes = serializers.IntegerField()
    state = serializers.ChoiceField(choices=ScheduleTrack.State.choices)
    planned_start_time = serializers.TimeField(allow_null=True)
    anchor_started_at = serializers.DateTimeField(allow_null=True)
    active_offset_minutes = serializers.IntegerField()
    display_order = serializers.IntegerField()
    version = serializers.IntegerField()
    blocks = ScheduleBlockSerializer(many=True)


class FestivalScheduleResponseSerializer(serializers.Serializer):
    festival = ScheduleFestivalSummarySerializer()
    server_now = serializers.DateTimeField()
    active_break = ScheduleBreakSerializer(allow_null=True)
    breaks = ScheduleBreakSerializer(many=True)
    tracks = ScheduleTrackSerializer(many=True)


class ScheduleBootstrapRequestSerializer(serializers.Serializer):
    day_number = serializers.IntegerField(min_value=1, default=1, required=False)
    default_minutes = serializers.IntegerField(
        min_value=1, max_value=360, default=15, required=False
    )
    include_lunch = serializers.BooleanField(default=True, required=False)


class ScheduleTrackWriteSerializer(serializers.Serializer):
    activity_module_id = serializers.UUIDField(allow_null=True, required=False)
    title = serializers.CharField(max_length=120, required=False)
    title_hi = serializers.CharField(max_length=120, allow_blank=True, required=False)
    day_number = serializers.IntegerField(min_value=1, required=False)
    default_item_minutes = serializers.IntegerField(min_value=1, max_value=360, required=False)
    state = serializers.ChoiceField(choices=ScheduleTrack.State.choices, required=False)
    planned_start_time = serializers.TimeField(allow_null=True, required=False)
    anchor_started_at = serializers.DateTimeField(allow_null=True, required=False)
    active_offset_minutes = serializers.IntegerField(min_value=-360, max_value=360, required=False)
    display_order = serializers.IntegerField(min_value=0, required=False)


class ScheduleBlockWriteSerializer(serializers.Serializer):
    category_id = serializers.UUIDField(allow_null=True, required=False)
    match_id = serializers.UUIDField(allow_null=True, required=False)
    performance_id = serializers.UUIDField(allow_null=True, required=False)
    title = serializers.CharField(max_length=160, allow_blank=True, required=False)
    title_hi = serializers.CharField(max_length=160, allow_blank=True, required=False)
    order_index = serializers.IntegerField(min_value=0, required=False)
    duration_minutes = serializers.IntegerField(min_value=1, max_value=360, required=False)
    state = serializers.ChoiceField(choices=ScheduleBlock.State.choices, required=False)
    actual_started_at = serializers.DateTimeField(allow_null=True, required=False)
    actual_ended_at = serializers.DateTimeField(allow_null=True, required=False)
    after_break_id = serializers.UUIDField(allow_null=True, required=False)


class ScheduleBreakWriteSerializer(serializers.Serializer):
    day_number = serializers.IntegerField(min_value=1, required=False)
    title = serializers.CharField(max_length=120, required=False)
    title_hi = serializers.CharField(max_length=120, allow_blank=True, required=False)
    planned_duration_minutes = serializers.IntegerField(min_value=5, max_value=240, required=False)
    state = serializers.ChoiceField(choices=ScheduleBreak.State.choices, required=False)
    actual_started_at = serializers.DateTimeField(allow_null=True, required=False)
    actual_resumed_at = serializers.DateTimeField(allow_null=True, required=False)
    display_order = serializers.IntegerField(min_value=0, required=False)


class ScheduleActionRequestSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=[(a, a) for a in SCHEDULE_ACTIONS])
    day_number = serializers.IntegerField(min_value=1, default=1, required=False)
    track_id = serializers.UUIDField(allow_null=True, required=False)
    break_id = serializers.UUIDField(allow_null=True, required=False)
    delta_minutes = serializers.IntegerField(
        min_value=-360, max_value=360, default=0, required=False
    )
    at = serializers.DateTimeField(allow_null=True, required=False)


# --- Mark Live Operational Switch ------------------------------------------------------------


class ModuleLiveStatusRequestSerializer(serializers.Serializer):
    live_status = serializers.ChoiceField(choices=ActivityModule.LiveStatus.choices)
    base_version = serializers.IntegerField(min_value=1, allow_null=True, required=False)


class ModuleLiveStatusResponseSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    festival_id = serializers.UUIDField()
    festival_status = serializers.ChoiceField(choices=Festival.Status.choices)
    live_status = serializers.ChoiceField(choices=ActivityModule.LiveStatus.choices)
    live_started_at = serializers.DateTimeField(allow_null=True)
    live_ended_at = serializers.DateTimeField(allow_null=True)
    version = serializers.IntegerField()
