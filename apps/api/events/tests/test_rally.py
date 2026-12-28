"""Spec 032 Release C (T044, T045, T047, T048): games in sets scored point by point.

The scripted matches in `fixtures/rally_scripts.json` are counted by hand; web `lib/rally.ts`
replays the same file. Made-up people only.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from rest_framework.test import APIClient

from accounts.models import MemberProfile
from events.models import ActivityModule, Festival, Match
from events.services.innings import slim_score, take_scoring
from events.services.rally import clean_points, clean_setup, replay, rules_from
from events.services.templates import (
    normalize_template_config,
    validate_and_normalize_score_payload,
)
from events.tests.test_balls_sync import _push, _scorer
from events.tests.test_scorecards import _admin, _patch, _with_lineups

SCRIPTS = json.loads(
    (Path(__file__).parent / "fixtures" / "rally_scripts.json").read_text(encoding="utf-8")
)["scripts"]
SETS = ActivityModule.TemplateType.SETS_POINTS
CONFIG = {"best_of": 3, "points_to_win": 25, "rally_scoring": True, "players_per_team": 6}
SETUP = {**rules_from(CONFIG), "serves": ["A"]}


def points(text: str, undo: int = 0) -> list[dict[str, str]]:
    """'A24 B2' -> 24 points for side A, then 2 for side B."""
    sides = "".join(run[0] * int(run[1:]) for run in text.split())
    rows = [{"id": f"p{i}", "side": side} for i, side in enumerate(sides)]
    return rows[: len(rows) - undo]


def _sets_match(config: dict[str, Any] | None = None) -> Match:
    match, *_ = _with_lineups()
    ActivityModule.objects.filter(pk=match.category.module_id).update(
        template_type=SETS,
        template_config=CONFIG if config is None else config,
        live_status=ActivityModule.LiveStatus.LIVE,
    )
    return Match.objects.get(pk=match.pk)


def _payload(text: str, undo: int = 0, setup: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"points": points(text, undo), "rally_setup": setup or SETUP}


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda s: s["name"])
def test_a_scripted_match_equals_the_hand_count(script: dict[str, Any]) -> None:
    out = replay(points(script["points"], script.get("undo", 0)), clean_setup(script["setup"]))
    expect = script["expect"]
    assert [[s["a"], s["b"]] for s in out["sets"]] == expect["sets"]
    assert [out["sets_won_a"], out["sets_won_b"]] == expect["sets_won"]
    assert out["summary"] == expect["summary"]
    assert out["live"] == expect["live"]


def test_a_walkover_keeps_the_points_and_names_the_winner() -> None:
    script = next(s for s in SCRIPTS if s.get("walkover"))
    saved, winner, draw = validate_and_normalize_score_payload(
        template_type=SETS,
        template_config=CONFIG,
        score_payload=_payload(script["points"], setup=script["setup"]),
        side_a_name="Reds",
        side_b_name="Blues",
        status="WALKOVER",
        explicit_winner_side=script["walkover"],
    )
    assert (winner, draw) == ("A", False)
    assert saved["summary"] == "Walkover — Reds"
    assert saved["sets"] == [{"a": 4, "b": 10}] and len(saved["points"]) == 14


def test_rules_come_from_the_game_and_start_at_25_15_and_a_two_point_lead() -> None:
    assert rules_from({}) == {
        "best_of": 3,
        "points": 25,
        "last_points": 15,
        "win_by_two": True,
        "cap": 0,
        "serve_rule": "RALLY",
    }
    assert rules_from({"points_to_win": 21})["cap"] == 30
    assert rules_from({"points_to_win": 21, "points_cap": 0})["cap"] == 0
    assert rules_from({"points_to_win": 21, "allow_doubles": False})["cap"] == 0
    assert rules_from({"points_to_win": 21})["last_points"] == 21
    assert rules_from({"points_to_win": 25, "last_set_points": 25})["last_points"] == 25
    assert rules_from({"points_to_win": 21})["serve_rule"] == "RALLY_WINNER"
    assert rules_from({"points_to_win": 21, "allow_doubles": False})["serve_rule"] == "RALLY"
    assert rules_from({"points_to_win": 11})["serve_rule"] == "TWO_EACH"
    assert rules_from({"points_to_win": 11, "serve_rule": "RALLY"})["serve_rule"] == "RALLY"
    assert normalize_template_config(SETS, {"serve_rule": "TWO_EACH"})["serve_rule"] == "TWO_EACH"
    assert "serve_rule" not in normalize_template_config(SETS, {"serve_rule": "coin"})
    config = normalize_template_config(SETS, {"points_to_win": 25, "last_set_points": "15"})
    assert config["last_set_points"] == 15 and config["rally_scoring"] is False
    with pytest.raises(ValidationError):
        normalize_template_config(SETS, {"last_set_points": 201})


@pytest.mark.parametrize(
    "raw",
    [
        "A",
        [{"id": "1", "side": "C"}],
        [{"side": "A"}],
        [{"id": "1", "side": "A"}, {"id": "1", "side": "B"}],
        [{"id": str(i), "side": "A"} for i in range(1201)],
    ],
    ids=["not a list", "unknown side", "no id", "same point twice", "too many"],
)
def test_broken_point_lists_are_refused(raw: Any) -> None:
    with pytest.raises(ValidationError):
        clean_points(raw)


@pytest.mark.django_db
def test_a_match_is_scored_live_and_finished_only_when_it_is_over() -> None:
    match = _sets_match()
    client = _admin()
    res = _patch(client, match, _payload("A25 B24"), status="IN_PROGRESS")
    assert res.status_code == 200, res.json()
    saved = Match.objects.get(pk=match.pk)
    assert saved.status == "IN_PROGRESS" and saved.winner_side == ""
    assert saved.score_payload["summary"] == "1–0 (25-0, 0-24)"

    early = _patch(client, match, _payload("A25 B24"))
    assert early.status_code == 400 and early.json()["code"] == "rally_not_finished"

    res = _patch(client, match, _payload("A25 B25 A15"))
    assert res.status_code == 200, res.json()
    saved = Match.objects.get(pk=match.pk)
    assert (saved.status, saved.winner_side) == ("COMPLETED", "A")
    assert saved.score_payload["sets"][2] == {"a": 15, "b": 0}


@pytest.mark.django_db
def test_the_phone_cannot_send_a_score_that_differs_from_its_points() -> None:
    match = _sets_match()
    body = {**_payload("A3 B2"), "sets": [{"a": 25, "b": 0}], "summary": "2–0", "live": {}}
    assert _patch(_admin(), match, body, status="IN_PROGRESS").status_code == 200
    assert Match.objects.get(pk=match.pk).score_payload["summary"] == "0–0 (3-2)"


@pytest.mark.django_db
def test_new_settings_do_not_change_a_match_already_started() -> None:
    match = _sets_match()
    client = _admin()
    assert _patch(client, match, _payload("A22"), status="IN_PROGRESS").status_code == 200
    ActivityModule.objects.filter(pk=match.category.module_id).update(
        template_config={**CONFIG, "points_to_win": 21, "rally_scoring": False}
    )
    res = _patch(client, match, _payload("A23"), status="IN_PROGRESS")
    assert res.status_code == 200, res.json()
    assert Match.objects.get(pk=match.pk).score_payload["live"]["target"] == 25


@pytest.mark.django_db
def test_a_game_without_the_setting_keeps_todays_set_scoring() -> None:
    match = _sets_match({"best_of": 3, "points_to_win": 25})
    client = _admin()
    for body in (_payload("A3"), {"sets": [{"a": 3, "b": 1}]}):
        res = _patch(client, match, body, status="IN_PROGRESS")
        assert res.status_code == 400 and res.json()["code"] == "live_innings_only"
    res = _patch(client, match, {"sets": [{"a": 25, "b": 20}, {"a": 25, "b": 22}]})
    assert res.status_code == 200, res.json()
    assert Match.objects.get(pk=match.pk).score_payload == {
        "sets": [{"a": 25, "b": 20}, {"a": 25, "b": 22}],
        "sets_won_a": 2,
        "sets_won_b": 0,
        "summary": "2–0 (25-20, 25-22)",
    }


@pytest.mark.django_db
def test_ten_offline_points_arrive_once_and_a_taken_over_phone_is_refused() -> None:
    match = _sets_match()
    old_client, old = _scorer(match, "old-scorer@samaj.test")
    new_client, new = _scorer(match, "new-scorer@samaj.test")
    take_scoring(match, old)
    mid = str(uuid.uuid4())
    for _ in range(2):  # the same push twice: the reply to the first was lost
        res = _push(old_client, match, _payload("A6 B4"), base=match.version, mutation_id=mid)
        assert not res["status"].startswith("REJECTED"), res
    saved = Match.objects.get(pk=match.pk)
    assert len(saved.score_payload["points"]) == 10 and saved.version == match.version + 1

    take_scoring(saved, new, take_over=True)
    res = _push(new_client, saved, _payload("A6 B6"), base=saved.version)
    assert res["status"] == "APPLIED", res
    # Late points, or set scores typed by hand, from the phone that lost the match.
    for late in (_payload("A6 B5"), {"sets": [{"a": 25, "b": 1}, {"a": 25, "b": 1}]}):
        refused = _push(old_client, saved, late, base=saved.version)
        assert refused["status"].startswith("REJECTED"), refused
        assert "scoring_taken_over" in str(refused)
    assert len(Match.objects.get(pk=match.pk).score_payload["points"]) == 12


@pytest.mark.django_db
def test_a_short_copy_from_a_list_never_replaces_the_points() -> None:
    match = _sets_match()
    client = _admin()
    assert _patch(client, match, _payload("A6 B4"), status="IN_PROGRESS").status_code == 200
    saved = Match.objects.get(pk=match.pk).score_payload
    slim = slim_score(saved)
    assert slim["points_omitted"] == 10 and "points" not in slim and slim["live"]["a"] == 6
    res = _patch(client, match, slim, status="IN_PROGRESS")
    assert res.status_code == 400 and res.json()["detail"] == "balls_left_out"
    assert Match.objects.get(pk=match.pk).score_payload == saved


@pytest.mark.django_db
def test_the_public_live_score_has_the_points_and_nothing_private() -> None:
    match = _sets_match()
    MemberProfile.objects.all().update(phone="+919800001234", address="12 Test Lane")
    assert _patch(_admin(), match, _payload("A25 B14 A3"), status="IN_PROGRESS").status_code == 200
    match.refresh_from_db()
    public = APIClient()
    res = public.get(f"/api/v1/matches/{match.id}/live/")
    assert res.status_code == 200, res.content
    assert res.json()["rally"] == {
        "sets": [{"a": 25, "b": 0}, {"a": 3, "b": 14}],
        "sets_won_a": 1,
        "sets_won_b": 0,
        "best_of": 3,
        "set": 2,
        "a": 3,
        "b": 14,
        "target": 25,
        "serving": "A",
        "set_point": "",
        "match_point": "",
        "winner": "",
        "match_over": False,
    }
    same = public.get(f"/api/v1/matches/{match.id}/live/?v={match.version}")
    assert same.json() == {"version": str(match.version), "unchanged": True}

    slug = match.category.module.festival.slug
    card = public.get(f"/api/v1/matches/{match.id}/scorecard/")
    feed = public.get(f"/api/v1/festivals/{slug}/live/")
    assert feed.status_code == card.status_code == 200, feed.content
    item = next(i for i in feed.json()["live"] if i["id"] == str(match.id))
    assert item["score_payload"]["live"]["b"] == 14 and "points" not in item["score_payload"]
    for body in (res, card, feed):
        text = body.content.decode()
        assert "9800001234" not in text and "@samaj.test" not in text and "Test Lane" not in text
        for key in ("phone", "email", "address", "date_of_birth", "district", "father"):
            assert f'"{key}' not in text

    Festival.objects.filter(slug=slug).update(is_published=False)
    assert public.get(f"/api/v1/matches/{match.id}/live/").status_code == 404


@pytest.mark.django_db
def test_the_live_banner_is_on_for_a_game_scored_point_by_point() -> None:
    from events.services.current import sections_of

    festival = _sets_match().category.module.festival
    assert sections_of(festival)["has_innings"] is True
    festival.modules.update(template_config={"best_of": 3})
    assert sections_of(festival)["has_innings"] is False
