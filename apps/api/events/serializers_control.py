"""Spec 046: what the Control page shows."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from accounts.models import RoleAssignment
from events.models import ActivityModule, ControlAction, Match, MatchStep
from events.serializers import LevelSidesSerializer
from events.services.needs import AREAS

ITEM_KINDS = [
    ("MATCH", "Match"),
    ("RACE", "Race or fun game"),
    ("PROGRAMME", "Stage programme"),
    ("GAME", "The game as a whole"),
]


class ControlEntrySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()


class ControlAlsoPlayingSerializer(serializers.Serializer):
    name = serializers.CharField(allow_blank=True)
    name_hi = serializers.CharField(allow_blank=True)
    place = serializers.CharField(allow_blank=True)
    place_hi = serializers.CharField(allow_blank=True)


class ControlCountSerializer(serializers.Serializer):
    count = serializers.IntegerField(help_text="What needs this person now.")


class ControlScorerSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField(allow_blank=True)


class ControlStepSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=MatchStep.Kind.choices)
    who = ControlScorerSerializer(allow_null=True)
    note = serializers.CharField(allow_blank=True)
    made_at = serializers.DateTimeField()
    came_at = serializers.DateTimeField(help_text="Later than `made_at` without internet.")


class ControlLastStepSerializer(ControlStepSerializer):
    scorers = ControlScorerSerializer(many=True, help_text="Who counted, for a finished match.")


class ControlItemSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=ITEM_KINDS)
    id = serializers.UUIDField()
    category_id = serializers.UUIDField(allow_null=True)
    group_name = serializers.CharField(allow_blank=True)
    group_name_hi = serializers.CharField(allow_blank=True)
    round_label = serializers.CharField(allow_blank=True)
    round_label_hi = serializers.CharField(allow_blank=True)
    side_a = serializers.CharField(
        allow_blank=True, help_text="Of a stage programme: who is on stage now."
    )
    side_b = serializers.CharField(allow_blank=True)
    status = serializers.ChoiceField(
        choices=[("READY", "Ready"), ("LIVE", "Live"), ("ASIDE", "Put aside"), ("DONE", "Done")]
    )
    state = serializers.ChoiceField(
        choices=[(s, s) for s in ("UPCOMING", "LIVE", "SCORING", "RESULTS", "FINISHED")],
        help_text="Only for matches. Scoring and results follow from the points.",
    )
    version = serializers.IntegerField()
    planned_at = serializers.DateTimeField(allow_null=True)
    started_at = serializers.DateTimeField(allow_null=True)
    ready_at = serializers.DateTimeField(
        allow_null=True, help_text='"Starts soon" was tapped: the match looks for its scorer.'
    )
    soon_at = serializers.DateTimeField(allow_null=True, help_text="About when it was announced.")
    also_playing = ControlAlsoPlayingSerializer(
        many=True, help_text="Who of this match is live at another place right now."
    )
    needs_winner = serializers.BooleanField()
    sides_known = serializers.BooleanField()
    live_points = serializers.BooleanField(help_text="Points or innings are being scored.")
    entries = ControlEntrySerializer(many=True, help_text="Only for a race: who takes part.")
    scorer = ControlScorerSerializer(allow_null=True, help_text="Only shown to the admins.")
    asked = serializers.IntegerField(help_text="Volunteers who want to score it; for the admins.")
    may_count = serializers.BooleanField(help_text="This person may count its points live.")
    may_finish = serializers.BooleanField(help_text="This person may enter its result.")
    last = ControlLastStepSerializer(
        allow_null=True, help_text="Who moved the match last; only for the admins."
    )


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


class ControlResultSerializer(serializers.Serializer):
    id = serializers.UUIDField(allow_null=True, help_text="Empty: the result that counts now.")
    winner = serializers.ChoiceField(
        choices=[("A", "A"), ("B", "B")], allow_blank=True, help_text="Empty: level."
    )
    winner_name = serializers.CharField(allow_blank=True)
    missing = serializers.BooleanField(help_text="It was finished without a result.")
    walkover = serializers.BooleanField()
    score = serializers.CharField(allow_blank=True)
    who = serializers.CharField(allow_blank=True)
    who_hi = serializers.CharField(allow_blank=True)
    at = serializers.DateTimeField()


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
    results = ControlResultSerializer(
        many=True, help_text="Two different results of one match, the one that counts first."
    )
    level = LevelSidesSerializer(
        many=True, help_text="The groups are done, but some are level on everything."
    )


class ChangeResultSerializer(serializers.Serializer):
    winner = serializers.ChoiceField(choices=[("A", "A"), ("B", "B")], allow_blank=True)
    score = serializers.DictField(required=False, allow_null=True)
    words = serializers.CharField(
        required=False, allow_blank=True, max_length=120, help_text="The result in words, public."
    )
    note = serializers.CharField(
        required=False, allow_blank=True, max_length=120, help_text="Why. Only admins read it."
    )
    later = serializers.ChoiceField(
        choices=[("NAME", "Only the name was wrong"), ("AGAIN", "Play again")],
        required=False,
        allow_blank=True,
        help_text="What really happened in later matches that have begun.",
    )
    save = serializers.BooleanField(
        default=False, help_text="Without it, only what would change is said."
    )
    seen = serializers.CharField(required=False, allow_blank=True, max_length=64)
    id = serializers.UUIDField(
        required=False, help_text="Made on the phone. Sent twice, saved once."
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs["save"] and not (attrs.get("id") and attrs.get("seen")):
            raise serializers.ValidationError("Saving needs `id` and `seen`.")
        return attrs


class ChangedMatchSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    round_label = serializers.CharField(allow_blank=True)
    round_label_hi = serializers.CharField(allow_blank=True)
    side_a = serializers.CharField(allow_blank=True)
    side_b = serializers.CharField(allow_blank=True)
    status = serializers.ChoiceField(choices=Match.Status.choices)
    winner = serializers.CharField(allow_blank=True)
    score = serializers.CharField(allow_blank=True)


class LaterMatchSerializer(ChangedMatchSerializer):
    after = ChangedMatchSerializer()
    again = serializers.BooleanField(help_text="Its result is taken back.")


class ChangedResultSerializer(serializers.Serializer):
    saved = serializers.BooleanField()
    seen = serializers.CharField(allow_blank=True, help_text="Send it back when saving.")
    asks = serializers.BooleanField(help_text="A later match has begun: `later` is needed.")
    may_rename = serializers.BooleanField(
        help_text="No later scorecard names the players of the wrong side."
    )
    later = LaterMatchSerializer(many=True)


class NotLiveSerializer(serializers.Serializer):
    version = serializers.IntegerField(
        help_text="Of the match as this phone shows it. Refused if points came in since."
    )


class ControlDoneSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    kind = serializers.ChoiceField(choices=ControlAction.Kind.choices)
    label = serializers.CharField(allow_blank=True)
    data = serializers.DictField()
    who = serializers.CharField(allow_blank=True)
    at = serializers.DateTimeField()
    undone = serializers.BooleanField()


class ControlRightsSerializer(serializers.Serializer):
    owner = serializers.BooleanField(help_text="A site admin: gives every role.")
    manages = serializers.BooleanField(help_text="An Organizer or Admin of this event.")
    phase = serializers.ChoiceField(
        choices=[("PREPARE", "Prepare"), ("LIVE", "Event days"), ("CORRECT", "Correct")],
        allow_blank=True,
        help_text="Only for event admins.",
    )
    area = serializers.ChoiceField(choices=RoleAssignment.Area.choices, allow_blank=True)
    start = serializers.BooleanField(help_text="May start and finish now.")
    people = serializers.BooleanField(help_text="Volunteers and their tasks.")
    news = serializers.BooleanField()
    call = serializers.BooleanField(help_text="May call players and add late ones now.")


class ControlScoringSerializer(serializers.Serializer):
    waiting = serializers.IntegerField(help_text="People who wait for an answer about scoring.")
    no_match = serializers.IntegerField(help_text="Those of them who chose no match yet.")


class ControlSetRulesSerializer(serializers.Serializer):
    best_of = serializers.IntegerField()
    points = serializers.IntegerField()
    last_points = serializers.IntegerField()
    win_by_two = serializers.BooleanField()
    cap = serializers.IntegerField(help_text="The highest score of a set. 0: it goes on.")
    open_end = serializers.BooleanField(help_text="The last points may go beyond the target.")


class ControlGameSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField(allow_blank=True)
    name_hi = serializers.CharField(allow_blank=True)
    style = serializers.ChoiceField(choices=ActivityModule.TemplateType.choices)
    rules = ControlSetRulesSerializer(allow_null=True)
    unit = serializers.CharField(allow_blank=True)
    may_draw = serializers.BooleanField()
    higher_wins = serializers.BooleanField()
    overs = serializers.IntegerField()
    players = serializers.IntegerField()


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
    scoring = ControlScoringSerializer(help_text="For the admins; else zero.")
    games = ControlGameSerializer(many=True, help_text="How the matches shown here are scored.")
    places = ControlPlaceSerializer(many=True)
    needs = ControlNeedSerializer(many=True)
    live = serializers.IntegerField()
    done = serializers.IntegerField()
    missing = serializers.IntegerField(help_text="Finished without a result; for the admins.")
    actions = ControlDoneSerializer(many=True)


class ControlMatchSerializer(ControlItemSerializer):
    module_id = serializers.UUIDField()
    place_key = serializers.CharField()
    place = serializers.CharField(allow_blank=True)
    place_hi = serializers.CharField(allow_blank=True)
    missing = serializers.BooleanField(help_text="Finished, and the result comes later.")
    winner = serializers.ChoiceField(choices=[("A", "A"), ("B", "B")], allow_blank=True)
    level = serializers.BooleanField()
    walkover = serializers.BooleanField()
    score = serializers.CharField(allow_blank=True)
    reason = serializers.CharField(allow_blank=True)
    counted = serializers.BooleanField(help_text="Points or balls were counted one by one.")
    ended_at = serializers.DateTimeField(allow_null=True)
    blocked_by = serializers.CharField(
        allow_blank=True, help_text="The next match has begun, so this one stays finished."
    )
    posted = serializers.BooleanField(help_text="The winners of its group are posted.")
    steps = ControlStepSerializer(many=True)


class ControlMatchesSerializer(serializers.Serializer):
    server_now = serializers.DateTimeField()
    games = ControlGameSerializer(many=True)
    matches = ControlMatchSerializer(many=True)
