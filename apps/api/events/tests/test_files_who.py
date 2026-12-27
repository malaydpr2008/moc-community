"""Spec 076: several lines of a file with one name. Are they one person, and what is said when they
do not agree? Nothing goes away without a word."""

from __future__ import annotations

from typing import Any

import pytest

from accounts.models import MemberProfile
from accounts.services.person_numbers import person_number
from events.models import EventRegistration, Festival
from events.services.files.bring import save_file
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
    source,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def fest() -> Festival:
    fest = made_up_event(max_sports_per_person=9)
    game(fest, "Rope", ("Men", "TEAM", {"playing": 2}))
    game(fest, "Board", "Singles", ("Pairs", "DOUBLES", {}))
    game(fest, "Kites", "Everybody")
    game(fest, "Net", "Open")
    return fest


def _lines(result: dict[str, Any]) -> list[tuple[str, list[dict[str, Any]]]]:
    """Everybody in the result, with what is said about them."""
    out = []
    for one in result["games"]:
        for part in one["groups"]:
            out += [(p["name"], p["notes"]) for t in part["teams"] for p in t["players"]]
            out += [(e["name"], e["notes"]) for e in part["entries"]]
    return out


def _cards() -> list[tuple[str, int | None, str]]:
    rows = MemberProfile.objects.filter(deleted_at=None).order_by("created_at")
    return list(rows.values_list("village_unit", "approx_age", "father_or_spouse_name"))


def _save(fest: Festival, text: str, answers: dict[str, str]) -> dict[str, Any]:
    """With exactly these answers: nothing is open any more."""
    seal = check(fest, text, answers)["seal"]
    return save_file(fest, source(text), actor=None, answers=answers, seal=seal, lang="en")


def _again(fest: Festival, text: str, result: dict[str, Any], **more: Any) -> None:
    """The same file with the same answers changes nothing."""
    said = {q["id"]: q["answer"] for q in result["questions"]}
    after = check(fest, text, said, **more)
    assert new(after) == {}, (after["questions"], after["games"])


# --- One person or several? ----------------------------------------------------------------------


THREE = (
    "# Board\n## Singles\n- Same Name\n# Kites\n## Everybody\n- Same Name (Rampur)\n"
    "# Net\n## Open\n- Same Name (Sitapur)\n"
)


def _choices(question: dict[str, Any]) -> dict[str, str]:
    """What stands beside each choice, and what it is in an answer."""
    return {c["note"]: c["value"] for c in question["choices"]}


def _villages(fest: Festival, *games: str) -> list[str]:
    """Where the one player of each game comes from."""
    rows = EventRegistration.objects.filter(category__module__festival=fest)
    found = dict(rows.values_list("category__module__name", "member__village_unit"))
    return [found[name] for name in games]


def test_a_line_that_says_less_is_the_same_person(fest: Festival) -> None:
    text = "# Board\n## Singles\n- Same Name\n# Kites\n## Everybody\n- Same Name (Rampur)\n"
    (question,) = check(fest, text)["questions"]
    assert question["suggest"] == "one" and "differs" not in question["about"]
    _again(fest, text, bring(fest, text))
    assert _cards() == [("Rampur", None, "")]


@pytest.mark.parametrize("village, cards", [("Rampur", 2), ("Sitapur", 2), ("", 3)])
def test_two_villages_are_two_people_and_a_line_without_one_is_asked(
    fest: Festival, village: str, cards: int
) -> None:
    (question,) = check(fest, THREE)["questions"]
    choices = _choices(question)
    assert list(choices) == ["Rampur", "Sitapur", ""] and choices[""] == "new"
    assert (question["suggest"], question["about"]["places"]) == ("", ["Board · Singles"])
    result = bring(fest, THREE, {"person": choices[village]})
    assert _villages(fest, "Board", "Kites", "Net") == [village, "Rampur", "Sitapur"]
    assert len(_cards()) == cards
    _again(fest, THREE, result)


def test_people_who_were_told_apart_are_separate_choices(fest: Festival) -> None:
    """Two lines that can be one person, one that cannot, and one that could be each of them."""
    text = (
        "# Board\n## Singles\n- Same Name (Rampur)\n# Kites\n## Everybody\n"
        "- Same Name | Father: Ram\n# Net\n## Open\n- Same Name (Sitapur) | Father: Mohan\n"
        "# Rope\n## Men\n### Lions\n- Same Name\n- Bina Two\n"
    )
    one, which = check(fest, text)["questions"]
    assert one["about"]["places"] == ["Board · Singles", "Kites · Everybody"]
    assert one["suggest"] == "one"
    assert list(_choices(which)) == ["Rampur", "Sitapur", ""]
    # Two people after all: each of them can be meant.
    answers = {one["id"]: "apart", which["id"]: _choices(which)["Rampur"]}
    one, which = check(fest, text, answers)["questions"]
    assert list(_choices(which)) == ["Rampur", "Ram", "Sitapur · Mohan", ""]
    assert (one["answer"], which["answer"]) == ("apart", _choices(which)["Rampur"])
    answers[which["id"]] = _choices(which)["Ram"]
    _save(fest, text, answers)
    assert _villages(fest, "Board", "Kites", "Net") == ["Rampur", "", "Sitapur"]
    kites = group(fest, "Kites", "Everybody").registrations.get()
    assert kites.member.father_or_spouse_name == "Ram"
    assert kites.member.team_memberships.get().team.name == "Lions"
    assert len(_cards()) == 4
    assert new(check(fest, text, answers)) == {}


def test_two_people_with_two_lines_each_stay_two(fest: Festival) -> None:
    """Both questions are answered with "one person". That does not make one of all four lines."""
    text = (
        "# Board\n## Singles\n- Same Name (Rampur) | Gender: M\n"
        "# Net\n## Open\n- Same Name (Sitapur) | Gender: F\n"
        "# Kites\n## Everybody\n- Same Name | Father: Ram | Gender: M\n"
        "# Rope\n## Men\n### Lions\n- Same Name | Father: Mohan | Gender: F\n- Bina Two\n"
    )
    questions = check(fest, text)["questions"]
    assert [q["suggest"] for q in questions] == ["one", "one"]
    assert {q["about"]["differs"] for q in questions} == {"Rampur", "Sitapur"}
    _again(fest, text, bring(fest, text))
    assert sorted((v, father) for v, _, father in _cards()) == [
        ("", ""),
        ("Rampur", "Ram"),
        ("Sitapur", "Mohan"),
    ]


def test_what_is_written_beside_a_name_tells_it_from_all_others(fest: Festival) -> None:
    """The village alone does not do it when two of three come from there."""
    text = (
        "# Board\n## Singles\n- Same Name (Rampur) | Father: Ram\n"
        "- Same Name (Rampur) | Father: Mohan\n- Same Name (Sitapur)\n"
        "# Kites\n## Everybody\n- Same Name\n"
    )
    (question,) = check(fest, text)["questions"]
    assert list(_choices(question)) == ["Rampur · Ram", "Rampur · Mohan", "Sitapur", ""]


@pytest.mark.parametrize("ages, suggest", [((26, 62), "apart"), ((34, 35), "one")])
def test_ages_that_do_not_fit_are_asked(
    fest: Festival, ages: tuple[int, int], suggest: str
) -> None:
    """A grandson with the name of his grandfather. One year more or less is the same person."""
    one, two = ages
    text = (
        f"# Board\n## Singles\n- Same Name | Age: {one}\n# Net\n## Open\n- Same Name | Age: {two}\n"
    )
    (question,) = check(fest, text)["questions"]
    assert (question["kind"], question["suggest"]) == ("person", suggest)
    assert question["about"].get("differs") == ("26, 62" if suggest == "apart" else None)


def test_one_person_twice_in_a_group_becomes_one_line(fest: Festival) -> None:
    text = (
        "# Board\n## Singles\n- Same Name | Age: 26 | Title: Song 1 | Notes: Early\n"
        "- Same Name | Age: 62 | Title: Song 2 | Notes: Late\n"
    )
    result = bring(fest, text, {"person": "one"})
    assert new(result) == {"entries_new": 1}
    ((_, said),) = _lines(result)
    assert said == [
        {"code": "two_details", "what": "age"},
        {"code": "said_twice", "what": "title", "value": "Song 2"},
    ]
    entry = EventRegistration.objects.get()
    assert (entry.performance_title, entry.notes) == ("Song 1", "Early; Late")
    assert _cards() == [("", 26, "")]
    _asked_once_more(fest, text)
    # Two people: both of them play.
    other = made_up_event("other")
    game(other, "Board", "Singles")
    assert new(bring(other, text, {"person": "apart"})) == {"entries_new": 2}


def test_one_person_twice_in_a_team_becomes_one_player(fest: Festival) -> None:
    text = (
        "# Rope\n## Men\n### Lions\n- Same Name | Age: 26\n- Same Name (C) | Age: 62\n- Bina Two\n"
    )
    result = bring(fest, text, {"person": "one"})
    assert new(result) == {"teams_new": 1, "players_new": 2}
    assert on_site(fest) == ["Rope · Men · Lions: Bina Two, Same Name*"]
    assert "listed_twice" in notes(result)
    _asked_once_more(fest, text)


def _asked_once_more(fest: Festival, text: str) -> None:
    """The list has two ages still, and now the site knows one of them. Nobody new is made without
    a word; when it is the person who is there, nothing changes."""
    (question,) = check(fest, text)["questions"]
    assert (question["suggest"], question["about"]["differs"]) == ("new", "62")
    known = question["choices"][0]["value"]
    assert new(check(fest, text, {question["id"]: known})) == {}


def test_two_people_of_one_name_are_told_apart_by_their_age(fest: Festival) -> None:
    """Both are in the same group and in the same team by now. A line finds the one whose age it
    says, also when that one does not take part any more, and nothing is asked again."""
    text = (
        "# Board\n## Singles\n- Same Name\n- Same Name | Village: Rampur | Age: 40\n"
        "- Same Name | Age: 27 | Status: Withdrawn\n"
        "# Rope\n## Men\n### Lions\n- Same Name | Age: 63\n- Same Name | Age: 12\n- Bina Two\n"
    )
    result = bring(fest, text, {"person": "apart"})
    singles = group(fest, "Board", "Singles").registrations
    states = dict(singles.values_list("member__approx_age", "status"))
    assert states == {40: "REGISTERED", 27: "WITHDRAWN"}
    after = check(fest, text)
    assert (new(after), after["questions"]) == ({}, [])
    assert new(result) and "listed_twice" in notes(after)
    # Without the age it is whoever takes part.
    after = check(fest, "# Board\n## Singles\n- Same Name | Notes: Early\n")
    ((name, _),) = _lines(after)
    assert (name, new(after), after["questions"]) == ("Same Name", {"entries_changed": 1}, [])


def test_what_lines_about_one_person_do_not_agree_about_is_named(fest: Festival) -> None:
    """The same mobile number: surely one person. The first line counts, also when details of the
    file replace those of the site."""
    text = (
        "# Board\n## Singles\n- Same Name | Mobile: 9825000001 | Father: Ram\n"
        "# Kites\n## Everybody\n"
        "- Same Name | Mobile: 9825000001 | Father: Mohan | Village: Rampur\n"
        "# Net\n## Open\n- Same Name | Mobile: 9825000001 | Village: Sitapur | Age: 33\n"
    )
    result = bring(fest, text)
    assert [n for _, n in _lines(result)] == [
        [],
        [{"code": "two_details", "what": "father_or_spouse_name"}],
        [{"code": "two_details", "what": "village_unit"}],
    ]
    assert _cards() == [("Rampur", 33, "Ram")]
    _again(fest, text, result)

    MemberProfile.objects.update(father_or_spouse_name="Hari", village_unit="Old Place")
    result = bring(fest, text, {"details": "take"})
    assert _cards() == [("Rampur", 33, "Ram")]
    _again(fest, text, result)


def test_no_value_of_a_private_detail_stands_in_a_note(fest: Festival) -> None:
    text = (
        "# Board\n## Singles\n"
        "- Same Name | Mobile: 9825000001 | Father: Ram | Email: a@example.org\n"
        "# Net\n## Open\n- Same Name | Mobile: 9825000001 | Father: Mohan | Email: b@example.org\n"
    )
    said = [note for _, some in _lines(check(fest, text)) for note in some]
    assert {n["what"] for n in said} == {"father_or_spouse_name", "email"}
    assert "Mohan" not in str(said) and "example.org" not in str(said)


# --- Somebody of this name is on the site --------------------------------------------------------


def test_lines_with_two_villages_are_asked_about_one_by_one(fest: Festival) -> None:
    """The person of the site has no village yet. Only one of the two can be meant."""
    known = card("Same Name")
    text = "# Board\n## Singles\n- Same Name (Rampur)\n# Net\n## Open\n- Same Name (Sitapur)\n"
    result = check(fest, text)
    assert asked(result) == ["person", "person"]
    one, two = result["questions"]
    assert (one["about"]["differs"], two["about"]["differs"]) == ("Rampur", "Sitapur")
    # Who gets the card is not guessed. When one of them is somebody new, the other can be meant.
    assert (one["suggest"], two["suggest"]) == ("", "")
    for new_one, other in ((one, two), (two, one)):
        after = check(fest, text, {new_one["id"]: "new"})["questions"]
        assert {q["id"]: q["suggest"] for q in after}[other["id"]] == str(known.pk)
    # When one of them has the card, the other is a new person. That is said, not asked.
    for who in (one, two):
        after = check(fest, text, {who["id"]: str(known.pk)})
        assert [q["id"] for q in after["questions"]] == [who["id"]]
        assert "another_of_this_name" in notes(after)
    result = bring(fest, text, {"person": "new"})
    assert sorted(v for v, *_ in _cards()) == ["", "Rampur", "Sitapur"]
    _again(fest, text, result)


def test_one_card_does_not_go_to_two_villages(fest: Festival) -> None:
    """The person of the site stood in both groups before and was withdrawn. That says only that the
    name was there."""
    known = card("Same Name")
    singles, net = group(fest, "Board", "Singles"), group(fest, "Net", "Open")
    for where in (singles, net):
        enter(where, known, status="WITHDRAWN")
    text = "# Board\n## Singles\n- Same Name (Rampur)\n# Net\n## Open\n- Same Name (Sitapur)\n"
    one, _ = check(fest, text)["questions"]
    answers = {one["id"]: str(known.pk)}
    _save(fest, text, answers)
    taking_part = EventRegistration.objects.exclude(status="WITHDRAWN")
    assert taking_part.get(category=singles).member == known
    assert taking_part.get(category=net).member.village_unit == "Sitapur"
    known.refresh_from_db()
    assert known.village_unit == "Rampur"
    assert new(check(fest, text, answers)) == {}


def test_an_answer_is_not_for_somebody_from_another_village(fest: Festival) -> None:
    known = card("Same Name", village_unit="Rampur")
    text = "# Board\n## Singles\n- Same Name\n# Net\n## Open\n- Same Name (Sitapur)\n"
    (question,) = check(fest, text)["questions"]
    assert question["suggest"] == str(known.pk)
    result = bring(fest, text)
    singles, net = group(fest, "Board", "Singles"), group(fest, "Net", "Open")
    assert singles.registrations.get().member == known
    assert net.registrations.get().member.village_unit == "Sitapur"
    ((_, first), (_, second)) = _lines(result)
    said = {"code": "another_of_this_name", "value": f"Rampur · {person_number(known)}"}
    assert (first, second) == ([], [said])


# --- Pairs and teams -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "content",
    [
        "# Board\n## Pairs\n- Asha One & A\n- Bina Two & Player 2\n",
        excel(
            ["Game", "Group", "Player", "Partner"],
            ["Board", "Pairs", "Asha One", "A"],
            ["Board", "Pairs", "Bina Two", "-"],
        ),
    ],
    ids=["text", "table"],
)
def test_a_letter_in_place_of_a_partner_is_said(fest: Festival, content: str | bytes) -> None:
    result = bring(fest, content)
    assert on_site(fest) == ["Board · Pairs · Asha One ?", "Board · Pairs · Bina Two ?"]
    assert [n for _, n in _lines(result)] == [[{"code": "incomplete_pair"}]] * 2
    # Who is looking on purpose, or finds somebody further down, has nothing to correct.
    text = "# Board\n## Pairs\n- Chaya Three & TBD\n- Dev Four & A\n- Dev Four & Esha Five\n"
    assert "incomplete_pair" not in notes(check(fest, text))


def test_somebody_with_two_partners_is_left_out_by_name(fest: Festival) -> None:
    text = (
        "# Board\n## Pairs\n- Same Name | Age: 26 | Partner: Bina Two\n"
        "- Same Name | Age: 62 | Partner: Dev Four\n"
    )
    result = bring(fest, text, {"person": "one"})
    assert on_site(fest) == ["Board · Pairs · Bina Two & Same Name"]
    assert left(result) == [(4, "already_paired"), (4, "already_paired")]


def test_every_line_of_somebody_who_is_left_out_is_named(fest: Festival) -> None:
    """Bina has a partner on the site already. The line with her age is left out with the pair."""
    enter(group(fest, "Board", "Pairs"), card("Bina Two"), card("Lata Twelve"))
    text = "# Board\n## Pairs\n- Asha One & Bina Two\n- Bina Two | Age: 27 | Title: Song 5\n"
    result = bring(fest, text)
    assert left(result) == [(n, "already_paired") for n in (3, 3, 4)]
    assert on_site(fest) == ["Board · Pairs · Bina Two & Lata Twelve"]
    # So is the second line about a player of a team that stays out.
    text = "# Rope\n## Men\n### Lions\n- Asha One\n- Asha One | Age: 30\n- Dev Four\n"
    enter(group(fest, "Rope", "Men"), card("Asha One"), card("Dev Four"), name="Lionss")
    result = bring(fest, text, {"team": "leave"})
    assert left(result) == [(n, "by_you") for n in (3, 4, 5, 6)]


def test_a_status_that_is_only_beside_some_players_is_named(fest: Festival) -> None:
    text = (
        "# Rope\n## Men\n### Lions\n- Asha One | Status: Checked in\n- Bina Two | Status: Entered\n"
        "### Bears\nStatus: Withdrawn\n- Chaya Three | Status: Entered\n- Dev Four\n"
    )
    lions, bears = bring(fest, text)["games"][0]["groups"][0]["teams"]
    assert {"code": "said_twice", "what": "status", "value": "Checked in"} in lions["notes"]
    assert {"code": "said_twice", "what": "status", "value": "Entered"} in bears["notes"]
    states = dict(EventRegistration.objects.values_list("team__name", "status"))
    assert states == {"Lions": "REGISTERED", "Bears": "WITHDRAWN"}


@pytest.mark.parametrize(
    ("one", "other", "counts", "named"),
    [
        ("Digitized", "Checked in", "REGISTERED", "Checked in"),
        ("Checked in", "Digitized", "CHECKED_IN", "Digitized"),
        ("Checked in", "Withdrawn", "WITHDRAWN", "Checked in"),
        ("Withdrawn", "Checked in", "WITHDRAWN", "Checked in"),
        ("Disqualified", "Withdrawn", "DISQUALIFIED", "Withdrawn"),
    ],
)
def test_two_states_of_one_person_are_both_named(
    fest: Festival, one: str, other: str, counts: str, named: str
) -> None:
    text = f"# Board\n## Singles\n- Asha One | Status: {one}\n- Asha One | Status: {other}\n"
    (line,) = bring(fest, text)["games"][0]["groups"][0]["entries"]
    said = [n for n in line["notes"] if n["code"] == "said_twice"]
    assert said == [{"code": "said_twice", "what": "status", "value": named}]
    assert EventRegistration.objects.get().status == counts


def test_a_typed_name_has_one_place_only(fest: Festival) -> None:
    """Two people of the file share the name that somebody typed for one player."""
    enter(group(fest, "Rope", "Men"), "Same Name", card("Bina Two"), name="Lions")
    text = "# Rope\n## Men\n### Lions\n- Same Name (Rampur)\n- Same Name (Sitapur)\n- Bina Two\n"
    bring(fest, text)
    assert on_site(fest) == ["Rope · Men · Lions: Bina Two, Same Name, Same Name"]
    assert people() == ["Bina Two", "Same Name", "Same Name"]
    assert new(check(fest, text)) == {}
