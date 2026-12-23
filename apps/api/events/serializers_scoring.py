"""Spec 055: scoring one match, for the admins and for the volunteer."""

from __future__ import annotations

from rest_framework import serializers


class ScorerSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField(allow_blank=True)


class ScorerChoiceSerializer(ScorerSerializer):
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)
    asked = serializers.BooleanField(help_text="Wants to score this match.")
    scores_then = serializers.BooleanField(help_text="Scores another match at that time.")
    plays_then = serializers.BooleanField(help_text="Plays at that time.")
    has = serializers.IntegerField(help_text="How many open matches this person has.")
    under_18 = serializers.BooleanField()


class MatchScorersSerializer(serializers.Serializer):
    holder = ScorerSerializer(allow_null=True)
    given_by = ScorerSerializer(allow_null=True)
    given_at = serializers.DateTimeField(allow_null=True)
    people = ScorerChoiceSerializer(many=True)


class GiveMatchSerializer(serializers.Serializer):
    member_id = serializers.UUIDField(
        required=False, allow_null=True, help_text="Empty: I score it myself."
    )
    instead_of = serializers.UUIDField(
        required=False, allow_null=True, help_text="Who has it now, as this phone shows it."
    )
    sure = serializers.BooleanField(default=False)
    also_next = serializers.BooleanField(
        default=False, help_text="The next free matches at this place too, five at most."
    )


class MatchGivenSerializer(serializers.Serializer):
    item_ids = serializers.ListField(child=serializers.UUIDField())


class TakeMatchBackSerializer(serializers.Serializer):
    member_id = serializers.UUIDField(help_text="Who has it now, as this phone shows it.")


class AskForMatchSerializer(serializers.Serializer):
    wants = serializers.BooleanField(default=True)


class MatchByCodeSerializer(serializers.Serializer):
    """Only what the public schedule shows too."""

    event = serializers.CharField(help_text="Slug of the event.")
    practice = serializers.BooleanField()
    is_match = serializers.BooleanField(help_text="False: a race.")
    game = serializers.CharField(allow_blank=True)
    game_hi = serializers.CharField(allow_blank=True)
    place = serializers.CharField(allow_blank=True)
    place_hi = serializers.CharField(allow_blank=True)
    side_a = serializers.CharField(allow_blank=True)
    side_b = serializers.CharField(allow_blank=True)
    planned_at = serializers.DateTimeField(allow_null=True)
    live = serializers.BooleanField()
    state = serializers.ChoiceField(
        choices=[(s, s) for s in ("FREE", "ASKED", "YOURS", "TAKEN", "OVER")]
    )


class MatchToScoreSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    game = serializers.CharField(allow_blank=True)
    game_hi = serializers.CharField(allow_blank=True)
    place = serializers.CharField(allow_blank=True)
    place_hi = serializers.CharField(allow_blank=True)
    side_a = serializers.CharField(allow_blank=True)
    side_b = serializers.CharField(allow_blank=True)
    planned_at = serializers.DateTimeField(allow_null=True)
    live = serializers.BooleanField()
    asked_by_me = serializers.BooleanField()
    asked_by_others = serializers.BooleanField()


class MyScoringSerializer(serializers.Serializer):
    approved = serializers.BooleanField(help_text="Volunteered for scoring, and not told no.")
    mine = MatchToScoreSerializer(many=True)
    free = MatchToScoreSerializer(many=True)
    somebody_else = serializers.BooleanField(help_text="A match I asked for went to somebody else.")
