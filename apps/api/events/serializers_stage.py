"""Spec 062: a stage programme, for whoever marks who is on stage. Names only (constitution II)."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from events.services.stage import ABOUT_ONE, ACTIONS

STATES = [("WAITING", "Still to come"), ("LIVE", "On stage"), ("DONE", "Done")]


class StageEntrySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField(allow_blank=True)
    name_hi = serializers.CharField(allow_blank=True)
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)
    title = serializers.CharField(allow_blank=True, help_text="What they perform.")
    state = serializers.ChoiceField(choices=STATES)


class StageProgrammeSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    game = serializers.CharField(allow_blank=True)
    game_hi = serializers.CharField(allow_blank=True)
    name = serializers.CharField(allow_blank=True)
    name_hi = serializers.CharField(allow_blank=True)
    started_at = serializers.DateTimeField(allow_null=True)
    over_at = serializers.DateTimeField(allow_null=True)
    refused = serializers.CharField(
        allow_blank=True, help_text="Why this person can change nothing now; empty when they can."
    )
    entries = StageEntrySerializer(many=True)


class StageTapSerializer(serializers.Serializer):
    action = serializers.ChoiceField(
        choices=[(a, a) for a in ACTIONS],
        help_text="How it should be. The same tap twice changes nothing.",
    )
    entry_id = serializers.UUIDField(required=False, allow_null=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs["action"] in ABOUT_ONE and not attrs.get("entry_id"):
            raise serializers.ValidationError("This needs `entry_id`.")
        return attrs
