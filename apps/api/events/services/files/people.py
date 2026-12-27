"""Spec 076: the lines below one group, put together as people, pairs and teams.

What a line means depends on the group: below a group for teams it is a team, below a group for
pairs it is two people. Nothing here looks at the site; ``bring`` does that.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass, field
from typing import Any

from django.core.exceptions import ValidationError
from django.core.validators import validate_email

from accounts.models import community_today
from accounts.services.member_import import _key as text_key
from accounts.services.name_match import similar
from accounts.services.person_numbers import read_number
from accounts.services.phones import first_phone
from core.files import clean
from core.names import birth_day, two_languages
from events.models import EventRegistration
from events.services.excel_io import contains_devanagari
from events.services.files.cells import (
    cut,
    pair_of,
    several,
    split_name,
    without_number,
    without_team,
)
from events.services.files.fields import OF_THE_ENTRY, PERSONAL
from events.services.files.reading import Item, Left
from events.services.files.words import (
    Entry,
    cut_private,
    is_looking,
    is_stand_in,
    letters_lost,
    name_key,
    tidy_name,
    tight,
)
from events.services.registration_excel import (
    GENDER_ALIASES,
    STATUS_ALIASES,
    _join_distinct_notes_checked,
)

Status = EventRegistration.Status
NOT_IN = (Status.WITHDRAWN, Status.DISQUALIFIED)
# What is kept about a person; the import engine knows the same words.
PERSON = (
    "full_name_hi",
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
    "wished_partner",
)


@dataclass(eq=False)
class Row:
    """One person in one group."""

    name: str
    values: dict[str, Any]
    no: int
    sheet: str
    # As it is written: "Captain", "C", "Wicket-keeper".
    role: str = ""
    partner: str = ""
    # Two rows with the same label belong together, before it is known who they are.
    label: str = ""
    pair: str = ""
    # From a line of a list, not from a cell of a table.
    listed: bool = False
    # How many lines are about this person; none for a name that stands only as captain or partner.
    lines: int = 1
    # Sheet and number of the lines that were put together with this one.
    also: list[tuple[str, int]] = field(default_factory=list)
    # A letter or "TBD" stood where the partner belongs.
    short: bool = False
    notes: list[dict[str, Any]] = field(default_factory=list)


@dataclass(eq=False)
class TeamWords:
    """What the file says about one team."""

    name: str
    no: int
    sheet: str
    values: dict[str, Any] = field(default_factory=dict)
    captains: list[str] = field(default_factory=list)
    vices: list[str] = field(default_factory=list)
    rows: list[Row] = field(default_factory=list)
    # Players who do not play any more, while the team does.
    gone: list[Row] = field(default_factory=list)
    # A letter in place of a player, and its line. Whether it holds a place, the site knows.
    letters: list[tuple[str, Left]] = field(default_factory=list)
    # The team is out because every line of a player says so. It has no line of its own.
    out_by_rows: bool = False
    notes: list[dict[str, Any]] = field(default_factory=list)


def _said(values: dict[str, Any], what: str) -> Any:
    text = clean(values.get(what))
    if not text:
        return ""
    if what == "phone":
        return first_phone(text) or ""
    if what == "gender":
        return GENDER_ALIASES.get(text_key(text), "")
    if what == "date_of_birth":
        return birth_day(values[what], community_today()) or ""
    if what == "person_number":
        return read_number(values[what]) or ""
    if what == "age":
        years = re.search(r"\d+", text)
        return int(years[0]) if years else ""
    return text.casefold() if what == "email" else text


def _unlike(
    one: dict[str, Any], two: dict[str, Any], exact: Iterable[str], spelled: Iterable[str]
) -> list[str]:
    """What both say, and not the same. A name can be spelled in two ways."""
    out = []
    for what in (*exact, *spelled):
        a, b = _said(one, what), _said(two, what)
        if not a or not b or a == b:
            continue
        if what not in spelled or (tight(a) != tight(b) and not similar(a, b)):
            out.append(what)
    return out


def differ(one: dict[str, Any], two: dict[str, Any]) -> bool:
    """Both lines say it, and not the same: two people with one name."""
    exact = ("phone", "gender", "date_of_birth", "person_number")
    return bool(_unlike(one, two, exact, ("village_unit", "father_or_spouse_name")))


def ages_apart(one: dict[str, Any], two: dict[str, Any]) -> bool:
    """26 and 62: perhaps two people with one name. A year or two more is no other person."""
    a, b = _said(one, "age"), _said(two, "age")
    return bool(a and b) and abs(a - b) > 2


def other_details(one: dict[str, Any], two: dict[str, Any]) -> list[str]:
    """What two lines say differently about one person."""
    exact = ("age", "date_of_birth", "gender", "phone", "email")
    return _unlike(one, two, exact, ("village_unit", "father_or_spouse_name", "district"))


def _state(row: Row) -> str | None:
    return STATUS_ALIASES.get(text_key(row.values.get("status")))


def _said_twice(old: Row, row: Row) -> None:
    """One person, two lines with two states. The first one counts, unless only the second one says
    that they do not play any more: nobody writes that without a reason. The other word is named."""
    states = (_state(old), _state(row))
    if None in states or states[0] == states[1]:
        return
    other = row.values["status"]
    if states[1] in NOT_IN and states[0] not in NOT_IN:
        other, old.values["status"] = old.values["status"], other
    old.notes.append({"code": "said_twice", "what": "status", "value": clean(other)[:60]})


def _both_say(old: Row, row: Row) -> None:
    """One person, two lines: what the first one says counts, and what is lost of the second one is
    named. Two notes both stay."""
    old.notes += [{"code": "two_details", "what": w} for w in other_details(old.values, row.values)]
    one, two = (clean(r.values.get("performance_title")) for r in (old, row))
    if one and two and tight(one) != tight(two):
        old.notes.append({"code": "said_twice", "what": "title", "value": two[:60]})
    both = [str(r.values.get("notes") or "") for r in (old, row)]
    if all(clean(note) for note in both):
        old.values["notes"], _ = _join_distinct_notes_checked(both)


def _both_roles(one: str, two: str) -> str:
    """Captain in one line, keeper in another."""
    roles = [clean(r) for r in f"{one},{two}".split(",")]
    return ", ".join({r.casefold(): r for r in roles if r}.values())


def into_one(old: Row, row: Row) -> None:
    """Two lines about one person in the same team or group."""
    _said_twice(old, row)
    _both_say(old, row)
    for what, value in row.values.items():
        if clean(value) and not clean(old.values.get(what)):
            old.values[what] = value
    old.role = _both_roles(old.role, row.role)
    old.partner = old.partner or row.partner
    old.label = old.label or row.label
    old.lines += row.lines
    old.also += [*([(row.sheet, row.no)] if row.lines else []), *row.also]
    old.short = old.short or row.short


def listed_twice(rows: Iterable[Row]) -> list[dict[str, Any]]:
    """Two lines with one name became one person. That is said: they may be two people."""
    names = [row.name for row in rows if row.lines > 1]
    return [{"code": "listed_twice", "count": len(names), "names": names[:20]}] if names else []


class _People:
    """The people of one list. A name that stands there twice is one person, unless the lines
    disagree."""

    def __init__(self) -> None:
        self.rows: list[Row] = []

    def add(self, row: Row) -> Row:
        for old in self.rows:
            if name_key(old.name) != name_key(row.name):
                continue
            if differ(old.values, row.values) or ages_apart(old.values, row.values):
                continue
            into_one(old, row)
            return old
        self.rows.append(row)
        return row

    def named(self, name: str, among: Callable[[Row], bool] = lambda _: True) -> Row | None:
        """The row with this name, or the only one whose name is like it."""
        rows = [r for r in self.rows if among(r)]
        same = [r for r in rows if name_key(r.name) == name_key(name)]
        if not same:
            same = [r for r in rows if similar(r.name, name)]
        return same[0] if len(same) == 1 else None


def _row(item: Item, name: str, values: dict[str, Any]) -> Row:
    role = clean(values.pop("role", ""))
    partner = clean(values.pop("partner", ""))
    listed = item.what == "entry"
    return Row(name, values, item.no, item.sheet, role=role, partner=partner, listed=listed)


def _no_partner(row: Row) -> None:
    """Nobody plays in pairs here."""
    if row.partner and not is_looking(row.partner):
        row.notes.append({"code": "partner_not_kept", "value": row.partner[:60]})


def _no_wish(row: Row) -> None:
    """Only who enters a group for pairs alone can wish for a partner."""
    if clean(row.values.pop("wished_partner", "")):
        row.notes.append({"code": "not_possible", "what": "wished_partner"})


def lines_left(row: Row, text: str, why: str) -> list[Left]:
    """Every line about this person, who does not come in."""
    lines = dict.fromkeys([(row.sheet, row.no), *row.also])
    return [Left(sheet, no, text[:200], why) for sheet, no in lines]


def _leave(left: list[Left], item: Item, text: Any, why: str) -> None:
    left.append(Left(item.sheet, item.no, clean(text)[:200], why))


def _one_name(
    text: str, values: dict[str, Any], villages: Collection[str], *, listed: bool
) -> tuple[str, dict[str, Any]]:
    """The name, and what stands behind it. ``listed``: in a line of a list, not in a cell."""
    name, facts = split_name(text, loose=listed, villages=villages)
    for what, value in facts.items():
        values.setdefault(what, value)
    name, hi = two_languages(name)
    if hi:
        values.setdefault("full_name_hi", hi)
    return name[:150], values


# --- Teams ---------------------------------------------------------------------------------------


_CAPTAIN = re.compile(
    r"[(\[]\s*(?:captain|capt\.?|c|कप्तान)\s*[:：-]\s*([^()\[\]]+)[)\]]", re.IGNORECASE
)


def _team_line(item: Item) -> tuple[str, dict[str, Any]]:
    """The name of the team this line is about, and what else the line says."""
    values, name = dict(item.values), item.team
    if item.what == "entry":
        text = clean(values.pop("text", ""))
        told = _CAPTAIN.search(text)
        if told:
            values["captain"] = told[1]
            text = text[: told.start()] + " " + text[told.end() :]
        # What stands in brackets belongs to the name of a team: "Lions (C)" is the third one.
        name, hi = two_languages(tidy_name(without_number(text)))
        if hi:
            values.setdefault("team_hi", hi)
    elif not name and clean(values.get("partner_or_team")):
        name = clean(values["partner_or_team"])
        values["team_hi"] = clean(values.pop("partner_hi", "")) or values.get("team_hi", "")
        values.pop("partner", None)
    return tidy_name(name), values


def _team_key(name: str, apart: Collection[str] = ()) -> str:
    whole = tight(name)
    return whole if whole in apart else tight(without_team(name)) or whole


def _hindi_names(
    lines: Iterable[tuple[Item, str, dict[str, Any]]], apart: Collection[str]
) -> dict[str, str]:
    """`Lions / शेर` in one line and `शेर` alone in another are one team."""
    of: dict[str, set[str]] = {}
    for _, name, values in lines:
        hindi = tidy_name(values.get("team_hi"))
        if name and contains_devanagari(hindi) and not contains_devanagari(name):
            of.setdefault(_team_key(hindi, apart), set()).add(_team_key(name, apart))
    return {hindi: next(iter(names)) for hindi, names in of.items() if len(names) == 1}


def teams_of(
    items: Iterable[Item], left: list[Left], apart: Collection[str] = ()
) -> list[TeamWords]:
    """``apart``: names of the site that are two teams, though only the word "team" is between
    them. Without that `Lions` and `Team Lions` are one, and the page says so."""
    teams: dict[str, TeamWords] = {}
    people: dict[str, _People] = {}
    captain_at: dict[tuple[str, int], str] = {}
    lines = [(item, *_team_line(item)) for item in items]
    in_hindi = _hindi_names(lines, apart)
    for item, name, values in lines:
        if not name:
            _leave(left, item, values.get("full_name") or item.group, "no_team")
            continue
        key = _team_key(name, apart)
        found = in_hindi.get(key, key)
        group = people.setdefault(found, _People())
        this = teams.setdefault(found, TeamWords(name[:120], item.no, item.sheet))
        if found == key and tight(name) != tight(this.name) and not contains_devanagari(this.name):
            also = {"code": "written_as", "value": name[:120]}
            this.notes += [also] if also not in this.notes else []
        if letter := values.pop("letter", ""):
            line = clean(values.pop("letter_line"))[:200]
            this.letters.append((letter, Left(item.sheet, item.no, line, "stand_in")))
        if contains_devanagari(this.name) and not contains_devanagari(name):
            this.values.setdefault("team_hi", this.name)
            this.name = name[:120]
        if tidy_name(values.get("team_hi")):
            this.values.setdefault("team_hi", tidy_name(values["team_hi"])[:120])
        values.pop("team_hi", None)
        for what, where in (("captain", this.captains), ("vice_captain", this.vices)):
            for one in several(values.pop(what, "")):
                if name_key(one) not in {name_key(n) for n in where}:
                    where.append(tidy_name(one)[:150])
                if what == "captain":
                    captain_at.setdefault((item.sheet, item.no), tidy_name(one)[:150])
        if item.what == "player":
            person = values.pop("full_name")
            row = _row(item, person, values)
            if tight(row.partner) != tight(name):  # "Partner or team" is one column.
                _no_partner(row)
            _no_wish(row)
            row.partner = ""
            group.add(row)
            continue
        for what in OF_THE_ENTRY:
            if clean(values.get(what)):
                this.values.setdefault(what, values.pop(what))
        rest = {k: v for k, v in values.items() if k in PERSON and clean(v)}
        captain = captain_at.get((item.sheet, item.no))
        if rest and captain:
            # A row with the team, its captain and the captain's mobile.
            group.add(Row(captain, rest, item.no, item.sheet, role="captain", lines=0))
        elif any(k in PERSONAL for k in rest):
            text = " | ".join(clean(v) for k, v in rest.items() if k in PERSONAL)
            _leave(left, item, text, "whose")
    for found, this in teams.items():
        group = people[found]
        for names, role in ((this.captains, "captain"), (this.vices, "vice_captain")):
            for one in names:
                if is_stand_in(one) or letters_lost(one):
                    continue
                row = group.named(one)
                if row is None:
                    row = group.add(Row(one, {}, this.no, this.sheet, lines=0))
                row.role = row.role or role
        this.rows = group.rows
        _told_by_rows(this, left)
    return list(teams.values())


def _told_by_rows(team: TeamWords, left: list[Left]) -> None:
    """With one line for each player, every line says the status, note and title of the team. The
    team has withdrawn only when all of them say so; otherwise it is this player who does not
    play."""
    said = {id(row): STATUS_ALIASES.get(text_key(row.values.get("status"))) for row in team.rows}
    gone = [row for row in team.rows if said[id(row)] in NOT_IN]
    own = STATUS_ALIASES.get(text_key(team.values.get("status")))
    plays = own is not None and own not in NOT_IN
    if gone and (plays or len(gone) < len(team.rows)):
        players_out(team, gone, left)
    states = {said[id(row)] for row in team.rows} - {None}
    if len(states) == 1 and not clean(team.values.get("status")):
        (state,) = states
        first = next(row for row in team.rows if said[id(row)] == state)
        team.values["status"] = first.values["status"]
        team.out_by_rows = state in NOT_IN
    # All players of a team have one status.
    counts = STATUS_ALIASES.get(text_key(team.values.get("status"))) or Status.REGISTERED
    words = {said[id(row)]: clean(row.values.get("status"))[:60] for row in team.rows}
    for state in states - {counts}:
        team.notes.append({"code": "said_twice", "what": "status", "value": words[state]})
    notes, length = _join_distinct_notes_checked([r.values.get("notes") for r in team.rows])
    if notes and "notes" not in team.values:
        team.values["notes"] = notes
        if length > len(notes):
            team.notes.append({"code": "notes_truncated"})
    titles = [clean(row.values.get("performance_title")) for row in team.rows]
    for title in dict.fromkeys(t for t in titles if t):
        if team.values.setdefault("performance_title", title) != title:
            said_too = {"code": "said_twice", "what": "title", "value": title[:60]}
            team.notes.append(said_too)
    for row in team.rows:
        for what in OF_THE_ENTRY:
            if what != "status" or said[id(row)] is not None:
                row.values.pop(what, None)  # An unknown status stays: it is named as such.
    status = clean(team.values.get("status"))
    if status and text_key(status) not in STATUS_ALIASES:
        team.notes.append({"code": "not_understood", "what": "status", "value": status[:60]})


def players_out(team: TeamWords, gone: list[Row], left: list[Left]) -> None:
    """These players do not play any more. The team does."""
    for row in gone:
        left += lines_left(row, f"{team.name} · {row.name}", "withdrawn")
    team.gone += gone
    team.rows = [row for row in team.rows if row not in gone]


def put_together(one: TeamWords, two: TeamWords) -> None:
    """Two names in the file turned out to be one team of the site."""
    people = _People()
    people.rows = one.rows
    for row in two.rows:
        people.add(row)
    one.gone += two.gone
    one.letters += two.letters


def _of_a_village(item: Item) -> bool:
    """Not a team: the name of the village holds the two people of a pair together."""
    return bool(item.village) and tight(item.team) == tight(item.village)


def _village_above(item: Item, values: dict[str, Any]) -> None:
    """For who has no other one, neither beside the name nor in a column."""
    if item.village and not clean(values.get("village_unit")):
        values["village_unit"] = item.village


def _teams_with_players(items: Iterable[Item]) -> dict[str, str]:
    """The names of teams, or of villages, above somebody or beside them."""
    names: dict[str, str] = {}
    for item in items:
        if item.what in ("player", "entry") and item.team and not _of_a_village(item):
            names.setdefault(tight(item.team), item.team)
    return names


# --- Pairs ---------------------------------------------------------------------------------------

_BESIDE = re.compile(r"\s+[-–—]\s+|\s*[,;]\s*")
_TWO_VILLAGES = re.compile(r"\s*[/&,;+]\s*|\s+(?:and|और|व|[-–—])\s+", re.IGNORECASE)


def names_of_pair(text: str, villages: Collection[str] = ()) -> list[str]:
    """In a group for pairs `Asha - Bina` and `Asha, Bina` are two people as well."""
    names = pair_of(text)
    if len(names) == 1:
        beside = [p for p in cut(clean(text), _BESIDE) if clean(p)]
        if len(beside) == 2 and tight(beside[1]) not in villages and tidy_name(beside[1]):
            return beside
    return names


def pairs_of(
    items: list[Item], left: list[Left], villages: Collection[str] = ()
) -> tuple[list[Row], list[str]]:
    """Also returns the names of teams in the file. A pair is called after its two people."""
    people = _People()
    with_players = _teams_with_players(items)
    teams = [n for n in with_players.values() if len(names_of_pair(n, villages)) != 2]
    # "Player 1" and "Player 2" beside each other in one row are a pair.
    in_row = Counter((i.sheet, i.no) for i in items if i.what == "player")
    for item in items:
        values = {k: v for k, v in item.values.items() if k not in ("text", "team_hi")}
        text = item.values.get("text") or values.pop("full_name", "")
        if item.what == "team":
            if tight(item.team) in with_players:
                continue
            text, values = item.team, {k: v for k, v in values.items() if k in PERSON}
        values.pop("captain", None)
        values.pop("vice_captain", None)
        partner_hi = values.pop("partner_hi", None)
        names, listed = names_of_pair(text, villages), item.what == "entry"
        if len(names) > 2:
            _leave(left, item, text, "three_names")
            continue
        if len(names) == 2:
            label = f"{item.sheet}:{item.no}:{name_key(text)}"
            shared = {k: v for k, v in values.items() if k in OF_THE_ENTRY}
            unclear = [clean(v) for k, v in values.items() if k in PERSONAL and clean(v)]
            if unclear:
                _leave(left, item, " | ".join(unclear), "whose")
            two = [_one_name(one, dict(shared), villages, listed=listed) for one in names]
            for (_, own), theirs in zip(two, _of_both(values, villages), strict=True):
                if not own.get("village_unit"):
                    own |= theirs
                _village_above(item, own)
            for (name, own), (other, _) in (two, reversed(two)):
                if is_stand_in(name):
                    continue
                row = Row(name, _without_role(own), item.no, item.sheet, label=label)
                row.short = is_stand_in(other) and not is_looking(other)
                row.partner = "" if is_stand_in(other) else other
                people.add(row)
            continue
        name, values = _one_name(text, values, villages, listed=listed)
        if is_stand_in(name):
            _leave(left, item, text, "stand_in")
            continue
        _village_above(item, values)
        row = _row(item, name, values)
        row.role = ""
        if is_looking(row.partner) or is_stand_in(row.partner):
            row.short = bool(row.partner) and not is_looking(row.partner)
            row.partner = ""
        if in_row[item.sheet, item.no] == 2:
            row.label = f"row:{item.sheet}:{item.no}"
        elif item.team and not row.partner:
            # Two people below one name are a pair. Two pairs can stand there as well.
            row.label = f"{'village' if _of_a_village(item) else 'team'}:{tight(item.team)}"
        row = people.add(row)
        if partner_hi and row.partner:
            row.values["partner_hi"] = clean(partner_hi)
    _join(people, left, villages)
    for row in people.rows:
        if row.pair:
            _no_wish(row)
        elif row.short:
            row.notes.append({"code": "incomplete_pair"})
    _one_status(people.rows)
    return people.rows, teams


def _of_both(values: dict[str, Any], villages: Collection[str]) -> list[dict[str, Any]]:
    """The village beside a pair is the one of both, unless two stand there."""
    said = clean(values.get("village_unit"))
    two = [clean(v) for v in _TWO_VILLAGES.split(said)]
    if len(two) == 2 and all(tight(v) in villages for v in two):
        return [{"village_unit": v} for v in two]
    one = {k: values[k] for k in ("village_unit", "village_unit_hi") if clean(values.get(k))}
    return [one, dict(one)]


def _without_role(values: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in values.items() if k != "role"}


def _join(people: _People, left: list[Left], villages: Collection[str]) -> None:
    """Who plays with whom: two rows with one label, then the names in the partner column."""
    by_label: dict[str, list[Row]] = {}
    for row in people.rows:
        if row.label:
            by_label.setdefault(row.label, []).append(row)
    for label, rows in by_label.items():
        if len(rows) == 2 and not any(r.pair for r in rows):
            for row in rows:
                row.pair, row.partner = label, ""
        elif label.startswith("village:") or label.removeprefix("team:") in villages:
            continue  # people of one village, each of them without a partner
        elif len(rows) > 2:
            for row in rows:
                left += lines_left(row, row.name, "three_names")
                people.rows.remove(row)
    for row in list(people.rows):
        if row.pair or not row.partner:
            continue
        hi = clean(row.values.pop("partner_hi", ""))
        name, facts = _one_name(row.partner, {}, villages, listed=row.listed)
        other = people.named(name, lambda r, this=row: r is not this)
        if other is None and name_key(name) != name_key(row.name):
            if hi:
                facts.setdefault("full_name_hi", hi)
            other = people.add(Row(name, _without_role(facts), row.no, row.sheet, lines=0))
        taken = other is not None and (
            other.pair or (other.partner and not similar(other.partner, row.name))
        )
        if other is None or other is row or taken:
            row.notes.append({"code": "partner_taken", "value": row.partner[:60]})
            continue
        row.pair = other.pair = f"{row.sheet}:{row.no}:{name_key(row.name)}"
        row.partner = other.partner = ""


def _one_status(rows: list[Row]) -> None:
    """Two people are one entry: what the line of one says about it holds for both. When the two
    lines disagree, who does not play any more counts: the other cannot play alone."""
    said: dict[str, dict[str, str]] = {}
    for row in rows:
        word = clean(row.values.get("status"))
        state = STATUS_ALIASES.get(text_key(word))
        if row.pair and state is not None:
            said.setdefault(row.pair, {}).setdefault(state, word)
    for row in rows:
        states = said.get(row.pair)
        if not states:
            continue
        state = next((s for s in states if s in NOT_IN), next(iter(states)))
        own = clean(row.values.get("status"))
        if own and STATUS_ALIASES.get(text_key(own)) != state:
            code = "said_twice" if text_key(own) in STATUS_ALIASES else "not_understood"
            row.notes.append({"code": code, "what": "status", "value": own[:60]})
        row.values["status"] = states[state]


# --- One person each -----------------------------------------------------------------------------


def singles_of(
    items: Iterable[Item], left: list[Left], villages: Collection[str] = ()
) -> tuple[list[Row], list[str]]:
    """Also returns the names of teams in the file, which such a group does not keep."""
    people = _People()
    items = list(items)
    with_players = _teams_with_players(items)
    for item in items:
        values = {k: v for k, v in item.values.items() if k not in ("text", "team_hi")}
        if item.what == "team":
            if tight(item.team) in with_players:
                continue
            _leave(left, item, item.team, "team_not_single")
            continue
        text = item.values.get("text") or values.pop("full_name", "")
        values.pop("full_name", None)
        for what in ("captain", "vice_captain", "partner_hi"):
            values.pop(what, None)
        name, values = _one_name(text, values, villages, listed=item.what == "entry")
        _village_above(item, values)
        if len(pair_of(name)) > 1 or "," in name:
            _leave(left, item, text, "two_names")
            continue
        if is_stand_in(name):
            _leave(left, item, text, "stand_in")
            continue
        row = _row(item, name, values)
        _no_partner(row)
        _no_wish(row)
        row.role = row.partner = ""
        people.add(row)
    return people.rows, list(with_players.values())


def kind_of_items(items: Iterable[Item]) -> str | None:
    """What the lines look like, when nothing says who takes part."""
    items = list(items)
    if any(i.team or i.what == "team" for i in items):
        return Entry.TEAM
    if any(
        clean(i.values.get("partner"))
        or len(pair_of(i.values.get("text") or i.values.get("full_name"))) == 2
        for i in items
        if i.what in ("entry", "player")
    ):
        return Entry.DOUBLES
    return None


# --- What the import engine gets -----------------------------------------------------------------


def for_the_engine(row: Row) -> dict[str, Any]:
    """The details of a person, without what nobody can use; a bad detail never stops the person."""
    values = {k: v for k, v in row.values.items() if k in PERSON and clean(v)}
    for what in ("village_unit", "village_unit_hi", "performance_title"):
        # Everybody sees these: a number in them goes where it belongs.
        if what in values:
            values[what], private = cut_private(values[what])
            for name, value in private.items():
                values.setdefault(name, value)
    if clean(row.values.get("unread")):
        said = clean(row.values["unread"])
        row.notes.append({"code": "not_understood", "what": "full_name", "value": said})
    if clean(row.values.get("taken_as_village")):
        said = clean(row.values["taken_as_village"])[:60]
        row.notes.append({"code": "taken_as_village", "value": said})
    email = clean(values.get("email")).lower()
    if email:
        try:
            validate_email(email)
        except ValidationError:
            values.pop("email")
            row.notes.append({"code": "not_understood", "what": "email", "value": email[:60]})
    if clean(values.get("status")) and text_key(values["status"]) not in STATUS_ALIASES:
        said = clean(values.pop("status"))[:60]
        row.notes.append({"code": "not_understood", "what": "status", "value": said})
    if clean(values.get("gender")) and text_key(values["gender"]) not in GENDER_ALIASES:
        said = clean(values.pop("gender"))[:60]
        row.notes.append({"code": "not_understood", "what": "gender", "value": said})
    return {"full_name": row.name, **values}
