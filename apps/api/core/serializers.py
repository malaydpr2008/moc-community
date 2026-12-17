"""Serializers for core system endpoints."""

from rest_framework import serializers


class HealthChecksSerializer(serializers.Serializer):
    database = serializers.ChoiceField(choices=["ok", "error"])
    cache = serializers.ChoiceField(choices=["ok", "error"])


class HealthStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["healthy", "unhealthy"])
    service = serializers.CharField()
    version = serializers.CharField()
    timestamp = serializers.DateTimeField()
    checks = HealthChecksSerializer()
