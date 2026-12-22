"""Spec 033 FR-026: one row per person, as a sheet. Staff only: it holds phones and fathers."""

from __future__ import annotations

import io

from openpyxl import Workbook

from events.models import Festival
from events.services.excel_io import _append_safe_row, _style_header
from events.services.people import people_of

COLUMNS = [
    ("Invoice No. / बिल नंबर", 18),
    ("Name / नाम", 28),
    ("Name (HI) / नाम (हिंदी)", 28),
    ("Village / गाँव", 20),
    ("Father or husband / पिता या पति", 28),
    ("Phone / फ़ोन", 18),
    ("Main games / मुख्य खेल", 40),
    ("Cultural / सांस्कृतिक", 40),
    ("Fun games / मनोरंजक खेल", 30),
    ("Fee ₹ / शुल्क", 12),
    ("Paid ₹ / जमा", 12),
    ("Due ₹ / बाकी", 12),
    ("Over limit / सीमा से ज़्यादा", 18),
    ("STAFF ONLY / केवल स्टाफ़", 24),
]


def _games(rows: list[dict[str, str]]) -> str:
    return ", ".join(
        f"{r['name'] or r['name_hi']} ({r['group'] or r['group_hi']})"
        if r["group"] or r["group_hi"]
        else r["name"] or r["name_hi"]
        for r in rows
    )


def people_list_xlsx(festival: Festival) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "People - staff only"
    _append_safe_row(sheet, [title for title, _ in COLUMNS])
    for p in people_of(festival)["people"]:
        _append_safe_row(
            sheet,
            [
                p["invoice_number"],
                p["name"],
                p["name_hi"],
                p["village_unit"],
                p["father_or_spouse_name"],
                p["phone"],
                _games(p["games"]),
                _games(p["cultural"]),
                _games(p["fun"]),
                p["total"],
                p["paid_amount"],
                p["balance_due"],
                "YES / हाँ" if p["over_limit"] else "",
            ],
        )
    _style_header(sheet, [width for _, width in COLUMNS])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
