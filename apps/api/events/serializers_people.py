"""Specs 032 to 037: people and their entries, the ready check and teams."""

from __future__ import annotations

from rest_framework import serializers


class NamedSerializer(serializers.Serializer):
    name = serializers.CharField()
    name_hi = serializers.CharField()


class FamilyGameSerializer(NamedSerializer):
    waiting = serializers.BooleanField(help_text="Sent, and not yet approved by staff.")


class FamilyEventSerializer(serializers.Serializer):
    slug = serializers.CharField()
    title = serializers.CharField()
    title_hi = serializers.CharField()
    start_date = serializers.DateField(allow_null=True)
    on_list = serializers.BooleanField(help_text="Has a page on the public list of the event.")
    games = FamilyGameSerializer(many=True)


class FamilyPersonSerializer(serializers.Serializer):
    member_id = serializers.UUIDField()
    person_number = serializers.CharField(allow_blank=True)
    name = serializers.CharField()
    name_hi = serializers.CharField()
    link_id = serializers.UUIDField(
        allow_null=True, help_text="Set for a linked child; empty for the person themselves."
    )
    events = FamilyEventSerializer(many=True)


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
    games = NamedSerializer(many=True)
    maybe_me = serializers.BooleanField(help_text="The name is like the person's own.")


class MyFamilySerializer(serializers.Serializer):
    people = FamilyPersonSerializer(many=True)
    cards = FittingCardSerializer(many=True)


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
    group_id = serializers.UUIDField()
    looking_entry = serializers.UUIDField(
        allow_null=True, help_text="The entry here that still needs a partner, in a doubles group."
    )
    wished_partner = serializers.CharField(
        allow_blank=True, help_text="The name that somebody wrote as the partner. For staff only."
    )


class EventPersonSerializer(serializers.Serializer):
    """Staff only: it holds the phone and the father's name."""

    member_id = serializers.UUIDField()
    person_number = serializers.CharField()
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
    several = serializers.IntegerField()
    no_birth_date = serializers.IntegerField()
    no_phone = serializers.IntegerField()


class SharedPlayersSerializer(serializers.Serializer):
    one = NamedSerializer()
    two = NamedSerializer()
    member_ids = serializers.ListField(child=serializers.UUIDField())


class EventPeopleSerializer(serializers.Serializer):
    people = EventPersonSerializer(many=True)
    sharing = SharedPlayersSerializer(many=True)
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


class PastImportGameSerializer(serializers.Serializer):
    name = serializers.CharField()
    name_hi = serializers.CharField()


class PastImportNumbersSerializer(serializers.Serializer):
    entries = serializers.IntegerField()
    team_players = serializers.IntegerField()
    people = serializers.IntegerField()
    games = serializers.IntegerField()
    groups = serializers.IntegerField()
    pages = serializers.IntegerField(help_text="Pages of teams.")
    squads = serializers.IntegerField(help_text="Places in the squads of these pages.")
    changed = serializers.IntegerField(
        help_text="Games, groups, teams, entries and people it changed or took out."
    )


class PastImportSerializer(PastImportNumbersSerializer):
    """What a file did, and how much of that there is now: names also go in other ways."""

    id = serializers.UUIDField()
    file_name = serializers.CharField()
    about = PastImportGameSerializer(many=True, help_text="The games of the file.")
    made_at = serializers.DateTimeField()
    made_by = serializers.CharField()
    still = PastImportNumbersSerializer(help_text="Nothing: there is nothing to take back.")
    undone_at = serializers.DateTimeField(allow_null=True)
    waits_for = serializers.UUIDField(
        allow_null=True, help_text="A later upload that builds on this one has to go back first."
    )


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
            ("later", "A later import changed it, and that one was not taken back"),
            ("used", "Something else belongs to it by now"),
            ("elsewhere", "This person has something else on the site by now"),
            ("note", "The note from before is not kept anywhere, so the note of the file stays"),
            ("details", "An age or a phone number that the file replaced is not kept anywhere"),
        ]
    )


class ImportUndoneSerializer(serializers.Serializer):
    removed = serializers.IntegerField()
    people_removed = serializers.IntegerField()
    restored = serializers.IntegerField()
    games = serializers.IntegerField()
    groups = serializers.IntegerField()
    put_back = serializers.IntegerField(help_text="Changed details that are as before again.")
    kept = ImportEntryKeptSerializer(many=True)
