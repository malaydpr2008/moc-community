"""Spec 076: the guide for an AI model says what the site really reads."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from accounts.models import MemberProfile
from accounts.services.member_import import preview, read_sheet
from core.filewords import header_field
from events.models import EventCategory, Festival
from events.services.files import guide, words
from events.services.files.words import Entry
from events.tests.file_trials import (
    asked,
    bring,
    card,
    check,
    enter,
    game,
    group,
    left,
    made_up_event,
    new,
    notes,
    on_site,
)

REPO = Path(__file__).resolve().parents[4]
TEXT = guide.guide_text(guide.MADE_UP)
BLOCKS = re.findall(r"```(\w+)\n(.*?)```", TEXT, re.DOTALL)


@pytest.fixture
def fest() -> Festival:
    """The event with the made-up names of the guide."""
    fest = made_up_event()
    for one in guide.MADE_UP:
        game(
            fest,
            one.name,
            *[
                (g.name, g.kind, {"gender_filter": g.gender, "name_hi": g.name_hi, "playing": 8})
                if g.kind == Entry.TEAM
                else (g.name, g.kind, {"name_hi": g.name_hi})
                for g in one.groups
            ],
            name_hi=one.name_hi,
        )
    return fest


def test_the_document_is_the_text_of_the_site() -> None:
    kept = (REPO / "docs" / "16-files-for-import.md").read_text(encoding="utf-8")
    assert kept == TEXT, (
        "Write it again: python manage.py files_guide > docs/16-files-for-import.md"
    )


PEOPLE = [
    "Rope pull · Men · Bears: ",
    "Rope pull · Men · Lions: Arun One*, Bharat Two, Chetan Three",
    "Rope pull · Men · Tigers: Dev Four, Eshan Five",
    "Table game · Doubles · Arun One & Asha Six",
    "Table game · Doubles · Bina Seven ?",
    "Table game · Singles · Arun One",
    "Table game · Singles · Asha Six",
]


@pytest.mark.django_db
def test_the_example_list_is_read_without_a_doubt(fest: Festival) -> None:
    kind, text = BLOCKS[0]
    assert kind == "text"
    result = bring(fest, text)
    assert (left(result), on_site(fest)) == ([], PEOPLE)
    assert set(asked(result)) <= {"person"}  # one name in several games: the page asks once
    villages = dict(MemberProfile.objects.values_list("full_name", "village_unit"))
    assert (villages["Dev Four"], villages["Eshan Five"]) == ("Sitapur", "Sitapur")
    assert MemberProfile.objects.count() == 7


@pytest.mark.django_db
def test_the_example_table_is_read_without_a_doubt(fest: Festival) -> None:
    kind, text = BLOCKS[1]
    assert kind == "csv"
    result = bring(fest, text.encode(), name="list.csv")
    # The village and the mobile number tell who is who: there is nothing left to ask.
    assert (asked(result), left(result), result["file"]["unused"]) == ([], [], [])
    assert on_site(fest) == [
        "Rope pull · Men · Bears: ",
        "Rope pull · Men · Lions: Arun One*, Bharat Two",
        "Table game · Doubles · Arun One & Asha Six",
        "Table game · Singles · Arun One",
    ]


@pytest.mark.django_db
def test_the_example_of_a_new_game_is_made(fest: Festival) -> None:
    _, text = BLOCKS[2]
    result = bring(fest, text)
    assert (asked(result), left(result), notes(result)) == ([], [], set())
    assert new(result) == {"games_new": 1, "groups_new": 1}
    made = EventCategory.objects.get(name="Children")
    assert (made.module.name_hi, made.module.kind) == ("पतंग शाम", "FUN")
    assert (made.age_max, made.module.rules_summary) == (14, "One kite each.\nNo glass thread.")


@pytest.mark.django_db
def test_the_example_table_of_new_games_is_made(fest: Festival) -> None:
    kind, text = BLOCKS[3]
    assert kind == "csv"
    result = bring(fest, text.encode(), name="games.csv")
    assert (asked(result), left(result), notes(result)) == ([], [], set())
    assert (new(result), result["file"]["unused"]) == ({"games_new": 3, "groups_new": 4}, [])
    made = EventCategory.objects.filter(module__name__in=("Sack race", "Ring game", "Ball game"))
    settings = ("entry_type", "gender_filter", "age_min", "age_max", "max_participants")
    assert sorted(made.values_list("name", *settings, "playing", "squad_max")) == [
        ("Boys under 15", "SOLO", "MALE", None, 14, None, None, None),
        ("Girls under 15", "SOLO", "FEMALE", None, 14, None, None, None),
        ("Men", "TEAM", "MALE", 18, None, 12, 7, 10),
        ("Pairs", "DOUBLES", "", 18, None, 32, None, None),
    ]


@pytest.mark.django_db
def test_the_example_list_of_members_is_read_without_a_doubt() -> None:
    kind, text = BLOCKS[4]
    assert kind == "csv" and len(BLOCKS) == 5
    result = preview(read_sheet("members.csv", text.encode()))
    said = result.as_dict(saved=False)
    assert (said["columns"]["unknown"], said["counts"]["new"]) == ([], 2)
    assert [r.problems + r.warnings for r in result.rows] == [[], []]
    arun = result.rows[0].values
    assert {k for k, v in arun.items() if v in (None, "")} == {"approx_age"}
    assert (arun["phone"], arun["village_unit_hi"]) == ("+919876543210", "रामपुर")


def test_every_column_and_setting_is_known() -> None:
    told = re.findall(r"^\| ((?:`[^`]+`(?:, )?)+) \|", TEXT, re.MULTILINE)
    names = [n for cell in told for n in re.findall(r"`([^`]+)`", cell)]
    columns = [n for n in names if not re.match(r"[#(\-]|Village: |.* / ", n)]
    assert len(columns) > 30
    assert [n for n in columns if header_field(n) is None] == []
    behind = re.search(r"The words for\s+them are (.*?)\. In a line", TEXT, re.DOTALL)
    assert behind is not None
    details = re.findall(r"`([^`]+)`", behind[1])
    assert len(details) == 13
    assert [n for n in details if header_field(n) is None] == []


@pytest.mark.parametrize(
    ("setting", "read"),
    [
        ("Kind", words.kind_of),
        ("How results are kept", words.style_of),
        ("Who takes part", words.entry_of),
        ("Played as", words.played_of),
        ("For", lambda word: words.facts_of(word).gender),
    ],
)
def test_every_word_the_guide_offers_is_understood(setting: str, read) -> None:
    row = re.search(rf"^\| `{re.escape(setting)}` \| (.*) \|$", TEXT, re.MULTILINE)
    assert row is not None
    offered = re.findall(r"`([^`]+)`", row[1])
    assert len(offered) >= 3
    assert [w for w in offered if read(w) is None] == []


@pytest.mark.django_db
def test_the_guide_of_an_event_has_its_names_and_no_people(fest: Festival) -> None:
    men = group(fest, "Rope pull", "Men")
    men.squad_max = 12
    men.save()
    enter(men, card("Kiran Secret", phone="+919825000009"), name="Lions, ")
    enter(group(fest, "Table game", "Singles"), card("Another Person"))
    text = guide.guide_for(fest)
    assert (
        "| Rope pull | Men | Teams | Men and boys | 8 in a match, at most 12 | रस्सी – पुरुष |" in text
    )
    assert "- Rope pull – Men: Lions" in text
    assert "made up" not in text
    for private in ("Kiran", "Another Person", "9825000009"):
        assert private not in text


@pytest.mark.django_db
def test_the_guide_of_an_empty_event(client) -> None:
    text = guide.guide_for(made_up_event())
    assert "This event has no games yet, so all of them are new." in text and "{" not in text


@pytest.mark.django_db
def test_both_languages_can_stand_in_one_cell(fest: Festival) -> None:
    text = (
        "Game,Group,Team,Player\n"
        "Rope pull / रस्सी,Men / पुरुष,Lions / शेर,Arun One / अरुण एक\n"
        "रस्सी,पुरुष,शेर,Bharat Two\n"
    )
    result = bring(fest, text)
    assert (asked(result), left(result)) == ([], [])
    assert on_site(fest) == ["Rope pull · Men · Lions: Arun One, Bharat Two"]
    assert MemberProfile.objects.get(full_name="Arun One").full_name_hi == "अरुण एक"
    assert check(fest, text)["counts"]["teams_same"] == 1
