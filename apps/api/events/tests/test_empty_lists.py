"""Spec 077: all names of a group, a game or the whole event go in one step. Made-up people only."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import GuardianLink, MemberProfile, RoleAssignment, VolunteerWork
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events import models as m
from events.services import clean_up, draws, empty_lists
from events.services.event_history import last_changes
from events.services.import_undo import undo_import
from events.tests.control_client import act, make_admin, make_event, make_game, make_knockout
from events.tests.file_trials import (
    bring,
    card,
    enter,
    game,
    group,
    made_up_event,
    on_site,
    people,
    team_page,
)
from sync_engine.models import SyncConflict
from sync_engine.services import build_pull_delta

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role
Admin = tuple[APIClient, MemberProfile]


@pytest.fixture(autouse=True)
def _apart(settings: Any, tmp_path: Any) -> Any:
    settings.MEDIA_ROOT = tmp_path
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def admin() -> Admin:
    client, person = _person("admin@example.test", "Boss", Role.ADMIN)
    # Somebody with a role is no name of a list.
    MemberProfile.objects.filter(pk=person.pk).update(created_at=timezone.now() - timedelta(days=9))
    return client, person


@pytest.fixture
def fest() -> m.Festival:
    fest = made_up_event()
    game(fest, "Board", "Singles", ("Pairs", "DOUBLES", {}))
    game(fest, "Rope", ("Men", "TEAM", {"playing": 3}))
    return fest


def url(fest: m.Festival) -> str:
    return f"/api/v1/festivals/{fest.slug}/empty/"


def look(admin: Admin, fest: m.Festival, **where: Any) -> dict[str, Any]:
    res = admin[0].get(url(fest), {k: str(v) for k, v in where.items()})
    assert res.status_code == 200, res.content
    assert res["Cache-Control"] == "private, no-store"
    return res.json()


def ask(admin: Admin, fest: m.Festival, seen: str = "", **body: Any) -> Any:
    where = {k: str(body.pop(k)) for k in ("game", "group") if k in body}
    seen = seen or look(admin, fest, **where)["seen"]
    return admin[0].post(url(fest), {**where, "seen": seen, **body}, format="json")


def remove(admin: Admin, fest: m.Festival, **body: Any) -> dict[str, Any]:
    res = ask(admin, fest, confirm=fest.title, **body)
    assert res.status_code == 200, res.content
    return res.json()


# ---- What goes and what stays -------------------------------------------------------------------


def test_one_group_one_game_and_the_whole_event(admin: Admin, fest: m.Festival) -> None:
    singles, pairs = group(fest, "Board", "Singles"), group(fest, "Board", "Pairs")
    men = group(fest, "Rope", "Men")
    asha, bina, dev = card("Asha One"), card("Bina Two"), card("Dev Four")
    enter(singles, asha)
    enter(singles, bina)
    enter(pairs, bina, card("Chaya Three"))
    enter(men, dev, "Only A Name", name="Lions")

    shown = look(admin, fest, group=singles.pk)
    assert (shown["entries"], shown["people"], shown["people_stay"]) == (2, 1, 1)
    assert not shown["type_name"] and not shown["locked"]
    done = remove(admin, fest, group=singles.pk)
    assert (done["entries"], done["people"]) == (2, 1)
    assert on_site(fest) == [
        "Board · Pairs · Bina Two & Chaya Three",
        "Rope · Men · Lions: Dev Four, Only A Name",
    ]
    assert people() == ["Bina Two", "Boss", "Chaya Three", "Dev Four"]

    done = remove(admin, fest, game=fest.modules.get(name="Board").pk)
    assert (done["entries"], done["people"]) == (1, 2)
    assert on_site(fest) == ["Rope · Men · Lions: Dev Four, Only A Name"]

    assert look(admin, fest)["type_name"]
    done = remove(admin, fest)
    assert (done["entries"], done["people"]) == (1, 1)
    assert on_site(fest) == [] and people() == ["Boss"]
    assert not m.Team.objects.exists()
    # The games and their groups are there for the next list.
    assert sorted(m.EventCategory.objects.values_list("name", flat=True)) == [
        "Men",
        "Pairs",
        "Singles",
    ]
    rows = HistoryEntry.objects.filter(action=clean_up.LISTS_EMPTIED).order_by("created_at")
    assert [(r.target_type, r.target_label, r.changes["entries"]) for r in rows] == [
        ("category", "Board — Singles", 2),
        ("module", "Board", 1),
        ("festival", "Meet", 1),
    ]


def test_a_card_stays_when_anything_else_needs_it(admin: Admin, fest: m.Festival) -> None:
    """ADR 0018: nobody who signed up goes, nor the child of somebody who did."""
    singles = group(fest, "Board", "Singles")
    _, signed_up = _person("member@example.test", "Has Account")
    child = card("Child Of A Member")
    GuardianLink.objects.create(guardian=signed_up, child=child)
    guide = card("Has A Role")
    RoleAssignment.objects.create(member=guide, role=Role.JOURNALIST, scope_festival_id=fest.pk)
    helper = card("Has Points")
    VolunteerWork.objects.create(
        member=helper, work="RESULT", key="a", points=2, done_at=timezone.now()
    )
    elsewhere = card("In Another Event")
    other = made_up_event("other")
    game(other, "Board", "Singles")
    enter(group(other, "Board", "Singles"), elsewhere)
    asked = card("Sent The Form")
    m.RegistrationRequest.objects.create(
        festival=fest, reference_code="DIG-1", full_name="Sent The Form", matched_member=asked
    )
    by_hand = card("From The Members Page", added_by=admin[1])
    old = card("Was Here Before")
    MemberProfile.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=9))
    goes = card("Only In This List")
    everybody = (signed_up, child, guide, helper, elsewhere, asked, by_hand, old, goes)
    for person in everybody:
        enter(singles, person)

    shown = look(admin, fest)
    assert (shown["entries"], shown["people"], shown["people_stay"]) == (9, 1, 8)
    assert remove(admin, fest)["people"] == 1
    assert people() == sorted(["Boss", *(p.full_name for p in everybody if p != goes)])
    assert VolunteerWork.objects.get().points == 2
    assert on_site(other) == ["Board · Singles · In Another Event"]
    # Hidden for 30 days, so that a site admin can bring the card back.
    goes.refresh_from_db()
    assert goes.deleted_at is not None and goes.claim_code is None


def test_who_came_from_a_file_goes_and_who_is_in_no_list_any_more(
    admin: Admin, fest: m.Festival
) -> None:
    bring(fest, "# Board\n## Singles\n- Asha One | Village: Rampur\n- Bina Two\n- Dev Four\n")
    MemberProfile.objects.filter(full_name__contains=" ").exclude(pk=admin[1].pk).update(
        added_by=admin[1]
    )
    # Taken off one by one before: the card of Asha was left without a list.
    m.EventRegistration.objects.get(member__full_name="Asha One").delete()
    singles = group(fest, "Board", "Singles")
    shown = look(admin, fest, group=singles.pk)
    assert (shown["entries"], shown["people"]) == (2, 2)
    assert look(admin, fest)["people"] == 3
    remove(admin, fest)
    assert people() == ["Boss"]


def test_the_cards_can_stay(admin: Admin, fest: m.Festival) -> None:
    page = team_page("Lions", "Rope", card("Dev Four"))
    enter(group(fest, "Rope", "Men"), card("Asha One"), name="Lions", page=page)
    done = remove(admin, fest, people=False)
    assert (done["entries"], done["people"], done["teams"]) == (1, 0, [])
    assert people() == ["Asha One", "Boss", "Dev Four"] and m.LastingTeam.objects.exists()


def test_pages_of_teams(admin: Admin, fest: m.Festival) -> None:
    men = group(fest, "Rope", "Men")
    bring(fest, "# Rope\n## Men\n### Tigers\n- Asha One (C)\n- Bina Two\n")
    tigers = m.LastingTeam.objects.get(name="Tigers")
    pages = {
        name: team_page(name, "Rope") for name in ("Logo", "Lead", "Edited", "Twice", "Old", "Free")
    }
    for name in ("Logo", "Lead", "Edited", "Twice", "Old"):
        enter(men, card(f"One Of {name}"), name=name, page=pages[name])
    pages["Logo"].logo.save("logo.png", ContentFile(b"x"))
    _, lead = _person("lead@example.test", "Lead")
    RoleAssignment.objects.create(
        member=lead, role=Role.TEAM_MANAGER, scope_team_id=pages["Lead"].pk
    )
    HistoryEntry.objects.create(
        action="team.edit", target_type="team", target_id=str(pages["Edited"].pk)
    )
    other = made_up_event("other")
    game(other, "Rope", ("Men", "TEAM", {"playing": 3}))
    enter(group(other, "Rope", "Men"), card("Elsewhere"), name="Twice", page=pages["Twice"])
    m.LastingTeam.objects.filter(pk=pages["Old"].pk).update(
        created_at=timezone.now() - timedelta(days=9)
    )

    shown = look(admin, fest, group=men.pk)
    assert (shown["teams"], shown["teams_stay"]) == (["Tigers"], 5)
    # For the whole event also a page that stands in no list at all.
    assert look(admin, fest)["teams"] == ["Free", "Tigers"]
    done = remove(admin, fest, group=men.pk)
    assert done["teams"] == ["Tigers"]
    assert not m.LastingTeam.objects.filter(pk=tigers.pk).exists()
    assert m.LastingTeam.objects.count() == 6
    # Who stands on a page that stays keeps the card.
    assert set(people()) == {
        "Boss",
        "Lead",
        "Elsewhere",
        *(f"One Of {n}" for n in ("Logo", "Lead", "Edited", "Twice", "Old")),
    }


# ---- Draws, matches, results, the programme ------------------------------------------------------


def crowded(fest: m.Festival, boss: MemberProfile) -> dict[str, Any]:
    """One game with a draw, a race and a stage, each with everything that can hang on a name."""
    now = timezone.now()
    singles = group(fest, "Board", "Singles")
    regs = [enter(singles, card(f"Player {n}")) for n in range(1, 4)]
    enter(singles, card("Went Home"), status="WITHDRAWN")
    draw = draws.quick_draw(singles, boss)
    match = m.Match.objects.filter(category=singles).exclude(score_payload__has_key="bye").first()
    assert match is not None and m.Match.objects.filter(score_payload__has_key="bye").exists()
    run = make_game(fest, "Run", template_type="RACE_TIME")
    race = m.EventCategory.objects.create(
        module=run, name="All", format="DIRECT_PODIUM", winners_published=True
    )
    fast = enter(race, card("Fast One"))
    m.CategoryPodium.objects.create(category=race, rank=1, registration=fast)
    m.DirectPodiumHeat.objects.create(category=race, participant_registration_ids=[str(fast.pk)])
    songs = make_game(fest, "Songs", template_type="JUDGE_RUBRIC", live_status="LIVE")
    stage = m.EventCategory.objects.create(
        module=songs, name="Solo", stage_started_at=now, calling_queue_locked=True
    )
    voice = enter(stage, card("Voice One"))
    turn = m.PerformanceEntry.objects.create(category=stage, registration=voice, status="COMPLETED")
    m.JudgeScore.objects.create(entry=turn, judge_member=boss)
    photo = m.EntryPhoto(registration=voice, added_by=boss)
    photo.photo.save("a.jpg", ContentFile(b"x"), save=False)
    photo.photo_small.save("b.jpg", ContentFile(b"x"), save=False)
    photo.save()
    m.PhotoStop.objects.create(festival=fest, registration=voice)
    m.PhotoStop.objects.create(festival=fest, category=stage)
    m.RegistrationEditSuggestion.objects.create(
        festival=fest, reference_code="E-1", registration=voice, target_member=voice.member
    )
    m.Follow.objects.create(member=boss, registration=voice)
    # A place with one match and one whole programme, and a place with one match only.
    hall = m.ScheduleTrack.objects.create(festival=fest, title="Hall")
    court = m.ScheduleTrack.objects.create(festival=fest, title="Court")
    m.ScheduleBlock.objects.create(
        track=hall, category=stage, state="IN_PROGRESS", actual_started_at=now
    )
    m.ScheduleBlock.objects.create(track=hall, category=stage, performance=turn)
    m.ScheduleBlock.objects.create(track=court, category=singles, match=match)
    m.ScoringRequest.objects.create(festival=fest, item_id=match.pk, member=boss)
    m.ControlAction.objects.create(festival=fest, kind="READY", match=match, made_at=now)
    m.ControlAction.objects.create(festival=fest, kind="BREAK", made_at=now)
    m.NewsPost.objects.create(
        festival=fest, kind="RESULT", match=match, category=race, line="Well done"
    )
    m.EventNotice.objects.create(festival=fest, author=boss)
    SyncConflict.objects.create(entity_type="Match", entity_id=match.pk, incoming_actor=boss)
    return {
        "draw": draw,
        "match": match,
        "race": race,
        "stage": stage,
        "photo": photo,
        "regs": regs,
    }


def test_everything_that_hangs_on_the_names_goes_and_nothing_else(
    admin: Admin, fest: m.Festival, django_capture_on_commit_callbacks: Any
) -> None:
    made = crowded(fest, admin[1])
    shown = look(admin, fest)
    assert {
        k: shown[k] for k in ("entries", "withdrawn", "draws", "matches", "played", "stage")
    } == {
        "entries": 5,
        "withdrawn": 1,
        "draws": 1,
        "matches": 2,
        "played": 0,
        "stage": 1,
    }
    assert (shown["on_stage"], shown["results"], shown["photos"], shown["lines"]) == (1, 1, 1, 2)
    files = [made["photo"].photo, made["photo"].photo_small]
    with django_capture_on_commit_callbacks(execute=True):
        done = remove(admin, fest)
    assert {k: v for k, v in done.items() if k not in ("seen",)} == {
        k: v for k, v in shown.items() if k not in ("seen",)
    }
    assert not any(f.storage.exists(f.name) for f in files)

    for model, _way in empty_lists.WITH_THE_NAMES:
        if model is not m.PhotoStop:
            assert not model.objects.exists(), model
    for model in (
        m.TeamMember,
        m.JudgeScore,
        m.MatchStep,
        m.Follow,
        m.ScoringRequest,
        SyncConflict,
    ):
        assert not model.objects.exists(), model
    # What belongs to a group, a game or the event is still there.
    assert m.PhotoStop.objects.get().category == made["stage"]
    assert m.NewsPost.objects.get().line == "Well done" and m.EventNotice.objects.exists()
    assert m.ControlAction.objects.get().kind == "BREAK"
    line = m.ScheduleBlock.objects.get()
    assert (line.track.title, line.state, line.actual_started_at) == ("Hall", "QUEUED", None)
    assert not m.ScheduleTrack.objects.filter(title="Court").exists()
    assert set(m.ActivityModule.objects.values_list("live_status", flat=True)) == {"UPCOMING"}
    made["race"].refresh_from_db()
    made["stage"].refresh_from_db()
    assert not made["race"].winners_published
    assert made["stage"].stage_started_at is None and not made["stage"].calling_queue_locked


def test_other_games_are_not_touched(admin: Admin, fest: m.Festival) -> None:
    made = crowded(fest, admin[1])

    def rest_of_it() -> dict[str, Any]:
        kept = (
            m.CategoryPodium,
            m.DirectPodiumHeat,
            m.PerformanceEntry,
            m.JudgeScore,
            m.EntryPhoto,
            m.PhotoStop,
            m.RegistrationEditSuggestion,
            m.Follow,
            m.NewsPost,
            m.EventNotice,
        )
        return {
            **{x.__name__: list(x.objects.order_by("pk").values()) for x in kept},
            "groups": list(
                m.EventCategory.objects.exclude(module__name="Board").order_by("pk").values()
            ),
            "games": list(m.ActivityModule.objects.exclude(name="Board").order_by("pk").values()),
            "names": [x for x in on_site(fest) if not x.startswith("Board")],
            "lines": list(
                m.ScheduleBlock.objects.filter(track__title="Hall").order_by("pk").values()
            ),
        }

    before = rest_of_it()
    m.NewsPost.objects.update(match=None)
    before["NewsPost"] = rest_of_it()["NewsPost"]
    done = remove(admin, fest, game=fest.modules.get(name="Board").pk)
    assert (done["entries"], done["withdrawn"], done["people"]) == (3, 1, 4)
    assert rest_of_it() == before
    assert not m.Draw.objects.filter(pk=made["draw"].pk).exists()


def test_a_match_that_was_played_asks_for_the_name(admin: Admin) -> None:
    """The first tap made the game and the event live. When nothing is left, both are as before."""
    event = make_event(0)
    net = make_game(event)
    matches = make_knockout(net)
    owner, boss = admin
    scorer = card("Scorer One")
    RoleAssignment.objects.create(
        member=scorer,
        role=Role.MATCH_SCORER,
        scope_festival_id=event.pk,
        scope_item_id=matches["one"].pk,
    )
    assert act(owner, "START", matches["one"])["status"] == "APPLIED"
    event.refresh_from_db()
    net.refresh_from_db()
    assert (event.status, net.live_status) == ("LIVE", "LIVE")
    HistoryEntry.objects.all().delete()

    singles = matches["one"].category
    shown = look(admin, event, group=singles.pk)
    assert (shown["matches"], shown["played"], shown["type_name"]) == (3, 1, True)
    for typed in ("", "Something"):
        res = ask(admin, event, group=singles.pk, confirm=typed)
        assert (res.status_code, res.json()["code"]) == (400, "wrong_name")
    assert m.Match.objects.count() == 3 and not HistoryEntry.objects.exists()

    remove(admin, event, group=singles.pk)
    event.refresh_from_db()
    net.refresh_from_db()
    assert (event.status, net.live_status) == ("REGISTRATION_CLOSED", "UPCOMING")
    assert not m.Match.objects.exists() and not m.ControlAction.objects.exists()
    assert not RoleAssignment.everything.filter(role=Role.MATCH_SCORER).exists()


def test_a_game_stays_live_while_another_group_plays(admin: Admin) -> None:
    event = make_event(0)
    net = make_game(event)
    here, there = make_knockout(net), make_knockout(net)
    act(admin[0], "START", here["one"])
    act(admin[0], "START", there["one"])
    remove(admin, event, group=here["one"].category_id)
    net.refresh_from_db()
    event.refresh_from_db()
    assert (net.live_status, event.status) == ("LIVE", "LIVE")
    there["one"].refresh_from_db()
    assert there["one"].status == "IN_PROGRESS"
    # The first start is taken back, and still knows how the event was before it.
    first, second = m.ControlAction.objects.order_by("made_at")
    assert (first.undone_by, first.label, second.undone_at) == (admin[1], "", None)
    remove(admin, event, group=there["one"].category_id)
    net.refresh_from_db()
    event.refresh_from_db()
    assert (net.live_status, event.status) == ("UPCOMING", "REGISTRATION_CLOSED")


# ---- A game goes out of the event ----------------------------------------------------------------


def take_out(admin: Admin, fest: m.Festival, name: str) -> Any:
    return admin[0].delete(f"/api/v1/modules/{fest.modules.get(name=name).pk}/")


def test_a_game_goes_out_with_its_groups_and_names(admin: Admin, fest: m.Festival) -> None:
    board, rope = fest.modules.get(name="Board"), fest.modules.get(name="Rope")
    singles, pairs = group(fest, "Board", "Singles"), group(fest, "Board", "Pairs")
    men, asha = group(fest, "Rope", "Men"), card("Asha One")
    for person in (asha, card("Bina Two"), card("Chaya Three")):
        enter(singles, person)
    enter(singles, card("Went Home"), status="WITHDRAWN")
    enter(pairs, asha, card("Dev Four"))
    enter(men, card("Esha Five"), name="Lions")
    draws.quick_draw(singles, admin[1])
    # A list for the judges that has not begun goes too, like a draw in which nothing was played.
    m.PerformanceEntry.objects.create(category=pairs, registration=pairs.registrations.get())
    helper = card("Helper")
    for its in (board, rope):
        RoleAssignment.objects.create(member=helper, role=Role.JOURNALIST, scope_module_id=its.pk)
    table = m.ScheduleTrack.objects.create(festival=fest, title="Table", activity_module=board)
    hall = m.ScheduleTrack.objects.create(festival=fest, title="Hall")
    for place, its in ((table, singles), (hall, pairs), (hall, men)):
        m.ScheduleBlock.objects.create(track=place, category=its)
    names = people()

    assert take_out(admin, fest, "Board").status_code == 204
    assert list(fest.modules.values_list("name", flat=True)) == ["Rope"]
    assert on_site(fest) == ["Rope · Men · Lions: Esha Five"] and people() == names
    assert RoleAssignment.objects.get(member=helper).scope_module_id == rope.pk
    assert m.ScheduleTrack.objects.get() == hall and m.ScheduleBlock.objects.get().category == men
    for model in (m.Draw, m.Match, m.PerformanceEntry):
        assert not model.objects.exists(), model
    row = HistoryEntry.objects.get(action=clean_up.GAME_OUT)
    assert row.changes == {"groups": 2, "entries": 4}
    assert [(c["action"], c["label"]) for c in last_changes(fest)] == [(clean_up.GAME_OUT, "Board")]


@pytest.mark.parametrize("what", ["match", "stage", "winners", "photo"])
def test_a_game_with_a_result_does_not_go_out(admin: Admin, fest: m.Festival, what: str) -> None:
    made = crowded(fest, admin[1])
    m.CategoryPodium.objects.all().delete()
    m.EventCategory.objects.update(winners_published=False)
    m.JudgeScore.objects.all().delete()
    m.PerformanceEntry.objects.update(status="SCHEDULED")
    game_of = {"match": "Board", "stage": "Songs", "winners": "Run", "photo": "Songs"}[what]
    if what != "photo":
        m.EntryPhoto.objects.all().delete()
    if what == "match":
        m.Match.objects.filter(pk=made["match"].pk).update(status="IN_PROGRESS")
    if what == "stage":
        m.PerformanceEntry.objects.update(status="ON_STAGE")
    if what == "winners":
        winner = made["race"].registrations.get()
        m.CategoryPodium.objects.create(category=made["race"], rank=1, registration=winner)
    before = on_site(fest)
    res = take_out(admin, fest, game_of)
    assert (res.status_code, res.json()["code"]) == (409, "played")
    assert on_site(fest) == before and not HistoryEntry.objects.filter(action=clean_up.GAME_OUT)
    # Its names go first, with everything shown before. Then the game can go.
    remove(admin, fest, game=fest.modules.get(name=game_of).pk)
    assert take_out(admin, fest, game_of).status_code == 204


def test_a_game_stays_while_an_entry_for_it_waits(admin: Admin, fest: m.Festival) -> None:
    waiting = m.RegistrationRequest.objects.create(
        festival=fest,
        reference_code="DIG-1",
        full_name="Sent The Form",
        items=[{"category_id": str(group(fest, "Board", "Singles").pk)}],
    )
    res = take_out(admin, fest, "Board")
    assert (res.status_code, res.json()["code"]) == (409, "has_waiting_requests")
    assert take_out(admin, fest, "Rope").status_code == 204
    m.RegistrationRequest.objects.filter(pk=waiting.pk).update(status="REJECTED")
    assert take_out(admin, fest, "Board").status_code == 204


def test_a_group_that_goes_leaves_no_line_in_the_programme(admin: Admin, fest: m.Festival) -> None:
    singles, pairs = group(fest, "Board", "Singles"), group(fest, "Board", "Pairs")
    table = m.ScheduleTrack.objects.create(festival=fest, title="Table")
    hall = m.ScheduleTrack.objects.create(festival=fest, title="Hall")
    for place, its in ((table, singles), (hall, singles), (hall, pairs)):
        m.ScheduleBlock.objects.create(track=place, category=its, title=its.name)
    assert admin[0].delete(f"/api/v1/categories/{singles.pk}/").status_code == 204
    assert [b.title for b in m.ScheduleBlock.objects.all()] == ["Pairs"]
    assert m.ScheduleTrack.objects.get() == hall


def test_only_site_admins_take_a_game_out(admin: Admin) -> None:
    event = make_event(0)
    net = make_game(event)
    helper, _ = make_admin(event)
    plain, _ = _person("plain@example.test", "Plain")
    for client in (helper, plain, APIClient()):
        assert client.delete(f"/api/v1/modules/{net.pk}/").status_code in (401, 403)
    assert event.modules.count() == 1


# ---- A wrong file, and then the right one --------------------------------------------------------

LISTS = """
# Board
## Singles
- Asha One / आशा | Village: Rampur
- Bina Two | Mobile: 98250 00002
- Chaya Three
## Pairs
- Asha One & Bina Two
# Rope
## Men
### Lions / शेर
- Dev Four (C) | Village: Sitapur
- Esha Five
### Tigers
- Gita Six (C)
"""


def test_the_copy_that_was_taken_first_brings_everything_back(
    admin: Admin, fest: m.Festival
) -> None:
    bring(fest, LISTS)
    before, names = on_site(fest), people()
    copy = admin[0].get("/api/v1/festivals/meet/files/entries.xlsx?for=staff&hindi=1").content
    remove(admin, fest)
    assert on_site(fest) == [] and people() == ["Boss"]
    result = bring(fest, copy, name="copy.xlsx")
    assert on_site(fest) == before and people() == names
    assert result["left"] == [] or {x["why"] for x in result["left"]} == {"title"}
    assert MemberProfile.objects.get(full_name="Bina Two", deleted_at=None).phone == "+919825000002"
    assert MemberProfile.objects.get(full_name="Asha One", deleted_at=None).full_name_hi == "आशा"
    assert m.Team.objects.get(name="Lions").name_hi == "शेर"


def test_a_file_can_still_be_taken_back_afterwards(admin: Admin, fest: m.Festival) -> None:
    """The groups and games that the wrong file has made go with it."""
    result = bring(fest, LISTS + "# Kites\nKind: Fun game\n## Everybody\n- Hema Seven\n")
    remove(admin, fest)
    assert fest.modules.filter(name="Kites").exists()
    done = undo_import(fest, uuid.UUID(result["import_id"]), actor=admin[1])
    assert (done["games"], done["groups"], done["kept"]) == (1, 1, [])
    assert not fest.modules.filter(name="Kites").exists()


# ---- Who may, and when nothing goes --------------------------------------------------------------


def test_nothing_goes_when_it_is_not_as_it_was_shown(admin: Admin, fest: m.Festival) -> None:
    singles = group(fest, "Board", "Singles")
    enter(singles, card("Asha One"))
    seen = look(admin, fest, group=singles.pk)["seen"]
    enter(singles, card("Came Meanwhile"))
    res = ask(admin, fest, seen, group=singles.pk)
    assert (res.status_code, res.json()["code"]) == (409, "changed")
    assert len(on_site(fest)) == 2 and people() == ["Asha One", "Boss", "Came Meanwhile"]


def test_locked_lists_stay_also_for_a_site_admin(admin: Admin, fest: m.Festival) -> None:
    enter(group(fest, "Board", "Singles"), card("Asha One"))
    m.Festival.objects.filter(pk=fest.pk).update(lists_locked=True)
    shown = look(admin, fest)
    assert shown["locked"] and shown["entries"] == 1
    res = ask(admin, fest, confirm="Meet")
    assert (res.status_code, res.json()["code"]) == (409, "lists_locked")
    assert len(on_site(fest)) == 1


def test_only_site_admins_and_only_in_this_event(admin: Admin) -> None:
    event = make_event(0)
    make_knockout(make_game(event))
    helper, _ = make_admin(event)
    plain, _ = _person("plain@example.test", "Plain")
    for client in (helper, plain, APIClient()):
        assert client.get(url(event)).status_code in (401, 403)
        body = {"confirm": event.title, "seen": "x"}
        assert client.post(url(event), body, format="json").status_code in (401, 403)
    assert m.EventRegistration.objects.count() == 4

    other = made_up_event("other")
    game(other, "Board", "Singles")
    strange = {"game": other.modules.get().pk, "group": group(other, "Board", "Singles").pk}
    for name, pk in strange.items():
        assert admin[0].get(url(event), {name: str(pk)}).status_code == 404
        body = {name: str(pk), "seen": "x", "confirm": event.title}
        assert admin[0].post(url(event), body, format="json").status_code == 404


def test_no_name_of_a_person_is_told(admin: Admin, fest: m.Festival) -> None:
    enter(group(fest, "Board", "Singles"), card("Asha One", phone="+919825000001"))
    assert "Asha" not in str(look(admin, fest))
    assert "Asha" not in str(remove(admin, fest))
    assert "Asha" not in str(list(HistoryEntry.objects.values()))


def test_phones_drop_their_saved_copies(admin: Admin, fest: m.Festival) -> None:
    enter(group(fest, "Board", "Singles"), card("Asha One"))
    since = (timezone.now() - timedelta(minutes=1)).isoformat()
    assert not build_pull_delta(admin[1], since)["reset"]
    remove(admin, fest)
    assert build_pull_delta(admin[1], since)["reset"]


def test_entries_that_people_sent_themselves_are_counted(admin: Admin, fest: m.Festival) -> None:
    singles = group(fest, "Board", "Singles")
    _, member = _person("member@example.test", "Has Account")
    enter(singles, member, registered_by=member)
    sent = enter(singles, card("Sent The Form"), registered_by=admin[1])
    m.RegistrationRequest.objects.create(
        festival=fest,
        reference_code="DIG-1",
        full_name="Sent The Form",
        status="APPROVED",
        created_registration_ids=[str(sent.pk)],
    )
    enter(singles, card("From The File"), registered_by=admin[1])
    shown = look(admin, fest)
    assert (shown["entries"], shown["by_themselves"]) == (3, 2)
    remove(admin, fest)
    assert m.RegistrationRequest.objects.count() == 1  # What people sent stays to be read.


# ---- For whoever changes the site later ----------------------------------------------------------

# What names one of these rows, and what happens to it. A new kind of record has to be added here,
# or to `empty_lists.WITH_THE_NAMES`.
GOES_ALONG = {
    m.TeamMember,
    m.JudgeScore,
    m.MatchLineup,
    m.MatchStep,
    m.MatchFollow,
    m.OtherResult,
    m.Follow,
    m.ScheduleBlock,
    m.ControlAction,
}
STAYS = {
    m.NewsPost: "written by people, and it tells what happened",
}


def test_every_kind_of_record_on_a_name_is_accounted_for() -> None:
    goes = {model for model, _ in empty_lists.WITH_THE_NAMES}
    on_a_name = {m.EventRegistration, m.Team, m.Match, m.PerformanceEntry, m.Draw}
    for model in m.Festival._meta.apps.get_models():
        for field in model._meta.fields:
            if field.is_relation and field.related_model in on_a_name:
                assert model in goes | GOES_ALONG | set(STAYS), model.__name__


def test_the_number_of_questions_does_not_grow_with_the_lists(
    admin: Admin, fest: m.Festival
) -> None:
    def count(where: Any) -> int:
        with CaptureQueriesContext(connection) as asked:
            where()
        return len(asked)

    enter(group(fest, "Board", "Singles"), card("Asha One"))
    few = count(lambda: empty_lists.preview(fest))
    for n in range(12):
        game(fest, f"Game {n}", "A", "B")
        for label in "AB":
            enter(group(fest, f"Game {n}", label), card(f"Player {n} {label}"))
    assert count(lambda: empty_lists.preview(fest)) == few
    asked = count(lambda: remove(admin, fest))
    assert asked < 160, asked
