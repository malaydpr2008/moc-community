"""Spec 032: invoices, the ready-to-open check and building teams."""

from __future__ import annotations

from rest_framework import serializers

from events.models import FeeWaiver

STATE_CHOICES = [
    ("WAITING", "Waiting for approval"),
    ("TO_PAY", "To pay"),
    ("FREE", "Free"),
    ("OPEN", "The event organizer writes the amount"),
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
    amount_open = serializers.BooleanField(
        help_text="Print an empty space: the event organizer writes the amount."
    )
    fee_changed = serializers.BooleanField()


class InvoicePlayerSerializer(serializers.Serializer):
    name = serializers.CharField()
    name_hi = serializers.CharField()
    person_number = serializers.CharField(allow_blank=True)
    captain = serializers.BooleanField()
    amount = serializers.IntegerField()
    state = serializers.ChoiceField(choices=STATE_CHOICES)
    amount_open = serializers.BooleanField(
        help_text="Print an empty space: the event organizer writes the amount."
    )


class InvoiceTeamSerializer(serializers.Serializer):
    name = serializers.CharField()
    name_hi = serializers.CharField()
    module_name = serializers.CharField()
    module_name_hi = serializers.CharField()
    group = InvoiceGroupSerializer()
    players = InvoicePlayerSerializer(many=True)
    total = serializers.IntegerField()
    amount_open = serializers.BooleanField(
        help_text="Print an empty space: the event organizer writes the amount."
    )
    number = serializers.CharField()
    registration_id = serializers.UUIDField(help_text="Opens the team's own invoice.")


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
    person_number = serializers.CharField(allow_blank=True, help_text="Empty for a team.")
    registration_id = serializers.UUIDField(
        allow_null=True, help_text="The entry of a team; it opens the team's invoice."
    )
    captain_name = serializers.CharField()
    lines = InvoiceLineSerializer(many=True)
    players = InvoicePlayerSerializer(many=True)
    teams = InvoiceTeamSerializer(many=True)
    total = serializers.IntegerField()
    event = InvoiceEventSerializer(required=False)


class MyInvoiceEventSerializer(serializers.Serializer):
    slug = serializers.CharField()
    title = serializers.CharField()
    title_hi = serializers.CharField()
    start_date = serializers.DateField(allow_null=True)
    number = serializers.CharField()
    state = serializers.ChoiceField(choices=STATE_CHOICES)
    total = serializers.IntegerField()
    games = InvoiceGroupSerializer(many=True)


class MyInvoicePersonSerializer(serializers.Serializer):
    member_id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    link_id = serializers.UUIDField(
        allow_null=True, help_text="Set for a linked child; empty for the person themselves."
    )
    events = MyInvoiceEventSerializer(many=True)


class FittingCardSerializer(serializers.Serializer):
    """Only shown when the phone number and the email of the account are both on the card."""

    member_id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    village_unit = serializers.CharField()
    village_unit_hi = serializers.CharField()
    event_slug = serializers.CharField()
    event_title = serializers.CharField()
    event_title_hi = serializers.CharField()
    games = InvoiceGroupSerializer(many=True)
    maybe_me = serializers.BooleanField(help_text="The name is like the person's own.")


class MyInvoicesSerializer(serializers.Serializer):
    people = MyInvoicePersonSerializer(many=True)
    cards = FittingCardSerializer(many=True)


class StaffInvoiceSerializer(InvoiceSerializer):
    member_id = serializers.UUIDField(required=False, allow_null=True)


class StaffInvoiceListSerializer(serializers.Serializer):
    event = InvoiceEventSerializer()
    results = StaffInvoiceSerializer(many=True)


class CashSheetRowSerializer(serializers.Serializer):
    number = serializers.CharField(allow_blank=True)
    person_number = serializers.CharField(allow_blank=True)
    name = serializers.CharField(allow_blank=True)
    name_hi = serializers.CharField(allow_blank=True)
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)
    team_name = serializers.CharField(allow_blank=True)
    games = InvoiceGroupSerializer(many=True)
    amount = serializers.IntegerField()
    waived = serializers.BooleanField(help_text="Shown as No fee; the reason is for staff only.")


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


class PersonGameSerializer(serializers.Serializer):
    name = serializers.CharField()
    name_hi = serializers.CharField()
    group = serializers.CharField()
    group_hi = serializers.CharField()


class FeeWaiverReasonSerializer(serializers.Serializer):
    reason = serializers.ChoiceField(choices=FeeWaiver.Reason.choices)
    note = serializers.CharField(allow_blank=True)


class EventPersonSerializer(serializers.Serializer):
    """Staff only: it holds the phone, father's name and why someone owes no fee."""

    member_id = serializers.UUIDField()
    person_number = serializers.CharField()
    invoice_number = serializers.CharField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    father_or_spouse_name = serializers.CharField()
    village_unit = serializers.CharField()
    village_unit_hi = serializers.CharField()
    phone = serializers.CharField()
    has_birth_date = serializers.BooleanField()
    has_account = serializers.BooleanField()
    games = PersonGameSerializer(many=True)
    cultural = PersonGameSerializer(many=True)
    fun = PersonGameSerializer(many=True)
    over_limit = serializers.BooleanField()
    total = serializers.IntegerField()
    waivers = FeeWaiverReasonSerializer(many=True)


class MaybeSamePairSerializer(serializers.Serializer):
    one = EventPersonSerializer()
    two = EventPersonSerializer()
    why = serializers.ChoiceField(
        choices=[
            ("phone", "Same phone"),
            ("father", "Same father or husband"),
            ("village", "Same village"),
            ("name", "Same name only"),
            ("twins", "Same birth date and phone or father, another name"),
        ]
    )
    sure = serializers.BooleanField(help_text="Birth date and enough other details agree.")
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
    with_fee = serializers.IntegerField()
    no_fee = serializers.IntegerField()
    several = serializers.IntegerField()
    no_birth_date = serializers.IntegerField()
    no_phone = serializers.IntegerField()


class SharedPlayersSerializer(serializers.Serializer):
    one = InvoiceGroupSerializer()
    two = InvoiceGroupSerializer()
    member_ids = serializers.ListField(child=serializers.UUIDField())


class EventPeopleSerializer(serializers.Serializer):
    people = EventPersonSerializer(many=True)
    sharing = SharedPlayersSerializer(many=True)
    pairs = MaybeSamePairSerializer(many=True)
    typed_only = TypedOnlySerializer(many=True)
    counts = PeopleCountsSerializer()
    can_free = serializers.BooleanField(help_text="May free someone from fees: organizers only.")


class GiveWaiverSerializer(serializers.Serializer):
    member_id = serializers.UUIDField()
    reason = serializers.ChoiceField(choices=[(r.value, r.label) for r in FeeWaiver.STAFF_REASONS])
    note = serializers.CharField(required=False, allow_blank=True, default="", max_length=120)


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
