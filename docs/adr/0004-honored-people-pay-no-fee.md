# 0004: People honored for studies or achievements pay no fee

**Status**: Replaced by [0013](0013-no-fees.md). Accepted 2026-12-22 (owner). Built by [spec 035](../../specs/035-fee-waiver-for-honorees/spec.md).

## Context

The event honors people for good academic results and extraordinary achievements. The owner decided they are not charged
any amount. Nothing in the code can do this: a fee belongs to a game and is the same for everyone. The site has
nominations for these honors (spec 028), but approving one has no effect on fees, and nominations are closed and have no
categories in the live event.

## Decision

1. An event has a list of people whose fee is waived, each with a reason. The waiver covers **every** fee of that person
   in that event.
2. Approving a nomination that is linked to a person puts them on the list. Organizers can also add someone directly.
3. The waiver belongs to the person, not to the game and not to the team. Teammates still pay their own fees.
4. Sports winners, for example the best player of a game, are not included.

## Alternatives considered

- **Use nominations only.** Not everyone honored has a nomination in the site, so people would be missed.
- **Set the fee of an entry to zero by hand.** Easy to forget for the next entry, and nobody could see why.

## Consequences

- The reason for a free entry is visible to staff and in the history. On paper it says only "No fee".
- The reason is about a person's achievements and is staff information until the honors are published.
