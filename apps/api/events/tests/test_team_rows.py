"""Spec 031 FR-013: a team is one row in the lists. Made-up people only."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from accounts.models import MemberProfile, RoleAssignment
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    Team,
    TeamMember,
)


def _setup() -> dict[str, Any]:
    fest = Festival.objects.create(
        title="Winter Meet", slug="winter-meet", is_published=True, start_date=date(2027, 1, 2)
    )
    game = ActivityModule.objects.create(
        festival=fest,
        name="Bat and Ball",
        template_type="CRICKET_INNINGS",
    )
    group = EventCategory.objects.create(module=game, name="Open", entry_type="TEAM")
    players = [
        MemberProfile.objects.create(full_name=f"Player {n:02d}", phone=f"+9198000000{n:02d}")
        for n in range(11)
    ]
    captain = players[5]
    team = Team.objects.create(category=group, name="River Side", captain_member=captain)
    for p in players:
        TeamMember.objects.create(team=team, member=p)
    reg = EventRegistration.objects.create(category=group, team=team)
    org = MemberProfile.objects.create(full_name="Org Person")
    RoleAssignment.objects.create(member=org, role="ORGANIZER", scope_festival_id=fest.id)
    return {
        "fest": fest,
        "game": game,
        "group": group,
        "reg": reg,
        "team": team,
        "players": players,
        "captain": captain,
        "org": org,
    }


@pytest.mark.django_db
def test_lists_show_one_row_per_team_with_its_players_under_the_team_name() -> None:
    """FR-013 (T022): the check-in sheet uses these rows."""
    from events.services.participant_sheet import build_festival_participant_sheet

    env = _setup()
    sheet = build_festival_participant_sheet(env["fest"], env["org"])
    rows = [r for r in sheet["rows"] if str(r["registration_id"]) == str(env["reg"].id)]
    assert len(rows) == 1
    row = rows[0]
    assert row["player_name"] == "River Side"
    assert [m["display_name"] for m in row["members"]] == [f"Player {n:02d}" for n in range(11)]
    assert all(f"Player {n:02d}" in row["partner_team"] for n in range(11))

    public = build_festival_participant_sheet(env["fest"], None)
    public_rows = [r for r in public["rows"] if str(r["registration_id"]) == str(env["reg"].id)]
    assert len(public_rows) == 1 and public_rows[0]["player_name"] == "River Side"
    assert "+9198" not in str(public_rows[0])
