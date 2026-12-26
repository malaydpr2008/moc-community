"""Spec 076: the lists of an event that has seen some days. Teams withdrew and came again, one is
disqualified, somebody who entered alone is in a pair now, and staff wrote longer texts."""

from __future__ import annotations

import pytest
from django.utils import timezone

from accounts.models import MemberProfile
from accounts.services.person_numbers import person_number
from events.models import ActivityModule, EventCategory, EventRegistration, Festival
from events.services.files import takeout, writing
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
KINDS = ["xlsx", "csv", "md"]
RULES = "- No shoes\n- No sticks\n\nWho comes late: one point less; two, when it rains | or snows"
RULES_HI = "- जूते नहीं\n\nदेर से आने पर एक अंक कम"
LONG_NOTE = "=two mats\n\n- a rope, a lamp\nStatus: call 98250 00009"
State = tuple[str, str, str, str, str]


@pytest.fixture
def lived() -> Festival:
    fest = made_up_event()
    team = ("TEAM", {"gender_filter": "MALE"})
    game(fest, "Rope", ("Men", *team), rules_summary=RULES, rules_summary_hi=RULES_HI)
    game(
        fest,
        "Board",
        ("Pairs", "DOUBLES", {}),
        ("Singles", "SOLO", {}),
        ("Boys & Girls", "SOLO", {}),
    )
    names = [
        "Asha One",
        "Bina Two",
        "Chaya Three",
        "Dev Four",
        "Esha Five",
        "Farah Six",
        "Gita Seven",
    ]
    asha, bina, chaya, dev, esha, farah, gita = (card(n) for n in names)
    chaya.village_unit = "Sitapur, North"
    chaya.save()
    men, pairs = group(fest, "Rope", "Men"), group(fest, "Board", "Pairs")
    page = team_page("Lions", "Rope")
    # "A" holds a place, and one player is only a name with a village.
    enter(men, asha, card("A"), "Old Player (Rampur)", name="Lions", page=page, hi="शेर")
    out = {"status": "WITHDRAWN", "performance_title": "Harvest, at night", "notes": LONG_NOTE}
    enter(men, bina, chaya, name="Bears", hi="शेर", **out)
    enter(men, dev, esha, name="Wolves", status="DISQUALIFIED")
    # This team went, and came again with others.
    enter(men, farah, name="Tigers", status="WITHDRAWN")
    enter(men, gita, dev, name="Tigers", notes=LONG_NOTE)
    # Asha entered alone and found Bina. Dev played with Esha, and plays with Chaya now.
    enter(pairs, asha, status="WITHDRAWN", needs_partner=True)
    enter(pairs, asha, bina)
    enter(pairs, dev, esha, status="DISQUALIFIED")
    enter(pairs, chaya, dev, performance_title="50% more")
    enter(pairs, farah, needs_partner=True, requested_partner_name="Lata, of Rampur")
    enter(group(fest, "Board", "Singles"), gita, status="WITHDRAWN", notes="- first\n- second")
    enter(group(fest, "Board", "Boys & Girls"), gita, status="CHECKED_IN")
    return fest


def _entries(fest: Festival, kind: str, lang: str = "en", **more: bool) -> bytes:
    table = takeout.entries(fest, staff=True, lang=lang, **more)
    if kind == "xlsx":
        return writing.excel(table, lang)
    return (
        writing.comma_text(table, lang) if kind == "csv" else writing.headed_text(table, fest, lang)
    )


def _games(fest: Festival, kind: str) -> bytes:
    table = takeout.games(fest)
    if kind == "xlsx":
        return writing.excel(table)
    return writing.comma_text(table) if kind == "csv" else writing.headed_text(table, fest)


def _states(fest: Festival) -> list[State]:
    return sorted(
        (e.category.name, e.display_name, e.status, e.performance_title, e.notes)
        for e in EventRegistration.objects.filter(category__module__festival=fest)
    )


def _wishes(fest: Festival) -> list[tuple[str, str]]:
    found = EventRegistration.objects.filter(category__module__festival=fest, needs_partner=True)
    return sorted(
        (e.display_name, e.requested_partner_name) for e in found if e.status in takeout.ACTIVE
    )


@pytest.mark.parametrize("lang", ["en", "hi"])
@pytest.mark.parametrize("hindi", [False, True])
@pytest.mark.parametrize("kind", KINDS)
def test_the_staff_list_uploaded_again_changes_nothing(
    lived: Festival, kind: str, hindi: bool, lang: str
) -> None:
    before = on_site(lived), _states(lived), _wishes(lived)
    content = _entries(lived, kind, lang, hindi=hindi)
    result = bring(lived, content, name=f"list.{kind}", lang=lang)
    assert (asked(result), new(result), left(result)) == ([], {}, [])
    assert result["import_id"] is None
    assert (on_site(lived), _states(lived), _wishes(lived)) == before


@pytest.mark.parametrize("kind", KINDS)
def test_the_list_makes_the_same_entries_somewhere_else(lived: Festival, kind: str) -> None:
    other = made_up_event("other")
    bring(other, _games(lived, kind), name=f"games.{kind}")
    assert [
        g.name
        for g in EventCategory.objects.filter(module__festival=other, entry_type="SOLO").order_by(
            "created_at"
        )
    ] == ["Singles", "Boys & Girls"]
    (rope,) = ActivityModule.objects.filter(festival=other, name="Rope")
    assert (rope.rules_summary, rope.rules_summary_hi) == (RULES, RULES_HI)
    result = bring(other, _entries(lived, kind, hindi=True), name=f"list.{kind}")
    # Letters are nobody in another event.
    assert left(result) == [(left(result)[0][0], "stand_in")]
    # An entry for which a newer one speaks stays behind: the first of Asha, the first Tigers.
    # Of the old pair only Esha is left: Dev plays with somebody else.
    gone = [("Pairs", "Asha One", "WITHDRAWN", "", ""), ("Men", "Tigers", "WITHDRAWN", "", "")]
    here = [e for e in _states(lived) if e not in gone]
    here[here.index(("Pairs", "Dev Four & Esha Five", "DISQUALIFIED", "", ""))] = (
        "Pairs",
        "Esha Five",
        "DISQUALIFIED",
        "",
        "",
    )
    assert _states(other) == sorted(here)
    assert _wishes(other) == _wishes(lived)
    # A name with a village gets both.
    assert MemberProfile.objects.get(full_name="Old Player").village_unit == "Rampur"


@pytest.mark.parametrize("kind", KINDS)
def test_the_games_uploaded_again_keep_their_rules(lived: Festival, kind: str) -> None:
    result = bring(lived, _games(lived, kind), name=f"games.{kind}")
    assert (asked(result), new(result), left(result)) == ([], {}, [])
    (rope,) = ActivityModule.objects.filter(name="Rope")
    assert (rope.rules_summary, rope.rules_summary_hi) == (RULES, RULES_HI)


def test_a_disqualified_team_stays_out_until_the_file_says_otherwise(lived: Festival) -> None:
    head = ["Game", "Group", "Team", "Player", "Status"]
    rows = [["Rope", "Men", "Wolves", n] for n in ("Dev Four", "Esha Five")]
    result = bring(lived, excel(head, *rows))
    wolves = EventRegistration.objects.get(team__name="Wolves")
    assert (wolves.status, new(result), result["import_id"]) == ("DISQUALIFIED", {}, None)
    assert {"stays_out"} <= notes(result) and "back_again" not in notes(result)
    result = bring(lived, excel(head, *[[*r, "Entered"] for r in rows]))
    wolves.refresh_from_db()
    assert (wolves.status, "back_again" in notes(result)) == ("REGISTERED", True)
    assert EventRegistration.objects.filter(team__name="Wolves").count() == 1


def test_one_person_who_was_disqualified_stays_out_too(lived: Festival) -> None:
    gita = EventRegistration.objects.get(category__name="Singles", member__full_name="Gita Seven")
    gita.status = "DISQUALIFIED"
    gita.save()
    head = ["Game", "Group", "Player", "Status"]
    result = bring(lived, excel(head, ["Board", "Singles", "Gita Seven"]))
    gita.refresh_from_db()
    assert (gita.status, new(result), notes(result)) == ("DISQUALIFIED", {}, {"stays_out"})
    bring(lived, excel(head, ["Board", "Singles", "Gita Seven", "Entered"]))
    gita.refresh_from_db()
    assert gita.status == "REGISTERED"


@pytest.mark.parametrize("words", [("Entered", "Withdrawn"), ("Withdrawn", "Entered")])
def test_one_person_with_two_states_is_out(lived: Festival, words: tuple[str, str]) -> None:
    """As with the two of a pair: who does not play any more counts, and it is said."""
    head = ["Game", "Group", "Player", "Status"]
    result = bring(lived, excel(head, *[["Board", "Singles", "Hema Eight", w] for w in words]))
    hema = EventRegistration.objects.get(member__full_name="Hema Eight")
    said = {"said_twice", "listed_twice", "is_out"}
    assert (hema.status, notes(result)) == ("WITHDRAWN", said)


# --- A wished partner ----------------------------------------------------------------------------

WISH = ["Game", "Group", "Player", "Partner", "Wished partner"]


def test_a_wish_for_a_partner_makes_no_pair(lived: Festival) -> None:
    pairs = group(lived, "Board", "Pairs")
    hema, indu = card("Hema Eight"), card("Indu Nine")
    enter(pairs, hema, needs_partner=True)
    enter(pairs, indu, needs_partner=True)
    rows = excel(WISH, ["Board", "Pairs", "Hema Eight", "Looking for a partner", "Indu Nine"])
    shown = check(lived, rows)
    (row,) = shown["games"][0]["groups"][0]["entries"]
    assert (row["status"], row["looking"], row["partner"]) == ("changed", True, "")
    assert row["changes"] == [{"what": "wished_partner", "was": "", "will": "Indu Nine"}]
    bring(lived, rows)
    assert ("Hema Eight", "Indu Nine") in _wishes(lived)
    assert EventRegistration.objects.filter(
        category=pairs, member=indu, needs_partner=True
    ).exists()
    assert new(check(lived, rows)) == {}


def test_a_wish_can_stand_in_a_list_with_headings(lived: Festival) -> None:
    result = bring(lived, "# Board\n## Pairs\n- Hema Eight | Wished partner: Indu Nine\n")
    assert (left(result), notes(result)) == ([], {"not_in_file"})
    assert ("Hema Eight", "Indu Nine") in _wishes(lived)
    # Nobody gets an entry because somebody else wishes it.
    assert "Indu Nine" not in people()


def test_a_wish_is_only_for_who_plays_in_a_pair_and_has_none(lived: Festival) -> None:
    rows = [
        ["Board", "Pairs", "Hema Eight", "Indu Nine", "Asha One"],
        ["Board", "Singles", "Jaya Ten", None, "Asha One"],
    ]
    result = bring(lived, excel(WISH, *rows))
    said = {
        e["name"]: [n["what"] for n in e["notes"] if n["code"] == "not_possible"]
        for g in result["games"]
        for p in g["groups"]
        for e in p["entries"]
    }
    assert said == {"Hema Eight": ["wished_partner"], "Jaya Ten": ["wished_partner"]}
    assert not EventRegistration.objects.filter(requested_partner_name="Asha One").exists()


def test_a_wish_is_not_in_the_list_for_everybody(lived: Festival) -> None:
    table = takeout.entries(lived, staff=False)
    text = writing.comma_text(table).decode()
    assert "Lata" not in text and "Wished" not in text
    assert "Lata" in writing.comma_text(takeout.entries(lived, staff=True)).decode()


# --- What a list says and does not say -----------------------------------------------------------


def test_an_old_entry_does_not_stand_beside_the_new_one(lived: Festival) -> None:
    """Else the list says of somebody who plays that they do not, and takes them out."""
    rows = takeout.entries(lived, staff=True).rows
    lines = {
        (
            r["group"],
            r.get("team", ""),
            r.get("full_name"),
            r["partner"] if "partner" in r else "",
            r["status"],
        )
        for r in rows
    }
    assert ("Pairs", "", "Asha One", "", "Withdrawn") not in lines
    assert ("Pairs", "", "Asha One", "Bina Two", "Digitized") in lines
    assert ("Men", "Tigers", "Farah Six", "", "Withdrawn") not in lines
    # Dev plays with somebody else. Esha is out, and only this line says so.
    assert ("Pairs", "", "Esha Five", "", "Disqualified") in lines
    # A team of the same name in Hindi is another team.
    assert {("Men", "Bears", n, "", "Withdrawn") for n in ("Bina Two", "Chaya Three")} <= lines


def test_a_team_brings_its_letters_along(lived: Festival) -> None:
    """A letter that holds a place stays when the file names it, and goes when names come."""
    head = ["Game", "Group", "Team", "Player"]
    rows = [["Rope", "Men", "Lions", n] for n in ("Asha One", "A", "Old Player (Rampur)")]
    result = bring(lived, excel(head, *rows))
    assert (asked(result), new(result), left(result), result["import_id"]) == ([], {}, [], None)
    rows[1][3] = "Hema Eight"
    result = bring(lived, excel(head, *rows))
    assert "letters_go" in notes(result)
    assert "Rope · Men · Lions: Asha One, Hema Eight, Old Player (Rampur)" in on_site(lived)


def test_who_plays_in_the_team_counts_before_who_once_did(lived: Festival) -> None:
    """Three people with one name and nothing else to tell them apart: two play in two teams, and
    the third was in the squad of one of these teams, long ago."""
    men = group(lived, "Rope", "Men")
    here, there, once = (card("Same Name") for _ in range(3))
    page = team_page("Eagles", "Rope", once)
    page.players.update(left_at=timezone.now())
    enter(men, here, card("Hema Eight"), name="Eagles", page=page)
    enter(men, there, name="Hawks")
    for staff in (False, True):
        text = writing.headed_text(takeout.entries(lived, staff=staff), lived)
        result = check(lived, text)
        assert (asked(result), new(result), left(result)) == ([], {}, [])
    # When nobody of this name plays in the team now, its page says who is meant.
    entry = men.registrations.get(team__name="Eagles")
    entry.team.members.filter(member=here).delete()
    text = "Rope\nMen\nEagles: Same Name, Hema Eight"
    bring(lived, text)
    assert set(entry.team.members.values_list("member", flat=True)) >= {here.pk}
    assert not entry.team.members.filter(member__in=[there, once]).exists()


def test_two_of_one_name_in_the_squad_are_asked_about(lived: Festival) -> None:
    men = group(lived, "Rope", "Men")
    page = team_page("Eagles", "Rope", card("Same Name"), card("Same Name"))
    enter(men, card("Hema Eight"), name="Eagles", page=page)
    result = check(lived, "Rope\nMen\nEagles: Same Name, Hema Eight")
    (question,) = result["questions"]
    assert (question["kind"], question["suggest"]) == ("person", "")


@pytest.mark.parametrize("village", ["", "Rampur"])
def test_two_people_of_one_name_in_the_same_group(lived: Festival, village: str) -> None:
    """One of them is in a pair, the other looks for a partner. Only the number tells it."""
    pairs = group(lived, "Board", "Pairs")
    one, two = card("Same Name"), card("Same Name", village_unit=village)
    enter(pairs, one, card("Hema Eight"))
    enter(pairs, two, needs_partner=True)
    for kind in KINDS:
        for staff in (False, True):
            table = takeout.entries(lived, staff=staff)
            text = writing.headed_text(table, lived)
            content = {
                "xlsx": writing.excel(table),
                "csv": writing.comma_text(table),
                "md": text,
            }[kind]
            result = check(lived, content, name=f"list.{kind}")
            assert (asked(result), new(result), left(result)) == ([], {}, []), (kind, staff)
    # Whoever writes the pair by hand means the pair that is there.
    result = check(lived, "Board\nPairs\n1. Hema Eight & Same Name")
    assert (asked(result), new(result), left(result)) == ([], {}, [])


def test_the_list_for_everybody_numbers_only_who_shares_a_name(lived: Festival) -> None:
    one, two = card("Same Name", phone="+919825000001"), card("Same Name", village_unit="Rampur")
    enter(group(lived, "Board", "Singles"), one)
    enter(group(lived, "Board", "Boys & Girls"), two)
    text = writing.headed_text(takeout.entries(lived, staff=False), lived).decode()
    assert f"- Same Name ({person_number(one)})\n" in text
    assert f"- Same Name ({person_number(two)}) (Rampur)\n" in text
    assert text.count("(P-") == 2
    assert "98250" not in text


# --- Two groups that could be one ----------------------------------------------------------------


def test_two_lines_of_a_list_of_games_are_two_groups() -> None:
    fest = made_up_event()
    head = ["Game", "Group", "Players", "For whom"]
    rows = [["Board", "Singles", "One person", "Anyone"], ["Board", "Open", "One person", "Anyone"]]
    bring(fest, excel(head, *rows))
    assert [g.name for g in EventCategory.objects.order_by("created_at")] == ["Singles", "Open"]


# "Mixed doubles" beside "Doubles" is written the same way as the second one.
@pytest.mark.parametrize("second", ["Boys & Girls", "Singles, men and women"])
def test_a_list_that_names_two_groups_does_not_mean_one(lived: Festival, second: str) -> None:
    head = ["Game", "Group", "Player"]
    game(lived, "Net", ("Singles", "SOLO", {}))
    rows = [["Net", "Singles", "Hema Eight"], ["Net", second, "Indu Nine"]]
    result = check(lived, excel(head, *rows))
    (question,) = result["questions"]
    assert (question["kind"], question["about"]["name"], question["suggest"]) == (
        "group",
        second,
        "new",
    )
