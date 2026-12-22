"""Spec 028: what two single players keep when they become one Doubles pair."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from events.models import (
    ActivityModule,
    EntryPaymentStatus,
    EventRegistration,
    PaymentReceiptTarget,
)

_RANK = {
    EntryPaymentStatus.Status.VERIFIED: 4,
    EntryPaymentStatus.Status.PENDING: 3,
    EntryPaymentStatus.Status.REJECTED: 2,
    EntryPaymentStatus.Status.UNVERIFIED: 1,
}


def move_payments(
    source: EventRegistration, target: EventRegistration, *, member_id: UUID | None = None
) -> None:
    """Move per-entry payments and receipt links, each still under its own player.

    With ``member_id``, only that person's move.
    """
    if source.pk == target.pk:
        return
    whose = {"registration": source, **({"member_id": member_id} if member_id else {})}
    for row in EntryPaymentStatus.objects.filter(**whose):
        existing = EntryPaymentStatus.objects.filter(
            festival_id=row.festival_id, member_id=row.member_id, registration=target
        ).first()
        if existing is not None:
            best = max(
                (existing, row),
                key=lambda r: (_RANK.get(r.status, 0), r.verified_receipt_id is not None),
            )
            if best is existing:
                row.delete()
                continue
            existing.delete()
        row.registration = target
        row.save(update_fields=["registration", "updated_at"])

    for link in PaymentReceiptTarget.objects.filter(**whose):
        if (
            link.member_id is not None
            and PaymentReceiptTarget.objects.filter(
                receipt_id=link.receipt_id, member_id=link.member_id, registration=target
            ).exists()
        ):
            link.delete()
            continue
        link.registration = target
        link.save(update_fields=["registration"])


def answer_text(module: ActivityModule, key: str, value: str) -> str:
    """The question and the chosen option as staff read them, e.g. ``Kit size: Large``."""
    prompts = module.intake_prompts
    for prompt in prompts if isinstance(prompts, list) else []:
        if not isinstance(prompt, dict) or str(prompt.get("key") or "") != key:
            continue
        choices = prompt.get("choices")
        for choice in choices if isinstance(choices, list) else []:
            if isinstance(choice, dict) and str(choice.get("value") or "") == value:
                value = str(choice.get("label") or value)
        return f"{prompt.get('label') or key}: {value}"
    return f"{key}: {value}"


def carry_from_repeated(repeated: EventRegistration, kept: EventRegistration, name: str) -> None:
    """Before a repeated entry is removed, give its answers and rules acceptance to ``kept``.

    The kept entry's own answers win; what its fields cannot hold goes to the staff-only notes.
    """
    from events.services.invoices import move_team_invoice

    move_team_invoice(repeated, kept)
    now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    answers: dict[str, Any] = dict(kept.custom_intake_responses or {})
    lines: list[str] = []
    for key, value in (repeated.custom_intake_responses or {}).items():
        if value in (None, ""):
            continue
        if answers.get(key) in (None, ""):
            answers[key] = value
        elif answers[key] != value:
            lines.append(f"{name} – {answer_text(repeated.category.module, key, str(value))}")
    accepted = repeated.rules_declaration_accepted_at
    if accepted is not None and kept.rules_declaration_accepted_at is None:
        if kept.team_id is None:
            kept.rules_declaration_accepted_at = accepted
        else:  # One person cannot accept the rules for a whole pair or team.
            lines.append(f"Rules accepted by {name}")
    kept.custom_intake_responses = answers
    new_lines = [line for line in lines if line not in (kept.notes or "")]
    if new_lines:
        kept.notes = "\n".join([part for part in (kept.notes, *new_lines) if part])
        kept.field_updated_at = {**(kept.field_updated_at or {}), "notes": now_iso}
    kept.version += 1
    kept.save(
        update_fields=[
            "custom_intake_responses",
            "rules_declaration_accepted_at",
            "notes",
            "field_updated_at",
            "version",
            "updated_at",
        ]
    )


def carry_into_pair(
    pair: EventRegistration,
    singles: list[EventRegistration],
    *,
    stamps: dict[str, Any],
    now_iso: str,
) -> None:
    """Give ``pair`` the payments, answers and rules acceptance of the players' single entries.

    Call it before the single entries are deleted. ``pair`` may itself be one of them (pairing in
    place). Changes ``pair`` and ``stamps`` in memory; the caller saves the pair.
    """
    answers: dict[str, Any] = dict(pair.custom_intake_responses or {})
    already_accepted = (
        pair.rules_declaration_accepted_at if all(s.pk != pair.pk for s in singles) else None
    )
    accepted: dict[Any, datetime] = {}
    lines: list[str] = []
    for single in singles:
        name = single.member.full_name if single.member is not None else ""
        for key, value in (single.custom_intake_responses or {}).items():
            if value in (None, ""):
                continue
            if answers.get(key) in (None, ""):
                answers[key] = value
            elif answers[key] != value:
                lines.append(f"{name} – {answer_text(single.category.module, key, str(value))}")
        if single.rules_declaration_accepted_at is not None:
            accepted[single.member_id] = single.rules_declaration_accepted_at
        move_payments(single, pair)

    pair.custom_intake_responses = answers
    if already_accepted is not None:
        pair.rules_declaration_accepted_at = already_accepted
    elif len(accepted) >= max(2, len(singles)):
        pair.rules_declaration_accepted_at = max(accepted.values())
    else:
        pair.rules_declaration_accepted_at = None
        lines.extend(
            f"Rules accepted only by {single.member.full_name}"
            for single in singles
            if single.member is not None and single.member_id in accepted
        )

    # Staff-only notes keep what the pair's own fields cannot hold.
    new_lines = [line for line in lines if line not in (pair.notes or "")]
    if new_lines:
        pair.notes = "\n".join([part for part in (pair.notes, *new_lines) if part])
        stamps["notes"] = now_iso
