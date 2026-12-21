"""Spec 026: OpenAPI-typed serializers for Participant Sheet, Edit Suggestions & Feedback."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from events.models import (
    EventCategory,
    EventFeedbackNote,
    EventRegistration,
    Festival,
    RegistrationEditSuggestion,
)


class ParticipantSheetFestivalSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    slug = serializers.CharField()
    title = serializers.CharField()
    title_hi = serializers.CharField()
    status = serializers.ChoiceField(choices=Festival.Status.choices)
    public_intake_open = serializers.BooleanField()


class ParticipantSheetCountsSerializer(serializers.Serializer):
    total_rows = serializers.IntegerField()
    unlocked_rows = serializers.IntegerField()
    locked_rows = serializers.IntegerField()
    looking_for_partner = serializers.IntegerField()


class ParticipantSheetActivityFilterSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    slug = serializers.CharField()
    name = serializers.CharField()
    name_hi = serializers.CharField()


class ParticipantSheetCategoryFilterSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    module_id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    entry_type = serializers.ChoiceField(choices=EventCategory.EntryType.choices)
    is_locked_for_draw = serializers.BooleanField()


class ParticipantSheetVillageOptionSerializer(serializers.Serializer):
    value = serializers.CharField()
    name = serializers.CharField()
    name_hi = serializers.CharField()


class ParticipantSheetFiltersSerializer(serializers.Serializer):
    activities = ParticipantSheetActivityFilterSerializer(many=True)
    categories = ParticipantSheetCategoryFilterSerializer(many=True)
    villages = serializers.ListField(child=serializers.CharField())
    village_options = ParticipantSheetVillageOptionSerializer(many=True)


class ParticipantSheetMemberPublicSerializer(serializers.Serializer):
    member_id = serializers.UUIDField(allow_null=True)
    display_name = serializers.CharField()
    display_name_hi = serializers.CharField()
    village_unit = serializers.CharField()
    village_unit_hi = serializers.CharField()


class ParticipantSheetStaffFieldsSerializer(serializers.Serializer):
    gender = serializers.CharField(allow_blank=True)
    age = serializers.IntegerField(allow_null=True)
    date_of_birth = serializers.CharField(allow_blank=True)
    father_or_spouse_name = serializers.CharField(allow_blank=True)
    phone = serializers.CharField(allow_blank=True)
    district = serializers.CharField(allow_blank=True)
    email = serializers.CharField(allow_blank=True)
    notes = serializers.CharField(allow_blank=True)


class ParticipantSheetStaffMemberSerializer(ParticipantSheetStaffFieldsSerializer):
    member_id = serializers.UUIDField(allow_null=True)
    display_name = serializers.CharField()
    display_name_hi = serializers.CharField(allow_blank=True)
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)


class ParticipantSheetRowSerializer(serializers.Serializer):
    registration_id = serializers.UUIDField()
    module_id = serializers.UUIDField()
    module_slug = serializers.CharField()
    activity_name = serializers.CharField()
    activity_name_hi = serializers.CharField()
    play_format = serializers.CharField()
    group_label = serializers.CharField()
    age_tier = serializers.CharField()
    category_id = serializers.UUIDField()
    category_name = serializers.CharField()
    category_name_hi = serializers.CharField()
    entry_type = serializers.ChoiceField(choices=EventCategory.EntryType.choices)
    player_name = serializers.CharField()
    player_name_hi = serializers.CharField(allow_blank=True)
    partner_team = serializers.CharField(allow_blank=True)
    partner_team_hi = serializers.CharField(allow_blank=True)
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)
    status = serializers.ChoiceField(choices=EventRegistration.Status.choices)
    status_label = serializers.CharField()
    seed_number = serializers.IntegerField(allow_null=True)
    needs_partner = serializers.BooleanField()
    is_locked_for_draw = serializers.BooleanField()
    pending_edits_count = serializers.IntegerField()
    members = ParticipantSheetMemberPublicSerializer(many=True)
    staff_fields = ParticipantSheetStaffFieldsSerializer(required=False)
    staff_members = ParticipantSheetStaffMemberSerializer(many=True, required=False)

    def to_representation(self, instance: dict[str, Any]) -> dict[str, Any]:
        data = super().to_representation(instance)
        # Strict privacy guard (Constitution II): never emit staff keys for non-staff callers.
        if not self.context.get("is_staff_view", False):
            data.pop("staff_fields", None)
            data.pop("staff_members", None)
        elif "staff_members" not in instance:
            data.pop("staff_members", None)
        return data


class ParticipantSheetResponseSerializer(serializers.Serializer):
    festival = ParticipantSheetFestivalSerializer()
    is_staff_view = serializers.BooleanField()
    counts = ParticipantSheetCountsSerializer()
    filters = ParticipantSheetFiltersSerializer()
    rows = ParticipantSheetRowSerializer(many=True)


class RegistrationEditSuggestionCreateSerializer(serializers.Serializer):
    registration_id = serializers.UUIDField()
    target_member_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    proposed_changes = serializers.DictField(required=False, default=dict)
    reason_note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=500
    )
    submitter_name = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=150
    )
    submitter_phone = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=40
    )


class RegistrationEditSuggestionReceiptSerializer(serializers.Serializer):
    """Strictly non-private receipt returned on POST /edit-suggestions/."""

    id = serializers.UUIDField()
    reference_code = serializers.CharField()
    status = serializers.ChoiceField(choices=RegistrationEditSuggestion.Status.choices)
    registration_id = serializers.UUIDField()
    created_at = serializers.DateTimeField()


class PartnerTargetSummarySerializer(serializers.Serializer):
    registration_id = serializers.UUIDField()
    player_name = serializers.CharField(allow_blank=True)
    player_name_hi = serializers.CharField(allow_blank=True)
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)


class RegistrationEditSuggestionStaffSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    reference_code = serializers.CharField()
    status = serializers.ChoiceField(choices=RegistrationEditSuggestion.Status.choices)
    registration_id = serializers.UUIDField(allow_null=True)
    player_name = serializers.CharField(allow_blank=True)
    player_name_hi = serializers.CharField(allow_blank=True)
    module_id = serializers.UUIDField()
    activity_name = serializers.CharField()
    activity_name_hi = serializers.CharField()
    category_id = serializers.UUIDField()
    category_name = serializers.CharField()
    category_name_hi = serializers.CharField()
    target_category_name = serializers.CharField(allow_blank=True)
    target_category_name_hi = serializers.CharField(allow_blank=True)
    target_member_id = serializers.UUIDField(allow_null=True)
    target_member_name = serializers.CharField(allow_blank=True)
    before_snapshot = serializers.DictField()
    proposed_changes = serializers.DictField()
    current_live_values = serializers.DictField()
    reason_note = serializers.CharField(allow_blank=True)
    submitter_name = serializers.CharField(allow_blank=True)
    submitter_phone = serializers.CharField(allow_blank=True)
    submitted_by_member_id = serializers.UUIDField(allow_null=True)
    submitted_by_member_name = serializers.CharField(allow_blank=True)
    is_self_request = serializers.BooleanField()
    is_mutual_partner_match = serializers.BooleanField()
    partner_target_summary = PartnerTargetSummarySerializer(allow_null=True)
    is_locked_for_draw = serializers.BooleanField()
    reviewed_by_name = serializers.CharField(allow_blank=True)
    reviewed_at = serializers.DateTimeField(allow_null=True)
    review_note = serializers.CharField(allow_blank=True)
    created_at = serializers.DateTimeField()


class EditSuggestionCountsSerializer(serializers.Serializer):
    pending = serializers.IntegerField()
    approved = serializers.IntegerField()
    rejected = serializers.IntegerField()


class EditSuggestionListResponseSerializer(serializers.Serializer):
    counts = EditSuggestionCountsSerializer()
    results = RegistrationEditSuggestionStaffSerializer(many=True)


class EditSuggestionApproveSerializer(serializers.Serializer):
    review_note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=300
    )
    override_cap = serializers.BooleanField(required=False, default=False)


class EditSuggestionRejectSerializer(serializers.Serializer):
    review_note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=300
    )


class EventFeedbackNoteSerializer(serializers.Serializer):
    """Public-safe feedback note (zero PII; moderation_reason emitted only for managers)."""

    id = serializers.UUIDField()
    module_id = serializers.UUIDField(allow_null=True)
    module_name = serializers.CharField(allow_blank=True)
    module_name_hi = serializers.CharField(allow_blank=True)
    topic = serializers.ChoiceField(choices=EventFeedbackNote.Topic.choices)
    body = serializers.CharField()
    author_name = serializers.CharField()
    author_village_unit = serializers.CharField(allow_blank=True)
    is_mine = serializers.BooleanField()
    status = serializers.ChoiceField(choices=EventFeedbackNote.Status.choices)
    organizer_reply = serializers.CharField(allow_blank=True)
    replied_by_name = serializers.CharField(allow_blank=True)
    replied_at = serializers.DateTimeField(allow_null=True)
    edited_at = serializers.DateTimeField(allow_null=True)
    created_at = serializers.DateTimeField()
    moderation_reason = serializers.CharField(required=False, allow_blank=True)

    def to_representation(self, instance: dict[str, Any]) -> dict[str, Any]:
        data = super().to_representation(instance)
        if not self.context.get("can_moderate", False):
            data.pop("moderation_reason", None)
        return data


class EventFeedbackCountsSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    improvement = serializers.IntegerField()
    question = serializers.IntegerField()
    critique = serializers.IntegerField()
    appreciation = serializers.IntegerField()


class EventFeedbackListResponseSerializer(serializers.Serializer):
    counts = EventFeedbackCountsSerializer()
    can_post = serializers.BooleanField()
    can_moderate = serializers.BooleanField()
    results = EventFeedbackNoteSerializer(many=True)


class EventFeedbackCreateSerializer(serializers.Serializer):
    module_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    topic = serializers.ChoiceField(
        choices=EventFeedbackNote.Topic.choices,
        required=False,
        default=EventFeedbackNote.Topic.IMPROVEMENT,
    )
    body = serializers.CharField(max_length=1000)


class EventFeedbackUpdateSerializer(serializers.Serializer):
    topic = serializers.ChoiceField(choices=EventFeedbackNote.Topic.choices, required=False)
    body = serializers.CharField(required=False, max_length=1000)


class EventFeedbackReplySerializer(serializers.Serializer):
    organizer_reply = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=1000
    )


class EventFeedbackModerateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=EventFeedbackNote.Status.choices)
    reason = serializers.CharField(required=False, allow_blank=True, default="", max_length=300)
