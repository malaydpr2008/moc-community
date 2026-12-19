"""System Casual Bucket provisioning & privacy-safe casual match creation."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.models import MemberProfile
from events.models import ActivityModule, EventCategory, EventRegistration, Festival, Match
from events.services.templates import (
    MODULE_PRESETS,
    PRESET_BY_KEY,
    validate_and_normalize_score_payload,
)

CASUAL_SLUG = "casual"


@transaction.atomic
def get_or_create_casual_festival() -> Festival:
    """Ensure the single system Casual bucket festival and its 6 default game categories exist."""
    festival = Festival.objects.filter(is_casual_bucket=True).first()
    if festival is None:
        festival = Festival.objects.create(
            title="Casual Community Matches",
            slug=CASUAL_SLUG,
            description="Standalone friendly matches logged by members.",
            is_published=True,
            is_casual_bucket=True,
            status=Festival.Status.LIVE,
        )

    for order, preset in enumerate(MODULE_PRESETS):
        module, _ = ActivityModule.objects.get_or_create(
            festival=festival,
            slug=preset["key"].replace("_", "-"),
            defaults={
                "name": preset["name"],
                "name_hi": preset["name_hi"],
                "kind": ActivityModule.Kind.GAME,
                "template_type": preset["template_type"],
                "template_config": dict(preset["template_config"]),
                "rules_summary": preset["rules_summary"],
                "rules_summary_hi": preset["rules_summary_hi"],
                "display_order": order,
            },
        )
        EventCategory.objects.get_or_create(
            module=module,
            name="Casual Open",
            defaults={
                "entry_type": EventCategory.EntryType.SOLO,
                "format": EventCategory.Format.MANUAL,
                "registration_open": True,
            },
        )
    return festival


def get_casual_category_for_preset(preset_key: str) -> EventCategory:
    normalized_key = preset_key.strip().lower().replace("-", "_")
    if normalized_key not in PRESET_BY_KEY:
        normalized_key = "generic"
    festival = get_or_create_casual_festival()
    slug = normalized_key.replace("_", "-")
    module = ActivityModule.objects.get(festival=festival, slug=slug)
    return EventCategory.objects.get(module=module, name="Casual Open")


@transaction.atomic
def create_casual_match(
    *,
    actor: MemberProfile,
    game_preset: str,
    opponent_member_id: UUID | None = None,
    opponent_name: str = "",
    score_payload: dict[str, Any] | None = None,
    winner_side: str = "",
    status: str = Match.Status.COMPLETED,
    notes: str = "",
    match_id: UUID | None = None,
) -> Match:
    category = get_casual_category_for_preset(game_preset)
    module = category.module

    side_a_reg, _ = EventRegistration.objects.get_or_create(
        category=category,
        member=actor,
        status=EventRegistration.Status.CHECKED_IN,
        defaults={"registered_by": actor},
    )

    side_b_reg: EventRegistration | None = None
    side_b_label = opponent_name.strip()[:120]

    if opponent_member_id is not None:
        opponent = MemberProfile.objects.filter(
            pk=opponent_member_id, directory_opt_in=True
        ).first()
        if opponent is None:
            raise ValidationError("Selected opponent is not available in the Community Directory.")
        if opponent.id == actor.id:
            raise ValidationError("You cannot log a casual match against yourself.")
        side_b_reg, _ = EventRegistration.objects.get_or_create(
            category=category,
            member=opponent,
            status=EventRegistration.Status.CHECKED_IN,
            defaults={"registered_by": actor},
        )
        side_b_label = ""
    elif not side_b_label:
        raise ValidationError("Provide either an opted-in opponent or a quick opponent name.")

    side_a_name = actor.full_name
    side_b_name = side_b_reg.display_name if side_b_reg else side_b_label

    normalized_payload, inferred_winner, is_draw = validate_and_normalize_score_payload(
        template_type=module.template_type,
        template_config=module.template_config,
        score_payload=score_payload or {},
        side_a_name=side_a_name,
        side_b_name=side_b_name,
        is_knockout=False,
        status=status,
        explicit_winner_side=winner_side,
    )

    winner_reg = None
    if inferred_winner == Match.Side.A:
        winner_reg = side_a_reg
    elif inferred_winner == Match.Side.B:
        winner_reg = side_b_reg

    now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    kwargs: dict[str, Any] = {
        "category": category,
        "round_label": "Casual",
        "round_number": 1,
        "side_a_registration": side_a_reg,
        "side_b_registration": side_b_reg,
        "side_a_label": side_a_name,
        "side_b_label": side_b_label,
        "score_payload": normalized_payload,
        "winner_registration": winner_reg,
        "winner_side": inferred_winner,
        "is_draw": is_draw,
        "status": status,
        "notes": notes.strip()[:500],
        "recorded_by": actor,
        "version": 1,
        "field_updated_at": {
            "score_payload": now_iso,
            "status": now_iso,
            "winner_side": now_iso,
            "notes": now_iso,
        },
    }
    if match_id is not None:
        kwargs["id"] = match_id

    return Match.objects.create(**kwargs)
