"""Spec 024: operational 'Mark Live' switch and Q3: A non-live edit guard."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from accounts.models import MemberProfile
from core.history import diff, record
from events.models import ActivityModule, Festival
from events.permissions import can_manage_festival


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


class LiveGuardError(Exception):
    """Domain error raised when an activity edit is blocked or live transition is invalid."""

    def __init__(
        self,
        code: str,
        *,
        http_status: int = 409,
        live_status: str = "",
        **params: Any,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status
        self.live_status = live_status
        self.params = params

    def to_payload(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "detail": self.code,
            "live_status": self.live_status,
            **self.params,
        }


def set_module_live_status(
    module: ActivityModule,
    live_status: str,
    *,
    actor: MemberProfile | None,
    base_version: int | None = None,
) -> dict[str, Any]:
    """Atomically switch an ActivityModule between UPCOMING, LIVE, and COMPLETED.

    When an activity on a non-casual festival in ``REGISTRATION_CLOSED`` is marked ``LIVE``,
    the parent festival automatically promotes to ``LIVE``.
    """
    if live_status not in ActivityModule.LiveStatus.values:
        raise LiveGuardError(
            "invalid_live_status",
            http_status=400,
            live_status=str(live_status),
        )

    with transaction.atomic():
        locked = (
            ActivityModule.objects.select_for_update().select_related("festival").get(pk=module.pk)
        )
        if base_version is not None and int(base_version) != locked.version:
            raise LiveGuardError(
                "stale_version",
                http_status=409,
                live_status=locked.live_status,
                current_version=locked.version,
            )

        now = timezone.now()
        now_iso = _now_iso()
        before = {"live_status": locked.live_status}
        stamps = dict(locked.field_updated_at or {})
        changed_fields: list[str] = []

        if locked.live_status != live_status:
            locked.live_status = live_status
            stamps["live_status"] = now_iso
            changed_fields.append("live_status")
            if live_status == ActivityModule.LiveStatus.LIVE:
                locked.live_started_at = now
                locked.live_ended_at = None
                stamps["live_started_at"] = now_iso
                stamps["live_ended_at"] = now_iso
                changed_fields.extend(["live_started_at", "live_ended_at"])
            elif live_status == ActivityModule.LiveStatus.COMPLETED:
                locked.live_ended_at = now
                stamps["live_ended_at"] = now_iso
                changed_fields.append("live_ended_at")
            else:
                locked.live_started_at = None
                locked.live_ended_at = None
                stamps["live_started_at"] = now_iso
                stamps["live_ended_at"] = now_iso
                changed_fields.extend(["live_started_at", "live_ended_at"])
            locked.live_updated_by = actor
            changed_fields.append("live_updated_by")
            locked.field_updated_at = stamps
            locked.version += 1
            locked.save(
                update_fields=[
                    *changed_fields,
                    "field_updated_at",
                    "version",
                    "updated_at",
                ]
            )
            record(
                actor,
                "module.live_status_changed",
                "module",
                locked.pk,
                locked.display_name,
                diff(before, {"live_status": locked.live_status}),
            )

        festival_status = locked.festival.status
        state_changed = bool(changed_fields)
        if (
            live_status == ActivityModule.LiveStatus.LIVE
            and not locked.festival.is_casual_bucket
            and festival_status == Festival.Status.REGISTRATION_CLOSED
        ):
            fest = Festival.objects.select_for_update().get(pk=locked.festival_id)
            if fest.status == Festival.Status.REGISTRATION_CLOSED:
                fest_stamps = dict(fest.field_updated_at or {})
                fest.status = Festival.Status.LIVE
                fest_stamps["status"] = now_iso
                fest.field_updated_at = fest_stamps
                fest.version += 1
                fest.save(update_fields=["status", "field_updated_at", "version", "updated_at"])
                state_changed = True
                record(
                    actor,
                    "festival.auto_live",
                    "festival",
                    fest.pk,
                    fest.display_title,
                    {"status": [Festival.Status.REGISTRATION_CLOSED, Festival.Status.LIVE]},
                )
            festival_status = fest.status

        festival_id = locked.festival_id
        result = {
            "id": locked.id,
            "festival_id": festival_id,
            "festival_status": festival_status,
            "live_status": locked.live_status,
            "live_started_at": locked.live_started_at,
            "live_ended_at": locked.live_ended_at,
            "version": locked.version,
        }

    if state_changed:
        cache.delete(f"moc_community:live:{festival_id}")

    return result


def assert_activity_editable(
    profile: MemberProfile | None,
    module: ActivityModule,
    *,
    override_not_live: bool = False,
    action_label: str = "",
) -> bool:
    """Enforce Q3: A edit guard for scoring, lineups, and judge rubrics.

    - Casual-bucket festivals are always editable.
    - ``LIVE`` activities are editable by authorized staff.
    - Non-``LIVE`` activities block non-Organizer/Admin roles with ``409 activity_not_live``.
    - Admins and scoped Organizers require ``override_not_live=True`` (else
      ``409 activity_not_live_confirm_override``); overrides are recorded in ``HistoryEntry``.

    Returns ``True`` when an Organizer/Admin override was applied, else ``False``.
    """
    festival = module.festival
    if festival.is_casual_bucket:
        return False
    if module.live_status == ActivityModule.LiveStatus.LIVE:
        return False

    if not can_manage_festival(profile, module.festival_id):
        raise LiveGuardError(
            "activity_not_live",
            http_status=409,
            live_status=module.live_status,
        )

    if not override_not_live:
        raise LiveGuardError(
            "activity_not_live_confirm_override",
            http_status=409,
            live_status=module.live_status,
        )

    details: dict[str, Any] = {
        "live_status": module.live_status,
        "override_not_live": True,
    }
    if action_label:
        details["action"] = action_label
    record(
        profile,
        "module.not_live_override",
        "module",
        module.pk,
        module.display_name,
        details,
    )
    return True
