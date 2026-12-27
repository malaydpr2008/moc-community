"""Spec 033 FR-024: remember what an uploaded sheet added, and take it back when it was wrong."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Exists, F, Model, OuterRef, Q, QuerySet
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException

from accounts.models import GuardianLink, MemberProfile, RoleAssignment, VolunteerWork
from core.history import record
from events.models import (
    ActivityModule,
    CategoryPodium,
    DirectPodiumHeat,
    Draw,
    EventAward,
    EventCategory,
    EventRegistration,
    Festival,
    IdentityClaimRequest,
    LastingTeam,
    LastingTeamPlayer,
    Match,
    PerformanceEntry,
    PhotoStop,
    RegistrationEditSuggestion,
    RegistrationImport,
    RegistrationRequest,
    TalentNomination,
    Team,
    TeamMember,
    VolunteerRequest,
)
from events.services.files.undo import More, how_many_changes, undo_more
from events.services.final_lists import need_unlocked

WITHDRAWN = EventRegistration.Status.WITHDRAWN
# Of a person everybody may see only these: a log keeps no other old value.
SEEN_BY_ALL = {"full_name", "full_name_hi", "village_unit", "village_unit_hi"}
# What a file brings in and what counts its own changes.
_COUNTED = (EventRegistration, EventCategory, ActivityModule, MemberProfile)


def _left_by_uploads(festival: Festival) -> dict[str, int]:
    """Everything the uploads of this event look at when they are taken back → its version now."""
    ids: set[str] = set()
    for log in festival.registration_imports.all():
        more = log.more or {}
        counted = (more.get(what, []) for what in ("games", "groups", "filled"))
        for rows in (log.entries, log.revived, log.replaced, *counted):
            ids.update(row["id"] for row in rows)
    return _versions(ids)


def _of_uploads(festival: Festival) -> dict[str, set[str]]:
    """For each upload the games, groups, teams and entries it made or changed."""
    logs = list(festival.registration_imports.all())

    def places(log: RegistrationImport) -> set[str]:
        rows = (row for what in ("roles", "named") for row in (log.more or {}).get(what, []))
        return {*log.players, *(row["id"] for row in rows)}

    teams = dict(
        TeamMember.objects.filter(pk__in=set().union(*map(places, logs))).values_list("pk", "team")
    )
    found = {}
    for log in logs:
        more = log.more or {}
        made = (log.entries, log.revived, log.replaced, more.get("games"), more.get("groups"))
        ids = {row["id"] for rows in (*made, more.get("before")) for row in rows or []}
        ids |= {row["team"] for what in ("out", "captains") for row in more.get(what, [])}
        ids |= {str(teams[UUID(pk)]) for pk in places(log) if UUID(pk) in teams}
        found[str(log.pk)] = ids
    return found


def _versions(ids: Collection[str]) -> dict[str, int]:
    found: dict[str, int] = {}
    for model in _COUNTED if ids else ():
        for pk, version in model._default_manager.filter(pk__in=ids).values_list("pk", "version"):
            found[str(pk)] = version
    return found


def _steps_since(before: dict[str, int]) -> list[list[Any]]:
    now = _versions(before)
    return [[pk, was, now[pk]] for pk, was in before.items() if now.get(pk, was) != was]


class LaterFirst(APIException):
    """Uploads that build on each other go back from the newest to the oldest. In any other order
    something of one of them would be left, and nobody would know."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "later_first"

    def __init__(self) -> None:
        super().__init__({"code": self.default_code, "detail": self.default_code})


class _Uploads:
    """All uploads of an event, the newest first, and what of each is still there. Names also go
    one by one, or all at once (spec 077): then nothing of an upload may be left to take back."""

    def __init__(self, festival: Festival) -> None:
        self.logs = list(festival.registration_imports.select_related("made_by"))
        mores = [log.more or {} for log in self.logs]

        def named(*keys: str, of: str = "id") -> set[str]:
            rows = (row for more in mores for key in keys for row in more.get(key, []))
            return {row if isinstance(row, str) else row[of] for row in rows}

        people = named("filled") | named("dropped", of="member")
        people.update(*(log.people for log in self.logs))
        pages = named("pages") | named("before") | named("dropped", of="team")
        inside = {"category__module__festival": festival}
        entries = EventRegistration.objects.filter(**inside).values_list("pk", "status")
        self.off = {str(pk) for pk, status in entries if status == WITHDRAWN}
        self.here = {str(pk) for pk, _status in entries}
        for rows in (
            festival.modules.all(),
            EventCategory.objects.filter(module__festival=festival),
            Team.objects.filter(**inside),
            TeamMember.objects.filter(team__category__module__festival=festival),
            MemberProfile.objects.filter(pk__in=people, deleted_at__isnull=True),
            LastingTeam.objects.filter(pk__in=pages),
            LastingTeamPlayer.objects.filter(pk__in=named("squad", "squad_roles")),
            LastingTeamPlayer.objects.filter(pk__in=named("left_squad"), left_at__isnull=False),
        ):
            self.here.update(map(str, rows.values_list("pk", flat=True)))
        self.gone = {x.pk for x in self.logs if not any(self.did(x, still=True).values())}

    def did(self, log: RegistrationImport, *, still: bool = False) -> dict[str, int]:
        """How much it added and changed. ``still``: how much of that there is now."""
        more = log.more or {}

        def there(row: Any, *keys: str) -> bool:
            return all((row if isinstance(row, str) else row[k]) in self.here for k in keys)

        def rows(found: Iterable[Any], *keys: str) -> list[Any]:
            return [row for row in found if not still or there(row, *(keys or ("id",)))]

        def of(what: str, *keys: str) -> list[Any]:
            return rows(more.get(what, []), *keys)

        changes = {what: of(what) for what in ("roles", "before", "named", "filled")}
        changes |= {what: of(what, "team") for what in ("captains", "out")}
        # An entry that was off the list, and one that went off it for a new pair.
        revived = [r for r in rows(log.revived) if not still or r["id"] not in self.off]
        replaced = [r for r in rows(log.replaced) if not still or r["id"] in self.off]
        squads = [*of("squad"), *of("squad_roles"), *of("left_squad")]
        return {
            "entries": len(rows(log.entries)) + len(revived),
            "team_players": len(rows(log.players)),
            "people": len(rows(log.people)),
            "games": len(of("games")),
            "groups": len(of("groups")),
            "pages": len(of("pages")),
            "squads": len(squads) + len(of("dropped", "team", "member")),
            "changed": how_many_changes(changes) + len(replaced),
        }

    def waits_for(self, log: RegistrationImport) -> UUID | None:
        """The newest upload that names or changes something of this one and is still there."""
        for later in self.logs:
            on = (later.more or {}).get("on", [])
            if later.undone_at is None and later.pk not in self.gone and str(log.pk) in on:
                return later.pk
        return None


class _Steps:
    """Uploads build on each other. What a later one changed has another version, also when that
    one was taken back and everything is as before. Each writes down from which version to which it
    went, so that only what somebody changed by hand counts as changed."""

    def __init__(self, uploads: _Uploads) -> None:
        self.back: dict[tuple[str, int], int] = {}
        self.later: set[tuple[str, int]] = set()
        for log in uploads.logs:
            over = log.undone_at is not None or log.pk in uploads.gone
            for pk, was, now in (log.more or {}).get("steps", []):
                if over:
                    self.back[pk, was] = now
                else:
                    self.later.add((pk, was))

    def why(self, row: dict[str, Any], version: int) -> str:
        """Why the thing is not as the upload left it. Empty: it still is."""
        at = (row["id"], row["version"])
        while at in self.back:
            at = (at[0], self.back[at])
        if at[1] == version:
            return ""
        return "later" if at in self.later else "changed"


@dataclass
class AddedByImport:
    """Filled in where each thing is made, so a sign-up at the same moment is never included."""

    entries: list[UUID] = field(default_factory=list)
    revived: list[UUID] = field(default_factory=list)
    players: list[UUID] = field(default_factory=list)
    people: list[UUID] = field(default_factory=list)
    # Single entry → the status it had before it was withdrawn, and the new pair it went into.
    status_before: dict[UUID, str] = field(default_factory=dict)
    pair_of: dict[UUID, UUID] = field(default_factory=dict)
    # Everything else a file does (spec 076), by kind.
    more: dict[str, list[Any]] = field(default_factory=dict)
    # Entries and teams of the site that the file names, also when it changes nothing about them.
    speaks_of: set[UUID] = field(default_factory=set)
    # The games it is about: ten pasted lists have no name to tell them apart.
    games: list[ActivityModule] = field(default_factory=list)
    # What earlier uploads left, before this one.
    before: dict[str, int] = field(default_factory=dict)
    earlier: dict[str, set[str]] = field(default_factory=dict)

    def look(self, festival: Festival) -> None:
        """To be called before anything is saved."""
        self.before = _left_by_uploads(festival)
        self.earlier = _of_uploads(festival)

    def note(self, what: str, value: Any) -> None:
        self.more.setdefault(what, []).append(value)

    def card_changed(self, card: Any, version: int, was: More, now: More) -> None:
        """For a card that was there before the file: which of its details are different since."""
        other = [f for f in was if was[f] != now[f]]
        if not other:
            return
        empty = [f for f in other if was[f] in (None, "")]
        seen = {f: was[f] for f in other if f in SEEN_BY_ALL and f not in empty}
        lost = [f for f in other if f not in empty and f not in seen]
        row = {"id": str(card), "version": version, "fields": empty, "was": seen, "lost": lost}
        self.note("filled", row)

    def save(
        self, festival: Festival, *, actor: MemberProfile | None, file_name: str
    ) -> RegistrationImport | None:
        if not (self.entries or self.revived or self.players or self.people or self.more):
            return None
        if steps := _steps_since(self.before):
            self.more["steps"] = steps
        mine = {str(pk) for pk in (*self.speaks_of, *self.entries, *self.revived, *self.pair_of)}
        mine |= {row["id"] for row in self.more.get("before", [])}
        if on := [pk for pk, ids in self.earlier.items() if ids & mine]:
            self.more["on"] = on
        if self.games:
            self.more["about"] = [{"name": g.name, "name_hi": g.name_hi} for g in self.games]
        new = set(self.entries)
        pair_of = {k: v for k, v in self.pair_of.items() if k not in new}
        versions = dict(
            EventRegistration.objects.filter(
                pk__in=[*self.entries, *self.revived, *pair_of]
            ).values_list("pk", "version")
        )

        def seen(ids: Any) -> list[dict[str, Any]]:
            return [{"id": str(i), "version": versions[i]} for i in ids if i in versions]

        return RegistrationImport.objects.create(
            festival=festival,
            file_name=file_name[:120],
            made_by=actor,
            entries=seen(self.entries),
            revived=seen(i for i in dict.fromkeys(self.revived) if i not in new),
            replaced=[
                {**row, "status": self.status_before[UUID(row["id"])], "pair": str(pair_of[k])}
                for k in pair_of
                for row in seen([k])
            ],
            players=[str(i) for i in self.players],
            people=[str(i) for i in self.people],
            more=self.more,
        )


# What hangs on the card of a person. A role counts before it begins and when it is over, and
# points of a volunteer are never lost.
_ON_A_CARD = (
    (EventRegistration.objects, "member"),
    (TeamMember.objects, "member"),
    (LastingTeamPlayer.objects, "member"),
    (RoleAssignment.everything, "member"),
    (VolunteerWork.objects, "member"),
    (VolunteerRequest.objects, "member"),
    (EventAward.objects, "member"),
    (PhotoStop.objects, "member"),
    (TalentNomination.objects, "linked_member"),
    (RegistrationRequest.objects, "matched_member"),
    (RegistrationEditSuggestion.objects, "target_member"),
    (IdentityClaimRequest.objects, "target_guest"),
)


def busy(people: Iterable[UUID], leaving: Mapping[type[Model], Q] | None = None) -> set[UUID]:
    """Whose card something still hangs on: an entry, a place in a team, a role, a wish.

    ``leaving``: rows that are about to go themselves, so they hold no card back."""
    ids, found = list(people), set()
    for rows, who in _ON_A_CARD:
        there = rows.filter(**{f"{who}__in": ids})
        if leaving and there.model in leaving:
            there = there.exclude(leaving[there.model])
        found.update(there.values_list(who, flat=True))
    return found


def unclaimed_cards() -> QuerySet[MemberProfile]:
    """Cards that no account stands behind. A child of a signed-up parent has one (ADR 0018)."""
    return MemberProfile.objects.filter(
        deleted_at__isnull=True,
        is_guest_profile=True,
        user__isnull=True,
        linked_guardians__isnull=True,
    )


def drop_unused_cards(people: Iterable[UUID]) -> list[UUID]:
    """Hide the cards nobody has claimed and nothing uses any more."""
    ids = set(people)
    if not ids:
        return []
    found = list(unclaimed_cards().filter(pk__in=ids - busy(ids)).values_list("pk", flat=True))
    now = timezone.now()
    MemberProfile.objects.filter(pk__in=found).update(
        deleted_at=now, claim_code=None, version=F("version") + 1, updated_at=now
    )
    return found


class _InUse:
    """Everything that makes an entry unsafe to take back, read once for the whole event.

    Kept as text, as in a draw: a place there can also be a bye or empty."""

    def __init__(self, festival: Festival) -> None:
        self.drawn: set[str] = set()
        for sides in Match.objects.filter(category__module__festival=festival).values_list(
            "side_a_registration_id", "side_b_registration_id", "winner_registration_id"
        ):
            self.drawn.update(map(str, sides))
        for slots in Draw.objects.filter(
            category__module__festival=festival, state=Draw.State.LOCKED
        ).values_list("slots", flat=True):
            self.drawn.update(map(str, slots or []))

        self.placed: set[str] = set()
        for model in (PerformanceEntry, CategoryPodium):
            rows = model.objects.filter(category__module__festival=festival)
            self.placed.update(map(str, rows.values_list("registration_id", flat=True)))
        for ids in DirectPodiumHeat.objects.filter(category__module__festival=festival).values_list(
            "participant_registration_ids", flat=True
        ):
            self.placed.update(map(str, ids or []))

    def why(self, reg: EventRegistration) -> str:
        if str(reg.pk) in self.drawn:
            return "drawn"
        if str(reg.pk) in self.placed:
            return "placed"
        return ""


def _set_status(reg: EventRegistration, status: str) -> None:
    now = timezone.now().isoformat()
    reg.status = status
    reg.field_updated_at = {**(reg.field_updated_at or {}), "status": now}
    reg.version += 1
    reg.save(update_fields=["status", "field_updated_at", "version", "updated_at"])


def _remove(regs: list[EventRegistration], draws: list[Draw]) -> None:
    """Like ``draws.remove_registration`` for many at once; the caller checked they are free."""
    ids = {str(r.pk) for r in regs}
    for draw in draws:
        if draw.state == Draw.State.DRAFT and ids.intersection(draw.slots or []):
            draw.slots = [None if s in ids else s for s in draw.slots]
            draw.version += 1
            draw.save(update_fields=["slots", "version", "updated_at"])
    EventRegistration.objects.filter(pk__in=[r.pk for r in regs]).delete()
    teams = {r.team_id for r in regs if r.team_id is not None}
    teams -= set(EventRegistration.objects.filter(team__in=teams).values_list("team", flat=True))
    Team.objects.filter(pk__in=teams).delete()


def past_imports(festival: Festival) -> list[dict[str, Any]]:
    """Every file of this event, the newest first."""
    uploads = _Uploads(festival)
    return [
        {
            "id": log.id,
            "file_name": log.file_name,
            "made_at": log.made_at,
            "made_by": log.made_by.full_name if log.made_by is not None else "",
            "about": (log.more or {}).get("about", []),
            **uploads.did(log),
            "still": uploads.did(log, still=True),
            "undone_at": log.undone_at,
            "waits_for": uploads.waits_for(log),
        }
        for log in uploads.logs
    ]


@transaction.atomic
def undo_import(
    festival: Festival, import_id: UUID, *, actor: MemberProfile | None
) -> dict[str, Any]:
    """Take back what the sheet added. Anything already used since then stays, with the reason."""
    need_unlocked(actor, festival)
    # Not while somebody saves the next file, which may build on this one.
    Festival.objects.select_for_update().filter(pk=festival.pk).first()
    log = RegistrationImport.objects.select_for_update().get(pk=import_id, festival=festival)
    uploads = _Uploads(festival)
    if uploads.waits_for(log) is not None:
        raise LaterFirst
    # Held to the end, so no draw can be locked with an entry that is being taken back.
    draws = list(Draw.objects.select_for_update().filter(category__module__festival=festival))
    in_use, steps, before = _InUse(festival), _Steps(uploads), _left_by_uploads(festival)
    regs = {
        str(r.pk): r
        for r in EventRegistration.objects.select_for_update(of=("self",))
        .filter(pk__in=[row["id"] for row in [*log.entries, *log.revived, *log.replaced]])
        .select_related("category__module__festival", "member", "team")
        .prefetch_related("team__members")
    }
    kept: list[dict[str, str]] = []
    removed = 0

    def keep(name: str, reg: EventRegistration, reason: str) -> None:
        module, group = reg.category.module, reg.category
        kept.append(
            {
                "name": name,
                "game": module.name,
                "game_hi": module.name_hi,
                "group": group.name,
                "group_hi": group.name_hi,
                "reason": reason,
            }
        )

    def keep_thing(name: str, game: Any, group: Any, reason: str) -> None:
        kept.append(
            {
                "name": name,
                "game": game.name if game is not None else "",
                "game_hi": game.name_hi if game is not None else "",
                "group": group.name if group is not None else "",
                "group_hi": group.name_hi if group is not None else "",
                "reason": reason,
            }
        )

    left_entries, gone = [], set()
    going: list[EventRegistration] = []
    for row in log.entries:
        reg = regs.get(row["id"])
        if reg is None:
            gone.add(row["id"])
            continue
        reason = in_use.why(reg) or steps.why(row, reg.version)
        if reason:
            keep(reg.display_name, reg, reason)
            left_entries.append(row)
        else:
            gone.add(row["id"])
            going.append(reg)
            removed += 1
    _remove(going, draws)

    left_revived = []
    for row in log.revived:
        reg = regs.get(row["id"])
        if reg is None or reg.status == WITHDRAWN:
            continue
        reason = in_use.why(reg) or steps.why(row, reg.version)
        if reason:
            keep(reg.display_name, reg, reason)
            left_revived.append(row)
        else:
            _set_status(reg, WITHDRAWN)
            removed += 1

    restored, left_replaced = 0, []
    for row in log.replaced:
        reg = regs.get(row["id"])
        if row["pair"] not in gone:
            left_replaced.append(row)
        elif reg is not None and reg.status == WITHDRAWN and not steps.why(row, reg.version):
            _set_status(reg, row["status"])
            restored += 1

    # A team that stays keeps its players; it is named once, not with each of them.
    said = {regs[row["id"]].team_id for row in [*left_entries, *left_revived]}
    staying = said - {None}
    left_players = []
    # Also names that were typed on the site and got their card from the file.
    named = [row["id"] for row in (log.more or {}).get("named", [])]
    places = TeamMember.objects.filter(pk__in=[*log.players, *named])
    places = places.select_related("member", "team").order_by(
        "team__name", "member__full_name", "pk"
    )
    for place in places:
        new = str(place.pk) in log.players
        entries = list(
            EventRegistration.objects.filter(team=place.team).select_related("category__module")
        )
        used = next(
            ((reg, why) for reg in entries if (why := in_use.why(reg))),
            None,
        )
        if used is not None or place.team_id in said:
            if used is not None and place.team_id not in said:
                keep(place.member.full_name if place.member else place.guest_name, *used)
            if new:
                left_players.append(str(place.pk))
            staying.add(place.team_id)
            continue
        if not new:
            continue  # It stays in the team, as a name: undo_more.
        if place.team.captain_member_id == place.member_id:
            place.team.captain_member = None
            place.team.save(update_fields=["captain_member"])
        place.delete()
        for reg in entries:
            reg.version += 1
            reg.save(update_fields=["version", "updated_at"])
        removed += 1

    more, taken_back = undo_more(log, keep_thing, staying, steps.why)
    dropped = {str(pk) for pk in drop_unused_cards(UUID(p) for p in log.people)}
    # Who stays with an entry or a team was named with it.
    named = {regs[row["id"]].member_id for row in [*left_entries, *left_revived]}
    named |= set(TeamMember.objects.filter(team__in=staying).values_list("member", flat=True))
    left_people = []
    for person in (
        MemberProfile.objects.filter(pk__in=set(log.people) - dropped, deleted_at__isnull=True)
        .annotate(of_a_family=Exists(GuardianLink.objects.filter(child=OuterRef("pk"))))
        .order_by("full_name", "pk")
    ):
        if person.pk not in named:
            keep_thing(person.full_name, None, None, "elsewhere")
        # The card of somebody who has signed in, or of their child, is never taken away.
        if person.user_id is None and person.is_guest_profile and not person.of_a_family:
            left_people.append(str(person.pk))

    if since := [*(log.more or {}).get("steps", []), *_steps_since(before)]:
        more["steps"] = since
    if about := (log.more or {}).get("about"):
        more["about"] = about
    log.entries, log.revived, log.replaced = left_entries, left_revived, left_replaced
    log.players, log.people, log.more = left_players, left_people, more
    log.undone_by, log.undone_at = actor, timezone.now()
    log.save()
    result = {
        "removed": removed,
        "people_removed": len(dropped),
        "restored": restored,
        "kept": kept,
        **taken_back,
    }
    record(
        actor,
        "festival.registrations_import_undone",
        "festival",
        festival.pk,
        festival.display_title,
        {**result, "kept": len(kept)},
    )
    return result
