"""Spec 076: a made-up event, and short words for bringing a file in and looking at the result."""

from __future__ import annotations

import csv
import io
from datetime import date, timedelta
from typing import Any

from openpyxl import Workbook

from accounts.models import MemberProfile
from accounts.services.guests import create_guest_profile
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    LastingTeam,
    LastingTeamPlayer,
    Team,
    TeamGame,
    TeamMember,
)
from events.services.files.bring import Source, check_file, save_file

DAY = date(2030, 1, 2)
Entry = EventRegistration


def made_up_event(slug: str = "meet", **more: Any) -> Festival:
    values = {"title": "Meet", "start_date": DAY, "end_date": DAY, "is_published": True, **more}
    return Festival.objects.create(slug=slug, **values)


def game(fest: Festival, name: str, *groups: Any, **more: Any) -> ActivityModule:
    """``groups``: a name, or (name, entry type, settings)."""
    values = {"template_type": "WIN_DRAW_LOSS", "display_order": fest.modules.count(), **more}
    module = ActivityModule.objects.create(festival=fest, name=name, **values)
    for place, group in enumerate(groups, 1):
        label, kind, settings = group if isinstance(group, tuple) else (group, "SOLO", {})
        made = EventCategory.objects.create(
            module=module, name=label, entry_type=kind, **{"format": "KNOCKOUT", **settings}
        )
        # The clock of Windows moves in steps, so two groups could have been made at one time.
        in_order = module.created_at + timedelta(microseconds=place)
        EventCategory.objects.filter(pk=made.pk).update(created_at=in_order)
    return module


def group(fest: Festival, name: str, label: str) -> EventCategory:
    return EventCategory.objects.get(module__festival=fest, module__name=name, name=label)


def card(name: str, **more: Any) -> MemberProfile:
    person = create_guest_profile(full_name=name, phone=more.pop("phone", ""))
    for key, value in more.items():
        setattr(person, key, value)
    person.save()
    return person


def enter(where: EventCategory, *people: Any, name: str = "", **more: Any) -> EventRegistration:
    """One person, a pair or a team; a text is a player who is only a name."""
    if where.entry_type == "SOLO" or (where.entry_type == "DOUBLES" and len(people) == 1):
        return Entry.objects.create(category=where, member=people[0], **more)
    names = [p if isinstance(p, str) else p.full_name for p in people]
    page = more.pop("page", None)
    team = Team.objects.create(
        category=where,
        name=name or " & ".join(names),
        lasting_team=page,
        name_hi=more.pop("hi", ""),
    )
    for person in people:
        who = {"guest_name": person} if isinstance(person, str) else {"member": person}
        TeamMember.objects.create(team=team, **who)
        if page is not None and not isinstance(person, str):
            LastingTeamPlayer.objects.create(team=page, member=person)
    return Entry.objects.create(category=where, team=team, **more)


def team_page(name: str, game_name: str, *people: MemberProfile, playing: int = 3) -> LastingTeam:
    roles = [
        {"code": "captain", "en": "Captain", "hi": "कप्तान", "one": True},
        {"code": "vice_captain", "en": "Vice-captain", "hi": "उप-कप्तान", "one": True},
        {"code": "keeper", "en": "Keeper", "hi": "रक्षक"},
    ]
    kind, _ = TeamGame.objects.get_or_create(
        name=game_name, defaults={"playing": playing, "squad_max": 5, "roles": roles}
    )
    page = LastingTeam.objects.create(game=kind, name=name)
    for person in people:
        LastingTeamPlayer.objects.create(team=page, member=person)
    return page


# --- Files ---------------------------------------------------------------------------------------


def excel(*rows: list[Any], **sheets: list[list[Any]]) -> bytes:
    book = Workbook()
    first = book.active
    for row in rows:
        first.append(row)
    for name, lines in sheets.items():
        page = book.create_sheet(name.replace("_", " "))
        for row in lines:
            page.append(row)
    if not rows and sheets:
        book.remove(first)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def comma(*rows: list[Any], mark: str = ",", encoding: str = "utf-8-sig") -> bytes:
    out = io.StringIO()
    csv.writer(out, delimiter=mark).writerows(rows)
    return out.getvalue().encode(encoding)


def source(what: str | bytes, name: str = "", game_id: Any = "") -> Source:
    if isinstance(what, bytes):
        return Source(name=name or "list.xlsx", content=what, game_id=str(game_id))
    return Source(name=name, text=what, game_id=str(game_id))


def check(fest: Festival, what: str | bytes, answers: dict[str, str] | None = None, **more: Any):
    lang = more.pop("lang", "en")
    return check_file(fest, source(what, **more), actor=None, answers=answers, lang=lang)


def bring(fest: Festival, what: str | bytes, say: dict[str, str] | None = None, **more: Any):
    """Check, answer, save. ``say``: the answer for a kind of question; else the suggestion."""
    answers: dict[str, str] = {}
    for _ in range(5):
        result = check(fest, what, answers, **more)
        open_ones = [q for q in result["questions"] if not q["answer"]]
        fresh = {}
        for q in open_ones:
            wanted = (say or {}).get(q["kind"])
            if wanted is None and q["needed"]:
                wanted = q["suggest"]
                assert wanted, f"no suggestion for {q}"
            if wanted is not None:
                fresh[q["id"]] = wanted
        if not fresh:
            break
        answers.update(fresh)
    return save_file(
        fest,
        source(what, **{k: v for k, v in more.items() if k != "lang"}),
        actor=None,
        answers=answers,
        seal=result["seal"],
        lang=more.get("lang", "en"),
    )


# --- What came of it -----------------------------------------------------------------------------


def asked(result: dict[str, Any]) -> list[str]:
    return [q["kind"] for q in result["questions"]]


def left(result: dict[str, Any]) -> list[tuple[int, str]]:
    return [(x["line"], x["why"]) for x in result["left"] if x["why"] != "title"]


def new(result: dict[str, Any]) -> dict[str, int]:
    """Only what is not on the site already."""
    counts = result["counts"]
    return {k: v for k, v in counts.items() if v and not k.endswith("_same") and k != "left"}


def notes(result: dict[str, Any]) -> set[str]:
    """The codes of all notes, wherever they stand."""
    found: set[str] = set()

    def look(thing: Any) -> None:
        if isinstance(thing, dict):
            found.update(n["code"] for n in thing.get("notes", []))
            for value in thing.values():
                look(value)
        elif isinstance(thing, list):
            for value in thing:
                look(value)

    look(result["games"])
    return found


def on_site(fest: Festival) -> list[str]:
    """`Game · Group · Team: players`, one line for each entry that takes part."""
    out = []
    for e in (
        Entry.objects.filter(category__module__festival=fest)
        .exclude(status="WITHDRAWN")
        .select_related("category__module", "team__captain_member", "member")
    ):
        where = f"{e.category.module.name} · {e.category.name}"
        if e.team is None:
            looking = " ?" if e.needs_partner else ""
            out.append(f"{where} · {e.member.full_name}{looking}")
            continue
        lead = e.team.captain_member_id if e.category.entry_type != "DOUBLES" else None
        names = sorted(
            p.display_name + ("*" if lead and p.member_id == lead else "")
            for p in e.team.members.all()
        )
        named = "" if e.category.entry_type == "DOUBLES" else f"{e.team.name}: "
        between = " & " if e.category.entry_type == "DOUBLES" else ", "
        out.append(f"{where} · {named}{between.join(names)}")
    return sorted(out)


def people() -> list[str]:
    rows = MemberProfile.objects.filter(deleted_at__isnull=True)
    return sorted(rows.values_list("full_name", flat=True))
