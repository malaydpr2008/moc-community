"""ADR 0011: deleting an event with all of its data, and starting the site fresh."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from django.core.files.base import ContentFile
from django.core.management import CommandError, call_command
from django.utils import timezone

from accounts.models import GuardianLink, MemberProfile, PersonNumber, RoleAssignment, User
from accounts.services.guests import create_guest_profile
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events import models as m
from events.services import clean_up
from events.services.current import today
from events.tests.control_client import make_admin
from sync_engine.services import build_pull_delta

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role


def _event(slug: str, **extra: Any) -> tuple[m.Festival, m.EventCategory]:
    event = m.Festival.objects.create(title=slug.title(), slug=slug, is_published=True, **extra)
    module = m.ActivityModule.objects.create(
        festival=event, name="Game", live_status="LIVE", template_type="GENERIC_SCORE"
    )
    return event, m.EventCategory.objects.create(module=module, name="Men", winners_published=True)


def _enter(category: m.EventCategory, *people: MemberProfile) -> list[m.EventRegistration]:
    return [m.EventRegistration.objects.create(category=category, member=p) for p in people]


def _guest(name: str) -> MemberProfile:
    return create_guest_profile(full_name=name)


@pytest.fixture
def admin() -> tuple[Any, MemberProfile]:
    return _person("admin@example.test", "Boss", Role.ADMIN)


def _delete(client: Any, event: m.Festival, **change: Any) -> Any:
    url = f"/api/v1/festivals/{event.slug}/delete/"
    seen = client.get(url).json()["seen"]
    return client.post(url, {"confirm": event.title, "seen": seen, **change}, format="json")


def test_deleting_an_event_takes_its_data_and_only_its_people(admin) -> None:  # noqa: ANN001
    client, _ = admin
    early = _guest("Was Here Before")
    MemberProfile.objects.filter(pk=early.pk).update(created_at=timezone.now() - timedelta(days=9))
    trial, group = _event("trial")
    main, main_group = _event("main")
    _, visitor = _person("visitor@example.test", "Has Account")
    only, both, child = _guest("Only Here"), _guest("In Both"), _guest("Child")
    GuardianLink.objects.create(guardian=visitor, child=child)
    first, second, *_ = _enter(group, only, both, child, early, visitor)
    _enter(main_group, both)
    m.Match.objects.create(category=group, side_a_registration=first, side_b_registration=second)
    game = m.TeamGame.objects.create(name="Any")
    lasting = m.LastingTeam.objects.create(game=game, name="Trial Team")
    free = m.LastingTeam.objects.create(game=game, name="Free Team")
    m.Team.objects.create(category=group, name="Trial Team", lasting_team=lasting)
    for team in (lasting, free):
        RoleAssignment.objects.create(member=visitor, role=Role.TEAM_MANAGER, scope_team_id=team.pk)
    HistoryEntry.objects.create(action="x", target_type="member", target_id=str(only.pk))

    shown = client.get("/api/v1/festivals/trial/delete/").json()
    assert (shown["entries"], shown["matches"], shown["people"]) == (5, 1, 1)
    assert shown["teams"] == ["Trial Team"]
    assert _delete(client, trial).status_code == 200

    assert list(m.Festival.objects.all()) == [main]
    assert m.EventRegistration.objects.count() == 1 and not m.Match.objects.exists()
    names = set(MemberProfile.objects.values_list("full_name", flat=True))
    assert names == {"Boss", "Has Account", "In Both", "Child", "Was Here Before"}
    assert list(m.LastingTeam.objects.all()) == [free]
    assert RoleAssignment.objects.get(member=visitor).scope_team_id == free.pk
    assert [h.action for h in HistoryEntry.objects.all()] == [clean_up.EVENT_DELETED]


def test_a_wrong_name_or_an_old_list_deletes_nothing(admin) -> None:  # noqa: ANN001
    client, _ = admin
    event, group = _event("trial")
    assert _delete(client, event, confirm="Something").json()["code"] == "wrong_name"
    seen = client.get("/api/v1/festivals/trial/delete/").json()["seen"]
    _enter(group, _guest("Came Meanwhile"))
    late = _delete(client, event, seen=seen)
    assert (late.status_code, late.json()["code"]) == (409, "changed")
    assert m.Festival.objects.count() == 1 and m.EventRegistration.objects.count() == 1


def test_only_admins_may_look_or_delete() -> None:
    event, _ = _event("trial", start_date=today())
    urls = ("/api/v1/festivals/trial/delete/", "/api/v1/admin/fresh-start/?keep=trial")
    helper, _ = make_admin(event)
    plain, _ = _person("plain@example.test", "Plain")
    for client in (helper, plain):
        for url in urls:
            assert client.get(url).status_code == 403
            body = {"keep": "trial", "confirm": event.title, "seen": "x"}
            assert client.post(url, body, format="json").status_code == 403
    assert m.Festival.objects.filter(pk=event.pk).exists()


def _fresh(client: Any, **choice: Any) -> Any:
    url = "/api/v1/admin/fresh-start/"
    asked = {"keep": "main", "games": False, **choice}
    seen = client.get(url, asked).json()["seen"]
    return client.post(url, {**asked, "confirm": " main ", "seen": seen}, format="json")


@pytest.fixture
def busy_site(admin) -> dict[str, Any]:  # noqa: ANN001
    _, boss = admin
    main, group = _event("main", entries_close_at=None)
    other, other_group = _event("other")
    m.EventInfo.objects.create(festival=main)
    _, helper = _person("helper@example.test", "Helper", Role.ADMIN)
    _, visitor = _person("visitor@example.test", "Visitor")
    GuardianLink.objects.create(guardian=visitor, child=_guest("Child"))
    guest = _guest("Guest")
    guest.avatar.save("guest.png", ContentFile(b"x"))
    regs = _enter(group, guest, visitor, boss)
    _enter(other_group, guest)
    m.Match.objects.create(category=group, side_a_registration=regs[0], side_b_registration=regs[1])
    m.EventNotice.objects.create(festival=main, author=boss)
    m.RegistrationRequest.objects.create(
        festival=main, reference_code="DIG-1", full_name="Asker", request_type="NEW"
    )
    m.LastingTeam.objects.create(game=m.TeamGame.objects.create(name="Any"), name="Test Team")
    HistoryEntry.objects.create(action="x", target_type="member", target_label="Guest")
    return {"main": main, "guest": guest, "helper": helper, "visitor": visitor, "boss": boss}


def test_a_fresh_start_keeps_the_event_its_games_and_the_accounts(
    admin,  # noqa: ANN001
    busy_site: dict[str, Any],
    django_capture_on_commit_callbacks,  # noqa: ANN001
) -> None:
    photo = busy_site["guest"].avatar
    with django_capture_on_commit_callbacks(execute=True):
        assert _fresh(admin[0]).status_code == 200
    assert not photo.storage.exists(photo.name)

    main = m.Festival.objects.get()
    assert (main.pk, main.is_published) == (busy_site["main"].pk, True)
    assert m.EventInfo.objects.filter(festival=main).exists()
    assert main.modules.get().live_status == "UPCOMING"
    assert not m.EventCategory.objects.get().winners_published
    for model, _path in clean_up.ADDED_TO_EVENT:
        assert not model.objects.exists(), model
    assert not m.LastingTeam.objects.exists()
    assert set(MemberProfile.objects.values_list("full_name", flat=True)) == {
        "Boss",
        "Helper",
        "Visitor",
        "Child",
    }
    assert "Guest" not in str(list(HistoryEntry.objects.values()))
    # A number is never given twice (ADR 0008).
    assert _guest("New").person_no > PersonNumber.objects.count() - 1


def test_a_fresh_start_never_deletes_who_signed_up_even_when_asked(
    admin,  # noqa: ANN001
    busy_site: dict[str, Any],
) -> None:
    _, scorer = _person("scorer@example.test", "Scorer")
    RoleAssignment.objects.create(
        member=scorer, role=Role.ADMIN, scope_module_id=busy_site["main"].modules.get().pk
    )
    before = set(User.objects.values_list("email", flat=True))
    # An old page may still send the choice that existed before ADR 0018.
    assert _fresh(admin[0], games=True, accounts=True).status_code == 200
    assert not m.ActivityModule.objects.exists() and m.Festival.objects.count() == 1
    assert set(User.objects.values_list("email", flat=True)) == before
    assert set(MemberProfile.objects.values_list("full_name", flat=True)) == {
        "Boss",
        "Helper",
        "Visitor",
        "Scorer",
        "Child",
    }
    assert admin[0].get("/api/v1/auth/session/").json()["authenticated"]


def test_a_child_card_of_a_signed_up_parent_cannot_be_deleted(
    admin,  # noqa: ANN001
    busy_site: dict[str, Any],
) -> None:
    child = MemberProfile.objects.get(full_name="Child")
    for card in (child, busy_site["visitor"]):
        assert admin[0].delete(f"/api/v1/admin/members/{card.pk}/").status_code == 400
        card.refresh_from_db()
        assert card.deleted_at is None


def test_phones_get_everything_again_after_a_clearing(
    admin,  # noqa: ANN001
    busy_site: dict[str, Any],
) -> None:
    client, boss = admin
    before = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    assert build_pull_delta(boss, before)["reset"] is False
    m.Festival.objects.update(updated_at=timezone.now() - timedelta(days=1))
    assert _fresh(client).status_code == 200
    answer = build_pull_delta(boss, before)
    assert answer["reset"] is True
    assert {f["slug"] for f in answer["festivals"]} >= {"main"}
    # A sync in the same clock tick as the clearing may get everything once more.
    later = (datetime.now(UTC) + timedelta(seconds=1)).isoformat()
    assert build_pull_delta(boss, later)["reset"] is False


def test_every_kind_of_event_data_is_accounted_for() -> None:
    """A new model under an event must be added to the clean-up, or named as part of its setup."""
    known = {model for model, _ in clean_up.ADDED_TO_EVENT} | set(clean_up.SETUP_OF_EVENT)
    under = {m.Festival, *known}
    for model in m.Festival._meta.apps.get_app_config("events").get_models():
        for field in model._meta.fields:
            if field.is_relation and field.related_model in {
                m.Festival,
                m.ActivityModule,
                m.EventCategory,
            }:
                assert model in under, f"{model.__name__} is not in clean_up.ADDED_TO_EVENT"


def test_the_demo_event_is_for_development_only(settings) -> None:  # noqa: ANN001
    with pytest.raises(CommandError):
        call_command("seed_demo")
    settings.DEBUG = True
    call_command("seed_demo", people=12)
    call_command("seed_demo", people=12)
    assert m.Festival.objects.filter(slug="demo-event").count() == 1
    assert MemberProfile.objects.count() == 12
    assert m.EventRegistration.objects.exists()
