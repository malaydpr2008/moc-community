"""Spec 033: one line per person with everything they entered, and people who may be one person."""

from __future__ import annotations

import hashlib
from itertools import combinations
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Q

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.guests import merge_guest_into_profile
from accounts.services.name_match import Lookalikes, card_of, surely_same
from accounts.services.person_numbers import person_number
from core.history import record
from events.models import (
    ActivityModule,
    DifferentPeople,
    EventRegistration,
    Festival,
    Match,
    TeamMember,
)
from events.services.caps import is_cultural_module, is_fun_module, limit_problems
from events.services.fee_waivers import (
    WaiverError,
    give_waiver,
    reasons_by_member,
    take_back_waiver,
)
from events.services.invoices import _Book, _make_missing, _member_lines, _total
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


def _modules_of(book: _Book, member_id: UUID) -> list[ActivityModule]:
    found = {r.category.module_id: r.category.module for r in book.of_member.get(member_id, [])}
    return list(found.values())


def _person(
    book: _Book,
    festival: Festival,
    member: MemberProfile,
    number: str,
    waivers: list[dict[str, Any]],
) -> dict[str, Any]:
    games: dict[str, list[dict[str, str]]] = {"games": [], "cultural": [], "fun": []}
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
        games[kind].append(
            {
                "name": module.name,
                "name_hi": module.name_hi,
                "group": reg.category.name,
                "group_hi": reg.category.name_hi,
            }
        )
    return {
        "member_id": member.id,
        "person_number": person_number(member),
        "invoice_number": number,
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
        "total": _total(_member_lines(book, member.id)),
        "waivers": waivers,
    }


def games_of(person: dict[str, Any]) -> int:
    """How many different games someone is in: singles and doubles of one game are one."""
    return len(
        {(g["name"], g["name_hi"]) for kind in ("games", "cultural", "fun") for g in person[kind]}
    )


def games_sharing_players(book: _Book) -> list[dict[str, Any]]:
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


def people_of(festival: Festival) -> dict[str, Any]:
    """Everyone entered, the pairs to look at, and partners known only by a typed name."""
    book = _Book(festival)
    invoices = _make_missing(festival, book)
    members = MemberProfile.objects.in_bulk(list(book.of_member))
    waivers = reasons_by_member(festival)
    rows = {
        mid: _person(
            book,
            festival,
            m,
            invoices[mid].number if mid in invoices else "",
            waivers.get(mid, []),
        )
        for mid, m in members.items()
    }
    settled = {
        (d.one_id, d.two_id): d.seen
        for d in DifferentPeople.objects.filter(one_id__in=members, two_id__in=members)
    }
    pairs: list[dict[str, Any]] = []
    known = Lookalikes()
    for mid in sorted(members, key=str):
        card = card_of(members[mid])
        for other, why in known.find(card):
            one, two = _in_order(members[mid], members[other.ref])  # type: ignore[index]
            if settled.get((one.pk, two.pk)) == _fingerprint(one, two):
                continue
            together = [*_modules_of(book, one.pk), *_modules_of(book, two.pk)]
            pairs.append(
                {
                    "one": rows[one.pk],
                    "two": rows[two.pk],
                    "why": why,
                    "sure": surely_same(card, other),
                    "together_over_limit": bool(limit_problems(festival, together)),
                }
            )
        known.add(card)
    order = {"phone": 0, "father": 1, "village": 2, "twins": 3, "name": 4}
    pairs.sort(
        key=lambda p: (
            not p["sure"],
            not p["together_over_limit"],
            order[p["why"]],
            p["one"]["name"],
        )
    )
    people = sorted(
        rows.values(), key=lambda r: (r["name"].casefold(), r["village_unit"].casefold())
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
            "with_fee": sum(1 for r in people if r["total"] > 0),
            "no_fee": sum(1 for r in people if r["waivers"]),
            "several": sum(1 for r in people if games_of(r) > 1),
            "no_birth_date": sum(1 for r in people if not r["has_birth_date"]),
            "no_phone": sum(1 for r in people if not r["phone"]),
        },
    }


def open_questions(festival: Festival) -> dict[str, int]:
    counts: dict[str, int] = people_of(festival)["counts"]
    return counts


def _entered_here(festival: Festival, member_id: UUID) -> MemberProfile:
    member = MemberProfile.objects.filter(pk=member_id, deleted_at__isnull=True).first()
    if (
        member is None
        or not EventRegistration.objects.filter(category__module__festival=festival)
        .filter(Q(member=member) | Q(team__members__member=member))
        .exists()
    ):
        raise PeopleError("person_not_found", 404)
    return member


def free_from_fees(
    festival: Festival, member_id: UUID, *, actor: MemberProfile, reason: str, note: str
) -> None:
    """Spec 035: an organizer frees someone honored for studies or achievements."""
    member = _entered_here(festival, member_id)
    try:
        give_waiver(festival, member, actor=actor, reason=reason, note=note)
    except WaiverError as exc:
        raise PeopleError(exc.code, exc.http_status) from exc


def charge_again(festival: Festival, member_id: UUID, *, actor: MemberProfile) -> None:
    member = _entered_here(festival, member_id)
    try:
        take_back_waiver(festival, member, actor=actor)
    except WaiverError as exc:
        raise PeopleError(exc.code, exc.http_status) from exc


def say_different(festival: Festival, *, actor: MemberProfile, a: UUID, b: UUID) -> None:
    if a == b:
        raise PeopleError("same_card", 400)
    one, two = _in_order(_entered_here(festival, a), _entered_here(festival, b))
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
def join_people(
    festival: Festival, *, actor: MemberProfile, a: UUID, b: UUID, actor_is_admin: bool
) -> MemberProfile:
    """Two cards of one person become one. The card with an account stays, else the fuller one."""
    if a == b:
        raise PeopleError("same_card", 400)
    Festival.objects.select_for_update().get(pk=festival.pk)
    first, second = _entered_here(festival, a), _entered_here(festival, b)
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
    if not actor_is_admin and RoleAssignment.objects.filter(member=other).exists():
        # Joining moves roles, and only an Admin gives roles.
        raise PeopleError("card_has_role")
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
