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

from accounts.models import MemberProfile, community_today
from accounts.services.guests import generate_claim_code
from accounts.services.phones import normalize_phone
from core.history import record

MAX_ROWS = 2000
MAX_BYTES = 2 * 1024 * 1024
FIELDS = [
    "full_name",
    "phone",
    "email",
    "gender",
    "date_of_birth",
    "address",
    "work_occupation",
    "father_or_spouse_name",
    "village_unit",
    "district",
    "approx_age",
]

SENSITIVE_IGNORED_HEADERS = {
    "aadhaar",
    "aadhaar no",
    "aadhaar number",
    "aadhaar card",
    "aadhaar id",
    "aadhar",
    "aadhar no",
    "aadhar number",
    "aadhar card",
    "aadhar id",
    "uid",
    "uid no",
    "uid number",
    "uidai",
    "आधार",
    "आधार नं.",
    "आधार नं",
    "आधार नंबर",
    "आधार नम्बर",
    "आधार संख्या",
    "आधार कार्ड",
    "pan",
    "pan id",
    "pan no",
    "pan number",
    "pan card",
    "पैन",
    "पैन नंबर",
    "पैन नम्बर",
    "पैन कार्ड",
    "passport",
    "passport no",
    "passport number",
    "पासपोर्ट",
    "पासपोर्ट नंबर",
    "पासपोर्ट नम्बर",
    "पासपोर्ट संख्या",
    "यूआईडी",
}

LOOKING_FOR_PARTNER_MARKERS = (
    "looking for partner",
    "looking for a partner",
    "partner needed",
    "needs partner",
    "tbd",
    "जोड़ीदार चाहिए",
    "पार्टनर चाहिए",
)

# Header words people use, matched after lower-casing and dropping marks like "*" and ":".
HEADERS: dict[str, list[str]] = {
    "full_name": ["name", "full name", "member name", "member", "नाम", "पूरा नाम", "सदस्य का नाम"],
    "father_or_spouse_name": [
        "father name",
        "father's name",
        "father/husband name",
        "father's/husband's name",
        "husband name",
        "guardian",
        "पिता का नाम",
        "पति का नाम",
        "पिता/पति का नाम",
    ],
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
    "approx_age": ["age", "approx age", "approx. age", "आयु", "अनुमानित आयु", "उम्र"],
    "village_unit": [
        "village",
        "unit",
        "village/unit",
        "village / unit",
        "गाँव",
        "गांव",
        "इकाई",
        "गाँव / इकाई",
    ],
    "district": ["district", "जिला"],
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
    "partner": ["partner", "doubles partner", "जोड़ीदार", "पार्टनर"],
}
SAMPLE_HEADERS = {
    "full_name": "Name / नाम",
    "father_or_spouse_name": "Father's/husband's name / पिता/पति का नाम",
    "phone": "Phone / फ़ोन",
    "email": "Email / ईमेल",
    "gender": "Gender / लिंग",
    "date_of_birth": "Date of birth / जन्म तिथि",
    "approx_age": "Approx. age / आयु",
    "village_unit": "Village/unit / गाँव / इकाई",
    "district": "District / जिला",
    "address": "Address / पता",
    "work_occupation": "Occupation / व्यवसाय",
    "entries": "Entries / प्रविष्टियाँ",
    "partner": "Partner / जोड़ीदार",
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


_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


def _strip_excel_quote(text: str) -> str:
    """Strip a single leading apostrophe inserted to neutralize Excel formula prefixes."""
    if len(text) >= 2 and text[0] == "'" and text[1] in _FORMULA_PREFIXES:
        return text[1:]
    return text


def _key(text: Any) -> str:
    value = _strip_excel_quote(unicodedata.normalize("NFC", str(text or "")).strip()).lower()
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


def is_sensitive_ignored_header(text: Any) -> bool:
    for part in [text, *str(text or "").split("/")]:
        key = _key(part).rstrip(".")
        if key in SENSITIVE_IGNORED_HEADERS:
            return True
    return False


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
    warnings: list[dict[str, Any]] = field(default_factory=list)
    status: str = "new"
    existing: MemberProfile | None = None
    changes: list[str] = field(default_factory=list)
    entry_text: str = ""
    partner_text: str = ""
    entries: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "row": self.number,
            "name": self.values.get("full_name", ""),
            "phone": self.values.get("phone", ""),
            "father_or_spouse_name": self.values.get("father_or_spouse_name", ""),
            "village_unit": self.values.get("village_unit", ""),
            "district": self.values.get("district", ""),
            "status": self.status,
            "problems": self.problems,
            "warnings": self.warnings,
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
    if dob == "bad" or (isinstance(dob, date) and dob > community_today()):
        row.problems.append({"code": "date", "value": str(raw.get("date_of_birth"))[:30]})
        dob = None
    row.values["date_of_birth"] = dob

    approx_age_raw = raw.get("approx_age")
    approx_age_val: int | None = None
    if not _blank(approx_age_raw):
        cleaned_age = re.sub(r"\+$", "", str(approx_age_raw).strip())
        if cleaned_age.endswith(".0"):
            cleaned_age = cleaned_age[:-2]
        try:
            parsed_age = int(cleaned_age)
            if 1 <= parsed_age <= 120:
                approx_age_val = parsed_age
            else:
                row.problems.append({"code": "approx_age", "value": str(approx_age_raw)[:20]})
        except ValueError:
            row.problems.append({"code": "approx_age", "value": str(approx_age_raw)[:20]})
    row.values["approx_age"] = approx_age_val

    row.values["father_or_spouse_name"] = str(raw.get("father_or_spouse_name") or "").strip()[:150]
    row.values["village_unit"] = str(raw.get("village_unit") or "").strip()[:120]
    row.values["district"] = str(raw.get("district") or "").strip()[:120]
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
    ignored_sensitive: list[str] = field(default_factory=list)

    @property
    def counts(self) -> dict[str, int]:
        out = {"new": 0, "update": 0, "same": 0, "skip": 0, "problem": 0, "entries_new": 0}
        for row in self.rows:
            out[row.status] += 1
            if row.status != "problem":
                out["entries_new"] += sum(
                    1 for e in row.entries if e["status"] in ("new", "looking_for_partner")
                )
        return out

    def as_dict(self, saved: bool) -> dict[str, Any]:
        return {
            "saved": saved,
            "columns": {
                "matched": self.matched,
                "unknown": self.unknown,
                "ignored_sensitive": self.ignored_sensitive,
            },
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
    ignored_sensitive: list[str] = []
    for index, cell in enumerate(header):
        if is_sensitive_ignored_header(cell):
            ignored_sensitive.append(str(cell)[:60])
            continue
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
        row.partner_text = str(raw.get("partner") or "").strip()
        parsed.append(row)

    # T067: load active profiles so Unicode NFC/case/whitespace matching works reliably.
    existing = list(MemberProfile.objects.filter(deleted_at__isnull=True))
    by_phone_name: dict[tuple[str, str], MemberProfile] = {}
    by_email: dict[str, list[MemberProfile]] = {}
    by_name_key: dict[str, list[MemberProfile]] = {}
    for m in existing:
        m_name_k = _key(m.full_name)
        if m.phone and m_name_k:
            by_phone_name.setdefault((m.phone, m_name_k), m)
        if m.email:
            by_email.setdefault(m.email.lower(), []).append(m)
        if m_name_k:
            by_name_key.setdefault(m_name_k, []).append(m)

    seen_phone_name: dict[tuple[str, str], int] = {}
    seen_email: dict[str, int] = {}
    seen_name: dict[str, int] = {}
    for row in parsed:
        phone, email = row.values["phone"], row.values["email"]
        name_k = _key(row.values["full_name"])
        father_k = _key(row.values["father_or_spouse_name"])
        village_k = _key(row.values["village_unit"])
        # Spec 025: family members sharing one mobile number with different names are allowed;
        # only reject when BOTH normalized phone AND normalized full_name repeat in the same sheet.
        if phone and name_k and (phone, name_k) in seen_phone_name:
            row.problems.append({"code": "same_phone", "row": seen_phone_name[(phone, name_k)]})
        if email and email in seen_email:
            row.problems.append({"code": "same_email", "row": seen_email[email]})
        if name_k and name_k in seen_name:
            row.warnings.append({"code": "possible_duplicate_row", "row": seen_name[name_k]})
        if phone and name_k:
            seen_phone_name.setdefault((phone, name_k), row.number)
        if email:
            seen_email.setdefault(email, row.number)
        if name_k:
            seen_name.setdefault(name_k, row.number)
        if row.problems:
            row.status = "problem"
            continue
        # Match order (family-safe, shared phones allowed):
        # 1) Exact (normalized_phone, normalized_full_name)
        row.existing = by_phone_name.get((phone, name_k)) if phone and name_k else None
        matched_by_email = False
        matched_by_identity = False
        # 2) Exact email (when full_name matches or no conflicting different name)
        if row.existing is None and email:
            email_cands = by_email.get(email.lower(), [])
            if len(email_cands) == 1:
                cand = email_cands[0]
                cand_name_k = _key(cand.full_name)
                if not name_k or not cand_name_k or cand_name_k == name_k:
                    row.existing = cand
                    matched_by_email = True
        # 3) Exact (normalized_full_name, normalized_father_or_spouse_name, normalized_village_unit)
        #    when at least one of father or village is non-empty and matches without conflict.
        if row.existing is None and name_k:
            identity_matches: list[MemberProfile] = []
            for cand in by_name_key.get(name_k, []):
                cand_father_k = _key(cand.father_or_spouse_name)
                cand_village_k = _key(cand.village_unit)
                father_matches = bool(father_k and cand_father_k and cand_father_k == father_k)
                village_matches = bool(village_k and cand_village_k and cand_village_k == village_k)
                father_conflicts = bool(father_k and cand_father_k and cand_father_k != father_k)
                village_conflicts = bool(
                    village_k and cand_village_k and cand_village_k != village_k
                )
                if (
                    (father_matches or village_matches)
                    and not father_conflicts
                    and not village_conflicts
                ):
                    identity_matches.append(cand)
            if len(identity_matches) == 1:
                row.existing = identity_matches[0]
                matched_by_identity = True
        # 4) Same normalized_full_name with insufficient/differing details -> keep new + warn.
        if row.existing is None:
            for cand in by_name_key.get(name_k, []):
                row.warnings.append(
                    {
                        "code": "possible_duplicate",
                        "existing_name": cand.full_name,
                        "existing_village": cand.village_unit,
                        "existing_father": cand.father_or_spouse_name,
                    }
                )
            row.status = "new"
            continue
        row.changes = _changes(row.existing, row.values)
        # T055/T097/Spec 025: email- or identity-matched rows with differing phone emit
        # phone_conflict and keep the stored phone.
        if (
            (matched_by_email or matched_by_identity)
            and phone
            and row.existing.phone
            and row.existing.phone != phone
        ):
            row.warnings.append(
                {
                    "code": "phone_conflict",
                    "existing_name": row.existing.full_name,
                    "existing_village": row.existing.village_unit,
                    "existing_father": row.existing.father_or_spouse_name,
                }
            )
            row.changes = [c for c in row.changes if c != "phone"]
        if on_match == "skip":
            row.status = "skip"
        else:
            row.status = "update" if row.changes else "same"
    _match_entries(parsed, festival, entries_allowed)
    order = [*FIELDS, "entries", "partner"]
    return ImportResult(
        parsed,
        sorted(set(columns.values()), key=order.index),
        unknown,
        ignored_sensitive,
    )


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


def _same_identity_with_namesake_isolation(
    a_name: str,
    a_father: str,
    a_village: str,
    a_phone: str,
    b_name: str,
    b_father: str,
    b_village: str,
    b_phone: str,
) -> bool:
    """Match two identities while keeping distinct namesakes and family phones isolated."""
    if a_phone and b_phone and a_phone == b_phone and a_name and b_name and a_name == b_name:
        return True
    if not a_name or not b_name or a_name != b_name:
        return False
    if (a_father and b_father and a_father != b_father) or (
        a_village and b_village and a_village != b_village
    ):
        return False
    return True


def _match_entries(rows: list[Row], festival: Any, allowed: bool) -> None:
    from events.models import ActivityModule, EventCategory, EventRegistration, RegistrationRequest
    from events.services.caps import evaluate_member_combined_caps

    texts = [r for r in rows if r.entry_text]
    if not texts:
        return
    if festival is None:
        for row in texts:
            row.entries = [{"text": row.entry_text[:120], "status": "no_event"}]
        return
    pairs, single = entry_index(festival)
    existing_ids = [r.existing.pk for r in rows if r.existing is not None]
    active_regs = EventRegistration.objects.filter(
        category__module__festival=festival,
        status__in=[EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN],
    )
    already = set(
        active_regs.filter(member_id__in=existing_ids).values_list("member_id", "category_id")
    ) | set(
        active_regs.filter(team__members__member_id__in=existing_ids).values_list(
            "team__members__member_id", "category_id"
        )
    )

    waiting_entries: list[tuple[Any, str, str, str, str, list[Any]]] = []
    if not festival.is_casual_bucket:
        raw_waiting = list(
            RegistrationRequest.objects.filter(
                festival=festival,
                status=RegistrationRequest.Status.WAITING,
            ).only(
                "matched_member_id",
                "full_name",
                "father_or_spouse_name",
                "village_unit",
                "phone",
                "items",
            )
        )
        cat_ids: set[str] = set()
        for req in raw_waiting:
            for item in req.items or []:
                cid = item.get("category_id") if isinstance(item, dict) else None
                if cid:
                    cat_ids.add(str(cid))
        mod_by_cat: dict[str, Any] = {}
        if cat_ids:
            for cat_id, module_id in EventCategory.objects.filter(
                module__festival=festival, id__in=cat_ids
            ).values_list("id", "module_id"):
                mod_by_cat[str(cat_id)] = module_id
        mods_by_id = {
            m.id: m
            for m in ActivityModule.objects.filter(
                festival=festival, id__in=set(mod_by_cat.values())
            )
        }
        for req in raw_waiting:
            req_mods: list[Any] = []
            for item in req.items or []:
                cid = item.get("category_id") if isinstance(item, dict) else None
                mid = mod_by_cat.get(str(cid)) if cid else None
                if mid and mid in mods_by_id:
                    req_mods.append(mods_by_id[mid])
            if req_mods:
                waiting_entries.append(
                    (
                        req.matched_member_id,
                        _key(req.full_name),
                        _key(req.father_or_spouse_name),
                        _key(req.village_unit),
                        req.phone or "",
                        req_mods,
                    )
                )

    accum_by_member: dict[Any, list[Any]] = {}
    unmatched_groups: list[dict[str, Any]] = []

    for row in texts:
        seen: set[Any] = set()
        for part in ENTRY_SPLIT.split(row.entry_text):
            text = part.strip()
            if not text:
                continue
            # Spec 023: strip optional parenthetical partner hint e.g. "(Looking for partner)".
            partner_hint = ""
            paren_match = re.search(r"\(([^)]+)\)\s*$", text)
            lookup_text = text
            if paren_match:
                partner_hint = paren_match.group(1).strip()
                lookup_text = text[: paren_match.start()].strip()
            group = find_group(lookup_text, pairs, single)
            entry: dict[str, Any] = {"text": text[:120], "status": "not_found"}
            if group is not None:
                if group.id in seen:
                    continue
                seen.add(group.id)
                entry.update(game=group.module.display_name, group=group.display_name)
                is_looking = _key(partner_hint or row.partner_text) in LOOKING_FOR_PARTNER_MARKERS
                if not allowed:
                    entry["status"] = "not_allowed"
                elif group.entry_type == EventCategory.EntryType.DOUBLES and is_looking:
                    if row.existing is not None and (row.existing.pk, group.id) in already:
                        entry["status"] = "already"
                    else:
                        entry["status"] = "looking_for_partner"
                        entry["category"] = group
                elif group.entry_type != EventCategory.EntryType.SOLO:
                    entry["status"] = "team_group"
                elif row.existing is not None and (row.existing.pk, group.id) in already:
                    entry["status"] = "already"
                else:
                    entry["status"] = "new"
                    entry["category"] = group
            row.entries.append(entry)
        if not festival.is_casual_bucket:
            incoming_modules = [
                e["category"].module
                for e in row.entries
                if e["status"] in ("new", "looking_for_partner") and "category" in e
            ]
            if incoming_modules:
                if row.existing is not None:
                    name_k = _key(row.values.get("full_name") or row.existing.full_name)
                    father_k = _key(
                        row.values.get("father_or_spouse_name")
                        or row.existing.father_or_spouse_name
                    )
                    village_k = _key(row.values.get("village_unit") or row.existing.village_unit)
                    phone_norm = row.values.get("phone") or row.existing.phone or ""
                    extra_existing = list(accum_by_member.get(row.existing.pk, []))
                    for (
                        w_matched_id,
                        w_name,
                        w_father,
                        w_village,
                        w_phone,
                        w_mods,
                    ) in waiting_entries:
                        if w_matched_id is None and _same_identity_with_namesake_isolation(
                            name_k,
                            father_k,
                            village_k,
                            phone_norm,
                            w_name,
                            w_father,
                            w_village,
                            w_phone,
                        ):
                            extra_existing.extend(w_mods)
                    cap = evaluate_member_combined_caps(
                        festival,
                        row.existing,
                        incoming_modules,
                        extra_existing_modules=extra_existing,
                    )
                    for violation in cap["violations"]:
                        row.warnings.append(
                            {
                                "code": "entry_limit_exceeded",
                                "bucket": violation["bucket"],
                                "combined": violation["combined"],
                                "limit": violation["limit"],
                            }
                        )
                    if row.status != "problem":
                        accum_by_member.setdefault(row.existing.pk, []).extend(incoming_modules)
                else:
                    name_k = _key(row.values.get("full_name"))
                    father_k = _key(row.values.get("father_or_spouse_name"))
                    village_k = _key(row.values.get("village_unit"))
                    phone_norm = row.values.get("phone") or ""
                    extra_existing = []
                    for (
                        _w_matched_id,
                        w_name,
                        w_father,
                        w_village,
                        w_phone,
                        w_mods,
                    ) in waiting_entries:
                        if _same_identity_with_namesake_isolation(
                            name_k,
                            father_k,
                            village_k,
                            phone_norm,
                            w_name,
                            w_father,
                            w_village,
                            w_phone,
                        ):
                            extra_existing.extend(w_mods)
                    matched_group: dict[str, Any] | None = None
                    for grp in unmatched_groups:
                        if _same_identity_with_namesake_isolation(
                            name_k,
                            father_k,
                            village_k,
                            phone_norm,
                            grp["name_k"],
                            grp["father_k"],
                            grp["village_k"],
                            grp["phone"],
                        ):
                            extra_existing.extend(grp["modules"])
                            if matched_group is None:
                                matched_group = grp
                    cap = evaluate_member_combined_caps(
                        festival,
                        None,
                        incoming_modules,
                        extra_existing_modules=extra_existing,
                    )
                    for violation in cap["violations"]:
                        row.warnings.append(
                            {
                                "code": "entry_limit_exceeded",
                                "bucket": violation["bucket"],
                                "combined": violation["combined"],
                                "limit": violation["limit"],
                            }
                        )
                    if row.status != "problem":
                        if matched_group is not None:
                            matched_group["modules"].extend(incoming_modules)
                            if not matched_group["phone"] and phone_norm:
                                matched_group["phone"] = phone_norm
                        else:
                            unmatched_groups.append(
                                {
                                    "name_k": name_k,
                                    "father_k": father_k,
                                    "village_k": village_k,
                                    "phone": phone_norm,
                                    "modules": list(incoming_modules),
                                }
                            )


def _stamp() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


@transaction.atomic
def save(result: ImportResult, actor: MemberProfile | None, file_name: str) -> None:
    from events.models import EventRegistration
    from events.services.entry_moves import reclaim_withdrawn_payments

    now = _stamp()
    entries: list[EventRegistration] = []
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
            has_phone_conflict = any(w.get("code") == "phone_conflict" for w in row.warnings)
            for name in row.changes:
                if name == "phone" and has_phone_conflict:
                    continue
                setattr(card, name, row.values[name])
                stamps[name] = now
            card.field_updated_at = stamps
            card.version += 1
            card.save()
        if row.status == "problem" or card is None:
            continue
        for entry in row.entries:
            if entry["status"] == "new":
                entries.append(
                    EventRegistration.objects.create(
                        category=entry["category"],
                        member=card,
                        status=EventRegistration.Status.REGISTERED,
                        registered_by=actor,
                        version=1,
                        field_updated_at={"status": now},
                    )
                )
            elif entry["status"] == "looking_for_partner":
                entries.append(
                    EventRegistration.objects.create(
                        category=entry["category"],
                        member=card,
                        status=EventRegistration.Status.REGISTERED,
                        needs_partner=True,
                        registered_by=actor,
                        version=1,
                        field_updated_at={"status": now},
                    )
                )
    reclaim_withdrawn_payments(entries)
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
    from openpyxl.utils import get_column_letter

    book = Workbook()
    sheet = book.active
    sheet.title = "Members"
    names: list[tuple[str, str]] = []
    if festival is not None:
        from events.models import EventCategory

        for group in EventCategory.objects.filter(
            module__festival=festival,
            entry_type__in=[EventCategory.EntryType.SOLO, EventCategory.EntryType.DOUBLES],
        ).select_related("module"):
            module = group.module
            en = " - ".join(n for n in (module.name, group.name) if n)
            hi = " - ".join(n for n in (module.name_hi, group.name_hi) if n)
            names.append((en, hi if module.name_hi and group.name_hi else ""))
    headers = [SAMPLE_HEADERS[f] for f in FIELDS]
    example = [
        "Ramesh Kumar",
        "98765 43210",
        "",
        "Male",
        "15-08-1985",
        "Main road",
        "Farmer",
        "Mohan Lal",
        "Example Village",
        "Example District",
        "",
    ]
    widths = [24, 16, 26, 12, 18, 30, 20, 26, 22, 20, 12]
    if festival is not None:
        headers.extend([SAMPLE_HEADERS["entries"], SAMPLE_HEADERS["partner"]])
        example.extend(["; ".join(n[0] for n in names[:2]), "Looking for partner"])
        widths.extend([40, 24])
    sheet.append(headers)
    sheet.append(example)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="FDE68A")
    for idx, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(idx)].width = width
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
