"""Spec 077: all names of a group, of a game or of the whole event go in one step, and a game goes
out of the event with its groups.

For the site admins, after a wrong file. The games, the groups and their rules stay, so that the
right list can come in at once. They see first what goes. Nothing is removed when that is not true
any more (``seen``), or while the final lists are locked.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import F, Model, Q, QuerySet
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from core.history import record
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    CategoryPodium,
    ControlAction,
    DirectPodiumHeat,
    Draw,
    EntryPhoto,
    EventCategory,
    EventRegistration,
    Festival,
    JudgeScore,
    LastingTeam,
    LastingTeamPlayer,
    Match,
    PerformanceEntry,
    PhotoStop,
    RegistrationEditSuggestion,
    RegistrationRequest,
    ScheduleBlock,
    ScheduleTrack,
    ScoringRequest,
    Team,
    TeamMember,
)
from events.services.caps import ACTIVE_STATUSES
from events.services.clean_up import (
    GAME_OUT,
    LISTS_EMPTIED,
    CleanUpError,
    drop_loose_roles,
    need_name,
    numbers,
    reset_games,
    reset_groups,
    seal,
)
from events.services.control import event_at_rest, rest
from events.services.control_board import forget
from events.services.draws import begun
from events.services.final_lists import LOCKED, need_unlocked
from events.services.import_undo import busy, drop_unused_cards, unclaimed_cards
from events.services.scoring_jobs import forget_gone
from sync_engine.models import SyncConflict

Role = RoleAssignment.Role

# What hangs on the names, and the way from each to its group, in the order it goes. What hangs on
# these again goes with them: marks, line-ups, steps of a match, followers.
WITH_THE_NAMES: tuple[tuple[type[Model], str], ...] = (
    (CategoryPodium, "category"),
    (DirectPodiumHeat, "category"),
    (PerformanceEntry, "category"),
    (Match, "category"),
    (Draw, "category"),
    (RegistrationEditSuggestion, "registration__category"),
    (PhotoStop, "registration__category"),
    (EntryPhoto, "registration__category"),
    (EventRegistration, "category"),
    (Team, "category"),
)
# Somebody worked on the page of a team. What a list or a file did is not written down there.
_BY_HAND = (
    *("team.create", "team.edit", "team.logo", "team.manager"),
    *("team.player_add", "team.player_roles", "team.player_remove", "team.player_back"),
)

_FOR_THE_HISTORY = ("entries", "withdrawn", "matches", "played", "photos", "people", "teams")


def _groups(festival: Festival, game: UUID | None, group: UUID | None) -> QuerySet[EventCategory]:
    groups = EventCategory.objects.filter(module__festival=festival)
    if group is not None:
        return groups.filter(pk=group)
    return groups if game is None else groups.filter(module=game)


class _Plan:
    """What goes, worked out with reads only. What is removed later is exactly this."""

    def __init__(self, festival: Festival, game: UUID | None, group: UUID | None) -> None:
        self.festival = festival
        self.whole_event = game is None and group is None
        self.games: dict[UUID, UUID] = dict(
            _groups(festival, game, group).values_list("pk", "module_id")
        )
        self.groups = list(self.games)
        self.rows = {
            model: self.ids(model.objects.filter(**{f"{path}__in": self.groups}))
            for model, path in WITH_THE_NAMES
        }
        self.lines = self.ids(
            ScheduleBlock.objects.filter(
                Q(match__in=self.rows[Match]) | Q(performance__in=self.rows[PerformanceEntry])
            )
        )
        self.pages = self._pages()
        self.people = self._people()
        self.shown = self._numbers()

    @staticmethod
    def ids(rows: QuerySet[Any], field: str = "pk") -> set[UUID]:
        return {pk for pk in rows.values_list(field, flat=True) if pk is not None}

    @property
    def seen(self) -> str:
        rows = [self.rows[EventRegistration], self.rows[Match], self.people, set(self.pages)]
        return seal([self.shown, *(sorted(map(str, ids)) for ids in rows)])

    def _pages(self) -> dict[UUID, str]:
        """Pages of teams that a list or a file has made, and that would be left without a team."""
        teams = Team.objects.filter(lasting_team__isnull=False)
        here = self.ids(teams.filter(category__in=self.groups), "lasting_team")
        pages = LastingTeam.objects.filter(created_at__gte=self.festival.created_at)
        if not self.whole_event:
            pages = pages.filter(pk__in=here)
        ids = self.ids(pages.filter(Q(logo="") | Q(logo__isnull=True)))
        ids -= self.ids(teams.exclude(category__in=self.groups), "lasting_team")
        ids -= self.ids(RoleAssignment.everything.filter(scope_team_id__in=ids), "scope_team_id")
        worked_on = HistoryEntry.objects.filter(
            target_type="team", action__in=_BY_HAND, target_id__in=[str(pk) for pk in ids]
        )
        ids -= {UUID(pk) for pk in worked_on.values_list("target_id", flat=True)}
        self.pages_stay = len(here - ids)
        return dict(LastingTeam.objects.filter(pk__in=ids).values_list("pk", "name"))

    def _people(self) -> set[UUID]:
        """Cards that these lists have made, of people who would then be in no list.

        Somebody added on the Members page stays, by hand or with a file: that is a list of its
        own."""
        entries = EventRegistration.objects.filter(category__in=self.groups)
        players = TeamMember.objects.filter(team__category__in=self.groups)
        squads = LastingTeamPlayer.objects.filter(team__in=self.pages)
        named = set().union(*(self.ids(rows, "member") for rows in (entries, players, squads)))
        uploads = self.festival.registration_imports.exclude(more__has_key="list")
        uploads = uploads.values_list("people", flat=True)
        from_files = {UUID(pk) for people in uploads for pk in people}
        cards = unclaimed_cards().filter(
            Q(added_by__isnull=True) | Q(pk__in=from_files),
            created_at__gte=self.festival.created_at,
        )
        ids = self.ids(cards if self.whole_event else cards.filter(pk__in=named))
        ids -= busy(
            ids,
            leaving={
                EventRegistration: Q(category__in=self.groups),
                TeamMember: Q(team__category__in=self.groups),
                LastingTeamPlayer: Q(team__in=self.pages),
                RegistrationEditSuggestion: Q(registration__category__in=self.groups),
            },
        )
        self.people_stay = len(named - ids)
        return ids

    def _numbers(self) -> dict[str, Any]:
        entries = EventRegistration.objects.filter(category__in=self.groups)
        active = entries.filter(status__in=ACTIVE_STATUSES)
        matches = Match.objects.filter(category__in=self.groups)
        stage = PerformanceEntry.objects.filter(category__in=self.groups)
        on_stage = ~Q(status=PerformanceEntry.Status.SCHEDULED) | Q(
            pk__in=JudgeScore.objects.filter(entry__category__in=self.groups).values("entry")
        )
        results = EventCategory.objects.filter(pk__in=self.groups).filter(
            Q(winners_published=True)
            | Q(pk__in=CategoryPodium.objects.filter(category__in=self.groups).values("category"))
        )
        now = active.count()
        found = {
            "entries": now,
            "withdrawn": len(self.rows[EventRegistration]) - now,
            "by_themselves": self._by_themselves(active),
            "draws": Draw.objects.filter(category__in=self.groups, state=Draw.State.LOCKED).count(),
            "matches": matches.exclude(score_payload__has_key="bye").count(),
            "played": begun(matches).count(),
            "stage": len(self.rows[PerformanceEntry]),
            "on_stage": stage.filter(on_stage).count(),
            "results": results.count(),
            "photos": len(self.rows[EntryPhoto]),
            "lines": len(self.lines),
            "people": len(self.people),
            "people_stay": self.people_stay,
            "teams": sorted(self.pages.values()),
            "teams_stay": self.pages_stay,
        }
        used = found["played"] or found["on_stage"] or found["results"] or found["photos"]
        return {**found, "type_name": self.whole_event or bool(used)}

    def _by_themselves(self, entries: QuerySet[EventRegistration]) -> int:
        """Those that are in no file: people sent them, through the form or from their account."""
        staff = RoleAssignment.everything.filter(role__in=(Role.ADMIN, Role.EVENT_ADMIN))
        requests = RegistrationRequest.objects.filter(festival=self.festival)
        sent = {
            str(pk)
            for made in requests.values_list("created_registration_ids", flat=True)
            for pk in made or []
        }
        rows = entries.values_list("pk", "registered_by")
        admins = {None, *self.ids(staff, "member")}
        return sum(str(pk) in sent or by not in admins for pk, by in rows)


def preview(festival: Festival, game: UUID | None = None, group: UUID | None = None) -> dict:
    plan = _Plan(festival, game, group)
    return {**plan.shown, "locked": festival.lists_locked, "seen": plan.seen}


@transaction.atomic
def empty(
    festival: Festival,
    *,
    actor: MemberProfile,
    seen: str,
    game: UUID | None = None,
    group: UUID | None = None,
    people: bool = True,
    confirm: str = "",
) -> dict[str, Any]:
    """Removes what ``preview`` has shown. ``people``: also the cards and pages of teams that are
    then in no list."""
    festival = Festival.objects.select_for_update().get(pk=festival.pk)
    if festival.lists_locked:
        raise CleanUpError(LOCKED, 409)
    plan = _held(festival, game, group)
    if plan.shown["type_name"]:
        need_name(festival, confirm)
    if seen != plan.seen:
        raise CleanUpError("changed", 409)

    _remove(plan, actor)
    done = {**plan.shown, "teams": [], "people": 0}
    if people:
        LastingTeam.objects.filter(pk__in=plan.pages).delete()
        done |= {"teams": plan.shown["teams"], "people": len(drop_unused_cards(plan.people))}
    gone = numbers({key: done[key] for key in _FOR_THE_HISTORY})
    record(actor, LISTS_EMPTIED, *_what(festival, game, group), gone)
    transaction.on_commit(lambda: forget(festival.pk))
    return {**done, "locked": False, "seen": ""}


@transaction.atomic
def take_out(game: ActivityModule, *, actor: MemberProfile) -> None:
    """The game leaves the event, with its groups, names and draws. The people stay on the site.

    Not after a match, a result or a photo: nobody loses those with the tap of one button. Whoever
    wants that empties the lists of the game first, and sees there what goes."""
    festival = Festival.objects.select_for_update().get(pk=game.festival_id)
    plan = _held(festival, game.pk, None)
    if plan.shown["type_name"]:
        raise CleanUpError("played", 409)
    if is_asked_for(festival.pk, plan.groups):
        raise CleanUpError("has_waiting_requests", 409)
    if plan.shown["entries"]:
        need_unlocked(actor, festival)
    _remove(plan, actor)
    drop_lines(plan.groups, ScheduleTrack.objects.filter(activity_module=game))
    SyncConflict.objects.filter(entity_id__in=[game.pk, *plan.groups]).delete()
    gone = {"groups": len(plan.groups), "entries": plan.shown["entries"]}
    record(actor, GAME_OUT, "festival", festival.pk, game.display_name, gone)
    game.delete()
    drop_loose_roles()
    transaction.on_commit(lambda: forget(festival.pk))


def is_asked_for(festival_id: UUID, groups: Iterable[UUID]) -> bool:
    """Somebody sent an entry for one of these groups, and it waits for an answer."""
    ids = {str(pk) for pk in groups}
    waiting = RegistrationRequest.objects.filter(
        festival=festival_id, status=RegistrationRequest.Status.WAITING
    )
    return any(
        isinstance(item, dict) and str(item.get("category_id")) in ids
        for items in waiting.values_list("items", flat=True)
        for item in items or []
    )


def drop_lines(groups: Iterable[UUID], places: QuerySet[ScheduleTrack] | None = None) -> None:
    """To be called before a group is deleted: else its lines stay in the programme for nothing.

    A place goes too when that was all there was, also one of ``places``."""
    lines = ScheduleBlock.objects.filter(category__in=groups)
    left = _Plan.ids(lines, "track") | (_Plan.ids(places) if places is not None else set())
    lines.delete()
    ScheduleTrack.objects.filter(pk__in=left, blocks__isnull=True).delete()


def _held(festival: Festival, game: UUID | None, group: UUID | None) -> _Plan:
    """To the end no draw is locked and no match begins with a name that goes."""
    for model in (Draw, Match):
        rows = model.objects.select_for_update().filter(category__in=_groups(festival, game, group))
        list(rows.values_list("pk", flat=True))
    return _Plan(festival, game, group)


def _what(festival: Festival, game: UUID | None, group: UUID | None) -> tuple[str, UUID, str]:
    """For the history: what was emptied."""
    if group is not None:
        return "category", group, str(EventCategory.objects.get(pk=group))
    if game is not None:
        return "module", game, ActivityModule.objects.get(pk=game).display_name
    return "festival", festival.pk, festival.display_title


def _take_out_of_the_programme(plan: _Plan) -> None:
    """The lines of these matches and names go. A line for a whole group stays and has not begun."""
    now, waiting = timezone.now(), ScheduleBlock.State.QUEUED
    gone = ScheduleBlock.objects.filter(pk__in=plan.lines)
    begun_ones = (
        ScheduleBlock.objects.filter(category__in=plan.groups)
        .exclude(pk__in=plan.lines)
        .exclude(state=waiting)
    )
    places = {
        *gone.values_list("track", flat=True),
        *begun_ones.values_list("track", flat=True),
    }
    gone.delete()
    begun_ones.update(
        state=waiting,
        actual_started_at=None,
        actual_ended_at=None,
        version=F("version") + 1,
        updated_at=now,
    )
    tracks = ScheduleTrack.objects.filter(pk__in=places)
    tracks.filter(blocks__isnull=True).delete()
    # Where nothing else has begun, the day has not begun.
    running = ScheduleBlock.objects.filter(track__in=places).exclude(state=waiting)
    tracks.exclude(pk__in=running.values("track")).update(
        state=ScheduleTrack.State.NOT_STARTED, version=F("version") + 1, updated_at=now
    )


def _drop_taps(festival: Festival, taps: list[UUID], actor: MemberProfile) -> None:
    """The taps of quick control go with their matches. But the start that made a game or the event
    live knows how it was before. While that is still live, it stays, as taken back."""
    festival.refresh_from_db()
    live = {
        str(pk)
        for pk in festival.modules.filter(live_status=ActivityModule.LiveStatus.LIVE).values_list(
            "pk", flat=True
        )
    }
    if festival.status == Festival.Status.LIVE:
        live.add(str(festival.pk))
    rows = ControlAction.objects.filter(pk__in=taps)
    starts = rows.filter(kind=ControlAction.Kind.START).values_list("pk", "changes")
    needed = [pk for pk, changes in starts if any(c["pk"] in live for c in changes)]
    rows.exclude(pk__in=needed).delete()
    now = timezone.now()
    rows.update(undone_at=now, undone_by=actor, label="", updated_at=now)


def _remove(plan: _Plan, actor: MemberProfile) -> None:
    now = timezone.now()
    matches, performances = plan.rows[Match], plan.rows[PerformanceEntry]
    games = set(plan.games.values())
    others = EventRegistration.objects.filter(
        category__module__in=games, status__in=ACTIVE_STATUSES
    ).exclude(category__in=plan.groups)
    # Games in which nobody is left.
    whole = games - set(others.values_list("category__module", flat=True))
    # Read before the matches go: the taps would lose their link to them.
    taps = list(
        ControlAction.objects.filter(
            Q(match__in=matches)
            | Q(performance__in=performances)
            | Q(category__in=plan.groups)
            | Q(module__in=whole)
        ).values_list("pk", flat=True)
    )
    _take_out_of_the_programme(plan)
    for model, _way in WITH_THE_NAMES:
        model.objects.filter(pk__in=plan.rows[model]).delete()

    # The groups and the games are as before anybody played.
    reset_groups(EventCategory.objects.filter(pk__in=plan.groups))
    reset_games(ActivityModule.objects.filter(pk__in=whole))
    for game in ActivityModule.objects.filter(pk__in=games - whole):
        rest(game, actor, now, sure=False)
    event_at_rest(plan.festival.pk, now)

    _drop_taps(plan.festival, taps, actor)
    ScoringRequest.objects.filter(item_id__in=matches).delete()
    forget_gone(plan.festival.pk)
    gone = set().union(*plan.rows.values())
    SyncConflict.objects.filter(entity_id__in=gone).delete()
