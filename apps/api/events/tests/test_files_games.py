"""Spec 076: games and their groups from a file, by the rules of their own page."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from accounts.models import community_day_end
from events.models import (
    ActivityModule,
    ActivityType,
    EventCategory,
    Festival,
    LastingTeam,
    Match,
)
from events.services.draws import quick_draw
from events.tests.file_trials import (
    asked,
    bring,
    card,
    check,
    enter,
    excel,
    game,
    group,
    left,
    made_up_event,
    new,
    notes,
    on_site,
)

pytestmark = pytest.mark.django_db

PLAN = """
# Rope / रस्सी
Kind: Main game
How results are kept: Win / draw / lose
Last date: 30-12-2029
Players in a match: 8
Rules: No shoes.<br>No sticks.

## Men
Who takes part: Teams
For: Men and boys
Played as: Knockout
Places: 16

## Women / महिला
Who takes part: Teams
For: Women and girls
Players in a match: 6
Fewest players: 6
Most players: 9
Open for entries: No

# Board
How results are kept: Sets and points
Best of: 3
Points to win: 11

## Girls under 18 singles
## Mixed doubles
Played as: Groups, then knockout

# Song
Kind: Cultural event
"""


@pytest.fixture
def fest() -> Festival:
    return made_up_event()


def _games(fest: Festival) -> dict[str, ActivityModule]:
    return {g.name: g for g in fest.modules.all()}


def test_a_whole_plan_makes_the_games(fest: Festival) -> None:
    result = bring(fest, PLAN)
    assert (asked(result), left(result), notes(result)) == ([], [], set())
    assert new(result) == {"games_new": 3, "groups_new": 4}
    games = _games(fest)
    rope, board, song = games["Rope"], games["Board"], games["Song"]
    assert (rope.name_hi, rope.kind, rope.template_type) == ("रस्सी", "GAME", "WIN_DRAW_LOSS")
    assert rope.entries_close_at == community_day_end(date(2029, 12, 30))
    assert rope.rules_summary == "No shoes.\nNo sticks."
    assert (board.template_type, board.template_config["best_of"]) == ("SETS_POINTS", 3)
    assert board.template_config["points_to_win"] == 11
    assert (song.kind, song.template_type) == ("CULTURAL", "JUDGE_RUBRIC")
    assert [g.display_order for g in fest.modules.order_by("display_order")] == [10, 20, 30]

    men, women = group(fest, "Rope", "Men"), group(fest, "Rope", "Women")
    assert (men.entry_type, men.gender_filter, men.format) == ("TEAM", "MALE", "KNOCKOUT")
    # What is said below the game holds for its groups, unless a group says it itself.
    assert (men.max_participants, men.playing, women.playing) == (16, 8, 6)
    assert (women.squad_min, women.squad_max, women.name_hi) == (6, 9, "महिला")
    assert (men.registration_open, women.registration_open) == (True, False)
    girls, mixed = (
        group(fest, "Board", "Girls under 18 singles"),
        group(fest, "Board", "Mixed doubles"),
    )
    assert (girls.gender_filter, girls.age_max, girls.entry_type) == ("FEMALE", 17, "SOLO")
    # Known words are the building blocks of the site, so its own pages find the group too.
    assert girls.source_modules.count() == 3 and girls.module_signature
    assert (mixed.entry_type, mixed.format) == ("DOUBLES", "GROUPS_KNOCKOUT")
    assert new(check(fest, PLAN)) == {}


HEAD = ["Game", "Group", "Who takes part", "For", "Age from", "Age up to", "Places"]


def test_a_table_of_groups(fest: Festival) -> None:
    result = bring(
        fest,
        excel(
            HEAD,
            ["Board", "Young", "Pairs", "Men", 18, 40, 12],
            [None, "Old", "One person", "Anyone", "60", None, None],
            [None, None, "One person", "Women", None, 17, None],
            ["Empty game", None, None, None, None, None, None],
        ),
    )
    assert left(result) == []
    rows = EventCategory.objects.filter(module__name="Board").values_list(
        "name", "entry_type", "gender_filter", "age_min", "age_max", "max_participants"
    )
    assert set(rows) == {
        ("Young", "DOUBLES", "MALE", 18, 40, 12),
        ("Old", "SOLO", "", 60, None, None),
        # Without a name it gets the one the site gives such a group.
        ("Girls Under 18 Singles", "SOLO", "FEMALE", None, 17, None),
    }
    assert _games(fest)["Empty game"].categories.count() == 0


def test_a_game_of_the_library_brings_its_settings(fest: Festival) -> None:
    known = ActivityType.objects.filter(active=True, template_type="CRICKET_INNINGS").get()
    bring(fest, excel(["Game", "Overs"], [known.name.upper(), 6]))
    made = fest.modules.get()
    assert (made.name, made.name_hi, made.activity_type) == (known.name, known.name_hi, known)
    assert made.template_type == "CRICKET_INNINGS"
    assert made.template_config["overs_per_side"] == 6
    # Under its Hindi name it is the same game.
    assert new(check(fest, excel(["खेल", "ओवर"], [known.name_hi, 6]))) == {}


def test_only_what_the_file_says_is_changed(fest: Festival) -> None:
    game(
        fest,
        "Board",
        ("Singles", "SOLO", {"max_participants": 32}),
        template_type="SETS_POINTS",
        template_config={"best_of": 3, "points_to_win": 11},
        rules_summary="Old rules",
    )
    file = excel(["Game", "Group", "Best of", "Places", "Rules"], ["board", "singles", 5, 16, None])
    result = check(fest, file)
    (shown,) = result["games"]
    assert shown["changes"] == [{"what": "best_of", "was": "3", "will": "5"}]
    assert shown["groups"][0]["changes"] == [{"what": "places", "was": "32", "will": "16"}]
    bring(fest, file)
    board = fest.modules.get()
    config = board.template_config
    assert (config["best_of"], config["points_to_win"], board.rules_summary) == (5, 11, "Old rules")
    assert (board.name, group(fest, "Board", "Singles").max_participants) == ("Board", 16)


def test_a_bye_does_not_fix_the_way_of_counting(fest: Festival) -> None:
    config = {"best_of": 3, "points_to_win": 11}
    game(fest, "Board", "Singles", template_type="SETS_POINTS", template_config=config)
    singles = group(fest, "Board", "Singles")
    for name in ("Asha One", "Bina Two", "Chaya Three"):
        enter(singles, card(name))
    quick_draw(singles, card("Boss"))
    assert Match.objects.filter(score_payload__has_key="bye", status="COMPLETED").exists()
    result = bring(fest, "# Board\nBest of: 5\n")
    assert "already_played" not in notes(result)
    assert fest.modules.get().template_config["best_of"] == 5


def test_what_was_played_keeps_its_way_of_counting(fest: Festival) -> None:
    game(
        fest,
        "Board",
        ("Singles", "SOLO", {}),
        template_type="SETS_POINTS",
        template_config={"best_of": 3, "points_to_win": 11},
    )
    singles = group(fest, "Board", "Singles")
    one, two = enter(singles, card("Asha One")), enter(singles, card("Bina Two"))
    Match.objects.create(
        category=singles,
        side_a_registration=one,
        side_b_registration=two,
        round_number=1,
        status="COMPLETED",
    )
    text = "# Board\nBest of: 5\n## Singles\nWho takes part: Teams\nPlayed as: League\n"
    result = bring(fest, text)
    assert notes(result) >= {"already_played", "already_used"}
    assert fest.modules.get().template_config["best_of"] == 3
    singles.refresh_from_db()
    assert (singles.entry_type, singles.format) == ("SOLO", "KNOCKOUT")


def test_words_that_are_not_understood_are_said(fest: Festival) -> None:
    result = bring(
        fest,
        "# Board\nKind: blue\nHow results are kept: somehow\nBest of: many\n"
        "## Singles\nPlaces: lots\nPlayed as: chaos\nOpen for entries: perhaps\nHello: you\n",
    )

    def what(thing: dict[str, Any]) -> set[str]:
        return {n["what"] for n in thing["notes"] if n["code"] == "not_understood"}

    (shown,) = result["games"]
    assert what(shown) == {"kind", "style", "best_of"}
    assert what(shown["groups"][0]) == {"places", "played_as", "open"}
    assert left(result) == [(9, "not_understood")]
    assert (shown["status"], shown["groups"][0]["status"]) == ("new", "new")


def test_the_first_list_of_an_empty_event_makes_its_games(fest: Festival) -> None:
    """After a fresh start there is nothing: the list of entries is the plan."""
    result = bring(
        fest,
        "# Rope\n## Men\n### Lions\n- Asha One\n## Women\n### Roses\n- Gita Six\n"
        "# Board\n## Singles\n- Asha One\n## Doubles\n- Asha One & Bina Two\n",
        {"person": "one"},
    )
    assert set(asked(result)) == {"person"}
    kinds = EventCategory.objects.values_list("module__name", "name", "entry_type")
    assert set(kinds) == {
        ("Rope", "Men", "TEAM"),
        ("Rope", "Women", "TEAM"),
        ("Board", "Singles", "SOLO"),
        ("Board", "Doubles", "DOUBLES"),
    }
    assert len(on_site(fest)) == 4


def test_an_unknown_game_in_a_list_of_people_is_asked(fest: Festival) -> None:
    game(fest, "Rope", ("Men", "TEAM", {}))
    text = "# Ropes\n## Men\n### Lions\n- Asha One\n"
    result = check(fest, text)
    assert asked(result) == ["game"]
    assert result["counts"]["waiting"] == 4
    bring(fest, text)  # the suggestion is the game with almost the same name
    assert on_site(fest) == ["Rope · Men · Lions: Asha One"]
    result = check(fest, "# Kites\n## Men\n### Lions\n- Asha One\n")
    assert result["questions"][0]["suggest"] == "new"


def test_a_game_given_from_its_own_page_needs_no_name(fest: Festival) -> None:
    game(fest, "Rope", ("Men", "TEAM", {}))
    board = game(fest, "Board", ("Singles", "SOLO", {}))
    result = bring(fest, "Asha One\nBina Two\n", game_id=board.pk)
    assert asked(result) == []
    assert on_site(fest) == ["Board · Singles · Asha One", "Board · Singles · Bina Two"]


def test_two_groups_of_one_name_are_told_apart_by_the_words_beside(fest: Festival) -> None:
    head = ["Game", "Who takes part", "Group", "Player", "Partner"]
    result = bring(
        fest,
        excel(
            head,
            ["Board", "Singles", "Men", "Asha One", None],
            ["Board", "Doubles", "Men", "Bina Two", "Chaya Three"],
            ["Board", "Singles", "Women", "Dev Four", None],
        ),
    )
    assert new(result) == {"games_new": 1, "groups_new": 3, "entries_new": 3}
    assert on_site(fest) == [
        "Board · Men Doubles · Bina Two & Chaya Three",
        "Board · Men Singles · Asha One",
        "Board · Women · Dev Four",
    ]


@pytest.mark.parametrize(
    "one, two", [("Doubles", "Mixed doubles"), ("Men", "Men singles"), ("Open singles", "Singles")]
)
def test_two_names_in_one_list_are_two_groups(fest: Festival, one: str, two: str) -> None:
    """Nobody can see that the site put two groups together: so it never does that by itself."""
    for n, (first, second) in enumerate(((one, two), (two, one))):
        other = made_up_event(f"other-{n}")
        text = f"# Board\n## {first}\n- Asha One\n## {second}\n- Bina Two\n"
        result = bring(other, text, {"person": "new"})
        assert new(result) == {"games_new": 1, "groups_new": 2, "entries_new": 2}
        names = EventCategory.objects.filter(module__festival=other).values_list("name", flat=True)
        assert {name.casefold() for name in names} == {one.casefold(), two.casefold()}


def test_a_group_of_teams_is_none_of_pairs(fest: Festival) -> None:
    """Both names say "for all", and the lines below them say that they are two."""
    pairs = "## Everybody\n- Asha One & Bina Two\n"
    teams = "## Men and women\n### Lions\n- Chaya Three\n- Dev Four\n"
    bring(fest, f"# Board\n{pairs}{teams}")
    bring(other := made_up_event("other"), f"# Board\n{teams}{pairs}", {"person": "new"})
    for event in (fest, other):
        assert on_site(event) == [
            "Board · Everybody · Asha One & Bina Two",
            "Board · Men and women · Lions: Chaya Three, Dev Four",
        ]


def test_two_lines_of_a_list_of_games_are_two_games(fest: Festival) -> None:
    head, names = ["Game", "Group", "Places"], ("Small hoop", "Hoop", "Small hoap")
    result = check(fest, excel(head, *[[name, "Men", 8] for name in names[:2]]))
    assert (asked(result), new(result)) == ([], {"games_new": 2, "groups_new": 2})
    # A wrong letter is asked, wherever it stands: the name with more lines is the right one.
    rows = [
        [names[0], "Men", 8],
        [names[0], "Women", 8],
        [names[1], "Men", 8],
        [names[2], "Men", 8],
    ]
    for order in (rows, rows[::-1]):
        result = check(fest, excel(head, *order))
        (question,) = result["questions"]
        assert question["about"]["name"] == "Small hoap"
        assert question["suggest"] == "made:smallhoop"


def test_nobody_can_know_if_a_longer_name_is_another_game(fest: Festival) -> None:
    """In a list of people it can be the same one: so it is asked, and nothing is proposed."""
    text = "Game,Group,Player\nHoop,Men,Asha One\nSmall hoop,Men,Bina Two\n"
    result = check(fest, text.encode(), name="list.csv")
    (question,) = result["questions"]
    assert (question["about"]["name"], question["suggest"]) == ("Small hoop", "")
    assert [c["value"] for c in question["choices"]] == ["made:hoop", "new", "leave"]
    # When the file names only one of them, the one that is there is proposed.
    game(fest, "Hoop", "Men")
    (question,) = check(fest, "# Small hoop\n## Men\n- Asha One\n")["questions"]
    assert question["choices"][0]["value"] == question["suggest"] != ""


@pytest.mark.parametrize(
    "second, suggested",
    # A wrong letter is another matter than a name of its own.
    [("Doubles", "new"), ("Mixed doubels", "Mixed doubles")],
)
def test_a_second_name_in_a_list_is_asked_when_the_game_is_there(
    fest: Festival, second: str, suggested: str
) -> None:
    game(fest, "Board", ("Mixed doubles", "DOUBLES", {}))
    pairs = "- Asha One & Bina Two\n", "- Dev Four & Esha Five\n"
    result = check(fest, f"# Board\n## Mixed doubles\n{pairs[0]}## {second}\n{pairs[1]}")
    (question,) = result["questions"]
    assert (question["kind"], question["about"]["name"]) == ("group", second)
    names = {c["value"]: c["name"] for c in question["choices"]}
    assert (names[question["suggest"]] or question["suggest"]) == suggested
    # Alone, "Doubles" can only mean the one that is there.
    if second == "Doubles":
        assert asked(bring(fest, f"# Board\n## Doubles\n{pairs[1]}")) == []
        assert on_site(fest) == ["Board · Mixed doubles · Dev Four & Esha Five"]


@pytest.mark.parametrize("wrong", ["Men singels", "Men singlles", "Men sngles", "Men sinqles"])
def test_a_wrong_letter_in_the_name_of_a_new_group_is_asked(fest: Festival, wrong: str) -> None:
    head = ["Game", "Group", "Player"]
    names = (wrong, "Asha One"), ("Men singles", "Bina Two"), ("Men singles", "Chaya Three")
    content = excel(head, *[["Board", *row] for row in names])
    result = check(fest, content)
    (question,) = result["questions"]
    assert (question["kind"], question["about"]["name"]) == ("group", wrong)
    # Two people can also be a group of their own.
    other = made_up_event("other")
    assert new(bring(other, content, {"group": "new"}))["groups_new"] == 2
    bring(fest, content)
    assert on_site(fest) == [
        f"Board · Men singles · {name}" for name in ("Asha One", "Bina Two", "Chaya Three")
    ]


@pytest.mark.parametrize(
    "one, two",
    [
        ("Group A", "Group B"),
        ("Under 14", "Under 16"),
        ("Men", "Women"),
        ("Junior boys", "Senior boys"),
        ("कुमार", "कुमारी"),
        ("Class 1 to 5", "Class 6 to 8"),
    ],
)
def test_names_that_are_close_on_purpose_are_not_asked(fest: Festival, one: str, two: str) -> None:
    rows = [["Board", one, "Asha One"], ["Board", two, "Bina Two"]]
    result = bring(fest, excel(["Game", "Group", "Player"], *rows))
    assert (asked(result), new(result)["groups_new"]) == ([], 2)


@pytest.mark.parametrize(
    "name, ages",
    [
        ("Class 1 to 5", (None, None)),
        ("Std. 6-8", (None, None)),
        ("कक्षा 1 से 5", (None, None)),
        ("कक्षा 5 तक", (None, None)),
        ("100-200 m", (None, None)),
        ("100+ runs", (None, None)),
        ("Kids 5 to 8", (5, 8)),
        ("Boys 10-14 years", (10, 14)),
        ("Class 5 (age 10-11)", (10, 11)),
        ("45+", (45, None)),
        ("14 वर्ष से कम", (None, 13)),
    ],
)
def test_only_ages_in_a_name_are_ages(
    fest: Festival, name: str, ages: tuple[int | None, int | None]
) -> None:
    bring(fest, f"# Quiz\n## {name}\n- Asha One\n", {"game": "new"})
    group_ = EventCategory.objects.get()
    assert (group_.age_min, group_.age_max) == ages


def test_below_a_list_of_the_games_a_short_name_is_enough(fest: Festival) -> None:
    result = bring(
        fest,
        excel(
            Games=[["Game", "Group", "Places"], ["Board", "Men singles", 16]],
            Entries=[["Game", "Group", "Player"], ["Board", "Men", "Asha One"]],
        ),
    )
    assert new(result) == {"games_new": 1, "groups_new": 1, "entries_new": 1}
    assert on_site(fest) == ["Board · Men singles · Asha One"]


@pytest.mark.parametrize(
    "text",
    [
        "# Stage\n## Rope\n- Asha One\n",
        "# Stage\n## Rope / रस्सी\n- Asha One\n",
        "# Stage\n## Group: Rope\n- Asha One\n",
        "Stage\nRope\n1. Asha One\n",
        "*Stage*\n*रस्सी*\n1. Asha One\n",
    ],
)
def test_a_group_with_the_name_of_another_game(fest: Festival, text: str) -> None:
    game(fest, "Rope", ("Men", "TEAM", {}))
    game(fest, "Stage", ("Rope", "SOLO", {"name_hi": "रस्सी"}), "Song")
    result = bring(fest, text)
    assert (asked(result), left(result)) == ([], [])
    assert on_site(fest) == ["Stage · Rope · Asha One"]


def test_a_heading_as_high_as_a_game_is_the_game(fest: Festival) -> None:
    game(fest, "Rope", ("Men", "TEAM", {}))
    game(fest, "Stage", "Rope", "Song")
    text = "# Stage\n## Song\n- Asha One\n# Rope\n## Men\n### Lions\n- Bina Two\n"
    assert asked(bring(fest, text)) == []
    assert on_site(fest) == ["Rope · Men · Lions: Bina Two", "Stage · Song · Asha One"]


def test_a_partner_in_a_group_without_pairs_is_named(fest: Festival) -> None:
    game(fest, "Rope", ("Men", "TEAM", {}))
    game(fest, "Board", ("Singles", "SOLO", {}))
    head = ["Game", "Group", "Team", "Player", "Partner"]
    for row in (
        ["Rope", "Men", "Lions", "Asha One", "Bina Two"],
        ["Board", "Singles", None, "Asha One", "Bina Two"],
    ):
        assert "partner_not_kept" in notes(check(fest, excel(head, row)))
    row = ["Rope", "Men", "Lions", "Asha One", "Lions"]
    result = check(fest, excel([*head[:4], "Partner / Team"], row))
    assert notes(result) & {"partner_not_kept"} == set()


def test_teams_of_a_new_game_get_their_pages_when_the_size_is_known(fest: Festival) -> None:
    result = bring(fest, "# Rope\n## Men\n### Lions\n- Asha One\n")
    assert "no_team_pages" in notes(result)
    assert LastingTeam.objects.count() == 0
    bring(fest, "# Net\nPlayers in a match: 3\n## Men\n### Lions\n- Bina Two\n")
    assert LastingTeam.objects.get().name == "Lions"
