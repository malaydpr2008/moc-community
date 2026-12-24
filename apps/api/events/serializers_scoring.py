"""Spec 055: scoring one match, for the admins and for the volunteer."""

from __future__ import annotations

from rest_framework import serializers

from events.services.scoring_jobs import SCORED


class ScorerSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField(allow_blank=True)


class WhichMatchSerializer(serializers.Serializer):
    """Enough to say which match or race it is."""

    id = serializers.UUIDField()
    game = serializers.CharField(allow_blank=True)
    game_hi = serializers.CharField(allow_blank=True)
    group = serializers.CharField(allow_blank=True)
    group_hi = serializers.CharField(allow_blank=True)
    side_a = serializers.CharField(allow_blank=True)
    side_b = serializers.CharField(allow_blank=True)
    planned_at = serializers.DateTimeField(allow_null=True)


class ScorerChoiceSerializer(ScorerSerializer):
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)
    asked = serializers.BooleanField(help_text="Wants to score this match.")
    plays_then = serializers.BooleanField(help_text="Plays at that time.")
    scores = serializers.BooleanField(
        help_text="Scores another match, so this one cannot be given to them yet."
    )
    scores_what = WhichMatchSerializer(allow_null=True)
    wants_other = WhichMatchSerializer(allow_null=True, help_text="Asked for this match instead.")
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
    asked_for = serializers.BooleanField(
        default=False, help_text="The page showed their request; refused when it is gone."
    )
    appoint = serializers.BooleanField(
        default=False,
        help_text="The admin chose this person by name, also without an offer to score.",
    )


class MatchGivenSerializer(serializers.Serializer):
    item_ids = serializers.ListField(
        child=serializers.UUIDField(), help_text="One match; pages opened earlier count them."
    )


class OpenScoringItemSerializer(serializers.Serializer):
    id = serializers.UUIDField(help_text="A match, or the group of a race or stage programme.")
    scorer = ScorerSerializer(allow_null=True)
    asked = serializers.IntegerField(help_text="Volunteers who want to score it.")


class OpenScoringSerializer(serializers.Serializer):
    items = OpenScoringItemSerializer(many=True)
    no_match = serializers.IntegerField(help_text="Who wants to score and chose no match yet.")


class TakeMatchBackSerializer(serializers.Serializer):
    member_id = serializers.UUIDField(help_text="Who has it now, as this phone shows it.")


class AskForMatchSerializer(serializers.Serializer):
    wants = serializers.BooleanField(default=True)


class AskByCodeSerializer(serializers.Serializer):
    instead = serializers.BooleanField(
        default=False, help_text="This match, and not the one I asked for before."
    )


class OtherMatchSerializer(serializers.Serializer):
    scores = serializers.BooleanField(help_text="True: I score it. False: I asked for it.")
    id = serializers.UUIDField()
    item = WhichMatchSerializer(allow_null=True)


class MatchByCodeSerializer(serializers.Serializer):
    """Only what the public schedule shows too."""

    event = serializers.CharField(help_text="Slug of the event.")
    practice = serializers.BooleanField()
    is_match = serializers.BooleanField(help_text="False: a race or a stage programme.")
    is_stage = serializers.BooleanField(help_text="A stage programme.")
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
    other = OtherMatchSerializer(
        allow_null=True, help_text="Why I cannot ask for this one: one match at a time."
    )


class OpenMatchSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    kind = serializers.ChoiceField(choices=[(k, k) for k in SCORED])
    game = serializers.CharField(allow_blank=True)
    game_hi = serializers.CharField(allow_blank=True)
    group = serializers.CharField(allow_blank=True)
    group_hi = serializers.CharField(allow_blank=True)
    place = serializers.CharField(allow_blank=True)
    place_hi = serializers.CharField(allow_blank=True)
    side_a = serializers.CharField(allow_blank=True)
    side_b = serializers.CharField(allow_blank=True)
    planned_at = serializers.DateTimeField(allow_null=True)
    live = serializers.BooleanField()


class MatchForPersonSerializer(OpenMatchSerializer):
    asked = serializers.BooleanField(help_text="This person asked for it.")
    plays_then = serializers.BooleanField(help_text="This person plays at that time.")


class MatchToScoreSerializer(OpenMatchSerializer):
    asked_by_me = serializers.BooleanField()
    asked_by_others = serializers.BooleanField()


class MyScoringSerializer(serializers.Serializer):
    practice = serializers.BooleanField(help_text="The hidden practice event has no schedule page.")
    approved = serializers.BooleanField(help_text="Volunteered for scoring, and not told no.")
    may_ask = serializers.BooleanField(
        help_text="False while I score a match or wait for an answer: one at a time."
    )
    mine = MatchToScoreSerializer(many=True)
    free = MatchToScoreSerializer(many=True)
    somebody_else = serializers.BooleanField(help_text="A match I asked for went to somebody else.")
