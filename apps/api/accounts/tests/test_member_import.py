"""Spec 010 Part B: import members from Excel or CSV with a preview."""

from __future__ import annotations

import io
import json
from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook, load_workbook

from accounts.models import MemberProfile, RoleAssignment, community_today
from accounts.services.member_import import (
    _same_identity_with_namesake_isolation,
    is_sensitive_ignored_header,
    match_header,
)
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry


def _xlsx(rows: list[list]) -> bytes:
    book = Workbook()
    for row in rows:
        book.active.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _upload(client, content: bytes, name="members.xlsx", mode="preview", on_match="update"):  # noqa: ANN001, ANN202
    return client.post(
        "/api/v1/admin/members/import/",
        {"file": SimpleUploadedFile(name, content), "mode": mode, "on_match": on_match},
        format="multipart",
    )


def test_headers_in_english_or_hindi():
    assert match_header("Name / नाम") == "full_name"
    assert match_header("Mobile No.") == "phone"
    assert match_header("फोन*") == "phone"
    assert match_header("जन्म तिथि") == "date_of_birth"
    assert match_header("Village") == "village_unit"
    assert match_header("UnknownColumnXYZ") is None


@pytest.mark.django_db
def test_preview_then_import_then_same_sheet_again():
    manager, _ = _person("mm@samaj.test", "Manager", RoleAssignment.Role.ADMIN)
    rows = [["नाम", "Mobile", "Gender", "DOB", "Village"]]
    for i in range(48):
        rows.append([f"आशा {i}", f"98765{i:05d}", "पुरुष" if i % 2 else "Female", "15-08-1985", "X"])
    rows.append(["", "9000000001", "", "", ""])  # no name
    rows.append(["Bad Phone", "12345", "", "", ""])
    rows.append(["", "", "", "", ""])  # empty rows are ignored
    content = _xlsx(rows)

    res = _upload(manager, content)
    assert res.status_code == 200, res.content
    data = res.json()
    assert data["saved"] is False
    assert data["counts"] == {
        "new": 48,
        "update": 0,
        "same": 0,
        "skip": 0,
        "problem": 2,
        "entries_new": 0,
    }
    assert data["columns"] == {
        "matched": ["full_name", "phone", "gender", "date_of_birth", "village_unit"],
        "unknown": [],
        "ignored_sensitive": [],
        "not_read": [],
    }
    problems = [r for r in data["rows"] if r["status"] == "problem"]
    assert [(p["row"], p["problems"][0]["code"]) for p in problems] == [
        (50, "name_missing"),
        (51, "phone"),
    ]
    assert MemberProfile.objects.filter(is_guest_profile=True).count() == 0  # preview saves nothing

    data = _upload(manager, content, mode="import").json()
    assert data["saved"] is True
    card = MemberProfile.objects.get(phone="+919876500003")
    assert (card.full_name, card.gender, card.date_of_birth) == (
        "आशा 3",
        "MALE",
        date(1985, 8, 15),
    )
    assert card.claim_code and card.is_guest_profile
    entry = HistoryEntry.objects.get(action="member.import")
    assert (entry.target_label, entry.changes) == (
        "members.xlsx",
        {"added": 48, "updated": 0, "problems": 2, "entries": 0},
    )

    again = _upload(manager, content).json()
    assert again["counts"]["new"] == 0
    assert again["counts"]["same"] == 48


@pytest.mark.django_db
def test_existing_members_update_or_skip_and_sheet_repeats():
    manager, _ = _person("mm@samaj.test", "Manager", RoleAssignment.Role.ADMIN)
    card = MemberProfile.objects.create(
        full_name="Ram", phone="+919876543210", address="Old", is_guest_profile=True
    )
    csv = (
        b"Name,Phone,Email,Address,Occupation\n"
        b"Ram,098765 43210,,,Teacher\n"
        b"Shyam,9876543211,shyam@x.test,Here,\n"
        b"Shyam,9876543211,,,\n"
        b"Gita,,shyam@x.test,,\n"
    )
    data = _upload(manager, csv, name="list.csv").json()
    status = {r["row"]: (r["status"], r["changes"], r["problems"]) for r in data["rows"]}
    assert status[2] == ("update", ["work_occupation"], [])  # empty address keeps "Old"
    assert status[3][0] == "new"
    assert status[4][2] == [{"code": "same_phone", "row": 3}]
    assert status[5][2] == [{"code": "same_email", "row": 3}]

    skipped = _upload(manager, csv, name="list.csv", on_match="skip").json()
    assert skipped["rows"][0]["status"] == "skip"

    _upload(manager, csv, name="list.csv", mode="import")
    card.refresh_from_db()
    assert (card.address, card.work_occupation, card.version) == ("Old", "Teacher", 2)
    assert MemberProfile.objects.filter(full_name="Shyam").count() == 1
    assert not MemberProfile.objects.filter(full_name="Gita").exists()


@pytest.mark.django_db
def test_shared_family_phone_imports_cleanly_and_namesakes_warn():
    manager, _ = _person("mm@samaj.test", "Manager", RoleAssignment.Role.ADMIN)
    existing_father = MemberProfile.objects.create(
        full_name="Ramesh Patel",
        father_or_spouse_name="Mohan Patel",
        village_unit="Rampur",
        phone="+919876500111",
        is_guest_profile=True,
    )
    existing_namesake = MemberProfile.objects.create(
        full_name="Kiran Shah",
        father_or_spouse_name="Suresh Shah",
        village_unit="East Unit",
        phone="+919876500222",
        is_guest_profile=True,
    )
    csv = (
        b"Name,Phone,Father,Village,Occupation\n"
        # Matches existing (phone + same name) -> update cleanly
        b"Ramesh Patel,098765 00111,Mohan Patel,Rampur,Farmer\n"
        # Family member sharing the exact same phone with a different name -> new, zero errors
        b"Priya Patel,9876500111,Ramesh Patel,Rampur,Teacher\n"
        # Two brand-new family members sharing a phone -> both new, zero same_phone errors
        b"Amit Joshi,9876500333,Dinesh Joshi,West Unit,\n"
        b"Neha Joshi,9876500333,Dinesh Joshi,West Unit,\n"
        # Duplicate (same phone + same name) in the same sheet -> still rejected with same_phone
        b"Amit Joshi,9876500333,Dinesh Joshi,West Unit,\n"
        # Same name with insufficient details -> kept new with non-blocking possible_duplicate
        b"Kiran Shah,9876500444,,,\n"
        # Same name + matching father & village but different phone -> updates with phone_conflict
        b"Kiran Shah,9876500555,Suresh Shah,East Unit,Doctor\n"
    )
    preview = _upload(manager, csv, name="family.csv").json()
    rows = {r["row"]: r for r in preview["rows"]}
    assert preview["saved"] is False

    assert rows[2]["status"] == "update"
    assert rows[2]["changes"] == ["work_occupation"]
    assert rows[2]["problems"] == []

    assert rows[3]["status"] == "new"
    assert rows[3]["problems"] == []

    assert rows[4]["status"] == "new"
    assert rows[4]["problems"] == []

    assert rows[5]["status"] == "new"
    assert rows[5]["problems"] == []

    assert rows[6]["status"] == "problem"
    assert rows[6]["problems"] == [{"code": "same_phone", "row": 4}]

    assert rows[7]["status"] == "new"
    assert rows[7]["problems"] == []
    assert any(w["code"] == "possible_duplicate" for w in rows[7]["warnings"])

    assert rows[8]["status"] == "update"
    assert rows[8]["existing_id"] == str(existing_namesake.id)
    assert any(w["code"] == "phone_conflict" for w in rows[8]["warnings"])
    assert "phone" not in rows[8]["changes"]

    saved = _upload(manager, csv, name="family.csv", mode="import").json()
    assert saved["saved"] is True
    existing_father.refresh_from_db()
    assert existing_father.work_occupation == "Farmer"
    assert MemberProfile.objects.filter(full_name="Priya Patel", phone="+919876500111").exists()
    assert MemberProfile.objects.filter(full_name="Amit Joshi", phone="+919876500333").count() == 1
    assert MemberProfile.objects.filter(full_name="Neha Joshi", phone="+919876500333").exists()
    assert MemberProfile.objects.filter(full_name="Kiran Shah").count() == 2
    existing_namesake.refresh_from_db()
    assert existing_namesake.work_occupation == "Doctor"
    assert existing_namesake.phone == "+919876500222"


@pytest.mark.django_db
def test_shared_family_phone_cap_isolation():
    from events.models import ActivityModule, EventCategory, Festival

    manager, _ = _person("mm-cap@samaj.test", "Manager", RoleAssignment.Role.ADMIN)
    fest = Festival.objects.create(
        title="Family Meet", slug="family-meet", max_sports_per_person=2, is_published=True
    )
    for idx, name in enumerate(("Alpha", "Beta", "Gamma")):
        mod = ActivityModule.objects.create(
            festival=fest, name=name, kind=ActivityModule.Kind.GAME, display_order=idx
        )
        EventCategory.objects.create(
            module=mod, name="Open Solo", entry_type=EventCategory.EntryType.SOLO
        )

    csv = (
        b"Name,Phone,Entries\n"
        b"Father One,9876500777,Alpha - Open Solo; Beta - Open Solo\n"
        b"Son One,9876500777,Gamma - Open Solo\n"
    )
    res = manager.post(
        "/api/v1/admin/members/import/",
        {
            "file": SimpleUploadedFile("fam_cap.csv", csv),
            "mode": "preview",
            "festival": fest.slug,
        },
        format="multipart",
    )
    assert res.status_code == 200, res.content
    rows = {r["row"]: r for r in res.json()["rows"]}
    assert rows[2]["problems"] == []
    assert rows[3]["problems"] == []
    assert not any(w["code"] == "entry_limit_exceeded" for w in rows[2]["warnings"])
    assert not any(w["code"] == "entry_limit_exceeded" for w in rows[3]["warnings"])


@pytest.mark.django_db
def test_file_problems_and_rights_and_sample():
    manager, _ = _person("mm@samaj.test", "Manager", RoleAssignment.Role.ADMIN)
    writer, _ = _person("ed@samaj.test", "Writer", RoleAssignment.Role.JOURNALIST)
    assert _upload(manager, b"hello", name="notes.txt").json()["code"] == "no_name_column"
    assert _upload(manager, _xlsx([["Phone"], ["9876543210"]])).json()["code"] == "no_name_column"
    assert _upload(manager, b"PK\x03\x04 broken", name="x.xlsx").json()["code"] == "unreadable"
    assert _upload(manager, b"%PDF-1.7 a list", name="x.pdf").json()["code"] == "pdf"
    assert _upload(writer, _xlsx([["Name"], ["A"]])).status_code == 403

    res = manager.get("/api/v1/admin/members/import/sample/")
    assert res.status_code == 200
    sheet = load_workbook(io.BytesIO(res.content)).active
    assert [c.value for c in sheet[1]][:2] == ["Name / नाम", "Phone / फ़ोन"]
    # The filled row of the sample only shows how it is done: it is nobody.
    data = _upload(manager, res.content).json()
    assert data["rows"] == []
    assert data["columns"]["unknown"] == [] and data["columns"]["not_read"] == []
    # A sample that was given out before spec 076, with one person written below the example.
    head = [c.value for c in sheet[1]][:9]
    old = ["Ramesh Kumar", "98765 43210", "", "Male", "15-08-1985", "Main road", "Farmer",
           "Mohan Lal", "Example Village"]  # fmt: skip
    mine = ["Ramesh Kumar", "98765 43210", "", "", "", "", "", "", "Rampura"]
    data = _upload(manager, _xlsx([head, old, mine])).json()
    assert [(r["row"], r["village_unit"]) for r in data["rows"]] == [(3, "Rampura")]
    assert writer.get("/api/v1/admin/members/import/sample/").status_code == 403


@pytest.mark.django_db
def test_sensitive_hindi_and_english_headers_are_ignored():
    manager, _ = _person("mm-sens@samaj.test", "Manager", RoleAssignment.Role.ADMIN)
    sensitive_headers = [
        "पैन",
        "पैन नंबर",
        "पैन नम्बर",
        "पैन कार्ड",
        "पासपोर्ट",
        "पासपोर्ट नंबर",
        "पासपोर्ट नम्बर",
        "पासपोर्ट संख्या",
        "यूआईडी",
        "आधार नं.",
        "आधार नं",
        "UID No",
        "UID Number",
        "PAN ID",
    ]
    for hdr in sensitive_headers:
        assert is_sensitive_ignored_header(hdr) is True, hdr

    header_row = ["Name", *sensitive_headers]
    content = _xlsx([header_row, ["Test Player", *["secret"] * len(sensitive_headers)]])
    res = _upload(manager, content)
    assert res.status_code == 200, res.content
    cols = res.json()["columns"]
    assert cols["unknown"] == []
    assert cols["ignored_sensitive"] == sensitive_headers


@pytest.mark.django_db
def test_same_village_different_father_namesakes_do_not_pool_waiting_caps():
    from events.models import ActivityModule, EventCategory, Festival, RegistrationRequest

    assert (
        _same_identity_with_namesake_isolation(
            "ram kumar", "mohan", "rampur", "", "ram kumar", "sohan", "rampur", ""
        )
        is False
    )
    assert (
        _same_identity_with_namesake_isolation(
            "ram kumar", "mohan", "rampur", "", "ram kumar", "mohan", "sitapur", ""
        )
        is False
    )
    assert (
        _same_identity_with_namesake_isolation(
            "ram kumar", "mohan", "rampur", "", "ram kumar", "mohan", "rampur", ""
        )
        is True
    )
    assert (
        _same_identity_with_namesake_isolation(
            "ram kumar", "", "rampur", "", "ram kumar", "mohan", "rampur", ""
        )
        is True
    )
    assert (
        _same_identity_with_namesake_isolation(
            "ram kumar", "", "", "+919876500111", "ram kumar", "", "", "+919876500111"
        )
        is True
    )
    assert (
        _same_identity_with_namesake_isolation(
            "ram kumar", "", "", "+919876500111", "shyam kumar", "", "", "+919876500111"
        )
        is False
    )

    manager, _ = _person("mm-ns@samaj.test", "Manager", RoleAssignment.Role.ADMIN)
    fest = Festival.objects.create(
        title="Namesake Meet", slug="namesake-meet", max_sports_per_person=1, is_published=True
    )
    mod_a = ActivityModule.objects.create(
        festival=fest, name="Carrom", kind=ActivityModule.Kind.GAME, display_order=0
    )
    mod_b = ActivityModule.objects.create(
        festival=fest, name="Chess", kind=ActivityModule.Kind.GAME, display_order=1
    )
    cat_a = EventCategory.objects.create(
        module=mod_a, name="Open Solo", entry_type=EventCategory.EntryType.SOLO
    )
    EventCategory.objects.create(
        module=mod_b, name="Open Solo", entry_type=EventCategory.EntryType.SOLO
    )
    RegistrationRequest.objects.create(
        festival=fest,
        reference_code="REG-NS001",
        full_name="Ram Kumar",
        father_or_spouse_name="Mohan",
        village_unit="Rampur",
        status=RegistrationRequest.Status.WAITING,
        items=[{"category_id": str(cat_a.id)}],
    )

    csv = (
        b"Name,Father Name,Village,Entries\n"
        b"Ram Kumar,Sohan,Rampur,Chess - Open Solo\n"
        b"Ram Kumar,Mohan,Rampur,Chess - Open Solo\n"
    )
    res = manager.post(
        "/api/v1/admin/members/import/",
        {
            "file": SimpleUploadedFile("namesake.csv", csv),
            "mode": "preview",
            "festival": fest.slug,
        },
        format="multipart",
    )
    assert res.status_code == 200, res.content
    payload = res.json()
    assert "father_or_spouse_name" in payload["columns"]["matched"]
    rows = {r["row"]: r for r in payload["rows"]}
    assert not any(w["code"] == "entry_limit_exceeded" for w in rows[2]["warnings"])
    assert any(w["code"] == "entry_limit_exceeded" for w in rows[3]["warnings"])


@pytest.mark.django_db
def test_an_event_admin_imports_nobody():
    """T077: Only site admins bring in a list of people."""
    from rest_framework.test import APIClient

    from accounts.models import User
    from events.models import ActivityModule, EventCategory, EventRegistration, Festival

    fest_a = Festival.objects.create(title="Import Fest A", slug="import-fest-a", is_published=True)
    fest_b = Festival.objects.create(title="Import Fest B", slug="import-fest-b", is_published=True)
    mod_b = ActivityModule.objects.create(festival=fest_b, name="Carrom")
    EventCategory.objects.create(
        module=mod_b, name="Open Solo", entry_type=EventCategory.EntryType.SOLO
    )

    scoped_u = User.objects.create_user(email="scoped-mm-import@samaj.test")
    scoped_p = MemberProfile.objects.create(user=scoped_u, full_name="Scoped MM")
    RoleAssignment.objects.create(
        member=scoped_p,
        role=RoleAssignment.Role.EVENT_ADMIN,
        scope_festival_id=fest_a.id,
    )
    scoped_client = APIClient()
    scoped_client.force_authenticate(user=scoped_u)

    csv = b"Name,Entries\nScoped Target,Carrom - Open Solo\n"
    scoped_res = scoped_client.post(
        "/api/v1/admin/members/import/",
        {
            "file": SimpleUploadedFile("scoped.csv", csv),
            "mode": "import",
            "festival": fest_b.slug,
        },
        format="multipart",
    )
    assert scoped_res.status_code == 403, scoped_res.content
    assert not MemberProfile.objects.filter(full_name="Scoped Target").exists()
    assert EventRegistration.objects.filter(category__module__festival=fest_b).count() == 0

    global_manager, _ = _person(
        "global-mm-import@samaj.test", "Global MM", RoleAssignment.Role.ADMIN
    )
    global_res = global_manager.post(
        "/api/v1/admin/members/import/",
        {
            "file": SimpleUploadedFile("global.csv", csv),
            "mode": "preview",
            "festival": fest_b.slug,
        },
        format="multipart",
    )
    assert global_res.status_code == 200, global_res.content
    assert global_res.json()["counts"]["entries_new"] == 1
    assert global_res.json()["rows"][0]["entries"][0]["status"] == "new"


# --- Spec 076: read like every other file of the site -------------------------------------------


def _rows(data: dict) -> list[tuple]:
    return [(r["row"], r["name"], r["phone"], r["status"]) for r in data["rows"]]


TWO = [["Asha One", "98250 00001"], ["Bina Two", "98250 00002"]]
KINDS = {
    "semicolons.csv": b"Name;Mobile No.\nAsha One;98250 00001\nBina Two;98250 00002\n",
    "tabs.csv": "Name\tMobile\nAsha One\t98250 00001\nBina Two\t98250 00002\n".encode("utf-16"),
    "list.txt": b"Name, Phone\nAsha One, 98250 00001\nBina Two, 98250 00002\n",
    "list.md": b"| Name | Phone |\n|---|---|\n| Asha One | 98250 00001 |\n"
    b"| Bina Two | 98250 00002 |\n",
    "list.json": json.dumps([{"name": n, "phone": p} for n, p in TWO]).encode(),
    "list.xlsx": _xlsx([["Player Name", "WhatsApp No."], ["Asha One", 9825000001.0], TWO[1]]),
}


@pytest.mark.django_db
@pytest.mark.parametrize("name", KINDS)
def test_every_kind_of_file_is_read(name: str):
    manager, _ = _person("mm-kinds@samaj.test", "Manager", RoleAssignment.Role.ADMIN)
    rows = _upload(manager, KINDS[name], name=name).json()["rows"]
    assert [(r["name"], r["phone"], r["status"]) for r in rows] == [
        ("Asha One", "+919825000001", "new"),
        ("Bina Two", "+919825000002", "new"),
    ]


@pytest.mark.django_db
def test_the_games_of_a_person_in_json_stay_in_one_row():
    manager, _ = _person("mm-json@samaj.test", "Manager", RoleAssignment.Role.ADMIN)
    rows = [{"name": "Asha One", "phone": "9825000001", "games": ["Net", "Ball"]}]
    data = _upload(manager, json.dumps(rows).encode(), name="list.json").json()
    assert [(r["name"], r["status"], r["problems"]) for r in data["rows"]] == [
        ("Asha One", "new", [])
    ]
    assert "entries" in data["columns"]["matched"]


@pytest.mark.django_db
def test_titles_empty_lines_and_sums_do_no_harm_and_the_lines_keep_their_numbers():
    manager, _ = _person("mm-lines@samaj.test", "Manager", RoleAssignment.Role.ADMIN)
    content = _xlsx(
        [
            ["Members of the north side"],
            [],
            ["S.No.", "Name", "Phone", "House"],
            [1, "Asha One", "98250 00001", 5, "Rampur"],  # nobody wrote what this column is
            [],
            [2, "Bina Two", "12", 7],
            [3, None, None, None],  # numbered, but nobody written yet
            ["S.No.", "Name", "Phone", "House"],  # the head once more, on a second page
            [4, "Chaya Three", "98250 00003", 9],
            ["Total", 3, None, None],
        ]
    )
    data = _upload(manager, content).json()
    assert _rows(data) == [
        (4, "Asha One", "+919825000001", "new"),
        (6, "Bina Two", "", "problem"),
        (9, "Chaya Three", "+919825000003", "new"),
    ]
    # A column of serial numbers is no column that was forgotten. One without a name is.
    assert data["columns"]["unknown"] == ["House", "E"]


@pytest.mark.django_db
def test_people_on_several_sheets_are_all_read():
    manager, _ = _person("mm-sheets@samaj.test", "Manager", RoleAssignment.Role.ADMIN)
    book = Workbook()
    book.active.title = "Men"
    for row in (["Name", "Phone"], ["Arun One", "98250 00001"]):
        book.active.append(row)
    for row in (["Name", "Phone"], ["Bina Two", "98250 00002"], ["Arun One", "98250 00001"]):
        (book["Women"] if "Women" in book.sheetnames else book.create_sheet("Women")).append(row)
    book.create_sheet("Remarks").append(["Please check the numbers"])
    out = io.BytesIO()
    book.save(out)

    data = _upload(manager, out.getvalue()).json()
    assert [(r["sheet"], r["row"], r["name"]) for r in data["rows"]] == [
        ("Men", 2, "Arun One"),
        ("Women", 2, "Bina Two"),
        ("Women", 3, "Arun One"),
    ]
    assert data["rows"][2]["problems"] == [{"code": "same_phone", "row": 2, "sheet": "Men"}]
    assert data["columns"]["not_read"] == ["Remarks"]


@pytest.mark.django_db
def test_letters_and_lost_names_are_nobody():
    manager, _ = _person("mm-letters@samaj.test", "Manager", RoleAssignment.Role.ADMIN)
    content = _xlsx([["Name"], ["A"], ["Player 3"], ["??? ??"], ["Asha One"]])
    data = _upload(manager, content, mode="import").json()
    assert [[p["code"] for p in r["problems"]] for r in data["rows"]] == [
        ["not_a_name"],
        ["not_a_name"],
        ["letters"],
        [],
    ]
    assert MemberProfile.objects.filter(is_guest_profile=True).count() == 1


@pytest.mark.django_db
def test_a_number_beside_a_name_never_becomes_part_of_it():
    """Names and villages are for everybody to see, a phone number is not."""
    manager, _ = _person("mm-private@samaj.test", "Manager", RoleAssignment.Role.ADMIN)
    content = _xlsx(
        [
            ["Name", "Village", "Father"],
            ["Asha One 98250 77001", "Rampura 98250 77002", "Mohan Nine 98250 77003"],
            ["Bina Two (DOB 12 May 1990)", "Devpura", ""],
            ["Chaya Three / छाया तीन", "Rampura", ""],
        ]
    )
    assert _upload(manager, content, mode="import").json()["counts"]["new"] == 3
    cards = MemberProfile.objects.filter(is_guest_profile=True)
    shown = " ".join(
        str(v)
        for row in cards.values_list("full_name", "full_name_hi", "village_unit")
        for v in row
    )
    assert "77001" not in shown and "77002" not in shown and "1990" not in shown
    asha = cards.get(full_name="Asha One")
    assert (asha.phone, asha.village_unit) == ("+919825077001", "Rampura")
    assert cards.get(full_name="Bina Two").date_of_birth == date(1990, 5, 12)
    assert cards.get(full_name="Chaya Three").full_name_hi == "छाया तीन"


@pytest.mark.django_db
def test_ages_and_dates_as_people_write_them():
    manager, _ = _person("mm-dates@samaj.test", "Manager", RoleAssignment.Role.ADMIN)
    year = community_today().year
    written = [
        ("15 Aug 1985", (date(1985, 8, 15), None)),
        ("15-Aug-85", (date(1985, 8, 15), None)),
        ("15/08/60", (date(1960, 8, 15), None)),
        (31274, (date(1985, 8, 15), None)),  # as Excel keeps a day
        (1985, (None, year - 1985)),  # only the year is known: no day in 1905
        ("38 (DOB: 12-05-1988)", (date(1988, 5, 12), 38)),
        ("45 yrs", (None, 45)),
        ("60+", (None, 60)),
    ]
    rows = [["Name", "Age / DOB"], *[[f"Asha {i}", v] for i, (v, _) in enumerate(written)]]
    data = _upload(manager, _xlsx(rows), mode="import").json()
    assert data["counts"]["problem"] == 0, data["rows"]
    for i, (value, wanted) in enumerate(written):
        card = MemberProfile.objects.get(full_name=f"Asha {i}")
        assert (card.date_of_birth, card.approx_age) == wanted, value


@pytest.mark.django_db
def test_two_numbers_in_one_cell_and_more_words_for_a_person():
    manager, _ = _person("mm-two@samaj.test", "Manager", RoleAssignment.Role.ADMIN)
    content = _xlsx(
        [
            ["Name", "Phone", "Gender"],
            ["Asha One", "98250 00001 / 98250 00002", "Girl"],
            ["Arun Two", "9.19825E+11", "Gents"],
        ]
    )
    rows = _upload(manager, content).json()["rows"]
    assert (rows[0]["phone"], rows[0]["problems"]) == ("+919825000001", [])
    # A spreadsheet dropped the last digits: a guess would be somebody else's number.
    assert [p["code"] for p in rows[1]["problems"]] == ["phone"]


@pytest.mark.django_db
def test_the_staff_list_of_an_event_is_read_with_its_games():
    from events.models import ActivityModule, EventCategory, Festival

    manager, _ = _person("mm-games@samaj.test", "Manager", RoleAssignment.Role.ADMIN)
    fest = Festival.objects.create(title="Meet", slug="meet-list", is_published=True)
    game = ActivityModule.objects.create(festival=fest, name="Alpha")
    for name in ("Open Solo", "Women Solo"):
        EventCategory.objects.create(module=game, name=name, entry_type="SOLO")
    rows = [["Game", "Group", "Player", "Village"], ["Alpha", "Women Solo", "Asha One", "Rampura"]]
    res = manager.post(
        "/api/v1/admin/members/import/",
        {
            "file": SimpleUploadedFile("a.xlsx", _xlsx(rows)),
            "mode": "preview",
            "festival": fest.slug,
        },
        format="multipart",
    )
    entries = res.json()["rows"][0]["entries"]
    assert [(e["status"], e["game"], e["group"]) for e in entries] == [
        ("new", "Alpha", "Women Solo")
    ]


@pytest.mark.django_db
def test_columns_as_people_call_them():
    """With "Names" above the column nobody came in."""
    manager, _ = _person("mm@samaj.test", "Manager", RoleAssignment.Role.ADMIN)
    rows = [
        ["Sr.No.", "Names", "Gaon", "Mob. No.", "Father's Name", "Age (Years)"],
        [1, "Asha One", "Rampura", "9800000001", "Bharat One", 34],
        [2, "Bina Two", "Sitapur", "", "", ""],
    ]
    data = _upload(manager, _xlsx(rows), mode="import").json()
    assert (data["counts"]["new"], data["columns"]["unknown"]) == (2, [])
    person = MemberProfile.objects.get(full_name="Asha One")
    assert (person.village_unit, person.phone[-10:]) == ("Rampura", "9800000001")
    assert person.father_or_spouse_name == "Bharat One"
