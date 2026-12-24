"""Spec 056: the bell of a member, and the rights a site admin gives."""

from __future__ import annotations

from rest_framework import serializers

from accounts.models import RoleAssignment
from events.models import VolunteerRequest
from events.serializers_admins import FoundPersonSerializer
from events.serializers_volunteers import GameChoiceSerializer
from events.services.access import RIGHTS
from events.services.my_alerts import KINDS


class MyAlertSerializer(serializers.Serializer):
    id = serializers.CharField(help_text="New when there is something new to say.")
    kind = serializers.ChoiceField(choices=KINDS)
    url = serializers.CharField(help_text="Where one tap leads, without the language.")
    count = serializers.IntegerField()
    at = serializers.DateTimeField(allow_null=True)
    words = serializers.ListField(
        child=serializers.CharField(), help_text="Tasks or controls, for the web to translate."
    )
    text = serializers.CharField(allow_blank=True)
    text_hi = serializers.CharField(allow_blank=True)
    game = serializers.CharField(allow_blank=True)
    game_hi = serializers.CharField(allow_blank=True)
    place = serializers.CharField(allow_blank=True)
    place_hi = serializers.CharField(allow_blank=True)
    side_a = serializers.CharField(allow_blank=True)
    side_b = serializers.CharField(allow_blank=True)
    practice = serializers.BooleanField()
    mine = serializers.BooleanField(help_text="An announced match in which this person plays.")
    event = serializers.CharField(help_text="The slug of its event.")
    item_id = serializers.UUIDField(allow_null=True, help_text="The match or race, if it is one.")


class MyAlertsSerializer(serializers.Serializer):
    items = MyAlertSerializer(many=True)
    again_in = serializers.IntegerField(help_text="Ask again after so many seconds.")


class PersonRightSerializer(serializers.Serializer):
    right = serializers.ChoiceField(choices=RIGHTS)
    lasting = serializers.BooleanField(help_text="Also for later events.")
    area = serializers.CharField(allow_blank=True)
    games = serializers.ListField(
        child=serializers.UUIDField(), help_text="Judges: only these games; empty is all of them."
    )
    begins_at = serializers.DateTimeField(
        allow_null=True, help_text="Set while the right has not begun yet."
    )


class PersonAccessSerializer(FoundPersonSerializer):
    under_18 = serializers.BooleanField()
    is_me = serializers.BooleanField()
    rights = PersonRightSerializer(many=True)
    others = serializers.ListField(
        child=serializers.ChoiceField(choices=RoleAssignment.Role.choices)
    )
    wants = serializers.ListField(
        child=serializers.ChoiceField(choices=VolunteerRequest.Task.choices)
    )
    in_team = serializers.BooleanField(help_text="An approved volunteer of this event.")
    request_id = serializers.UUIDField(allow_null=True)


class AccessListSerializer(serializers.Serializer):
    may_give = serializers.ListField(child=serializers.ChoiceField(choices=RIGHTS))
    games = GameChoiceSerializer(many=True, help_text="Those that judges give marks in.")
    waiting = PersonAccessSerializer(many=True)
    people = PersonAccessSerializer(many=True)


class SwitchRightSerializer(serializers.Serializer):
    right = serializers.ChoiceField(choices=RIGHTS)
    on = serializers.BooleanField()
    area = serializers.ChoiceField(
        choices=RoleAssignment.Area.choices, required=False, allow_blank=True, default=""
    )
    games = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list, max_length=50
    )
