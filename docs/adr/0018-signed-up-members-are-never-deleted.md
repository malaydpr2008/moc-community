# 0018: Signed-up members are never deleted

**Status**: Accepted 2026-12-23 (owner). **Replaces** the choice "also delete the accounts of people without a role" in
[0011](0011-deleting-for-good.md). The rest of 0011 stays.

## Context

The owner: "we never remove signed up member data or accounts ever." Until now "Start fresh" offered to delete accounts of people
without a role. Even without that choice it deleted the cards of children whose parents had signed up, because a child's card
has no account of its own.

## Decision

- No button, import, undo or clean-up of the site deletes an account, the profile of a person with an account, or the card of
  a child linked to a parent with an account.
- "Start fresh" has no choice for accounts any more. The API ignores it if an old page still sends it.
- Staff cannot delete such a card one by one either; undoing an import leaves it.
- What belongs to an event still goes with it: entries, results, requests, volunteer requests and alerts for that event.
- Joining a card without an account into a member's own card stays possible. Nothing is lost by it.

## Consequences

- A person who asks us to delete their account cannot be served by a button. The owner decides such a case by hand.
- A new way to delete people must leave out cards with `user` or `linked_guardians`, and needs a test for both.
