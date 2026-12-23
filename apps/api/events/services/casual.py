"""System Casual Bucket provisioning & privacy-safe casual match creation."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.models import MemberProfile
from events.models import (
    ActivityModule,
    ActivityType,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
)
from events.services.library import casual_activities, find_activity, module_values
from events.services.templates import validate_and_normalize_score_payload

CASUAL_SLUG = "casual"
CASUAL_GROUP = "Casual Open"


def _casual_category(festival: Festival, activity: ActivityType) -> EventCategory:
    module, made = ActivityModule.objects.get_or_create(
        festival=festival,
        slug=activity.slug,
        defaults={
            "activity_type": activity,
            "display_order": activity.display_order,
            **module_values(activity),
        },
    )
    if not made and module.activity_type_id is None:
        module.activity_type = activity
        module.save(update_fields=["activity_type"])
    category, _ = EventCategory.objects.get_or_create(
        module=module,
        name=CASUAL_GROUP,
        defaults={
            "entry_type": EventCategory.EntryType.SOLO,
            "format": EventCategory.Format.MANUAL,
            "registration_open": True,
        },
    )
    return category


@transaction.atomic
def get_or_create_casual_festival() -> Festival:
    """Ensure the Casual bucket and a casual game for each active library game (spec 011)."""
    festival = Festival.objects.filter(is_casual_bucket=True).first()
    if festival is None:
        # Two first visitors can arrive together on a new site; the second takes the first's row.
        festival, _ = Festival.objects.get_or_create(
            is_casual_bucket=True,
            defaults={
                "slug": CASUAL_SLUG,
                "title": "Casual Community Matches",
                "description": "Standalone friendly matches logged by members.",
                "is_published": True,
                "status": Festival.Status.LIVE,
            },
        )
    for activity in casual_activities():
        _casual_category(festival, activity)
    return festival


def get_casual_category_for_preset(preset_key: str) -> EventCategory:
    """The casual group of a library game, by its short code. A game switched off since a
    match was logged offline still takes that match."""
    festival = get_or_create_casual_festival()
    activity = find_activity(preset_key)
    if activity is not None:
        return _casual_category(festival, activity)
    slug = (preset_key or "").strip().lower().replace("_", "-")
    category = EventCategory.objects.filter(
        module__festival=festival, module__slug=slug, name=CASUAL_GROUP
    ).first()
    if category is None:
        raise ValidationError("Unknown game.")
    return category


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
        must_be_final=False,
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
