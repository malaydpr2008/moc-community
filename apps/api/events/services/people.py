"""Spec 033: one line per person with everything they entered, and people who may be one person."""

from __future__ import annotations

import hashlib
from collections import Counter
from itertools import combinations
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Q

from accounts.models import MemberProfile
from accounts.services.guests import merge_guest_into_profile
from accounts.services.name_match import Card, Lookalikes, card_of, fold, surely_same
from accounts.services.person_numbers import person_number
from core.history import record
from events.models import (
    ActivityModule,
    DifferentPeople,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    TeamMember,
)
from events.services.caps import is_cultural_module, is_fun_module, limit_problems
from events.services.entry_book import EntryBook
from events.services.final_lists import need_unlocked
from events.services.team_people import profile_for_team_member


class PeopleError(Exception):
    def __init__(self, code: str, http_status: int = 409, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status
        self.params = params


def _fingerprint(one: MemberProfile, two: MemberProfile) -> str:
    """Changes when a compared detail changes, so a settled pair can be asked about again."""
    parts = [
        "|".join(
            str(getattr(m, f) or "")
            for f in (
                "full_name",
                "full_name_hi",
                "father_or_spouse_name",
                "village_unit",
                "village_unit_hi",
                "phone",
                "gender",
                "date_of_birth",
            )
        )
        for m in (one, two)
    ]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def _in_order(a: MemberProfile, b: MemberProfile) -> tuple[MemberProfile, MemberProfile]:
    return (a, b) if str(a.pk) < str(b.pk) else (b, a)


def _modules_of(book: EntryBook, member_id: UUID) -> list[ActivityModule]:
    found = {r.category.module_id: r.category.module for r in book.of_member.get(member_id, [])}
    return list(found.values())


def _person(book: EntryBook, festival: Festival, member: MemberProfile) -> dict[str, Any]:
    games: dict[str, list[dict[str, Any]]] = {"games": [], "cultural": [], "fun": []}
    seen: set[tuple[UUID, UUID]] = set()
    for reg in book.of_member.get(member.id, []):
        module = reg.category.module
        if (module.id, reg.category_id) in seen:
            continue
        seen.add((module.id, reg.category_id))
        kind = (
            "fun"
            if is_fun_module(module)
            else "cultural"
            if is_cultural_module(module)
            else "games"
        )
        looks = reg.needs_partner and reg.category.entry_type == EventCategory.EntryType.DOUBLES
        games[kind].append(
            {
                "name": module.name,
                "name_hi": module.name_hi,
                "group": reg.category.name,
                "group_hi": reg.category.name_hi,
                "group_id": reg.category_id,
                "looking_entry": reg.pk if looks else None,
                "wished_partner": reg.requested_partner_name if looks else "",
            }
        )
    return {
        "member_id": member.id,
        "person_number": person_number(member),
        "name": member.full_name,
        "name_hi": member.full_name_hi or "",
        "father_or_spouse_name": member.father_or_spouse_name,
        "village_unit": member.village_unit,
        "village_unit_hi": member.village_unit_hi or "",
        "phone": member.phone,
        "has_birth_date": member.date_of_birth is not None,
        "has_account": member.user_id is not None,
        **games,
        "over_limit": bool(limit_problems(festival, _modules_of(book, member.id))),
    }


def games_of(person: dict[str, Any]) -> int:
    """How many different games someone is in: singles and doubles of one game are one."""
    return len(
        {(g["name"], g["name_hi"]) for kind in ("games", "cultural", "fun") for g in person[kind]}
    )


def games_sharing_players(book: EntryBook) -> list[dict[str, Any]]:
    """Spec 037 FR-012: which two games need the same people, so that they do not overlap."""
    modules: dict[UUID, ActivityModule] = {}
    shared: dict[tuple[UUID, UUID], list[UUID]] = {}
    for member_id in book.of_member:
        mine = sorted(_modules_of(book, member_id), key=lambda m: (m.display_order, m.name))
        modules.update({m.id: m for m in mine})
        for one, two in combinations(mine, 2):
            shared.setdefault((one.id, two.id), []).append(member_id)
    rows = [
        {
            "one": {"name": modules[a].name, "name_hi": modules[a].name_hi},
            "two": {"name": modules[b].name, "name_hi": modules[b].name_hi},
            "member_ids": ids,
        }
        for (a, b), ids in shared.items()
    ]
    rows.sort(key=lambda r: (-len(r["member_ids"]), r["one"]["name"], r["two"]["name"]))
    return rows


FROM_OUTSIDE = 3


def _same_full_name(a: Card, b: Card) -> bool:
    """Not only "Suresh" and "Suresh Example": that would be half of the site."""
    return any(
        len(fold(x)) > 1 and sorted(fold(x)) == sorted(fold(y))
        for x in (a.name, a.name_hi)
        for y in (b.name, b.name_hi)
    )


def people_of(festival: Festival) -> dict[str, Any]:
    """Everyone entered, the pairs to look at, and partners known only by a typed name.

    A pair has at least one person of this event. The other may be on the site only.
    """
    book = EntryBook(festival)
    members = MemberProfile.objects.in_bulk(list(book.of_member))
    rows = {mid: _person(book, festival, m) for mid, m in members.items()}
    settled = {
        (d.one_id, d.two_id): d.seen
        for d in DifferentPeople.objects.filter(Q(one_id__in=members) | Q(two_id__in=members))
    }
    # Who is alike, and why: first among the people here, then with everybody else on the site.
    alike: list[tuple[str, bool, MemberProfile, MemberProfile]] = []
    known = Lookalikes()
    elsewhere = MemberProfile.objects.filter(deleted_at__isnull=True).exclude(pk__in=members)
    for member in [*sorted(members.values(), key=lambda m: str(m.pk)), *elsewhere.order_by("pk")]:
        card, here = card_of(member), member.pk in members
        for other, why in known.find(card):
            if not here and why == "name" and not _same_full_name(card, other):
                continue
            match = members[other.ref]  # type: ignore[index]
            one, two = _in_order(member, match)
            if settled.get((one.pk, two.pk)) != _fingerprint(one, two):
                alike.append((why, surely_same(card, other), member, match))
        if here:
            known.add(card)
    order = {"phone": 0, "father": 1, "village": 2, "twins": 3, "name": 4}
    alike.sort(key=lambda a: (not a[1], order.get(a[0], 9)))
    pairs: list[dict[str, Any]] = []
    asked: Counter[UUID] = Counter()
    for why, sure, member, match in alike:
        if member.pk not in members:
            # A name that many people of the site have: a few at a time, the likeliest first.
            asked[match.pk] += 1
            if asked[match.pk] > FROM_OUTSIDE:
                continue
            rows[member.pk] = _person(book, festival, member)
        one, two = _in_order(member, match)
        together = [*_modules_of(book, one.pk), *_modules_of(book, two.pk)]
        pairs.append(
            {
                "one": rows[one.pk],
                "two": rows[two.pk],
                "why": why,
                "sure": sure,
                "together_over_limit": bool(limit_problems(festival, together)),
            }
        )
    pairs.sort(
        key=lambda p: (
            not p["sure"],
            not p["together_over_limit"],
            order.get(p["why"], 9),
            p["one"]["name"].casefold(),
        )
    )
    people = sorted(
        (rows[mid] for mid in members),
        key=lambda r: (r["name"].casefold(), r["village_unit"].casefold()),
    )
    return {
        "people": people,
        "pairs": pairs,
        "sharing": games_sharing_players(book),
        "typed_only": [
            {
                "name": place.guest_name,
                "team_name": reg.team.name,
                "game": reg.category.module.name,
                "game_hi": reg.category.module.name_hi,
            }
            for reg in book.regs
            if reg.team is not None
            for place in reg.team.members.all()
            if place.member_id is None and place.guest_name
        ],
        "counts": {
            "people": len(people),
            "over_limit": sum(1 for r in people if r["over_limit"]),
            "maybe_same": len(pairs),
            "several": sum(1 for r in people if games_of(r) > 1),
            "no_birth_date": sum(1 for r in people if not r["has_birth_date"]),
            "no_phone": sum(1 for r in people if not r["phone"]),
        },
    }


def open_questions(festival: Festival) -> dict[str, int]:
    counts: dict[str, int] = people_of(festival)["counts"]
    return counts


def _two_people(festival: Festival, a: UUID, b: UUID) -> tuple[MemberProfile, MemberProfile]:
    """At least one of them is in this event; the other may be on the site only."""
    if a == b:
        raise PeopleError("same_card", 400)
    found = MemberProfile.objects.filter(deleted_at__isnull=True).in_bulk([a, b])
    if len(found) != 2:
        raise PeopleError("person_not_found", 404)
    entered = EventRegistration.objects.filter(category__module__festival=festival).filter(
        Q(member__in=found) | Q(team__members__member__in=found)
    )
    if not entered.exists():
        raise PeopleError("person_not_found", 404)
    return found[a], found[b]


def say_different(festival: Festival, *, actor: MemberProfile, a: UUID, b: UUID) -> None:
    one, two = _in_order(*_two_people(festival, a, b))
    DifferentPeople.objects.update_or_create(
        one=one, two=two, defaults={"seen": _fingerprint(one, two), "decided_by": actor}
    )
    record(
        actor,
        "people.different",
        "festival",
        festival.pk,
        festival.display_title,
        {"member_ids": [str(one.pk), str(two.pk)]},
    )


def _active_entries(member: MemberProfile) -> dict[UUID, EventRegistration]:
    regs = EventRegistration.objects.filter(
        status__in=(EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN)
    ).filter(Q(member=member) | Q(team__members__member=member))
    return {r.pk: r for r in regs.distinct()}


def refuse_clashes(keep: MemberProfile, other: MemberProfile) -> None:
    """What joining would break: a partner of oneself, two teams in a group, playing oneself."""
    if TeamMember.objects.filter(member=keep).filter(team__members__member=other).exists():
        raise PeopleError("in_same_team")
    mine, theirs = _active_entries(keep), _active_entries(other)
    if Match.objects.filter(
        Q(side_a_registration__in=mine, side_b_registration__in=theirs)
        | Q(side_a_registration__in=theirs, side_b_registration__in=mine)
    ).exists():
        raise PeopleError("play_each_other")
    teams = {r.category_id for r in mine.values() if r.team_id}
    if any(r.team_id and r.category_id in teams for r in theirs.values()):
        raise PeopleError("two_teams_in_group")


@transaction.atomic
def join_people(festival: Festival, *, actor: MemberProfile, a: UUID, b: UUID) -> MemberProfile:
    """Two cards of one person become one. The card with an account stays, else the fuller one."""
    need_unlocked(actor, festival)
    Festival.objects.select_for_update().get(pk=festival.pk)
    first, second = _two_people(festival, a, b)
    if first.user_id is not None and second.user_id is not None:
        raise PeopleError("both_have_accounts")

    def fuller(m: MemberProfile) -> tuple[bool, int, str]:
        filled = sum(1 for f in ("phone", "father_or_spouse_name", "village_unit") if getattr(m, f))
        return (m.user_id is not None, filled, str(m.created_at))

    keep, other = sorted((first, second), key=fuller, reverse=True)
    if not other.is_guest_profile:
        keep, other = other, keep
    if not other.is_guest_profile or other.user_id is not None:
        raise PeopleError("both_have_accounts")
    refuse_clashes(keep, other)
    moved = sorted(str(pk) for pk in _active_entries(other))
    names = [first.full_name, second.full_name]
    gone = str(other.pk)
    kept = merge_guest_into_profile(other, keep, allow_guest_target=True)
    record(
        actor,
        "people.joined",
        "member",
        kept.pk,
        kept.full_name,
        {"names": names, "removed_member_id": gone, "entries_moved": moved},
    )
    return kept


@transaction.atomic
def give_cards(festival: Festival, *, actor: MemberProfile) -> int:
    """FR-013: partners and players known only by a typed name become people."""
    places = TeamMember.objects.filter(
        team__registrations__category__module__festival=festival,
        team__registrations__status__in=(
            EventRegistration.Status.REGISTERED,
            EventRegistration.Status.CHECKED_IN,
        ),
        member__isnull=True,
    ).exclude(guest_name="")
    done = 0
    for place in places.distinct():
        profile_for_team_member(place)
        done += 1
    if done:
        record(
            actor,
            "people.cards_made",
            "festival",
            festival.pk,
            festival.display_title,
            {"count": done},
        )
    return done
