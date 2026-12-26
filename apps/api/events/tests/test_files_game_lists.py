"""Spec 076: the everyday ways to write down which games there are, and settings that don't fit."""

from __future__ import annotations

from typing import Any

import pytest

from core.files import FileError
from events.models import ActivityModule, EventCategory, Festival
from events.services.files.takeout import games
from events.services.files.writing import comma_text
from events.tests.file_trials import (
    asked,
    bring,
    check,
    comma,
    game,
    group,
    left,
    made_up_event,
    new,
    notes,
    on_site,
)

pytestmark = pytest.mark.django_db

WHO = {"SOLO": "one", "DOUBLES": "pairs", "TEAM": "teams"}


@pytest.fixture
def fest() -> Festival:
    return made_up_event()


def plan(fest: Festival) -> list[str]:
    """`Net · Boys · one MALE 0-14`, and a game without groups alone."""
    out = []
    for g in ActivityModule.objects.filter(festival=fest).prefetch_related("categories"):
        for k in g.categories.all():
            ages = (
                f"{k.age_min or 0}-{k.age_max or ''}"
                if (k.age_min, k.age_max) != (None,) * 2
                else ""
            )
            said = " ".join(p for p in (WHO[k.entry_type], k.gender_filter, ages) if p)
            out.append(f"{g.name} · {k.name} · {said}")
        if not g.categories.all():
            out.append(g.name)
    return sorted(out)


def table(*rows: str) -> bytes:
    return comma(*[[c.strip() for c in row.split("|")] for row in rows])


# --- Lists ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "made"),
    [
        ("# Games\n- Net\n- Ball\n- Rope\n", ["Ball", "Net", "Rope"]),
        ("List of games\n1. Net\n2. Ball\n", ["Ball", "Net"]),
        ("खेलों की सूची:\nरस्सी\nगेंद\n", ["गेंद", "रस्सी"]),
        (
            "Net\n- Men singles\n- Women singles\n- Men doubles\n\nBall\n- Men\n- Boys under 14\n",
            [
                "Ball · Boys under 14 · one MALE 0-13",
                "Ball · Men · one MALE",
                "Net · Men doubles · pairs MALE",
                "Net · Men singles · one MALE",
                "Net · Women singles · one FEMALE",
            ],
        ),
        (
            "- Net\n  - Men singles\n  - Women singles\n- Ball\n  - Men\n",
            [
                "Ball · Men · one MALE",
                "Net · Men singles · one MALE",
                "Net · Women singles · one FEMALE",
            ],
        ),
        (
            "Net: Men singles, Women singles, Mixed doubles\nBall: Men, Women\n",
            [
                "Ball · Men · one MALE",
                "Ball · Women · one FEMALE",
                "Net · Men singles · one MALE",
                "Net · Mixed doubles · pairs",
                "Net · Women singles · one FEMALE",
            ],
        ),
        (
            "Ball: Men\nNet: Men, Women\nRope: Women\n",
            [
                "Ball · Men · one MALE",
                "Net · Men · one MALE",
                "Net · Women · one FEMALE",
                "Rope · Women · one FEMALE",
            ],
        ),
        (
            "Net - Men singles & doubles, Women singles\nBall (Men, Women)\n",
            [
                "Ball · Men · one MALE",
                "Ball · Women · one FEMALE",
                "Net · Men doubles · pairs MALE",
                "Net · Men singles · one MALE",
                "Net · Women singles · one FEMALE",
            ],
        ),
        (
            "# Net\nMen: Singles, Doubles\nWomen: Singles\n",
            [
                "Net · Men Doubles · pairs MALE",
                "Net · Men Singles · one MALE",
                "Net · Women Singles · one FEMALE",
            ],
        ),
        (
            "# Net\n## Children\nAge: 10-14\nGender: Girls\nEntry: Pairs\n",
            ["Net · Children · pairs FEMALE 10-14"],
        ),
        (
            "# Net\n## Children\n- Age: Under 15\n- Entry: Singles\n- Format: League\n",
            ["Net · Children · one 0-14"],
        ),
    ],
)
def test_a_list_of_games(fest: Festival, text: str, made: list[str]) -> None:
    result = bring(fest, text)
    assert (asked(result), left(result), notes(result)) == ([], [], set())
    assert (plan(fest), on_site(fest)) == (made, [])
    assert new(check(fest, text)) == {}


def test_the_people_below_a_list_of_groups_stay_people(fest: Festival) -> None:
    text = (
        "Net\n- Men singles\n  - Asha One\n  - Bina Two\n- Men doubles\n  - Chaya One & Dev Two\n"
    )
    result = bring(fest, text)
    assert left(result) == []
    assert on_site(fest) == [
        "Net · Men doubles · Chaya One & Dev Two",
        "Net · Men singles · Asha One",
        "Net · Men singles · Bina Two",
    ]


def test_the_games_of_one_person_are_no_groups(fest: Festival) -> None:
    """`Asha One: Singles, Doubles` below an open group names a person, not a game."""
    game(fest, "Net", "Singles", ("Doubles", "DOUBLES", {}))
    result = check(fest, "# Net\n## Singles\nAsha One: Singles, Doubles\nBina Two\n")
    assert left(result) == [(3, "not_understood")]
    assert (new(result), len(result["games"])) == ({"entries_new": 1}, 1)


def test_a_list_of_games_asks_only_about_a_name_that_is_nearly_known(fest: Festival) -> None:
    game(fest, "Rope pull", "Men")
    result = check(fest, table("Game|Group", "Net|Men", "Rope pul|Women"), name="games.csv")
    assert [(q["kind"], q["about"]["name"]) for q in result["questions"]] == [("game", "Rope pul")]
    # With people in it the name of a game can be a mistake: then each new one is asked about.
    result = check(fest, table("Game|Group|Player", "Net|Men|Asha One"), name="list.csv")
    assert asked(result) == ["game"]
    # Unless the file says more about it than its name.
    result = check(fest, "# Net\n## Men\nPlaces: 16\n- Asha One\n")
    assert (asked(result), new(result)["games_new"]) == ([], 1)


def test_a_person_with_the_own_groups_is_not_silently_a_game(fest: Festival) -> None:
    game(fest, "Net", "Singles", ("Doubles", "DOUBLES", {}))
    game(fest, "Ball", "Men")
    result = check(fest, "Asha One: Singles, Doubles\nBina Two: Singles\n")
    assert [(q["kind"], q["about"]["name"], q["suggest"]) for q in result["questions"]] == [
        ("game", "Asha One", "new"),
        ("game", "Bina Two", "new"),
    ]
    assert result["games"] == []


def test_the_age_of_a_person_is_no_age_of_a_group(fest: Festival) -> None:
    result = bring(fest, "# Net\n## Children\nAge: 14\n")
    assert (left(result), plan(fest)) == ([(3, "whose")], ["Net · Children · one"])
    result = bring(fest, "# Net\n## Children\n- Asha One\n- Bina Two\nAge: 10-14\n")
    assert plan(fest) == ["Net · Children · one"]


# --- The line "Event: …" --------------------------------------------------------------------------


def test_the_day_is_not_a_game(fest: Festival) -> None:
    head = "Event name: Sports day 2027\nDate: 2 January\nVenue: Ground\n\n"
    bring(fest, head + "Net - Men\n1. Asha One\n2. Bina Two\n")
    assert plan(fest) == ["Net · Men · one MALE"]
    rows = table("Event: Sports day 2027||", "Game|Group|Player", "Net|Men|Chaya Three")
    result = bring(fest, rows, name="list.csv")
    assert (plan(fest), new(result)) == (["Net · Men · one MALE"], {"entries_new": 1})
    with pytest.raises(FileError) as refused:
        check(fest, "Event: Sports day 2027\nVenue: Ground\nDate: 2 January\n")
    assert refused.value.code == "nothing_found"


def test_an_event_that_is_the_only_game(fest: Festival) -> None:
    """In athletics every game is called an event."""
    text = "Event: Long jump\nVenue: Ground\n1. Asha One\n\nEvent: High jump\n1. Bina Two\n"
    result = bring(fest, text)
    assert left(result) == []
    assert on_site(fest) == [
        "High jump · Mix Singles · Bina Two",
        "Long jump · Mix Singles · Asha One",
    ]
    rows = table("Event: Sack race||", "S.No.|Player|Village", "1|Chaya Three|Rampura")
    bring(fest, rows, name="list.csv")
    assert "Sack race · Mix Singles · Chaya Three" in on_site(fest)


# --- Tables ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("rows", "made"),
    [
        (["Game", "Net", "Ball"], ["Ball", "Net"]),
        (
            ["Game|Group|Gender|Age", "Net|Singles|Boys|Under 14", "Net|Doubles|Women|18-40"],
            ["Net · Doubles · pairs FEMALE 18-40", "Net · Singles · one MALE 0-13"],
        ),
        (
            ["Sport|Category|Type|Team size", "Ball|Men|Team|11", "Net|Boys U-14|Singles|1"],
            ["Ball · Men · teams MALE", "Net · Boys U-14 · one MALE 0-13"],
        ),
        (
            ["Name|Type|Rules", "Ball|Team|Two halves", "Net|Singles|"],
            ["Ball · Mix Team · teams", "Net · Mix Singles · one"],
        ),
        (
            ["S.No.|Event Name|Gender|Age Group|Format", "1|Net|Male|Above 18|Knockout"],
            ["Net · Male Above 18 · one MALE 18-"],
        ),
        (["Event Name|Category", "Net|Sports", "Song|Cultural"], ["Net", "Song"]),
        (
            ["Game|Participants", "Net|Boys", "Ball|Boys and girls"],
            ["Ball · Mix Singles · one", "Net · Men Singles · one MALE"],
        ),
        (
            [
                "Game|Group|Min players|Max players",
                "Ball|Men|7|11",
                "Net|Boys|2|2",
                "Net|Girls|1|1",
            ],
            ["Ball · Men · teams MALE", "Net · Boys · pairs MALE", "Net · Girls · one FEMALE"],
        ),
    ],
)
def test_a_table_of_games(fest: Festival, rows: list[str], made: list[str]) -> None:
    result = bring(fest, table(*rows), name="games.csv")
    assert (asked(result), left(result), notes(result)) == ([], [], set())
    assert (plan(fest), on_site(fest), result["file"]["unused"]) == (made, [], [])
    assert new(check(fest, table(*rows), name="games.csv")) == {}


def test_what_format_and_type_say(fest: Festival) -> None:
    rows = table(
        "Game|Group|Type|Format|Scoring",
        "Net|Men|Singles|League|Sets",
        "Ball|Men|Team|Knockout|Goals",
    )
    result = bring(fest, rows, name="games.csv")
    assert [c["field"] for c in result["file"]["columns"][2:]] == [
        "play_format",
        "played_as",
        "style",
    ]
    men = group(fest, "Net", "Men")
    assert (men.entry_type, men.format, men.module.template_type) == (
        "SOLO",
        "ROUND_ROBIN",
        "SETS_POINTS",
    )


def test_a_column_that_is_no_setting_is_named(fest: Festival) -> None:
    rows = table(
        "Game|Group|Coordinator|Venue|Time|Participants",
        "Net|Men|Asha One 98250 12345|Court 1|9 am|24",
    )
    result = bring(fest, rows, name="games.csv")
    assert result["file"]["unused"] == ["Coordinator", "Venue", "Time", "Participants"]
    assert (plan(fest), on_site(fest)) == (["Net · Men · one MALE"], [])


def test_a_list_of_people_with_points_makes_no_games(fest: Festival) -> None:
    game(fest, "Net", "Singles")
    where = {"game_id": ActivityModule.objects.get().pk}
    result = bring(
        fest, table("Name|Points", "Asha One|12", "Bina Two|9"), name="list.csv", **where
    )
    assert on_site(fest) == ["Net · Singles · Asha One", "Net · Singles · Bina Two"]
    assert ActivityModule.objects.count() == 1 and left(result) == []


# --- Settings that do not fit ---------------------------------------------------------------------


def told(result: dict[str, Any]) -> list[tuple[str, str]]:
    """The notes about settings, of all games and groups."""
    rows = [t for g in result["games"] for t in (g, *g["groups"])]
    return [(n["code"], n["what"]) for r in rows for n in r["notes"] if "what" in n]


@pytest.mark.parametrize(
    ("text", "said"),
    [
        (
            "# Ball\nHow results are kept: Goals\nBest of: 3\nOvers: 5\n## Men\nEntry: Teams\n",
            [("not_possible", "best_of"), ("not_possible", "overs")],
        ),
        (
            "# Net\n## Men\nWho takes part: One person\nPlayers in a match: 7\nMost players: 9\n",
            [("not_possible", "playing"), ("not_possible", "squad_max")],
        ),
        ("# Kite\nKind: Fun game\n## Children\nPlaces: 40\n", [("not_possible", "places")]),
        ("# Net\n## Men\nAge from: 40\nAge up to: 18\n", [("not_understood", "age_from")]),
        ("# Net\n## Men\nAge from: 400\n", [("not_understood", "age_from")]),
        (
            "# Ball\n## Men\nWho takes part: Teams\nPlayers in a match: 11\nMost players: 8\n",
            [("not_understood", "squad_max")],
        ),
        ("# Net\n## Men\nWho takes part: Everybody at once\n", [("not_understood", "play_format")]),
    ],
)
def test_a_setting_that_does_not_fit_is_named_and_not_saved(
    fest: Festival, text: str, said: list[tuple[str, str]]
) -> None:
    result = bring(fest, text)
    assert told(result) == said
    again = check(fest, text)
    assert (told(again), new(again)) == (said, {})
    made = EventCategory.objects.get()
    assert (made.max_participants, made.squad_max, made.age_min, made.age_max) == (None,) * 4


def test_one_age_alone_changes_that_age(fest: Festival) -> None:
    game(fest, "Net", ("Children", "SOLO", {"age_min": 10, "age_max": 14}))
    children = group(fest, "Net", "Children")
    for text, ages in (
        ("Age up to: 16", (10, 16)),
        ("Age from: 8", (8, 16)),
        ("Ages: Under 15", (None, 14)),
    ):
        bring(fest, f"# Net\n## Children\n{text}\n")
        children.refresh_from_db()
        assert (children.age_min, children.age_max) == ages
    result = bring(fest, "# Net\n## Children\nAge from: 20\n")
    children.refresh_from_db()
    assert (told(result), children.age_max) == ([("not_understood", "age_from")], 14)


def test_a_new_way_of_counting_counts_for_the_groups_at_once(fest: Festival) -> None:
    game(fest, "Net", "Children", template_type="SETS_POINTS")
    bring(
        fest,
        "# Net\nHow results are kept: Taking part only\n## Children\nPlayed as: No fixed plan\n",
    )
    children = group(fest, "Net", "Children")
    assert (children.module.template_type, children.format) == ("PARTICIPATION", "MANUAL")


def test_a_group_that_performs_is_a_team(fest: Festival) -> None:
    bring(fest, "# Dance\nKind: Cultural event\n## Open\nWho takes part: Group\nMost players: 12\n")
    made = group(fest, "Dance", "Open")
    assert (made.entry_type, made.squad_max) == ("TEAM", 12)


def test_long_rules_come_back_whole(fest: Festival) -> None:
    rules = "\n".join(f"{n}. No glass thread, and one kite each." for n in range(1, 200))
    game(fest, "Kite", "Children", rules_summary=rules)
    given = comma_text(games(fest))
    assert new(check(fest, given, name="games.csv")) == {}
    other = made_up_event("other")
    bring(other, given, name="games.csv")
    assert ActivityModule.objects.get(festival=other).rules_summary == rules
