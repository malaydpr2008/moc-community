"""Spec 076: a wrong file is taken back: everything it made and everything it changed."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment, VolunteerWork
from accounts.services.guests import merge_guest_into_profile
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    EventCategory,
    EventNotice,
    EventRegistration,
    Festival,
    LastingTeam,
    LastingTeamPlayer,
    Match,
    RegistrationImport,
    ScheduleBlock,
    ScheduleTrack,
    Team,
    TeamGame,
    TeamMember,
)
from events.services import empty_lists
from events.services.import_undo import (
    LaterFirst,
    drop_unused_cards,
    past_imports,
    undo_import,
)
from events.tests.file_trials import (
    bring,
    card,
    enter,
    excel,
    game,
    group,
    made_up_event,
    on_site,
    people,
    team_page,
)

pytestmark = pytest.mark.django_db


def undo(fest: Festival, result: dict[str, Any]) -> dict[str, Any]:
    return undo_import(fest, UUID(result["import_id"]), actor=None)


def everything(fest: Festival) -> dict[str, Any]:
    """All that a file can touch, without the counters that only ever go up."""
    left_out = {"version", "updated_at", "field_updated_at", "claim_code"}

    def rows(model: Any, *more: str) -> list[dict[str, Any]]:
        names = [f.attname for f in model._meta.concrete_fields if f.attname not in left_out]
        return list(model.objects.order_by("pk").values(*names, *more))

    return {
        "games": rows(ActivityModule),
        "groups": rows(EventCategory),
        "blocks": sorted(
            EventCategory.source_modules.through.objects.values_list(
                "eventcategory", "categorymodule"
            )
        ),
        "entries": rows(EventRegistration),
        "teams": rows(Team),
        "pages": rows(LastingTeam),
        "people": [r for r in rows(MemberProfile) if r["deleted_at"] is None],
        "players": sorted(
            TeamMember.objects.values_list("team__name", "member", "guest_name", "role_label")
            .order_by()
            .iterator(),
            key=str,
        ),
        "roles": sorted((str(p.member_id), str(p.roles)) for p in TeamMember.objects.all()),
        "squad": sorted(
            (p.team.name, str(p.member_id), str(p.roles))
            for p in LastingTeamPlayer.objects.filter(left_at=None).select_related("team")
        ),
    }


@pytest.fixture
def fest() -> Festival:
    fest = made_up_event()
    game(
        fest,
        "Rope",
        ("Men", "TEAM", {"gender_filter": "MALE", "playing": 3}),
        rules_summary="Old rules",
    )
    game(fest, "Board", ("Singles", "SOLO", {"max_participants": 8}), ("Pairs", "DOUBLES", {}))
    page = team_page("Lions", "Rope")
    lions = enter(
        group(fest, "Rope", "Men"),
        card("A"),
        card("Dev Four", phone="+919825000004"),
        "Only A Name",
        name="Lions",
        page=page,
    )
    lead = MemberProfile.objects.get(full_name="Dev Four")
    lions.team.captain_member = lead
    lions.team.save()
    enter(group(fest, "Board", "Singles"), card("Asha One", phone="+919825000001"))
    enter(group(fest, "Rope", "Men"), card("Esha Five"), name="Bears", status="WITHDRAWN")
    return fest


FILE = """
# Rope / रस्सी
Rules: New rules
## Men / पुरुष
Places: 20
### Lions / शेर
Notes: come early
- Bina Two (C) | Village: Rampur
- Dev Four | Mobile: 98250 00004 | Village: Sitapur | Age: 40
### Bears
- Esha Five
### Tigers
- Chaya Three
# Board
## Singles
Places: 4
- Asha One | Mobile: 98250 00001 | Father: Somebody
- Gita Six
## Pairs
- Asha One & Bina Two
# Kites
Kind: Fun game
## Everybody
- Hema Seven
"""


def test_everything_comes_back(fest: Festival) -> None:
    before = everything(fest)
    result = bring(fest, FILE, {"missing": "out"})
    assert on_site(fest) == [
        "Board · Pairs · Asha One & Bina Two",
        "Board · Singles · Asha One",
        "Board · Singles · Gita Six",
        "Kites · Everybody · Hema Seven",
        "Rope · Men · Bears: Esha Five",
        "Rope · Men · Lions: Bina Two*, Dev Four",
        "Rope · Men · Tigers: Chaya Three",
    ]
    assert everything(fest) != before
    done = undo(fest, result)
    assert done["kept"] == []
    after = everything(fest)
    # The team game was there already; only the letter's own row in the squad is a new one.
    assert {k: v for k, v in after.items() if v != before[k]} == {}
    assert people() == ["A", "Asha One", "Dev Four", "Esha Five"]
    # Once is enough.
    again = undo(fest, result)
    assert (again["removed"], again["games"], again["groups"], again["put_back"]) == (0, 0, 0, 0)


def test_what_was_changed_since_then_stays(fest: Festival) -> None:
    result = bring(fest, FILE)
    rope = fest.modules.get(name="Rope")
    rope.rules_summary = "Better rules"
    rope.version += 1
    rope.save()
    asha = MemberProfile.objects.get(full_name="Asha One")
    asha.father_or_spouse_name = "Corrected"
    asha.version += 1
    asha.save()
    undo(fest, result)
    rope.refresh_from_db()
    asha.refresh_from_db()
    assert (rope.rules_summary, rope.name_hi) == ("Better rules", "")
    assert asha.father_or_spouse_name == "Corrected"


def test_a_game_that_is_in_use_stays_and_says_why(fest: Festival) -> None:
    result = bring(fest, FILE)
    kites = group(fest, "Kites", "Everybody")
    enter(kites, card("Kiran Eight"))
    done = undo(fest, result)
    assert {(k["name"], k["reason"]) for k in done["kept"]} == {
        ("Everybody", "used"),
        ("Kites", "used"),
    }
    assert on_site(fest).count("Kites · Everybody · Kiran Eight") == 1
    # When nobody is in it any more, the rest can be taken back as well.
    EventRegistration.objects.filter(category=kites).delete()
    again = undo(fest, result)
    assert (again["games"], again["groups"], again["kept"]) == (1, 1, [])


def test_a_team_that_has_played_stays(fest: Festival) -> None:
    result = bring(
        fest, "# Rope\n## Men\n### Tigers\n- Chaya Three (C)\n### Wolves\n- Hema Seven\n"
    )
    regs = {r.team.name: r for r in EventRegistration.objects.filter(team__isnull=False)}
    Match.objects.create(
        category=regs["Tigers"].category,
        side_a_registration=regs["Tigers"],
        side_b_registration=regs["Lions"],
        round_number=1,
    )
    done = undo(fest, result)
    assert [(k["name"], k["reason"]) for k in done["kept"]] == [("Tigers", "drawn")]
    tigers = Team.objects.get(name="Tigers")
    assert tigers.captain_member is not None and tigers.captain_member.full_name == "Chaya Three"
    assert not Team.objects.filter(name="Wolves").exists()
    assert not LastingTeam.objects.filter(name="Wolves").exists()
    assert LastingTeam.objects.filter(name="Tigers").exists()


def test_the_list_of_uploads_and_the_history_say_what_happened(fest: Festival) -> None:
    result = bring(fest, FILE, name="final.md")
    (row,) = past_imports(fest)
    assert (row["file_name"], row["games"], row["groups"], row["people"]) == ("final.md", 1, 1, 4)
    assert row["changed"] > 0
    entry = HistoryEntry.objects.get(action="festival.file_brought_in")
    assert entry.changes["teams_new"] == 1
    undo(fest, result)
    # Nothing private stands in the log: the old values are those that everybody sees.
    log = RegistrationImport.objects.get()
    assert "come early" not in str(log.more) and "Somebody" not in str(log.more)
    assert "9825000001" not in str(log.more)


def test_a_file_of_an_empty_event_leaves_nothing(fest: Festival) -> None:
    other = made_up_event("other")
    game_count = TeamGame.objects.count()
    result = bring(
        other,
        excel(
            ["Game", "Group", "Players in a match", "Team", "Player", "Role"],
            ["Net", "Men", 5, "Lions", "Asha New", "Captain"],
            ["Net", "Men", 5, "Wolves", None, None],
        ),
    )
    assert on_site(other) == ["Net · Men · Lions: Asha New*", "Net · Men · Wolves: "]
    # The captain of a new team is no change of something that was there.
    assert past_imports(other)[0]["changed"] == 0
    done = undo(other, result)
    assert (done["removed"], done["put_back"], done["kept"]) == (2, 0, [])
    assert (
        other.modules.count(),
        Team.objects.filter(category__module__festival=other).count(),
    ) == (
        0,
        0,
    )
    assert "Asha New" not in people()
    # The team game itself may stay: it belongs to the site, not to this event.
    assert TeamGame.objects.count() - game_count <= 1


def test_a_new_team_gives_its_page_the_old_captain_back(fest: Festival) -> None:
    """The page of the team was there before the event, with its squad and its captain."""
    page = team_page("Kites", "Rope")
    old = card("Asha Old")
    LastingTeamPlayer.objects.create(team=page, member=old, roles=["captain"])

    def squad() -> list[tuple[str, list[str]]]:
        spots = LastingTeamPlayer.objects.filter(team=page, left_at=None)
        return sorted((s.member.full_name, s.roles) for s in spots)

    before = squad()
    result = bring(fest, "# Rope\n## Men\n### Kites\n- Bina New (C)\n- Asha Old\n")
    assert "Rope · Men · Kites: Asha Old, Bina New*" in on_site(fest)
    assert squad() == [("Asha Old", []), ("Bina New", ["captain"])]
    assert undo(fest, result)["kept"] == []
    assert squad() == before == [("Asha Old", ["captain"])]


@pytest.mark.parametrize("drawn", [False, True])
def test_a_team_in_two_groups_gets_its_captain_back(fest: Festival, drawn: bool) -> None:
    """Both share one squad, so one file can change its captain twice."""
    text = """# Rope
## Men
### Hawks
- Ab One{0}
- Bc Two{1}
## Women
### Hawks
- Ab One
- Cd Three{2}
"""
    bring(fest, text.format(" (C)", "", ""))
    before = everything(fest)
    result = bring(fest, text.format("", " (C)", " (C)"))
    assert ("Hawks", ["captain"]) in _squad_roles("Cd Three")
    if drawn:
        entry = EventRegistration.objects.get(team__name="Hawks", category__name="Women")
        match = Match.objects.create(
            category=entry.category, side_a_registration=entry, round_number=1
        )
        undo(fest, result)
        match.delete()
    assert undo(fest, result)["kept"] == []
    assert everything(fest) == before
    assert _squad_roles("Ab One") == [("Hawks", ["captain"])]


def _squad_roles(name: str) -> list[tuple[str, list[str]]]:
    spots = LastingTeamPlayer.objects.filter(member__full_name=name, left_at=None)
    return [(spot.team.name, spot.roles) for spot in spots]


# --- What was used since then ---------------------------------------------------------------------


LETTERS = "# Rope\n## Men\n### Cubs\n- Hema Seven (C)\n- Kiran Eight\n"


def cubs(fest: Festival) -> EventRegistration:
    """A team that had letters in it until the names came."""
    people = [card("A"), card("B"), card("C")]
    page = team_page("Cubs", "Rope")
    entry = enter(group(fest, "Rope", "Men"), *people, name="Cubs", page=page)
    entry.team.captain_member = people[0]
    entry.team.save()
    return entry


def in_cubs(fest: Festival) -> tuple[str, list[str]]:
    (line,) = [x for x in on_site(fest) if "Cubs" in x]
    spots = LastingTeamPlayer.objects.filter(team__name="Cubs", left_at=None)
    return line, sorted(s.member.full_name for s in spots)


def test_a_team_in_a_draw_stays_whole_and_goes_back_whole(fest: Festival) -> None:
    """Never the letters of before beside the names of the file."""
    entry = cubs(fest)
    before = everything(fest)
    result = bring(fest, LETTERS)
    named = ("Rope · Men · Cubs: Hema Seven*, Kiran Eight", ["Hema Seven", "Kiran Eight"])
    assert in_cubs(fest) == named
    match = Match.objects.create(category=entry.category, side_a_registration=entry, round_number=1)
    done = undo(fest, result)
    assert [(k["name"], k["reason"]) for k in done["kept"]] == [
        ("Hema Seven", "drawn"),
        ("Kiran Eight", "drawn"),
    ]
    assert done["put_back"] == 0 and in_cubs(fest) == named
    # The draw is gone again: now all of it goes back.
    match.delete()
    again = undo(fest, result)
    assert (again["kept"], again["people_removed"]) == ([], 2)
    after = everything(fest)
    assert after == before
    assert in_cubs(fest) == ("Rope · Men · Cubs: A*, B, C", ["A", "B", "C"])


@pytest.mark.parametrize(
    ("what", "answers"),
    [
        ("# Rope\n## Men\n### Lions\n- Dev Four\n", {"missing": "out"}),
        ("# Rope\n## Men\n### Bears\n- Esha Five\n### Lions\n- Only A Name (C)\n- Dev Four\n", {}),
        ("Game,Group,Name,Mobile,Father\nBoard,Singles,Asha One,98250 00001,Somebody\n", {}),
    ],
    ids=["somebody goes out", "another captain", "an empty place is filled"],
)
def test_a_file_that_adds_nothing_can_be_taken_back_too(
    fest: Festival, what: str, answers: dict[str, str]
) -> None:
    before = everything(fest)
    versions = dict(EventRegistration.objects.values_list("pk", "version"))
    result = bring(fest, what, answers)
    changed = everything(fest)
    assert changed != before
    # The page shows its button for what the list of uploads counts.
    (row,) = past_imports(fest)
    assert row["changed"] > 0
    seen = dict(EventRegistration.objects.values_list("pk", "version"))
    done = undo(fest, result)
    assert done["put_back"] == row["changed"] and done["kept"] == []
    assert {k: v for k, v in everything(fest).items() if v != before[k]} == {}
    assert past_imports(fest)[0]["changed"] == 0
    # Phones that keep a copy of a team hear of both: the file, and that it was taken back.
    now = dict(EventRegistration.objects.values_list("pk", "version"))
    teams = [pk for pk in seen if seen[pk] != versions[pk]]
    assert all(now[pk] > seen[pk] for pk in teams)
    assert bool(teams) == ("teams" in what or "###" in what)


def test_a_time_a_note_or_a_role_keeps_a_new_game(fest: Festival) -> None:
    result = bring(fest, "# Kites\n## Everybody\n# Net\n## Open\n# Hoop\n## Men\n# Disc\n## All\n")
    kites, net = group(fest, "Kites", "Everybody"), group(fest, "Net", "Open")
    track = ScheduleTrack.objects.create(festival=fest, title="Ground")
    ScheduleBlock.objects.create(track=track, category=kites)
    EventNotice.objects.create(festival=fest, module=net.module, title="Bring your own bat")
    lead = card("Lead Nine")
    RoleAssignment.objects.create(
        member=lead, role="EVENT_ADMIN", scope_module_id=group(fest, "Hoop", "Men").module_id
    )
    done = undo(fest, result)
    assert sorted((k["name"], k["reason"]) for k in done["kept"]) == [
        ("Everybody", "used"),
        ("Hoop", "used"),
        ("Kites", "used"),
        ("Net", "used"),
    ]
    assert ScheduleBlock.objects.get().category == kites
    assert (done["games"], done["groups"]) == (1, 3)
    assert not fest.modules.filter(name="Disc").exists()


def test_a_person_with_something_else_stays_and_is_named(fest: Festival) -> None:
    result = bring(
        fest, "# Board\n## Singles\n- Hema Seven\n- Kiran Eight\n- Lata Nine\n- Mohan Ten\n"
    )
    by = {p.full_name: p for p in MemberProfile.objects.all()}
    # A task that begins on the day of the event, points of a volunteer, and an account.
    RoleAssignment.everything.create(
        member=by["Hema Seven"], role="JOURNALIST", starts_at=timezone.now() + timedelta(days=3)
    )
    VolunteerWork.objects.create(
        member=by["Kiran Eight"], work=VolunteerWork.Work.STARTED, key="m", done_at=timezone.now()
    )
    user = get_user_model().objects.create_user(email="lata@example.org")
    MemberProfile.objects.filter(pk=by["Lata Nine"].pk).update(user=user, is_guest_profile=False)
    done = undo(fest, result)
    assert [(k["name"], k["reason"]) for k in done["kept"]] == [
        ("Hema Seven", "elsewhere"),
        ("Kiran Eight", "elsewhere"),
        ("Lata Nine", "elsewhere"),
    ]
    assert (done["removed"], done["people_removed"]) == (4, 1)
    assert {"Hema Seven", "Kiran Eight", "Lata Nine"} <= set(people())
    assert "Mohan Ten" not in people()
    # Nobody comes near the card of somebody who has signed in, also not at the next try.
    assert [k["name"] for k in undo(fest, result)["kept"]] == ["Hema Seven", "Kiran Eight"]


def test_details_that_were_corrected_since_then_stay_and_are_named(fest: Festival) -> None:
    result = bring(fest, "Game,Group,Name,Mobile,Father\nBoard,Singles,Asha One,98250 00001,Abc\n")
    asha = MemberProfile.objects.get(full_name="Asha One")
    asha.father_or_spouse_name, asha.version = "Corrected", asha.version + 1
    asha.save()
    done = undo(fest, result)
    assert [(k["name"], k["reason"]) for k in done["kept"]] == [("Asha One", "changed")]
    asha.refresh_from_db()
    assert asha.father_or_spouse_name == "Corrected"


def test_the_captain_from_before_was_joined_with_another_card(fest: Festival) -> None:
    result = bring(fest, "# Rope\n## Men\n### Lions\n- Only A Name (C)\n- Dev Four\n")
    dev = MemberProfile.objects.get(full_name="Dev Four")
    other = card("Dev Four", village_unit="Rampur")
    merge_guest_into_profile(dev, other, allow_guest_target=True)
    done = undo(fest, result)
    assert done["kept"] == []
    assert Team.objects.get(name="Lions").captain_member is None


# --- Uploads that build on each other, taken back from the newest to the oldest ----------------

IN_TURN = {
    "settings of a new game": (
        "# Net\nKind: Match\n## Men\n## Women",
        "# Net\n## Men\nPlaces: 30",
        "# Net\nHow results are kept: Goals\n## Men\nPlaces: 40",
    ),
    "the status and the title of an entry": (
        "# Board\n## Singles\n- Jay Ten | Title: One",
        "# Board\n## Singles\n- Jay Ten | Status: Withdrawn",
        "# Board\n## Singles\n- Jay Ten | Title: Two",
    ),
    "two single entries become a pair": (
        "# Net\n## Pairs\nWho takes part: Pairs\n- Jay Ten\n- Kim Eleven",
        "# Net\n## Pairs\n- Jay Ten & Kim Eleven",
    ),
    "a new player leaves a team of the site": (
        "# Rope\n## Men\n### Lions\n- Dev Four\n- Only A Name\n- Zed New",
        "# Rope\n## Men\n### Lions\n- Dev Four\n- Only A Name\n- Other New",
    ),
    "the captain leaves, and another one leads": (
        "# Rope\n## Men\n### Wolves\n- Ab One\n- Bc Two\n- Cd Three",
        "# Rope\n## Men\n### Wolves\n- Ab One (C)\n- Bc Two\n- De Four",
        "# Rope\n## Men\n### Wolves\n- De Four (C)\n- Bc Two\n- Cd Three",
    ),
    "one team in two groups": (
        "# Rope\n## Men\n### Hawks\n- Ab One\n- Bc Two\n## Women\n### Hawks\n- Ab One\n- Cd Three",
        "# Rope\n## Men\n### Hawks\n- Bc Two\n- De Four",
        "# Rope\n## Men\n### Hawks\n- Ab One\n- Bc Two",
    ),
    "details of a person": (
        "# Board\n## Singles\n- Asha One | Mobile: 98250 00001 | Father: Somebody",
        "# Board\n## Singles\n- Asha One | Mobile: 98250 00001 | Village: Rampur | Age: 33",
    ),
    "a whole event": (
        FILE,
        FILE.replace("Places: 20", "Places: 21").replace("- Gita Six", "- Gita Six | Age: 30"),
        "# Rope\n## Men\n### Tigers\n- Chaya Three (C) | Village: Sitapur\n- Ila Nine\n"
        "# Kites\n## Everybody\n- Hema Seven | Status: Withdrawn",
    ),
}


@pytest.mark.parametrize("name", IN_TURN)
def test_uploads_go_back_one_after_the_other(fest: Festival, name: str) -> None:
    states, uploads = [], []
    for text in IN_TURN[name]:
        states.append(everything(fest))
        uploads.append(bring(fest, text, {"missing": "out"}))
        assert everything(fest) != states[-1]
    for before, upload in zip(reversed(states), reversed(uploads), strict=True):
        assert undo(fest, upload)["kept"] == []
        after = everything(fest)
        assert {k: v for k, v in after.items() if v != before[k]} == {}


def test_files_that_build_on_each_other_go_back_from_the_newest(fest: Festival) -> None:
    """In another order something of them was left, and nobody was told."""
    before = everything(fest)
    first = bring(fest, "# Board\n## Singles\n- Jay Ten\n# Net\n## Men\n")
    # It changes nothing about Jay Ten, but it says that this entry is right.
    second = bring(fest, "# Board\n## Singles\n- Jay Ten\n- Kim Eleven\n")
    third = bring(fest, "# Net\nRules: Be fair\n")
    fourth = bring(fest, "# Kites\n## Everybody\n- Lata Twelve\n")

    def waiting() -> list[str | None]:
        found = {str(r["id"]): r["waits_for"] for r in past_imports(fest)}
        ids = [r["import_id"] for r in (first, second, third, fourth)]
        return [str(found[pk]) if found[pk] else None for pk in ids]

    assert waiting() == [third["import_id"], None, None, None]
    now = everything(fest)
    with pytest.raises(LaterFirst):
        undo(fest, first)
    assert everything(fest) == now
    # What has nothing to do with it needs no order.
    assert undo(fest, second)["kept"] == []
    assert undo(fest, third)["kept"] == []
    assert waiting() == [None, None, None, None]
    assert undo(fest, first)["kept"] == []
    assert undo(fest, fourth)["kept"] == []
    assert everything(fest) == before


def still(fest: Festival) -> list[dict[str, int]]:
    """Of each upload, the newest first: what there is of it now."""
    return [{k: n for k, n in row["still"].items() if n} for row in past_imports(fest)]


def all_names_go(fest: Festival, *, with_people: bool = True, **where: Any) -> None:
    boss = MemberProfile.objects.filter(full_name="Boss").first() or card("Boss")
    RoleAssignment.objects.get_or_create(member=boss, role="ADMIN")
    seen = empty_lists.preview(fest, **where)["seen"]
    empty_lists.empty(fest, actor=boss, seen=seen, people=with_people, confirm=fest.title, **where)


def test_an_upload_says_what_of_it_is_still_there(fest: Festival) -> None:
    """The names were taken off one by one, and the upload still spoke of all of them."""
    bring(fest, "# Board\n## Singles\n- Jay Ten\n- Kim Eleven\n- Lata Twelve\n")
    (row,) = past_imports(fest)
    assert (row["entries"], row["people"]) == (3, 3)
    assert row["still"] == {k: row[k] for k in row["still"]}

    by_hand = EventRegistration.objects.filter(member__full_name__in=["Jay Ten", "Kim Eleven"])
    by_hand.delete()
    assert still(fest) == [{"entries": 1, "people": 3}]
    all_names_go(fest, with_people=False, group=group(fest, "Board", "Singles").pk)
    assert still(fest) == [{"people": 3}]
    (row,) = past_imports(fest)
    assert (row["entries"], row["undone_at"]) == (3, None)  # What it did stays to be read.
    drop_unused_cards(MemberProfile.objects.values_list("pk", flat=True))
    assert still(fest) == [{}]


def test_what_a_file_changed_counts_as_long_as_it_is_there(fest: Festival) -> None:
    dev = MemberProfile.objects.get(full_name="Dev Four")
    lions = LastingTeam.objects.get(name="Lions")
    LastingTeam.objects.filter(pk=lions.pk).update(logo="teams/lions.png")
    text = (
        "# Rope\nRules: New rules\n## Men\n### Lions\n- Dev Four | Mobile: 98250 00004\n- Zed New"
    )
    result = bring(fest, text)
    now = still(fest)[0]
    assert now["squads"] >= 1 and now["changed"] >= 1 and now["people"] == 1
    all_names_go(fest)
    # The page has a badge, so it stays, and with it the squad and the people in it.
    assert still(fest)[0]["squads"] == now["squads"]
    assert LastingTeamPlayer.objects.filter(team=lions, member=dev).exists()
    assert undo(fest, result)["kept"] == []
    assert still(fest) == [{}] and "Zed New" not in people()
    assert ActivityModule.objects.get(name="Rope").rules_summary == "Old rules"


def test_an_upload_of_which_nothing_is_left_holds_no_older_one_back(fest: Festival) -> None:
    before = everything(fest)
    first = bring(fest, "# Net\n## Men\n### Wolves\n- Jay Ten\n")
    second = bring(fest, "# Net\n## Men\n### Wolves\n- Jay Ten\n- Kim Eleven\n")
    assert [r["waits_for"] is None for r in past_imports(fest)] == [True, False]
    with pytest.raises(LaterFirst):
        undo(fest, first)
    # Somebody takes the second player off by hand, and with that all that the second file did.
    wolves = Team.objects.get(name="Wolves")
    wolves.members.filter(member__full_name="Kim Eleven").delete()
    LastingTeamPlayer.objects.filter(member__full_name="Kim Eleven").delete()
    drop_unused_cards(MemberProfile.objects.values_list("pk", flat=True))
    assert still(fest)[0] == {}
    assert [r["waits_for"] for r in past_imports(fest)] == [None, None]
    assert undo(fest, first)["kept"] == []
    after = everything(fest)
    after["people"], before["people"] = [], []
    assert after == before
    # The second one can be asked as well. It finds nothing.
    done = undo(fest, second)
    assert (done["removed"], done["people_removed"], done["put_back"], done["kept"]) == (
        0,
        0,
        0,
        [],
    )


def test_nobody_is_sent_to_a_file_that_is_gone(fest: Festival) -> None:
    """What a file changed about an older one that has nothing left is a change by hand by now."""
    first = bring(fest, "# Net\n## Men\n### Wolves\n- Jay Ten\n")
    bring(fest, "# Net\n## Men\n### Wolves\n- Jay Ten\n- Kim Eleven\n")
    entry = EventRegistration.objects.get(team__name="Wolves")
    entry.team.members.filter(member__full_name="Kim Eleven").delete()
    LastingTeamPlayer.objects.filter(member__full_name="Kim Eleven").delete()
    entry.version += 1  # As the page of the team does.
    entry.save()
    drop_unused_cards(MemberProfile.objects.values_list("pk", flat=True))
    assert {k["reason"] for k in undo(fest, first)["kept"]} == {"changed", "used"}


def test_all_uploads_are_listed_with_a_few_questions(
    fest: Festival, django_assert_max_num_queries: Any
) -> None:
    for n in range(12):
        bring(fest, f"# Board\n## Singles\n- Person {chr(65 + n) * 3} New\n")
    with django_assert_max_num_queries(12):
        rows = past_imports(fest)
    assert len(rows) == 12 and all(r["still"]["entries"] == 1 for r in rows)


def test_details_that_a_later_file_changed_wait_for_it(fest: Festival) -> None:
    before = everything(fest)
    line = "# Board\n## Singles\n- Asha One | Mobile: 98250 00001 | "
    first = bring(fest, line + "Village: Rampur\n")
    second = bring(fest, line + "District: Newtown\n")
    kept = undo(fest, first)["kept"]
    assert [(k["name"], k["reason"]) for k in kept] == [("Asha One", "later")]
    assert undo(fest, second)["kept"] == []
    assert undo(fest, first)["kept"] == []
    assert everything(fest) == before


def test_what_somebody_changed_by_hand_since_then_is_named(fest: Festival) -> None:
    text = (
        "# Board\n## Singles\n- Asha One | Mobile: 98250 00001 | Title: One\n"
        "# Rope\nRules: New rules\n## Men\n### Lions\n- Dev Four (VC) | Mobile: 98250 00004\n"
    )
    result = bring(fest, text)
    entry = EventRegistration.objects.get(member__full_name="Asha One")
    entry.performance_title, entry.version = "By hand", entry.version + 1
    entry.save()
    ActivityModule.objects.filter(name="Rope").update(rules_summary="By hand")
    TeamMember.objects.filter(member__full_name="Dev Four").update(roles=["keeper"])
    kept = {(k["name"], k["reason"]) for k in undo(fest, result)["kept"]}
    assert kept == {("Asha One", "changed"), ("Rope", "changed"), ("Lions", "changed")}
    entry.refresh_from_db()
    assert entry.performance_title == "By hand"
    assert ActivityModule.objects.get(name="Rope").rules_summary == "By hand"
    # Nothing of the file is left there, so there is nothing to try again.
    (row,) = past_imports(fest)
    assert (row["entries"], row["people"], row["changed"]) == (0, 0, 0)


def test_a_change_by_hand_between_two_uploads_is_kept(fest: Festival) -> None:
    first = bring(fest, "# Board\n## Singles\n- Jay Ten\n- Kim Eleven\n")
    by_hand = EventRegistration.objects.get(member__full_name="Jay Ten")
    by_hand.seed_number, by_hand.version = 1, by_hand.version + 1
    by_hand.save()
    text = "# Board\n## Singles\n- Jay Ten | Title: One\n- Kim Eleven | Title: Two\n"
    assert undo(fest, bring(fest, text))["kept"] == []
    kept = undo(fest, first)["kept"]
    assert [(k["name"], k["reason"]) for k in kept] == [("Jay Ten", "changed")]
    assert not EventRegistration.objects.filter(member__full_name="Kim Eleven").exists()


def test_a_detail_in_the_second_line_of_a_person_goes_too(fest: Festival) -> None:
    before = everything(fest)
    text = (
        "# Board\n## Singles\n- Asha One\n# Rope\n## Men\n### Tigers\n- Asha One | Village: Rampur"
    )
    result = bring(fest, text)
    assert MemberProfile.objects.get(full_name="Asha One").village_unit == "Rampur"
    assert undo(fest, result)["kept"] == []
    assert everything(fest) == before


def test_an_old_age_is_not_kept_anywhere_and_that_is_said(fest: Festival) -> None:
    asha = MemberProfile.objects.get(full_name="Asha One")
    asha.village_unit, asha.approx_age, asha.father_or_spouse_name = "Sitapur", 41, "Old Name"
    asha.save()
    text = (
        "# Board\n## Singles\n"
        "- Asha One | Mobile: 98250 00001 | Village: Rampur | Age: 33 | Father: New Name"
        " | District: Newtown"
    )
    result = bring(fest, text, {"details": "take"})
    (row,) = RegistrationImport.objects.get().more["filled"]
    assert row["was"] == {"village_unit": "Sitapur"}  # everybody may see a village
    assert row["fields"] == ["district"]
    assert row["lost"] == ["approx_age", "father_or_spouse_name"]
    assert set(row) == {"id", "version", "fields", "was", "lost"}
    done = undo(fest, result)
    assert [(k["name"], k["reason"]) for k in done["kept"]] == [("Asha One", "details")]
    asha.refresh_from_db()
    assert (asha.village_unit, asha.district) == ("Sitapur", "")
    assert (asha.approx_age, asha.father_or_spouse_name) == (33, "New Name")
    # Nothing is left that a second try could put back.
    assert undo(fest, result)["kept"] == []


def test_who_leaves_one_group_stays_in_the_squad_for_the_other(fest: Festival) -> None:
    both = (
        "# Rope\n## Men\n### Hawks\n- Ab One\n- Bc Two\n## Women\n### Hawks\n- Ab One\n- Cd Three\n"
    )
    bring(fest, both)
    bring(fest, "# Rope\n## Men\n### Hawks\n- Bc Two\n", {"missing": "out"})

    def squad() -> list[str]:
        rows = LastingTeamPlayer.objects.filter(team__name="Hawks", left_at=None)
        return sorted(rows.values_list("member__full_name", flat=True))

    assert squad() == ["Ab One", "Bc Two", "Cd Three"]
    bring(fest, "# Rope\n## Women\n### Hawks\n- Cd Three\n", {"missing": "out"})
    assert squad() == ["Bc Two", "Cd Three"]
