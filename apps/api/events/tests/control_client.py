"""A made-up event with matches, a race and a stage program, for the tests of quick control."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from events import models as m
from events.services.current import today

Role = RoleAssignment.Role
Client = tuple[APIClient, MemberProfile]


def local(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(
        day.year, day.month, day.day, hour, minute, tzinfo=ZoneInfo(settings.COMMUNITY_TIME_ZONE)
    )


def began_yesterday(event: m.Festival) -> None:
    """Just after midnight, a tap of an hour ago was made on the day before."""
    event.start_date -= timedelta(days=1)
    event.save(update_fields=["start_date"])


def make_event(starts_in: int = 0, *, status: str = "REGISTRATION_CLOSED") -> m.Festival:
    start = today() + timedelta(days=starts_in)
    return m.Festival.objects.create(
        title="Fair",
        slug="fair",
        is_published=True,
        status=status,
        start_date=start,
        end_date=start + timedelta(days=1),
    )


def make_game(event: m.Festival, name: str = "Net game", **more: Any) -> m.ActivityModule:
    more.setdefault("template_type", m.ActivityModule.TemplateType.SETS_POINTS)
    return m.ActivityModule.objects.create(festival=event, name=name, **more)


def make_entries(category: m.EventCategory, count: int) -> list[m.EventRegistration]:
    return [
        m.EventRegistration.objects.create(
            category=category,
            member=MemberProfile.objects.create(
                full_name=f"{category.name} player {n}",
                phone=f"+9198765{category.pk.int % 1000:03d}{n:02d}",
            ),
        )
        for n in range(1, count + 1)
    ]


def make_knockout(module: m.ActivityModule) -> dict[str, m.Match]:
    """Two semi-finals on two courts, and a final that waits for them."""
    group = m.EventCategory.objects.create(module=module, name="Open", format="KNOCKOUT")
    one, two, three, four = make_entries(group, 4)
    now = timezone.now()
    final = m.Match.objects.create(
        category=group, round_label="Final", round_number=2, scheduled_at=now + timedelta(hours=3)
    )
    semis = [
        m.Match.objects.create(
            category=group,
            round_label="Semi-final",
            bracket_position=i + 1,
            court_or_table=f"Court {i + 1}",
            side_a_registration=a,
            side_b_registration=b,
            next_match=final,
            next_match_slot="AB"[i],
            scheduled_at=now + timedelta(minutes=30),
        )
        for i, (a, b) in enumerate(((one, two), (three, four)))
    ]
    return {"one": semis[0], "two": semis[1], "final": final}


def make_admin(
    event: m.Festival, name: str = "Kavya", area: str = "GAMES", owner: Any = None
) -> Client:
    from events.services import event_admins

    client, person = _person(f"{name.lower()}@example.test", name)
    giver = owner or MemberProfile.objects.create(full_name="Owner")
    event_admins.choose(event, person.pk, area, giver)
    return client, person


def push_one(client: APIClient, entity_id: Any, payload: dict, at: datetime | None = None) -> dict:
    stamp = (at or timezone.now()).isoformat()
    mutation = {
        "mutation_id": str(uuid.uuid4()),
        "entity_type": "ControlAction",
        "entity_id": str(entity_id),
        "operation": "UPSERT",
        "base_version": 0,
        "payload": payload,
        "field_timestamps": {"made_at": stamp},
    }
    res = client.post("/api/v1/sync/push/", {"mutations": [mutation]}, format="json")
    assert res.status_code == 200, res.content
    return res.json()["results"][0]


def act(
    client: APIClient, kind: str, target: Any = None, at: datetime | None = None, **data: Any
) -> dict:
    """One tap. `target` is the match, performance, group or game."""
    names = {
        m.Match: "match_id",
        m.PerformanceEntry: "performance_id",
        m.EventCategory: "category_id",
        m.ActivityModule: "module_id",
    }
    payload = {
        "festival_id": str(m.Festival.objects.get(slug="fair").pk),
        "kind": kind,
        "data": data,
        "made_at": (at or timezone.now()).isoformat(),
    }
    if target is not None:
        payload[names[type(target)]] = str(target.pk)
    return push_one(client, uuid.uuid4(), payload, at)


def won(side: str) -> dict[str, Any]:
    """A final score of a game to 21, best of three, for `act(..., "RESULT", ...)`."""
    one = {"a": 21, "b": 15} if side == "A" else {"a": 15, "b": 21}
    return {"winner": side, "score": {"sets": [one, one]}}


def undo(client: APIClient, done: dict) -> dict:
    return push_one(client, done["entity_id"], {"undone": True})


def code_of(result: dict) -> str:
    return result.get("error_code") or result["status"]
