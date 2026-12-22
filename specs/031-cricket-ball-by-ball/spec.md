# Feature Specification: Cricket ready for the event, with ball-by-ball live scoring and printable cricket sheets

**Feature Branch**: `031-cricket-ball-by-ball`

**Created**: 2026-12-21

**Status**: Part 0 and the first cut of Part B built on 2026-12-22 for the trial (see tasks.md)

**Input**: owner, 2026-12-21: "we'll decide age group issue later. first we need to finish cricket properly including
live scoring ball by ball. we only track cricket that way. solve all issue regarding cricket before i import my half
done sheet. we have team names at this moment only and a few player names for a few teams only not full list yet
available" — and, after specs 028, 029 and 030 were added: "you must course correct your plan over cricket ... you
may create it as spec 31. include printable cricket sheets in plan too"

## Update 2026-12-22: register the teams first, then score a trial match ball by ball

**Input**: owner, 2026-12-22: "first of all I still dont know how to register teams. importing team list is good way
to register teams. I can manually create teams too ... issue comes later where we need to add players ... tomorrow I
want to do a trail with teams with ball by ball score tracking ... payment reciept will be taken from team not
individual players ... we may use the same for vollyball in our next spec so you may keep that in mind".

What this changes:

- **Order of work**: (0) register every team and add players later, (B) ball by ball for a trial match on
  23 December, (E) one fee per team (rule changed later, see decision 7), then the rest (A's knockout decision, C, D).
- **The owner's half-done sheet was tried on a copy of the site (nothing stored)**: 62 rows, 14 teams (4 with full
  squads, 10 with the captain only), every player a member card. Into a group made from the standard building blocks
  ("Men Team") it imports as is. Into the live site's plain group "Team Event" it stopped with "group does not exist
  yet": the import matched on Play Format, Group and Age Tier, not on the game's only team group.
- **Decision 7, changed later on 2026-12-22**: the fee is **100 rupees for each player**, not one fee per team, and is
  paid in cash at the venue (see [spec 032](../032-registration-payment-readiness/spec.md)). Part E was built before the
  change; it stays as an option that is off.
- **Team games share one pipeline**: register (import or by hand), team page and squad, playing XI, a fee per player,
  and a scoring screen chosen by the game's result style. Cricket is the first scoring screen; volleyball (sets and
  points) is the next spec and reuses everything except scoring.

### User Story 0 - Register the teams, add players later (Priority: P1, before the trial)

An Organizer imports the team list (or adds teams by hand), then adds players to each team over the following days,
some at the ground. Every player becomes a card, so they can be picked for a playing XI.

**Acceptance Scenarios**:

1. **Given** a game with one team group (whatever its name), **When** the sheet's rows say Play Format "Team", **Then**
   the rows go into that group with a warning naming it, instead of stopping.
2. **Given** the preview, **When** one name is in two teams of the same game, or a team has fewer players than a side,
   **Then** each is a warning on the row ("also in …", "has 1 of 11 players; players can be added later").
3. **Given** imported teams with no team page, **When** the Organizer opens the group's team entries, **Then** a card
   says how many teams have no team page and makes them with one tap (team game named like the activity chosen
   for them); a team page of the same name in that game is reused; name-only players get cards; the captain gets the
   game's captain role.
4. **Given** an entered team, **When** the Organizer (or the team's manager while entries are open) types a new name
   and taps "Add player", **Then** a card is made, the player joins the team's squad and this entry, and can be
   picked for the XI; a person already in another team of the game is refused with that team's name.
5. **Given** a team made by hand on the Teams page, **Then** entering it in the group works as today (spec 017).

### Requirements added

- **FR-014**: The import MUST put team rows into a game's only group of that kind when no group matches the
  building blocks, with a warning, and MUST warn about a name in two teams of one game and a team shorter than a side.
- **FR-015**: Organizers MUST be able to give every imported team entry of a group a team page in one step, without
  losing players, captains or entries; doing it twice changes nothing.
- **FR-016**: Organizers and team managers MUST be able to add a player to an entered team by name or card; the
  same checks as entering a team apply (squad maximum, one team per game, the event's game limit).
- **FR-017**: Ball by ball MUST work offline on one phone for a whole match, keep every ball once, and let the
  Scorer undo, end an innings, and finish the match; the server MUST work out the card and result from the balls the
  same way the phone does.
- **FR-018** (changed 2026-12-22): Team games MUST charge the fee **for each player**. The captain MAY pay for the whole
  team with one invoice that lists every player. One fee per team stays available as an option, off by default.
- **FR-019**: The team pipeline (registration, team page, squad, XI, fees) MUST NOT depend on cricket, so the
  next team game only adds its own scoring screen.

## Why

Cricket is the one game the community wants to follow ball by ball. Today the site has teams, squads, a playing XI
(spec 017) and full scorecards (spec 018), but a Scorer types each innings' totals or fills the card afterwards; nobody
can follow a match ball by ball. The cricket entries also arrive in an unusual shape: most teams are known only by
name and a captain's contact, a few have full squads, and players will be named late or only at the ground.

Specs 028 (per-game fees, printable lists, per-activity deadlines), 029 (verified payment receipts) and 030 (printable
paperwork pack, offline event day) are planned but not built. This spec builds on them where they touch cricket, and
does not repeat them (see "How this fits specs 028, 029 and 030").

A check of the site and the code (2026-12-21, `main` at `e0b2a00`) found these problems. Three of them stop the
event working; the rest make it harder than it should be.

### Problems found

**Stops the event**

1. **A tied knockout match can't be finished.** A knockout match must have a winner before it can be saved as
   finished, and cricket allows only two innings, so there is no super over. The Scorer is stuck and the next round
   never fills. The same happens for "no result" (rain, bad light) in a knockout.
2. **No ball-by-ball scoring.** Live scores are typed as runs, wickets and overs; the full card is filled after the
   innings. Ball-by-ball is written as out of scope in `docs/00-vision.md`, `docs/03-games-and-events-modules.md` and
   spec 018.
3. **Players added by name only can't play.** When an Organizer adds a player to an entry by typing a name, the site
   keeps only the name (no member card). The playing XI picker only offers players with a card, so that player can't
   be picked, bat or bowl.

**Makes it harder**

4. **Imported teams aren't lasting teams.** The Excel import makes a team for this event only. A team manager can't
   edit it, the "change the entry's squad" screen refuses it, and it has no team page. Organizers can still edit it.
5. **No squad rules on the cricket group.** The live "Team Event" group has no squad maximum and no "players per
   side", so the playing XI has no upper limit when the team came from the import.
6. **Teams with only a captain.** Ten of the fourteen teams in the owner's sheet have one row (the captain). The import
   accepts this, but nothing reminds anyone to complete the squads, and there is no quick "add player" on the match
   day.
7. **A team with no name for its contact** (only a phone number) can't be imported; the sheet leaves it out.
8. **The same player in two teams** of the same group is not caught by the import (the sheet's own review notes list
   one such case).
9. **Group name in the sheet** is "Men Team"; the live group is "Team Event". The import may not match it.
10. **Time on the ground.** About 15 teams in a knockout is 14 matches (15 with a 3rd-place match). At 10 overs a side
    (the current setting) a match takes about 80 to 90 minutes, so about 20 hours of cricket on one ground. Two days
    are not enough unless there are two grounds or fewer overs.
11. **The public match page doesn't update by itself.** It refreshes at most every 30 seconds on reload; only the
    small live banner on the event page polls (every 20 seconds).
12. **Home server drops offline.** Scoring on the phone works offline (outbox), but viewers see nothing new until the
    server is back, and a Scorer who never opened the page before the outage can't open it at all.
13. **One Scorer per match** already works (take and take over). Two phones scoring the same match at once would
    disagree; the rule needs to hold for balls too.
14. **Cricket counts toward the two-sports limit** for each player (the limit counts team players). A player in cricket
    and two other sports is over the limit.
15. **No one has scored a full 10-over innings on a phone yet** (spec 018 T012 is open).
16. **Hindi** is complete for today's cricket screens; every new screen here needs it too.
17. **No cricket paper sheets.** Nothing prints today. Spec 030 plans one summary cricket card per match (batting,
    bowling and overs boxes); a ball-by-ball game needs an over-by-over grid, a team sheet for the toss and playing XI,
    and a squad form for teams that are only a name.

### How this fits specs 028, 029 and 030

- **Spec 030 (paperwork pack)**: cricket's printable sheets live in its **Print Paperwork Pack** hub, not on a separate
  page. This spec adds the cricket documents (US5) and replaces 030's summary cricket card with them. If the hub is not
  built yet when cricket's sheets are needed, the cricket sheets come first with the hub's shared print layout, and
  the hub picks them up.
- **Spec 028 (per-game fees, lists, deadlines, cap flag)**:
  - Fees are tracked per player per game. A cricket player added to a squad later, or at the ground, gets their own
    fee line like any other entry. Cricket is charged per player (plan, decision 7).
  - 028's per-activity closing date lets cricket squads stay open after other games close.
  - 028's "Counts toward participation cap" flag answers problem 14 as a setting.
  - 028's public verification list and staff check-in sheet must list each team's players under the team, not just the
    team name (FR-013).
- **Spec 029 (verified receipts)**: one receipt can cover several people. A captain paying for the whole team is the
  same flow with the team's players ticked; nothing cricket-only is needed beyond FR-013.
- **Order and numbering**: this spec's migration and offline-store version follow whatever is on `main` when it is
  built (see plan, "Build order").

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Score a match ball by ball (Priority: P1)

At the ground, the match's Scorer opens the match on a cheap phone, records the toss, picks the two openers and the
first bowler, and taps one button per ball: **0, 1, 2, 3, 4, 6, Wide, No-ball, Bye, Leg-bye, Wicket**. Wides and
no-balls take the extra runs (for example a wide that goes for 4); a no-ball can also carry runs off the bat. The
striker changes ends by itself on odd runs and at the end of the over, and the Scorer can swap them by hand. At the
end of each over the site asks for the next bowler and won't allow the same bowler two overs running. A wicket asks
how out (bowled, caught, LBW, run out, stumped, hit wicket, retired hurt, retired out), the fielder where it applies,
which batter is out (for a run out), and the new batter.

**Why this priority**: it is what the owner asked for, and everything else (live view, scorecard, stats) is built from
the balls.

**Independent Test**: score a scripted 10-over innings of 64 deliveries (including 3 wides, 1 no-ball off which 4 runs
are hit, 2 byes, 3 wickets of different kinds and a run out of the non-striker) on a 360 px phone: the innings total,
wickets, overs, every batter's and bowler's figures and the fall of wickets equal a hand count.

**Acceptance Scenarios**:

1. **Given** no network, **When** the Scorer records balls, **Then** each ball is saved on the phone at once and sent
   when the network returns, in order, with nothing lost or doubled.
2. **Given** a wrong tap, **When** the Scorer taps **Undo**, **Then** the last ball is removed (Undo can go back over the
   end of an over and over a wicket), and the batters, bowler and score go back to how they were.
3. **Given** a ball recorded wrongly earlier in the innings, **When** the Scorer opens the ball list and changes it,
   **Then** the score, figures and fall of wickets are worked out again.
4. **Given** the batting side's last batter is out (all out) or the overs are done, **Then** the innings ends and the
   site asks to start the second innings, showing the target.
5. **Given** the chasing side passes the target, **Then** the match ends with the result line (spec 018) and the
   knockout winner moves on.
6. **Given** a second phone opens the same match while the first is scoring, **Then** it can watch, or **Take over**
   (spec 018), and the first phone is told it was taken over; balls it records after that are kept aside and shown,
   not added.

### User Story 2 - Squads that are only names today (Priority: P1)

Most teams are known only by name and captain. The Organizer imports the sheet as it is, then completes squads as
names arrive, and at the toss the Scorer picks the playing XI from the squad. A player who isn't in the squad yet can
be added there and then by name (a card is made for them, spec 010, and can be claimed later). The XI may start with
only the players known at the toss; a new batter or bowler can be added from the squad, or by name, when they first
bat or bowl.

**Independent Test**: import a team with only its captain; on the match day add 10 players by name at the ground with
no network; pick them, score the innings, and sync: the scorecard shows all 11 by name and each has a card.

**Acceptance Scenarios**:

1. **Given** an Organizer adds a player to any team entry by name, **Then** a card is made, so the player can be picked
   (fixes problem 3).
2. **Given** a squad already has the group's maximum, **Then** a new name is refused with the limit in the message.
3. **Given** the same person is in two teams of the same group, **Then** the import preview and the "add player"
   screen show the other team's name and ask before going on (fixes problem 8).
4. **Given** a team has fewer than the players per side, **Then** it can still play; it is all out when one batter is
   left (spec 018 edge case).
5. **Given** fees are on for cricket (spec 028), **When** a player is added to a squad, **Then** they get their own
   unpaid fee line, visible to staff only.

### User Story 3 - Follow the match live (Priority: P1)

Anyone opens the match page on their phone: the score, overs, run rate, the target and "needs N runs from M balls",
the two batters with runs and balls, the bowler's figures, this over ball by ball, and the last few overs. The page
updates by itself every 10 to 15 seconds while the match is live, using a tiny "unchanged" reply when nothing moved,
and stops checking when the phone screen is off. The event page's live banner and the live hub show the same short
score.

**Independent Test**: on a slow phone network, a ball recorded on the Scorer's phone shows on a viewer's phone within
20 seconds; with nothing happening, each check downloads less than 1 KB.

**Acceptance Scenarios**:

1. **Given** the server can't be reached, **Then** the viewer sees the last score with "last updated N minutes ago".
2. **Given** the match ends, **Then** the page shows the full scorecard (spec 018) with the result, and stops checking.

### User Story 4 - Ties and unfinished matches in a knockout (Priority: P1)

A tied knockout match goes to a **super over**, scored ball by ball like any innings (one over a side, two wickets
end it). If the super over is tied too, or a match can't be finished (rain, light, time), the Organizer records who
goes through and why (for example "won the bowl-out" or "toss"), and the knockout moves on.

**Independent Test**: a knockout semi-final ends level; a super over is played and decides it; the winner appears in
the final. A second semi-final is stopped by rain; the Organizer records the team that goes through with a reason; the
final shows both teams.

### User Story 5 - Printable cricket sheets for a day without the server (Priority: P1)

From spec 030's **Print Paperwork Pack** (cricket section), an Organizer or the cricket Scorer prints, in English,
Hindi or both, on A4 with clean page breaks and no private details:

1. **Cricket fixtures sheet**: the knockout draw with match numbers, ground, planned start time, overs per side, BYEs,
   and boxes for the toss, result and margin (spec 030's bracket sheet with cricket columns added).
2. **Team sheet per match** (one per side): the squad with tick boxes for the playing XI, batting order, captain and
   wicket-keeper marks, blank lines to write in players added at the ground, the toss box and the captain's
   signature.
3. **Ball-by-ball innings scoresheet** (one per innings, two per match): an over grid with a box for every ball and
   room for extras, a column per over for the bowler, the running total at each over's end, the batting card (how
   out, bowler, runs, balls, 4s, 6s), the bowling card, extras and fall of wickets, the target and "needs" boxes, and
   the Scorer's and umpires' signatures. Overs follow the match setting (6, 8 or 10), with spare rows for wides and
   no-balls.
4. **Super over sheet**: one over a side, two wickets, the same grid.
5. **Squad form** for a team that is only a name: blank numbered lines (up to the squad maximum) for players' names
   and village, filled in by the captain and typed in later.

Each sheet can be printed filled from the site's data (teams, squads, draw) or blank in any number. Before the event
each Scorer also opens their matches once with **Make Available Offline**. If the server or a phone fails, scoring
carries on on the sheets; afterwards the Scorer types the rest in (ball by ball, or Quick result or a full card,
spec 018), and balls already sent stay.

**Independent Test**: for a drawn cricket group of 15 teams, print the fixtures sheet, both team sheets and both
innings scoresheets for one match, a super over sheet and three blank squad forms, in Hindi and in EN + HI: every page
fits A4 portrait without cut-off text, the over grid has the match's overs, and no phone number, birth date, father's
or husband's name, note or fee status appears anywhere.

### Edge Cases

- A wide or no-ball isn't a legal ball: the over has six legal balls. A bye or leg-bye off a no-ball counts as no-ball
  extras.
- Retired hurt: the batter can come back later in the innings; not out for averages.
- A run out off a wide or no-ball is allowed; a batter can't be bowled, LBW or stumped off a no-ball.
- A bowler who can't finish an over: another bowler finishes it; the over is shared on the card.
- Penalty runs (5) can be given to either side.
- Reduced overs and a revised target (spec 018) can be set during a match; no automatic DLS.
- A match scored partly ball by ball and then finished on paper: the card can be completed by hand; the balls stay.
- "Free hit" after a no-ball is off by default (a group setting can turn it on later).
- A team that grows past the squad maximum on paper: the site refuses the extra name when typed in, with the limit.

## Requirements *(mandatory)*

- **FR-001**: The site MUST record cricket ball by ball: striker, non-striker, bowler, runs off the bat, extras (wide,
  no-ball, bye, leg-bye, penalty) with their runs, and a wicket with how out, who is out and the fielder.
- **FR-002**: Balls MUST be saved on the phone first and synced one by one in order; undo and changes MUST sync too.
  Only the match's current Scorer (spec 018 take / take over) may add or change balls.
- **FR-003**: The innings totals, batting and bowling cards, extras, fall of wickets and the result MUST be worked out
  from the balls, the same way on the phone and on the server, and fill the spec 018 scorecard so the public card,
  points table, player figures and awards keep working unchanged.
- **FR-004**: A super over MUST be playable for a tie, and an Organizer MUST be able to record who goes through, with a
  reason, when a knockout match is tied after the super over or can't be finished.
- **FR-005**: Adding a player to a team entry by name MUST make a card for them (never a bare name), offline too, so
  they can be picked; the group's squad maximum applies.
- **FR-006**: The playing XI MUST be allowed to start incomplete and grow during the match; the group's players per
  side is the upper limit.
- **FR-007**: The import preview MUST warn about one person in two teams of the same group and about teams with fewer
  players than the players per side, and MUST say clearly when a team row has no player name.
- **FR-008**: The public match page MUST update by itself while live (at most every 10 to 15 seconds, small replies
  when nothing changed, no checks while the screen is off) and show public data only (constitution II).
- **FR-009**: Every new screen, sheet and message MUST be in English and Hindi (constitution V), with buttons of at
  least 48 px and a scoring screen usable with one thumb on a 360 px phone.
- **FR-010**: Quick result and the hand-filled card (spec 018) MUST stay available as the fallback.
- **FR-011**: Spec 030's Paperwork Pack MUST offer the five cricket documents of US5 for cricket activities (filled or
  blank, EN / HI / EN + HI, A4, zero private data), printable by the event's Organizers and the cricket Scorers.
- **FR-012**: Players added to a cricket squad after entry MUST be handled by spec 028's per-game fee tracking like any
  other entry: each player owes the fee.
- **FR-013**: Spec 028's public verification list and staff check-in sheet, and spec 029's receipt picker, MUST show a
  team entry's players under the team name, so each player can be checked and paid for.

### Key Entities

- **CricketBall** (new): match, innings (1 to 4; 3 and 4 are the super over), sequence, striker, non-striker, bowler,
  runs off the bat, extra kind and extra runs, wicket kind, player out, fielder (or a fielder's name), voided, who
  recorded it and when (phone time), version.
- **Match.score_payload** (exists): gains a `live` block (striker, non-striker, bowler, this over, recent balls, run rate,
  target, need) and, for the super over, innings 3 and 4. `decided_by` and `decided_reason` record an Organizer's
  decision in a knockout.
- **MatchLineup** (exists): may hold fewer players than the players per side and grow during the match.
- **TeamMember** (exists): new names always get a member card.
- **Paperwork Pack cricket documents** (spec 030 payload): fixtures with ground, time and overs; per-side squads (names
  and village only); overs per side; blank counts.

## Success Criteria *(mandatory)*

- **SC-001**: A Scorer records a 10-over innings ball by ball on a cheap phone with no more than one tap per dot ball
  and three taps for a wicket with a fielder, and finishes the innings within 2 minutes of the last ball.
- **SC-002**: The scorecard made from the balls equals a hand count in tests over a scripted sample match (all extras,
  every way out, a run out off a wide, a bowler finishing another's over, a super over).
- **SC-003**: A ball recorded offline and synced later is kept exactly, once (sync tests), and undo synced after a
  network gap leaves no ghost balls.
- **SC-004**: A viewer sees a new ball within 20 seconds on a slow network; a check with nothing new costs under 1 KB.
- **SC-005**: A full rehearsal match (two teams, two phones, network switched off for 3 overs) is scored before
  1 January 2027 with no lost ball.
- **SC-006**: The whole cricket paper set for the event (fixtures, two team sheets and two innings scoresheets per
  match, five super over sheets, blank squad forms) is printed from the Paperwork Pack in under 5 minutes, and one
  innings is scored on paper and typed in afterwards with the same totals.

## Assumptions

- Specs 017 (teams, playing XI) and 018 (scorecard, one Scorer at a time, result) are built; this spec adds to them.
- Spec 030 provides the Paperwork Pack hub and the shared A4 print layout; spec 028 provides per-game fee lines, the
  per-activity deadline and the cap flag. Where they are not built yet, this spec says what waits (plan, "Build order").
- Cricket is the only game scored ball by ball; other games keep their current scoring.
- The overs per side, the number of grounds, who scores and how cricket fees are charged are the owner's to decide
  (see plan, decisions).
- Making imported teams into lasting teams (team pages, team managers) waits until after the event.
