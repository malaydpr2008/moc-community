"""Serializers for deleting an event and starting fresh (ADR 0011)."""

from __future__ import annotations

from rest_framework import serializers


class PracticeEventSerializer(serializers.Serializer):
    slug = serializers.CharField(allow_null=True)
    made_on = serializers.DateField(allow_null=True)
    over = serializers.BooleanField()
    games = serializers.IntegerField()
    matches = serializers.IntegerField()


class CleanUpPreviewSerializer(serializers.Serializer):
    """What goes. ``seen`` is sent back with the confirmation."""

    events = serializers.ListField(child=serializers.CharField())
    games = serializers.IntegerField()
    entries = serializers.IntegerField()
    matches = serializers.IntegerField()
    requests = serializers.IntegerField()
    teams = serializers.ListField(child=serializers.CharField())
    people = serializers.IntegerField()
    seen = serializers.CharField()


class DeleteEventSerializer(serializers.Serializer):
    confirm = serializers.CharField(max_length=200)
    seen = serializers.CharField(max_length=32)


class EmptyListsQuerySerializer(serializers.Serializer):
    """One group, one game or, with neither of them, the whole event."""

    game = serializers.UUIDField(required=False, allow_null=True, default=None)
    group = serializers.UUIDField(required=False, allow_null=True, default=None)


class EmptyListsSerializer(EmptyListsQuerySerializer):
    people = serializers.BooleanField(
        default=True, help_text="Also the cards and team pages that are then in no list."
    )
    confirm = serializers.CharField(
        max_length=200,
        default="",
        allow_blank=True,
        help_text="The name of the event, when the preview asks for it.",
    )
    seen = serializers.CharField(max_length=32)


class EmptyListsPreviewSerializer(serializers.Serializer):
    """What goes with the names. ``seen`` is sent back with the confirmation."""

    entries = serializers.IntegerField()
    withdrawn = serializers.IntegerField(help_text="Entries that were taken off before.")
    by_themselves = serializers.IntegerField(
        help_text="Of the entries: sent by people themselves, so they are in no file."
    )
    draws = serializers.IntegerField(help_text="Groups with a locked draw.")
    matches = serializers.IntegerField()
    played = serializers.IntegerField(help_text="Of the matches: begun or over.")
    stage = serializers.IntegerField(help_text="Places in the running order of a stage.")
    on_stage = serializers.IntegerField(help_text="Of these: called, over or with marks.")
    results = serializers.IntegerField(help_text="Groups with winners.")
    photos = serializers.IntegerField()
    lines = serializers.IntegerField(help_text="Lines of the programme for a match or a name.")
    people = serializers.IntegerField(help_text="Cards that are then in no list.")
    people_stay = serializers.IntegerField(help_text="People of these lists whose card stays.")
    teams = serializers.ListField(child=serializers.CharField())
    teams_stay = serializers.IntegerField()
    type_name = serializers.BooleanField(help_text="The name of the event has to be typed.")
    locked = serializers.BooleanField(help_text="The final lists are locked: nothing goes.")
    seen = serializers.CharField(allow_blank=True)


class FreshStartQuerySerializer(serializers.Serializer):
    keep = serializers.SlugField(max_length=160)
    games = serializers.BooleanField(default=False)


class FreshStartSerializer(FreshStartQuerySerializer, DeleteEventSerializer):
    pass
