"""ADR 0017: locked final lists, old answers that go away, and deleting a team. Made-up people."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events import models as m
from events.tests.control_client import make_admin, make_event, make_game
from events.tests.intake_client import IntakeClient

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role
API = "/api/v1"


class Lists:
    """An event with one entry of each kind, locked, and the people who might change it."""

    def __init__(self) -> None:
        self.event = make_event(0, status="OPEN_FOR_REGISTRATION")
        self.event.public_intake_open = True
        self.event.who_can_join = "MEMBERS"
        self.event.max_sports_per_person = None
        self.event.save()
        self.game = make_game(self.event, "Net game", template_type="GENERIC_SCORE")
        self.solo = self._group("Singles", "SOLO")
        self.pairs = self._group("Doubles", "DOUBLES")
        self.squads = self._group("Teams", "TEAM")
        self.boss, self.boss_card = _person("boss@example.test", "Boss", Role.ADMIN)
        self.org, self.org_card = _person("org@example.test", "Org", Role.ORGANIZER)
        self.me, self.my_card = _person("me@example.test", "Meena")
        self.other = MemberProfile.objects.create(full_name="Tara", is_guest_profile=True)
        self.entry = self._enter(self.solo, self.my_card)
        self.other_entry = self._enter(self.solo, self.other)
        kind = m.TeamGame.objects.first()
        self.lasting = m.LastingTeam.objects.create(game=kind, name="Blue")
        side = m.Team.objects.create(category=self.squads, name="Blue", lasting_team=self.lasting)
        self.team_entry = m.EventRegistration.objects.create(category=self.squads, team=side)
        self.lock()

    def _group(self, name: str, kind: str) -> m.EventCategory:
        return m.EventCategory.objects.create(module=self.game, name=name, entry_type=kind)

    def _enter(self, group: m.EventCategory, member: MemberProfile) -> m.EventRegistration:
        return m.EventRegistration.objects.create(category=group, member=member)

    def lock(self, on: bool = True) -> None:
        m.Festival.objects.filter(pk=self.event.pk).update(lists_locked=on)

    def request(self) -> m.RegistrationRequest:
        return m.RegistrationRequest.objects.create(
            festival=self.event,
            reference_code=f"DIG-{uuid.uuid4().hex[:6].upper()}",
            full_name="Nila",
            items=[{"category_id": str(self.solo.pk)}],
        )

    def suggestion(self, **more: Any) -> m.RegistrationEditSuggestion:
        return m.RegistrationEditSuggestion.objects.create(
            festival=self.event,
            registration=self.entry,
            target_member=self.my_card,
            submitted_by_member=self.my_card,
            reference_code=f"EDT-{uuid.uuid4().hex[:6].upper()}",
            proposed_changes={"full_name": "Meena Devi"},
            **more,
        )

    def state(self) -> list[Any]:
        rows = m.EventRegistration.objects.order_by("pk").values_list(
            "pk", "status", "category_id", "member_id", "team_id", "version"
        )
        return [*rows, m.TeamMember.objects.count(), MemberProfile.objects.count()]


@pytest.fixture
def lists() -> Lists:
    return Lists()


def _push(client: Any, kind: str, pk: Any, payload: dict[str, Any], base: int) -> dict[str, Any]:
    change = {
        "mutation_id": str(uuid.uuid4()),
        "entity_type": kind,
        "entity_id": str(pk),
        "operation": "UPSERT",
        "base_version": base,
        "payload": payload,
        "field_timestamps": dict.fromkeys(payload, timezone.now().isoformat()),
    }
    res = client.post(f"{API}/sync/push/", {"mutations": [change]}, format="json")
    assert res.status_code == 200, res.content
    return res.json()["results"][0]


def test_an_organizer_can_change_nothing_on_a_locked_list(lists: Lists) -> None:
    asked, suggested, nobody = lists.request(), lists.suggestion(), str(uuid.uuid4())
    done = lists.request()
    done.status = "AUTO_ADDED"
    done.save()
    solo, pairs, squads = (
        f"{API}/categories/{c.pk}" for c in (lists.solo, lists.pairs, lists.squads)
    )
    one, side = (f"{API}/registrations/{r.pk}/" for r in (lists.entry, lists.team_entry))
    event, asks = f"{API}/festivals/fair", f"{API}/requests/{asked.pk}"
    other = str(lists.other.pk)
    ways: list[tuple[str, str, dict[str, Any]]] = [
        ("post", f"{solo}/registrations/", {"member_id": str(lists.org_card.pk)}),
        ("post", f"{solo}/registrations/bulk/", {"member_ids": [str(lists.org_card.pk)]}),
        ("post", f"{pairs}/pairs/", {"member_a_id": other, "guest_b_name": "Uma"}),
        (
            "post",
            f"{pairs}/pairs/combine/",
            {"registration_a_id": nobody, "registration_b_id": str(lists.entry.pk)},
        ),
        ("post", f"{squads}/build-team/", {"registration_ids": [str(lists.entry.pk)]}),
        (
            "post",
            f"{squads}/team-entry/",
            {"team_id": str(lists.lasting.pk), "member_ids": [other]},
        ),
        ("put", f"{side}squad/", {"players": [{"member_id": other}]}),
        ("post", f"{side}squad/add/", {"name": "Uma"}),
        ("patch", one, {"status": "WITHDRAWN"}),
        ("patch", one, {"status": "DISQUALIFIED"}),
        ("patch", one, {"performance_title": "Song"}),
        ("patch", side, {"team_name": "Red"}),
        ("delete", one, {}),
        ("post", f"{asks}/approve/", {}),
        ("post", f"{asks}/merge/", {"target_member_id": other}),
        ("post", f"{asks}/apply-correction/", {"target_member_id": other}),
        ("post", f"{API}/requests/{done.pk}/undo/", {}),
        ("post", f"{API}/edit-suggestions/{suggested.pk}/approve/", {}),
        ("post", f"{event}/registrations/imports/{nobody}/undo/", {}),
        ("post", f"{event}/people/", {"a": other, "b": str(lists.my_card.pk), "decision": "SAME"}),
        ("post", f"{event}/control/late/", {"category_id": str(lists.solo.pk), "member_id": other}),
        ("delete", f"{API}/modules/{lists.game.pk}/", {}),
        ("delete", f"{API}/admin/members/{other}/", {}),
    ]
    before = lists.state()
    for method, url, body in ways:
        res = getattr(lists.org, method)(url, body, format="json")
        assert (res.status_code, res.json()["code"]) == (409, "lists_locked"), (url, res.content)
        assert lists.state() == before, url
    sheet = SimpleUploadedFile("list.csv", b"Name,Game\nUma,Net game\n", content_type="text/csv")
    res = lists.org.post(
        f"{event}/registrations/import/commit/", {"file": sheet}, format="multipart"
    )
    assert (res.status_code, res.json()["code"]) == (409, "lists_locked")
    assert lists.state() == before


def test_an_offline_change_is_refused_but_checking_in_works(lists: Lists) -> None:
    entry = lists.entry
    gone = _push(lists.org, "EventRegistration", entry.pk, {"status": "WITHDRAWN"}, entry.version)
    walk_in = {"category_id": str(lists.solo.pk), "member_id": str(lists.org_card.pk)}
    late = _push(lists.org, "EventRegistration", uuid.uuid4(), walk_in, 0)
    ask = lists.request()
    yes = _push(lists.org, "RegistrationRequest", ask.pk, {"action": "approve"}, ask.version)
    for answer in (gone, late, yes):
        assert answer["status"] == "REJECTED_FORBIDDEN"
        assert answer["detail"] == "lists_locked"
    here = _push(lists.org, "EventRegistration", entry.pk, {"status": "CHECKED_IN"}, entry.version)
    assert here["status"] == "APPLIED"
    no = _push(lists.org, "RegistrationRequest", ask.pk, {"action": "reject"}, ask.version)
    assert no["status"] == "APPLIED"
    url = f"{API}/registrations/{entry.pk}/"
    for body in ({"status": "REGISTERED"}, {"seed_number": 1}, {"notes": "Has the red kit"}):
        assert lists.org.patch(url, body, format="json").status_code == 200, body


def test_nobody_takes_their_own_name_off(lists: Lists) -> None:
    url = f"{API}/registrations/{lists.entry.pk}/"
    res = lists.me.patch(url, {"status": "WITHDRAWN"}, format="json")
    assert (res.status_code, res.json()["code"]) == (409, "lists_locked")
    mine = lists.me.get(f"{API}/me/entries/").json()[0]
    assert (mine["can_withdraw"], mine["lists_locked"]) == (False, True)
    check = lists.me.get(f"{API}/categories/{lists.solo.pk}/join/").json()
    assert (check["state"], check["can_withdraw"], check["lists_locked"]) == ("joined", False, True)
    # Somebody who is not in cannot join either.
    new, _ = _person("new@example.test", "Nina")
    assert new.get(f"{API}/categories/{lists.solo.pk}/join/").json()["state"] == "closed"
    joined = new.post(f"{API}/categories/{lists.solo.pk}/registrations/", {}, format="json")
    assert joined.json()["code"] == "lists_locked"

    lists.lock(on=False)
    assert lists.me.get(f"{API}/me/entries/").json()[0]["can_withdraw"] is True
    assert lists.me.patch(url, {"status": "WITHDRAWN"}, format="json").status_code == 200


def test_the_admin_still_changes_the_lists(lists: Lists) -> None:
    solo = f"{API}/categories/{lists.solo.pk}/registrations/"
    added = lists.boss.post(solo, {"member_id": str(lists.org_card.pk)}, format="json")
    assert added.status_code == 201, added.content
    ask, change = lists.request(), lists.suggestion()
    assert (
        lists.boss.post(f"{API}/requests/{ask.pk}/approve/", {}, format="json").status_code == 200
    )
    ok = lists.boss.post(f"{API}/edit-suggestions/{change.pk}/approve/", {}, format="json")
    assert ok.status_code == 200, ok.content
    url = f"{API}/registrations/{lists.entry.pk}/"
    assert lists.boss.patch(url, {"status": "WITHDRAWN"}, format="json").status_code == 200


def test_people_can_still_ask_and_nothing_is_added_by_itself(lists: Lists) -> None:
    before = m.EventRegistration.objects.count()
    form = {
        "full_name": "Kiran",
        "phone": "9876500011",
        "gender": "MALE",
        "date_of_birth": "2000-01-01",
        "items": [{"category_id": str(lists.solo.pk)}],
    }
    for is_open in (True, False):  # Also when an organizer closed the form.
        m.Festival.objects.filter(pk=lists.event.pk).update(public_intake_open=is_open)
        form["full_name"] = f"Kiran {'One' if is_open else 'Two'}"
        form["phone"] = "9876500011" if is_open else "9876500022"
        res = IntakeClient().post(f"{API}/festivals/fair/intake/", form, format="json")
        assert res.status_code == 201, res.content
        assert res.json()["status"] == "WAITING"
    assert m.EventRegistration.objects.count() == before
    fix = lists.me.post(
        f"{API}/festivals/fair/edit-suggestions/",
        {"registration_id": str(lists.entry.pk), "proposed_changes": {"full_name": "Meena D"}},
        format="json",
    )
    assert fix.status_code == 201, fix.content


def test_only_an_admin_locks_and_opens(lists: Lists) -> None:
    url = f"{API}/festivals/fair/"
    helper, _ = make_admin(lists.event)
    for who in (lists.org, helper, lists.me):
        assert who.patch(url, {"lists_locked": False}, format="json").status_code == 403
    # An organizer may still save the other settings of the event.
    same = lists.org.patch(url, {"lists_locked": True, "venue": "Hall"}, format="json")
    assert same.status_code == 200
    late = helper.get(f"{API}/festivals/fair/control/late/").json()
    assert {g["problem"] for g in late} == {"lists_locked"}
    assert (
        lists.boss.patch(url, {"lists_locked": False}, format="json").json()["lists_locked"]
        is False
    )
    assert HistoryEntry.objects.filter(action="festival.settings_changed").exists()


def test_an_old_answer_is_not_shown_for_ever(lists: Lists) -> None:
    now = timezone.now()
    waits = lists.suggestion()
    fresh = lists.suggestion(status="REJECTED", reviewed_at=now - timedelta(days=1))
    lists.suggestion(status="REJECTED", reviewed_at=now - timedelta(days=4))
    lists.suggestion(status="APPROVED", reviewed_at=now - timedelta(days=30))
    m.IdentityClaimRequest.objects.create(
        festival=lists.event,
        requester=lists.my_card,
        target_guest=lists.other,
        reference_code="CLM-OLD001",
        status="REJECTED",
        reviewed_at=now - timedelta(days=4),
    )
    status = lists.me.get(f"{API}/festivals/fair/my-sheet-status/").json()
    assert {s["id"] for s in status["my_edit_suggestions"]} == {str(waits.pk), str(fresh.pk)}
    assert status["my_claims"] == []


def test_a_team_made_by_mistake_can_be_deleted(lists: Lists) -> None:
    team = lists.lasting
    RoleAssignment.objects.create(
        member=lists.my_card, role=Role.TEAM_MANAGER, scope_team_id=team.pk
    )
    m.LastingTeamPlayer.objects.create(team=team, member=lists.other)
    url = f"{API}/teams/{team.pk}/"
    assert lists.me.delete(url).status_code == 403  # Its manager may change it, not delete it.
    entered = lists.org.delete(url)
    assert (entered.status_code, entered.json()["code"]) == (409, "team_entered")
    assert entered.json()["value"] == "Fair, Net game"

    lists.team_entry.status = "WITHDRAWN"
    lists.team_entry.save()
    assert lists.org.delete(url).status_code == 204
    assert not m.LastingTeam.objects.filter(pk=team.pk).exists()
    assert not RoleAssignment.everything.filter(scope_team_id=team.pk).exists()
    assert MemberProfile.objects.filter(pk=lists.other.pk).exists()
    assert m.EventRegistration.objects.filter(pk=lists.team_entry.pk).exists()
    assert HistoryEntry.objects.filter(action="team.delete", target_label="Blue").exists()
    assert lists.org.get(url).status_code == 404
