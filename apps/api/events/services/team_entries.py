"""Spec 017 Part B: entering a lasting team into an event group (the squad is copied)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from accounts.models import MemberProfile
from accounts.services.guests import create_guest_profile
from core.history import record
from events.models import (
    EventCategory,
    EventRegistration,
    Festival,
    LastingTeam,
    LastingTeamPlayer,
    Team,
    TeamGame,
    TeamMember,
)
from events.permissions import can_manage_festival
from events.services.caps import evaluate_member_combined_caps, place_limit
from events.services.current import is_over
from events.services.eligibility import effective_entries_close_at
from events.services.final_lists import LOCKED, is_locked_for
from events.services.intake import IntakeError, taken_places, validate_module_intake_extras
from events.services.teams import TeamError, can_manage_team, hand_on, squad
from sync_engine.handlers import ForbiddenSyncError, InvalidSyncPayloadError

ACTIVE = (EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN)
TEAM_TYPES = (EventCategory.EntryType.TEAM, EventCategory.EntryType.DOUBLES)


def runs_event(member: MemberProfile | None, category: EventCategory) -> bool:
    return can_manage_festival(member, category.module.festival_id)


def entries_open(category: EventCategory) -> bool:
    """May team managers still enter or change teams here? (Spec 028: until the closing time.)

    Not ``entries_state``: managers may enter teams even where only staff enter single people.
    """
    festival = category.module.festival
    if not festival.is_published or not category.registration_open or festival.lists_locked:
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
    runs = runs_event(actor, category)
    if not runs and not can_manage_team(actor, team):
        raise TeamError("forbidden")
    if is_locked_for(actor, category.module.festival):
        raise TeamError(LOCKED)
    if runs:
        return True
    if not entries_open(category):
        raise TeamError("entries_closed")
    return False


def _check(
    category: EventCategory,
    team: LastingTeam,
    member_ids: list[Any],
    exclude_team: Team | None = None,
    *,
    forming: bool = False,
) -> None:
    """``forming`` (spec 065): the team is filled little by little, so too few is no problem yet."""
    if len(set(member_ids)) != len(member_ids):
        raise TeamError("bad_players")
    lim = limits(category, team)
    if lim["squad_max"] and len(member_ids) > lim["squad_max"]:
        raise TeamError("squad_too_big", value=lim["squad_max"])
    if not forming and lim["squad_min"] and len(member_ids) < lim["squad_min"]:
        raise TeamError("squad_too_small", value=lim["squad_min"])
    if not forming and not member_ids:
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
    # Spec 032 FR-019: places are counted while nobody else can take one.
    Festival.objects.select_for_update().filter(pk=category.module.festival_id).first()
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
    limit = place_limit(category)
    if not staff and limit is not None:
        if taken_places(category) >= limit:
            raise TeamError("group_full")
    now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    try:
        # Spec 028 (FR-010): the same questions and rules as the public form; Organizers may skip.
        answers, rules_accepted, _ = validate_module_intake_extras(
            category.module, extras or {}, now_iso=now, enforce_required=not staff
        )
    except IntakeError as exc:
        raise TeamError(exc.code) from exc
    entry_team = Team.objects.create(
        category=category, name=team.name, name_hi=team.name_hi, lasting_team=team
    )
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
    record(
        actor,
        "team.enter",
        "team",
        team.pk,
        team.name,
        {"group": str(category.pk), "players": len(chosen)},
    )
    return registration


def rename_in_events(actor: MemberProfile, team: LastingTeam, before: dict[str, str]) -> int:
    """A team page has a new name (``before``: the old ones): so has its team in every event that
    is not over and where this person may change the entry. A name that is another one there stays.
    """
    renamed = 0
    copies = Team.objects.filter(lasting_team=team).select_related("category__module__festival")
    for copy in copies:
        new = {
            field: getattr(team, field)
            for field, old in before.items()
            if getattr(copy, field) in ("", old)
        }
        if not new or is_over(copy.category.module.festival):
            continue
        try:
            _need(actor, copy.category, team)
        except TeamError:
            continue
        for field, value in new.items():
            setattr(copy, field, value)
        copy.save(update_fields=[*new, "updated_at"])
        touch_entries(copy)
        renamed += 1
    return renamed


def touch_entries(*teams: Any) -> None:
    """Something about these teams is different: pages that keep a copy ask for them again."""
    EventRegistration.objects.filter(team__in=teams).update(
        version=F("version") + 1, updated_at=timezone.now()
    )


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
    staff = _need(actor, category, lasting)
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
    _check(category, lasting, [m.pk for m, _ in rows], exclude_team=entry_team, forming=staff)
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
    record(
        actor,
        "team.entry_squad",
        "team",
        lasting.pk,
        lasting.name,
        {"group": str(category.pk), "players": len(rows)},
    )
    return registration


# --- Spec 031: imported teams get team pages, and players are added to an entry later ---------


def card_for_team_name(
    category: EventCategory, member: MemberProfile | None, name: str
) -> tuple[MemberProfile | None, str]:
    """Spec 031 FR-005: in a team (or group) entry a name staff type becomes a guest card
    (spec 010), so the player can be picked for the XI and claim it later. Pairs keep the name:
    their card is made when it is needed."""
    name = (name or "").strip()
    if member is not None or not name:
        return member, "" if member is not None else name
    if category.entry_type not in (EventCategory.EntryType.TEAM, EventCategory.EntryType.GROUP):
        return None, name
    return create_guest_profile(full_name=name[:120]), ""


def _one_role(game: TeamGame) -> str | None:
    """The game's first one-per-team role (the captain), as `_captain` reads it."""
    return next((r.get("code") for r in game.roles or [] if r.get("one")), None)


def unlinked_entries(category: EventCategory) -> int:
    """Team entries in this group with no team page yet (made by the sheet import or by hand)."""
    return EventRegistration.objects.filter(
        category=category,
        status__in=ACTIVE,
        team__isnull=False,
        team__lasting_team__isnull=True,
    ).count()


def suggested_game(category: EventCategory) -> TeamGame | None:
    """The active team game named like this activity, if there is exactly one."""
    names = {n.strip().lower() for n in (category.module.name, category.module.name_hi) if n}
    found = [
        g
        for g in TeamGame.objects.filter(active=True)
        if {g.name.strip().lower(), g.name_hi.strip().lower()} & names
    ]
    return found[0] if len(found) == 1 else None


@transaction.atomic
def link_imported_teams(actor: MemberProfile, category: EventCategory, game: TeamGame) -> int:
    """Give every team entry of the group that has no team page one in `game`.

    A team page of the same name in the game is reused when it is not entered here yet. Players
    who are only a name get a guest card (spec 010), so they can be picked for a playing XI; the
    entry's captain gets the game's captain role. Returns how many entries were linked.
    """
    if not runs_event(actor, category):
        raise TeamError("forbidden")
    if category.entry_type not in TEAM_TYPES:
        raise TeamError("not_team_group")
    if not game.active:
        raise TeamError("game_hidden")
    regs = list(
        EventRegistration.objects.filter(
            category=category,
            status__in=ACTIVE,
            team__isnull=False,
            team__lasting_team__isnull=True,
        )
        .select_related("team")
        .order_by("created_at")
    )
    if not regs:
        return 0
    taken = set(
        EventRegistration.objects.filter(
            category=category, status__in=ACTIVE, team__lasting_team__isnull=False
        ).values_list("team__lasting_team_id", flat=True)
    )
    same_name: dict[str, list[LastingTeam]] = {}
    for t in LastingTeam.objects.filter(game=game, active=True).order_by("created_at"):
        same_name.setdefault(t.name.strip().lower(), []).append(t)
    captain_code = _one_role(game)
    for reg in regs:
        entry_team = reg.team
        name = (entry_team.name or "").strip()[:120] or "Team"
        lasting = next((t for t in same_name.get(name.lower(), []) if t.pk not in taken), None)
        if lasting is None:
            lasting = LastingTeam.objects.create(
                game=game, name=name, name_hi=(entry_team.name_hi or "")[:120], created_by=actor
            )
        taken.add(lasting.pk)
        in_squad = {p.member_id: p for p in squad(lasting)}
        for tm in entry_team.members.all():
            if tm.member_id is None:
                guest = (tm.guest_name or "").strip()
                if not guest:
                    continue
                tm.member = create_guest_profile(full_name=guest[:150])
                tm.guest_name = ""
            roles = list(tm.roles or [])
            if captain_code and tm.member_id == entry_team.captain_member_id and not roles:
                roles = [captain_code]
            tm.roles = roles
            tm.role_label = _label(lasting, roles) or tm.role_label
            tm.save(update_fields=["member", "guest_name", "roles", "role_label"])
            player = in_squad.get(tm.member_id)
            if player is None:
                player = LastingTeamPlayer.objects.create(team=lasting, member_id=tm.member_id)
                in_squad[tm.member_id] = player
            if roles and not player.roles:
                hand_on(lasting, player, roles)
                player.roles = roles
                player.save(update_fields=["roles"])
        entry_team.lasting_team = lasting
        entry_team.save(update_fields=["lasting_team", "updated_at"])
        reg.version += 1
        reg.save(update_fields=["version", "updated_at"])
    record(
        actor,
        "team.link_imported",
        "category",
        category.pk,
        category.display_name,
        {"game": game.name, "entries": len(regs)},
    )
    return len(regs)


@transaction.atomic
def add_entry_player(
    actor: MemberProfile,
    registration: EventRegistration,
    *,
    member: MemberProfile | None = None,
    name: str = "",
    override_cap: bool = False,
    card_id: UUID | None = None,
) -> MemberProfile:
    """Add one player to a team entry, and to its team's squad: a new name gets a guest card
    (with ``card_id`` when a phone already gave the card its id offline)."""
    entry_team = registration.team
    lasting = entry_team.lasting_team if entry_team else None
    if lasting is None:
        raise TeamError("not_team_entry")
    category = registration.category
    _need(actor, category, lasting)
    if member is None:
        name = name.strip()
        if not name:
            raise TeamError("name_needed")
        member = create_guest_profile(full_name=name[:150], card_id=card_id)
    if entry_team.members.filter(member=member).exists():
        raise TeamError("already_in", value=member.full_name)
    current = [m.member for m in entry_team.members.select_related("member") if m.member_id]
    _check(
        category,
        lasting,
        [m.pk for m in current] + [member.pk],
        exclude_team=entry_team,
        forming=True,
    )
    _enforce_squad_caps(actor, category, lasting, [member], override_cap=override_cap)
    if not lasting.players.filter(member=member, left_at__isnull=True).exists():
        LastingTeamPlayer.objects.create(team=lasting, member=member)
    TeamMember.objects.create(team=entry_team, member=member)
    registration.version += 1
    registration.save(update_fields=["version", "updated_at"])
    record(
        actor,
        "team.entry_player_add",
        "team",
        lasting.pk,
        lasting.name,
        {"group": str(category.pk), "player": member.full_name},
    )
    return member


def _same(name: str) -> str:
    """Two spellings that differ only in spaces or capitals are one name."""
    return " ".join((name or "").split()).casefold()


def of_other_games(category: EventCategory) -> set[UUID]:
    """Team games that belong to another activity of this event: their teams do not play here. A
    team game named like no activity stays, because only a person knows where it belongs."""
    here = {g.pk for g in _games_named_like(category)}
    names = {
        n.strip().lower()
        for row in category.module.festival.modules.exclude(pk=category.module_id).values_list(
            "name", "name_hi"
        )
        for n in row
        if n and n.strip()
    }
    return {
        g.pk
        for g in TeamGame.objects.all()
        if g.pk not in here and {g.name.strip().lower(), g.name_hi.strip().lower()} & names
    }


@transaction.atomic
def add_entry_players(
    actor: MemberProfile, registration: EventRegistration, names: list[str]
) -> int:
    """Spec 065: a whole list of names at once. All of them are added, or none.

    Names that are in the team already are left out, so sending the list again after a lost
    answer does not make anybody twice.
    """
    # One list at a time for each entry, also when two phones send together.
    locked = (
        EventRegistration.objects.select_for_update(of=("self",))
        .select_related("category__module__festival", "team__lasting_team__game")
        .get(pk=registration.pk)
    )
    if locked.team is None or locked.team.lasting_team is None:
        raise TeamError("not_team_entry")
    _need(actor, locked.category, locked.team.lasting_team)
    have = set()
    for m in locked.team.members.select_related("member"):
        have.add(_same(m.display_name))
        if m.member is not None:
            have.add(_same(m.member.full_name_hi))
    added = 0
    for name in names:
        key = _same(name)
        if not key or key in have:
            continue
        have.add(key)
        add_entry_player(actor, locked, name=" ".join(name.split()))
        added += 1
    return added


# --- Spec 065: a team is entered by its name; its players come later ---------------------------


def _games_named_like(category: EventCategory) -> list[TeamGame]:
    names = {n.strip().lower() for n in (category.module.name, category.module.name_hi) if n}
    return [
        g
        for g in TeamGame.objects.order_by("display_order", "created_at")
        if {g.name.strip().lower(), g.name_hi.strip().lower()} & names
    ]


def needs_playing(category: EventCategory) -> bool:
    """Nobody has said yet how many of a team play here: asked with the first team."""
    return not category.playing and not _games_named_like(category)


def _game_of(actor: MemberProfile, category: EventCategory, playing: int | None) -> TeamGame:
    """The team game named like this activity. The first team of an activity makes it."""
    found = _games_named_like(category)
    active = [g for g in found if g.active]
    if active:
        return active[0]
    if found:
        raise TeamError("game_hidden")
    size = category.playing or playing
    if not size:
        raise TeamError("playing_needed")
    module = category.module
    game = TeamGame.objects.create(
        name=module.name,
        name_hi=module.name_hi,
        playing=size,
        squad_max=max(15, size + 4),
        roles=[
            {"code": "captain", "en": "Captain", "hi": "कप्तान", "one": True},
            {"code": "vice_captain", "en": "Vice-captain", "hi": "उप-कप्तान", "one": True},
        ],
    )
    record(actor, "team_game.create", "team_game", game.pk, str(game), {"playing": size})
    return game


@transaction.atomic
def add_teams_by_name(
    actor: MemberProfile,
    category: EventCategory,
    names: list[str],
    playing: int | None = None,
) -> tuple[int, list[str]]:
    """Enter teams that have only a name so far, each with its team page and no players.

    A name that is in the group already is left out and returned, so a repeated request makes no
    second team. A team page of the same name that is not entered here is used again.
    """
    if not runs_event(actor, category):
        raise TeamError("forbidden")
    if is_locked_for(actor, category.module.festival):
        raise TeamError(LOCKED)
    if category.entry_type != EventCategory.EntryType.TEAM:
        raise TeamError("not_team_group")
    wanted = [n for n in (" ".join(name.split())[:120] for name in names) if n]
    if not wanted:
        raise TeamError("name_needed")
    # Two people may send the same list in the same moment.
    Festival.objects.select_for_update().filter(pk=category.module.festival_id).first()
    game = _game_of(actor, category, playing)
    entered = EventRegistration.objects.filter(
        category=category, status__in=ACTIVE, team__isnull=False
    ).values_list("team__name", "team__name_hi", "team__lasting_team_id")
    have = {_same(n) for row in entered for n in row[:2] if n}
    taken = {row[2] for row in entered if row[2]}
    pages: dict[str, LastingTeam] = {}
    for page in LastingTeam.objects.filter(game=game, active=True).order_by("created_at"):
        if page.pk not in taken:
            pages.setdefault(_same(page.name), page)
    now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    added: list[str] = []
    skipped: list[str] = []
    for name in wanted:
        key = _same(name)
        if key in have:
            skipped.append(name)
            continue
        have.add(key)
        lasting = pages.get(key) or LastingTeam.objects.create(
            game=game, name=name, created_by=actor
        )
        team = Team.objects.create(
            category=category, name=name, name_hi=lasting.name_hi, lasting_team=lasting
        )
        EventRegistration.objects.create(
            category=category,
            team=team,
            registered_by=actor,
            version=1,
            field_updated_at={"status": now},
        )
        added.append(name)
    if added:
        record(
            actor,
            "team.enter_by_name",
            "category",
            category.pk,
            category.display_name,
            {"teams": added},
        )
    return len(added), skipped


class TeamEntryPlayerSyncHandler:
    """Spec 031 FR-005: a player added by name on a phone with no internet.

    The phone gives the new card its id (the entity id), so the playing XI and the balls saved
    after it already point at the right person. It only ever creates: there is nothing to merge.
    The rules are those of ``add_entry_player``; a refusal's detail is the ``TeamError`` code.
    """

    entity_type = "TeamEntryPlayer"

    def get_instance(self, entity_id: UUID) -> None:
        return None

    def _registration(self, payload: dict[str, Any]) -> EventRegistration:
        try:
            found = (
                EventRegistration.objects.select_related(
                    "category__module__festival", "team__lasting_team__game"
                )
                .filter(pk=payload.get("registration_id"), status__in=ACTIVE)
                .first()
            )
        except (ValueError, TypeError, ValidationError):
            found = None
        if found is None or found.team is None or found.team.lasting_team is None:
            raise ForbiddenSyncError("not_team_entry")
        return found

    def check_permission(self, actor: MemberProfile, instance: None, payload: dict) -> None:
        registration = self._registration(payload)
        try:
            _need(actor, registration.category, registration.team.lasting_team)
        except TeamError as exc:
            raise ForbiddenSyncError(exc.code) from exc

    def create_instance(
        self,
        entity_id: UUID,
        payload: dict[str, Any],
        field_timestamps: dict[str, str],
        actor: MemberProfile | None = None,
    ) -> MemberProfile:
        registration = self._registration(payload)
        card = MemberProfile.objects.filter(pk=entity_id).first()
        if card is not None:
            # Sent again under a new mutation id: done already. Any other card can't be used.
            if registration.team.members.filter(member=card).exists():
                return card
            raise InvalidSyncPayloadError("invalid_payload")
        try:
            return add_entry_player(
                actor, registration, name=str(payload.get("name") or ""), card_id=entity_id
            )
        except TeamError as exc:
            raise InvalidSyncPayloadError(exc.code) from exc
        except ValidationError as exc:
            raise InvalidSyncPayloadError("invalid_payload") from exc
