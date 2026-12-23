"""Spec 054 story 5: a hidden event with made-up people, to try everything on real phones.

It has the games of the real event, so nothing here names a game. It is always the same event:
"start over" fills it again and keeps the event admins, their alerts and the address.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from itertools import cycle
from typing import Any

from django.db import transaction
from django.utils import timezone

from accounts.models import MemberProfile
from core.history import record
from events.models import (
    ActivityModule,
    ActivityType,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    PerformanceEntry,
    PushSubscription,
    Team,
    TeamMember,
    VolunteerRequest,
)
from events.services.clean_up import PRACTICE_MADE, drop_tasks, empty_event, remove_event
from events.services.control_board import forget
from events.services.current import current_festival, today
from events.services.setup import set_activities

SLUG = "practice"
TITLE = ("Practice", "अभ्यास")
VILLAGE = TITLE  # So that staff who search for a person see at once who is made up.
WOMEN = [("Asha", "आशा"), ("Bhavna", "भावना"), ("Kavita", "कविता"), ("Meera", "मीरा")]
WOMEN += [("Leela", "लीला"), ("Rekha", "रेखा"), ("Sunita", "सुनीता"), ("Usha", "उषा")]
MEN = [("Anil", "अनिल"), ("Deepak", "दीपक"), ("Hemant", "हेमंत"), ("Kiran", "किरण")]
MEN += [("Rohan", "रोहन"), ("Suresh", "सुरेश"), ("Vijay", "विजय"), ("Nitin", "नितिन")]
SURNAMES = [("Testwala", "टेस्टवाला"), ("Sampleji", "सैंपलजी"), ("Demokar", "डेमोकर")]
SURNAMES += [("Trialwala", "ट्रायलवाला"), ("Namunaji", "नमूनाजी"), ("Mockar", "मॉककर")]

KIND = ActivityModule.Kind
TEMPLATE = ActivityModule.TemplateType
ENTRY = EventCategory.EntryType
MATCH_TEMPLATES = (TEMPLATE.SETS_POINTS, TEMPLATE.WIN_DRAW_LOSS, TEMPLATE.CRICKET_INNINGS)
DRAWS, SIDES, PLACES = 6, 8, 8  # 6 draws of 8 sides are 42 matches on 8 places (046 SC-004).
RACES, STAGES, PERFORMERS = 2, 2, 5
SQUAD = 6
GAP = timedelta(minutes=15)
ROUNDS = {
    4: ("Quarter-final", "क्वार्टर फ़ाइनल"),
    2: ("Semi-final", "सेमी फ़ाइनल"),
    1: ("Final", "फ़ाइनल"),
}
MODULE_FIELDS = ("name", "name_hi", "kind", "template_type", "template_config", "rules_summary")
MODULE_FIELDS += ("rules_summary_hi", "display_order", "activity_type")
GROUP_FIELDS = ("name", "name_hi", "entry_type", "squad_min", "squad_max", "playing")


def practice_event() -> Festival | None:
    return Festival.objects.filter(is_practice=True).first()


def summary() -> dict[str, Any]:
    event = practice_event()
    if event is None:
        return {"slug": None, "made_on": None, "over": False, "games": 0, "matches": 0}
    return {
        "slug": event.slug,
        "made_on": event.start_date,
        "over": (event.end_date or today()) < today(),
        "games": event.modules.count(),
        "matches": Match.objects.filter(category__module__festival=event).count(),
    }


@transaction.atomic
def make(actor: MemberProfile) -> Festival:
    """Make the practice event, or fill it again as if nothing had been played."""
    start = today()
    dates = {"start_date": start, "end_date": start + timedelta(days=1)}
    event = Festival.objects.select_for_update(of=("self",)).filter(is_practice=True).first()
    if event is None:
        slug, number = SLUG, 1
        while Festival.objects.filter(slug=slug).exists():
            number += 1
            slug = f"{SLUG}-{number}"
        event = Festival.objects.create(
            title=TITLE[0],
            title_hi=TITLE[1],
            slug=slug,
            is_practice=True,
            status=Festival.Status.REGISTRATION_CLOSED,
            **dates,
        )
    else:
        # The alerts of the phones stay on, so that nobody has to turn them on again.
        empty_event(event, keep=(PushSubscription,))
        event.status = Festival.Status.REGISTRATION_CLOSED
        for name, value in dates.items():
            setattr(event, name, value)
        event.version += 1
        event.save()
    _fill(event)
    record(actor, PRACTICE_MADE, "festival", event.pk, TITLE[0])
    transaction.on_commit(lambda: forget(event.pk))
    return event


@transaction.atomic
def remove(actor: MemberProfile) -> None:
    event = Festival.objects.select_for_update(of=("self",)).filter(is_practice=True).first()
    if event is None:
        return
    drop_tasks(event, admins=True)
    remove_event(event)
    record(actor, PRACTICE_MADE, "festival", "", TITLE[0], {"removed": True})


# ---- What is in it -------------------------------------------------------------------------


def _source_games(event: Festival) -> list[tuple[ActivityModule, list[EventCategory]]]:
    real = current_festival()
    games = list(real.modules.prefetch_related("categories")) if real is not None else []
    if not games:
        set_activities(event, list(ActivityType.objects.values_list("pk", flat=True)))
        games = list(event.modules.prefetch_related("categories"))
    return [(g, list(g.categories.all())) for g in games]


def _fill(event: Festival) -> None:
    source = _source_games(event)
    drawn = [s for s in source if s[0].kind == KIND.GAME and s[0].template_type in MATCH_TEMPLATES]
    staged = [s for s in source if s[0].template_type == TEMPLATE.JUDGE_RUBRIC]
    chosen = {id(s) for s in (*drawn, *staged)}
    races = [s for s in source if id(s) not in chosen and s[0].kind in (KIND.FUN, KIND.GAME)]
    drawn, staged, races = drawn[:DRAWS], staged[:STAGES], races[:RACES]

    copies = {id(s): _copy(event, s[0]) for s in (*drawn, *staged, *races)}
    # Games the library put here only to be copied are not needed twice.
    event.modules.exclude(pk__in=[m.pk for m in copies.values()]).delete()

    people = _people()
    now = timezone.now().replace(second=0, microsecond=0)
    if drawn:
        _draws(event, [(copies[id(s)], s[1]) for s in drawn], people, now)
    for game in races:
        group = _group(copies[id(game)], game[1], 0, EventCategory.Format.DIRECT_PODIUM)
        _enter(group, people, SIDES)
    for game in staged:
        group = _group(copies[id(game)], game[1], 0, EventCategory.Format.MANUAL)
        for number, entry in enumerate(_enter(group, people, PERFORMERS), 1):
            PerformanceEntry.objects.create(category=group, registration=entry, order_number=number)
    # Two people who wait for a yes. They play too, so that they go with the practice event.
    players = list(
        MemberProfile.objects.filter(
            event_registrations__category__module__festival=event
        ).distinct()[:2]
    )
    for person, task in zip(players, ("SCORER", "MEDIA"), strict=False):
        VolunteerRequest.objects.create(festival=event, member=person, tasks=[task], asked_at=now)


def _copy(event: Festival, game: ActivityModule) -> ActivityModule:
    values = {name: getattr(game, name) for name in MODULE_FIELDS}
    return ActivityModule.objects.create(festival=event, on_entry_form=False, **values)


def _group(
    game: ActivityModule, groups: list[EventCategory], number: int, how: str
) -> EventCategory:
    """Like a group of the real game, but open to everybody: the made-up people have no age."""
    values: dict[str, Any] = {"name": TITLE[0], "name_hi": TITLE[1], "entry_type": ENTRY.SOLO}
    if groups:
        like = groups[number % len(groups)]
        values = {name: getattr(like, name) for name in GROUP_FIELDS}
    if (again := number // max(len(groups), 1) + 1) > 1:
        values["name"] = f"{values['name'] or values['name_hi']} {again}"
        values["name_hi"] = f"{values['name_hi'] or values['name']} {again}"
    return EventCategory.objects.create(module=game, format=how, **values)


def _people() -> Iterator[MemberProfile]:
    """Made-up people without a phone number: a call must never reach a stranger."""
    G = MemberProfile.Gender
    rows = []
    for turn in range(len(SURNAMES)):
        for i, (woman, man) in enumerate(zip(WOMEN, MEN, strict=True)):
            # Neighbours have different surnames, so that two sides are easy to tell apart.
            rows.append((woman, SURNAMES[(2 * i + turn) % len(SURNAMES)], G.FEMALE))
            rows.append((man, SURNAMES[(2 * i + 1 + turn) % len(SURNAMES)], G.MALE))
    made = [
        MemberProfile.objects.create(
            full_name=f"{first[0]} {last[0]}",
            full_name_hi=f"{first[1]} {last[1]}",
            village_unit=VILLAGE[0],
            village_unit_hi=VILLAGE[1],
            gender=gender,
            is_guest_profile=True,
        )
        for first, last, gender in rows
    ]
    return cycle(made)


def _enter(
    group: EventCategory, people: Iterator[MemberProfile], count: int
) -> list[EventRegistration]:
    out = []
    for number in range(1, count + 1):
        if group.entry_type == ENTRY.SOLO:
            out.append(EventRegistration.objects.create(category=group, member=next(people)))
            continue
        pair = group.entry_type == ENTRY.DOUBLES
        size = 2 if pair else min(group.playing or SQUAD, 96 // count)
        squad = [next(people) for _ in range(size)]
        name = " / ".join(p.full_name.split()[0] for p in squad) if pair else f"Team {number}"
        team = Team.objects.create(category=group, name=name, captain_member=squad[0])
        for person in squad:
            TeamMember.objects.create(team=team, member=person)
        out.append(EventRegistration.objects.create(category=group, team=team))
    return out


def _draws(
    event: Festival,
    games: list[tuple[ActivityModule, list[EventCategory]]],
    people: Iterator[MemberProfile],
    now: datetime,
) -> None:
    """Knockouts of eight. The first place has a match that should be over, the second one that is
    late, and on the others the first match comes up within the next half hour."""
    courts = {game.pk: 0 for game, _ in games}
    for i in range(PLACES):
        courts[games[i % len(games)][0].pk] += 1
    free: dict[tuple[Any, int], datetime] = {}

    def start_at(place: tuple[Any, int], after: datetime) -> datetime:
        first = place not in free
        minutes = {0: -50, 1: -8}.get(len(free), 3 * len(free))
        start = now + timedelta(minutes=minutes) if first else max(free[place], after)
        free[place] = max(start + GAP, now + timedelta(minutes=5))
        return start

    for draw in range(DRAWS):
        game, groups = games[draw % len(games)]
        group = _group(game, groups, draw // len(games), EventCategory.Format.KNOCKOUT)
        sides = _enter(group, people, SIDES)
        rounds: dict[int, list[Match]] = {}
        for size in (1, 2, 4):
            rounds[size] = [
                Match(
                    category=group,
                    round_label=ROUNDS[size][0],
                    round_label_hi=ROUNDS[size][1],
                    round_number={4: 1, 2: 2, 1: 3}[size],
                    bracket_position=i + 1,
                    next_match=rounds[size // 2][i // 2] if size > 1 else None,
                    next_match_slot="AB"[i % 2] if size > 1 else "",
                )
                for i in range(size)
            ]
        after = now
        for size in (4, 2, 1):
            for i, match in enumerate(rounds[size]):
                court = i % courts[game.pk]
                match.court_or_table = str(court + 1)
                match.scheduled_at = start_at((game.pk, court), after)
            after = max(m.scheduled_at for m in rounds[size]) + GAP
        for i, match in enumerate(rounds[4]):
            match.side_a_registration, match.side_b_registration = sides[2 * i], sides[2 * i + 1]
        if draw == 0:
            running = rounds[4][0]
            running.status = Match.Status.IN_PROGRESS
            running.started_at = running.scheduled_at
            game.live_status = ActivityModule.LiveStatus.LIVE
            game.live_started_at = running.started_at
            game.save(update_fields=["live_status", "live_started_at", "updated_at"])
            event.status = Festival.Status.LIVE
            event.save(update_fields=["status", "updated_at"])
        for size in (1, 2, 4):
            for match in rounds[size]:
                match.save()
