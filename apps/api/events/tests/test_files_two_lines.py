"""Spec 077: the words of one group in two lines, `Men` and below it `Singles`, as people write
their lists. Pairs that stand below the name of a team. And rows of a table that hold only a name:
that of a team or a village, above its people."""

from __future__ import annotations

from typing import Any

import pytest

from events.models import EventRegistration, Festival, TeamMember
from events.tests.file_trials import (
    bring,
    card,
    check,
    comma,
    excel,
    game,
    made_up_event,
    notes,
)
from events.tests.test_files_ways import told

pytestmark = pytest.mark.django_db

SINGLES = ["Carrom, Men Singles: Arun One; Bharat Two", "Carrom, Women Singles: Asha One"]
PAIRS = "Carrom, Men Doubles: Arun One & Bharat Two; Chetan Three & Dilip Four"
DOUBLES = [PAIRS, "Carrom, Women Doubles: Asha One & Bina Two"]
FOR_MEN = "Arun One & Bharat Two\n- Chetan Three & Dilip Four"
SHEET = [
    ["Name", "Partner"],
    ["Men"],
    ["Arun One", "Bharat Two"],
    ["Chetan Three", "Dilip Four"],
    ["Women"],
    ["Asha One", "Bina Two"],
]

WAYS: dict[str, tuple[Any, list[str]]] = {
    "singles below men": (
        "# Carrom\n## Men\n### Singles\n- Arun One\n- Bharat Two\n## Women\n### Singles\n"
        "- Asha One\n",
        SINGLES,
    ),
    "men below singles": (
        "# Carrom\n## Singles\n### Men\n- Arun One\n- Bharat Two\n### Women\n- Asha One\n",
        SINGLES,
    ),
    "lines without a mark": (
        "Carrom\n\nMen\nSingles\n1. Arun One\n2. Bharat Two\nWomen\nSingles\n1. Asha One\n",
        SINGLES,
    ),
    "bold lines": (
        "*Carrom*\n\n*Singles*\n*Men*\n1. Arun One\n2. Bharat Two\n\n*Women*\n1. Asha One\n",
        SINGLES,
    ),
    "rows of a table": (
        excel(
            *(["Carrom"], ["No.", "Name", "Village"], ["Men"], ["Singles"], [1, "Arun One"]),
            *([2, "Bharat Two"], ["Women"], ["Singles"], [1, "Asha One"]),
        ),
        SINGLES,
    ),
    "doubles behind the game": (
        f"# Carrom - Doubles\n## Men\n- {FOR_MEN}\n## Women\n- Asha One & Bina Two\n",
        DOUBLES,
    ),
    "doubles in brackets": (
        f"# Carrom (Doubles)\n## Men\n- {FOR_MEN}\n## Women\n- Asha One & Bina Two\n",
        DOUBLES,
    ),
    "doubles behind the game, no marks": (
        f"Carrom - Doubles\nMen\n- {FOR_MEN}\n\nWomen\n- Asha One & Bina Two\n",
        DOUBLES,
    ),
    "doubles in the name of a sheet": (excel(**{"Carrom - Doubles": SHEET}), DOUBLES),
    "doubles above a table": (excel(["Carrom - Doubles"], *SHEET), DOUBLES),
}


@pytest.fixture
def fest() -> Festival:
    fest = made_up_event()
    groups = [(f"{who} Singles", "SOLO", {}) for who in ("Men", "Women")]
    groups += [(f"{who} Doubles", "DOUBLES", {}) for who in ("Men", "Women")]
    game(fest, "Carrom", *groups)
    game(fest, "Rope", ("Men", "TEAM", {"playing": 2}))
    return fest


@pytest.mark.parametrize("way", WAYS)
def test_the_words_of_a_group_can_stand_in_two_lines(fest: Festival, way: str) -> None:
    """A new event got one group "Doubles", or "Men" as a team. A person called "Men" as well."""
    content, groups = WAYS[way]
    assert told(check(fest, content)) == groups
    assert told(check(made_up_event("empty"), content)) == groups


@pytest.mark.parametrize(
    "content",
    [
        "# Carrom / कैरम\n## Men / पुरुष\n### Singles / एकल\n- Arun One\n## Women / महिला\n"
        "### Singles / एकल\n- Asha One\n",
        "Carrom / कैरम\n\nSingles / एकल\nMen / पुरुष\n1. Arun One\nWomen / महिला\n1. Asha One\n",
        excel(
            *(["Name", "Village"], ["Carrom / कैरम"], ["Men / पुरुष"], ["Singles / एकल"]),
            *(["Arun One"], ["Women Singles / महिला एकल"], ["Asha One"]),
        ),
    ],
    ids=["headings", "plain lines", "rows of a table"],
)
def test_such_lines_can_have_both_languages(content: str | bytes) -> None:
    fest = made_up_event()
    bring(fest, content)
    names = fest.modules.values_list("name", "name_hi", "categories__name", "categories__name_hi")
    assert set(names) == {
        ("Carrom", "कैरम", "Men Singles", "पुरुष एकल"),
        ("Carrom", "कैरम", "Women Singles", "महिला एकल"),
    }
    assert {e.member.full_name for e in _entries() if e.member} == {"Arun One", "Asha One"}


def test_a_new_game_above_a_group_in_two_languages() -> None:
    text = "Kite play - Singles\nMen / पुरुष\n1. Arun One\nWomen / महिला\n1. Asha One\n"
    assert told(check(made_up_event(), text)) == [
        "Kite play, Men Singles: Arun One",
        "Kite play, Women Singles: Asha One",
    ]


def test_groups_one_after_the_other_in_a_table() -> None:
    """Below people who stand in the group itself comes the next group, and no team."""
    rows = [["Open"], ["Arun One"], ["Bharat Two"], ["Boys"], ["Chetan Three"], ["Girls"]]
    result = check(made_up_event(), excel(["Carrom"], ["Name", "Village"], *rows, ["Asha One"]))
    assert told(result) == [
        "Carrom, Open: Arun One; Bharat Two",
        "Carrom, Boys: Chetan Three",
        "Carrom, Girls: Asha One",
    ]


def test_a_list_that_only_names_the_groups_is_read_as_it_stands() -> None:
    """Nobody can see there whether "Mixed" belongs to "Doubles"."""
    result = check(made_up_event(), "Carrom\nSingles\nDoubles\nMixed\n")
    assert [c["name"] for g in result["games"] for c in g["groups"]][:2] == ["Singles", "Doubles"]


def test_the_site_can_call_the_group_by_one_of_the_words() -> None:
    fest = made_up_event()
    game(fest, "Dance", ("Boys", "SOLO", {}), ("Girls", "SOLO", {}))
    text = "# Dance (Solo)\n## Boys\n- Arun One\n## Girls\n- Asha One\n"
    assert told(check(fest, text)) == ["Dance, Boys: Arun One", "Dance, Girls: Asha One"]


def test_a_team_can_still_be_called_like_a_group(fest: Festival) -> None:
    text = "# Rope\n## Men\n### Under 14\n- Arun One\n- Bharat Two\n### Lions\n- Dev Four\n"
    assert told(check(fest, text)) == [
        "Rope, Men: Under 14 [Arun One, Bharat Two]; Lions [Dev Four]"
    ]


def test_below_a_game_with_a_group_stand_teams_or_groups() -> None:
    teams = "# Rope - Men\n## Lions\n- Arun One\n- Bharat Two\n"
    assert told(check(made_up_event("a"), teams)) == ["Rope, Men: Lions [Arun One, Bharat Two]"]
    ages = "# Race (Men)\n## Under 14\n- Arun One\n## 60+\n- Bharat Two\n"
    groups = ["Race, Men Under 14: Arun One", "Race, Men 60+: Bharat Two"]
    assert told(check(made_up_event("b"), ages)) == groups
    both = "# Rope - Men\n## Under 14\n### Lions\n- Arun One\n## Open\n### Bears\n- Bharat Two\n"
    groups = ["Rope, Men Under 14: Lions [Arun One]", "Rope, Men Open: Bears [Bharat Two]"]
    assert told(check(made_up_event("c"), both)) == groups


def test_a_new_game_after_an_empty_line_is_no_player() -> None:
    """Its groups went to the game above, and its name was one more player there."""
    text = (
        "Kite play\nMen Singles\n1. Arun One\n2. Bharat Two\n\nLemon run\n\nUnder 14\nSingles\n"
        "1. Asha One\n"
    )
    assert told(check(made_up_event(), text)) == [
        "Kite play, Men Singles: Arun One; Bharat Two",
        "Lemon run, Under 14 Singles: Asha One",
    ]


@pytest.mark.parametrize(
    "content",
    [
        comma(
            ["Game", "Group", "Team", "Name", "Partner"],
            ["Carrom", "Men Doubles", "Rampura", "Arun One", "Bharat Two"],
            ["Carrom", "Men Doubles", "Rampura", "Chetan Three", "Dilip Four"],
        ),
        comma(
            ["Game", "Group", "Team", "Player 1", "Player 2"],
            ["Carrom", "Men Doubles", "Rampura", "Arun One", "Bharat Two"],
            ["Carrom", "Men Doubles", "Rampura", "Chetan Three", "Dilip Four"],
        ),
        f"# Carrom\n## Men Doubles\n### Rampura\n- {FOR_MEN}\n",
    ],
    ids=["a partner column", "two columns for the players", "a heading"],
)
def test_two_pairs_of_one_team_stay_two_pairs(fest: Festival, content: str | bytes) -> None:
    """Of two rows, each with a partner, one wrong pair came, and two people were lost."""
    name = "list.csv" if isinstance(content, bytes) else ""
    result = bring(fest, content, name=name)
    assert told(result) == [PAIRS]
    assert "teams_not_kept" in notes(result)
    pairs = {frozenset(m.display_name for m in e.team.members.all()) for e in _entries()}
    assert pairs == {
        frozenset(("Arun One", "Bharat Two")),
        frozenset(("Chetan Three", "Dilip Four")),
    }
    assert TeamMember.objects.count() == 4


def test_two_people_below_their_two_names_are_a_pair(fest: Festival) -> None:
    text = "# Carrom\n## Men Doubles\n### Arun One & Bharat Two\n- Arun One\n- Bharat Two\n"
    result = bring(fest, text)
    assert told(result) == ["Carrom, Men Doubles: Arun One & Bharat Two"]
    assert "teams_not_kept" not in notes(result)


def _table(
    *heads: str, first: str = "name", go_on: bool = False, numbers: bool = True
) -> list[Any]:
    """Each of ``heads`` stands alone above two people. ``first``: in the column of the names, or in
    the first one, as when the cells of the row are put together."""
    rows: list[Any] = [["No.", "Name", "Mobile No."]]
    for n, head in enumerate(heads):
        rows.append(["", head] if first == "name" else [head])
        for i in (2 * n, 2 * n + 1):
            number = i + 1 if go_on else i % 2 + 1
            rows.append([number if numbers else "", PEOPLE[i], f"98000000{i:02}"])
    return rows if numbers else [row[1:] for row in rows]


PEOPLE = ["Arun One", "Bharat Two", "Chetan Three", "Dilip Four", "Eshan Five", "Farid Six"]


@pytest.mark.parametrize("go_on", [False, True], ids=["from 1 each time", "through all teams"])
@pytest.mark.parametrize("first", ["name", "whole row"])
@pytest.mark.parametrize("sheet", ["Rope", "Rope - Men"])
def test_a_team_alone_in_a_row_above_its_numbered_players(
    fest: Festival, sheet: str, first: str, go_on: bool
) -> None:
    """One sheet for each game, as people write it. Every line was left out: "no team"."""
    result = check(fest, excel(**{sheet: _table("Lions", "Bears", first=first, go_on=go_on)}))
    teams = "Lions [Arun One, Bharat Two]; Bears [Chetan Three, Dilip Four]"
    assert told(result) == [f"Rope, Men: {teams}"]


@pytest.mark.parametrize("go_on", [False, True], ids=["from 1 each time", "through all villages"])
def test_a_village_above_numbered_people_is_no_player(fest: Festival, go_on: bool) -> None:
    """It became one more player, and nobody said so. The site knows only one of the two."""
    card("Somebody Else", village_unit="Sitapur")
    rows = _table("Rampura", "Sitapur", go_on=go_on)
    result = check(fest, excel(**{"Carrom - Men Singles": rows}))
    people = "Arun One; Bharat Two; Chetan Three ~Sitapur; Dilip Four ~Sitapur"
    assert told(result) == [f"Carrom, Men Singles: {people}"]
    assert _names_in(result, "teams_not_kept") == ["Rampura"]


def test_two_people_below_a_name_are_a_pair_in_a_table_too(fest: Festival) -> None:
    result = check(fest, excel(**{"Carrom - Men Doubles": _table("Rampura", "Sitapur")}))
    assert told(result) == [PAIRS]
    assert _names_in(result, "teams_not_kept") == ["Rampura", "Sitapur"]


def test_more_people_of_one_village_wait_for_a_partner(fest: Festival) -> None:
    """Nobody can tell who plays with whom, and all of them were left out."""
    card("Somebody Else", village_unit="Rampura")
    rows = [["No.", "Name"], ["", "Rampura"], *([n, PEOPLE[n - 1]] for n in (1, 2, 3))]
    result = check(fest, excel(**{"Carrom - Men Doubles": rows}))
    assert told(result) == [
        "Carrom, Men Doubles: Arun One ~Rampura ?; Bharat Two ~Rampura ?; Chetan Three ~Rampura ?"
    ]


def test_without_numbers_the_page_asks_whether_it_is_a_person(fest: Festival) -> None:
    """Somebody without a mobile number looks the same. A village that the site knows is clear."""
    sheet = "Carrom - Men Singles"
    rows = _table("Rampura", "Sitapur", numbers=False)
    result = check(fest, excel(**{sheet: rows}))
    everybody = "Rampura; Arun One; Bharat Two; Sitapur; Chetan Three; Dilip Four"
    assert told(result) == [f"Carrom, Men Singles: {everybody}"]
    assert _names_in(result, "only_names") == ["Rampura", "Sitapur"]

    card("Somebody Else", village_unit="Rampura")
    card("Somebody More", village_unit="Sitapur")
    result = check(fest, excel(**{sheet: rows}))
    people = "Arun One ~Rampura; Bharat Two ~Rampura; Chetan Three ~Sitapur; Dilip Four ~Sitapur"
    assert told(result) == [f"Carrom, Men Singles: {people}"]
    assert not notes(result)


@pytest.mark.parametrize(
    "rows",
    [
        [[1, "Arun One", "9800000000"], [2, "Bharat Two", "9800000001"], ["", "Chetan Three"]],
        [[1, "Arun One", "9800000000"], ["", "Bharat Two"], [2, "Chetan Three", "9800000001"]],
        [["", "Arun One"], [2, "Bharat Two", "9800000000"], [3, "Chetan Three", "9800000001"]],
        [[1, "Arun One", ""], [2, "Bharat Two", ""], [3, "Chetan Three", ""]],
    ],
    ids=["at the end", "in between", "the first one", "only names"],
)
def test_somebody_without_a_number_stays_a_person(fest: Festival, rows: list[Any]) -> None:
    head = ["No.", "Name", "Mobile No."]
    result = check(fest, excel(**{"Carrom - Men Singles": [head, *rows]}))
    assert told(result) == ["Carrom, Men Singles: Arun One; Bharat Two; Chetan Three"]
    assert not notes(result)


def test_a_village_can_be_named_in_a_row(fest: Festival) -> None:
    """`Village: Rampura` was not understood, and the people came without a village."""
    rows = _table("Village: Rampura", "Village: Sitapur")
    result = check(fest, excel(**{"Carrom - Men Singles": rows}))
    people = "Arun One ~Rampura; Bharat Two ~Rampura; Chetan Three ~Sitapur; Dilip Four ~Sitapur"
    assert told(result) == [f"Carrom, Men Singles: {people}"]


def test_groups_and_villages_in_one_table(fest: Festival) -> None:
    """The numbers begin again with each group, and go on through its villages."""
    rows = [
        *(["No.", "Name", "Age"], ["Men Singles"], ["", "Rampura"], [1, "Arun One", 30]),
        *(["", "Sitapur"], [2, "Bharat Two", 31], ["Women Singles"], ["", "Rampura"]),
        *([1, "Asha One", 32], ["", "Sitapur"], [2, "Bina Two", 33], ["", "Gita Six"]),
    ]
    result = check(fest, excel(Carrom=rows))
    assert told(result) == [
        "Carrom, Men Singles: Arun One; Bharat Two",
        "Carrom, Women Singles: Asha One; Bina Two; Gita Six",
    ]


@pytest.mark.parametrize("first", ["name", "whole row"])
def test_the_words_of_a_group_above_a_team_are_a_group(first: str) -> None:
    """Below "Women" the words "Under 14" can be a team. With a team below them they are none."""
    below = _table("Lions", "Bears", first=first)
    rows = [below[0], ["Women"], *below[1:4], ["Under 14"], *below[4:]]
    result = check(made_up_event("empty"), excel(Kho=rows))
    assert told(result) == [
        "Kho, Women: Lions [Arun One, Bharat Two]",
        "Kho, Under 14: Bears [Chetan Three, Dilip Four]",
    ]


def test_a_table_with_only_the_column_of_names(fest: Festival) -> None:
    card("Somebody Else", village_unit="Rampura")
    rows = [["Name"], ["Men Singles"], ["Rampura"], ["Arun One"], ["Women Singles"], ["Asha One"]]
    assert told(check(fest, excel(Carrom=rows))) == [
        "Carrom, Men Singles: Arun One ~Rampura",
        "Carrom, Women Singles: Asha One",
    ]


def _names_in(result: dict[str, Any], code: str) -> list[str]:
    groups = (group for game_ in result["games"] for group in game_["groups"])
    return [n for g in groups for note in g["notes"] if note["code"] == code for n in note["names"]]


def _entries() -> list[EventRegistration]:
    return list(EventRegistration.objects.select_related("team").order_by("created_at"))
