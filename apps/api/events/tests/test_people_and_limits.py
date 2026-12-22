"""Spec 033: one combined limit, one card per person, both ways to pay, and safe sheets."""

from __future__ import annotations

import datetime
import io
import json
from typing import Any

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook, load_workbook
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.guests import create_guest_profile
from accounts.services.name_match import similar
from accounts.tests.test_member_register import _person
from events.models import (
    ActivityModule,
    EntryPaymentStatus,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    RegistrationRequest,
    Team,
    TeamMember,
)
from events.services import intake, people
from events.services import registration_excel as rx
from events.services.caps import evaluate_member_combined_caps, evaluate_selection_caps
from events.services.invoices import invoice_for_member, invoice_for_team

pytestmark = pytest.mark.django_db
DAY = datetime.date(2030, 1, 2)
HEAD = [
    "Game / Activity",
    "Play Format",
    "Group",
    "Category",
    "Player Name",
    "Partner / Team",
    "Village / Unit",
    "Gender",
    "Father's / Husband's Name",
    "Mobile No.",
    "Title / Topic",
]


@pytest.fixture(autouse=True)
def _clear() -> None:
    cache.clear()


@pytest.fixture
def event() -> Festival:
    fest = Festival.objects.create(
        title="Meet",
        slug="meet",
        start_date=DAY,
        end_date=DAY,
        is_published=True,
        status="OPEN_FOR_REGISTRATION",
        public_intake_open=True,
        max_sports_per_person=2,
        max_cultural_per_person=3,
        max_total_per_person=3,
        payment_mode=Festival.PaymentMode.CASH_OR_PHOTO,
    )

    def add(name: str, kind: str, style: str, fee: int, *groups: tuple[str, str, str]) -> None:
        module = ActivityModule.objects.create(
            festival=fest, name=name, kind=kind, template_type=style, entry_fee_amount=fee
        )
        for label, entry_type, gender in groups:
            EventCategory.objects.create(
                module=module,
                name=label,
                entry_type=entry_type,
                gender_filter=gender,
                format="MANUAL",
                registration_open=True,
            )

    for name in ("Game A", "Game B", "Game C"):
        add(name, "GAME", "WIN_DRAW_LOSS", 100, ("Women", "SOLO", "FEMALE"))
    add(
        "Song",
        "CULTURAL",
        "JUDGE_RUBRIC",
        100,
        ("Open to all", "SOLO", ""),
        ("Duet", "DOUBLES", ""),
        ("Group", "TEAM", ""),
    )
    for name in ("Art 1", "Art 2", "Art 3"):
        add(name, "CULTURAL", "JUDGE_RUBRIC", 100, ("Open to all", "SOLO", ""))
    add("Fun", "FUN", "PARTICIPATION", 0, ("Women", "SOLO", "FEMALE"))
    return fest


@pytest.fixture
def admin() -> tuple[APIClient, MemberProfile]:
    client, person = _person("adm33@x.test", "Admin")
    RoleAssignment.objects.create(member=person, role="ADMIN")
    return client, person


def _module(fest: Festival, name: str) -> ActivityModule:
    return ActivityModule.objects.get(festival=fest, name=name)


def _group(fest: Festival, name: str, group: str | None = None) -> EventCategory:
    groups = EventCategory.objects.filter(module__festival=fest, module__name=name)
    return groups.get(name=group) if group else groups.order_by("created_at").first()  # type: ignore[return-value]


def _card(name: str, **more: Any) -> MemberProfile:
    card = create_guest_profile(full_name=name, phone=more.pop("phone", ""))
    for key, value in more.items():
        setattr(card, key, value)
    card.save()
    return card


def _enter(fest: Festival, who: MemberProfile, *names: str) -> None:
    for name in names:
        EventRegistration.objects.create(category=_group(fest, name), member=who)


def _sheet(*rows: list[str], head: list[str] | None = None) -> SimpleUploadedFile:
    book = Workbook()
    page = book.active
    page.append(head or HEAD)
    for row in rows:
        page.append(row)
    out = io.BytesIO()
    book.save(out)
    return SimpleUploadedFile("list.xlsx", out.getvalue())


def _row(game: str, name: str, **more: str) -> list[str]:
    base = dict.fromkeys(HEAD, "") | {"Game / Activity": game, "Player Name": name}
    return [(base | more)[h] for h in HEAD]


def _photo() -> SimpleUploadedFile:
    out = io.BytesIO()
    Image.new("RGB", (60, 60), "white").save(out, "JPEG")
    return SimpleUploadedFile("paid.jpg", out.getvalue(), content_type="image/jpeg")


# --- The rule ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("names", "fits"),
    [
        (["Game A", "Game B", "Art 1"], True),
        (["Game A", "Art 1", "Art 2"], True),
        (["Art 1", "Art 2", "Art 3"], True),
        (["Game A", "Game B", "Art 1", "Fun"], True),
        (["Game A", "Game B", "Game C"], False),
        (["Game A", "Game B", "Art 1", "Art 2"], False),
        (["Game A", "Art 1", "Art 2", "Art 3"], False),
        (["Art 1", "Art 2", "Art 3", "Song"], False),
    ],
)
def test_the_rule_is_the_same_for_a_form_an_entry_and_a_sheet(
    event: Festival, names: list[str], fits: bool
) -> None:
    modules = [_module(event, n) for n in names]
    assert evaluate_selection_caps(event, modules)["ok"] is fits
    who = _card("Asha Devi")
    _enter(event, who, *names[:-1])
    if names[-1] != "Fun":
        assert evaluate_member_combined_caps(event, who, [modules[-1]])["ok"] is fits
    preview = rx.preview_festival_registration_import(
        event, _sheet(*[_row(n, "Bela Ben", **{"Mobile No.": "9800000001"}) for n in names])
    )
    over = [w for r in preview["rows"] for w in r["warnings"] if w["code"] == "cap_exceeded"]
    assert bool(over) is not fits


def test_two_groups_of_one_event_count_once(event: Festival) -> None:
    who = _card("Asha Devi")
    _enter(event, who, "Song", "Art 1", "Art 2")
    assert evaluate_member_combined_caps(event, who, [_module(event, "Song")])["ok"]


def test_no_total_limit_leaves_other_events_as_they_were(event: Festival) -> None:
    event.max_total_per_person = None
    mods = [_module(event, n) for n in ("Game A", "Game B", "Art 1", "Art 2", "Art 3")]
    assert evaluate_selection_caps(event, mods)["ok"]


# --- Public form -------------------------------------------------------------------------------


def _sign_up(event: Festival, items: list[dict[str, Any]], name: str = "Asha Devi") -> Any:
    return APIClient().post(
        f"/api/v1/festivals/{event.slug}/intake/",
        {
            "full_name": name,
            "father_or_spouse_name": "Mohan",
            "village_unit": "North",
            "phone": "9800000001",
            "gender": "FEMALE",
            "items": items,
        },
        format="json",
    )


def _approve(actor: MemberProfile) -> None:
    req = RegistrationRequest.objects.get()
    if req.status == RegistrationRequest.Status.WAITING:
        intake.approve_request(req.pk, actor=actor)


def test_form_refuses_four_and_says_which_limit(event: Festival) -> None:
    items = [
        {"category_id": str(_group(event, n).pk)} for n in ("Game A", "Game B", "Art 1", "Art 2")
    ]
    reply = _sign_up(event, items)
    assert reply.status_code == 400
    assert reply.data["code"] == "entry_limit_exceeded"
    assert (reply.data["bucket"], reply.data["limit"]) == ("total", 3)
    assert RegistrationRequest.objects.count() == 0


def test_named_partner_gets_a_card_a_fee_and_a_place_in_the_limit(
    event: Festival, admin: tuple[APIClient, MemberProfile]
) -> None:
    duet = _group(event, "Song", "Duet")
    item = {
        "category_id": str(duet.pk),
        "partner_mode": "NAMED",
        "partner_name": "Bela Ben",
        "partner_phone": "9800000002",
    }
    assert _sign_up(event, [item]).status_code == 201
    _approve(admin[1])
    partner = MemberProfile.objects.get(full_name="Bela Ben")
    assert partner.is_guest_profile and partner.phone == "+919800000002"
    listed = {p["name"]: p for p in people.people_of(event)["people"]}
    assert listed["Bela Ben"]["balance_due"] == listed["Asha Devi"]["balance_due"] == 100
    assert not TeamMember.objects.filter(member__isnull=True).exists()


def test_other_spelling_and_a_known_partner_wait_for_staff(event: Festival) -> None:
    known = _card("आशा देवी", father_or_spouse_name="मोहन", village_unit="उत्तर")
    _enter(event, known, "Art 1")
    assert _sign_up(event, [{"category_id": str(_group(event, "Art 2").pk)}]).status_code == 201
    first = RegistrationRequest.objects.get()
    assert first.status == "WAITING"
    assert [w["code"] for w in first.warnings] == ["possible_duplicate"]
    first.delete()
    item = {
        "category_id": str(_group(event, "Song", "Duet").pk),
        "partner_mode": "NAMED",
        "partner_name": "आशा देवी",
    }
    reply = _sign_up(event, [item], name="Zoya Khan")
    second = RegistrationRequest.objects.get()
    assert second.status == "WAITING"
    assert [w["code"] for w in second.warnings] == ["partner_maybe_known"]
    # The answer never says what the other person entered (FR-011).
    assert "Art 1" not in json.dumps(reply.data, default=str)


def test_a_performing_group_signs_up_and_each_person_pays(
    event: Festival, admin: tuple[APIClient, MemberProfile]
) -> None:
    item = {
        "category_id": str(_group(event, "Song", "Group").pk),
        "team_mode": "HAVE_TEAM",
        "team_name": "Star Group",
        "team_players": ["Bela Ben", "Chitra Rao"],
    }
    assert _sign_up(event, [item]).status_code == 201
    _approve(admin[1])
    entry = EventRegistration.objects.get()
    assert entry.team is not None and entry.team.members.count() == 3
    assert [p["balance_due"] for p in people.people_of(event)["people"]] == [100, 100, 100]


# --- Same person? ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("one", "two", "alike"),
    [
        ("Asha Devi", "आशा देवी", True),
        ("Aasha Devi", "Asha Devi", True),
        ("Shri Vijay Joshi", "विजय जोशी", True),
        ("Sureshbhai Pandya", "Suresh Pandya", True),
        ("Asha", "Asha Devi", True),
        ("Ram", "Raman", False),
        ("Mohan", "Mohini", False),
        ("Ramesh Bhatt", "Rajesh Bhatt", False),
        ("Asha Devi", "Asha Bhatt", False),
        ("Sunil", "Sunita", False),
        ("", "Asha", False),
    ],
)
def test_names_written_differently(one: str, two: str, alike: bool) -> None:
    assert similar(one, two) is alike
    assert similar(two, one) is alike


def test_pairs_are_listed_joined_and_flagged_when_together_over_the_limit(
    event: Festival, admin: tuple[APIClient, MemberProfile]
) -> None:
    a = _card("Asha Devi", phone="+919800000001", village_unit="North")
    b = _card("आशा देवी", phone="+919800000001")
    child = _card("Rohan Devi", phone="+919800000001")
    namesake = _card("Asha Devi", father_or_spouse_name="Sohan", village_unit="South")
    a.father_or_spouse_name = "Mohan"
    a.save()
    _enter(event, a, "Game A", "Game B")
    _enter(event, b, "Art 1", "Art 2", "Game A")
    _enter(event, child, "Art 1")
    _enter(event, namesake, "Art 1")
    EntryPaymentStatus.objects.create(
        festival=event,
        member=b,
        module=_module(event, "Art 1"),
        status="VERIFIED",
        fee_amount_snapshot=100,
    )
    old_number = invoice_for_member(event, b).number
    client, _ = admin
    url = f"/api/v1/festivals/{event.slug}/people/"
    found = client.get(url).data
    pairs = [{p["one"]["member_id"], p["two"]["member_id"]} for p in found["pairs"]]
    assert {str(a.pk), str(b.pk)} in pairs
    assert all(str(child.pk) not in p for p in pairs)
    assert {str(a.pk), str(namesake.pk)} not in pairs
    first = next(p for p in found["pairs"] if p["why"] == "phone")
    assert first["together_over_limit"] is True
    assert found["counts"]["over_limit"] == 0

    after = client.post(url, {"a": str(a.pk), "b": str(b.pk), "decision": "SAME"}, format="json")
    assert after.status_code == 200, after.data
    row = next(p for p in after.data["people"] if p["phone"] == "+919800000001" and p["games"])
    assert (row["over_limit"], row["paid_amount"], row["total"]) == (True, 100, 400)
    # Both were in Game A: one entry stays.
    assert _group(event, "Game A").registrations.count() == 1
    assert MemberProfile.objects.filter(full_name__in=["Asha Devi", "आशा देवी"]).count() == 2
    again = client.get(f"/api/v1/festivals/{event.slug}/invoices/?q={old_number}").data["results"]
    assert len(again) == 1 and again[0]["paid_amount"] == 100


def test_different_people_are_not_asked_about_again_until_details_change(
    event: Festival, admin: tuple[APIClient, MemberProfile]
) -> None:
    a, b = _card("Asha Devi", village_unit="North"), _card("Aasha Devi", village_unit="North")
    _enter(event, a, "Art 1")
    _enter(event, b, "Art 2")
    client, _ = admin
    url = f"/api/v1/festivals/{event.slug}/people/"
    body = {"a": str(b.pk), "b": str(a.pk), "decision": "DIFFERENT"}
    assert client.post(url, body, format="json").data["pairs"] == []
    assert client.get(url).data["pairs"] == []
    b.village_unit, b.phone = "Norh", "+919800000009"
    b.father_or_spouse_name = ""
    b.village_unit = "North"
    b.save()
    assert len(client.get(url).data["pairs"]) == 1


def test_joining_refuses_what_would_break_a_draw_or_a_pair(
    event: Festival, admin: tuple[APIClient, MemberProfile]
) -> None:
    a, b = _card("Asha Devi"), _card("Aasha Devi")
    duet = _group(event, "Song", "Duet")
    team = Team.objects.create(category=duet, name="Pair", captain_member=a)
    TeamMember.objects.create(team=team, member=a)
    TeamMember.objects.create(team=team, member=b)
    EventRegistration.objects.create(category=duet, team=team)
    client, _ = admin
    url = f"/api/v1/festivals/{event.slug}/people/"
    body = {"a": str(a.pk), "b": str(b.pk), "decision": "SAME"}
    reply = client.post(url, body, format="json")
    assert (reply.status_code, reply.data["code"]) == (409, "in_same_team")
    team.delete()
    _enter(event, a, "Game A")
    _enter(event, b, "Game A")
    group = _group(event, "Game A")
    one, two = list(group.registrations.all())
    Match.objects.create(category=group, side_a_registration=one, side_b_registration=two)
    assert client.post(url, body, format="json").data["code"] == "play_each_other"
    assert MemberProfile.objects.filter(pk__in=[a.pk, b.pk]).count() == 2


def test_only_organizers_join_and_strangers_see_nothing(event: Festival) -> None:
    a = _card("Asha Devi", phone="+919800000001", father_or_spouse_name="Mohan")
    _enter(event, a, "Art 1")
    url = f"/api/v1/festivals/{event.slug}/people/"
    member, _ = _person("plain33@x.test", "Plain")
    assert APIClient().get(url).status_code in (401, 403)
    assert member.get(url).status_code == 403
    manager, card = _person("mm33@x.test", "Manager")
    RoleAssignment.objects.create(member=card, role="MEMBER_MANAGER")
    assert manager.get(url).status_code == 200
    assert manager.get(url)["Cache-Control"] == "private, no-store"
    body = {"a": str(a.pk), "b": str(card.pk), "decision": "SAME"}
    assert manager.post(url, body, format="json").status_code == 403
    assert manager.post(url + "cards/").status_code == 403


def test_an_organizer_cannot_move_roles_by_joining(event: Festival) -> None:
    organizer, me = _person("org33@x.test", "Organizer")
    RoleAssignment.objects.create(member=me, role="ORGANIZER", scope_festival_id=event.pk)
    a, b = _card("Asha Devi", phone="+919800000001", village_unit="N"), _card("Asha Devi")
    RoleAssignment.objects.create(member=b, role="ADMIN")
    _enter(event, a, "Art 1")
    _enter(event, b, "Art 2")
    reply = organizer.post(
        f"/api/v1/festivals/{event.slug}/people/",
        {"a": str(a.pk), "b": str(b.pk), "decision": "SAME"},
        format="json",
    )
    assert reply.data["code"] == "card_has_role"


def test_typed_only_partners_are_listed_and_get_cards(
    event: Festival, admin: tuple[APIClient, MemberProfile]
) -> None:
    a = _card("Asha Devi")
    duet = _group(event, "Song", "Duet")
    team = Team.objects.create(category=duet, name="Pair", captain_member=a)
    TeamMember.objects.create(team=team, member=a)
    TeamMember.objects.create(team=team, guest_name="Bela Ben")
    EventRegistration.objects.create(category=duet, team=team)
    client, _ = admin
    url = f"/api/v1/festivals/{event.slug}/people/"
    assert [t["name"] for t in client.get(url).data["typed_only"]] == ["Bela Ben"]
    assert client.post(url + "cards/").data == {"made": 1}
    found = client.get(url).data
    assert found["typed_only"] == [] and found["counts"]["people"] == 2


# --- Both ways to pay --------------------------------------------------------------------------


def test_photo_from_the_invoice_waits_for_staff_and_cannot_be_sent_twice(event: Festival) -> None:
    a = _card("Asha Devi", phone="+919800000001")
    _enter(event, a, "Game A", "Art 1", "Fun")
    invoice = invoice_for_member(event, a)
    url = f"/api/v1/invoices/{invoice.token}/"
    sent = APIClient().post(url + "photo/", {"image": _photo()}, format="multipart")
    assert sent.status_code == 201, sent.data
    shown = APIClient().get(url).data
    assert (shown["photo_state"], shown["balance_due"], shown["state"]) == (
        "WAITING",
        200,
        "NOT_PAID",
    )
    assert "9800000001" not in json.dumps(shown, default=str)
    again = APIClient().post(url + "photo/", {"image": _photo()}, format="multipart")
    assert (again.status_code, again.data["code"]) == (409, "photo_waiting")
    EntryPaymentStatus.objects.update(status="REJECTED", note="Wrong photo")
    shown = APIClient().get(url).data
    assert (shown["photo_state"], shown["photo_note"]) == ("REFUSED", "Wrong photo")
    EntryPaymentStatus.objects.update(status="VERIFIED", fee_amount_snapshot=100)
    paid = APIClient().post(url + "photo/", {"image": _photo()}, format="multipart")
    assert paid.data["code"] == "already_paid"


def test_photo_is_refused_when_the_event_takes_only_cash(event: Festival) -> None:
    Festival.objects.update(payment_mode="CASH_AT_VENUE")
    a = _card("Asha Devi")
    _enter(event, a, "Art 1")
    url = f"/api/v1/invoices/{invoice_for_member(event, a).token}/photo/"
    reply = APIClient().post(url, {"image": _photo()}, format="multipart")
    assert (reply.status_code, reply.data["code"]) == (409, "cash_at_venue")
    assert APIClient().post("/api/v1/invoices/none/photo/").status_code == 404


def test_one_photo_for_a_whole_group(event: Festival) -> None:
    group = _group(event, "Song", "Group")
    people_here = [_card(n) for n in ("Asha Devi", "Bela Ben", "Chitra Rao")]
    team = Team.objects.create(category=group, name="Star", captain_member=people_here[0])
    for who in people_here:
        TeamMember.objects.create(team=team, member=who)
    entry = EventRegistration.objects.create(category=group, team=team)
    url = f"/api/v1/invoices/{invoice_for_team(entry).token}/"
    assert APIClient().post(url + "photo/", {"image": _photo()}).status_code == 201
    assert APIClient().get(url).data["photo_state"] == "WAITING"
    assert EntryPaymentStatus.objects.filter(status="PENDING").count() == 3


# --- Sheets ------------------------------------------------------------------------------------


def _import(event: Festival, admin: MemberProfile, *rows: list[str], **more: Any) -> dict[str, Any]:
    return rx.commit_festival_registration_import(event, _sheet(*rows), actor=admin, **more)


def test_a_row_without_a_format_finds_its_group(
    event: Festival, admin: tuple[APIClient, MemberProfile]
) -> None:
    pick = {
        "": "Open to all",
        "Solo": "Open to all",
        "Duet": "Duet",
        "Group": "Group",
        "समूह": "Group",
    }
    rows = [
        _row("Song", f"Person {i}", **{"Play Format": f, "Partner / Team": "Side" * (i > 1)})
        for i, f in enumerate(pick)
    ]
    shown = rx.preview_festival_registration_import(event, _sheet(*rows))["rows"]
    got = [r["category_name"] for r in shown if not r["split_from"]]
    assert got == list(pick.values())
    # A partner could mean a duet or a group: ask, and name the choices.
    unclear = rx.preview_festival_registration_import(
        event, _sheet(_row("Song", "Asha", **{"Partner / Team": "Bela"}))
    )["rows"][0]
    assert unclear["problems"][0]["code"] == "missing_format"
    assert "Duet" in unclear["problems"][0]["meta"]["choices"]


def test_partner_named_only_beside_a_player_is_entered_too(
    event: Festival, admin: tuple[APIClient, MemberProfile]
) -> None:
    row = _row(
        "Song",
        "Asha Devi",
        **{
            "Play Format": "Duet",
            "Partner / Team": "Bela Ben",
            "Village / Unit": "North",
            "Mobile No.": "9800000001",
            "Title / Topic": "Evening song",
        },
    )
    _import(event, admin[1], row)
    entry = EventRegistration.objects.get()
    assert entry.team is not None and entry.performance_title == "Evening song"
    partner = MemberProfile.objects.get(full_name="Bela Ben")
    assert partner.phone == ""  # The phone in the row is the player's.
    assert [p["balance_due"] for p in people.people_of(event)["people"]] == [100, 100]
    before = (MemberProfile.objects.count(), EventRegistration.objects.count())
    _import(event, admin[1], row)
    assert (MemberProfile.objects.count(), EventRegistration.objects.count()) == before


def test_a_partner_who_has_a_row_is_not_added_twice(
    event: Festival, admin: tuple[APIClient, MemberProfile]
) -> None:
    more = {"Play Format": "Duet"}
    _import(
        event,
        admin[1],
        _row("Song", "Asha Devi", **more, **{"Partner / Team": "Bela Ben"}),
        _row("Song", "Bela Ben", **more, **{"Partner / Team": "Asha Devi"}),
    )
    assert MemberProfile.objects.filter(is_guest_profile=True).count() == 2
    assert EventRegistration.objects.count() == 1


def test_other_spellings_are_flagged_but_never_joined(event: Festival) -> None:
    same = {"Mobile No.": "9800000001", "Village / Unit": "North"}
    shown = rx.preview_festival_registration_import(
        event,
        _sheet(
            _row("Art 1", "Asha Devi", **same),
            _row("Art 2", "आशा देवी", **same),
            _row("Art 3", "Rohan Devi", **same),
        ),
    )["rows"]
    codes = [[w["code"] for w in r["warnings"]] for r in shown]
    assert codes == [[], ["maybe_same_person"], []]
    assert len({r["person_key"] for r in shown}) == 3


def test_fun_games_never_count_in_a_sheet(event: Festival) -> None:
    rows = [_row(n, "Asha Devi", **{"Mobile No.": "9800000001"}) for n in ("Fun", "Game A")]
    event.max_sports_per_person = 1
    shown = rx.preview_festival_registration_import(event, _sheet(*rows))["rows"]
    assert all(not r["warnings"] for r in shown)


def test_template_uses_the_events_own_groups_and_its_examples_are_never_people(
    event: Festival, admin: tuple[APIClient, MemberProfile]
) -> None:
    data = rx.export_registration_template_xlsx(event)
    book = load_workbook(io.BytesIO(data))
    listed = {(r[0], r[1]) for r in book["Games and groups"].iter_rows(min_row=2, values_only=True)}
    assert {("Song", "Duet"), ("Art 1", "Open to all"), ("Fun", "Women")} <= listed
    names = {(r[0], r[4]) for r in book["Registrations"].iter_rows(min_row=2, values_only=True)}
    assert names <= listed
    result = rx.commit_festival_registration_import(
        event, SimpleUploadedFile("t.xlsx", data), actor=admin[1]
    )
    assert result["rows"] == [] and EventRegistration.objects.count() == 0


def test_left_out_rows_come_back_with_the_reason(
    event: Festival, admin: tuple[APIClient, MemberProfile]
) -> None:
    client, _ = admin
    url = f"/api/v1/festivals/{event.slug}/registrations/import/left-out/"
    sheet = _sheet(_row("Art 1", "Asha"), _row("Art 2", "@Bela"), _row("Art 3", "Chitra"))
    reply = client.post(url, {"file": sheet, "reasons": json.dumps({"3": "Over the limit"})})
    assert reply.status_code == 200
    rows = list(load_workbook(io.BytesIO(reply.content)).active.iter_rows(values_only=True))
    assert len(rows) == 2 and rows[0][-1] == "Reason"
    assert rows[1][4].startswith("'@") and rows[1][-1] == "Over the limit"
    back = rx.preview_festival_registration_import(
        event, SimpleUploadedFile("left.xlsx", reply.content)
    )
    assert len(back["rows"]) == 1
    member, _p = _person("plain34@x.test", "Plain")
    assert member.post(url, {"file": sheet, "reasons": "{}"}).status_code == 403


def test_five_hundred_rows_with_planted_repeats(
    event: Festival, admin: tuple[APIClient, MemberProfile]
) -> None:
    """SC-002: repeats are joined or shown, and strangers are never joined."""
    first = "Asha Bela Chitra Divya Esha Gita Hema Ila Jaya Kavita".split()
    last = "Joshi Bhatt Pandya Trivedi Upadhyay".split()
    rows = []
    for i in range(460):
        name = f"{first[i % 10]} {last[i // 10 % 5]}"
        rows.append(_row("Art 1", name, **{"Mobile No.": f"98{i:08d}", "Village / Unit": f"V{i}"}))
    for i in range(40):
        name = f"{first[i % 10]}a {last[i // 10 % 5]}".replace("aa ", "ah ")
        rows.append(_row("Art 2", name, **{"Mobile No.": f"98{i:08d}"}))
    _import(event, admin[1], *rows)
    found = people.people_of(event)
    phones = [(p["one"]["phone"], p["two"]["phone"]) for p in found["pairs"]]
    assert sum(1 for a, b in phones if a == b) >= 38
    assert found["counts"]["people"] >= 460
