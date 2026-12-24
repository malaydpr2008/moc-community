# 068: Take a match back that was started by mistake

**Status**: Built 2026-12-25.
**Decisions**: [decision log](../../docs/14-decision-log.md) of 2026-12-25, 10 to 13.

**Input**: owner, 2026-12-25: "i just cant take game back from live to no live if someone accidently go live and realise that its not" and
"yes, build this button and clear the points".

"Undo" of a start is refused once somebody counted a point, so such a match stayed live, and its game with it.

## Requirements

- **FR-001** A live match has "Not live, started by mistake" in Control and in the matches of its game, also when points are in it.
- **FR-002** Event admins may do it on the event days, site admins always. The scorer of the match may not.
- **FR-003** One question comes first and names the score that is cleared. It cannot be brought back.
- **FR-004** The match is then as before its start: planned, without score, times or announcement. The players, the lineup, the planned time and
  the scorer stay. The points of volunteers stay too.
- **FR-005** The game is not live any more if no match of it runs or is over. The event goes back only if the tap had made it live.
- **FR-006** If points came in after the page was loaded, nothing is cleared and the page says so.
- **FR-007** The steps of the match say who did it. The history of the site also keeps the score that was cleared.
- **FR-008** A scorer whose page is still open saves nothing into the match.
- **FR-009** When the match really begins, its followers get the alert, although one rang for the wrong start.
- **FR-010** "Undo" of two starts in any order leaves no game live. A game that was marked live by hand stays live after "Undo".

## Edge cases

- Two admins tap, or the first answer is lost: it is done once.
- The match is finished: it has to be opened again first.
- An alert that already rang cannot be called back.
