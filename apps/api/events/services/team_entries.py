"""Spec 017 Part B: entering a lasting team into an event group (the squad is copied)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from django.db import transaction
from django.utils import timezone

from accounts.models import MemberProfile
from core.history import record
from events.models import (
    EventCategory,
    EventRegistration,
    LastingTeam,
    Team,
    TeamMember,
)
from events.permissions import can_manage_festival
from events.services.caps import evaluate_member_combined_caps
from events.services.eligibility import effective_entries_close_at
from events.services.entry_moves import reclaim_withdrawn_payments
from events.services.intake import IntakeError, validate_module_intake_extras
from events.services.teams import TeamError, can_manage_team, squad

ACTIVE = (EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN)
TEAM_TYPES = (EventCategory.EntryType.TEAM, EventCategory.EntryType.DOUBLES)


def runs_event(member: MemberProfile | None, category: EventCategory) -> bool:
    return can_manage_festival(member, category.module.festival_id)


def entries_open(category: EventCategory) -> bool:
    """May team managers still enter or change teams here? (Spec 028: until the closing time.)

    Not ``entries_state``: managers may enter teams even where only staff enter single people.
    """
    if not category.module.festival.is_published or not category.registration_open:
        return False
    closes_at = effective_entries_close_at(category.module)
    return closes_at is None or timezone.now() < closes_at


def limits(category: EventCategory, team: LastingTeam | None = None) -> dict[str, int | None]:
    game = team.game if team else None
    return {
        "squad_min": category.squad_min,
        "squad_max": category.squad_max or (game.squad_max if game else None),
        "playing": category.playing or (game.playing if game else None),
    }


def fits(member: MemberProfile, category: EventCategory) -> list[str]:
    """What does not match the group: 'age', 'gender' (spec 011: a missing detail is allowed)."""
    from events.services.eligibility import fits as group_fits

    return group_fits(member, category).problems


def clashes(
    category: EventCategory, member_ids: list[Any], exclude_team: Team | None = None
) -> dict:
    """Players already in another team entry of this activity and event: id -> team name."""
    rows = (
        TeamMember.objects.filter(
            member_id__in=member_ids,
            team__category__module=category.module,
            team__registrations__status__in=ACTIVE,
        )
        .exclude(team=exclude_team)
        .select_related("team")
    )
    return {r.member_id: r.team.name for r in rows}


def entry_of(category: EventCategory, team: LastingTeam) -> EventRegistration | None:
    return (
        EventRegistration.objects.filter(
            category=category, team__lasting_team=team, status__in=ACTIVE
        )
        .select_related("team")
        .first()
    )


def _need(actor: MemberProfile, category: EventCategory, team: LastingTeam) -> bool:
    """Who may enter or change: the manager while entries are open, or the event's Organizers."""
    if runs_event(actor, category):
        return True
    if not can_manage_team(actor, team):
        raise TeamError("forbidden")
    if not entries_open(category):
        raise TeamError("entries_closed")
    return False


def _check(
    category: EventCategory,
    team: LastingTeam,
    member_ids: list[Any],
    exclude_team: Team | None = None,
) -> None:
    if len(set(member_ids)) != len(member_ids):
        raise TeamError("bad_players")
    lim = limits(category, team)
    if lim["squad_max"] and len(member_ids) > lim["squad_max"]:
        raise TeamError("squad_too_big", value=lim["squad_max"])
    if lim["squad_min"] and len(member_ids) < lim["squad_min"]:
        raise TeamError("squad_too_small", value=lim["squad_min"])
    if not member_ids:
        raise TeamError("squad_too_small", value=1)
    clash = clashes(category, member_ids, exclude_team)
    if clash:
        member_id, name = next(iter(clash.items()))
        person = MemberProfile.objects.get(pk=member_id)
        raise TeamError("in_other_team", value=f"{person.full_name} · {name}")


def _label(team: LastingTeam, roles: list[str]) -> str:
    names = {r.get("code"): r.get("en") or r.get("hi") for r in team.game.roles or []}
    return ", ".join(names.get(c, c) for c in roles)[:60]


def _captain(
    team: LastingTeam, rows: list[tuple[MemberProfile, list[str]]]
) -> MemberProfile | None:
    first_one = next((r.get("code") for r in team.game.roles or [] if r.get("one")), None)
    return next((m for m, roles in rows if first_one and first_one in roles), None)


def _write_squad(
    entry_team: Team, lasting: LastingTeam, rows: list[tuple[MemberProfile, list[str]]]
) -> None:
    entry_team.members.all().delete()
    for member, roles in rows:
        TeamMember.objects.create(
            team=entry_team, member=member, roles=roles, role_label=_label(lasting, roles)
        )
    entry_team.captain_member = _captain(lasting, rows)
    entry_team.save(update_fields=["captain_member", "updated_at"])


def _enforce_squad_caps(
    actor: MemberProfile,
    category: EventCategory,
    team: LastingTeam,
    members: list[MemberProfile],
    *,
    override_cap: bool = False,
) -> None:
    if override_cap and not runs_event(actor, category):
        raise TeamError("forbidden")
    festival = category.module.festival
    if festival.is_casual_bucket:
        return
    exceeded: list[dict[str, Any]] = []
    for member in members:
        res = evaluate_member_combined_caps(festival, member, [category.module])
        if not res["ok"]:
            violation = res["violations"][0]
            exceeded.append(
                {
                    "member_id": str(member.pk),
                    "full_name": member.full_name,
                    "bucket": violation["bucket"],
                    "current": violation["current"],
                    "combined": violation["combined"],
                    "limit": violation["limit"],
                }
            )
    if not exceeded:
        return
    if override_cap:
        record(
            actor,
            "registration.cap_overridden",
            "team",
            team.pk,
            team.name,
            {
                "override_cap": True,
                "group": str(category.pk),
                "exceeded_members": exceeded,
            },
        )
        return
    first = exceeded[0]
    raise TeamError(
        "entry_limit_exceeded",
        value=f"{first['full_name']} ({first['bucket']}: {first['combined']}/{first['limit']})",
    )


@transaction.atomic
def enter_team(
    actor: MemberProfile,
    category: EventCategory,
    team: LastingTeam,
    member_ids: list[Any] | None = None,
    *,
    override_cap: bool = False,
    extras: dict[str, Any] | None = None,
) -> EventRegistration:
    if category.entry_type not in TEAM_TYPES:
        raise TeamError("not_team_group")
    staff = _need(actor, category, team)
    if not team.active:
        raise TeamError("team_hidden")
    if entry_of(category, team):
        raise TeamError("already_entered")
    open_squad = {p.member_id: p for p in squad(team)}
    chosen = list(member_ids) if member_ids is not None else list(open_squad)
    if any(m not in open_squad for m in chosen):
        raise TeamError("not_in_squad")
    _check(category, team, chosen)
    _enforce_squad_caps(
        actor,
        category,
        team,
        [open_squad[m].member for m in chosen],
        override_cap=override_cap,
    )
    if not staff and category.max_participants:
        taken = category.registrations.filter(status__in=ACTIVE).count()
        if taken >= category.max_participants:
            raise TeamError("group_full")
    now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    try:
        # Spec 028 (FR-010): the same questions and rules as the public form; Organizers may skip.
        answers, rules_accepted, _ = validate_module_intake_extras(
            category.module, extras or {}, now_iso=now, enforce_required=not staff
        )
    except IntakeError as exc:
        raise TeamError(exc.code) from exc
    entry_team = Team.objects.create(category=category, name=team.name, lasting_team=team)
    _write_squad(
        entry_team, team, [(open_squad[m].member, list(open_squad[m].roles or [])) for m in chosen]
    )
    registration = EventRegistration.objects.create(
        category=category,
        team=entry_team,
        registered_by=actor,
        version=1,
        field_updated_at={"status": now},
        custom_intake_responses=answers,
        rules_declaration_accepted_at=timezone.now() if rules_accepted else None,
    )
    reclaim_withdrawn_payments([registration])
    record(
        actor,
        "team.enter",
        "team",
        team.pk,
        team.name,
        {"group": str(category.pk), "players": len(chosen)},
    )
    return registration


@transaction.atomic
def change_entry_squad(
    actor: MemberProfile,
    registration: EventRegistration,
    players: list[dict[str, Any]],
    *,
    override_cap: bool = False,
) -> EventRegistration:
    """Change who is in an entry (and their roles); the lasting squad is not touched."""
    entry_team = registration.team
    lasting = entry_team.lasting_team if entry_team else None
    if lasting is None:
        raise TeamError("not_team_entry")
    category = registration.category
    _need(actor, category, lasting)
    allowed = {p.member_id: p.member for p in squad(lasting)}
    for row in entry_team.members.select_related("member"):
        if row.member_id:
            allowed.setdefault(row.member_id, row.member)
    known = {r.get("code") for r in lasting.game.roles or []}
    rows: list[tuple[MemberProfile, list[str]]] = []
    for item in players:
        member_id = item.get("member_id")
        if member_id not in allowed:
            raise TeamError("not_in_squad")
        roles = [c for c in dict.fromkeys(item.get("roles") or []) if c]
        if any(c not in known for c in roles):
            raise TeamError("bad_role")
        rows.append((allowed[member_id], roles))
    _check(category, lasting, [m.pk for m, _ in rows], exclude_team=entry_team)
    _enforce_squad_caps(
        actor,
        category,
        lasting,
        [m for m, _ in rows],
        override_cap=override_cap,
    )
    for r in lasting.game.roles or []:
        if r.get("one") and sum(1 for _, roles in rows if r.get("code") in roles) > 1:
            raise TeamError("one_role_twice", value=r.get("en") or r.get("hi"))
    _write_squad(entry_team, lasting, rows)
    registration.version += 1
    registration.save(update_fields=["version", "updated_at"])
    reclaim_withdrawn_payments([registration])
    record(
        actor,
        "team.entry_squad",
        "team",
        lasting.pk,
        lasting.name,
        {"group": str(category.pk), "players": len(rows)},
    )
    return registration
