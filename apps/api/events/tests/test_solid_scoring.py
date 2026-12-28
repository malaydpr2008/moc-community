"""Spec 081: the score of a match holds in every case. Broken scores are refused with a reason,
typed totals know who bats first, tables say why one stands above the next, and whoever scores keeps
the match while they go on."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.models import MemberProfile
from events.models import ActivityModule, EventCategory, EventRegistration, Festival, Match
from events.services.innings import take_scoring
from events.services.standings import compute_category_standings
from events.services.templates import (
    normalize_template_config,
    validate_and_normalize_score_payload,
)
from events.services.winners import category_podium, save_quick_podium
from events.tests.match_saving import save_match
from events.tests.test_balls_sync import _balls, _push, _scorer
from events.tests.test_scorecards import _admin, _with_lineups

Style = ActivityModule.TemplateType
TO_25 = {"best_of": 3, "points_to_win": 25, "allow_doubles": False}
NAMES = {"side_a_name": "Reds", "side_b_name": "Blues"}


def _check(style: str, payload: Any, config: dict | None = None, **more: Any) -> tuple:
    return validate_and_normalize_score_payload(
        **{
            "template_type": style,
            "template_config": config or {},
            "score_payload": payload,
            "status": "IN_PROGRESS",
            "explicit_winner_side": "",
            "is_knockout": False,
            **NAMES,
            **more,
        }
    )


# Whatever is broken is refused with a reason

BROKEN = [
    (Style.SETS_POINTS, {"sets": "21-15"}),
    (Style.SETS_POINTS, {"sets": [[21, 15]]}),
    (Style.SETS_POINTS, {"sets": [{"a": {"b": 1}, "b": 2}]}),
    (Style.SETS_POINTS, {"sets": [{"a": -1, "b": 2}]}),
    (Style.SETS_POINTS, {"sets": [{"a": 5000, "b": 2}]}),
    (Style.CRICKET_INNINGS, {"innings": {"side": "A"}}),
    (Style.CRICKET_INNINGS, {"innings": [{"side": "A", "runs": [], "overs": {}}]}),
    (Style.CRICKET_INNINGS, {"innings": [{"side": "A", "runs": 4, "overs": "3.8"}]}),
    (Style.CRICKET_INNINGS, {"innings": [{"side": "A"}, {"side": "A"}]}),
    (Style.CRICKET_INNINGS, {"balls": [{"id": "1", "bat": "no number"}]}),
    (Style.GENERIC_SCORE, {"score_a": "many", "score_b": 1}),
    (Style.GENERIC_SCORE, {"score_a": [1], "score_b": 1}),
    (Style.GENERIC_SCORE, {"score_a": -1, "score_b": 1}),
    (Style.GENERIC_SCORE, {"score_a": "Infinity", "score_b": 1}),
]


@pytest.mark.parametrize(("style", "payload"), BROKEN)
def test_a_broken_score_is_refused_and_never_an_error_of_the_server(style: str, payload: dict):
    with pytest.raises(ValidationError):
        _check(style, payload)


AHEAD = [
    (Style.SETS_POINTS, {"sets": [{"a": 25, "b": 15}]}),
    (Style.SETS_POINTS, {"sets": [{"a": 25, "b": 15}, {"a": 9, "b": 4}]}),
    (Style.SETS_POINTS, {"sets": [{"a": 25, "b": 15}, {"a": 15, "b": 25}, {"a": 9, "b": 4}]}),
    (Style.GENERIC_SCORE, {"score_a": 2, "score_b": 1}),
    (Style.CRICKET_INNINGS, {"innings": [{"side": "A", "runs": 60, "overs": "6.0"}]}),
    (Style.PARTICIPATION, {"summary": "They are close"}),
]


@pytest.mark.parametrize(("style", "payload"), AHEAD)
def test_whoever_is_ahead_has_not_won_while_the_match_goes_on(style: str, payload: dict):
    """The draw marks the winner. Until now it also marked whoever was ahead."""
    config = TO_25 if style == Style.SETS_POINTS else {}
    _, winner, level = _check(style, payload, config, explicit_winner_side="A")
    assert (winner, level) == ("", False)


def test_the_rules_say_who_won_before_anybody_taps_finish():
    sets = [{"a": 25, "b": 15}, {"a": 26, "b": 24}]
    assert _check(Style.SETS_POINTS, {"sets": sets}, TO_25)[1] == "A"
    # An event admin ends the match after one set, and a level one can end level.
    ended = {"status": "COMPLETED", "must_be_final": False}
    assert _check(Style.SETS_POINTS, {"sets": sets[:1]}, TO_25, **ended)[1:] == ("A", False)
    level = [{"a": 25, "b": 15}, {"a": 15, "b": 25}]
    assert _check(Style.SETS_POINTS, {"sets": level}, TO_25, **ended)[1:] == ("", True)
    score = {"score_a": 2, "score_b": 1}
    fewer = {"higher_is_better": False}
    assert _check(Style.GENERIC_SCORE, score, status="COMPLETED")[1] == "A"
    assert _check(Style.GENERIC_SCORE, score, fewer, status="COMPLETED")[1] == "B"


@pytest.mark.django_db
def test_the_phone_reads_why_a_broken_score_was_refused():
    """A shape that no page of ours makes: the answer has a word for it, and the score stays."""
    match, bat, bowl = _with_lineups()
    client, _ = _scorer(match, "one-scorer@samaj.test")
    assert _push(client, match, _balls(bat, bowl, 6), base=match.version)["status"] == "APPLIED"
    before = Match.objects.get(pk=match.pk)
    broken = {"mode": "FULL", "innings": [{"side": "A", "runs": 4, "overs": "1.0", "batting": 5}]}
    res = save_match(client, match.pk, {"score_payload": broken, "status": "IN_PROGRESS"})
    assert (res.status_code, res.json()["code"]) == (400, "broken_score")
    after = Match.objects.get(pk=match.pk)
    assert (after.score_payload, after.version) == (before.score_payload, before.version)


@pytest.mark.parametrize("left", [None, ""])
def test_a_field_that_was_left_empty_counts_as_no_points(left: Any):
    score, _, _ = _check(Style.SETS_POINTS, {"sets": [{"a": 4, "b": left}]}, TO_25)
    assert score["sets"] == [{"a": 4, "b": 0}]


def test_the_score_so_far_stays_when_one_side_stops_and_broken_parts_do_not():
    half = {"sets": [{"a": 25, "b": 20}, {"a": 3, "b": 9}]}
    more = {"status": "WALKOVER", "explicit_winner_side": "B"}
    score, winner, _ = _check(Style.SETS_POINTS, half, TO_25, **more)
    assert winner == "B"
    assert score["sets"] == half["sets"]
    assert score["summary"] == "Walkover — Blues"
    score, winner, _ = _check(Style.SETS_POINTS, {"sets": {"x": 1}, "junk": [1]}, TO_25, **more)
    assert (score, winner) == ({"summary": "Walkover — Blues"}, "B")


# A match that needs a winner


@pytest.mark.parametrize(
    ("style", "config", "payload", "knockout"),
    [
        (Style.GENERIC_SCORE, {}, {"score_a": 2, "score_b": 2}, True),
        (Style.GENERIC_SCORE, {"allow_draw": False}, {"score_a": 2, "score_b": 2}, False),
        (Style.WIN_DRAW_LOSS, {}, {"result": "0.5-0.5"}, True),
        (Style.WIN_DRAW_LOSS, {"allow_draw": False}, {"result": "0.5-0.5"}, False),
        (
            Style.CRICKET_INNINGS,
            {},
            {
                "innings": [
                    {"side": "A", "runs": 50, "wickets": 3, "overs": "10.0"},
                    {"side": "B", "runs": 50, "wickets": 4, "overs": "10.0"},
                ]
            },
            True,
        ),
    ],
)
def test_a_level_score_cannot_end_a_match_that_needs_a_winner(
    style: str, config: dict, payload: dict, knockout: bool
):
    with pytest.raises(ValidationError) as refused:
        _check(style, payload, config, status="COMPLETED", is_knockout=knockout)
    assert refused.value.messages == ["draw_not_allowed"]


@pytest.mark.django_db
def test_the_phone_hears_the_same_word_for_it():
    match, *_ = _with_lineups()
    ActivityModule.objects.filter(pk=match.category.module_id).update(
        template_type=Style.GENERIC_SCORE,
        template_config={},
        live_status=ActivityModule.LiveStatus.LIVE,
    )
    match.category.format = EventCategory.Format.KNOCKOUT
    match.category.save()
    level = {"score_payload": {"score_a": 1, "score_b": 1}, "status": "COMPLETED"}
    res = save_match(_admin(), match.pk, level)
    assert (res.status_code, res.json()["code"]) == (400, "draw_not_allowed")


# Typed totals of an innings game


def _inn(side: str, runs: int, wickets: int, overs: str, **more: Any) -> dict[str, Any]:
    return {"side": side, "runs": runs, "wickets": wickets, "overs": overs, **more}


def _typed(*innings: dict, status: str = "IN_PROGRESS", **more: Any) -> tuple:
    config = {"overs_per_side": 10, "players_per_team": 11}
    return _check(Style.CRICKET_INNINGS, {"innings": list(innings), **more}, config, status=status)


def test_side_b_may_bat_first_and_the_margin_follows_from_it():
    score, winner, _ = _typed(_inn("B", 60, 4, "10.0"), _inn("A", 61, 3, "8.2"))
    assert (winner, score["result_text"]) == ("A", "Reds won by 7 wickets")
    score, winner, _ = _typed(
        _inn("B", 60, 4, "10.0"), _inn("A", 50, 3, "10.0"), status="COMPLETED"
    )
    assert (winner, score["result_text"]) == ("B", "Blues won by 10 runs")


def test_nobody_has_won_while_the_first_innings_is_played():
    """The old form always named side A first: with runs of side B only, B had "won"."""
    score, winner, level = _typed(_inn("A", 0, 0, "0.0"), _inn("B", 34, 1, "4.0"))
    assert (winner, level, score["result_text"]) == ("", False, "")
    assert [row["side"] for row in score["innings"]] == ["B", "A"]


def test_the_scorer_says_that_the_second_innings_is_over():
    """All out with fewer players than usual: nothing in the numbers says so."""
    rows = (_inn("A", 60, 4, "10.0"), _inn("B", 50, 5, "7.0", closed=True))
    score, winner, _ = _typed(*rows, status="COMPLETED")
    assert (winner, score["result_text"]) == ("A", "Reds won by 10 runs")
    assert score["innings"][1]["closed"] is True
    from events.services.final_score import innings_problem

    assert innings_problem(score, {"overs_per_side": 10}, None) == ""
    open_score, _, _ = _typed(_inn("A", 60, 4, "10.0"), _inn("B", 50, 5, "7.0"))
    assert innings_problem(open_score, {"overs_per_side": 10}, None) == "score_not_final"


def test_a_corrected_total_brings_a_new_result_line_but_own_words_stay():
    rows = (_inn("A", 60, 4, "10.0"), _inn("B", 50, 3, "10.0"))
    first, _, _ = _typed(*rows, status="COMPLETED")
    assert first["result_text"] == "Reds won by 10 runs"
    # The page sends the old line back with the corrected numbers.
    rows = (_inn("A", 60, 4, "10.0"), _inn("B", 55, 3, "10.0"))
    again, _, _ = _typed(*rows, status="COMPLETED", result_text=first["result_text"])
    assert again["result_text"] == "Reds won by 5 runs"
    own, _, _ = _typed(*rows, status="COMPLETED", result_text="Reds win a final to remember")
    assert own["result_text"] == "Reds win a final to remember"


def test_the_first_innings_keeps_its_overs_when_the_match_is_made_shorter_later():
    match_config = {"overs_per_side": 10, "players_per_team": 11}
    first = _inn("A", 80, 2, "10.0")
    score, _, _ = _check(
        Style.CRICKET_INNINGS, {"innings": [first], "reduced_overs": 6}, match_config
    )
    assert score["innings"][0]["overs"] == "10.0"


# The table


def _league(names: list[str], template: str = Style.SETS_POINTS, **config: Any) -> tuple:
    fest = Festival.objects.create(title="Winter Meet", is_published=True)
    game = ActivityModule.objects.create(
        festival=fest, name="Net game", template_type=template, template_config=config
    )
    group = EventCategory.objects.create(module=game, name="Open", format="ROUND_ROBIN")
    regs = {}
    for name in names:
        person = MemberProfile.objects.create(full_name=name, age_group="OPEN")
        regs[name] = EventRegistration.objects.create(category=group, member=person)
    return group, regs


def _sets(group: Any, regs: dict, a: str, b: str, *sets: tuple[int, int], **more: Any) -> None:
    won = [1 if x > y else -1 for x, y in sets]
    winner = more.pop("winner", "A" if sum(won) > 0 else "B")
    Match.objects.create(
        category=group,
        side_a_registration=regs[a],
        side_b_registration=regs[b],
        status=more.pop("status", Match.Status.COMPLETED),
        winner_side=winner,
        score_payload={
            "sets": [{"a": x, "b": y} for x, y in sets],
            "sets_won_a": won.count(1),
            "sets_won_b": won.count(-1),
        },
    )


def _order(group: Any) -> list[tuple[str, str]]:
    return [(r["display_name"], r["tie_break"]) for r in compute_category_standings(group)]


@pytest.mark.django_db
def test_level_on_points_and_sets_the_points_in_all_sets_decide():
    """A circle: P beats Q, Q beats R, R beats P, each 2–0. P +16, Q −6, R −10 points."""
    group, regs = _league(["R", "Q", "P"], best_of=3, points_to_win=25)
    _sets(group, regs, "P", "Q", (25, 10), (25, 12))  # 28 more
    _sets(group, regs, "Q", "R", (25, 13), (25, 15))  # 22 more
    _sets(group, regs, "R", "P", (25, 19), (25, 19))  # 12 more
    assert _order(group) == [("P", "set_points"), ("Q", "set_points"), ("R", "")]


@pytest.mark.django_db
def test_two_that_are_level_in_everything_stand_as_their_own_match_went():
    """All three won once and lost once, 2–0 each. Asha and Zubin both made 6 points more than they
    gave away; Zubin beat Asha."""
    group, regs = _league(["Asha", "Mira", "Zubin"], best_of=3, points_to_win=25)
    _sets(group, regs, "Zubin", "Asha", (25, 20), (25, 20))  # 10 more
    _sets(group, regs, "Asha", "Mira", (25, 17), (25, 17))  # 16 more
    _sets(group, regs, "Mira", "Zubin", (25, 23), (25, 23))  # 4 more
    assert _order(group) == [("Zubin", "between"), ("Asha", "set_points"), ("Mira", "")]


@pytest.mark.django_db
def test_the_match_between_them_counts_only_for_exactly_two():
    group, regs = _league(["Asha", "Zubin"], best_of=1, points_to_win=15)
    # One match each way with the same numbers: level. The name only says who is written first.
    _sets(group, regs, "Asha", "Zubin", (15, 10))
    _sets(group, regs, "Zubin", "Asha", (15, 10))
    assert _order(group) == [("Asha", "name"), ("Zubin", "")]


def _places(group: Any) -> list[tuple[int, str]]:
    return [(place["rank"], place["name"]) for place in category_podium(group)]


@pytest.mark.django_db
def test_a_league_that_is_level_on_everything_shares_the_place():
    """The name must not decide who has won. The organizers can still enter the winners by hand."""
    group, regs = _league(["Asha", "Bela", "Chand", "Dev"], Style.WIN_DRAW_LOSS)

    def game(a: str, b: str, winner: str) -> None:
        Match.objects.create(
            category=group,
            side_a_registration=regs[a],
            side_b_registration=regs[b],
            status=Match.Status.COMPLETED,
            winner_side=winner,
            is_draw=not winner,
        )

    for name in ("Chand", "Dev"):
        game("Asha", name, "A")
        game("Bela", name, "A")
    game("Asha", "Bela", "")
    # Asha and Bela are level, and so are Chand and Dev: two are first and two are third.
    game("Dev", "Chand", "")
    assert _places(group) == [(1, "Asha"), (1, "Bela"), (3, "Chand"), (3, "Dev")]
    Match.objects.filter(category=group, is_draw=True).update(is_draw=False, winner_side="A")
    assert _places(group) == [(1, "Asha"), (2, "Bela"), (3, "Dev")]

    save_quick_podium(group, [{"rank": 1, "registration_id": str(regs["Bela"].pk)}])
    group.refresh_from_db()
    assert _places(group) == [(1, "Bela")]


@pytest.mark.django_db
def test_a_choice_of_the_organizers_counts_only_between_those_who_were_level_then():
    group, regs = _league(["Asha", "Bela", "Chand"], best_of=1, points_to_win=15)
    _sets(group, regs, "Asha", "Bela", (15, 10))
    _sets(group, regs, "Bela", "Asha", (15, 10))
    asha, bela, chand = (str(regs[name].pk) for name in ("Asha", "Bela", "Chand"))

    def order(*lots: dict) -> list[tuple[str, str]]:
        rows = compute_category_standings(group, lots=lots)
        return [(r["display_name"], r["tie_break"]) for r in rows][:2]

    assert order({"level": [asha, bela], "ahead": [bela]}) == [("Bela", "lot"), ("Asha", "")]
    # Three were level when they chose; after a corrected result it is another question.
    then = {"level": [asha, bela, chand], "ahead": [bela]}
    assert order(then) == [("Asha", "name"), ("Bela", "")]


@pytest.mark.django_db
def test_whoever_does_not_come_gives_the_other_side_all_the_sets():
    group, regs = _league(["Asha", "Bela", "Chand"], best_of=3, points_to_win=21)
    walkover = {"status": Match.Status.WALKOVER, "winner": "A"}
    _sets(group, regs, "Asha", "Bela", **walkover)
    _sets(group, regs, "Chand", "Bela", (21, 5), (5, 21), (21, 19))
    rows = {r["display_name"]: r for r in compute_category_standings(group)}
    assert (rows["Asha"]["score_for"], rows["Asha"]["score_against"]) == (2.0, 0.0)
    assert (rows["Chand"]["score_for"], rows["Chand"]["score_against"]) == (2.0, 1.0)
    assert _order(group)[0] == ("Asha", "score_diff")


@pytest.mark.django_db
def test_broken_sets_of_an_old_match_do_not_stop_the_table():
    group, regs = _league(["Asha", "Bela"], best_of=3, points_to_win=21)
    Match.objects.create(
        category=group,
        side_a_registration=regs["Asha"],
        side_b_registration=regs["Bela"],
        status=Match.Status.COMPLETED,
        winner_side="A",
        score_payload={"sets": [{"a": None}, "x"], "summary": "Asha won"},
    )
    assert _order(group)[0][0] == "Asha"


# Whoever scores keeps the match


@pytest.mark.django_db
def test_a_scorer_who_goes_on_keeps_the_match_and_one_who_stopped_does_not():
    match, bat, bowl = _with_lineups()
    client, profile = _scorer(match, "first-scorer@samaj.test")
    _, other = _scorer(match, "second-scorer@samaj.test")
    take_scoring(match, profile)
    long_ago = timezone.now() - timedelta(minutes=29)
    Match.objects.filter(pk=match.pk).update(scoring_at=long_ago)
    match.refresh_from_db()
    assert _push(client, match, _balls(bat, bowl, 6), base=match.version)["status"] == "APPLIED"
    match.refresh_from_db()
    assert match.scoring_at > timezone.now() - timedelta(minutes=1)
    # A save of somebody else (an organizer who moves the match) does not hold it for the scorer.
    Match.objects.filter(pk=match.pk).update(scoring_at=long_ago)
    save_match(_admin(), match.pk, {"court_or_venue": "Ground 2"})
    match.refresh_from_db()
    assert match.scoring_by_id == profile.pk and match.scoring_at == long_ago
    assert other.pk != profile.pk


# The settings of a game


@pytest.mark.parametrize(("asked", "kept"), [("TWO_EACH", "TWO_EACH"), ("NONSENSE", None)])
def test_only_a_known_rule_for_the_serve_is_kept(asked: str, kept: str | None):
    config = normalize_template_config(Style.SETS_POINTS, {**TO_25, "serve_rule": asked})
    assert config.get("serve_rule") == kept
