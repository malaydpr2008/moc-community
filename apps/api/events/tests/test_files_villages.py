"""Spec 077: the village of the people in a list. Above them it is that of everybody below who has
no other one; below or beside somebody it is theirs. And the words that people write above their
columns. Nothing of it may turn into a player, and nothing is dropped without a word."""

from __future__ import annotations

import json
from typing import Any

import pytest

from accounts.models import MemberProfile
from core.filewords import column_field, header_field
from events.models import EventRegistration, Festival
from events.tests.file_trials import (
    asked,
    bring,
    card,
    check,
    excel,
    game,
    left,
    made_up_event,
    notes,
)
from events.tests.test_files_ways import told

pytestmark = pytest.mark.django_db

OPEN = "# Board\n## Open\n"
PEOPLE = ["Arun One", "Bharat Two", "Chetan Three", "Dilip Four"]
BOTH = "Board, Open: Arun One ~Rampura; Bharat Two ~Sitapur"


@pytest.fixture
def fest() -> Festival:
    fest = made_up_event()
    game(fest, "Board", "Open")
    game(fest, "Net", ("Pairs", "DOUBLES", {}))
    game(fest, "Rope", ("Men", "TEAM", {"playing": 2}))
    for no, village in enumerate(("Rampura", "Sitapur", "Bada Gaon")):
        card(f"Known Person {no}", village_unit=village)
    return fest


# --- above people --------------------------------------------------------------------------------


@pytest.mark.parametrize("go_on", [False, True], ids=["from 1 each time", "through the list"])
@pytest.mark.parametrize(
    "form",
    [
        *("{}", "{}:", "*{}*", "[{}]", "{} (2)", "{} - 2", "{} village", "ग्राम {}", "From {}"),
        *("Village: {}", "*Village: {}*", "Village - {}", "गाँव: {}", "### {}", "### Village: {}"),
    ],
)
def test_the_village_above_people(fest: Festival, form: str, go_on: bool) -> None:
    text = OPEN
    for at, village in ((0, "Rampura"), (2, "Sitapur")):
        text += form.format(village) + "\n"
        for no, name in enumerate(PEOPLE[at : at + 2], at + 1 if go_on else 1):
            text += f"{no}. {name}\n"
    assert told(check(fest, text)) == [
        "Board, Open: Arun One ~Rampura; Bharat Two ~Rampura; "
        "Chetan Three ~Sitapur; Dilip Four ~Sitapur"
    ]


def test_people_further_in_below_a_village(fest: Festival) -> None:
    text = OPEN + "- Rampura\n  - Arun One\n- Village: Sitapur\n  - Bharat Two\n"
    assert told(check(fest, text)) == [BOTH]


def test_somebodys_own_village_counts_more(fest: Festival) -> None:
    text = "Rampura\n- Arun One (Sitapur)\n- Bharat Two\n- Chetan Three | Village: Newplace\n"
    table = excel(
        *(
            ["Board - Open"],
            ["No.", "Name", "Village"],
            ["", "Rampura"],
            [1, "Arun One", "Sitapur"],
        ),
        *([2, "Bharat Two"], [3, "Chetan Three", "Newplace"]),
    )
    for content in (OPEN + text, table):
        assert told(check(fest, content)) == [
            "Board, Open: Arun One ~Sitapur; Bharat Two ~Rampura; Chetan Three ~Newplace"
        ]


def test_gaon_can_be_a_part_of_the_name(fest: Festival) -> None:
    """People from "Bada Gaon" were from "Bada"."""
    result = check(fest, OPEN + "### Bada Gaon\n- Arun One\n### Newplace village\n- Bharat Two\n")
    assert told(result) == ["Board, Open: Arun One ~Bada Gaon; Bharat Two ~Newplace"]


def test_the_village_of_a_whole_game(fest: Festival) -> None:
    text = (
        "# Net\nVillage: Rampura\n## Pairs\n- Arun One & Bharat Two\n# Board\n## Open\n- Asha One\n"
    )
    result = told(check(fest, text))
    assert result == ["Net, Pairs: Arun One ~Rampura & Bharat Two", "Board, Open: Asha One"]


@pytest.mark.parametrize(
    ("text", "line"),
    [
        (OPEN + "- Arun One\n- Bharat Two\nVillage: Rampura\n", (5, "not_understood")),
        (OPEN + "Rampura\nVillage: Sitapur\n- Arun One\n", (3, "not_understood")),
        ("Village: Rampura\n\n" + OPEN + "- Arun One\n", (1, "not_understood")),
    ],
    ids=["below everybody", "another one right below it", "above the games"],
)
def test_a_village_of_nobody_is_named(fest: Festival, text: str, line: tuple[int, str]) -> None:
    assert left(check(fest, text)) == [line]


@pytest.mark.parametrize("sheet", ["Board", "Board - Open"])
def test_a_row_with_another_place_ends_the_village_above(fest: Festival, sheet: str) -> None:
    """The people below it were from Rampura. The page names the row."""
    rows = [["Rampura"], [1, "Arun One", 30], ["New Village Lane"], [1, "Bharat Two", 31]]
    result = check(fest, excel([sheet], ["No.", "Name", "Age"], *rows))
    assert told(result)[0] == "Board, Open: Arun One ~Rampura; Bharat Two"
    assert left(result) == ([(5, "not_understood")] if sheet == "Board" else [])
    assert notes(result) == (set() if sheet == "Board" else {"teams_not_kept"})
    assert "New Village Lane" in json.dumps(result)


# --- numbers that go on --------------------------------------------------------------------------


def test_the_next_village_is_no_player(fest: Festival) -> None:
    """Between 2 and 3 nobody is missing. A village that the site does not know was a player."""
    result = check(fest, OPEN + "Rampura\n1. Arun One\n2. Bharat Two\nNewplace\n3. Chetan Three\n")
    assert told(result) == [
        "Board, Open: Arun One ~Rampura; Bharat Two ~Rampura",
        "ask group Chetan Three",
    ]
    assert [q["about"]["name"] for q in result["questions"]] == ["Newplace"]


def test_the_next_team_is_no_player(fest: Festival) -> None:
    text = "# Rope\n## Men\nLions\n1. Arun One\n2. Bharat Two\nTigers\n3. Chetan Three\n"
    assert told(check(fest, text)) == [
        "Rope, Men: Lions [Arun One, Bharat Two]; Tigers [Chetan Three]"
    ]


@pytest.mark.parametrize(
    "lines",
    [
        "1. Arun One\n2. Bharat Two\nChetan Three\n3. Dilip Four\n",  # forgotten, and put there
        "Rampura\n1. Arun One\nBharat Two\n2. Chetan Three\nDilip Four\n",  # below each number
    ],
)
def test_a_name_without_a_number_stays_a_person(fest: Festival, lines: str) -> None:
    result = check(fest, OPEN + lines)
    assert asked(result) == []
    assert [e["name"] for e in result["games"][0]["groups"][0]["entries"]] == PEOPLE


# --- below or beside somebody --------------------------------------------------------------------

OF_EACH = {
    "a label below": "1. {}\nVillage: {}\nMobile: {}\n",
    "a label below, further in": "1. {}\n   Village: {}\n   Mobile: {}\n",
    "only the village below": "{}\n{}\n{}\n\n",
    "answers of a form": "Name: {}\nVillage: {}\nMobile: {}\n\n",
    "one line with labels": "- {}, Village: {}, Mobile: {}\n",
    "one line with the name as well": "1. Name: {}, Village: {}, Mobile No.: {}\n",
    "one line with dashes": "- {} - {} - {}\n",
}


@pytest.mark.parametrize("form", OF_EACH)
def test_the_village_and_the_number_of_each(fest: Festival, form: str) -> None:
    """The line was left out, or the village and the mobile number did not come in."""
    lines = [("Arun One", "Rampura", "9800000001"), ("Bharat Two", "Sitapur", "9800000002")]
    text = OPEN + "".join(OF_EACH[form].format(*line) for line in lines)
    result = check(fest, text)
    assert told(result) == [BOTH]
    assert "98000" not in json.dumps(result)  # the page shows nobody's number
    bring(fest, text)
    for name, village, phone in lines:
        person = MemberProfile.objects.get(full_name=name)
        assert (person.village_unit, person.phone[-10:]) == (village, phone)


def test_a_label_before_the_first_name_is_about_nobody_above(fest: Festival) -> None:
    text = OPEN + "\nVillage: Rampura\nName: Arun One\n\nVillage: Sitapur\nName: Bharat Two\n"
    assert told(check(fest, text)) == [BOTH]


# --- pairs and teams -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "lines",
    [
        "Rampura\n1. Arun One & Bharat Two\nSitapur\n2. Chetan Three - Dilip Four\n",
        "Rampura\n1. Arun One\n2. Bharat Two\nSitapur\n1. Chetan Three\n2. Dilip Four\n",
        "1. Arun One & Bharat Two, Village: Rampura\n2. Chetan Three & Dilip Four | गाँव: Sitapur\n",
    ],
    ids=["above", "above single names", "beside"],
)
def test_the_village_of_a_pair_is_of_both(fest: Festival, lines: str) -> None:
    """It was dropped without a word."""
    text = "# Net\n## Pairs\n" + lines
    assert told(check(fest, text)) == [
        "Net, Pairs: Arun One ~Rampura & Bharat Two; Chetan Three ~Sitapur & Dilip Four"
    ]
    bring(fest, text)
    assert _villages() == dict(zip(PEOPLE, ["Rampura"] * 2 + ["Sitapur"] * 2, strict=True))


def test_two_villages_beside_a_pair_are_one_each(fest: Festival) -> None:
    rows = [["Names", "Village"], ["Arun One & Bharat Two", "Rampura / Sitapur"]]
    bring(fest, excel(["Net - Pairs"], *rows))
    assert _villages() == {"Arun One": "Rampura", "Bharat Two": "Sitapur"}


def test_a_village_after_a_pair_with_a_name(fest: Festival) -> None:
    """The four were one pair with too many names, and left out."""
    rows = [["", "Lions"], [1, "Arun One"], [2, "Bharat Two"], ["", "Sitapur"]]
    rows += [[1, "Chetan Three"], [2, "Dilip Four"]]
    assert told(check(fest, excel(["Net - Pairs"], ["No.", "Name"], *rows))) == [
        "Net, Pairs: Arun One & Bharat Two; Chetan Three ~Sitapur & Dilip Four"
    ]


def test_a_village_in_a_list_of_teams(fest: Festival) -> None:
    lions = "### Lions\nVillage: Rampura\n- Arun One\n- Bharat Two\n"
    result = check(fest, f"# Rope\n## Men\n{lions}### Tigers\n- Chetan Three (Sitapur)\n")
    assert told(result) == [
        "Rope, Men: Lions [Arun One ~Rampura, Bharat Two ~Rampura]; Tigers [Chetan Three ~Sitapur]"
    ]
    # Without the name of a team it is the team of the village.
    result = check(fest, "# Rope\n## Men\nVillage: Rampura\n- Arun One\n- Bharat Two\n")
    assert told(result) == ["Rope, Men: Rampura [Arun One ~Rampura, Bharat Two ~Rampura]"]


def test_a_captain_before_the_players_of_one_line(fest: Festival) -> None:
    """The players were a part of the team's name."""
    result = check(fest, "# Rope\n## Men\nLions (Captain: Arun One): Arun One, Bharat Two\n")
    assert told(result) == ["Rope, Men: Lions [Arun One (Captain), Bharat Two]"]


# --- the words above columns ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "words"),
    [
        (
            "full_name",
            "Names|Player's Name|Name of the players|Contestant|Team members|जोड़ी का नाम",
        ),
        ("full_name", "Name & village|Khiladi|खिलाड़ियों के नाम|Students|Pair names|नाम (Name)"),
        ("team", "Teams|Name of the team|Team names"),
        ("player_n", "Player 2|1st player|Player A|Name 2|Name of player 1|खिलाड़ी 2"),
        ("village_unit", "Gaon|Native place|Player's village|Town|मूल गाँव"),
        ("phone", "Mob|Mob. No.|Ph No|Player's mobile no.|मो. नं.|संपर्क"),
        ("serial_no", "Sr.No.|Sl. No.|Serial Number|क्रम नं.|नं."),
        ("age", "Age (Years)|Age in years"),
        ("father_or_spouse_name", "S/o|Student's father name"),
        (None, "No. of players|Player No.|School name|Coordinator|Name of the coach|Score|Seed"),
    ],
)
def test_words_that_people_write_above_a_column(field: str | None, words: str) -> None:
    assert {word: column_field(word) for word in words.split("|")} == dict.fromkeys(
        words.split("|"), field
    )


def test_in_a_line_of_a_text_such_words_can_be_a_group() -> None:
    assert header_field("Students") is None
    text = "# Kite\n## Students\n- Arun One\n## Teams: Open\n- Bharat Two\n"
    result = check(made_up_event(), text)
    assert result["counts"]["groups_new"] == 2


def test_a_list_with_such_columns_comes_in(fest: Festival) -> None:
    """With "Names" above the column nobody came in, and the page only said it is not read."""
    head = ["Sr.No.", "Names", "Gaon", "Mob. No.", "Age (Years)"]
    rows = [[1, "Arun One", "Rampura", "9800000001", 34], [2, "Bharat Two", "Sitapur", "", ""]]
    result = check(fest, excel(["Board - Open"], head, *rows))
    assert told(result) == [BOTH]
    assert result["file"]["unused"] == []


def _villages() -> dict[str, Any]:
    people = MemberProfile.objects.filter(full_name__in=PEOPLE)
    assert EventRegistration.objects.exists()
    return dict(people.values_list("full_name", "village_unit"))
