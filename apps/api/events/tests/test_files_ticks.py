"""Spec 076: tables with one column for each game or group, and a tick for every person in it."""

from __future__ import annotations

import pytest

from events.models import Festival
from events.tests.file_trials import (
    asked,
    bring,
    check,
    comma,
    excel,
    game,
    left,
    made_up_event,
    new,
    on_site,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def fest() -> Festival:
    fest = made_up_event()
    game(fest, "Board", "Open")
    game(fest, "Table", ("Singles", "SOLO", {}), ("Doubles", "DOUBLES", {}))
    game(fest, "Rope", ("Men", "TEAM", {"playing": 3}))
    return fest


def test_a_column_for_each_game(fest: Festival) -> None:
    rows = [
        ["Name", "Village", "Board", "Table - Singles", "Mobile"],
        ["Arun One", "Rampur", "✓", None, "98250 00001"],
        ["Bina Two", "Sitapur", None, "Yes", None],
        ["Chaya Three", None, "✓", "✓", None],
        ["Dev Four", None, "No", "-", None],
        ["Total", None, 2, 2, None],
    ]
    result = bring(fest, excel(*rows), {"person": "one"})
    assert on_site(fest) == [
        "Board · Open · Arun One",
        "Board · Open · Chaya Three",
        "Table · Singles · Bina Two",
        "Table · Singles · Chaya Three",
    ]
    assert result["file"]["unused"] == []
    # Nobody is lost without a word: Dev has no tick.
    assert left(result) == [(5, "no_tick"), (6, "total")]
    # The same as text.
    assert new(check(fest, comma(*rows), name="list.csv")) == {}


def test_a_cell_can_name_the_group(fest: Festival) -> None:
    bring(
        fest,
        excel(
            ["Name", "Board", "Table", "Partner"],
            ["Arun One", "✓", "Singles", None],
            ["Bina Two", None, "Doubles", "Chaya Three"],
        ),
        {"person": "one"},
    )
    assert on_site(fest) == [
        "Board · Open · Arun One",
        "Table · Doubles · Bina Two & Chaya Three",
        "Table · Singles · Arun One",
    ]


def test_singles_and_doubles_beside_the_game(fest: Festival) -> None:
    """The way of the lists before: one row for a person, and a tick for each way to play."""
    result = bring(
        fest,
        excel(
            ["Game", "Singles", "Doubles", "Player", "Partner"],
            ["Table", "✓", "✓", "Arun One", "Bina Two"],
            [None, "✓", None, "Chaya Three", None],
            ["Board", None, None, "Chaya Three", None],
        ),
        {"person": "one"},
    )
    assert on_site(fest) == [
        "Board · Open · Chaya Three",
        "Table · Doubles · Arun One & Bina Two",
        "Table · Singles · Arun One",
        "Table · Singles · Chaya Three",
    ]
    assert left(result) == []


def test_groups_below_the_name_of_the_game(fest: Festival) -> None:
    bring(
        fest,
        excel(
            ["Table"],
            ["S.No.", "Name", "Singles", "Doubles"],
            [1, "Arun One", 1, 0],
            [2, "Bina Two", 1, 1],
        ),
        {"person": "one"},
    )
    assert on_site(fest) == [
        "Table · Doubles · Bina Two ?",
        "Table · Singles · Arun One",
        "Table · Singles · Bina Two",
    ]


def test_team_as_a_column_of_ticks_is_no_name(fest: Festival) -> None:
    game(fest, "Relay", ("Solo", "SOLO", {}), ("Teams", "TEAM", {"playing": 2}))
    result = check(
        fest,
        excel(["Game", "Name", "Solo", "Team"], ["Relay", "Arun One", "✓", "✓"]),
    )
    teams = [t["name"] for g in result["games"] for k in g["groups"] for t in k["teams"]]
    assert teams == []
    assert left(result) == [(2, "no_team")]
    # A column with names stays one, also when they are short.
    result = check(
        fest, excel(["Game", "Name", "Team"], ["Rope", "Arun One", "Y"], ["Rope", "Bina Two", "X"])
    )
    teams = [t["name"] for g in result["games"] for k in g["groups"] for t in k["teams"]]
    assert teams == ["Y", "X"]


@pytest.mark.parametrize("answer", ["new", "leave"])
def test_a_word_nobody_knows_above_ticks_is_asked(fest: Festival, answer: str) -> None:
    rows = excel(["Name", "Board", "Kites"], ["Arun One", "✓", "✓"], ["Bina Two", None, "✓"])
    result = check(fest, rows)
    question = next(q for q in result["questions"] if q["kind"] == "game")
    assert question["about"]["name"] == "Kites"
    assert question["suggest"] == ""
    assert question["count"] == 2
    bring(fest, rows, {"game": answer, "person": "one"})
    here = [line.split(" · ")[::2] for line in on_site(fest)]
    kites = [["Kites", "Arun One"], ["Kites", "Bina Two"]] if answer == "new" else []
    assert here == [["Board", "Arun One"], *kites]


def test_it_is_asked_in_an_empty_event_too() -> None:
    empty = made_up_event("empty")
    rows = excel(["Name", "Kites", "Present"], ["Arun One", "✓", "✓"], ["Bina Two", None, "✓"])
    result = check(empty, rows)
    assert [q["about"]["name"] for q in result["questions"] if q["kind"] == "game"] == [
        "Kites",
        "Present",
    ]


def test_ticks_beside_a_game_say_nothing_about_the_place(fest: Festival) -> None:
    result = check(
        fest,
        excel(["Game", "Name", "Present"], ["Board", "Arun One", "✓"], ["Board", "Bina Two", "✓"]),
    )
    assert result["file"]["unused"] == ["Present"]
    assert asked(result) == []
    assert new(result) == {"entries_new": 2}


def test_a_cross(fest: Festival) -> None:
    head = ["Name", "Board", "Table - Singles"]
    alone = check(fest, excel(head, ["Arun One", "x", None], ["Bina Two", None, "X"]))
    assert new(alone) == {"entries_new": 2}
    beside = check(fest, excel(head, ["Arun One", "✓", "x"], ["Bina Two", "x", "✓"]))
    assert new(beside) == {"entries_new": 2}


def test_a_markdown_table_is_read_like_a_sheet(fest: Festival) -> None:
    result = bring(
        fest,
        """The list of today

| Name | Village | Board | Table - Singles | |
|---|---|---|---|---|
| Arun One | Rampur | ✓ | | later |
| Bina Two | Sitapur | | ✓ | |
| Total | | 1 | 1 | |

# Rope
## Men
### Lions
- Dev Four
""",
        {"person": "one"},
    )
    assert on_site(fest) == [
        "Board · Open · Arun One",
        "Rope · Men · Lions: Dev Four",
        "Table · Singles · Bina Two",
    ]
    assert result["file"]["nameless"] == ["E"]
    assert left(result) == [(1, "not_understood"), (7, "total")]


def test_headings_in_two_rows(fest: Festival) -> None:
    result = bring(
        fest,
        excel(
            ["S.No.", "Name", "Village", "Table", None, "Board"],
            [None, None, None, "Singles", "Doubles", None],
            [1, "Arun One", "Rampur", "✓", "✓", None],
            [2, "Bina Two", "Sitapur", None, "✓", "✓"],
        ),
        {"person": "one"},
    )
    assert on_site(fest) == [
        "Board · Open · Bina Two",
        "Table · Doubles · Arun One ?",
        "Table · Doubles · Bina Two ?",
        "Table · Singles · Arun One",
    ]
    assert result["file"]["nameless"] == []


def test_a_column_without_a_name_is_said(fest: Festival) -> None:
    """Before, the villages went away without a word."""
    rows = [
        [None, "Game", "Name", None, "Mobile"],
        [1, "Board", "Arun One", "Rampur", "98250 00001"],
        [2, "Board", "Bina Two", "Sitapur", None],
    ]
    for file, name in ((excel(*rows), "a.xlsx"), (comma(*rows), "a.csv")):
        # The numbers of the lines in A are nothing that was lost.
        assert check(fest, file, name=name)["file"]["nameless"] == ["D"]


@pytest.mark.parametrize("mark", [",", ";", "\t"])
def test_only_names_and_games_in_a_text(fest: Festival, mark: str) -> None:
    rows = [["Name", "Board", "Table - Singles"], ["Arun One", "Yes", ""], ["Bina Two", "", "Yes"]]
    result = check(fest, comma(*rows, mark=mark), name="list.csv")
    assert new(result) == {"entries_new": 2}
    # A line with two games is no head of a table.
    assert check(fest, "# Board\n- Arun One, Rampur\n- Bina Two, Sitapur")["counts"]["left"] == 0


def test_the_own_names_of_groups_below_a_game() -> None:
    own = made_up_event("own")
    game(own, "Board", "Group A", "Group B")
    rows = excel(["Name", "Board"], ["Arun One", "Group A"], ["Bina Two", "Group B"])
    bring(own, rows)
    assert on_site(own) == ["Board · Group A · Arun One", "Board · Group B · Bina Two"]


def test_numbers_are_no_ticks(fest: Festival) -> None:
    result = check(fest, excel(["Name", "Board"], ["Arun One", 1], ["Bina Two", 2]), name="a.xlsx")
    assert result["file"]["unused"] == ["Board"]
