"""Spec 033: taking back a wrong sheet, and the list by person."""

from __future__ import annotations

import io
from typing import Any

import pytest
from openpyxl import load_workbook
from rest_framework.test import APIClient

from accounts.models import MemberProfile
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    Draw,
    EventRegistration,
    Festival,
    Match,
    RegistrationImport,
    Team,
    TeamMember,
)
from events.services import registration_excel as rx
from events.services.category_modules import default_bracket_format
from events.services.draws import quick_draw, unlock_draw
from events.services.excel_io import export_registrations_xlsx
from events.tests.test_people_and_limits import (  # noqa: F401
    HEAD,
    _card,
    _clear,
    _enter,
    _group,
    _row,
    _sheet,
    admin,
    event,
)

pytestmark = pytest.mark.django_db
Admin = tuple[APIClient, MemberProfile]


def _bring_in(fest: Festival, *rows: list[str], head: list[str] | None = None) -> str:
    result = rx.commit_festival_registration_import(
        fest, _sheet(*rows, head=head), actor=None, override_cap=True
    )
    return str(result["import_id"])


def _undo(client: APIClient, import_id: str) -> dict[str, Any]:
    reply = client.post(f"/api/v1/festivals/meet/registrations/imports/{import_id}/undo/")
    assert reply.status_code == 200, reply.content
    assert reply["Cache-Control"] == "private, no-store"
    return reply.json()


def _pair_row(one: str, two: str) -> list[str]:
    return _row("Song", f"{one} + {two}", **{"Play Format": "Duet", "Village / Unit": "Rampur"})


def test_undo_takes_back_new_entries_and_people_only(event: Festival, admin: Admin) -> None:  # noqa: F811
    here = _card("Asha Devi", phone="+919800000001")
    _enter(event, here, "Art 1")
    made = _bring_in(
        event,
        _row("Art 2", "Asha Devi", **{"Mobile No.": "9800000001"}),
        _row("Art 2", "Bela Ben", **{"Mobile No.": "9800000002"}),
    )
    # Someone signs up while the sheet is being looked at: not part of it.
    later = _card("Chitra Bai", phone="+919800000003")
    _enter(event, later, "Art 2")

    out = _undo(admin[0], made)
    assert (out["removed"], out["people_removed"], out["kept"]) == (2, 1, [])
    left = set(EventRegistration.objects.values_list("member__full_name", "category__module__name"))
    assert left == {("Asha Devi", "Art 1"), ("Chitra Bai", "Art 2")}
    here.refresh_from_db()
    assert here.deleted_at is None
    assert MemberProfile.objects.get(full_name="Bela Ben").deleted_at is not None
    again = _undo(admin[0], made)
    assert (again["removed"], again["people_removed"]) == (0, 0)


def test_the_right_sheet_can_be_uploaded_after_an_undo(event: Festival, admin: Admin) -> None:  # noqa: F811
    row = _row("Art 2", "Bela Ben", **{"Mobile No.": "9800000002"})
    _undo(admin[0], _bring_in(event, row))
    _bring_in(event, row)
    assert EventRegistration.objects.filter(member__full_name="Bela Ben").count() == 1


@pytest.mark.parametrize("reason", ["drawn", "locked", "changed"])
def test_what_is_in_use_stays_and_says_why(
    event: Festival,  # noqa: F811
    admin: Admin,  # noqa: F811
    reason: str,
) -> None:
    made = _bring_in(
        event,
        _row("Game A", "Bela Ben", **{"Mobile No.": "9800000002", "Gender": "Female"}),
        _row("Game A", "Dina Ben", **{"Mobile No.": "9800000004", "Gender": "Female"}),
    )
    reg = EventRegistration.objects.get(member__full_name="Bela Ben")
    if reason == "drawn":
        Match.objects.create(category=reg.category, side_a_registration=reg, round_number=1)
    elif reason == "locked":
        Draw.objects.create(category=reg.category, state="LOCKED", slots=[str(reg.pk), None])
    else:
        reg.version += 1
        reg.save()

    out = _undo(admin[0], made)
    assert (out["removed"], out["people_removed"]) == (1, 1)
    assert [(k["name"], k["reason"]) for k in out["kept"]] == [
        ("Bela Ben", "drawn" if reason == "locked" else reason)
    ]
    assert EventRegistration.objects.filter(pk=reg.pk).exists()
    reg.member.refresh_from_db()  # type: ignore[union-attr]
    assert reg.member.deleted_at is None  # type: ignore[union-attr]


def test_a_bye_in_a_locked_draw_stops_no_undo(event: Festival, admin: Admin) -> None:  # noqa: F811
    """Three names in a draw for four: one place holds the word for a bye instead of an entry.

    On 27 December 2026 one such draw kept every upload of the event from being taken back."""
    for name in ("Asha Devi", "Chitra Bai", "Esha Ben"):
        _enter(event, _card(name), "Game A")
    elsewhere = _bring_in(event, _row("Art 2", "Bela Ben", **{"Mobile No.": "9800000002"}))
    draw = quick_draw(_group(event, "Game A"), admin[1])
    assert "BYE" in draw.slots and Draw.State.LOCKED == draw.state
    out = _undo(admin[0], elsewhere)
    assert (out["removed"], out["people_removed"], out["kept"]) == (1, 1, [])

    # Who stands in the draw stays, and that is said.
    unlock_draw(draw, admin[1])
    here = _bring_in(event, _row("Game A", "Gita Ben", Gender="Female"))
    EventRegistration.objects.filter(member__full_name="Asha Devi").delete()
    assert "BYE" in quick_draw(_group(event, "Game A"), admin[1]).slots
    out = _undo(admin[0], here)
    assert (out["removed"], [(k["name"], k["reason"]) for k in out["kept"]]) == (
        0,
        [("Gita Ben", "drawn")],
    )


def test_a_draft_draw_loses_only_the_taken_back_entry(event: Festival, admin: Admin) -> None:  # noqa: F811
    here = _card("Asha Devi")
    _enter(event, here, "Game A")
    mine = EventRegistration.objects.get()
    made = _bring_in(event, _row("Game A", "Bela Ben", Gender="Female"))
    new = EventRegistration.objects.get(member__full_name="Bela Ben")
    draw = Draw.objects.create(
        category=mine.category, state="DRAFT", slots=[str(mine.pk), str(new.pk)]
    )
    assert _undo(admin[0], made)["removed"] == 1
    draw.refresh_from_db()
    assert draw.slots == [str(mine.pk), None]


def test_a_single_entry_comes_back_when_its_pair_is_taken_back(
    event: Festival,  # noqa: F811
    admin: Admin,  # noqa: F811
) -> None:
    asha = _card("Asha Devi", village_unit="Rampur")
    single = EventRegistration.objects.create(
        category=_group(event, "Song", "Duet"), member=asha, needs_partner=True
    )
    made = _bring_in(event, _pair_row("Asha Devi", "Bela Ben"))
    single.refresh_from_db()
    assert single.status == "WITHDRAWN"
    out = _undo(admin[0], made)
    assert out["restored"] == 1
    single.refresh_from_db()
    assert single.status == "REGISTERED"
    assert not Team.objects.exists()
    assert list(EventRegistration.objects.all()) == [single]


def test_a_player_added_to_a_team_that_was_there_goes_and_the_team_stays(
    event: Festival,  # noqa: F811
    admin: Admin,  # noqa: F811
) -> None:
    group = _group(event, "Song", "Group")
    team = Team.objects.create(category=group, name="Blue")
    TeamMember.objects.create(team=team, member=_card("Asha Devi"))
    entry = EventRegistration.objects.create(category=group, team=team)
    made = _bring_in(
        event, _row("Song", "Bela Ben", **{"Play Format": "Group", "Partner / Team": "Blue"})
    )
    assert team.members.count() == 2
    out = _undo(admin[0], made)
    assert (out["removed"], out["people_removed"]) == (1, 1)
    assert [m.member.full_name for m in team.members.all()] == ["Asha Devi"]  # type: ignore[union-attr]
    assert EventRegistration.objects.filter(pk=entry.pk).exists()


def test_only_organizers_undo_and_nothing_private_is_kept(event: Festival, admin: Admin) -> None:  # noqa: F811
    made = _bring_in(event, _row("Art 1", "Bela Ben", **{"Mobile No.": "9800000002"}))
    listing = "/api/v1/festivals/meet/registrations/imports/"
    visitor, _ = _person("v@x.test", "Visitor")
    for who in (APIClient(), visitor):
        assert who.get(listing).status_code in (401, 403)
        assert who.post(f"{listing}{made}/undo/").status_code in (401, 403)
        assert who.get("/api/v1/festivals/meet/people/list.xlsx").status_code in (401, 403)
    row = admin[0].get(listing).json()[0]
    assert (row["file_name"], row["entries"], row["people"], row["undone_at"]) == (
        "list.xlsx",
        1,
        1,
        None,
    )
    log = RegistrationImport.objects.get()
    assert "9800000002" not in f"{log.entries}{log.people}{log.players}{log.replaced}"
    _undo(admin[0], made)
    told = HistoryEntry.objects.filter(action="festival.registrations_import_undone").get()
    assert "Bela" not in str(told.__dict__)
    other = Festival.objects.create(
        title="Other", slug="other", start_date=event.start_date, end_date=event.end_date
    )
    wrong = admin[0].post(f"/api/v1/festivals/{other.slug}/registrations/imports/{made}/undo/")
    assert wrong.status_code == 404


# --- A sheet from before ------------------------------------------------------------------------


def test_an_old_sheet_with_money_columns_still_comes_in(event: Festival) -> None:  # noqa: F811
    """Sheets saved before ADR 0012 and 0013 have these columns; they mean nothing now."""
    row = _row("Art 1", "Asha Devi", **{"Mobile No.": "9800000001"})
    old = {"Invoice No.": "INV-ABC234", "Fee per person": 100, "Fee ₹ / शुल्क": "100 paid"}
    _bring_in(event, [*row, *old.values()], head=[*HEAD, *old])
    assert EventRegistration.objects.get().member.full_name == "Asha Devi"
    for mode in ("staff", "public"):
        sheet = load_workbook(io.BytesIO(export_registrations_xlsx(event, mode=mode))).active
        assert not any(w in str(c.value).lower() for c in sheet[1] for w in ("invoice", "fee"))


# --- One row per person -------------------------------------------------------------------------


def test_the_list_by_person_has_one_row_each_and_no_formulas(event: Festival, admin: Admin) -> None:  # noqa: F811
    asha = _card("=Asha", phone="+919800000001")
    _enter(event, asha, "Game A", "Art 1", "Fun")
    _enter(event, _card("Bela Ben"), "Art 1", "Art 2", "Art 3", "Game A")
    reply = admin[0].get("/api/v1/festivals/meet/people/list.xlsx")
    assert reply.status_code == 200
    assert reply["Cache-Control"] == "private, no-store"
    rows = list(load_workbook(io.BytesIO(reply.content)).active.iter_rows(values_only=True))
    assert len(rows) == 3
    by_name = {str(r[1]).lstrip("'"): r for r in rows[1:]}
    assert not str(by_name["=Asha"][1]).startswith("=")
    assert by_name["=Asha"][7] == 3
    assert not by_name["=Asha"][11]
    assert by_name["Bela Ben"][11]


def test_a_new_list_of_a_fun_game_becomes_a_race(event: Festival, admin: Admin) -> None:  # noqa: F811
    game = ActivityModule.objects.create(
        festival=event, name="Run 7", kind="FUN", template_type="PARTICIPATION"
    )
    assert default_bracket_format(game) == "DIRECT_PODIUM"
    game.kind = "CULTURAL"
    assert default_bracket_format(game) == "MANUAL"
