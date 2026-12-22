"""Spec 031 Part D (T017, T020): the public live score of a match scored ball by ball."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from accounts.models import MemberProfile
from events.models import Festival, Match
from events.tests.test_balls import SCRIPTS, _real_ids
from events.tests.test_scorecards import _admin, _patch, _with_lineups

PRIVATE_KEYS = ("phone", "email", "address", "date_of_birth", "district", "father")


def _scored_match() -> tuple[Match, list[str], list[str]]:
    match, bat, bowl = _with_lineups()
    script = SCRIPTS[0]
    # Stop one ball before the end so the chase is still live.
    payload = {
        "balls": _real_ids(script["balls"], bat, bowl)[:-1],
        "ball_setup": script["setup"],
        "reduced_overs": script["over_limit"],
    }
    res = _patch(_admin(), match, payload, status="IN_PROGRESS")
    assert res.status_code == 200, res.json()
    return Match.objects.get(pk=match.pk), bat, bowl


@pytest.mark.django_db
def test_anyone_sees_the_live_score_with_names_and_no_contact_details() -> None:
    match, bat, bowl = _scored_match()
    MemberProfile.objects.filter(pk__in=bat + bowl).update(
        phone="+919800001234", email="player@samaj.test"
    )
    res = APIClient().get(f"/api/v1/matches/{match.id}/live/")
    assert res.status_code == 200, res.content
    body = res.json()
    assert res["Cache-Control"] == "no-cache"
    assert body["unchanged"] is False and body["version"] == str(match.version)
    assert body["innings"] == 2 and body["batting_side"] == "B" and body["has_balls"] is True
    assert (body["runs"], body["wickets"], body["overs"]) == (22, 0, "1.4")
    assert body["target"] == 26 and body["need_runs"] == 4
    assert body["striker"]["name"] and body["bowler"]["name"]
    assert body["recent_balls"] and len(body["recent_balls"]) <= 12
    assert body["match_over"] is False
    text = res.content.decode()
    assert "9800001234" not in text and "@samaj.test" not in text
    for key in PRIVATE_KEYS:
        assert f'"{key}' not in text


@pytest.mark.django_db
def test_the_same_version_gets_a_short_unchanged_reply() -> None:
    match, _, _ = _scored_match()
    res = APIClient().get(f"/api/v1/matches/{match.id}/live/?v={match.version}")
    assert res.status_code == 200
    assert res.json() == {"version": str(match.version), "unchanged": True}

    old = APIClient().get(f"/api/v1/matches/{match.id}/live/?v={match.version - 1}")
    assert old.json()["unchanged"] is False and old.json()["runs"] == 22


@pytest.mark.django_db
def test_a_match_of_a_hidden_event_is_not_found() -> None:
    match, _, _ = _scored_match()
    Festival.objects.filter(pk=match.category.module.festival_id).update(is_published=False)
    res = APIClient().get(f"/api/v1/matches/{match.id}/live/")
    assert res.status_code == 404
