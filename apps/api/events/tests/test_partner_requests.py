"""Spec 039: a partner's name that somebody wrote leads to a pair, and nobody is there twice."""

from __future__ import annotations

import json
from typing import Any

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.guests import create_guest_profile
from core.models import HistoryEntry
from events.models import (
    EventRegistration,
    RegistrationEditSuggestion,
    RegistrationRequest,
    TeamMember,
)
from events.services import people
from events.tests.test_registration_excel import _setup_excel_festival, _user_client

pytestmark = pytest.mark.django_db
PENDING = RegistrationEditSuggestion.Status.PENDING
APPROVED = RegistrationEditSuggestion.Status.APPROVED


@pytest.fixture
def ev() -> dict[str, Any]:
    cache.clear()
    env = _setup_excel_festival(slug="partners")
    fest = env["festival"]
    fest.who_can_join = "MEMBERS"
    fest.max_sports_per_person = 1
    fest.save()
    env["cat"] = env["cats"]["b_men_open_d"]
    env["admin"], _ = _user_client("boss@example.test", "Site Admin", RoleAssignment.Role.ADMIN)
    env["guest"] = APIClient()
    return env


def _looks(ev: dict[str, Any], name: str, **more: Any) -> EventRegistration:
    member = create_guest_profile(full_name=name, gender="MALE", **more)
    MemberProfile.objects.filter(pk=member.pk).update(village_unit="Oakville")
    return EventRegistration.objects.create(category=ev["cat"], member=member, needs_partner=True)


def _ask(ev: dict[str, Any], entry: EventRegistration, **changes: Any) -> str:
    answer = ev["guest"].post(
        f"/api/v1/festivals/{ev['festival'].slug}/edit-suggestions/",
        {
            "registration_id": str(entry.pk),
            "proposed_changes": changes,
            "submitter_name": "A Visitor",
            "submitter_phone": "9876500001",
        },
        format="json",
    )
    assert answer.status_code == 201, answer.content
    return str(answer.json()["id"])


def _pair(ev: dict[str, Any], entry: EventRegistration, **body: Any) -> Any:
    return ev["admin"].post(
        f"/api/v1/categories/{ev['cat'].pk}/pairs/combine/",
        {"registration_a_id": str(entry.pk), **body},
        format="json",
    )


def _people(ev: dict[str, Any]) -> dict[str, Any]:
    return dict(ev["admin"].get(f"/api/v1/festivals/{ev['festival'].slug}/people/").json())


def _doubtful(ev: dict[str, Any]) -> list[set[str]]:
    return [{p["one"]["member_id"], p["two"]["member_id"]} for p in _people(ev)["pairs"]]


def _decide(ev: dict[str, Any], a: Any, b: Any, decision: str) -> Any:
    return ev["admin"].post(
        f"/api/v1/festivals/{ev['festival'].slug}/people/",
        {"a": str(a), "b": str(b), "decision": decision},
        format="json",
    )


def test_saving_the_pair_answers_the_request(ev: dict[str, Any]) -> None:
    asha = _looks(ev, "Asha Example")
    asked = _ask(ev, asha, partner_name="Bela Written")
    made = _pair(ev, asha, guest_b_name="Bela Written")
    assert made.status_code == 201, made.content
    request = RegistrationEditSuggestion.objects.get(pk=asked)
    assert request.status == APPROVED and request.reviewed_by is not None
    assert str(request.registration_id) == made.json()["id"]
    note = HistoryEntry.objects.get(action="event.edit_suggestion.approved", target_id=asked)
    assert "Bela" not in json.dumps(note.changes)


def test_staff_may_answer_with_a_name_that_is_written_differently(ev: dict[str, Any]) -> None:
    asha, bela = _looks(ev, "Asha Example"), _looks(ev, "Bela Example")
    asked = _ask(ev, asha, partner_name="Friend of Asha")
    assert _pair(ev, asha, registration_b_id=str(bela.pk), suggestion_id=asked).status_code == 201
    assert RegistrationEditSuggestion.objects.get(pk=asked).status == APPROVED


def test_other_wishes_stay_with_the_pair_and_wait(ev: dict[str, Any]) -> None:
    asha, bela = _looks(ev, "Asha Example"), _looks(ev, "Bela Example")
    both = _ask(ev, asha, partner_name="Bela Example", full_name="Asha Sample")
    another = _ask(ev, bela, partner_name="Somebody Else")
    pair = _pair(ev, asha, registration_b_id=str(bela.pk)).json()["id"]
    first = RegistrationEditSuggestion.objects.get(pk=both)
    assert (first.status, first.proposed_changes) == (PENDING, {"full_name": "Asha Sample"})
    assert (str(first.registration_id), first.target_member_id) == (pair, asha.member_id)
    second = RegistrationEditSuggestion.objects.get(pk=another)
    assert second.status == PENDING
    assert second.proposed_changes["partner_name"] == "Somebody Else"
    assert str(second.registration_id) == pair
    # The rest can still be approved, and it changes the right one of the two.
    done = ev["admin"].post(f"/api/v1/edit-suggestions/{both}/approve/", {}, format="json")
    assert done.status_code == 200, done.content
    asha.member.refresh_from_db()  # type: ignore[union-attr]
    bela.member.refresh_from_db()  # type: ignore[union-attr]
    assert asha.member.full_name == "Asha Sample"  # type: ignore[union-attr]
    assert bela.member.full_name == "Bela Example"  # type: ignore[union-attr]


def test_the_written_name_is_for_staff_only(ev: dict[str, Any]) -> None:
    asha = _looks(ev, "Asha Example")
    EventRegistration.objects.filter(pk=asha.pk).update(requested_partner_name="Bela Written")
    (row,) = _people(ev)["people"]
    assert "Bela Written" in json.dumps(row)
    slug = ev["festival"].slug
    for address in (
        f"categories/{ev['cat'].pk}/",
        f"festivals/{slug}/",
        f"festivals/{slug}/participant-sheet/",
    ):
        seen = ev["guest"].get(f"/api/v1/{address}")
        assert seen.status_code == 200
        assert "Bela Written" not in seen.content.decode()
    assert ev["guest"].get(f"/api/v1/festivals/{slug}/people/").status_code in (401, 403)


def _send(ev: dict[str, Any], name: str, partner: str) -> RegistrationRequest:
    answer = ev["guest"].post(
        f"/api/v1/festivals/{ev['festival'].slug}/intake/",
        {
            "request_type": "NEW",
            "full_name": name,
            "father_or_spouse_name": "Father Example",
            "gender": "MALE",
            "date_of_birth": "1990-05-05",
            "village_unit": "Oakville",
            "phone": "9876543210",
            "items": [
                {
                    "category_id": str(ev["cat"].pk),
                    "partner_mode": "NAMED",
                    "partner_name": partner,
                }
            ],
        },
        format="json",
    )
    assert answer.status_code == 201, answer.content
    return RegistrationRequest.objects.get(reference_code=answer.json()["reference_code"])


def test_a_new_entry_that_names_somebody_who_looks_becomes_the_pair(ev: dict[str, Any]) -> None:
    bela = _looks(ev, "Bela Example")
    waits = _send(ev, "Farid Fresh", "Bela Example")
    assert waits.status == RegistrationRequest.Status.WAITING
    assert "partner_maybe_known" in {w["code"] for w in waits.warnings}
    done = ev["admin"].post(
        f"/api/v1/requests/{waits.pk}/approve/",
        {
            "base_version": waits.version,
            "partner_links": {str(ev["cat"].pk): str(bela.member_id)},
        },
        format="json",
    )
    assert done.status_code == 200, done.content
    entry = EventRegistration.objects.get(category=ev["cat"])
    assert entry.team is not None and not entry.needs_partner
    assert {m.member.full_name for m in entry.team.members.all() if m.member} == {
        "Farid Fresh",
        "Bela Example",
    }
    waits.refresh_from_db()
    assert waits.created_registration_ids == [str(entry.pk)]
    assert MemberProfile.objects.filter(full_name="Bela Example").count() == 1


def test_a_partner_written_by_a_member_is_a_person_at_once(ev: dict[str, Any]) -> None:
    bela = _looks(ev, "Bela Example")
    client, _ = _user_client("m@example.test", "Mohan Member", None, gender="MALE")
    made = client.post(
        f"/api/v1/categories/{ev['cat'].pk}/registrations/",
        {"team_name": "Mohan and Bela", "teammates": [{"guest_name": "Bela Example"}]},
        format="json",
    )
    assert made.status_code == 201, made.content
    written = TeamMember.objects.get(team__category=ev["cat"], member__full_name="Bela Example")
    assert _doubtful(ev) == [{str(bela.member_id), str(written.member_id)}]
    assert _people(ev)["typed_only"] == []
    assert _decide(ev, bela.member_id, written.member_id, "SAME").status_code == 200
    # The entry that still looked is gone; the pair stays.
    assert not EventRegistration.objects.filter(category=ev["cat"], needs_partner=True).exists()
    assert MemberProfile.objects.filter(full_name="Bela Example").count() == 1


def test_names_typed_by_staff_for_a_pair_are_people_too(ev: dict[str, Any]) -> None:
    made = ev["admin"].post(
        f"/api/v1/categories/{ev['cat'].pk}/pairs/",
        {"guest_a_name": "Asha Example", "guest_b_name": "Bela Example"},
        format="json",
    )
    assert made.status_code == 201, made.content
    found = _people(ev)
    assert [p["name"] for p in found["people"]] == ["Asha Example", "Bela Example"]
    assert found["typed_only"] == []


def test_somebody_who_is_only_on_the_site_is_found_and_joined(ev: dict[str, Any]) -> None:
    _, account = _user_client("bela@example.test", "Bela Example", None, gender="MALE")
    looks = _looks(ev, "Bela Example", phone="+919800000001")
    assert _doubtful(ev) == [{str(account.pk), str(looks.member_id)}]
    # They are not counted among the people of the event.
    assert [p["member_id"] for p in _people(ev)["people"]] == [str(looks.member_id)]
    assert people.open_questions(ev["festival"])["maybe_same"] == 1
    assert _decide(ev, account.pk, looks.member_id, "SAME").status_code == 200
    looks.refresh_from_db()
    assert looks.member_id == account.pk  # The card with an account stays.
    assert MemberProfile.objects.filter(pk=account.pk, deleted_at__isnull=True).exists()


def test_different_people_are_not_asked_about_again(ev: dict[str, Any]) -> None:
    looks, other = _looks(ev, "Bela Example"), create_guest_profile(full_name="Bela Example")
    assert len(_doubtful(ev)) == 1
    assert _decide(ev, other.pk, looks.member_id, "DIFFERENT").status_code == 200
    assert _doubtful(ev) == []


def test_from_outside_only_the_whole_name_counts(ev: dict[str, Any]) -> None:
    _looks(ev, "Bela Example")
    _looks(ev, "Chetan")
    for name in ("Bela", "Chetan", "Chetan Sample", "Bela Sample"):
        create_guest_profile(full_name=name)
    assert _doubtful(ev) == []
    create_guest_profile(full_name="Belaben Example")
    assert len(_doubtful(ev)) == 1


def test_a_name_that_many_have_gives_a_few_questions_with_the_likeliest_first(
    ev: dict[str, Any],
) -> None:
    _looks(ev, "Bela Example", phone="+919800000001")
    cards = [create_guest_profile(full_name="Bela Example") for _ in range(6)]
    same_phone = create_guest_profile(full_name="Bela Example", phone="+919800000001")
    pairs = _people(ev)["pairs"]
    assert [p["why"] for p in pairs] == ["phone", "name", "name"]
    assert str(same_phone.pk) in {pairs[0]["one"]["member_id"], pairs[0]["two"]["member_id"]}
    assert len(cards) == 6


def test_two_people_outside_the_event_are_not_its_business(ev: dict[str, Any]) -> None:
    a, b = (create_guest_profile(full_name="Bela Example") for _ in range(2))
    assert _doubtful(ev) == []
    for decision in ("SAME", "DIFFERENT"):
        assert _decide(ev, a.pk, b.pk, decision).status_code == 404


def test_the_site_is_looked_through_without_a_question_for_each_person(
    ev: dict[str, Any], django_assert_max_num_queries: Any
) -> None:
    for n in range(5):
        _looks(ev, f"Player{n} Example{n}")
        create_guest_profile(full_name=f"Player{n} Example{n}")
    for n in range(60):
        create_guest_profile(full_name=f"Reader{n} Sample{n}")
    with django_assert_max_num_queries(20):
        assert len(people.people_of(ev["festival"])["pairs"]) == 5
