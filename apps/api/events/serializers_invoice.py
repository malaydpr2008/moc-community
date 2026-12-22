"""Spec 032: invoices, the ready-to-open check and building teams."""

from __future__ import annotations

from rest_framework import serializers

from events.models import EntryPaymentStatus, Festival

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
    photo_state = serializers.ChoiceField(
        choices=[("WAITING", "Waiting for staff"), ("REFUSED", "Refused")],
        allow_blank=True,
        help_text="The payment photo sent for this invoice, if any.",
    )
    photo_note = serializers.CharField(help_text="Why staff refused the photo.")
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


class MarkInvoicesPaidSerializer(serializers.Serializer):
    numbers = serializers.ListField(
        child=serializers.CharField(max_length=12), min_length=1, max_length=60
    )
    paid_by = serializers.ChoiceField(
        choices=EntryPaymentStatus.PaidBy.choices, required=False, default="CASH"
    )
    paper_receipt_number = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=40
    )
    note = serializers.CharField(required=False, allow_blank=True, default="", max_length=300)


class MarkedPaidSerializer(serializers.Serializer):
    invoices = serializers.IntegerField()
    games = serializers.IntegerField()
    amount = serializers.IntegerField()


class UndoPaidSerializer(serializers.Serializer):
    number = serializers.CharField(max_length=12)
    reason = serializers.CharField(max_length=300, allow_blank=True)


class UndonePaidSerializer(serializers.Serializer):
    amount = serializers.IntegerField()


class MoneyBucketSerializer(serializers.Serializer):
    expected = serializers.IntegerField()
    cash = serializers.IntegerField()
    online = serializers.IntegerField()
    other = serializers.IntegerField(help_text="Marked paid without saying how.")
    due = serializers.IntegerField()
    payers = serializers.IntegerField()
    unpaid = serializers.IntegerField()


class MoneyGameSerializer(MoneyBucketSerializer):
    module_id = serializers.UUIDField()
    module_name = serializers.CharField()
    module_name_hi = serializers.CharField()
    fee = serializers.IntegerField()


class MoneyDaySerializer(serializers.Serializer):
    date = serializers.DateField()
    staff_name = serializers.CharField()
    amount = serializers.IntegerField()
    games = serializers.IntegerField()


class MoneyTotalsSerializer(serializers.Serializer):
    total = MoneyBucketSerializer()
    games = MoneyGameSerializer(many=True)
    days = MoneyDaySerializer(many=True)


class CashSheetRowSerializer(serializers.Serializer):
    number = serializers.CharField(allow_blank=True)
    name = serializers.CharField(allow_blank=True)
    name_hi = serializers.CharField(allow_blank=True)
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)
    team_name = serializers.CharField(allow_blank=True)
    games = InvoiceGroupSerializer(many=True)
    amount = serializers.IntegerField()


class CashSheetSerializer(serializers.Serializer):
    rows = CashSheetRowSerializer(many=True)
    total = serializers.IntegerField()


class ReadinessItemSerializer(serializers.Serializer):
    code = serializers.CharField()
    level = serializers.ChoiceField(choices=[("BLOCK", "Blocks opening"), ("WARN", "Warning")])
    target = serializers.ChoiceField(
        choices=[
            ("games", "Games"),
            ("settings", "Settings"),
            ("contacts", "Contacts"),
            ("people", "People"),
        ]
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


class InvoicePhotoSentSerializer(serializers.Serializer):
    reference_code = serializers.CharField()


class PersonGameSerializer(serializers.Serializer):
    name = serializers.CharField()
    name_hi = serializers.CharField()
    group = serializers.CharField()
    group_hi = serializers.CharField()


class EventPersonSerializer(serializers.Serializer):
    """Staff only: it holds the phone and father's name."""

    member_id = serializers.UUIDField()
    invoice_number = serializers.CharField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    father_or_spouse_name = serializers.CharField()
    village_unit = serializers.CharField()
    village_unit_hi = serializers.CharField()
    phone = serializers.CharField()
    has_account = serializers.BooleanField()
    games = PersonGameSerializer(many=True)
    cultural = PersonGameSerializer(many=True)
    fun = PersonGameSerializer(many=True)
    over_limit = serializers.BooleanField()
    total = serializers.IntegerField()
    paid_amount = serializers.IntegerField()
    balance_due = serializers.IntegerField()


class MaybeSamePairSerializer(serializers.Serializer):
    one = EventPersonSerializer()
    two = EventPersonSerializer()
    why = serializers.ChoiceField(
        choices=[
            ("phone", "Same phone"),
            ("father", "Same father or husband"),
            ("village", "Same village"),
            ("name", "Same name only"),
        ]
    )
    together_over_limit = serializers.BooleanField()


class TypedOnlySerializer(serializers.Serializer):
    name = serializers.CharField()
    team_name = serializers.CharField()
    game = serializers.CharField()
    game_hi = serializers.CharField()


class PeopleCountsSerializer(serializers.Serializer):
    people = serializers.IntegerField()
    over_limit = serializers.IntegerField()
    maybe_same = serializers.IntegerField()
    fee_due = serializers.IntegerField()


class EventPeopleSerializer(serializers.Serializer):
    people = EventPersonSerializer(many=True)
    pairs = MaybeSamePairSerializer(many=True)
    typed_only = TypedOnlySerializer(many=True)
    counts = PeopleCountsSerializer()


class PairDecisionSerializer(serializers.Serializer):
    a = serializers.UUIDField()
    b = serializers.UUIDField()
    decision = serializers.ChoiceField(
        choices=[("SAME", "Same person"), ("DIFFERENT", "Two people")]
    )


class CardsMadeSerializer(serializers.Serializer):
    made = serializers.IntegerField()


class PastImportSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    file_name = serializers.CharField()
    made_at = serializers.DateTimeField()
    made_by = serializers.CharField()
    entries = serializers.IntegerField()
    people = serializers.IntegerField()
    undone_at = serializers.DateTimeField(allow_null=True)


class ImportEntryKeptSerializer(serializers.Serializer):
    name = serializers.CharField()
    game = serializers.CharField()
    game_hi = serializers.CharField()
    group = serializers.CharField()
    group_hi = serializers.CharField()
    reason = serializers.ChoiceField(
        choices=[
            ("paid", "Paid, or a payment photo is waiting"),
            ("drawn", "In a draw or a match"),
            ("placed", "In a running order or a result"),
            ("changed", "Changed after the import"),
        ]
    )


class ImportUndoneSerializer(serializers.Serializer):
    removed = serializers.IntegerField()
    people_removed = serializers.IntegerField()
    restored = serializers.IntegerField()
    kept = ImportEntryKeptSerializer(many=True)
