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
    accounts = serializers.IntegerField()
    seen = serializers.CharField()


class DeleteEventSerializer(serializers.Serializer):
    confirm = serializers.CharField(max_length=200)
    seen = serializers.CharField(max_length=32)


class FreshStartQuerySerializer(serializers.Serializer):
    keep = serializers.SlugField(max_length=160)
    games = serializers.BooleanField(default=False)
    accounts = serializers.BooleanField(default=False)


class FreshStartSerializer(FreshStartQuerySerializer, DeleteEventSerializer):
    pass
