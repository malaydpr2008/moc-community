"""Spec 010 US2: load member cards from an Excel or CSV sheet, with a preview first.

Columns are matched by their header (English or Hindi, any order); unknown columns are listed and
ignored. Each row becomes "new", "update", "same" (nothing to change), "skip" or "problem" (with
reasons). Nothing is saved until `run_import(..., save=True)`, which saves every good row in one
transaction and writes one history entry.
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Q

from accounts.models import MemberProfile
from accounts.services.guests import generate_claim_code
from accounts.services.phones import normalize_phone
from core.history import record

MAX_ROWS = 2000
MAX_BYTES = 2 * 1024 * 1024
FIELDS = ["full_name", "phone", "email", "gender", "date_of_birth", "address", "work_occupation"]

# Header words people use, matched after lower-casing and dropping marks like "*" and ":".
HEADERS: dict[str, list[str]] = {
    "full_name": ["name", "full name", "member name", "member", "नाम", "पूरा नाम", "सदस्य का नाम"],
    "phone": [
        "phone",
        "mobile",
        "phone number",
        "mobile number",
        "mobile no",
        "phone no",
        "contact",
        "फ़ोन",
        "फोन",
        "मोबाइल",
        "मोबाइल नंबर",
        "फ़ोन नंबर",
        "फोन नंबर",
    ],
    "email": ["email", "e-mail", "email address", "ईमेल"],
    "gender": ["gender", "sex", "लिंग"],
    "date_of_birth": [
        "date of birth",
        "dob",
        "birth date",
        "birthday",
        "जन्म तिथि",
        "जन्मतिथि",
        "जन्म दिनांक",
    ],
    "address": ["address", "पता"],
    "work_occupation": [
        "occupation",
        "work",
        "profession",
        "job",
        "काम",
        "व्यवसाय",
        "काम या व्यवसाय",
        "पेशा",
    ],
}
SAMPLE_HEADERS = {
    "full_name": "Name / नाम",
    "phone": "Phone / फ़ोन",
    "email": "Email / ईमेल",
    "gender": "Gender / लिंग",
    "date_of_birth": "Date of birth / जन्म तिथि",
    "address": "Address / पता",
    "work_occupation": "Occupation / व्यवसाय",
}
GENDERS = {
    "male": "MALE",
    "m": "MALE",
    "man": "MALE",
    "पुरुष": "MALE",
    "पु": "MALE",
    "female": "FEMALE",
    "f": "FEMALE",
    "woman": "FEMALE",
    "महिला": "FEMALE",
    "स्त्री": "FEMALE",
    "other": "OTHER",
    "अन्य": "OTHER",
}
DATE_FORMATS = ["%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%m-%y", "%d/%m/%y"]


class ImportFileError(Exception):
    """The file itself cannot be read (wrong type, too big, no name column)."""

    def __init__(self, code: str, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.params = params


def _key(text: Any) -> str:
    value = unicodedata.normalize("NFC", str(text or "")).strip().lower()
    value = re.sub(r"[*:()\[\]]", " ", value)
    return re.sub(r"\s+", " ", value).strip()


_ALIASES = {_key(alias): name for name, aliases in HEADERS.items() for alias in aliases}


def match_header(text: Any) -> str | None:
    """`Name / नाम`, `Mobile No.`, `फ़ोन*` → the field, or None."""
    for part in [text, *str(text or "").split("/")]:
        key = _key(part).rstrip(".")
        if key in _ALIASES:
            return _ALIASES[key]
    return None


def read_sheet(name: str, content: bytes) -> list[list[Any]]:
    """All rows of the first sheet (xlsx) or the CSV, as lists of cell values."""
    if len(content) > MAX_BYTES:
        raise ImportFileError("too_big")
    lower = name.lower()
    if lower.endswith(".xlsx"):
        from openpyxl import load_workbook

        try:
            book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except Exception as exc:  # noqa: BLE001  (any broken file is "cannot read")
            raise ImportFileError("unreadable") from exc
        sheet = book.worksheets[0]
        rows = [list(r) for r in sheet.iter_rows(values_only=True)]
        book.close()
        return rows
    if lower.endswith(".csv"):
        for encoding in ("utf-8-sig", "cp1252"):
            try:
                text = content.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ImportFileError("unreadable")
        return [list(r) for r in csv.reader(io.StringIO(text))]
    raise ImportFileError("file_type")


def _blank(value: Any) -> bool:
    return value is None or str(value).strip() == ""


def _date(value: Any) -> date | None | str:
    """A date, None for empty, or "bad"."""
    if _blank(value):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and 1 < value < 80000:  # an Excel day number
        return date(1899, 12, 30) + timedelta(days=int(value))
    text = str(value).strip().split(" ")[0]
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return "bad"


@dataclass
class Row:
    number: int
    values: dict[str, Any] = field(default_factory=dict)
    problems: list[dict[str, Any]] = field(default_factory=list)
    status: str = "new"
    existing: MemberProfile | None = None
    changes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "row": self.number,
            "name": self.values.get("full_name", ""),
            "phone": self.values.get("phone", ""),
            "status": self.status,
            "problems": self.problems,
            "changes": self.changes,
            "existing_id": str(self.existing.pk) if self.existing else None,
            "existing_name": self.existing.full_name if self.existing else "",
        }


def _clean(number: int, raw: dict[str, Any]) -> Row:
    row = Row(number=number)
    name = str(raw.get("full_name") or "").strip()
    if not name:
        row.problems.append({"code": "name_missing"})
    row.values["full_name"] = name[:150]

    phone = normalize_phone(raw.get("phone"))
    if phone is None:
        row.problems.append({"code": "phone", "value": str(raw.get("phone"))[:30]})
    row.values["phone"] = phone or ""

    email = str(raw.get("email") or "").strip().lower()
    if email:
        try:
            validate_email(email)
        except ValidationError:
            row.problems.append({"code": "email", "value": email[:60]})
            email = ""
    row.values["email"] = email

    gender_raw = _key(raw.get("gender"))
    gender = GENDERS.get(gender_raw, "") if gender_raw else ""
    if gender_raw and not gender:
        row.problems.append({"code": "gender", "value": str(raw.get("gender"))[:30]})
    row.values["gender"] = gender

    dob = _date(raw.get("date_of_birth"))
    if dob == "bad" or (isinstance(dob, date) and dob > date.today()):
        row.problems.append({"code": "date", "value": str(raw.get("date_of_birth"))[:30]})
        dob = None
    row.values["date_of_birth"] = dob

    row.values["address"] = str(raw.get("address") or "").strip()[:500]
    row.values["work_occupation"] = str(raw.get("work_occupation") or "").strip()[:120]
    return row


def _changes(existing: MemberProfile, values: dict[str, Any]) -> list[str]:
    """Fields the sheet fills differently; empty cells never wipe what is saved."""
    out = []
    for name in FIELDS:
        new = values.get(name)
        if new in (None, ""):
            continue
        if name == "email" and existing.user_id is not None:
            continue  # a signed-in member's email comes from their account
        if getattr(existing, name) != new:
            out.append(name)
    return out


@dataclass
class ImportResult:
    rows: list[Row]
    matched: list[str]
    unknown: list[str]

    @property
    def counts(self) -> dict[str, int]:
        out = {"new": 0, "update": 0, "same": 0, "skip": 0, "problem": 0}
        for row in self.rows:
            out[row.status] += 1
        return out

    def as_dict(self, saved: bool) -> dict[str, Any]:
        return {
            "saved": saved,
            "columns": {"matched": self.matched, "unknown": self.unknown},
            "counts": self.counts,
            "rows": [r.as_dict() for r in self.rows],
        }


def preview(sheet: list[list[Any]], on_match: str = "update") -> ImportResult:
    rows = [r for r in sheet if any(not _blank(c) for c in r)]
    if not rows:
        raise ImportFileError("empty")
    header, body = rows[0], rows[1:]
    columns: dict[int, str] = {}
    unknown: list[str] = []
    for index, cell in enumerate(header):
        name = match_header(cell)
        if name and name not in columns.values():
            columns[index] = name
        elif not _blank(cell):
            unknown.append(str(cell)[:60])
    if "full_name" not in columns.values():
        raise ImportFileError("no_name_column")
    if len(body) > MAX_ROWS:
        raise ImportFileError("too_many", limit=MAX_ROWS)

    parsed: list[Row] = []
    for offset, cells in enumerate(body, start=2):
        raw = {columns[i]: cells[i] for i in columns if i < len(cells)}
        parsed.append(_clean(offset, raw))

    phones = {r.values["phone"] for r in parsed if r.values["phone"]}
    emails = {r.values["email"] for r in parsed if r.values["email"]}
    existing = list(
        MemberProfile.objects.filter(deleted_at__isnull=True).filter(
            Q(phone__in=phones) | Q(email__in=emails)
        )
    )
    by_phone = {m.phone: m for m in existing if m.phone}
    by_email = {m.email: m for m in existing if m.email}

    seen_phone: dict[str, int] = {}
    seen_email: dict[str, int] = {}
    for row in parsed:
        phone, email = row.values["phone"], row.values["email"]
        if phone and phone in seen_phone:
            row.problems.append({"code": "same_phone", "row": seen_phone[phone]})
        if email and email in seen_email:
            row.problems.append({"code": "same_email", "row": seen_email[email]})
        if phone:
            seen_phone.setdefault(phone, row.number)
        if email:
            seen_email.setdefault(email, row.number)
        if row.problems:
            row.status = "problem"
            continue
        row.existing = by_phone.get(phone) if phone else None
        if row.existing is None and email:
            row.existing = by_email.get(email)
        if row.existing is None:
            row.status = "new"
            continue
        row.changes = _changes(row.existing, row.values)
        if on_match == "skip":
            row.status = "skip"
        else:
            row.status = "update" if row.changes else "same"
    return ImportResult(parsed, sorted(set(columns.values()), key=FIELDS.index), unknown)


def _stamp() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


@transaction.atomic
def save(result: ImportResult, actor: MemberProfile | None, file_name: str) -> None:
    now = _stamp()
    for row in result.rows:
        if row.status == "new":
            values = {k: v for k, v in row.values.items() if v not in (None, "")}
            MemberProfile.objects.create(
                **values,
                is_guest_profile=True,
                directory_opt_in=False,
                claim_code=generate_claim_code(),
                added_by=actor,
                field_updated_at=dict.fromkeys(values, now),
            )
        elif row.status == "update" and row.existing is not None:
            card = row.existing
            stamps = dict(card.field_updated_at or {})
            for name in row.changes:
                setattr(card, name, row.values[name])
                stamps[name] = now
            card.field_updated_at = stamps
            card.version += 1
            card.save()
    counts = result.counts
    record(
        actor,
        "member.import",
        "file",
        "",
        file_name,
        {"added": counts["new"], "updated": counts["update"], "problems": counts["problem"]},
    )


def sample_workbook() -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    book = Workbook()
    sheet = book.active
    sheet.title = "Members"
    sheet.append([SAMPLE_HEADERS[f] for f in FIELDS])
    sheet.append(["Ramesh Kumar", "98765 43210", "", "Male", "15-08-1985", "Main road", "Farmer"])
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="FDE68A")
    for column, width in zip("ABCDEFG", [24, 16, 26, 12, 18, 30, 20], strict=True):
        sheet.column_dimensions[column].width = width
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
