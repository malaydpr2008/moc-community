"""Spec 032, Release A: fees and invoices, fun games, safe sign-up, teams, opening and closing."""

from __future__ import annotations

import datetime
import json
import uuid
from typing import Any

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment, community_day_end, community_today
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    ActivityType,
    EntryInvoice,
    EntryPaymentStatus,
    EventCategory,
    EventInfo,
    EventRegistration,
    Festival,
    PaymentReceipt,
    RegistrationRequest,
    Team,
    TeamMember,
)
from events.services import caps, draws, intake, invoices, setup
from events.services.member_payments import move_member_payments
from events.services.payment_receipts import set_entry_payment_status_direct

pytestmark = pytest.mark.django_db
User = get_user_model()
SOLO = EventCategory.EntryType.SOLO
PAIR = EventCategory.EntryType.DOUBLES
TEAM = EventCategory.EntryType.TEAM
PRIVATE = ("9876543210", "+919876543210", "Secret Father", "Secret District", "1990-04-05")


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def _client(name: str, role: str | None = None, **profile: Any) -> tuple[APIClient, MemberProfile]:
    user = User.objects.create_user(email=f"{name.split()[0].lower()}@example.test", password="pw")
    member, _ = MemberProfile.objects.get_or_create(user=user)
    for field, value in {"full_name": name, **profile}.items():
        setattr(member, field, value)
    member.save()
    if role:
        RoleAssignment.objects.create(member=member, role=role)
    client = APIClient()
    client.force_authenticate(user=user)
    return client, member


def _game(
    fest: Festival,
    name: str,
    *,
    fee: int = 100,
    kind: str = ActivityModule.Kind.GAME,
    types: tuple[str, ...] = (SOLO,),
    template: str = ActivityModule.TemplateType.GENERIC_SCORE,
    **extra: Any,
) -> dict[str, EventCategory]:
    module = ActivityModule.objects.create(
        festival=fest,
        name=name,
        name_hi=f"{name} हिंदी",
        kind=kind,
        template_type=template,
        entry_fee_amount=fee,
        **extra,
    )
    return {
        t: EventCategory.objects.create(module=module, name=f"{name} {t}", entry_type=t)
        for t in types
    }


@pytest.fixture
def fest() -> Festival:
    return Festival.objects.create(
        title="Winter Meet",
        slug="winter-meet",
        start_date=community_today() + datetime.timedelta(days=10),
        venue="Main ground",
        organizer_name="Test Society",
        organizer_name_hi="परीक्षा समाज",
        is_published=True,
        public_intake_open=True,
        status=Festival.Status.OPEN_FOR_REGISTRATION,
        max_sports_per_person=2,
    )


def _body(*cats: EventCategory | dict[str, Any], **over: Any) -> dict[str, Any]:
    items = [c if isinstance(c, dict) else {"category_id": str(c.id)} for c in cats]
    return {
        "full_name": "Asha Rao",
        "father_or_spouse_name": "Secret Father",
        "village_unit": "North Village",
        "district": "Secret District",
        "phone": "9876543210",
        "date_of_birth": "1990-04-05",
        "gender": "FEMALE",
        "items": items,
        **over,
    }


def _send(fest: Festival, *cats: Any, client: APIClient | None = None, **over: Any) -> Any:
    url = f"/api/v1/festivals/{fest.slug}/intake/"
    return (client or APIClient()).post(url, _body(*cats, **over), format="json")


def _open(token: str) -> dict[str, Any]:
    res = APIClient().get(f"/api/v1/invoices/{token}/")
    assert res.status_code == 200, res.content
    return res.json()


def _signed(fest: Festival, *cats: Any, **over: Any) -> dict[str, Any]:
    res = _send(fest, *cats, **over)
    assert res.status_code == 201, res.content
    return res.json()


# --- Story 1: invoice ------------------------------------------------------------------------


def test_two_paid_games_and_a_free_one_make_an_invoice_of_200(fest: Festival) -> None:
    one, two = _game(fest, "Alpha")[SOLO], _game(fest, "Beta")[SOLO]
    free = _game(fest, "Gamma", fee=0, kind=ActivityModule.Kind.CULTURAL)[SOLO]
    sent = _signed(fest, one, two, free)
    assert sent["status"] == "AUTO_ADDED"
    assert sent["invoice"]["number"] == sent["reference_code"]  # One number to remember.
    page = _open(sent["invoice"]["token"])
    assert (page["state"], page["total"], page["balance_due"]) == ("NOT_PAID", 200, 200)
    assert [line["amount"] for line in page["lines"]] == [100, 100, 0]
    assert page["lines"][2]["state"] == "FREE"
    assert page["name"] == "Asha Rao"
    assert page["village_unit"] == "North Village"
    assert page["event"]["organizer_name_hi"] == "परीक्षा समाज"
    assert page["event"]["payment_mode"] == "CASH_AT_VENUE"


def test_only_free_games_give_an_entry_slip(fest: Festival) -> None:
    free = _game(fest, "Gamma", fee=0, kind=ActivityModule.Kind.FUN)[SOLO]
    page = _open(_signed(fest, free)["invoice"]["token"])
    assert (page["state"], page["total"]) == ("FREE", 0)


def test_singles_and_doubles_of_one_game_are_one_fee(fest: Festival) -> None:
    game = _game(fest, "Alpha", types=(SOLO, PAIR))
    page = _open(
        _signed(
            fest,
            game[SOLO],
            {
                "category_id": str(game[PAIR].id),
                "partner_mode": "NAMED",
                "partner_name": "Bina Rao",
            },
        )["invoice"]["token"]
    )
    assert page["total"] == 100
    assert len(page["lines"]) == 1
    assert len(page["lines"][0]["groups"]) == 2
    # The pair can also be paid together: 200 for both.
    assert [t["total"] for t in page["teams"]] == [200]


def test_team_invoice_lists_every_player(fest: Festival) -> None:
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    cat = _game(fest, "Alpha", types=(TEAM,))[TEAM]
    players = [f"Player {n}" for n in range(2, 12)]
    sent = _signed(
        fest,
        {
            "category_id": str(cat.id),
            "team_mode": "HAVE_TEAM",
            "team_name": "Blue Team",
            "team_players": players,
        },
    )
    assert sent["status"] == "WAITING"
    waiting = _open(sent["invoice"]["token"])
    assert waiting["state"] == "WAITING"
    assert waiting["teams"][0]["total"] == 1100
    assert waiting["teams"][0]["token"] == ""

    req = RegistrationRequest.objects.get()
    res = staff.post(f"/api/v1/requests/{req.id}/approve/", {}, format="json")
    assert res.status_code == 200, res.content
    entry = EventRegistration.objects.get()
    assert entry.team is not None
    assert (entry.team.name, entry.team.members.count()) == ("Blue Team", 11)

    mine = _open(sent["invoice"]["token"])  # The same link and number still work.
    assert (mine["number"], mine["state"], mine["total"]) == (
        sent["invoice"]["number"],
        "NOT_PAID",
        100,
    )
    team = _open(mine["teams"][0]["token"])
    assert (team["kind"], team["name"], team["total"]) == ("TEAM", "Blue Team", 1100)
    assert team["captain_name"] == "Asha Rao"
    assert len(team["players"]) == 11
    assert {p["amount"] for p in team["players"]} == {100}


def test_a_paid_player_is_not_charged_again_on_the_team_invoice(fest: Festival) -> None:
    _, admin = _client("Admin Person", RoleAssignment.Role.ADMIN)
    cat = _game(fest, "Alpha", types=(TEAM,))[TEAM]
    people = [MemberProfile.objects.create(full_name=f"P{n}") for n in range(3)]
    team = Team.objects.create(category=cat, name="Trio", captain_member=people[0])
    for person in people:
        TeamMember.objects.create(team=team, member=person)
    reg = EventRegistration.objects.create(category=cat, team=team)
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=people[1],
        module=cat.module,
        status=EntryPaymentStatus.Status.VERIFIED,
        fee_amount_snapshot=100,
        updated_by=admin,
    )
    page = invoices.build_invoice(invoices.invoice_for_team(reg))
    assert (page["total"], page["paid_amount"], page["balance_due"]) == (300, 100, 200)
    own = invoices.build_invoice(invoices.invoice_for_member(fest, people[1]))
    assert (own["state"], own["balance_due"]) == ("PAID", 0)


def test_games_added_later_keep_the_number(fest: Festival) -> None:
    one, two = _game(fest, "Alpha")[SOLO], _game(fest, "Beta")[SOLO]
    sent = _signed(fest, one)
    member = MemberProfile.objects.get(full_name="Asha Rao")
    EventRegistration.objects.create(category=two, member=member)
    page = _open(sent["invoice"]["token"])
    assert (page["number"], page["total"]) == (sent["invoice"]["number"], 200)
    EventRegistration.objects.filter(category=one).update(status=EventRegistration.Status.WITHDRAWN)
    assert _open(sent["invoice"]["token"])["total"] == 100


def test_fee_change_shows_on_unpaid_and_never_on_paid(fest: Festival) -> None:
    staff, admin = _client("Admin Person", RoleAssignment.Role.ADMIN)
    cat = _game(fest, "Alpha")[SOLO]
    token = _signed(fest, cat)["invoice"]["token"]
    url = f"/api/v1/modules/{cat.module_id}/"
    assert staff.patch(url, {"entry_fee_amount": 150}, format="json").status_code == 200
    line = _open(token)["lines"][0]
    assert (line["amount"], line["fee_changed"]) == (150, True)
    change = HistoryEntry.objects.get(action="module.settings_changed")
    assert change.changes["entry_fee_amount"] == [100, 150]
    assert change.actor_id == admin.pk

    cat.module.refresh_from_db()
    reg = EventRegistration.objects.get()
    set_entry_payment_status_direct(
        fest,
        reg.member,
        cat.module,
        actor=admin,
        status_value=EntryPaymentStatus.Status.VERIFIED,
    )
    staff.patch(url, {"entry_fee_amount": 500}, format="json")
    page = _open(token)
    assert (page["state"], page["total"], page["lines"][0]["fee_changed"]) == ("PAID", 150, False)


def test_refused_and_undone_sign_ups_have_nothing_to_pay(fest: Festival) -> None:
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    cat = _game(fest, "Alpha")[SOLO]
    added = _signed(fest, cat)
    req = RegistrationRequest.objects.get()
    assert staff.post(f"/api/v1/requests/{req.id}/undo/", {}, format="json").status_code == 200
    page = _open(added["invoice"]["token"])
    assert (page["state"], page["total"]) == ("CANCELLED", 0)

    MemberProfile.objects.create(full_name="Bina Rao", father_or_spouse_name="Secret Father")
    waits = _signed(fest, cat, full_name="Bina Rao")
    assert waits["status"] == "WAITING"
    second = RegistrationRequest.objects.get(full_name="Bina Rao")
    staff.post(f"/api/v1/requests/{second.id}/reject/", {}, format="json")
    assert _open(waits["invoice"]["token"])["state"] == "CANCELLED"


def test_joining_a_sign_up_to_a_person_keeps_one_invoice(fest: Festival) -> None:
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    one, two = _game(fest, "Alpha")[SOLO], _game(fest, "Beta")[SOLO]
    first = _signed(fest, one)
    second = _signed(fest, two)
    assert second["status"] == "WAITING"
    person = MemberProfile.objects.get(full_name="Asha Rao")
    req = RegistrationRequest.objects.get(status="WAITING")
    res = staff.post(
        f"/api/v1/requests/{req.id}/merge/", {"target_member_id": str(person.id)}, format="json"
    )
    assert res.status_code == 200, res.content
    a, b = _open(first["invoice"]["token"]), _open(second["invoice"]["token"])
    assert a == b
    assert (a["number"], a["total"]) == (first["invoice"]["number"], 200)


def test_two_profiles_of_one_person_end_with_one_invoice(fest: Festival) -> None:
    cat = _game(fest, "Alpha")[SOLO]
    old, new = (MemberProfile.objects.create(full_name=n) for n in ("Old Card", "New Card"))
    old_link = invoices.invoice_for_member(fest, old).token
    kept = invoices.invoice_for_member(fest, new)
    EventRegistration.objects.create(category=cat, member=new)
    move_member_payments(old, new)
    assert _open(old_link)["number"] == kept.number


def test_invoice_shows_no_private_detail_and_is_not_cached(fest: Festival) -> None:
    sent = _signed(fest, _game(fest, "Alpha")[SOLO])
    res = APIClient().get(f"/api/v1/invoices/{sent['invoice']['token']}/")
    assert res["Cache-Control"] == "private, no-store"
    for secret in PRIVATE:
        assert secret not in res.content.decode()


def test_the_short_number_never_opens_an_invoice_or_shows_payment(fest: Festival) -> None:
    sent = _signed(fest, _game(fest, "Alpha")[SOLO])
    anon = APIClient()
    for guess in (sent["reference_code"], sent["invoice"]["token"][:-1], "x"):
        assert anon.get(f"/api/v1/invoices/{guess}/").status_code == 404
    status = anon.get(f"/api/v1/festivals/{fest.slug}/intake/status/{sent['reference_code']}/")
    text = json.dumps(status.json())
    assert sent["invoice"]["token"] not in text
    assert "NOT_PAID" not in text
    assert "invoice" not in status.json()


def test_public_pages_never_show_an_invoice(fest: Festival) -> None:
    cat = _game(fest, "Alpha")[SOLO]
    sent = _signed(fest, cat)
    anon = APIClient()
    for url in (
        f"/api/v1/festivals/{fest.slug}/",
        f"/api/v1/festivals/{fest.slug}/offline-bundle/",
        f"/api/v1/festivals/{fest.slug}/participant-sheet/",
        f"/api/v1/festivals/{fest.slug}/intake/options/",
        f"/api/v1/categories/{cat.id}/registrations/",
    ):
        res = anon.get(url)
        assert res.status_code == 200, url
        assert sent["invoice"]["token"] not in res.content.decode(), url
    assert anon.get(f"/api/v1/festivals/{fest.slug}/invoices/").status_code in (401, 403)


def test_staff_print_old_entries_and_give_a_link_again(fest: Festival) -> None:
    staff, me = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    member, _ = _client("Plain Member")
    cat = _game(fest, "Alpha")[SOLO]
    old = MemberProfile.objects.create(full_name="Early Bird", village_unit="A Village")
    EventRegistration.objects.create(category=cat, member=old)
    url = f"/api/v1/festivals/{fest.slug}/invoices/"
    assert member.get(url).status_code == 403
    assert member.post(url, {"member_id": str(old.id)}, format="json").status_code == 403
    rows = staff.get(url).json()["results"]
    assert [(r["name"], r["total"], r["state"]) for r in rows] == [("Early Bird", 100, "NOT_PAID")]
    invoice = EntryInvoice.objects.get(member=old)
    assert invoice.token not in json.dumps(rows)
    assert staff.get(url).json()["results"][0]["number"] == invoice.number

    given = staff.post(url, {"member_id": str(old.id)}, format="json")
    assert given.json() == {"number": invoice.number, "token": invoice.token}
    entry = HistoryEntry.objects.get(action="invoice.given_again")
    assert entry.actor_id == me.pk
    assert invoice.token not in json.dumps(entry.changes)


def test_staff_find_anyone_by_name_village_phone_or_number(fest: Festival) -> None:
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    cat = _game(fest, "Alpha")[SOLO]
    sent = _signed(fest, cat)
    _signed(fest, cat, full_name="Bina Rao", village_unit="South", phone="9000000002")
    url = f"/api/v1/festivals/{fest.slug}/invoices/"
    for words in ("asha", "north vill", "98765 43210", "+919876543210", sent["reference_code"]):
        res = staff.get(url, {"q": words})
        assert [r["name"] for r in res.json()["results"]] == ["Asha Rao"], words
        assert "9876543210" not in res.content.decode()
    assert staff.get(url, {"q": "nobody"}).json()["results"] == []


def test_staff_list_does_not_query_per_person(
    fest: Festival, django_assert_max_num_queries: Any
) -> None:
    cat = _game(fest, "Alpha")[SOLO]
    for n in range(40):
        person = MemberProfile.objects.create(full_name=f"Person {n}")
        EventRegistration.objects.create(category=cat, member=person)
    invoices.list_invoices(fest)
    with django_assert_max_num_queries(12):
        assert len(invoices.list_invoices(fest)) == 40


def test_photos_are_refused_when_the_fee_is_paid_in_cash(fest: Festival) -> None:
    cat = _game(fest, "Alpha")[SOLO]
    reg = EventRegistration.objects.create(
        category=cat, member=MemberProfile.objects.create(full_name="Someone")
    )
    from django.core.files.uploadedfile import SimpleUploadedFile

    res = APIClient().post(
        f"/api/v1/festivals/{fest.slug}/payment-receipts/",
        {
            "image": SimpleUploadedFile("a.jpg", b"x", "image/jpeg"),
            "registration_ids": json.dumps([str(reg.id)]),
        },
        format="multipart",
    )
    assert (res.status_code, res.json()["code"]) == (409, "cash_at_venue")
    assert not PaymentReceipt.objects.exists()


# --- Story 2: games and limits ---------------------------------------------------------------


def test_fun_games_never_count_and_a_third_main_game_is_refused(fest: Festival) -> None:
    main = [_game(fest, n)[SOLO] for n in ("Alpha", "Beta", "Gamma")]
    fun = [
        _game(
            fest,
            f"Fun {n}",
            kind=ActivityModule.Kind.FUN,
            template=ActivityModule.TemplateType.PARTICIPATION,
            counts_toward_cap=True,
        )[SOLO]
        for n in range(3)
    ]
    assert _signed(fest, main[0], main[1], *fun)["status"] == "AUTO_ADDED"
    res = _send(fest, *main, *fun, full_name="Bina Rao", phone="9876500000")
    assert res.status_code == 400
    assert (res.json()["code"], res.json()["limit"]) == ("entry_limit_exceeded", 2)


def test_limits_are_the_same_for_members_staff_and_import_checks(fest: Festival) -> None:
    fest.who_can_join = Festival.WhoCanJoin.MEMBERS
    fest.save()
    main = [_game(fest, n)[SOLO] for n in ("Alpha", "Beta", "Gamma")]
    fun = _game(fest, "Fun", kind=ActivityModule.Kind.FUN)[SOLO]
    member, person = _client("Plain Member")
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)

    def join(cat: EventCategory) -> Any:
        return member.post(f"/api/v1/categories/{cat.id}/registrations/", {}, format="json")

    assert [join(c).status_code for c in (*main[:2], fun)] == [201, 201, 201]
    assert join(main[2]).json()["code"] == "entry_limit_exceeded"
    res = staff.post(
        f"/api/v1/categories/{main[2].id}/registrations/",
        {"member_id": str(person.id)},
        format="json",
    )
    assert res.json()["code"] == "entry_limit_exceeded"
    # Import and sync both ask this function.
    assert caps.evaluate_member_combined_caps(fest, person, [fun.module])["ok"]
    assert not caps.evaluate_member_combined_caps(fest, person, [main[2].module])["ok"]


def test_a_fun_game_is_never_cultural_and_never_full(fest: Festival) -> None:
    fun = _game(
        fest,
        "Fun",
        kind=ActivityModule.Kind.FUN,
        template=ActivityModule.TemplateType.PARTICIPATION,
    )[SOLO]
    fun.max_participants = 1
    fun.save()
    fest.max_cultural_per_person = 1
    fest.save()
    assert not caps.is_cultural_module(fun.module)
    song = _game(fest, "Song", fee=0, kind=ActivityModule.Kind.CULTURAL)[SOLO]
    assert _signed(fest, fun, song)["status"] == "AUTO_ADDED"
    assert _signed(fest, fun, full_name="Bina Rao", phone="9876500000")["status"] == "AUTO_ADDED"


def test_cultural_events_have_no_limit_unless_one_is_set(fest: Festival) -> None:
    assert fest.max_cultural_per_person is None
    songs = [_game(fest, f"C{n}", fee=0, kind=ActivityModule.Kind.CULTURAL)[SOLO] for n in range(5)]
    assert _signed(fest, *songs)["status"] == "AUTO_ADDED"


def test_a_fun_game_from_the_library_starts_with_one_open_group(fest: Festival) -> None:
    fun = ActivityType.objects.filter(kind=ActivityModule.Kind.FUN)
    assert fun.count() == 4
    setup.set_activities(fest, [a.pk for a in fun])
    for module in fest.modules.all():
        group = module.categories.get()
        assert group.format == EventCategory.Format.DIRECT_PODIUM
        assert (group.max_participants, group.registration_open) == (None, True)
        assert module.entry_fee_amount == 0


# --- Story 2: teams --------------------------------------------------------------------------


def test_find_me_a_team_makes_a_waiting_player_and_staff_build_the_team(fest: Festival) -> None:
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    cat = _game(fest, "Alpha", types=(TEAM,))[TEAM]
    links = []
    for n in range(3):
        sent = _signed(
            fest,
            {"category_id": str(cat.id), "team_mode": "FIND_TEAM"},
            full_name=f"Player {n}",
            phone=f"987650000{n}",
        )
        assert sent["status"] == "AUTO_ADDED"
        links.append(sent["invoice"]["token"])
    assert not Team.objects.exists()
    assert draws.active_entries(cat) == []
    assert _open(links[0])["lines"][0]["looking_for"] == "TEAM"

    singles = list(EventRegistration.objects.order_by("created_at"))
    url = f"/api/v1/categories/{cat.id}/build-team/"
    body = {
        "registration_ids": [str(r.id) for r in singles[:2]],
        "team_name": "New Team",
        "captain_member_id": str(singles[1].member_id),
    }
    assert APIClient().post(url, body, format="json").status_code in (401, 403)
    res = staff.post(url, body, format="json")
    assert res.status_code == 201, res.content
    team = Team.objects.get()
    assert (team.name, team.members.count()) == ("New Team", 2)
    assert team.captain_member_id == singles[1].member_id

    entry = EventRegistration.objects.get(team=team)
    more = {"registration_ids": [str(singles[2].id)], "team_registration_id": str(entry.id)}
    assert staff.post(url, more, format="json").status_code == 201
    assert team.members.count() == 3
    assert len(draws.active_entries(cat)) == 1
    page = _open(links[2])
    assert (page["total"], page["lines"][0]["team_name"]) == (100, "New Team")
    assert staff.post(url, body, format="json").status_code == 409


def test_a_team_needs_a_name_and_players_and_linked_players_keep_the_limit(fest: Festival) -> None:
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    cat = _game(fest, "Alpha", types=(TEAM,))[TEAM]
    item = {"category_id": str(cat.id), "team_mode": "HAVE_TEAM"}
    assert _send(fest, item).json()["code"] == "team_name_required"
    assert _send(fest, {**item, "team_name": "T"}).json()["code"] == "team_players_required"

    busy = MemberProfile.objects.create(full_name="Busy Player", village_unit="South")
    for name in ("Beta", "Gamma"):
        EventRegistration.objects.create(category=_game(fest, name)[SOLO], member=busy)
    _signed(fest, {**item, "team_name": "T", "team_players": ["Busy Player", "Other"]})
    row = staff.get(f"/api/v1/festivals/{fest.slug}/requests/?status=WAITING").json()["results"][0]
    assert [(m["index"], m["id"]) for m in row["team_player_matches"]] == [(0, str(busy.id))]
    url = f"/api/v1/requests/{row['id']}/approve/"
    links = {"player_links": {str(cat.id): {"0": str(busy.id)}}}
    res = staff.post(url, links, format="json")
    assert (res.status_code, res.json()["code"]) == (409, "entry_limit_exceeded")
    assert res.json()["name"] == "Busy Player"
    assert not Team.objects.exists()
    assert staff.post(url, {**links, "override_cap": True}, format="json").status_code == 200
    assert Team.objects.get().members.filter(member=busy).exists()


# --- Story 4: nobody lost or doubled ---------------------------------------------------------


def test_a_captain_who_lists_their_own_name_is_charged_once(fest: Festival) -> None:
    cat = _game(fest, "Alpha", types=(TEAM,))[TEAM]
    item = {
        "category_id": str(cat.id),
        "team_mode": "HAVE_TEAM",
        "team_name": "Reds",
        "team_players": ["asha  RAO", "Two"],
    }
    page = _open(_signed(fest, item)["invoice"]["token"])
    assert [p["name"] for p in page["teams"][0]["players"]] == ["Asha Rao", "Two"]
    assert page["teams"][0]["total"] == 200


def test_sending_again_gives_the_same_sign_up(fest: Festival) -> None:
    cat = _game(fest, "Alpha")[SOLO]
    first = _send(fest, cat, idempotency_key="one-form")
    again = _send(fest, cat, idempotency_key="one-form")
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json()["invoice"] == again.json()["invoice"]
    # Even after closing: the phone may only now get its answer.
    fest.public_intake_open = False
    fest.save()
    assert _send(fest, cat, idempotency_key="one-form").status_code == 200
    assert EventRegistration.objects.count() == 1


def test_the_last_place_goes_to_one_person(fest: Festival) -> None:
    cat = _game(fest, "Alpha")[SOLO]
    cat.max_participants = 1
    cat.save()
    assert _signed(fest, cat)["status"] == "AUTO_ADDED"
    assert _signed(fest, cat, full_name="Bina Rao", phone="9876500000")["status"] == "WAITING"


def test_a_second_form_while_the_first_waits_also_waits(fest: Festival) -> None:
    cat = _game(fest, "Alpha", types=(SOLO, TEAM))
    team = {
        "category_id": str(cat[TEAM].id),
        "team_mode": "HAVE_TEAM",
        "team_name": "T",
        "team_players": ["Other"],
    }
    assert _signed(fest, team)["status"] == "WAITING"
    assert _signed(fest, cat[SOLO])["status"] == "WAITING"
    codes = {w["code"] for w in RegistrationRequest.objects.first().warnings}
    assert "already_waiting" in codes


def test_forty_people_on_one_address_are_not_refused_but_one_phone_is(fest: Festival) -> None:
    cat = _game(fest, "Alpha")[SOLO]
    sent = [
        _send(fest, cat, full_name=f"Person {n}", phone=f"98765{n:05d}").status_code
        for n in range(40)
    ]
    assert set(sent) == {201}
    cache.clear()
    same = [_send(fest, cat, full_name=f"Fake {n}").status_code for n in range(31)]
    assert same[-1] == 429
    assert same[:30].count(429) == 0


def test_a_filled_hidden_box_is_never_a_false_done(fest: Festival) -> None:
    cat = _game(fest, "Alpha")[SOLO]
    sent = _signed(fest, cat, website="autofilled")
    assert sent["status"] == "WAITING"
    assert RegistrationRequest.objects.get(reference_code=sent["reference_code"])
    assert _open(sent["invoice"]["token"])["state"] == "WAITING"


def test_required_details_say_which_are_missing(fest: Festival) -> None:
    game = _game(fest, "Alpha")[SOLO]
    res = _send(
        fest,
        game,
        father_or_spouse_name="",
        village_unit="",
        phone="",
        gender="",
        date_of_birth=None,
    )
    assert res.status_code == 400
    assert res.json()["fields"] == ["father_or_spouse_name", "village_unit", "phone"]
    child = _send(fest, game, phone="", is_on_behalf=True, submitted_by_phone="9876500001")
    assert child.status_code == 201
    game.gender_filter = "FEMALE"
    game.save()
    assert _send(fest, game, gender="", full_name="B").json()["fields"] == ["gender"]


def test_a_signed_in_member_is_entered_as_themselves(fest: Festival) -> None:
    client, me = _client("Plain Member", village_unit="My Village")
    one, two, three = (_game(fest, n)[SOLO] for n in ("Alpha", "Beta", "Gamma"))
    sent = _send(fest, one, client=client, for_self=True, full_name="Typed Name")
    assert sent.json()["status"] == "AUTO_ADDED", sent.content
    assert sent.json()["full_name"] == "Plain Member"
    assert EventRegistration.objects.get().member_id == me.pk
    me.refresh_from_db()
    assert me.father_or_spouse_name == "Secret Father"  # An empty detail was filled in.
    assert me.village_unit == "My Village"
    assert MemberProfile.objects.filter(user=None).count() == 0
    mine = client.get(f"/api/v1/festivals/{fest.slug}/my-invoice/")
    assert mine.json() == sent.json()["invoice"]

    # The same limit applies, and the same game twice is refused in plain words.
    assert _send(fest, two, three, client=client, for_self=True).json()["code"] == (
        "entry_limit_exceeded"
    )
    assert _send(fest, one, client=client, for_self=True).json()["code"] == "already_entered"
    # Signing up somebody else stays possible.
    other = _send(fest, one, client=client, full_name="My Child", phone="9876500009")
    assert other.json()["status"] == "AUTO_ADDED"
    assert EventRegistration.objects.exclude(member=me).get().member.user_id is None


def test_for_self_means_nothing_without_signing_in(fest: Festival) -> None:
    cat = _game(fest, "Alpha")[SOLO]
    assert _signed(fest, cat, for_self=True)["full_name"] == "Asha Rao"


def test_waiting_cases_come_oldest_first(fest: Festival) -> None:
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    cat = _game(fest, "Alpha")[SOLO]
    for n in range(3):
        _signed(fest, cat, full_name=f"Robot {n}", phone=f"987650000{n}", website="x")
    rows = staff.get(f"/api/v1/festivals/{fest.slug}/requests/?status=WAITING").json()["results"]
    assert [r["full_name"] for r in rows] == ["Robot 0", "Robot 1", "Robot 2"]


# --- Story 5: open and close -----------------------------------------------------------------


def test_the_ready_check_names_what_is_missing_and_blocks_games_without_groups() -> None:
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    member, _ = _client("Plain Member")
    fest = Festival.objects.create(title="New Meet", slug="new-meet", max_cultural_per_person=1)
    empty = _game(fest, "Empty", fee=0, types=())
    assert empty == {}
    _game(fest, "Alpha", fee=0)
    url = f"/api/v1/festivals/{fest.slug}/readiness/"
    assert member.get(url).status_code == 403
    data = staff.get(url).json()
    codes = {i["code"] for i in data["items"]}
    assert codes >= {
        "no_open_group",
        "no_fee",
        "no_organizer_name",
        "no_last_date",
        "no_contact",
        "cultural_limit",
    }
    assert data["can_open"] is False
    assert data["items"][0]["module_name"] == "Empty"

    state = f"/api/v1/festivals/{fest.slug}/registration-state/"
    refused = staff.post(state, {"action": "open"}, format="json")
    assert (refused.status_code, refused.json()["code"]) == (409, "not_ready_to_open")
    assert refused.json()["games"][0]["name"] == "Empty"
    patch = staff.patch(
        f"/api/v1/festivals/{fest.slug}/", {"public_intake_open": True}, format="json"
    )
    assert patch.json()["code"] == "not_ready_to_open"

    # Taking the game off the form is enough; the rest only warns.
    module = ActivityModule.objects.get(name="Empty")
    staff.patch(f"/api/v1/modules/{module.id}/", {"on_entry_form": False}, format="json")
    assert staff.get(url).json()["can_open"] is True
    assert staff.post(state, {"action": "open"}, format="json").status_code == 200
    options = APIClient().get(f"/api/v1/festivals/{fest.slug}/intake/options/").json()
    assert [m["name"] for m in options["modules"]] == ["Alpha"]


def test_a_complete_event_has_nothing_to_fix(fest: Festival) -> None:
    from events.services.readiness import check

    _game(fest, "Alpha")
    fest.entries_close_at = community_day_end(community_today() + datetime.timedelta(days=2))
    fest.save()
    EventInfo.objects.create(
        festival=fest, contacts=[{"name": "Help", "phone": "+919876500000", "show_phone": True}]
    )
    assert check(fest) == {"can_open": True, "items": []}


def test_a_last_date_includes_the_whole_day(fest: Festival) -> None:
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    cat = _game(fest, "Alpha")[SOLO]
    today = community_today()
    url = f"/api/v1/festivals/{fest.slug}/"
    assert staff.patch(url, {"entries_close_at": str(today)}, format="json").status_code == 200
    fest.refresh_from_db()
    assert fest.entries_close_at == community_day_end(today)
    just_before = community_day_end(today) - datetime.timedelta(minutes=9)
    after = community_day_end(today) + datetime.timedelta(seconds=1)
    module = cat.module
    assert intake.module_intake_state(fest, module, now=just_before) == "OPEN"
    assert intake.module_intake_state(fest, module, now=after) == "LATE"


def test_the_form_waits_for_the_opening_time(fest: Festival) -> None:
    cat = _game(fest, "Alpha")[SOLO]
    fest.entries_open_at = timezone.now() + datetime.timedelta(hours=1)
    fest.save()
    res = _send(fest, cat)
    assert (res.status_code, res.json()["code"]) == (403, "intake_not_open_yet")
    options = APIClient().get(f"/api/v1/festivals/{fest.slug}/intake/options/").json()
    assert options["festival"]["intake_state"] == "NOT_YET"
    assert options["festival"]["entries_open_at"]


@pytest.mark.parametrize("closed_by_staff", [True, False])
def test_after_closing_only_late_requests_and_staff_are_warned_about_the_draw(
    fest: Festival, closed_by_staff: bool
) -> None:
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    cat = _game(fest, "Alpha")[SOLO]
    if closed_by_staff:
        state = f"/api/v1/festivals/{fest.slug}/registration-state/"
        assert staff.post(state, {"action": "close"}, format="json").status_code == 200
    else:
        fest.entries_close_at = timezone.now() - datetime.timedelta(hours=1)
        fest.save()
    sent = _signed(fest, cat)
    assert (sent["status"], sent["is_late"]) == ("WAITING", True)
    assert not EventRegistration.objects.exists()

    from events.models import Match

    Match.objects.create(category=cat)
    req = RegistrationRequest.objects.get()
    url = f"/api/v1/requests/{req.id}/approve/"
    res = staff.post(url, {}, format="json")
    assert (res.status_code, res.json()["code"]) == (409, "bracket_locked")
    assert staff.post(url, {"confirm_draw_made": True}, format="json").status_code == 200
    assert EventRegistration.objects.filter(category=cat).count() == 1


def test_a_finished_event_takes_nothing(fest: Festival) -> None:
    cat = _game(fest, "Alpha")[SOLO]
    fest.status = Festival.Status.COMPLETED
    fest.save()
    assert _send(fest, cat).json()["code"] == "intake_closed"


def test_empty_groups_are_hidden_in_one_step(fest: Festival) -> None:
    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    game = _game(fest, "Alpha", types=(SOLO, PAIR))
    untouched = _game(fest, "Beta", types=(SOLO, PAIR))
    EventRegistration.objects.create(
        category=game[SOLO], member=MemberProfile.objects.create(full_name="One")
    )
    url = f"/api/v1/festivals/{fest.slug}/hide-empty-groups/"
    assert APIClient().post(url).status_code in (401, 403)
    assert staff.post(url).json() == {"hidden": 1, "games_left_open": ["Beta"]}
    game[PAIR].refresh_from_db()
    untouched[SOLO].refresh_from_db()
    assert (game[PAIR].registration_open, untouched[SOLO].registration_open) == (False, True)
    assert HistoryEntry.objects.filter(action="festival.empty_groups_hidden").count() == 1


def test_an_approval_made_offline_keeps_the_answer_about_the_draw(fest: Festival) -> None:
    from events.models import Match

    staff, _ = _client("Orga Nizer", RoleAssignment.Role.ORGANIZER)
    cat = _game(fest, "Alpha")[SOLO]
    fest.entries_close_at = timezone.now() - datetime.timedelta(hours=1)
    fest.save()
    _signed(fest, cat)
    Match.objects.create(category=cat)
    req = RegistrationRequest.objects.get()

    def push(**extra: Any) -> str:
        res = staff.post(
            "/api/v1/sync/push/",
            {
                "mutations": [
                    {
                        "mutation_id": str(uuid.uuid4()),
                        "entity_type": "RegistrationRequest",
                        "entity_id": str(req.id),
                        "operation": "UPSERT",
                        "base_version": req.version,
                        "payload": {"action": "approve", **extra},
                        "field_timestamps": {},
                    }
                ]
            },
            format="json",
        )
        assert res.status_code == 200
        return str(res.json()["results"][0]["status"])

    assert push() != "APPLIED"
    assert not EventRegistration.objects.exists()
    assert push(confirm_draw_made=True) == "APPLIED"
    assert EventRegistration.objects.filter(category=cat).count() == 1
