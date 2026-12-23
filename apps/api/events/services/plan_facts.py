"""What has to be played, and who is needed for it: plain facts for the engine (ADR 0009)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from accounts.models import MemberProfile
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    PerformanceEntry,
    TeamMember,
)
from events.services.caps import ACTIVE_STATUSES

MATCH, RACE, STAGE, GUESS = "MATCH", "RACE", "STAGE", "GUESS"


@dataclass
class Fact:
    """A match, a race, a group on the stage, or a match that no draw has made yet."""

    id: str
    kind: str
    module_id: UUID
    category: EventCategory
    people: frozenset[UUID] = frozenset()
    maybe: frozenset[UUID] = frozenset()
    after: tuple[str, ...] = ()
    order: tuple[int, ...] = ()
    times: int = 1  # Performances one after the other.
    match: Match | None = None
    performances: list[PerformanceEntry] = field(default_factory=list)


@dataclass
class Facts:
    modules: list[ActivityModule]
    items: list[Fact]
    names: dict[UUID, MemberProfile]
    begun: bool  # A match was played or runs: too late for a new plan.
    # Performances have people of their own, a group on the stage has all of them.
    performers: dict[UUID, frozenset[UUID]]


def collect(festival: Festival) -> Facts:
    modules = list(festival.modules.order_by("display_order", "name"))
    categories = list(
        EventCategory.objects.filter(module__in=modules)
        .select_related("module")
        .order_by("module__display_order", "created_at")
    )
    entries: dict[UUID, list[EventRegistration]] = defaultdict(list)
    for reg in EventRegistration.objects.filter(
        category__in=categories, status__in=ACTIVE_STATUSES
    ).order_by("created_at"):
        entries[reg.category_id].append(reg)
    matches: dict[UUID, list[Match]] = defaultdict(list)
    begun = False
    for match in (
        Match.objects.filter(category__in=categories)
        .exclude(score_payload__has_key="bye")
        .select_related(
            "category__module",
            "side_a_registration__member",
            "side_a_registration__team",
            "side_b_registration__member",
            "side_b_registration__team",
        )
        .order_by("round_number", "bracket_position", "created_at")
    ):
        if match.status == Match.Status.SCHEDULED:
            matches[match.category_id].append(match)
        elif match.status != Match.Status.CANCELLED:
            begun = True
    performances: dict[UUID, list[PerformanceEntry]] = defaultdict(list)
    for entry in (
        PerformanceEntry.objects.filter(category__in=categories)
        .select_related("registration")
        .order_by("order_number", "created_at")
    ):
        performances[entry.category_id].append(entry)

    people = _people(
        [r for rows in entries.values() for r in rows]
        + [s for ms in matches.values() for m in ms for s in _sides(m)]
        + [p.registration for ps in performances.values() for p in ps]
    )
    items: list[Fact] = []
    for category in categories:
        module = category.module
        here = entries[category.pk]
        everybody = _all(people, here)
        if matches[category.pk]:
            items += _match_facts(category, matches[category.pk], people, everybody)
        elif performances[category.pk] or (
            module.template_type == ActivityModule.TemplateType.JUDGE_RUBRIC and here
        ):
            shown = performances[category.pk]
            items.append(
                Fact(
                    str(category.pk),
                    STAGE,
                    module.pk,
                    category,
                    _all(people, [p.registration for p in shown]) if shown else everybody,
                    times=len(shown) or len(here),
                    performances=shown,
                )
            )
        elif category.format == EventCategory.Format.DIRECT_PODIUM and here:
            items.append(Fact(str(category.pk), RACE, module.pk, category, everybody))
        else:
            items += [
                Fact(f"guess:{category.pk}:{n}", GUESS, module.pk, category)
                for n in range(_guess(category, len(here)))
            ]
    found = {pk for ids in people.values() for pk in ids}
    names = MemberProfile.objects.in_bulk(found)
    performers = {
        p.pk: people.get(p.registration_id, frozenset()) for ps in performances.values() for p in ps
    }
    return Facts(modules, items, names, begun, performers)


def _sides(match: Match) -> list[EventRegistration]:
    return [r for r in (match.side_a_registration, match.side_b_registration) if r]


def _people(rows: list[Any]) -> dict[UUID, frozenset[UUID]]:
    """Who belongs to each entry: the person, or everybody in the pair or team."""
    regs = {r.pk: r for r in rows if r is not None}
    teams: dict[UUID, set[UUID]] = defaultdict(set)
    for team_id, member_id in TeamMember.objects.filter(
        team__in={r.team_id for r in regs.values() if r.team_id}, member__isnull=False
    ).values_list("team_id", "member_id"):
        teams[team_id].add(member_id)
    return {
        pk: frozenset(({r.member_id} if r.member_id else set()) | teams.get(r.team_id, set()))
        for pk, r in regs.items()
    }


def _all(people: dict[UUID, frozenset[UUID]], rows: list[Any]) -> frozenset[UUID]:
    return frozenset(pk for r in rows if r is not None for pk in people.get(r.pk, ()))


def _match_facts(
    category: EventCategory,
    matches: list[Match],
    people: dict[UUID, frozenset[UUID]],
    everybody: frozenset[UUID],
) -> list[Fact]:
    before: dict[UUID, list[Match]] = defaultdict(list)
    for match in matches:
        if match.next_match_id:
            before[match.next_match_id].append(match)
    reach: dict[UUID, frozenset[UUID]] = {}
    out = []
    for match in sorted(matches, key=_rank):
        sure = _all(people, _sides(match))
        maybe: frozenset[UUID] = frozenset()
        after: list[Match] = []
        if len(_sides(match)) < 2:
            # The winners come from the matches that lead here, or from all earlier ones.
            after = before[match.pk] or [m for m in matches if _rank(m) < _rank(match)]
            maybe = (
                frozenset().union(*(reach.get(m.pk, frozenset()) for m in after))
                if after
                else everybody
            ) - sure
        reach[match.pk] = sure | maybe
        out.append(
            Fact(
                str(match.pk),
                MATCH,
                category.module_id,
                category,
                sure,
                maybe,
                tuple(str(m.pk) for m in after),
                _rank(match),
                match=match,
            )
        )
    return out


def _rank(match: Match) -> tuple[int, int, int]:
    """Groups before the knockout, the match for third place before the final."""
    return (
        0 if match.stage == "GROUP" else 1,
        match.round_number,
        0 if match.stage == "THIRD" else 1,
    )


def _guess(category: EventCategory, count: int) -> int:
    """How many matches a draw will make, for a first look before it exists."""
    if count < 2:
        return 0
    formats = EventCategory.Format
    if category.format == formats.ROUND_ROBIN:
        return count * (count - 1) // 2
    if category.format == formats.GROUPS_KNOCKOUT:
        return count * 2
    return count - 1
