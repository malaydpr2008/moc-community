"""Spec 011 SC-001: no game, programme or event names in the code; they are library data."""

from __future__ import annotations

import re
from pathlib import Path

from events.services.library import starter_data

REPO = Path(__file__).resolve().parents[4]
API = REPO / "apps" / "api"
WEB = REPO / "apps" / "web"

# Result styles stay in code (spec assumption); their names are not game names.
ALLOWED = re.compile(
    r"CRICKET_INNINGS|CricketInnings|cricket_innings|cricket innings|क्रिकेट पारी", re.I
)
# Plain words that are also starter names: the catch-all game and common words.
COMMON = {"meeting", "custom game", "अन्य खेल", "drawing"}


def _names(key: str) -> list[str]:
    out = set()
    for row in starter_data()[key]:
        for field in ("name", "name_hi"):
            name = (row.get(field) or "").strip()
            if name and name.lower() not in COMMON:
                out.add(name)
    return sorted(out)


def _code_files():
    for path in API.rglob("*.py"):
        parts = set(path.relative_to(API).parts)
        if parts & {"migrations", "tests", ".venv", "__pycache__"}:
            continue
        yield path
    src = WEB / "src"
    if src.exists():
        for path in list(src.rglob("*.ts")) + list(src.rglob("*.tsx")):
            if not path.name.endswith(".test.ts"):
                yield path


def _hits(paths, names: list[str]) -> list[str]:
    patterns = [
        (n, re.compile(rf"(?<![\w-]){re.escape(n)}(?![\w-])", re.I) if n.isascii() else None)
        for n in names
    ]
    found = []
    for path in paths:
        for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            text = ALLOWED.sub("", line)
            for name, rx in patterns:
                if rx.search(text) if rx else name in text:
                    found.append(f"{path.relative_to(REPO)}:{no}: {name}")
    return found


def test_no_starter_names_in_the_source():
    """Games and programmes: not in code nor in screen texts. Event types (ordinary words
    like a sports meet): not in code."""
    activities = _names("activities")
    found = _hits(_code_files(), activities + _names("event_types"))
    found += _hits((WEB / "messages").glob("*.json"), activities)
    assert not found, "Names belong in the library, not the code:\n" + "\n".join(found)


def test_starter_category_modules_live_in_data_file():
    """Spec 022: starter category modules (Play format, Group, Age tier) live in library.json."""
    rows = starter_data().get("category_modules") or []
    dimensions = {row.get("dimension") for row in rows}
    assert dimensions == {"FORMAT", "GROUP", "AGE_TIER"}
    for row in rows:
        assert row.get("slug")
        assert row.get("name") and row.get("name_hi")
    # Guard against hardcoding a static category-module starter list in source files.
    forbidden = [re.compile(r"\bLOCAL_CATEGORY_MODULES\b|\bCATEGORY_MODULE_PRESETS\b")]
    hits = []
    for path in _code_files():
        text = path.read_text(encoding="utf-8")
        if any(rx.search(text) for rx in forbidden):
            hits.append(str(path.relative_to(REPO)))
    assert not hits, "Category modules belong in library.json, not code:\n" + "\n".join(hits)
