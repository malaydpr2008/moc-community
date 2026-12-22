"""Spec 031 Part 0: imported cricket teams get team pages, players are added later, the import
warns about the sheet's shape. Made-up people only."""

from __future__ import annotations

import io
from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook

from accounts.models import MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    LastingTeam,
    Match,
    Team,
    TeamGame,
    TeamMember,
)
from events.services import lineups
from events.services.registration_excel import preview_festival_registration_import


def _event():  # noqa: ANN202
    fest = Festival.objects.create(
        title="Winter Meet", is_published=True, start_date=date(2027, 1, 2)
    )
    game = ActivityModule.objects.create(
        festival=fest,
        name="Cricket",
        template_type="CRICKET_INNINGS",
        template_config={"overs_per_side": 6, "players_per_team": 11},
    )
    group = EventCategory.objects.create(module=game, name="Team Event", entry_type="TEAM")
    return fest, game, group


def _imported_team(group: EventCategory, name: str, players: list[str]) -> EventRegistration:
    """A team as the sheet import leaves it: no team page, the first row is the captain."""
    team = Team.objects.create(category=group, name=name)
    first = None
    for i, person in enumerate(players):
        if i == 0:
            first = MemberProfile.objects.create(full_name=person)
            TeamMember.objects.create(team=team, member=first)
        else:
            TeamMember.objects.create(team=team, guest_name=person)
    team.captain_member = first
    team.save()
    return EventRegistration.objects.create(category=group, team=team)


def _organizer(fest: Festival):  # noqa: ANN202
    client, profile = _person("org@samaj.test", "Org")
    RoleAssignment.objects.create(member=profile, role="ORGANIZER", scope_festival_id=fest.id)
    return client, profile


@pytest.mark.django_db
def test_imported_teams_get_team_pages_and_names_become_cards():
    fest, _, group = _event()
    cricket = TeamGame.objects.get(name="Cricket")
    reused = LastingTeam.objects.create(game=cricket, name="River Side")
    _imported_team(group, "River Side", ["Asha Kumar", "Bina Rao"])
    _imported_team(group, "Hill Top", ["Chetan Das"])
    org, _ = _organizer(fest)

    state = org.get(f"/api/v1/categories/{group.id}/team-entry/").json()
    assert state["unlinked_entries"] == 2
    assert state["suggested_game_id"] == str(cricket.id)

    res = org.post(
        f"/api/v1/categories/{group.id}/team-entry/link/",
        {"game_id": str(cricket.id)},
        format="json",
    )
    assert res.status_code == 200, res.json()
    assert res.json()["unlinked_entries"] == 0
    river = Team.objects.get(category=group, name="River Side")
    assert river.lasting_team_id == reused.id  # A team page of the same name is reused.
    assert TeamMember.objects.filter(team__category=group, member__isnull=True).count() == 0
    assert river.members.get(member__full_name="Bina Rao").member_id
    captain_code = next(r["code"] for r in cricket.roles if r.get("one"))
    assert river.members.get(member=river.captain_member).roles == [captain_code]
    assert reused.players.filter(left_at__isnull=True).count() == 2
    assert LastingTeam.objects.filter(game=cricket, name="Hill Top").count() == 1

    # Linking again changes nothing.
    again = org.post(
        f"/api/v1/categories/{group.id}/team-entry/link/",
        {"game_id": str(cricket.id)},
        format="json",
    )
    assert again.status_code == 200
    assert LastingTeam.objects.filter(game=cricket).count() == 2


@pytest.mark.django_db
def test_only_the_events_organizers_link_teams():
    fest, _, group = _event()
    _imported_team(group, "River Side", ["Asha Kumar"])
    member, _ = _person("someone@samaj.test", "Someone")
    res = member.post(
        f"/api/v1/categories/{group.id}/team-entry/link/",
        {"game_id": str(TeamGame.objects.get(name="Cricket").id)},
        format="json",
    )
    assert res.status_code == 403
    assert Team.objects.get(name="River Side").lasting_team_id is None


@pytest.mark.django_db
def test_a_player_added_by_name_can_be_picked_for_the_playing_xi():
    fest, _, group = _event()
    reg = _imported_team(group, "River Side", ["Asha Kumar"])
    other = _imported_team(group, "Hill Top", ["Chetan Das"])
    org, _ = _organizer(fest)
    org.post(
        f"/api/v1/categories/{group.id}/team-entry/link/",
        {"game_id": str(TeamGame.objects.get(name="Cricket").id)},
        format="json",
    )
    res = org.post(
        f"/api/v1/registrations/{reg.id}/squad/add/", {"name": "Dev Sharma"}, format="json"
    )
    assert res.status_code == 200, res.json()
    dev = MemberProfile.objects.get(full_name="Dev Sharma")
    assert next(p for p in res.json()["players"] if p["member_id"] == str(dev.id))["in_entry"]
    reg.team.refresh_from_db()
    assert reg.team.lasting_team.players.filter(member=dev, left_at__isnull=True).exists()

    match = Match.objects.create(
        category=group, side_a_registration=reg, side_b_registration=other, round_number=1
    )
    assert str(dev.id) in {str(m.member_id) for m in lineups.entry_squad(match, "A")}

    # The same person can't join the other team of this game.
    clash = org.post(
        f"/api/v1/registrations/{other.id}/squad/add/",
        {"member_id": str(dev.id)},
        format="json",
    )
    assert clash.status_code == 400 and clash.json()["code"] == "in_other_team"
    twice = org.post(
        f"/api/v1/registrations/{reg.id}/squad/add/", {"member_id": str(dev.id)}, format="json"
    )
    assert twice.status_code == 409 and twice.json()["code"] == "already_in"
    empty = org.post(f"/api/v1/registrations/{reg.id}/squad/add/", {"name": " "}, format="json")
    assert empty.status_code == 400 and empty.json()["code"] == "name_needed"


@pytest.mark.django_db
def test_adding_a_player_needs_the_team_page_first():
    fest, _, group = _event()
    reg = _imported_team(group, "River Side", ["Asha Kumar"])
    org, _ = _organizer(fest)
    res = org.post(f"/api/v1/registrations/{reg.id}/squad/add/", {"name": "Dev"}, format="json")
    assert res.status_code == 400 and res.json()["code"] == "not_team_entry"


def _sheet(rows: list[tuple[str, str]]) -> SimpleUploadedFile:
    wb = Workbook()
    ws = wb.active
    ws.title = "Registrations"
    ws.append(["Player Name", "Game", "Play Format", "Group", "Age Tier", "Team Name"])
    for player, team in rows:
        ws.append([player, "Cricket", "Team", "Men", "Open", team])
    buf = io.BytesIO()
    wb.save(buf)
    return SimpleUploadedFile(
        "teams.xlsx",
        buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@pytest.mark.django_db
def test_import_uses_the_games_only_team_group_and_warns_about_the_sheet():
    fest, _, group = _event()
    rows = [(f"River P{i}", "River Side") for i in range(11)]
    rows += [("Hill Captain", "Hill Top"), ("River P3", "Hill Top")]
    preview = preview_festival_registration_import(fest, _sheet(rows))
    assert preview["counts"]["problems"] == 0
    codes: dict[str, int] = {}
    for row in preview["rows"]:
        for w in row.get("warnings") or []:
            codes[w["code"]] = codes.get(w["code"], 0) + 1
    assert codes.get("missing_category", 0) == 0
    assert codes["matched_only_group"] == len(rows)
    assert codes["player_in_two_teams"] == 2  # The same name in both teams, flagged on both rows.
    assert codes["team_short"] == 1  # Hill Top has 2 of 11; River Side is full.
    assert {r.get("category_id") or r.get("category") for r in preview["rows"]} <= {
        str(group.id),
        group.display_name,
        None,
    }
