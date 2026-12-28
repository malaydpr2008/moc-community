# 03 — Modular Games & Cultural Events Design

The platform uses a **Template-Driven Module System** so core games and cultural events get rich, tailored interfaces while Admins can create brand-new games or cultural activities directly from the UI without code deployments.

---

## Part A: Game Scoring Templates

### 1. `SETS_POINTS` — Carrom, Badminton, Table Tennis (and future set/point sports)

Used for head-to-head Singles or Doubles matches decided by sets, games, or boards.

**Template Config (`template_config`):**
```json
{
  "unit_label": "Set",
  "best_of": 3,
  "points_to_win": 21,
  "allow_doubles": true,
  "track_queen": false
}
```
- **Badminton Preset:** `unit_label: "Set"`, `best_of: 3`, `points_to_win: 21`, `allow_doubles: true`.
- **Table Tennis Preset:** `unit_label: "Game"`, `best_of: 5`, `points_to_win: 11`, `allow_doubles: true`.
- **Carrom Preset:** `unit_label: "Board"`, `best_of: 3` (or target 25 points), `points_to_win: 25`, `allow_doubles: true`, `track_queen: true`.

**Match `score_payload`:**
```json
{
  "sets": [
    { "a": 21, "b": 18 },
    { "a": 19, "b": 21 },
    { "a": 21, "b": 15 }
  ],
  "sets_won_a": 2,
  "sets_won_b": 1,
  "summary": "2–1 (21-18, 19-21, 21-15)"
}
```

---

### 2. `WIN_DRAW_LOSS` — Chess (and board/strategy games)

Used for matches with Win, Loss, or Draw outcomes.

**Template Config:**
```json
{
  "allow_draw": true,
  "points_win": 1.0,
  "points_draw": 0.5,
  "points_loss": 0.0,
  "default_time_control": "10+5"
}
```

**Match `score_payload`:**
```json
{
  "result": "1-0",
  "white_side": "A",
  "time_control": "10+5",
  "termination": "Checkmate",
  "summary": "1–0 (Checkmate)"
}
```

---

### 3. `CRICKET_INNINGS` — Cricket

Designed for fast, practical community cricket recording without the overhead of live ball-by-ball entry.

**Template Config:**
```json
{
  "overs_per_side": 10,
  "players_per_team": 11
}
```

**Match `score_payload`:**
```json
{
  "toss_winner": "A",
  "toss_decision": "BAT",
  "innings": [
    { "side": "A", "runs": 112, "wickets": 6, "overs": "10.0" },
    { "side": "B", "runs": 98, "wickets": 8, "overs": "10.0" }
  ],
  "result_text": "Team Alpha won by 14 runs",
  "player_of_the_match_member_id": "uuid-here",
  "top_performers": [
    { "member_id": "uuid-1", "note": "42 (24)" },
    { "member_id": "uuid-2", "note": "3/18 (2.0)" }
  ]
}
```

---

### 4. `GENERIC_SCORE` — Admin-Extensible Template for Future Games

Allows Admins to add any new game (e.g., *Volleyball*, *Tug of War*, *Ludo*, *100m Race*, *Quiz*) directly in the Admin UI.

**Template Config:**
```json
{
  "score_unit": "Points",
  "higher_is_better": true,
  "allow_draw": true
}
```

**Match `score_payload`:**
```json
{
  "score_a": 45,
  "score_b": 38,
  "summary": "45 – 38 Points"
}
```

---

## Part B: Tournament Fixtures & Brackets (Hybrid)

Each `EventCategory` supports three formats:

1. **`MANUAL` (Default / Casual-Friendly):**
   - Organizers create matches on the fly by picking any two registered participants/teams (or any two members in Casual mode), tagging a round label (e.g., *Round 1*, *Semi-Final*, *Final*, *Friendly*), and recording the score.
2. **`KNOCKOUT` (Auto-Generated Bracket):**
   - Admin clicks **Generate Knockout Bracket** from checked-in/registered entries (supports random draw or seeded order; automatically inserts `BYE` slots when participant count is not a power of 2).
   - Completing a match automatically populates the winner into `next_match_id`.
   - Desktop web displays a full horizontal bracket tree; mobile PWA displays a swipeable round-by-round accordion/tab view.
3. **`ROUND_ROBIN` (League / Points Table):**
   - Admin clicks **Generate Round-Robin Schedule** to create all pairings.
   - Standings table auto-calculates Played, Won, Drawn, Lost, Points, and Score Difference (e.g., Set Difference or Net Run Rate / Runs Difference).

---

## Part C: Cultural & Non-Game Event Templates

### 1. `JUDGE_RUBRIC` — Singing, Poetry, Speech, Dance, Debate, etc.

> Since 2026-12-24 ([0024](adr/0024-volunteers-score-admins-start.md)) nobody gives marks on the site. The style means "on stage, one after the
> other": the scorer marks who is on stage now. The criteria below stay in the data and do nothing. The workflow below is history.

**Template Config (`template_config`):**
```json
{
  "criteria": [
    { "key": "sur_pitch", "label": "Sur / Pitch", "max_score": 10, "weight": 1.0 },
    { "key": "taal_rhythm", "label": "Taal / Rhythm", "max_score": 10, "weight": 1.0 },
    { "key": "expression", "label": "Expression & Stage Presence", "max_score": 10, "weight": 1.0 }
  ],
  "show_individual_judge_scores_publicly": false
}
```

**Starter Presets (Editable by Admins):**
- **Singing:** Sur/Pitch (10), Taal/Rhythm (10), Expression & Confidence (10)
- **Poetry:** Content & Originality (10), Delivery & Voice Modulation (10), Expression (10)
- **Speech:** Content & Structure (10), Clarity & Delivery (10), Stage Presence & Time Adherence (10)
- **Custom Cultural Event:** Admin defines any number of criteria and max scores.

**Workflow:**
1. Organizer finalizes participant performance order (`order_number`) and optional topic/song title.
2. Assigned Judges open the event on their phone or laptop (works offline!) and enter scores per criterion for each performer.
3. Once synced, the server averages (or sums) submitted Judge scores to compute `computed_total_score` and suggests rankings (1st, 2nd, 3rd).
4. Organizer reviews ties (if any) and publishes final winners & special mentions.

### 2. `PARTICIPATION` — Non-Scored / Showcase Events

For open-mic sessions, felicitation ceremonies, workshops, or friendly cultural showcases where numeric judging is not needed:
- Tracks registered participants/groups, performance order, topic/title, attendance check-in, and optional appreciation/award labels (e.g., *Special Appreciation*, *Crowd Favorite*).

## Part D: The activity library (planned, spec 011)

The presets in Parts A and C stop being code (`MODULE_PRESETS`, `LOCAL_GAME_PRESETS`) and become the **activity
library**: rows an Admin adds, renames, switches off or deletes from **Settings → Activities**, each with a result
style (one of the templates above, shown with a plain name), default rules, entry kind and icon. A starter list is a
data file loaded once. Adding an activity to an event copies its rules, so later changes never alter past events.
Groups (age range, gender) and event types are library data too. A CI test checks that the code names no game.

## Part E: Bracket templates and the draw (planned, spec 012)

Part B's automatic knockout and league stay, as "Fill all by seeding and lock". Bracket **templates** become data:
knockout (with or without a 3rd-place match), league, and groups-then-knockout, with places, groups, how many go
through, crossover order and round names in English and Hindi. An Organizer chooses a template for a group, places
entries into slots by tapping (or fills the rest by seeding or by drawing lots, recorded), and locks the draw; locking
creates the matches and advances BYEs with today's `Match` links. After a match starts, only unplayed matches can
change, and every change is in the history.

## Part F: Teams, cricket scorecards and player records (planned, specs 016–018)

- **Teams (017)**: teams last across events with a squad, team roles (captain, vice-captain, wicket-keeper; a list per
  game) and a **team manager**. An entry copies the squad at entry time; each match records each side's playing lineup
  (batting order for cricket), editable offline.
- **Cricket scorecards (018)**: `CRICKET_INNINGS` gains full cards per innings: batting (runs, balls, 4s, 6s, how out,
  bowler, fielder), bowling (overs, maidens, runs, wickets, wides, no-balls), extras and fall of wickets, checked
  against the innings total; the result is derived; league tables add net run rate. The totals-only entry above stays
  as "Quick result" (counts for results, not for player figures).
- **Ball by ball (031)**: a Scorer can score `CRICKET_INNINGS` ball by ball on a phone, offline first. The balls are a
  list in `score_payload` (`balls`, `ball_setup`) and are replayed into the 018 cards and a `live` block (target,
  need, balls left, batters, bowler, this over); a tied knockout goes to a super over (innings 3 and 4), and only an
  Organizer can decide what is still undecided (`decided_by`: bowl-out, toss or Organizer). Match lists leave the
  balls out (`balls_omitted`); the public `GET /matches/<id>/live/?v=` gives the live score every 12 s. Innings
  game sheets are on the page "Papers" (081).
  Match-day steps: `docs/runbooks/cricket-scoring.md`.
- **Player records and rankings (016)**: every player's record per game (played, won, drawn, lost, medals, ranking,
  and the result style's own numbers; cricket figures from 018), rankings with points rules per activity, friendly
  games confirmed by both players, and "Fill by ranking" in draws.
