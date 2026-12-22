"""Spec 032: invoices, the ready-to-open check and building teams."""

from __future__ import annotations

from rest_framework import serializers

from events.models import Festival

STATE_CHOICES = [
    ("WAITING", "Waiting for approval"),
    ("NOT_PAID", "Not paid"),
    ("PAID", "Paid"),
    ("FREE", "Free"),
    ("CANCELLED", "Cancelled"),
]
LOOKING_CHOICES = [("PARTNER", "Partner"), ("TEAM", "Team")]


class InvoiceEventSerializer(serializers.Serializer):
    slug = serializers.CharField()
    title = serializers.CharField()
    title_hi = serializers.CharField()
    start_date = serializers.DateField(allow_null=True)
    end_date = serializers.DateField(allow_null=True)
    venue = serializers.CharField()
    venue_hi = serializers.CharField()
    organizer_name = serializers.CharField()
    organizer_name_hi = serializers.CharField()
    payment_mode = serializers.ChoiceField(choices=Festival.PaymentMode.choices)
    fee_instructions = serializers.CharField()
    fee_instructions_hi = serializers.CharField()


class InvoiceGroupSerializer(serializers.Serializer):
    name = serializers.CharField()
    name_hi = serializers.CharField()


class InvoiceLineSerializer(serializers.Serializer):
    module_name = serializers.CharField()
    module_name_hi = serializers.CharField()
    groups = InvoiceGroupSerializer(many=True)
    team_name = serializers.CharField()
    looking_for = serializers.ChoiceField(choices=LOOKING_CHOICES, allow_blank=True)
    amount = serializers.IntegerField()
    state = serializers.ChoiceField(choices=STATE_CHOICES)
    fee_changed = serializers.BooleanField()


class InvoicePlayerSerializer(serializers.Serializer):
    name = serializers.CharField()
    name_hi = serializers.CharField()
    captain = serializers.BooleanField()
    amount = serializers.IntegerField()
    state = serializers.ChoiceField(choices=STATE_CHOICES)


class InvoiceTeamSerializer(serializers.Serializer):
    name = serializers.CharField()
    name_hi = serializers.CharField()
    module_name = serializers.CharField()
    module_name_hi = serializers.CharField()
    group = InvoiceGroupSerializer()
    players = InvoicePlayerSerializer(many=True)
    total = serializers.IntegerField()
    paid_amount = serializers.IntegerField()
    balance_due = serializers.IntegerField()
    number = serializers.CharField()
    token = serializers.CharField(help_text="Opens the team's own invoice; empty while waiting.")


class InvoiceSerializer(serializers.Serializer):
    """No phone, age, birth date, father's name or district (FR-005)."""

    number = serializers.CharField()
    kind = serializers.ChoiceField(choices=[("PERSON", "Person"), ("TEAM", "Team")])
    state = serializers.ChoiceField(choices=STATE_CHOICES)
    created_at = serializers.DateTimeField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    village_unit = serializers.CharField()
    village_unit_hi = serializers.CharField()
    captain_name = serializers.CharField()
    lines = InvoiceLineSerializer(many=True)
    players = InvoicePlayerSerializer(many=True)
    teams = InvoiceTeamSerializer(many=True)
    total = serializers.IntegerField()
    paid_amount = serializers.IntegerField()
    balance_due = serializers.IntegerField()
    event = InvoiceEventSerializer(required=False)


class StaffInvoiceSerializer(InvoiceSerializer):
    member_id = serializers.UUIDField(required=False, allow_null=True)


class StaffInvoiceListSerializer(serializers.Serializer):
    event = InvoiceEventSerializer()
    results = StaffInvoiceSerializer(many=True)


class GiveInvoiceSerializer(serializers.Serializer):
    member_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    number = serializers.CharField(required=False, allow_blank=True, default="", max_length=12)


class InvoiceLinkSerializer(serializers.Serializer):
    number = serializers.CharField()
    token = serializers.CharField()


class ReadinessItemSerializer(serializers.Serializer):
    code = serializers.CharField()
    level = serializers.ChoiceField(choices=[("BLOCK", "Blocks opening"), ("WARN", "Warning")])
    target = serializers.ChoiceField(
        choices=[("games", "Games"), ("settings", "Settings"), ("contacts", "Contacts")]
    )
    module_id = serializers.UUIDField(allow_null=True)
    module_slug = serializers.CharField()
    module_name = serializers.CharField()
    module_name_hi = serializers.CharField()
    value = serializers.CharField()


class ReadinessSerializer(serializers.Serializer):
    can_open = serializers.BooleanField()
    items = ReadinessItemSerializer(many=True)


class HideEmptyGroupsSerializer(serializers.Serializer):
    hidden = serializers.IntegerField()
    games_left_open = serializers.ListField(child=serializers.CharField())


class BuildTeamSerializer(serializers.Serializer):
    registration_ids = serializers.ListField(
        child=serializers.UUIDField(), min_length=1, max_length=40
    )
    team_name = serializers.CharField(required=False, allow_blank=True, default="", max_length=120)
    captain_member_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    team_registration_id = serializers.UUIDField(required=False, allow_null=True, default=None)
