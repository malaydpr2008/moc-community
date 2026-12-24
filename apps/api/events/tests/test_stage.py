"""Spec 062: the scorer of a stage programme marks who is on stage, and nothing else. No judging."""

from __future__ import annotations

import threading
import uuid
from datetime import timedelta
from importlib import import_module
from typing import Any

import pytest
from django.apps import apps
from django.core.cache import cache
from django.db import connections
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment, VolunteerWork
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events import models as m
from events.services import my_alerts, scoring_jobs
from events.services.library import STARTER_FILE
from events.tests.control_client import (
    act,
    code_of,
    make_admin,
    make_entries,
    make_event,
    make_game,
    make_knockout,
)
from events.tests.test_scoring_jobs import BASE, give, volunteer

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role
FAIR = "/api/v1/festivals/fair/"


@pytest.fixture(autouse=True)
def _clean_cache():  # noqa: ANN202
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def event() -> m.Festival:
    return make_event(0)


@pytest.fixture
def boss(event: m.Festival) -> Any:
    return make_admin(event)


def make_songs(event: m.Festival, name: str = "Songs", count: int = 3, **more: Any) -> Any:
    more.setdefault("template_type", "JUDGE_RUBRIC")
    game = make_game(event, name, **more)
    group = m.EventCategory.objects.create(module=game, name=f"{name} solo", format="MANUAL")
    return group, make_entries(group, count)


def test_a_new_programme_has_only_the_lists_somebody_makes(event) -> None:  # noqa: ANN001
    from events.services import setup
    from events.services.category_modules import combine_categories

    styles = ("JUDGE_RUBRIC", "PARTICIPATION")
    song, talk = (
        m.ActivityType.objects.filter(template_type=s, kind="CULTURAL")[0] for s in styles
    )
    match = m.ActivityType.objects.filter(template_type="SETS_POINTS", kind="GAME")[0]
    setup.set_activities(event, [song.pk, talk.pk, match.pk])
    # Nothing is made behind the admin's back (spec 066).
    assert not m.EventCategory.objects.filter(module__festival=event).exists()

    # One common list is made like all others.
    first = event.modules.get(activity_type=song)
    block = {(b.dimension, b.slug): b for b in m.CategoryModule.objects.all()}
    single, neutral = block["FORMAT", "singles"].pk, block["AGE_TIER", "open"].pk
    made, _ = combine_categories(
        first,
        [
            {
                "format_id": single,
                "age_tier_id": neutral,
                "name": "Open to all",
                "name_hi": "सबके लिए खुला",
            }
        ],
    )
    assert (made[0].name, made[0].entry_type, made[0].gender_filter) == ("Open to all", "SOLO", "")
    assert made[0].is_stage and made[0].age_min is None and made[0].age_max is None


def test_an_empty_list_from_before_can_be_removed_and_one_with_people_stays(event) -> None:  # noqa: ANN001
    old, _ = make_songs(event, count=0)
    used, _ = make_songs(event, "Talks", count=1)
    assert old.module_signature == ""
    path = "/api/v1/categories/{}/".format
    owner, person = _person("owner@samaj.test", "Owner")
    assert owner.delete(path(old.pk)).status_code == 403
    RoleAssignment.objects.create(member=person, role=Role.ADMIN)
    assert owner.delete(path(old.pk)).status_code == 204
    refused = owner.delete(path(used.pk))
    assert refused.status_code == 409 and refused.json()["code"] == "has_entries"
    assert m.EventCategory.objects.filter(pk=used.pk).exists()


def url(group: m.EventCategory) -> str:
    return f"{FAIR}stage/{group.pk}/"


def tap(client: Any, group: m.EventCategory, action: str, entry: Any = None) -> Any:
    body = {"action": action, "entry_id": str(entry.pk) if entry else None}
    return client.post(url(group), body, format="json")


def states(res: Any) -> list[str]:
    assert res.status_code == 200, res.content
    return [e["state"] for e in res.json()["entries"]]


def refused(res: Any) -> tuple[int, str]:
    return res.status_code, res.json().get("code", "")


def item_of(client: Any, group: m.EventCategory) -> dict[str, Any] | None:
    cache.clear()
    places = client.get(f"{FAIR}control/").json()["places"]
    return next((i for p in places for i in p["items"] if i["id"] == str(group.pk)), None)


# ---- The scorer --------------------------------------------------------------------------------


def test_from_the_request_to_the_end(event, boss) -> None:  # noqa: ANN001
    group, (asha, bela, chand) = make_songs(event)
    phone, ravi = volunteer(event, "Ravi")
    assert phone.post(f"{BASE}{group.pk}/ask/", {}, format="json").status_code == 200
    assert refused(tap(phone, group, "START"))[0] == 403  # Asking gives no right.
    assert give(boss[0], group, ravi, asked_for=True).status_code == 200
    mine = phone.get(BASE).json()["mine"]
    assert [(r["id"], r["kind"]) for r in mine] == [(str(group.pk), "PROGRAMME")]

    page = tap(phone, group, "START").json()
    assert page["started_at"] and page["refused"] == ""
    assert item_of(boss[0], group)["status"] == "LIVE"
    group.module.refresh_from_db()
    event.refresh_from_db()
    assert (group.module.live_status, event.status) == ("LIVE", "LIVE")
    # In any order. The next one on stage means that the one before is done.
    assert states(tap(phone, group, "LIVE", chand)) == ["WAITING", "WAITING", "LIVE"]
    assert item_of(boss[0], group)["side_a"] == chand.display_name
    assert states(tap(phone, group, "LIVE", asha)) == ["LIVE", "WAITING", "DONE"]
    assert states(tap(phone, group, "LIVE", asha)) == ["LIVE", "WAITING", "DONE"]  # Twice.
    assert states(tap(phone, group, "DONE", asha)) == ["DONE", "WAITING", "DONE"]
    assert states(tap(phone, group, "BACK", chand)) == ["DONE", "WAITING", "WAITING"]
    assert states(tap(phone, group, "LIVE", chand)) == ["DONE", "WAITING", "LIVE"]
    assert bela.pk

    over = tap(phone, group, "OVER").json()
    assert over["over_at"] and [e["state"] for e in over["entries"]] == ["DONE", "WAITING", "DONE"]
    assert scoring_jobs.items_of(ravi, event) == set()
    assert item_of(boss[0], group) is None
    group.module.refresh_from_db()
    assert group.module.live_status == "COMPLETED"
    points = VolunteerWork.objects.filter(member=ravi, undone=False)
    assert {(w.work, w.points) for w in points} == {("PERFORMANCE", 1)} and points.count() == 2


def test_the_wrong_end_is_taken_back(event, boss) -> None:  # noqa: ANN001
    group, (asha, *_) = make_songs(event)
    phone, ravi = volunteer(event, "Ravi")
    give(boss[0], group, ravi)
    tap(phone, group, "LIVE", asha)  # Without "Start" first: it starts by itself.
    tap(phone, group, "OVER")
    assert refused(tap(boss[0], group, "LIVE", asha)) == (409, "programme_over")
    assert refused(tap(phone, group, "LIVE", asha))[0] == 403
    again = tap(phone, group, "REOPEN").json()
    assert again["over_at"] is None and again["refused"] == ""
    assert scoring_jobs.items_of(ravi, event) == {str(group.pk)}
    tap(phone, group, "OVER")
    # Later only an admin opens it, and the scorer has it again.
    RoleAssignment.everything.filter(member=ravi).update(
        ends_at=timezone.now() - timedelta(minutes=5)
    )
    assert refused(tap(phone, group, "REOPEN")) == (403, "not_your_match")
    assert tap(boss[0], group, "REOPEN").status_code == 200
    assert scoring_jobs.items_of(ravi, event) == {str(group.pk)}


def test_only_the_scorer_and_admins_and_only_this_programme(event, boss) -> None:  # noqa: ANN001
    group, (asha, *_) = make_songs(event)
    other, _ = make_songs(event, "Poems")
    phone, ravi = volunteer(event, "Ravi")
    helper, _ = volunteer(event, "Meera")
    writer, person = _person("w@example.test", "Writer")
    RoleAssignment.objects.create(member=person, role=Role.JOURNALIST, scope_festival_id=event.pk)
    give(boss[0], group, ravi)
    for client in (helper, writer, APIClient()):
        assert client.get(url(group)).status_code in (401, 403)
        assert tap(client, group, "LIVE", asha).status_code in (401, 403)
    assert phone.get(url(other)).status_code == 403
    assert tap(phone, other, "START").status_code == 403
    # No places, no result, no change of the list.
    places = [{"rank": 1, "registration_id": str(asha.pk)}]
    assert code_of(act(phone, "PODIUM", group, places=places)) == "bad_action"
    body = {"places": places, "publish": True, "override_not_live": True}
    saved = phone.put(f"/api/v1/categories/{group.pk}/podium/", body, format="json")
    assert saved.status_code == 403
    group.refresh_from_db()
    assert not group.winners_published
    # Taken away in the middle: the next one goes on where it was.
    tap(phone, group, "LIVE", asha)
    _, sita = volunteer(event, "Sita")
    give(boss[0], group, sita, instead_of=str(ravi.pk))
    assert refused(tap(phone, group, "DONE", asha)) == (403, "not_your_match")
    assert states(boss[0].get(url(group)))[0] == "LIVE"


def test_a_scorer_has_one_thing_at_a_time(event, boss) -> None:  # noqa: ANN001
    group, _ = make_songs(event)
    match = make_knockout(make_game(event))["one"]
    phone, ravi = volunteer(event, "Ravi")
    give(boss[0], group, ravi)
    assert give(boss[0], match, ravi).json()["code"] == "scores_other"
    asked = phone.post(f"{BASE}{match.pk}/ask/", {}, format="json")
    assert asked.json()["code"] == "scores_other"


def test_not_before_the_day_and_not_after_it(event, boss) -> None:  # noqa: ANN001
    group, (asha, *_) = make_songs(event)
    phone, ravi = volunteer(event, "Ravi")
    owner, _ = _person("owner@example.test", "Owner", Role.ADMIN)
    give(boss[0], group, ravi)
    for days, code in ((3, "not_yet"), (-9, "event_over")):
        event.start_date += timedelta(days=days)
        event.end_date += timedelta(days=days)
        event.save()
        assert refused(tap(phone, group, "LIVE", asha)) == (403, code)
        assert phone.get(url(group)).json()["refused"] == code
    assert tap(owner, group, "LIVE", asha).status_code == 200


def test_late_entries_come_and_withdrawn_ones_go(event, boss) -> None:  # noqa: ANN001
    group, (asha, bela, chand) = make_songs(event)
    client = boss[0]
    tap(client, group, "LIVE", asha)
    m.EventRegistration.objects.filter(pk__in=[asha.pk, bela.pk]).update(status="WITHDRAWN")
    [late] = make_entries(m.EventCategory.objects.get(pk=group.pk), 1)
    ids = [e["id"] for e in client.get(url(group)).json()["entries"]]
    assert ids == [str(asha.pk), str(chand.pk), str(late.pk)]  # Who was on stage stays.
    assert refused(tap(client, group, "LIVE", bela)) == (404, "entry_gone")
    other = make_songs(event, "Poems")[1][0]
    assert refused(tap(client, group, "LIVE", other)) == (404, "entry_gone")
    assert tap(client, group, "LIVE").status_code == 400
    assert states(tap(client, group, "LIVE", late)) == ["DONE", "WAITING", "LIVE"]


def test_only_programmes_have_this_page(event, boss) -> None:  # noqa: ANN001
    match = make_knockout(make_game(event))["one"]
    race = m.EventCategory.objects.create(
        module=make_game(event, "Fun", template_type="PARTICIPATION", kind="FUN"),
        name="Kids",
        format="DIRECT_PODIUM",
    )
    first, *_ = make_entries(race, 2)
    show, _ = make_songs(event, "Show", template_type="PARTICIPATION")
    assert boss[0].get(url(show)).status_code == 200
    for group in (match.category, race):
        assert boss[0].get(url(group)).status_code == 404
    assert boss[0].get(f"{FAIR}stage/{uuid.uuid4()}/").status_code == 404
    # Its scorer starts a race and enters the places.
    phone, ravi = volunteer(event, "Ravi")
    give(boss[0], race, ravi)
    assert code_of(act(phone, "START", race.module)) == "APPLIED"
    places = [{"rank": 1, "registration_id": str(first.pk)}]
    assert code_of(act(phone, "PODIUM", race, places=places)) == "APPLIED"


def test_the_code_of_a_programme(event, boss) -> None:  # noqa: ANN001
    group, _ = make_songs(event)
    phone, _ = _person("new@example.test", "New")
    seen = phone.get(f"/api/v1/scoring/{group.pk}/").json()
    assert (seen["state"], seen["is_match"], seen["is_stage"]) == ("FREE", False, True)
    phone.post(f"/api/v1/scoring/{group.pk}/", {}, format="json")
    assert item_of(boss[0], group)["asked"] == 1


@pytest.mark.django_db(transaction=True)
def test_two_phones_never_put_two_people_on_stage() -> None:
    event = make_event(0)
    group, entries = make_songs(event)
    admins = [make_admin(event, name)[0] for name in ("Kavya", "Om", "Nila")]
    ready = threading.Barrier(3)

    def go(client: Any, entry: Any) -> None:
        try:
            ready.wait()
            assert tap(client, group, "LIVE", entry).status_code == 200
        finally:
            connections.close_all()

    threads = [threading.Thread(target=go, args=a) for a in zip(admins, entries, strict=True)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    rows = list(m.PerformanceEntry.objects.filter(category=group).values_list("status", flat=True))
    assert sorted(rows) == ["COMPLETED", "COMPLETED", "PERFORMING"]


# ---- What everybody sees -----------------------------------------------------------------------


def test_everybody_sees_who_is_on_stage_and_nothing_private(event, boss) -> None:  # noqa: ANN001
    group, (asha, *_) = make_songs(event)
    secrets = {
        "phone": "+919811122233",
        "address": "Hidden lane 7",
        "email": "hidden@example.test",
        "father_or_spouse_name": "Hidden Father",
        "district": "Hidden District",
        "date_of_birth": "1987-06-05",
    }
    MemberProfile.objects.filter(pk=asha.member_id).update(**secrets, village_unit="Rampur")
    track = m.ScheduleTrack.objects.create(
        festival=event, activity_module=group.module, title="Songs"
    )
    block = m.ScheduleBlock.objects.create(track=track, category=group)
    page = tap(boss[0], group, "LIVE", asha)
    assert page.json()["entries"][0]["village_unit"] == "Rampur"
    cache.clear()
    public = APIClient()
    seen = [
        public.get(f"{FAIR}{path}")
        for path in ("live/", "schedule/", "offline-bundle/", f"activities/{group.module.slug}/")
    ]
    assert [r.status_code for r in seen[:3]] == [200, 200, 200]
    live = seen[0].json()["live"]
    assert [(i["kind"], i["performer_name"]) for i in live] == [("performance", asha.display_name)]
    [line] = [b for t in seen[1].json()["tracks"] for b in t["blocks"]]
    assert (line["on_stage"], line["state"]) == (asha.display_name, "IN_PROGRESS")
    for res in (page, boss[0].get(f"{FAIR}control/"), *seen):
        text = res.content.decode()
        assert not [v for v in secrets.values() if v in text]
    assert "no-store" in page["Cache-Control"]
    tap(boss[0], group, "OVER")
    block.refresh_from_db()
    assert block.state == "COMPLETED"
    cache.clear()
    assert public.get(f"{FAIR}live/").json()["live"] == []


# ---- What is gone ------------------------------------------------------------------------------


def test_the_two_roles_are_written_down_and_only_they_go(event) -> None:  # noqa: ANN001
    _, person = _person("p@example.test", "Person")
    VolunteerWork.objects.create(
        member=person, work="PERFORMANCE", key="x", points=1, done_at=timezone.now()
    )
    for role in ("MATCH_STARTER", "STAGE", "JOURNALIST"):
        RoleAssignment.everything.create(member=person, role=role, scope_festival_id=event.pk)
    import_module("accounts.migrations.0020_no_starter_no_stage_list").remove(apps, None)
    assert [r.role for r in RoleAssignment.everything.filter(member=person)] == ["JOURNALIST"]
    kept = HistoryEntry.objects.filter(action="role.remove", target_id=str(person.pk))
    assert {e.changes["role"] for e in kept} == {"MATCH_STARTER", "STAGE"}
    assert VolunteerWork.objects.get(member=person).points == 1  # ADR 0019: points stay.


def test_a_role_that_is_left_over_opens_nothing(event) -> None:  # noqa: ANN001
    group, (asha, *_) = make_songs(event)
    match = make_knockout(make_game(event))["one"]
    for n, role in enumerate(("MATCH_STARTER", "STAGE")):
        client, person = _person(f"p{n}@example.test", f"Person {n}")
        RoleAssignment.everything.create(member=person, role=role, scope_festival_id=event.pk)
        assert client.get(f"{FAIR}control/").status_code == 403
        assert client.get(url(group)).status_code == 403
        assert tap(client, group, "LIVE", asha).status_code == 403
        assert code_of(act(client, "START", match)) == "forbidden"


def test_marks_are_refused_and_old_ones_stay(event) -> None:  # noqa: ANN001
    group, (asha, *_) = make_songs(event)
    owner, me = _person("owner@example.test", "Owner", Role.ADMIN)
    entry = m.PerformanceEntry.objects.create(category=group, registration=asha)
    old = m.JudgeScore.objects.create(entry=entry, judge_member=me, total_score=7)
    base = "/api/v1"
    for path in (
        f"{base}/categories/{group.pk}/judge-sheet/",
        f"{base}/categories/{group.pk}/cultural-results/",
        f"{base}/categories/{group.pk}/publish-winners/",
        f"{base}/categories/{group.pk}/calling-queue/",
        f"{base}/performances/{entry.pk}/judge-score/",
    ):
        assert owner.get(path).status_code == 404, path
    mutation = {
        "mutation_id": str(uuid.uuid4()),
        "entity_type": "JudgeScore",
        "entity_id": str(old.pk),
        "operation": "UPSERT",
        "base_version": 1,
        "payload": {"entry_id": str(entry.pk), "criterion_scores": {"a": 9}},
        "field_timestamps": {"criterion_scores": timezone.now().isoformat()},
    }
    res = owner.post(f"{base}/sync/push/", {"mutations": [mutation]}, format="json")
    assert res.json()["results"][0]["status"] == "REJECTED_FORBIDDEN"
    old.refresh_from_db()
    assert (old.total_score, old.version) == (7, 1)
    # An older page that still taps in Control changes nothing either.
    assert code_of(act(owner, "START", entry)) == "bad_action"
    assert code_of(act(owner, "PUBLISH", group)) == "bad_action"


# ---- Only the winner ---------------------------------------------------------------------------


def test_a_game_without_points_ends_with_the_side_that_won(event, boss) -> None:  # noqa: ANN001
    games = make_knockout(make_game(event, "Rope", template_type="WIN_DRAW_LOSS"))
    one, final = games["one"], games["final"]
    phone, ravi = volunteer(event, "Ravi")
    give(boss[0], one, ravi)
    assert code_of(act(phone, "START", one)) == "APPLIED"
    assert code_of(act(phone, "RESULT", one, winner="")) == "who_goes_on"  # No draw here.
    assert code_of(act(phone, "RESULT", one, winner="B")) == "APPLIED"
    final.refresh_from_db()
    assert final.side_a_registration_id == one.side_b_registration_id


def test_the_bell_of_the_scorer_opens_the_stage_page(event, boss) -> None:  # noqa: ANN001
    """It names the game and the group, not whoever stands on the stage at this moment."""
    group, _entries = make_songs(event)
    _client, person = volunteer(event, "Ravi Testwala")
    give(boss[0], group, person)
    [line] = my_alerts.alerts_for(person)["items"][:1]
    assert line["url"] == f"/work/events/{event.slug}/stage/{group.pk}"
    assert (line["side_a"], line["game"]) == ("", "Songs")


def test_old_descriptions_do_not_speak_of_judges_and_own_words_stay(event) -> None:  # noqa: ANN001
    migration = import_module("events.migrations.0059_no_more_judged_on")
    old, old_hi, (new, new_hi) = migration.OLD[0]
    game = make_game(event, "Songs", rules_summary=old, rules_summary_hi=old_hi)
    mine = make_game(event, "Poems", rules_summary="Two minutes each.", rules_summary_hi=old_hi)
    kind = m.ActivityType.objects.create(name="Songs", slug="songs-x", rules_summary=old)
    before = game.updated_at
    migration.replace(apps, None)
    for row in (game, mine, kind):
        row.refresh_from_db()
    assert (game.rules_summary, game.rules_summary_hi) == (new, new_hi)
    assert game.updated_at > before
    assert (mine.rules_summary, mine.rules_summary_hi) == ("Two minutes each.", new_hi)
    assert kind.rules_summary == new


def test_the_starter_list_does_not_speak_of_judges() -> None:
    migration = import_module("events.migrations.0059_no_more_judged_on")
    starter = STARTER_FILE.read_text(encoding="utf-8")
    assert not [t for old, old_hi, _ in migration.OLD for t in (old, old_hi) if t in starter]


def test_a_programme_without_names_is_going_on_until_it_ends(event, boss) -> None:  # noqa: ANN001
    """Drawing and the like: everybody works at the same time, so only Start and End are tapped."""
    group, (asha, *_) = make_songs(event)

    def live() -> list[tuple[str, str]]:
        cache.clear()
        items = APIClient().get(f"{FAIR}live/").json()["live"]
        return [(i["category_id"], i["performer_name"]) for i in items]

    assert live() == []
    tap(boss[0], group, "START")
    assert live() == [(str(group.pk), "")]
    tap(boss[0], group, "LIVE", asha)
    [(shown, name)] = live()  # One line, now with the name.
    assert (shown, bool(name)) == (str(group.pk), True)
    tap(boss[0], group, "DONE", asha)
    assert live() == [(str(group.pk), "")]
    tap(boss[0], group, "OVER")
    assert live() == []
