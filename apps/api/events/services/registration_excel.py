"""Spec 025: Forgiving bilingual registration Excel import/export & guided template."""

from __future__ import annotations

import io
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Q
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from accounts.models import MemberProfile, community_today
from accounts.services.guests import generate_claim_code
from accounts.services.member_import import (
    GENDERS,
    _same_identity_with_namesake_isolation,
    _strip_excel_quote,
)
from accounts.services.member_import import (
    _key as normalize_text_key,
)
from accounts.services.name_match import Card, Lookalikes, card_of, similar, surely_same
from accounts.services.person_numbers import holders, read_number, show_number
from accounts.services.phones import first_phone, normalize_phone
from core import files, filewords
from core.history import record
from core.names import birth_day, birth_year
from events.models import (
    ActivityModule,
    CategoryModule,
    EventCategory,
    EventRegistration,
    Festival,
    RegistrationRequest,
    Team,
    TeamMember,
)
from events.services.caps import limit_problems
from events.services.category_modules import (
    build_signature,
    combine_names,
    default_bracket_format,
)
from events.services.eligibility import (
    age_on,
    check_mixed_doubles_warning,
    fits,
    is_coed_doubles_category,
)
from events.services.excel_io import (
    ENTRIES_SHEET,
    _safe_excel_cell,
    _style_header,
    contains_devanagari,
    iter_festival_translation_rows,
)
from events.services.files import words as files_words
from events.services.final_lists import need_unlocked
from events.services.import_undo import AddedByImport
from events.services.pairing import carry_into_pair

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 2000
ACTIVE_STATUSES = (EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN)
EXAMPLE_NAME = re.compile(r"example (?:player|partner)(?: \d+)?", re.IGNORECASE)
TEAM_TYPES = (EventCategory.EntryType.TEAM, EventCategory.EntryType.GROUP)
LIVE_LOCKED_STATUSES = (ActivityModule.LiveStatus.LIVE, ActivityModule.LiveStatus.COMPLETED)

TRUTHY_TICK_TOKENS = {"✓", "✔", "☑", "yes", "y", "1", "true", "हाँ", "हां", "tick", "x"}
TICK_COLUMN_TOKENS = TRUTHY_TICK_TOKENS | {
    "no",
    "n",
    "0",
    "false",
    "नहीं",
    "नही",
    "-",
    "—",
    "–",
    "na",
    "n/a",
}
LOOKING_PARTNER_TOKENS = {
    "",
    "tbd",
    "tba",
    "looking for partner",
    "looking for a partner",
    "needs partner",
    "partner needed",
    "unpaired",
    "none",
    "na",
    "n/a",
    "-",
    "जोड़ीदार चाहिए",
    "पार्टनर चाहिए",
}
NEGATIVE_TICK_KEYS = {normalize_text_key(t) for t in (TICK_COLUMN_TOKENS - TRUTHY_TICK_TOKENS)}

# "Registrations" is the name in files made before the rename (ADR 0010).
ENTRIES_SHEETS = (ENTRIES_SHEET, "Registrations")

# The words above a column are the same for every file the site reads (spec 076). Here a team and a
# partner share one field, and "Group" holds who a group is for, beside its name in "Category".
_SHARED = {
    "partner": ("partner", "team", "partner_or_team"),
    "partner_hi": ("partner_hi", "team_hi", "partner_or_team_hi"),
    "group": ("group", "for_whom"),
}
REGISTRATION_HEADERS: dict[str, list[str]] = {
    name: [word for part in _SHARED.get(name, (name,)) for word in filewords.HEADERS[part]]
    for name in (
        "registration_id",
        "member_id",
        "serial_no",
        "full_name",
        "full_name_hi",
        "activity",
        "play_format",
        "group",
        "age_tier",
        "category",
        "partner",
        "partner_hi",
        "village_unit",
        "village_unit_hi",
        "status",
        "gender",
        "age",
        "date_of_birth",
        "age_dob",
        "father_or_spouse_name",
        "person_number",
        "phone",
        "district",
        "email",
        "notes",
        "performance_title",
    )
}

# Spec 033 FR-020: words people write for a format, whatever the library calls it.
PLAIN_FORMATS: dict[str, str] = {
    **dict.fromkeys(("solo", "single", "एकल", "अकेले"), EventCategory.EntryType.SOLO),
    **dict.fromkeys(("duet", "duo", "pair", "युगल", "जोड़ी"), EventCategory.EntryType.DOUBLES),
    **dict.fromkeys(("group", "team", "समूह", "टीम"), EventCategory.EntryType.TEAM),
}

_DUAL_HI_COUNTERPART: dict[str, str] = {
    "full_name": "full_name_hi",
    "village_unit": "village_unit_hi",
    "partner": "partner_hi",
}
_DUAL_PRIMARY = {hindi: first for first, hindi in _DUAL_HI_COUNTERPART.items()}

COLUMN_ORDER = [
    "registration_id",
    "member_id",
    "serial_no",
    "full_name",
    "full_name_hi",
    "activity",
    "play_format",
    "group",
    "age_tier",
    "category",
    "partner",
    "partner_hi",
    "village_unit",
    "village_unit_hi",
    "status",
    "gender",
    "age",
    "date_of_birth",
    "age_dob",
    "father_or_spouse_name",
    "phone",
    "district",
    "email",
    "notes",
    "performance_title",
    "person_number",
]

REQUIRED_TEMPLATE_HEADERS = {
    "Game / Activity",
    "Play Format",
    "Player Name",
}

STATUS_ALIASES: dict[str, str] = {
    "digitized": EventRegistration.Status.REGISTERED,
    "digitised": EventRegistration.Status.REGISTERED,
    "डिजिटल प्रविष्टि": EventRegistration.Status.REGISTERED,
    # Sheets made before the rename (ADR 0010).
    "registered": EventRegistration.Status.REGISTERED,
    "register": EventRegistration.Status.REGISTERED,
    "active": EventRegistration.Status.REGISTERED,
    "entered": EventRegistration.Status.REGISTERED,
    "confirmed": EventRegistration.Status.REGISTERED,
    "playing": EventRegistration.Status.REGISTERED,
    "पंजीकृत": EventRegistration.Status.REGISTERED,
    "पक्का": EventRegistration.Status.REGISTERED,
    "checked in": EventRegistration.Status.CHECKED_IN,
    "checked-in": EventRegistration.Status.CHECKED_IN,
    "checkedin": EventRegistration.Status.CHECKED_IN,
    "check in": EventRegistration.Status.CHECKED_IN,
    "present": EventRegistration.Status.CHECKED_IN,
    "उपस्थित": EventRegistration.Status.CHECKED_IN,
    "चेक इन": EventRegistration.Status.CHECKED_IN,
    "withdrawn": EventRegistration.Status.WITHDRAWN,
    "withdraw": EventRegistration.Status.WITHDRAWN,
    "cancelled": EventRegistration.Status.WITHDRAWN,
    "canceled": EventRegistration.Status.WITHDRAWN,
    "out": EventRegistration.Status.WITHDRAWN,
    "left": EventRegistration.Status.WITHDRAWN,
    "not playing": EventRegistration.Status.WITHDRAWN,
    "नाम वापस लिया": EventRegistration.Status.WITHDRAWN,
    "नाम वापस": EventRegistration.Status.WITHDRAWN,
    "वापस": EventRegistration.Status.WITHDRAWN,
    "रद्द": EventRegistration.Status.WITHDRAWN,
    "disqualified": EventRegistration.Status.DISQUALIFIED,
    "dq": EventRegistration.Status.DISQUALIFIED,
    "अयोग्य": EventRegistration.Status.DISQUALIFIED,
}

GENDER_ALIASES: dict[str, str] = {
    **GENDERS,
    "prefer not to say": MemberProfile.Gender.PREFER_NOT_TO_SAY,
}

MEMBER_UPDATE_FIELDS = (
    "full_name",
    "full_name_hi",
    "phone",
    "email",
    "gender",
    "date_of_birth",
    "approx_age",
    "father_or_spouse_name",
    "village_unit",
    "village_unit_hi",
    "district",
)

TEMPLATE_REGISTRATION_HEADERS = [
    "Game / Activity",
    "Play Format",
    "Group",
    "Age Tier",
    "Category",
    "Player Name",
    "Player Name (HI)",
    "Partner / Team",
    "Village / Unit",
    "Village / Unit (HI)",
    "Status",
    "Gender",
    "Age",
    "Date of Birth",
    "Father's / Husband's Name",
    "Mobile No.",
    "District",
    "Email",
    "Notes",
    "Title / Topic",
]
TEMPLATE_COLUMN_WIDTHS = [
    22,
    16,
    14,
    16,
    26,
    26,
    26,
    28,
    22,
    22,
    16,
    12,
    10,
    14,
    26,
    18,
    20,
    28,
    30,
    30,
]

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_HEADER_ALIASES = {
    normalize_text_key(alias).rstrip("."): field_name
    for field_name, aliases in REGISTRATION_HEADERS.items()
    for alias in aliases
}
_BARE_TEAM_HEADER_KEYS = {normalize_text_key("team"), normalize_text_key("टीम")}
_DOB_PREFIX_RE = re.compile(
    r"^(?:dob|d\.o\.b\.?|birth\s*date|birthdate|जन्म\s*(?:तिथि|दिनांक))\s*[:\-–=.]?\s*",
    flags=re.IGNORECASE,
)
_AGE_UNIT_RE = re.compile(
    r"^(\d{1,3})\s*(\+)?\s*(?:वर्ष|साल|yrs?|years?|y\.?o\.?)?$",
    flags=re.IGNORECASE,
)
_BRACKET_PART_RE = re.compile(r"^(.*?)\s*[\(\[]([^)\]]+)[\)\]]\s*$")


class RegistrationImportError(Exception):
    """Domain error raised when a registration Excel/CSV import cannot be read or committed."""

    def __init__(self, code: str, http_status: int = 400, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status
        self.params = params

    def to_payload(self) -> dict[str, Any]:
        return {"code": self.code, "detail": self.code, **self.params}


@dataclass
class ReadyRow:
    """Spec 076: one person of a file whose group and team are known already."""

    values: dict[str, Any]
    category: EventCategory
    # Two rows with the same word here are a pair.
    pair: str = ""
    # Staff said who this is: this member, or one new person for all rows with the same word, or
    # nobody who is on the site or elsewhere in the file.
    member: MemberProfile | None = None
    person: str = ""
    apart: bool = False
    # Whom somebody without a partner would like to play with.
    wish: str = ""


@dataclass
class ReadyRows:
    """What the front part (``services/files``) gives instead of a file. Rows count from 1."""

    name: str
    rows: list[ReadyRow]


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _cell_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else ""
    text = unicodedata.normalize("NFC", str(value)).strip()
    return _strip_excel_quote(text).strip()


def _is_blank(value: Any) -> bool:
    return value is None or _cell_str(value) == ""


def _norm_slash_key(text: Any) -> str:
    cleaned = normalize_text_key(text).rstrip(".")
    return re.sub(r"\s*/\s*", " / ", cleaned)


def _is_sensitive_header(text: Any) -> bool:
    return filewords.is_sensitive(text)


def _match_header_exact_alias(text: Any) -> str | None:
    raw = str(text or "")
    full_key = _norm_slash_key(raw)
    if full_key in _BARE_TEAM_HEADER_KEYS:
        return None
    if full_key in _HEADER_ALIASES:
        return _HEADER_ALIASES[full_key]
    compact = re.sub(r"\s*/\s*", "/", full_key)
    if compact in _BARE_TEAM_HEADER_KEYS:
        return None
    if compact in _HEADER_ALIASES:
        return _HEADER_ALIASES[compact]
    return None


def _match_header_alias(text: Any) -> str | None:
    raw = str(text or "")
    full_key = _norm_slash_key(raw)
    if full_key in _HEADER_ALIASES:
        return _HEADER_ALIASES[full_key]
    compact = re.sub(r"\s*/\s*", "/", full_key)
    if compact in _HEADER_ALIASES:
        return _HEADER_ALIASES[compact]
    for part in raw.split("/"):
        key = normalize_text_key(part).rstrip(".")
        if key in _HEADER_ALIASES:
            return _HEADER_ALIASES[key]
    return None


def _is_truthy_tick(value: Any) -> bool:
    if value is None or isinstance(value, bool):
        return bool(value)
    if isinstance(value, (int, float)):
        return value == 1
    cleaned = _cell_str(value).lower()
    return cleaned in TRUTHY_TICK_TOKENS


def _is_recognized_tick_token(value: Any) -> bool:
    if isinstance(value, bool):
        return True
    if isinstance(value, (int, float)):
        return value in (0, 1)
    cleaned = _cell_str(value).lower()
    return cleaned in TICK_COLUMN_TOKENS


def _column_looks_like_ticks(body: list[list[Any]], col_idx: int) -> bool:
    non_blank = [row[col_idx] for row in body if col_idx < len(row) and not _is_blank(row[col_idx])]
    if not non_blank:
        return False
    return all(_is_recognized_tick_token(val) for val in non_blank)


def _known_column(text: Any) -> str | None:
    """A column of this list, or a play format that people tick."""
    return None if _is_sensitive_header(text) else _match_header_alias(text)


def _read_uploaded_lines(filename: str, content: bytes) -> list[files.Line]:
    """The lines of the first sheet that has a head with names, from the head on.

    Every line keeps its number in the file, and a title above the head does no harm.
    """
    if not content:
        raise RegistrationImportError("bad_file", http_status=400, reason="empty")
    if len(content) > MAX_BYTES:
        raise RegistrationImportError("too_big", http_status=400, max_bytes=MAX_BYTES)
    try:
        sheets = [files.as_table(s, _known_column) for s in files.read(filename, content)]
    except files.FileError as exc:
        reason = exc.code if exc.code in ("empty", "unreadable") else "file_type"
        raise RegistrationImportError("bad_file", http_status=400, reason=reason) from exc
    sheets = [s for s in sheets if s.lines]
    sheets.sort(key=lambda s: s.name not in ENTRIES_SHEETS)
    heads = [(s, files.find_header(s.lines, _known_column, enough=["full_name"])) for s in sheets]
    found = [(s, at) for s, at in heads if at is not None]
    named = [
        (s, at)
        for s, at in found
        if any(_known_column(c) in ("full_name", "full_name_hi") for c in s.lines[at].cells)
    ]
    for sheet, at in named or found:
        return sheet.lines[at:]
    return sheets[0].lines


def _extract_upload(file_obj: Any) -> tuple[str, bytes]:
    if isinstance(file_obj, tuple) and len(file_obj) == 2:
        return str(file_obj[0]), bytes(file_obj[1])
    name = str(getattr(file_obj, "name", "") or "upload.xlsx")
    if isinstance(file_obj, (bytes, bytearray)):
        return name, bytes(file_obj)
    if hasattr(file_obj, "seek"):
        file_obj.seek(0)
    raw = file_obj.read()
    return name, bytes(raw)


def _try_parse_date(raw: Any, eval_day: date) -> tuple[date | None, bool]:
    """Return ``(date_or_none, has_error)`` supporting Excel dates & informal strings."""
    if raw is None or (isinstance(raw, str) and not _cell_str(raw)):
        return None, False
    said = _DOB_PREFIX_RE.sub("", _cell_str(raw)) if isinstance(raw, str) else raw
    parsed = birth_day(said, eval_day)
    return parsed, parsed is None


def _try_parse_age(raw: Any) -> tuple[int | None, bool]:
    """Return ``(age_or_none, is_uncertain)`` for numbers, bands (60+), and Hindi (12 वर्ष)."""
    if raw is None:
        return None, False
    if isinstance(raw, bool):
        return None, True
    if isinstance(raw, (int, float)):
        if float(raw).is_integer() and 1 <= int(raw) <= 120:
            return int(raw), False
        return None, True
    text = _cell_str(raw).translate(_DEVANAGARI_DIGITS)
    if not text:
        return None, False
    if "?" in text:
        stripped = text.replace("?", "").strip()
        match = _AGE_UNIT_RE.match(stripped)
        if match:
            val = int(match.group(1))
            if 1 <= val <= 120:
                return val, True
        return None, True
    if text.endswith(".0"):
        text = text[:-2]
    match = _AGE_UNIT_RE.match(text)
    if not match:
        return None, True
    val = int(match.group(1))
    if 1 <= val <= 120:
        return val, False
    return None, True


_NUMERIC_DATE_RE = re.compile(r"^(\d{1,2})[./-](\d{1,2})[./-]\d{2,4}$")


def _day_or_month(raw: Any, parsed: date | None) -> list[dict[str, Any]]:
    """Spec 037 FR-004: ``03/04/1990`` is read day first; staff see how, because it may be wrong."""
    found = _NUMERIC_DATE_RE.match(_cell_str(raw).translate(_DEVANAGARI_DIGITS).strip())
    if parsed is None or found is None:
        return []
    one, two = int(found.group(1)), int(found.group(2))
    if one == two or one > 12 or two > 12:
        return []
    return [
        {
            "code": "day_or_month",
            "detail": f"Read as {parsed:%d %B %Y}. Check that day and month are not swapped.",
            "meta": {"value": _cell_str(raw)[:30], "date": parsed.isoformat()},
        }
    ]


def _unknown_person_number(shown: str) -> dict[str, Any]:
    return {
        "code": "person_number_unknown",
        "detail": f"Person number {shown[:20]} is not used: nobody has it, or the name differs.",
        "meta": {"number": shown[:20]},
    }


def _can_be(draft: _EntryDraft, member: MemberProfile) -> bool:
    """A number points at this person; does anything else on the row agree?"""
    return bool(
        (draft.phone and draft.phone == member.phone)
        or (draft.parsed_dob and draft.parsed_dob == member.date_of_birth)
        or similar(draft.player_name, member.full_name)
        or (member.full_name_hi and similar(draft.player_name, member.full_name_hi))
    )


def _card_of_draft(draft: _EntryDraft) -> Card:
    return Card(
        ref=None,
        name=draft.player_name,
        name_hi=draft.player_name_hi,
        father=draft.father_or_spouse_name,
        village=draft.village_unit,
        village_hi=draft.village_unit_hi,
        phone=draft.phone,
        gender=draft.gender,
        born=draft.parsed_dob,
        email=(draft.email or "").strip().casefold(),
    )


def _parse_age_and_dob(
    raw_age: Any,
    raw_dob: Any,
    raw_combined: Any,
    eval_day: date,
) -> tuple[int | None, date | None, list[dict[str, Any]]]:
    """Parse separate Age/DOB columns and combined Age / DOB cells without failing rows."""
    warnings: list[dict[str, Any]] = []
    parsed_age: int | None = None
    parsed_dob: date | None = None
    uncertain_reasons: list[str] = []

    if _is_blank(raw_age):
        # "1985" where a date belongs: only the year is known, so only the age is.
        year = birth_year(raw_dob, eval_day) or birth_year(raw_combined, eval_day)
        if year is not None and eval_day.year > year:
            raw_age = eval_day.year - year
    raw_dob = None if birth_year(raw_dob, eval_day) else raw_dob
    raw_combined = None if birth_year(raw_combined, eval_day) else raw_combined
    if not _is_blank(raw_age):
        age_val, age_bad = _try_parse_age(raw_age)
        parsed_age = age_val
        if age_bad:
            uncertain_reasons.append(f"age:{_cell_str(raw_age)[:30]}")

    if not _is_blank(raw_dob):
        dob_text = _cell_str(raw_dob)
        if "?" in dob_text:
            uncertain_reasons.append(f"dob:{dob_text[:30]}")
            cleaned_dob = dob_text.replace("?", "").strip()
            dob_val, _ = _try_parse_date(cleaned_dob, eval_day)
            parsed_dob = dob_val
        else:
            dob_val, dob_bad = _try_parse_date(raw_dob, eval_day)
            if dob_val is not None:
                parsed_dob = dob_val
            elif dob_bad:
                # Forgiving fallback: some handwritten sheets put "60+" or "12 वर्ष" inside DOB.
                age_fallback, age_fb_bad = _try_parse_age(raw_dob)
                if age_fallback is not None and parsed_age is None:
                    parsed_age = age_fallback
                    if age_fb_bad:
                        uncertain_reasons.append(f"dob:{dob_text[:30]}")
                else:
                    uncertain_reasons.append(f"dob:{dob_text[:30]}")

    if not _is_blank(raw_combined):
        if isinstance(raw_combined, (date, datetime)):
            dob_val, dob_bad = _try_parse_date(raw_combined, eval_day)
            if dob_val is not None and parsed_dob is None:
                parsed_dob = dob_val
            elif dob_bad:
                uncertain_reasons.append(f"age_dob:{_cell_str(raw_combined)[:30]}")
        else:
            combo = _cell_str(raw_combined).translate(_DEVANAGARI_DIGITS)
            has_q = "?" in combo
            combo_clean = combo.replace("?", "").strip()
            bracket = _BRACKET_PART_RE.match(combo_clean)
            if bracket:
                left, right = bracket.group(1).strip(), bracket.group(2).strip()
                left_age, left_age_bad = _try_parse_age(left)
                right_dob, right_dob_bad = _try_parse_date(right, eval_day)
                if left_age is not None and parsed_age is None:
                    parsed_age = left_age
                if right_dob is not None and parsed_dob is None:
                    parsed_dob = right_dob
                if has_q or left_age_bad or right_dob_bad:
                    uncertain_reasons.append(f"age_dob:{combo[:40]}")
            elif _DOB_PREFIX_RE.match(combo_clean):
                dob_val, dob_bad = _try_parse_date(combo_clean, eval_day)
                if dob_val is not None and parsed_dob is None:
                    parsed_dob = dob_val
                if has_q or dob_bad:
                    uncertain_reasons.append(f"age_dob:{combo[:40]}")
            else:
                dob_val, dob_bad = _try_parse_date(combo_clean, eval_day)
                if dob_val is not None and not dob_bad:
                    if parsed_dob is None:
                        parsed_dob = dob_val
                    if has_q:
                        uncertain_reasons.append(f"age_dob:{combo[:40]}")
                else:
                    age_val, age_bad = _try_parse_age(combo_clean)
                    if age_val is not None:
                        if parsed_age is None:
                            parsed_age = age_val
                        if has_q or age_bad:
                            uncertain_reasons.append(f"age_dob:{combo[:40]}")
                    else:
                        uncertain_reasons.append(f"age_dob:{combo[:40]}")

    if parsed_age is not None and parsed_dob is not None:
        computed = age_on(parsed_dob, eval_day)
        if computed is not None and abs(computed - parsed_age) > 1:
            uncertain_reasons.append(f"conflict:{parsed_age}_vs_{computed}")

    warnings += _day_or_month(raw_dob if not _is_blank(raw_dob) else raw_combined, parsed_dob)
    if uncertain_reasons:
        warnings.append(
            {
                "code": "uncertain_age_dob",
                "detail": (
                    "Age or date of birth could not be confirmed unambiguously; please review."
                ),
                "meta": {"reasons": uncertain_reasons},
            }
        )
    return parsed_age, parsed_dob, warnings


def _build_tick_alias_map(
    format_modules: list[CategoryModule],
) -> dict[str, CategoryModule]:
    mapping: dict[str, CategoryModule] = {}
    for mod in format_modules:
        for token in (mod.name, mod.name_hi, mod.slug, mod.slug.replace("-", " ")):
            key = normalize_text_key(token).rstrip(".")
            if key:
                mapping.setdefault(key, mod)
        if mod.entry_type == EventCategory.EntryType.SOLO:
            for abbr in ("sgl", "sgls", "single"):
                mapping.setdefault(abbr, mod)
        elif mod.entry_type == EventCategory.EntryType.DOUBLES:
            for abbr in ("dbl", "dbls", "double"):
                mapping.setdefault(abbr, mod)
        elif mod.entry_type == EventCategory.EntryType.TEAM:
            mapping.setdefault("tm", mod)
    return mapping


def _build_group_alias_map(group_modules: list[CategoryModule]) -> dict[str, CategoryModule]:
    mapping: dict[str, CategoryModule] = {}
    for mod in group_modules:
        for token in (
            mod.name,
            mod.name_hi,
            mod.slug,
            mod.slug.replace("-", " "),
            mod.youth_name,
            mod.youth_name_hi,
            mod.doubles_name,
            mod.doubles_name_hi,
        ):
            key = normalize_text_key(token).rstrip(".")
            if key:
                mapping.setdefault(key, mod)
    return mapping


def _build_age_alias_map(age_modules: list[CategoryModule]) -> dict[str, CategoryModule]:
    mapping: dict[str, CategoryModule] = {}
    for mod in age_modules:
        for token in (mod.name, mod.name_hi, mod.slug, mod.slug.replace("-", " ")):
            key = normalize_text_key(token).rstrip(".")
            if key:
                mapping.setdefault(key, mod)
        if mod.age_min is None and mod.age_max is not None:
            upper = mod.age_max + 1
            for alias in (
                f"u{upper}",
                f"u {upper}",
                f"u-{upper}",
                f"under {upper}",
                f"under{upper}",
            ):
                mapping.setdefault(normalize_text_key(alias), mod)
        elif mod.age_min is not None and mod.age_max is None:
            for alias in (f"{mod.age_min}+", f"{mod.age_min} plus", f"{mod.age_min} above"):
                mapping.setdefault(normalize_text_key(alias), mod)
    return mapping


def _split_combined_doubles_name(raw_name: str) -> tuple[str, str] | None:
    """Split ``Jay + Deepak Dixit`` into ``(Jay Dixit, Deepak Dixit)`` when both sides exist."""
    if "+" not in raw_name:
        return None
    parts = [p.strip() for p in raw_name.split("+")]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        return None
    name_a, name_b = parts
    a_tokens = name_a.split()
    b_tokens = name_b.split()
    if len(a_tokens) == 1 and len(b_tokens) >= 2:
        name_a = f"{name_a} {b_tokens[-1]}"
    return name_a[:150], name_b[:150]


@dataclass
class _EntryDraft:
    row_key: str
    source_row: int
    player_name: str
    partner_raw: str
    split_from: str | None
    activity: ActivityModule | None
    activity_name: str
    category: EventCategory | None
    missing_category_key: str | None
    format_mod: CategoryModule | None
    group_mod: CategoryModule | None
    age_mod: CategoryModule | None
    category_name: str
    status_target: str
    status_explicit: bool
    needs_partner: bool
    requested_partner_name: str
    team_name: str
    notes: str
    village_unit: str
    district: str
    father_or_spouse_name: str
    phone: str
    email: str
    gender: str
    parsed_age: int | None
    parsed_dob: date | None
    member_action: str = "new"
    registration_action: str = "new"
    matched_member: MemberProfile | None = None
    person_key: str = ""
    member_changes: list[str] = field(default_factory=list)
    pair_group_id: str | None = None
    partner_name_display: str = ""
    warnings: list[dict[str, Any]] = field(default_factory=list)
    problems: list[dict[str, Any]] = field(default_factory=list)
    existing_registration: EventRegistration | None = None
    is_team_entry: bool = False
    is_duplicate_in_sheet: bool = False
    pair_conflict: bool = False
    preserve_existing_phone: bool = False
    # Found by birth date: another spelling in the sheet is no correction.
    keep_spelling: bool = False
    matched_via: str = ""
    player_name_hi: str = ""
    village_unit_hi: str = ""
    team_name_hi: str = ""
    performance_title: str = ""
    chosen: MemberProfile | None = None
    same_as: str = ""
    apart: bool = False

    def as_row_dict(self) -> dict[str, Any]:
        return {
            "row_key": self.row_key,
            "source_row": self.source_row,
            "person_key": self.person_key,
            "player_name": self.player_name,
            "partner_name": self.partner_name_display,
            "split_from": self.split_from,
            "activity_name": self.activity_name,
            "category_name": self.category_name,
            "category_id": str(self.category.id) if self.category is not None else None,
            "missing_category_key": self.missing_category_key,
            "member_action": self.member_action,
            "registration_action": self.registration_action,
            "status_target": self.status_target,
            "parsed_age": self.parsed_age,
            "parsed_dob": self.parsed_dob.isoformat() if self.parsed_dob is not None else None,
            "warnings": self.warnings,
            "problems": self.problems,
        }


def _has_category_mismatch(
    category: EventCategory,
    *,
    explicit_format: CategoryModule | None,
    explicit_group: CategoryModule | None,
    explicit_age: CategoryModule | None,
) -> bool:
    if explicit_format is not None and explicit_format.entry_type != category.entry_type:
        return True
    division = category.division if category.division_id is not None else None
    cat_gender = category.gender_filter or (division.gender if division is not None else "")
    if explicit_group is not None and (explicit_group.gender or "") != (cat_gender or ""):
        return True
    if explicit_age is not None:
        cat_min = (
            category.age_min
            if category.age_min is not None
            else (division.age_min if division is not None else None)
        )
        cat_max = (
            category.age_max
            if category.age_max is not None
            else (division.age_max if division is not None else None)
        )
        if explicit_age.age_min != cat_min or explicit_age.age_max != cat_max:
            return True
    return False


def _speaks_against(
    category: EventCategory, group: CategoryModule | None, age: CategoryModule | None
) -> bool:
    """The row names a gender or an age that the group is not for."""
    division = category.division if category.division_id is not None else None
    gender = category.gender_filter or (division.gender if division is not None else "")
    if group is not None and gender and (group.gender or "") != gender:
        return True
    low = category.age_min if category.age_min is not None else getattr(division, "age_min", None)
    high = category.age_max if category.age_max is not None else getattr(division, "age_max", None)
    limited = low is not None or high is not None
    return age is not None and limited and (age.age_min, age.age_max) != (low, high)


def _unique_row_key(base: str, used_keys: set[str]) -> str:
    if base not in used_keys:
        used_keys.add(base)
        return base
    suffix = 2
    while f"{base}:{suffix}" in used_keys:
        suffix += 1
    key = f"{base}:{suffix}"
    used_keys.add(key)
    return key


def _merge_bilingual_values(
    existing_en: str,
    existing_hi: str,
    incoming_en: str,
    incoming_hi: str,
    *,
    max_length: int,
    allow_mirror_hi_to_en: bool = True,
) -> tuple[str, str]:
    """Merge English & Hindi text pairs while preserving Devanagari in ``*_hi``.

    When ``existing_en`` holds Devanagari and ``existing_hi`` is blank, supplying an English
    counterpart automatically moves the existing Devanagari text into ``*_hi`` and stores
    the English text in the primary field.
    """
    cur_en = (existing_en or "").strip()
    cur_hi = (existing_hi or "").strip()
    inc_en = (incoming_en or "").strip()[:max_length]
    inc_hi = (incoming_hi or "").strip()[:max_length]

    next_en = cur_en
    next_hi = cur_hi

    if inc_en and not contains_devanagari(inc_en):
        if not next_hi and cur_en and contains_devanagari(cur_en):
            next_hi = cur_en[:max_length]
        next_en = inc_en
    elif inc_en and contains_devanagari(inc_en):
        if not inc_hi and not next_hi:
            next_hi = inc_en
        if not next_en or contains_devanagari(next_en):
            next_en = inc_en

    if inc_hi:
        next_hi = inc_hi
        if allow_mirror_hi_to_en and not next_en:
            next_en = inc_hi

    return next_en[:max_length], next_hi[:max_length]


def _assign_bilingual_column(
    col_map: dict[int, str],
    col_labels: dict[int, str],
    idx: int,
    field_name: str,
    label: str,
) -> bool:
    """Assign a header column, pairing dual English + Hindi headers in one sheet."""
    used = set(col_map.values())
    if field_name not in used:
        col_map[idx] = field_name
        col_labels[idx] = label
        return True
    hi_field = _DUAL_HI_COUNTERPART.get(field_name)
    if not hi_field or hi_field in used:
        return False
    prev_idx = next((k for k, v in col_map.items() if v == field_name), None)
    if prev_idx is None:
        return False
    prev_label = col_labels.get(prev_idx, "")
    if contains_devanagari(label) and not contains_devanagari(prev_label):
        col_map[idx] = hi_field
        col_labels[idx] = label
        return True
    if contains_devanagari(prev_label) and not contains_devanagari(label):
        col_map[prev_idx] = hi_field
        col_map[idx] = field_name
        col_labels[idx] = label
        return True
    return False


def _merge_member_values(draft: _EntryDraft) -> dict[str, Any]:
    return {
        "full_name": draft.player_name,
        "full_name_hi": draft.player_name_hi,
        "phone": draft.phone,
        "email": draft.email,
        "gender": draft.gender,
        "date_of_birth": draft.parsed_dob,
        "approx_age": draft.parsed_age,
        "father_or_spouse_name": draft.father_or_spouse_name,
        "village_unit": draft.village_unit,
        "village_unit_hi": draft.village_unit_hi,
        "district": draft.district,
    }


def _resolve_bilingual_member_values(
    existing: MemberProfile | None,
    values: dict[str, Any],
) -> dict[str, Any]:
    """Return effective member values after applying bilingual Devanagari move-to-``_hi``."""
    resolved = dict(values)
    next_name, next_name_hi = _merge_bilingual_values(
        existing.full_name if existing is not None else "",
        existing.full_name_hi if existing is not None else "",
        str(values.get("full_name") or ""),
        str(values.get("full_name_hi") or ""),
        max_length=150,
        allow_mirror_hi_to_en=True,
    )
    resolved["full_name"] = next_name
    resolved["full_name_hi"] = next_name_hi
    next_village, next_village_hi = _merge_bilingual_values(
        existing.village_unit if existing is not None else "",
        existing.village_unit_hi if existing is not None else "",
        str(values.get("village_unit") or ""),
        str(values.get("village_unit_hi") or ""),
        max_length=120,
        allow_mirror_hi_to_en=False,
    )
    resolved["village_unit"] = next_village
    resolved["village_unit_hi"] = next_village_hi
    return resolved


_SPELLED_FIELDS = (
    "full_name",
    "full_name_hi",
    "father_or_spouse_name",
    "village_unit",
    "village_unit_hi",
)


def _without_respelling(existing: MemberProfile, values: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in values.items() if k not in _SPELLED_FIELDS or not getattr(existing, k)}


def _only_filling(existing: MemberProfile, values: dict[str, Any]) -> dict[str, Any]:
    """Spec 076: what the site has already stays. A name that only moves to its Hindi place, because
    the sheet brings the English one, is not lost and may move."""
    effective = _resolve_bilingual_member_values(existing, values)
    out = dict(values)
    for fname in MEMBER_UPDATE_FIELDS:
        old, new = getattr(existing, fname), effective.get(fname)
        if old in (None, "") or new in (None, ""):
            continue
        twin = _DUAL_HI_COUNTERPART.get(fname)
        if twin and new != old and not getattr(existing, twin) and effective.get(twin) == old:
            continue
        out.pop(fname, None)
    return out


_NAMES_OF_A_PERSON = (
    "full_name",
    "full_name_hi",
    "village_unit",
    "village_unit_hi",
    "father_or_spouse_name",
    "district",
)


def replaced_by_sheet(draft: _EntryDraft) -> list[str]:
    """The details of a known person that the sheet says differently (spec 076)."""
    person = draft.matched_member
    if person is None:
        return []
    values = _merge_member_values(draft)
    if draft.keep_spelling:
        values = _without_respelling(person, values)
    same = set(_member_changes(person, _only_filling(person, values)))
    if draft.preserve_existing_phone:
        same.add("phone")
    effective = _resolve_bilingual_member_values(person, values)
    for fname in _NAMES_OF_A_PERSON:
        # A comma or a capital letter more is not another name.
        if files_words.name_key(getattr(person, fname)) == files_words.name_key(
            effective.get(fname)
        ):
            same.add(fname)
    return [f for f in _member_changes(person, values) if f not in same]


def _member_changes(existing: MemberProfile, values: dict[str, Any]) -> list[str]:
    effective = _resolve_bilingual_member_values(existing, values)
    changed: list[str] = []
    for fname in MEMBER_UPDATE_FIELDS:
        new_val = effective.get(fname)
        if new_val in (None, ""):
            continue
        if fname == "email" and existing.user_id is not None:
            continue
        first = _DUAL_PRIMARY.get(fname, "")
        if first and new_val == getattr(existing, first) == effective.get(first):
            continue  # The name in Hindi letters once more, in its second place.
        if getattr(existing, fname) != new_val:
            changed.append(fname)
    return changed


def _join_distinct_notes_checked(notes_iter: list[str]) -> tuple[str, int]:
    seen: list[str] = []
    seen_norm: set[str] = set()
    for note in notes_iter:
        cleaned = (note or "").strip()
        if not cleaned:
            continue
        key = normalize_text_key(cleaned)
        if key in seen_norm:
            continue
        seen_norm.add(key)
        seen.append(cleaned)
    joined = "; ".join(seen)
    return joined[:500], len(joined)


def _join_distinct_notes(notes_iter: list[str]) -> str:
    joined, _ = _join_distinct_notes_checked(notes_iter)
    return joined


def _maybe_add_notes_truncated_warning(drafts_list: list[_EntryDraft], full_len: int) -> None:
    if full_len <= 500:
        return
    for md in drafts_list:
        if any(w["code"] == "notes_truncated" for w in md.warnings):
            continue
        md.warnings.append(
            {
                "code": "notes_truncated",
                "detail": (
                    f"Combined notes exceeded 500 characters ({full_len}) "
                    "and were shortened to fit."
                ),
                "meta": {"original_length": full_len, "limit": 500},
            }
        )


def _resolve_pair_status_target(
    d_a: _EntryDraft,
    d_b: _EntryDraft,
    existing_status: str | None = None,
) -> tuple[str, bool]:
    status_explicit = d_a.status_explicit or d_b.status_explicit
    status_target = d_a.status_target if d_a.status_explicit else d_b.status_target
    if (
        existing_status is not None
        and d_a.status_explicit
        and d_b.status_explicit
        and d_a.status_target != d_b.status_target
    ):
        if d_a.status_target != existing_status:
            status_target = d_a.status_target
        elif d_b.status_target != existing_status:
            status_target = d_b.status_target
    return status_target, status_explicit


def _registration_has_changes(
    reg: EventRegistration,
    *,
    status_target: str,
    status_explicit: bool,
    notes: str,
    needs_partner: bool | None = None,
    requested_partner_name: str | None = None,
    added_members: bool = False,
) -> bool:
    if added_members:
        return True
    if status_explicit and reg.status != status_target:
        return True
    if notes and reg.notes != notes[:500]:
        return True
    if (
        needs_partner is not None
        and reg.member_id is not None
        and reg.needs_partner != needs_partner
    ):
        return True
    if (
        requested_partner_name is not None
        and reg.member_id is not None
        and requested_partner_name != ""
        and reg.requested_partner_name != requested_partner_name[:150]
    ):
        return True
    return False


def _synthetic_member(
    draft: _EntryDraft,
    sheet_demographics: dict[str, dict[str, Any]] | None = None,
) -> MemberProfile:
    base = draft.matched_member
    extra = (sheet_demographics or {}).get(draft.person_key, {}) if draft.person_key else {}
    gender = draft.gender or extra.get("gender") or (base.gender if base else "")
    dob = draft.parsed_dob or extra.get("parsed_dob") or (base.date_of_birth if base else None)
    approx_age = (
        draft.parsed_age
        if draft.parsed_age is not None
        else (
            extra.get("parsed_age")
            if extra.get("parsed_age") is not None
            else (base.approx_age if base else None)
        )
    )
    return MemberProfile(
        full_name=draft.player_name or (base.full_name if base else ""),
        gender=gender,
        date_of_birth=dob,
        approx_age=approx_age,
    )


def _category_for_eligibility(draft: _EntryDraft) -> EventCategory | None:
    if draft.category is not None:
        return draft.category
    if draft.activity is None or draft.format_mod is None:
        return None
    return EventCategory(
        module=draft.activity,
        name=draft.category_name,
        entry_type=draft.format_mod.entry_type,
        gender_filter=draft.group_mod.gender if draft.group_mod is not None else "",
        age_min=draft.age_mod.age_min if draft.age_mod is not None else None,
        age_max=draft.age_mod.age_max if draft.age_mod is not None else None,
        module_signature="synthetic",
    )


def _is_coed_doubles_draft(draft: _EntryDraft) -> bool:
    if draft.category is not None:
        return is_coed_doubles_category(draft.category)
    return (
        draft.format_mod is not None
        and draft.format_mod.entry_type == EventCategory.EntryType.DOUBLES
        and draft.group_mod is not None
        and not (draft.group_mod.gender or "")
    )


def _entry_type_of(draft: _EntryDraft) -> str:
    if draft.category is not None:
        return draft.category.entry_type
    return draft.format_mod.entry_type if draft.format_mod is not None else ""


def _pair_category_key(draft: _EntryDraft) -> str:
    if draft.category is not None:
        return f"cat:{draft.category.id}"
    if draft.missing_category_key:
        return f"miss:{draft.missing_category_key}"
    return ""


def _only_group_that_fits(
    groups: list[EventCategory],
    *,
    raw_format: str,
    has_format: bool,
    narrowed: bool,
    partner: str,
) -> EventCategory | None:
    """The group a row means when its format is missing or in other words (spec 033 FR-020).

    ``None`` when more than one fits: the row then asks for the group instead of guessing.
    """
    if has_format or narrowed:
        return None
    if raw_format:
        words = normalize_text_key(raw_format)
        named = [
            c
            for c in groups
            if words in {normalize_text_key(c.name), normalize_text_key(c.name_hi)}
        ]
        if len(named) == 1:
            return named[0]
        kinds = {PLAIN_FORMATS[words]} if words in PLAIN_FORMATS else set()
    else:
        token = normalize_text_key(partner)
        has_partner = bool(token) and token not in NEGATIVE_TICK_KEYS
        kinds = (
            {EventCategory.EntryType.DOUBLES, *TEAM_TYPES}
            if has_partner
            else {EventCategory.EntryType.SOLO}
        )
        if len(groups) < 2 or not any(c.entry_type == EventCategory.EntryType.SOLO for c in groups):
            return None
    if EventCategory.EntryType.TEAM in kinds:
        kinds |= set(TEAM_TYPES)
    fitting = [c for c in groups if c.entry_type in kinds]
    return fitting[0] if len(fitting) == 1 else None


def _with_named_partners(
    festival: Festival,
    drafts: list[_EntryDraft],
    used_row_keys: set[str],
    skip_set: set[str],
) -> list[_EntryDraft]:
    """Spec 033 FR-013: a partner named only beside a player becomes an entry of their own.

    Left alone when either of them has a row, or an entry, in that group already.
    """
    waiting = [
        d
        for d in drafts
        if d.category is not None
        and d.category.entry_type == EventCategory.EntryType.DOUBLES
        and d.requested_partner_name
        and not d.problems
        and d.status_target in ACTIVE_STATUSES
        and d.row_key not in skip_set
    ]
    if not waiting:
        return drafts
    group_ids = {d.category.id for d in waiting if d.category is not None}
    taken: dict[UUID, list[str]] = {gid: [] for gid in group_ids}
    rows_here: dict[UUID, list[str]] = {gid: [] for gid in group_ids}
    for d in drafts:
        if d.category is not None and d.category.id in group_ids:
            rows_here[d.category.id].append(d.player_name)
    for reg in (
        EventRegistration.objects.filter(category_id__in=group_ids, status__in=ACTIVE_STATUSES)
        .select_related("member", "team")
        .prefetch_related("team__members__member")
    ):
        people = [reg.member] if reg.member is not None else []
        if reg.team is not None:
            people += [p.member for p in reg.team.members.all() if p.member is not None]
            taken[reg.category_id] += [p.guest_name for p in reg.team.members.all() if p.guest_name]
        for person in people:
            taken[reg.category_id] += [n for n in (person.full_name, person.full_name_hi) if n]
    asked_twice = Counter(
        (d.category.id, normalize_text_key(d.requested_partner_name))
        for d in waiting
        if d.category is not None
    )
    out: list[_EntryDraft] = []
    wanted = {d.row_key for d in waiting}
    for d in drafts:
        out.append(d)
        if d.row_key not in wanted or d.category is None:
            continue
        name = d.requested_partner_name.strip()
        gid = d.category.id
        if (
            asked_twice[(gid, normalize_text_key(name))] > 1
            or similar(name, d.player_name)
            or any(similar(name, other) for other in rows_here[gid] + taken[gid])
            or any(similar(d.player_name, other) for other in taken[gid])
        ):
            continue
        pair_id = f"named:{d.row_key}"
        out.append(
            replace(
                d,
                row_key=_unique_row_key(f"{d.row_key}:partner", used_row_keys),
                player_name=name,
                player_name_hi=name if contains_devanagari(name) else "",
                partner_raw=d.player_name,
                split_from=f"{d.player_name} + {name}"[:150],
                needs_partner=False,
                requested_partner_name="",
                partner_name_display=d.player_name,
                father_or_spouse_name="",
                phone="",
                email="",
                gender="",
                parsed_age=None,
                parsed_dob=None,
                notes="",
                registration_action="pair_linked",
                pair_group_id=pair_id,
                member_changes=[],
                warnings=[],
                problems=[],
            )
        )
        d.pair_group_id = pair_id
        d.needs_partner = False
        d.requested_partner_name = ""
        d.partner_name_display = name
        d.registration_action = "pair_linked"
    return out


def _take_decisions(ready: ReadyRows, drafts: list[_EntryDraft]) -> None:
    pairs: dict[str, list[_EntryDraft]] = {}
    for draft in drafts:
        row = ready.rows[draft.source_row - 1]
        draft.chosen, draft.same_as, draft.apart = row.member, row.person, row.apart
        if row.pair:
            pairs.setdefault(row.pair, []).append(draft)
    for word, two in pairs.items():
        if len(two) != 2:
            continue
        for this, other in (two, reversed(two)):
            this.pair_group_id = f"ready:{word}"
            this.needs_partner = False
            this.requested_partner_name = ""
            this.partner_name_display = other.player_name
            this.registration_action = "pair_linked"


def _people_here(
    entries: list[EventRegistration], members: dict[UUID, MemberProfile]
) -> dict[tuple[UUID, str], list[MemberProfile]]:
    """Who is in a group already, by group and name (spec 076): the same name in the same group is
    the same person, unless something else on the row disagrees. Who is out of it by now counts
    where nobody else has the name."""
    now: dict[tuple[UUID, str], list[MemberProfile]] = {}
    before: dict[tuple[UUID, str], list[MemberProfile]] = {}
    for entry in entries:
        out = now if entry.status in ACTIVE_STATUSES else before
        ids = [entry.member_id]
        if entry.team is not None:
            ids += [player.member_id for player in entry.team.members.all()]
        for person in (members[i] for i in ids if i in members):
            names = (person.full_name, person.full_name_hi)
            for key in {files_words.name_key(n) for n in names} - {""}:
                same = out.setdefault((entry.category_id, key), [])
                if person not in same:
                    same.append(person)
    return {**before, **now}


def _disagrees(draft: _EntryDraft, person: MemberProfile) -> bool:
    """Something both know is different: then it is a namesake."""
    pairs: list[tuple[Any, Any]] = [
        (draft.phone, person.phone),
        (draft.parsed_dob, person.date_of_birth),
        (draft.gender, person.gender),
        (
            normalize_text_key(draft.father_or_spouse_name),
            normalize_text_key(person.father_or_spouse_name),
        ),
    ]
    if any(a and b and a != b for a, b in pairs):
        return True
    ours = {normalize_text_key(v) for v in (draft.village_unit, draft.village_unit_hi)} - {""}
    theirs = {normalize_text_key(v) for v in (person.village_unit, person.village_unit_hi)} - {""}
    return bool(ours and theirs and not ours & theirs)


def _listed_again(
    drafts: list[_EntryDraft],
    active: dict[tuple[UUID, UUID], EventRegistration],
    known: dict[tuple[UUID, UUID], EventRegistration],
) -> None:
    """Spec 076: what a line means for an entry that is there. Whoever withdrew and stands in the
    new list takes part again, unless the list says how it is about one of the two of a pair.
    "Digitized" takes no check-in back: the list may be from the evening before."""
    status = EventRegistration.Status
    said = {d.pair_group_id for d in drafts if d.pair_group_id and d.status_explicit}
    for d in drafts:
        if d.is_team_entry or d.category is None or d.matched_member is None:
            continue
        place = (d.matched_member.id, d.category.id)
        entry = known.get(place)
        if entry is None:
            continue
        if d.status_explicit:
            same_kind = bool(entry.team_id) == bool(d.pair_group_id)
            here = entry.status == status.CHECKED_IN
            if here and same_kind and d.status_target == status.REGISTERED:
                d.status_target = entry.status
        elif (
            d.pair_group_id not in said and place not in active and entry.status == status.WITHDRAWN
        ):
            d.status_explicit = True
            d.status_target = status.REGISTERED


def _save_titles(
    drafts: list[_EntryDraft], people: dict[str, MemberProfile], *, actor_stamp: str
) -> None:
    """A title in the sheet fills or corrects the title of that person's entry."""
    titled = [
        (d, member, d.category)
        for d in drafts
        if d.performance_title
        and d.category is not None
        and (member := people.get(d.person_key)) is not None
    ]
    if not titled:
        return
    members = {member.pk for _, member, _ in titled}
    entry_of: dict[tuple[UUID, UUID | None], EventRegistration] = {}
    for reg in (
        EventRegistration.objects.filter(category__in={group.pk for _, _, group in titled})
        .filter(Q(member__in=members) | Q(team__members__member__in=members))
        .distinct()
        .prefetch_related("team__members")
        .order_by("created_at", "pk")
    ):
        players = reg.team.members.all() if reg.team is not None else ()
        for pk in {reg.member_id, *(m.member_id for m in players)}:
            other = entry_of.get((reg.category_id, pk))
            # Of two entries it is the one that takes part.
            if other is None or (
                reg.status in ACTIVE_STATUSES and other.status not in ACTIVE_STATUSES
            ):
                entry_of[reg.category_id, pk] = reg
    for d, member, group in titled:
        entry = entry_of.get((group.pk, member.pk))
        if entry is not None and entry.performance_title != d.performance_title:
            entry.performance_title = d.performance_title
            entry.version += 1
            entry.field_updated_at = {
                **(entry.field_updated_at or {}),
                "performance_title": actor_stamp,
            }
            entry.save(
                update_fields=["performance_title", "version", "field_updated_at", "updated_at"]
            )


def _analyze_registration_sheet(
    festival: Festival,
    file_obj: Any,
    *,
    module_id: UUID | str | None = None,
    on_match: str = "update",
    skip_row_keys: set[str] | None = None,
) -> tuple[dict[str, Any], list[_EntryDraft], dict[str, dict[str, Any]], bool]:
    """Parse, expand, match, and validate a registration spreadsheet without DB writes."""
    if on_match not in ("update", "skip", "fill"):
        on_match = "update"
    skip_set = set(skip_row_keys or ())
    ready = file_obj if isinstance(file_obj, ReadyRows) else None
    if ready is not None:
        filled = {"full_name", *(f for r in ready.rows for f in r.values)}
        fields = [f for f in COLUMN_ORDER if f in filled]
        header: list[Any] = list(fields)
        body = [[r.values.get(f) for f in fields] for r in ready.rows]
        numbers = list(range(1, len(body) + 1))
    else:
        fields = []
        lines = _read_uploaded_lines(*_extract_upload(file_obj))
        header, body = lines[0].cells, [x.cells for x in lines[1:]]
        numbers = [x.no for x in lines[1:]]

    eval_day = festival.start_date or community_today()
    festival_modules = list(
        ActivityModule.objects.filter(festival=festival).order_by("display_order", "name")
    )
    scoped_module: ActivityModule | None = None
    if module_id is not None:
        target_id = UUID(str(module_id))
        scoped_module = next((m for m in festival_modules if m.id == target_id), None)

    all_blocks = list(CategoryModule.objects.all().order_by("display_order", "name"))
    active_blocks = [m for m in all_blocks if m.active]
    inactive_blocks = [m for m in all_blocks if not m.active]
    format_blocks = [m for m in active_blocks if m.dimension == CategoryModule.Dimension.FORMAT]
    group_blocks = [m for m in active_blocks if m.dimension == CategoryModule.Dimension.GROUP]
    age_blocks = [m for m in active_blocks if m.dimension == CategoryModule.Dimension.AGE_TIER]
    inactive_group_alias_map = _build_group_alias_map(
        [m for m in inactive_blocks if m.dimension == CategoryModule.Dimension.GROUP]
    )
    inactive_age_alias_map = _build_age_alias_map(
        [m for m in inactive_blocks if m.dimension == CategoryModule.Dimension.AGE_TIER]
    )
    default_coed_group = next((m for m in group_blocks if not (m.gender or "")), None)
    default_neutral_age = next((m for m in age_blocks if m.is_default_neutral), None)

    tick_alias_map = _build_tick_alias_map(format_blocks)
    format_alias_map = _build_tick_alias_map(format_blocks)
    group_alias_map = _build_group_alias_map(group_blocks)
    age_alias_map = _build_age_alias_map(age_blocks)
    format_by_entry: dict[str, CategoryModule] = {}
    for fm in format_blocks:
        if fm.entry_type:
            format_by_entry.setdefault(fm.entry_type, fm)

    activity_lookup: dict[str, ActivityModule] = {}
    for mod in festival_modules:
        for tok in (mod.name, mod.name_hi, mod.slug, mod.slug.replace("-", " ")):
            key = normalize_text_key(tok)
            if key:
                activity_lookup.setdefault(key, mod)

    if ready is None and len(body) > MAX_ROWS:
        raise RegistrationImportError("too_many_rows", http_status=400, limit=MAX_ROWS)

    col_map: dict[int, str] = dict(enumerate(fields))
    col_labels: dict[int, str] = {}
    tick_cols: dict[int, CategoryModule] = {}
    tick_formats: list[str] = []
    unknown_cols: list[str] = []
    ignored_sensitive: list[str] = []

    for idx, cell in enumerate(header if ready is None else ()):
        if _is_blank(cell):
            continue
        label = _cell_str(cell)[:60]
        if _is_sensitive_header(label):
            ignored_sensitive.append(label)
            continue
        # 1. Exact full-header canonical aliases (excluding bare "team"/"टीम" so active
        #    FORMAT tick columns take precedence while "Partner / Team" & "Team Name" still match).
        exact_alias = _match_header_exact_alias(label)
        if exact_alias is not None:
            if not _assign_bilingual_column(col_map, col_labels, idx, exact_alias, label):
                unknown_cols.append(label)
            continue
        # 2. Dynamic active CategoryModule(dimension="FORMAT") tick-column aliases.
        #    For bare "team"/"टीम" or partner-alias slash compounds (e.g. "Club / Team"),
        #    only treat as a tick column when non-blank values are recognized tick tokens
        #    with at least one truthy tick; otherwise route to partner to keep team names.
        alias_field = _match_header_alias(label)
        matched_tick: CategoryModule | None = None
        for part in (label, *label.split("/")):
            key = normalize_text_key(part).rstrip(".")
            if key in tick_alias_map:
                matched_tick = tick_alias_map[key]
                break
        if matched_tick is not None and (
            alias_field != "partner" or _column_looks_like_ticks(body, idx)
        ):
            tick_cols[idx] = matched_tick
            if matched_tick.slug not in tick_formats:
                tick_formats.append(matched_tick.slug)
            continue
        # 3. Partial / slash-split & bare "team"/"टीम" fallback aliases.
        if alias_field and _assign_bilingual_column(col_map, col_labels, idx, alias_field, label):
            continue
        unknown_cols.append(label)

    if "full_name" not in col_map.values() and "full_name_hi" not in col_map.values():
        raise RegistrationImportError("no_name_column", http_status=400)

    has_id_cols = bool({"registration_id", "member_id"} & set(col_map.values()))
    has_notes_col = "notes" in col_map.values()
    field_to_idx = {fname: idx for idx, fname in col_map.items()}

    def _get(row_cells: list[Any], fname: str) -> Any:
        cidx = field_to_idx.get(fname)
        if cidx is None or cidx >= len(row_cells):
            return None
        return row_cells[cidx]

    # Preload categories and active registrations once (zero N+1).
    festival_cats = list(
        EventCategory.objects.filter(module__festival=festival)
        .select_related("module__festival", "division")
        .prefetch_related("source_modules")
    )
    cats_by_mod: dict[UUID, list[EventCategory]] = {}
    cats_by_mod_sig: dict[tuple[UUID, str], EventCategory] = {}
    cats_by_mod_name: dict[tuple[UUID, str], EventCategory] = {}
    for cat in festival_cats:
        cats_by_mod.setdefault(cat.module_id, []).append(cat)
        if cat.module_signature:
            cats_by_mod_sig[(cat.module_id, cat.module_signature)] = cat
        for name_val in (cat.name, cat.name_hi):
            nk = normalize_text_key(name_val)
            if nk:
                cats_by_mod_name.setdefault((cat.module_id, nk), cat)

    missing_categories: dict[str, dict[str, Any]] = {}
    used_row_keys: set[str] = set()
    title_by_row: dict[int, Any] = {}
    person_no_by_row: dict[int, int] = {}
    drafts: list[_EntryDraft] = []

    for offset, cells in zip(numbers, body, strict=True):
        ready_row = ready.rows[offset - 1] if ready is not None else None
        raw_name_en = _cell_str(_get(cells, "full_name"))
        raw_name_hi = _cell_str(_get(cells, "full_name_hi"))[:150]
        if raw_name_en:
            raw_name = raw_name_en
            if not raw_name_hi and contains_devanagari(raw_name_en):
                raw_name_hi = raw_name_en[:150]
        else:
            raw_name = raw_name_hi
        if EXAMPLE_NAME.fullmatch(raw_name):
            continue  # The template's own example rows are never people.
        if files_words.letters_lost(raw_name):
            # A list in Hindi saved as plain CSV: "??? ??" is nobody's name.
            raw_name = raw_name_hi = ""
        raw_activity = _cell_str(_get(cells, "activity"))
        raw_format = _cell_str(_get(cells, "play_format"))
        raw_group = _cell_str(_get(cells, "group"))
        raw_age_tier = _cell_str(_get(cells, "age_tier"))
        raw_category = _cell_str(_get(cells, "category"))
        raw_partner = _cell_str(_get(cells, "partner"))
        raw_partner_hi = _cell_str(_get(cells, "partner_hi"))[:120]
        raw_village = _cell_str(_get(cells, "village_unit"))[:120]
        raw_village_hi = _cell_str(_get(cells, "village_unit_hi"))[:120]
        if raw_village and not raw_village_hi and contains_devanagari(raw_village):
            raw_village_hi = raw_village
        raw_status = _cell_str(_get(cells, "status"))
        raw_gender = _cell_str(_get(cells, "gender"))
        raw_father = _cell_str(_get(cells, "father_or_spouse_name"))[:150]
        raw_phone = _get(cells, "phone")
        raw_district = _cell_str(_get(cells, "district"))[:120]
        raw_email = _cell_str(_get(cells, "email")).lower()
        raw_notes_full = _cell_str(_get(cells, "notes"))
        title_by_row[offset] = _get(cells, "performance_title")
        raw_person_no = _get(cells, "person_number")
        person_no = read_number(raw_person_no)
        if person_no is not None:
            person_no_by_row[offset] = person_no
        raw_notes = raw_notes_full[:500]

        parsed_age, parsed_dob, age_warnings = _parse_age_and_dob(
            _get(cells, "age"),
            _get(cells, "date_of_birth"),
            _get(cells, "age_dob"),
            eval_day,
        )
        if not _is_blank(raw_person_no) and person_no is None:
            age_warnings.append(_unknown_person_number(_cell_str(raw_person_no)))
        if len(raw_notes_full) > 500:
            age_warnings.append(
                {
                    "code": "notes_truncated",
                    "detail": (
                        f"Notes exceeded 500 characters ({len(raw_notes_full)}) "
                        "and were shortened to fit."
                    ),
                    "meta": {"original_length": len(raw_notes_full), "limit": 500},
                }
            )

        # Normalize personal fields once per source row.
        row_problems: list[dict[str, Any]] = []
        phone = ""
        if not _is_blank(raw_phone):
            phone_val = first_phone(_cell_str(raw_phone))
            if phone_val is None:
                age_warnings.append(
                    {
                        "code": "invalid_phone",
                        "detail": f"Unrecognized phone number ignored: {_cell_str(raw_phone)[:30]}",
                        "meta": {"field": "phone", "value": _cell_str(raw_phone)[:30]},
                    }
                )
            else:
                phone = phone_val

        email = raw_email
        if email:
            try:
                validate_email(email)
            except ValidationError:
                row_problems.append({"code": "invalid_email", "detail": f"Invalid email: {email}"})
                email = ""

        gender = ""
        if raw_gender:
            gender = GENDER_ALIASES.get(normalize_text_key(raw_gender), "")

        status_target = EventRegistration.Status.REGISTERED
        status_explicit = bool(raw_status)
        if raw_status:
            mapped_status = STATUS_ALIASES.get(normalize_text_key(raw_status))
            if mapped_status is None:
                row_problems.append(
                    {"code": "invalid_status", "detail": f"Unknown status: {raw_status}"}
                )
            else:
                status_target = mapped_status

        # Resolve target activity.
        activity_mod: ActivityModule | None = None
        if ready_row is not None:
            activity_mod = ready_row.category.module
        elif raw_activity:
            activity_mod = activity_lookup.get(normalize_text_key(raw_activity))
        elif scoped_module is not None:
            activity_mod = scoped_module
        if activity_mod is None:
            row_problems.append(
                {
                    "code": "unknown_activity",
                    "detail": (
                        f"Activity not found in this festival: {raw_activity}"
                        if raw_activity
                        else "Activity is required."
                    ),
                }
            )

        # Determine ticked formats on this row (deduplicated).
        ticked_mods: list[CategoryModule] = []
        seen_tick_ids: set[UUID] = set()
        for cidx, fmod in tick_cols.items():
            if cidx < len(cells) and _is_truthy_tick(cells[cidx]) and fmod.id not in seen_tick_ids:
                seen_tick_ids.add(fmod.id)
                ticked_mods.append(fmod)

        # Resolve explicit group / age tier blocks and warn on unrecognized/inactive tokens.
        norm_group = normalize_text_key(raw_group) if raw_group else ""
        norm_age_tier = normalize_text_key(raw_age_tier) if raw_age_tier else ""
        explicit_group = group_alias_map.get(norm_group) if raw_group else None
        explicit_age = age_alias_map.get(norm_age_tier) if raw_age_tier else None
        explicit_format_cell = (
            format_alias_map.get(normalize_text_key(raw_format)) if raw_format else None
        )
        token_warnings: list[dict[str, Any]] = []
        if raw_group and explicit_group is None:
            is_deactivated = norm_group in inactive_group_alias_map
            fallback_name = default_coed_group.name if default_coed_group is not None else "Mix"
            token_warnings.append(
                {
                    "code": "unrecognized_category_token",
                    "detail": (
                        f"Group '{raw_group[:60]}' is inactive or unrecognized; "
                        f"defaulted to '{fallback_name}'."
                    ),
                    "meta": {
                        "field": "group",
                        "value": raw_group[:80],
                        "deactivated": is_deactivated,
                        "defaulted_to": fallback_name,
                    },
                }
            )
        if raw_age_tier and explicit_age is None:
            is_deactivated = norm_age_tier in inactive_age_alias_map
            fallback_name = default_neutral_age.name if default_neutral_age is not None else "Open"
            token_warnings.append(
                {
                    "code": "unrecognized_category_token",
                    "detail": (
                        f"Age tier '{raw_age_tier[:60]}' is inactive or unrecognized; "
                        f"defaulted to '{fallback_name}'."
                    ),
                    "meta": {
                        "field": "age_tier",
                        "value": raw_age_tier[:80],
                        "deactivated": is_deactivated,
                        "defaulted_to": fallback_name,
                    },
                }
            )

        # Expand logical targets: one per ticked format, else structured/category cells.
        format_targets: list[tuple[CategoryModule | None, CategoryModule | None]]
        if ticked_mods:
            format_targets = [(fm, fm) for fm in ticked_mods]
        else:
            format_targets = [(explicit_format_cell, explicit_format_cell)]

        for fmt_target, explicit_fmt in format_targets:
            resolved_cat: EventCategory | None = None
            missing_key: str | None = None
            resolved_fmt: CategoryModule | None = fmt_target
            resolved_grp: CategoryModule | None = explicit_group
            resolved_age: CategoryModule | None = explicit_age
            cat_name = raw_category
            entry_warnings = [dict(w) for w in age_warnings] + [dict(w) for w in token_warnings]
            entry_problems = [dict(p) for p in row_problems]
            raw_cat_matched = False

            if not raw_name:
                # Spec 031: a row with only a team name (say a captain's phone) says so plainly.
                named_team = normalize_text_key(raw_partner) not in NEGATIVE_TICK_KEYS and (
                    raw_partner or raw_partner_hi
                )
                entry_problems.append(
                    {"code": "missing_name_team", "detail": "This team row has no player name."}
                    if named_team
                    else {"code": "missing_name", "detail": "Player name is required."}
                )

            if ready_row is not None:
                resolved_cat = ready_row.category
                cat_name = resolved_cat.display_name
                resolved_fmt = format_by_entry.get(resolved_cat.entry_type)
            elif activity_mod is not None:
                mod_cats = cats_by_mod.get(activity_mod.id, [])
                # Prefer explicit Category column match when no tick-column expansion overrides it.
                if raw_category and not ticked_mods:
                    cat_match = cats_by_mod_name.get(
                        (activity_mod.id, normalize_text_key(raw_category))
                    )
                    if cat_match is not None:
                        raw_cat_matched = True
                        resolved_cat = cat_match
                        cat_name = cat_match.display_name
                        for warn in entry_warnings:
                            if warn.get("code") != "unrecognized_category_token":
                                continue
                            meta = dict(warn.get("meta") or {})
                            wfield = meta.get("field")
                            if wfield not in ("group", "age_tier"):
                                continue
                            label_kind = "Group" if wfield == "group" else "Age tier"
                            raw_val = str(meta.get("value") or "")[:60]
                            warn["detail"] = (
                                f"{label_kind} '{raw_val}' is inactive or unrecognized; "
                                f"matched explicit category '{cat_match.display_name}'."
                            )
                            meta["defaulted_to"] = cat_match.display_name
                            meta["matched_category"] = cat_match.display_name
                            warn["meta"] = meta
                        if _has_category_mismatch(
                            cat_match,
                            explicit_format=explicit_fmt,
                            explicit_group=explicit_group,
                            explicit_age=explicit_age,
                        ):
                            entry_warnings.append(
                                {
                                    "code": "category_mismatch",
                                    "detail": (
                                        f"Category '{cat_match.display_name}' disagrees with "
                                        "selected Play Format, Group, or Age Tier."
                                    ),
                                    "meta": {"category": cat_match.display_name},
                                }
                            )
                        # Populate resolved_fmt/group/age for downstream doubles/team logic.
                        for sm in cat_match.source_modules.all():
                            if sm.dimension == CategoryModule.Dimension.FORMAT:
                                resolved_fmt = sm
                            elif sm.dimension == CategoryModule.Dimension.GROUP:
                                resolved_grp = sm
                            elif sm.dimension == CategoryModule.Dimension.AGE_TIER:
                                resolved_age = sm
                        if resolved_fmt is None:
                            resolved_fmt = format_by_entry.get(cat_match.entry_type)

                if resolved_cat is None and not raw_category and not ticked_mods:
                    resolved_cat = _only_group_that_fits(
                        mod_cats,
                        raw_format=raw_format if resolved_fmt is None else "",
                        has_format=resolved_fmt is not None,
                        narrowed=bool(raw_group or raw_age_tier),
                        partner=raw_partner or raw_partner_hi,
                    )
                    if resolved_cat is not None:
                        cat_name = resolved_cat.display_name
                        resolved_fmt = format_by_entry.get(resolved_cat.entry_type)

                if resolved_cat is None:
                    # If no format specified (and not unrecognized text), infer if unambiguous.
                    if resolved_fmt is None and not raw_format:
                        if (
                            len(mod_cats) == 1
                            and not raw_group
                            and not raw_age_tier
                            and not raw_category
                        ):
                            resolved_cat = mod_cats[0]
                            cat_name = resolved_cat.display_name
                            resolved_fmt = format_by_entry.get(resolved_cat.entry_type)
                        else:
                            distinct_types = {c.entry_type for c in mod_cats}
                            if len(distinct_types) == 1:
                                only_type = next(iter(distinct_types))
                                resolved_fmt = format_by_entry.get(only_type)
                    if resolved_cat is None:
                        if resolved_fmt is None:
                            entry_problems.append(
                                {
                                    "code": "missing_format",
                                    "detail": (
                                        f"Unrecognized play format: {raw_format}"
                                        if raw_format
                                        else (
                                            "Play format or category is required for this activity."
                                        )
                                    ),
                                    "meta": {
                                        "choices": ", ".join(
                                            c.display_name for c in mod_cats if c.registration_open
                                        )[:300]
                                    },
                                }
                            )
                        else:
                            eff_grp = resolved_grp or default_coed_group
                            eff_age = resolved_age or default_neutral_age
                            resolved_grp = eff_grp
                            resolved_age = eff_age
                            sig = build_signature(resolved_fmt, eff_grp, eff_age)
                            prop_en, prop_hi = combine_names(resolved_fmt, eff_grp, eff_age)
                            cat_name = prop_en or prop_hi
                            if raw_category and not ticked_mods and not raw_cat_matched:
                                norm_raw_cat = normalize_text_key(raw_category)
                                if norm_raw_cat not in {
                                    normalize_text_key(prop_en),
                                    normalize_text_key(prop_hi),
                                }:
                                    entry_warnings.append(
                                        {
                                            "code": "unrecognized_category_token",
                                            "detail": (
                                                f"Category '{raw_category[:60]}' was not found on "
                                                f"{activity_mod.display_name}; resolved using "
                                                f"'{cat_name}'."
                                            ),
                                            "meta": {
                                                "field": "category",
                                                "value": raw_category[:80],
                                                "deactivated": False,
                                                "defaulted_to": cat_name,
                                            },
                                        }
                                    )
                            existing_match = (
                                cats_by_mod_sig.get((activity_mod.id, sig)) if sig else None
                            )
                            if existing_match is None and prop_en:
                                existing_match = cats_by_mod_name.get(
                                    (activity_mod.id, normalize_text_key(prop_en))
                                )
                            if existing_match is None and prop_hi:
                                existing_match = cats_by_mod_name.get(
                                    (activity_mod.id, normalize_text_key(prop_hi))
                                )
                            if existing_match is None:
                                # Legacy fallback for one unambiguous signatureless category.
                                target_gender = eff_grp.gender if eff_grp is not None else ""
                                target_min = eff_age.age_min if eff_age is not None else None
                                target_max = eff_age.age_max if eff_age is not None else None
                                legacy_cands = [
                                    c
                                    for c in mod_cats
                                    if not c.module_signature
                                    and c.entry_type == resolved_fmt.entry_type
                                    and (
                                        c.gender_filter
                                        or (c.division.gender if c.division_id else "")
                                    )
                                    == (target_gender or "")
                                    and (
                                        c.age_min
                                        if c.age_min is not None
                                        else (c.division.age_min if c.division_id else None)
                                    )
                                    == target_min
                                    and (
                                        c.age_max
                                        if c.age_max is not None
                                        else (c.division.age_max if c.division_id else None)
                                    )
                                    == target_max
                                ]
                                if len(legacy_cands) == 1:
                                    existing_match = legacy_cands[0]
                            if existing_match is None:
                                # Spec 031: a game with one group of this kind (say one team
                                # group named "Team Event") takes the rows, with a warning.
                                # A row that says "Women" never goes into the group for men
                                # (spec 076).
                                same_kind = [
                                    c for c in mod_cats if c.entry_type == resolved_fmt.entry_type
                                ]
                                if len(same_kind) == 1 and not _speaks_against(
                                    same_kind[0], explicit_group, explicit_age
                                ):
                                    existing_match = same_kind[0]
                                    entry_warnings.append(
                                        {
                                            "code": "matched_only_group",
                                            "detail": (
                                                f"No group '{cat_name}' on "
                                                f"{activity_mod.display_name}; using its only "
                                                f"group of this kind, "
                                                f"'{existing_match.display_name}'."
                                            ),
                                            "meta": {
                                                "proposed_name": prop_en,
                                                "matched_category": existing_match.display_name,
                                            },
                                        }
                                    )
                            if existing_match is not None:
                                resolved_cat = existing_match
                                cat_name = existing_match.display_name
                            else:
                                missing_key = f"{activity_mod.id}|{sig}"
                                if missing_key not in missing_categories:
                                    missing_categories[missing_key] = {
                                        "key": missing_key,
                                        "module_id": str(activity_mod.id),
                                        "module_name": activity_mod.display_name,
                                        "format_id": str(resolved_fmt.id),
                                        "group_id": str(eff_grp.id)
                                        if eff_grp is not None
                                        else None,
                                        "age_tier_id": (
                                            str(eff_age.id) if eff_age is not None else None
                                        ),
                                        "proposed_name": prop_en,
                                        "proposed_name_hi": prop_hi,
                                        "row_count": 0,
                                    }
                                entry_warnings.append(
                                    {
                                        "code": "missing_category",
                                        "detail": (
                                            f"Category '{cat_name}' does not exist yet on "
                                            f"{activity_mod.display_name}."
                                        ),
                                        "meta": {
                                            "missing_category_key": missing_key,
                                            "proposed_name": prop_en,
                                        },
                                    }
                                )

            eff_entry_type = (
                resolved_cat.entry_type
                if resolved_cat is not None
                else (resolved_fmt.entry_type if resolved_fmt is not None else "")
            )
            fmt_slug = (
                resolved_fmt.slug
                if resolved_fmt is not None
                else (eff_entry_type.lower() if eff_entry_type else "row")
            )
            base_key = f"{offset}:{fmt_slug}"
            is_team_entry = eff_entry_type in (
                EventCategory.EntryType.TEAM,
                EventCategory.EntryType.GROUP,
            )
            is_doubles = eff_entry_type == EventCategory.EntryType.DOUBLES

            # Combined A + B split on DOUBLES.
            combined_split = (
                _split_combined_doubles_name(raw_name) if is_doubles and ready_row is None else None
            )
            if combined_split is not None:
                name_a, name_b = combined_split
                hi_split = (
                    _split_combined_doubles_name(raw_name_hi)
                    if raw_name_hi and "+" in raw_name_hi
                    else None
                )
                hi_a, hi_b = hi_split if hi_split is not None else ("", "")
                pair_id = f"split:{offset}:{fmt_slug}"
                for _side_idx, (this_name, other_name, this_hi, suffix) in enumerate(
                    ((name_a, name_b, hi_a, "a"), (name_b, name_a, hi_b, "b"))
                ):
                    rk = _unique_row_key(f"{base_key}:{suffix}", used_row_keys)
                    # Do not copy individual fields (gender/age/dob/email) onto split partners.
                    drafts.append(
                        _EntryDraft(
                            row_key=rk,
                            source_row=offset,
                            player_name=this_name,
                            player_name_hi=this_hi,
                            partner_raw=other_name,
                            split_from=raw_name[:150],
                            activity=activity_mod,
                            activity_name=(
                                activity_mod.display_name
                                if activity_mod is not None
                                else raw_activity
                            ),
                            category=resolved_cat,
                            missing_category_key=missing_key,
                            format_mod=resolved_fmt,
                            group_mod=resolved_grp,
                            age_mod=resolved_age,
                            category_name=cat_name,
                            status_target=status_target,
                            status_explicit=status_explicit,
                            needs_partner=False,
                            requested_partner_name="",
                            team_name="",
                            notes=raw_notes,
                            village_unit=raw_village,
                            village_unit_hi=raw_village_hi,
                            district=raw_district,
                            father_or_spouse_name="",
                            phone=phone,
                            email="",
                            gender="",
                            parsed_age=None,
                            parsed_dob=None,
                            registration_action="pair_linked",
                            pair_group_id=pair_id,
                            partner_name_display=other_name,
                            warnings=[
                                dict(w) for w in entry_warnings if w["code"] != "uncertain_age_dob"
                            ],
                            problems=[dict(p) for p in entry_problems],
                            is_team_entry=False,
                        )
                    )
                continue

            # Standard single-player / trailing-+ / team row.
            cleaned_name = raw_name
            cleaned_name_hi = raw_name_hi
            has_trailing_plus = False
            if (
                is_doubles
                and cleaned_name.endswith("+")
                and len(cleaned_name.rstrip("+ ").strip()) > 0
            ):
                cleaned_name = cleaned_name.rstrip("+ ").strip()
                has_trailing_plus = True
            if (
                is_doubles
                and cleaned_name_hi.endswith("+")
                and len(cleaned_name_hi.rstrip("+ ").strip()) > 0
            ):
                cleaned_name_hi = cleaned_name_hi.rstrip("+ ").strip()

            needs_partner = False
            requested_partner = ""
            partner_display = raw_partner or raw_partner_hi
            team_name = ""
            team_name_hi = ""
            if is_team_entry:
                partner_norm = normalize_text_key(raw_partner)
                effective_team = "" if partner_norm in NEGATIVE_TICK_KEYS else raw_partner
                effective_team_hi = (
                    ""
                    if normalize_text_key(raw_partner_hi) in NEGATIVE_TICK_KEYS
                    else raw_partner_hi
                )
                team_name = (effective_team or effective_team_hi or cleaned_name)[:120]
                team_name_hi = (
                    effective_team_hi
                    or (effective_team if contains_devanagari(effective_team) else "")
                )[:120]
                partner_display = team_name
            elif is_doubles:
                partner_norm = normalize_text_key(raw_partner)
                if (
                    has_trailing_plus
                    or partner_norm in LOOKING_PARTNER_TOKENS
                    or partner_norm in NEGATIVE_TICK_KEYS
                ):
                    needs_partner = True
                    requested_partner = ""
                    partner_display = "Looking for a partner"
                else:
                    needs_partner = True
                    requested_partner = raw_partner[:150]
                    partner_display = raw_partner

            rk = _unique_row_key(base_key, used_row_keys)
            drafts.append(
                _EntryDraft(
                    row_key=rk,
                    source_row=offset,
                    player_name=cleaned_name[:150],
                    player_name_hi=cleaned_name_hi[:150],
                    partner_raw=raw_partner,
                    split_from=None,
                    activity=activity_mod,
                    activity_name=(
                        activity_mod.display_name if activity_mod is not None else raw_activity
                    ),
                    category=resolved_cat,
                    missing_category_key=missing_key,
                    format_mod=resolved_fmt,
                    group_mod=resolved_grp,
                    age_mod=resolved_age,
                    category_name=cat_name,
                    status_target=status_target,
                    status_explicit=status_explicit,
                    needs_partner=needs_partner,
                    requested_partner_name=requested_partner,
                    team_name=team_name,
                    team_name_hi=team_name_hi,
                    notes=raw_notes,
                    village_unit=raw_village,
                    village_unit_hi=raw_village_hi,
                    district=raw_district,
                    father_or_spouse_name=raw_father,
                    phone=phone,
                    email=email,
                    gender=gender,
                    parsed_age=parsed_age,
                    parsed_dob=parsed_dob,
                    registration_action=(
                        "looking_for_partner" if (is_doubles and needs_partner) else "new"
                    ),
                    partner_name_display=partner_display,
                    warnings=entry_warnings,
                    problems=entry_problems,
                    is_team_entry=is_team_entry,
                )
            )

    if ready is None:
        drafts = _with_named_partners(festival, drafts, used_row_keys, skip_set)
    else:
        _take_decisions(ready, drafts)
    for draft in drafts:
        title = _cell_str(title_by_row.get(draft.source_row, ""))
        if title and draft.split_from is None:
            draft.performance_title = title[:200]
    _warn_team_sheet_shape(drafts)

    # Family-safe batched MemberProfile loading & matching (zero N+1).
    existing_members = list(MemberProfile.objects.filter(deleted_at__isnull=True).order_by("pk"))
    by_phone_name: dict[tuple[str, str], MemberProfile] = {}
    by_email: dict[str, list[MemberProfile]] = {}
    by_name: dict[str, list[MemberProfile]] = {}
    for m in existing_members:
        nk_db = normalize_text_key(m.full_name)
        nk_hi_db = normalize_text_key(m.full_name_hi)
        if m.phone and nk_db:
            by_phone_name.setdefault((m.phone, nk_db), m)
        if m.phone and nk_hi_db:
            by_phone_name.setdefault((m.phone, nk_hi_db), m)
        if m.email:
            by_email.setdefault(m.email.lower(), []).append(m)
        if nk_db:
            by_name.setdefault(nk_db, []).append(m)
        if nk_hi_db and nk_hi_db != nk_db:
            by_name.setdefault(nk_hi_db, []).append(m)

    members_by_id = {m.id: m for m in existing_members}
    by_person_no = {
        no: members_by_id[member_id]
        for no, member_id in holders(set(person_no_by_row.values())).items()
        if member_id in members_by_id
    }
    by_born: dict[date, list[MemberProfile]] = {}
    for m in existing_members:
        if m.date_of_birth is not None:
            by_born.setdefault(m.date_of_birth, []).append(m)

    # Preload existing festival registrations & teams once (zero N+1).
    existing_regs = list(
        EventRegistration.objects.filter(category__module__festival=festival)
        .select_related("category__module", "member", "team")
        .prefetch_related("team__members")
        .order_by("-updated_at")
    )
    # Lines of `events/services/files` say themselves whom they mean in their group (`chosen`).
    people_here = {} if ready is not None else _people_here(existing_regs, members_by_id)
    # Track distinct identities in this sheet so repeat rows share one person_key.
    lookalikes = Lookalikes(card_of(m) for m in existing_members)
    sheet_identities: list[dict[str, Any]] = []
    sheet_seen_names: dict[str, list[str]] = {}
    person_counter = 0

    for draft in drafts:
        if draft.problems:
            draft.member_action = "problem"
            draft.registration_action = "problem"
            continue

        nk = normalize_text_key(draft.player_name)
        nk_hi = normalize_text_key(draft.player_name_hi)
        name_keys = [k for k in dict.fromkeys((nk, nk_hi)) if k]
        fk = normalize_text_key(draft.father_or_spouse_name)
        vk = normalize_text_key(draft.village_unit)

        matched: MemberProfile | None = None
        matched_via = ""
        # 0. The person number, as long as it can be the same person: a number copied down by
        #    mistake must not rename somebody else.
        person_no = person_no_by_row.get(draft.source_row) if draft.split_from is None else None
        numbered = by_person_no.get(person_no) if person_no is not None else None
        if numbered is not None and _can_be(draft, numbered):
            matched = numbered
            matched_via = "number"
        if person_no is not None and (
            person_no not in by_person_no or not _can_be(draft, by_person_no[person_no])
        ):
            draft.warnings.append(_unknown_person_number(show_number(person_no)))
        # 1. Exact (phone, norm_name) across EN & HI names
        if matched is None and draft.phone and name_keys:
            for cand_nk in name_keys:
                matched = by_phone_name.get((draft.phone, cand_nk))
                if matched is not None:
                    matched_via = "phone_name"
                    break
        # 2. Exact email (same name, or unique email with corroborating match and no conflict)
        if matched is None and draft.email:
            cands = by_email.get(draft.email, [])
            same_name_cands = [
                c
                for c in cands
                if normalize_text_key(c.full_name) in name_keys
                or (c.full_name_hi and normalize_text_key(c.full_name_hi) in name_keys)
            ]
            if len(same_name_cands) == 1:
                matched = same_name_cands[0]
                matched_via = "email"
            elif len(cands) == 1:
                cand = cands[0]
                if not nk:
                    matched = cand
                    matched_via = "email"
                else:
                    dob_conflict = bool(
                        draft.parsed_dob
                        and cand.date_of_birth
                        and draft.parsed_dob != cand.date_of_birth
                    )
                    gender_conflict = bool(
                        draft.gender and cand.gender and draft.gender != cand.gender
                    )
                    phone_match = bool(draft.phone and cand.phone and draft.phone == cand.phone)
                    dob_match = bool(
                        draft.parsed_dob
                        and cand.date_of_birth
                        and draft.parsed_dob == cand.date_of_birth
                    )
                    father_match = bool(fk and normalize_text_key(cand.father_or_spouse_name) == fk)
                    cand_tokens = normalize_text_key(cand.full_name).split()
                    new_tokens = nk.split()
                    same_first = bool(
                        cand_tokens and new_tokens and cand_tokens[0] == new_tokens[0]
                    )
                    if (
                        not dob_conflict
                        and not gender_conflict
                        and (phone_match or dob_match or father_match)
                        and (same_first or dob_match)
                    ):
                        matched = cand
                        matched_via = "email"
        # 3. Exact (norm_name, norm_father, norm_village) when father or village is non-empty
        if matched is None and name_keys and (fk or vk):
            cands_by_id: dict[UUID, MemberProfile] = {}
            for cand_nk in name_keys:
                for cand in by_name.get(cand_nk, []):
                    cands_by_id[cand.id] = cand
            cands = list(cands_by_id.values())
            strong: list[MemberProfile] = []
            for cand in cands:
                cf = normalize_text_key(cand.father_or_spouse_name)
                cv = normalize_text_key(cand.village_unit)
                if fk and vk:
                    if cf == fk and cv == vk:
                        strong.append(cand)
                elif fk and cf == fk and (not vk or not cv or cv == vk):
                    strong.append(cand)
                elif vk and cv == vk and (not fk or not cf or cf == fk):
                    strong.append(cand)
            if len(strong) == 1:
                matched = strong[0]
                matched_via = "identity"
        # 4. Birth date, name and enough other details (ADR 0008), also when spelled differently.
        card = _card_of_draft(draft)
        if matched is None and draft.parsed_dob is not None:
            same = [
                m
                for m in by_born.get(draft.parsed_dob, [])
                if surely_same(card, replace(card_of(m), phone=normalize_phone(m.phone) or ""))
            ]
            if len(same) == 1:
                matched = same[0]
                matched_via = "birth_date"
                if nk not in (
                    normalize_text_key(matched.full_name),
                    normalize_text_key(matched.full_name_hi),
                ):
                    # The spelling that is here stays: a different one is no correction.
                    draft.warnings.append(
                        {
                            "code": "same_person",
                            "detail": f"Goes to '{matched.full_name}', who has this birth date.",
                            "meta": {
                                "existing_name": matched.full_name,
                                "person_number": show_number(matched.person_no),
                            },
                        }
                    )
        # 5. The same name in the same group, or whom staff chose (spec 076).
        if matched is None and draft.chosen is not None:
            matched = draft.chosen
            matched_via = "chosen"
        if matched is None and draft.category is not None and not draft.apart:
            written = {files_words.name_key(n) for n in (draft.player_name, draft.player_name_hi)}
            same = [
                m
                for m in {
                    m.id: m for k in written for m in people_here.get((draft.category.id, k), [])
                }.values()
                if not _disagrees(draft, m)
            ]
            if len(same) == 1:
                matched = same[0]
                matched_via = "same_group"

        if matched is not None:
            draft.matched_member = matched
            draft.matched_via = matched_via
            draft.person_key = f"db:{matched.id}"
            values = _merge_member_values(draft)
            if matched_via == "birth_date":
                draft.keep_spelling = True
                values = _without_respelling(matched, values)
            if on_match == "fill":
                values = _only_filling(matched, values)
            draft.member_changes = _member_changes(matched, values)
            if (
                matched_via in ("email", "identity", "chosen")
                and draft.phone
                and matched.phone
                and draft.phone != matched.phone
            ):
                draft.preserve_existing_phone = True
                draft.member_changes = [c for c in draft.member_changes if c != "phone"]
                draft.warnings.append(
                    {
                        "code": "phone_conflict",
                        "detail": (
                            f"Incoming phone ({draft.phone}) differs from saved phone on "
                            f"'{matched.full_name}'; saved phone preserved."
                        ),
                        "meta": {
                            "existing_name": matched.full_name,
                            "existing_village": matched.village_unit,
                            "existing_father": matched.father_or_spouse_name,
                        },
                    }
                )
            if on_match == "skip":
                draft.member_action = "skip"
            else:
                draft.member_action = "update" if draft.member_changes else "same"
            continue

        # No DB match: match earlier distinct in-sheet identities (avoid self-dup warnings).
        reused_ident: dict[str, Any] | None = None
        for ident in sheet_identities:
            if surely_same(card, ident["card"]):
                reused_ident = ident
                break
            if draft.same_as and ident["same_as"] == draft.same_as:
                reused_ident = ident
                break
            if ident["nk"] != nk:
                continue
            if draft.phone and ident["phone"] and draft.phone == ident["phone"]:
                reused_ident = ident
                break
            if draft.email and ident["email"] and draft.email == ident["email"]:
                reused_ident = ident
                break
            if fk and ident["fk"] == fk and vk and ident["vk"] == vk:
                reused_ident = ident
                break
            if (fk and ident["fk"] == fk and not (vk and ident["vk"])) or (
                vk and ident["vk"] == vk and not (fk and ident["fk"])
            ):
                reused_ident = ident
                break
            if ident["source_row"] == draft.source_row:
                reused_ident = ident
                break

        if reused_ident is not None:
            draft.person_key = reused_ident["person_key"]
            if not reused_ident["phone"] and draft.phone:
                reused_ident["phone"] = draft.phone
            if not reused_ident["fk"] and fk:
                reused_ident["fk"] = fk
            if not reused_ident["vk"] and vk:
                reused_ident["vk"] = vk
            if not reused_ident["email"] and draft.email:
                reused_ident["email"] = draft.email
            draft.member_action = "same"
            continue

        # Distinct new person; check namesake warnings without merging.
        db_namesakes = [] if draft.apart else by_name.get(nk, [])
        if db_namesakes:
            sample = db_namesakes[0]
            draft.warnings.append(
                {
                    "code": "possible_duplicate",
                    "detail": (
                        f"Another member named '{sample.full_name}' already exists; "
                        "kept separate — skip if this is the same person."
                    ),
                    "meta": {
                        "existing_name": sample.full_name,
                        "existing_village": sample.village_unit,
                        "existing_father": sample.father_or_spouse_name,
                    },
                }
            )
        elif sheet_seen_names.get(nk) and not draft.apart:
            prev_row = sheet_seen_names[nk][0]
            draft.warnings.append(
                {
                    "code": "possible_duplicate",
                    "detail": (
                        f"Same player name appears earlier in row {prev_row}; "
                        "kept separate — skip if duplicate."
                    ),
                    "meta": {"earlier_row": int(prev_row)},
                }
            )

        person_counter += 1
        pk = f"new:{person_counter}"
        card = replace(card, ref=pk)
        # A similar name says more than a possible twin.
        alike = min(lookalikes.find(card), key=lambda found: found[1] == "twins", default=None)
        if alike is not None:
            other, why = alike
            draft.warnings.append(
                {
                    "code": "maybe_same_person",
                    "detail": f"May be the same person as '{other.name}'.",
                    "meta": {
                        "existing_name": other.name,
                        "existing_village": other.village,
                        "existing_father": other.father,
                        "why": why,
                    },
                }
            )
        lookalikes.add(card)
        draft.person_key = pk
        draft.member_action = "new"
        sheet_identities.append(
            {
                "person_key": pk,
                "source_row": draft.source_row,
                "nk": nk,
                "fk": fk,
                "vk": vk,
                "phone": draft.phone,
                "email": draft.email,
                "card": card,
                "same_as": draft.same_as,
            }
        )
        sheet_seen_names.setdefault(nk, []).append(str(draft.source_row))

    # T071: merge demographics across same-person rows in this sheet for eligibility/mixed checks.
    sheet_demographics: dict[str, dict[str, Any]] = {}
    for d in drafts:
        if d.row_key in skip_set or d.problems or not d.person_key:
            continue
        info = sheet_demographics.setdefault(d.person_key, {})
        if d.gender and not info.get("gender"):
            info["gender"] = d.gender
        if d.parsed_dob and not info.get("parsed_dob"):
            info["parsed_dob"] = d.parsed_dob
        if d.parsed_age is not None and info.get("parsed_age") is None:
            info["parsed_age"] = d.parsed_age

    # T045: reconcile incomplete split A + B pairs (skipped/blocked half) and self-pairs
    # BEFORE mutual auto-pairing, existing-reg matching, and summary counts.
    initial_pair_groups: dict[str, list[_EntryDraft]] = {}
    for d in drafts:
        if d.pair_group_id:
            initial_pair_groups.setdefault(d.pair_group_id, []).append(d)

    for _pid, members in initial_pair_groups.items():
        active_members = [m for m in members if m.row_key not in skip_set and not m.problems]
        if len(active_members) == 1:
            survivor = active_members[0]
            survivor.pair_group_id = None
            survivor.needs_partner = True
            survivor.requested_partner_name = ""
            survivor.partner_name_display = "Looking for a partner"
            survivor.registration_action = "looking_for_partner"
            survivor.warnings.append(
                {
                    "code": "incomplete_pair",
                    "detail": (
                        "The other half of this split doubles entry was skipped or had a problem; "
                        "kept as looking for a partner."
                    ),
                    "meta": {"reason": "partner_skipped"},
                }
            )
        elif len(active_members) == 2:
            m_a, m_b = active_members
            same_person = bool(m_a.person_key and m_a.person_key == m_b.person_key) or (
                m_a.matched_member is not None
                and m_b.matched_member is not None
                and m_a.matched_member.id == m_b.matched_member.id
            )
            if same_person:
                m_a.pair_group_id = None
                m_a.needs_partner = True
                m_a.requested_partner_name = ""
                m_a.partner_name_display = "Looking for a partner"
                m_a.registration_action = "looking_for_partner"
                m_a.warnings.append(
                    {
                        "code": "incomplete_pair",
                        "detail": (
                            "Cannot pair a player with themselves; kept as looking for a partner."
                        ),
                        "meta": {"reason": "self_pair"},
                    }
                )
                m_b.pair_group_id = None
                m_b.needs_partner = True
                m_b.requested_partner_name = ""
                m_b.partner_name_display = "Looking for a partner"
                m_b.is_duplicate_in_sheet = True
                m_b.registration_action = "same"
                m_b.warnings.append(
                    {
                        "code": "incomplete_pair",
                        "detail": (
                            "Duplicate self-pair half ignored; player kept as "
                            "looking for a partner."
                        ),
                        "meta": {"reason": "self_pair"},
                    }
                )
        elif len(active_members) > 2:
            for extra in active_members:
                extra.pair_group_id = None
                extra.needs_partner = True
                extra.requested_partner_name = ""
                extra.partner_name_display = "Looking for a partner"
                extra.registration_action = "looking_for_partner"
                extra.warnings.append(
                    {
                        "code": "incomplete_pair",
                        "detail": "Pair entry was incomplete; kept as looking for a partner.",
                        "meta": {"reason": "incomplete_group"},
                    }
                )

    # Mutual / shared-label Doubles auto-pairing across unskipped rows in the same category.
    unpaired_doubles = [
        d
        for d in drafts
        if d.row_key not in skip_set
        and not d.pair_group_id
        and not d.is_team_entry
        and not d.is_duplicate_in_sheet
        and not d.problems
        and _entry_type_of(d) == EventCategory.EntryType.DOUBLES
        and d.requested_partner_name
        and normalize_text_key(d.requested_partner_name) not in LOOKING_PARTNER_TOKENS
    ]

    by_cat_bucket: dict[str, list[_EntryDraft]] = {}
    for d in unpaired_doubles:
        ckey = _pair_category_key(d)
        if ckey:
            by_cat_bucket.setdefault(ckey, []).append(d)

    pair_seq = 0
    for _ckey, bucket in by_cat_bucket.items():
        paired_keys: set[str] = set()
        # Pass 1: mutual partner references (A names B and B names A).
        for i, d_a in enumerate(bucket):
            if d_a.row_key in paired_keys:
                continue
            name_a = normalize_text_key(d_a.player_name)
            partner_a = normalize_text_key(d_a.requested_partner_name)
            for d_b in bucket[i + 1 :]:
                if d_b.row_key in paired_keys or d_b.person_key == d_a.person_key:
                    continue
                name_b = normalize_text_key(d_b.player_name)
                partner_b = normalize_text_key(d_b.requested_partner_name)
                if partner_a == name_b and partner_b == name_a:
                    pair_seq += 1
                    pid = f"pair:{pair_seq}"
                    for this_d, other_d in ((d_a, d_b), (d_b, d_a)):
                        this_d.pair_group_id = pid
                        this_d.needs_partner = False
                        this_d.requested_partner_name = ""
                        this_d.partner_name_display = other_d.player_name
                        this_d.registration_action = "pair_linked"
                        paired_keys.add(this_d.row_key)
                    break

        # Pass 2: shared pair label (2 remaining entries share one non-empty partner label).
        label_buckets: dict[str, list[_EntryDraft]] = {}
        for d in bucket:
            if d.row_key in paired_keys:
                continue
            lbl = normalize_text_key(d.requested_partner_name)
            if (
                lbl
                and lbl != normalize_text_key(d.player_name)
                and lbl not in LOOKING_PARTNER_TOKENS
                and lbl not in NEGATIVE_TICK_KEYS
            ):
                label_buckets.setdefault(lbl, []).append(d)
        for _lbl, group in label_buckets.items():
            if len(group) == 2 and group[0].person_key != group[1].person_key:
                pair_seq += 1
                pid = f"pair:{pair_seq}"
                d_a, d_b = group
                for this_d, other_d in ((d_a, d_b), (d_b, d_a)):
                    this_d.pair_group_id = pid
                    this_d.needs_partner = False
                    this_d.requested_partner_name = ""
                    this_d.partner_name_display = other_d.player_name
                    this_d.registration_action = "pair_linked"
                    paired_keys.add(this_d.row_key)

    if ready is not None:
        for d in drafts:
            if d.needs_partner and not d.requested_partner_name:
                # Written down as it is said. It pairs nobody, so it comes after the pairs.
                d.requested_partner_name = ready.rows[d.source_row - 1].wish[:150]

    active_reg_by_member_cat: dict[tuple[UUID, UUID], EventRegistration] = {}
    active_solo_reg_by_member_cat: dict[tuple[UUID, UUID], EventRegistration] = {}
    active_team_reg_by_member_cat: dict[tuple[UUID, UUID], EventRegistration] = {}
    any_reg_by_member_cat: dict[tuple[UUID, UUID], EventRegistration] = {}
    any_team_reg_by_member_cat: dict[tuple[UUID, UUID], EventRegistration] = {}
    team_reg_by_cat_members: dict[tuple[UUID, frozenset[UUID]], EventRegistration] = {}
    team_reg_by_cat_name: dict[tuple[UUID, str], EventRegistration] = {}
    team_member_ids_by_reg: dict[UUID, set[UUID]] = {}
    existing_mods_by_member: dict[UUID, set[UUID]] = {}

    for reg in existing_regs:
        is_active = reg.status in ACTIVE_STATUSES
        if reg.member_id is not None:
            any_reg_by_member_cat.setdefault((reg.member_id, reg.category_id), reg)
            if is_active:
                active_reg_by_member_cat.setdefault((reg.member_id, reg.category_id), reg)
                active_solo_reg_by_member_cat.setdefault((reg.member_id, reg.category_id), reg)
                existing_mods_by_member.setdefault(reg.member_id, set()).add(reg.category.module_id)
        elif reg.team is not None:
            m_ids = frozenset(
                tm.member_id for tm in reg.team.members.all() if tm.member_id is not None
            )
            team_member_ids_by_reg[reg.id] = set(m_ids)
            if m_ids:
                existing_tm = team_reg_by_cat_members.get((reg.category_id, m_ids))
                if existing_tm is None or (is_active and existing_tm.status not in ACTIVE_STATUSES):
                    team_reg_by_cat_members[(reg.category_id, m_ids)] = reg
            tname_key = normalize_text_key(reg.team.name)
            if tname_key:
                existing_tn = team_reg_by_cat_name.get((reg.category_id, tname_key))
                if existing_tn is None or (is_active and existing_tn.status not in ACTIVE_STATUSES):
                    team_reg_by_cat_name[(reg.category_id, tname_key)] = reg
            for mid in m_ids:
                any_team_reg_by_member_cat.setdefault((mid, reg.category_id), reg)
                if is_active:
                    active_reg_by_member_cat.setdefault((mid, reg.category_id), reg)
                    active_team_reg_by_member_cat.setdefault((mid, reg.category_id), reg)
                    existing_mods_by_member.setdefault(mid, set()).add(reg.category.module_id)

    if ready is not None:
        _listed_again(
            drafts,
            active_reg_by_member_cat,
            {**any_team_reg_by_member_cat, **any_reg_by_member_cat},
        )

    # T053: preload pending WAITING RegistrationRequest activity modules (zero N+1).
    waiting_mods_by_member: dict[UUID, set[UUID]] = {}
    unmatched_waiting_by_name: dict[str, list[tuple[str, str, str, str, set[UUID]]]] = {}
    if not festival.is_casual_bucket:
        cat_mod_by_id = {str(c.id): c.module_id for c in festival_cats}
        waiting_qs = RegistrationRequest.objects.filter(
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
        for req in waiting_qs:
            req_mods: set[UUID] = set()
            for item in req.items or []:
                cid = item.get("category_id") if isinstance(item, dict) else None
                mid = cat_mod_by_id.get(str(cid)) if cid else None
                if mid is not None:
                    req_mods.add(mid)
            if not req_mods:
                continue
            if req.matched_member_id is not None:
                waiting_mods_by_member.setdefault(req.matched_member_id, set()).update(req_mods)
            else:
                r_name = normalize_text_key(req.full_name)
                if r_name:
                    r_phone = (normalize_phone(req.phone) or req.phone or "") if req.phone else ""
                    unmatched_waiting_by_name.setdefault(r_name, []).append(
                        (
                            r_name,
                            normalize_text_key(req.father_or_spouse_name),
                            normalize_text_key(req.village_unit),
                            r_phone,
                            req_mods,
                        )
                    )

    # Resolve existing registrations, in-sheet duplicates, live-lock checks, and eligibility.
    pair_members: dict[str, list[_EntryDraft]] = {}
    for d in drafts:
        if d.pair_group_id and d.row_key not in skip_set and not d.problems:
            pair_members.setdefault(d.pair_group_id, []).append(d)

    # Pre-index team drafts by (cat_key, norm(team_name)) for diffing & deduplication (T055).
    team_draft_groups: dict[tuple[str, str], list[_EntryDraft]] = {}
    for d in drafts:
        if d.is_team_entry and d.row_key not in skip_set and not d.problems:
            ckey = _pair_category_key(d)
            tkey = normalize_text_key(d.team_name or d.player_name)
            if ckey and tkey:
                team_draft_groups.setdefault((ckey, tkey), []).append(d)

    # Evaluate pair-level DB conflicts and in-sheet pair duplicates once per pair (T046, T056).
    seen_pair_cat: set[tuple[str, frozenset[str]]] = set()
    seen_pair_person_cat: set[tuple[str, str]] = set()
    pair_handled_ids: set[str] = set()
    inactive_existing_row_keys: set[str] = set()
    for pid, members in pair_members.items():
        if len(members) != 2:
            continue
        d_a, d_b = members
        pair_handled_ids.add(pid)
        ckey = _pair_category_key(d_a)
        exact_pair_reg: EventRegistration | None = None
        if (
            d_a.category is not None
            and d_a.matched_member is not None
            and d_b.matched_member is not None
        ):
            exact_pair_reg = team_reg_by_cat_members.get(
                (
                    d_a.category.id,
                    frozenset((d_a.matched_member.id, d_b.matched_member.id)),
                )
            )
        if exact_pair_reg is not None:
            combined_notes, combined_notes_len = _join_distinct_notes_checked(
                [d_a.notes, d_b.notes]
            )
            status_target, status_explicit = _resolve_pair_status_target(
                d_a, d_b, existing_status=exact_pair_reg.status
            )
            is_reactivating = (
                status_explicit
                and exact_pair_reg.status not in ACTIVE_STATUSES
                and status_target in ACTIVE_STATUSES
            )
            if is_reactivating:
                sheet_conflict_name = ""
                if ckey:
                    for md in (d_a, d_b):
                        if (md.person_key, ckey) in seen_pair_person_cat:
                            sheet_conflict_name = md.player_name
                            break
                if sheet_conflict_name:
                    for md in (d_a, d_b):
                        md.pair_conflict = True
                        md.member_action = "skip"
                        md.registration_action = "skip"
                        md.warnings.append(
                            {
                                "code": "possible_duplicate",
                                "detail": (
                                    f"{sheet_conflict_name} is already paired on another row in "
                                    f"'{d_a.category_name}'; this pair was skipped to avoid "
                                    "duplicate active pairs."
                                ),
                                "meta": {
                                    "reason": "already_paired_in_sheet",
                                    "member_name": sheet_conflict_name,
                                },
                            }
                        )
                    continue
                if d_a.category is not None:
                    reactivate_conflict: tuple[str, EventRegistration] | None = None
                    for md in (d_a, d_b):
                        if md.matched_member is None:
                            continue
                        treg = active_team_reg_by_member_cat.get(
                            (md.matched_member.id, d_a.category.id)
                        )
                        if treg is not None and treg.id != exact_pair_reg.id:
                            reactivate_conflict = (md.player_name, treg)
                            break
                    if reactivate_conflict is not None:
                        cname, creg = reactivate_conflict
                        for md in (d_a, d_b):
                            md.pair_conflict = True
                            md.member_action = "skip"
                            md.registration_action = "skip"
                            md.warnings.append(
                                {
                                    "code": "possible_duplicate",
                                    "detail": (
                                        f"{cname} is already paired in '{d_a.category_name}' with "
                                        "another partner; this pair was skipped to avoid duplicate "
                                        "active pairs."
                                    ),
                                    "meta": {
                                        "reason": "already_paired_in_category",
                                        "member_name": cname,
                                        "existing_team": creg.team.name if creg.team else "",
                                    },
                                }
                            )
                        continue
                    for md in (d_a, d_b):
                        if md.matched_member is None:
                            continue
                        sreg = active_solo_reg_by_member_cat.get(
                            (md.matched_member.id, d_a.category.id)
                        )
                        if sreg is not None:
                            for target_d in (d_a, d_b):
                                target_d.warnings.append(
                                    {
                                        "code": "possible_duplicate",
                                        "detail": (
                                            f"{md.player_name} already has an active solo entry in "
                                            f"'{d_a.category_name}'; it will be linked into this "
                                            "pair."
                                        ),
                                        "meta": {
                                            "reason": "already_registered_solo",
                                            "member_name": md.player_name,
                                        },
                                    }
                                )
            _maybe_add_notes_truncated_warning([d_a, d_b], combined_notes_len)
            has_changes = _registration_has_changes(
                exact_pair_reg,
                status_target=status_target,
                status_explicit=status_explicit,
                notes=combined_notes,
            )
            for md in (d_a, d_b):
                md.existing_registration = exact_pair_reg
                md.registration_action = "update" if has_changes else "same"
            if not is_reactivating and exact_pair_reg.status not in ACTIVE_STATUSES:
                inactive_existing_row_keys.add(d_a.row_key)
                inactive_existing_row_keys.add(d_b.row_key)
            if ckey and (exact_pair_reg.status in ACTIVE_STATUSES or is_reactivating):
                seen_pair_cat.add((ckey, frozenset((d_a.person_key, d_b.person_key))))
                seen_pair_person_cat.add((d_a.person_key, ckey))
                seen_pair_person_cat.add((d_b.person_key, ckey))
            continue

        # In-sheet exact pair duplicate check (e.g., Row 2 A+B and Row 3 B+A).
        pair_key = (ckey, frozenset((d_a.person_key, d_b.person_key)))
        if ckey and pair_key in seen_pair_cat:
            for md in (d_a, d_b):
                md.is_duplicate_in_sheet = True
                md.registration_action = "same"
            continue

        # In-sheet partner already assigned to a different pair in this category (e.g. A+B and A+C).
        sheet_conflict_name = ""
        if ckey:
            for md in (d_a, d_b):
                if (md.person_key, ckey) in seen_pair_person_cat:
                    sheet_conflict_name = md.player_name
                    break
        if sheet_conflict_name:
            for md in (d_a, d_b):
                md.pair_conflict = True
                md.member_action = "skip"
                md.registration_action = "skip"
                md.warnings.append(
                    {
                        "code": "possible_duplicate",
                        "detail": (
                            f"{sheet_conflict_name} is already paired on another row in "
                            f"'{d_a.category_name}'; this pair was skipped to avoid duplicate "
                            "active pairs."
                        ),
                        "meta": {
                            "reason": "already_paired_in_sheet",
                            "member_name": sheet_conflict_name,
                        },
                    }
                )
            continue

        # DB check: either partner already in an active team/pair or solo reg in this category.
        if d_a.category is not None:
            team_conflict: tuple[str, EventRegistration] | None = None
            solo_conflicts: list[str] = []
            for md in (d_a, d_b):
                if md.matched_member is None:
                    continue
                treg = active_team_reg_by_member_cat.get((md.matched_member.id, d_a.category.id))
                if treg is not None and team_conflict is None:
                    team_conflict = (md.player_name, treg)
                    break
                sreg = active_solo_reg_by_member_cat.get((md.matched_member.id, d_a.category.id))
                if sreg is not None:
                    solo_conflicts.append(md.player_name)
            if team_conflict is not None:
                cname, creg = team_conflict
                for md in (d_a, d_b):
                    md.pair_conflict = True
                    md.member_action = "skip"
                    md.registration_action = "skip"
                    md.warnings.append(
                        {
                            "code": "possible_duplicate",
                            "detail": (
                                f"{cname} is already paired in '{d_a.category_name}' with "
                                "another partner; this pair was skipped to avoid duplicate "
                                "active pairs."
                            ),
                            "meta": {
                                "reason": "already_paired_in_category",
                                "member_name": cname,
                                "existing_team": creg.team.name if creg.team else "",
                            },
                        }
                    )
                continue
            for cname in solo_conflicts:
                for md in (d_a, d_b):
                    md.warnings.append(
                        {
                            "code": "possible_duplicate",
                            "detail": (
                                f"{cname} already has an active solo entry in "
                                f"'{d_a.category_name}'; it will be linked into this pair."
                            ),
                            "meta": {
                                "reason": "already_registered_solo",
                                "member_name": cname,
                            },
                        }
                    )

        _, new_pair_notes_len = _join_distinct_notes_checked([d_a.notes, d_b.notes])
        _maybe_add_notes_truncated_warning([d_a, d_b], new_pair_notes_len)
        if ckey:
            seen_pair_cat.add(pair_key)
            seen_pair_person_cat.add((d_a.person_key, ckey))
            seen_pair_person_cat.add((d_b.person_key, ckey))

    seen_person_cat: set[tuple[str, str]] = set()
    seen_new_team_keys: set[tuple[str, str]] = set()
    checked_team_note_groups: set[tuple[str, str]] = set()
    mods_by_id = {m.id: m for m in festival_modules}
    incoming_mods_by_person: dict[str, set[UUID]] = {}

    for draft in drafts:
        if draft.row_key in skip_set:
            draft.member_action = "skip"
            draft.registration_action = "skip"
            continue

        if draft.problems:
            draft.registration_action = "problem"
            continue

        cat_key = _pair_category_key(draft)
        if draft.pair_group_id and draft.pair_group_id in pair_handled_ids:
            # Pair conflicts / duplicates / matches already resolved above; record person+cat.
            if cat_key and draft.person_key and not draft.pair_conflict:
                dedup_pair = (draft.person_key, cat_key)
                if dedup_pair in seen_person_cat and not draft.is_duplicate_in_sheet:
                    draft.warnings.append(
                        {
                            "code": "possible_duplicate",
                            "detail": (
                                f"{draft.player_name} already appears on another row in "
                                f"'{draft.category_name}'; please verify this pair."
                            ),
                            "meta": {"reason": "duplicate_in_sheet"},
                        }
                    )
                else:
                    seen_person_cat.add(dedup_pair)
        elif draft.is_team_entry:
            tkey = normalize_text_key(draft.team_name or draft.player_name)
            team_group_key = (cat_key, tkey)
            if cat_key and tkey and team_group_key not in checked_team_note_groups:
                checked_team_note_groups.add(team_group_key)
                t_drafts_all = team_draft_groups.get(team_group_key, [draft])
                _, team_notes_len = _join_distinct_notes_checked([td.notes for td in t_drafts_all])
                _maybe_add_notes_truncated_warning(t_drafts_all, team_notes_len)
            existing_team_reg = (
                team_reg_by_cat_name.get((draft.category.id, tkey))
                if draft.category is not None and tkey
                else None
            )
            if existing_team_reg is not None:
                draft.existing_registration = existing_team_reg
                t_drafts = team_draft_groups.get(team_group_key, [draft])
                team_notes = _join_distinct_notes([td.notes for td in t_drafts])
                status_draft = next((td for td in t_drafts if td.status_explicit), t_drafts[0])
                existing_tm_ids = team_member_ids_by_reg.get(existing_team_reg.id, set())
                adds_member = any(
                    td.matched_member is None or td.matched_member.id not in existing_tm_ids
                    for td in t_drafts
                )
                has_changes = _registration_has_changes(
                    existing_team_reg,
                    status_target=status_draft.status_target,
                    status_explicit=status_draft.status_explicit,
                    notes=team_notes,
                    added_members=adds_member,
                )
                draft.registration_action = "update" if has_changes else "same"
                is_team_reactivating = (
                    status_draft.status_explicit
                    and existing_team_reg.status not in ACTIVE_STATUSES
                    and status_draft.status_target in ACTIVE_STATUSES
                )
                if not is_team_reactivating and existing_team_reg.status not in ACTIVE_STATUSES:
                    inactive_existing_row_keys.add(draft.row_key)
            elif cat_key and tkey:
                if team_group_key in seen_new_team_keys:
                    draft.registration_action = "same"
                else:
                    seen_new_team_keys.add(team_group_key)
                    draft.registration_action = "new"
            if cat_key and draft.person_key:
                dedup_pair = (draft.person_key, cat_key)
                if dedup_pair in seen_person_cat:
                    draft.is_duplicate_in_sheet = True
                    draft.registration_action = "same"
                else:
                    seen_person_cat.add(dedup_pair)
        else:
            if draft.category is not None and draft.matched_member is not None:
                existing_reg = active_reg_by_member_cat.get(
                    (draft.matched_member.id, draft.category.id)
                ) or any_reg_by_member_cat.get((draft.matched_member.id, draft.category.id))
                if existing_reg is None and draft.status_target not in ACTIVE_STATUSES:
                    existing_reg = any_team_reg_by_member_cat.get(
                        (draft.matched_member.id, draft.category.id)
                    )
                if existing_reg is not None:
                    draft.existing_registration = existing_reg
                    has_changes = _registration_has_changes(
                        existing_reg,
                        status_target=draft.status_target,
                        status_explicit=draft.status_explicit,
                        notes=draft.notes,
                        needs_partner=draft.needs_partner if existing_reg.member_id else None,
                        requested_partner_name=(
                            draft.requested_partner_name if existing_reg.member_id else None
                        ),
                    )
                    draft.registration_action = "update" if has_changes else "same"
                    is_solo_reactivating = (
                        draft.status_explicit
                        and existing_reg.status not in ACTIVE_STATUSES
                        and draft.status_target in ACTIVE_STATUSES
                    )
                    if not is_solo_reactivating and existing_reg.status not in ACTIVE_STATUSES:
                        inactive_existing_row_keys.add(draft.row_key)

            # Duplicate entry in the same upload for the same (person, category).
            if cat_key and draft.person_key:
                dedup_pair = (draft.person_key, cat_key)
                if dedup_pair in seen_person_cat:
                    draft.is_duplicate_in_sheet = True
                    draft.registration_action = "same"
                    draft.warnings.append(
                        {
                            "code": "possible_duplicate",
                            "detail": (
                                f"{draft.player_name} already appears on another row in "
                                f"'{draft.category_name}'; duplicate ignored."
                            ),
                            "meta": {"reason": "duplicate_in_sheet"},
                        }
                    )
                else:
                    seen_person_cat.add(dedup_pair)

        # Live-lock rule (U1): LIVE or COMPLETED activities reject new categories and new entries.
        if (
            draft.activity is not None
            and draft.activity.live_status in LIVE_LOCKED_STATUSES
            and not draft.pair_conflict
        ):
            is_new_entry = draft.existing_registration is None and not draft.is_duplicate_in_sheet
            if draft.missing_category_key or is_new_entry:
                draft.problems.append(
                    {
                        "code": "activity_live_locked",
                        "detail": (
                            f"'{draft.activity.display_name}' is already "
                            f"{draft.activity.get_live_status_display()}; new categories or "
                            "entries cannot be imported."
                        ),
                    }
                )
                draft.registration_action = "problem"
                continue

        # Eligibility warnings (non-blocking!).
        elig_cat = _category_for_eligibility(draft)
        if elig_cat is not None and not draft.pair_conflict:
            synth = _synthetic_member(draft, sheet_demographics)
            fit = fits(synth, elig_cat)
            if "age" in fit.problems:
                draft.warnings.append(
                    {
                        "code": "eligibility_age",
                        "detail": (f"Age does not fit category '{draft.category_name}'."),
                        "meta": {
                            "age": draft.parsed_age
                            if draft.parsed_age is not None
                            else sheet_demographics.get(draft.person_key, {}).get("parsed_age"),
                            "age_min": elig_cat.age_min,
                            "age_max": elig_cat.age_max,
                        },
                    }
                )
            if "gender" in fit.problems:
                draft.warnings.append(
                    {
                        "code": "eligibility_gender",
                        "detail": (
                            f"Gender '{synth.gender}' does not match category "
                            f"'{draft.category_name}'."
                        ),
                        "meta": {
                            "gender": synth.gender,
                            "expected": elig_cat.gender_filter,
                        },
                    }
                )

        # Count missing category row usages (only unskipped, non-problem rows).
        if (
            draft.missing_category_key
            and draft.missing_category_key in missing_categories
            and not draft.pair_conflict
        ):
            missing_categories[draft.missing_category_key]["row_count"] += 1

        # 2 Games + 1 Event cap evaluation (distinct modules, active statuses + WAITING requests).
        if (
            not festival.is_casual_bucket
            and draft.activity is not None
            and draft.status_target in ACTIVE_STATUSES
            and not draft.is_duplicate_in_sheet
            and not draft.pair_conflict
            and draft.row_key not in inactive_existing_row_keys
        ):
            existing_set = set(
                existing_mods_by_member.get(draft.matched_member.id, set())
                if draft.matched_member is not None
                else set()
            )
            if draft.matched_member is not None:
                existing_set.update(waiting_mods_by_member.get(draft.matched_member.id, set()))
            # Include unmatched WAITING RegistrationRequests with namesake isolation (T053).
            m_name = normalize_text_key(
                draft.player_name
                or (draft.matched_member.full_name if draft.matched_member else "")
            )
            if m_name and m_name in unmatched_waiting_by_name:
                m_father = normalize_text_key(
                    draft.father_or_spouse_name
                    or (draft.matched_member.father_or_spouse_name if draft.matched_member else "")
                )
                m_village = normalize_text_key(
                    draft.village_unit
                    or (draft.matched_member.village_unit if draft.matched_member else "")
                )
                m_phone = (
                    draft.phone
                    or (draft.matched_member.phone if draft.matched_member else "")
                    or ""
                )
                for r_name, r_father, r_village, r_phone, r_mods in unmatched_waiting_by_name[
                    m_name
                ]:
                    if _same_identity_with_namesake_isolation(
                        m_name,
                        m_father,
                        m_village,
                        m_phone,
                        r_name,
                        r_father,
                        r_village,
                        r_phone,
                    ):
                        existing_set.update(r_mods)

            in_set = incoming_mods_by_person.setdefault(draft.person_key, set())
            new_mod_id = draft.activity.id
            has_now = [mods_by_id[mid] for mid in existing_set | in_set if mid in mods_by_id]
            for broken in limit_problems(festival, has_now, [draft.activity]):
                draft.warnings.append(
                    {
                        "code": "cap_exceeded",
                        "detail": (
                            f"Exceeds {broken['bucket']} limit "
                            f"({broken['combined']} of {broken['limit']})."
                        ),
                        "meta": {k: broken[k] for k in ("bucket", "combined", "limit")},
                    }
                )
            in_set.add(new_mod_id)

    # Non-blocking mixed doubles same-gender warning for paired co-ed doubles.
    for _pid, members in pair_members.items():
        if len(members) != 2:
            continue
        d_a, d_b = members
        if (
            d_a.row_key in skip_set
            or d_b.row_key in skip_set
            or d_a.pair_conflict
            or d_b.pair_conflict
            or d_a.is_duplicate_in_sheet
            or d_b.is_duplicate_in_sheet
        ):
            continue
        if not _is_coed_doubles_draft(d_a):
            continue
        synth_a = _synthetic_member(d_a, sheet_demographics)
        synth_b = _synthetic_member(d_b, sheet_demographics)
        warn_dict: dict[str, Any] | None = None
        if d_a.category is not None:
            warn_dict = check_mixed_doubles_warning(d_a.category, synth_a, synth_b)
        elif (
            synth_a.gender in (MemberProfile.Gender.MALE, MemberProfile.Gender.FEMALE)
            and synth_a.gender == synth_b.gender
        ):
            warn_dict = {
                "code": "mixed_doubles_same_gender",
                "genders": [synth_a.gender, synth_b.gender],
            }
        if warn_dict is not None:
            for d in (d_a, d_b):
                d.warnings.append(
                    {
                        "code": "mixed_doubles_same_gender",
                        "detail": "Both partners in this mixed doubles pair have the same gender.",
                        "meta": {"genders": warn_dict["genders"]},
                    }
                )

    # T098 / T102: simulate commit's pair-first, team-first, then solo withdrawal ordering
    # so preview emits notes_truncated whenever an unpaired row merges notes > 500 chars
    # into a team/pair registration withdrawn earlier in the same commit.
    withdrawn_team_notes_by_reg: dict[UUID, str] = {}

    # Stage 1: pair withdrawals (commit processes pair_groups first).
    for pid, members in pair_members.items():
        if len(members) != 2 or pid not in pair_handled_ids:
            continue
        d_a, d_b = members
        if (
            d_a.pair_conflict
            or d_b.pair_conflict
            or d_a.is_duplicate_in_sheet
            or d_b.is_duplicate_in_sheet
            or d_a.existing_registration is None
            or d_a.existing_registration.team_id is None
        ):
            continue
        reg = d_a.existing_registration
        if reg.status not in ACTIVE_STATUSES:
            continue
        status_target, status_explicit = _resolve_pair_status_target(
            d_a, d_b, existing_status=reg.status
        )
        if status_explicit and status_target == EventRegistration.Status.WITHDRAWN:
            combined_notes = _join_distinct_notes([d_a.notes, d_b.notes])
            withdrawn_team_notes_by_reg[reg.id] = (combined_notes or reg.notes)[:500]

    # Stage 2: team withdrawals (commit processes team_buckets second).
    for t_drafts in team_draft_groups.values():
        valid_t = [td for td in t_drafts if not td.problems]
        if not valid_t:
            continue
        reg = valid_t[0].existing_registration
        if reg is None or reg.team_id is None or reg.status not in ACTIVE_STATUSES:
            continue
        status_draft = next((td for td in valid_t if td.status_explicit), valid_t[0])
        if (
            status_draft.status_explicit
            and status_draft.status_target == EventRegistration.Status.WITHDRAWN
        ):
            team_notes = _join_distinct_notes([td.notes for td in valid_t])
            withdrawn_team_notes_by_reg[reg.id] = (team_notes or reg.notes)[:500]

    # Stage 3: solo/unpaired drafts in sheet order (commit processes solo loop third).
    active_team_notes_by_reg: dict[UUID, str] = {}
    for draft in drafts:
        if (
            draft.row_key in skip_set
            or draft.problems
            or draft.is_duplicate_in_sheet
            or draft.pair_conflict
            or draft.pair_group_id
            or draft.is_team_entry
            or draft.existing_registration is None
            or draft.existing_registration.team_id is None
        ):
            continue
        if (
            draft.matched_member is not None
            and draft.category is not None
            and (draft.matched_member.id, draft.category.id) in active_solo_reg_by_member_cat
        ):
            continue
        reg = draft.existing_registration
        if reg.id in withdrawn_team_notes_by_reg:
            if draft.notes:
                merged_note, merged_len = _join_distinct_notes_checked(
                    [withdrawn_team_notes_by_reg[reg.id], draft.notes]
                )
                _maybe_add_notes_truncated_warning([draft], merged_len)
                withdrawn_team_notes_by_reg[reg.id] = merged_note
            continue
        if reg.status not in ACTIVE_STATUSES:
            continue
        prior_note = active_team_notes_by_reg.get(reg.id, reg.notes)
        next_note = (draft.notes or prior_note)[:500]
        if draft.status_explicit and draft.status_target == EventRegistration.Status.WITHDRAWN:
            withdrawn_team_notes_by_reg[reg.id] = next_note
        else:
            active_team_notes_by_reg[reg.id] = next_note

    if has_id_cols:
        for d in drafts:
            if d.row_key in skip_set or d.problems:
                continue
            d.warnings.append(
                {
                    "code": "suggest_enrich_mode",
                    "detail": (
                        "ID columns detected — switch to 'Update bilingual translations "
                        "(no new duplicates)' mode to update existing records safely."
                    ),
                }
            )
            break

    # Filter missing categories down to keys referenced by unskipped non-problem rows.
    active_missing = [mc for mc in missing_categories.values() if mc["row_count"] > 0]

    # Compute summary counts.
    members_new = len({d.person_key for d in drafts if d.member_action == "new"})
    members_update = len({d.person_key for d in drafts if d.member_action == "update"})
    registrations_new = sum(
        1
        for d in drafts
        if d.registration_action in ("new", "looking_for_partner", "pair_linked")
        and d.existing_registration is None
    )
    updated_existing_reg_ids = {
        d.existing_registration.id
        for d in drafts
        if d.registration_action == "update" and d.existing_registration is not None
    }
    registrations_update = len(updated_existing_reg_ids) + sum(
        1 for d in drafts if d.registration_action == "update" and d.existing_registration is None
    )
    registrations_same = sum(1 for d in drafts if d.registration_action == "same")
    looking_for_partner = sum(1 for d in drafts if d.registration_action == "looking_for_partner")
    pairs_linked = len(
        {
            pid
            for pid, members in pair_members.items()
            if len(members) == 2
            and all(
                m.row_key not in skip_set
                and not m.problems
                and not m.pair_conflict
                and not m.is_duplicate_in_sheet
                and m.registration_action == "pair_linked"
                for m in members
            )
        }
    )
    warnings_count = sum(len(d.warnings) for d in drafts if d.row_key not in skip_set)
    problems_count = sum(1 for d in drafts if d.problems and d.row_key not in skip_set)

    payload: dict[str, Any] = {
        "columns": {
            "matched": sorted(set(col_map.values()), key=COLUMN_ORDER.index),
            "tick_formats": tick_formats,
            "unknown": unknown_cols,
            "ignored_sensitive": ignored_sensitive,
        },
        "counts": {
            "source_rows": len(body),
            "expanded_entries": len(drafts),
            "members_new": members_new,
            "members_update": members_update,
            "registrations_new": registrations_new,
            "registrations_update": registrations_update,
            "registrations_same": registrations_same,
            "looking_for_partner": looking_for_partner,
            "pairs_linked": pairs_linked,
            "warnings": warnings_count,
            "problems": problems_count,
        },
        "missing_categories": active_missing,
        "rows": [d.as_row_dict() for d in drafts],
    }
    return payload, drafts, missing_categories, has_notes_col


def _parse_serial_no(raw: Any) -> int | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        val = int(raw)
        return val if float(raw).is_integer() and val >= 1 else None
    text = _cell_str(raw).translate(_DEVANAGARI_DIGITS)
    if not text:
        return None
    if text.endswith(".0"):
        text = text[:-2]
    try:
        val = int(text)
    except ValueError:
        return None
    return val if val >= 1 else None


def _parse_uuid_text(raw: Any) -> str | None:
    text = _cell_str(raw)
    if not text:
        return None
    try:
        return str(UUID(text))
    except ValueError:
        return None


def _name_matches_candidate(cand: dict[str, Any], name_keys: set[str]) -> bool:
    if not name_keys:
        return False
    member = cand.get("member")
    if member is not None:
        m_en = normalize_text_key(member.full_name)
        m_hi = normalize_text_key(member.full_name_hi)
        return bool((m_en and m_en in name_keys) or (m_hi and m_hi in name_keys))
    team = cand.get("team")
    if team is not None:
        t_en = normalize_text_key(team.name)
        t_hi = normalize_text_key(team.name_hi)
        return bool((t_en and t_en in name_keys) or (t_hi and t_hi in name_keys))
    return False


def _may_be(cand: dict[str, Any], raw_name_en: str, raw_name_hi: str, name_keys: set[str]) -> bool:
    """The number of a row moves when entries are added, so the name has to agree with it
    (spec 076): otherwise people get the name of whoever stands there now."""
    if _name_matches_candidate(cand, name_keys):
        return True
    who = cand.get("member") or cand.get("team")
    if who is None:
        return False
    have = (who.full_name, who.full_name_hi) if cand.get("member") else (who.name, who.name_hi)
    return any(similar(a, b) for a in (raw_name_en, raw_name_hi) if a for b in have if b)


def _partner_matches_other_member(
    raw_partner_en: str,
    raw_partner_hi: str,
    cand: dict[str, Any],
) -> bool:
    if not cand.get("is_doubles_pair"):
        return False
    known = {
        normalize_text_key(cand.get("partner_en") or ""),
        normalize_text_key(cand.get("partner_hi") or ""),
    }
    known.discard("")
    if not known:
        return False
    inc_en = normalize_text_key(raw_partner_en)
    inc_hi = normalize_text_key(raw_partner_hi)
    if inc_en and inc_en not in known:
        return False
    if inc_hi and inc_hi not in known:
        return False
    return True


def _pick_enrich_candidate(
    cands: list[dict[str, Any]],
    *,
    raw_member_id: str | None,
    phone: str,
    cat_candidates: set[UUID],
    name_keys: set[str],
    has_partner_payload: bool,
    allow_same_member: bool = False,
) -> tuple[dict[str, Any] | None, bool, int]:
    """Narrow candidate rows to one match or report ambiguity."""
    if not cands:
        return None, False, 0
    if len(cands) == 1:
        return cands[0], False, 0
    narrowed = cands
    if raw_member_id:
        m_sub = [
            c for c in narrowed if c["member"] is not None and str(c["member"].id) == raw_member_id
        ]
        if m_sub:
            narrowed = m_sub
    if len(narrowed) > 1 and phone:
        p_sub = [c for c in narrowed if c["phone"] == phone]
        if p_sub:
            narrowed = p_sub
    if len(narrowed) > 1 and cat_candidates:
        c_sub = [c for c in narrowed if c["registration"].category_id in cat_candidates]
        if c_sub:
            narrowed = c_sub
    if len(narrowed) > 1 and name_keys:
        n_sub = [c for c in narrowed if _name_matches_candidate(c, name_keys)]
        if n_sub:
            narrowed = n_sub
    if len(narrowed) == 1:
        return narrowed[0], False, 0
    if allow_same_member and not has_partner_payload:
        member_ids = {c["member"].id for c in narrowed if c["member"] is not None}
        if len(member_ids) == 1:
            return narrowed[0], False, 0
    return None, True, len(narrowed)


def _analyze_enrich_sheet(
    festival: Festival,
    file_obj: Any,
    *,
    module_id: UUID | str | None = None,
    skip_row_keys: set[str] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Match uploaded bilingual sheet rows to existing festival records without creating rows."""
    skip_set = set(skip_row_keys or ())
    lines = _read_uploaded_lines(*_extract_upload(file_obj))
    header, body = lines[0].cells, [x.cells for x in lines[1:]]
    if len(body) > MAX_ROWS:
        raise RegistrationImportError("too_many_rows", http_status=400, limit=MAX_ROWS)

    col_map: dict[int, str] = {}
    col_labels: dict[int, str] = {}
    unknown_cols: list[str] = []
    ignored_sensitive: list[str] = []

    for idx, cell in enumerate(header):
        if _is_blank(cell):
            continue
        label = _cell_str(cell)[:60]
        if _is_sensitive_header(label):
            ignored_sensitive.append(label)
            continue
        exact_alias = _match_header_exact_alias(label)
        if exact_alias is not None:
            if not _assign_bilingual_column(col_map, col_labels, idx, exact_alias, label):
                unknown_cols.append(label)
            continue
        alias_field = _match_header_alias(label)
        if alias_field and _assign_bilingual_column(col_map, col_labels, idx, alias_field, label):
            continue
        unknown_cols.append(label)

    if not (
        {"registration_id", "member_id", "phone", "serial_no", "full_name", "full_name_hi"}
        & set(col_map.values())
    ):
        raise RegistrationImportError("no_name_column", http_status=400)

    field_to_idx = {fname: idx for idx, fname in col_map.items()}

    def _get(row_cells: list[Any], fname: str) -> Any:
        cidx = field_to_idx.get(fname)
        if cidx is None or cidx >= len(row_cells):
            return None
        return row_cells[cidx]

    scoped_module_id: UUID | None = UUID(str(module_id)) if module_id is not None else None
    all_items = iter_festival_translation_rows(festival)
    if scoped_module_id is not None:
        scoped_items = [
            it for it in all_items if it["registration"].category.module_id == scoped_module_id
        ]
    else:
        scoped_items = all_items

    # Category lookup for Mobile No. + Category and Serial No + Category fallback matching.
    cat_ids_by_name: dict[str, set[UUID]] = {}
    cat_ids_by_act_name: dict[tuple[str, str], set[UUID]] = {}
    for it in all_items:
        cat = it["registration"].category
        act_keys = {
            normalize_text_key(cat.module.name),
            normalize_text_key(cat.module.name_hi),
            normalize_text_key(cat.module.slug),
        }
        cat_keys = {
            normalize_text_key(cat.name),
            normalize_text_key(cat.name_hi),
            normalize_text_key(cat.display_name),
        }
        for ck in cat_keys:
            if not ck:
                continue
            cat_ids_by_name.setdefault(ck, set()).add(cat.id)
            for ak in act_keys:
                if ak:
                    cat_ids_by_act_name.setdefault((ak, ck), set()).add(cat.id)

    by_reg_id: dict[str, list[dict[str, Any]]] = {}
    by_member_id: dict[str, list[dict[str, Any]]] = {}
    by_phone_cat: dict[tuple[str, UUID], list[dict[str, Any]]] = {}
    by_phone: dict[str, list[dict[str, Any]]] = {}
    by_serial_cat: dict[tuple[int, UUID], list[dict[str, Any]]] = {}
    by_serial: dict[int, list[dict[str, Any]]] = {}
    for it in scoped_items:
        reg = it["registration"]
        member = it["member"]
        by_reg_id.setdefault(str(reg.id), []).append(it)
        if member is not None:
            by_member_id.setdefault(str(member.id), []).append(it)
        if it["phone"]:
            by_phone.setdefault(it["phone"], []).append(it)
            by_phone_cat.setdefault((it["phone"], reg.category_id), []).append(it)
        serial_no = it["serial_no"]
        by_serial.setdefault(serial_no, []).append(it)
        by_serial_cat.setdefault((serial_no, reg.category_id), []).append(it)

    plans: list[dict[str, Any]] = []
    preview_rows: list[dict[str, Any]] = []
    matched_members_to_update: dict[UUID, MemberProfile] = {}
    member_inputs: dict[UUID, dict[str, str]] = {}
    team_inputs: dict[UUID, tuple[Team, str, str, bool]] = {}
    reg_partner_inputs: dict[UUID, tuple[EventRegistration, str]] = {}
    doubles_teams_touched: dict[UUID, Team] = {}
    warnings_total = 0

    for line in lines[1:]:
        offset, cells = line.no, line.cells
        row_key = f"{offset}:enrich"
        raw_reg_id = _parse_uuid_text(_get(cells, "registration_id"))
        raw_member_id = _parse_uuid_text(_get(cells, "member_id"))
        raw_serial = _parse_serial_no(_get(cells, "serial_no"))
        raw_activity = _cell_str(_get(cells, "activity"))
        raw_category = _cell_str(_get(cells, "category"))
        raw_name_en = _cell_str(_get(cells, "full_name"))[:150]
        raw_name_hi = _cell_str(_get(cells, "full_name_hi"))[:150]
        raw_village_en = _cell_str(_get(cells, "village_unit"))[:120]
        raw_village_hi = _cell_str(_get(cells, "village_unit_hi"))[:120]
        raw_partner_en = _cell_str(_get(cells, "partner"))[:120]
        raw_partner_hi = _cell_str(_get(cells, "partner_hi"))[:120]
        raw_phone = _get(cells, "phone")
        phone = normalize_phone(_cell_str(raw_phone)) if not _is_blank(raw_phone) else None
        phone = phone or ""

        # Split Devanagari typed into an unmarked primary column cleanly.
        if raw_name_en and contains_devanagari(raw_name_en) and not raw_name_hi:
            inc_name_en, inc_name_hi = "", raw_name_en
        else:
            inc_name_en, inc_name_hi = raw_name_en, raw_name_hi
        if raw_village_en and contains_devanagari(raw_village_en) and not raw_village_hi:
            inc_village_en, inc_village_hi = "", raw_village_en
        else:
            inc_village_en, inc_village_hi = raw_village_en, raw_village_hi
        if raw_partner_en and contains_devanagari(raw_partner_en) and not raw_partner_hi:
            inc_partner_en, inc_partner_hi = "", raw_partner_en
        else:
            inc_partner_en, inc_partner_hi = raw_partner_en, raw_partner_hi

        name_keys = {
            normalize_text_key(v) for v in (raw_name_en, raw_name_hi) if normalize_text_key(v)
        }
        has_member_payload = any((inc_name_en, inc_name_hi, inc_village_en, inc_village_hi))
        has_partner_payload = any((inc_partner_en, inc_partner_hi))

        cat_candidates: set[UUID] = set()
        if raw_category:
            ck = normalize_text_key(raw_category)
            ak = normalize_text_key(raw_activity) if raw_activity else ""
            if ak and (ak, ck) in cat_ids_by_act_name:
                cat_candidates = cat_ids_by_act_name[(ak, ck)]
            else:
                cat_candidates = cat_ids_by_name.get(ck, set())

        display_player = raw_name_en or raw_name_hi
        display_partner = raw_partner_en or raw_partner_hi

        if row_key in skip_set:
            preview_rows.append(
                {
                    "row_key": row_key,
                    "source_row": offset,
                    "player_name": display_player,
                    "partner_name": display_partner,
                    "split_from": None,
                    "activity_name": raw_activity,
                    "category_name": raw_category,
                    "category_id": None,
                    "missing_category_key": None,
                    "member_action": "skip",
                    "registration_action": "skip",
                    "status_target": EventRegistration.Status.REGISTERED,
                    "parsed_age": None,
                    "parsed_dob": None,
                    "warnings": [],
                    "problems": [],
                }
            )
            continue

        matched_cand: dict[str, Any] | None = None
        is_ambiguous = False
        ambiguous_count = 0
        matched_via = ""

        # Priority 1: Registration ID
        if raw_reg_id and raw_reg_id in by_reg_id:
            matched_cand, is_ambiguous, ambiguous_count = _pick_enrich_candidate(
                by_reg_id[raw_reg_id],
                raw_member_id=raw_member_id,
                phone=phone,
                cat_candidates=cat_candidates,
                name_keys=name_keys,
                has_partner_payload=has_partner_payload,
            )
            if matched_cand is not None:
                matched_via = "registration_id"
            elif (
                is_ambiguous
                and not has_member_payload
                and has_partner_payload
                and not by_reg_id[raw_reg_id][0].get("is_doubles_pair")
            ):
                matched_cand = by_reg_id[raw_reg_id][0]
                matched_via = "registration_id"
                is_ambiguous = False

        # Priority 2: Member ID
        if (
            matched_cand is None
            and not is_ambiguous
            and raw_member_id
            and raw_member_id in by_member_id
        ):
            matched_cand, is_ambiguous, ambiguous_count = _pick_enrich_candidate(
                by_member_id[raw_member_id],
                raw_member_id=raw_member_id,
                phone=phone,
                cat_candidates=cat_candidates,
                name_keys=name_keys,
                has_partner_payload=has_partner_payload,
                allow_same_member=True,
            )
            if matched_cand is not None:
                matched_via = "member_id"

        # Priority 3: Mobile No. + Category (or unique festival member when Category omitted)
        if matched_cand is None and not is_ambiguous and phone:
            if raw_category:
                phone_cands: list[dict[str, Any]] = []
                for cid in cat_candidates:
                    phone_cands.extend(by_phone_cat.get((phone, cid), []))
                if phone_cands:
                    matched_cand, is_ambiguous, ambiguous_count = _pick_enrich_candidate(
                        phone_cands,
                        raw_member_id=raw_member_id,
                        phone=phone,
                        cat_candidates=cat_candidates,
                        name_keys=name_keys,
                        has_partner_payload=has_partner_payload,
                    )
                    if matched_cand is not None:
                        matched_via = "phone_category"
            elif phone in by_phone:
                matched_cand, is_ambiguous, ambiguous_count = _pick_enrich_candidate(
                    by_phone[phone],
                    raw_member_id=raw_member_id,
                    phone=phone,
                    cat_candidates=cat_candidates,
                    name_keys=name_keys,
                    has_partner_payload=has_partner_payload,
                    allow_same_member=True,
                )
                if matched_cand is not None:
                    matched_via = "phone"

        # Priority 4: Serial No + Category (or unique Serial No when Category omitted)
        if matched_cand is None and not is_ambiguous and raw_serial is not None:
            if raw_category:
                serial_cands: list[dict[str, Any]] = []
                for cid in cat_candidates:
                    serial_cands.extend(by_serial_cat.get((raw_serial, cid), []))
                serial_cands = [
                    c for c in serial_cands if _may_be(c, raw_name_en, raw_name_hi, name_keys)
                ]
                if serial_cands:
                    matched_cand, is_ambiguous, ambiguous_count = _pick_enrich_candidate(
                        serial_cands,
                        raw_member_id=raw_member_id,
                        phone=phone,
                        cat_candidates=cat_candidates,
                        name_keys=name_keys,
                        has_partner_payload=has_partner_payload,
                    )
                    if matched_cand is not None:
                        matched_via = "serial_category"
            elif raw_serial in by_serial:
                matched_cand, is_ambiguous, ambiguous_count = _pick_enrich_candidate(
                    [
                        c
                        for c in by_serial[raw_serial]
                        if _may_be(c, raw_name_en, raw_name_hi, name_keys)
                    ],
                    raw_member_id=raw_member_id,
                    phone=phone,
                    cat_candidates=cat_candidates,
                    name_keys=name_keys,
                    has_partner_payload=has_partner_payload,
                )
                if matched_cand is not None:
                    matched_via = "serial"

        if matched_cand is None:
            if is_ambiguous:
                warn = {
                    "code": "enrich_ambiguous",
                    "detail": (
                        f"Matched {ambiguous_count} existing participants; add Digitization ID, "
                        "Member ID, or Category to disambiguate."
                    ),
                    "meta": {"reason": "multiple_matches", "candidate_count": ambiguous_count},
                }
                reg_action = "ambiguous"
            else:
                warn = {
                    "code": "enrich_unmatched",
                    "detail": (
                        "No matching existing participant found; skipped (no duplicate created)."
                    ),
                    "meta": {"reason": "no_match"},
                }
                reg_action = "unmatched"
            warnings_total += 1
            preview_rows.append(
                {
                    "row_key": row_key,
                    "source_row": offset,
                    "player_name": display_player,
                    "partner_name": display_partner,
                    "split_from": None,
                    "activity_name": raw_activity,
                    "category_name": raw_category,
                    "category_id": None,
                    "missing_category_key": None,
                    "member_action": "skip",
                    "registration_action": reg_action,
                    "status_target": EventRegistration.Status.REGISTERED,
                    "parsed_age": None,
                    "parsed_dob": None,
                    "warnings": [warn],
                    "problems": [],
                }
            )
            continue

        reg: EventRegistration = matched_cand["registration"]
        member: MemberProfile | None = matched_cand["member"]
        team: Team | None = matched_cand["team"]
        is_doubles_pair = bool(matched_cand["is_doubles_pair"])

        member_has_change = False
        if member is not None:
            acc = member_inputs.setdefault(
                member.id,
                {"en": "", "hi": "", "village_en": "", "village_hi": ""},
            )
            if inc_name_en and not acc["en"]:
                acc["en"] = inc_name_en
            if inc_name_hi and not acc["hi"]:
                acc["hi"] = inc_name_hi
            if inc_village_en and not acc["village_en"]:
                acc["village_en"] = inc_village_en
            if inc_village_hi and not acc["village_hi"]:
                acc["village_hi"] = inc_village_hi
            matched_members_to_update[member.id] = member
            next_n, next_n_hi = _merge_bilingual_values(
                member.full_name,
                member.full_name_hi,
                inc_name_en,
                inc_name_hi,
                max_length=150,
                allow_mirror_hi_to_en=True,
            )
            next_v, next_v_hi = _merge_bilingual_values(
                member.village_unit,
                member.village_unit_hi,
                inc_village_en,
                inc_village_hi,
                max_length=120,
                allow_mirror_hi_to_en=False,
            )
            member_has_change = (
                next_n != member.full_name
                or next_n_hi != member.full_name_hi
                or next_v != member.village_unit
                or next_v_hi != member.village_unit_hi
            )

        reg_has_change = False
        if team is not None:
            if is_doubles_pair:
                # Track doubles team so member renames refresh auto-derived EN/HI pair names.
                doubles_teams_touched[team.id] = team
                if member_has_change:
                    reg_has_change = True
                if has_partner_payload and not _partner_matches_other_member(
                    raw_partner_en, raw_partner_hi, matched_cand
                ):
                    if ("&" in (inc_partner_en or inc_partner_hi)) or (
                        "/" in (inc_partner_en or inc_partner_hi)
                    ):
                        prev_t = team_inputs.get(team.id)
                        t_en_in = inc_partner_en or (prev_t[1] if prev_t else "")
                        t_hi_in = inc_partner_hi or (prev_t[2] if prev_t else "")
                        team_inputs[team.id] = (team, t_en_in, t_hi_in, True)
                        nt, nt_hi = _merge_bilingual_values(
                            team.name, team.name_hi, inc_partner_en, inc_partner_hi, max_length=120
                        )
                        if nt != team.name or nt_hi != team.name_hi:
                            reg_has_change = True
            elif has_partner_payload:
                prev_t = team_inputs.get(team.id)
                t_en_in = inc_partner_en or (prev_t[1] if prev_t else "")
                t_hi_in = inc_partner_hi or (prev_t[2] if prev_t else "")
                team_inputs[team.id] = (team, t_en_in, t_hi_in, False)
                nt, nt_hi = _merge_bilingual_values(
                    team.name, team.name_hi, inc_partner_en, inc_partner_hi, max_length=120
                )
                if nt != team.name or nt_hi != team.name_hi:
                    reg_has_change = True
        elif (
            reg.member_id is not None
            and reg.needs_partner
            and raw_partner_en
            and normalize_text_key(raw_partner_en) not in LOOKING_PARTNER_TOKENS
        ):
            reg_partner_inputs[reg.id] = (reg, raw_partner_en[:150])
            if reg.requested_partner_name != raw_partner_en[:150]:
                reg_has_change = True

        preview_rows.append(
            {
                "row_key": row_key,
                "source_row": offset,
                "player_name": display_player or (member.full_name if member is not None else ""),
                "partner_name": display_partner,
                "split_from": None,
                "activity_name": matched_cand["activity"],
                "category_name": matched_cand["category_name"],
                "category_id": str(reg.category_id),
                "missing_category_key": None,
                "member_action": "update" if member_has_change else "same",
                "registration_action": "update"
                if (reg_has_change or member_has_change)
                else "same",
                "status_target": reg.status,
                "parsed_age": None,
                "parsed_dob": None,
                "warnings": [],
                "problems": [],
            }
        )
        plans.append({"matched_via": matched_via, "row_key": row_key})

    # Recompute distinct updated member and registration counts.
    members_update_count = 0
    for mid, member in matched_members_to_update.items():
        acc = member_inputs[mid]
        nn, nnh = _merge_bilingual_values(
            member.full_name, member.full_name_hi, acc["en"], acc["hi"], max_length=150
        )
        nv, nvh = _merge_bilingual_values(
            member.village_unit,
            member.village_unit_hi,
            acc["village_en"],
            acc["village_hi"],
            max_length=120,
            allow_mirror_hi_to_en=False,
        )
        if (
            nn != member.full_name
            or nnh != member.full_name_hi
            or nv != member.village_unit
            or nvh != member.village_unit_hi
        ):
            members_update_count += 1

    registrations_update_count = sum(
        1 for r in preview_rows if r["registration_action"] == "update"
    )
    registrations_same_count = sum(1 for r in preview_rows if r["registration_action"] == "same")

    payload: dict[str, Any] = {
        "columns": {
            "matched": sorted(set(col_map.values()), key=COLUMN_ORDER.index),
            "tick_formats": [],
            "unknown": unknown_cols,
            "ignored_sensitive": ignored_sensitive,
        },
        "counts": {
            "source_rows": len(body),
            "expanded_entries": len(preview_rows),
            "members_new": 0,
            "members_update": members_update_count,
            "registrations_new": 0,
            "registrations_update": registrations_update_count,
            "registrations_same": registrations_same_count,
            "looking_for_partner": 0,
            "pairs_linked": 0,
            "warnings": warnings_total,
            "problems": 0,
        },
        "missing_categories": [],
        "rows": preview_rows,
    }
    state = [
        {
            "matched_members_to_update": matched_members_to_update,
            "member_inputs": member_inputs,
            "team_inputs": team_inputs,
            "reg_partner_inputs": reg_partner_inputs,
            "doubles_teams_touched": doubles_teams_touched,
            "plans": plans,
        }
    ]
    return payload, state


def _commit_enrich_registration_import(
    festival: Festival,
    file_obj: Any,
    *,
    actor: MemberProfile | None,
    module_id: UUID | str | None = None,
    skip_row_keys: set[str] | None = None,
) -> dict[str, Any]:
    with transaction.atomic():
        payload, state_list = _analyze_enrich_sheet(
            festival,
            file_obj,
            module_id=module_id,
            skip_row_keys=skip_row_keys,
        )
        state = state_list[0]
        now_iso = _now_iso()
        updated_member_ids: set[UUID] = set()
        for mid, member in state["matched_members_to_update"].items():
            acc = state["member_inputs"][mid]
            nn, nnh = _merge_bilingual_values(
                member.full_name, member.full_name_hi, acc["en"], acc["hi"], max_length=150
            )
            nv, nvh = _merge_bilingual_values(
                member.village_unit,
                member.village_unit_hi,
                acc["village_en"],
                acc["village_hi"],
                max_length=120,
                allow_mirror_hi_to_en=False,
            )
            stamps = dict(member.field_updated_at or {})
            changed: list[str] = []
            for fname, new_val in (
                ("full_name", nn),
                ("full_name_hi", nnh),
                ("village_unit", nv),
                ("village_unit_hi", nvh),
            ):
                if getattr(member, fname) != new_val:
                    setattr(member, fname, new_val)
                    stamps[fname] = now_iso
                    changed.append(fname)
            if changed:
                member.field_updated_at = stamps
                member.version += 1
                member.save(update_fields=[*changed, "field_updated_at", "version", "updated_at"])
                updated_member_ids.add(member.id)

        # Apply explicit Team EN/HI updates.
        explicitly_renamed_team_ids: set[UUID] = set()
        for tid, (team, inc_en, inc_hi, _is_pair) in state["team_inputs"].items():
            nt, nt_hi = _merge_bilingual_values(
                team.name, team.name_hi, inc_en, inc_hi, max_length=120
            )
            changed_t: list[str] = []
            if nt != team.name:
                team.name = nt
                changed_t.append("name")
            if nt_hi != team.name_hi:
                team.name_hi = nt_hi
                changed_t.append("name_hi")
            if changed_t:
                team.save(update_fields=changed_t)
                explicitly_renamed_team_ids.add(tid)

        # Refresh auto-derived Doubles EN/HI pair names when either partner was updated.
        for tid, team in state["doubles_teams_touched"].items():
            if tid in explicitly_renamed_team_ids:
                continue
            tms = list(team.members.select_related("member").order_by("id"))
            if len(tms) != 2 or any(tm.member is None for tm in tms):
                continue
            m_a, m_b = tms[0].member, tms[1].member
            if m_a.id not in updated_member_ids and m_b.id not in updated_member_ids:
                continue
            if "&" not in team.name and "/" not in team.name:
                continue
            sep = " / " if (" / " in team.name and " & " not in team.name) else " & "
            # Preserve existing left/right display order when both names match the prior label.
            parts = team.name.split(sep.strip(), 1)
            if len(parts) == 2:
                left_old = normalize_text_key(parts[0])
                b_keys = {
                    normalize_text_key(m_b.full_name),
                    normalize_text_key(m_b.full_name_hi),
                }
                a_keys = {
                    normalize_text_key(m_a.full_name),
                    normalize_text_key(m_a.full_name_hi),
                }
                if left_old in b_keys and left_old not in a_keys:
                    m_a, m_b = m_b, m_a
            derived_en = f"{m_a.full_name}{sep}{m_b.full_name}"[:120]
            has_hi = bool(m_a.full_name_hi or m_b.full_name_hi)
            derived_hi = (
                f"{m_a.full_name_hi or m_a.full_name}{sep}{m_b.full_name_hi or m_b.full_name}"[:120]
                if has_hi
                else team.name_hi
            )
            changed_p: list[str] = []
            if derived_en != team.name:
                team.name = derived_en
                changed_p.append("name")
            if derived_hi != team.name_hi:
                team.name_hi = derived_hi
                changed_p.append("name_hi")
            if changed_p:
                team.save(update_fields=changed_p)

        # Update solo requested_partner_name when explicitly provided on unpaired rows.
        for reg, partner_en in state["reg_partner_inputs"].values():
            if reg.requested_partner_name != partner_en:
                stamps_r = dict(reg.field_updated_at or {})
                reg.requested_partner_name = partner_en
                stamps_r["requested_partner_name"] = now_iso
                reg.field_updated_at = stamps_r
                reg.version += 1
                reg.save(
                    update_fields=[
                        "requested_partner_name",
                        "field_updated_at",
                        "version",
                        "updated_at",
                    ]
                )

        unmatched_count = sum(1 for r in payload["rows"] if r["registration_action"] == "unmatched")
        ambiguous_count = sum(1 for r in payload["rows"] if r["registration_action"] == "ambiguous")
        record(
            actor,
            "festival.registrations_enriched",
            "festival",
            festival.pk,
            festival.display_title,
            {
                "source_rows": payload["counts"]["source_rows"],
                "members_update": len(updated_member_ids),
                "unmatched": unmatched_count,
                "ambiguous": ambiguous_count,
            },
        )
        return {
            **payload,
            "saved": True,
            "created_categories": [],
        }


def preview_festival_registration_import(
    festival: Festival,
    file_obj: Any,
    *,
    module_id: UUID | str | None = None,
    on_match: str = "update",
    skip_row_keys: set[str] | None = None,
    mode: str = "import",
) -> dict[str, Any]:
    """Validate and summarize an uploaded registration Excel/CSV sheet without DB changes."""
    if mode == "enrich":
        payload, _ = _analyze_enrich_sheet(
            festival,
            file_obj,
            module_id=module_id,
            skip_row_keys=skip_row_keys,
        )
        return payload
    payload, _, _, _ = _analyze_registration_sheet(
        festival,
        file_obj,
        module_id=module_id,
        on_match=on_match,
        skip_row_keys=skip_row_keys,
    )
    return payload


def _save_registration_updates(
    reg: EventRegistration,
    *,
    status_target: str,
    status_explicit: bool,
    notes: str,
    needs_partner: bool | None = None,
    requested_partner_name: str | None = None,
    added_members: bool = False,
    now_iso: str,
    added: AddedByImport,
) -> bool:
    stamps = dict(reg.field_updated_at or {})
    changed: list[str] = []
    if status_explicit and reg.status != status_target:
        if reg.status not in ACTIVE_STATUSES and status_target in ACTIVE_STATUSES:
            added.revived.append(reg.id)
        reg.status = status_target
        stamps["status"] = now_iso
        changed.append("status")
    if notes and reg.notes != notes[:500]:
        reg.notes = notes[:500]
        stamps["notes"] = now_iso
        changed.append("notes")
    if (
        needs_partner is not None
        and reg.member_id is not None
        and reg.needs_partner != needs_partner
    ):
        reg.needs_partner = needs_partner
        stamps["needs_partner"] = now_iso
        changed.append("needs_partner")
    if (
        requested_partner_name is not None
        and reg.member_id is not None
        and requested_partner_name != ""
        and reg.requested_partner_name != requested_partner_name[:150]
    ):
        reg.requested_partner_name = requested_partner_name[:150]
        stamps["requested_partner_name"] = now_iso
        changed.append("requested_partner_name")
    if changed or added_members:
        update_fields = [*changed, "version", "updated_at"]
        if changed:
            reg.field_updated_at = stamps
            update_fields.append("field_updated_at")
        reg.version += 1
        reg.save(update_fields=update_fields)
        return True
    return False


def save_drafts(
    festival: Festival,
    valid_drafts: list[_EntryDraft],
    *,
    actor: MemberProfile | None,
    on_match: str,
    added: AddedByImport,
) -> tuple[dict[str, MemberProfile], bool]:
    """People, teams and entries of a sheet that was checked, inside the caller's transaction.

    Returns the person behind each ``person_key``, and whether saving gave new warnings.
    """
    now_iso = _now_iso()
    for d in valid_drafts:
        if (entry := d.existing_registration) is not None:
            added.speaks_of.update({entry.pk, entry.team_id} - {None})
    # 1. Upsert MemberProfiles once per distinct person_key.
    member_by_person: dict[str, MemberProfile] = {}
    drafts_by_person: dict[str, list[_EntryDraft]] = {}
    for d in valid_drafts:
        if d.person_key and not d.pair_conflict:
            drafts_by_person.setdefault(d.person_key, []).append(d)

    for pkey, person_drafts in drafts_by_person.items():
        merged: dict[str, Any] = {}
        preserve_phone = any(d.preserve_existing_phone for d in person_drafts)
        for d in person_drafts:
            for fname, val in _merge_member_values(d).items():
                if val not in (None, "") and fname not in merged:
                    merged[fname] = val
        existing = next((d.matched_member for d in person_drafts if d.matched_member), None)
        if existing is not None:
            if preserve_phone and existing.phone:
                merged.pop("phone", None)
            if any(d.keep_spelling for d in person_drafts):
                merged = _without_respelling(existing, merged)
            if on_match == "fill":
                merged = _only_filling(existing, merged)
            if on_match != "skip":
                effective = _resolve_bilingual_member_values(existing, merged)
                changes = _member_changes(existing, merged)
                if changes:
                    stamps = dict(existing.field_updated_at or {})
                    needs_age_group_save = "date_of_birth" in changes and not existing.age_group
                    for fname in changes:
                        setattr(existing, fname, effective[fname])
                        stamps[fname] = now_iso
                    existing.field_updated_at = stamps
                    existing.version += 1
                    update_fields = [*changes, "field_updated_at", "version", "updated_at"]
                    if needs_age_group_save and "age_group" not in update_fields:
                        update_fields.append("age_group")
                    existing.save(update_fields=update_fields)
            member_by_person[pkey] = existing
        else:
            effective = _resolve_bilingual_member_values(None, merged)
            create_vals = {k: v for k, v in effective.items() if v not in (None, "")}
            card = MemberProfile.objects.create(
                **create_vals,
                is_guest_profile=True,
                directory_opt_in=False,
                claim_code=generate_claim_code(),
                added_by=actor,
                version=1,
                field_updated_at=dict.fromkeys(create_vals, now_iso),
            )
            member_by_person[pkey] = card
            added.people.append(card.id)

    # 2. Upsert Teams, TeamMembers, and EventRegistrations (additive / update-only!).
    # T054: batch/prefetch teams, members, and registrations once (zero per-row SELECTs).
    festival_teams = list(
        Team.objects.filter(category__module__festival=festival).prefetch_related("members")
    )
    team_by_cat_name: dict[tuple[UUID, str], Team] = {}
    team_member_ids_by_team: dict[UUID, set[UUID]] = {}
    for team_obj in festival_teams:
        team_member_ids_by_team[team_obj.id] = {
            tm.member_id for tm in team_obj.members.all() if tm.member_id is not None
        }

    festival_regs = list(
        EventRegistration.objects.filter(category__module__festival=festival)
        .select_related("category", "member", "team")
        .prefetch_related("team__members")
        .order_by("-updated_at")
    )
    pair_reg_by_cat_members: dict[tuple[UUID, frozenset[UUID]], EventRegistration] = {}
    active_solo_regs_by_cat_member: dict[tuple[UUID, UUID], list[EventRegistration]] = {}
    active_team_regs_by_cat_member: dict[tuple[UUID, UUID], list[EventRegistration]] = {}
    any_solo_reg_by_cat_member: dict[tuple[UUID, UUID], EventRegistration] = {}
    any_team_reg_by_cat_member: dict[tuple[UUID, UUID], EventRegistration] = {}
    team_reg_by_cat_team: dict[tuple[UUID, UUID], EventRegistration] = {}
    team_by_cat_name_reg: dict[tuple[UUID, str], EventRegistration] = {}

    for reg in festival_regs:
        is_active = reg.status in ACTIVE_STATUSES
        if reg.member_id is not None:
            any_solo_reg_by_cat_member.setdefault((reg.category_id, reg.member_id), reg)
            if is_active:
                active_solo_regs_by_cat_member.setdefault(
                    (reg.category_id, reg.member_id), []
                ).append(reg)
        elif reg.team is not None:
            existing_tr = team_reg_by_cat_team.get((reg.category_id, reg.team_id))
            if existing_tr is None or (is_active and existing_tr.status not in ACTIVE_STATUSES):
                team_reg_by_cat_team[(reg.category_id, reg.team_id)] = reg
            tname_k = normalize_text_key(reg.team.name)
            if tname_k:
                existing_tn = team_by_cat_name_reg.get((reg.category_id, tname_k))
                if existing_tn is None or (is_active and existing_tn.status not in ACTIVE_STATUSES):
                    team_by_cat_name_reg[(reg.category_id, tname_k)] = reg
                    team_by_cat_name[(reg.category_id, tname_k)] = reg.team
            m_ids = team_member_ids_by_team.get(reg.team_id)
            if m_ids is None:
                m_ids = {tm.member_id for tm in reg.team.members.all() if tm.member_id is not None}
                team_member_ids_by_team[reg.team_id] = m_ids
            if m_ids:
                pair_key_idx = (reg.category_id, frozenset(m_ids))
                existing_pr = pair_reg_by_cat_members.get(pair_key_idx)
                if existing_pr is None or (is_active and existing_pr.status not in ACTIVE_STATUSES):
                    pair_reg_by_cat_members[pair_key_idx] = reg
            for mid in m_ids:
                any_team_reg_by_cat_member.setdefault((reg.category_id, mid), reg)
                if is_active:
                    active_team_regs_by_cat_member.setdefault((reg.category_id, mid), []).append(
                        reg
                    )

    for team_obj in festival_teams:
        tname_k = normalize_text_key(team_obj.name)
        if tname_k:
            team_by_cat_name.setdefault((team_obj.category_id, tname_k), team_obj)

    withdrawn_team_reg_by_cat_member: dict[tuple[UUID, UUID], EventRegistration] = {}
    paired_member_ids_by_cat: dict[UUID, set[UUID]] = {}
    commit_warnings_updated = False

    def _withdraw_reg(reg: EventRegistration) -> None:
        if reg.status == EventRegistration.Status.WITHDRAWN:
            return
        stamps_w = dict(reg.field_updated_at or {})
        reg.status = EventRegistration.Status.WITHDRAWN
        stamps_w["status"] = now_iso
        reg.field_updated_at = stamps_w
        reg.version += 1
        reg.save(update_fields=["status", "field_updated_at", "version", "updated_at"])

    def _record_team_withdrawal(reg: EventRegistration) -> None:
        if reg.team_id is None:
            return
        for mid in team_member_ids_by_team.get(reg.team_id, set()):
            withdrawn_team_reg_by_cat_member[(reg.category_id, mid)] = reg
            active_list = active_team_regs_by_cat_member.get((reg.category_id, mid))
            if active_list:
                active_team_regs_by_cat_member[(reg.category_id, mid)] = [
                    r for r in active_list if r.id != reg.id
                ]

    def _withdraw_active_solos_for_pair(
        cat_id: UUID, member_ids: tuple[UUID, UUID]
    ) -> list[EventRegistration]:
        withdrawn: list[EventRegistration] = []
        for mid in member_ids:
            for solo_reg in list(active_solo_regs_by_cat_member.get((cat_id, mid), [])):
                added.status_before[solo_reg.id] = solo_reg.status
                _withdraw_reg(solo_reg)
                withdrawn.append(solo_reg)
            active_solo_regs_by_cat_member[(cat_id, mid)] = []
        return withdrawn

    def _carry_solos_into_pair(
        pair_reg: EventRegistration, solo_regs: list[EventRegistration]
    ) -> None:
        if not solo_regs:
            return
        stamps_p = dict(pair_reg.field_updated_at or {})
        carry_into_pair(pair_reg, solo_regs, stamps=stamps_p, now_iso=now_iso)
        pair_reg.field_updated_at = stamps_p
        pair_reg.save()

    def _ensure_unpaired_doubles_member(
        cat: EventCategory, draft_ref: _EntryDraft, mem: MemberProfile
    ) -> None:
        if active_solo_regs_by_cat_member.get(
            (cat.id, mem.id)
        ) or active_team_regs_by_cat_member.get((cat.id, mem.id)):
            return
        prev = any_solo_reg_by_cat_member.get((cat.id, mem.id))
        if prev is not None:
            _save_registration_updates(
                prev,
                status_target=draft_ref.status_target,
                status_explicit=draft_ref.status_explicit,
                notes=draft_ref.notes,
                needs_partner=True,
                requested_partner_name="",
                now_iso=now_iso,
                added=added,
            )
            if prev.status in ACTIVE_STATUSES:
                active_solo_regs_by_cat_member.setdefault((cat.id, mem.id), []).append(prev)
            return
        stamps_s = {"status": now_iso}
        if draft_ref.notes:
            stamps_s["notes"] = now_iso
        created = EventRegistration.objects.create(
            category=cat,
            member=mem,
            status=draft_ref.status_target,
            notes=draft_ref.notes[:500],
            needs_partner=True,
            requested_partner_name="",
            registered_by=actor,
            version=1,
            field_updated_at=stamps_s,
        )
        added.entries.append(created.id)
        any_solo_reg_by_cat_member[(cat.id, mem.id)] = created
        if created.status in ACTIVE_STATUSES:
            active_solo_regs_by_cat_member.setdefault((cat.id, mem.id), []).append(created)

    # Track paired doubles groups first.
    handled_keys: set[str] = set()
    pair_groups: dict[str, list[_EntryDraft]] = {}
    for d in valid_drafts:
        if d.pair_group_id and d.category is not None:
            pair_groups.setdefault(d.pair_group_id, []).append(d)

    for _pid, p_drafts in pair_groups.items():
        # Always mark all pair draft keys handled so none fall through as needs_partner=False.
        for pd in p_drafts:
            handled_keys.add(pd.row_key)
        if any(pd.pair_conflict or pd.is_duplicate_in_sheet for pd in p_drafts):
            continue
        if len(p_drafts) != 2:
            seen_survivors: set[UUID] = set()
            for pd in p_drafts:
                mem = member_by_person.get(pd.person_key)
                if pd.category is not None and mem is not None and mem.id not in seen_survivors:
                    seen_survivors.add(mem.id)
                    _ensure_unpaired_doubles_member(pd.category, pd, mem)
            continue
        d_a, d_b = p_drafts
        cat = d_a.category
        m_a = member_by_person.get(d_a.person_key)
        m_b = member_by_person.get(d_b.person_key)
        if cat is None or m_a is None or m_b is None:
            continue
        if m_a.id == m_b.id:
            _ensure_unpaired_doubles_member(cat, d_a, m_a)
            continue

        pair_ids = frozenset((m_a.id, m_b.id))
        existing_pair_reg = pair_reg_by_cat_members.get((cat.id, pair_ids))
        combined_notes = _join_distinct_notes([d_a.notes, d_b.notes])
        status_target, status_explicit = _resolve_pair_status_target(
            d_a,
            d_b,
            existing_status=existing_pair_reg.status if existing_pair_reg is not None else None,
        )
        if existing_pair_reg is not None:
            prev_status = existing_pair_reg.status
            is_reactivating = (
                status_explicit
                and prev_status not in ACTIVE_STATUSES
                and status_target in ACTIVE_STATUSES
            )
            if is_reactivating and any(
                r.id != existing_pair_reg.id
                for mid in pair_ids
                for r in active_team_regs_by_cat_member.get((cat.id, mid), [])
            ):
                continue
            _save_registration_updates(
                existing_pair_reg,
                status_target=status_target,
                status_explicit=status_explicit,
                notes=combined_notes,
                now_iso=now_iso,
                added=added,
            )
            if (
                prev_status in ACTIVE_STATUSES
                and existing_pair_reg.status == EventRegistration.Status.WITHDRAWN
            ):
                _record_team_withdrawal(existing_pair_reg)
            elif existing_pair_reg.status in ACTIVE_STATUSES:
                if is_reactivating:
                    solo_regs = _withdraw_active_solos_for_pair(cat.id, (m_a.id, m_b.id))
                    _carry_solos_into_pair(existing_pair_reg, solo_regs)
                paired_member_ids_by_cat.setdefault(cat.id, set()).update(pair_ids)
                for mid in pair_ids:
                    active_list = active_team_regs_by_cat_member.setdefault((cat.id, mid), [])
                    if all(r.id != existing_pair_reg.id for r in active_list):
                        active_list.append(existing_pair_reg)
            continue

        # T046: never create a second active Doubles pair when either player is already paired.
        if active_team_regs_by_cat_member.get(
            (cat.id, m_a.id)
        ) or active_team_regs_by_cat_member.get((cat.id, m_b.id)):
            continue

        # Withdraw any active solo unpaired reg for either partner in this category.
        solo_regs = _withdraw_active_solos_for_pair(cat.id, (m_a.id, m_b.id))

        has_hi_pair = bool(m_a.full_name_hi or m_b.full_name_hi)
        team_hi = (
            f"{m_a.full_name_hi or m_a.full_name} & {m_b.full_name_hi or m_b.full_name}"[:120]
            if has_hi_pair
            else ""
        )
        team = Team.objects.create(
            category=cat,
            name=f"{m_a.full_name} & {m_b.full_name}"[:120],
            name_hi=team_hi,
            captain_member=m_a,
        )
        TeamMember.objects.create(team=team, member=m_a)
        TeamMember.objects.create(team=team, member=m_b)
        team_member_ids_by_team[team.id] = set(pair_ids)
        tname_k = normalize_text_key(team.name)
        if tname_k:
            team_by_cat_name.setdefault((cat.id, tname_k), team)

        stamps = {"status": now_iso}
        if combined_notes:
            stamps["notes"] = now_iso
        new_pair_reg = EventRegistration.objects.create(
            category=cat,
            team=team,
            status=status_target,
            notes=combined_notes,
            needs_partner=False,
            requested_partner_name="",
            registered_by=actor,
            version=1,
            field_updated_at=stamps,
        )
        added.entries.append(new_pair_reg.id)
        added.pair_of.update({s.id: new_pair_reg.id for s in solo_regs})
        _carry_solos_into_pair(new_pair_reg, solo_regs)
        pair_reg_by_cat_members[(cat.id, pair_ids)] = new_pair_reg
        team_reg_by_cat_team[(cat.id, team.id)] = new_pair_reg
        for mid in pair_ids:
            any_team_reg_by_cat_member[(cat.id, mid)] = new_pair_reg
        if new_pair_reg.status in ACTIVE_STATUSES:
            paired_member_ids_by_cat.setdefault(cat.id, set()).update(pair_ids)
            for mid in pair_ids:
                active_team_regs_by_cat_member.setdefault((cat.id, mid), []).append(new_pair_reg)

    # Group team entries by (category.id, norm(team_name)).
    team_buckets: dict[tuple[UUID, str], list[_EntryDraft]] = {}
    for d in valid_drafts:
        if d.row_key in handled_keys or d.category is None or not d.is_team_entry:
            continue
        handled_keys.add(d.row_key)
        tkey = normalize_text_key(d.team_name or d.player_name)
        team_buckets.setdefault((d.category.id, tkey), []).append(d)

    for (cat_id, tkey), t_drafts in team_buckets.items():
        cat = t_drafts[0].category
        assert cat is not None
        display_team_name = (t_drafts[0].team_name or t_drafts[0].player_name)[:120]
        incoming_team_hi = next((td.team_name_hi for td in t_drafts if td.team_name_hi), "")
        team = team_by_cat_name.get((cat_id, tkey))
        if team is None:
            t_name_en, t_name_hi = _merge_bilingual_values(
                "", "", display_team_name, incoming_team_hi, max_length=120
            )
            team = Team.objects.create(
                category=cat,
                name=t_name_en,
                name_hi=t_name_hi,
            )
            team_by_cat_name[(cat_id, tkey)] = team
            team_member_ids_by_team[team.id] = set()
        elif display_team_name or incoming_team_hi:
            t_name_en, t_name_hi = _merge_bilingual_values(
                team.name, team.name_hi, display_team_name, incoming_team_hi, max_length=120
            )
            changed_team_fields: list[str] = []
            if t_name_en != team.name:
                team.name = t_name_en
                changed_team_fields.append("name")
            if t_name_hi != team.name_hi:
                team.name_hi = t_name_hi
                changed_team_fields.append("name_hi")
            if changed_team_fields:
                team.save(update_fields=changed_team_fields)
        existing_tm_ids = team_member_ids_by_team.setdefault(team.id, set())
        added_member = False
        for td in t_drafts:
            mem = member_by_person.get(td.person_key)
            if mem is not None and mem.id not in existing_tm_ids:
                player = TeamMember.objects.create(team=team, member=mem)
                added.players.append(player.id)
                existing_tm_ids.add(mem.id)
                added_member = True
        team_reg = team_reg_by_cat_team.get((cat.id, team.id))
        team_notes = _join_distinct_notes([td.notes for td in t_drafts])
        status_draft = next((td for td in t_drafts if td.status_explicit), t_drafts[0])
        if team_reg is not None:
            prev_status = team_reg.status
            _save_registration_updates(
                team_reg,
                status_target=status_draft.status_target,
                status_explicit=status_draft.status_explicit,
                notes=team_notes,
                added_members=added_member,
                now_iso=now_iso,
                added=added,
            )
            if (
                prev_status in ACTIVE_STATUSES
                and team_reg.status == EventRegistration.Status.WITHDRAWN
            ):
                _record_team_withdrawal(team_reg)
            elif team_reg.status in ACTIVE_STATUSES:
                for mid in existing_tm_ids:
                    active_list = active_team_regs_by_cat_member.setdefault((cat.id, mid), [])
                    if all(r.id != team_reg.id for r in active_list):
                        active_list.append(team_reg)
            for mid in existing_tm_ids:
                any_team_reg_by_cat_member.setdefault((cat.id, mid), team_reg)
        else:
            stamps = {"status": now_iso}
            if team_notes:
                stamps["notes"] = now_iso
            team_reg = EventRegistration.objects.create(
                category=cat,
                team=team,
                status=status_draft.status_target,
                notes=team_notes,
                registered_by=actor,
                version=1,
                field_updated_at=stamps,
            )
            added.entries.append(team_reg.id)
            team_reg_by_cat_team[(cat.id, team.id)] = team_reg
            for mid in existing_tm_ids:
                any_team_reg_by_cat_member[(cat.id, mid)] = team_reg
                if team_reg.status in ACTIVE_STATUSES:
                    active_team_regs_by_cat_member.setdefault((cat.id, mid), []).append(team_reg)

    # Solo and unpaired Doubles entries.
    for d in valid_drafts:
        if d.row_key in handled_keys or d.category is None or d.is_duplicate_in_sheet:
            continue
        member = member_by_person.get(d.person_key)
        if member is None:
            continue
        cat = d.category
        if member.id in paired_member_ids_by_cat.get(cat.id, set()):
            continue
        # Check active solo reg, active team reg, withdrawn team reg from this commit (T056),
        # then any solo reg, or a team reg that is out when the incoming status says "out" too.
        active_solos = active_solo_regs_by_cat_member.get((cat.id, member.id), [])
        active_teams = active_team_regs_by_cat_member.get((cat.id, member.id), [])
        withdrawn_in_commit = withdrawn_team_reg_by_cat_member.get((cat.id, member.id))
        if active_solos:
            existing_reg = active_solos[0]
        elif active_teams:
            existing_reg = active_teams[0]
        elif withdrawn_in_commit is not None:
            # Row 1 withdrew this shared team reg in this same commit; never spawn a solo reg.
            if d.notes:
                merged_note, merged_len = _join_distinct_notes_checked(
                    [withdrawn_in_commit.notes, d.notes]
                )
                if merged_len > 500:
                    had_trunc = any(w["code"] == "notes_truncated" for w in d.warnings)
                    _maybe_add_notes_truncated_warning([d], merged_len)
                    if not had_trunc:
                        commit_warnings_updated = True
                _save_registration_updates(
                    withdrawn_in_commit,
                    status_target=withdrawn_in_commit.status,
                    status_explicit=False,
                    notes=merged_note,
                    now_iso=now_iso,
                    added=added,
                )
            continue
        else:
            existing_reg = any_solo_reg_by_cat_member.get((cat.id, member.id))
            if existing_reg is None and d.status_target not in ACTIVE_STATUSES:
                existing_reg = any_team_reg_by_cat_member.get((cat.id, member.id))

        if existing_reg is not None:
            prev_status = existing_reg.status
            _save_registration_updates(
                existing_reg,
                status_target=d.status_target,
                status_explicit=d.status_explicit,
                notes=d.notes,
                needs_partner=d.needs_partner if existing_reg.member_id else None,
                requested_partner_name=(
                    d.requested_partner_name if existing_reg.member_id else None
                ),
                now_iso=now_iso,
                added=added,
            )
            if existing_reg.team_id is not None:
                if (
                    prev_status in ACTIVE_STATUSES
                    and existing_reg.status == EventRegistration.Status.WITHDRAWN
                ):
                    _record_team_withdrawal(existing_reg)
            elif (
                prev_status in ACTIVE_STATUSES
                and existing_reg.status == EventRegistration.Status.WITHDRAWN
            ):
                active_solo_regs_by_cat_member[(cat.id, member.id)] = [
                    r for r in active_solos if r.id != existing_reg.id
                ]
            elif existing_reg.status in ACTIVE_STATUSES and not active_solos:
                active_solo_regs_by_cat_member.setdefault((cat.id, member.id), []).append(
                    existing_reg
                )
        else:
            stamps = {"status": now_iso}
            if d.notes:
                stamps["notes"] = now_iso
            created_reg = EventRegistration.objects.create(
                category=cat,
                member=member,
                status=d.status_target,
                notes=d.notes[:500],
                needs_partner=d.needs_partner,
                requested_partner_name=d.requested_partner_name[:150],
                registered_by=actor,
                version=1,
                field_updated_at=stamps,
            )
            added.entries.append(created_reg.id)
            any_solo_reg_by_cat_member[(cat.id, member.id)] = created_reg
            if created_reg.status in ACTIVE_STATUSES:
                active_solo_regs_by_cat_member.setdefault((cat.id, member.id), []).append(
                    created_reg
                )

    _save_titles(valid_drafts, member_by_person, actor_stamp=now_iso)
    return member_by_person, commit_warnings_updated


def commit_festival_registration_import(
    festival: Festival,
    file_obj: Any,
    *,
    actor: MemberProfile | None,
    module_id: UUID | str | None = None,
    on_match: str = "update",
    create_missing_categories: bool = False,
    override_cap: bool = False,
    skip_row_keys: set[str] | None = None,
    mode: str = "import",
) -> dict[str, Any]:
    """Atomically import a registration Excel/CSV upload (strictly additive/update-only)."""
    need_unlocked(actor, festival)
    if mode == "enrich":
        return _commit_enrich_registration_import(
            festival,
            file_obj,
            actor=actor,
            module_id=module_id,
            skip_row_keys=skip_row_keys,
        )
    skip_set = set(skip_row_keys or ())
    with transaction.atomic():
        payload, drafts, missing_categories, _ = _analyze_registration_sheet(
            festival,
            file_obj,
            module_id=module_id,
            on_match=on_match,
            skip_row_keys=skip_set,
        )
        active_drafts = [d for d in drafts if d.row_key not in skip_set]

        locked_rows = [
            d.row_key
            for d in active_drafts
            if any(p["code"] == "activity_live_locked" for p in d.problems)
        ]
        if locked_rows:
            raise RegistrationImportError(
                "activity_live_locked",
                http_status=409,
                row_keys=locked_rows,
            )

        needed_missing_keys = {
            d.missing_category_key
            for d in active_drafts
            if d.missing_category_key and not d.problems
        }
        if needed_missing_keys and not create_missing_categories:
            raise RegistrationImportError(
                "missing_categories_not_confirmed",
                http_status=400,
                count=len(needed_missing_keys),
            )

        cap_rows = [
            d.row_key
            for d in active_drafts
            if not d.problems and any(w["code"] == "cap_exceeded" for w in d.warnings)
        ]
        if cap_rows and not override_cap:
            raise RegistrationImportError(
                "cap_exceeded_not_overridden",
                http_status=400,
                count=len(cap_rows),
            )

        # 1. Create missing categories idempotently.
        created_categories: list[dict[str, str]] = []
        created_cat_by_key: dict[str, EventCategory] = {}
        if needed_missing_keys:
            blocks_needed: set[str] = set()
            for mkey in needed_missing_keys:
                mc = missing_categories[mkey]
                for field_id in ("format_id", "group_id", "age_tier_id"):
                    if mc.get(field_id):
                        blocks_needed.add(mc[field_id])
            blocks_by_id = {
                str(k): v for k, v in CategoryModule.objects.in_bulk(blocks_needed).items()
            }
            modules_by_id = {str(m.id): m for m in ActivityModule.objects.filter(festival=festival)}
            for mkey in sorted(needed_missing_keys):
                mc = missing_categories[mkey]
                activity_mod = modules_by_id[mc["module_id"]]
                fmt_mod = blocks_by_id.get(mc["format_id"] or "")
                grp_mod = blocks_by_id.get(mc["group_id"] or "")
                age_mod = blocks_by_id.get(mc["age_tier_id"] or "")
                sig = build_signature(fmt_mod, grp_mod, age_mod)
                existing_cat = EventCategory.objects.filter(
                    module=activity_mod, module_signature=sig
                ).first()
                if existing_cat is not None:
                    created_cat_by_key[mkey] = existing_cat
                    continue
                cat = EventCategory.objects.create(
                    module=activity_mod,
                    name=mc["proposed_name"][:120],
                    name_hi=mc["proposed_name_hi"][:120],
                    entry_type=(
                        fmt_mod.entry_type
                        if fmt_mod is not None and fmt_mod.entry_type
                        else EventCategory.EntryType.SOLO
                    ),
                    format=default_bracket_format(activity_mod),
                    gender_filter=grp_mod.gender if grp_mod is not None else "",
                    age_min=age_mod.age_min if age_mod is not None else None,
                    age_max=age_mod.age_max if age_mod is not None else None,
                    module_signature=sig,
                    registration_open=True,
                )
                source_mods = [m for m in (fmt_mod, grp_mod, age_mod) if m is not None]
                if source_mods:
                    cat.source_modules.set(source_mods)
                created_cat_by_key[mkey] = cat
                created_categories.append(
                    {"id": str(cat.id), "name": cat.name, "name_hi": cat.name_hi}
                )

        # Attach newly created categories onto drafts.
        valid_drafts = [d for d in active_drafts if not d.problems]
        for d in valid_drafts:
            if d.category is None and d.missing_category_key in created_cat_by_key:
                d.category = created_cat_by_key[d.missing_category_key]

        # 2. People, teams and entries.
        added = AddedByImport()
        added.look(festival)
        _, commit_warnings_updated = save_drafts(
            festival, valid_drafts, actor=actor, on_match=on_match, added=added
        )

        if commit_warnings_updated:
            payload["rows"] = [d.as_row_dict() for d in drafts]
            payload["counts"]["warnings"] = sum(
                len(d.warnings) for d in drafts if d.row_key not in skip_set
            )

        summary_meta = {
            **payload["counts"],
            "created_categories": len(created_categories),
            "override_cap": bool(override_cap),
            "skipped_rows": len(skip_set),
        }
        record(
            actor,
            "festival.registrations_imported",
            "festival",
            festival.pk,
            festival.display_title,
            summary_meta,
        )
        saved_import = added.save(
            festival, actor=actor, file_name=str(getattr(file_obj, "name", "") or "")
        )

        return {
            **payload,
            "saved": True,
            "import_id": saved_import.id if saved_import is not None else None,
            "created_categories": created_categories,
        }


def _append_safe(sheet: Any, row: list[Any]) -> None:
    sheet.append([_safe_excel_cell(v) for v in row])


def _block_label(mod: CategoryModule) -> str:
    return mod.name or mod.name_hi


def _label_for(
    blocks: list[CategoryModule], *, entry_type: str = "", gender: str | None = None
) -> str:
    for block in blocks:
        if entry_type and block.dimension == CategoryModule.Dimension.FORMAT:
            if block.entry_type == entry_type:
                return _block_label(block)
        elif gender is not None and block.dimension == CategoryModule.Dimension.GROUP:
            if (block.gender or "") == gender:
                return _block_label(block)
    return ""


def _examples_from_groups(groups: Any, blocks: list[CategoryModule]) -> list[list[Any]]:
    """Example rows made from this event's own open groups: one for each way of entering."""
    chosen: dict[str, EventCategory] = {}
    games: set[UUID] = set()
    for cat in groups.select_related("module"):
        if not cat.registration_open:
            continue
        if cat.entry_type not in chosen or (
            chosen[cat.entry_type].module_id in games and cat.module_id not in games
        ):
            chosen[cat.entry_type] = cat
            games.add(cat.module_id)
    rows: list[list[Any]] = []
    number = 0
    for entry_type, cat in chosen.items():
        beside = {
            EventCategory.EntryType.DOUBLES: ["Example Partner"],
            EventCategory.EntryType.TEAM: ["Example Team", "Example Team"],
            EventCategory.EntryType.GROUP: ["Example Team", "Example Team"],
        }.get(EventCategory.EntryType(entry_type), ["", ""])
        for partner in beside:
            number += 1
            row = dict.fromkeys(TEMPLATE_REGISTRATION_HEADERS, "") | {
                "Game / Activity": cat.module.display_name,
                "Play Format": _label_for(blocks, entry_type=entry_type),
                "Group": _label_for(blocks, gender=cat.gender_filter or ""),
                "Category": cat.display_name,
                "Player Name": f"Example Player {number}",
                "Player Name (HI)": f"उदाहरण खिलाड़ी {number}",
                "Partner / Team": partner,
                "Village / Unit": "Example Unit",
                "Village / Unit (HI)": "उदाहरण इकाई",
                "Status": "Digitized",
                "Gender": "Female" if cat.gender_filter == MemberProfile.Gender.FEMALE else "Male",
                "Father's / Husband's Name": "Example Father",
                "Mobile No.": "9876543210",
                "Notes": "Delete the example rows",
            }
            rows.append([row[h] for h in TEMPLATE_REGISTRATION_HEADERS])
    return rows


def export_registration_template_xlsx(
    festival: Festival,
    *,
    module_id: UUID | str | None = None,
) -> bytes:
    """Generate a guided 2-sheet .xlsx registration template with live dropdown validations."""
    modules = list(
        ActivityModule.objects.filter(festival=festival).order_by("display_order", "name")
    )
    scoped_mod: ActivityModule | None = None
    if module_id is not None:
        tid = UUID(str(module_id))
        scoped_mod = next((m for m in modules if m.id == tid), None)

    active_blocks = list(
        CategoryModule.objects.filter(active=True).order_by("display_order", "name")
    )
    format_names = [
        _block_label(m) for m in active_blocks if m.dimension == CategoryModule.Dimension.FORMAT
    ]
    group_names = [
        _block_label(m) for m in active_blocks if m.dimension == CategoryModule.Dimension.GROUP
    ]
    age_names = [
        _block_label(m) for m in active_blocks if m.dimension == CategoryModule.Dimension.AGE_TIER
    ]
    activity_names = [m.display_name for m in modules]

    cat_qs = EventCategory.objects.filter(module__festival=festival).order_by(
        "module__display_order", "name"
    )
    if scoped_mod is not None:
        cat_qs = cat_qs.filter(module=scoped_mod)
    category_names = list(dict.fromkeys(c.display_name for c in cat_qs if c.display_name))

    genders = ["Male", "Female", "Other"]
    statuses = ["Digitized", "Checked In", "Withdrawn"]

    book = Workbook()
    sheet = book.active
    sheet.title = ENTRIES_SHEET

    all_headers = list(TEMPLATE_REGISTRATION_HEADERS)
    all_widths = list(TEMPLATE_COLUMN_WIDTHS)
    display_headers = [f"{h} *" if h in REQUIRED_TEMPLATE_HEADERS else h for h in all_headers]
    sheet.append(display_headers)

    required_fill = PatternFill("solid", fgColor="FDE68A")
    optional_fill = PatternFill("solid", fgColor="E2E8F0")
    for idx, cell in enumerate(sheet[1]):
        cell.font = Font(bold=True)
        cell.fill = (
            required_fill if all_headers[idx] in REQUIRED_TEMPLATE_HEADERS else optional_fill
        )
    for idx, width in enumerate(all_widths, start=1):
        sheet.column_dimensions[get_column_letter(idx)].width = width
    sheet.freeze_panes = "A2"

    # Example rows using live festival/library labels (zero hardcoded sport/group names).
    sample_activity = (
        scoped_mod.display_name
        if scoped_mod is not None
        else (activity_names[0] if activity_names else "Sample Activity")
    )
    solo_fmt = next(
        (
            _block_label(m)
            for m in active_blocks
            if m.dimension == CategoryModule.Dimension.FORMAT
            and m.entry_type == EventCategory.EntryType.SOLO
        ),
        format_names[0] if format_names else "Solo",
    )
    doubles_fmt = next(
        (
            _block_label(m)
            for m in active_blocks
            if m.dimension == CategoryModule.Dimension.FORMAT
            and m.entry_type == EventCategory.EntryType.DOUBLES
        ),
        format_names[-1] if format_names else "Doubles",
    )
    group_male = next(
        (
            _block_label(m)
            for m in active_blocks
            if m.dimension == CategoryModule.Dimension.GROUP
            and m.gender == MemberProfile.Gender.MALE
        ),
        group_names[0] if group_names else "",
    )
    group_coed = next(
        (
            _block_label(m)
            for m in active_blocks
            if m.dimension == CategoryModule.Dimension.GROUP and not (m.gender or "")
        ),
        group_names[0] if group_names else "",
    )
    age_default = next(
        (
            _block_label(m)
            for m in active_blocks
            if m.dimension == CategoryModule.Dimension.AGE_TIER and m.is_default_neutral
        ),
        age_names[0] if age_names else "",
    )
    examples = [
        # 1. Singles row (bilingual EN + HI example)
        [
            sample_activity,
            solo_fmt,
            group_male,
            age_default,
            "",
            "Example Player 1",
            "उदाहरण खिलाड़ी 1",
            "",
            "Example Unit",
            "उदाहरण इकाई",
            "Digitized",
            "Male",
            28,
            "1998-05-12",
            "Example Father",
            "9876543210",
            "Example District",
            "",
            "Optional staff note",
        ],
        # 2. Paired Doubles row
        [
            sample_activity,
            doubles_fmt,
            group_coed,
            age_default,
            "",
            "Example Player 2",
            "",
            "Example Player 3",
            "Example Unit",
            "",
            "Digitized",
            "Female",
            "",
            "",
            "",
            "9876543210",
            "",
            "",
            "Shared family phone example",
        ],
        # 3. Unpaired Doubles row
        [
            sample_activity,
            doubles_fmt,
            group_male,
            age_default,
            "",
            "Example Player 4",
            "",
            "Looking for a partner",
            "Example Unit",
            "",
            "Digitized",
            "",
            "60+",
            "",
            "",
            "",
            "",
            "",
            "",
        ],
        # 4. Minimal-info row (all personal fields blank)
        [
            sample_activity,
            solo_fmt,
            group_coed,
            "",
            "",
            "Example Player 5",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
        ],
    ]
    for row in _examples_from_groups(cat_qs, active_blocks) or examples:
        _append_safe(sheet, row)

    # Sheet 2: Reference lists for Excel dropdown validation + concise bilingual guide.
    ref = book.create_sheet("Reference")
    ref_headers = [
        "Activities",
        "Play Formats",
        "Groups",
        "Age Tiers",
        "Existing Categories",
        "Genders",
        "Statuses",
    ]
    ref.append(ref_headers)
    _style_header(ref, [26, 18, 18, 18, 30, 14, 16])

    columns_data = [
        activity_names,
        format_names,
        group_names,
        age_names,
        category_names,
        genders,
        statuses,
    ]
    max_len = max((len(col) for col in columns_data), default=0)
    for row_idx in range(max_len):
        _append_safe(
            ref,
            [col[row_idx] if row_idx < len(col) else "" for col in columns_data],
        )

    # Leave a blank row below dropdown values so validations remain strictly bounded.
    guide_start_row = max_len + 3
    ref.cell(guide_start_row, 1, "Bilingual Import Guide (EN)").font = Font(bold=True)
    ref.cell(guide_start_row, 2, "द्विभाषी अपलोड निर्देश (HI)").font = Font(bold=True)
    bilingual_notes = [
        (
            "Fill Player Name (HI) and Village / Unit (HI) optionally; "
            "English-only, Hindi-only, or combined EN+HI rows all work.",
            "Player Name (HI) और Village / Unit (HI) वैकल्पिक हैं; "
            "केवल अंग्रेज़ी, केवल हिंदी, या दोनों भाषाओं की पंक्तियाँ मान्य हैं।",
        ),
        (
            "To add missing translations without duplicates, download the Translation Sheet "
            "(mode=translation), fill blanks, and upload with Update bilingual translations "
            "(mode=enrich).",
            "डुप्लीकेट के बिना अनुवाद जोड़ने के लिए अनुवाद शीट (mode=translation) "
            "डाउनलोड करें, खाली नाम भरें, और द्विभाषी अनुवाद अपडेट (mode=enrich) से अपलोड करें।",
        ),
        (
            "Do not include Aadhaar, PAN, or Passport numbers. "
            "Mobile No., DOB, and Notes stay staff-only.",
            "आधार, पैन या पासपोर्ट नंबर न डालें। मोबाइल नं., जन्म तिथि और नोट्स केवल स्टाफ के लिए रहते हैं।",
        ),
    ]
    for offset_idx, (en_note, hi_note) in enumerate(bilingual_notes, start=1):
        ref.cell(guide_start_row + offset_idx, 1, _safe_excel_cell(en_note))
        ref.cell(guide_start_row + offset_idx, 2, _safe_excel_cell(hi_note))

    # Spec 033 FR-019: which groups belong to which game, ready to copy into the first sheet.
    groups_sheet = book.create_sheet("Games and groups")
    groups_sheet.append(["Game / Activity", "Category", "Play Format", "Group"])
    _style_header(groups_sheet, [26, 30, 16, 14])
    for cat in cat_qs.select_related("module"):
        if cat.registration_open:
            _append_safe(
                groups_sheet,
                [
                    cat.module.display_name,
                    cat.display_name,
                    _label_for(active_blocks, entry_type=cat.entry_type),
                    _label_for(active_blocks, gender=cat.gender_filter or ""),
                ],
            )

    validation_map = [
        ("A", "A", len(activity_names)),  # Game / Activity *
        ("B", "B", len(format_names)),  # Play Format *
        ("C", "C", len(group_names)),  # Group
        ("D", "D", len(age_names)),  # Age Tier
        ("K", "G", len(statuses)),  # Status
        ("L", "F", len(genders)),  # Gender
    ]
    for target_col, ref_col, count in validation_map:
        if count <= 0:
            continue
        dv = DataValidation(
            type="list",
            formula1=f"=Reference!${ref_col}$2:${ref_col}${count + 1}",
            allow_blank=True,
        )
        sheet.add_data_validation(dv)
        dv.add(f"{target_col}2:{target_col}500")

    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _warn_team_sheet_shape(drafts: list[Any]) -> None:
    """Spec 031: one name in two teams of the same group, and teams shorter than a side."""
    teams: dict[tuple[str, str], list[Any]] = {}
    for d in drafts:
        if d.problems or not d.is_team_entry or d.split_from is not None:
            continue
        group_key = str(d.category.pk) if d.category is not None else (d.missing_category_key or "")
        team_key = normalize_text_key(d.team_name or d.team_name_hi)
        if not group_key or not team_key:
            continue
        teams.setdefault((group_key, team_key), []).append(d)
    by_name: dict[tuple[str, str], set[str]] = {}
    for (group_key, team_key), rows in teams.items():
        for d in rows:
            nk = normalize_text_key(d.player_name or d.player_name_hi)
            if nk:
                by_name.setdefault((group_key, nk), set()).add(team_key)
    names_of = {key: rows[0].team_name or rows[0].team_name_hi for key, rows in teams.items()}
    for (group_key, team_key), rows in teams.items():
        for d in rows:
            nk = normalize_text_key(d.player_name or d.player_name_hi)
            others = sorted(by_name.get((group_key, nk), set()) - {team_key})
            if not others:
                continue
            other_names = ", ".join(names_of[(group_key, o)] for o in others)[:120]
            d.warnings.append(
                {
                    "code": "player_in_two_teams",
                    "detail": f"{d.player_name} is also listed in {other_names}.",
                    "meta": {"other_teams": other_names},
                }
            )
        module = rows[0].activity
        config = (module.template_config or {}) if module is not None else {}
        cat = rows[0].category
        side = (cat.playing if cat is not None and cat.playing else None) or config.get(
            "players_per_team"
        )
        try:
            side = int(side) if side else 0
        except (TypeError, ValueError):
            side = 0
        if side and len(rows) < side:
            rows[0].warnings.append(
                {
                    "code": "team_short",
                    "detail": (
                        f"{names_of[(group_key, team_key)]} has {len(rows)} of {side} players; "
                        "players can be added later."
                    ),
                    "meta": {"count": len(rows), "side": side},
                }
            )


def held_rows_xlsx(file_obj: Any, reasons: dict[int, str]) -> bytes:
    """Spec 033 FR-023: only the rows that were left out, as uploaded, with the reason beside each.

    The sheet can be corrected and uploaded again; the ``Reason`` column is ignored then.
    """
    lines = _read_uploaded_lines(*_extract_upload(file_obj))
    book = Workbook()
    sheet = book.active
    sheet.title = ENTRIES_SHEET
    width = max(len(x.cells) for x in lines)
    for line in lines:
        if line is not lines[0] and line.no not in reasons:
            continue
        extra = "Reason" if line is lines[0] else reasons[line.no][:300]
        _append_safe(sheet, [*line.cells, *[""] * (width - len(line.cells)), extra])
    _style_header(sheet, [20] * width + [50])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
