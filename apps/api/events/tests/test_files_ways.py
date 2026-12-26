"""Spec 076: the ways in which people write their lists, each as short as it can be."""

from __future__ import annotations

from typing import Any

import pytest

from accounts.models import MemberProfile
from events.models import Team
from events.services.files.takeout import entries
from events.services.files.words import cut_private, tidy_name
from events.tests.file_trials import bring, card, check, game, made_up_event

pytestmark = pytest.mark.django_db

ONE = ("Men Singles", "SOLO", {"gender_filter": "MALE"})
TWO = ("Men Doubles", "DOUBLES", {"gender_filter": "MALE"})
MANY = ("Men Team", "TEAM", {"gender_filter": "MALE"})


@pytest.fixture
def fest() -> Any:
    fest = made_up_event()
    game(fest, "Carrom", ONE, TWO)
    game(fest, "Rope", MANY)
    game(fest, "Ball", MANY)
    card("Old Person", village_unit="Rampura")
    card("Older Person", village_unit="Devpura")
    return fest


def told(result: dict[str, Any]) -> list[str]:
    """The result of a check in short lines."""

    def who(p: dict[str, Any]) -> str:
        said = [p["name"], *(f"({r})" for r in p["roles"])]
        said += [f"~{p['village']}"] if p.get("village") else []
        return " ".join(said) + (f" & {p['partner']}" if p.get("partner") else "")

    out = []
    for g in result["games"]:
        for c in g["groups"]:
            rows = [f"{t['name']} [{', '.join(map(who, t['players']))}]" for t in c["teams"]]
            rows += [who(e) + (" ?" if e["looking"] else "") for e in c["entries"]]
            out.append(f"{g['name']}, {c['name']}: {'; '.join(rows)}")
    out += [f"left {x['line']} {x['why']}" for x in result["left"]]
    out += [f"ask {q['kind']} {', '.join(x['text'] for x in q['lines'])}" for q in _open(result)]
    return out


def _open(result: dict[str, Any]) -> list[dict[str, Any]]:
    return [q for q in result["questions"] if q["needed"] and not q["answer"]]


PAIRS = ["Carrom, Men Doubles: Arun One & Bharat Two; Chetan Three & Dilip Four"]
TEAMS = ["Rope, Men Team: Lions [Arun One, Bharat Two]; Tigers [Chetan Three]"]
HEAD = "# Rope\n## Men Team\n"
SINGLES = "# Carrom\n## Men Singles\n"

WAYS: dict[str, tuple[str, list[str]]] = {
    # --- pairs
    "two player columns": (
        "Game,Group,Player 1,Player 2\nCarrom,Men Doubles,Arun One,Bharat Two\n"
        "Carrom,Men Doubles,Chetan Three,Dilip Four\n",
        PAIRS,
    ),
    "a number for each pair": (
        "Game,Group,Pair No.,Player\nCarrom,Men Doubles,1,Arun One\nCarrom,Men Doubles,1,Bharat Two"
        "\nCarrom,Men Doubles,2,Chetan Three\nCarrom,Men Doubles,2,Dilip Four\n",
        PAIRS,
    ),
    "a team for each pair": (
        "Game,Group,Team,Player\nCarrom,Men Doubles,Team 1,Arun One\nCarrom,Men Doubles,Team 1,"
        "Bharat Two\nCarrom,Men Doubles,Team 2,Chetan Three\nCarrom,Men Doubles,Team 2,Dilip Four",
        PAIRS,
    ),
    "a partner column": (
        "Game,Group,Name,Partner\nCarrom,Men Doubles,Arun One,Bharat Two\nCarrom,Men Doubles,"
        "Chetan Three,\n",
        ["Carrom, Men Doubles: Arun One & Bharat Two; Chetan Three ?"],
    ),
    "two names in one cell, each with its village": (
        "Game,Group,Player\nCarrom,Men Doubles,Arun One (Rampura) & Bharat Two - Devpura\n"
        '"Carrom","Men Doubles","Chetan Three, Rampura & Dilip Four"\n',
        [
            "Carrom, Men Doubles: Arun One ~Rampura & Bharat Two; "
            "Chetan Three ~Rampura & Dilip Four",
        ],
    ),
    # --- places in a table
    "merged cells": (
        "Game,Group,Team,Player\nRope,Men Team,Lions,Arun One\n,,,Bharat Two\n,,Tigers,Chetan Three"
        "\nCarrom,Men Singles,,Firoz Six\n,,,Gopal Seven\n",
        [*TEAMS, "Carrom, Men Singles: Firoz Six; Gopal Seven"],
    ),
    "the team only in its first row": (
        "Game,Group,Team,Player\nRope,Men Team,Lions,Arun One\nRope,Men Team,,Bharat Two\n"
        "Rope,Men Team,Tigers,Chetan Three\n",
        TEAMS,
    ),
    "a forgotten group": (
        "Game,Group,Player\nCarrom,Men Singles,Arun One\nCarrom,Men Singles,Bharat Two\n"
        "Carrom,Men Doubles,Dilip Four & Esh Five\nCarrom,,Firoz Six\nCarrom,Men Singles,Gopal Six",
        [
            "Carrom, Men Singles: Arun One; Bharat Two; Gopal Six",
            "Carrom, Men Doubles: Dilip Four & Esh Five",
            "ask group Firoz Six",
        ],
    ),
    "a forgotten team": (
        "Game,Group,Team,Player\nRope,Men Team,Lions,Arun One\nRope,Men Team,Lions,Bharat Two\n"
        "Rope,Men Team,,Dilip Four\nRope,Men Team,Tigers,Chetan Three\n",
        [*TEAMS, "left 4 no_team"],
    ),
    "a forgotten team in a Markdown table": (
        "| Game | Group | Team | Player |\n|---|---|---|---|\n"
        "| Rope | Men Team | Lions | Arun One |\n"
        "| Rope | Men Team | Lions | Bharat Two |\n| Rope | Men Team | | Dilip Four |\n"
        "| Rope | Men Team | Tigers | Chetan Three |\n",
        [*TEAMS, "left 5 no_team"],
    ),
    "two lists below each other": (
        "Game,Group,Team,Player\nRope,Men Team,Lions,Arun One\nRope,Men Team,Lions,Bharat Two\n"
        "Rope,Men Team,Tigers,Chetan Three\nBall,Men Team,Reds,Dilip Four\n,,,Esh Five\n"
        ",,Blues,Gopal Seven\n,,,Hari Eight\n",
        [*TEAMS, "Ball, Men Team: Reds [Dilip Four, Esh Five]; Blues [Gopal Seven, Hari Eight]"],
    ),
    "the group beside the game": (
        "Name,Game\nArun One,Carrom - Men Singles\nBharat Two,Carrom (Men Singles)\n"
        "Chetan Three,Carrom Men Singles\n",
        ["Carrom, Men Singles: Arun One; Bharat Two; Chetan Three"],
    ),
    "several games in one cell": (
        'Name,Village,Game\nArun One,Rampura,"Rope, Carrom - Men Singles"\n',
        ["Rope, Men Team: ", "Carrom, Men Singles: Arun One ~Rampura", "left 2 no_team"],
    ),
    "the name first": (
        "S.No,Name,Father Name,Mobile,Village,Game,Category\n"
        "1,Arun One,Hari One,9825077001,Rampura,Carrom,Men Singles\n",
        ["Carrom, Men Singles: Arun One ~Rampura"],
    ),
    "Hindi headers": (
        "खेल,समूह,टीम,खिलाड़ी का नाम,गाँव\nRope,Men Team,शेर,अरुण एक,रामपुरा\n",
        ["Rope, Men Team: शेर [अरुण एक ~रामपुरा]"],
    ),
    "a title and semicolons": (
        "Final list 2027;;\n;;\nGame;Group;Player\nCarrom;Men Singles;Arun One\n",
        ["Carrom, Men Singles: Arun One", "left 1 title"],
    ),
    "sums below": (
        "Game,Group,Player\nCarrom,Men Singles,Arun One\n,Total,1\nGrand total,,1\n",
        ["Carrom, Men Singles: Arun One", "left 3 total", "left 4 total"],
    ),
    "JSON": (
        '[{"game": "Carrom", "group": "Men Doubles", "player": "Arun One", '
        '"partner": "Bharat Two"}, '
        '{"game": "Carrom", "group": "Men Doubles", "player": "Chetan Three & Dilip Four"}]',
        PAIRS,
    ),
    # --- the players of a team
    "a column for each player": (
        "Game,Group,Team,Captain,Player 1,Player 2\nRope,Men Team,Lions,,Arun One,Bharat Two\n"
        "Rope,Men Team,Tigers,,Chetan Three,\n",
        TEAMS,
    ),
    "all players in one cell": (
        'Game,Group,Team,Players\nRope,Men Team,Lions,"Arun One & Bharat Two"\n'
        "Rope,Men Team,Tigers,Chetan Three\n",
        TEAMS,
    ),
    "one player on each line of a cell": (
        "| Game | Group | Team | Players |\n|---|---|---|---|\n"
        "| Rope | Men Team | Lions | Arun One<br>Bharat Two |\n"
        "| Rope | Men Team | Tigers | Chetan Three |\n",
        TEAMS,
    ),
    "a team in one line": (
        "Game: Rope\nGroup: Men Team\nLions: Arun One, Bharat Two\nTigers: Chetan Three\n",
        TEAMS,
    ),
    "players side by side": (
        f"{HEAD}### Lions\nArun One, Bharat Two\n### Tigers\n- Chetan Three\n",
        TEAMS,
    ),
    "players with an ampersand": (
        f"{HEAD}### Lions\n- Arun One & Bharat Two\n### Tigers\n- Chetan Three\n",
        TEAMS,
    ),
    "small lists below bold names": (
        f"{HEAD}- **Lions**\n  - Arun One\n  - Bharat Two\n- **Tigers**\n  - Chetan Three\n",
        TEAMS,
    ),
    "a word before the captain": (
        f"{HEAD}### Lions\nCaptain - Arun One\nVice captain: Bharat Two\n- Chetan Three\n",
        [
            "Rope, Men Team: Lions [Chetan Three, Arun One (Captain), Bharat Two (Vice-captain)]",
        ],
    ),
    # --- chats
    "a chat with bold lines": (
        "*Carrom - Men Singles*\n1. Arun One\n2. Bharat Two\n\n*Rope - Men Team*\n*Lions*\n"
        "1. Chetan Three (C)\n2. Dilip Four\n*Tigers*\n1. Esh Five\n",
        [
            "Carrom, Men Singles: Arun One; Bharat Two",
            "Rope, Men Team: Lions [Chetan Three (Captain), Dilip Four]; Tigers [Esh Five]",
        ],
    ),
    "a chat with small pictures": (
        "🏏 *Rope* 🏏\n*Men Team*\n\n🔴 *Lions* 🔴\n1️⃣ Arun One\n2️⃣ Bharat Two\n"
        "🔵 *Tigers*\n1️⃣ Chetan Three\n",
        TEAMS,
    ),
    "a chat without any marks": (
        "Rope Men Team\nLions\n1. Arun One\n2. Bharat Two\nTigers\n1. Chetan Three\n",
        TEAMS,
    ),
    "teams with a number": (
        f"{HEAD}Team 1\n- Arun One\n- Bharat Two\nTeam 2\n- Chetan Three\n",
        ["Rope, Men Team: Team 1 [Arun One, Bharat Two]; Team 2 [Chetan Three]"],
    ),
    "another group in bold": (
        "*Carrom Men Singles*\n1. Arun One\n*Veterans*\n1. Bharat Two\n",
        ["Carrom, Men Singles: Arun One", "ask group Bharat Two"],
    ),
    "the words of an AI around it": (
        "Sure! Here is the list you asked for:\n\n```markdown\n# Carrom\n## Men Singles\n"
        "- Arun One\n```\nLet me know if you want any changes.\n",
        ["Carrom, Men Singles: Arun One", "left 1 not_understood", "left 8 not_understood"],
    ),
    "all kinds of numbers": (
        f"{SINGLES}1) Arun One\n(2) Bharat Two\n3 Chetan Three\n4- Dilip Four\n5: Esh Five\n",
        ["Carrom, Men Singles: Arun One; Bharat Two; Chetan Three; Dilip Four; Esh Five"],
    ),
    # --- what stands beside a name
    "teams of one village": (
        f"{HEAD}- Rampura (A)\n- Rampura (B)\n- Rampura (C)\n",
        ["Rope, Men Team: Rampura (A) []; Rampura (B) []; Rampura (C) []"],
    ),
    "teams of one village with players": (
        f"{HEAD}- Rampura (B)\n  - Arun One\n- Rampura (C)\n  - Bharat Two\n",
        ["Rope, Men Team: Rampura (B) [Arun One]; Rampura (C) [Bharat Two]"],
    ),
    "a village the site knows": (
        f"{SINGLES}- Arun One - Rampura\n- Bharat Two, Rampura\n- Chetan Three (Rampura)\n"
        "- Dilip Four / Rampura\n",
        [
            "Carrom, Men Singles: Arun One ~Rampura; Bharat Two ~Rampura; Chetan Three ~Rampura; "
            "Dilip Four ~Rampura",
        ],
    ),
    "a village in the cell of the name": (
        'Game,Group,Player\nCarrom,Men Singles,Arun One (Rampura)\nCarrom,Men Singles,"Bharat Two, '
        'Rampura"\nCarrom,Men Singles,Chetan Three (Senior)\n',
        [
            "Carrom, Men Singles: Arun One ~Rampura; Bharat Two ~Rampura; Chetan Three (Senior)",
        ],
    ),
    "two people in a group for one": (
        f"{SINGLES}- Arun One, Bharat Two\n- Chetan Three & Dilip Four\n",
        ["Carrom, Men Singles: ", "left 3 two_names", "left 4 two_names"],
    ),
    "the people of one village": (
        f"{SINGLES}Rampura: Arun One, Bharat Two\n",
        ["Carrom, Men Singles: Arun One ~Rampura; Bharat Two ~Rampura"],
    ),
}


@pytest.mark.parametrize("way", WAYS)
def test_a_list_is_read(fest: Any, way: str) -> None:
    text, wanted = WAYS[way]
    assert told(check(fest, text)) == wanted


def test_a_place_that_nobody_knows_is_said(fest: Any) -> None:
    result = check(fest, f"{SINGLES}- Arun One - Newplace\n- Bharat Two - 9\n")
    first, second = result["games"][0]["groups"][0]["entries"]
    assert (first["name"], first["village"]) == ("Arun One", "Newplace")
    assert first["notes"] == [{"code": "taken_as_village", "value": "Newplace"}]
    assert second["name"] == "Bharat Two"
    assert second["notes"] == [{"code": "not_understood", "what": "full_name", "value": "9"}]


def test_a_team_named_by_its_players_is_said(fest: Any) -> None:
    team = check(fest, f"{HEAD}- Arun One, Bharat Two, Chetan Three\n")["games"][0]["groups"][0]
    assert team["teams"][0]["notes"] == [{"code": "comma_in_name"}]


def test_letters_that_tell_teams_apart_are_no_mistake(fest: Any) -> None:
    result = check(fest, f"{HEAD}- Lions A\n- Lions B\n- Tigerss\n- Tigers\n")
    teams = result["games"][0]["groups"][0]["teams"]
    assert [t["name"] for t in teams if t["notes"]] == ["Tigerss", "Tigers"]


@pytest.mark.parametrize(
    ("text", "name", "found"),
    [
        ("Arun One 9825077001", "Arun One", {"phone": "9825077001"}),
        ("Arun One - 98250 77001", "Arun One", {"phone": "98250 77001"}),
        ("Arun One (9825077001)", "Arun One", {"phone": "9825077001"}),
        ("Arun One, Rampura, 9825077001", "Arun One, Rampura", {"phone": "9825077001"}),
        ("Arun One Mob. +91 98250-77001", "Arun One", {"phone": "+91 98250-77001"}),
        ("अरुण एक मो. नं. ९८२५०७७००१", "अरुण एक", {"phone": "9825077001"}),
        ("Arun One 079-26301234", "Arun One", {"phone": "079-26301234"}),
        ("Arun One 12-05-1990", "Arun One", {"date_of_birth": "12-05-1990"}),
        ("Arun One a.one@example.com", "Arun One", {"email": "a.one@example.com"}),
        ("Lions 9825077001 (A)", "Lions (A)", {"phone": "9825077001"}),
        ("Batch 1998-2001", "Batch 1998-2001", {}),
        ("Team 11", "Team 11", {}),
    ],
)
def test_a_number_is_no_part_of_a_name(text: str, name: str, found: dict[str, str]) -> None:
    assert cut_private(text)[1] == found
    assert tidy_name(text) == name


PRIVATE = ("9825077", "98250 77", "a.one@", "1990")


def test_private_details_beside_a_name_are_never_shown(fest: Any) -> None:
    """Names, teams and villages are for everybody. Whatever stands beside them in a file must
    not come along."""
    bring(
        fest,
        f"{SINGLES}1. Arun One 9825077001\n2. Bharat Two (98250 77002)\n"
        "3. Chetan Three, Rampura, 9825077003\n4. Dilip Four a.one@example.com\n"
        "5. Esh Five - Rampura 9825077005\n6. Firoz Six 12-05-1990\n"
        f"{HEAD}### Lions 9825077007\nCaptain: Gopal Seven 9825077008\n- Hari Eight 98250 77009\n",
    )
    bring(
        fest,
        "Game,Group,Team,Player,Village,Title\nBall,Men Team,Reds 9825077010,Ishan Nine 9825077011,"
        "Rampura 9825077012,\nCarrom,Men Singles,,Jay Ten,Devpura,Song 9825077013\n",
    )
    seen = [*Team.objects.values_list("name", "name_hi")]
    seen += MemberProfile.objects.values_list("full_name", "full_name_hi", "village_unit")
    text = " ".join(str(v) for row in seen for v in row)
    text += str(entries(fest, staff=False).rows)
    assert "Lions" in text and "Ishan Nine" in text and "Jay Ten" in text
    assert not [p for p in PRIVATE if p in text]
    # What clearly belongs to a person is kept where only staff see it.
    phones = dict(MemberProfile.objects.values_list("full_name", "phone"))
    assert phones["Arun One"] == "+919825077001"
    assert phones["Bharat Two"] == "+919825077002"
    assert phones["Chetan Three"] == "+919825077003"
    assert phones["Ishan Nine"] == "+919825077011"
