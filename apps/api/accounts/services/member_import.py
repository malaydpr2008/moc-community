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
    "entries": ["entries", "entry", "games", "events", "प्रविष्टियाँ", "प्रविष्टि", "खेल"],
}
SAMPLE_HEADERS = {
    "full_name": "Name / नाम",
    "phone": "Phone / फ़ोन",
    "email": "Email / ईमेल",
    "gender": "Gender / लिंग",
    "date_of_birth": "Date of birth / जन्म तिथि",
    "address": "Address / पता",
    "work_occupation": "Occupation / व्यवसाय",
    "entries": "Entries / प्रविष्टियाँ",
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
    entry_text: str = ""
    entries: list[dict[str, Any]] = field(default_factory=list)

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
            "entries": [{k: v for k, v in e.items() if k != "category"} for e in self.entries],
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
        out = {"new": 0, "update": 0, "same": 0, "skip": 0, "problem": 0, "entries_new": 0}
        for row in self.rows:
            out[row.status] += 1
            if row.status != "problem":
                out["entries_new"] += sum(1 for e in row.entries if e["status"] == "new")
        return out

    def as_dict(self, saved: bool) -> dict[str, Any]:
        return {
            "saved": saved,
            "columns": {"matched": self.matched, "unknown": self.unknown},
            "counts": self.counts,
            "rows": [r.as_dict() for r in self.rows],
        }


def preview(
    sheet: list[list[Any]],
    on_match: str = "update",
    festival: Any = None,
    entries_allowed: bool = True,
) -> ImportResult:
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
        row = _clean(offset, raw)
        row.entry_text = str(raw.get("entries") or "").strip()
        parsed.append(row)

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
    _match_entries(parsed, festival, entries_allowed)
    order = [*FIELDS, "entries"]
    return ImportResult(parsed, sorted(set(columns.values()), key=order.index), unknown)


ENTRY_SPLIT = re.compile(r"[;,\n]+")
GAME_GROUP_SPLIT = re.compile(r"\s*[-–—/:]\s*")


def entry_index(festival: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """`game|group` keys (English and Hindi names) → group, and `game` → its only group."""
    from events.models import EventCategory

    pairs: dict[str, Any] = {}
    single: dict[str, Any] = {}
    categories = EventCategory.objects.filter(module__festival=festival).select_related("module")
    by_module: dict[Any, list[Any]] = {}
    for category in categories:
        by_module.setdefault(category.module, []).append(category)
    for module, groups in by_module.items():
        games = {_key(n) for n in (module.name, module.name_hi) if n}
        for game in games:
            if len(groups) == 1:
                single[game] = groups[0]
            for group in groups:
                for name in {_key(n) for n in (group.name, group.name_hi) if n}:
                    pairs[f"{game}|{name}"] = group
    return pairs, single


def find_group(text: str, pairs: dict[str, Any], single: dict[str, Any]) -> Any:
    key = _key(text)
    if key in single:
        return single[key]
    for match in GAME_GROUP_SPLIT.finditer(key):
        game, group = key[: match.start()].strip(), key[match.end() :].strip()
        if f"{game}|{group}" in pairs:
            return pairs[f"{game}|{group}"]
    return None


def _match_entries(rows: list[Row], festival: Any, allowed: bool) -> None:
    from events.models import EventCategory, EventRegistration

    texts = [r for r in rows if r.entry_text]
    if not texts:
        return
    if festival is None:
        for row in texts:
            row.entries = [{"text": row.entry_text[:120], "status": "no_event"}]
        return
    pairs, single = entry_index(festival)
    existing_ids = [r.existing.pk for r in rows if r.existing is not None]
    already = set(
        EventRegistration.objects.filter(
            member_id__in=existing_ids,
            category__module__festival=festival,
            status__in=[EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN],
        ).values_list("member_id", "category_id")
    )
    for row in texts:
        seen: set[Any] = set()
        for part in ENTRY_SPLIT.split(row.entry_text):
            text = part.strip()
            if not text:
                continue
            group = find_group(text, pairs, single)
            entry: dict[str, Any] = {"text": text[:120], "status": "not_found"}
            if group is not None:
                if group.id in seen:
                    continue
                seen.add(group.id)
                entry.update(game=group.module.display_name, group=group.display_name)
                if not allowed:
                    entry["status"] = "not_allowed"
                elif group.entry_type != EventCategory.EntryType.SOLO:
                    entry["status"] = "team_group"
                elif row.existing is not None and (row.existing.pk, group.id) in already:
                    entry["status"] = "already"
                else:
                    entry["status"] = "new"
                    entry["category"] = group
            row.entries.append(entry)


def _stamp() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


@transaction.atomic
def save(result: ImportResult, actor: MemberProfile | None, file_name: str) -> None:
    from events.models import EventRegistration

    now = _stamp()
    for row in result.rows:
        card = row.existing
        if row.status == "new":
            values = {k: v for k, v in row.values.items() if v not in (None, "")}
            card = MemberProfile.objects.create(
                **values,
                is_guest_profile=True,
                directory_opt_in=False,
                claim_code=generate_claim_code(),
                added_by=actor,
                field_updated_at=dict.fromkeys(values, now),
            )
        elif row.status == "update" and row.existing is not None:
            stamps = dict(card.field_updated_at or {})
            for name in row.changes:
                setattr(card, name, row.values[name])
                stamps[name] = now
            card.field_updated_at = stamps
            card.version += 1
            card.save()
        if row.status == "problem" or card is None:
            continue
        for entry in row.entries:
            if entry["status"] == "new":
                EventRegistration.objects.create(
                    category=entry["category"],
                    member=card,
                    status=EventRegistration.Status.REGISTERED,
                    registered_by=actor,
                    version=1,
                    field_updated_at={"status": now},
                )
    counts = result.counts
    record(
        actor,
        "member.import",
        "file",
        "",
        file_name,
        {
            "added": counts["new"],
            "updated": counts["update"],
            "problems": counts["problem"],
            "entries": counts["entries_new"],
        },
    )


def sample_workbook(festival: Any = None) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    book = Workbook()
    sheet = book.active
    sheet.title = "Members"
    names: list[tuple[str, str]] = []
    if festival is not None:
        from events.models import EventCategory

        for group in EventCategory.objects.filter(
            module__festival=festival, entry_type=EventCategory.EntryType.SOLO
        ).select_related("module"):
            module = group.module
            en = " - ".join(n for n in (module.name, group.name) if n)
            hi = " - ".join(n for n in (module.name_hi, group.name_hi) if n)
            names.append((en, hi if module.name_hi and group.name_hi else ""))
    headers = [SAMPLE_HEADERS[f] for f in FIELDS]
    example = ["Ramesh Kumar", "98765 43210", "", "Male", "15-08-1985", "Main road", "Farmer"]
    if festival is not None:
        headers.append(SAMPLE_HEADERS["entries"])
        example.append("; ".join(n[0] for n in names[:2]))
    sheet.append(headers)
    sheet.append(example)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="FDE68A")
    for column, width in zip("ABCDEFGH", [24, 16, 26, 12, 18, 30, 20, 40], strict=True):
        sheet.column_dimensions[column].width = width
    if festival is not None:
        names_sheet = book.create_sheet("Entry names")
        names_sheet.append(["Entry name (English)", "प्रविष्टि का नाम (हिंदी)"])
        for cell in names_sheet[1]:
            cell.font = Font(bold=True)
        for en, hi in names:
            names_sheet.append([en, hi])
        names_sheet.column_dimensions["A"].width = 40
        names_sheet.column_dimensions["B"].width = 40
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
