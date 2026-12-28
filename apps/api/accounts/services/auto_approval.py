"""The rules for approving something without staff (ADR 0005 and 0008).

Either the phone number AND the email are both the same as on the card, or the birth date and the
name are, together with enough other details (``surely_same``). The email compared is the account's
own, which the main site has checked; everything else is only what the person typed.
Every automatic approval must come through here, so that no weaker rule can grow elsewhere.
"""

from __future__ import annotations

from dataclasses import replace

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.name_match import Card, card_of, similar, surely_same
from accounts.services.phones import normalize_phone


def _same_phone(one: str, two: str) -> bool:
    a, b = normalize_phone(one), normalize_phone(two)
    return bool(a) and a == b


def contact_matches(account: MemberProfile, card: MemberProfile) -> bool:
    """Both facts are filled in on both sides, and both are the same."""
    if account.user is None or card.user_id is not None:
        return False
    if not card.is_guest_profile or card.deleted_at is not None:
        return False
    # Never ``account.email``: a person can type any address into their profile.
    checked = (account.user.email or "").strip().casefold()
    return (
        bool(checked)
        and checked == (card.email or "").strip().casefold()
        and _same_phone(account.phone, card.phone)
    )


def _is_free_card(card: MemberProfile) -> bool:
    return card.user_id is None and card.is_guest_profile and card.deleted_at is None


def birth_date_matches(account: MemberProfile, card: MemberProfile) -> bool:
    """ADR 0008: name and birth date, and the phone number or the checked email."""
    if account.user is None or not _is_free_card(card):
        return False
    checked = (account.user.email or "").strip().casefold()
    own = replace(card_of(account), email=checked, phone=normalize_phone(account.phone) or "")
    theirs = replace(card_of(card), phone=normalize_phone(card.phone) or "")
    return surely_same(own, theirs, by_contact=True)


def person_already_here(facts: Card) -> MemberProfile | None:
    """The one person who is surely meant by a sign-up, or None when nobody or several fit."""
    if facts.born is None:
        return None
    same = [
        m
        for m in MemberProfile.objects.filter(date_of_birth=facts.born, deleted_at__isnull=True)
        if surely_same(facts, card_of(m))
    ]
    return same[0] if len(same) == 1 else None


def names_alike(account: MemberProfile, card: MemberProfile) -> bool:
    return any(
        similar(a, b)
        for a in (account.full_name, account.full_name_hi)
        for b in (card.full_name, card.full_name_hi)
        if a and b
    )


def may_link_child(account: MemberProfile, card: MemberProfile) -> bool:
    return contact_matches(account, card)


def may_join_self(account: MemberProfile, card: MemberProfile) -> bool:
    """Joining cannot be undone, and a parent's phone and email are on their children's cards.

    So the name must be alike too, and a card that carries a staff role always waits for staff,
    also when the role begins later or is stopped now: joining gives it to the account.
    """
    return (
        (contact_matches(account, card) and names_alike(account, card))
        or birth_date_matches(account, card)
    ) and not RoleAssignment.everything.filter(member=card).exists()


def matching_cards(account: MemberProfile) -> list[MemberProfile]:
    """Unclaimed cards where both facts match. Nothing else may be shown to the person."""
    checked = (account.user.email or "").strip() if account.user is not None else ""
    if not checked:
        return []
    cards = MemberProfile.objects.filter(
        user__isnull=True, is_guest_profile=True, deleted_at__isnull=True, email__iexact=checked
    ).order_by("full_name", "id")
    return [c for c in cards if contact_matches(account, c)]
