"""Spec 076: the lists the site gives out.

They have the layout that ``reading`` understands: one row for each person, or one row for each
group of a game. What is taken out here can be uploaded again as it is, and changes nothing.
``writing`` turns a list into a file.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from accounts.models import MemberProfile
from accounts.services.person_numbers import person_number
from core.files import clean
from events.models import ActivityModule, EventCategory, EventRegistration, Festival, TeamMember
from events.services.caps import place_limit
from events.services.event_days import day_of
from events.services.files import words
from events.services.files.cells import split_name
from events.services.files.finding import ACTIVE, limits_of, team_keys
from events.services.files.roles import codes_of, is_the_team, role_name, roles_in
from events.services.files.words import Entry, name_key
from events.services.team_people import as_in_name

FOR_ALL = ("activity", "group", "team", "full_name", "role", "partner", "village_unit")
IN_HINDI = {"team": "team_hi", "full_name": "full_name_hi", "village_unit": "village_unit_hi"}
# Never in a list for everybody.
FOR_STAFF = (
    "status",
    "gender",
    "age",
    "date_of_birth",
    "father_or_spouse_name",
    "phone",
    "district",
    "email",
    "notes",
    "performance_title",
    "wished_partner",
)
OF_A_GAME = (
    "activity",
    "activity_hi",
    "kind",
    "style",
    "best_of",
    "points_to_win",
    "overs",
    "last_date",
)
OF_A_GROUP = (
    "group",
    "group_hi",
    "play_format",
    "for_whom",
    "age_from",
    "age_to",
    "played_as",
    "places",
    "playing",
    "squad_min",
    "squad_max",
    "open",
)
RULES = ("rules", "rules_hi")
GENDER = {
    MemberProfile.Gender.MALE: ("Male", "पुरुष"),
    MemberProfile.Gender.FEMALE: ("Female", "महिला"),
}

Row = dict[str, Any]


@dataclass
class Table:
    """Rows under the names of their fields, before it is known which kind of file they become."""

    what: str  # entries | games
    fields: tuple[str, ...]
    rows: list[Row] = field(default_factory=list)


def _word(pair: tuple[str, ...], lang: str) -> str:
    return pair[1 if lang == "hi" else 0]


def _one_name(text: Any) -> str:
    """A comma in a name would make two people of it when the file comes back."""
    return " ".join(re.sub(r"[,;|]+", " ", clean(text)).split())


# --- Entries --------------------------------------------------------------------------------------


def entries(
    festival: Festival,
    *,
    staff: bool,
    hindi: bool = False,
    game: UUID | None = None,
    group: UUID | None = None,
    lang: str = "en",
) -> Table:
    """One row for each person in each group. Without ``staff`` it holds nothing private."""
    fields: list[str] = []
    for name in FOR_ALL:
        fields.append(name)
        if hindi and name in IN_HINDI:
            fields.append(IN_HINDI[name])
    fields += ["person_number", *(FOR_STAFF if staff else ())]
    found = (
        EventRegistration.objects.filter(category__module__festival=festival)
        .select_related("category__module", "member", "team__lasting_team__game")
        .prefetch_related("team__members__member")
        .order_by(
            "category__module__display_order",
            "category__module__name",
            "category__module",
            "category__created_at",
            "category__name",
            "category",
            "seed_number",
            "created_at",
            "pk",
        )
    )
    if not staff:
        found = found.filter(status__in=ACTIVE)
    if game is not None:
        found = found.filter(category__module=game)
    if group is not None:
        found = found.filter(category=group)
    out = Table("entries", tuple(fields))
    everybody = list(found)
    over = _over(everybody) if staff else {}
    for entry in everybody:
        rows = _people_of(entry, lang)
        gone = over.get(entry.pk, set())
        if gone:
            rows = [
                (m, {**row, "partner": ""}) for m, row in rows if _who_it_is(m, row) not in gone
            ]
        for member, row in rows:
            if staff:
                row.update(
                    status=words.said(words.STATUS, entry.status, lang),
                    notes=entry.notes,
                    performance_title=clean(entry.performance_title),
                )
                if entry.needs_partner:
                    row["wished_partner"] = clean(entry.requested_partner_name)
                if member is not None:
                    row.update(_private(member, lang))
            out.rows.append(row)
    return out


def _who_it_is(member: MemberProfile | None, row: Row) -> Any:
    return member.pk if member is not None else name_key(row.get("full_name", ""))


def _over(entries: list[EventRegistration]) -> dict[UUID, set[Any]]:
    """Who entered alone and is in a pair by now has two entries in the group, and the first says
    "Withdrawn". So does a team that went and came again. A list that names both says of somebody
    who plays that they do not. For each entry: whom another one speaks for."""
    speaks: set[tuple[Any, Any]] = set()
    over: dict[UUID, set[Any]] = {}
    newest = sorted(entries, key=lambda e: (e.status in ACTIVE, e.created_at), reverse=True)
    for entry in newest:
        rows = _people_of(entry, "en")
        if entry.team is not None and entry.category.entry_type != Entry.DOUBLES:
            # Its own name counts: two teams can have the same name in Hindi.
            own = team_keys(entry.team.name)
            who = {*own, *team_keys(entry.team.name_hi)}
            gone = any((entry.category_id, key) in speaks for key in own)
            over[entry.pk] = {_who_it_is(m, row) for m, row in rows} if gone else set()
        else:
            who = {_who_it_is(m, row) for m, row in rows}
            over[entry.pk] = {one for one in who if (entry.category_id, one) in speaks}
        if entry.status in ACTIVE:
            over[entry.pk] = set()
        speaks |= {(entry.category_id, one) for one in who}
    return over


def _people_of(entry: EventRegistration, lang: str) -> list[tuple[MemberProfile | None, Row]]:
    group = entry.category
    place = {
        "entry": entry.pk,
        "activity": group.module.display_name,
        "activity_hi": group.module.name_hi,
        "group": group.display_name,
        "group_hi": group.name_hi,
    }
    if entry.member is not None:
        partner = _word(words.LOOKING, lang) if entry.needs_partner else ""
        return [(entry.member, {**place, **_person(entry.member), "partner": partner})]
    team = entry.team
    if team is None:
        return []
    people = as_in_name(team, list(team.members.all()), group.entry_type)
    if group.entry_type == Entry.DOUBLES:
        shown = [_who(p) for p in people]
        return [
            (p.member, {**place, **row, "partner": _other_names(shown, n)})
            for n, (p, row) in enumerate(zip(people, shown, strict=True))
        ]
    place |= {"team": clean(team.name), "team_hi": clean(team.name_hi)}
    people = [p for p in people if not is_the_team(p, team)]
    roles = roles_in(team)
    codes = {p.pk: codes_of(p, team, roles) for p in people}
    rank = {role.get("code"): n for n, role in enumerate(roles[:2])}

    def order(p: TeamMember) -> tuple[int, str]:
        return min((rank.get(c, 2) for c in codes[p.pk]), default=2), name_key(p.display_name)

    rows = [
        (p.member, {**place, **_who(p), "role": _roles(p, roles, codes[p.pk], lang)})
        for p in sorted(people, key=order)
    ]
    return rows or [(None, place)]


def _other_names(people: list[Row], this: int) -> str:
    return " & ".join(p["full_name"] for n, p in enumerate(people) if n != this)


def _roles(place: TeamMember, roles: list[dict[str, Any]], codes: list[str], lang: str) -> str:
    return ", ".join(role_name(roles, c, lang) for c in codes) or clean(place.role_label)


def _who(place: TeamMember) -> Row:
    if place.member is not None:
        return _person(place.member)
    name, facts = split_name(place.guest_name, loose=True)
    if set(facts) == {"village_unit"}:
        return {"full_name": _one_name(name), "village_unit": facts["village_unit"]}
    return {"full_name": _one_name(place.guest_name)}


def _person(member: MemberProfile) -> Row:
    return {
        "full_name": _one_name(member.full_name),
        "full_name_hi": _one_name(member.full_name_hi),
        "village_unit": clean(member.village_unit),
        "village_unit_hi": clean(member.village_unit_hi),
        "person_number": person_number(member),
    }


def _private(member: MemberProfile, lang: str) -> Row:
    gender = GENDER.get(member.gender)
    return {
        "gender": _word(gender, lang) if gender else "",
        "age": member.approx_age,
        "date_of_birth": member.date_of_birth,
        "father_or_spouse_name": clean(member.father_or_spouse_name),
        "phone": _phone(member.phone),
        "district": clean(member.district),
        "email": clean(member.email),
    }


def _phone(phone: str) -> str:
    """The ten digits that people know. With a plus in front, Excel takes it for a sum."""
    return phone.removeprefix("+91") if re.fullmatch(r"\+91\d{10}", phone or "") else phone or ""


# --- Games ----------------------------------------------------------------------------------------


def games(festival: Festival, *, game: UUID | None = None, lang: str = "en") -> Table:
    """One row for each group, with everything the page of the game asks for."""
    found = ActivityModule.objects.filter(festival=festival)
    if game is not None:
        found = found.filter(pk=game)
    out = Table("games", (*OF_A_GAME, *OF_A_GROUP, *RULES))
    for one in found.prefetch_related("categories__division").order_by(
        "display_order", "name", "pk"
    ):
        about = _about_game(one, lang)
        groups: Iterable[EventCategory] = sorted(
            one.categories.all(), key=lambda g: (g.created_at, g.name, str(g.pk))
        )
        rows = [{**about, **_about_group(g, lang)} for g in groups]
        out.rows += rows or [about]
    return out


def _about_game(game: ActivityModule, lang: str) -> Row:
    config = game.template_config or {}
    return {
        "activity": game.display_name,
        "activity_hi": game.name_hi,
        "kind": words.said(words.KIND, game.kind, lang),
        "style": words.said(words.STYLE, game.template_type, lang),
        "best_of": config.get("best_of"),
        "points_to_win": config.get("points_to_win"),
        "overs": config.get("overs_per_side"),
        "last_date": day_of(game.entries_close_at) if game.entries_close_at else None,
        "rules": (game.rules_summary or "").strip(),
        "rules_hi": (game.rules_summary_hi or "").strip(),
    }


def _about_group(group: EventCategory, lang: str) -> Row:
    gender, low, high = limits_of(group)
    kind = Entry.TEAM if group.entry_type == Entry.GROUP else group.entry_type
    teams = kind == Entry.TEAM
    return {
        "group": group.display_name,
        "group_hi": group.name_hi,
        "play_format": words.said(words.ENTRY, kind, lang),
        "for_whom": words.said(words.FOR, gender, lang),
        "age_from": low,
        "age_to": high,
        "played_as": words.said(words.PLAYED, group.format, lang),
        "places": place_limit(group),
        "playing": group.playing if teams else None,
        "squad_min": group.squad_min if teams else None,
        "squad_max": group.squad_max if teams else None,
        "open": _word(words.YES if group.registration_open else words.NO, lang),
    }
