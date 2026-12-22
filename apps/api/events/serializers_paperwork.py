"""Spec 030: Strict allowlisted serializers for the printable paperwork pack API."""

from __future__ import annotations

from rest_framework import serializers

from events.models import (
    ActivityModule,
    DirectPodiumHeat,
    EventCategory,
    Match,
    PerformanceEntry,
)
from events.services.paperwork import PAPERWORK_DOC_TYPE_CHOICES, PAPERWORK_SCOPE_CHOICES


class PaperworkPackFestivalSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    slug = serializers.CharField()
    title = serializers.CharField(allow_blank=True)
    title_hi = serializers.CharField(allow_blank=True)
    start_date = serializers.DateField(allow_null=True)
    end_date = serializers.DateField(allow_null=True)
    venue = serializers.CharField(allow_blank=True)
    venue_hi = serializers.CharField(allow_blank=True)


class PaperworkPackTeamPlayerSerializer(serializers.Serializer):
    """Spec 031: one squad player on a team sheet: names, village and team role only."""

    person_number = serializers.CharField(allow_blank=True)
    name = serializers.CharField(allow_blank=True)
    name_hi = serializers.CharField(allow_blank=True)
    village = serializers.CharField(allow_blank=True)
    village_hi = serializers.CharField(allow_blank=True)
    role_label = serializers.CharField(allow_blank=True)
    is_captain = serializers.BooleanField()


class PaperworkPackParticipantSerializer(serializers.Serializer):
    serial_no = serializers.IntegerField()
    registration_id = serializers.UUIDField()
    person_number = serializers.CharField(allow_blank=True, help_text="Empty for a team.")
    display_name = serializers.CharField(allow_blank=True)
    display_name_hi = serializers.CharField(allow_blank=True)
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)
    seed_number = serializers.IntegerField(allow_null=True)
    team_member_names = serializers.ListField(child=serializers.CharField())
    team_players = PaperworkPackTeamPlayerSerializer(many=True)
    performance_title = serializers.CharField(allow_blank=True)


class PaperworkPackMatchSerializer(serializers.Serializer):
    match_number = serializers.IntegerField()
    round_number = serializers.IntegerField()
    round_label = serializers.CharField(allow_blank=True)
    round_label_hi = serializers.CharField(allow_blank=True)
    stage = serializers.CharField(allow_blank=True)
    group_label = serializers.CharField(allow_blank=True)
    bracket_position = serializers.IntegerField(allow_null=True)
    court_or_table = serializers.CharField(allow_blank=True)
    scheduled_at = serializers.DateTimeField(allow_null=True)
    side_a_name = serializers.CharField(allow_blank=True)
    side_a_name_hi = serializers.CharField(allow_blank=True)
    side_a_village = serializers.CharField(allow_blank=True)
    side_a_village_hi = serializers.CharField(allow_blank=True)
    side_a_seed = serializers.IntegerField(allow_null=True)
    side_b_name = serializers.CharField(allow_blank=True)
    side_b_name_hi = serializers.CharField(allow_blank=True)
    side_b_village = serializers.CharField(allow_blank=True)
    side_b_village_hi = serializers.CharField(allow_blank=True)
    side_b_seed = serializers.IntegerField(allow_null=True)
    is_bye = serializers.BooleanField()
    status = serializers.ChoiceField(choices=Match.Status.choices)
    side_a_registration_id = serializers.UUIDField(allow_null=True)
    side_b_registration_id = serializers.UUIDField(allow_null=True)
    overs = serializers.IntegerField(allow_null=True)


class PaperworkPackHeatSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    round_number = serializers.IntegerField()
    heat_number = serializers.IntegerField()
    label = serializers.CharField(allow_blank=True)
    is_final = serializers.BooleanField()
    status = serializers.ChoiceField(choices=DirectPodiumHeat.Status.choices)
    participant_registration_ids = serializers.ListField(child=serializers.UUIDField())
    qualifier_registration_ids = serializers.ListField(child=serializers.UUIDField())


class PaperworkPackPodiumPlaceSerializer(serializers.Serializer):
    rank = serializers.IntegerField()
    registration_id = serializers.UUIDField()
    display_name = serializers.CharField(allow_blank=True)
    display_name_hi = serializers.CharField(allow_blank=True)
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)
    result_note = serializers.CharField(allow_blank=True)


class PaperworkPackPerformanceSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    order_number = serializers.IntegerField()
    registration_id = serializers.UUIDField()
    display_name = serializers.CharField(allow_blank=True)
    display_name_hi = serializers.CharField(allow_blank=True)
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)
    title_or_topic = serializers.CharField(allow_blank=True)
    status = serializers.ChoiceField(choices=PerformanceEntry.Status.choices)


class PaperworkPackCategorySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField(allow_blank=True)
    name_hi = serializers.CharField(allow_blank=True)
    entry_type = serializers.ChoiceField(choices=EventCategory.EntryType.choices)
    format = serializers.ChoiceField(choices=EventCategory.Format.choices)
    draw_state = serializers.CharField(allow_blank=True)
    calling_queue_locked = serializers.BooleanField()
    calling_session_starts_at = serializers.DateTimeField(allow_null=True)
    calling_slot_duration_minutes = serializers.IntegerField(allow_null=True)
    calling_stage_label = serializers.CharField(allow_blank=True)
    calling_stage_label_hi = serializers.CharField(allow_blank=True)
    playing = serializers.IntegerField(allow_null=True)
    squad_max = serializers.IntegerField(allow_null=True)
    participants = PaperworkPackParticipantSerializer(many=True)
    matches = PaperworkPackMatchSerializer(many=True)
    heats = PaperworkPackHeatSerializer(many=True)
    podium = PaperworkPackPodiumPlaceSerializer(many=True)
    performances = PaperworkPackPerformanceSerializer(many=True)
    winners = PaperworkPackPodiumPlaceSerializer(many=True)


class PaperworkPackModuleSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    slug = serializers.CharField()
    name = serializers.CharField(allow_blank=True)
    name_hi = serializers.CharField(allow_blank=True)
    kind = serializers.ChoiceField(choices=ActivityModule.Kind.choices)
    template_type = serializers.ChoiceField(choices=ActivityModule.TemplateType.choices)
    template_config = serializers.DictField()
    categories = PaperworkPackCategorySerializer(many=True)


class PaperworkPackScheduleRowSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=[("MATCH", "Match"), ("SESSION", "Session")])
    starts_at = serializers.DateTimeField(allow_null=True)
    ends_at = serializers.DateTimeField(allow_null=True)
    place = serializers.CharField(allow_blank=True)
    place_hi = serializers.CharField(allow_blank=True)
    title = serializers.CharField(allow_blank=True)
    title_hi = serializers.CharField(allow_blank=True)
    module_name = serializers.CharField(allow_blank=True)
    module_name_hi = serializers.CharField(allow_blank=True)
    group_name = serializers.CharField(allow_blank=True)
    group_name_hi = serializers.CharField(allow_blank=True)
    round_label = serializers.CharField(allow_blank=True)
    round_label_hi = serializers.CharField(allow_blank=True)
    match_number = serializers.IntegerField(allow_null=True)
    side_a = serializers.CharField(allow_blank=True)
    side_a_hi = serializers.CharField(allow_blank=True)
    side_b = serializers.CharField(allow_blank=True)
    side_b_hi = serializers.CharField(allow_blank=True)


class PaperworkPackResponseSerializer(serializers.Serializer):
    festival = PaperworkPackFestivalSerializer()
    generated_at = serializers.DateTimeField()
    scope = serializers.ChoiceField(choices=PAPERWORK_SCOPE_CHOICES)
    doc_type = serializers.ChoiceField(choices=PAPERWORK_DOC_TYPE_CHOICES)
    blank_count = serializers.IntegerField()
    judge_copies = serializers.IntegerField()
    modules = PaperworkPackModuleSerializer(many=True)
    schedule = PaperworkPackScheduleRowSerializer(many=True)
