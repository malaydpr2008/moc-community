"""Spec 046: what the Control page shows."""

from __future__ import annotations

from rest_framework import serializers

from accounts.models import RoleAssignment
from events.models import ActivityModule, ControlAction
from events.services.needs import AREAS

ITEM_KINDS = [
    ("MATCH", "Match"),
    ("PERFORMANCE", "Performance"),
    ("RACE", "Race or fun game"),
    ("GAME", "The game as a whole"),
]


class ControlEntrySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()


class ControlItemSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=ITEM_KINDS)
    id = serializers.UUIDField()
    category_id = serializers.UUIDField(allow_null=True)
    group_name = serializers.CharField(allow_blank=True)
    group_name_hi = serializers.CharField(allow_blank=True)
    round_label = serializers.CharField(allow_blank=True)
    round_label_hi = serializers.CharField(allow_blank=True)
    side_a = serializers.CharField(allow_blank=True)
    side_b = serializers.CharField(allow_blank=True)
    status = serializers.ChoiceField(
        choices=[("READY", "Ready"), ("LIVE", "Live"), ("ASIDE", "Put aside")]
    )
    version = serializers.IntegerField()
    planned_at = serializers.DateTimeField(allow_null=True)
    started_at = serializers.DateTimeField(allow_null=True)
    usual_minutes = serializers.IntegerField()
    needs_winner = serializers.BooleanField()
    sides_known = serializers.BooleanField()
    is_final = serializers.BooleanField()
    live_points = serializers.BooleanField(help_text="Points or innings are being scored.")
    entries = ControlEntrySerializer(many=True, help_text="Only for a race: who takes part.")


class ControlPlaceSerializer(serializers.Serializer):
    key = serializers.CharField()
    kind = serializers.ChoiceField(
        choices=[
            ("MATCHES", "Matches"),
            ("STAGE", "Stage"),
            ("RACE", "Race"),
            ("GAME", "Game"),
        ]
    )
    module_id = serializers.UUIDField()
    module_name = serializers.CharField(allow_blank=True)
    module_name_hi = serializers.CharField(allow_blank=True)
    module_slug = serializers.CharField()
    module_live = serializers.ChoiceField(choices=ActivityModule.LiveStatus.choices)
    name = serializers.CharField(allow_blank=True)
    name_hi = serializers.CharField(allow_blank=True)
    items = ControlItemSerializer(many=True)
    left = serializers.IntegerField()
    done = serializers.IntegerField()
    winners_ready = serializers.BooleanField()
    category_id = serializers.UUIDField(allow_null=True)


class ControlNeedSerializer(serializers.Serializer):
    key = serializers.CharField()
    kind = serializers.ChoiceField(choices=[(k, k) for k in AREAS])
    area = serializers.ChoiceField(choices=RoleAssignment.Area.choices)
    since = serializers.DateTimeField()
    place = serializers.CharField(allow_blank=True)
    item_id = serializers.CharField(allow_null=True)
    module_id = serializers.UUIDField(allow_null=True)
    what = serializers.CharField(allow_blank=True)
    what_hi = serializers.CharField(allow_blank=True)
    count = serializers.IntegerField()


class ControlDoneSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    kind = serializers.ChoiceField(choices=ControlAction.Kind.choices)
    label = serializers.CharField(allow_blank=True)
    data = serializers.DictField()
    who = serializers.CharField(allow_blank=True)
    at = serializers.DateTimeField()
    undone = serializers.BooleanField()


class ControlRightsSerializer(serializers.Serializer):
    manages = serializers.BooleanField(help_text="An Organizer or Admin of this event.")
    phase = serializers.ChoiceField(
        choices=[("PREPARE", "Prepare"), ("LIVE", "Event days"), ("CORRECT", "Correct")],
        allow_blank=True,
        help_text="Only for event admins.",
    )
    area = serializers.ChoiceField(choices=RoleAssignment.Area.choices, allow_blank=True)
    start = serializers.BooleanField(help_text="May start and finish now.")
    times = serializers.BooleanField()
    people = serializers.BooleanField(help_text="Volunteers and their tasks.")
    news = serializers.BooleanField()
    call = serializers.BooleanField(help_text="May call players and add late ones now.")


class ControlBreakSerializer(serializers.Serializer):
    title = serializers.CharField()
    title_hi = serializers.CharField(allow_blank=True)
    since = serializers.DateTimeField(allow_null=True)


class ControlBoardSerializer(serializers.Serializer):
    festival_id = serializers.UUIDField()
    practice = serializers.BooleanField()
    title = serializers.CharField(allow_blank=True)
    title_hi = serializers.CharField(allow_blank=True)
    start_date = serializers.DateField(allow_null=True)
    event_phase = serializers.ChoiceField(
        choices=[(p, p) for p in ("before", "during", "after", "undated")]
    )
    server_now = serializers.DateTimeField()
    rights = ControlRightsSerializer()
    places = ControlPlaceSerializer(many=True)
    needs = ControlNeedSerializer(many=True)
    pause = ControlBreakSerializer(allow_null=True)
    live = serializers.IntegerField()
    done = serializers.IntegerField()
    actions = ControlDoneSerializer(many=True)
