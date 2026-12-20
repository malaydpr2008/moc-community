"""Spec 010 Part B: import members from Excel or CSV with a preview."""

from __future__ import annotations

import io
from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook, load_workbook

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.member_import import match_header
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
    manager, _ = _person("mm@samaj.test", "Manager", RoleAssignment.Role.MEMBER_MANAGER)
    rows = [["नाम", "Mobile", "Gender", "DOB", "Village"]]
    for i in range(48):
        rows.append([f"सदस्य {i}", f"98765{i:05d}", "पुरुष" if i % 2 else "Female", "15-08-1985", "X"])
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
        "सदस्य 3",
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
    manager, _ = _person("mm@samaj.test", "Manager", RoleAssignment.Role.MEMBER_MANAGER)
    card = MemberProfile.objects.create(
        full_name="Ram", phone="+919876543210", address="Old", is_guest_profile=True
    )
    csv = (
        b"Name,Phone,Email,Address,Occupation\n"
        b"Ram,098765 43210,,,Teacher\n"
        b"Shyam,9876543211,shyam@x.test,Here,\n"
        b"Shyam again,9876543211,,,\n"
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
    assert MemberProfile.objects.filter(full_name="Shyam").exists()
    assert not MemberProfile.objects.filter(full_name="Gita").exists()


@pytest.mark.django_db
def test_file_problems_and_rights_and_sample():
    manager, _ = _person("mm@samaj.test", "Manager", RoleAssignment.Role.MEMBER_MANAGER)
    editor, _ = _person("ed@samaj.test", "Editor", RoleAssignment.Role.EDITOR)
    assert _upload(manager, b"hello", name="notes.txt").json()["code"] == "file_type"
    assert _upload(manager, _xlsx([["Phone"], ["9876543210"]])).json()["code"] == "no_name_column"
    assert _upload(manager, b"not a zip", name="x.xlsx").json()["code"] == "unreadable"
    assert _upload(editor, _xlsx([["Name"], ["A"]])).status_code == 403

    res = manager.get("/api/v1/admin/members/import/sample/")
    assert res.status_code == 200
    sheet = load_workbook(io.BytesIO(res.content)).active
    assert [c.value for c in sheet[1]][:2] == ["Name / नाम", "Phone / फ़ोन"]
    # The sample itself imports cleanly.
    data = _upload(manager, res.content).json()
    assert data["counts"]["new"] == 1
    assert editor.get("/api/v1/admin/members/import/sample/").status_code == 403
