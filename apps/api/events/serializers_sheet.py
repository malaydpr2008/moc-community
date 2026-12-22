"""Spec 026: OpenAPI-typed serializers for Participant Sheet, Edit Suggestions & Feedback."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from events.models import (
    EventCategory,
    EventFeedbackNote,
    EventRegistration,
    Festival,
    IdentityClaimRequest,
    ParticipantPaymentStatus,
    PaymentReceipt,
    PerformanceEntry,
    RegistrationEditSuggestion,
    TalentNomination,
)
from events.services.payment_receipts import DISPLAY_PAYMENT_STATUS_CHOICES


class ParticipantSheetFestivalSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    slug = serializers.CharField()
    title = serializers.CharField()
    title_hi = serializers.CharField()
    status = serializers.ChoiceField(choices=Festival.Status.choices)
    start_date = serializers.DateField(allow_null=True)
    end_date = serializers.DateField(allow_null=True)
    venue = serializers.CharField(allow_blank=True)
    venue_hi = serializers.CharField(allow_blank=True)
    entries_close_at = serializers.DateTimeField(allow_null=True)
    public_intake_open = serializers.BooleanField()
    fee_billing_basis = serializers.ChoiceField(choices=Festival.FeeBillingBasis.choices)
    fee_instructions = serializers.CharField(allow_blank=True)
    fee_instructions_hi = serializers.CharField(allow_blank=True)
    payment_mode = serializers.ChoiceField(choices=Festival.PaymentMode.choices)
    nominations_open = serializers.BooleanField()
    nominations_close_at = serializers.DateTimeField(allow_null=True)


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
    # The person's place in the pair or team; names someone who has no profile yet.
    team_member_id = serializers.UUIDField(allow_null=True)
    display_name = serializers.CharField()
    display_name_hi = serializers.CharField()
    village_unit = serializers.CharField()
    village_unit_hi = serializers.CharField()
    is_unclaimed_guest = serializers.BooleanField()
    is_current_user = serializers.BooleanField()
    has_my_pending_claim = serializers.BooleanField()


class PublicIntakeResponseSerializer(serializers.Serializer):
    """Strictly public-safe answer for an intake prompt marked is_public=True."""

    key = serializers.CharField()
    label = serializers.CharField(allow_blank=True)
    label_hi = serializers.CharField(allow_blank=True)
    value = serializers.CharField(allow_blank=True)
    # The chosen option as people read it; empty for typed answers and options since removed.
    value_label = serializers.CharField(allow_blank=True)
    value_label_hi = serializers.CharField(allow_blank=True)


class StaffIntakeResponseSerializer(PublicIntakeResponseSerializer):
    """Full intake response visible strictly to authorized staff and the entry owner."""

    is_public = serializers.BooleanField()


class ParticipantSheetStaffFieldsSerializer(serializers.Serializer):
    gender = serializers.CharField(allow_blank=True)
    age = serializers.IntegerField(allow_null=True)
    date_of_birth = serializers.CharField(allow_blank=True)
    father_or_spouse_name = serializers.CharField(allow_blank=True)
    phone = serializers.CharField(allow_blank=True)
    district = serializers.CharField(allow_blank=True)
    email = serializers.CharField(allow_blank=True)
    notes = serializers.CharField(allow_blank=True)
    payment_status = serializers.ChoiceField(choices=DISPLAY_PAYMENT_STATUS_CHOICES)
    fee_due = serializers.IntegerField()
    payment_note = serializers.CharField(allow_blank=True)
    custom_intake_responses = StaffIntakeResponseSerializer(many=True)
    rules_declaration_accepted_at = serializers.DateTimeField(allow_null=True)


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
    entry_fee_amount = serializers.IntegerField()
    effective_fee_billing_basis = serializers.ChoiceField(choices=Festival.FeeBillingBasis.choices)
    public_intake_responses = PublicIntakeResponseSerializer(many=True)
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
    can_direct_edit = serializers.BooleanField()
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


# Spec 027: "It's Me" Identity Claims, My Entries & Status Strip, Payment Receipts & Admin Edit


class MySheetEntrySerializer(serializers.Serializer):
    registration_id = serializers.UUIDField()
    module_id = serializers.UUIDField()
    module_slug = serializers.CharField()
    activity_name = serializers.CharField()
    activity_name_hi = serializers.CharField()
    category_name = serializers.CharField()
    category_name_hi = serializers.CharField()
    partner_team = serializers.CharField(allow_blank=True)
    partner_team_hi = serializers.CharField(allow_blank=True)
    needs_partner = serializers.BooleanField()
    is_locked_for_draw = serializers.BooleanField()
    entry_fee_amount = serializers.IntegerField()
    effective_fee_billing_basis = serializers.ChoiceField(choices=Festival.FeeBillingBasis.choices)
    payment_status = serializers.ChoiceField(choices=DISPLAY_PAYMENT_STATUS_CHOICES)
    fee_due = serializers.IntegerField()
    payment_note = serializers.CharField(allow_blank=True)
    custom_intake_responses = StaffIntakeResponseSerializer(many=True)
    rules_declaration_accepted_at = serializers.DateTimeField(allow_null=True)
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


class MemberFeeSummarySerializer(serializers.Serializer):
    total_payable = serializers.IntegerField()
    verified_amount = serializers.IntegerField()
    pending_amount = serializers.IntegerField()
    balance_due = serializers.IntegerField()
    paid_units_count = serializers.IntegerField()
    unpaid_units_count = serializers.IntegerField()


class MySheetClaimSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    reference_code = serializers.CharField()
    target_guest_id = serializers.UUIDField(allow_null=True)
    target_guest_name = serializers.CharField(allow_blank=True)
    target_guest_name_hi = serializers.CharField(allow_blank=True)
    target_guest_village = serializers.CharField(allow_blank=True)
    status = serializers.ChoiceField(choices=IdentityClaimRequest.Status.choices)
    review_note = serializers.CharField(allow_blank=True)
    created_at = serializers.DateTimeField()


class MySheetEditSuggestionSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    reference_code = serializers.CharField()
    player_name = serializers.CharField(allow_blank=True)
    status = serializers.ChoiceField(choices=RegistrationEditSuggestion.Status.choices)
    review_note = serializers.CharField(allow_blank=True)
    created_at = serializers.DateTimeField()


class MySheetPaymentReceiptSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    reference_code = serializers.CharField()
    status = serializers.ChoiceField(choices=PaymentReceipt.Status.choices)
    amount_text = serializers.CharField(allow_blank=True)
    verified_amount = serializers.IntegerField(allow_null=True)
    void_reason = serializers.CharField(allow_blank=True)
    has_official_receipt = serializers.BooleanField()
    transaction_note = serializers.CharField(allow_blank=True)
    review_note = serializers.CharField(allow_blank=True)
    covered_names = serializers.ListField(child=serializers.CharField())
    image_url = serializers.CharField()
    created_at = serializers.DateTimeField()


class MySheetStatusResponseSerializer(serializers.Serializer):
    member_id = serializers.UUIDField()
    display_name = serializers.CharField()
    display_name_hi = serializers.CharField(allow_blank=True)
    my_entries = MySheetEntrySerializer(many=True)
    my_claims = MySheetClaimSerializer(many=True)
    my_edit_suggestions = MySheetEditSuggestionSerializer(many=True)
    my_payment_status = serializers.ChoiceField(choices=ParticipantPaymentStatus.Status.choices)
    my_payment_note = serializers.CharField(allow_blank=True)
    my_payment_receipts = MySheetPaymentReceiptSerializer(many=True)
    fee_summary = MemberFeeSummarySerializer()


class IdentityClaimCreateSerializer(serializers.Serializer):
    target_member_id = serializers.UUIDField()
    verification_note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=500
    )


class IdentityClaimReceiptSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    reference_code = serializers.CharField()
    status = serializers.ChoiceField(choices=IdentityClaimRequest.Status.choices)
    target_member_id = serializers.UUIDField()
    created_at = serializers.DateTimeField()


class ClaimActivitySerializer(serializers.Serializer):
    registration_id = serializers.UUIDField()
    module_slug = serializers.CharField(allow_blank=True)
    activity_name = serializers.CharField(allow_blank=True)
    activity_name_hi = serializers.CharField(allow_blank=True)
    category_name = serializers.CharField(allow_blank=True)
    category_name_hi = serializers.CharField(allow_blank=True)


class IdentityClaimProfileSnapshotSerializer(serializers.Serializer):
    member_id = serializers.UUIDField(allow_null=True)
    full_name = serializers.CharField(allow_blank=True)
    full_name_hi = serializers.CharField(allow_blank=True)
    email = serializers.CharField(allow_blank=True, required=False)
    phone = serializers.CharField(allow_blank=True)
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)
    date_of_birth = serializers.CharField(allow_blank=True)
    age = serializers.IntegerField(allow_null=True)
    gender = serializers.CharField(allow_blank=True)
    father_or_spouse_name = serializers.CharField(allow_blank=True, required=False)
    district = serializers.CharField(allow_blank=True, required=False)
    activities = ClaimActivitySerializer(many=True, required=False)


class IdentityClaimStaffSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    reference_code = serializers.CharField()
    status = serializers.ChoiceField(choices=IdentityClaimRequest.Status.choices)
    requester_profile = IdentityClaimProfileSnapshotSerializer()
    target_guest_profile = IdentityClaimProfileSnapshotSerializer()
    verification_note = serializers.CharField(allow_blank=True)
    reviewed_by_name = serializers.CharField(allow_blank=True)
    reviewed_at = serializers.DateTimeField(allow_null=True)
    review_note = serializers.CharField(allow_blank=True)
    created_at = serializers.DateTimeField()


class IdentityClaimCountsSerializer(serializers.Serializer):
    pending = serializers.IntegerField()
    approved = serializers.IntegerField()
    rejected = serializers.IntegerField()


class IdentityClaimListResponseSerializer(serializers.Serializer):
    counts = IdentityClaimCountsSerializer()
    results = IdentityClaimStaffSerializer(many=True)


class IdentityClaimDecisionSerializer(serializers.Serializer):
    review_note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=300
    )


class PaymentReceiptReceiptSerializer(serializers.Serializer):
    """Strictly non-private confirmation returned on POST /payment-receipts/."""

    id = serializers.UUIDField()
    reference_code = serializers.CharField()
    status = serializers.ChoiceField(choices=PaymentReceipt.Status.choices)
    covered_count = serializers.IntegerField()
    created_at = serializers.DateTimeField()


class PaymentReceiptTargetStaffSerializer(serializers.Serializer):
    member_id = serializers.UUIDField(allow_null=True)
    registration_id = serializers.UUIDField(allow_null=True)
    module_id = serializers.UUIDField(allow_null=True)
    module_name = serializers.CharField(allow_blank=True)
    module_name_hi = serializers.CharField(allow_blank=True)
    category_name = serializers.CharField(allow_blank=True)
    category_name_hi = serializers.CharField(allow_blank=True)
    entry_fee_amount = serializers.IntegerField()
    fee_amount_snapshot = serializers.IntegerField()
    name = serializers.CharField(allow_blank=True)
    name_hi = serializers.CharField(allow_blank=True)
    village = serializers.CharField(allow_blank=True)
    village_hi = serializers.CharField(allow_blank=True)
    activities = ClaimActivitySerializer(many=True)


class PaymentReceiptStaffSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    reference_code = serializers.CharField()
    status = serializers.ChoiceField(choices=PaymentReceipt.Status.choices)
    amount_text = serializers.CharField(allow_blank=True)
    verified_amount = serializers.IntegerField(allow_null=True)
    expected_total_fee = serializers.IntegerField()
    payable_units_count = serializers.IntegerField()
    transaction_note = serializers.CharField(allow_blank=True)
    submitter_name = serializers.CharField(allow_blank=True)
    submitter_phone = serializers.CharField(allow_blank=True)
    uploaded_by_member_name = serializers.CharField(allow_blank=True)
    targets = PaymentReceiptTargetStaffSerializer(many=True)
    image_url = serializers.CharField()
    official_receipt_url = serializers.CharField(allow_null=True)
    reviewed_by_name = serializers.CharField(allow_blank=True)
    reviewed_at = serializers.DateTimeField(allow_null=True)
    review_note = serializers.CharField(allow_blank=True)
    voided_by_name = serializers.CharField(allow_blank=True)
    voided_at = serializers.DateTimeField(allow_null=True)
    void_reason = serializers.CharField(allow_blank=True)
    created_at = serializers.DateTimeField()


class PaymentReceiptCountsSerializer(serializers.Serializer):
    pending = serializers.IntegerField()
    verified = serializers.IntegerField()
    rejected = serializers.IntegerField()
    voided = serializers.IntegerField()


class PaymentReceiptListResponseSerializer(serializers.Serializer):
    counts = PaymentReceiptCountsSerializer()
    results = PaymentReceiptStaffSerializer(many=True)


class PaymentReceiptDecisionSerializer(serializers.Serializer):
    review_note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=300
    )


class PaymentReceiptApproveSerializer(PaymentReceiptDecisionSerializer):
    verified_amount = serializers.IntegerField(required=False, allow_null=True, min_value=0)


class PaymentReceiptVoidSerializer(serializers.Serializer):
    void_reason = serializers.CharField(min_length=3, max_length=300, trim_whitespace=True)


class PaymentReconciliationSummarySerializer(serializers.Serializer):
    total_verified_amount = serializers.IntegerField()
    total_expected_fee = serializers.IntegerField()
    balance_remaining = serializers.IntegerField()
    verified_receipts_count = serializers.IntegerField()
    pending_receipts_count = serializers.IntegerField()
    rejected_receipts_count = serializers.IntegerField()
    voided_receipts_count = serializers.IntegerField()
    paid_units_count = serializers.IntegerField()
    pending_units_count = serializers.IntegerField()
    unpaid_units_count = serializers.IntegerField()


class PaymentReconciliationActivitySerializer(serializers.Serializer):
    module_id = serializers.UUIDField()
    module_name = serializers.CharField(allow_blank=True)
    module_name_hi = serializers.CharField(allow_blank=True)
    entry_fee_amount = serializers.IntegerField()
    paid_units = serializers.IntegerField()
    pending_units = serializers.IntegerField()
    unpaid_units = serializers.IntegerField()
    expected_total = serializers.IntegerField()
    verified_total = serializers.IntegerField()


class PaymentReconciliationVerifierSerializer(serializers.Serializer):
    verifier_id = serializers.UUIDField(allow_null=True)
    verifier_name = serializers.CharField(allow_blank=True)
    receipts_count = serializers.IntegerField()
    total_verified_amount = serializers.IntegerField()


class PaymentReconciliationResponseSerializer(serializers.Serializer):
    summary = PaymentReconciliationSummarySerializer()
    by_activity = PaymentReconciliationActivitySerializer(many=True)
    by_verifier = PaymentReconciliationVerifierSerializer(many=True)
    receipts = PaymentReceiptStaffSerializer(many=True)


class OfficialPaymentReceiptFestivalSerializer(serializers.Serializer):
    slug = serializers.CharField()
    title = serializers.CharField()
    title_hi = serializers.CharField(allow_blank=True)
    start_date = serializers.DateField(allow_null=True)
    end_date = serializers.DateField(allow_null=True)
    venue = serializers.CharField(allow_blank=True)
    venue_hi = serializers.CharField(allow_blank=True)


class OfficialPaymentReceiptItemSerializer(serializers.Serializer):
    participant_name = serializers.CharField(allow_blank=True)
    participant_name_hi = serializers.CharField(allow_blank=True)
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)
    module_name = serializers.CharField(allow_blank=True)
    module_name_hi = serializers.CharField(allow_blank=True)
    category_name = serializers.CharField(allow_blank=True)
    fee_amount = serializers.IntegerField()


class OfficialPaymentReceiptSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    reference_code = serializers.CharField()
    status = serializers.ChoiceField(choices=PaymentReceipt.Status.choices)
    festival = OfficialPaymentReceiptFestivalSerializer()
    verified_amount = serializers.IntegerField()
    expected_total_fee = serializers.IntegerField()
    transaction_note = serializers.CharField(allow_blank=True)
    verified_by_name = serializers.CharField(allow_blank=True)
    verified_at = serializers.DateTimeField(allow_null=True)
    voided_by_name = serializers.CharField(allow_blank=True)
    voided_at = serializers.DateTimeField(allow_null=True)
    void_reason = serializers.CharField(allow_blank=True)
    items = OfficialPaymentReceiptItemSerializer(many=True)


class FeeRegisterSummarySerializer(serializers.Serializer):
    total_participants = serializers.IntegerField()
    fully_paid_count = serializers.IntegerField()
    partial_or_unpaid_count = serializers.IntegerField()
    free_only_count = serializers.IntegerField()


class FeeRegisterGameSerializer(serializers.Serializer):
    module_id = serializers.UUIDField()
    module_name = serializers.CharField(allow_blank=True)
    module_name_hi = serializers.CharField(allow_blank=True)
    category_names = serializers.ListField(child=serializers.CharField())
    entry_fee_amount = serializers.IntegerField()
    payment_status = serializers.ChoiceField(choices=DISPLAY_PAYMENT_STATUS_CHOICES)
    fee_due = serializers.IntegerField()
    receipt_code = serializers.CharField(allow_blank=True)


class FeeRegisterRowSerializer(serializers.Serializer):
    member_id = serializers.CharField(help_text="Empty for a player known only by name.")
    team_member_id = serializers.CharField(required=False)
    display_name = serializers.CharField(allow_blank=True)
    display_name_hi = serializers.CharField(allow_blank=True)
    father_or_spouse_name = serializers.CharField(allow_blank=True)
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)
    phone = serializers.CharField(allow_blank=True)
    games = FeeRegisterGameSerializer(many=True)
    total_due = serializers.IntegerField()
    total_verified = serializers.IntegerField()


class FeeVerificationRegisterResponseSerializer(serializers.Serializer):
    festival = OfficialPaymentReceiptFestivalSerializer()
    generated_at = serializers.DateTimeField()
    summary = FeeRegisterSummarySerializer()
    rows = FeeRegisterRowSerializer(many=True)


class AdminDirectEditSerializer(serializers.Serializer):
    target_member_id = serializers.UUIDField(required=False, allow_null=True)
    target_team_member_id = serializers.UUIDField(required=False, allow_null=True)
    full_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    full_name_hi = serializers.CharField(required=False, allow_blank=True, max_length=150)
    village_unit = serializers.CharField(required=False, allow_blank=True, max_length=120)
    village_unit_hi = serializers.CharField(required=False, allow_blank=True, max_length=120)
    phone = serializers.CharField(required=False, allow_blank=True, max_length=40)
    date_of_birth = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=32
    )
    approx_age = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=120
    )
    gender = serializers.CharField(required=False, allow_blank=True, max_length=24)
    father_or_spouse_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    district = serializers.CharField(required=False, allow_blank=True, max_length=120)
    email = serializers.CharField(required=False, allow_blank=True, max_length=254)
    team_name = serializers.CharField(required=False, allow_blank=True, max_length=120)
    team_name_hi = serializers.CharField(required=False, allow_blank=True, max_length=120)
    category_id = serializers.UUIDField(required=False)
    status = serializers.ChoiceField(choices=EventRegistration.Status.choices, required=False)
    seed_number = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    needs_partner = serializers.BooleanField(required=False)
    requested_partner_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    partner_registration_id = serializers.UUIDField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True)
    payment_status = serializers.ChoiceField(
        choices=ParticipantPaymentStatus.Status.choices, required=False
    )
    payment_note = serializers.CharField(required=False, allow_blank=True, max_length=300)
    # What the form showed when it was opened. If it is no longer true, nothing is saved.
    payment_status_seen = serializers.ChoiceField(
        choices=ParticipantPaymentStatus.Status.choices, required=False
    )
    confirm_locked_structural = serializers.BooleanField(required=False, default=False)
    override_cap = serializers.BooleanField(required=False, default=True)


class AdminDirectEditResponseSerializer(serializers.Serializer):
    registration_id = serializers.UUIDField()
    category_id = serializers.UUIDField()
    status = serializers.ChoiceField(choices=EventRegistration.Status.choices)
    updated = serializers.BooleanField()


# Spec 028 (US4): Community Talent Felicitation Nominations


class NominationCategoryOptionSerializer(serializers.Serializer):
    slug = serializers.CharField()
    name = serializers.CharField(allow_blank=True)
    name_hi = serializers.CharField(allow_blank=True)


class TalentNominationOptionsSerializer(serializers.Serializer):
    nominations_open = serializers.BooleanField()
    nominations_close_at = serializers.DateTimeField(allow_null=True)
    is_closed = serializers.BooleanField()
    instructions = serializers.CharField(allow_blank=True)
    instructions_hi = serializers.CharField(allow_blank=True)
    categories = NominationCategoryOptionSerializer(many=True)


class TalentNominationSubmitSerializer(serializers.Serializer):
    nominee_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    nominee_name_hi = serializers.CharField(required=False, allow_blank=True, max_length=150)
    father_or_spouse_name = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=150
    )
    village_unit = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=120
    )
    village_unit_hi = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=120
    )
    nominee_phone = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=40
    )
    category_slug = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=60
    )
    achievement_title = serializers.CharField(max_length=160)
    achievement_summary = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=1000
    )
    is_self_nomination = serializers.BooleanField(required=False, default=False)
    nominator_name = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=150
    )
    nominator_phone = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=40
    )


class TalentNominationReceiptSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    reference_code = serializers.CharField()
    status = serializers.ChoiceField(choices=TalentNomination.Status.choices)
    created_at = serializers.DateTimeField()


class TalentNominationCountsSerializer(serializers.Serializer):
    pending = serializers.IntegerField()
    shortlisted = serializers.IntegerField()
    approved = serializers.IntegerField()
    rejected = serializers.IntegerField()
    published = serializers.IntegerField()


class TalentNominationStaffItemSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    reference_code = serializers.CharField()
    nominee_name = serializers.CharField(allow_blank=True)
    nominee_name_hi = serializers.CharField(allow_blank=True)
    father_or_spouse_name = serializers.CharField(allow_blank=True)
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)
    nominee_phone = serializers.CharField(allow_blank=True)
    category_slug = serializers.CharField(allow_blank=True)
    category_label = serializers.CharField(allow_blank=True)
    category_label_hi = serializers.CharField(allow_blank=True)
    achievement_title = serializers.CharField()
    achievement_summary = serializers.CharField(allow_blank=True)
    has_proof_image = serializers.BooleanField()
    proof_image_url = serializers.CharField(allow_null=True)
    is_self_nomination = serializers.BooleanField()
    nominator_name = serializers.CharField(allow_blank=True)
    nominator_phone = serializers.CharField(allow_blank=True)
    submitted_by_member_id = serializers.UUIDField(allow_null=True)
    linked_member_id = serializers.UUIDField(allow_null=True)
    linked_member_name = serializers.CharField(allow_blank=True)
    linked_award_id = serializers.UUIDField(allow_null=True)
    status = serializers.ChoiceField(choices=TalentNomination.Status.choices)
    is_published_to_honors = serializers.BooleanField()
    ceremony_order = serializers.IntegerField()
    possible_duplicate_ids = serializers.ListField(child=serializers.UUIDField())
    reviewed_by_name = serializers.CharField(allow_blank=True)
    reviewed_at = serializers.DateTimeField(allow_null=True)
    review_note = serializers.CharField(allow_blank=True)
    created_at = serializers.DateTimeField()


class TalentNominationListResponseSerializer(serializers.Serializer):
    counts = TalentNominationCountsSerializer()
    results = TalentNominationStaffItemSerializer(many=True)


class TalentNominationReviewSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=[
            TalentNomination.Status.SHORTLISTED,
            TalentNomination.Status.APPROVED,
            TalentNomination.Status.REJECTED,
        ]
    )
    review_note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=300
    )
    ceremony_order = serializers.IntegerField(required=False, min_value=0)
    linked_member_id = serializers.UUIDField(required=False, allow_null=True)


class TalentNominationPublishResponseSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    reference_code = serializers.CharField()
    status = serializers.ChoiceField(choices=TalentNomination.Status.choices)
    is_published_to_honors = serializers.BooleanField()
    linked_award_id = serializers.UUIDField(allow_null=True)
    item = TalentNominationStaffItemSerializer()
