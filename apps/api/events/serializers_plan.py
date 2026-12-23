"""Spec 041: the plan of the days. For organizers only."""

from __future__ import annotations

from rest_framework import serializers

from events.services.day_plan import MOST_PLACES, PLACES

KINDS = [(k, k) for k in ("MATCH", "RACE", "STAGE", "GUESS")]


def _clock() -> serializers.RegexField:
    return serializers.RegexField(r"^([01]\d|2[0-3]):[0-5]\d$")


class PlanHoursSerializer(serializers.Serializer):
    start = _clock()
    end = _clock()


class PlanGameSettingsSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    place = serializers.ChoiceField(choices=[(p, p) for p in PLACES])
    count = serializers.IntegerField(min_value=1, max_value=MOST_PLACES)
    minutes = serializers.IntegerField(min_value=1, max_value=360)
    rest = serializers.IntegerField(min_value=0, max_value=180)
    days = serializers.ListField(
        child=serializers.IntegerField(min_value=1), min_length=1, max_length=31
    )
    start = serializers.RegexField(
        r"^([01]\d|2[0-3]):[0-5]\d$",
        allow_null=True,
        help_text="Not before this time on its first day.",
    )
    same_as = serializers.UUIDField(
        allow_null=True, help_text="Uses the places of this other game."
    )


class PlanSettingsSerializer(serializers.Serializer):
    days = PlanHoursSerializer(many=True, min_length=1, max_length=31)
    lunch = PlanHoursSerializer(allow_null=True)
    games = PlanGameSettingsSerializer(many=True)

    def validate(self, data: dict) -> dict:
        if any(d > len(data["days"]) for g in data["games"] for d in g["days"]):
            raise serializers.ValidationError("A game is on a day the event does not have.")
        return data


class PlanWhatSerializer(serializers.Serializer):
    id = serializers.CharField()
    kind = serializers.ChoiceField(choices=KINDS)
    game = serializers.CharField(allow_blank=True)
    game_hi = serializers.CharField(allow_blank=True)
    group = serializers.CharField(allow_blank=True)
    group_hi = serializers.CharField(allow_blank=True)
    round = serializers.CharField(allow_blank=True)
    round_hi = serializers.CharField(allow_blank=True)
    side_a = serializers.CharField(allow_blank=True)
    side_b = serializers.CharField(allow_blank=True)
    start = serializers.DateTimeField()


class PlanItemSerializer(PlanWhatSerializer):
    end = serializers.DateTimeField()
    over = serializers.BooleanField(help_text="Ends after the hours of the day.")


class PlanPlaceSerializer(serializers.Serializer):
    key = serializers.CharField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    items = PlanItemSerializer(many=True)


class PlanDaySerializer(serializers.Serializer):
    day = serializers.IntegerField()
    places = PlanPlaceSerializer(many=True)


class PlanEndSerializer(serializers.Serializer):
    day = serializers.IntegerField()
    at = serializers.DateTimeField()


class PlanGameSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField(allow_blank=True)
    name_hi = serializers.CharField(allow_blank=True)
    items = serializers.IntegerField(help_text="Matches, races or performances.")
    guessed = serializers.IntegerField(help_text="Of these, matches that no draw has made yet.")
    on_stage = serializers.BooleanField()
    ends = PlanEndSerializer(many=True)
    over = serializers.IntegerField(help_text="Minutes after the hours of its last day.")
    late = serializers.IntegerField(help_text="How many end after the hours.")


class PlanClashSerializer(serializers.Serializer):
    name = serializers.CharField()
    name_hi = serializers.CharField(allow_blank=True)
    village_unit = serializers.CharField(allow_blank=True)
    village_unit_hi = serializers.CharField(allow_blank=True)
    gap = serializers.IntegerField(help_text="Minutes between the two; below zero they overlap.")
    first = PlanWhatSerializer()
    second = PlanWhatSerializer()


class DayPlanSerializer(serializers.Serializer):
    settings = PlanSettingsSerializer()
    first_day = serializers.DateField()
    can_save = serializers.BooleanField()
    begun = serializers.BooleanField(help_text="A match was played: too late for a new plan.")
    games = PlanGameSerializer(many=True)
    days = PlanDaySerializer(many=True)
    clashes = PlanClashSerializer(many=True)
    maybe = PlanClashSerializer(many=True)
    maybe_count = serializers.IntegerField()
    saved = serializers.BooleanField(help_text="There is a schedule already.")
    saved_clashes = PlanClashSerializer(many=True)
    saved_maybe_count = serializers.IntegerField()
