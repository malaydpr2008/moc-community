"""Spec 076: the guide for an AI model that writes files for this site.

The text stands in ``starter/files_guide.md``. Each event fills in its own games, groups and teams,
and the words come from the reader itself, so the guide never promises what the site cannot read.
``docs/16-files-for-import.md`` is the same text with made-up names.
"""

from __future__ import annotations

import textwrap
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from core.files import clean
from events.models import EventRegistration, Festival
from events.services.files import words
from events.services.files.finding import ACTIVE, limits_of
from events.services.files.words import Entry

TEXT = Path(__file__).resolve().parents[2] / "starter" / "files_guide.md"
TEAMS = (Entry.TEAM, Entry.GROUP)


@dataclass
class GroupPlan:
    name: str
    name_hi: str = ""
    kind: str = Entry.SOLO
    gender: str = ""
    size: str = ""
    teams: list[str] = field(default_factory=list)


@dataclass
class GamePlan:
    name: str
    name_hi: str = ""
    groups: list[GroupPlan] = field(default_factory=list)


MADE_UP = [
    GamePlan(
        "Rope pull",
        "रस्सी",
        [
            GroupPlan("Men", "पुरुष", Entry.TEAM, "MALE", "8 in a match, at most 12", ["Lions"]),
            GroupPlan("Women", "महिला", Entry.TEAM, "FEMALE", "8 in a match, at most 12"),
        ],
    ),
    GamePlan("Table game", "", [GroupPlan("Singles"), GroupPlan("Doubles", "", Entry.DOUBLES)]),
]


def plan_of(festival: Festival) -> list[GamePlan]:
    """The names an event has already. Names of people are not part of it."""
    teams: dict[object, list[str]] = {}
    for group, name in (
        EventRegistration.objects.filter(
            category__module__festival=festival, status__in=ACTIVE, team__isnull=False
        )
        .exclude(category__entry_type=Entry.DOUBLES)
        .order_by("team__name", "pk")
        .values_list("category_id", "team__name")
    ):
        teams.setdefault(group, []).append(clean(name))
    return [
        GamePlan(
            game.display_name,
            game.name_hi if game.name else "",
            [
                GroupPlan(
                    group.display_name,
                    group.name_hi if group.name else "",
                    group.entry_type,
                    limits_of(group)[0],
                    _size(group.playing, group.squad_max),
                    teams.get(group.pk, []),
                )
                for group in sorted(game.categories.all(), key=lambda g: (g.created_at, g.name))
            ],
        )
        for game in festival.modules.prefetch_related("categories__division").order_by(
            "display_order", "name", "pk"
        )
    ]


def _size(playing: int | None, most: int | None) -> str:
    said = [f"{playing} in a match"] if playing else []
    return ", ".join(said + ([f"at most {most}"] if most else []))


def _row(cells: Iterable[str]) -> str:
    return "| " + " | ".join(clean(c).replace("|", "/") or " " for c in cells) + " |"


def _names(plan: list[GamePlan]) -> str:
    if plan is MADE_UP:
        about = _text(
            'The names in this copy are made up. The page "Import and export" of an event gives',
            "the same guide with the event's own names: use that copy.",
        )
        return f"{about}\n\n{_table_of(plan)}"
    return _table_of(plan)


def _text(*parts: str) -> str:
    return textwrap.fill(" ".join(parts), 124)


def _table_of(plan: list[GamePlan]) -> str:
    if not plan:
        return _text(
            "This event has no games yet, so all of them are new. The headings of your list, or",
            "the columns Game and Group of your table, make them. Use one name for one game in",
            "the whole file, and see section 6 for their settings.",
        )
    out = [
        _text(
            "Copy the names in the first two columns. The other columns only help you to find the",
            "right row. If the source uses another word, take the row that means the same; if two",
            "rows could be meant, ask.",
        ),
        "",
        _row(("Game", "Group", "Who takes part", "For", "Players in a team", "In Hindi")),
        "|---|---|---|---|---|---|",
    ]
    for game in plan:
        for group in game.groups or [GroupPlan("", kind="")]:
            kind = Entry.TEAM if group.kind == Entry.GROUP else group.kind
            hindi = " – ".join(n for n in (game.name_hi, group.name_hi) if n)
            who = words.said(words.FOR, group.gender) if group.kind else ""
            plays = words.said(words.ENTRY, kind)
            out.append(_row((game.name, group.name, plays, who, group.size, hindi)))
    entered = [
        f"- {game.name} – {group.name}: {'; '.join(group.teams)}"
        for game in plan
        for group in game.groups
        if group.kind in TEAMS and group.teams
    ]
    if entered:
        out += [
            "",
            _text(
                "Teams that are entered already. Use these spellings, also when the source writes",
                "a comma, a point or other capitals:",
            ),
            "",
            *entered,
        ]
    return "\n".join(out)


def _known(table: dict[str, tuple[str, ...]]) -> str:
    return ", ".join(f"`{w[0]}`" for w in table.values())


def guide_text(plan: list[GamePlan]) -> str:
    return TEXT.read_text(encoding="utf-8").format(
        names=_names(plan),
        kind=_known(words.KIND),
        style=_known(words.STYLE),
        play_format=_known(words.ENTRY),
        for_whom=_known(words.FOR),
        played_as=_known(words.PLAYED),
    )


def guide_for(festival: Festival) -> str:
    return guide_text(plan_of(festival))
