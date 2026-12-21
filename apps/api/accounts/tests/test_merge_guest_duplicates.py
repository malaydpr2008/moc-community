"""Spec 027 T062 / FR-022: prevent duplicate entries & team rows on guest merge."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.guests import create_guest_profile, merge_guest_into_profile
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    BracketTemplate,
    Draw,
    EntryPaymentStatus,
    EventCategory,
    EventRegistration,
    Festival,
    Follow,
    IdentityClaimRequest,
    Match,
    ParticipantPaymentStatus,
    PaymentReceipt,
    PaymentReceiptTarget,
    RegistrationEditSuggestion,
    Team,
    TeamMember,
)
from events.services.identity_claims import approve_identity_claim, submit_identity_claim

pytestmark = pytest.mark.django_db
User = get_user_model()

PRIVATE_MARKERS = (
    "+919800112233",
    "+919800445566",
    "guest.private@example.test",
    "member.private@example.test",
    "1991-04-12",
    "Secret House 42",
    "Senior Guardian",
    "North District",
)

PRIVATE_KEYS = (
    "phone",
    "email",
    "address",
    "date_of_birth",
    "approx_age",
    "father_or_spouse_name",
    "district",
    "gender",
    "custom_intake_responses",
    "notes",
)


def _make_member(
    email: str,
    full_name: str,
    *,
    phone: str = "",
    dob: date | None = None,
    address: str = "",
    father_or_spouse_name: str = "",
    district: str = "",
    approx_age: int | None = None,
) -> tuple[Any, MemberProfile]:
    user = User.objects.create_user(email=email, password="pw")
    profile, _ = MemberProfile.objects.get_or_create(
        user=user,
        defaults={"full_name": full_name},
    )
    profile.full_name = full_name
    profile.phone = phone
    profile.date_of_birth = dob
    profile.address = address
    profile.father_or_spouse_name = father_or_spouse_name
    profile.district = district
    profile.approx_age = approx_age
    profile.save()
    return user, profile


def _make_env() -> dict[str, Any]:
    _, organizer = _make_member("org.t062@example.test", "Event Organizer")
    festival = Festival.objects.create(
        title="Annual Meet",
        slug="annual-meet-t062",
        start_date=date(2027, 2, 10),
        is_published=True,
        fee_billing_basis=Festival.FeeBillingBasis.PER_ENTRY,
    )
    RoleAssignment.objects.create(
        member=organizer,
        role=RoleAssignment.Role.ORGANIZER,
        scope_festival_id=festival.id,
    )
    mod_pairs = ActivityModule.objects.create(
        festival=festival,
        name="Pair Game",
        slug="pair-game-t062",
        entry_fee_amount=200,
        intake_prompts=[
            {
                "key": "size",
                "label": "Kit size",
                "type": "select",
                "is_public": False,
                "choices": [
                    {"value": "m", "label": "Medium"},
                    {"value": "l", "label": "Large"},
                ],
            },
            {
                "key": "side",
                "label": "Side",
                "type": "select",
                "is_public": False,
                "choices": [
                    {"value": "left", "label": "Left"},
                    {"value": "right", "label": "Right"},
                ],
            },
        ],
    )
    cat_pairs = EventCategory.objects.create(
        module=mod_pairs,
        name="Open Pairs",
        entry_type=EventCategory.EntryType.DOUBLES,
    )
    mod_team = ActivityModule.objects.create(
        festival=festival,
        name="Group Game",
        slug="group-game-t062",
        entry_fee_amount=150,
    )
    cat_team = EventCategory.objects.create(
        module=mod_team,
        name="Open Group",
        entry_type=EventCategory.EntryType.TEAM,
    )
    return {
        "organizer": organizer,
        "festival": festival,
        "mod_pairs": mod_pairs,
        "cat_pairs": cat_pairs,
        "mod_team": mod_team,
        "cat_team": cat_team,
    }


def _make_receipt(festival: Festival, ref: str, uploader: MemberProfile) -> PaymentReceipt:
    return PaymentReceipt.objects.create(
        reference_code=ref,
        festival=festival,
        image=f"private/receipts/test/{ref.lower()}.jpg",
        uploaded_by_member=uploader,
        status=PaymentReceipt.Status.VERIFIED,
    )


def _assert_no_private_values_in_history(entries: list[HistoryEntry]) -> None:
    for entry in entries:
        changes = entry.changes or {}
        for key in PRIVATE_KEYS:
            assert key not in changes
        for value in changes.values():
            assert value not in (34, "34")
    blob = " ".join(str(entry.changes) + " " + entry.target_label for entry in entries)
    for marker in PRIVATE_MARKERS:
        assert marker not in blob


def test_guest_solo_doubles_folds_into_members_pair_keeping_payments_refs_and_history() -> None:
    env = _make_env()
    fest = env["festival"]
    mod_pairs = env["mod_pairs"]
    cat_pairs = env["cat_pairs"]

    _, target = _make_member(
        "member.private@example.test",
        "Rohan Verma",
        phone="+919800445566",
        dob=date(1991, 4, 12),
        address="Secret House 42",
        father_or_spouse_name="Senior Guardian",
        district="North District",
    )
    _, partner = _make_member("partner.t062@example.test", "Karan Patel")
    _, follower = _make_member("follower.t062@example.test", "Meera Joshi")

    guest = create_guest_profile(full_name="Rohan Guest", phone="+919800112233")
    guest.approx_age = 34
    guest.father_or_spouse_name = "Senior Guardian"
    guest.district = "North District"
    guest.save(update_fields=["approx_age", "father_or_spouse_name", "district"])

    # Guest has an unpaired solo entry in the doubles category.
    accepted_at = timezone.now()
    guest_solo = EventRegistration.objects.create(
        category=cat_pairs,
        member=guest,
        needs_partner=True,
        custom_intake_responses={"size": "l", "side": "left"},
        rules_declaration_accepted_at=accepted_at,
        notes="Prefer morning slot",
        seed_number=3,
    )

    # Target is already in a pair registration in that same category.
    pair_team = Team.objects.create(category=cat_pairs, name="Rohan & Karan", captain_member=target)
    TeamMember.objects.create(team=pair_team, member=target, role_label="Lead")
    TeamMember.objects.create(team=pair_team, member=partner, role_label="Partner")
    pair_reg = EventRegistration.objects.create(
        category=cat_pairs,
        team=pair_team,
        custom_intake_responses={"size": "m", "side": ""},
    )

    # Same receipt covers both the guest's solo entry and target's pair entry (collision test).
    receipt = _make_receipt(fest, "PAY-T062A", target)
    PaymentReceiptTarget.objects.create(
        receipt=receipt,
        member=guest,
        registration=guest_solo,
        module=mod_pairs,
    )
    PaymentReceiptTarget.objects.create(
        receipt=receipt,
        member=target,
        registration=pair_reg,
        module=mod_pairs,
    )
    # Guest's solo payment is VERIFIED while target's pair payment is PENDING => keep VERIFIED.
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=guest,
        module=mod_pairs,
        registration=guest_solo,
        status=EntryPaymentStatus.Status.VERIFIED,
        fee_amount_snapshot=200,
        verified_receipt=receipt,
    )
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=target,
        module=mod_pairs,
        registration=pair_reg,
        status=EntryPaymentStatus.Status.PENDING,
        fee_amount_snapshot=200,
    )

    # Edit suggestion, follow, match, and draw slot referencing guest's solo entry.
    suggestion = RegistrationEditSuggestion.objects.create(
        reference_code="EDT-T062A",
        festival=fest,
        registration=guest_solo,
        target_member=guest,
        submitted_by_member=guest,
        proposed_changes={"reason_note": "check spelling"},
    )
    Follow.objects.create(member=follower, registration=guest_solo)
    match = Match.objects.create(
        category=cat_pairs,
        round_label="Round 1",
        side_a_registration=guest_solo,
        winner_registration=guest_solo,
    )
    draw = Draw.objects.create(
        category=cat_pairs,
        kind=BracketTemplate.Kind.KNOCKOUT,
        places=4,
        slots=[str(guest_solo.id), str(pair_reg.id), None, None],
        state=Draw.State.DRAFT,
    )

    merge_guest_into_profile(guest, target)

    # Guest retired and duplicate solo registration removed.
    assert not MemberProfile.objects.filter(pk=guest.id).exists()
    assert not EventRegistration.objects.filter(pk=guest_solo.id).exists()
    assert EventRegistration.objects.filter(category=cat_pairs, member=target).count() == 0
    assert (
        EventRegistration.objects.filter(category=cat_pairs, team__members__member=target)
        .distinct()
        .count()
        == 1
    )

    # Payment kept with highest status and receipt target deduplicated.
    eps_rows = EntryPaymentStatus.objects.filter(
        festival=fest, member=target, registration=pair_reg
    )
    assert eps_rows.count() == 1
    assert eps_rows.first().status == EntryPaymentStatus.Status.VERIFIED
    assert eps_rows.first().verified_receipt_id == receipt.id
    assert (
        PaymentReceiptTarget.objects.filter(
            receipt=receipt, member=target, registration=pair_reg
        ).count()
        == 1
    )

    # References repointed to pair_reg and draw slot cleared without duplicating pair_reg.
    suggestion.refresh_from_db()
    assert suggestion.registration_id == pair_reg.id
    assert suggestion.target_member_id == target.id
    assert suggestion.submitted_by_member_id == target.id
    assert Follow.objects.filter(member=follower, registration=pair_reg).exists()
    match.refresh_from_db()
    assert match.side_a_registration_id == pair_reg.id
    assert match.winner_registration_id == pair_reg.id
    draw.refresh_from_db()
    assert str(guest_solo.id) not in draw.slots
    assert draw.slots.count(str(pair_reg.id)) == 1
    assert draw.slots[0] is None

    # Answers merged without overwriting pair's answer; solo conflict & rules kept in staff notes.
    pair_reg.refresh_from_db()
    assert pair_reg.custom_intake_responses == {"size": "m", "side": "left"}
    assert pair_reg.rules_declaration_accepted_at is None
    assert "Rohan Guest – Kit size: Large" in pair_reg.notes
    assert "Rules accepted by Rohan Guest" in pair_reg.notes
    assert "Prefer morning slot" in pair_reg.notes
    assert pair_reg.seed_number == 3

    # History recorded with no private values.
    hist = list(HistoryEntry.objects.filter(action="member.guest_merge.duplicate_entry"))
    assert len(hist) == 1
    assert hist[0].changes["merged_into_team"] is True
    assert hist[0].changes["kept_registration_id"] == str(pair_reg.id)
    assert hist[0].changes["removed_registration_id"] == str(guest_solo.id)
    _assert_no_private_values_in_history(hist)


def test_draw_slot_replaces_guest_solo_with_pair_when_pair_not_yet_placed() -> None:
    env = _make_env()
    cat_pairs = env["cat_pairs"]
    _, target = _make_member("draw.target@example.test", "Anil Shah")
    _, partner = _make_member("draw.partner@example.test", "Deepak Rao")
    guest = create_guest_profile(full_name="Anil Guest")

    guest_solo = EventRegistration.objects.create(
        category=cat_pairs, member=guest, needs_partner=True
    )
    pair_team = Team.objects.create(category=cat_pairs, name="Anil & Deepak")
    TeamMember.objects.create(team=pair_team, member=target)
    TeamMember.objects.create(team=pair_team, member=partner)
    pair_reg = EventRegistration.objects.create(category=cat_pairs, team=pair_team)

    draw = Draw.objects.create(
        category=cat_pairs,
        kind=BracketTemplate.Kind.KNOCKOUT,
        places=4,
        slots=[str(guest_solo.id), "BYE", None, None],
        state=Draw.State.DRAFT,
    )

    merge_guest_into_profile(guest, target)
    draw.refresh_from_db()
    assert draw.slots == [str(pair_reg.id), "BYE", None, None]


def test_reverse_case_guest_in_pair_folds_members_solo_entry_into_pair() -> None:
    env = _make_env()
    fest = env["festival"]
    mod_pairs = env["mod_pairs"]
    cat_pairs = env["cat_pairs"]

    _, target = _make_member("rev.target@example.test", "Sonia Nair")
    _, partner = _make_member("rev.partner@example.test", "Pooja Iyer")
    guest = create_guest_profile(full_name="Sonia Guest")

    # Guest is already in a pair; target has an active solo entry in the same category.
    pair_team = Team.objects.create(category=cat_pairs, name="Sonia & Pooja")
    TeamMember.objects.create(team=pair_team, member=guest)
    TeamMember.objects.create(team=pair_team, member=partner)
    pair_reg = EventRegistration.objects.create(category=cat_pairs, team=pair_team)
    target_solo = EventRegistration.objects.create(
        category=cat_pairs,
        member=target,
        needs_partner=True,
    )

    target_receipt = _make_receipt(fest, "PAY-T062REV", target)
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=target,
        module=mod_pairs,
        registration=target_solo,
        status=EntryPaymentStatus.Status.VERIFIED,
        fee_amount_snapshot=200,
        verified_receipt=target_receipt,
    )
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=guest,
        module=mod_pairs,
        registration=pair_reg,
        status=EntryPaymentStatus.Status.PENDING,
        fee_amount_snapshot=200,
    )
    sugg = RegistrationEditSuggestion.objects.create(
        reference_code="EDT-T062REV",
        festival=fest,
        registration=target_solo,
        target_member=target,
    )

    merge_guest_into_profile(guest, target)

    assert not EventRegistration.objects.filter(pk=target_solo.id).exists()
    assert EventRegistration.objects.filter(category=cat_pairs, member=target).count() == 0
    assert TeamMember.objects.filter(team=pair_team, member=target).count() == 1
    eps_rows = EntryPaymentStatus.objects.filter(
        festival=fest, member=target, registration=pair_reg
    )
    assert eps_rows.count() == 1
    assert eps_rows.first().status == EntryPaymentStatus.Status.VERIFIED
    assert eps_rows.first().verified_receipt_id == target_receipt.id
    sugg.refresh_from_db()
    assert sugg.registration_id == pair_reg.id
    assert HistoryEntry.objects.filter(action="member.guest_merge.duplicate_entry").count() == 1


def test_cross_team_overlap_keeps_both_teams_and_records_history() -> None:
    env = _make_env()
    cat_pairs = env["cat_pairs"]
    _, target = _make_member("overlap.target@example.test", "Dev Kulkarni")
    _, partner_a = _make_member("overlap.pa@example.test", "Neha Sen")
    _, partner_b = _make_member("overlap.pb@example.test", "Ritu Das")
    guest = create_guest_profile(full_name="Dev Guest")

    team_a = Team.objects.create(category=cat_pairs, name="Dev & Neha")
    TeamMember.objects.create(team=team_a, member=guest)
    TeamMember.objects.create(team=team_a, member=partner_a)
    reg_a = EventRegistration.objects.create(category=cat_pairs, team=team_a)

    team_b = Team.objects.create(category=cat_pairs, name="Dev & Ritu")
    TeamMember.objects.create(team=team_b, member=target)
    TeamMember.objects.create(team=team_b, member=partner_b)
    reg_b = EventRegistration.objects.create(category=cat_pairs, team=team_b)

    merge_guest_into_profile(guest, target)

    # Neither partner's team entry is destroyed.
    assert EventRegistration.objects.filter(pk=reg_a.id).exists()
    assert EventRegistration.objects.filter(pk=reg_b.id).exists()
    overlap_hist = HistoryEntry.objects.filter(action="member.guest_merge.team_overlap")
    assert overlap_hist.count() == 1
    assert overlap_hist.first().changes["other_registration_ids"] == [str(reg_b.id)]


def test_guest_and_member_in_same_team_deduplicates_team_member_and_keeps_payments() -> None:
    env = _make_env()
    fest = env["festival"]
    mod_team = env["mod_team"]
    cat_team = env["cat_team"]

    _, target = _make_member("team.target@example.test", "Vikram Desai")
    _, teammate = _make_member("team.other@example.test", "Sanjay Menon")
    guest = create_guest_profile(full_name="Vikram Guest")

    team = Team.objects.create(category=cat_team, name="United Squad", captain_member=guest)
    TeamMember.objects.create(team=team, member=target, role_label="", roles=["opener"])
    TeamMember.objects.create(
        team=team,
        member=guest,
        role_label="Captain",
        roles=["opener", "captain"],
    )
    TeamMember.objects.create(team=team, member=teammate, role_label="Keeper")
    team_reg = EventRegistration.objects.create(category=cat_team, team=team)

    receipt = _make_receipt(fest, "PAY-T062TM", guest)
    PaymentReceiptTarget.objects.create(
        receipt=receipt,
        member=guest,
        registration=team_reg,
        module=mod_team,
    )
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=guest,
        module=mod_team,
        registration=team_reg,
        status=EntryPaymentStatus.Status.VERIFIED,
        fee_amount_snapshot=150,
        verified_receipt=receipt,
    )
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=target,
        module=mod_team,
        registration=team_reg,
        status=EntryPaymentStatus.Status.UNVERIFIED,
        fee_amount_snapshot=150,
    )
    ParticipantPaymentStatus.objects.create(
        festival=fest,
        member=guest,
        status=ParticipantPaymentStatus.Status.VERIFIED,
        verified_receipt=receipt,
    )
    ParticipantPaymentStatus.objects.create(
        festival=fest,
        member=target,
        status=ParticipantPaymentStatus.Status.PENDING,
    )

    merge_guest_into_profile(guest, target)

    # Exactly one TeamMember row for target in the team, with role metadata preserved.
    tm_rows = TeamMember.objects.filter(team=team, member=target)
    assert tm_rows.count() == 1
    kept_tm = tm_rows.first()
    assert kept_tm.role_label == "Captain"
    assert kept_tm.roles == ["opener", "captain"]
    assert TeamMember.objects.filter(team=team).count() == 2

    team.refresh_from_db()
    assert team.captain_member_id == target.id

    # Payments and receipts transferred and merged to VERIFIED.
    eps_rows = EntryPaymentStatus.objects.filter(
        festival=fest, member=target, registration=team_reg
    )
    assert eps_rows.count() == 1
    assert eps_rows.first().status == EntryPaymentStatus.Status.VERIFIED
    assert eps_rows.first().verified_receipt_id == receipt.id
    assert (
        PaymentReceiptTarget.objects.filter(
            receipt=receipt, member=target, registration=team_reg
        ).count()
        == 1
    )
    pps = ParticipantPaymentStatus.objects.get(festival=fest, member=target)
    assert pps.status == ParticipantPaymentStatus.Status.VERIFIED
    assert pps.verified_receipt_id == receipt.id

    tm_hist = list(HistoryEntry.objects.filter(action="member.guest_merge.duplicate_team_member"))
    assert len(tm_hist) == 1
    assert tm_hist[0].changes["team_id"] == str(team.id)
    _assert_no_private_values_in_history(tm_hist)


def test_withdrawn_solo_entry_transfers_without_deleting_withdrawal_history() -> None:
    env = _make_env()
    cat_pairs = env["cat_pairs"]
    _, target = _make_member("wd.target@example.test", "Asha Gupta")
    _, partner = _make_member("wd.partner@example.test", "Nita Bose")
    guest = create_guest_profile(full_name="Asha Guest")

    withdrawn_reg = EventRegistration.objects.create(
        category=cat_pairs,
        member=guest,
        status=EventRegistration.Status.WITHDRAWN,
    )
    pair_team = Team.objects.create(category=cat_pairs, name="Asha & Nita")
    TeamMember.objects.create(team=pair_team, member=target)
    TeamMember.objects.create(team=pair_team, member=partner)
    EventRegistration.objects.create(category=cat_pairs, team=pair_team)

    merge_guest_into_profile(guest, target)

    withdrawn_reg.refresh_from_db()
    assert withdrawn_reg.member_id == target.id
    assert withdrawn_reg.status == EventRegistration.Status.WITHDRAWN
    active_statuses = (
        EventRegistration.Status.REGISTERED,
        EventRegistration.Status.CHECKED_IN,
    )
    assert (
        EventRegistration.objects.filter(
            category=cat_pairs, member=target, status__in=active_statuses
        ).count()
        == 0
    )
    assert (
        EventRegistration.objects.filter(
            category=cat_pairs, team__members__member=target, status__in=active_statuses
        )
        .distinct()
        .count()
        == 1
    )


def test_its_me_claim_approval_deduplicates_entries_and_team_members_privately() -> None:
    env = _make_env()
    fest = env["festival"]
    organizer = env["organizer"]
    mod_pairs = env["mod_pairs"]
    cat_pairs = env["cat_pairs"]
    mod_team = env["mod_team"]
    cat_team = env["cat_team"]

    _, requester = _make_member(
        "member.private@example.test",
        "Amit Kumar",
        phone="+919800445566",
        dob=date(1991, 4, 12),
        address="Secret House 42",
        father_or_spouse_name="Senior Guardian",
        district="North District",
    )
    _, other_requester = _make_member("other.claimant@example.test", "Other Person")
    _, partner = _make_member("claim.partner@example.test", "Rajesh Gill")

    guest = create_guest_profile(full_name="Amit Guest", phone="+919800112233")
    guest.approx_age = 34
    guest.save(update_fields=["approx_age"])

    # Duplicate #1: guest solo doubles entry while requester is already in a pair.
    guest_solo = EventRegistration.objects.create(
        category=cat_pairs, member=guest, needs_partner=True
    )
    pair_team = Team.objects.create(category=cat_pairs, name="Amit & Rajesh")
    TeamMember.objects.create(team=pair_team, member=requester)
    TeamMember.objects.create(team=pair_team, member=partner)
    pair_reg = EventRegistration.objects.create(category=cat_pairs, team=pair_team)

    # Duplicate #2: guest and requester are both in the same group team.
    group_team = Team.objects.create(category=cat_team, name="Unit Squad")
    TeamMember.objects.create(team=group_team, member=requester, roles=["player"])
    TeamMember.objects.create(team=group_team, member=guest, role_label="Vice Captain")
    group_reg = EventRegistration.objects.create(category=cat_team, team=group_team)

    receipt = _make_receipt(fest, "PAY-T062CLM", guest)
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=guest,
        module=mod_pairs,
        registration=guest_solo,
        status=EntryPaymentStatus.Status.VERIFIED,
        fee_amount_snapshot=200,
        verified_receipt=receipt,
    )
    EntryPaymentStatus.objects.create(
        festival=fest,
        member=guest,
        module=mod_team,
        registration=group_reg,
        status=EntryPaymentStatus.Status.PENDING,
        fee_amount_snapshot=150,
    )

    # Submit the winning claim plus a conflicting pending claim from another member.
    claim = submit_identity_claim(
        fest,
        actor=requester,
        target_member_id=guest.id,
        verification_note="Same player",
    )
    other_claim = submit_identity_claim(
        fest,
        actor=other_requester,
        target_member_id=guest.id,
        verification_note="I think this is me",
    )

    approve_identity_claim(claim.id, actor=organizer, review_note="Verified in person")

    # Claims updated properly.
    claim.refresh_from_db()
    other_claim.refresh_from_db()
    assert claim.status == IdentityClaimRequest.Status.APPROVED
    assert other_claim.status == IdentityClaimRequest.Status.REJECTED
    assert not MemberProfile.objects.filter(pk=guest.id).exists()

    # Zero duplicate active entries & zero duplicate TeamMember rows.
    assert EventRegistration.objects.filter(category=cat_pairs, member=requester).count() == 0
    assert (
        EventRegistration.objects.filter(category=cat_pairs, team__members__member=requester)
        .distinct()
        .count()
        == 1
    )
    assert TeamMember.objects.filter(team=group_team, member=requester).count() == 1
    assert TeamMember.objects.get(team=group_team, member=requester).role_label == "Vice Captain"

    # Payments preserved on both kept entries.
    pair_eps = EntryPaymentStatus.objects.get(
        festival=fest, member=requester, registration=pair_reg
    )
    assert pair_eps.status == EntryPaymentStatus.Status.VERIFIED
    assert pair_eps.verified_receipt_id == receipt.id
    team_eps = EntryPaymentStatus.objects.get(
        festival=fest, member=requester, registration=group_reg
    )
    assert team_eps.status == EntryPaymentStatus.Status.PENDING

    # Audit history recorded cleanly without private field leakage.
    all_hist = list(HistoryEntry.objects.all())
    actions = {entry.action for entry in all_hist}
    assert "event.identity_claim.approved" in actions
    assert "event.identity_claim.rejected" in actions
    assert "member.guest_merge.duplicate_entry" in actions
    assert "member.guest_merge.duplicate_team_member" in actions
    _assert_no_private_values_in_history(all_hist)

    # Public participant sheet stays free of private fields.
    public_res = APIClient().get(f"/api/v1/festivals/{fest.slug}/participant-sheet/")
    assert public_res.status_code == 200
    body = public_res.content.decode()
    for marker in (
        "+919800112233",
        "+919800445566",
        "guest.private@example.test",
        "member.private@example.test",
        "1991-04-12",
        "Secret House 42",
        "Senior Guardian",
        "North District",
    ):
        assert marker not in body
