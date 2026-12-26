"""Spec 076: the files the site gives out. Uploaded again as they are, they change nothing."""

from __future__ import annotations

import io
from datetime import date

import pytest
from openpyxl import load_workbook

from core.filewords import label
from events.models import ActivityType, EventRegistration, Festival
from events.services.files import takeout, writing
from events.tests.file_trials import (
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
    people,
    team_page,
)

pytestmark = pytest.mark.django_db
PRIVATE = {
    "9825000001",
    "98250 00001",
    "asha@example.org",
    "Father Name",
    "Home District",
    "1990",
    "PRIVATE-NOTE",
    "Song title",
}


@pytest.fixture
def fest() -> Festival:
    """Every kind of entry, with the names that make files difficult."""
    fest = made_up_event()
    game(
        fest,
        "Rope",
        ("Men", "TEAM", {"gender_filter": "MALE", "playing": 3, "squad_max": 6}),
        ("Women", "TEAM", {"gender_filter": "FEMALE", "name_hi": "महिला"}),
        name_hi="रस्सी",
        rules_summary="First rule.\nSecond rule: no shoes | no sticks.",
    )
    game(
        fest,
        "Board",
        ("Singles", "SOLO", {"max_participants": 32}),
        ("Pairs", "DOUBLES", {}),
        ("Under 18", "SOLO", {"age_max": 17, "registration_open": False}),
        template_type="SETS_POINTS",
        template_config={"best_of": 3, "points_to_win": 11},
    )
    game(
        fest,
        "Stage, evening",
        ("Everybody", "SOLO", {"format": "MANUAL"}),
        ("Acts", "GROUP", {"format": "MANUAL"}),
        kind="CULTURAL",
        template_type="JUDGE_RUBRIC",
    )
    game(fest, "Empty", kind="FUN", template_type="PARTICIPATION")
    asha = card(
        "Asha One",
        phone="+919825000001",
        full_name_hi="आशा एक",
        village_unit="Rampur",
        village_unit_hi="रामपुर",
        father_or_spouse_name="Father Name",
        date_of_birth=date(1990, 5, 6),
        gender="FEMALE",
        email="asha@example.org",
        district="Home District",
    )
    bina = card("Bina Two", village_unit="Sitapur (East)")
    chaya = card("छाया तीन", village_unit="Rampur")
    dev = card("Dev, Four", gender="MALE")
    esha = card("Esha Five")
    page = team_page("Lions", "Rope")
    men, women = group(fest, "Rope", "Men"), group(fest, "Rope", "Women")
    lions = enter(men, dev, esha, name="Lions", page=page, hi="शेर", notes="PRIVATE-NOTE")
    lions.team.captain_member = dev
    lions.team.save()
    keeper = lions.team.members.get(member=esha)
    keeper.roles = ["keeper"]
    keeper.save()
    enter(men, name="Tigers")
    enter(women, asha, bina, "Gita Only A Name", name="Team Roses,")
    singles, pairs = group(fest, "Board", "Singles"), group(fest, "Board", "Pairs")
    enter(singles, asha, notes="PRIVATE-NOTE")
    enter(singles, bina, status="WITHDRAWN")
    enter(singles, card("Esha Five", village_unit="Other Village"))
    enter(pairs, asha, bina)
    enter(pairs, chaya, "Hema Only A Name")
    enter(pairs, dev, needs_partner=True, requested_partner_name="Somebody Else")
    stage = group(fest, "Stage, evening", "Everybody")
    enter(stage, chaya, performance_title="Song title", status="CHECKED_IN")
    enter(group(fest, "Stage, evening", "Acts"), asha, chaya, name="Asha One, छाया तीन")
    return fest


def _file(fest: Festival, kind: str, table: takeout.Table, lang: str) -> bytes:
    if kind == "xlsx":
        return writing.excel(table, lang)
    if kind == "csv":
        return writing.comma_text(table, lang)
    return writing.headed_text(table, fest, lang)


@pytest.mark.parametrize("lang", ["en", "hi"])
@pytest.mark.parametrize("hindi", [False, True])
@pytest.mark.parametrize("staff", [False, True])
@pytest.mark.parametrize("kind", ["xlsx", "csv", "md"])
def test_a_list_of_entries_uploaded_again_changes_nothing(
    fest: Festival, kind: str, staff: bool, hindi: bool, lang: str
) -> None:
    before = on_site(fest), people()
    table = takeout.entries(fest, staff=staff, hindi=hindi, lang=lang)
    result = check(fest, _file(fest, kind, table, lang), name=f"list.{kind}", lang=lang)
    assert result["questions"] == []
    assert (new(result), left(result)) == ({}, [])
    saved = bring(fest, _file(fest, kind, table, lang), name=f"list.{kind}", lang=lang)
    assert saved["import_id"] is None
    assert (on_site(fest), people()) == before


@pytest.mark.parametrize("lang", ["en", "hi"])
@pytest.mark.parametrize("kind", ["xlsx", "csv", "md"])
def test_the_games_uploaded_again_change_nothing(fest: Festival, kind: str, lang: str) -> None:
    result = check(
        fest, _file(fest, kind, takeout.games(fest, lang=lang), lang), name=f"g.{kind}", lang=lang
    )
    assert result["questions"] == []
    assert (new(result), left(result), notes(result)) == ({}, [], set())
    assert (result["counts"]["games_same"], result["counts"]["groups_same"]) == (4, 7)


@pytest.mark.parametrize(
    "name, hindi",
    [
        ("Song / Dance", "गीत / नृत्य"),
        ("Under 12/14", "अंडर 12/14"),
        # The two can be told apart only when each has a line of its own.
        ("Race 100m/200m", "दौड़ 100m/200m"),
        ("Song / Dance", "गीत"),
        ("Yoga", "Yoga Hindi"),
    ],
)
def test_names_with_a_slash_keep_both_languages(name: str, hindi: str) -> None:
    fest = made_up_event()
    for one, label_, settings in (
        (name, "Men", {"name_hi": "पुरुष"}),
        ("Rope", name, {"name_hi": hindi}),
        ("Ball", "Women", {}),
    ):
        game(fest, one, (label_, "TEAM", {"playing": 2, **settings}))
    fest.modules.filter(name=name).update(name_hi=hindi)
    enter(group(fest, "Ball", "Women"), card("Asha One"), card("Bina Two"), name=name, hi=hindi)
    enter(group(fest, name, "Men"), card("Chaya Three"), card("Dev Four"), name="Lions")
    enter(group(fest, "Rope", name), card("Esha Five"), card("Farah Six"), name="Bears")
    for table in (takeout.entries(fest, staff=False, hindi=True), takeout.games(fest)):
        content = writing.headed_text(table, fest)
        result = check(fest, content, name="list.md")
        assert (new(result), result["questions"], left(result)) == ({}, [], [])
        # The same file in an event that has nothing yet.
        other = made_up_event(f"other-{Festival.objects.count()}")
        bring(other, content, name="list.md")
        assert _names(other, "modules") == _names(fest, "modules")
        assert _names(other, "groups") == _names(fest, "groups")
    assert _names(Festival.objects.get(slug="other-1"), "teams") == _names(fest, "teams")


FIRST = ("Asha", "Bina", "Chaya", "Dev", "Esha", "Farah", "Gita", "Hema", "Indu", "Jaya")


@pytest.fixture
def alike() -> Festival:
    """Groups with the names of games, games with those of groups, and teams with both."""
    for name in ("Rope", "Ball", "Song"):
        ActivityType.objects.create(name=name, slug=name.lower())
    fest, team = made_up_event(), {"playing": 2}
    game(fest, "Rope", ("Men", "TEAM", team), ("Ball", "TEAM", team), "Players")
    game(fest, "Stage", ("Rope", "SOLO", {"name_hi": "रस्सी"}), "Song solo", "Song / Act")
    game(fest, "Women", "Open", "Rope Women", name_hi="महिला")
    game(fest, "Rope - Men", "Under 14", "Final")
    n = 0
    for module in fest.modules.order_by("display_order"):
        for where in module.categories.order_by("created_at"):
            in_teams = where.entry_type == "TEAM"
            for name in ("Lions", "Ball", "Substitutes", "Women") if in_teams else ("",):
                enter(where, card(f"{FIRST[n % 10]} {('One', 'Two')[n // 10]}"), name=name)
                n += 1
    return fest


def test_a_heading_that_could_be_something_else_says_what_it_is(alike: Festival) -> None:
    text = writing.headed_text(takeout.entries(alike, staff=False, hindi=True), alike).decode()
    # The library knows the first game, so its teams stand where only teams can stand.
    teams = ["### Lions", "### Ball", "### Team: Substitutes", "### Women"]
    assert [line for line in text.splitlines() if line.startswith("#")] == [
        *("# Rope", "## Men", *teams, "## Group: Ball", *teams, "## Group: Players"),
        *("# Stage", "## Group: Rope / रस्सी", "## Group: Song solo", "## Group: Song / Act"),
        *("# Game: Women / महिला", "## Open", "## Group: Rope Women"),
        *("# Game: Rope - Men", "## Group: Under 14", "## Group: Final"),
    ]


@pytest.mark.parametrize("lang", ["en", "hi"])
@pytest.mark.parametrize("what", ["for everybody", "for the staff", "games"])
def test_names_that_are_like_each_other_stay_what_they_are(
    alike: Festival, what: str, lang: str
) -> None:
    table = (
        takeout.games(alike, lang=lang)
        if what == "games"
        else takeout.entries(alike, staff=what == "for the staff", hindi=True, lang=lang)
    )
    content = writing.headed_text(table, alike, lang)
    result = check(alike, content, name="list.md", lang=lang)
    assert (new(result), result["questions"], left(result)) == ({}, [], [])
    # An event that has nothing yet knows only the games of the site.
    other = made_up_event("other")
    result = bring(other, content, {"game": "new"}, name="list.md", lang=lang)
    assert left(result) == []
    assert _names(other, "modules") == _names(alike, "modules")
    assert _names(other, "groups") == _names(alike, "groups")
    if what != "games":
        assert _names(other, "teams") == _names(alike, "teams")


@pytest.mark.parametrize("kind", ["xlsx", "csv", "md"])
def test_teams_that_only_the_word_team_tells_apart(fest: Festival, kind: str) -> None:
    where = group(fest, "Rope", "Men")
    for n, name in enumerate(("Hawks", "Team Hawks")):
        enter(where, card(f"Player {'One Two'.split()[n]}"), name=name)
    content = _file(fest, kind, takeout.entries(fest, staff=True, hindi=True), "en")
    result = check(fest, content, name=f"list.{kind}")
    assert (new(result), result["questions"], left(result)) == ({}, [], [])
    # An event without teams takes them for one, and says so.
    other = made_up_event("other")
    result = bring(other, content, {"game": "new", "person": "new"}, name=f"list.{kind}")
    (team,) = [
        team
        for game_ in result["games"]
        for group_ in game_["groups"]
        for team in group_["teams"]
        if "Hawks" in team["name"]
    ]
    assert {"code": "written_as", "value": "Team Hawks"} in team["notes"]
    assert [p["name"] for p in team["players"]] == ["Player One", "Player Two"]


def _names(fest: Festival, what: str) -> set[tuple[str, str]]:
    path = {"modules": "", "groups": "categories__", "teams": "categories__teams__"}[what]
    return set(fest.modules.values_list(f"{path}name", f"{path}name_hi"))


def test_a_pair_with_an_odd_village_keeps_it_in_the_list_for_everybody(fest: Festival) -> None:
    text = writing.headed_text(takeout.entries(fest, staff=False), fest).decode()
    assert "Village: Sitapur (East)" in text and "Partner: Asha One" in text


@pytest.mark.parametrize("kind", ["xlsx", "csv", "md"])
def test_the_list_for_everybody_holds_nothing_private(fest: Festival, kind: str) -> None:
    content = _file(fest, kind, takeout.entries(fest, staff=False, hindi=True), "en")
    if kind == "xlsx":
        sheet = load_workbook(io.BytesIO(content)).active
        text = "\n".join(str(c) for row in sheet.iter_rows(values_only=True) for c in row)
    else:
        text = content.decode()
    assert "Asha One" in text and "Rampur" in text
    assert [word for word in PRIVATE if word in text] == []
    assert "Somebody Else" not in text
    # Whoever withdrew does not take part.
    assert EventRegistration.objects.filter(status="WITHDRAWN").count() == 1
    assert "Withdrawn" not in text


def test_the_games_make_the_same_event_somewhere_else(fest: Festival) -> None:
    """The file of games is a whole plan: another event gets the same games and groups from it."""
    content = writing.excel(takeout.games(fest))
    other = made_up_event("other")
    result = bring(other, content)
    assert (result["counts"]["games_new"], result["counts"]["groups_new"]) == (4, 7)

    assert takeout.games(other).rows == takeout.games(fest).rows


def test_the_empty_sheet_can_be_read(fest: Festival) -> None:
    book = load_workbook(io.BytesIO(writing.empty_sheet(fest)))
    page = book.active
    assert [c.value for c in page[1]][:4] == ["Game", "Group", "Team", "Player"]
    page.append(["Rope", "Men", "Bears", "Kiran Six"])
    out = io.BytesIO()
    book.save(out)
    result = check(fest, out.getvalue())
    assert new(result) == {"teams_new": 1, "players_new": 1}
    assert left(result) == []


@pytest.mark.parametrize("lang", ["en", "hi"])
def test_a_plan_of_games_can_be_filled_in_by_hand(lang: str) -> None:
    """The sheet of an event without games has the settings to choose from, and nothing else."""
    fest = made_up_event("empty")
    book = load_workbook(io.BytesIO(writing.excel(takeout.games(fest, lang=lang), lang)))
    page, lists = book.worksheets
    assert (page.max_row, lists.sheet_state) == (1, "hidden")
    head = [c.value for c in page[1]]
    offered = {
        head[page[str(rule.sqref).split(":")[0]].column - 1]: rule.formula1
        for rule in page.data_validations.dataValidation
    }
    assert list(offered) == [
        label(name, lang)
        for name in ("kind", "style", "play_format", "for_whom", "played_as", "open")
    ]
    # Each word that is offered is one that the site reads again.
    chosen = {
        name: lists[formula.split("!")[1].split(":")[0].replace("$", "")].value
        for name, formula in offered.items()
    }
    row = {**chosen, label("activity", lang): "Rope", label("group", lang): "Men"}
    page.append([row.get(name) for name in head])
    out = io.BytesIO()
    book.save(out)
    result = bring(fest, out.getvalue())
    assert (new(result), notes(result), left(result)) == (
        {"games_new": 1, "groups_new": 1},
        set(),
        [],
    )


def test_a_list_of_people_has_nothing_to_choose_from(fest: Festival) -> None:
    book = load_workbook(io.BytesIO(writing.excel(takeout.entries(fest, staff=True))))
    assert len(book.worksheets) == 1
