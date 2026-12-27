"""Spec 076: taking back what a file did besides entries and people.

Every step looks whether the thing is still as the file left it. What somebody changed since then
stays, and what is in use stays with a reason. A team that is in use stays whole, as the file left
it: with its new players and without those who went out for them.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Collection, Iterable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from django.db.models import F, Q
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.guests import generate_claim_code
from events.models import (
    ActivityModule,
    CategoryPodium,
    DirectPodiumHeat,
    Draw,
    EventCategory,
    EventFeedbackNote,
    EventNotice,
    EventRegistration,
    LastingTeam,
    LastingTeamPlayer,
    Match,
    NewsPost,
    PerformanceEntry,
    PhotoStop,
    RegistrationImport,
    RegistrationRequest,
    ScheduleBlock,
    ScheduleTrack,
    ScoringRequest,
    Team,
    TeamMember,
)
from events.services.team_entries import touch_entries

# name, game, group, reason
Keep = Callable[[str, Any, Any, str], None]
# the row of the log, the version now → why it is not as the file left it
Why = Callable[[dict[str, Any], int], str]
More = dict[str, list[Any]]
_MODELS: dict[str, Any] = {
    "game": ActivityModule,
    "group": EventCategory,
    "team": Team,
    "page": LastingTeam,
    "entry": EventRegistration,
}


def plain(value: Any) -> Any:
    """As it stands in the log: the same moment always in the same words."""
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat()
    return value.isoformat() if hasattr(value, "isoformat") else value


# Only staff see these, and they may hold a phone number: the log never gets their words.
_FOR_STAFF = ("notes", "requested_partner_name")


def as_before(what: str, pk: Any, was: More, now: More) -> dict[str, Any]:
    """The row of the log for a thing that was there and is different since."""
    old = {f: None if f in _FOR_STAFF and value else value for f, value in was.items()}
    return {"what": what, "id": str(pk), "values": old, "now": {f: _seen(f, now[f]) for f in now}}


def _seen(name: str, value: Any) -> Any:
    """To see later whether somebody changed it again. Of what only staff see, just its print."""
    if name in _FOR_STAFF:
        return hashlib.sha256(str(value).encode()).hexdigest()[:16]
    return plain(value)


def how_many_changes(more: More) -> int:
    """What was there before the file and is different since: a rule, a player who went out, a
    captain, the empty places of a card. A new captain is a new role as well: one change."""
    roles = max(len(more.get("roles", [])), len(more.get("captains", [])))
    return roles + sum(len(more.get(what, [])) for what in ("before", "out", "named", "filled"))


def undo_more(
    log: RegistrationImport, keep: Keep, staying: set[Any], why: Why
) -> tuple[More, dict[str, int]]:
    """``staying``: teams that are in use by now and remain as the file left them.

    Returns what could not be taken back, and how much was."""
    more, left = log.more or {}, {}
    done = {"games": 0, "groups": 0, "put_back": 0}
    touched: set[Any] = set()
    stays = _with_page_and_entries(staying)
    done["put_back"] += _back_into_teams(more, left, stays, touched)
    done["put_back"] += _roles_as_before(more, left, keep, stays, touched)
    done["put_back"] += _only_names_again(more, left, stays, touched)
    touch_entries(*touched)
    _squads(log, more, left)
    done["put_back"] += _values_as_before(more, left, keep, stays)
    for what in ("roles", "squad_roles", "before"):
        left.get(what, []).reverse()  # in the order of the log again
    _groups_and_games(more, left, keep, done, why)
    _pages(more, left, keep, stays)
    done["put_back"] += _details_as_before(more, left, keep, why)
    return left, done


def _with_page_and_entries(teams: set[Any]) -> set[str]:
    pages = Team.objects.filter(pk__in=teams, lasting_team__isnull=False)
    entries = EventRegistration.objects.filter(team__in=teams)
    ids = {
        *teams,
        *pages.values_list("lasting_team", flat=True),
        *entries.values_list("pk", flat=True),
    }
    return {str(pk) for pk in ids}


def _stay(left: More, what: str, rows: Iterable[Any]) -> None:
    if found := list(rows):
        left.setdefault(what, []).extend(found)


def _back_into_teams(more: More, left: More, stays: set[str], touched: set[Any]) -> int:
    """People the file took out are in their teams again, and in the squads of those teams."""
    out = more.get("out", [])
    _stay(left, "out", (row for row in out if row["team"] in stays))
    teams = {str(team.pk): team for team in Team.objects.filter(pk__in=[r["team"] for r in out])}
    going = [row for row in out if row["team"] in teams and row["team"] not in stays]
    # A card, a place in a squad: it goes back with its person, or it waits with the person.
    waiting = {row["member"] for row in out if row["team"] in stays}
    waiting -= {row["member"] for row in going}
    cards = more.get("cards", [])
    _stay(left, "cards", (pk for pk in cards if pk in waiting))
    _stay(left, "dropped", (r for r in more.get("dropped", []) if r["member"] in waiting))
    back = 0
    for pk in {row["member"] for row in going}.intersection(cards):
        MemberProfile.objects.filter(pk=pk, deleted_at__isnull=False, user__isnull=True).update(
            deleted_at=None,
            claim_code=generate_claim_code(),
            version=F("version") + 1,
            updated_at=timezone.now(),
        )
    for row in going:
        team = teams[row["team"]]
        person, name = None, row["name"]
        if row["member"]:
            person = MemberProfile.objects.filter(pk=row["member"], deleted_at__isnull=True).first()
            if person is None:
                continue
        same = {"member": person} if person is not None else {"member": None, "guest_name": name}
        if team.members.filter(**same).exists():
            continue
        # The same row again: the file that once brought this person into the team knows it.
        same |= {"pk": row["place"], "roles": row["roles"], "role_label": row["label"]}
        TeamMember.objects.create(team=team, **same)
        if row["captain"] and team.captain_member_id is None:
            team.captain_member = person
            team.save(update_fields=["captain_member", "updated_at"])
        touched.add(team.pk)
        back += 1
    for row in more.get("dropped", []):
        if row["member"] in waiting:
            continue
        page = LastingTeam.objects.filter(pk=row["team"]).first()
        person = MemberProfile.objects.filter(pk=row["member"], deleted_at__isnull=True).first()
        if page is not None and person is not None and not _in_squad(page.pk, person.pk):
            LastingTeamPlayer.objects.create(
                pk=row["place"], team=page, member=person, roles=row["roles"]
            )
    for spot in LastingTeamPlayer.objects.filter(
        pk__in=more.get("left_squad", []), left_at__isnull=False
    ):
        if str(spot.member_id) in waiting:
            _stay(left, "left_squad", [str(spot.pk)])
        elif not _in_squad(spot.team_id, spot.member_id):
            spot.left_at = None
            spot.save(update_fields=["left_at"])
    return back


def _in_squad(page: Any, person: Any) -> bool:
    return LastingTeamPlayer.objects.filter(team=page, member=person, left_at=None).exists()


def _roles_as_before(more: More, left: More, keep: Keep, stays: set[str], touched: set[Any]) -> int:
    back = {"roles": 0, "squad_roles": 0, "captains": 0}
    by_hand: set[str] = set()
    for kind, model in (("roles", TeamMember), ("squad_roles", LastingTeamPlayer)):
        # A team in two groups has one squad: its captain can have changed twice in one file.
        for row in reversed(more.get(kind, [])):  # The last change goes first.
            place = model.objects.filter(pk=row["id"]).first()
            if place is None:
                continue
            if str(place.team_id) in stays:
                _stay(left, kind, [row])
                continue
            if (has := list(place.roles or [])) != row["now"]:
                if kind == "roles" and has != row["roles"]:
                    by_hand.add(str(place.team_id))
                continue
            place.roles = row["roles"]
            if "label" in row:
                place.role_label = row["label"]
                touched.add(place.team_id)
            place.save()
            back[kind] += 1
    captains = more.get("captains", [])
    _stay(left, "captains", (row for row in captains if row["team"] in stays))
    # The card of the captain from before may be gone: it was joined with another one.
    cards = {
        str(pk)
        for pk in MemberProfile.objects.filter(
            pk__in=[row["member"] for row in captains if row["member"]], deleted_at__isnull=True
        ).values_list("pk", flat=True)
    }
    for row in captains:
        if row["team"] in stays:
            continue
        # The new captain may have left the team a moment ago, with this undo.
        if Team.objects.filter(
            Q(captain_member=row["now"]) | Q(captain_member=None), pk=row["team"]
        ).update(captain_member=row["member"] if row["member"] in cards else None):
            touched.add(UUID(row["team"]))
            back["captains"] += 1
        else:
            by_hand.add(row["team"])
    for team in Team.objects.filter(pk__in=by_hand).select_related("category__module"):
        was = next((row["member"] for row in captains if row["team"] == str(team.pk)), None)
        if was is None or was != str(team.captain_member_id or ""):
            keep(team.name, team.category.module, team.category, "changed")
    return max(back["roles"], back["captains"])


def _only_names_again(more: More, left: More, stays: set[str], touched: set[Any]) -> int:
    """A name that somebody had typed on the site, before the file gave it a card."""
    back = 0
    for row in more.get("named", []):
        place = TeamMember.objects.select_related("team").filter(pk=row["id"]).first()
        if place is None or str(place.member_id) != row["member"]:
            continue
        if str(place.team_id) in stays:
            _stay(left, "named", [row])
            continue
        if place.team.captain_member_id == place.member_id:
            place.team.captain_member = None
            place.team.save(update_fields=["captain_member", "updated_at"])
        place.member, place.guest_name = None, row["name"]
        place.save(update_fields=["member", "guest_name"])
        touched.add(place.team_id)
        back += 1
    return back


def _squads(log: RegistrationImport, more: More, left: More) -> None:
    # Who plays for the same team elsewhere needs the place, but not for an event of last year.
    counts = Q(team__category__module__festival=log.festival_id) | Q(
        team__created_at__gt=log.made_at
    )
    for spot in LastingTeamPlayer.objects.filter(pk__in=more.get("squad", [])):
        plays = TeamMember.objects.filter(team__lasting_team=spot.team_id, member=spot.member_id)
        if plays.filter(counts).exists():
            _stay(left, "squad", [str(spot.pk)])
        else:
            spot.delete()


def _values_as_before(more: More, left: More, keep: Keep, stays: set[str]) -> int:
    back = 0
    # Who takes part cannot change below entries that are there.
    entered = _entered([r["id"] for r in more.get("before", []) if "entry_type" in r["values"]])
    for row in reversed(more.get("before", [])):  # The last change goes first.
        if row["id"] in stays:
            _stay(left, "before", [row])
            continue
        thing = _MODELS[row["what"]].objects.select_for_update().filter(pk=row["id"]).first()
        if thing is None:
            continue
        values = dict(row["values"])
        blocks = values.pop("source_modules", None)
        if row["id"] in entered:
            keep(thing.name, thing.module, thing, "used")
            _stay(left, "before", [row])
            continue
        fields = [f for f in values if _seen(f, getattr(thing, f)) == row["now"].get(f)]
        if any(
            values[f] is None or plain(getattr(thing, f)) != values[f]
            for f in values.keys() - {*fields}
        ):
            game, group = _where(row["what"], thing)
            name = thing.display_name if row["what"] == "entry" else thing.name
            keep(name, game, group, "changed")
        if any(f in _FOR_STAFF and values[f] is None for f in fields):
            fields = [f for f in fields if f not in _FOR_STAFF]
            keep(thing.display_name, thing.category.module, thing.category, "note")
        if not fields:
            continue
        for name in fields:
            setattr(thing, name, thing._meta.get_field(name).to_python(values[name]))
        if blocks is not None:
            thing.source_modules.set(blocks)
        if hasattr(thing, "version"):
            thing.version += 1
        thing.save()
        if row["what"] == "team":
            touch_entries(thing)
        back += 1
    return back


def _where(what: str, thing: Any) -> tuple[Any, Any]:
    """The game and the group in which a thing of the log stands."""
    if what in ("entry", "team"):
        return thing.category.module, thing.category
    if what == "group":
        return thing.module, thing
    return (thing, None) if what == "game" else (None, None)


def _named(ids: Collection[Any], *places: tuple[Any, str]) -> set[str]:
    """Those of ``ids`` that a row in one of these tables names."""
    found: set[Any] = set()
    if ids:
        for rows, where in places:
            found.update(rows.filter(**{f"{where}__in": ids}).values_list(where, flat=True))
    return {str(pk) for pk in found}


def _entered(ids: Collection[str]) -> set[str]:
    """Groups with an entry, a match or a result, or with an entry that waits for staff."""
    found = _named(
        ids,
        (EventRegistration.objects, "category"),
        (Match.objects, "category"),
        (Draw.objects.filter(state=Draw.State.LOCKED), "category"),
        (PerformanceEntry.objects, "category"),
        (CategoryPodium.objects, "category"),
        (DirectPodiumHeat.objects, "category"),
    )
    if ids:
        asked = RegistrationRequest.objects.filter(festival__modules__categories__in=ids)
        for items in asked.distinct().values_list("items", flat=True):
            found |= {str(i.get("category_id")) for i in items or [] if isinstance(i, dict)}
    return found


def _groups_in_use(ids: Collection[str]) -> set[str]:
    """Also what would lose its group or go with it: a time in the programme, news, a role."""
    return _entered(ids) | _named(
        ids,
        (ScheduleBlock.objects, "category"),
        (NewsPost.objects, "category"),
        (PhotoStop.objects, "category"),
        (RoleAssignment.everything, "scope_item_id"),
        (ScoringRequest.objects, "item_id"),
    )


def _games_in_use(ids: Collection[str]) -> set[str]:
    return _named(
        ids,
        (EventCategory.objects, "module"),
        (EventNotice.objects, "module"),
        (NewsPost.objects, "module"),
        (EventFeedbackNote.objects, "module"),
        (ScheduleTrack.objects, "activity_module"),
        (RoleAssignment.everything, "scope_module_id"),
    )


def _groups_and_games(more: More, left: More, keep: Keep, done: dict[str, int], why: Why) -> None:
    for what, model, in_use in (
        ("groups", EventCategory, _groups_in_use),
        ("games", ActivityModule, _games_in_use),
    ):
        rows = more.get(what, [])
        ids = [row["id"] for row in rows]
        used, things = in_use(ids), model.objects.in_bulk([UUID(pk) for pk in ids])
        for row in rows:
            thing = things.get(UUID(row["id"]))
            if thing is None:
                continue
            if reason := "used" if row["id"] in used else why(row, thing.version):
                group = thing if what == "groups" else None
                keep(thing.name, group.module if group is not None else thing, group, reason)
                _stay(left, what, [row])
                continue
            thing.delete()
            done[what] += 1


def _pages(more: More, left: More, keep: Keep, stays: set[str]) -> None:
    for page in LastingTeam.objects.filter(pk__in=more.get("pages", [])):
        if (
            page.logo
            or page.entry_squads.exists()
            or page.players.exists()
            or RoleAssignment.everything.filter(scope_team_id=page.pk).exists()
        ):
            if str(page.pk) not in stays:
                keep(page.name, None, None, "used")
            _stay(left, "pages", [str(page.pk)])
        else:
            page.delete()


def _details_as_before(more: More, left: More, keep: Keep, why: Why) -> int:
    """What was empty is empty again, names and villages are the old ones. An old age or phone
    number stands nowhere: what the file put in its place stays, and that is said."""
    back = 0
    now = timezone.now().isoformat()
    for row in more.get("filled", []):
        person = (
            MemberProfile.objects.select_for_update(of=("self",))
            .filter(pk=row["id"], deleted_at__isnull=True)
            .first()
        )
        if person is None:
            continue
        if reason := why(row, person.version):
            keep(person.full_name, None, None, reason)
            _stay(left, "filled", [row])
            continue
        empty = {f: None if person._meta.get_field(f).null else "" for f in row["fields"]}
        values = {**empty, **row["was"]}
        for name, value in values.items():
            setattr(person, name, value)
        if row["lost"]:
            keep(person.full_name, None, None, "details")
        if not values:
            continue
        stamps = dict.fromkeys(values, now)
        person.field_updated_at = {**(person.field_updated_at or {}), **stamps}
        person.version += 1
        person.save()
        back += 1
    return back
