"""The printed sheet of the cash counter: everyone who has a fee, once, with the amount.

People who owe no fee are listed too, so nobody asks them for money (spec 035).

It says what is expected, never what came in: coordinators write that on the paper (ADR 0002).
"""

from __future__ import annotations

from collections.abc import Collection, Iterator
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from accounts.models import MemberProfile
from accounts.services.person_numbers import person_number
from events.models import EventRegistration, Festival
from events.services.fees import effective_fee_billing_basis, is_team_fee, team_payer
from events.services.invoices import _Book, _make_missing, _make_missing_teams


@dataclass(frozen=True)
class _Due:
    reg: EventRegistration
    kind: str  # "member", "name" for a player without a card, "team" for one fee per team
    who: Any
    amount: int
    waived: bool = False


def _dues(festival: Festival, book: _Book) -> Iterator[_Due]:
    """Every fee of the event once: who owes it and for which entry."""
    seen: set[tuple[Any, ...]] = set()
    for reg in sorted(
        book.regs, key=lambda r: (r.category.module.display_order, r.category.module.name)
    ):
        module = reg.category.module
        if not module.entry_fee_amount:
            continue
        people: list[tuple[str, Any]] = []
        if reg.member_id is not None:
            people = [("member", reg.member_id)]
        elif reg.team is not None and is_team_fee(
            effective_fee_billing_basis(festival, module), reg
        ):
            places = list(reg.team.members.all())
            payer = team_payer(reg, book.freed)
            if payer is not None and payer.member_id is not None:
                people = [("member", payer.member_id)]
            elif payer is not None or not places:
                people = [("team", reg.team_id)]
            people += [("member", p.member_id) for p in places if p.member_id in book.freed]
        elif reg.team is not None:
            people = [
                ("member", p.member_id) if p.member_id else ("name", p.id)
                for p in reg.team.members.all()
            ]
        for kind, who in people:
            unit = (kind, who, *book.unit(reg))
            if unit in seen:
                continue
            seen.add(unit)
            waived = kind == "member" and who in book.freed
            yield _Due(reg, kind, who, 0 if waived else int(module.entry_fee_amount), waived)


def cash_sheet(festival: Festival, module_ids: Collection[UUID] = ()) -> dict[str, Any]:
    """A line for each person with a fee, cards or not. The total is the sum of all invoices."""
    book = _Book(festival)
    lines: dict[tuple[str, Any], dict[str, Any]] = {}
    first: dict[tuple[str, Any], EventRegistration] = {}
    for due in _dues(festival, book):
        module = due.reg.category.module
        if module_ids and module.id not in module_ids:
            continue
        key = (due.kind, due.who)
        first.setdefault(key, due.reg)
        line = lines.setdefault(
            key,
            {
                "number": "",
                "person_number": "",
                "name": "",
                "name_hi": "",
                "village_unit": "",
                "village_unit_hi": "",
                "team_name": "",
                "games": [],
                "amount": 0,
                "waived": due.waived,
            },
        )
        line["amount"] += due.amount
        line["games"].append({"name": module.name, "name_hi": module.name_hi or ""})

    people = MemberProfile.objects.in_bulk([who for kind, who in lines if kind == "member"])
    numbers = _make_missing(festival, book)
    by_team = [first[key] for key in lines if key[0] != "member"]
    team_numbers = _make_missing_teams(festival, by_team)
    for key, line in lines.items():
        kind, who = key
        reg = first[key]
        if kind == "member":
            member = people[who]
            line.update(
                number=numbers[who].number if who in numbers else "",
                person_number=person_number(member),
                name=member.full_name,
                name_hi=member.full_name_hi or "",
                village_unit=member.village_unit or "",
                village_unit_hi=member.village_unit_hi or "",
            )
            continue
        assert reg.team is not None
        invoice = team_numbers.get(reg.id)
        line.update(number=invoice.number if invoice else "", team_name=reg.team.name)
        if kind == "team":
            line["name"], line["name_hi"] = reg.team.name, reg.team.name_hi or ""
            continue
        line["name"] = next(p.display_name for p in reg.team.members.all() if p.id == who)
        captain = reg.team.captain_member
        if captain is not None:
            line["village_unit"] = captain.village_unit or ""
            line["village_unit_hi"] = captain.village_unit_hi or ""
    rows = sorted(
        lines.values(),
        key=lambda r: (r["village_unit"].casefold(), r["name"].casefold(), r["number"]),
    )
    return {"rows": rows, "total": sum(r["amount"] for r in rows)}
