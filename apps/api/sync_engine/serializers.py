"""DRF serializers for Sync Push, Delta Pull, and Conflict Review endpoints."""

from rest_framework import serializers

from sync_engine.models import SyncConflict


class SyncMutationItemSerializer(serializers.Serializer):
    mutation_id = serializers.UUIDField()
    entity_type = serializers.CharField(max_length=64)
    entity_id = serializers.UUIDField()
    operation = serializers.ChoiceField(choices=["UPSERT"])
    base_version = serializers.IntegerField(min_value=0)
    payload = serializers.DictField()
    field_timestamps = serializers.DictField(child=serializers.CharField())
    seen = serializers.DictField(
        required=False,
        allow_null=True,
        help_text="The values the person saw. If somebody changed them since, nothing is saved.",
    )


class SyncPushRequestSerializer(serializers.Serializer):
    mutations = SyncMutationItemSerializer(many=True, max_length=50)


class SyncMutationResultSerializer(serializers.Serializer):
    mutation_id = serializers.UUIDField()
    status = serializers.ChoiceField(
        choices=[
            "APPLIED",
            "ALREADY_APPLIED",
            "MERGED_WITH_CONFLICT",
            "REJECTED_FORBIDDEN",
            "REJECTED_INVALID",
            "TRY_AGAIN",
        ]
    )
    entity_id = serializers.UUIDField()
    server_version = serializers.IntegerField(allow_null=True)
    conflict_id = serializers.UUIDField(allow_null=True)
    detail = serializers.CharField(allow_blank=True)
    error_code = serializers.CharField(required=False, allow_blank=True, default="")
    current = serializers.DictField(
        required=False, help_text="With `changed_meanwhile`: the values that count now."
    )


class SyncPushResponseSerializer(serializers.Serializer):
    results = SyncMutationResultSerializer(many=True)


class SyncPullResponseSerializer(serializers.Serializer):
    next_cursor = serializers.CharField()
    # True: drop the saved copies first; this answer holds everything.
    reset = serializers.BooleanField(default=False)
    open_conflicts_count = serializers.IntegerField()
    self_profile = serializers.DictField()
    directory_members = serializers.ListField(child=serializers.DictField())
    guests = serializers.ListField(child=serializers.DictField())
    festivals = serializers.ListField(child=serializers.DictField(), default=list)
    modules = serializers.ListField(child=serializers.DictField(), default=list)
    categories = serializers.ListField(child=serializers.DictField(), default=list)
    registrations = serializers.ListField(child=serializers.DictField(), default=list)
    matches = serializers.ListField(child=serializers.DictField(), default=list)
    performances = serializers.ListField(child=serializers.DictField(), default=list)
    judge_scores = serializers.ListField(child=serializers.DictField(), default=list)
    lineups = serializers.ListField(child=serializers.DictField(), default=list)
    registration_requests = serializers.ListField(child=serializers.DictField(), default=list)
    schedule_tracks = serializers.ListField(child=serializers.DictField(), default=list)
    schedule_blocks = serializers.ListField(child=serializers.DictField(), default=list)
    schedule_breaks = serializers.ListField(child=serializers.DictField(), default=list)
    schedule_track_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list
    )
    schedule_block_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list
    )
    schedule_break_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list
    )
    podium_heats = serializers.ListField(child=serializers.DictField(), default=list)
    category_podiums = serializers.ListField(child=serializers.DictField(), default=list)


class SyncConflictSerializer(serializers.ModelSerializer):
    incoming_actor_name = serializers.CharField(source="incoming_actor.full_name", read_only=True)
    reviewed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = SyncConflict
        fields = [
            "id",
            "entity_type",
            "entity_id",
            "incoming_actor_name",
            "server_snapshot",
            "incoming_payload",
            "merged_snapshot",
            "conflicting_fields",
            "resolution_status",
            "reviewed_by_name",
            "reviewed_at",
            "created_at",
        ]
        read_only_fields = fields

    def get_reviewed_by_name(self, obj: SyncConflict) -> str | None:
        return obj.reviewed_by.full_name if obj.reviewed_by else None


class ConflictResolveRequestSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["ACCEPTED", "REVERTED", "MANUALLY_EDITED"])
    manual_overrides = serializers.DictField(required=False, allow_null=True, default=None)
