"""ADR 0022: two people change the same thing at once. The server compares the values each of them
saw, never the clocks of their phones. Made-up people only."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from django.db import connection
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from events.models import (
    ActivityModule,
    CategoryPodium,
    EventCategory,
    EventRegistration,
    Festival,
    JudgeScore,
    Match,
    MatchLineup,
    PerformanceEntry,
)
from events.tests.test_balls_sync import _balls, _scorer
from events.tests.test_scorecards import _with_lineups
from sync_engine.models import SyncConflict

SETS = ActivityModule.TemplateType.SETS_POINTS
OLD_CLOCK = "2020-01-01T00:00:00Z"
FAST_CLOCK = "2090-01-01T00:00:00Z"


def _change(kind: str, pk: Any, payload: dict, seen: dict | None, base: int, clock: str) -> dict:
    change = {
        "mutation_id": str(uuid.uuid4()),
        "entity_type": kind,
        "entity_id": str(pk),
        "operation": "UPSERT",
        "base_version": base,
        "payload": payload,
        "field_timestamps": dict.fromkeys(payload, clock),
    }
    return change if seen is None else {**change, "seen": seen}


def _save(
    client: Any,
    kind: str,
    pk: Any,
    payload: dict,
    seen: dict | None,
    base: int = 1,
    clock: str = OLD_CLOCK,
) -> dict:
    body = {"mutations": [_change(kind, pk, payload, seen, base, clock)]}
    res = client.post("/api/v1/sync/push/", body, format="json")
    assert res.status_code == 200, res.content
    return res.json()["results"][0]


def _game(template: str = SETS, **more: Any) -> tuple[EventCategory, list[EventRegistration]]:
    fest = Festival.objects.create(title="Two at once", is_published=True)
    module = ActivityModule.objects.create(
        festival=fest,
        name="A game",
        template_type=template,
        live_status=ActivityModule.LiveStatus.LIVE,
        **more,
    )
    category = EventCategory.objects.create(module=module, name="A group")
    entries = [
        EventRegistration.objects.create(
            category=category,
            member=MemberProfile.objects.create(full_name=f"Player {n}", is_guest_profile=True),
            status="CHECKED_IN",
        )
        for n in (1, 2, 3)
    ]
    return category, entries


def _match() -> Match:
    category, (a, b, _) = _game()
    return Match.objects.create(
        category=category,
        side_a_registration=a,
        side_b_registration=b,
        status=Match.Status.IN_PROGRESS,
        started_at=timezone.now(),
    )


def _two(festival: Festival) -> tuple[Any, Any]:
    out = []
    for name in ("one", "two"):
        client, profile = _person(f"{name}-at-once@samaj.test", name)
        RoleAssignment.objects.create(
            member=profile, role=RoleAssignment.Role.ORGANIZER, scope_festival_id=festival.pk
        )
        out.append(client)
    return out[0], out[1]


def _score(*sets: tuple[int, int], **more: Any) -> dict:
    return {
        "score_payload": {"sets": [{"a": a, "b": b} for a, b in sets]},
        "status": "IN_PROGRESS",
        "winner_side": "",
        "is_draw": False,
        **more,
    }


def _shown(match: Match) -> dict:
    match.refresh_from_db()
    names = ("score_payload", "status", "winner_side", "is_draw", "court_or_table", "notes")
    at = match.scheduled_at.isoformat() if match.scheduled_at else None
    return {**{n: getattr(match, n) for n in names}, "scheduled_at": at}


@pytest.mark.django_db
@pytest.mark.parametrize("clock", [OLD_CLOCK, FAST_CLOCK])
@pytest.mark.parametrize("base", [1, 99])
def test_the_second_score_is_refused_and_told_what_counts(clock: str, base: int) -> None:
    match = _match()
    one, two = _two(match.category.module.festival)
    seen = _shown(match)
    assert _save(one, "Match", match.pk, _score((5, 3)), seen)["status"] == "APPLIED"
    late = _save(two, "Match", match.pk, _score((2, 9)), seen, base, clock)
    assert (late["status"], late["error_code"]) == ("REJECTED_INVALID", "changed_meanwhile")
    assert late["current"]["score_payload"]["sets"] == [{"a": 5, "b": 3}]
    assert late["current"]["status"] == "IN_PROGRESS"
    match.refresh_from_db()
    assert match.score_payload["sets"] == [{"a": 5, "b": 3}]
    assert late["server_version"] == match.version
    assert SyncConflict.objects.count() == 0

    # Told what counts, the second person can still put it right.
    again = _save(two, "Match", match.pk, _score((2, 9)), late["current"], match.version)
    assert again["status"] == "APPLIED"


@pytest.mark.django_db
def test_a_phone_with_a_slow_clock_saves_like_any_other() -> None:
    match = _match()
    one, two = _two(match.category.module.festival)
    assert _save(one, "Match", match.pk, _score((5, 3)), _shown(match))["status"] == "APPLIED"
    # An old copy of the version, but the person saw the newest score.
    seen = _shown(match)
    assert _save(two, "Match", match.pk, _score((6, 3)), seen, 1)["status"] == "APPLIED"
    match.refresh_from_db()
    assert match.score_payload["sets"] == [{"a": 6, "b": 3}]
    stamps = match.field_updated_at
    assert stamps["score_payload"] > (timezone.now() - timedelta(minutes=1)).isoformat()[:19]


@pytest.mark.django_db
def test_time_and_score_changed_by_two_people_both_count() -> None:
    match = _match()
    one, two = _two(match.category.module.festival)
    seen = _shown(match)
    assert _save(one, "Match", match.pk, _score((5, 3)), seen)["status"] == "APPLIED"
    # The form for the time sends the score along, as it was when it was opened.
    untouched = {n: seen[n] for n in ("score_payload", "status", "winner_side", "is_draw")}
    moved = {**untouched, "scheduled_at": "2027-01-02T09:30:00Z", "court_or_table": "Court 4"}
    assert _save(two, "Match", match.pk, moved, seen)["status"] == "APPLIED"
    match.refresh_from_db()
    assert match.score_payload["sets"] == [{"a": 5, "b": 3}]
    assert match.court_or_table == "Court 4" and match.scheduled_at.minute == 30

    # And the other way round.
    now = _shown(match)
    assert _save(one, "Match", match.pk, {"court_or_table": "Court 5"}, now)["status"] == "APPLIED"
    late = {**_score((7, 3)), "court_or_table": "Court 4"}
    assert _save(two, "Match", match.pk, late, now)["status"] == "APPLIED"
    match.refresh_from_db()
    assert match.court_or_table == "Court 5" and match.score_payload["sets"][0]["a"] == 7


@pytest.mark.django_db
def test_nobody_finishes_a_match_with_a_score_they_have_not_seen() -> None:
    match = _match()
    one, two = _two(match.category.module.festival)
    _save(one, "Match", match.pk, _score((21, 3), (20, 5)), _shown(match))
    seen = _shown(match)
    _save(one, "Match", match.pk, _score((21, 3), (20, 21)), seen)
    ended = {**seen, "status": "WALKOVER", "winner_side": "A"}
    ended = {n: ended[n] for n in ("score_payload", "status", "winner_side", "is_draw")}
    assert _save(two, "Match", match.pk, ended, seen)["error_code"] == "changed_meanwhile"
    match.refresh_from_db()
    assert match.status == "IN_PROGRESS"


@pytest.mark.django_db
def test_the_same_score_from_two_people_is_no_quarrel() -> None:
    match = _match()
    one, two = _two(match.category.module.festival)
    seen = _shown(match)
    assert _save(one, "Match", match.pk, _score((5, 3)), seen)["status"] == "APPLIED"
    # Also when somebody saves it again because the answer was lost.
    assert _save(two, "Match", match.pk, _score((5, 3)), seen)["status"] == "APPLIED"


def _points(*ids: str, side: str = "A") -> dict:
    points = [{"id": i, "side": side} for i in ids]
    setup = {"points_to": 21, "win_by": 2, "best_of": 3, "serves": ["A"]}
    return _score(score_payload={"points": points, "rally_setup": setup})


@pytest.mark.django_db
def test_a_scorer_goes_on_after_a_lost_answer_but_not_over_the_points_of_another() -> None:
    match = _match()
    one, two = _two(match.category.module.festival)
    before = _shown(match)
    assert _save(one, "Match", match.pk, _points("p1", "p2"), before)["status"] == "APPLIED"
    # The answer was lost: the phone still shows no points and sends them with one more.
    more = _save(one, "Match", match.pk, _points("p1", "p2", "p3"), before)
    assert more["status"] == "APPLIED", more
    # What the phone itself made counts as seen, written a little differently or not.
    undone = _save(one, "Match", match.pk, _points("p1", "p2"), _points("p1", "p2", "p3"))
    assert undone["status"] == "APPLIED", undone
    other = _save(two, "Match", match.pk, _points("q1", side="B"), before)
    assert other["error_code"] == "changed_meanwhile"
    match.refresh_from_db()
    assert [p["id"] for p in match.score_payload["points"]] == ["p1", "p2"]


@pytest.mark.django_db
def test_a_list_without_the_points_still_counts_as_seen() -> None:
    match = _match()
    one, two = _two(match.category.module.festival)
    _save(one, "Match", match.pk, _points("p1", "p2"), _shown(match))
    seen = _shown(match)
    short = {k: v for k, v in seen["score_payload"].items() if k != "points"}
    seen["score_payload"] = {**short, "points_omitted": 2}
    ended = _score(score_payload={"quick": True}, status="COMPLETED", winner_side="A")
    _save(one, "Match", match.pk, _points("p1", "p2", "p3"), _shown(match))
    assert _save(two, "Match", match.pk, ended, seen)["error_code"] == "changed_meanwhile"
    match.refresh_from_db()
    short = {k: v for k, v in match.score_payload.items() if k != "points"}
    seen["score_payload"] = {**short, "points_omitted": 3}
    assert _save(two, "Match", match.pk, ended, seen)["status"] == "APPLIED"


@pytest.mark.django_db
def test_balls_go_on_after_a_lost_answer() -> None:
    match, bat, bowl = _with_lineups()
    client, _ = _scorer(match, "ball-scorer@samaj.test")
    before = _shown(match)

    def balls(n: int) -> dict:
        return {"score_payload": _balls(bat, bowl, n), "status": "IN_PROGRESS"}

    assert _save(client, "Match", match.pk, balls(4), before)["status"] == "APPLIED"
    assert _save(client, "Match", match.pk, balls(5), before)["status"] == "APPLIED"
    undo = _save(client, "Match", match.pk, balls(4), {**before, **balls(5)})
    assert undo["status"] == "APPLIED", undo
    assert _save(client, "Match", match.pk, balls(3), before)["error_code"] == "changed_meanwhile"


@pytest.mark.django_db
def test_a_change_from_an_older_app_keeps_the_old_rule() -> None:
    match = _match()
    one, two = _two(match.category.module.festival)
    _save(one, "Match", match.pk, _score((5, 3)), _shown(match))
    old = _save(two, "Match", match.pk, _score((2, 9)), None, 1, OLD_CLOCK)
    assert old["status"] == "MERGED_WITH_CONFLICT"
    assert SyncConflict.objects.count() == 1


@pytest.mark.django_db
def test_two_people_edit_one_card() -> None:
    admin, admin_card = _person("card-admin@samaj.test", "Card Admin")
    RoleAssignment.objects.create(member=admin_card, role=RoleAssignment.Role.ADMIN)
    member, card = _person("card-owner@samaj.test", "Card Owner")
    seen = {"address": "", "work_occupation": "", "date_of_birth": None, "skills_interests": []}
    both = {**seen, "address": "12 Lake Road"}
    assert _save(member, "MemberProfile", card.pk, both, seen)["status"] == "APPLIED"
    # The admin changed something else: the address stays.
    work = {**seen, "work_occupation": "Teacher", "date_of_birth": "1990-05-04"}
    assert _save(admin, "MemberProfile", card.pk, work, seen)["status"] == "APPLIED"
    card.refresh_from_db()
    assert (card.address, card.work_occupation) == ("12 Lake Road", "Teacher")
    assert card.date_of_birth.isoformat() == "1990-05-04"
    late = _save(admin, "MemberProfile", card.pk, {"address": "9 Hill Road"}, seen)
    assert late["error_code"] == "changed_meanwhile"
    # Only what this person was changing is told, nothing else of the card.
    assert late["current"] == {"address": "12 Lake Road"}


@pytest.mark.django_db
def test_somebody_without_the_right_is_not_told_the_value() -> None:
    _, card = _person("private-card@samaj.test", "Private Card")
    MemberProfile.objects.filter(pk=card.pk).update(address="12 Lake Road")
    stranger, _ = _person("stranger@samaj.test", "Stranger")
    res = _save(stranger, "MemberProfile", card.pk, {"address": "x"}, {"address": "y"})
    assert res["status"] == "REJECTED_FORBIDDEN"
    assert "current" not in res and "Lake" not in str(res)


@pytest.mark.django_db
def test_winners_order_marks_and_playing_side() -> None:
    config = {"criteria": [{"key": "art", "label": "Art", "max_score": 10}]}
    category, (a, b, c) = _game(ActivityModule.TemplateType.JUDGE_RUBRIC, template_config=config)
    one, two = _two(category.module.festival)

    def places(*rows: EventRegistration) -> dict:
        found = [{"rank": n + 1, "registration_id": str(r.pk)} for n, r in enumerate(rows)]
        return {"podium_places": found, "winners_published": False}

    empty = {"podium_places": [], "winners_published": False}
    assert _save(one, "CategoryPodium", category.pk, places(a, b), empty)["status"] == "APPLIED"
    late = _save(two, "CategoryPodium", category.pk, places(c), empty)
    assert late["error_code"] == "changed_meanwhile"
    named = places(a, b)
    named["podium_places"] = [{**p, "name": "x"} for p in reversed(named["podium_places"])]
    publish = {**places(a, b), "winners_published": True}
    assert _save(two, "CategoryPodium", category.pk, publish, named)["status"] == "APPLIED"
    assert CategoryPodium.objects.filter(category=category).count() == 2

    entry = PerformanceEntry.objects.create(category=category, registration=a, order_number=1)
    seen = {"status": "SCHEDULED"}
    assert _save(one, "PerformanceEntry", entry.pk, {"status": "ABSENT"}, seen)["status"]
    late = _save(two, "PerformanceEntry", entry.pk, {"status": "PERFORMING"}, seen)
    assert (late["error_code"], late["current"]) == ("changed_meanwhile", {"status": "ABSENT"})


@pytest.mark.django_db
def test_marks_of_a_judge_on_two_phones() -> None:
    config = {"criteria": [{"key": "art", "label": "Art", "max_score": 10}]}
    category, (a, _, _) = _game(ActivityModule.TemplateType.JUDGE_RUBRIC, template_config=config)
    entry = PerformanceEntry.objects.create(category=category, registration=a, order_number=1)
    judge, card = _person("judge-two-phones@samaj.test", "Judge")
    RoleAssignment.objects.create(
        member=card, role=RoleAssignment.Role.JUDGE, scope_module_id=category.module_id
    )

    def marks(n: float) -> dict:
        return {
            "entry_id": str(entry.pk),
            "criterion_scores": {"art": n},
            "comment": "",
            "is_submitted": True,
        }

    nothing = {"criterion_scores": None, "comment": None, "is_submitted": None}
    assert _save(judge, "JudgeScore", uuid.uuid4(), marks(8), nothing, 0)["status"] == "APPLIED"
    assert _save(judge, "JudgeScore", uuid.uuid4(), marks(8), nothing, 0)["status"] == "APPLIED"
    late = _save(judge, "JudgeScore", uuid.uuid4(), marks(3), nothing, 0)
    assert late["error_code"] == "changed_meanwhile"
    assert late["entity_id"] == str(JudgeScore.objects.get().pk)
    assert late["current"]["criterion_scores"] == {"art": 8.0}


@pytest.mark.django_db
def test_two_people_pick_the_playing_side() -> None:
    match, bat, _ = _with_lineups()
    client, _ = _scorer(match, "side-picker@samaj.test")
    lineup = MatchLineup.objects.get(match=match, side="A")
    players = [str(p) for p in lineup.players]
    seen = {"players": players, "captain": str(lineup.captain or ""), "keeper": None}
    base = {"match_id": str(match.pk), "side": "A"}
    first = {**base, "players": players[:-1], "captain": players[0]}
    assert _save(client, "MatchLineup", lineup.pk, first, seen)["status"] == "APPLIED"
    late = _save(client, "MatchLineup", uuid.uuid4(), {**base, "players": players[1:]}, seen)
    assert late["error_code"] == "changed_meanwhile"
    assert late["current"]["players"] == players[:-1]
    # Also for somebody whose phone showed no side at all.
    nothing = {"players": None, "captain": None, "keeper": None}
    late = _save(client, "MatchLineup", uuid.uuid4(), {**base, "players": players[1:]}, nothing, 0)
    assert late["error_code"] == "changed_meanwhile"


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(connection.vendor != "postgresql", reason="SQLite has no row locks")
def test_two_saves_in_the_same_moment_do_not_both_count() -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import connections

    for _ in range(8):
        match = _match()
        clients = _two_plain(match.category.module.festival)
        seen, ready = _shown(match), Barrier(2)

        def push(n: int, match=match, clients=clients, seen=seen, ready=ready) -> dict:
            try:
                ready.wait()
                return _save(clients[n], "Match", match.pk, _score((n + 1, 0)), seen)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            answers = list(pool.map(push, (0, 1)))
        assert sorted(a["status"] for a in answers) == ["APPLIED", "REJECTED_INVALID"], answers
        won = next(n for n, a in enumerate(answers) if a["status"] == "APPLIED")
        match.refresh_from_db()
        assert match.score_payload["sets"] == [{"a": won + 1, "b": 0}]


def _two_plain(festival: Festival) -> list[Any]:
    out = []
    for _ in range(2):
        client, card = _person(f"{uuid.uuid4().hex[:10]}@samaj.test", "Scorer")
        RoleAssignment.objects.create(
            member=card, role=RoleAssignment.Role.ORGANIZER, scope_festival_id=festival.pk
        )
        out.append(client)
    return out
