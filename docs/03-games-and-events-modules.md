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
   - Scorers or Organizers create matches on the fly by picking any two registered participants/teams (or any two members in Casual mode), tagging a round label (e.g., *Round 1*, *Semi-Final*, *Final*, *Friendly*), and recording the score.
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
