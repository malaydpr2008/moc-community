"""ADR 0016: the owner's page about the event admins, and their help desk on match day."""

from __future__ import annotations

from rest_framework import serializers

from accounts.models import RoleAssignment, validate_e164_phone

Area = RoleAssignment.Area


class EventAdminSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    member_id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    village_unit = serializers.CharField()
    village_unit_hi = serializers.CharField()
    area = serializers.ChoiceField(choices=Area.choices)
    can_call = serializers.BooleanField()


class DidSerializer(serializers.Serializer):
    """One line of "what they did": who, when and what, as a code the page puts into words."""

    id = serializers.IntegerField()
    at = serializers.DateTimeField()
    who = serializers.CharField()
    action = serializers.CharField()
    about = serializers.CharField(allow_blank=True)
    detail = serializers.DictField()
    undo_control = serializers.UUIDField(allow_null=True, help_text="Quick control: undo this.")
    undo_task = serializers.UUIDField(allow_null=True, help_text="A task that can be taken back.")


class EventAdminTeamSerializer(serializers.Serializer):
    title = serializers.CharField()
    title_hi = serializers.CharField()
    stopped = serializers.BooleanField()
    prepare_from = serializers.DateTimeField(allow_null=True)
    live_from = serializers.DateTimeField(allow_null=True)
    ends_at = serializers.DateTimeField(allow_null=True)
    people = EventAdminSerializer(many=True)
    did = DidSerializer(many=True)


class ChooseEventAdminSerializer(serializers.Serializer):
    member_id = serializers.UUIDField()
    area = serializers.ChoiceField(choices=Area.choices)


class StopEventAdminsSerializer(serializers.Serializer):
    stopped = serializers.BooleanField()


class FoundPersonSerializer(serializers.Serializer):
    """No phone number, email, age or address."""

    id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    village_unit = serializers.CharField()
    village_unit_hi = serializers.CharField()


class MatchPlayerSerializer(FoundPersonSerializer):
    side = serializers.ChoiceField(choices=[("A", "Side A"), ("B", "Side B")])
    can_call = serializers.BooleanField()


class CallPlayerSerializer(serializers.Serializer):
    match_id = serializers.UUIDField()
    member_id = serializers.UUIDField()


class PlayerPhoneSerializer(serializers.Serializer):
    phone = serializers.CharField()


class LateGroupSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    module_name = serializers.CharField()
    module_name_hi = serializers.CharField()
    name = serializers.CharField(allow_blank=True)
    name_hi = serializers.CharField(allow_blank=True)
    problem = serializers.ChoiceField(
        choices=[
            ("", ""),
            ("draw_made", "Draw made"),
            ("full", "Full"),
            ("over", "Over"),
            ("lists_locked", "Lists locked"),
        ],
        allow_blank=True,
    )
    free = serializers.IntegerField(allow_null=True, help_text="Null: no limit.")


class LatePlayerSerializer(serializers.Serializer):
    category_id = serializers.UUIDField()
    member_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    name = serializers.CharField(required=False, max_length=150, default="", allow_blank=True)
    village_unit = serializers.CharField(
        required=False, max_length=120, default="", allow_blank=True
    )
    phone = serializers.CharField(
        required=False, allow_blank=True, default="", validators=[validate_e164_phone]
    )


class LatePlayerResultSerializer(serializers.Serializer):
    registration_id = serializers.UUIDField()
    name = serializers.CharField()
