"""Spec 031 Part E: one fee per team entry, paid by the team's captain. Made-up people only."""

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
from events.services.cash_sheet import cash_sheet
from events.services.fees import entries_of, team_payer, total_fee

FEE = 1100


def _setup(basis: str = "PER_TEAM") -> dict[str, Any]:
    fest = Festival.objects.create(
        title="Winter Meet", slug="winter-meet", is_published=True, start_date=date(2027, 1, 2)
    )
    game = ActivityModule.objects.create(
        festival=fest,
        name="Bat and Ball",
        template_type="CRICKET_INNINGS",
        entry_fee_amount=FEE,
        fee_billing_basis_override=basis,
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


def _reg(env: dict[str, Any]) -> EventRegistration:
    return EventRegistration.objects.prefetch_related("team__members__member").get(pk=env["reg"].pk)


def _payer(reg: EventRegistration) -> Any:
    place = team_payer(reg)
    assert place is not None
    return place.member_id


def _owes(env: dict[str, Any], member: MemberProfile) -> int:
    return total_fee(env["fest"], member, entries_of(env["fest"], member))


@pytest.mark.django_db
def test_a_team_of_eleven_owes_one_fee_owed_by_its_captain() -> None:
    env = _setup()
    assert _payer(_reg(env)) == env["captain"].id
    assert _owes(env, env["captain"]) == FEE
    assert all(_owes(env, p) == 0 for p in env["players"] if p != env["captain"])
    sheet = cash_sheet(env["fest"])
    assert [(r["name"], r["amount"]) for r in sheet["rows"]] == [(env["captain"].full_name, FEE)]


@pytest.mark.django_db
def test_without_a_captain_the_first_player_by_name_pays():
    env = _setup()
    env["team"].captain_member = None
    env["team"].save()
    reg = EventRegistration.objects.prefetch_related("team__members__member").get(pk=env["reg"].pk)
    assert _payer(reg) == env["players"][0].id


@pytest.mark.django_db
def test_per_player_fees_are_unchanged() -> None:
    env = _setup(basis="PER_ACTIVITY")
    assert _owes(env, env["players"][0]) == FEE
    assert cash_sheet(env["fest"])["total"] == 11 * FEE


@pytest.mark.django_db
def test_lists_show_one_row_per_team_with_its_players_under_the_team_name() -> None:
    """FR-013 (T022): the check-in sheet, verification list and receipt picker use these rows."""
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
