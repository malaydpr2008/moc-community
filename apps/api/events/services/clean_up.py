"""Deleting an event with everything under it, and starting the site fresh (ADR 0011).

Both are for Admins and cannot be undone. Whoever asks first sees what goes, and the answer to that
question (``seen``) must still be true when they confirm.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Model, Q, QuerySet
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment, VolunteerWork
from core.history import record
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    CategoryPodium,
    ControlAction,
    DirectPodiumHeat,
    Draw,
    EntryPhoto,
    EventAward,
    EventCategory,
    EventFeedbackNote,
    EventInfo,
    EventNotice,
    EventRegistration,
    Festival,
    IdentityClaimRequest,
    JudgeScore,
    LastingTeam,
    LastingTeamPlayer,
    Match,
    MatchStep,
    NewsPost,
    OtherResult,
    PerformanceEntry,
    PhotoStop,
    PushSubscription,
    RegistrationEditSuggestion,
    RegistrationImport,
    RegistrationRequest,
    ScheduleBlock,
    ScheduleBreak,
    ScheduleTrack,
    ScoringRequest,
    TalentNomination,
    Team,
    TeamMember,
    VolunteerRequest,
)
from events.services.scoring_jobs import forget_gone
from sync_engine.models import SyncConflict

EVENT_DELETED = "event.delete"
FRESH_START = "site.fresh_start"
PRACTICE_MADE = "event.practice"
LISTS_EMPTIED = "event.lists_emptied"
GAME_OUT = "event.game_out"
# After these a phone drops its saved copies.
CLEARINGS = (EVENT_DELETED, FRESH_START, PRACTICE_MADE, LISTS_EMPTIED, GAME_OUT)

# What people and helpers added to an event, and the way from each to its event. A fresh start
# deletes these and keeps the event, its games, groups, rules and contacts.
ADDED_TO_EVENT: tuple[tuple[type[Model], str], ...] = (
    (ControlAction, "festival"),
    (ScheduleBlock, "track__festival"),
    (ScheduleTrack, "festival"),
    (ScheduleBreak, "festival"),
    (JudgeScore, "entry__category__module__festival"),
    (MatchStep, "match__category__module__festival"),
    (PerformanceEntry, "category__module__festival"),
    (CategoryPodium, "category__module__festival"),
    (DirectPodiumHeat, "category__module__festival"),
    (Match, "category__module__festival"),
    (Draw, "category__module__festival"),
    (RegistrationEditSuggestion, "festival"),
    (IdentityClaimRequest, "festival"),
    (RegistrationRequest, "festival"),
    (PhotoStop, "festival"),
    # Its files go with each row (services/entry_photos.py).
    (EntryPhoto, "registration__category__module__festival"),
    (EventRegistration, "category__module__festival"),
    (Team, "category__module__festival"),
    (TalentNomination, "festival"),
    (EventAward, "festival"),
    (EventFeedbackNote, "festival"),
    (EventNotice, "festival"),
    (RegistrationImport, "festival"),
    (PushSubscription, "festival"),
    (VolunteerRequest, "festival"),
    (ScoringRequest, "festival"),
    (OtherResult, "match__category__module__festival"),
    (NewsPost, "festival"),
)
SETUP_OF_EVENT = (ActivityModule, EventCategory, EventInfo)


class CleanUpError(Exception):
    def __init__(self, code: str, http_status: int = 400) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status


def last_clearing() -> datetime | None:
    """Phones that last synced before this still hold deleted records."""
    return (
        HistoryEntry.objects.filter(action__in=CLEARINGS)
        .order_by("-created_at")
        .values_list("created_at", flat=True)
        .first()
    )


def _ids(queryset: QuerySet, field: str = "pk") -> set[UUID]:
    return {value for value in queryset.values_list(field, flat=True) if value}


def _people_in(festivals: Q) -> set[UUID]:
    """Everyone with an entry, a place in a team, a request, a nomination or a prize there."""
    found: set[UUID] = set()
    for model, path, field in (
        (EventRegistration, "category__module__festival", "member_id"),
        (TeamMember, "team__category__module__festival", "member_id"),
        (RegistrationRequest, "festival", "matched_member_id"),
        (TalentNomination, "festival", "linked_member_id"),
        (EventAward, "festival", "member_id"),
    ):
        inside = Festival.objects.filter(festivals)
        found |= _ids(model.objects.filter(**{f"{path}__in": inside}), field)
    return found


def _lasting_teams_only_in(festival: Festival) -> QuerySet[LastingTeam]:
    here = Team.objects.filter(category__module__festival=festival, lasting_team__isnull=False)
    elsewhere = Team.objects.exclude(category__module__festival=festival)
    return LastingTeam.objects.filter(
        pk__in=_ids(here, "lasting_team_id") - _ids(elsewhere, "lasting_team_id"),
        created_at__gte=festival.created_at,
    )


def _people_only_in(festival: Festival) -> QuerySet[MemberProfile]:
    """Cards made for this event: no account, no role, no parent, and nothing in another event."""
    others = _people_in(~Q(pk=festival.pk))
    others |= _ids(
        LastingTeamPlayer.objects.exclude(team__in=_lasting_teams_only_in(festival)), "member_id"
    )
    return MemberProfile.objects.filter(
        pk__in=_people_in(Q(pk=festival.pk)) - others,
        user__isnull=True,
        is_guest_profile=True,
        created_at__gte=festival.created_at,
        linked_guardians__isnull=True,
        role_assignments__isnull=True,
    )


def seal(facts: Any) -> str:
    """A print of what somebody was shown, to see later whether it is still so."""
    text = json.dumps(facts, sort_keys=True, default=str)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _with_seen(counts: dict[str, Any]) -> dict[str, Any]:
    return {**counts, "seen": seal(counts)}


def _contents(festivals: QuerySet[Festival]) -> dict[str, int]:
    inside = {"category__module__festival__in": festivals}
    return {
        "entries": EventRegistration.objects.filter(**inside).count(),
        "matches": Match.objects.filter(**inside).count(),
        "requests": RegistrationRequest.objects.filter(festival__in=festivals).count(),
    }


def _titles(festivals: Iterable[Festival]) -> list[str]:
    return [f.title or f.title_hi or f.slug for f in festivals]


def need_name(festival: Festival, typed: str) -> None:
    """Whoever deletes much types the name of the event, in one of its languages."""
    typed = " ".join(typed.split()).casefold()
    names = {" ".join(t.split()).casefold() for t in (festival.title, festival.title_hi) if t}
    if typed not in (names or {festival.slug}):
        raise CleanUpError("wrong_name")


def _check(festival: Festival, preview: dict[str, Any], confirm: str, seen: str) -> None:
    need_name(festival, confirm)
    if seen != preview["seen"]:
        raise CleanUpError("changed", 409)


def _delete_files(files: Iterable[Any]) -> None:
    """Photos and proofs leave the disk only after the records are really gone."""
    for file in [f for f in files if f]:
        transaction.on_commit(lambda f=file: f.storage.delete(f.name), robust=True)


def _delete_people(people: QuerySet[MemberProfile]) -> None:
    # The record of volunteers outlives everything, and so does the card it belongs to (ADR 0019).
    worked = VolunteerWork.objects.values("member_id")
    people = MemberProfile.objects.filter(pk__in=list(people.values_list("pk", flat=True)))
    people = people.exclude(pk__in=worked)
    _delete_files(p.avatar for p in people.exclude(avatar="").exclude(avatar__isnull=True))
    people.delete()


def _delete_teams(teams: QuerySet[LastingTeam]) -> None:
    _delete_files(t.logo for t in teams.exclude(logo="").exclude(logo__isnull=True))
    teams.delete()


def _delete_news_photos(posts: QuerySet[NewsPost]) -> None:
    _delete_files(f for p in posts for f in (p.photo, p.photo_small))


def _delete_events(festivals: QuerySet[Festival]) -> None:
    _delete_files(file for f in festivals for file in (f.cover, f.organizer_logo))
    _delete_files(n.proof_image for n in TalentNomination.objects.filter(festival__in=festivals))
    _delete_news_photos(NewsPost.objects.filter(festival__in=festivals))
    festivals.delete()


def drop_loose_roles() -> None:
    """Roles for an event, game or team that no longer exists."""
    for field, model in (
        ("scope_festival_id", Festival),
        ("scope_module_id", ActivityModule),
        ("scope_team_id", LastingTeam),
    ):
        RoleAssignment.everything.filter(**{f"{field}__isnull": False}).exclude(
            **{f"{field}__in": model.objects.values("pk")}
        ).delete()
    forget_gone()


# ---- One event -----------------------------------------------------------------------------


def preview_event(festival: Festival) -> dict[str, Any]:
    this = Festival.objects.filter(pk=festival.pk)
    return _with_seen(
        {
            "events": _titles([festival]),
            "games": festival.modules.count(),
            **_contents(this),
            "teams": sorted(t.name for t in _lasting_teams_only_in(festival)),
            "people": _people_only_in(festival).count(),
        }
    )


@transaction.atomic
def delete_event(
    festival: Festival, *, actor: MemberProfile | None, confirm: str, seen: str
) -> dict[str, Any]:
    festival = Festival.objects.select_for_update().get(pk=festival.pk)
    preview = preview_event(festival)
    _check(festival, preview, confirm, seen)
    remove_event(festival)
    record(actor, EVENT_DELETED, "festival", "", preview["events"][0], numbers(preview))
    return preview


def _all_in(festival: Festival, people: set[UUID], teams: set[UUID]) -> set[UUID]:
    found = {festival.pk, *people, *teams, *_ids(festival.modules.all())}
    for model, path in ADDED_TO_EVENT:
        found |= _ids(model.objects.filter(**{path: festival}))
    return found | _ids(EventCategory.objects.filter(module__festival=festival))


def _forget_records(gone: set[UUID]) -> None:
    HistoryEntry.objects.filter(target_id__in=[str(pk) for pk in gone]).delete()
    SyncConflict.objects.filter(entity_id__in=gone).delete()


def drop_tasks(festival: Festival, *, admins: bool = False) -> None:
    """The roles people have here. Event admins stay unless asked."""
    rows = RoleAssignment.everything.filter(
        Q(scope_festival_id=festival.pk) | Q(scope_module_id__in=festival.modules.values("pk"))
    )
    if not admins:
        rows = rows.exclude(role=RoleAssignment.Role.EVENT_ADMIN)
    rows.delete()


def empty_event(festival: Festival, *, keep: tuple[type[Model], ...] = ()) -> None:
    """Only for the practice event: everything in it goes, the event and its admins stay."""
    drop_tasks(festival)
    people = _ids(_people_only_in(festival))
    teams = _ids(_lasting_teams_only_in(festival))
    gone = _all_in(festival, people, teams)
    _delete_files(n.proof_image for n in TalentNomination.objects.filter(festival=festival))
    _delete_news_photos(NewsPost.objects.filter(festival=festival))
    for model, path in ADDED_TO_EVENT:
        if model not in keep:
            model.objects.filter(**{path: festival}).delete()
    festival.modules.all().delete()
    _delete_teams(LastingTeam.objects.filter(pk__in=teams))
    _delete_people(MemberProfile.objects.filter(pk__in=people))
    _forget_records(gone)


def remove_event(festival: Festival) -> None:
    people = _ids(_people_only_in(festival))
    teams = _ids(_lasting_teams_only_in(festival))
    gone = _all_in(festival, people, teams)

    _delete_events(Festival.objects.filter(pk=festival.pk))
    _delete_teams(LastingTeam.objects.filter(pk__in=teams))
    _delete_people(MemberProfile.objects.filter(pk__in=people))
    drop_loose_roles()
    _forget_records(gone)


def numbers(preview: dict[str, Any]) -> dict[str, int]:
    """For the history, which keeps no names of what is gone."""
    return {
        key: len(value) if isinstance(value, list) else value
        for key, value in preview.items()
        if key != "seen"
    }


# ---- The whole site ------------------------------------------------------------------------


def _staff_ids(keep: Festival, with_games: bool) -> set[UUID]:
    """Everyone whose role still means something afterwards."""
    games = _ids(keep.modules.all()) if with_games else set()
    return _ids(
        RoleAssignment.everything.exclude(
            role__in=[RoleAssignment.Role.MEMBER, RoleAssignment.Role.TEAM_MANAGER]
        )
        .filter(Q(scope_festival_id__isnull=True) | Q(scope_festival_id=keep.pk))
        .filter(Q(scope_module_id__isnull=True) | Q(scope_module_id__in=games)),
        "member_id",
    )


def _people_to_go(keep: Festival, actor: MemberProfile, *, games: bool) -> QuerySet[MemberProfile]:
    """Never anyone who signed up, nor the child cards of a signed-up parent (ADR 0018)."""
    stay = _staff_ids(keep, with_games=not games) | {actor.pk}
    return MemberProfile.objects.filter(user__isnull=True, linked_guardians__isnull=True).exclude(
        pk__in=stay
    )


def preview_fresh_start(keep: Festival, *, actor: MemberProfile, games: bool) -> dict[str, Any]:
    others = Festival.objects.exclude(pk=keep.pk)
    gone_games = ActivityModule.objects.filter(festival__in=others)
    return _with_seen(
        {
            "events": _titles(others.filter(is_casual_bucket=False)),
            "games": gone_games.count() + (keep.modules.count() if games else 0),
            **_contents(Festival.objects.all()),
            "teams": sorted(LastingTeam.objects.values_list("name", flat=True)),
            "people": _people_to_go(keep, actor, games=games).count(),
        }
    )


@transaction.atomic
def fresh_start(
    keep: Festival,
    *,
    actor: MemberProfile,
    games: bool,
    confirm: str,
    seen: str,
) -> dict[str, Any]:
    """Delete all entries, results, teams, cards without an account and other events."""
    keep = Festival.objects.select_for_update().get(pk=keep.pk)
    preview = preview_fresh_start(keep, actor=actor, games=games)
    _check(keep, preview, confirm, seen)
    people_ids = _ids(_people_to_go(keep, actor, games=games))

    _delete_events(Festival.objects.exclude(pk=keep.pk))
    _delete_files(n.proof_image for n in TalentNomination.objects.filter(festival=keep))
    _delete_news_photos(NewsPost.objects.filter(festival=keep))
    for model, path in ADDED_TO_EVENT:
        model.objects.filter(**{path: keep}).delete()
    _delete_teams(LastingTeam.objects.all())
    _delete_people(MemberProfile.objects.filter(pk__in=people_ids))
    if games:
        keep.modules.all().delete()
    _reset_setup(keep)
    drop_loose_roles()
    SyncConflict.objects.all().delete()
    HistoryEntry.objects.all().delete()  # It names the people who are gone.
    record(actor, FRESH_START, "festival", keep.pk, _titles([keep])[0], numbers(preview))
    return preview


def _reset_setup(festival: Festival) -> None:
    """Games as they were before anybody played, and lists that can be filled again."""
    Festival.objects.filter(pk=festival.pk).update(lists_locked=False, updated_at=timezone.now())
    reset_games(festival.modules.all())
    reset_groups(EventCategory.objects.filter(module__festival=festival))


def reset_games(games: QuerySet[ActivityModule]) -> None:
    games.update(
        live_status=ActivityModule.LiveStatus.UPCOMING,
        live_started_at=None,
        live_ended_at=None,
        live_updated_by=None,
        updated_at=timezone.now(),
    )


def reset_groups(groups: QuerySet[EventCategory]) -> None:
    groups.update(
        winners_published=False,
        winners_published_at=None,
        calling_queue_locked=False,
        calling_queue_locked_at=None,
        stage_started_at=None,
        stage_over_at=None,
        calling_session_starts_at=None,
        updated_at=timezone.now(),
    )
