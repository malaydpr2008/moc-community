# 0019: One scorer for one match, permanent controls, and a record only the owner sees

**Status**: Accepted 2026-12-23 (owner). Refined the same day by the owner's second message, before anything was built. Details:
[spec 055](../../specs/055-volunteer-jobs-and-record/spec.md).

**Changes**: points 3 to 6 of [0014](0014-helpers-are-roles-with-a-place-and-an-end.md) for volunteers; "scorer of this event until its end" in
[0016](0016-event-admins.md); FR-013 "volunteers must not be rated" in [spec 051](../../specs/051-volunteers-and-duty/spec.md).

## Context

The owner wants one name, volunteers. A job given to one person must not be given to another, and two admins who tapped at nearly the same time
gave one job to two people. Scoring is the only temporary job; it ends with the confirmed result. Everything else is a permanent control. The owner wants
points and a brief record for their own eyes only, and they must survive every deletion.

## Decision

1. **One name.** People see "volunteer". A journalist writes news.
2. **Scoring is a job for one match**, with one person. It ends by itself when the result is confirmed.
3. **The database decides who was first.** The second admin sees who has the match and chooses: keep, move, or another match. No volunteer is told before
   it is saved.
4. **Everything else is a permanent control**, a switch for a person. Several people may have the same one, so it cannot clash.
5. **Whoever does well gets more controls.** There are no levels. The owner decides; the site gives nothing by itself.
6. **Points and record are for the owner only.** Nobody else sees them, also not the person or an event admin. The site speaks of no rewards.
7. **The record belongs to nothing that can be deleted.** It keeps copies of names, and the database refuses to delete a person who has one.
8. **Admins can always act.** A volunteer who has a match never blocks an admin from entering the result or moving it.
9. **Two different results of one match are never merged and never replaced silently.** The first stays on the site, the other is kept, and an admin
   sees both and chooses. This also holds between two admins.

## Consequences

- Giving a match needs internet. Scoring it does not.
- There are many small jobs instead of a few large ones. "The next matches here too" and one approval together with
  the match keep the work of the admins small. Nobody takes a match alone: somebody could hold three and score none (owner, 2026-12-23).
- If a person asks what is stored about them, the owner has to answer. The volunteer page does not mention
  the record (owner, 2026-12-23).

## Alternatives considered

- **A mark "somebody is choosing" that blocks the match for a minute.** It stays when a phone goes dark, and then everybody waits.
- **The last tap wins.** The first volunteer would already be on the way.
- **A job for a game and a half day.** It does not end with a result, and a game with eight tables needs several people anyway.
- **Levels such as "senior volunteer".** They need rules of their own and do not say what a person may do.
