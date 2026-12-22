"""Spec 027 FR-026/FR-035: which answers a phone may keep, and helpers for sign-up tests."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

import pytest
from django.urls import get_resolver
from rest_framework.test import APIClient

from accounts.models import MemberProfile
from core.offline_copies import MAY_KEEP, NEVER_KEEP, SAME_FOR_EVERYONE, VISITORS_ONLY
from events.models import (
    EventRegistration,
    Team,
    TeamMember,
)
from events.services import intake
from events.tests.test_moves_and_rejoins import (
    PER_ACTIVITY,
    _entry,
    _env,
    _guest,
)
from events.tests.test_registration_excel import _user_client

pytestmark = pytest.mark.django_db


def _cat(env: dict[str, Any], entry_type: str) -> str:
    return next(k for k, c in env["cats"].items() if c.entry_type == entry_type)


def _open(basis: str = PER_ACTIVITY) -> dict[str, Any]:
    env = _env(basis)
    env["festival"].public_intake_open = True
    env["festival"].is_published = True
    env["festival"].save()
    return env


def _sign_up(env: dict[str, Any], cat: str, **item: Any) -> Any:
    request, _ = intake.submit_intake(
        festival=env["festival"],
        data={
            "full_name": "Zed First",
            "phone": "9876500011",
            "gender": "MALE",
            "approx_age": 30,
            "village_unit": "Village One",
            "father_or_spouse_name": "Father First",
            "items": [{"category_id": str(env["cats"][cat].id), **item}],
        },
    )
    assert request.status == "AUTO_ADDED", request.warnings
    return request


def _pair(env: dict[str, Any], *people: MemberProfile | str) -> EventRegistration:
    cat = env["cats"][_cat(env, "DOUBLES")]
    team = Team.objects.create(category=cat, name="The pair")
    for person in people:
        if isinstance(person, str):
            TeamMember.objects.create(team=team, guest_name=person)
        else:
            TeamMember.objects.create(team=team, member=person)
    return EventRegistration.objects.create(category=cat, team=team)


# --- offline copies (027 FR-026/FR-035) ---------------------------------------------------------


def _api_paths() -> list[tuple[str, str]]:
    def walk(patterns: Any, prefix: str = "") -> Any:
        for p in patterns:
            path = prefix + str(p.pattern)
            if hasattr(p, "url_patterns"):
                yield from walk(p.url_patterns, path)
            else:
                view = getattr(p.callback, "view_class", None) or getattr(p.callback, "cls", None)
                yield path, getattr(view, "__name__", "")

    return [(p, v) for p, v in walk(get_resolver().url_patterns) if p.startswith("api/")]


def test_every_view_on_the_keep_lists_exists() -> None:
    known = {view for _, view in _api_paths()}
    assert (SAME_FOR_EVERYONE | VISITORS_ONLY) - known == set()
    assert SAME_FOR_EVERYONE.isdisjoint(VISITORS_ONLY)


@pytest.mark.parametrize("who", ["visitor", "member", "admin"])
def test_answers_a_phone_may_keep_hold_no_private_details(who: str) -> None:
    env = _open()
    fest, cat = env["festival"], env["cats"][_cat(env, "SOLO")]
    person = _guest("Ax One", "9876500013")
    person.father_or_spouse_name = "SECRET-father"
    person.district = "SECRET-district"
    person.address = "SECRET-address"
    person.email = "secret@example.test"
    person.date_of_birth = date(1991, 2, 3)
    person.save()
    reg = _entry(env, _cat(env, "SOLO"), person, notes="SECRET-notes")

    client = {
        "visitor": APIClient,
        "member": lambda: _user_client("plain@example.test", "Plain Member", None)[0],
        "admin": lambda: env["client"],
    }[who]()
    client.raise_request_exception = False
    ids = {
        "slug": fest.slug,
        "category_id": str(cat.id),
        "registration_id": str(reg.id),
        "module_slug": cat.module.slug,
        "module_id": str(cat.module_id),
        "member_id": str(person.id),
        "festival_id": str(fest.id),
    }
    kept = 0
    for path, _view in _api_paths():
        url = re.sub(r"<(?:\w+:)?(\w+)>", lambda m: ids.get(m.group(1), "zz"), path)
        res = client.get(f"/{url}")
        rule = res.headers.get("Cache-Control", "")
        assert rule, url
        if "public" not in rule:
            assert "no-store" in rule, (url, rule)
            continue
        kept += 1
        body = res.content.decode()
        for private in ("SECRET", "9876500013", "secret@", "1991-02-03"):
            assert private not in body, (url, private)
    assert kept > 15


def test_the_shared_sheet_address_is_kept_for_visitors_only() -> None:
    env = _open()
    url = f"/api/v1/festivals/{env['festival'].slug}/participant-sheet/"
    assert APIClient().get(url)["Cache-Control"] == MAY_KEEP
    assert env["client"].get(url)["Cache-Control"] == NEVER_KEEP
    assert APIClient().get("/api/v1/festivals/not-there/")["Cache-Control"] == NEVER_KEEP
