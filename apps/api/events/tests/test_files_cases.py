"""Spec 076: what happens on the days of an event: limits, matches that have begun, names in two
languages, and the lists that the site gave out before."""

from __future__ import annotations

import csv
import io
from datetime import date
from typing import Any
from uuid import UUID

import pytest

from accounts.models import MemberProfile
from accounts.services import member_import
from core import filewords
from events.models import (
    EventRegistration,
    Festival,
    Match,
    MatchLineup,
    RegistrationImport,
    Team,
    TeamMember,
)
from events.services import registration_excel
from events.services.draws import quick_draw
from events.services.excel_io import export_registrations_xlsx
from events.services.files import lines, takeout, writing
from events.services.files.reading import read_text
from events.services.files.takeout import entries
from events.services.files.writing import comma_text
from events.services.import_undo import past_imports, undo_import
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
    people,
    team_page,
)

pytestmark = pytest.mark.django_db
HEAD = ["Game", "Group", "Team", "Player"]


@pytest.fixture
def fest() -> Festival:
    fest = made_up_event()
    game(
        fest,
        "Rope",
        ("Men", "TEAM", {"gender_filter": "MALE", "playing": 3, "name_hi": "पुरुष"}),
        name_hi="रस्सी",
    )
    game(
        fest,
        "Board",
        ("Singles", "SOLO", {"name_hi": "एकल"}),
        ("Pairs", "DOUBLES", {"name_hi": "युगल"}),
        name_hi="बोर्ड",
    )
    return fest


# --- Limits ---------------------------------------------------------------------------------------


def test_more_games_than_allowed_is_asked(fest: Festival) -> None:
    Festival.objects.filter(pk=fest.pk).update(max_sports_per_person=1)
    fest.refresh_from_db()
    asha = card("Asha One", phone="+919825000001")
    enter(group(fest, "Board", "Singles"), asha)
    rows = excel([*HEAD, "Phone"], ["Rope", "Men", "Lions", "Asha One", "9825000001"],
                 ["Rope", "Men", "Lions", "Bina Two", ""])  # fmt: skip
    first = check(fest, rows)
    (question,) = first["questions"]
    assert (question["kind"], question["needed"]) == ("limit", True)
    assert question["about"]["name"] == "Asha One"
    assert (question["about"]["limit"], question["about"]["combined"]) == (1, 2)

    bring(fest, rows, {"limit": "leave"})
    assert on_site(fest) == ["Board · Singles · Asha One", "Rope · Men · Lions: Bina Two"]
    bring(fest, rows, {"limit": "enter"})
    assert on_site(fest)[1] == "Rope · Men · Lions: Asha One, Bina Two"
    # Who is in the team already is no question any more.
    assert (asked(check(fest, rows)), new(check(fest, rows))) == ([], {})


def test_who_is_who_and_who_has_too_many_games_are_asked_together(fest: Festival) -> None:
    """The final list of a whole event: one round of questions, not one after the other."""
    Festival.objects.filter(pk=fest.pk).update(max_sports_per_person=1)
    fest.refresh_from_db()
    text = "# Rope\n## Men\n### Lions\n- Asha One\n- Bina Two\n# Board\n## Singles\n- Asha One\n"
    first = check(fest, text)
    assert asked(first) == ["person", "limit"]
    answers = {q["id"]: q["suggest"] for q in first["questions"]}
    second = check(fest, text, answers)
    assert [(q["kind"], q["answer"]) for q in second["questions"]] == [
        ("person", "one"),
        ("limit", "enter"),
    ]
    # Two people with one name have one game each.
    apart = {first["questions"][0]["id"]: "apart"}
    assert asked(check(fest, text, apart)) == ["person"]


# --- Matches that have begun ----------------------------------------------------------------------


@pytest.mark.parametrize("how", ["playing", "lineup"])
def test_letters_stay_once_they_stand_in_a_scorecard(fest: Festival, how: str) -> None:
    men = group(fest, "Rope", "Men")
    letter = card("A")
    lions = enter(men, letter, card("B"), name="Lions", page=team_page("Lions", "Rope"))
    match = Match.objects.create(
        category=men,
        side_a_registration=lions,
        side_b_registration=enter(men, name="Tigers"),
        round_number=1,
        status="IN_PROGRESS" if how == "playing" else "SCHEDULED",
    )
    if how == "lineup":
        MatchLineup.objects.create(match=match, side="A", players=[str(letter.pk)])
    result = bring(fest, excel(HEAD, ["Rope", "Men", "Lions", "Asha One"]))
    assert {"letters_stay"} <= notes(result) and "letters_go" not in notes(result)
    assert on_site(fest) == ["Rope · Men · Lions: A, Asha One, B", "Rope · Men · Tigers: "]


def test_letters_go_when_the_team_only_had_a_bye(fest: Festival) -> None:
    men = group(fest, "Rope", "Men")
    for team in ("Lions", "Tigers", "Bears"):
        enter(men, card("A"), card("B"), name=team, page=team_page(team, "Rope"))
    quick_draw(men, card("Boss"))
    bye = Match.objects.get(score_payload__has_key="bye")
    name = bye.side_a_registration.team.name
    result = bring(fest, excel(HEAD, ["Rope", "Men", name, "Asha One"]))
    assert "letters_go" in notes(result) and "letters_stay" not in notes(result)
    assert f"Rope · Men · {name}: Asha One" in on_site(fest)


# --- Names in two languages -----------------------------------------------------------------------


def test_a_team_listed_under_both_its_names_is_one_team(fest: Festival) -> None:
    enter(group(fest, "Rope", "Men"), name="Lions", hi="शेर")
    rows = excel(HEAD, ["Rope", "Men", "Lions", "Asha One"], ["रस्सी", "पुरुष", "शेर", "Bina Two"])
    result = bring(fest, rows)
    assert on_site(fest) == ["Rope · Men · Lions: Asha One, Bina Two"]
    assert (result["counts"].get("teams_new", 0), left(result)) == (0, [])
    assert (Team.objects.get().name, Team.objects.get().name_hi) == ("Lions", "शेर")


def test_a_list_that_is_only_in_hindi(fest: Festival) -> None:
    text = "# रस्सी\n## पुरुष\n### शेर\n1. आशा एक (कप्तान)\n2. बीना दो\n# बोर्ड\n## एकल\n1. छाया तीन\n"
    result = bring(fest, text, lang="hi")
    assert on_site(fest) == ["Board · Singles · छाया तीन", "Rope · Men · शेर: आशा एक*, बीना दो"]
    assert (asked(result), left(result)) == ([], [])
    assert (result["counts"].get("games_new", 0), result["counts"].get("groups_new", 0)) == (0, 0)


def test_hindi_names_can_be_filled_in_and_brought_back(fest: Festival) -> None:
    """The list for staff with its Hindi columns: somebody fills them in, nothing else changes."""
    asha, bina = card("Asha One", village_unit="Rampur"), card("Bina Two", village_unit="Rampur")
    page = team_page("Lions", "Rope")
    lions = enter(group(fest, "Rope", "Men"), asha, bina, name="Lions", page=page)
    enter(group(fest, "Board", "Pairs"), asha, bina)
    enter(group(fest, "Board", "Singles"), bina)
    table = takeout.entries(fest, staff=True, hindi=True)
    rows = list(csv.DictReader(io.StringIO(writing.comma_text(table, "en").decode("utf-8-sig"))))
    hindi = {"Asha One": "आशा एक", "Bina Two": "बीना दो", "Lions": "शेर", "Rampur": "रामपुर"}
    columns = list(rows[0])
    twins = [c for c in columns if "Hindi" in c and c.replace(" (Hindi)", "") in columns]
    assert len(twins) == 3, columns
    for row in rows:
        for twin in twins:
            row[twin] = row[twin] or hindi.get(row[twin.replace(" (Hindi)", "")], "")
    out = io.StringIO()
    writer = csv.DictWriter(out, columns)
    writer.writeheader()
    writer.writerows(rows)

    before = on_site(fest), people()
    result = bring(fest, out.getvalue().encode("utf-8-sig"), {"details": "take"}, name="hindi.csv")
    assert (on_site(fest), people()) == before
    asha.refresh_from_db()
    bina.refresh_from_db()
    page.refresh_from_db()
    assert (asha.full_name_hi, bina.full_name_hi) == ("आशा एक", "बीना दो")
    assert (asha.village_unit_hi, bina.village_unit_hi) == ("रामपुर", "रामपुर")
    assert (Team.objects.get(pk=lions.team_id).name_hi, page.name_hi) == ("शेर", "शेर")
    assert left(result) == []
    # Pages that keep a copy of the entries see that the team has another name now.
    assert EventRegistration.objects.get(pk=lions.pk).version > lions.version


# --- Lists that the site gave out before ----------------------------------------------------------


@pytest.mark.parametrize("both", [False, True], ids=["one language", "two languages"])
@pytest.mark.parametrize("mode", ["public", "staff"])
def test_the_lists_of_before_can_be_brought_in(fest: Festival, mode: str, both: bool) -> None:
    asha = card("Asha One", village_unit="Rampur", phone="+919825000001")
    bina, chaya = card("Bina Two", full_name_hi="बीना दो"), card("Chaya Three")
    enter(group(fest, "Rope", "Men"), asha, bina, chaya, name="Lions", hi="शेर")
    enter(group(fest, "Rope", "Men"), name="Tigers")
    enter(group(fest, "Board", "Pairs"), asha, bina)
    enter(group(fest, "Board", "Singles"), chaya)
    before = on_site(fest), people()
    content = export_registrations_xlsx(fest, mode=mode, bilingual=both)
    result = check(fest, content)
    assert (asked(result), new(result), left(result)) == ([], {}, [])
    bring(fest, content)
    assert (on_site(fest), people()) == before


# --- Long lists -----------------------------------------------------------------------------------


def test_a_category_in_two_languages(fest: Festival) -> None:
    rows = excel(
        ["Game", "Category", "Player"],
        ["Board / बोर्ड", "Singles / एकल", "Asha One"],
        ["Board / बोर्ड", "Veterans / वरिष्ठ", "Bina Two"],
    )
    result = bring(fest, rows, {"group": "new"})
    names = [(g["name"], g["name_hi"]) for k in result["games"] for g in k["groups"]]
    assert ("Singles", "एकल") in names
    assert ("Veterans", "वरिष्ठ") in names


def test_a_word_stands_above_one_kind_of_column_only() -> None:
    seen: dict[str, str] = {}
    for field, words in filewords.HEADERS.items():
        for word in words:
            assert seen.setdefault(filewords.key(word), field) == field, word


@pytest.mark.parametrize(
    ("heading", "entry", "member"),
    [
        ("Game / Activity", "activity", "entries"),
        ("Events", "activity", "entries"),
        ("Player Name (EN)", "full_name", "full_name"),
        ("Player Name (HI) *", "full_name_hi", "full_name_hi"),
        ("Group", "group", "group"),
        ("Age Tier", "age_tier", None),
        ("Partner / Team", "partner", "partner"),
        ("Partner/Team (EN)", "partner", "partner"),
        ("Partner / Team (HI)", "partner_hi", None),
        ("Team Name", "partner", None),
        ("टीम का नाम", "partner", None),
        ("Village / Unit (HI)", "village_unit_hi", "village_unit_hi"),
        ("Mobile No.", "phone", "phone"),
        ("Father's / Husband's Name", "father_or_spouse_name", "father_or_spouse_name"),
        ("Person No.", "person_number", None),
    ],
)
def test_the_other_two_imports_know_the_shared_words(
    heading: str, entry: str, member: str | None
) -> None:
    assert registration_excel._match_header_alias(heading) == entry
    assert member_import.match_header(heading) == member


def test_what_a_block_says_is_found_out_once(monkeypatch: Any) -> None:
    """Below each name stand its details: looking at the whole list again for every line took 20
    seconds for 1,500 lines."""
    seen: list[int] = []
    real = lines._about_each
    monkeypatch.setattr(lines, "_about_each", lambda b, v: seen.append(len(b)) or real(b, v))
    who = "".join(f"{n}. Asha One\n   Mobile: 98250 {n:05d}\n" for n in range(1, 301))
    found = read_text(f"# Board\n## Singles\n{who}")
    assert sum(1 for i in found.items if i.values.get("phone")) == 300
    assert sum(seen) == 600


def test_cards_are_people_and_names_alone_are_kept(fest: Festival) -> None:
    """A player who was only a name before gets a card when the list says more about them."""
    enter(group(fest, "Rope", "Men"), "Asha One", card("Bina Two"), name="Lions")
    rows = excel([*HEAD, "Village"], ["Rope", "Men", "Lions", "Asha One", "Rampur"])
    bring(fest, rows)
    assert on_site(fest) == ["Rope · Men · Lions: Asha One, Bina Two"]
    assert TeamMember.objects.count() == 2
    assert MemberProfile.objects.get(full_name="Asha One").village_unit == "Rampur"


# --- What somebody typed on the site before the list came -----------------------------------------


def typed(fest: Festival) -> None:
    """A member entered a team and a pair and typed the other names; staff added a team and a pair
    with one tap, so the only "player" is the name itself."""
    rope, pairs = group(fest, "Rope", "Men"), group(fest, "Board", "Pairs")
    enter(rope, card("Asha One"), "Bina Two", "Chaya Three", name="Lions")
    enter(rope, card("Tigers"), name="Tigers")
    enter(pairs, card("Dev Four"), "Esha Five", name="Dev & Esha")
    whole = Team.objects.create(category=pairs, name="Gita Six & Hema Seven")
    TeamMember.objects.create(team=whole, guest_name="Gita Six & Hema Seven")
    EventRegistration.objects.create(category=pairs, team=whole)


@pytest.fixture
def typed_fest() -> Festival:
    fest = made_up_event()
    game(fest, "Rope", ("Men", "TEAM", {"playing": 3}))
    game(fest, "Board", ("Pairs", "DOUBLES", {}))
    typed(fest)
    return fest


NAMES_ONLY = """
# Rope
## Men
### Lions
- Asha One
- Bina Two
- Chaya Three
### Tigers
# Board
## Pairs
- Dev Four & Esha Five
- Gita Six & Hema Seven
"""


def test_a_typed_name_that_the_file_only_repeats_stays_a_name(typed_fest: Festival) -> None:
    result = bring(typed_fest, NAMES_ONLY)
    assert result["import_id"] is None and notes(result) == set()
    assert TeamMember.objects.filter(member=None).count() == 4
    # The site's own list says the same, and the team is not its own player.
    table = entries(typed_fest, staff=True)
    tigers = [r for r in table.rows if r.get("team") == "Tigers"]
    assert len(tigers) == 1 and "full_name" not in tigers[0]
    again = check(typed_fest, comma_text(table), name="list.csv")
    assert (new(again), left(again)) == ({}, [])


@pytest.mark.parametrize("name", ["Old Player", "Old Player (Rampur)"])
@pytest.mark.parametrize(
    ("detail", "field", "value"),
    [
        ("Mobile: 98250 00021", "phone", "+919825000021"),
        ("Email: old@example.org", "email", "old@example.org"),
        ("Date of birth: 31-12-1990", "date_of_birth", date(1990, 12, 31)),
        ("Age: 41", "approx_age", 41),
    ],
)
def test_one_detail_is_enough_for_a_card(
    typed_fest: Festival, name: str, detail: str, field: str, value: Any
) -> None:
    """A number, a date or an email beside a typed name was not saved, and nobody was told."""
    enter(group(typed_fest, "Rope", "Men"), card("Zed Ten"), name, name="Wolves")
    result = bring(typed_fest, f"# Rope\n## Men\n### Wolves\n- Zed Ten\n- {name} | {detail}\n")
    assert "gets_a_card" in notes(result)
    old = MemberProfile.objects.get(full_name="Old Player")
    assert getattr(old, field) == value
    assert old.village_unit == ("Rampur" if "(" in name else "")
    assert TeamMember.objects.filter(team__name="Wolves", member=None).count() == 0


def test_a_typed_name_gets_its_card_when_the_file_knows_more(typed_fest: Festival) -> None:
    """Else the mobile number and the captain of the file were gone without a word."""
    known = card("Esha Five", phone="+919825000005")
    head = ["Game", "Group", "Team", "Name", "Partner", "Role", "Mobile", "Village"]
    rows = excel(
        head,
        ["Rope", "Men", "Lions", "Asha One", None, None, None, None],
        ["Rope", "Men", "Lions", "Bina Two", None, "Captain", None, None],
        ["Rope", "Men", "Lions", "Chaya Three", None, None, "98250 00003", "Rampur"],
        ["Rope", "Men", "Tigers", "Kiran Eight", None, None, None, None],
        ["Board", "Pairs", None, "Dev Four", "Esha Five", None, "98250 00004", None],
        ["Board", "Pairs", None, "Esha Five", "Dev Four", None, "98250 00005", None],
        ["Board", "Pairs", None, "Gita Six", "Hema Seven", None, None, None],
        ["Board", "Pairs", None, "Hema Seven", "Gita Six", None, None, "Sitapur"],
    )
    shown = check(typed_fest, rows)
    result = bring(typed_fest, rows)
    assert result["counts"] == shown["counts"]
    assert on_site(typed_fest) == [
        "Board · Pairs · Dev Four & Esha Five",
        "Board · Pairs · Gita Six & Hema Seven",
        "Rope · Men · Lions: Asha One, Bina Two*, Chaya Three",
        "Rope · Men · Tigers: Kiran Eight",
    ]
    assert result["counts"]["entries_new"] == result["counts"]["teams_new"] == 0
    assert notes(result) >= {"gets_a_card", "letters_go"} and left(result) == []
    assert not TeamMember.objects.filter(member=None).exists()
    chaya = MemberProfile.objects.get(full_name="Chaya Three")
    assert (chaya.phone, chaya.village_unit) == ("+919825000003", "Rampur")
    # Known by the mobile number: no second card.
    assert MemberProfile.objects.filter(full_name="Esha Five").get() == known
    assert MemberProfile.objects.get(full_name="Dev Four").phone == "+919825000004"
    assert new(check(typed_fest, rows)) == {}
    undo_import(typed_fest, UUID(result["import_id"]), actor=None)
    assert on_site(typed_fest) == [
        "Board · Pairs · Dev Four & Esha Five",
        "Board · Pairs · Gita Six & Hema Seven",
        "Rope · Men · Lions: Asha One, Bina Two, Chaya Three",
        "Rope · Men · Tigers: Tigers",
    ]
    names = TeamMember.objects.filter(member=None).values_list("guest_name", flat=True)
    assert sorted(names) == ["Bina Two", "Chaya Three", "Esha Five", "Gita Six & Hema Seven"]
    assert people() == ["Asha One", "Dev Four", "Esha Five", "Tigers"]


def test_a_team_named_like_its_captain_keeps_him(fest: Festival) -> None:
    asha = card("Asha One", phone="+919825000001")
    enter(group(fest, "Rope", "Men"), asha, name="Asha One")
    bring(fest, "# Rope\n## Men\n### Asha One\n- Bina Two\n")
    assert on_site(fest) == ["Rope · Men · Asha One: Asha One, Bina Two"]


# --- Status, title and note -----------------------------------------------------------------------


STATE = ["Game", "Group", "Team", "Name", "Partner", "Status", "Title", "Note"]


@pytest.fixture
def entered(fest: Festival) -> Festival:
    enter(group(fest, "Rope", "Men"), card("Asha One"), card("Bina Two"), name="Lions")
    enter(group(fest, "Board", "Singles"), card("Dev Four"), notes="comes after 3 pm")
    enter(group(fest, "Board", "Pairs"), card("Esha Five"), card("Gita Six"))
    return fest


def states(fest: Festival) -> list[tuple[str, str, str, str]]:
    found = EventRegistration.objects.filter(category__module__festival=fest)
    return sorted((e.display_name, e.status, e.performance_title, e.notes) for e in found)


@pytest.mark.parametrize("who", ["Asha One", "Bina Two"])
def test_one_player_who_withdrew_does_not_take_the_team_along(entered: Festival, who: str) -> None:
    rows = [
        ["Rope", "Men", "Lions", n, None, "Withdrawn" if n == who else "Entered"]
        for n in ("Asha One", "Bina Two", "Hema Seven")
    ]
    result = bring(entered, excel(STATE, *rows))
    assert ("Lions", "REGISTERED", "", "") in states(entered)
    (gone,) = result["left"]
    assert (gone["text"], gone["why"]) == (f"Lions · {who}", "withdrawn")
    # That this player leaves the team is asked, with what the file says as the suggestion.
    (question,) = result["questions"]
    assert (question["kind"], question["about"]["names"]) == ("withdrawn", [who])
    assert (question["suggest"], question["needed"]) == ("out", True)
    stay = {"Asha One", "Bina Two", "Hema Seven"} - {who}
    assert on_site(entered)[-1] == f"Rope · Men · Lions: {', '.join(sorted(stay))}"
    assert (new(check(entered, excel(STATE, *rows))), result["counts"]["left"]) == ({}, 1)
    undo_import(entered, UUID(result["import_id"]), actor=None)
    assert on_site(entered)[-1] == "Rope · Men · Lions: Asha One, Bina Two"


def test_a_short_correction_about_one_player_is_not_about_the_team(entered: Festival) -> None:
    """All lines of the file say "withdrawn", but the team has more players than these."""
    text = "# Rope\n## Men\n### Lions\n- Bina  two | Status: Withdrawn\n"
    result = bring(entered, text)
    assert asked(result) == ["withdrawn"]
    assert on_site(entered)[-1] == "Rope · Men · Lions: Asha One"
    # Somebody else decides that the player stays.
    enter(group(entered, "Rope", "Men"), card("Hema Seven"), card("Indu Eight"), name="Tigers")
    result = bring(
        entered,
        text.replace("Bina  two", "Hema Sevan").replace("Lions", "Tigers"),
        {"withdrawn": "keep"},
    )
    assert (result["import_id"], asked(result)) == (None, ["withdrawn"])
    assert on_site(entered)[-1] == "Rope · Men · Tigers: Hema Seven, Indu Eight"


def test_a_team_withdraws_when_all_its_lines_say_so(entered: Festival) -> None:
    rows = [["Rope", "Men", "Lions", n, None, "Withdrawn"] for n in ("Asha One", "Bina Two")]
    shown = check(entered, excel(STATE, *rows))
    (team,) = shown["games"][0]["groups"][0]["teams"]
    assert team["changes"] == [{"what": "status", "was": "Digitized", "will": "Withdrawn"}]
    assert {"code": "goes_out", "value": "Withdrawn"} in team["notes"]
    bring(entered, excel(STATE, *rows))
    assert ("Lions", "WITHDRAWN", "", "") in states(entered)


def test_who_withdrew_and_is_in_the_list_again_plays_again(entered: Festival) -> None:
    """The same name in the same group is the same person: nobody is asked who it is."""
    before = on_site(entered)
    EventRegistration.objects.update(status="WITHDRAWN")
    TeamMember.objects.filter(member__full_name="Bina Two").delete()
    rows = [
        ["Rope", "Men", "Lions", "Asha One", None],
        ["Rope", "Men", "Lions", "Bina Two", None],
        ["Board", "Singles", None, "Dev Four", None],
        ["Board", "Pairs", None, "Esha Five", "Gita Six"],
    ]
    out = excel(STATE[:6], *[[*r, "Withdrawn"] for r in rows if r[3] != "Bina Two"])
    assert (asked(check(entered, out)), new(check(entered, out))) == ([], {})
    shown = check(entered, excel(STATE[:5], *rows))
    # Bina Two is in no entry any more: only then somebody has to say who that is.
    assert [q["about"]["name"] for q in shown["questions"]] == ["Bina Two"]
    # Somebody took them out on the site, and the list may be older than that: it is named.
    shown_things = [
        t for g in shown["games"] for p in g["groups"] for t in [*p["teams"], *p["entries"]]
    ]
    assert ["back_again" in [n["code"] for n in t["notes"]] for t in shown_things] == [True] * 3
    bring(entered, excel(STATE[:5], *rows))
    assert on_site(entered) == before
    assert MemberProfile.objects.count() == 5


@pytest.mark.parametrize(
    ("one", "other", "noted"),
    [
        ("Withdrawn", None, None),
        (None, "Withdrawn", None),
        ("Withdrawn", "Withdrawn", None),
        ("Withdrawn", "Entered", "said_twice"),
        ("Entered", "Withdrawn", "said_twice"),
        ("sleeping", "Withdrawn", "not_understood"),
    ],
)
def test_what_a_line_says_about_one_of_a_pair_holds_for_both(
    entered: Festival, one: str | None, other: str | None, noted: str | None
) -> None:
    """Every second upload of such a list brought the pair back."""
    rows = excel(
        STATE[:6],
        ["Board", "Pairs", None, "Esha Five", "Gita Six", one],
        ["Board", "Pairs", None, "Gita Six", "Esha Five", other],
    )
    result = bring(entered, rows)
    assert ("Esha Five & Gita Six", "WITHDRAWN", "", "") in states(entered)
    assert notes(result) == {"goes_out", *([noted] if noted else [])}
    assert new(check(entered, rows)) == {}
    bring(entered, rows)
    assert ("Esha Five & Gita Six", "WITHDRAWN", "", "") in states(entered)


def test_a_list_from_the_evening_before_takes_no_check_in_back(entered: Festival) -> None:
    """In the staff list every line says "Digitized"."""
    old = comma_text(entries(entered, staff=True))
    EventRegistration.objects.update(status="CHECKED_IN")
    result = bring(entered, old, name="list.csv")
    assert (result["import_id"], new(result), asked(result)) == (None, {}, [])
    assert {state for _, state, _, _ in states(entered)} == {"CHECKED_IN"}
    # Who withdraws after the check-in is out all the same.
    bring(entered, "# Board\n## Singles\n- Dev Four | Status: Withdrawn\n")
    assert ("Dev Four", "WITHDRAWN", "", "") in [(n, s, t, "") for n, s, t, _ in states(entered)]


def test_the_line_of_a_team_counts_more_than_those_of_its_players(entered: Festival) -> None:
    rows = [["Rope", "Men", "Lions", n, None, "Withdrawn"] for n in ("Asha One", "Bina Two")]
    own = ["Rope", "Men", "Lions", None, None, "Entered"]
    result = bring(entered, excel(STATE[:6], own, *rows), {"withdrawn": "keep"})
    assert (asked(result), left(result)) == (["withdrawn"], [(3, "withdrawn"), (4, "withdrawn")])
    assert ("Lions", "REGISTERED", "", "") in states(entered)


def test_the_old_way_in_keeps_a_pair_out_as_well(entered: Festival) -> None:
    head = ["Activity", "Category", "Player name", "Partner name", "Status"]
    rows = excel(head, ["Board", "Pairs", "Esha Five", "Gita Six", "Withdrawn"])
    for _ in range(2):
        file = ("list.xlsx", rows)
        registration_excel.commit_festival_registration_import(entered, file, actor=None)
        assert ("Esha Five & Gita Six", "WITHDRAWN", "", "") in states(entered)


def test_who_does_not_play_from_the_beginning_is_named() -> None:
    """Else the page counts them as new, and the numbers of the event do not agree."""
    empty = made_up_event("empty")
    rows = excel(
        STATE[:6],
        ["Rope", "Men", "Lions", "Asha One", None, "Withdrawn"],
        ["Rope", "Men", "Lions", "Bina Two", None, "Withdrawn"],
        ["Rope", "Men", "Tigers", "Hema Seven", None, None],
        ["Board", "Pairs", None, "Esha Five", "Gita Six", "Withdrawn"],
        ["Dance", "Solo", None, "Dev Four", None, "Disqualified"],
        ["Dance", "Solo", None, "Indu Eight", None, "Entered"],
    )
    result = bring(empty, rows)
    out = {
        t["name"]: [n["value"] for n in t["notes"] if n["code"] == "is_out"]
        for g in result["games"]
        for p in g["groups"]
        for t in [*p["teams"], *p["entries"]]
    }
    assert out == {
        "Lions": ["Withdrawn"],
        "Tigers": [],
        "Esha Five": ["Withdrawn"],
        "Dev Four": ["Disqualified"],
        "Indu Eight": [],
    }
    assert new(check(empty, rows)) == {}


def test_what_changes_about_an_entry_is_shown_and_can_be_taken_back(entered: Festival) -> None:
    before = states(entered)
    rows = excel(
        STATE,
        ["Rope", "Men", "Lions", "Asha One", None, None, "Harvest", "two mats"],
        ["Rope", "Men", "Lions", "Bina Two", None, None, "Harvest", "a rope"],
        ["Board", "Singles", None, "Dev Four", None, "Withdrawn", None, "call 98250 00009"],
        ["Board", "Pairs", None, "Esha Five", "Gita Six", None, "Two rivers", "a lamp"],
        ["Board", "Pairs", None, "Gita Six", "Esha Five", None, "Two rivers", None],
    )
    shown = check(entered, rows)
    things = {
        t["name"]: (t["status"], [c["what"] for c in t["changes"]], {n["code"] for n in t["notes"]})
        for g in shown["games"]
        for p in g["groups"]
        for t in [*p["teams"], *p["entries"]]
    }
    assert things == {
        "Lions": ("changed", ["title", "notes"], {"team_short"}),
        "Dev Four": ("changed", ["status", "notes"], {"goes_out"}),
        "Esha Five": ("changed", ["title", "notes"], set()),
    }
    result = bring(entered, rows)
    assert states(entered) == [
        ("Dev Four", "WITHDRAWN", "", "call 98250 00009"),
        ("Esha Five & Gita Six", "REGISTERED", "Two rivers", "a lamp"),
        ("Lions", "REGISTERED", "Harvest", "two mats; a rope"),
    ]
    assert new(check(entered, rows)) == {}
    # Nobody but staff sees a note: not one word of it stands in the log.
    log = str(RegistrationImport.objects.get().more)
    assert not [w for w in ("mats", "98250", "lamp", "3 pm") if w in log] and "Two rivers" in log
    (row,) = past_imports(entered)
    assert row["changed"] == 3
    done = undo_import(entered, UUID(result["import_id"]), actor=None)
    # The note that stood there before is gone for good, and that is said.
    assert [(k["name"], k["reason"]) for k in done["kept"]] == [("Dev Four", "note")]
    assert states(entered) == [
        ("Dev Four", "REGISTERED", "", "call 98250 00009") if e[0] == "Dev Four" else e
        for e in before
    ]


def test_a_status_that_nobody_knows_is_named(entered: Festival) -> None:
    said = {"code": "not_understood", "what": "status", "value": "Paid"}
    table = excel(STATE, ["Rope", "Men", "Lions", "Asha One", None, "Paid"])
    shown = check(entered, table)
    (team,) = shown["games"][0]["groups"][0]["teams"]
    assert said in team["players"][0]["notes"]
    below = check(entered, "# Rope\n## Men\n### Lions\nStatus: Paid\n- Asha One\n")
    assert said in below["games"][0]["groups"][0]["teams"][0]["notes"]
