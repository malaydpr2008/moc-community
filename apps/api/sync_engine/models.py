"""SyncMutationLog (idempotency) and SyncConflict (audit & resolution) models."""

from __future__ import annotations

import uuid

from django.db import models

from accounts.models import MemberProfile


class SyncMutationLog(models.Model):
    class Status(models.TextChoices):
        APPLIED = "APPLIED", "Applied"
        MERGED_WITH_CONFLICT = "MERGED_WITH_CONFLICT", "Merged with Conflict"

    mutation_id = models.UUIDField(primary_key=True, editable=False)
    actor_member = models.ForeignKey(
        MemberProfile,
        on_delete=models.CASCADE,
        related_name="sync_mutations",
    )
    entity_type = models.CharField(max_length=64, db_index=True)
    entity_id = models.UUIDField(db_index=True)
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.APPLIED)
    applied_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-applied_at"]

    def __str__(self) -> str:
        return f"{self.entity_type}:{self.entity_id} ({self.status})"


class SyncConflict(models.Model):
    class ResolutionStatus(models.TextChoices):
        OPEN = "OPEN", "Open"
        ACCEPTED = "ACCEPTED", "Accepted"
        REVERTED = "REVERTED", "Reverted"
        MANUALLY_EDITED = "MANUALLY_EDITED", "Manually Edited"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entity_type = models.CharField(max_length=64, db_index=True)
    entity_id = models.UUIDField(db_index=True)
    incoming_actor = models.ForeignKey(
        MemberProfile,
        on_delete=models.CASCADE,
        related_name="sync_conflicts_raised",
    )
    server_snapshot = models.JSONField(default=dict)
    incoming_payload = models.JSONField(default=dict)
    merged_snapshot = models.JSONField(default=dict)
    conflicting_fields = models.JSONField(default=list)
    resolution_status = models.CharField(
        max_length=24,
        choices=ResolutionStatus.choices,
        default=ResolutionStatus.OPEN,
        db_index=True,
    )
    reviewed_by = models.ForeignKey(
        MemberProfile,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sync_conflicts_reviewed",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Conflict {self.entity_type}:{self.entity_id} [{self.resolution_status}]"
