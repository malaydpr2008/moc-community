"""Spec 011 Part B: who can join a group, and whether entries are open.

A group (EventCategory) may point to a library group (Division) with an age range and a gender.
Age is counted on the event's first day. A member whose age or gender is not known may still
join; the reply says so. Groups without a library group use the old age band / gender filters.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from django.utils import timezone

from accounts.models import MemberProfile, community_today
from events.models import ActivityModule, EventCategory, EventRegistration, Festival

ACTIVE = (EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN)
KNOWN_GENDERS = (MemberProfile.Gender.MALE, MemberProfile.Gender.FEMALE)


@dataclass
class Fit:
    problems: list[str] = field(default_factory=list)  # "age", "gender": does not fit
    unknown: list[str] = field(default_factory=list)  # "age", "gender": not known, allowed

    @property
    def ok(self) -> bool:
        return not self.problems


def event_day(category: EventCategory) -> date:
    """The day ages are counted on: the event's first day, else today."""
    return category.module.festival.start_date or community_today()


def age_on(dob: date | None, day: date) -> int | None:
    if dob is None:
        return None
    return day.year - dob.year - ((day.month, day.day) < (dob.month, dob.day))


def effective_age(member: MemberProfile, day: date) -> int | None:
    """Spec 023: exact age from DOB when set, else fallback approximate age."""
    exact = age_on(member.date_of_birth, day)
    if exact is not None:
        return exact
    return member.approx_age


def _old_band(member: MemberProfile, day: date) -> str:
    """The old fixed age band, counted on the event day when DOB or approx_age is known."""
    age = effective_age(member, day)
    if age is None:
        return member.age_group or ""
    bands = MemberProfile.AgeGroup
    if age < 12:
        return bands.UNDER_12
    if age < 16:
        return bands.UNDER_16
    if age < 19:
        return bands.UNDER_19
    if age >= 45:
        return bands.SENIOR_45_PLUS
    return bands.OPEN


def fits(member: MemberProfile, category: EventCategory) -> Fit:
    """Does the member fit the group? Missing details are allowed and reported."""
    out = Fit()
    gender_known = member.gender in KNOWN_GENDERS
    # Spec 022: modular category snapshot limits take precedence when present.
    has_modular_snapshot = (
        category.age_min is not None
        or category.age_max is not None
        or bool(category.module_signature)
    )
    if has_modular_snapshot:
        if category.age_min is not None or category.age_max is not None:
            age = effective_age(member, event_day(category))
            if age is None:
                out.unknown.append("age")
            elif (category.age_min is not None and age < category.age_min) or (
                category.age_max is not None and age > category.age_max
            ):
                out.problems.append("age")
        if category.gender_filter in KNOWN_GENDERS:
            if not gender_known:
                out.unknown.append("gender")
            elif member.gender != category.gender_filter:
                out.problems.append("gender")
        return out
    division = category.division
    if division is not None:
        if division.age_min is not None or division.age_max is not None:
            age = effective_age(member, event_day(category))
            if age is None:
                out.unknown.append("age")
            elif (division.age_min is not None and age < division.age_min) or (
                division.age_max is not None and age > division.age_max
            ):
                out.problems.append("age")
        if division.gender:
            if not gender_known:
                out.unknown.append("gender")
            elif member.gender != division.gender:
                out.problems.append("gender")
        return out
    if category.age_group_filter:
        band = _old_band(member, event_day(category))
        if not band:
            out.unknown.append("age")
        elif band != category.age_group_filter:
            out.problems.append("age")
    if category.gender_filter:
        if not gender_known:
            out.unknown.append("gender")
        elif member.gender != category.gender_filter:
            out.problems.append("gender")
    return out


def effective_entries_close_at(module: ActivityModule) -> datetime | None:
    """Spec 028 (FR-008): the activity's own closing time, else the event's."""
    return module.entries_close_at or module.festival.entries_close_at


def entries_state(category: EventCategory, now: datetime | None = None) -> str:
    """open / staff_only / not_yet / closed / full, for members joining themselves."""
    festival: Festival = category.module.festival
    now = now or timezone.now()
    if not festival.is_published or not category.registration_open or festival.lists_locked:
        return "closed"
    if festival.who_can_join == Festival.WhoCanJoin.STAFF:
        return "staff_only"
    if festival.entries_open_at and now < festival.entries_open_at:
        return "not_yet"
    closes_at = effective_entries_close_at(category.module)
    if closes_at and now >= closes_at:
        return "closed"
    if category.max_participants and category.module.kind != ActivityModule.Kind.FUN:
        taken = category.registrations.filter(status__in=ACTIVE).count()
        if taken >= category.max_participants:
            return "full"
    return "open"


def draw_made(category: EventCategory) -> bool:
    """Matches or a performance order exist: members can no longer withdraw themselves."""
    return category.matches.exists() or category.performances.exists()


def my_entry(member: MemberProfile, category: EventCategory) -> EventRegistration | None:
    """The member's active entry here: their own, or a pair / team they play in."""
    return (
        category.registrations.filter(status__in=ACTIVE).filter(member=member).first()
        or category.registrations.filter(status__in=ACTIVE, team__members__member=member).first()
    )


def can_withdraw(member: MemberProfile, registration: EventRegistration) -> bool:
    if registration.category.module.festival.lists_locked or draw_made(registration.category):
        return False
    if registration.member_id == member.pk:
        return True
    team = registration.team
    return team is not None and team.captain_member_id == member.pk


def join_check(member: MemberProfile | None, category: EventCategory) -> dict:
    """What the Join button should say for this person."""
    state = entries_state(category)
    reply: dict = {
        "state": state,
        "problems": [],
        "unknown": [],
        "registration_id": None,
        "can_withdraw": False,
        "lists_locked": category.module.festival.lists_locked,
        "opens_at": category.module.festival.entries_open_at,
        "closes_at": effective_entries_close_at(category.module),
    }
    if member is None:
        if state == "open":
            reply["state"] = "sign_in"
        return reply
    entry = my_entry(member, category)
    if entry is not None:
        reply.update(
            state="joined", registration_id=entry.pk, can_withdraw=can_withdraw(member, entry)
        )
        return reply
    fit = fits(member, category)
    reply["unknown"] = fit.unknown
    if category.entry_type == EventCategory.EntryType.SOLO and not fit.ok:
        reply["problems"] = fit.problems
        if state == "open":
            reply["state"] = "not_fit"
    return reply


def is_coed_doubles_category(category: EventCategory) -> bool:
    """Return True for a co-ed DOUBLES category (ungendered GROUP or no GROUP row attached)."""
    if category.entry_type != EventCategory.EntryType.DOUBLES:
        return False
    if category.gender_filter:
        return False
    if category.division_id is not None:
        division = category.division
        if division is not None and division.gender:
            return False
    prefetched = getattr(category, "_prefetched_objects_cache", None)
    if prefetched is not None and "source_modules" in prefetched:
        group_mods = [m for m in prefetched["source_modules"] if m.dimension == "GROUP"]
    else:
        group_mods = list(category.source_modules.filter(dimension="GROUP"))
    if not group_mods:
        return True
    return any(m.gender == "" for m in group_mods)


def check_mixed_doubles_warning(
    category: EventCategory,
    member_a: MemberProfile | None,
    member_b: MemberProfile | None,
) -> dict[str, Any] | None:
    """Return a non-blocking warning when two partners share a known gender in co-ed Doubles."""
    if not is_coed_doubles_category(category):
        return None
    if member_a is None or member_b is None:
        return None
    if (
        member_a.gender in KNOWN_GENDERS
        and member_b.gender in KNOWN_GENDERS
        and member_a.gender == member_b.gender
    ):
        return {
            "code": "mixed_doubles_same_gender",
            "genders": [member_a.gender, member_b.gender],
        }
    return None
