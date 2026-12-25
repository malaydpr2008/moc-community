"""Spec 065: a team is entered by its name; its players come later. Made-up people only."""

from __future__ import annotations

import threading
from io import BytesIO

import openpyxl
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection

from accounts.models import MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from events.models import (
    ActivityModule,
    BracketTemplate,
    EventCategory,
    EventRegistration,
    Festival,
    LastingTeam,
    Match,
    Team,
    TeamGame,
    TeamMember,
)
from events.services import draws, readiness
from events.services.team_people import has_own_name, team_label_hi


def _setup(name: str = "Bat and Ball"):  # noqa: ANN202
    fest = Festival.objects.create(title="Winter Meet", slug="winter-meet", is_published=True)
    game = ActivityModule.objects.create(
        festival=fest, name=name, name_hi="खेल", template_type="CRICKET_INNINGS"
    )
    group = EventCategory.objects.create(module=game, name="Open", entry_type="TEAM")
    org, org_p = _person("org@samaj.test", "Org")
    RoleAssignment.objects.create(member=org_p, role="ADMIN")
    return fest, game, group, org, org_p


def _url(group: EventCategory) -> str:
    return f"/api/v1/categories/{group.id}/team-entry/by-name/"


def _add(client, group, *names, playing=6):  # noqa: ANN001, ANN002, ANN202
    return client.post(_url(group), {"names": list(names), "playing": playing}, format="json")


def _reg(group: EventCategory, name: str) -> EventRegistration:
    return EventRegistration.objects.get(category=group, team__name=name)


@pytest.mark.django_db
def test_many_teams_at_once_and_a_repeated_request_makes_no_second_team():
    _, _, group, org, _ = _setup()
    state = org.get(f"/api/v1/categories/{group.id}/team-entry/").json()
    assert state["needs_playing"] is True
    res = org.post(_url(group), {"names": ["River Side"]}, format="json")
    assert res.status_code == 400 and res.json()["code"] == "playing_needed"

    res = _add(org, group, "River Side", "  Hill   Top ", "नदी किनारा")
    assert res.status_code == 200, res.json()
    data = res.json()
    assert data["added"] == 3 and data["skipped"] == []
    entered = [t for t in data["state"]["teams"] if t["registration_id"]]
    assert {t["name"] for t in entered} == {"River Side", "Hill Top", "नदी किनारा"}
    assert all(t["players"] == [] for t in entered)
    assert data["state"]["needs_playing"] is False

    # The answer got lost, and the same list comes again with one more name.
    again = _add(org, group, "river side", "Hill Top", "नदी किनारा", "Lake View").json()
    assert again["added"] == 1 and len(again["skipped"]) == 3
    assert EventRegistration.objects.filter(category=group).count() == 4
    game = TeamGame.objects.get(name="Bat and Ball")
    assert (game.playing, game.name_hi) == (6, "खेल")
    assert LastingTeam.objects.filter(game=game).count() == 4


@pytest.mark.django_db
def test_teams_without_players_can_be_placed_by_hand_and_the_draw_locked():
    _, _, group, org, org_p = _setup()
    _add(org, group, "A Team", "B Team", "C Team", "D Team")
    template = BracketTemplate.objects.filter(is_starter=True, kind="KNOCKOUT").first()
    draw = draws.start_draw(group, template, org_p)
    order = [str(_reg(group, n).pk) for n in ("C Team", "A Team", "D Team", "B Team")]
    draw = draws.save_slots(draw, order, draw.version)
    draws.lock_draw(draw, org_p)
    first = Match.objects.filter(category=group, round_number=1).order_by("bracket_position")
    assert [(m.side_a_name, m.side_b_name) for m in first] == [
        ("C Team", "A Team"),
        ("D Team", "B Team"),
    ]
    # Players are filled in after the draw, and the draw stays.
    url = f"/api/v1/registrations/{_reg(group, 'A Team').pk}/squad/add/"
    assert org.post(url, {"names": ["Asha One"]}, format="json").status_code == 200
    assert Match.objects.filter(category=group, round_number=1).count() == 2


@pytest.mark.django_db
def test_players_are_added_little_by_little_with_a_captain_and_taken_out_again():
    _, _, group, org, _ = _setup()
    group.squad_min, group.squad_max = 6, 8
    group.save()
    _add(org, group, "A Team")
    reg = _reg(group, "A Team")
    add = f"/api/v1/registrations/{reg.pk}/squad/add/"
    # One player is fewer than the group's least number, and that is fine while it is filled.
    res = org.post(add, {"name": "Asha One"}, format="json")
    assert res.status_code == 200, res.json()
    names = ["Asha One", "asha  one", "Binu Two", "", "Chitra Three"]
    res = org.post(add, {"names": names}, format="json")
    assert [p["full_name"] for p in res.json()["players"]] == [
        "Asha One",
        "Binu Two",
        "Chitra Three",
    ]
    # Sent again after a lost answer: nobody is there twice, and no second card is made.
    org.post(add, {"names": names}, format="json")
    assert MemberProfile.objects.filter(full_name="Binu Two").count() == 1

    # Too many: none of the list is added.
    res = org.post(add, {"names": [f"Extra {n}" for n in range(6)]}, format="json")
    assert res.status_code == 400 and res.json()["code"] == "squad_too_big"
    assert not MemberProfile.objects.filter(full_name__startswith="Extra").exists()

    people = {
        p["full_name"]: p["member_id"] for p in org.get(_state(group)).json()["teams"][0]["players"]
    }
    squad = f"/api/v1/registrations/{reg.pk}/squad/"
    body = {
        "players": [
            {"member_id": people["Asha One"], "roles": []},
            {"member_id": people["Binu Two"], "roles": ["captain"]},
        ]
    }
    assert org.put(squad, body, format="json").status_code == 200
    reg.team.refresh_from_db()
    assert reg.team.captain_member.full_name == "Binu Two"
    assert reg.team.members.count() == 2
    # A wrong only player can be taken out too.
    assert org.put(squad, {"players": []}, format="json").status_code == 200
    assert reg.team.members.count() == 0


def _state(group: EventCategory) -> str:
    return f"/api/v1/categories/{group.id}/team-entry/"


@pytest.mark.django_db
def test_only_site_admins_add_teams_also_when_the_lists_are_locked():
    fest, _, group, org, _ = _setup()
    ravi, ravi_p = _person("ravi@samaj.test", "Ravi")
    assert _add(ravi, group, "A Team").status_code == 403
    RoleAssignment.objects.create(member=ravi_p, role="EVENT_ADMIN", scope_festival_id=fest.pk)
    assert _add(ravi, group, "A Team").status_code == 403
    assert not LastingTeam.objects.filter(name="A Team").exists()

    fest.lists_locked = True
    fest.save()
    # The lists are locked before every team has its players.
    assert _add(org, group, "A Team").status_code == 200
    reg = _reg(group, "A Team")
    add = f"/api/v1/registrations/{reg.pk}/squad/add/"
    assert org.post(add, {"names": ["Asha One"]}, format="json").status_code == 200
    # The team's own manager cannot change it now.
    RoleAssignment.objects.create(
        member=ravi_p, role="TEAM_MANAGER", scope_team_id=reg.team.lasting_team_id
    )
    res = ravi.post(add, {"names": ["Binu Two"]}, format="json")
    assert res.status_code == 409 and res.json()["code"] == "lists_locked"


@pytest.mark.django_db
def test_people_are_found_by_their_hindi_name_and_only_names_come_back():
    _, _, group, org, _ = _setup()
    _add(org, group, "A Team")
    MemberProfile.objects.create(
        full_name="Dev Four", full_name_hi="देव चार", phone="+919800000001", district="Far"
    )
    team = _reg(group, "A Team").team.lasting_team
    found = org.get(f"/api/v1/teams/{team.pk}/people/?q=देव").json()
    assert [p["full_name"] for p in found] == ["Dev Four"]
    assert set(found[0]) == {"id", "full_name", "avatar_url", "is_card", "in_squad"}


@pytest.mark.django_db
def test_only_team_groups_and_a_game_that_is_hidden():
    _, game, group, org, _ = _setup()
    solo = EventCategory.objects.create(module=game, name="Solo", entry_type="SOLO")
    assert _add(org, solo, "A Team").json()["code"] == "not_team_group"
    assert _add(org, group, "   ").status_code == 400
    TeamGame.objects.create(name="Bat and Ball", active=False)
    assert _add(org, group, "A Team").json()["code"] == "game_hidden"


@pytest.mark.django_db
def test_the_readiness_list_says_which_games_have_teams_without_players():
    fest, game, group, org, _ = _setup()
    _add(org, group, "A Team", "B Team")

    def waiting() -> list[tuple[str, str]]:
        items = readiness.check(fest)["items"]
        return [(i["module_slug"], i["value"]) for i in items if i["code"] == "teams_no_players"]

    assert waiting() == [(game.slug, "2")]
    for name in ("A Team", "B Team"):
        url = f"/api/v1/registrations/{_reg(group, name).pk}/squad/add/"
        org.post(url, {"names": [f"{name} Player"]}, format="json")
    assert waiting() == []


@pytest.mark.django_db
def test_a_sheet_fills_a_team_that_was_entered_by_name():
    fest, _, group, org, _ = _setup()
    _add(org, group, "River Side")
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Registrations"
    sheet.append(["Game / Activity", "Category", "Player Name", "Partner / Team"])
    for name in ("Asha One", "Binu Two"):
        sheet.append(["Bat and Ball", "Open", name, "River Side"])
    raw = BytesIO()
    book.save(raw)
    base = f"/api/v1/festivals/{fest.slug}/registrations/import"

    def send(step: str):  # noqa: ANN202
        upload = SimpleUploadedFile("teams.xlsx", raw.getvalue())
        return org.post(f"{base}/{step}/", {"file": upload}, format="multipart")

    assert send("preview").status_code == 200
    res = send("commit")
    assert res.status_code in (200, 201), res.json()
    assert EventRegistration.objects.filter(category=group).count() == 1
    players = TeamMember.objects.filter(team__category=group)
    assert {p.display_name for p in players} == {"Asha One", "Binu Two"}
    shown = org.get(_state(group)).json()["teams"][0]
    assert sum(p["in_entry"] for p in shown["players"]) == 2


@pytest.mark.django_db
def test_public_answers_show_a_team_without_players():
    fest, game, group, org, _ = _setup()
    _add(org, group, "River Side")
    from rest_framework.test import APIClient

    visitor = APIClient()
    for url in (
        f"/api/v1/festivals/{fest.slug}/",
        f"/api/v1/categories/{group.id}/",
        f"/api/v1/festivals/{fest.slug}/photos/choices/",
        f"/api/v1/festivals/{fest.slug}/participant-sheet/",
    ):
        assert visitor.get(url).status_code == 200, url
    for url in (
        f"/api/v1/festivals/{fest.slug}/people/",
        f"/api/v1/festivals/{fest.slug}/exports/registrations.xlsx?audience=staff",
    ):
        assert org.get(url).status_code == 200, url


@pytest.mark.django_db(transaction=True)
def test_two_admins_send_the_same_list_in_the_same_moment():
    from events.services.team_entries import add_teams_by_name

    _, _, group, _, org_p = _setup()
    gate = threading.Barrier(2)
    problems: list[Exception] = []

    def send() -> None:
        try:
            gate.wait()
            add_teams_by_name(org_p, group, ["A Team", "B Team"], playing=6)
        except Exception as exc:  # noqa: BLE001
            problems.append(exc)
        finally:
            connection.close()

    both = [threading.Thread(target=send) for _ in range(2)]
    [t.start() for t in both]
    [t.join() for t in both]
    assert problems == []
    assert EventRegistration.objects.filter(category=group).count() == 2
    assert TeamGame.objects.filter(name="Bat and Ball").count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize("names", [["Asha One", "Binu Two"], ["Binu Two", "Asha One"]])
def test_a_named_team_keeps_its_name_in_hindi_when_it_gets_players(names):  # noqa: ANN001
    """The database gives the players of a team in no fixed order."""
    from events.services.participant_sheet import _refresh_team_name_after_member_rename

    fest, _, group, org, _ = _setup()
    _add(org, group, "River Side")
    reg = _reg(group, "River Side")
    org.post(
        f"/api/v1/registrations/{reg.pk}/squad/add/",
        {"names": names},
        format="json",
    )

    def shown() -> str:
        rows = org.get(f"/api/v1/festivals/{fest.slug}/participant-sheet/").json()["rows"]
        return next(r["player_name_hi"] for r in rows if r["registration_id"] == str(reg.pk))

    assert shown() == "River Side"

    def rename(old_hi: str, new_hi: str) -> None:
        asha = MemberProfile.objects.get(full_name="Asha One")
        asha.full_name_hi = new_hi
        asha.save()
        fresh = EventRegistration.objects.get(pk=reg.pk)
        _refresh_team_name_after_member_rename(
            fresh, asha, "Asha One", "Asha One", old_name_hi=old_hi, new_name_hi=new_hi
        )

    # A player gets a Hindi name: the players' names are not written over the team's.
    rename("", "आशा")
    reg.team.refresh_from_db()
    assert reg.team.name_hi == "" and shown() == "River Side"

    # A team that is only called by its players follows them, as before.
    reg.team.name = "Asha One, Binu Two"
    reg.team.save()
    assert shown() == "आशा, Binu Two"
    rename("आशा", "आशा एक")
    reg.team.refresh_from_db()
    assert reg.team.name_hi == "आशा एक, Binu Two"


def test_the_name_of_a_team_gives_the_order_of_its_players():
    people = [
        TeamMember(member=MemberProfile(full_name=f"Player no {n}", full_name_hi=f"खिलाड़ी {n}"))
        for n in range(1, 13)
    ]
    # Twelve names are too long for the field: it ends in the middle of one.
    long = Team(name=", ".join(p.display_name for p in people)[:120])
    for order in (people, people[::-1]):
        assert not has_own_name(long, order, "TEAM")
        assert team_label_hi(long, order, "TEAM").startswith("खिलाड़ी 1, खिलाड़ी 2, खिलाड़ी 3, ")
        assert has_own_name(Team(name="River Side"), order, "TEAM")
        assert has_own_name(Team(name="Player no 1, Player no 2"), order, "TEAM")
    pair = Team(name="Player no 1 & Player no 2")
    for two in (people[:2], people[1::-1]):
        assert team_label_hi(pair, two, "DOUBLES") == "खिलाड़ी 1 & खिलाड़ी 2"


@pytest.mark.django_db
def test_teams_of_another_game_of_the_event_are_not_offered():
    fest, _, group, org, _ = _setup()
    assert _add(org, group, "River Side").status_code == 200
    # A team game that is named like no activity: only a person knows where it belongs.
    own = TeamGame.objects.create(name="Something else", playing=5)
    LastingTeam.objects.create(game=own, name="Free Team")
    net = ActivityModule.objects.create(festival=fest, name="Net", template_type="SETS_POINTS")
    other = EventCategory.objects.create(module=net, name="Men", entry_type="TEAM")

    state = org.get(f"/api/v1/categories/{other.id}/team-entry/").json()
    assert [t["name"] for t in state["teams"]] == ["Free Team"]
    assert state["needs_playing"] is True
    # A team of the same name in the other game is a team of its own.
    assert _add(org, other, "River Side").json()["added"] == 1
    assert LastingTeam.objects.filter(name="River Side").count() == 2
    here = org.get(f"/api/v1/categories/{group.id}/team-entry/").json()["teams"]
    assert [t["name"] for t in here if t["registration_id"]] == ["River Side"]
    assert len(here) == 2
