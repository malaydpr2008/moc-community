"""Spec 076: the reader for every file: nothing in it is lost without a word."""

from __future__ import annotations

import io
import json
import re
import zipfile
from typing import Any

import pytest
from openpyxl import Workbook

from core.files import FileError, read


def _cells(content: bytes) -> dict[str, list[list[Any]]]:
    return {s.name: [x.cells for x in s.lines] for s in read("a.dat", content)}


def test_an_excel_file_that_tells_a_wrong_size_is_read_whole() -> None:
    """Some programs write "one cell" into the file, however many it has."""
    book = Workbook()
    book.active.title = "List"
    for row in (["Game", "Player"], ["Net", "Asha One"], ["Net", "Bina Two"]):
        book.active.append(row)
    first = io.BytesIO()
    book.save(first)
    changed = io.BytesIO()
    with zipfile.ZipFile(first) as old, zipfile.ZipFile(changed, "w") as pack:
        for name in old.namelist():
            size = rb'<dimension ref="[^"]*"'
            pack.writestr(name, re.sub(size, b'<dimension ref="A1"', old.read(name)))
    assert _cells(changed.getvalue()) == {
        "List": [["Game", "Player"], ["Net", "Asha One"], ["Net", "Bina Two"]]
    }


def test_an_open_document_without_its_notes_and_hidden_sheets() -> None:
    names = "".join(
        f' xmlns:{n}="urn:oasis:names:tc:opendocument:xmlns:{n}:1.0"'
        for n in ("office", "table", "text", "style")
    )
    styles = "".join(
        f'<style:style style:name="{n}" style:family="table">'
        f'<style:table-properties table:display="{shown}"/></style:style>'
        for n, shown in (("seen", "true"), ("unseen", "false"))
    )
    note = "<office:annotation><text:p>ask again</text:p></office:annotation>"

    def sheet(name: str, style: str, inside: str) -> str:
        return (
            f'<table:table table:name="{name}" table:style-name="{style}"><table:table-row>'
            f'<table:table-cell office:value-type="string">{inside}</table:table-cell>'
            "</table:table-row></table:table>"
        )

    xml = (
        f"<office:document-content{names}><office:automatic-styles>{styles}"
        "</office:automatic-styles><office:body><office:spreadsheet>"
        + sheet("List", "seen", f"{note}<text:p>Asha One</text:p>")
        + sheet("Lists", "unseen", "<text:p>Hidden</text:p>")
        + "</office:spreadsheet></office:body></office:document-content>"
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as pack:
        pack.writestr("content.xml", xml)
    assert _cells(out.getvalue()) == {"List": [["Asha One"]]}


@pytest.mark.parametrize(
    ("data", "rows"),
    [
        (
            {"games": [{"name": "Net", "kind": "Main game", "groups": ["Men", "Women"]}]},
            [["game", "kind", "group"], ["Net", "Main game", "Men"], ["Net", "Main game", "Women"]],
        ),
        (
            {
                "games": [
                    {
                        "name": "Rope",
                        "categories": [
                            {
                                "name": "Men",
                                "teams": [
                                    {"name": "Lions", "players": ["Asha One", "Bina Two"]},
                                    {"name": "Tigers", "players": []},
                                ],
                            }
                        ],
                    }
                ]
            },
            [
                ["game", "category", "team", "player", "players"],
                ["Rope", "Men", "Lions", "Asha One"],
                ["Rope", "Men", "Lions", "Bina Two"],
                ["Rope", "Men", "Tigers"],
            ],
        ),
        (
            {
                "game": "Net",
                "group": "Men",
                "players": [{"name": "Asha One", "village": "Rampura"}],
            },
            [["game", "group", "player", "village"], ["Net", "Men", "Asha One", "Rampura"]],
        ),
        (
            [{"game": "Net", "group": "Pairs", "pairs": [["Asha One", "Bina Two"]]}],
            [["game", "group", "player"], ["Net", "Pairs", "Asha One & Bina Two"]],
        ),
        (
            [{"name": "Asha One", "games": ["Net", "Ball"], "notes": ["late", "tired"]}],
            [
                ["name", "notes", "game"],
                ["Asha One", "late, tired", "Net"],
                ["Asha One", "late, tired", "Ball"],
            ],
        ),
        (
            [{"game": {"name": "Net"}, "player": {"name": "Asha One", "mobile": "9825012345"}}],
            [["game", "player", "mobile"], ["Net", "Asha One", "9825012345"]],
        ),
        (
            {"game": "Rope", "team": {"name": "Lions", "players": ["Asha One", "Bina Two"]}},
            [
                ["game", "team", "player"],
                ["Rope", "Lions", "Asha One"],
                ["Rope", "Lions", "Bina Two"],
            ],
        ),
        (
            [{"team": "Lions", "captain": {"name": "Asha One", "mobile": "9825012345"}}],
            [["team", "captain", "captain mobile"], ["Lions", "Asha One", "9825012345"]],
        ),
        (["Asha One", "Bina Two"], [["name"], ["Asha One"], ["Bina Two"]]),
    ],
)
def test_json_with_things_inside_each_other(data: Any, rows: list[list[Any]]) -> None:
    assert list(_cells(json.dumps(data).encode()).values()) == [rows]


def test_several_lists_in_one_json_file() -> None:
    data = {"games": [{"name": "Net", "kind": "Main game"}], "notes": ["Bring shoes"]}
    assert _cells(json.dumps(data).encode()) == {
        "games": [["name", "kind"], ["Net", "Main game"]],
        "notes": [["notes"], ["Bring shoes"]],
    }


def test_json_that_is_broken_is_refused_and_a_ticked_line_is_no_json() -> None:
    with pytest.raises(FileError) as told:
        read("a.json", b'{"games": [{"name": "Net"')
    assert told.value.code == "json"
    assert _cells(b"[x] Asha One\n[Net]\n") == {"": [["[x] Asha One"], ["[Net]"]]}
