# 0003: Invoices are a benefit for members

**Status**: Replaced by [0007](0007-invoices-for-everyone.md) on 2026-12-22. Was built by [spec 034](../../specs/034-invoices-only/spec.md), which
is live until spec 036 is built.

**Replaces**: spec 032 FR-005 (an invoice opens from a private link, without signing in) and the invoice shown at the end
of a public sign-up.

## Context

Today everyone who signs up gets an invoice link at once, signed in or not. The owner wants the invoice to be made by the
person in their own profile, in a few taps, and wants membership to be worth something.

The site has no "member" status. There are people with an account, and cards made by staff, by a sheet or by a public
sign-up that nobody has claimed. Most people in the event are such cards. Children and elders often have no account.

## Decision

1. Anyone who signs in is a member. There is no other condition.
2. An invoice is made in the profile of a signed-in member. Someone who has not signed in cannot make one.
3. A member who links a player through "It's me" gets that player's invoice. A parent linked to a child gets the child's.
   [Decision 0005](0005-automatic-approval-needs-phone-and-email.md) says when a link is approved.
4. Signing up for an event stays open to everyone, as the constitution asks (principle V). Only the invoice is for
   members.
5. Staff can print anyone's invoice at the counter, for people who have no account.

## Consequences

- Good: no private links in WhatsApp groups; a reason to join; one place to find the invoice.
- The entry must be on the person's own profile first. Linking a card needed a claim code or staff approval, so a
  faster way is part of spec 034.
- Links that were already given out stop showing the invoice and lead to sign-in instead.
- Until most people have an account, the counter depends on the printed cash sheet, which lists everyone.
