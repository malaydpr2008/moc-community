"""Spec 017 Part A: lasting teams, squads, team roles and team managers (T004)."""

from __future__ import annotations

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import GuardianLink, MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events.models import LastingTeam, LastingTeamPlayer, TeamGame

TEAMS = "/api/v1/teams/"
GAMES = "/api/v1/team-games/"


def _cricket() -> TeamGame:
    return TeamGame.objects.get(name="Cricket")


def _new_team(client: APIClient, name: str = "Bhatt XI") -> dict:
    res = client.post(TEAMS, {"game_id": str(_cricket().id), "name": name}, format="json")
    assert res.status_code == 201, res.json()
    return res.json()


@pytest.mark.django_db
def test_cricket_starter_has_its_team_roles_in_both_languages():
    game = _cricket()
    assert game.playing == 11 and game.squad_max == 15
    assert [(r["code"], r["hi"]) for r in game.roles] == [
        ("captain", "कप्तान"),
        ("vice_captain", "उप-कप्तान"),
        ("keeper", "विकेटकीपर"),
    ]
    assert APIClient().get(GAMES).status_code == 200


@pytest.mark.django_db
def test_a_member_who_starts_a_team_manages_it_and_nothing_else():
    """US2 / SC-002: a team manager can't edit any other team."""
    ravi, ravi_p = _person("ravi@samaj.test", "Ravi")
    team = _new_team(ravi)
    assert team["can_manage"] and not team["is_staff"]
    assert team["manager"]["id"] == str(ravi_p.id)
    assert RoleAssignment.objects.filter(
        member=ravi_p, role="TEAM_MANAGER", scope_team_id=team["id"]
    ).exists()

    org, _ = _person("org@samaj.test", "Org", RoleAssignment.Role.ADMIN)
    other = _new_team(org, "Joshi XI")
    assert other["manager"] is None
    assert [t["name"] for t in ravi.get(TEAMS).json()["teams"]] == ["Bhatt XI"]
    assert len(org.get(TEAMS).json()["teams"]) == 2

    url = f"{TEAMS}{other['id']}/"
    assert ravi.get(url).status_code == 403
    assert ravi.patch(url, {"name": "Mine"}, format="json").status_code == 403
    assert ravi.post(f"{url}players/", {"name": "X"}, format="json").status_code == 403
    assert (
        ravi.put(f"{url}manager/", {"member_id": str(ravi_p.id)}, format="json").status_code == 403
    )
    # Only Admins and Organizers choose managers or hide a team, even of one's own team.
    own = f"{TEAMS}{team['id']}/"
    assert ravi.put(f"{own}manager/", {"member_id": None}, format="json").status_code == 403
    assert ravi.patch(own, {"active": False}, format="json").status_code == 403
    assert APIClient().get(TEAMS).status_code == 403

    # The roles screen can't hand out team managers.
    admin, _ = _person("admin@samaj.test", "Admin", RoleAssignment.Role.ADMIN)
    res = admin.post(
        "/api/v1/admin/roles/", {"member_id": str(ravi_p.id), "role": "TEAM_MANAGER"}, format="json"
    )
    assert res.status_code == 400


@pytest.mark.django_db
def test_squad_roles_walk_ins_removal_and_undo():
    """US1 / US2: build a squad, captain moves, a walk-in gets a card, removal keeps the past."""
    org, _ = _person("org@samaj.test", "Org", RoleAssignment.Role.ADMIN)
    team = _new_team(org)
    url = f"{TEAMS}{team['id']}/"
    members = [MemberProfile.objects.create(full_name=f"Player {i}") for i in range(3)]
    for m in members:
        assert (
            org.post(f"{url}players/", {"member_id": str(m.id)}, format="json").status_code == 200
        )
    res = org.post(f"{url}players/", {"name": "Walk-in Mohan", "roles": ["keeper"]}, format="json")
    data = res.json()
    walk_in = next(p for p in data["players"] if p["full_name"] == "Walk-in Mohan")
    assert walk_in["is_card"] and walk_in["roles"] == ["keeper"]
    assert MemberProfile.objects.get(pk=walk_in["member_id"]).is_guest_profile

    found = org.get(f"{url}people/?q=walk").json()
    assert [(p["full_name"], p["in_squad"]) for p in found] == [("Walk-in Mohan", True)]
    assert set(found[0]) == {"id", "full_name", "avatar_url", "is_card", "in_squad"}
    assert org.get(f"{url}people/?q=w").json() == []

    again = org.post(f"{url}players/", {"member_id": str(members[0].id)}, format="json")
    assert again.status_code == 409 and again.json()["code"] == "already_in"

    ids = {p["full_name"]: p["id"] for p in data["players"]}
    org.patch(f"{url}players/{ids['Player 0']}/", {"roles": ["captain"]}, format="json")
    res = org.patch(
        f"{url}players/{ids['Player 1']}/", {"roles": ["captain", "keeper"]}, format="json"
    )
    roles = {p["full_name"]: p["roles"] for p in res.json()["players"]}
    assert roles["Player 0"] == [] and roles["Player 1"] == ["captain", "keeper"]
    bad = org.patch(f"{url}players/{ids['Player 2']}/", {"roles": ["umpire"]}, format="json")
    assert bad.status_code == 400 and bad.json()["code"] == "bad_role"

    res = org.delete(f"{url}players/{ids['Player 2']}/")
    assert "Player 2" not in [p["full_name"] for p in res.json()["players"]]
    row = LastingTeamPlayer.objects.get(pk=ids["Player 2"])
    assert row.left_at is not None
    res = org.post(f"{url}players/{ids['Player 2']}/back/")
    assert "Player 2" in [p["full_name"] for p in res.json()["players"]]
    assert HistoryEntry.objects.filter(action="team.player_remove").exists()


@pytest.mark.django_db
def test_whom_somebody_who_runs_a_team_finds_and_may_add():
    """Members can choose not to be seen by the others. Then only staff find them, and nobody
    learns from the search that they are here."""
    ravi, ravi_p = _person("ravi@samaj.test", "Ravi Test")
    team = _new_team(ravi)
    url = f"{TEAMS}{team['id']}/"

    def person(name: str, **more: object) -> MemberProfile:
        return MemberProfile.objects.create(full_name=f"{name} Test", **more)

    shown = person("Shown", directory_opt_in=True)
    child = person("Child", is_guest_profile=True)
    GuardianLink.objects.create(guardian=ravi_p, child=child)
    hidden = person("Hidden")
    card = person("Card", is_guest_profile=True, directory_opt_in=True)
    gone = person("Gone", directory_opt_in=True, deleted_at=timezone.now())

    def found(client: APIClient) -> set[str]:
        return {p["full_name"].split()[0] for p in client.get(f"{url}people/?q=test").json()}

    def add(client: APIClient, who: MemberProfile) -> int:
        body = {"member_id": str(who.pk)}
        return client.post(f"{url}players/", body, format="json").status_code

    assert found(ravi) == {"Ravi", "Shown", "Child"}
    assert [add(ravi, p) for p in (hidden, card, gone)] == [404] * 3
    assert [add(ravi, p) for p in (ravi_p, shown, child)] == [200] * 3

    staff, _ = _person("org@samaj.test", "Org", RoleAssignment.Role.ADMIN)
    assert found(staff) == {"Ravi", "Shown", "Child", "Hidden", "Card"}
    assert [add(staff, hidden), add(staff, gone)] == [200, 404]
    # Whoever is or was in the team is known to the one who runs it.
    assert "Hidden" in found(ravi)
    squad = ravi.get(url).json()["players"]
    row = next(p["id"] for p in squad if p["full_name"] == "Hidden Test")
    assert ravi.delete(f"{url}players/{row}/").status_code == 200
    assert "Hidden" in found(ravi) and add(ravi, hidden) == 200


@pytest.mark.django_db
def test_organizer_chooses_a_manager_who_then_runs_the_team():
    org, _ = _person("org@samaj.test", "Org", RoleAssignment.Role.ADMIN)
    team = _new_team(org)
    sita, sita_p = _person("sita@samaj.test", "Sita")
    url = f"{TEAMS}{team['id']}/"
    assert sita.get(url).status_code == 403
    res = org.put(f"{url}manager/", {"member_id": str(sita_p.id)}, format="json")
    assert res.json()["manager"]["full_name"] == "Sita"
    assert (
        sita.patch(url, {"short_name": "BXI", "colour": "#1d4ed8"}, format="json").status_code
        == 200
    )
    assert sita.patch(url, {"colour": "blue"}, format="json").json()["code"] == "bad_colour"
    # Team managers get their teams, not the rest of Workspace.
    session = sita.get("/api/v1/auth/session/").json()
    assert not session["has_workspace_access"]
    assert session["profile"]["roles"][0]["scope_team_id"] == team["id"]
    # A new manager replaces the old one.
    org.put(f"{url}manager/", {"member_id": None}, format="json")
    assert sita.get(url).status_code == 403
    assert LastingTeam.objects.get(pk=team["id"]).short_name == "BXI"


@pytest.mark.django_db
def test_admin_edits_team_games_and_in_use_ones_are_hidden():
    admin, _ = _person("admin@samaj.test", "Admin", RoleAssignment.Role.ADMIN)
    org, _ = _person("org@samaj.test", "Org", RoleAssignment.Role.EVENT_ADMIN)
    body = {
        "name": "Kabaddi",
        "name_hi": "कबड्डी",
        "playing": 7,
        "squad_max": 12,
        "roles": [{"en": "Captain", "hi": "कप्तान", "one": True}],
    }
    assert org.post(GAMES, body, format="json").status_code == 403
    game = admin.post(GAMES, body, format="json").json()
    assert game["roles"][0]["code"] == "role_1" and game["playing"] == 7
    assert admin.delete(f"{GAMES}{game['id']}/").status_code == 204

    _new_team(org)
    cricket = str(_cricket().id)
    res = admin.delete(f"{GAMES}{cricket}/")
    assert res.status_code == 200 and res.json()["active"] is False
    assert cricket not in [g["id"] for g in org.get(GAMES).json()]
    assert cricket in [g["id"] for g in admin.get(GAMES).json()]
    res = org.post(TEAMS, {"game_id": cricket, "name": "Late XI"}, format="json")
    assert res.json()["code"] == "game_hidden"
