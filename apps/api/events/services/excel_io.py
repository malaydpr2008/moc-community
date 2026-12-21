"""Spec 024: Excel export helpers for registrations (Wave 1)."""

from __future__ import annotations

import io
import math
import re
from datetime import UTC, date, datetime
from typing import Any

from django.db import transaction
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from accounts.models import MemberProfile
from accounts.services.member_import import (
    _FORMULA_PREFIXES,
)
from accounts.services.member_import import (
    _key as normalize_text_key,
)
from core.history import record
from events.models import (
    BracketTemplate,
    Draw,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
)
from events.services import draws

PUBLIC_REGISTRATION_HEADERS = [
    "Activity",
    "Group",
    "Display Name",
    "Village / Unit",
    "Entry Type",
    "Partner / Team",
    "Status",
]
PUBLIC_COLUMN_WIDTHS = [22, 24, 26, 22, 14, 28, 16]

STAFF_EXTRA_HEADERS = [
    "Father's / Husband's Name",
    "District",
    "Gender",
    "Date of Birth",
    "Approx Age",
    "Phone",
    "Email",
    "Requested Partner",
]
STAFF_EXTRA_WIDTHS = [26, 20, 12, 14, 12, 18, 28, 24]

VALID_EXPORT_MODES = ("public", "staff")

BRACKET_HEADERS = [
    "Round",
    "Round #",
    "Match #",
    "Stage",
    "Group",
    "Side A",
    "Side B",
    "Status",
    "Winner",
    "Score Summary",
]
BRACKET_WIDTHS = [20, 10, 10, 12, 10, 26, 26, 14, 24, 22]
MAX_BRACKET_BYTES = 2 * 1024 * 1024
PLACEHOLDER_TOKENS = {"tbd", "tba", "-", ""}
HEADER_ALIASES: dict[str, set[str]] = {
    "round_num": {"round #", "round number", "round no", "round no."},
    "match_num": {"match #", "match number", "match no", "match no."},
    "stage": {"stage"},
    "group": {"group", "pool"},
    "status": {"status"},
    "side_a": {
        "side a",
        "entry a",
        "player a",
        "team a",
        "entry",
        "name",
        "participant",
        "competitor",
    },
    "side_b": {"side b", "entry b", "player b", "team b"},
}


def _safe_excel_cell(value: Any) -> Any:
    """Neutralize formula-leading strings so Excel never evaluates untrusted text as formulas."""
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return f"'{value}"
    return value


def _append_safe_row(sheet: Any, row: list[Any]) -> None:
    sheet.append([_safe_excel_cell(v) for v in row])


def _parse_group_letter(raw: str) -> str:
    cleaned = re.sub(r"^\s*(?:group|pool)\b[\s:.\-–—]*", "", raw or "", flags=re.IGNORECASE)
    return cleaned.strip().upper()


def _aligned_crossover(groups: int, advance: int) -> list[list[str]]:
    """Build knockout crossover pairs aligned to ``groups`` (including non-power-of-2 counts)."""
    if groups < 2 or advance < 1:
        return []
    codes = [f"{draws.LETTERS[g]}{rank}" for rank in range(1, advance + 1) for g in range(groups)]
    ko_places = max(2, 2 ** math.ceil(math.log2(max(len(codes), 2))))
    if len(codes) == ko_places and (groups & (groups - 1)) == 0:
        from events.services.bracket_templates import make_crossover

        return make_crossover(groups, advance)
    padded = [*codes, *([draws.BYE] * (ko_places - len(codes)))]
    order = draws.standard_seed_order(ko_places)
    pairs = [[padded[order[i] - 1], padded[order[i + 1] - 1]] for i in range(0, ko_places, 2)]

    def _same_group(pair: list[str]) -> bool:
        return pair[0] != draws.BYE and pair[1] != draws.BYE and pair[0][:1] == pair[1][:1]

    def _sibling_conflicts(idx_a: int, pair_a: list[str], idx_b: int, pair_b: list[str]) -> int:
        conflicts = 0
        for idx, pair in ((idx_a, pair_a), (idx_b, pair_b)):
            sib_idx = idx ^ 1
            if sib_idx >= len(pairs):
                continue
            sib = (
                pairs[sib_idx]
                if sib_idx not in (idx_a, idx_b)
                else (pair_b if sib_idx == idx_b else pair_a)
            )
            sib_groups = {c[:1] for c in sib if c != draws.BYE}
            conflicts += sum(1 for c in pair if c != draws.BYE and c[:1] in sib_groups)
        return conflicts

    # Repair any same-group R1 clash (e.g. 3 groups, advance 2 -> C1 vs C2) without BYE vs BYE.
    for i in range(len(pairs)):
        if not _same_group(pairs[i]):
            continue
        best: tuple[int, int, int, list[str], list[str]] | None = None
        for prefer_real in (True, False):
            for j in range(len(pairs)):
                if j == i:
                    continue
                has_bye = draws.BYE in pairs[j]
                if prefer_real and has_bye:
                    continue
                if not prefer_real and not has_bye:
                    continue
                for slot_j in (0, 1):
                    if pairs[j][slot_j] == draws.BYE:
                        continue
                    cand_i = [pairs[i][0], pairs[j][slot_j]]
                    cand_j = (
                        [pairs[i][1], pairs[j][1]] if slot_j == 0 else [pairs[j][0], pairs[i][1]]
                    )
                    if _same_group(cand_i) or _same_group(cand_j):
                        continue
                    if cand_i[0] == draws.BYE and cand_i[1] == draws.BYE:
                        continue
                    if cand_j[0] == draws.BYE and cand_j[1] == draws.BYE:
                        continue
                    score = _sibling_conflicts(i, cand_i, j, cand_j)
                    candidate = (score, j, slot_j, cand_i, cand_j)
                    if best is None or candidate[:3] < best[:3]:
                        best = candidate
            if best is not None:
                _, j, _, cand_i, cand_j = best
                pairs[i] = cand_i
                pairs[j] = cand_j
                break

    return pairs


class ExcelImportError(Exception):
    """Domain error raised when bracket Excel import cannot be read or committed."""

    def __init__(self, code: str, *, http_status: int = 400, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status
        self.params = params

    def to_payload(self) -> dict[str, Any]:
        return {"code": self.code, "detail": self.code, **self.params}


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _sanitize_sheet_title(raw: str, used: set[str]) -> str:
    cleaned = re.sub(r"[:\\/?*\[\]]", " ", raw or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip().strip("'").strip() or "Bracket"
    candidate = cleaned[:31].rstrip().strip("'") or "Bracket"
    counter = 2
    while candidate.lower() in used:
        suffix = f" {counter}"
        base = cleaned[: 31 - len(suffix)].rstrip().strip("'") or "Bracket"
        candidate = f"{base}{suffix}"
        counter += 1
    used.add(candidate.lower())
    return candidate


def _match_score_summary(match: Match) -> str:
    payload = match.score_payload or {}
    if payload.get("bye"):
        return "BYE"
    if payload.get("summary"):
        return str(payload["summary"])
    sets = payload.get("sets")
    if isinstance(sets, list) and sets:
        parts = []
        for s in sets:
            if isinstance(s, dict) and "a" in s and "b" in s:
                parts.append(f"{s['a']}-{s['b']}")
        if parts:
            return ", ".join(parts)
    if "score_a" in payload and "score_b" in payload:
        return f"{payload['score_a']}-{payload['score_b']}"
    return ""


def _slot_display_label(slot: Any, reg_map: dict[str, EventRegistration]) -> str:
    if slot in (None, ""):
        return ""
    text = str(slot)
    if text == draws.BYE:
        return "BYE"
    reg = reg_map.get(text)
    return reg.display_name if reg is not None else ""


def _populate_bracket_sheet(sheet: Any, category: EventCategory) -> None:
    sheet.append(BRACKET_HEADERS)
    _style_header(sheet, BRACKET_WIDTHS)

    matches = list(
        Match.objects.filter(category=category)
        .select_related(
            "side_a_registration__member",
            "side_a_registration__team",
            "side_b_registration__member",
            "side_b_registration__team",
            "winner_registration__member",
            "winner_registration__team",
        )
        .order_by("round_number", "bracket_position", "created_at")
    )
    if matches:
        for idx, match in enumerate(matches, start=1):
            winner = (
                match.winner_registration.display_name
                if match.winner_registration is not None
                else ""
            )
            _append_safe_row(
                sheet,
                [
                    match.round_label,
                    match.round_number,
                    match.bracket_position or idx,
                    match.stage,
                    match.group_label,
                    match.side_a_name,
                    match.side_b_name,
                    match.get_status_display(),
                    winner,
                    _match_score_summary(match),
                ],
            )
        return

    draw = Draw.objects.filter(category=category).first()
    if draw is None:
        return

    reg_map = {str(r.pk): r for r in draws.active_entries(category)}
    slots = list(draw.slots or [])
    if draw.kind == BracketTemplate.Kind.KNOCKOUT:
        for idx in range(0, len(slots), 2):
            a = _slot_display_label(slots[idx], reg_map)
            b = _slot_display_label(slots[idx + 1] if idx + 1 < len(slots) else None, reg_map)
            _append_safe_row(
                sheet, ["Round 1", 1, idx // 2 + 1, "KNOCKOUT", "", a, b, "Draft", "", ""]
            )
    elif draw.kind == BracketTemplate.Kind.GROUPS_KNOCKOUT:
        groups = int((draw.structure or {}).get("groups") or 2)
        size = max(1, (draw.places or len(slots)) // groups)
        for g in range(groups):
            letter = draws.LETTERS[g]
            group_slots = slots[g * size : (g + 1) * size]
            for pos, slot in enumerate(group_slots, start=1):
                _append_safe_row(
                    sheet,
                    [
                        f"Group {letter}",
                        1,
                        pos,
                        "GROUP",
                        letter,
                        _slot_display_label(slot, reg_map),
                        "",
                        "Draft",
                        "",
                        "",
                    ],
                )
    else:
        for pos, slot in enumerate(slots, start=1):
            _append_safe_row(
                sheet,
                [
                    "League",
                    1,
                    pos,
                    "LEAGUE",
                    "",
                    _slot_display_label(slot, reg_map),
                    "",
                    "Draft",
                    "",
                    "",
                ],
            )


def export_brackets_xlsx(
    festival: Festival,
    *,
    category_id: Any = None,
) -> bytes:
    """Export single-category or multi-sheet event brackets to ``.xlsx`` (strictly zero PII)."""
    qs = (
        EventCategory.objects.filter(module__festival=festival)
        .select_related("module")
        .order_by("module__display_order", "module__name", "created_at", "name")
    )
    if category_id is not None:
        qs = qs.filter(id=category_id)
    categories = list(qs)

    book = Workbook()
    if not categories:
        sheet = book.active
        sheet.title = "Brackets"
        sheet.append(BRACKET_HEADERS)
        _style_header(sheet, BRACKET_WIDTHS)
    else:
        used_titles: set[str] = set()
        for idx, cat in enumerate(categories):
            raw_title = (
                cat.display_name
                if len(categories) == 1
                else f"{cat.module.display_name} - {cat.display_name}"
            )
            title = _sanitize_sheet_title(raw_title, used_titles)
            sheet = book.active if idx == 0 else book.create_sheet()
            sheet.title = title
            _populate_bracket_sheet(sheet, cat)

    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def export_draw_template_xlsx(category: EventCategory) -> bytes:
    """Generate a draw import template with a ``Bracket`` sheet and ``Registered Entries`` sheet."""
    entries = draws.active_entries(category)
    draw = Draw.objects.filter(category=category).first()
    book = Workbook()
    sheet = book.active
    sheet.title = "Bracket"
    _populate_bracket_sheet(sheet, category)

    if sheet.max_row == 1:
        kind = draw.kind if draw is not None else _infer_kind(category)
        if kind == BracketTemplate.Kind.KNOCKOUT:
            match_count = max(1, math.ceil(max(len(entries), 2) / 2))
            for idx in range(1, match_count + 1):
                sheet.append(["Round 1", 1, idx, "KNOCKOUT", "", "", "", "Draft", "", ""])
        elif kind == BracketTemplate.Kind.GROUPS_KNOCKOUT:
            groups = 2
            per_group = max(2, math.ceil(max(len(entries), 4) / groups))
            for g in range(groups):
                letter = draws.LETTERS[g]
                for idx in range(1, per_group + 1):
                    sheet.append(
                        [f"Group {letter}", 1, idx, "GROUP", letter, "", "", "Draft", "", ""]
                    )
        else:
            for idx in range(1, max(len(entries), 2) + 1):
                sheet.append(["League", 1, idx, "LEAGUE", "", "", "", "Draft", "", ""])

    ref = book.create_sheet("Registered Entries")
    ref.append(["Display Name", "Village / Unit", "Entry Type", "Seed"])
    _style_header(ref, [28, 22, 14, 10])
    entry_type_label = category.get_entry_type_display()
    for reg in entries:
        if reg.member is not None:
            village = reg.member.village_unit
        elif reg.team is not None:
            village = _team_village_summary(list(reg.team.members.select_related("member")))
        else:
            village = ""
        _append_safe_row(ref, [reg.display_name, village, entry_type_label, reg.seed_number or ""])

    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _infer_kind(category: EventCategory) -> str:
    if category.format == EventCategory.Format.ROUND_ROBIN:
        return BracketTemplate.Kind.LEAGUE
    if category.format == EventCategory.Format.GROUPS_KNOCKOUT:
        return BracketTemplate.Kind.GROUPS_KNOCKOUT
    return BracketTemplate.Kind.KNOCKOUT


def _read_bracket_rows(file_obj: Any) -> list[list[Any]]:
    if isinstance(file_obj, (bytes, bytearray)):
        content = bytes(file_obj)
    else:
        content = file_obj.read()
    if not content:
        raise ExcelImportError("invalid_bracket_sheet", http_status=400, reason="empty")
    if len(content) > MAX_BRACKET_BYTES:
        raise ExcelImportError("invalid_bracket_sheet", http_status=400, reason="too_big")
    try:
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise ExcelImportError(
            "invalid_bracket_sheet", http_status=400, reason="unreadable"
        ) from exc
    try:
        sheet = book["Bracket"] if "Bracket" in book.sheetnames else book.worksheets[0]
        return [list(r) for r in sheet.iter_rows(values_only=True)]
    finally:
        book.close()


def _map_bracket_columns(header: list[Any]) -> dict[str, int]:
    columns: dict[str, int] = {}
    for idx, cell in enumerate(header):
        key = normalize_text_key(cell)
        if not key:
            continue
        for field_name, aliases in HEADER_ALIASES.items():
            if field_name in columns:
                continue
            if key in aliases:
                columns[field_name] = idx
                break
    return columns


def _cell_text(row: list[Any], idx: int | None) -> str:
    if idx is None or idx >= len(row) or row[idx] is None:
        return ""
    return str(row[idx]).strip()


def _cell_int(row: list[Any], idx: int | None) -> int | None:
    text = _cell_text(row, idx)
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def _resolve_entry_name(
    raw_name: str,
    row_num: int,
    by_name: dict[str, list[EventRegistration]],
    unpaired_keys: set[str],
    errors: list[dict[str, Any]],
) -> tuple[str | None, EventRegistration | None]:
    """Return ``(slot_value, registration)`` or ``(None, None)`` on blank/error."""
    key = normalize_text_key(raw_name)
    if key in PLACEHOLDER_TOKENS:
        return None, None
    if key == "bye":
        return draws.BYE, None
    matches = by_name.get(key)
    if matches:
        if len(matches) > 1:
            errors.append({"row": row_num, "code": "ambiguous_entry", "value": raw_name})
            return None, None
        return str(matches[0].pk), matches[0]
    if key in unpaired_keys:
        errors.append({"row": row_num, "code": "unpaired_entry", "value": raw_name})
    else:
        errors.append({"row": row_num, "code": "unknown_entry", "value": raw_name})
    return None, None


def _parse_draw_sheet(
    category: EventCategory,
    file_obj: Any,
    *,
    draw: Draw | None = None,
) -> tuple[dict[str, Any], list[Any], int]:
    """Parse and validate a bracket ``.xlsx`` sheet -> ``(public_preview, slots, groups)``."""
    current_draw = draw if draw is not None else Draw.objects.filter(category=category).first()
    kind = current_draw.kind if current_draw is not None else _infer_kind(category)
    is_locked = current_draw is not None and current_draw.state == Draw.State.LOCKED
    has_started = (
        Match.objects.filter(category=category, status__in=draws.STARTED)
        .exclude(score_payload__has_key="bye")
        .exists()
    )
    entries = draws.active_entries(category)
    unpaired_keys = {
        normalize_text_key(r.display_name)
        for r in EventRegistration.objects.filter(
            category=category, status__in=draws.ACTIVE, needs_partner=True
        ).select_related("member", "team")
    }
    by_name: dict[str, list[EventRegistration]] = {}
    for reg in entries:
        by_name.setdefault(normalize_text_key(reg.display_name), []).append(reg)

    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    pairings: list[dict[str, Any]] = []
    slots: list[Any] = []
    placed_ids: set[str] = set()
    groups_count = 0

    if category.module.template_type in draws.NO_BRACKET_TEMPLATES:
        errors.append({"row": 0, "code": "no_bracket", "value": category.module.template_type})
        return (
            {
                "category_id": category.id,
                "kind": kind,
                "is_locked": is_locked,
                "has_started_matches": has_started,
                "places": 0,
                "pairings": [],
                "errors": errors,
                "warnings": warnings,
                "can_commit": False,
            },
            [],
            0,
        )

    all_rows = _read_bracket_rows(file_obj)
    non_empty = [
        (idx, r) for idx, r in enumerate(all_rows, start=1) if any(c not in (None, "") for c in r)
    ]
    if not non_empty:
        errors.append({"row": 0, "code": "empty_sheet", "value": ""})
        return (
            {
                "category_id": category.id,
                "kind": kind,
                "is_locked": is_locked,
                "has_started_matches": has_started,
                "places": 0,
                "pairings": [],
                "errors": errors,
                "warnings": warnings,
                "can_commit": False,
            },
            [],
            0,
        )

    _, header = non_empty[0]
    body = non_empty[1:]
    cols = _map_bracket_columns(header)
    if "side_a" not in cols:
        errors.append({"row": 1, "code": "missing_columns", "value": "Side A"})
        return (
            {
                "category_id": category.id,
                "kind": kind,
                "is_locked": is_locked,
                "has_started_matches": has_started,
                "places": 0,
                "pairings": [],
                "errors": errors,
                "warnings": warnings,
                "can_commit": False,
            },
            [],
            0,
        )

    if kind == BracketTemplate.Kind.KNOCKOUT:
        r1_rows: list[tuple[int, int, list[Any]]] = []
        for fallback_idx, (row_num, row) in enumerate(body, start=1):
            round_num = _cell_int(row, cols.get("round_num"))
            stage_val = _cell_text(row, cols.get("stage")).upper()
            if round_num is not None and round_num != 1:
                continue
            if stage_val in ("THIRD", "GROUP"):
                continue
            match_num = _cell_int(row, cols.get("match_num")) or fallback_idx
            r1_rows.append((match_num, row_num, row))
        r1_rows.sort(key=lambda item: (item[0], item[1]))

        if not r1_rows:
            errors.append({"row": 0, "code": "empty_sheet", "value": ""})

        seen_regs: set[str] = set()
        for idx, (match_num, row_num, row) in enumerate(r1_rows, start=1):
            raw_a = _cell_text(row, cols.get("side_a"))
            raw_b = _cell_text(row, cols.get("side_b"))
            slot_a, reg_a = _resolve_entry_name(raw_a, row_num, by_name, unpaired_keys, errors)
            slot_b, reg_b = _resolve_entry_name(raw_b, row_num, by_name, unpaired_keys, errors)

            if slot_a == draws.BYE and slot_b == draws.BYE:
                errors.append({"row": row_num, "code": "two_byes", "value": str(match_num)})
            for reg_obj, raw_val in ((reg_a, raw_a), (reg_b, raw_b)):
                if reg_obj is not None:
                    rid = str(reg_obj.pk)
                    if rid in seen_regs:
                        errors.append({"row": row_num, "code": "duplicate_entry", "value": raw_val})
                    else:
                        seen_regs.add(rid)
                        placed_ids.add(rid)

            slots.extend([slot_a, slot_b])
            pairings.append(
                {
                    "match_number": match_num or idx,
                    "group": "",
                    "side_a": raw_a if slot_a != draws.BYE else "BYE",
                    "side_a_registration_id": reg_a.id if reg_a is not None else None,
                    "side_b": raw_b if slot_b != draws.BYE else "BYE",
                    "side_b_registration_id": reg_b.id if reg_b is not None else None,
                }
            )

        places = max(2, 2 ** math.ceil(math.log2(max(len(slots), 2)))) if slots else 0
        if slots and len(slots) < places:
            padded: list[Any] = []
            pairs_to_split = (places - len(slots)) // 2
            for i in range(0, len(slots), 2):
                a, b = slots[i], slots[i + 1]
                if pairs_to_split > 0 and a not in (None, draws.BYE) and b not in (None, draws.BYE):
                    padded.extend([a, draws.BYE, b, draws.BYE])
                    pairs_to_split -= 1
                else:
                    padded.extend([a, b])
            if len(padded) < places:
                # Fewer splittable full pairs than needed: avoid [None, None] and report two_byes.
                while len(padded) < places:
                    padded.extend([draws.BYE, draws.BYE])
                    errors.append({"row": 0, "code": "two_byes", "value": str(len(padded) // 2)})
            else:
                warnings.append({"row": 0, "code": "padded_to_power_of_two", "places": places})
            slots = padded

    elif kind == BracketTemplate.Kind.GROUPS_KNOCKOUT:
        group_entries: dict[str, list[str]] = {}
        seen_group_of_reg: dict[str, str] = {}
        for row_num, row in body:
            stage_val = _cell_text(row, cols.get("stage")).upper()
            raw_group = _cell_text(row, cols.get("group"))
            if stage_val in ("KNOCKOUT", "THIRD"):
                continue
            status_val = _cell_text(row, cols.get("status")).lower()
            row_has_side_b = (
                "side_b" in cols
                and normalize_text_key(_cell_text(row, cols["side_b"])) not in PLACEHOLDER_TOKENS
            )
            is_fixture_row = row_has_side_b and status_val != "draft"
            has_any_entry = any(
                normalize_text_key(_cell_text(row, cols[c])) not in PLACEHOLDER_TOKENS
                for c in ("side_a", "side_b")
                if c in cols
            )
            if not raw_group:
                if stage_val == "GROUP" or has_any_entry:
                    errors.append({"row": row_num, "code": "invalid_group", "value": raw_group})
                continue
            letter = _parse_group_letter(raw_group)
            if len(letter) != 1 or letter not in draws.LETTERS:
                errors.append({"row": row_num, "code": "invalid_group", "value": raw_group})
                continue
            bucket = group_entries.setdefault(letter, [])
            for col_name in ("side_a", "side_b"):
                if col_name not in cols:
                    continue
                raw_name = _cell_text(row, cols[col_name])
                if normalize_text_key(raw_name) in PLACEHOLDER_TOKENS:
                    continue
                slot, reg_obj = _resolve_entry_name(
                    raw_name, row_num, by_name, unpaired_keys, errors
                )
                if slot == draws.BYE:
                    errors.append({"row": row_num, "code": "bye_only_knockout", "value": raw_name})
                    continue
                if reg_obj is None:
                    continue
                rid = str(reg_obj.pk)
                prev_group = seen_group_of_reg.get(rid)
                if prev_group is not None and prev_group != letter:
                    errors.append({"row": row_num, "code": "duplicate_entry", "value": raw_name})
                    continue
                if rid in bucket:
                    if not is_fixture_row:
                        errors.append(
                            {"row": row_num, "code": "duplicate_entry", "value": raw_name}
                        )
                    continue
                bucket.append(rid)
                seen_group_of_reg[rid] = letter
                placed_ids.add(rid)
                pairings.append(
                    {
                        "match_number": len(bucket),
                        "group": letter,
                        "side_a": reg_obj.display_name,
                        "side_a_registration_id": reg_obj.id,
                        "side_b": "",
                        "side_b_registration_id": None,
                    }
                )

        if not group_entries or not placed_ids:
            if not errors:
                errors.append({"row": 0, "code": "empty_sheet", "value": ""})
            places = 0
        else:
            existing_groups = (
                int((current_draw.structure or {}).get("groups") or 0)
                if current_draw is not None
                else 0
            )
            max_letter_idx = max(draws.LETTERS.index(k) + 1 for k in group_entries)
            groups_count = max(existing_groups, max_letter_idx, 2)
            max_bucket = max(len(v) for v in group_entries.values())
            existing_size = (
                draws.group_size(current_draw)
                if current_draw is not None and current_draw.places
                else 0
            )
            g_size = max(max_bucket, existing_size, 1)
            for g in range(groups_count):
                letter = draws.LETTERS[g]
                ids = group_entries.get(letter, [])
                slots.extend(ids)
                if len(ids) < g_size:
                    slots.extend([None] * (g_size - len(ids)))
            places = groups_count * g_size

    else:  # LEAGUE
        single_entry_mode = "side_b" not in cols
        seen_regs: set[str] = set()
        ordered_regs: list[EventRegistration] = []
        for row_num, row in body:
            status_val = _cell_text(row, cols.get("status")).lower()
            row_has_side_b = (
                not single_entry_mode
                and normalize_text_key(_cell_text(row, cols["side_b"])) not in PLACEHOLDER_TOKENS
            )
            is_fixture_row = row_has_side_b and status_val != "draft"
            col_names = ("side_a",) if single_entry_mode else ("side_a", "side_b")
            for col_name in col_names:
                raw_name = _cell_text(row, cols[col_name])
                if normalize_text_key(raw_name) in PLACEHOLDER_TOKENS:
                    continue
                slot, reg_obj = _resolve_entry_name(
                    raw_name, row_num, by_name, unpaired_keys, errors
                )
                if slot == draws.BYE:
                    errors.append({"row": row_num, "code": "bye_only_knockout", "value": raw_name})
                    continue
                if reg_obj is None:
                    continue
                rid = str(reg_obj.pk)
                if rid in seen_regs:
                    if not is_fixture_row:
                        errors.append(
                            {"row": row_num, "code": "duplicate_entry", "value": raw_name}
                        )
                    continue
                seen_regs.add(rid)
                placed_ids.add(rid)
                ordered_regs.append(reg_obj)
                pairings.append(
                    {
                        "match_number": len(ordered_regs),
                        "group": "",
                        "side_a": reg_obj.display_name,
                        "side_a_registration_id": reg_obj.id,
                        "side_b": "",
                        "side_b_registration_id": None,
                    }
                )
        if not ordered_regs and not errors:
            errors.append({"row": 0, "code": "empty_sheet", "value": ""})
        slots = [str(r.pk) for r in ordered_regs]
        places = len(slots)

    unplaced = [r.display_name for r in entries if str(r.pk) not in placed_ids]
    if unplaced:
        warnings.append({"row": 0, "code": "unplaced_registered_entries", "names": unplaced})

    can_commit = (not errors) and (not is_locked) and (not has_started)
    return (
        {
            "category_id": category.id,
            "kind": kind,
            "is_locked": is_locked,
            "has_started_matches": has_started,
            "places": places,
            "pairings": pairings,
            "errors": errors,
            "warnings": warnings,
            "can_commit": can_commit,
        },
        slots,
        groups_count,
    )


def preview_draw_import(category: EventCategory, file_obj: Any) -> dict[str, Any]:
    """Validate an uploaded bracket ``.xlsx`` workbook without modifying the database."""
    preview, _, _ = _parse_draw_sheet(category, file_obj)
    return preview


def commit_draw_import(
    category: EventCategory,
    file_obj: Any,
    *,
    actor: MemberProfile | None,
    lock_draw: bool = False,
) -> Draw:
    """Atomically re-validate and persist an uploaded bracket ``.xlsx`` workbook into ``Draw``."""
    with transaction.atomic():
        draw = Draw.objects.select_for_update().filter(category=category).first()
        has_started = (
            Match.objects.filter(category=category, status__in=draws.STARTED)
            .exclude(score_payload__has_key="bye")
            .exists()
        )
        if (draw is not None and draw.state == Draw.State.LOCKED) or has_started:
            raise ExcelImportError("draw_locked", http_status=409)

        preview, slots, groups_count = _parse_draw_sheet(category, file_obj, draw=draw)
        if preview["errors"]:
            raise ExcelImportError(
                "invalid_bracket_sheet",
                http_status=400,
                errors=preview["errors"],
            )

        kind = preview["kind"]
        places = preview["places"]
        if draw is None:
            template = (
                BracketTemplate.objects.filter(kind=kind, active=True)
                .order_by("-is_starter", "display_order")
                .first()
            )
            structure = dict(template.structure or {}) if template is not None else {}
            if kind == BracketTemplate.Kind.GROUPS_KNOCKOUT:
                prev_groups = int(structure.get("groups") or 0)
                target_groups = max(groups_count, 2)
                structure["groups"] = target_groups
                advance = int(structure.setdefault("advance", 2))
                if not structure.get("crossover") or prev_groups != target_groups:
                    structure["crossover"] = _aligned_crossover(target_groups, advance)
            draw = Draw.objects.create(
                category=category,
                template=template,
                kind=kind,
                template_name=template.name if template is not None else "",
                template_name_hi=template.name_hi if template is not None else "",
                structure=structure,
                places=places,
                slots=slots,
                groups={},
                fills=[],
                state=Draw.State.DRAFT,
                version=1,
            )
        else:
            structure = dict(draw.structure or {})
            if kind == BracketTemplate.Kind.GROUPS_KNOCKOUT and groups_count:
                prev_groups = int(structure.get("groups") or 0)
                structure["groups"] = groups_count
                advance = int(structure.setdefault("advance", 2))
                if not structure.get("crossover") or prev_groups != groups_count:
                    structure["crossover"] = _aligned_crossover(groups_count, advance)
                draw.structure = structure
            draw.places = places
            draw.slots = slots
            draw.version += 1

        fill_order = [s for s in slots if s and s != draws.BYE]
        draw.fills = [
            *(draw.fills or []),
            {
                "how": "excel_import",
                "by": getattr(actor, "full_name", "") or "",
                "at": _now_iso(),
                "order": fill_order,
            },
        ]
        draw.save()

        record(
            actor,
            "draw.imported",
            "draw",
            draw.pk,
            str(category),
            {"places": places, "entries": len(fill_order), "lock_draw": lock_draw},
        )

        if lock_draw:
            try:
                draw = draws.lock_draw(draw, actor)
            except draws.DrawError as exc:
                raise ExcelImportError(
                    exc.code,
                    http_status=409 if exc.code in ("locked", "started") else 400,
                    value=exc.params.get("value"),
                ) from exc

        return draw


def _style_header(sheet: Any, widths: list[int]) -> None:
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="FDE68A")
    for idx, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(idx)].width = width
    sheet.freeze_panes = "A2"


def _team_village_summary(team_members: list[Any]) -> str:
    seen: set[str] = set()
    villages: list[str] = []
    for tm in team_members:
        member = tm.member
        village = (member.village_unit if member is not None else "").strip()
        if village and village not in seen:
            seen.add(village)
            villages.append(village)
    return ", ".join(villages)


def _format_dob(value: date | None) -> str:
    return value.isoformat() if value is not None else ""


def export_registrations_xlsx(
    festival: Festival,
    *,
    mode: str = "public",
    category_id: Any = None,
) -> bytes:
    """Export festival (or single-category) registrations to an ``.xlsx`` workbook.

    ``mode="public"`` strictly omits phone, email, address, date_of_birth, approx_age,
    father_or_spouse_name, district, claim_code, and requested_partner_name.
    ``mode="staff"`` appends staff-only identity and contact columns.
    """
    if mode not in VALID_EXPORT_MODES:
        raise ValueError(f"Unsupported export mode: {mode!r}")

    qs = (
        EventRegistration.objects.filter(category__module__festival=festival)
        .select_related("category", "category__module", "member", "team")
        .prefetch_related("team__members__member")
        .order_by(
            "category__module__display_order",
            "category__module__name",
            "category__created_at",
            "category__name",
            "seed_number",
            "created_at",
        )
    )
    if category_id is not None:
        qs = qs.filter(category_id=category_id)

    book = Workbook()
    sheet = book.active
    sheet.title = "Registrations"

    headers = list(PUBLIC_REGISTRATION_HEADERS)
    widths = list(PUBLIC_COLUMN_WIDTHS)
    if mode == "staff":
        headers.extend(STAFF_EXTRA_HEADERS)
        widths.extend(STAFF_EXTRA_WIDTHS)
    sheet.append(headers)
    _style_header(sheet, widths)

    for reg in qs:
        cat = reg.category
        activity = cat.module.display_name
        group = cat.display_name
        entry_type = cat.get_entry_type_display()
        reg_status = reg.get_status_display()

        if reg.member is not None:
            member = reg.member
            partner_or_team = "Looking for a partner" if reg.needs_partner else ""
            row = [
                activity,
                group,
                member.full_name,
                member.village_unit,
                entry_type,
                partner_or_team,
                reg_status,
            ]
            if mode == "staff":
                row.extend(
                    [
                        member.father_or_spouse_name,
                        member.district,
                        member.gender,
                        _format_dob(member.date_of_birth),
                        member.approx_age if member.approx_age is not None else "",
                        member.phone,
                        member.email,
                        reg.requested_partner_name,
                    ]
                )
            _append_safe_row(sheet, row)
            continue

        team = reg.team
        team_members = list(team.members.all()) if team is not None else []
        if mode == "public":
            sep = " & " if cat.entry_type == EventCategory.EntryType.DOUBLES else ", "
            member_names = sep.join(tm.display_name for tm in team_members if tm.display_name)
            partner_or_team = member_names or (team.name if team is not None else "")
            _append_safe_row(
                sheet,
                [
                    activity,
                    group,
                    team.name if team is not None else "",
                    _team_village_summary(team_members),
                    entry_type,
                    partner_or_team,
                    reg_status,
                ],
            )
            continue

        if not team_members:
            _append_safe_row(
                sheet,
                [
                    activity,
                    group,
                    team.name if team is not None else "",
                    "",
                    entry_type,
                    team.name if team is not None else "",
                    reg_status,
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    reg.requested_partner_name,
                ],
            )
            continue

        for tm in team_members:
            member = tm.member
            _append_safe_row(
                sheet,
                [
                    activity,
                    group,
                    tm.display_name,
                    member.village_unit if member is not None else "",
                    entry_type,
                    team.name if team is not None else "",
                    reg_status,
                    member.father_or_spouse_name if member is not None else "",
                    member.district if member is not None else "",
                    member.gender if member is not None else "",
                    _format_dob(member.date_of_birth) if member is not None else "",
                    (
                        member.approx_age
                        if member is not None and member.approx_age is not None
                        else ""
                    ),
                    member.phone if member is not None else "",
                    member.email if member is not None else "",
                    reg.requested_partner_name,
                ],
            )

    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
