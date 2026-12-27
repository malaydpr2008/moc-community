"""Spec 076: people and teams from a file, in every form in which people send them."""

from __future__ import annotations

import io
import zipfile
from typing import Any

import pytest

from accounts.models import MemberProfile, PersonNumber
from accounts.services.person_numbers import person_number
from core.files import FileError
from events.models import (
    ActivityType,
    EventRegistration,
    Festival,
    LastingTeamPlayer,
    RegistrationImport,
    Team,
)
from events.services.files.bring import NotSaved, check_file, save_file
from events.services.final_lists import ListsLocked
from events.tests.file_trials import (
    asked,
    bring,
    card,
    check,
    comma,
    enter,
    excel,
    game,
    group,
    left,
    made_up_event,
    new,
    notes,
    on_site,
    people,
    source,
    team_page,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def fest() -> Festival:
    fest = made_up_event()
    game(
        fest,
        "Rope",
        ("Men", "TEAM", {"gender_filter": "MALE", "playing": 3}),
        ("Women", "TEAM", {"gender_filter": "FEMALE", "playing": 3}),
    )
    game(fest, "Board", ("Singles", "SOLO", {}), ("Pairs", "DOUBLES", {}))
    return fest


HEAD = ["Game", "Group", "Team", "Player"]
LIONS = [["Rope", "Men", "Lions", "Asha One"], ["Rope", "Men", "Lions", "Bina Two"]]
LIONS_HERE = ["Rope · Men · Lions: Asha One, Bina Two"]


# --- Kinds of files ------------------------------------------------------------------------------


def _ods(rows: list[list[str]]) -> bytes:
    office = "urn:oasis:names:tc:opendocument:xmlns:"
    cells = "".join(
        "<table:table-row>"
        + "".join(
            f'<table:table-cell office:value-type="string"><text:p>{c}</text:p></table:table-cell>'
            for c in row
        )
        + "</table:table-row>"
        for row in rows
    )
    xml = (
        f'<office:document-content xmlns:office="{office}office:1.0"'
        f' xmlns:table="{office}table:1.0" xmlns:text="{office}text:1.0"><office:body>'
        f'<office:spreadsheet><table:table table:name="List">{cells}</table:table>'
        "</office:spreadsheet></office:body></office:document-content>"
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as pack:
        pack.writestr("content.xml", xml)
    return out.getvalue()


TABLE = [HEAD, *LIONS]
MARKDOWN = "\n".join(
    ["| " + " | ".join(TABLE[0]) + " |", "|---|:--|--:|---|"]
    + ["| " + " | ".join(row) + " |" for row in TABLE[1:]]
)
ROWS_OF_JSON = (
    b'[{"game": "Rope", "group": "Men", "team": "Lions", "player": "Asha One"},'
    b' {"game": "Rope", "group": "Men", "team": "Lions", "player": "Bina Two"}]'
)


JSON_INSIDE = (
    b'{"games": [{"name": "Rope", "groups": [{"name": "Men", "teams": ['
    b'{"name": "Lions", "players": ["Asha One", {"name": "Bina Two"}]}]}]}]}'
)


@pytest.mark.parametrize(
    "content",
    [
        excel(*TABLE),
        comma(*TABLE),
        comma(*TABLE, encoding="utf-8"),
        comma(*TABLE, mark=";"),
        comma(*TABLE, mark="\t"),
        comma(*TABLE, mark="\t", encoding="utf-16"),
        comma(*TABLE, encoding="cp1252"),
        _ods(TABLE),
        ROWS_OF_JSON,
        JSON_INSIDE,
        MARKDOWN.encode(),
        b"# Rope\n## Men\n### Lions\n- Asha One\n- Bina Two\n",
        b"Rope\nMen\nLions:\n1. Asha One\n2. Bina Two\n",
        b"Game: Rope\nGroup: Men\nTeam: Lions\nAsha One\nBina Two\n",
        b"# Rope - Men\n- Lions\n  - Asha One\n  - Bina Two\n",
        b"# Rope\n## Men\n- Lions: Asha One, Bina Two\n",
    ],
    ids=[
        "excel",
        "csv with mark",
        "csv",
        "semicolons",
        "tabs",
        "unicode text of Excel",
        "csv of an old Windows",
        "open document",
        "json",
        "json with things inside each other",
        "markdown table",
        "headings",
        "plain names",
        "words",
        "list in a list",
        "one line for a team",
    ],
)
def test_the_same_list_in_every_kind_of_file(fest: Festival, content: bytes) -> None:
    result = bring(fest, content, name="anything.dat")
    assert on_site(fest) == LIONS_HERE
    assert (left(result), people()) == ([], ["Asha One", "Bina Two"])
    assert new(check(fest, content)) == {}


@pytest.mark.parametrize(
    ("content", "code"),
    [
        (b"", "empty"),
        (b"%PDF-1.7 ...", "pdf"),
        (b"\x89PNG....", "picture"),
        (b"\xd0\xcf\x11\xe0....", "old_excel"),
        (b"a" * (2 * 1024 * 1024 + 1), "too_big"),
        (b"PK broken", "unreadable"),
        ("नाम".encode("utf-16-le") * 50 + b"\x00", "file_type"),
        (b"SQLite format 3\x00", "file_type"),
    ],
    ids=["nothing", "pdf", "picture", "xls", "big", "broken", "strange", "database"],
)
def test_a_file_that_cannot_be_read_says_why(fest: Festival, content: bytes, code: str) -> None:
    with pytest.raises(FileError) as told:
        check(fest, content)
    assert told.value.code == code


def test_a_title_above_the_table_and_a_second_sheet(fest: Festival) -> None:
    content = excel(
        Rope=[["The great meet"], [], ["Lists of 2 January"], HEAD, *LIONS],
        Second=[HEAD, [], ["Rope", "Women", "Roses", "Gita Six"]],
        Hints=[["Please write clearly"]],
    )
    result = bring(fest, content)
    assert on_site(fest) == [*LIONS_HERE, "Rope · Women · Roses: Gita Six"]
    # The numbers are the ones that Excel shows.
    lines = {p["name"]: (p["sheet"], p["line"]) for p in _players(result)}
    assert lines == {
        "Asha One": ("Rope", 5),
        "Bina Two": ("Rope", 6),
        "Gita Six": ("Second", 3),
    }
    assert result["file"]["sheets"][:2] == [
        {"name": "Rope", "count": 2},
        {"name": "Second", "count": 1},
    ]


def _players(result: dict[str, Any]) -> list[dict[str, Any]]:
    groups = [g for one in result["games"] for g in one["groups"]]
    return [p for g in groups for t in g["teams"] for p in t["players"]] + [
        p for g in groups for p in g["entries"]
    ]


def test_a_sheet_can_be_named_after_its_game(fest: Festival) -> None:
    content = excel(
        Board=[["Name", "Village"], ["Asha One", "Rampur"]],
        Rope=[["Group", "Team", "Player"], ["Men", "Lions", "Dev Four"]],
    )
    bring(fest, content, {"group": str(group(fest, "Board", "Singles").pk)})
    assert on_site(fest) == ["Board · Singles · Asha One", "Rope · Men · Lions: Dev Four"]


SHEETS: dict[str, Any] = {
    "Kite": [
        ["Group", "Team", "Player"],
        ["Men", "Lions", "Dev Four"],
        ["Men", "Lions", "Esha Five"],
    ],
    "Net - Men Singles": [["Name", "Village"], ["Asha One", "Rampur"]],
}


def test_the_sheets_of_an_empty_event_name_its_games() -> None:
    """One sheet for each game is what people make. Every line was left out: "no game"."""
    fest = made_up_event("empty")
    result = bring(fest, excel(**SHEETS))
    assert on_site(fest) == [
        "Kite · Men · Lions: Dev Four, Esha Five",
        "Net · Men Singles · Asha One",
    ]
    assert left(result) == []


def test_a_sheet_with_a_new_name_is_asked_beside_other_games(fest: Festival) -> None:
    result = check(fest, excel(**SHEETS))
    questions = [(q["about"]["name"], q["suggest"]) for q in result["questions"]]
    assert questions == [("Kite", ""), ("Net", "")]
    bring(fest, excel(**SHEETS), {"game": "new"})
    assert "Kite · Men · Lions: Dev Four, Esha Five" in on_site(fest)


@pytest.mark.parametrize("name", ["Sheet1", "Final list 2027", "सूची", "Men", "Players"])
def test_other_names_of_sheets_are_no_games(name: str) -> None:
    result = check(made_up_event("empty"), excel(**{name: SHEETS["Net - Men Singles"]}))
    assert result["games"] == []
    assert left(result) == [(2, "no_game")]


def test_a_sheet_without_columns_is_asked_first() -> None:
    """It can hold anything, for example what the tents cost."""
    result = check(made_up_event("empty"), excel(Costs=[["Tent 5000"], ["Sound 3000"]]))
    assert [q["about"]["name"] for q in result["questions"]] == ["Costs"]
    assert result["games"] == []


# --- Teams ---------------------------------------------------------------------------------------


def test_marks_and_capitals_make_no_second_team(fest: Festival) -> None:
    """Lists are pasted with a comma or a point at the end of the names."""
    enter(group(fest, "Rope", "Men"), name="Lions")
    enter(group(fest, "Rope", "Men"), name="Tigers,")
    rows = [
        ["Rope", "Men", "Lions,", "Asha One"],
        ["Rope", "Men", "LIONS", "Bina Two"],
        ["Rope", "Men", "Team Tigers.", "Dev Four"],
        ["Rope", "Men", "tigers", "Esha Five"],
        ["Rope", "Men", " • Bears ; ", "Gita Six"],
    ]
    bring(fest, excel(HEAD, *rows))
    assert on_site(fest) == [
        "Rope · Men · Bears: Gita Six",
        "Rope · Men · Lions: Asha One, Bina Two",
        # The name that is on the site already is not changed by a file.
        "Rope · Men · Tigers,: Dev Four, Esha Five",
    ]


@pytest.mark.parametrize("name", ["Board", "Rope Boys", "Board - Singles", "Men"])
def test_a_team_can_be_called_like_a_game(fest: Festival, name: str) -> None:
    text = f"# Rope\n## Men\n### {name}\n- Asha One\n### Lions\n- Bina Two\n"
    result = bring(fest, text)
    assert (asked(result), left(result)) == ([], [])
    teams = {f"Rope · Men · {name}: Asha One", "Rope · Men · Lions: Bina Two"}
    assert set(on_site(fest)) == teams
    # The first list of an event: only the library knows the games.
    for game_ in ("Rope", "Board"):
        ActivityType.objects.create(name=game_, slug=game_.lower())
    other = made_up_event("other")
    assert left(bring(other, text)) == []
    assert set(on_site(other)) == teams


def test_a_game_can_stand_far_down(fest: Festival) -> None:
    """The site does not know "Indoors". So "Board" below it is the game, and no team."""
    text = "# Indoors\n## Open\n### Board\n#### Singles\n- Asha One\n# Rope\n## Men\n### Lions\n"
    assert asked(bring(fest, text, {"game": "leave"})) == ["game"]
    assert on_site(fest) == ["Board · Singles · Asha One", "Rope · Men · Lions: "]


def test_a_team_can_come_before_its_players(fest: Festival) -> None:
    result = bring(fest, "# Rope\n## Men\n- Lions\n- Tigers\n- Bears\n")
    assert on_site(fest) == [
        "Rope · Men · Bears: ",
        "Rope · Men · Lions: ",
        "Rope · Men · Tigers: ",
    ]
    assert "only_team_names" in notes(result)
    # They have a page of their own at once, as when they are typed in on the site.
    assert Team.objects.filter(lasting_team__isnull=False).count() == 3
    bring(fest, excel(HEAD, *LIONS))
    assert LIONS_HERE[0] in on_site(fest) and len(on_site(fest)) == 3
    assert LastingTeamPlayer.objects.filter(team__name="Lions").count() == 2


@pytest.mark.parametrize(
    "rows",
    [
        [["Game", "Group", "Team", "Players"], ["Rope", "Men", "Lions", "Asha One, Bina Two"]],
        [
            ["Game", "Group", "Team", "Players"],
            ["Rope", "Men", "Lions", "1. Asha One\n2. Bina Two"],
        ],
        [
            ["Game", "Group", "Team", "Player 1", "Player 2", "Player 3"],
            ["Rope", "Men", "Lions", "Asha One", "Bina Two", None],
        ],
        [
            HEAD,
            ["Rope", "Men", "Lions", "Asha One"],
            [None, None, None, "Bina Two"],  # merged cells
        ],
        [
            ["S.No.", "Player", "Village"],
            ["Rope – Men"],
            ["Lions"],
            [1, "Asha One", None],
            [2, "Bina Two", None],
        ],
    ],
    ids=["commas", "lines in a cell", "a column each", "merged", "names between the rows"],
)
def test_ways_to_write_a_team(fest: Festival, rows: list[list[Any]]) -> None:
    result = bring(fest, excel(*rows))
    assert on_site(fest) == LIONS_HERE
    assert left(result) == []


def test_letters_hold_a_place_until_the_names_come(fest: Festival) -> None:
    men = group(fest, "Rope", "Men")
    page = team_page("Lions", "Rope")
    lions = enter(men, card("A"), card("B"), card("Real Name"), "C", name="Lions", page=page)
    result = bring(fest, excel(HEAD, *LIONS))
    assert on_site(fest) == ["Rope · Men · Lions: Asha One, Bina Two, Real Name"]
    assert "letters_go" in notes(result)
    # Nobody is called "A" any more.
    assert people() == ["Asha One", "Bina Two", "Real Name"]
    assert LastingTeamPlayer.objects.filter(team=page, left_at=None).count() == 3
    lions.refresh_from_db()
    assert lions.version > 1


def test_letters_and_numbers_in_a_file_are_nobody(fest: Festival) -> None:
    rows = [["Rope", "Men", "Lions", name] for name in ("A", "b.", "Player 3", "12", "TBD", "क")]
    result = bring(fest, excel(HEAD, *rows, ["Rope", "Men", "Lions", "Asha One"]))
    assert on_site(fest) == ["Rope · Men · Lions: Asha One"]
    assert [why for _, why in left(result)] == ["stand_in"] * 6


def test_a_team_that_withdrew_is_back_when_the_list_names_it(fest: Festival) -> None:
    lions = enter(group(fest, "Rope", "Men"), card("Asha One"), name="Lions", status="WITHDRAWN")
    result = bring(fest, excel(HEAD, *LIONS))
    lions.refresh_from_db()
    assert (lions.status, "back_again" in notes(result)) == ("REGISTERED", True)
    assert on_site(fest) == LIONS_HERE
    assert Team.objects.count() == 1


def test_nobody_leaves_a_team_without_being_asked(fest: Festival) -> None:
    enter(group(fest, "Rope", "Men"), card("Asha One"), card("Old Player"), name="Lions")
    content = excel(HEAD, *LIONS)
    first = check(fest, content)
    (question,) = first["questions"]
    assert (question["kind"], question["needed"]) == ("missing", False)
    assert question["about"]["names"] == ["Old Player"]
    bring(fest, content)
    assert on_site(fest) == ["Rope · Men · Lions: Asha One, Bina Two, Old Player"]
    bring(fest, content, {"missing": "out"})
    assert on_site(fest) == LIONS_HERE
    # The card of a real person stays.
    assert "Old Player" in people()


def test_a_name_that_is_almost_the_same_is_asked(fest: Festival) -> None:
    enter(group(fest, "Rope", "Men"), name="Royal Lions")
    content = excel(HEAD, ["Rope", "Men", "Royal Lion", "Asha One"])
    result = check(fest, content)
    assert asked(result) == ["team"]
    with pytest.raises(NotSaved) as told:
        save_file(fest, source(content), actor=None, seal=result["seal"])
    assert told.value.code == "questions_open"
    bring(fest, content)
    assert on_site(fest) == ["Rope · Men · Royal Lions: Asha One"]
    bring(fest, excel(HEAD, ["Rope", "Men", "Royal Lionss", "Bina Two"]), {"team": "new"})
    assert len(on_site(fest)) == 2


# --- Captains and roles --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "content",
    [
        "# Rope\n## Men\n### Lions\n- Asha One\n- Bina Two (C)\n",
        "# Rope\n## Men\n### Lions\nCaptain: Bina Two\n- Asha One\n- Bina Two\n",
        "# Rope\n## Men\n### Lions (Captain: Bina Two)\n- Asha One\n- Bina Two\n",
        "# Rope\n## Men\n### Lions\n- Asha One\n- Bina Two - Captain\n",
        excel([*HEAD, "Role"], [*LIONS[0], None], [*LIONS[1], "Captain"]),
        excel([*HEAD, "Captain"], [*LIONS[0], None], [*LIONS[1], "Yes"]),
        excel([*HEAD, "Captain"], [*LIONS[0], "Bina Two"], [*LIONS[1], "Bina Two"]),
        excel(HEAD, LIONS[0], ["Rope", "Men", "Lions", "Bina Two (c)"]),
    ],
)
def test_the_captain_is_who_the_file_names(fest: Festival, content: str | bytes) -> None:
    bring(fest, content)
    assert on_site(fest) == ["Rope · Men · Lions: Asha One, Bina Two*"]
    player = LastingTeamPlayer.objects.get(member__full_name="Bina Two")
    assert player.roles == ["captain"]
    assert new(check(fest, content)) == {}


def test_nobody_becomes_captain_by_standing_first(fest: Festival) -> None:
    bring(fest, excel(HEAD, *LIONS))
    assert Team.objects.get().captain_member is None


def test_a_new_captain_takes_over(fest: Festival) -> None:
    bring(fest, "# Rope\n## Men\n### Lions\n- Asha One (C)\n- Bina Two (VC)\n")
    result = bring(fest, "# Rope\n## Men\n### Lions\n- Bina Two (Captain)\n", {"missing": "keep"})
    assert new(result) == {"teams_changed": 1, "players_changed": 1}
    team = Team.objects.get()
    assert team.captain_member is not None and team.captain_member.full_name == "Bina Two"
    roles = {p.member.full_name: p.roles for p in team.members.select_related("member")}
    assert roles == {"Asha One": [], "Bina Two": ["vice_captain", "captain"]}


# --- Pairs ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "words",
    ["Asha One & Bina Two", "Asha One / Bina Two", "Asha One and Bina Two", "Asha One + Bina Two"]
    + [
        "Asha One और Bina Two",
        "Asha One - Bina Two",
        "Asha One, Bina Two",
        "1) Asha One & Bina Two",
    ],
)
def test_ways_to_write_a_pair(fest: Festival, words: str) -> None:
    bring(fest, f"# Board\n## Pairs\n- {words}\n")
    assert on_site(fest) == ["Board · Pairs · Asha One & Bina Two"]
    assert people() == ["Asha One", "Bina Two"]


def test_pairs_with_a_partner_column(fest: Festival) -> None:
    rows = [
        ["Game", "Group", "Player", "Partner", "Village"],
        ["Board", "Pairs", "Asha One", "Bina Two", "Rampur"],
        ["Board", "Pairs", "Bina Two", "Asha One", "Sitapur"],
        ["Board", "Pairs", "Chaya Three", "Dev Four", None],
        ["Board", "Pairs", "Esha Five", "Looking for a partner", None],
        ["Board", "Pairs", "Gita Six", None, None],
    ]
    bring(fest, excel(*rows))
    assert on_site(fest) == [
        "Board · Pairs · Asha One & Bina Two",
        "Board · Pairs · Chaya Three & Dev Four",
        "Board · Pairs · Esha Five ?",
        "Board · Pairs · Gita Six ?",
    ]
    villages = dict(MemberProfile.objects.values_list("full_name", "village_unit"))
    assert (villages["Asha One"], villages["Bina Two"]) == ("Rampur", "Sitapur")
    # The one who was looking has found somebody.
    again = bring(fest, "# Board\n## Pairs\n- Esha Five & Gita Six\n")
    assert "Board · Pairs · Esha Five & Gita Six" in on_site(fest)
    assert len(people()) == 6 and new(again)["entries_new"] == 1


def test_somebody_with_two_partners_is_said(fest: Festival) -> None:
    result = bring(fest, "Board\nPairs\n1. Asha One & Bina Two\n2. Asha One & Chaya Three")
    assert on_site(fest) == ["Board · Pairs · Asha One & Bina Two", "Board · Pairs · Chaya Three ?"]
    (pairs,) = result["games"][0]["groups"]
    alone = next(e for e in pairs["entries"] if e["name"] == "Chaya Three")
    assert {"code": "partner_taken", "value": "Asha One"} in alone["notes"]
    assert pairs["notes"] == [{"code": "listed_twice", "count": 1, "names": ["Asha One"]}]
    # The same pair in two lines is one pair, and a place that is still open is nobody's partner.
    text = "Board\nPairs\n1. Dev Four & Esha Five\n2. Esha Five & Dev Four\n3. Farah Six & Player 2"
    result = bring(fest, text)
    assert "partner_taken" not in notes(result)
    assert "Board · Pairs · Dev Four & Esha Five" in on_site(fest)
    assert "Board · Pairs · Farah Six ?" in on_site(fest)


def test_three_names_are_no_pair(fest: Festival) -> None:
    result = check(fest, "# Board\n## Pairs\n- Asha One & Bina Two & Chaya Three\n- Dev Four\n")
    assert left(result) == [(3, "three_names")]


def test_two_names_are_no_single_player(fest: Festival) -> None:
    result = check(fest, "# Board\n## Singles\n- Asha One & Bina Two\n- Dev Four\n")
    assert left(result) == [(3, "two_names")]


# --- Who the people are --------------------------------------------------------------------------


def test_one_person_in_two_games_is_one_person(fest: Festival) -> None:
    content = "# Board\n## Singles\n- Asha One\n## Pairs\n- Asha One & Bina Two\n"
    result = check(fest, content)
    assert asked(result) == ["person"]
    bring(fest, content)
    assert people() == ["Asha One", "Bina Two"]


HEAD = ["Game", "Group", "Team", "Player", "Role"]
IN_A_TEAM = ["Rope", "Men", "Lions"]


@pytest.mark.parametrize(
    "content",
    [
        "Rope\nMen\nLions: Asha One, Bina Two, Asha One",
        "Rope\nMen\nLions\n1. Asha One\n2. Bina Two\n3. asha one",
        excel(
            HEAD,
            [*IN_A_TEAM, "Asha One", "Captain"],
            [*IN_A_TEAM, "Bina Two", ""],
            [*IN_A_TEAM, "Asha One", ""],
        ),
    ],
)
def test_a_name_that_stands_twice_in_a_team_is_said(fest: Festival, content: str | bytes) -> None:
    """It is one person, and perhaps should have been two: nobody is lost without a word."""
    result = bring(fest, content)
    (team,) = result["games"][0]["groups"][0]["teams"]
    assert {"code": "listed_twice", "count": 1, "names": ["Asha One"]} in team["notes"]
    assert [p["name"] for p in team["players"]] == ["Asha One", "Bina Two"]


def test_a_name_that_stands_twice_in_a_group_is_said(fest: Festival) -> None:
    result = check(fest, "Board\nSingles\n1. Asha One\n2. Bina Two\n3. Asha One\n4. Bina Two")
    (singles,) = result["games"][0]["groups"]
    said = {"code": "listed_twice", "count": 2, "names": ["Asha One", "Bina Two"]}
    assert said in singles["notes"]
    # With something that tells them apart they are two people, and nothing has to be said.
    result = check(fest, "Board\nSingles\n1. Asha One (Rampur)\n2. Asha One (Sitapur)")
    assert (new(result), notes(result)) == ({"entries_new": 2}, set())


def test_who_leads_a_team_does_not_stand_there_twice(fest: Festival) -> None:
    text = "Rope\nMen\nLions\nCaptain: Asha One\n1. Asha One\n2. Bina Two"
    assert "listed_twice" not in notes(check(fest, text))
    head = ["Game", "Group", "Team", "Captain", "Mobile No."]
    first = excel(head, [*IN_A_TEAM, "Asha One", "9825000001"], [*IN_A_TEAM, "Asha One", ""])
    assert "listed_twice" not in notes(check(fest, first))


def test_somebody_in_two_lines_keeps_both_roles(fest: Festival) -> None:
    team_page("Lions", "Rope")
    rows = [[*IN_A_TEAM, "Asha One", r] for r in ("Keeper", "Captain", "C")]
    result = bring(fest, excel(HEAD, *rows, [*IN_A_TEAM, "Bina Two", ""]))
    assert "role_taken" not in notes(result)
    asha = Team.objects.get(name="Lions").members.get(member__full_name="Asha One")
    assert sorted(asha.roles) == ["captain", "keeper"]


def test_different_villages_are_different_people(fest: Festival) -> None:
    content = "# Board\n## Singles\n- Asha One (Rampur)\n- Asha One (Sitapur)\n"
    result = bring(fest, content)
    assert asked(result) == []
    assert people() == ["Asha One", "Asha One"]
    assert new(check(fest, content)) == {}


def test_the_same_name_in_the_same_team_with_another_village_is_asked(fest: Festival) -> None:
    """The file corrects a village, and the team had the player twice, without a word."""
    known = card("Asha One", village_unit="Rampur")
    enter(group(fest, "Rope", "Men"), known, card("Bina Two"), name="Lions")
    content = "# Rope\n## Men\n### Lions\n- Asha One (Sitapur)\n- Bina Two\n"
    result = check(fest, content)
    (question,) = [q for q in result["questions"] if q["kind"] == "person"]
    assert question["about"] | {"places": []} == {
        "name": "Asha One",
        "differs": "Sitapur",
        "places": [],
    }
    assert [c["value"] for c in question["choices"]] == [str(known.pk), "new"]
    assert (question["suggest"], question["needed"]) == (str(known.pk), True)
    result = bring(fest, content)
    assert (asked(result), new(result)) == (["person", "details"], {})
    assert people() == ["Asha One", "Bina Two"]
    bring(fest, content, {"details": "take"})
    known.refresh_from_db()
    assert known.village_unit == "Sitapur"


def test_somebody_new_of_the_same_name_does_not_hide_who_was_there(fest: Festival) -> None:
    lions = enter(group(fest, "Rope", "Men"), card("Asha One", village_unit="Rampur"), name="Lions")
    content = "# Rope\n## Men\n### Lions\n- Asha One (Sitapur)\n"
    result = bring(fest, content, {"person": "new", "missing": "out"})
    # Now it is known that the file means somebody else: the one of before is asked about.
    assert asked(result) == ["person", "missing"]
    (one,) = lions.team.members.all()
    assert one.member.village_unit == "Sitapur"
    assert people() == ["Asha One", "Asha One"]


def test_one_name_in_two_teams_can_be_two_people(fest: Festival) -> None:
    known = card("Asha One", village_unit="Rampur")
    enter(group(fest, "Rope", "Men"), known, name="Lions")
    content = "# Rope\n## Men\n### Lions\n- Asha One (Sitapur)\n### Tigers\n- Asha One (Nagpur)\n"
    result = check(fest, content)
    (question,) = [q for q in result["questions"] if q["kind"] == "person"]
    # Only the line of the team where somebody of this name plays already.
    assert (question["count"], question["about"]["differs"]) == (1, "Sitapur")
    bring(fest, content)
    villages = [p.village_unit for p in MemberProfile.objects.order_by("village_unit")]
    assert villages == ["Nagpur", "Rampur"]


def test_somebody_else_of_this_name_is_said(fest: Festival) -> None:
    """The name is on the site, but plays nowhere here, and the villages are not the same."""
    known = card("Asha One", village_unit="Rampur")
    content = "# Board\n## Singles\n- Asha One (Sitapur)\n"
    result = check(fest, content)
    assert asked(result) == []
    (line,) = result["games"][0]["groups"][0]["entries"]
    number = f"P-{known.person_no:04d}"
    assert line["notes"] == [{"code": "another_of_this_name", "value": f"Rampur · {number}"}]
    # In a group for single players it is asked, too, when that person plays there.
    enter(group(fest, "Board", "Singles"), known)
    assert asked(check(fest, content)) == ["person", "details"]
    # Both of them stand in the file: nothing is left to ask.
    both = check(fest, content + "- Asha One (Rampur)\n")
    assert (asked(both), new(both)) == ([], {"entries_new": 1})


def test_a_name_that_is_on_the_site_is_asked(fest: Festival) -> None:
    known = card("Asha One", village_unit="Rampur")
    content = "# Board\n## Singles\n- Asha One\n"
    result = check(fest, content)
    (question,) = result["questions"]
    assert question["kind"] == "person"
    assert [c["value"] for c in question["choices"]] == [str(known.pk), "new"]
    assert question["choices"][0]["note"].startswith("Rampur · P-")
    bring(fest, content)
    assert people() == ["Asha One"]
    bring(fest, "# Board\n## Pairs\n- Asha One & Bina Two\n", {"person": "new"})
    assert people() == ["Asha One", "Asha One", "Bina Two"]


def test_a_mobile_number_or_a_person_number_is_enough(fest: Festival) -> None:
    asha = card("Asha One", phone="+919825000001")
    bina = card("Bina Two")
    head = ["Game", "Group", "Player", "Mobile No.", "Person No."]
    result = bring(
        fest,
        excel(
            head,
            ["Board", "Singles", "Asha One", 9825000001, None],
            ["Board", "Singles", "Bina Two", None, f"P-{bina.person_no:04d}"],
        ),
    )
    assert asked(result) == []
    assert set(EventRegistration.objects.values_list("member", flat=True)) == {asha.pk, bina.pk}


@pytest.mark.parametrize(
    "words",
    [
        "Rope\nMen\nLions: Asha One ({no}), Bina Two",
        "Rope\nMen\nLions\n1. Asha One {no}\n2. Bina Two",
        "Rope\nMen\nLions\n1. {no} Asha One (C)\n2. Bina Two",
        "# Rope\n## Men\n### Lions\n- Asha One | {no}\n- Bina Two",
        "# Rope\n## Men\n### Lions\n- Asha One | Number: {no}\n- Bina Two",
    ],
)
def test_a_person_number_beside_a_name_is_no_part_of_it(fest: Festival, words: str) -> None:
    asha = card("Asha One", village_unit="Rampur")
    card("Asha One", village_unit="Sitapur")
    result = bring(fest, words.format(no=person_number(asha)))
    assert (asked(result), left(result)) == ([], [])
    team = Team.objects.get(name="Lions")
    assert team.members.filter(member=asha).exists()
    assert people() == ["Asha One", "Asha One", "Bina Two"]


def test_an_initial_before_a_mobile_number_is_no_person_number(fest: Festival) -> None:
    bring(fest, "Board\nSingles\n1. Asha P 98250 00001\n2. Bina P. 9825000002")
    assert people() == ["Asha P", "Bina P."]
    assert MemberProfile.objects.get(full_name="Asha P").phone == "+919825000001"


def test_what_the_site_knows_about_a_person_stays(fest: Festival) -> None:
    asha = card("Asha One", phone="+919825000001", village_unit="Rampur")
    head = ["Game", "Group", "Player", "Mobile No.", "Village", "Age"]
    content = excel(head, ["Board", "Singles", "Asha One", "98250 00001", "Sitapur", 34])
    first = check(fest, content)
    (question,) = first["questions"]
    assert (question["kind"], question["needed"]) == ("details", False)
    assert question["about"]["people"] == [{"name": "Asha One", "fields": ["village_unit"]}]
    bring(fest, content)
    asha.refresh_from_db()
    assert (asha.village_unit, asha.approx_age) == ("Rampur", 34)
    bring(fest, content, {"details": "take"})
    asha.refresh_from_db()
    assert asha.village_unit == "Sitapur"


def test_a_bad_detail_does_not_stop_a_person(fest: Festival) -> None:
    head = ["Game", "Group", "Player", "Mobile No.", "Email", "Gender", "Status"]
    content = excel(head, ["Board", "Singles", "Asha One", "12", "no address", "?", "maybe"])
    result = bring(fest, content)
    (player,) = _players(result)
    said = {(n["what"], n["value"]) for n in player["notes"] if n["code"] == "not_understood"}
    assert said == {("phone", "12"), ("email", "no address"), ("gender", "?"), ("status", "maybe")}
    assert people() == ["Asha One"]


def test_lost_letters_are_never_saved(fest: Festival) -> None:
    result = check(fest, "Game,Group,Player\nBoard,Singles,??? ??\nBoard,Singles,Asha One\n")
    assert left(result) == [(2, "letters_lost")]


def test_identity_numbers_are_not_read(fest: Festival) -> None:
    head = ["Game", "Group", "Player", "Aadhaar No.", "Shirt No"]
    result = bring(fest, excel(head, ["Board", "Singles", "Asha One", "1234 5678 9012", 7]))
    assert (result["file"]["private"], result["file"]["unused"]) == (["Aadhaar No."], ["Shirt No"])
    assert "1234" not in str(result)
    assert "1234" not in str(RegistrationImport.objects.values())


# --- Groups --------------------------------------------------------------------------------------


@pytest.mark.parametrize("word", ["Gents", "Mens", "MALE", "पुरुष", "men's", "Boys"])
def test_other_words_for_the_same_group(fest: Festival, word: str) -> None:
    result = bring(fest, excel(HEAD, ["Rope", word, "Lions", "Asha One"]))
    assert on_site(fest) == ["Rope · Men · Lions: Asha One"]
    assert asked(result) == []


def test_women_are_not_put_into_the_only_group_there_is(fest: Festival) -> None:
    game(fest, "Net", ("Men Singles", "SOLO", {"gender_filter": "MALE"}))
    content = "# Net\n## Women singles\n- Asha One\n"
    result = check(fest, content)
    assert asked(result) == ["group"]
    assert result["questions"][0]["suggest"] == "new"
    bring(fest, content)
    made = group(fest, "Net", "Women singles")
    assert (made.gender_filter, made.entry_type) == ("FEMALE", "SOLO")
    assert on_site(fest) == ["Net · Women singles · Asha One"]


def test_a_group_nobody_understands_is_asked(fest: Festival) -> None:
    content = "# Board\n## Golden stars\n- Asha One\n"
    result = check(fest, content)
    assert asked(result) == ["group"]
    assert _players(result) == []
    assert result["counts"]["waiting"] == 1
    bring(fest, content, {"group": str(group(fest, "Board", "Singles").pk)})
    assert on_site(fest) == ["Board · Singles · Asha One"]
    bring(fest, "# Board\n## Golden stars\n- Bina Two\n", {"group": "leave"})
    assert people() == ["Asha One"]


# --- What a check promises -----------------------------------------------------------------------


def test_a_check_saves_nothing(fest: Festival) -> None:
    numbers = PersonNumber.objects.count()
    result = check(fest, "# New game\nKind: Main game\n## Men\n### Lions\n- Asha One\n")
    assert new(result) == {"games_new": 1, "groups_new": 1, "teams_new": 1, "players_new": 1}
    assert fest.modules.count() == 2
    assert (Team.objects.count(), people(), RegistrationImport.objects.count()) == (0, [], 0)
    assert PersonNumber.objects.count() == numbers


def test_what_is_saved_is_what_was_shown(fest: Festival) -> None:
    content = excel(HEAD, *LIONS)
    shown = check(fest, content)
    enter(group(fest, "Rope", "Men"), name="Lions")  # somebody else, a moment later
    with pytest.raises(NotSaved) as told:
        save_file(fest, source(content), actor=None, seal=shown["seal"])
    assert told.value.code == "changed_meanwhile"
    assert people() == []
    assert save_file(fest, source(content), actor=None, seal=told.value.check["seal"])["saved"]


def test_the_same_simple_list_twice_changes_nothing(fest: Festival) -> None:
    content = excel(
        [*HEAD, "Partner"],
        ["Rope", "Men", "Lions", "Asha One", None],
        ["Rope", "Men", None, "Bina Two", None],
        ["Board", "Singles", None, "Chaya Three", None],
        ["Board", "Pairs", None, "Dev Four", "Esha Five"],
    )
    bring(fest, content)
    before = on_site(fest), people()
    result = bring(fest, content)
    assert (asked(result), new(result), result["import_id"]) == ([], {}, None)
    assert (on_site(fest), people()) == before


def test_locked_lists_stay_as_they_are(fest: Festival) -> None:
    fest.lists_locked = True
    fest.save()
    with pytest.raises(ListsLocked):
        check_file(fest, source(excel(HEAD, *LIONS)), actor=None)


def test_a_running_game_takes_no_new_entries(fest: Festival) -> None:
    men = group(fest, "Rope", "Men")
    enter(men, card("Asha One"), name="Lions")
    men.module.live_status = "LIVE"
    men.module.save()
    result = check(
        fest, "# Rope\n## Men\n### Bears\n- Dev Four\n# Board\n## Singles\n- Esha Five\n"
    )
    assert [why for _, why in left(result)] == ["game_running"] * 2
    assert new(result) == {"entries_new": 1}
