"""Spec 033 FR-026: one row per person, as a sheet. Staff only: it holds phones and fathers."""

from __future__ import annotations

import io
from typing import Any

from openpyxl import Workbook

from events.models import Festival
from events.services.excel_io import _append_safe_row, _style_header
from events.services.people import games_of, people_of

COLUMNS = [
    ("Person No. / व्यक्ति नंबर", 18),
    ("Invoice No. / बिल नंबर", 18),
    ("Name / नाम", 28),
    ("Name (HI) / नाम (हिंदी)", 28),
    ("Village / गाँव", 20),
    ("Father or husband / पिता या पति", 28),
    ("Phone / फ़ोन", 18),
    ("Birth date / जन्म तिथि", 20),
    ("How many games / कितने खेल", 16),
    ("Main games / मुख्य खेल", 40),
    ("Cultural / सांस्कृतिक", 40),
    ("Fun games / मनोरंजक खेल", 30),
    ("Fee ₹ / शुल्क", 12),
    ("Why no fee / शुल्क क्यों नहीं", 34),
    ("Over limit / सीमा से ज़्यादा", 18),
    ("STAFF ONLY / केवल स्टाफ़", 24),
]

SHARING_COLUMNS = [
    ("Game / खेल", 30),
    ("Another game / दूसरा खेल", 30),
    ("How many people / कितने लोग", 20),
    ("Who / कौन", 90),
]

REASONS = {
    "STUDIES": "Good studies / अच्छी पढ़ाई",
    "ACHIEVEMENT": "Extraordinary achievement / विशेष उपलब्धि",
    "OTHER": "Other / अन्य",
    "NOMINATION": "Approved nomination / स्वीकृत नामांकन",
}


def _why_no_fee(waivers: list[dict[str, str]]) -> str:
    return ", ".join(
        f"{REASONS[w['reason']]}: {w['note']}" if w["note"] else REASONS[w["reason"]]
        for w in waivers
    )


def _games(rows: list[dict[str, str]]) -> str:
    return ", ".join(
        f"{r['name'] or r['name_hi']} ({r['group'] or r['group_hi']})"
        if r["group"] or r["group_hi"]
        else r["name"] or r["name_hi"]
        for r in rows
    )


def _add_sharing(book: Workbook, page: dict[str, Any]) -> None:
    """Spec 037 FR-012: games that need the same people, for whoever makes the schedule."""
    names = {p["member_id"]: f"{p['name']} ({p['person_number']})" for p in page["people"]}
    sheet = book.create_sheet("Games sharing players")
    _append_safe_row(sheet, [title for title, _ in SHARING_COLUMNS])
    for row in page["sharing"]:
        _append_safe_row(
            sheet,
            [
                row["one"]["name"] or row["one"]["name_hi"],
                row["two"]["name"] or row["two"]["name_hi"],
                len(row["member_ids"]),
                ", ".join(names[i] for i in row["member_ids"] if i in names),
            ],
        )
    _style_header(sheet, [width for _, width in SHARING_COLUMNS])


def people_list_xlsx(festival: Festival) -> bytes:
    page = people_of(festival)
    book = Workbook()
    sheet = book.active
    sheet.title = "People - staff only"
    _append_safe_row(sheet, [title for title, _ in COLUMNS])
    for p in page["people"]:
        _append_safe_row(
            sheet,
            [
                p["person_number"],
                p["invoice_number"],
                p["name"],
                p["name_hi"],
                p["village_unit"],
                p["father_or_spouse_name"],
                p["phone"],
                "" if p["has_birth_date"] else "MISSING / नहीं है",
                games_of(p),
                _games(p["games"]),
                _games(p["cultural"]),
                _games(p["fun"]),
                p["total"],
                _why_no_fee(p["waivers"]),
                "YES / हाँ" if p["over_limit"] else "",
            ],
        )
    _style_header(sheet, [width for _, width in COLUMNS])
    _add_sharing(book, page)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
