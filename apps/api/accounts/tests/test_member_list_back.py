"""Spec 077: a wrong list of members is taken back like every other file. Made-up people only."""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from typing import Any

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import GuardianLink, MemberProfile, RoleAssignment, User, VolunteerWork
from accounts.services.member_import import OF_A_CARD
from accounts.tests.test_member_register import _person
from events import models as m
from events.services import empty_lists
from events.services.current import set_current
from events.tests.file_trials import card, enter, excel, game, group, made_up_event, people

pytestmark = pytest.mark.django_db
Admin = tuple[APIClient, MemberProfile]
HEAD = ["Name", "Mobile", "Village", "Father name", "DOB", "Address", "Entries"]
IMPORTS = "/api/v1/festivals/meet/registrations/imports/"


@pytest.fixture(autouse=True)
def _apart() -> Any:
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def admin() -> Admin:
    return _person("admin@example.test", "Boss", RoleAssignment.Role.ADMIN)


@pytest.fixture
def fest() -> m.Festival:
    fest = made_up_event()
    game(fest, "Board", "Singles", "Juniors")
    return fest


def bring_in(admin: Admin, *rows: list[str], event: str = "meet", head: Any = None) -> str:
    """Returns the event among whose uploads the list stands."""
    res = admin[0].post(
        "/api/v1/admin/members/import/",
        {
            "file": SimpleUploadedFile("members.xlsx", excel(head or HEAD, *rows)),
            "mode": "import",
            "festival": event,
        },
        format="multipart",
    )
    assert res.status_code == 200, res.content
    assert not [r for r in res.json()["rows"] if r["problems"]]
    return res.json()["uploads_of"]


def uploads(admin: Admin) -> list[dict[str, Any]]:
    return admin[0].get(IMPORTS).json()


def take_back(admin: Admin) -> dict[str, Any]:
    res = admin[0].post(f"{IMPORTS}{uploads(admin)[0]['id']}/undo/")
    assert res.status_code == 200, res.content
    return res.json()


def details(person: MemberProfile) -> dict[str, Any]:
    person.refresh_from_db()
    return {f: getattr(person, f) for f in OF_A_CARD}


def in_the_logs() -> str:
    """Without the ids: a year can stand in one by chance."""
    fields = ("entries", "revived", "replaced", "players", "people", "more")
    text = json.dumps(list(m.RegistrationImport.objects.values(*fields)), ensure_ascii=False)
    return re.sub(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", "", text)


def test_people_entries_and_details_of_a_wrong_list_go(admin: Admin, fest: m.Festival) -> None:
    asha = card("Asha One", phone="+919825000001", village_unit="Rampur")
    was = details(asha)
    listed = bring_in(
        admin,
        ["Asha One", "98250 00001", "Sitapur", "Mohan Lal", "15-08-1985", "", "Board - Singles"],
        ["Chaya Three", "98250 00003", "Rampur", "Ravi Lal", "", "Main road", "Board - Singles"],
        ["Dev Four", "", "Rampur", "", "", "", ""],
    )
    assert listed == "meet"
    row = uploads(admin)[0]
    assert (row["file_name"], row["made_by"]) == ("members.xlsx", "Boss")
    assert (row["entries"], row["people"], row["changed"]) == (2, 2, 1)
    assert row["still"]["people"] == 2 and row["waits_for"] is None
    now = details(asha)
    assert (now["village_unit"], now["father_or_spouse_name"]) == ("Sitapur", "Mohan Lal")
    assert (now["date_of_birth"], now["age_group"]) == (date(1985, 8, 15), "OPEN")
    # The log knows what everybody may see, and no other word about a person.
    assert "Rampur" in in_the_logs()
    for private in ("Mohan", "Ravi", "1985", "98250", "Main road", "Chaya"):
        assert private not in in_the_logs()

    done = take_back(admin)
    assert (done["removed"], done["people_removed"], done["put_back"]) == (2, 2, 1)
    assert done["kept"] == []
    assert not m.EventRegistration.objects.exists()
    assert people() == ["Asha One", "Boss"]
    assert details(asha) == was
    assert not any(uploads(admin)[0]["still"].values())


def test_an_old_detail_that_is_nowhere_stays_and_is_said(admin: Admin, fest: m.Festival) -> None:
    asha = card("Asha One", phone="+919825000001", address="Old lane")
    bring_in(admin, ["Asha One", "98250 00001", "Rampur", "", "", "New lane", ""])
    assert "lane" not in in_the_logs()
    done = take_back(admin)
    now = details(asha)
    assert (now["village_unit"], now["address"]) == ("", "New lane")
    assert [(k["name"], k["reason"]) for k in done["kept"]] == [("Asha One", "details")]


def test_somebody_who_stands_there_twice_is_as_before(admin: Admin, fest: m.Festival) -> None:
    asha = card("Asha One", phone="+919825000001", email="asha@example.test", village_unit="Rampur")
    was = details(asha)
    bring_in(
        admin,
        ["Asha One", "98250 00001", "", "Sitapur", "Mohan Lal"],
        ["Asha One", "", "asha@example.test", "Sitamarhi", ""],
        head=["Name", "Mobile", "Email", "Village", "Father name"],
    )
    now = details(asha)
    assert (now["village_unit"], now["father_or_spouse_name"]) == ("Sitamarhi", "Mohan Lal")
    assert uploads(admin)[0]["changed"] == 1
    assert take_back(admin)["kept"] == []
    assert details(asha) == was


def test_the_same_entry_twice_is_one_entry(admin: Admin, fest: m.Festival) -> None:
    card("Asha One", phone="+919825000001", email="asha@example.test")
    rows = [["Asha One", "98250 00001", "", "Board - Singles"]]
    rows.append(["Asha One", "", "asha@example.test", "Board - Singles; Board - Juniors"])
    bring_in(admin, *rows, head=["Name", "Mobile", "Email", "Entries"])
    assert m.EventRegistration.objects.count() == 2
    assert take_back(admin)["removed"] == 2


def test_what_somebody_changed_since_then_stays(admin: Admin, fest: m.Festival) -> None:
    asha = card("Asha One", phone="+919825000001")
    bring_in(admin, ["Asha One", "98250 00001", "Rampur", "", "", "", ""])
    asha.refresh_from_db()
    asha.village_unit, asha.version = "Lakhanpur", asha.version + 1
    asha.save()
    assert [k["reason"] for k in take_back(admin)["kept"]] == ["changed"]
    assert details(asha)["village_unit"] == "Lakhanpur"


def test_nobody_goes_whose_card_is_needed(admin: Admin, fest: m.Festival) -> None:
    """ADR 0018: nobody who signed up goes, nor their child. Points of volunteers are never lost."""
    names = ["Asha One", "Bina Two", "Chaya Three", "Dev Four", "Esha Five", "Farah Six"]
    bring_in(admin, *([name, "", "Rampur", "", "", "", ""] for name in names))
    account, child, later, elsewhere, helper, _ = (
        MemberProfile.objects.get(full_name=name) for name in names
    )
    account.user = User.objects.create_user(email="account@example.test")
    account.is_guest_profile = False
    account.save()
    GuardianLink.objects.create(guardian=account, child=child)
    RoleAssignment.everything.create(
        member=later,
        role=RoleAssignment.Role.EVENT_ADMIN,
        scope_festival_id=fest.pk,
        starts_at=timezone.now() + timedelta(days=3),
    )
    other = made_up_event("other")
    game(other, "Rope", "Open")
    enter(group(other, "Rope", "Open"), elsewhere)
    VolunteerWork.objects.create(
        member=helper, work="RESULT", key="a", points=2, done_at=timezone.now()
    )
    done = take_back(admin)
    assert done["people_removed"] == 1
    assert {k["name"] for k in done["kept"]} == {*names[:-1]}
    assert people() == sorted([*names[:-1], "Boss"])
    assert VolunteerWork.objects.get().member_id == helper.pk


@pytest.mark.parametrize("which", ["current", "newest", "none"])
def test_without_a_choice_it_stands_with_the_event_of_now(admin: Admin, which: str) -> None:
    hidden = {"is_published": False}
    if which != "none":
        made_up_event("older", **hidden)
        made_up_event("meet", **({} if which == "current" else hidden))
        made_up_event("trial", is_practice=True, **hidden)
        made_up_event("days", is_casual_bucket=True, **hidden)
    if which == "current":
        set_current(m.Festival.objects.get(slug="meet"), True)
        made_up_event("newer", **hidden)
    listed = bring_in(admin, ["Asha One", "", "Rampur", "", "", "", ""], event="")
    assert people() == ["Asha One", "Boss"]
    assert listed == ("" if which == "none" else "meet")
    assert m.RegistrationImport.objects.count() == (which != "none")
    if which != "none":
        assert take_back(admin)["people_removed"] == 1
        assert people() == ["Boss"]


def test_a_list_that_changed_nothing_is_no_upload(admin: Admin, fest: m.Festival) -> None:
    row = ["Asha One", "98250 00001", "Rampur", "", "", "", "Board - Singles"]
    assert bring_in(admin, row) == "meet"
    assert bring_in(admin, row) == ""
    assert len(uploads(admin)) == 1


def test_members_stay_when_all_names_of_the_event_go(admin: Admin, fest: m.Festival) -> None:
    """A list of members is a list of its own. It goes when it is taken back itself."""
    bring_in(
        admin,
        ["Asha One", "", "Rampur", "", "", "", "Board - Singles"],
        ["Bina Two", "", "Rampur", "", "", "", ""],
    )
    shown = empty_lists.preview(fest)
    assert (shown["entries"], shown["people"], shown["people_stay"]) == (1, 0, 1)
    empty_lists.empty(fest, actor=admin[1], seen=shown["seen"], confirm=fest.title)
    assert people() == ["Asha One", "Bina Two", "Boss"]
    assert uploads(admin)[0]["still"]["people"] == 2
    assert take_back(admin)["people_removed"] == 2
    assert people() == ["Boss"]
