"""Spec 017 Part B: entering a lasting team into an event group (T009)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    Team,
    TeamGame,
    TeamMember,
)
from events.services import teams as svc
from events.services.current import today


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
    RoleAssignment.objects.create(member=org_p, role="ADMIN")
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


# --- Spec 028: the closing time, the activity's questions and its rules ---------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("level", ["activity", "event"])
def test_a_team_manager_stops_at_the_closing_time_but_an_organizer_does_not(level: str):
    """FR-008 / SC-003: after the closing time a manager can neither enter nor change a team."""
    ravi, ravi_p = _person("ravi@samaj.test", "Ravi")
    mine = _team(ravi_p, "Bhatt XI", 11)
    late = _team(ravi_p, "Late XI", 11, start=20)
    fest, game, group = _event()  # Staff enter people here: a manager may still enter a team.
    assert ravi.get(_url(group)).json()["entries_open"] is True
    res = ravi.post(_url(group), {"team_id": str(mine.id)}, format="json")
    assert res.status_code == 201
    reg = res.json()["registration_id"]
    body = {"players": [{"member_id": p["member_id"]} for p in res.json()["players"][:10]]}

    closing = game if level == "activity" else fest
    closing.entries_close_at = timezone.now() - timedelta(minutes=1)
    closing.save()
    state = ravi.get(_url(group)).json()
    assert state["entries_open"] is False and state["closes_at"]
    res = ravi.post(_url(group), {"team_id": str(late.id)}, format="json")
    assert res.status_code == 400 and res.json()["code"] == "entries_closed"
    res = ravi.put(f"/api/v1/registrations/{reg}/squad/", body, format="json")
    assert res.status_code == 400 and res.json()["code"] == "entries_closed"
    assert EventRegistration.objects.filter(category=group).count() == 1

    org, org_p = _person("org@samaj.test", "Org")
    RoleAssignment.objects.create(member=org_p, role="ADMIN")
    assert org.put(f"/api/v1/registrations/{reg}/squad/", body, format="json").status_code == 200
    res = org.post(_url(group), {"team_id": str(late.id)}, format="json")
    assert res.status_code == 201


@pytest.mark.django_db
def test_an_activity_deadline_wins_over_the_event_deadline_for_teams():
    ravi, ravi_p = _person("ravi@samaj.test", "Ravi")
    team = _team(ravi_p, "Bhatt XI", 11)
    fest, game, group = _event()
    fest.entries_close_at = timezone.now() - timedelta(days=1)
    fest.save()
    game.entries_close_at = timezone.now() + timedelta(days=1)
    game.save()
    assert ravi.get(_url(group)).json()["entries_open"] is True
    res = ravi.post(_url(group), {"team_id": str(team.id)}, format="json")
    assert res.status_code == 201


def _with_questions(game: ActivityModule) -> None:
    game.intake_prompts = [
        {
            "key": "kit",
            "label": "Kit colour",
            "label_hi": "किट का रंग",
            "kind": "choice",
            "choices": [{"value": "red", "label": "Red", "label_hi": "लाल"}],
            "required": True,
        }
    ]
    game.rules_declaration_required = True
    game.rules_declaration_text = "We accept the rules."
    game.rules_declaration_text_hi = "हम नियम मानते हैं।"
    game.save()


@pytest.mark.django_db
def test_entering_a_saved_team_asks_the_questions_and_the_rules():
    """FR-010 / SC-003: required answers and the declaration are checked and stored."""
    ravi, ravi_p = _person("ravi@samaj.test", "Ravi")
    team = _team(ravi_p, "Bhatt XI", 11)
    _, game, group = _event()
    _with_questions(game)
    state = ravi.get(_url(group)).json()
    assert state["intake_prompts"][0]["label_hi"] == "किट का रंग"
    assert state["rules_declaration_required"] is True
    assert state["rules_declaration_text_hi"] == "हम नियम मानते हैं।"

    base = {"team_id": str(team.id)}
    for extra, code in (
        ({}, "intake_prompt_required"),
        ({"custom_responses": {"kit": "blue"}}, "invalid_intake_prompt_value"),
        ({"custom_responses": {"kit": "red"}}, "rules_declaration_required"),
    ):
        res = ravi.post(_url(group), {**base, **extra}, format="json")
        assert res.status_code == 400 and res.json()["code"] == code
    assert not EventRegistration.objects.filter(category=group).exists()

    good = {**base, "custom_responses": {"kit": "red"}, "rules_declaration_accepted": True}
    res = ravi.post(_url(group), good, format="json")
    assert res.status_code == 201
    entry = EventRegistration.objects.get(category=group)
    assert entry.custom_intake_responses == {"kit": "red"}
    assert entry.rules_declaration_accepted_at is not None
    # Answers are for staff unless a question is marked public: the team's page never shows them.
    assert "custom_intake_responses" not in res.content.decode()


@pytest.mark.django_db
def test_an_organizer_can_enter_a_team_without_the_answers():
    _, ravi_p = _person("ravi@samaj.test", "Ravi")
    team = _team(ravi_p, "Bhatt XI", 11)
    fest, game, group = _event()
    _with_questions(game)
    org, org_p = _person("org@samaj.test", "Org")
    RoleAssignment.objects.create(member=org_p, role="ADMIN")
    res = org.post(_url(group), {"team_id": str(team.id)}, format="json")
    assert res.status_code == 201
    entry = EventRegistration.objects.get(category=group)
    assert entry.custom_intake_responses == {} and entry.rules_declaration_accepted_at is None


@pytest.mark.django_db
def test_a_new_name_of_the_team_reaches_the_events_that_are_not_over():
    """Spec 076: the team page had the new name and the event kept the old one for good."""
    org, org_p = _person("org@samaj.test", "Org", RoleAssignment.Role.ADMIN)
    team = _team(org_p, "Bhat XI", 11)
    _, _, past = _event("Last Year")
    _, _, now = _event("Winter Meet")
    _, _, other = _event("Summer Meet")
    for group in (past, now, other):
        res = org.post(_url(group), {"team_id": str(team.id)}, format="json")
        assert res.status_code == 201, res.json()
    day = today()
    Festival.objects.filter(title="Last Year").update(
        start_date=day - timedelta(days=9), end_date=day - timedelta(days=8)
    )
    Team.objects.filter(category=other).update(name="Bhatt Juniors")
    entry = EventRegistration.objects.get(category=now)

    url = f"/api/v1/teams/{team.id}/"
    body = {"name": "Bhatt XI", "name_hi": "भट्ट एकादश"}
    assert org.patch(url, body, format="json").status_code == 200
    names = dict(Team.objects.values_list("category", "name"))
    assert names == {past.pk: "Bhat XI", now.pk: "Bhatt XI", other.pk: "Bhatt Juniors"}
    assert Team.objects.get(category=now).name_hi == "भट्ट एकादश"
    after = EventRegistration.objects.get(pk=entry.pk)
    assert after.version == entry.version + 1 and after.updated_at > entry.updated_at
    # Another change of the page touches no event.
    assert org.patch(url, {"short_name": "BXI"}, format="json").status_code == 200
    assert EventRegistration.objects.get(pk=entry.pk).version == after.version


@pytest.mark.django_db
def test_a_manager_renames_the_team_in_an_event_only_while_they_may_change_the_entry():
    ravi, ravi_p = _person("ravi@samaj.test", "Ravi")
    team = _team(ravi_p, "Bhat XI", 11)
    fest, _, group = _event()
    assert ravi.post(_url(group), {"team_id": str(team.id)}, format="json").status_code == 201
    url = f"/api/v1/teams/{team.id}/"

    def shown() -> str:
        return Team.objects.get(category=group).name

    assert ravi.patch(url, {"name": "Bhatt XI"}, format="json").status_code == 200
    assert shown() == "Bhatt XI"
    Festival.objects.filter(pk=fest.pk).update(lists_locked=True)
    assert ravi.patch(url, {"name": "Best Team"}, format="json").status_code == 200
    assert shown() == "Bhatt XI"
    Festival.objects.filter(pk=fest.pk).update(lists_locked=False)
    EventCategory.objects.filter(pk=group.pk).update(registration_open=False)
    assert ravi.patch(url, {"name": "Bhatt XI"}, format="json").status_code == 200
    assert ravi.patch(url, {"name": "Best Team"}, format="json").status_code == 200
    assert shown() == "Bhatt XI"


@pytest.mark.django_db
def test_a_team_enters_with_its_hindi_name():
    org, org_p = _person("org@samaj.test", "Org", RoleAssignment.Role.ADMIN)
    team = _team(org_p, "Bhatt XI", 11)
    svc.update_team(org_p, team, {"name_hi": "भट्ट एकादश"})
    _, _, group = _event()
    assert org.post(_url(group), {"team_id": str(team.id)}, format="json").status_code == 201
    assert Team.objects.get(category=group).name_hi == "भट्ट एकादश"
