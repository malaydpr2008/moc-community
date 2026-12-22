"""Spec 023: DRF serializers for public pre-registration intake, staff review, pairing & summary."""

from __future__ import annotations

import uuid
from typing import Any

from django.db.models import Q
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from accounts.models import MemberProfile
from events.models import (
    EntryInvoice,
    EventCategory,
    EventRegistration,
    Festival,
    RegistrationRequest,
)
from events.services.intake import SAME_PERSON, find_member_matches
from events.services.invoices import amount_for_signup

PARTNER_MODE_CHOICES = [
    ("NONE", "None"),
    ("NAMED", "I have a partner"),
    ("LOOKING", "Looking for a partner"),
]


TEAM_MODE_CHOICES = [
    ("NONE", "Not a team game"),
    ("HAVE_TEAM", "I have a team"),
    ("FIND_TEAM", "Find me a team"),
]
INTAKE_STATE_CHOICES = [
    ("OPEN", "Open"),
    ("NOT_YET", "Not open yet"),
    ("LATE", "Late requests only"),
    ("CLOSED", "Closed"),
]


class IntakeCategoryOptionSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    entry_type = serializers.CharField()
    age_min = serializers.IntegerField(allow_null=True)
    age_max = serializers.IntegerField(allow_null=True)
    age_group_filter = serializers.CharField()
    gender_filter = serializers.CharField()
    registration_open = serializers.BooleanField()
    is_locked = serializers.BooleanField()
    max_participants = serializers.IntegerField(allow_null=True)
    active_count = serializers.IntegerField()


class IntakePromptChoiceOptionSerializer(serializers.Serializer):
    value = serializers.CharField()
    label = serializers.CharField(allow_blank=True)
    label_hi = serializers.CharField(allow_blank=True)


class IntakePromptOptionSerializer(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField(allow_blank=True)
    label_hi = serializers.CharField(allow_blank=True)
    kind = serializers.ChoiceField(choices=[("text", "Text"), ("choice", "Choice")])
    choices = IntakePromptChoiceOptionSerializer(many=True, required=False, default=list)
    required = serializers.BooleanField()
    is_public = serializers.BooleanField(default=False)


class PublicCoordinatorOptionSerializer(serializers.Serializer):
    name = serializers.CharField(allow_blank=True)
    name_hi = serializers.CharField(allow_blank=True)
    role = serializers.CharField(allow_blank=True)
    role_hi = serializers.CharField(allow_blank=True)
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)
    phone = serializers.CharField(allow_blank=True)
    show_phone = serializers.BooleanField()


class IntakeModuleOptionSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    kind = serializers.CharField()
    template_type = serializers.CharField()
    is_cultural = serializers.BooleanField()
    live_status = serializers.CharField()
    entry_fee_amount = serializers.IntegerField()
    effective_fee_billing_basis = serializers.ChoiceField(choices=Festival.FeeBillingBasis.choices)
    entries_close_at = serializers.DateTimeField(allow_null=True)
    is_registration_closed = serializers.BooleanField()
    intake_state = serializers.ChoiceField(choices=INTAKE_STATE_CHOICES)
    counts_toward_cap = serializers.BooleanField()
    intake_prompts = IntakePromptOptionSerializer(many=True)
    rules_declaration_required = serializers.BooleanField()
    rules_declaration_text = serializers.CharField(allow_blank=True)
    rules_declaration_text_hi = serializers.CharField(allow_blank=True)
    coordinators = PublicCoordinatorOptionSerializer(many=True)
    categories = IntakeCategoryOptionSerializer(many=True)


class IntakeFestivalOptionSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    slug = serializers.CharField()
    title = serializers.CharField()
    title_hi = serializers.CharField()
    start_date = serializers.DateField(allow_null=True)
    end_date = serializers.DateField(allow_null=True)
    venue = serializers.CharField()
    venue_hi = serializers.CharField()
    public_intake_open = serializers.BooleanField()
    max_sports_per_person = serializers.IntegerField(allow_null=True)
    max_cultural_per_person = serializers.IntegerField(allow_null=True)
    max_total_per_person = serializers.IntegerField(allow_null=True)
    fee_billing_basis = serializers.ChoiceField(choices=Festival.FeeBillingBasis.choices)
    fee_instructions = serializers.CharField(allow_blank=True)
    fee_instructions_hi = serializers.CharField(allow_blank=True)
    entries_open_at = serializers.DateTimeField(allow_null=True)
    entries_close_at = serializers.DateTimeField(allow_null=True)
    intake_state = serializers.ChoiceField(choices=INTAKE_STATE_CHOICES)
    organizer_name = serializers.CharField(allow_blank=True)
    organizer_name_hi = serializers.CharField(allow_blank=True)


class IntakeOptionsSerializer(serializers.Serializer):
    festival = IntakeFestivalOptionSerializer()
    modules = IntakeModuleOptionSerializer(many=True)
    age_on = serializers.DateField()


class IntakeSubmitItemSerializer(serializers.Serializer):
    category_id = serializers.UUIDField()
    partner_mode = serializers.ChoiceField(
        choices=PARTNER_MODE_CHOICES, required=False, default="NONE"
    )
    partner_name = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=150
    )
    partner_phone = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=40
    )
    team_mode = serializers.ChoiceField(
        choices=TEAM_MODE_CHOICES,
        required=False,
        default="NONE",
        help_text="Team games: bring a team, or join the list of players looking for one.",
    )
    team_name = serializers.CharField(required=False, allow_blank=True, default="", max_length=120)
    team_players = serializers.ListField(
        child=serializers.CharField(allow_blank=True, max_length=150),
        required=False,
        default=list,
        max_length=40,
        help_text="The other players' names, without the person signing up.",
    )
    performance_title = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=200
    )
    custom_responses = serializers.DictField(
        child=serializers.CharField(allow_blank=True, allow_null=True),
        required=False,
        default=dict,
    )
    rules_declaration_accepted = serializers.BooleanField(required=False, default=False)


class IntakeSubmitSerializer(serializers.Serializer):
    idempotency_key = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=64
    )
    website = serializers.CharField(required=False, allow_blank=True, default="", max_length=120)
    request_type = serializers.ChoiceField(
        choices=RegistrationRequest.RequestType.choices,
        required=False,
        default=RegistrationRequest.RequestType.NEW,
    )
    full_name = serializers.CharField(max_length=150)
    father_or_spouse_name = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=150
    )
    gender = serializers.ChoiceField(
        choices=MemberProfile.Gender.choices, required=False, allow_blank=True, default=""
    )
    date_of_birth = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, default=None, max_length=32
    )
    approx_age = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=120, default=None
    )
    village_unit = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=120
    )
    district = serializers.CharField(required=False, allow_blank=True, default="", max_length=120)
    phone = serializers.CharField(required=False, allow_blank=True, default="", max_length=40)
    is_on_behalf = serializers.BooleanField(required=False, default=False)
    for_self = serializers.BooleanField(
        required=False,
        default=False,
        help_text="Signed-in people only: enter my own profile.",
    )
    for_member_id = serializers.UUIDField(
        required=False,
        allow_null=True,
        default=None,
        help_text="Signed-in people only: enter a child linked to my account.",
    )
    submitted_by_name = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=150
    )
    email = serializers.EmailField(
        required=False,
        allow_blank=True,
        default="",
        help_text="Optional. With the phone number, it lets the person link this sign-up later.",
    )
    submitted_by_phone = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=40
    )
    correction_note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=1000
    )
    items = IntakeSubmitItemSerializer(many=True, required=False, default=list)


class IntakePersonSerializer(serializers.Serializer):
    """Spec 038: someone a signed-in person can register without typing anything again."""

    member_id = serializers.UUIDField()
    is_me = serializers.BooleanField()
    full_name = serializers.CharField(allow_blank=True)
    full_name_hi = serializers.CharField(allow_blank=True)
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)
    gender = serializers.CharField(allow_blank=True)
    age = serializers.IntegerField(allow_null=True, help_text="On the first day of the event.")
    missing = serializers.ListField(
        child=serializers.CharField(), help_text="Details the card lacks: only these are asked."
    )
    no_fee = serializers.BooleanField()
    entered_category_ids = serializers.ListField(child=serializers.UUIDField())


class IntakeInvoiceSerializer(serializers.Serializer):
    number = serializers.CharField()
    total = serializers.IntegerField()
    amount_open = serializers.BooleanField(help_text="The event organizer writes the amount.")


class IntakeReceiptItemSerializer(serializers.Serializer):
    module_label = serializers.CharField()
    module_label_hi = serializers.CharField(required=False, allow_blank=True, default="")
    category_label = serializers.CharField()
    category_label_hi = serializers.CharField(required=False, allow_blank=True, default="")
    partner_mode = serializers.CharField()


class IntakeReceiptSerializer(serializers.Serializer):
    """Strictly non-private receipt/status view (never exposes phone, DOB, father, or district)."""

    reference_code = serializers.CharField()
    request_type = serializers.ChoiceField(choices=RegistrationRequest.RequestType.choices)
    status = serializers.ChoiceField(choices=RegistrationRequest.Status.choices)
    full_name = serializers.CharField()
    village_unit = serializers.CharField()
    items = IntakeReceiptItemSerializer(many=True)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField(required=False)
    has_warnings = serializers.BooleanField()
    review_note = serializers.CharField(required=False, allow_blank=True)
    is_late = serializers.BooleanField()
    invoice = IntakeInvoiceSerializer(
        required=False,
        allow_null=True,
        help_text="Only in the answer to the phone that sent the form, never by reference code.",
    )


def build_receipt_payload(
    req: RegistrationRequest,
    *,
    include_updated: bool = False,
    invoice: EntryInvoice | None = None,
) -> dict[str, Any]:
    raw_items = list(req.items or [])
    missing_cat_ids: set[uuid.UUID] = set()
    for item in raw_items:
        if not item.get("module_label_hi") or not item.get("category_label_hi"):
            raw_cid = item.get("category_id")
            if raw_cid:
                try:
                    missing_cat_ids.add(uuid.UUID(str(raw_cid)))
                except (ValueError, TypeError):
                    pass
    fallback_cats: dict[str, EventCategory] = {}
    if missing_cat_ids:
        fallback_cats = {
            str(cat.pk): cat
            for cat in EventCategory.objects.select_related("module").filter(
                module__festival_id=req.festival_id,
                pk__in=missing_cat_ids,
            )
        }

    items_out: list[dict[str, str]] = []
    for i in raw_items:
        cat = fallback_cats.get(str(i.get("category_id") or ""))
        mod_hi = str(i.get("module_label_hi") or "")
        cat_hi = str(i.get("category_label_hi") or "")
        if not mod_hi and cat is not None:
            mod_hi = cat.module.name_hi or ""
        if not cat_hi and cat is not None:
            cat_hi = cat.name_hi or ""
        items_out.append(
            {
                "module_label": str(i.get("module_label") or ""),
                "module_label_hi": mod_hi,
                "category_label": str(i.get("category_label") or ""),
                "category_label_hi": cat_hi,
                "partner_mode": str(i.get("partner_mode") or "NONE"),
            }
        )

    out: dict[str, Any] = {
        "reference_code": req.reference_code,
        "request_type": req.request_type,
        "status": req.status,
        "full_name": req.full_name,
        "village_unit": req.village_unit,
        "items": items_out,
        "created_at": req.created_at,
        # Whoever signed up is not told that the person was already here (spec 037 FR-011).
        "has_warnings": any(w.get("code") != SAME_PERSON for w in req.warnings or []),
        "is_late": req.is_late,
    }
    if invoice is not None:
        out["invoice"] = {"number": invoice.number, **amount_for_signup(invoice, req)}
    if include_updated:
        out["updated_at"] = req.updated_at
        out["review_note"] = (
            req.review_note if req.status == RegistrationRequest.Status.REJECTED else ""
        )
    return out


class CandidateMatchSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    full_name = serializers.CharField()
    father_or_spouse_name = serializers.CharField()
    village_unit = serializers.CharField()
    district = serializers.CharField()
    phone = serializers.CharField()
    date_of_birth = serializers.DateField(allow_null=True)
    approx_age = serializers.IntegerField(allow_null=True)
    gender = serializers.CharField()
    signed_in = serializers.BooleanField()
    match_reasons = serializers.ListField(child=serializers.CharField())
    existing_category_ids = serializers.ListField(child=serializers.CharField())


class MatchedMemberSummarySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    full_name = serializers.CharField()
    father_or_spouse_name = serializers.CharField()
    village_unit = serializers.CharField()
    district = serializers.CharField()
    phone = serializers.CharField()
    date_of_birth = serializers.DateField(allow_null=True)
    approx_age = serializers.IntegerField(allow_null=True)
    gender = serializers.CharField()
    signed_in = serializers.BooleanField()


class RegistrationRequestStaffItemSerializer(serializers.Serializer):
    category_id = serializers.CharField(required=False, allow_blank=True, default="")
    module_label = serializers.CharField(required=False, allow_blank=True, default="")
    module_label_hi = serializers.CharField(required=False, allow_blank=True, default="")
    category_label = serializers.CharField(required=False, allow_blank=True, default="")
    category_label_hi = serializers.CharField(required=False, allow_blank=True, default="")
    partner_mode = serializers.CharField(required=False, allow_blank=True, default="NONE")
    partner_name = serializers.CharField(required=False, allow_blank=True, default="")
    partner_phone = serializers.CharField(required=False, allow_blank=True, default="")
    partner_phone_raw = serializers.CharField(required=False, allow_blank=True, default="")
    team_mode = serializers.CharField(required=False, allow_blank=True, default="NONE")
    team_name = serializers.CharField(required=False, allow_blank=True, default="")
    team_players = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )
    performance_title = serializers.CharField(required=False, allow_blank=True, default="")
    custom_responses = serializers.DictField(
        child=serializers.CharField(allow_blank=True),
        required=False,
        default=dict,
    )
    rules_declaration_accepted = serializers.BooleanField(required=False, default=False)
    rules_declaration_accepted_at = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, default=None
    )
    warnings = serializers.ListField(child=serializers.CharField(), required=False, default=list)


class TeamPlayerMatchSerializer(serializers.Serializer):
    """People on the list with the same name as a player in a team sign-up."""

    category_id = serializers.CharField()
    index = serializers.IntegerField()
    id = serializers.UUIDField()
    full_name = serializers.CharField()
    father_or_spouse_name = serializers.CharField()
    village_unit = serializers.CharField()


class RegistrationRequestStaffSerializer(serializers.ModelSerializer):
    festival_id = serializers.UUIDField(read_only=True)
    matched_member_id = serializers.UUIDField(read_only=True, allow_null=True)
    items = serializers.ListField(child=RegistrationRequestStaffItemSerializer(), read_only=True)
    reviewed_by_name = serializers.SerializerMethodField()
    matched_member_summary = serializers.SerializerMethodField()
    candidate_matches = serializers.SerializerMethodField()
    team_player_matches = serializers.SerializerMethodField()

    class Meta:
        model = RegistrationRequest
        fields = [
            "id",
            "festival_id",
            "reference_code",
            "request_type",
            "status",
            "full_name",
            "father_or_spouse_name",
            "gender",
            "date_of_birth",
            "approx_age",
            "village_unit",
            "district",
            "phone",
            "phone_raw",
            "is_on_behalf",
            "submitted_by_name",
            "submitted_by_phone",
            "submitted_by_phone_raw",
            "items",
            "correction_note",
            "warnings",
            "matched_member_id",
            "matched_member_summary",
            "candidate_matches",
            "team_player_matches",
            "is_late",
            "created_registration_ids",
            "reviewed_by_name",
            "reviewed_at",
            "review_note",
            "version",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_reviewed_by_name(self, obj: RegistrationRequest) -> str:
        return obj.reviewed_by.full_name if obj.reviewed_by else ""

    def get_matched_member_summary(self, obj: RegistrationRequest) -> dict[str, Any] | None:
        m = obj.matched_member
        if m is None:
            return None
        return {
            "id": m.id,
            "full_name": m.full_name,
            "father_or_spouse_name": m.father_or_spouse_name,
            "village_unit": m.village_unit,
            "district": m.district,
            "phone": m.phone,
            "date_of_birth": m.date_of_birth,
            "approx_age": m.approx_age,
            "gender": m.gender,
            "signed_in": m.user_id is not None,
        }

    @extend_schema_field(TeamPlayerMatchSerializer(many=True))
    def get_team_player_matches(self, obj: RegistrationRequest) -> list[dict[str, Any]]:
        if obj.status != RegistrationRequest.Status.WAITING:
            return []
        out: list[dict[str, Any]] = []
        for item in obj.items or []:
            if not isinstance(item, dict) or item.get("team_mode") != "HAVE_TEAM":
                continue
            for index, name in enumerate(item.get("team_players") or []):
                for match in find_member_matches(
                    full_name=str(name),
                    require_name_match=True,
                    limit=4,
                    index=self.context.get("member_index"),
                ):
                    member = match["member"]
                    out.append(
                        {
                            "category_id": str(item.get("category_id") or ""),
                            "index": index,
                            "id": member.id,
                            "full_name": member.full_name,
                            "father_or_spouse_name": member.father_or_spouse_name,
                            "village_unit": member.village_unit,
                        }
                    )
        return out

    def get_candidate_matches(self, obj: RegistrationRequest) -> list[dict[str, Any]]:
        if obj.status not in (
            RegistrationRequest.Status.WAITING,
            RegistrationRequest.Status.AUTO_ADDED,
        ):
            return []
        found = find_member_matches(
            full_name=obj.full_name,
            father_or_spouse_name=obj.father_or_spouse_name,
            village_unit=obj.village_unit,
            phone=obj.phone,
            exclude_member_id=(
                obj.matched_member_id
                if obj.status == RegistrationRequest.Status.AUTO_ADDED
                else None
            ),
            limit=5,
            index=self.context.get("member_index"),
        )
        if not found:
            return []
        preloaded_active: dict[str, set[str]] | None = self.context.get(
            "active_categories_by_member"
        )
        if preloaded_active is not None:
            active_by_member = preloaded_active
        else:
            member_ids = [c["member"].id for c in found]
            member_id_set = {str(mid) for mid in member_ids}
            active_by_member = {}
            for row in (
                EventRegistration.objects.filter(
                    category__module__festival_id=obj.festival_id,
                    status__in=[
                        EventRegistration.Status.REGISTERED,
                        EventRegistration.Status.CHECKED_IN,
                    ],
                )
                .filter(Q(member_id__in=member_ids) | Q(team__members__member_id__in=member_ids))
                .values("member_id", "team__members__member_id", "category_id")
            ):
                cat_str = str(row["category_id"])
                for mid in (row["member_id"], row["team__members__member_id"]):
                    if mid is not None and str(mid) in member_id_set:
                        active_by_member.setdefault(str(mid), set()).add(cat_str)

        return [
            {
                "id": c["member"].id,
                "full_name": c["member"].full_name,
                "father_or_spouse_name": c["member"].father_or_spouse_name,
                "village_unit": c["member"].village_unit,
                "district": c["member"].district,
                "phone": c["member"].phone,
                "date_of_birth": c["member"].date_of_birth,
                "approx_age": c["member"].approx_age,
                "gender": c["member"].gender,
                "signed_in": c["member"].user_id is not None,
                "match_reasons": c["reasons"],
                "existing_category_ids": sorted(active_by_member.get(str(c["member"].id), set())),
            }
            for c in found
        ]


class RequestCountsSerializer(serializers.Serializer):
    waiting = serializers.IntegerField()
    auto_added = serializers.IntegerField()
    approved = serializers.IntegerField()
    merged = serializers.IntegerField()
    rejected = serializers.IntegerField()
    undone = serializers.IntegerField()


class FestivalRequestsResponseSerializer(serializers.Serializer):
    counts = RequestCountsSerializer()
    results = RegistrationRequestStaffSerializer(many=True)


class ApproveRequestSerializer(serializers.Serializer):
    base_version = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    review_note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=300
    )
    category_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_null=True, default=None
    )
    partner_links = serializers.DictField(
        child=serializers.UUIDField(), required=False, default=dict
    )
    allow_non_new = serializers.BooleanField(required=False, default=False)
    override_cap = serializers.BooleanField(required=False, default=False)
    player_links = serializers.DictField(
        child=serializers.DictField(child=serializers.UUIDField()),
        required=False,
        default=dict,
        help_text="Who a name in a team is: {group id: {place in the list: member id}}.",
    )
    confirm_draw_made = serializers.BooleanField(
        required=False, default=False, help_text="Add the person although the draw is made."
    )


class MergeRequestSerializer(serializers.Serializer):
    base_version = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    target_member_id = serializers.UUIDField()
    field_choices = serializers.DictField(
        child=serializers.ChoiceField(choices=["existing", "incoming"]),
        required=False,
        default=dict,
    )
    add_items = serializers.BooleanField(required=False, default=True)
    review_note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=300
    )
    override_cap = serializers.BooleanField(required=False, default=False)
    player_links = serializers.DictField(
        child=serializers.DictField(child=serializers.UUIDField()),
        required=False,
        default=dict,
        help_text="Who a name in a team is: {group id: {place in the list: member id}}.",
    )
    confirm_draw_made = serializers.BooleanField(
        required=False, default=False, help_text="Add the person although the draw is made."
    )


class ApplyCorrectionSerializer(serializers.Serializer):
    base_version = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    target_member_id = serializers.UUIDField()
    field_choices = serializers.DictField(
        child=serializers.ChoiceField(choices=["existing", "incoming"]),
        required=False,
        default=dict,
    )
    add_category_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_null=True, default=None
    )
    remove_registration_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list
    )
    review_note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=300
    )
    override_cap = serializers.BooleanField(required=False, default=False)
    confirm_draw_made = serializers.BooleanField(
        required=False, default=False, help_text="Add the person although the draw is made."
    )


class RejectUndoRequestSerializer(serializers.Serializer):
    base_version = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    review_note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=300
    )


class PairCombineSerializer(serializers.Serializer):
    registration_a_id = serializers.UUIDField()
    registration_b_id = serializers.UUIDField()
    pair_name = serializers.CharField(required=False, allow_blank=True, default="", max_length=120)


class VerificationTeamMemberSerializer(serializers.Serializer):
    display_name = serializers.CharField()
    village_unit = serializers.CharField()


class VerificationActivityEntrySerializer(serializers.Serializer):
    display_name = serializers.CharField()
    village_unit = serializers.CharField()
    needs_partner = serializers.BooleanField()
    team_members = VerificationTeamMemberSerializer(many=True)


class VerificationActivityGroupSerializer(serializers.Serializer):
    module_id = serializers.UUIDField()
    module_name = serializers.CharField()
    module_name_hi = serializers.CharField()
    category_id = serializers.UUIDField()
    category_name = serializers.CharField()
    category_name_hi = serializers.CharField()
    entry_type = serializers.ChoiceField(choices=EventCategory.EntryType.choices)
    entry_count = serializers.IntegerField()
    unpaired_count = serializers.IntegerField()
    entries = VerificationActivityEntrySerializer(many=True)


class VerificationVillageEntrySerializer(serializers.Serializer):
    display_name = serializers.CharField()
    activities = serializers.ListField(child=serializers.CharField())
    activities_hi = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )


class VerificationVillageGroupSerializer(serializers.Serializer):
    village_unit = serializers.CharField()
    people_count = serializers.IntegerField()
    entries = VerificationVillageEntrySerializer(many=True)


class VerificationCountsSerializer(serializers.Serializer):
    approved_entries = serializers.IntegerField()
    waiting_requests = serializers.IntegerField()
    auto_added_requests = serializers.IntegerField()
    unpaired_doubles = serializers.IntegerField()
    missing_dob = serializers.IntegerField()
    missing_phone = serializers.IntegerField()
    missing_village = serializers.IntegerField()


class VerificationShareLinksSerializer(serializers.Serializer):
    list_url = serializers.CharField()
    register_url = serializers.CharField()


class VerificationSummarySerializer(serializers.Serializer):
    counts = VerificationCountsSerializer()
    by_activity = VerificationActivityGroupSerializer(many=True)
    by_village = VerificationVillageGroupSerializer(many=True)
    share_links = VerificationShareLinksSerializer()
