"""Spec 017: lasting teams, their squads, team roles and team managers."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from accounts.models import GuardianLink, MemberProfile, RoleAssignment
from accounts.services.guests import create_guest_profile
from core.history import record
from core.private_images import delete_files
from events.models import EventRegistration, LastingTeam, LastingTeamPlayer, TeamGame
from events.permissions import can_manage_festival
from events.services.eligibility import ACTIVE

TEAM_FIELDS = ("name", "name_hi", "short_name", "colour", "area", "active")


class TeamError(Exception):
    def __init__(self, code: str, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.params = params


def is_team_staff(member: MemberProfile | None) -> bool:
    """Site-wide Admins and Organizers run every team."""
    return can_manage_festival(member, None)


def manages_team(member: MemberProfile | None, team: LastingTeam) -> bool:
    return (
        member is not None
        and RoleAssignment.objects.filter(
            member=member, role=RoleAssignment.Role.TEAM_MANAGER, scope_team_id=team.pk
        ).exists()
    )


def can_manage_team(member: MemberProfile | None, team: LastingTeam) -> bool:
    return is_team_staff(member) or manages_team(member, team)


def people_for(actor: MemberProfile, team: LastingTeam | None) -> QuerySet[MemberProfile]:
    """Whom this person may find and add to the team. Staff: everybody. Somebody who only runs the
    team: members who let themself be seen, whoever is or was in it, and their own family. Others
    are added by their name."""
    people = MemberProfile.objects.filter(deleted_at__isnull=True)
    if is_team_staff(actor):
        return people
    seen = Q(directory_opt_in=True, is_guest_profile=False) | Q(pk=actor.pk)
    seen |= Q(pk__in=GuardianLink.objects.filter(guardian=actor).values("child_id"))
    if team is not None:
        seen |= Q(pk__in=team.players.values("member_id"))
    return people.filter(seen)


def managed_team_ids(member: MemberProfile | None) -> list[Any]:
    if member is None:
        return []
    return list(
        RoleAssignment.objects.filter(
            member=member, role=RoleAssignment.Role.TEAM_MANAGER, scope_team_id__isnull=False
        ).values_list("scope_team_id", flat=True)
    )


def manager_of(team: LastingTeam) -> MemberProfile | None:
    role = (
        RoleAssignment.objects.filter(role=RoleAssignment.Role.TEAM_MANAGER, scope_team_id=team.pk)
        .select_related("member")
        .first()
    )
    return role.member if role else None


def _need(actor: MemberProfile | None, team: LastingTeam) -> None:
    if not can_manage_team(actor, team):
        raise TeamError("forbidden")


def _clean_text(data: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in TEAM_FIELDS:
        if key in data:
            value = data[key]
            out[key] = value.strip() if isinstance(value, str) else value
    if "colour" in out and out["colour"] and not _is_colour(out["colour"]):
        raise TeamError("bad_colour")
    return out


def _is_colour(value: str) -> bool:
    return (
        len(value) == 7
        and value[0] == "#"
        and all(c in "0123456789abcdefABCDEF" for c in value[1:])
    )


# --- Teams -------------------------------------------------------------------------------------


@transaction.atomic
def create_team(actor: MemberProfile, game: TeamGame, data: dict[str, Any]) -> LastingTeam:
    fields = _clean_text(data)
    if not (fields.get("name") or "").strip():
        raise TeamError("name_needed")
    if not game.active:
        raise TeamError("game_hidden")
    fields.pop("active", None)
    team = LastingTeam.objects.create(game=game, created_by=actor, **fields)
    if not is_team_staff(actor):
        # A member who starts a team runs it.
        RoleAssignment.objects.create(
            member=actor, role=RoleAssignment.Role.TEAM_MANAGER, scope_team_id=team.pk
        )
    record(actor, "team.create", "team", team.pk, team.name, {"game": game.name})
    return team


@transaction.atomic
def update_team(actor: MemberProfile, team: LastingTeam, data: dict[str, Any]) -> LastingTeam:
    _need(actor, team)
    fields = _clean_text(data)
    if "active" in fields and not is_team_staff(actor):
        raise TeamError("forbidden")
    if "name" in fields and not fields["name"]:
        raise TeamError("name_needed")
    changes = {k: v for k, v in fields.items() if getattr(team, k) != v}
    before = {k: getattr(team, k) for k in ("name", "name_hi") if k in changes}
    for key, value in changes.items():
        setattr(team, key, value)
    if changes:
        team.version += 1
        team.save()
        record(actor, "team.edit", "team", team.pk, team.name, changes)
    if before:
        from events.services.team_entries import rename_in_events

        rename_in_events(actor, team, before)
    return team


@transaction.atomic
def delete_team(actor: MemberProfile, team: LastingTeam) -> None:
    """For good, for a team made by mistake. Its players' cards and old results stay."""
    if not is_team_staff(actor):
        raise TeamError("forbidden")
    entry = (
        EventRegistration.objects.filter(team__lasting_team=team, status__in=ACTIVE)
        .select_related("category__module__festival")
        .first()
    )
    if entry is not None:
        game = entry.category.module
        value = f"{game.festival.display_title}, {game.display_name}"
        raise TeamError("team_entered", value=value)
    if team.logo:
        logo = team.logo
        transaction.on_commit(lambda: logo.storage.delete(logo.name), robust=True)
    RoleAssignment.everything.filter(scope_team_id=team.pk).delete()
    record(actor, "team.delete", "team", team.pk, team.name)
    team.delete()


def set_logo(actor: MemberProfile, team: LastingTeam, upload: Any) -> LastingTeam:
    _need(actor, team)
    before = team.logo
    team.logo = upload
    team.version += 1
    team.save(update_fields=["logo", "version", "updated_at"])
    delete_files([before])
    record(actor, "team.logo", "team", team.pk, team.name)
    return team


@transaction.atomic
def set_manager(
    actor: MemberProfile, team: LastingTeam, member: MemberProfile | None
) -> MemberProfile | None:
    if not is_team_staff(actor):
        raise TeamError("forbidden")
    RoleAssignment.objects.filter(
        role=RoleAssignment.Role.TEAM_MANAGER, scope_team_id=team.pk
    ).delete()
    if member is not None:
        RoleAssignment.objects.create(
            member=member, role=RoleAssignment.Role.TEAM_MANAGER, scope_team_id=team.pk
        )
    record(
        actor,
        "team.manager",
        "team",
        team.pk,
        team.name,
        {"manager": member.full_name if member else ""},
    )
    return member


# --- Squad -------------------------------------------------------------------------------------


def squad(team: LastingTeam) -> list[LastingTeamPlayer]:
    return list(team.players.filter(left_at__isnull=True).select_related("member"))


def former(team: LastingTeam) -> list[LastingTeamPlayer]:
    """People who left and are not back in the squad: the latest row per person."""
    current = {p.member_id for p in squad(team)}
    seen, out = set(), []
    for p in (
        team.players.filter(left_at__isnull=False).select_related("member").order_by("-left_at")
    ):
        if p.member_id in current or p.member_id in seen:
            continue
        seen.add(p.member_id)
        out.append(p)
    return out


@transaction.atomic
def add_player(
    actor: MemberProfile,
    team: LastingTeam,
    *,
    member: MemberProfile | None = None,
    name: str = "",
    roles: list[str] | None = None,
) -> LastingTeamPlayer:
    _need(actor, team)
    if member is None:
        name = name.strip()
        if not name:
            raise TeamError("name_needed")
        member = create_guest_profile(full_name=name)
    if team.players.filter(member=member, left_at__isnull=True).exists():
        raise TeamError("already_in", value=member.full_name)
    player = LastingTeamPlayer.objects.create(team=team, member=member)
    if roles:
        _apply_roles(team, player, roles)
    record(actor, "team.player_add", "team", team.pk, team.name, {"player": member.full_name})
    return player


def _apply_roles(team: LastingTeam, player: LastingTeamPlayer, roles: list[str]) -> None:
    known = {r.get("code"): r for r in team.game.roles or []}
    wanted = []
    for code in roles:
        if code not in known:
            raise TeamError("bad_role", value=code)
        if code not in wanted:
            wanted.append(code)
    hand_on(team, player, wanted)
    player.roles = wanted
    player.save(update_fields=["roles"])


def hand_on(team: LastingTeam, player: LastingTeamPlayer, roles: Iterable[str]) -> None:
    """Only one captain (or vice-captain): the role moves from the old holder to this player."""
    one = {r.get("code") for r in team.game.roles or [] if r.get("one")} & set(roles)
    if not one:
        return
    for other in team.players.filter(left_at__isnull=True).exclude(pk=player.pk):
        if one & set(other.roles or []):
            other.roles = [c for c in other.roles if c not in one]
            other.save(update_fields=["roles"])


@transaction.atomic
def set_roles(
    actor: MemberProfile, player: LastingTeamPlayer, roles: list[str]
) -> LastingTeamPlayer:
    team = player.team
    _need(actor, team)
    if player.left_at is not None:
        raise TeamError("left")
    before = list(player.roles or [])
    _apply_roles(team, player, roles)
    record(
        actor,
        "team.player_roles",
        "team",
        team.pk,
        team.name,
        {"player": player.member.full_name, "roles": [before, player.roles]},
    )
    return player


@transaction.atomic
def remove_player(actor: MemberProfile, player: LastingTeamPlayer) -> LastingTeamPlayer:
    team = player.team
    _need(actor, team)
    if player.left_at is None:
        player.left_at = timezone.now()
        player.save(update_fields=["left_at"])
        record(
            actor,
            "team.player_remove",
            "team",
            team.pk,
            team.name,
            {"player": player.member.full_name},
        )
    return player


@transaction.atomic
def bring_back(actor: MemberProfile, player: LastingTeamPlayer) -> LastingTeamPlayer:
    """Undo a removal (or take back someone who left)."""
    team = player.team
    _need(actor, team)
    if player.left_at is None:
        return player
    if team.players.filter(member=player.member, left_at__isnull=True).exists():
        raise TeamError("already_in", value=player.member.full_name)
    player.left_at = None
    player.save(update_fields=["left_at"])
    record(
        actor, "team.player_back", "team", team.pk, team.name, {"player": player.member.full_name}
    )
    return player


# --- Team games (Admin) ------------------------------------------------------------------------


def clean_roles(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or len(raw) > 12:
        raise TeamError("bad_roles")
    out, codes = [], set()
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise TeamError("bad_roles")
        en = str(item.get("en") or "").strip()[:40]
        hi = str(item.get("hi") or "").strip()[:40]
        if not (en or hi):
            raise TeamError("bad_roles")
        code = str(item.get("code") or "").strip()[:30] or f"role_{i + 1}"
        while code in codes:
            code = f"{code}_{i + 1}"
        codes.add(code)
        out.append({"code": code, "en": en, "hi": hi, "one": bool(item.get("one"))})
    return out


def game_in_use(game: TeamGame) -> int:
    return game.teams.count()
