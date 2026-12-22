"""Spec 010 FR-008: write the change history in one place."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from core.models import HistoryEntry

# Constitution II: these are recorded as changed, never with their values.
PRIVATE_FIELDS = {
    "phone",
    "email",
    "address",
    "date_of_birth",
    "approx_age",
    "father_or_spouse_name",
    "district",
    "gender",
    "payment_note",
    "verification_note",
    "nominee_phone",
    "nominator_phone",
    "nominator_name",
    "invoice_token",
    "paper_receipt_number",
    "volunteer_group_link",
}
CHANGED = "changed"


def _plain(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """`{field: [old, new]}` for fields that changed; private fields become "changed"."""
    out: dict[str, Any] = {}
    for key in sorted(set(before) | set(after)):
        old, new = _plain(before.get(key)), _plain(after.get(key))
        if old == new:
            continue
        out[key] = CHANGED if key in PRIVATE_FIELDS else [old, new]
    return out


def record(
    actor: Any,
    action: str,
    target_type: str,
    target_id: Any = "",
    target_label: str = "",
    changes: dict[str, Any] | None = None,
) -> HistoryEntry:
    return HistoryEntry.objects.create(
        actor=actor,
        actor_name=getattr(actor, "full_name", "") or "",
        action=action,
        target_type=target_type,
        target_id=str(target_id or ""),
        target_label=(target_label or "")[:200],
        changes=changes or {},
    )
