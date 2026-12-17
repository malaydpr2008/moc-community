from django.contrib import admin

from sync_engine.models import SyncConflict, SyncMutationLog


@admin.register(SyncMutationLog)
class SyncMutationLogAdmin(admin.ModelAdmin):
    list_display = (
        "mutation_id",
        "actor_member",
        "entity_type",
        "entity_id",
        "status",
        "applied_at",
    )
    list_filter = ("entity_type", "status")


@admin.register(SyncConflict)
class SyncConflictAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "entity_type",
        "entity_id",
        "incoming_actor",
        "resolution_status",
        "created_at",
    )
    list_filter = ("resolution_status", "entity_type")
