"""Spec 017 Part C: the playing XI of each side of a match, edited offline and synced."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from accounts.models import MemberProfile, RoleAssignment
from core.history import record
from events.models import Match, MatchLineup, TeamMember
from events.permissions import can_edit_match
from events.services.teams import manages_team
from sync_engine.handlers import ForbiddenSyncError, InvalidSyncPayloadError

LINEUP_FIELDS = ("players", "captain", "keeper")


def side_registration(match: Match, side: str) -> Any:
    return match.side_a_registration if side == "A" else match.side_b_registration


def entry_squad(match: Match, side: str) -> list[TeamMember]:
    reg = side_registration(match, side)
    if reg is None or reg.team_id is None:
        return []
    return list(reg.team.members.select_related("member").filter(member__isnull=False))


def size_limit(match: Match, side: str) -> int | None:
    if match.category.playing:
        return match.category.playing
    reg = side_registration(match, side)
    lasting = reg.team.lasting_team if reg is not None and reg.team_id else None
    if lasting is not None and lasting.game.playing:
        return lasting.game.playing
    # Spec 031: else the game's players per side. A side may start with fewer and grow.
    per_side = (match.category.module.template_config or {}).get("players_per_team")
    try:
        return int(per_side) if per_side else None
    except (TypeError, ValueError):
        return None


def can_edit_lineup(actor: MemberProfile | None, match: Match, side: str) -> bool:
    if actor is None:
        return False
    if can_edit_match(actor, match):
        return True
    reg = side_registration(match, side)
    lasting = reg.team.lasting_team if reg is not None and reg.team_id else None
    return (
        lasting is not None
        and match.status != Match.Status.COMPLETED
        and manages_team(actor, lasting)
    )


def _uuid_or_none(value: Any) -> str:
    if value in (None, ""):
        return ""
    try:
        return str(UUID(str(value)))
    except ValueError as exc:
        raise InvalidSyncPayloadError("Invalid player id.") from exc


def normalize(fields: dict[str, Any]) -> dict[str, Any]:
    """Shape only: ids as strings, '' for no captain / keeper."""
    out: dict[str, Any] = {}
    if "players" in fields:
        raw = fields["players"]
        if not isinstance(raw, list):
            raise InvalidSyncPayloadError("players must be a list.")
        out["players"] = [_uuid_or_none(p) for p in raw if p]
    for key in ("captain", "keeper"):
        if key in fields:
            out[key] = _uuid_or_none(fields[key])
    return out


def check(match: Match, side: str, values: dict[str, Any]) -> None:
    """Players from the side's entry squad, not too many; captain and keeper among them."""
    players = values["players"]
    if len(set(players)) != len(players):
        raise InvalidSyncPayloadError("A player is listed twice.")
    allowed = {str(m.member_id) for m in entry_squad(match, side)}
    if not allowed:
        raise InvalidSyncPayloadError("This side has no squad to pick from.")
    if any(p not in allowed for p in players):
        raise InvalidSyncPayloadError("A picked player is not in this side's squad.")
    limit = size_limit(match, side)
    if limit and len(players) > limit:
        raise InvalidSyncPayloadError(f"At most {limit} players can play.")
    for key in ("captain", "keeper"):
        if values[key] and values[key] not in players:
            raise InvalidSyncPayloadError(f"The {key} must be one of the playing players.")


def snapshot(lineup: MatchLineup) -> dict[str, Any]:
    return {
        "match_id": str(lineup.match_id),
        "side": lineup.side,
        "players": [str(p) for p in lineup.players or []],
        "captain": str(lineup.captain) if lineup.captain else "",
        "keeper": str(lineup.keeper) if lineup.keeper else "",
    }


def _match(match_id: Any) -> Match | None:
    try:
        return (
            Match.objects.select_related(
                "category__module__festival",
                "side_a_registration__team__lasting_team__game",
                "side_b_registration__team__lasting_team__game",
            )
            .filter(pk=match_id)
            .first()
        )
    except (ValueError, TypeError):
        return None


class MatchLineupSyncHandler:
    entity_type = "MatchLineup"
    together = (set(LINEUP_FIELDS),)

    def get_instance(self, entity_id: UUID) -> MatchLineup | None:
        return MatchLineup.objects.select_related("match").filter(pk=entity_id).first()

    def resolve_instance(
        self, entity_id: UUID, payload: dict[str, Any], actor: MemberProfile
    ) -> MatchLineup | None:
        """Two phones may start the same side's XI offline: both edit the one row."""
        found = self.get_instance(entity_id)
        if found is None and payload.get("match_id") and payload.get("side") in ("A", "B"):
            try:
                found = MatchLineup.objects.filter(
                    match_id=payload["match_id"], side=payload["side"]
                ).first()
            except (ValueError, TypeError):
                found = None
        return found

    def snapshot(self, instance: MatchLineup) -> dict[str, Any]:
        return snapshot(instance)

    def check_permission(
        self, actor: MemberProfile, instance: MatchLineup | None, payload: dict[str, Any]
    ) -> None:
        if instance is not None:
            match, side = _match(instance.match_id), instance.side
        else:
            match, side = _match(payload.get("match_id")), str(payload.get("side") or "")
        if match is None or side not in ("A", "B"):
            return  # create_instance rejects it as invalid
        if not can_edit_lineup(actor, match, side):
            raise ForbiddenSyncError("You can't pick the playing players for this side.")

    def validate_fields(
        self, fields: dict[str, Any], *, is_create_guest: bool = False
    ) -> dict[str, Any]:
        return normalize({k: v for k, v in fields.items() if k in LINEUP_FIELDS})

    def create_instance(
        self,
        entity_id: UUID,
        payload: dict[str, Any],
        field_timestamps: dict[str, str],
        actor: MemberProfile | None = None,
    ) -> MatchLineup:
        match, side = _match(payload.get("match_id")), str(payload.get("side") or "")
        if match is None or side not in ("A", "B"):
            raise InvalidSyncPayloadError("A match and side (A or B) are needed.")
        values = {"players": [], "captain": "", "keeper": ""}
        values.update(self.validate_fields(payload))
        check(match, side, values)
        lineup = MatchLineup.objects.create(
            id=entity_id,
            match=match,
            side=side,
            players=values["players"],
            captain=values["captain"] or None,
            keeper=values["keeper"] or None,
            updated_by=actor,
            field_updated_at={k: v for k, v in field_timestamps.items() if k in LINEUP_FIELDS},
        )
        record(actor, "match.lineup", "match", match.pk, str(match), {"side": side, **values})
        return lineup

    def apply_fields(
        self, instance: MatchLineup, fields: dict[str, Any], timestamps: dict[str, str]
    ) -> MatchLineup:
        values = snapshot(instance)
        values.update(self.validate_fields(fields))
        match = _match(instance.match_id)
        check(match, instance.side, values)
        instance.players = values["players"]
        instance.captain = values["captain"] or None
        instance.keeper = values["keeper"] or None
        instance.field_updated_at = timestamps
        instance.version += 1
        instance.save()
        return instance

    def after_change(
        self, actor: MemberProfile, before: dict[str, Any], updated: MatchLineup
    ) -> None:
        updated.updated_by = actor
        updated.save(update_fields=["updated_by"])
        after = snapshot(updated)
        changes = {k: [before.get(k), after[k]] for k in LINEUP_FIELDS if before.get(k) != after[k]}
        if changes:
            record(
                actor,
                "match.lineup",
                "match",
                updated.match_id,
                "",
                {"side": updated.side, **changes},
            )


def visible_lineups(actor: MemberProfile, festival_ids: list[Any], staff: bool) -> Any:
    """Lineups for the pull: Organizers see all; others once the match has started, whoever scores
    a match also before that, and team managers their own sides."""
    from django.db.models import Q

    from events.services.teams import managed_team_ids

    qs = MatchLineup.objects.filter(match__category__module__festival_id__in=festival_ids)
    if staff:
        return qs
    mine = managed_team_ids(actor)
    to_score = RoleAssignment.objects.filter(
        member=actor, role=RoleAssignment.Role.MATCH_SCORER
    ).values("scope_item_id")
    return qs.filter(
        ~Q(match__status=Match.Status.SCHEDULED)
        | Q(match_id__in=to_score)
        | Q(side="A", match__side_a_registration__team__lasting_team_id__in=mine)
        | Q(side="B", match__side_b_registration__team__lasting_team_id__in=mine)
    )
