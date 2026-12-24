# 062: Scorers do the work of volunteers

**Status**: Built 2026-12-24, see [tasks](tasks.md). Not tried on a real phone.
**Decisions**: [ADR 0024](../../docs/adr/0024-volunteers-score-admins-start.md), [decision log](../../docs/14-decision-log.md) of 2026-12-24, 63 to 71, 78 and 79.
Builds on [058](../058-scoring-by-match/spec.md) and [061](../061-fewer-roles/spec.md).

## How it was

- "Match starter" and "Stage list" are roles, volunteers can ask for both, and Control has buttons and views for them.
- A scorer can have a match or a race, but not a stage programme.
- A stage programme has an order that can be locked, "up next", marks and winners from marks.
- Races already end with places, and their scorer can enter them. Games of the style "win or lose" can already end with only a winner.

## Stories

1. **Fewer roles to give.** For volunteers the admin sees Scorer, given by match, and Journalist.
2. **The stage scorer.** The site admin uploads the list of participants. A volunteer asks for the programme, or an admin gives it. They see
   everybody on the list, tap who is on stage, and tap "Done" after it. Tapping the next one also marks the one before as done. At the end they
   tap "The programme is over", and the job ends.
3. **Visitors** see "On stage now" with the name on the live page, the schedule and the page of the game.
4. **The race scorer** enters first, second and third place, and everybody sees them.
5. **The scorer of a game without points** taps the side that won. Nothing else is asked.

## Requirements

- **FR-001** The roles Match starter and Stage list do not exist. The update writes who had them into the change history and removes them. The
  server refuses to give them, and an old row opens nothing.
- **FR-002** Event admins start any match of their event on its days, and site admins always. Once an admin has given a scorer a match, race or stage programme, the
  scorer can start this one too. No volunteer starts anything else.
- **FR-003** Volunteers can offer: scoring, photos and news, help with the website. An older offer for a removed job stays readable. Nobody is given
  another job in its place without being asked.
- **FR-004** Points that a person earned with a removed job stay.
- **FR-005** A stage programme can be asked for, approved, given and taken back like a match. It counts as the one job a volunteer may have at a time.
- **FR-006** The stage scorer changes only who is on stage, and the end of the programme. The server refuses anything else.
- **FR-007** At most one entry is on stage in one programme. Any entry can be tapped, in any order, and again.
- **FR-007a** The list shows who is still to come first, then who is done. "Done" can be taken back.
- **FR-008** The names come from the uploaded list and later entries by themselves. There is no order to keep, no lock and no "next". Late entries appear at once.
- **FR-009** All programmes of the style for stages use this one page. A game needs no setting of its own for it.
- **FR-010** A race ends with first, second and third place. With fewer than three people, the places that exist are enough.
- **FR-011** A game set to "only the winner" shows its scorer two buttons and no points. In a knockout there is no draw.
- **FR-012** Which page of scoring opens comes from the game. The scorer is never asked for it.
- **FR-012a** Judging is removed: "Write the marks", the printed sheets for judges, winners from marks, the settings for marks, and the alert "The winners can be
  posted". The server refuses marks. Marks that exist stay in the database until after the event, so that going back works.
- **FR-013** The page of the stage scorer and everything public show no private field. A test proves it.

## Edge cases

- Nobody asked for the programme: an event admin taps who is on stage.
- The wrong name was tapped: tap the right one. Nobody gets an alert about it.
- The scorer leaves in the middle: an admin gives the programme to somebody else, and it goes on where it was.
- Two programmes at the same time in two places: each has its own scorer.
- Somebody has "Start matches" open during the update: the next tap is refused, and the page says to ask an event admin.
- A match may be started by an event admin while its scorer has not come yet. The scorer finds it live.

## Not part of this

- **Scoring for each sport.** Each gets its own spec, with the rules as they are played here, confirmed by the owner. What exists: point by point
  for games with rallies, the full card for cricket, typed sets, a plain score, and only the winner.
- **Media and news.** [013](../013-news-feed-and-sharing/spec.md) is what exists. A new spec follows.

## Answered by the owner on 2026-12-24

1. "once approved by admin , a scorer will press start for event."
2. "lets remove judging and marking thing. we'll do better in our media part for these things."
