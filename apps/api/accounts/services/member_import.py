"""Spec 010 US2: load member cards from a list, with a preview first.

The file is read and cleaned like every other file of the site (`core.files`, `core.filewords`,
`core.names`): Excel, CSV, text or Markdown, the columns in any order and in English or Hindi, on
one sheet or several. Unknown columns are listed and ignored. Each row becomes "new", "update",
"same" (nothing to change), "skip" or "problem" (with reasons). Nothing is saved until `save`,
which saves every good row in one transaction and writes one history entry.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction

from accounts.models import MemberProfile, community_today
from accounts.services.guests import generate_claim_code
from accounts.services.phones import first_phone
from core import files, filewords
from core.files import Line, Sheet, as_table, clean, count_known, find_header
from core.files import blank as _blank
from core.filewords import key as _key
from core.history import record
from core.names import (
    DIGITS,
    birth_day,
    birth_year,
    cut_private,
    is_stand_in,
    is_total,
    letters_lost,
    tidy_name,
    two_languages,
)

MAX_ROWS = 2000
MAX_BYTES = files.MAX_BYTES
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
    "full_name_hi",
    "village_unit_hi",
]
# With a day of birth the site works out the age group.
OF_A_CARD = (*FIELDS, "age_group")

LOOKING_FOR_PARTNER_MARKERS = (
    "looking for partner",
    "looking for a partner",
    "partner needed",
    "needs partner",
    "tbd",
    "जोड़ीदार चाहिए",
    "पार्टनर चाहिए",
)

# What a member's card calls a column that `core.filewords` knows by another name.
_CARD = {"age": "approx_age", "activity": "entries", "partner_or_team": "partner"}
_COLUMNS = {*FIELDS, "age_dob", "entries", "group", "partner"}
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
    "full_name_hi": "Name (Hindi) / नाम (हिंदी)",
    "village_unit_hi": "Village (Hindi) / गाँव (हिंदी)",
    "entries": "Entries / प्रविष्टियाँ",
    "partner": "Partner / जोड़ीदार",
}
GENDERS = {
    **dict.fromkeys(map(_key, filewords.MEN), "MALE"),
    **dict.fromkeys(map(_key, filewords.WOMEN), "FEMALE"),
    "other": "OTHER",
    "others": "OTHER",
    "अन्य": "OTHER",
}
# Raised when the file itself cannot be read: wrong kind, too big, no column for names.
ImportFileError = files.FileError


_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


def _strip_excel_quote(text: str) -> str:
    """Strip a single leading apostrophe inserted to neutralize Excel formula prefixes."""
    if len(text) >= 2 and text[0] == "'" and text[1] in _FORMULA_PREFIXES:
        return text[1:]
    return text


def match_header(text: Any) -> str | None:
    """`Name / नाम`, `Mobile No.`, `फ़ोन*` → the field, or None."""
    found = filewords.column_field(text)
    name = _CARD.get(found, found) if found else None
    return name if name in _COLUMNS else None


is_sensitive_ignored_header = filewords.is_sensitive


def read_sheet(name: str, content: bytes) -> list[Sheet]:
    """The sheets of a file, cut into cells."""
    # One person is one row here, with all games in one cell.
    sheets = files.read(name, content, one_row=files.GAMES)
    return [as_table(sheet, match_header, least=1) for sheet in sheets]


@dataclass
class Row:
    number: int  # as the file counts its lines
    sheet: str = ""  # its name, when people stand on more than one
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
            "sheet": self.sheet,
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


_AGE = re.compile(r"(\d{1,3})(?:\.0+)?\s*\+?\s*(?:वर्ष|साल|yrs?|years?|y\.?o\.?)?\.?", re.IGNORECASE)


def _clean(number: int, raw: dict[str, Any], sheet: str = "") -> Row:
    row = Row(number=number, sheet=sheet)
    today = community_today()

    def fill(what: str, value: Any) -> None:
        if _blank(raw.get(what)):
            raw[what] = value

    def wrong(code: str, value: Any, most: int = 30) -> None:
        row.problems.append({"code": code, "value": clean(value)[:most]})

    said = clean(raw.get("full_name")) or clean(raw.get("full_name_hi"))
    name, hindi = two_languages(said)
    fill("full_name_hi", hindi)
    for what, value in cut_private(said)[1].items():  # "Asha One 98250 00001"
        fill(what, value)
    name = tidy_name(name)
    if letters_lost(said):
        wrong("letters", said, 60)
    elif not name:
        row.problems.append({"code": "name_missing"})
    elif is_stand_in(name):
        wrong("not_a_name", name, 60)
    row.values["full_name"] = name[:150]

    phone = first_phone(raw.get("phone"))
    if phone is None:
        wrong("phone", raw.get("phone"))
    row.values["phone"] = phone or ""

    email = clean(raw.get("email")).lower()
    if email:
        try:
            validate_email(email)
        except ValidationError:
            wrong("email", email, 60)
            email = ""
    row.values["email"] = email

    gender_raw = _key(raw.get("gender")).rstrip(".")
    gender = GENDERS.get(gender_raw, "") if gender_raw else ""
    if gender_raw and not gender:
        wrong("gender", raw.get("gender"))
    row.values["gender"] = gender

    both = raw.get("age_dob")  # one column for "38" and for "12-05-1988"
    if not _blank(both):
        rest, beside = cut_private(both)
        if birth_day(both, today) or birth_year(both, today):
            fill("date_of_birth", both)
        else:
            fill("date_of_birth", beside.get("date_of_birth"))
            fill("approx_age", re.sub(r"[()\[\]]", " ", rest).strip(" ,;:/-"))
    born_raw = raw.get("date_of_birth")
    year = birth_year(born_raw, today)
    born = None if year else birth_day(born_raw, today)
    if year and today.year > year:
        fill("approx_age", today.year - year)
    if not _blank(born_raw) and not year and born is None:
        wrong("date", born_raw)
    row.values["date_of_birth"] = born

    age: int | None = None
    if not _blank(raw.get("approx_age")):
        found = _AGE.fullmatch(clean(raw["approx_age"]).translate(DIGITS))
        age = int(found[1]) if found and 1 <= int(found[1]) <= 120 else None
        if age is None:
            wrong("approx_age", raw["approx_age"], 20)
    row.values["approx_age"] = age

    for what, most in (
        ("full_name_hi", 150),
        ("father_or_spouse_name", 150),
        ("village_unit", 120),
        ("village_unit_hi", 120),
        ("district", 120),
    ):
        row.values[what] = tidy_name(raw.get(what))[:most]
    row.values["address"] = clean(raw.get("address"))[:500]
    row.values["work_occupation"] = clean(raw.get("work_occupation"))[:120]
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
        old = getattr(existing, name)
        if (clean(old) if isinstance(old, str) else old) != new:
            out.append(name)
    return out


@dataclass
class ImportResult:
    rows: list[Row]
    matched: list[str]
    unknown: list[str]
    ignored_sensitive: list[str] = field(default_factory=list)
    not_read: list[str] = field(default_factory=list)  # sheets without a column for names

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
                "not_read": self.not_read,
            },
            "counts": self.counts,
            "rows": [r.as_dict() for r in self.rows],
        }


def _columns(cells: list[Any], result: ImportResult) -> dict[int, str]:
    columns: dict[int, str] = {}
    for index, cell in enumerate(cells):
        if _blank(cell):
            continue
        text = clean(cell)[:60]
        name = None if is_sensitive_ignored_header(text) else match_header(text)
        if name and name not in columns.values():
            columns[index] = name
            continue
        if filewords.column_field(text) == "serial_no":
            continue  # a number for each row: nothing is missing without it
        where = result.ignored_sensitive if is_sensitive_ignored_header(text) else result.unknown
        if text not in where:
            where.append(text)
    return columns


def _is_example(raw: dict[str, Any]) -> bool:
    """The filled row of a sample that was given out by the site."""
    name = _key(raw.get("full_name"))
    old = (name, _key(raw.get("village_unit"))) == ("ramesh kumar", "example village")
    return name == "example person" or old


def _read_rows(sheets: list[Sheet]) -> ImportResult:
    """Every row with a person on every sheet that has a column for names."""
    result = ImportResult([], [], [])
    heads = {id(s): find_header(s.lines, match_header, enough=["full_name"]) for s in sheets}

    def has_names(cells: list[Any]) -> bool:
        return any(match_header(c) == "full_name" for c in cells if not _blank(c))

    tables = [
        s for s in sheets if (at := heads[id(s)]) is not None and has_names(s.lines[at].cells)
    ]
    if not tables:
        raise ImportFileError("no_name_column" if any(s.lines for s in sheets) else "empty")
    result.not_read = [
        s.name for s in sheets if s.lines and s not in tables and _key(s.name) != "entry names"
    ]
    matched: set[str] = set()
    for sheet in tables:
        columns: dict[int, str] = {}
        head = sheet.lines[heads[id(sheet)]]
        people: list[Line] = []
        for line in sheet.lines[heads[id(sheet)] :]:
            if not columns or (
                has_names(line.cells) and count_known(line.cells, match_header) > 1
            ):  # the names of the columns, once more on a second page
                columns = _columns(line.cells, result)
                matched.update(columns.values())
                continue
            raw = {columns[i]: line.cells[i] for i in columns if i < len(line.cells)}
            if all(_blank(v) for v in raw.values()) or any(map(is_total, line.cells)):
                continue
            if _is_example(raw):
                continue
            people.append(line)
            row = _clean(line.no, raw, sheet.name if len(tables) > 1 else "")
            group = clean(raw.get("group"))
            row.entry_text = str(raw.get("entries") or "").strip()
            if group and row.entry_text:
                row.entry_text = f"{row.entry_text} - {group}"
            row.partner_text = clean(raw.get("partner"))
            result.rows.append(row)
        # A column without a name is not read either: its letter says which one.
        result.unknown += [c for c in files.nameless(head, people) if c not in result.unknown]
    if len(result.rows) > MAX_ROWS:
        raise ImportFileError("too_many", limit=MAX_ROWS)
    order = [*FIELDS, "age_dob", "entries", "group", "partner"]
    result.matched = sorted(matched, key=order.index)
    return result


def preview(
    sheets: list[Sheet],
    on_match: str = "update",
    festival: Any = None,
    entries_allowed: bool = True,
) -> ImportResult:
    result = _read_rows(sheets)
    parsed = result.rows

    def like(code: str, row: Row, other: Row) -> dict[str, Any]:
        there = {"sheet": other.sheet} if other.sheet != row.sheet else {}
        return {"code": code, "row": other.number, **there}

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

    seen_phone_name: dict[tuple[str, str], Row] = {}
    seen_email: dict[str, Row] = {}
    seen_name: dict[str, Row] = {}
    for row in parsed:
        phone, email = row.values["phone"], row.values["email"]
        name_k = _key(row.values["full_name"])
        father_k = _key(row.values["father_or_spouse_name"])
        village_k = _key(row.values["village_unit"])
        # Spec 025: family members sharing one mobile number with different names are allowed;
        # only reject when BOTH normalized phone AND normalized full_name repeat in the same sheet.
        if phone and name_k and (phone, name_k) in seen_phone_name:
            row.problems.append(like("same_phone", row, seen_phone_name[(phone, name_k)]))
        if email and email in seen_email:
            row.problems.append(like("same_email", row, seen_email[email]))
        if name_k and name_k in seen_name:
            row.warnings.append(like("possible_duplicate_row", row, seen_name[name_k]))
        if phone and name_k:
            seen_phone_name.setdefault((phone, name_k), row)
        if email:
            seen_email.setdefault(email, row)
        if name_k:
            seen_name.setdefault(name_k, row)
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
    return result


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
                if row.existing is not None and "category" in entry:
                    # The list may name this person for the same group once more.
                    already.add((row.existing.pk, group.id))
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


def _event_of_the_upload(chosen: Any) -> Any:
    """Uploads stand with an event. Without a choice it is the current one, or the newest."""
    from events.models import Festival
    from events.services.current import current_festival

    real = Festival.objects.filter(is_casual_bucket=False, is_practice=False)
    return chosen or current_festival() or real.order_by("-created_at").first()


@transaction.atomic
def save(
    result: ImportResult, actor: MemberProfile | None, file_name: str, festival: Any = None
) -> Any:
    """Saves every good row. Returns the upload, with which a site admin can take the list back
    (spec 077), or None when there was nothing to save or there is no event."""
    from events.models import EventRegistration, Festival
    from events.services.import_undo import AddedByImport

    festival = _event_of_the_upload(festival)
    added = AddedByImport()
    if festival is not None:
        # Not while somebody saves another file or takes one back.
        Festival.objects.select_for_update().filter(pk=festival.pk).first()
        added.look(festival)
    now = _stamp()
    before: dict[Any, tuple[MemberProfile, dict[str, Any]]] = {}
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
            added.people.append(card.pk)
        elif row.status == "update" and row.existing is not None:
            before.setdefault(card.pk, (card, {f: getattr(card, f) for f in OF_A_CARD}))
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
            if entry["status"] in ("new", "looking_for_partner"):
                made = EventRegistration.objects.create(
                    category=entry["category"],
                    member=card,
                    status=EventRegistration.Status.REGISTERED,
                    needs_partner=entry["status"] == "looking_for_partner",
                    registered_by=actor,
                    version=1,
                    field_updated_at={"status": now},
                )
                added.entries.append(made.pk)
    for card, was in before.values():
        added.card_changed(card.pk, card.version, was, {f: getattr(card, f) for f in OF_A_CARD})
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
    if festival is None or not (added.people or added.entries or added.more):
        return None
    added.note("list", "members")
    return added.save(festival, actor=actor, file_name=file_name)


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
    # This row shows how a person is written. It is never read as one: see `_is_example`.
    example = [
        "Example Person",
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
        "",
        "",
    ]
    widths = [24, 16, 26, 12, 18, 30, 20, 26, 22, 20, 12, 24, 22]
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
