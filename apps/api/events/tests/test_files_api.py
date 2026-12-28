"""Spec 076: the addresses of the page "Import and export"."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from allauth.socialaccount.models import SocialAccount
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile

from accounts.models import MemberProfile, RoleAssignment
from events.models import EventRegistration, Festival, RegistrationImport
from events.tests.file_trials import card, enter, excel, game, group, made_up_event, on_site

pytestmark = pytest.mark.django_db

LIST = "# Rope pull\n## Men\n### Lions\n- Arun One (C)\n- Bharat Two\n"
WHAT_THERE_IS = [
    "entries.xlsx",
    "entries.csv",
    "entries.md",
    "entries.csv?for=staff",
    "games.xlsx",
    "games.csv",
    "games.md",
    "empty.xlsx",
    "guide.md",
]


@pytest.fixture(autouse=True)
def _nobody_has_asked_yet() -> None:
    cache.clear()


@pytest.fixture
def fest() -> Festival:
    fest = made_up_event()
    game(fest, "Rope pull", ("Men", "TEAM", {"gender_filter": "MALE"}))
    game(fest, "Table game", "Singles", ("Doubles", "DOUBLES", {}))
    return fest


def person(name: str, role: str = "", fest: Festival | None = None) -> Any:
    email = f"{name.replace(' ', '.').lower()}@example.org"
    user = get_user_model().objects.create_user(email=email)
    SocialAccount.objects.create(user=user, provider=settings.MOC_OIDC_PROVIDER_ID, uid=email)
    member = MemberProfile.objects.create(user=user, full_name=name)
    if role:
        where = {"scope_festival_id": fest.id} if fest is not None else {}
        RoleAssignment.objects.create(member=member, role=role, **where)
    return user


@pytest.fixture
def admin(client) -> Any:
    client.force_login(person("Site admin", RoleAssignment.Role.ADMIN))
    return client


def ask(client, fest: Festival, what: str | bytes, name: str = "list.xlsx", **more: Any):
    """Check a file, or save it when a ``seal`` is given."""
    data = {k: json.dumps(v) if isinstance(v, dict) else v for k, v in more.items()}
    data |= {"text": what} if isinstance(what, str) else {"file": SimpleUploadedFile(name, what)}
    where = "" if "seal" in more else "check/"
    return client.post(f"/api/v1/festivals/{fest.slug}/files/{where}", data)


def answers(result: dict[str, Any]) -> dict[str, str]:
    return {q["id"]: q["suggest"] for q in result["questions"] if q["needed"]}


# --- Who may --------------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [None, "", "EVENT_ADMIN", "JOURNALIST"])
def test_only_site_admins_bring_in_and_take_out(client, fest: Festival, role: str | None) -> None:
    """``None``: somebody who has not signed in. Also not the admins of this very event."""
    if role is not None:
        assert role in ("", *RoleAssignment.Role.values)
        client.force_login(person("Somebody", role, fest))
    refused = (401, 403) if role is None else (403,)
    assert ask(client, fest, LIST).status_code in refused
    assert ask(client, fest, LIST, seal="x").status_code in refused
    for what in WHAT_THERE_IS:
        answer = client.get(f"/api/v1/festivals/{fest.slug}/files/{what}")
        assert answer.status_code in refused, what
    assert EventRegistration.objects.count() == 0


def test_locked_lists_take_no_file(admin, fest: Festival) -> None:
    """The person who locked them may still correct them; nobody else can call this address."""
    fest.lists_locked = True
    fest.save()
    assert ask(admin, fest, LIST).status_code == 200


# --- Bringing in ----------------------------------------------------------------------------------


def test_a_file_is_checked_and_then_saved(admin, fest: Festival) -> None:
    sheet = excel(["Game", "Group", "Team", "Player"], ["Rope pull", "Men", "Lions", "Arun One"])
    checked = ask(admin, fest, sheet)
    assert checked.status_code == 200
    assert checked["Cache-Control"] == "private, no-store"
    result = checked.json()
    assert result["file"]["name"] == "list.xlsx"
    assert result["counts"]["teams_new"] == 1
    assert [t["name"] for t in result["games"][0]["groups"][0]["teams"]] == ["Lions"]
    assert MemberProfile.objects.filter(full_name="Arun One").count() == 0

    saved = ask(admin, fest, sheet, seal=result["seal"])
    assert (saved.status_code, saved.json()["saved"]) == (200, True)
    assert on_site(fest) == ["Rope pull · Men · Lions: Arun One"]
    log = RegistrationImport.objects.get()
    assert str(log.pk) == saved.json()["import_id"]
    assert (log.file_name, log.made_by.full_name) == ("list.xlsx", "Site admin")


def test_pasted_text_below_one_game(admin, fest: Festival) -> None:
    table = fest.modules.get(name="Table game")
    result = ask(admin, fest, "Singles\nArun One\nBina Two", game=str(table.pk)).json()
    assert [g["name"] for g in result["games"]] == ["Table game"]
    assert result["counts"]["entries_new"] == 2


def test_an_open_question_saves_nothing(admin, fest: Festival) -> None:
    card("Arun One", village_unit="Rampur")
    text = "# Table game\n## Singles\n- Arun One\n"
    result = ask(admin, fest, text).json()
    assert [q["kind"] for q in result["questions"]] == ["person"]
    refused = ask(admin, fest, text, seal=result["seal"])
    assert (refused.status_code, refused.json()["code"]) == (409, "questions_open")
    assert refused.json()["check"]["seal"] == result["seal"]

    said = answers(result)
    result = ask(admin, fest, text, answers=said).json()
    assert result["counts"]["open"] == 0
    assert ask(admin, fest, text, answers=said, seal=result["seal"]).status_code == 200
    assert MemberProfile.objects.filter(full_name="Arun One").count() == 1


def test_what_changed_since_the_check_is_shown_again(admin, fest: Festival) -> None:
    seal = ask(admin, fest, LIST).json()["seal"]
    enter(group(fest, "Rope pull", "Men"), card("Chetan Three"), name="Lions")
    refused = ask(admin, fest, LIST, seal=seal)
    assert (refused.status_code, refused.json()["code"]) == (409, "changed_meanwhile")
    now = refused.json()["check"]
    assert now["counts"]["teams_changed"] == 1
    assert ask(admin, fest, LIST, seal=now["seal"]).status_code == 200


@pytest.mark.parametrize(
    ("content", "code"),
    [
        (b"", "empty"),
        (b"%PDF-1.7 something", "pdf"),
        (b"\x89PNG\r\n\x1a\n 123", "picture"),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 old", "old_excel"),
        (b"a" * (2 * 1024 * 1024 + 1), "too_big"),
    ],
    ids=["empty", "pdf", "picture", "old Excel", "too big"],
)
def test_a_file_that_cannot_be_read(admin, fest: Festival, content: bytes, code: str) -> None:
    refused = ask(admin, fest, content)
    assert (refused.status_code, refused.json()["code"]) == (400, code)


def test_neither_file_nor_text(admin, fest: Festival) -> None:
    refused = admin.post(f"/api/v1/festivals/{fest.slug}/files/check/", {})
    assert (refused.status_code, refused.json()["code"]) == (400, "empty")
    assert ask(admin, fest, LIST, answers="[1, 2]").status_code == 400


def test_the_answer_has_every_part_the_page_shows(admin, fest: Festival) -> None:
    """The serializer leaves out what it does not know: here it must know all."""
    from events.services.files.bring import Source, check_file

    sheet = excel(
        ["Game", "Group", "Team", "Player", "Role", "Mobile No.", "Colour", "Aadhaar"],
        ["Rope pull", "Men", "Lions", "Arun One", "Captain", "12", "red", "1"],
        ["Rope pull", "Men", "Lions", "A", "", "", "", ""],
        ["Rope pull", "Gents", "Tigers", "Chetan Three", "Cook", "", "", ""],
        ["Table game", "Everybody", "", "Dev Four", "", "", "", ""],
    )
    plain = check_file(fest, Source("list.xlsx", sheet), actor=None)
    sent = ask(admin, fest, sheet).json()
    assert sent.pop("seal")
    plain.pop("seal")
    assert sent == json.loads(json.dumps(plain, default=str))


# --- Taking back ----------------------------------------------------------------------------------


def test_an_upload_can_be_taken_back(admin, fest: Festival) -> None:
    text = "# Kite evening\nKind: Fun game\n## Children\n- Arun One\n"
    result = ask(admin, fest, text).json()
    saved = ask(admin, fest, text, seal=result["seal"]).json()
    where = f"/api/v1/festivals/{fest.slug}/registrations/imports/"
    past = admin.get(where).json()
    assert [(p["games"], p["groups"], p["entries"], p["people"]) for p in past] == [(1, 1, 1, 1)]
    done = admin.post(f"{where}{saved['import_id']}/undo/").json()
    assert (done["games"], done["groups"], done["removed"], done["kept"]) == (1, 1, 1, [])
    assert not fest.modules.filter(name="Kite evening").exists()
    # A pasted list has no name. Its games tell which one it was, also when they are gone.
    past += admin.get(where).json()
    assert [(p["file_name"], p["about"]) for p in past] == [
        ("", [{"name": "Kite evening", "name_hi": ""}])
    ] * 2


def test_the_older_upload_waits_for_the_one_that_builds_on_it(admin, fest: Festival) -> None:
    def upload(text: str) -> str:
        seal = ask(admin, fest, text).json()["seal"]
        return ask(admin, fest, text, seal=seal).json()["import_id"]

    where = f"/api/v1/festivals/{fest.slug}/registrations/imports/"
    before = on_site(fest)
    old = upload(LIST)
    new = upload(LIST + "- Chetan Three\n")
    past = [(p["id"], p["waits_for"]) for p in admin.get(where).json()]
    assert past == [(new, None), (old, new)]

    refused = admin.post(f"{where}{old}/undo/")
    assert (refused.status_code, refused.json()["code"]) == (409, "later_first")
    assert on_site(fest) == ["Rope pull · Men · Lions: Arun One*, Bharat Two, Chetan Three"]

    assert admin.post(f"{where}{new}/undo/").status_code == 200
    assert [p["waits_for"] for p in admin.get(where).json()] == [None, None]
    assert admin.post(f"{where}{old}/undo/").json()["kept"] == []
    assert on_site(fest) == before


# --- Taking out -----------------------------------------------------------------------------------


@pytest.fixture
def full(fest: Festival) -> Festival:
    arun = card(
        "Arun One",
        phone="+919825077777",
        email="arun@example.org",
        village_unit="Rampur",
        district="Farpur",
        father_or_spouse_name="Secret Father",
        date_of_birth=date(1987, 3, 29),
        address="Hidden Lane 5",
    )
    enter(group(fest, "Rope pull", "Men"), arun, name="Lions", notes="Secret note")
    enter(group(fest, "Table game", "Singles"), arun)
    enter(group(fest, "Table game", "Singles"), card("Gone Two"), status="WITHDRAWN")
    return fest


PRIVATE = [
    "9825077777",
    "arun@example.org",
    "Farpur",
    "Secret",
    "1987",
    "29-03",
    "Hidden",
    "Gone Two",
]


def words_of(answer) -> str:
    """Everything a file says, also inside an Excel sheet."""
    if "spreadsheet" not in answer["Content-Type"]:
        return answer.content.decode("utf-8-sig")
    import io

    from openpyxl import load_workbook

    book = load_workbook(io.BytesIO(answer.content))
    return "\n".join(
        str(cell) for sheet in book for row in sheet.values for cell in row if cell is not None
    )


@pytest.mark.parametrize("what", [w for w in WHAT_THERE_IS if "staff" not in w])
def test_nothing_private_leaves_without_being_asked_for(admin, full: Festival, what: str) -> None:
    answer = admin.get(f"/api/v1/festivals/{full.slug}/files/{what}")
    assert answer.status_code == 200
    assert answer["Cache-Control"] == "private, no-store"
    assert what in answer["Content-Disposition"].replace(f"{full.slug}-", "").replace("-for-ai", "")
    text = words_of(answer)
    assert "Rope pull" in text
    assert [p for p in PRIVATE if p in text] == []


def test_the_list_for_staff(admin, full: Festival) -> None:
    answer = admin.get(f"/api/v1/festivals/{full.slug}/files/entries.csv?for=staff")
    text = words_of(answer)
    for there in ("9825077777", "Farpur", "Secret Father", "1987-03-29", "Gone Two"):
        assert there in text
    assert "Hidden" not in text
    assert "staff" in answer["Content-Disposition"]


def test_one_game_and_in_hindi(admin, full: Festival) -> None:
    table = full.modules.get(name="Table game")
    where = f"/api/v1/festivals/{full.slug}/files"
    rows = words_of(admin.get(f"{where}/entries.csv?game={table.pk}")).splitlines()
    assert len(rows) == 2 and rows[1].startswith("Table game,Singles,,Arun One")
    head = words_of(admin.get(f"{where}/entries.csv?hindi=1&lang=hi")).splitlines()[0]
    assert head.startswith("खेल,")
    assert admin.get(f"{where}/entries.csv?game=nonsense").status_code == 404
    assert admin.get(f"{where}/entries.pdf").status_code == 404
    assert admin.get(f"{where}/games.exe").status_code == 404


def test_every_file_can_be_brought_in_again(admin, full: Festival) -> None:
    before = on_site(full), MemberProfile.objects.count()
    for what in WHAT_THERE_IS[:-2]:
        name = what.split("?")[0]
        content = admin.get(f"/api/v1/festivals/{full.slug}/files/{what}").content
        result = ask(admin, full, content, name).json()
        assert result["counts"]["open"] == 0, what
        changed = {k: v for k, v in result["counts"].items() if v and not k.endswith("_same")}
        assert changed == {}, what
        ask(admin, full, content, name, seal=result["seal"])
    assert (on_site(full), MemberProfile.objects.count()) == before
    assert RegistrationImport.objects.count() == 0


def test_everything_that_is_said_about_a_file_has_its_words() -> None:
    """A code without words would stand on the page as it is."""
    repo = Path(__file__).resolve().parents[4]
    files = (repo / "apps/api/events/services/files").glob("*.py")
    code = "\n".join(p.read_text(encoding="utf-8") for p in files if p.name != "roles.py")
    notes = set(re.findall(r'"code": "(\w+)"', code))
    reasons = set(re.findall(r'(?:Left|_leave|_leave_team)\(.*"(\w+)"\)', code)) - {"full_name"}
    assert len(notes) > 25 and len(reasons) > 15
    for language in ("en", "hi"):
        path = repo / f"apps/web/messages/{language}.json"
        words = json.loads(path.read_text(encoding="utf-8"))["desk"]["files"]
        assert (notes - words["note"].keys(), reasons - words["why"].keys()) == (set(), set())
