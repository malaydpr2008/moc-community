"""Spec 031 Part E: one fee per team entry, paid by the team's captain. Made-up people only."""

from __future__ import annotations

import io
import tempfile
from datetime import date
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image

from accounts.models import MemberProfile, RoleAssignment
from events.models import (
    ActivityModule,
    EntryPaymentStatus,
    EventCategory,
    EventRegistration,
    Festival,
    LastingTeam,
    LastingTeamPlayer,
    Team,
    TeamGame,
    TeamMember,
)
from events.services import team_entries as te
from events.services.payment_receipts import (
    approve_payment_receipt,
    build_fee_verification_register,
    build_payment_reconciliation,
    compute_member_fee_summary,
    index_entry_payment_statuses,
    resolve_entry_payment_display,
    submit_payment_receipt,
    team_payer_id,
    void_payment_receipt,
)

FEE = 1100

pytestmark = pytest.mark.usefixtures("photo_payments")


@pytest.fixture(autouse=True)
def _isolated_media() -> Any:
    with tempfile.TemporaryDirectory() as media_dir, override_settings(MEDIA_ROOT=media_dir):
        yield media_dir


def _image() -> SimpleUploadedFile:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=(10, 90, 40)).save(buf, format="JPEG")
    return SimpleUploadedFile("slip.jpg", buf.getvalue(), content_type="image/jpeg")


def _setup(basis: str = "PER_TEAM") -> dict[str, Any]:
    fest = Festival.objects.create(
        title="Winter Meet", slug="winter-meet", is_published=True, start_date=date(2027, 1, 2)
    )
    game = ActivityModule.objects.create(
        festival=fest,
        name="Bat and Ball",
        template_type="CRICKET_INNINGS",
        entry_fee_amount=FEE,
        fee_billing_basis_override=basis,
    )
    group = EventCategory.objects.create(module=game, name="Open", entry_type="TEAM")
    players = [
        MemberProfile.objects.create(full_name=f"Player {n:02d}", phone=f"+9198000000{n:02d}")
        for n in range(11)
    ]
    captain = players[5]
    team = Team.objects.create(category=group, name="River Side", captain_member=captain)
    for p in players:
        TeamMember.objects.create(team=team, member=p)
    reg = EventRegistration.objects.create(category=group, team=team)
    org = MemberProfile.objects.create(full_name="Org Person")
    RoleAssignment.objects.create(member=org, role="ORGANIZER", scope_festival_id=fest.id)
    return {
        "fest": fest,
        "game": game,
        "group": group,
        "reg": reg,
        "team": team,
        "players": players,
        "captain": captain,
        "org": org,
    }


def _shown(env: dict[str, Any], member: MemberProfile) -> tuple[str, int, str]:
    by_mod, by_reg = index_entry_payment_statuses(
        list(EntryPaymentStatus.objects.filter(festival=env["fest"]))
    )
    return resolve_entry_payment_display(
        env["fest"],
        env["game"],
        member.id,
        env["reg"].id,
        by_member_module=by_mod,
        by_member_reg=by_reg,
    )


def _pay(env: dict[str, Any], **kw: Any) -> Any:
    receipt, covered = submit_payment_receipt(
        env["fest"],
        actor=None,
        image_file=_image(),
        registration_ids=[env["reg"].id],
        submitter_name="Team Payer",
        submitter_phone="+919811112222",
        amount_text=str(FEE),
        **kw,
    )
    return receipt, covered


@pytest.mark.django_db
def test_a_team_of_eleven_owes_one_fee_owed_by_its_captain():
    env = _setup()
    reg = EventRegistration.objects.prefetch_related("team__members__member").get(pk=env["reg"].pk)
    assert team_payer_id(reg) == env["captain"].id

    assert compute_member_fee_summary(env["fest"], env["captain"])["balance_due"] == FEE
    others = [p for p in env["players"] if p != env["captain"]]
    assert all(compute_member_fee_summary(env["fest"], p)["total_payable"] == 0 for p in others)
    assert _shown(env, others[0]) == ("UNVERIFIED", 0, "")
    assert _shown(env, env["captain"])[1] == FEE

    rec = build_payment_reconciliation(env["fest"])
    assert rec["summary"]["total_expected_fee"] == FEE
    assert rec["summary"]["unpaid_units_count"] == 1

    register = build_fee_verification_register(env["fest"])
    assert [r["member_id"] for r in register["rows"]] == [str(env["captain"].id)]


@pytest.mark.django_db
def test_one_receipt_from_the_captain_verifies_the_whole_team_and_void_undoes_it():
    env = _setup()
    receipt, covered = _pay(env)
    assert covered == 1  # One line for the team, not eleven.
    assert receipt.targets.get().member_id == env["captain"].id
    assert _shown(env, env["players"][0])[0] == "PENDING"

    approve_payment_receipt(receipt.id, actor=env["org"])
    for p in env["players"]:
        status, due, _ = _shown(env, p)
        assert (status, due) == ("VERIFIED", 0)
    assert compute_member_fee_summary(env["fest"], env["captain"])["verified_amount"] == FEE

    void_payment_receipt(receipt.id, actor=env["org"], void_reason="Wrong slip")
    assert _shown(env, env["captain"])[1] == FEE
    assert _shown(env, env["players"][0])[1] == 0


@pytest.mark.django_db
def test_ticking_any_player_on_the_receipt_still_pays_for_the_team():
    env = _setup()
    receipt, covered = _pay(env, member_ids=[env["players"][0].id])
    assert covered == 1
    assert receipt.targets.get().member_id == env["captain"].id


@pytest.mark.django_db
def test_without_a_captain_the_first_player_by_name_pays():
    env = _setup()
    env["team"].captain_member = None
    env["team"].save()
    reg = EventRegistration.objects.prefetch_related("team__members__member").get(pk=env["reg"].pk)
    assert team_payer_id(reg) == env["players"][0].id


@pytest.mark.django_db
def test_a_player_added_after_the_team_paid_owes_nothing():
    env = _setup()
    receipt, _ = _pay(env)
    approve_payment_receipt(receipt.id, actor=env["org"])

    game = TeamGame.objects.get(name="Cricket")
    lasting = LastingTeam.objects.create(game=game, name="River Side")
    for p in env["players"]:
        LastingTeamPlayer.objects.create(team=lasting, member=p)
    env["team"].lasting_team = lasting
    env["team"].save()
    te.add_entry_player(env["org"], env["reg"], name="Late Comer")
    added = TeamMember.objects.get(team=env["team"], member__full_name="Late Comer")
    assert compute_member_fee_summary(env["fest"], added.member)["total_payable"] == 0
    assert _shown(env, added.member) == ("VERIFIED", 0, "")


@pytest.mark.django_db
def test_per_player_fees_are_unchanged():
    env = _setup(basis="PER_ACTIVITY")
    assert compute_member_fee_summary(env["fest"], env["players"][0])["balance_due"] == FEE
    _, covered = _pay(env)
    assert covered == 11


@pytest.mark.django_db
def test_lists_show_one_row_per_team_with_its_players_under_the_team_name() -> None:
    """FR-013 (T022): the check-in sheet, verification list and receipt picker use these rows."""
    from events.services.participant_sheet import build_festival_participant_sheet

    env = _setup()
    sheet = build_festival_participant_sheet(env["fest"], env["org"])
    rows = [r for r in sheet["rows"] if str(r["registration_id"]) == str(env["reg"].id)]
    assert len(rows) == 1
    row = rows[0]
    assert row["player_name"] == "River Side"
    assert [m["display_name"] for m in row["members"]] == [f"Player {n:02d}" for n in range(11)]
    assert all(f"Player {n:02d}" in row["partner_team"] for n in range(11))

    public = build_festival_participant_sheet(env["fest"], None)
    public_rows = [r for r in public["rows"] if str(r["registration_id"]) == str(env["reg"].id)]
    assert len(public_rows) == 1 and public_rows[0]["player_name"] == "River Side"
    assert "+9198" not in str(public_rows[0])


@pytest.mark.django_db
def test_a_paid_team_moved_to_another_team_game_owes_one_fee_there() -> None:
    from django.utils import timezone

    from events.services.entry_moves import restart_for_new_activity

    env = _setup()
    receipt, _ = _pay(env)
    approve_payment_receipt(receipt.id, actor=env["org"])
    other = ActivityModule.objects.create(
        festival=env["fest"],
        name="Second Game",
        template_type="CRICKET_INNINGS",
        entry_fee_amount=FEE,
        fee_billing_basis_override="PER_TEAM",
    )
    group = EventCategory.objects.create(module=other, name="Open", entry_type="TEAM")
    reg = env["reg"]
    reg.category = group
    moved = restart_for_new_activity(
        reg, env["game"], actor=env["org"], stamps={}, now_iso=timezone.now().isoformat()
    )
    reg.save()
    assert moved is True
    env["game"] = other
    status, due, _ = _shown(env, env["captain"])
    assert (status, due) == ("UNVERIFIED", FEE)
    assert _shown(env, env["players"][0])[1] == 0
    row = EntryPaymentStatus.objects.get(registration=reg, member=env["captain"])
    assert row.note  # Staff can still see the earlier payment.
    assert compute_member_fee_summary(env["fest"], env["captain"])["balance_due"] == FEE
