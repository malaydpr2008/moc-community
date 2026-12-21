"""Spec 028 (T064-T066): payments and answers when an entry changes game or a person returns."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.guests import create_guest_profile
from events.models import (
    EntryPaymentStatus,
    EventCategory,
    EventRegistration,
    Festival,
    PaymentReceipt,
    PaymentReceiptTarget,
    RegistrationEditSuggestion,
    RegistrationRequest,
    Team,
    TeamGame,
    TeamMember,
)
from events.services import teams as teams_svc
from events.services.payment_receipts import approve_payment_receipt, reject_payment_receipt
from events.tests.test_registration_excel import (
    _make_modular_category,
    _setup_excel_festival,
    _upload,
    _user_client,
    _xlsx_bytes,
)

PER_ACTIVITY = Festival.FeeBillingBasis.PER_ACTIVITY
PER_ENTRY = Festival.FeeBillingBasis.PER_ENTRY
BASES = [PER_ACTIVITY, PER_ENTRY]
MOVES = ["direct", "site_form", "suggestion"]
PROMPT = {
    "key": "size",
    "label": "Kit size",
    "label_hi": "किट का नाप",
    "kind": "choice",
    "choices": [
        {"value": "s", "label": "Small", "label_hi": "छोटा"},
        {"value": "l", "label": "Large", "label_hi": "बड़ा"},
    ],
    "required": True,
    "is_public": False,
}


def _env(basis: str = PER_ENTRY) -> dict[str, Any]:
    env = _setup_excel_festival(slug="move-meet")
    fest = env["festival"]
    fest.fee_billing_basis = basis
    fest.save()
    for name, fee in (("chess", 100), ("carrom", 250), ("badminton", 100)):
        env[name].entry_fee_amount = fee
        env[name].save()
    client, admin = _user_client("mover@samaj.test", "Move Admin", RoleAssignment.Role.ADMIN)
    env.update(client=client, admin=admin)
    return env


def _guest(name: str, phone: str) -> MemberProfile:
    return create_guest_profile(full_name=name, phone=f"+91{phone}", gender="MALE")


def _entry(env: dict[str, Any], cat: str, member: MemberProfile, **extra: Any) -> EventRegistration:
    return EventRegistration.objects.create(category=env["cats"][cat], member=member, **extra)


def _pay(
    env: dict[str, Any],
    reg: EventRegistration,
    code: str,
    status: str = "VERIFIED",
    member: MemberProfile | None = None,
) -> PaymentReceipt:
    fest, module = env["festival"], reg.category.module
    verified = status == "VERIFIED"
    receipt = PaymentReceipt.objects.create(festival=fest, reference_code=code, status=status)
    who = member or reg.member
    PaymentReceiptTarget.objects.create(
        receipt=receipt, member=who, registration=reg, module=module
    )
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=who,
        module=module,
        registration=reg if fest.fee_billing_basis == PER_ENTRY else None,
        status=status,
        fee_amount_snapshot=module.entry_fee_amount,
        verified_receipt=receipt if verified else None,
    )
    return receipt


def _row(env: dict[str, Any], reg: EventRegistration) -> dict[str, Any]:
    res = env["client"].get(f"/api/v1/festivals/{env['festival'].slug}/participant-sheet/")
    assert res.status_code == 200, res.content
    return next(r for r in res.json()["rows"] if r["registration_id"] == str(reg.id))


def _edit(env: dict[str, Any], reg: EventRegistration, payload: dict[str, Any]) -> None:
    res = env["client"].patch(
        f"/api/v1/festivals/{env['festival'].slug}/participant-sheet/{reg.id}/direct-edit/",
        payload,
        format="json",
    )
    assert res.status_code == 200, res.content


def _move(env: dict[str, Any], route: str, reg: EventRegistration, to: str) -> dict[str, Any]:
    target = str(env["cats"][to].id)
    if route == "suggestion":
        suggestion = RegistrationEditSuggestion.objects.create(
            reference_code=uuid.uuid4().hex[:10],
            festival=env["festival"],
            registration=reg,
            target_member=reg.member,
            proposed_changes={"category_id": target},
        )
        res = env["client"].post(
            f"/api/v1/edit-suggestions/{suggestion.id}/approve/", {}, format="json"
        )
        assert res.status_code == 200, res.content
    else:
        payload: dict[str, Any] = {"category_id": target}
        if route == "site_form":  # The form sends back every field it was opened with.
            staff = _row(env, reg)["staff_fields"]
            payload["notes"] = staff["notes"]
            if staff["payment_status"] != "FREE":
                payload["payment_status"] = staff["payment_status"]
                payload["payment_note"] = staff["payment_note"]
        _edit(env, reg, payload)
    reg.refresh_from_db()
    assert str(reg.category_id) == target
    return _row(env, reg)["staff_fields"]


# --- T064: another game is another fee -----------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("basis", BASES)
@pytest.mark.parametrize("route", MOVES)
def test_a_moved_entry_owes_the_new_games_fee(route: str, basis: str) -> None:
    env = _env(basis)
    reg = _entry(env, "c_mix_open_s", _guest("Mover One", "9876821001"))
    _pay(env, reg, "PAY-1")
    staff = _move(env, route, reg, "ca_mix_open_s")
    assert (staff["payment_status"], staff["fee_due"]) == ("UNVERIFIED", 250)
    for part in ("Chess", "₹100", "Verified", "PAY-1"):
        assert part in staff["payment_note"]


@pytest.mark.django_db
@pytest.mark.parametrize("basis", BASES)
@pytest.mark.parametrize("route", MOVES)
def test_a_move_inside_the_same_game_keeps_the_payment(route: str, basis: str) -> None:
    env = _env(basis)
    reg = _entry(env, "c_mix_open_s", _guest("Mover One", "9876821001"))
    receipt = _pay(env, reg, "PAY-1")
    staff = _move(env, route, reg, "c_men_open_s")
    assert (staff["payment_status"], staff["fee_due"]) == ("VERIFIED", 0)
    assert staff["payment_note"] == ""
    assert EntryPaymentStatus.objects.get().verified_receipt_id == receipt.id


@pytest.mark.django_db
@pytest.mark.parametrize("review", [approve_payment_receipt, reject_payment_receipt])
@pytest.mark.parametrize("basis", BASES)
def test_reviewing_the_old_games_receipt_never_changes_the_new_game(basis: str, review) -> None:  # noqa: ANN001
    env = _env(basis)
    reg = _entry(env, "c_mix_open_s", _guest("Mover One", "9876821001"))
    waiting = _pay(env, reg, "PAY-W", "PENDING")
    staff = _move(env, "direct", reg, "ca_mix_open_s")
    assert staff["payment_status"] == "UNVERIFIED"
    assert "Pending" in staff["payment_note"] and "PAY-W" in staff["payment_note"]

    shown = review(waiting.id, actor=env["admin"])
    assert shown["expected_total_fee"] == 100
    assert shown["targets"][0]["module_name"] == "Chess"
    assert shown["targets"][0]["category_name"] == ""  # Not the group of the other game.
    after = _row(env, reg)["staff_fields"]
    assert (after["payment_status"], after["fee_due"]) == ("UNVERIFIED", 250)
    assert "PAY-W" in after["payment_note"]


@pytest.mark.django_db
def test_an_older_games_waiting_receipt_does_not_keep_a_rejected_fee_waiting() -> None:
    env = _env()
    reg = _entry(env, "c_mix_open_s", _guest("Mover One", "9876821001"))
    _pay(env, reg, "PAY-OLD", "PENDING")
    _move(env, "direct", reg, "ca_mix_open_s")
    fresh = PaymentReceipt.objects.create(
        festival=env["festival"], reference_code="PAY-NEW", status="PENDING"
    )
    PaymentReceiptTarget.objects.create(
        receipt=fresh, member=reg.member, registration=reg, module=env["carrom"]
    )
    reject_payment_receipt(fresh.id, actor=env["admin"])
    assert _row(env, reg)["staff_fields"]["payment_status"] == "REJECTED"


@pytest.mark.django_db
@pytest.mark.parametrize("basis", BASES)
def test_the_earlier_payment_stays_readable_in_a_free_game(basis: str) -> None:
    env = _env(basis)
    reg = _entry(env, "c_mix_open_s", _guest("Mover One", "9876821001"))
    _pay(env, reg, "PAY-1")
    staff = _move(env, "direct", reg, "r_mix_open_s")
    assert (staff["payment_status"], staff["fee_due"]) == ("FREE", 0)
    assert "PAY-1" in staff["payment_note"]


@pytest.mark.django_db
def test_a_payment_still_in_use_by_another_entry_is_not_offered_again() -> None:
    env = _env(PER_ACTIVITY)
    member = _guest("Mover One", "9876821001")
    stays = _entry(env, "c_men_open_s", member)
    moves = _entry(env, "c_mix_open_s", member)
    _pay(env, stays, "PAY-1")
    staff = _move(env, "direct", moves, "ca_mix_open_s")
    assert (staff["payment_status"], staff["payment_note"]) == ("UNVERIFIED", "")
    assert _row(env, stays)["staff_fields"]["payment_status"] == "VERIFIED"


@pytest.mark.django_db
def test_moving_back_finds_a_per_activity_payment_again() -> None:
    env = _env(PER_ACTIVITY)
    reg = _entry(env, "c_mix_open_s", _guest("Mover One", "9876821001"))
    _pay(env, reg, "PAY-1")
    _move(env, "site_form", reg, "ca_mix_open_s")
    staff = _move(env, "site_form", reg, "c_mix_open_s")
    assert (staff["payment_status"], staff["payment_note"]) == ("VERIFIED", "")


@pytest.mark.django_db
@pytest.mark.parametrize("basis", BASES)
def test_staff_may_settle_the_new_fee_while_moving(basis: str) -> None:
    env = _env(basis)
    reg = _entry(env, "c_mix_open_s", _guest("Mover One", "9876821001"))
    _pay(env, reg, "PAY-1", "PENDING")
    _edit(
        env,
        reg,
        {
            "category_id": str(env["cats"]["ca_mix_open_s"].id),
            "payment_status": "VERIFIED",
            "payment_note": "Paid the rest in cash",
        },
    )
    staff = _row(env, reg)["staff_fields"]
    assert (staff["payment_status"], staff["fee_due"]) == ("VERIFIED", 0)
    assert "Paid the rest in cash" in staff["payment_note"] and "PAY-1" in staff["payment_note"]


@pytest.mark.django_db
def test_the_earlier_payment_stays_readable_when_a_new_receipt_arrives() -> None:
    from events.services.payment_receipts import _upsert_pending_entry_status

    env = _env()
    reg = _entry(env, "c_mix_open_s", _guest("Mover One", "9876821001"))
    _pay(env, reg, "PAY-1")
    _move(env, "direct", reg, "ca_mix_open_s")
    _upsert_pending_entry_status(
        env["festival"], reg.member_id, env["carrom"], reg.id, now_iso="2027-01-01T00:00:00Z"
    )
    staff = _row(env, reg)["staff_fields"]
    assert staff["payment_status"] == "PENDING" and "PAY-1" in staff["payment_note"]


@pytest.mark.django_db
@pytest.mark.parametrize("basis", BASES)
def test_each_player_of_a_moved_pair_owes_the_new_fee(basis: str) -> None:
    env = _env(basis)
    env["cats"]["ca_men_open_d"] = _make_modular_category(
        env["carrom"], env["blocks"], "doubles", "men", "open"
    )
    a, b = _guest("Pair One", "9876821001"), _guest("Pair Two", "9876821002")
    team = Team.objects.create(category=env["cats"]["b_men_open_d"], name="Pair")
    for member in (a, b):
        TeamMember.objects.create(team=team, member=member)
    reg = EventRegistration.objects.create(category=env["cats"]["b_men_open_d"], team=team)
    _pay(env, reg, "PAY-A", member=a)
    _edit(env, reg, {"category_id": str(env["cats"]["ca_men_open_d"].id)})
    people = {m["member_id"]: m for m in _row(env, reg)["staff_members"]}
    assert {m["payment_status"] for m in people.values()} == {"UNVERIFIED"}
    assert "PAY-A" in people[str(a.id)]["payment_note"]
    assert people[str(b.id)]["payment_note"] == ""


# --- T066: another game asks its own questions ---------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("route", MOVES)
def test_answers_and_rules_do_not_carry_to_another_game(route: str) -> None:
    env = _env()
    env["chess"].intake_prompts = [PROMPT]
    env["chess"].save()
    # The new game uses the same question key, but shows its answers to everyone.
    env["carrom"].intake_prompts = [{**PROMPT, "label": "Table side", "is_public": True}]
    env["carrom"].save()
    reg = _entry(
        env,
        "c_mix_open_s",
        _guest("Mover One", "9876821001"),
        custom_intake_responses={"size": "l"},
        rules_declaration_accepted_at=timezone.now(),
        notes="Needs an early slot",
    )
    staff = _move(env, route, reg, "ca_mix_open_s")
    assert reg.rules_declaration_accepted_at is None and reg.custom_intake_responses == {}
    assert staff["custom_intake_responses"] == []
    for part in ("Needs an early slot", "Chess", "Kit size: Large", "rules accepted"):
        assert part in staff["notes"]
    public = APIClient().get(f"/api/v1/festivals/{env['festival'].slug}/participant-sheet/")
    text = public.content.decode()
    assert str(reg.id) in text
    for private in ("Kit size", "Large", "Table side", "rules accepted", "early slot"):
        assert private not in text


@pytest.mark.django_db
@pytest.mark.parametrize("route", MOVES)
def test_answers_and_rules_stay_inside_the_same_game(route: str) -> None:
    env = _env()
    env["chess"].intake_prompts = [PROMPT]
    env["chess"].save()
    accepted = timezone.now()
    reg = _entry(
        env,
        "c_mix_open_s",
        _guest("Mover One", "9876821001"),
        custom_intake_responses={"size": "l"},
        rules_declaration_accepted_at=accepted,
    )
    _move(env, route, reg, "c_men_open_s")
    assert reg.custom_intake_responses == {"size": "l"}
    assert reg.rules_declaration_accepted_at == accepted
    assert reg.notes == ""


# --- T065: the same person comes back ------------------------------------------------------------


def _withdrawn(env: dict[str, Any], cat: str, member: MemberProfile) -> EventRegistration:
    old = _entry(env, cat, member, status="WITHDRAWN")
    _pay(env, old, "PAY-1")
    # Somebody else's payment on their own withdrawn entry must stay where it is.
    other = _entry(env, cat, _guest("Other Person", "9876821099"), status="WITHDRAWN")
    _pay(env, other, "PAY-OTHER")
    return other


def _return(env: dict[str, Any], route: str, member: MemberProfile, client: APIClient) -> str:
    """Enter ``member`` again by ``route`` and return the group used."""
    admin, slug = env["client"], env["festival"].slug
    cat = "b_men_open_d" if route.startswith("pair") else "c_mix_open_s"
    url = f"/api/v1/categories/{env['cats'][cat].id}"
    if route == "join":
        res = client.post(f"{url}/registrations/", {}, format="json")
    elif route == "staff":
        res = admin.post(f"{url}/registrations/", {"member_id": str(member.id)}, format="json")
    elif route == "bulk":
        res = admin.post(
            f"{url}/registrations/bulk/", {"member_ids": [str(member.id)]}, format="json"
        )
    elif route == "pair_single":
        body = {"member_a_id": str(member.id), "needs_partner": True}
        res = admin.post(f"{url}/pairs/", body, format="json")
    elif route == "pair":
        mate = _guest("New Mate", "9876821003")
        body = {"member_a_id": str(member.id), "member_b_id": str(mate.id)}
        res = admin.post(f"{url}/pairs/", body, format="json")
    elif route == "sign_up":
        request = RegistrationRequest.objects.create(
            festival=env["festival"],
            reference_code="REQ1",
            full_name=member.full_name,
            items=[{"category_id": str(env["cats"][cat].id)}],
        )
        res = admin.post(
            f"/api/v1/requests/{request.id}/merge/",
            {"target_member_id": str(member.id)},
            format="json",
        )
    elif route == "walk_in":
        res = admin.post(
            "/api/v1/sync/push/",
            {
                "mutations": [
                    {
                        "mutation_id": str(uuid.uuid4()),
                        "entity_type": "EventRegistration",
                        "entity_id": str(uuid.uuid4()),
                        "operation": "UPSERT",
                        "base_version": 0,
                        "payload": {
                            "category_id": str(env["cats"][cat].id),
                            "member_id": str(member.id),
                            "status": "CHECKED_IN",
                        },
                        "field_timestamps": {"status": "2027-01-15T10:00:00Z"},
                    }
                ]
            },
            format="json",
        )
        assert res.json()["results"][0]["status"] == "APPLIED", res.content
    else:  # excel: this person was in the group before as half of a pair
        head = "Game / Activity|Play Format|Group|Age Tier|Player Name|Partner / Team|Status"
        row = ["Badminton", "Doubles", "Men", "Open", member.full_name, "", "Registered"]
        sheet = _xlsx_bytes([[*head.split("|"), "Mobile No."], [*row, member.phone[-10:]]])
        res = admin.post(
            f"/api/v1/festivals/{slug}/registrations/import/commit/",
            {"file": _upload(sheet)},
            format="multipart",
        )
    assert res.status_code in (200, 201), res.content
    return cat


@pytest.mark.django_db
@pytest.mark.parametrize("basis", BASES)
@pytest.mark.parametrize(
    "route", ["join", "staff", "bulk", "pair_single", "pair", "sign_up", "walk_in"]
)
def test_a_payment_follows_the_person_who_comes_back(route: str, basis: str) -> None:
    env = _env(basis)
    env["festival"].who_can_join = Festival.WhoCanJoin.MEMBERS
    env["festival"].save()
    client, member = _user_client("back@samaj.test", "Back Again", gender="MALE")
    cat = "b_men_open_d" if route.startswith("pair") else "c_mix_open_s"
    other = _withdrawn(env, cat, member)
    _return(env, route, member, client)

    new = EventRegistration.objects.get(
        category=env["cats"][cat], status__in=["REGISTERED", "CHECKED_IN"]
    )
    mine = EntryPaymentStatus.objects.get(member=member)
    assert mine.status == "VERIFIED" and mine.verified_receipt.reference_code == "PAY-1"
    assert mine.registration_id == (new.id if basis == PER_ENTRY else None)
    assert PaymentReceiptTarget.objects.get(member=member).registration_id == new.id
    row = _row(env, new)
    people = row.get("staff_members") or [{**row["staff_fields"], "member_id": str(member.id)}]
    shown = {p["member_id"]: p["payment_status"] for p in people}
    assert shown.pop(str(member.id)) == "VERIFIED"
    assert set(shown.values()) <= {"UNVERIFIED"}

    theirs = EntryPaymentStatus.objects.get(member=other.member)
    assert theirs.registration_id == (other.id if basis == PER_ENTRY else None)
    assert PaymentReceiptTarget.objects.get(member=other.member).registration_id == other.id


@pytest.mark.django_db
@pytest.mark.parametrize("route", ["staff_single", "excel"])
def test_only_the_returning_player_of_a_withdrawn_pair_takes_a_payment(route: str) -> None:
    env = _env()
    a, b = _guest("Pair One", "9876821001"), _guest("Pair Two", "9876821002")
    team = Team.objects.create(category=env["cats"]["b_men_open_d"], name="Old pair")
    for member in (a, b):
        TeamMember.objects.create(team=team, member=member)
    old = EventRegistration.objects.create(
        category=env["cats"]["b_men_open_d"], team=team, status="WITHDRAWN"
    )
    _pay(env, old, "PAY-A", member=a)
    _pay(env, old, "PAY-B", member=b)
    _return(env, "pair_single" if route == "staff_single" else "excel", a, env["client"])
    new = EventRegistration.objects.get(status="REGISTERED")
    assert new.member_id == a.id
    where = dict(EntryPaymentStatus.objects.values_list("member_id", "registration_id"))
    assert where == {a.id: new.id, b.id: old.id}
    links = dict(PaymentReceiptTarget.objects.values_list("member_id", "registration_id"))
    assert links == {a.id: new.id, b.id: old.id}


@pytest.mark.django_db
def test_a_saved_team_that_comes_back_keeps_its_players_payments() -> None:
    env = _env()
    game = env["badminton"]
    group = EventCategory.objects.create(module=game, name="Clubs", entry_type="TEAM")
    lasting = teams_svc.create_team(env["admin"], TeamGame.objects.first(), {"name": "Saved XI"})
    player = _guest("Squad One", "9876821001")
    teams_svc.add_player(env["admin"], lasting, member=player, roles=[])
    url = f"/api/v1/categories/{group.id}/team-entry/"
    assert env["client"].post(url, {"team_id": str(lasting.id)}, format="json").status_code == 201
    old = EventRegistration.objects.get(category=group)
    _pay(env, old, "PAY-T", member=player)
    old.status = "WITHDRAWN"
    old.save()
    res = env["client"].post(url, {"team_id": str(lasting.id)}, format="json")
    assert res.status_code == 201, res.content
    new = EventRegistration.objects.get(category=group, status="REGISTERED")
    assert EntryPaymentStatus.objects.get().registration_id == new.id


@pytest.mark.django_db
@pytest.mark.parametrize("route", ["sheet", "status"])
def test_restoring_an_older_entry_brings_the_payment_back(route: str) -> None:
    env = _env()
    member = _guest("Back Again", "9876821001")
    first = _entry(env, "c_mix_open_s", member, status="WITHDRAWN")
    second = _entry(env, "c_mix_open_s", member, status="WITHDRAWN")
    _pay(env, second, "PAY-1")
    if route == "sheet":
        _edit(env, first, {"status": "REGISTERED"})
    else:
        res = env["client"].patch(
            f"/api/v1/registrations/{first.id}/", {"status": "REGISTERED"}, format="json"
        )
        assert res.status_code == 200, res.content
    assert EntryPaymentStatus.objects.get().registration_id == first.id


@pytest.mark.django_db
def test_a_payment_in_another_group_stays_there() -> None:
    env = _env()
    member = _guest("Back Again", "9876821001")
    elsewhere = _entry(env, "c_men_open_s", member, status="WITHDRAWN")
    _pay(env, elsewhere, "PAY-1")
    _return(env, "staff", member, env["client"])
    assert EntryPaymentStatus.objects.get().registration_id == elsewhere.id


@pytest.mark.django_db
def test_an_import_brings_a_payment_back_without_a_query_per_person(
    django_assert_max_num_queries,  # noqa: ANN001
) -> None:
    from events.services.entry_moves import reclaim_withdrawn_payments

    env = _env()
    entries = [
        _entry(env, "c_mix_open_s", _guest(f"Person {i:02d}", f"98768220{i:02d}"))
        for i in range(30)
    ]
    old = _entry(env, "c_mix_open_s", entries[7].member, status="WITHDRAWN")
    _pay(env, old, "PAY-1")
    with django_assert_max_num_queries(12):
        reclaim_withdrawn_payments(entries)
    assert EntryPaymentStatus.objects.get().registration_id == entries[7].id


@pytest.mark.django_db
def test_a_member_list_import_brings_the_payment_back() -> None:
    from accounts.services import member_import

    env = _env()
    member = _guest("Back Again", "9876821001")
    old = _entry(env, "c_mix_open_s", member, status="WITHDRAWN")
    _pay(env, old, "PAY-1")
    row = member_import.Row(
        number=2,
        status="same",
        existing=member,
        entries=[{"status": "new", "category": env["cats"]["c_mix_open_s"]}],
    )
    result = member_import.ImportResult(rows=[row], matched=[], unknown=[])
    member_import.save(result, env["admin"], "list.csv")
    new = EventRegistration.objects.get(status="REGISTERED")
    assert EntryPaymentStatus.objects.get().registration_id == new.id
