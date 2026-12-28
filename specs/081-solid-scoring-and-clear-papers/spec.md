# 081: Solid scoring, simple results, clear papers and codes

**Status**: Live since 2026-12-28 (pull request 121). For whoever works on it: [plan](plan.md), [tasks](tasks.md).
**Decisions**: [0034](../../docs/adr/0034-simple-results.md), and the [decision log](../../docs/14-decision-log.md) of 2026-12-28.
**Builds on**: [018](../018-cricket-scorecards/spec.md), [031](../031-cricket-ball-by-ball/spec.md), [032](../032-registration-payment-readiness/spec.md) stories 6 and 7,
[062](../062-scorers-do-the-work/spec.md). It replaces the pages for papers of 030 and 032.

**Input**: owner, 2026-12-28:

1. "check foundation of our scoring. make sure its rock solid without bugs." The four games that are counted point by point or ball by ball come first. The two board
   games get only the foundation.
2. "I want simple win loose, 1st second third system for other games. do not want to spend a lot of resources for them."
3. "our paper work looks so messy. we should properly categorize them so I print only those which are needed so make it easy to look through."
4. "our games will have qr codes and same for group events so people can open event by scanning code. I need to print them too. also need instruction line about what that qr
   is about."

## User stories

1. **A scorer** taps + for the side that won the point. The site knows who serves, when a set ends and who has won. When the internet is gone for a moment, the page says
   at the place of the buttons that this point is not saved, and keeps it.
2. **Somebody at a race** taps three names: 1, 2, 3. The game is over, and everybody sees the winners.
3. **The owner** opens "Papers", taps one game, ticks "Score cards" and reads on the button "Print 2 pages".
4. **A visitor** at a court scans the code on the wall. In their own language they see the score of the match in front of them.

## Requirements

### Scoring

- **FR-001** Games in sets follow the laws of their sport to the end of the match: points, two points ahead, the highest score, the deciding set, who serves, change of
  sides. An innings game follows its own: overs, wides and no-balls, who faces, extras, all out, the target, the super over. The phone and the server work out the same.
- **FR-002** Who serves comes from the length of the sets: to 11 two serves each in turn; to 21 the winner of a set begins the next one; else the sides take turns.
  A setting of the game says otherwise. A match that has begun keeps its rule.
- **FR-003** A broken score is refused with a reason and never saved in part. A field that was left empty counts as no points.
- **FR-004** A point or a ball that did not reach the site stays on the page, at the place of the buttons, with "Send again" and the way back. Nobody waits longer than six
  seconds for other downloads.
- **FR-005** Whoever types only the totals of an innings game says who batted first, and ticks when an innings is over. The result line is worked out again after a correction;
  words of a person stay.
- **FR-006** Two on the same points stand in this order: difference of sets (or net run rate), points in all sets, wins, the match between the two. The table says what
  decided. Whoever does not come gives the other side all the sets. Only the server works out a table.
- **FR-007** A match belongs to one scorer while they save, and for 30 minutes after it.
- **FR-008** The page of the score starts the match itself, or takes only the result. A phone offers only ways out that are possible: no "level" where somebody has to win.
- **FR-027** While a match goes on, the score and the buttons for the next point or ball fit on the first screen of a small phone (360 x 640). What is rarely needed comes
  below.
- **FR-028** A name never decides. Sides that are level on everything have the same place in the table. A league gives two first places, and then the third. In groups whose best
  go on, the site asks the organizers who is ahead, after one more match or by lot. They can also let them go on without an answer.

- **FR-029** The playing side of a match is often picked on another phone than the one that scores. The pages of the scorer begin with the newest one, and while it is still
  missing they look again by themselves.
- **FR-030** An answer that comes late never replaces what somebody has tapped, typed or picked since. On slow internet the answer with the match can be older than a point that
  was saved meanwhile.

### Simple results

- **FR-009** Races, fun games and other games with places have one list with all names. A tap gives 1, 2 or 3. The first place alone is enough. Nobody has to press Start, and
  with the first place the game is over.
- **FR-010** A game without points in which two play has two buttons: who won.
- **FR-011** A stage programme may have places too. Without them it ends as before with "The programme is over". Its scorer still shows only who is on stage.
- **FR-012** One page "Winners" lists all games that nobody counts, with who may still be entered.
- **FR-013** When two people enter the same game, the second one hears that somebody was faster, and sees what stands there. The same names again are no clash.
- **FR-014** Whoever has the page of the winners open sees a new winner within half a minute.

### Papers

- **FR-015** "Papers" is ordered by when a paper is needed: of one game, entries, on the day, to hang up for visitors, winners and prizes.
- **FR-016** A game offers only the papers that fit it. Nothing is ticked before somebody ticks it, and there is no "everything". The pages stand beside it as they will
  come out, and the button says how many there are.
- **FR-017** For papers with a page or card for each match somebody can choose all matches, those not played yet, one day, one round or one match, and add empty ones.
- **FR-018** Every sheet has one head: the organization with its logo, the game and group in large letters, what paper it is, the event, and when it was printed. A sheet of a match
  has its number, round, place and time in a box.
- **FR-019** Where nobody is known yet, the paper says "Winner of match 3". A draw that is printed again during the event has the results so far.
- **FR-020** A paper is in English, in Hindi or in both. It follows the screen until somebody chooses another language on this device.
- **FR-021** Only site admins open the papers, as before. No sheet has a phone number, an age or the name of a father or husband, but for the empty entry form.

### Codes

- **FR-022** The event, each game, each programme and, if wanted, each group has a code to hang up: one on a page, or eight on a page to cut apart.
- **FR-023** Beside the code stands in words what it opens, for example "who plays, live scores and the winners", and three short steps.
- **FR-024** The code opens the page of the game with its group. A Hindi paper opens the Hindi page. The others open the page in the language of the phone.
- **FR-025** The draw and the schedule, which hang on walls, have a small code in their head.
- **FR-026** On the page of a game stands first what is on now, with the score, and what comes next today. The ways to share a draw stand below it.

## Edge cases

- **No match is planned yet**: the paper is an empty sheet with the right boxes, and the draw has room for pairs.
- **A draw with more than nine in one league**: a list of the matches and the sums, without the large table.
- **A paper is longer than a page**: the name of the game stands again on each page, and the last line never stands alone.
- **The name or logo of the organization is still on its way**: printing waits for it. Without any answer the last known name is used.
- **An event that is still hidden**: the page with the codes says that visitors can use them only later.
- **A match that began before this update**: it goes on with the rule for the serve that it began with.
- **Three or more are level on everything**: the organizers tap one after the other, until the places that go on are clear.
- **A result is corrected after the organizers said who is ahead**: their word counts only between exactly those who were level then. Else the site asks again.

## Not part of this

- A sheet or a page of its own for the two board games.
- Marks and judging. The site gives no marks since [062](../062-scorers-do-the-work/spec.md).
- Papers that the server draws. The browser prints, and saves as PDF.
