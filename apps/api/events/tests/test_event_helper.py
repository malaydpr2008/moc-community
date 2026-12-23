"""Spec 011 Part D: the New event helper and the event dashboard (T014-T016)."""

from __future__ import annotations

import pytest
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from core.history import record
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    ActivityType,
    Division,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    ScheduleBlock,
    ScheduleTrack,
    Team,
    TeamMember,
)
from events.tests.test_site_layout import _client, _days, _member


def _organizer():  # noqa: ANN202
    user, _ = _member("org@samaj.test", "Org", RoleAssignment.Role.ORGANIZER)
    return _client(user)


@pytest.mark.django_db
def test_a_helper_who_leaves_at_step_3_comes_back_to_a_draft_at_step_3():
    """US3 acceptance 1, with 2 activities and 3 groups (the independent test's event)."""
    c = _organizer()
    res = c.post(
        "/api/v1/festivals/",
        {
            "title": "Diwali Meet",
            "title_hi": "दिवाली मिलन",
            "start_date": str(_days(20)),
            "setup_step": 2,
        },
        format="json",
    )
    assert res.status_code == 201, res.json()
    slug = res.json()["slug"]
    carrom = ActivityType.objects.get(slug="carrom")
    singing = ActivityType.objects.get(slug="singing")
    res = c.put(
        f"/api/v1/festivals/{slug}/library-activities/",
        {"activity_type_ids": [str(carrom.pk), str(singing.pk)]},
        format="json",
    )
    assert res.json() == {"added": 2, "removed": 0, "kept": []}
    assert (
        c.patch(f"/api/v1/festivals/{slug}/", {"setup_step": 3}, format="json").status_code == 200
    )

    # They come back later: the event is still a draft, at step 3.
    row = next(f for f in c.get("/api/v1/festivals/?include_drafts=1").json() if f["slug"] == slug)
    assert row["is_published"] is False and row["setup_step"] == 3

    modules = {m["slug"]: m for m in c.get(f"/api/v1/festivals/{slug}/").json()["modules"]}
    u16, open_, women = (Division.objects.get(slug=s) for s in ("under-16", "open", "women"))
    c.put(
        f"/api/v1/modules/{modules['carrom']['id']}/library-groups/",
        {"division_ids": [str(u16.pk), str(open_.pk)]},
        format="json",
    )
    c.put(
        f"/api/v1/modules/{modules['singing']['id']}/library-groups/",
        {"division_ids": [str(women.pk)]},
        format="json",
    )
    board = c.get(f"/api/v1/festivals/{slug}/dashboard/").json()
    assert board["activities"] == 2 and len(board["groups"]) == 3
    keys = [j["key"] for j in board["jobs"]]
    assert keys == ["entries", "draws", "schedule", "staff", "results", "winners"]
    singing_group = next(g for g in board["groups"] if g["module_slug"] == "singing")
    assert singing_group["stage"] is True and singing_group["needs_draw"] is True


@pytest.mark.django_db
def test_unticking_removes_only_empty_activities_and_groups():
    c = _organizer()
    slug = c.post("/api/v1/festivals/", {"title": "Meet"}, format="json").json()["slug"]
    carrom = ActivityType.objects.get(slug="carrom")
    chess = ActivityType.objects.get(slug="chess")
    c.put(
        f"/api/v1/festivals/{slug}/library-activities/",
        {"activity_type_ids": [str(carrom.pk), str(chess.pk)]},
        format="json",
    )
    festival = Festival.objects.get(slug=slug)
    carrom_module = festival.modules.get(activity_type=carrom)
    open_ = Division.objects.get(slug="open")
    c.put(
        f"/api/v1/modules/{carrom_module.pk}/library-groups/",
        {"division_ids": [str(open_.pk)]},
        format="json",
    )
    group = carrom_module.categories.get()
    assert group.entry_type == "SOLO" and group.format == "KNOCKOUT" and group.name == open_.name
    EventRegistration.objects.create(
        category=group, member=MemberProfile.objects.create(full_name="A")
    )

    # Untick both: chess (empty) goes, carrom (has an entry) stays and is named.
    res = c.put(
        f"/api/v1/festivals/{slug}/library-activities/", {"activity_type_ids": []}, format="json"
    ).json()
    assert res["removed"] == 1 and res["kept"] == [carrom_module.name]
    res = c.put(
        f"/api/v1/modules/{carrom_module.pk}/library-groups/", {"division_ids": []}, format="json"
    ).json()
    assert res == {"added": 0, "removed": 0, "kept": [open_.name]}


@pytest.mark.django_db
def test_only_the_event_managers_use_the_helper_and_dashboard():
    c = _organizer()
    slug = c.post("/api/v1/festivals/", {"title": "Meet"}, format="json").json()["slug"]
    other, _ = _member("m@samaj.test", "Member")
    assert _client(other).get(f"/api/v1/festivals/{slug}/dashboard/").status_code == 403
    res = _client(other).put(
        f"/api/v1/festivals/{slug}/library-activities/", {"activity_type_ids": []}, format="json"
    )
    assert res.status_code == 403
    assert _client().get(f"/api/v1/festivals/{slug}/dashboard/").status_code in (401, 403)
    assert (
        c.patch(f"/api/v1/festivals/{slug}/", {"setup_step": 9}, format="json").status_code == 400
    )


@pytest.mark.django_db
def test_an_event_with_no_activities_shows_no_empty_tabs():
    """US3 acceptance 2: a meeting or puja with no activities."""
    c = _organizer()
    slug = c.post(
        "/api/v1/festivals/",
        {"title": "Annual meeting", "venue": "Hall", "is_published": True},
        format="json",
    ).json()["slug"]
    sections = _client().get(f"/api/v1/festivals/{slug}/sections/").json()
    for tab in ("activities", "schedule", "draws", "results", "winners"):
        assert sections[tab] is False, tab
    board = c.get(f"/api/v1/festivals/{slug}/dashboard/").json()
    assert board["groups"] == [] and not any(j["done"] for j in board["jobs"])


def _entered(slug: str, name: str, **values):  # noqa: ANN003, ANN202
    group = EventCategory.objects.filter(module__festival__slug=slug).first()
    person = MemberProfile.objects.create(full_name=name, **values)
    return EventRegistration.objects.create(category=group, member=person), group


def _with_a_game(c, title: str) -> str:  # noqa: ANN001
    slug = c.post("/api/v1/festivals/", {"title": title}, format="json").json()["slug"]
    game = ActivityModule.objects.create(
        festival=Festival.objects.get(slug=slug), name="Board", slug=f"board-{slug}"
    )
    EventCategory.objects.create(module=game, name="Open")
    return slug


@pytest.mark.django_db
def test_today_counts_people_once_and_matches_without_a_time():
    """Spec 039: a person with two entries is one person, and a finished match needs no time."""
    c = _organizer()
    slug = _with_a_game(c, "Meet")
    one, group = _entered(slug, "Asha")
    two, _ = _entered(slug, "Dev")
    second = EventCategory.objects.create(module=group.module, name="Pairs")
    team = Team.objects.create(name="Asha and Isha", category=second)
    TeamMember.objects.create(team=team, member=one.member)
    TeamMember.objects.create(team=team, member=MemberProfile.objects.create(full_name="Isha"))
    EventRegistration.objects.create(category=second, team=team)
    gone, _ = _entered(slug, "Gone")
    EventRegistration.objects.filter(pk=gone.pk).update(status="WITHDRAWN")
    sides = {"category": group, "side_a_registration": one, "side_b_registration": two}
    Match.objects.create(**sides)
    Match.objects.create(**sides, status=Match.Status.COMPLETED)
    Match.objects.create(**sides, scheduled_at=timezone.now())
    # The plan of the days gives a time through its places.
    court = ScheduleTrack.objects.create(festival=group.module.festival, title="Court")
    ScheduleBlock.objects.create(track=court, category=group, match=Match.objects.create(**sides))
    board = c.get(f"/api/v1/festivals/{slug}/dashboard/").json()
    assert board["people"] == 3
    assert board["no_time"] == 1


@pytest.mark.django_db
def test_last_changes_are_of_this_event_and_hold_no_values():
    c = _organizer()
    slug, other = _with_a_game(c, "Meet"), _with_a_game(c, "Other meet")
    mine, group = _entered(slug, "Asha", phone="9800000011")
    theirs, _ = _entered(other, "Dev")
    HistoryEntry.objects.all().delete()
    actor = MemberProfile.objects.create(full_name="Meera")
    record(actor, "entry.late", "registration", mine.pk, "Asha", {"phone": "9800000011"})
    record(actor, "entry.late", "registration", theirs.pk, "Dev")
    record(actor, "member.edit", "member", mine.member_id, "Asha")
    record(actor, "draw.lock", "category", "not-a-number", "Lost")
    record(actor, "event.podium.save", "category", group.pk, "Open")
    res = c.get(f"/api/v1/festivals/{slug}/dashboard/")
    changes = res.json()["changes"]
    assert [(x["action"], x["label"], x["who"]) for x in changes] == [
        ("event.podium.save", "Open", "Meera"),
        ("entry.late", "Asha", "Meera"),
    ]
    assert "9800000011" not in res.content.decode()
    for _ in range(6):
        record(actor, "event.podium.save", "category", group.pk, "Open")
    assert len(c.get(f"/api/v1/festivals/{slug}/dashboard/").json()["changes"]) == 5
