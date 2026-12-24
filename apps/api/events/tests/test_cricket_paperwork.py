"""Spec 031 Part C: printable sheets for the "Cricket innings" result style (fixtures, team
sheets, innings scoresheets, super over, squad form) from the spec 030 Paperwork Pack.
Made-up people only."""

from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

import pytest

from accounts.models import MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    Team,
    TeamMember,
)
from events.tests.test_offline_paperwork_podium_stage import FORBIDDEN_PII_KEYS

pytestmark = pytest.mark.django_db


def _keys(node: Any) -> set[str]:
    if isinstance(node, dict):
        return set(node) | set().union(*(_keys(v) for v in node.values()))
    if isinstance(node, list):
        return set().union(*(_keys(v) for v in node)) if node else set()
    return set()


def _event(overs: int = 8) -> dict[str, Any]:
    fest = Festival.objects.create(
        title="Winter Meet", slug="winter-meet-31", is_published=True, start_date=date(2027, 1, 2)
    )
    game = ActivityModule.objects.create(
        festival=fest,
        name="Bat and Ball",
        template_type="CRICKET_INNINGS",
        template_config={"overs_per_side": overs, "players_per_team": 11},
    )
    other = ActivityModule.objects.create(festival=fest, name="Board Game", template_type="GENERIC")
    group = EventCategory.objects.create(
        module=game, name="Open", entry_type="TEAM", format="KNOCKOUT", playing=11, squad_max=15
    )
    regs = []
    for t, team_name in enumerate(("River Side", "Hill Top")):
        captain = MemberProfile.objects.create(
            full_name=f"Captain {t}",
            full_name_hi=f"कप्तान {t}",
            village_unit="North Village",
            phone=f"+91980000110{t}",
            date_of_birth=date(1990, 1, 1),
            father_or_spouse_name="Private Parent",
        )
        team = Team.objects.create(category=group, name=team_name, captain_member=captain)
        TeamMember.objects.create(team=team, member=captain, role_label="Captain")
        TeamMember.objects.create(team=team, guest_name=f"Name Only {t}")
        regs.append(EventRegistration.objects.create(category=group, team=team, notes="private"))
    match = Match.objects.create(
        category=group,
        side_a_registration=regs[0],
        side_b_registration=regs[1],
        round_label="Final",
        notes="private note",
        score_payload={"reduced_overs": 6},
    )
    return {"fest": fest, "game": game, "other": other, "group": group, "match": match}


def _pack(client: Any, fest: Festival, **params: str) -> Any:
    return client.get(
        f"/api/v1/festivals/{fest.slug}/paperwork-pack/", {"doc_type": "innings", **params}
    )


def test_innings_sheets_carry_squads_and_overs_but_no_private_fields() -> None:
    env = _event()
    client, org = _person("org-31@samaj.test", "Org")
    RoleAssignment.objects.create(member=org, role="ORGANIZER", scope_festival_id=env["fest"].id)
    res = _pack(client, env["fest"])
    assert res.status_code == 200, res.content
    data = res.json()
    assert [m["id"] for m in data["modules"]] == [str(env["game"].id)]  # Other games left out.
    cat = data["modules"][0]["categories"][0]
    assert (cat["playing"], cat["squad_max"]) == (11, 15)
    match = cat["matches"][0]
    assert match["overs"] == 6  # The match's reduced overs win over the game's 8.
    assert match["side_a_registration_id"] == str(env["match"].side_a_registration_id)
    squad = next(p for p in cat["participants"] if p["display_name"] == "River Side")
    players = squad["team_players"]
    assert [p["name"] for p in players] == ["Captain 0", "Name Only 0"] or {
        p["name"] for p in players
    } == {"Captain 0", "Name Only 0"}
    captain = next(p for p in players if p["is_captain"])
    assert (captain["name_hi"], captain["village"]) == ("कप्तान 0", "North Village")

    leaked = _keys(data) & FORBIDDEN_PII_KEYS
    assert leaked == set(), leaked
    # A random id, or the fraction of a second, may hold the digits of a secret.
    text = re.sub(
        r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}|(?<=:\d\d)\.\d+",
        "",
        json.dumps(data, ensure_ascii=False),
    )
    for secret in ("+919800001100", "1990-01-01", "Private Parent", "private note", "500"):
        assert secret not in text


def test_a_scorer_of_another_game_cannot_print_the_innings_sheets() -> None:
    env = _event()
    client, scorer = _person("scorer-31@samaj.test", "Scorer")
    RoleAssignment.objects.create(
        member=scorer,
        role=RoleAssignment.Role.ORGANIZER,
        scope_festival_id=env["fest"].id,
        scope_module_id=env["other"].id,
    )
    res = _pack(client, env["fest"], module_id=str(env["game"].id))
    assert res.status_code == 403 or not res.json()["modules"]


@pytest.mark.parametrize("overs", [6, 8, 10])
def test_the_sheet_gets_the_games_overs(overs: int) -> None:
    env = _event(overs)
    env["match"].score_payload = {}
    env["match"].save()
    client, org = _person(f"org-{overs}@samaj.test", "Org")
    RoleAssignment.objects.create(member=org, role="ORGANIZER", scope_festival_id=env["fest"].id)
    match = _pack(client, env["fest"]).json()["modules"][0]["categories"][0]["matches"][0]
    assert match["overs"] == overs
