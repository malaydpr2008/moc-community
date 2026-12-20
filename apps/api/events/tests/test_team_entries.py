"""Spec 017 Part B: entering a lasting team into an event group (T009)."""

from __future__ import annotations

import pytest

from accounts.models import MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from events.models import ActivityModule, EventCategory, Festival, TeamGame, TeamMember
from events.services import teams as svc


def _event(title: str = "Winter Meet"):  # noqa: ANN202
    fest = Festival.objects.create(title=title, is_published=True)
    game = ActivityModule.objects.create(
        festival=fest, name="Cricket", template_type="CRICKET_INNINGS"
    )
    group = EventCategory.objects.create(module=game, name="Open", entry_type="TEAM")
    return fest, game, group


def _team(manager: MemberProfile, name: str, players: int, start: int = 0):  # noqa: ANN202
    team = svc.create_team(manager, TeamGame.objects.get(name="Cricket"), {"name": name})
    for i in range(start, start + players):
        person = MemberProfile.objects.create(full_name=f"{name} P{i:02d}", age_group="OPEN")
        svc.add_player(manager, team, member=person, roles=["captain"] if i == start else [])
    return team


def _url(group: EventCategory) -> str:
    return f"/api/v1/categories/{group.id}/team-entry/"


@pytest.mark.django_db
def test_one_team_enters_two_events_and_changes_dont_touch_the_past():
    """US1 independent test + FR-003: the entry's squad is a copy."""
    ravi, ravi_p = _person("ravi@samaj.test", "Ravi")
    team = _team(ravi_p, "Bhatt XI", 12)
    _, _, first = _event("Winter Meet")
    _, _, second = _event("Summer Meet")
    for group in (first, second):
        res = ravi.post(_url(group), {"team_id": str(team.id)}, format="json")
        assert res.status_code == 201, res.json()
        data = res.json()
        assert data["registration_id"] and sum(p["in_entry"] for p in data["players"]) == 12
    entry = TeamMember.objects.filter(team__category=first)
    assert entry.count() == 12
    assert entry.get(roles=["captain"]).team.captain_member.full_name == "Bhatt XI P00"
    assert team.entry_squads.count() == 2

    # Changing the lasting squad leaves the entry as it was.
    gone = svc.squad(team)[3]
    svc.remove_player(ravi_p, gone)
    assert TeamMember.objects.filter(team__category=first, member=gone.member).exists()
    again = ravi.post(_url(first), {"team_id": str(team.id)}, format="json")
    assert again.json()["code"] == "already_entered"


@pytest.mark.django_db
def test_squad_limit_and_a_player_in_two_teams():
    """US2 scenarios 1 and 2."""
    ravi, ravi_p = _person("ravi@samaj.test", "Ravi")
    _, _, group = _event()
    group.squad_max = 15
    group.save()
    big = _team(ravi_p, "Big XI", 16)
    res = ravi.post(_url(group), {"team_id": str(big.id)}, format="json")
    assert res.status_code == 400 and res.json() == {
        "detail": "squad_too_big",
        "code": "squad_too_big",
        "value": "15",
    }
    chosen = [str(p.member_id) for p in svc.squad(big)[:15]]
    res = ravi.post(_url(group), {"team_id": str(big.id), "member_ids": chosen}, format="json")
    assert res.status_code == 201

    sita, sita_p = _person("sita@samaj.test", "Sita")
    other = _team(sita_p, "Joshi XI", 11)
    svc.add_player(sita_p, other, member=svc.squad(big)[0].member)
    res = sita.post(_url(group), {"team_id": str(other.id)}, format="json")
    assert res.status_code == 400
    assert res.json()["code"] == "in_other_team" and "Big XI" in res.json()["value"]
    # The page shows it before trying.
    state = sita.get(_url(group)).json()
    clash = [p for p in state["teams"][0]["players"] if p["other_team"]]
    assert [p["other_team"] for p in clash] == ["Big XI"]


@pytest.mark.django_db
def test_rights_entries_closed_and_the_organizer_steps_in():
    """US2: the manager can't enter other teams; scenario 3: an Organizer manages the entry."""
    ravi, ravi_p = _person("ravi@samaj.test", "Ravi")
    sita, sita_p = _person("sita@samaj.test", "Sita")
    mine = _team(ravi_p, "Bhatt XI", 11)
    theirs = _team(sita_p, "Joshi XI", 11, start=20)
    fest, _, group = _event()
    group.gender_filter = "MALE"
    group.save()
    res = ravi.post(_url(group), {"team_id": str(theirs.id)}, format="json")
    assert res.status_code == 403
    assert [t["name"] for t in ravi.get(_url(group)).json()["teams"]] == ["Bhatt XI"]
    # Spec 011: a gender not filled in is allowed; a woman in a men's group is flagged only.
    state = ravi.get(_url(group)).json()["teams"][0]
    assert all(p["misfit"] == [] for p in state["players"])
    MemberProfile.objects.filter(pk=state["players"][0]["member_id"]).update(gender="FEMALE")
    state = ravi.get(_url(group)).json()["teams"][0]
    assert sum(p["misfit"] == ["gender"] for p in state["players"]) == 1

    group.registration_open = False
    group.save()
    res = ravi.post(_url(group), {"team_id": str(mine.id)}, format="json")
    assert res.json()["code"] == "entries_closed"

    org, org_p = _person("org@samaj.test", "Org")
    RoleAssignment.objects.create(member=org_p, role="ORGANIZER", scope_festival_id=fest.id)
    res = org.post(_url(group), {"team_id": str(mine.id)}, format="json")
    assert res.status_code == 201
    reg = res.json()["registration_id"]
    keep = [p for p in res.json()["players"] if p["in_entry"]][:10]
    body = {"players": [{"member_id": p["member_id"], "roles": p["roles"]} for p in keep]}
    res = org.put(f"/api/v1/registrations/{reg}/squad/", body, format="json")
    assert res.status_code == 200 and sum(p["in_entry"] for p in res.json()["players"]) == 10
    # Two captains in one entry are refused; the manager can't change it after entries close.
    body["players"][1]["roles"] = ["captain"]
    body["players"][0]["roles"] = ["captain"]
    assert org.put(f"/api/v1/registrations/{reg}/squad/", body, format="json").json()["code"] == (
        "one_role_twice"
    )
    assert ravi.put(f"/api/v1/registrations/{reg}/squad/", body, format="json").status_code == 400


@pytest.mark.django_db
def test_solo_groups_take_no_teams():
    ravi, ravi_p = _person("ravi@samaj.test", "Ravi")
    team = _team(ravi_p, "Bhatt XI", 11)
    _, _, group = _event()
    group.entry_type = "SOLO"
    group.save()
    res = ravi.post(_url(group), {"team_id": str(team.id)}, format="json")
    assert res.json()["code"] == "not_team_group"
