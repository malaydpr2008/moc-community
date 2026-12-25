# 073: Points save themselves, and an admin can always finish

**Status**: Built 2026-12-25.
**Decisions**: [decision log](../../docs/14-decision-log.md) of 2026-12-25, 34 to 40. Changes FR-021 of
[057](../057-schedule-run-by-people/spec.md) for typed sets.

**Input**: owner, 2026-12-25, with two pictures: "look at image 1 where i cant finish match. look at image 2 where scores are not showing."

The page with + and − kept the points on the screen until somebody pressed "Save, the match goes on". The schedule rightly said "No points
entered yet". "Finish the match" stayed off, because the game was set to 25 points and the sets were played to 21.

## Requirements

- **FR-001** While a match is live, every tap on + or − is sent at once, and typed text when the person leaves the field.
- **FR-002** Beside the score stands whether it is saved. Without an answer it says "not saved", keeps the points and offers "Save again".
- **FR-003** Nothing that is still on its way may set a finished match back to live.
- **FR-004** Points or balls that were counted one by one are never replaced by a single tap here. That still needs the button.
- **FR-005** The page says to how many points the set goes. Site admins get a link to the rule of the game.
- **FR-006** Event admins and site admins may finish sets that do not fit the rule, after one question that names score and winner. The server
  refuses the same from scorers. A knockout match still needs a winner.
- **FR-007** The set that is being played counts for nobody until it is over.
- **FR-008** The bar "Your match is live" says when the match belongs to the practice event.
- **FR-009** Any set can be removed while there are two or more, also in the middle. One with points asks first. Sets can be added beyond the
  rule.

## Edge cases

- Many quick taps: one save is on its way, and only the newest score waits behind it.
- Somebody else changed the match meanwhile: the save is refused and the page shows the newer score, as before.
- Who won a game without points (win, draw or loss) is sent only with "Finish".
