# 0021: Scoring is a right for one match, and only an admin gives it

**Status**: Accepted 2026-12-24 (owner). Details: [spec 058](../../specs/058-scoring-by-match/spec.md).

**Changes**: "the next matches here too" of 0019, the role Scorer in [0014](0014-helpers-are-roles-with-a-place-and-an-end.md); point 4 of
[0019](0019-volunteer-jobs-levels-and-record.md) for the control "start matches". Point 2 of 0019 (one match, one person, ends with the
result) stays and is now the only way for a volunteer to score.

## Context

There were two kinds of scorers. A volunteer got one match from an admin, and the right ended with the result. The older role Scorer covered a
game, an event or the whole site, had no end, and opened every match. Volunteers with the control "start matches" could also enter the
result of every match. The owner: "our scorer role should be match based and it should finish as soon as match is finished. we can not allow
people to score at will without event admin approvals."

## Decision

1. **The wide role Scorer is removed.** Nobody can be given it, and the update takes it from those who have it.
2. **A volunteer scores only a match or race that an admin gave them.** The right ends with the result.
3. **"Start matches" starts matches.** It enters no result, no winner and no places. "One side did not come" is a result too.
4. **Organizers and event admins score without asking**, because they are the ones who approve.
5. **The schedule is the one place to find a match**, for volunteers who ask and for admins who answer. There is no page of scorers.
6. **The public schedule never names a scorer or a volunteer.** Admins get this from an address of its own.
7. **A volunteer has one match at a time.** They ask for one, score it, and can ask for the next only when its result is in. The server refuses a
   second request and a second match, also after a scan and also from an admin, and there is no "all the same". The owner: "otherwise we'll start
   having clashes if admin approve one person for multiple matches". Admins who score themselves are not limited.

## Consequences

- The wide role also opened walk-ins, entries, guest cards, participant lists with private details, and papers. These are now for organizers and, as
  before, member managers and judges for their part. Fewer people see private details. Whoever did such work as a Scorer has to become an organizer.
- Every match needs a tap of an admin. "The next matches here too" is gone, so somebody who stays at one table asks again after each match.
- Whoever forgets to finish a match cannot ask for the next one. They or an admin finish it, or give it back.
- A result that a volunteer with "start matches" still had waiting on the phone during the update is refused, and the phone says so.

## Alternatives considered

- **Several matches if their times do not overlap.** Times move during the event, so two matches that were apart can still run at once.
- **Keep the role and end it with the event.** It would still open every match without an approval.
- **Show its holders on the page "Scorers".** It makes the exception visible and does not remove it.
