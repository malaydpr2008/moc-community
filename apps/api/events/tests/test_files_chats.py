"""Spec 076: lists as they come out of chats and spreadsheets, with everything people write around
the names: sums, remarks, substitutes, teams beside each other."""

from __future__ import annotations

from typing import Any

import pytest

from accounts.models import MemberProfile
from core.files import FileError
from core.names import is_stand_in, is_total, without_count
from events.services.files.cells import split_name
from events.tests.file_trials import bring, check, comma, excel, made_up_event
from events.tests.test_files_ways import HEAD, SINGLES, fest, told  # noqa: F401  (a fixture)

pytestmark = pytest.mark.django_db

DOUBLES = "# Carrom\n## Men Doubles\n"
TWO_TEAMS = ["Rope, Men Team: Lions [Asha One, Bina Two]; Tigers [Dev Four, Esha Five]"]
LED = [
    "Rope, Men Team: Lions [Asha One (Captain), Bina Two]; Tigers [Dev Four (Captain), Esha Five]"
]
PAIRS = ["Carrom, Men Doubles: Arun One & Bharat Two; Chetan Three & Dilip Four"]
BOTH = ["Carrom, Men Singles: Arun One; Bharat Two"]

WAYS: dict[str, tuple[str | bytes, list[str]]] = {
    # --- sums and remarks
    "a sum below each team": (
        f"{HEAD}Lions\n1. Asha One\n2. Bina Two\nTotal: 2 players\nTigers\n1. Dev Four\n"
        "2. Esha Five\nकुल खिलाड़ी 2\n",
        [*TWO_TEAMS, "left 6 total", "left 10 total"],
    ),
    "a sum in the last row": (
        "Game,Group,Team,Player\nRope,Men Team,Lions,Asha One\nRope,Men Team,Total,1\nTotal,,,1\n",
        ["Rope, Men Team: Lions [Asha One]", "left 3 total", "left 4 total"],
    ),
    "a sum below a table of games": (
        "Game,Group,Who takes part\nChess,Open,One person\nTotal,1,\n",
        ["Chess, Open: ", "left 3 total"],
    ),
    "how many beside the name": (
        f"{HEAD}Lions (2 players)\n1. Asha One\n2. Bina Two\nTigers - 2 खिलाड़ी\n1. Dev Four\n"
        "2. Esha Five\n# Carrom\n## Men Singles (2)\n1. Arun One\n2. Bharat Two\n",
        [*TWO_TEAMS, *BOTH],
    ),
    "teams that have a number": (
        f"{HEAD}Lions (1)\n1. Asha One\nLions (2)\n1. Bina Two\n",
        ["Rope, Men Team: Lions (1) [Asha One]; Lions (2) [Bina Two]"],
    ),
    "nobody yet": (
        "# Carrom\n## Men Singles\nNil\n## Men Doubles\nNo entries\n",
        [
            "Carrom, Men Singles: ",
            "Carrom, Men Doubles: ",
            "left 3 stand_in",
            "left 5 stand_in",
        ],
    ),
    "who looks after the team": (
        f"{HEAD}Lions\nCoach: Mohan Nine\nContact: 98250 00001\nVillage: Rampura\n1. Asha One\n"
        "2. Bina Two\n",
        [
            "Rope, Men Team: Lions [Asha One ~Rampura, Bina Two ~Rampura]",
            "left 4 not_understood",
            "left 5 whose",
        ],
    ),
    # --- the captain
    "the captain in the first line": (
        f"{HEAD}Lions\nCaptain: Asha One\n1. Asha One\n2. Bina Two\n\nTigers\nCaptain: Dev Four\n"
        "1. Dev Four\n2. Esha Five\n",
        LED,
    ),
    "the captain first, no numbers": (
        f"{HEAD}Lions\nCaptain: Asha One\nAsha One\nBina Two\nTigers\nCaptain: Dev Four\n"
        "Dev Four\nEsha Five\n",
        LED,
    ),
    "the captain in the last line": (
        f"{HEAD}*Lions*\nAsha One\nBina Two\nCaptain: Asha One\n*Tigers*\nDev Four\nEsha Five\n"
        "Captain: Dev Four\n",
        LED,
    ),
    "a captain only in the second team": (
        f"{HEAD}*Lions*\nAsha One\nBina Two\n\nTigers\nCaptain: Dev Four\nEsha Five\n",
        ["Rope, Men Team: Lions [Asha One, Bina Two]; Tigers [Esha Five, Dev Four (Captain)]"],
    ),
    "the word captain alone in its line": (
        f"{HEAD}Lions:\nCaptain:\nAsha One\nPlayers:\nBina Two\n",
        ["Rope, Men Team: Lions [Asha One (Captain), Bina Two]"],
    ),
    "short words in brackets": (
        f"{HEAD}Lions\nAsha One (C)\nBina Two (VC)\nChaya Three (Rampura)\n",
        [
            "Rope, Men Team: Lions [Asha One (Captain), Bina Two (Vice-captain), "
            "Chaya Three ~Rampura]",
        ],
    ),
    "two of them in one bracket": (
        'Game,Group,Team,Players\nRope,Men Team,Lions,"Asha One (C & WK), Bina Two (VC)"\n',
        ["Rope, Men Team: Lions [Asha One (Captain), Bina Two (Vice-captain)]"],
    ),
    # --- parts of a team
    "substitutes": (
        f"{HEAD}Lions\nPlaying:\n1. Asha One\nSubstitutes:\n2. Bina Two\n\n*Tigers*\nPlayers:\n"
        "1. Dev Four\n2. Esha Five\n",
        [*TWO_TEAMS, "left 4 same_team", "left 6 same_team"],
    ),
    "headings inside a team": (
        f"{HEAD}### Lions\n#### Players\n- Asha One\n#### Reserve\n- Bina Two\n### Tigers\n"
        "- Dev Four\n- Esha Five\n",
        [*TWO_TEAMS, "left 6 same_team"],
    ),
    "a word above the names of a group": (f"{SINGLES}Players:\n1. Arun One\n2. Bharat Two\n", BOTH),
    # --- teams without any marks
    "blocks": (f"{HEAD}Lions\nAsha One\nBina Two\n\nTigers\nDev Four\nEsha Five\n", TWO_TEAMS),
    "one block with a role": (
        f"{HEAD}Lions\nAsha One (C)\nBina Two\n",
        ["Rope, Men Team: Lions [Asha One (Captain), Bina Two]"],
    ),
    "only the names of teams": (
        f"{HEAD}Lions\nTigers\n\nRoses\n",
        ["Rope, Men Team: Lions []; Tigers []; Roses []"],
    ),
    "a whole event without marks": (
        "Rope\nMen Team\n\nLions\nAsha One (C)\nBina Two\n\nTigers\nDev Four (C)\nEsha Five\n\n"
        "Carrom\nMen Singles\nArun One\nBharat Two\n",
        [*LED, *BOTH],
    ),
    "dashes below a plain name": (
        f"{HEAD}Lions\n- Asha One\n- Bina Two\n\nTigers\n- Dev Four\n- Esha Five\n",
        TWO_TEAMS,
    ),
    # --- a team in one line
    "players in brackets": (
        f"{HEAD}1. Lions (Asha One, Bina Two)\n2. Tigers (Dev Four, Esha Five)\n",
        TWO_TEAMS,
    ),
    "players after a dash": (
        f"{HEAD}1. Lions - Asha One, Bina Two\n2. Tigers - Dev Four, Esha Five\n",
        TWO_TEAMS,
    ),
    "only the captain in the line": (
        f"{HEAD}1. Lions (Captain: Asha One)\n2. Tigers - Captain: Dev Four\n",
        ["Rope, Men Team: Lions [Asha One (Captain)]; Tigers [Dev Four (Captain)]"],
    ),
    # --- pairs in two lines
    "the partner below the number": (
        f"{DOUBLES}1. Arun One\nBharat Two\n2. Chetan Three\nDilip Four\n",
        PAIRS,
    ),
    "pairs in blocks": (f"{DOUBLES}Arun One\nBharat Two\n\nChetan Three\nDilip Four\n", PAIRS),
    "two lines say nothing": (
        f"{DOUBLES}Arun One\nBharat Two\n",
        ["Carrom, Men Doubles: Arun One ?; Bharat Two ?"],
    ),
    "blocks in a group for one": (
        f"{SINGLES}Arun One\nBharat Two\n\nChetan Three\nDilip Four\n",
        ["Carrom, Men Singles: Arun One; Bharat Two; Chetan Three; Dilip Four"],
    ),
    # --- more about a person
    "details below each name": (
        f"{SINGLES}- Arun One\n  - Mobile: 98250 00001\n  - Village: Rampura\n- Bharat Two\n"
        "  - Mobile: 98250 00002\n",
        ["Carrom, Men Singles: Arun One ~Rampura; Bharat Two"],
    ),
    "people below their village": (
        f"{SINGLES}Rampura\n1. Arun One\nDevpura:\nBharat Two\n",
        ["Carrom, Men Singles: Arun One ~Rampura; Bharat Two ~Devpura"],
    ),
    "a second name in brackets": (
        f"{SINGLES}1. Arun (Raju) One\n",
        ["Carrom, Men Singles: Arun (Raju) One"],
    ),
    # --- one column for each team
    "teams side by side": (
        excel(
            ["Rope - Men Team"],
            ["Lions", "Tigers"],
            ["Asha One", "Dev Four"],
            ["Bina Two", "Esha Five"],
        ),
        TWO_TEAMS,
    ),
    "teams side by side, with numbers and a sum": (
        excel(
            ["Rope - Men Team"],
            ["S.No.", "Lions", "Tigers"],
            [1, "Asha One", "Dev Four"],
            [2, "Bina Two", "Esha Five"],
            ["Total", 2, 2],
        ),
        [*TWO_TEAMS, "left 5 total"],
    ),
    "the place in two cells above": (
        excel(
            ["Game", "Rope"],
            ["Group:", "Men Team"],
            ["Lions", "Tigers"],
            ["Asha One", "Dev Four"],
            ["Bina Two", "Esha Five"],
        ),
        TWO_TEAMS,
    ),
    "the place above a table in two cells": (
        excel(["Game", "Carrom"], ["Group", "Men Singles"], ["Name", "House"], ["Arun One", 5],
              ["Bharat Two", 7]),
        BOTH,
    ),
    "two games below each other": (
        excel(
            ["Rope"], ["Men Team"], ["Lions", "Tigers"], ["Asha One", "Dev Four"],
            ["Bina Two", "Esha Five"], [], ["Ball"], ["Men Team"], ["Bulls", "Bears"],
            ["Hari Eight", "Jaya Nine"],
        ),
        [*TWO_TEAMS, "Ball, Men Team: Bulls [Hari Eight]; Bears [Jaya Nine]"],
    ),
    "groups side by side": (
        excel(
            ["Carrom"],
            ["Men Singles", "Men Doubles"],
            ["Arun One", "Chetan Three & Dilip Four"],
            ["Bharat Two", "Esh Five & Fani Six"],
        ),
        [*BOTH, "Carrom, Men Doubles: Chetan Three & Dilip Four; Esh Five & Fani Six"],
    ),
    "copied out of a spreadsheet": (
        "Rope - Men Team\nLions\tTigers\nAsha One\tDev Four\nBina Two\tEsha Five\n",
        TWO_TEAMS,
    ),
    "saved as CSV": (
        comma(["Rope - Men Team", ""], ["Lions", "Tigers"], ["Asha One", "Dev Four"],
              ["Bina Two", "Esha Five"]),
        TWO_TEAMS,
    ),
    "teams side by side in Markdown": (
        f"{HEAD}\n| Lions | Tigers |\n|---|---|\n| Asha One | Dev Four |\n"
        "| Bina Two | Esha Five |\n",
        TWO_TEAMS,
    ),
    "names and villages are no teams": (
        f"{SINGLES}Arun One, Rampura\nBharat Two, Devpura\n",
        ["Carrom, Men Singles: Arun One ~Rampura; Bharat Two ~Devpura"],
    ),
}  # fmt: skip


ROPE = "Rope pull, Men: Lions [Arun One, Bharat Two]; Tigers [Chetan Three, Dilip Four]"
SMALL = ["Small game, Men Singles: Esh Five; Fani Eight"]
# The event has no games yet: only the shape of the list says what a line is.
NEW_WAYS: dict[str, tuple[str, list[str]]] = {
    "numbers": (
        "Rope pull\nMen\nLions\n1. Arun One\n2. Bharat Two\nTigers\n1. Chetan Three\n"
        "2. Dilip Four\n\nWomen\nRoses\n1. Asha Six\n2. Bina Seven\n\nSmall game\nMen Singles\n"
        "1. Esh Five\n2. Fani Eight\nMen Doubles\n1. Gopal Nine & Hari Ten\n",
        [
            ROPE,
            "Rope pull, Women: Roses [Asha Six, Bina Seven]",
            *SMALL,
            "Small game, Men Doubles: Gopal Nine & Hari Ten",
        ],
    ),
    "in Hindi": (
        "रस्सी\nपुरुष टीम\n\nशेर\n1. आशा एक (कप्तान)\n2. बीना दो\nकुल 2 खिलाड़ी\n\n"
        "बाघ\n1. देव चार\n\nछोटा खेल\nपुरुष एकल\n1. अरुण पाँच\n2. भरत छह\n",
        [
            "रस्सी, पुरुष टीम: शेर [आशा एक (Captain), बीना दो]; बाघ [देव चार]",
            "छोटा खेल, पुरुष एकल: अरुण पाँच; भरत छह",
            "left 7 total",
        ],
    ),
    "the game and the group in one line": (
        "Rope pull - Men\n\nTeam Lions\nArun One\nBharat Two\n\nTeam Tigers\nChetan Three\n"
        "Dilip Four\n\nSmall game - Men Singles\n\nEsh Five\nFani Eight\n",
        [ROPE.replace("Lions", "Team Lions").replace("Tigers", "Team Tigers"), *SMALL],
    ),
    "all in bold": (
        "*Rope pull*\n\n*Men*\n\n*Lions*\nArun One\nBharat Two\n\n*Tigers*\nChetan Three\n"
        "Dilip Four\n\n*Small game*\n\n*Men Singles*\nEsh Five\nFani Eight\n",
        [ROPE, *SMALL],
    ),
    "names without any mark": (
        "Small game\nMen Singles\nEsh Five\nFani Eight\n\nWomen Singles\nAsha Six\nBina Seven\n",
        [*SMALL, "Small game, Women Singles: Asha Six; Bina Seven"],
    ),
    "teams and no group": (
        "Rope pull\n\nLions\n1. Arun One\n2. Bharat Two\n\nTigers\n1. Chetan Three\n"
        "2. Dilip Four\n",
        [ROPE.replace("Men:", "Mix Team:")],
    ),
    "a group called like its players": (
        "Rope pull\nOpen team\nBoys\n1. Arun One\n2. Bharat Two\nGirls\n1. Asha Six\n"
        "2. Bina Seven\n",
        ["Rope pull, Open team: Boys [Arun One, Bharat Two]; Girls [Asha Six, Bina Seven]"],
    ),
    "women in a list are no game": (
        "# Small game\n\nAsha Six - Women\nBina Seven - Women\n",
        ["Small game, Mix Singles: Asha Six; Bina Seven"],
    ),
    "names alone": (
        "Esh Five\nFani Eight\n",
        ["left 1 no_game", "left 2 no_game"],
    ),
}  # fmt: skip


@pytest.mark.parametrize("way", NEW_WAYS)
def test_a_list_for_an_empty_event_is_read(way: str) -> None:
    text, wanted = NEW_WAYS[way]
    assert told(check(made_up_event("empty"), text)) == wanted


@pytest.mark.parametrize(
    ("text", "facts"),
    [
        ("Asha One (F)", {"gender": "F"}),
        ("Arun One - Male, 34", {"gender": "Male", "unread": "34"}),
        ("Arun One (M) (Rampura)", {"gender": "M", "village_unit": "Rampura"}),
        ("आशा एक (महिला)", {"gender": "महिला"}),
    ],
)
def test_a_letter_for_man_or_woman_is_no_village(text: str, facts: dict[str, str]) -> None:
    assert split_name(text, loose=True)[1] == facts


@pytest.mark.parametrize("way", WAYS)
def test_a_list_is_read(fest: Any, way: str) -> None:  # noqa: F811
    text, wanted = WAYS[way]
    assert told(check(fest, text)) == wanted


@pytest.mark.parametrize(
    "rows",
    [
        excel(
            [1, "Arun One", "Rampura", "98250 00001"], [2, "Bharat Two", "Devpura", "98250 00002"]
        ),
        b"1,Arun One,Rampura\n2,Bharat Two,Devpura\n",
        b"| 1 | Arun One | Rampura |\n|---|---|---|\n| 2 | Bharat Two | Devpura |\n",
    ],
)
def test_a_table_without_names_for_its_columns_is_refused(fest: Any, rows: bytes) -> None:  # noqa: F811
    """Guessing would make "Arun One Rampura" the name of a person."""
    with pytest.raises(FileError) as refused:
        check(fest, rows)
    assert refused.value.code == "no_head"


def test_the_number_of_a_team_is_not_the_number_of_its_last_player(fest: Any) -> None:  # noqa: F811
    bring(
        fest,
        f"{HEAD}Lions\n1. Asha One\n2. Bina Two\nContact: 98250 77001\n\nTigers\n1. Dev Four\n"
        "2. Esha Five\nContact: 98250 77002\n"
        f"{SINGLES}Arun One\nMobile: 98250 77003\nBharat Two\nMobile: 98250 77004\n",
    )
    phones = dict(MemberProfile.objects.exclude(phone="").values_list("full_name", "phone"))
    assert phones == {"Arun One": "+919825077003", "Bharat Two": "+919825077004"}


@pytest.mark.parametrize(
    ("text", "total"),
    [
        ("Total", True),
        ("Total: 12", True),
        ("Grand Total 4 players", True),
        ("Total players: 12", True),
        ("Total no. of entries = 12", True),
        ("कुल: 12", True),
        ("कुल खिलाड़ी 12", True),
        ("12 players", True),
        ("Totaram One", False),
        ("Arun Total One", False),
        ("कुल भूषण", False),
        ("12", False),
        ("Lions 12", False),
    ],
)
def test_a_sum_is_nobodys_name(text: str, total: bool) -> None:
    assert is_total(text) is total
    assert is_stand_in(text) is (total or text == "12")


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("Lions (11 players)", "Lions"),
        ("Lions [total: 11 players]", "Lions"),
        ("Lions - 11 खिलाड़ी", "Lions"),
        ("Lions (11)", "Lions (11)"),
        ("Relay 4 players", "Relay 4 players"),
        ("(11 players)", "(11 players)"),
    ],
)
def test_how_many_there_are_is_no_part_of_a_name(text: str, name: str) -> None:
    assert without_count(text) == name
