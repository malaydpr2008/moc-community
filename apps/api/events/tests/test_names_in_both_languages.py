"""Spec 081: a code on a Hindi paper opens the Hindi page of a game. The names stand there in Hindi:
in the draw, in the table, on the stage and among the winners."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from accounts.models import MemberProfile
from events import models as m
from events.tests.control_client import make_entries, make_event, make_game, make_knockout

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clean_cache():  # noqa: ANN202
    cache.clear()
    yield
    cache.clear()


def page(group: m.EventCategory) -> dict[str, Any]:
    return APIClient().get(f"/api/v1/categories/{group.pk}/").json()


def in_hindi(entry: m.EventRegistration, name: str) -> None:
    MemberProfile.objects.filter(pk=entry.member_id).update(full_name_hi=name)


def test_the_draw_and_the_winners_have_both_names() -> None:
    event = make_event(0)
    matches = make_knockout(make_game(event))
    one, two = matches["one"].side_a_registration, matches["one"].side_b_registration
    in_hindi(one, "आशा")
    m.CategoryPodium.objects.create(category=one.category, registration=one, rank=1)
    m.EventCategory.objects.filter(pk=one.category_id).update(winners_published=True)

    answer = page(one.category)
    rows = {row["id"]: row for row in answer["matches"]}
    first = rows[str(matches["one"].pk)]
    assert (first["side_a_name"], first["side_a_name_hi"]) == (one.display_name, "आशा")
    # Nobody wrote it in Hindi: the page shows the other one.
    assert (first["side_b_name"], first["side_b_name_hi"]) == (two.display_name, "")
    assert rows[str(matches["final"].pk)]["side_a_name_hi"] == ""
    assert [(p["name"], p["name_hi"]) for p in answer["podium"]] == [(one.display_name, "आशा")]


def test_the_table_and_the_stage_have_both_names() -> None:
    event = make_event(0)
    league = m.EventCategory.objects.create(
        module=make_game(event), name="League", format="ROUND_ROBIN"
    )
    entry = make_entries(league, 2)[0]
    in_hindi(entry, "बीजू")
    names = {(row["display_name"], row["display_name_hi"]) for row in page(league)["standings"]}
    assert (entry.display_name, "बीजू") in names

    songs = make_game(event, "Songs", template_type="JUDGE_RUBRIC", kind="CULTURAL")
    solo = m.EventCategory.objects.create(module=songs, name="Solo", format="MANUAL")
    singer = make_entries(solo, 1)[0]
    in_hindi(singer, "चेतना")
    m.PerformanceEntry.objects.create(category=solo, registration=singer, status="PERFORMING")
    (row,) = page(solo)["performances"]
    assert (row["performer_name"], row["performer_name_hi"]) == (singer.display_name, "चेतना")


def test_more_matches_ask_the_database_no_more_often() -> None:
    event = make_event(0)
    groups = []
    for size in (4, 12):
        group = m.EventCategory.objects.create(
            module=make_game(event, f"Game {size}"), name=f"Group {size}", format="ROUND_ROBIN"
        )
        entries = make_entries(group, size)
        for a, b in zip(entries[::2], entries[1::2], strict=True):
            m.Match.objects.create(category=group, side_a_registration=a, side_b_registration=b)
        groups.append(group)
    page(groups[0])
    counts = []
    for group in groups:
        with CaptureQueriesContext(connection) as asked:
            page(group)
        counts.append(len(asked))
    assert counts[0] == counts[1]
