"""Spec 017 Part D: the public team page and players moving between teams (T018)."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from accounts.tests.test_member_register import _person
from events.models import Match, TeamGame
from events.services import teams as svc
from events.services.team_entries import enter_team
from events.tests.test_team_entries import _event, _team

PRIVATE = {"phone", "email", "address", "date_of_birth", "claim_code"}


def _keys(value: object) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in _keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in _keys(v)}
    return set()


@pytest.mark.django_db
def test_public_page_shows_results_medal_and_only_names_photos_roles():
    """US4 independent test."""
    _, ravi_p = _person("ravi@samaj.test", "Ravi")
    _, sita_p = _person("sita@samaj.test", "Sita")
    fest, _, group = _event()
    group.format = "KNOCKOUT"
    group.save()
    home = _team(ravi_p, "Bhatt XI", 11)
    away = _team(sita_p, "Joshi XI", 11, start=20)
    for p in svc.squad(home):
        p.member.phone = "+919876543210"
        p.member.email = "x@samaj.test"
        p.member.save()
    reg_a = enter_team(ravi_p, group, home)
    reg_b = enter_team(sita_p, group, away)
    Match.objects.create(
        category=group,
        side_a_registration=reg_a,
        side_b_registration=reg_b,
        round_label="Final",
        round_number=1,
        status=Match.Status.COMPLETED,
        winner_side="A",
        winner_registration=reg_a,
    )
    data = APIClient().get(f"/api/v1/teams/public/{home.slug}/").json()
    assert data["name"] == "Bhatt XI" and data["manager_name"] == "Ravi"
    assert len(data["players"]) == 11 and data["players"][0]["roles"] == ["captain"]
    event = data["events"][0]
    assert (event["played"], event["won"], event["lost"]) == (1, 1, 0)
    assert event["place"] == 1 and data["medals"] == {"gold": 1, "silver": 0, "bronze": 0}
    assert not (_keys(data) & PRIVATE)
    loser = APIClient().get(f"/api/v1/teams/public/{away.slug}/").json()
    assert loser["events"][0]["place"] == 2 and loser["medals"]["silver"] == 1

    # Hidden teams and unpublished events stay off the page.
    fest.is_published = False
    fest.save()
    assert APIClient().get(f"/api/v1/teams/public/{home.slug}/").json()["events"] == []
    home.active = False
    home.save()
    assert APIClient().get(f"/api/v1/teams/public/{home.slug}/").status_code == 404


@pytest.mark.django_db
def test_a_player_moves_and_the_old_team_keeps_them_for_past_events():
    """US5: records stay; the old team's past squad still shows the player."""
    ravi, ravi_p = _person("ravi@samaj.test", "Ravi")
    _, sita_p = _person("sita@samaj.test", "Sita")
    _, _, group = _event()
    old = _team(ravi_p, "Bhatt XI", 11)
    enter_team(ravi_p, group, old)
    mover = svc.squad(old)[5]
    name = mover.member.full_name
    svc.remove_player(ravi_p, mover)
    new = svc.create_team(sita_p, TeamGame.objects.get(name="Cricket"), {"name": "Joshi XI"})
    svc.add_player(sita_p, new, member=mover.member)

    page = APIClient().get(f"/api/v1/teams/public/{old.slug}/").json()
    assert name not in [p["full_name"] for p in page["players"]]
    assert name in page["events"][0]["players"]
    assert name in [
        p["full_name"]
        for p in APIClient().get(f"/api/v1/teams/public/{new.slug}/").json()["players"]
    ]
    # The old team's manager sees them under former players, and can take them back.
    team = ravi.get(f"/api/v1/teams/{old.id}/").json()
    assert [p["full_name"] for p in team["former"]] == [name]
