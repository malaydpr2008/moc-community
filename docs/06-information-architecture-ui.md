# 06 — Information Architecture & Web + Mobile PWA UI

> **Changed on 2026-12-24:** the site works online only ([ADR 0022](adr/0022-online-only.md)). Where this page says that something is saved
> on the phone first, works offline or is sent later, that is no longer so.

A single responsive Next.js application at `community.malayonlineclasses.in` serves **both** full desktop/laptop web views and an installable mobile-first PWA.

---

## 1. Responsive Web vs. Mobile PWA Experience

| Aspect | Desktop / Laptop Web View (`≥ 1024px`) | Mobile Web & Installed PWA (`< 768px`) |
|---|---|---|
| **Navigation** | Top horizontal header bar + persistent left sidebar in the workspace | Compact top bar (Title + Sync Pill + Language Toggle) + sticky bottom tab bar (Home, Events, Score, Directory, Profile) |
| **Brackets & Standings** | Full horizontal visual Knockout bracket tree + wide multi-column Round-Robin & Cricket tables | Swipeable round-by-round tabs (Round 1 → QF → SF → Final) + stacked match cards |
| **Scoring** | Side-by-side match list + score editor panel | Focused full-screen touch-friendly scorecard (large `+` / `-` buttons for sets/points) |
| **Admin & Conflict Review** | Wide data tables, side-by-side JSON/field diff viewer for `SyncConflict` resolution, bulk bracket generator | Quick status cards, walk-in registration, and basic conflict approval |
| **Installability** | Standard web app (also installable as desktop PWA if desired) | Web App Manifest (`display: standalone`), home-screen icon, subtle "Install App" banner |

---

## 2. Bilingual Routing (`en` / `hi`)

Follows the exact locale pattern of `malay-online-classes`:
- Default English routes: `/`, `/events`, `/events/[slug]`, `/casual`, `/directory`, `/me`, `/work`
- Hindi routes: `/hi`, `/hi/events`, `/hi/events/[slug]`, etc.
- All UI labels, navigation, templates, and buttons are translated in `messages/en.json` and `messages/hi.json`. User-entered content (member names, festival titles, remarks) renders as typed.

---

## 3. Sitemap & Route Structure

### Public Showcase (No Login Required)
- `/` — **Community Home:** Active/upcoming festivals, latest winners highlight, quick link to Casual Club Leaderboard, "Install App" / "Sign In" CTAs.
- `/events` — **Festivals & Seasons List:** Filter by Live, Upcoming, Completed.
- `/events/[slug]` — **Festival Hub:** Overview, schedule, module cards (Carrom, Chess, Badminton, Table Tennis, Cricket, Singing, Poetry, Speech, etc.).
- `/events/[slug]/[moduleSlug]` — **Module View:** Category tabs → Brackets / Round-Robin Table / Match Results (for Games) OR Performance Lineup & Final Winners (for Cultural Events).
- `/casual` — **Casual Games & Open Club:** Public view of casual matches and all-time friendly leaderboards.

### Authenticated Member Area
- `/auth/login` — **Sign In / Sign Up:** "Continue with Google" + "Continue with email", both through the shared Malay Online Classes account (spec 007).
- `/me` — **My Profile & Participation:** Edit profile (Name, Phone, Photo, DOB/Age Group, Gender, Address, Work/Occupation, Skills, Directory Opt-In), claim Guest profile code, view my registrations & past results.
- `/directory` — **Community Directory:** Searchable list of members who opted into the directory (Name, Photo, Skills, Work, Phone).
- `/casual/new` — **Log Casual Match:** Quick offline-capable form for members to record a friendly Carrom, Chess, Badminton, TT, or Cricket match.

### Workspace of admins and scorers (`/work`)
- `/work` — **My Assignments & Sync Center:** Assigned games/events, offline cache toggle ("Download for Offline"), Sync Outbox status & manual "Sync Now" button.
- `/work/score/[matchId]` — **Offline-Capable Game Scorer:** Adapts automatically to `SETS_POINTS`, `WIN_DRAW_LOSS`, `CRICKET_INNINGS`, or `GENERIC_SCORE`.
- `/work/events/[slug]/stage/[categoryId]` — **Who is on stage:** the scorer of a stage programme or an admin starts it, taps who is on stage, and ends it (062). It replaced the pages for marks and for the order.
- `/work/festivals` — **Admin Festival & Module Builder:** Create festivals, add/configure game or cultural modules (including custom new games), manage categories, generate Knockout/Round-Robin brackets.
- `/work/members` — **Admin Member & Guest Manager:** View all members (including private fields), create Guest/Offline profiles, generate/merge claim codes.
- `/work/conflicts` — **Admin Sync Conflict Review Log:** Side-by-side comparison and resolution of offline edit conflicts.

---

## 4. Offline Status UX (Persistent Across Web & Mobile)

A compact status indicator in the top bar communicates sync state at all times:
- **Green dot — Synced:** Online, 0 pending mutations.
- **Amber dot — Pending (N):** Online or Offline, `N` local edits waiting in `sync_outbox`; tapping opens the Sync Drawer with a **"Sync Now"** button and list of queued items.
- **Gray dot — Offline Mode:** Device has no internet; reassures the user that viewing cached events and saving scores/judging still works normally.
- **Red badge (Admins only):** Unresolved `SyncConflict` count awaiting Admin review.

---

## 5. Planned site map (plan 10, specs 010–015)

| Address | Who | What | Spec |
|---|---|---|---|
| `/` | Everyone | Home: Now / Next card, quick buttons, latest winners, news feed, photos, upcoming events. On the days of the current event, or when an Admin chooses it, its coverage: scores, photos, winners, results, news | 015, 075 |
| `/events/[slug]/photos` | Everyone | Behind the QR code of the event: choose a participant of a stage programme | 064 |
| `/events/[slug]/photos/[photo]`, `/events/[slug]/winners/[group]` | Everyone who got the link | One photo of a participant, or the winners of one group, and below it the event goes on | 075 |
| `/events/[slug]/people/[number]` | Everyone | One participant: photos, games and times. Adding photos needs a sign-in | 038, 064 |
| `/work/events/[slug]/photos`, `/work/events/[slug]/print-photo-code` | Admins, event admins | Reported photos, switches for adding, and the QR code to print | 064 |
| `/work/events/[slug]/front-photos` | Admins, event admins, journalists | Choose photos of participants for the front page | 075 |
| `/events/[slug]/news`, `/events/[slug]/news/[id]` | Everyone (the photo too, unless it is kept for members) | News of an event by day, kind and game; one story with its photos, the facts of now and Share | 013, 080 |
| `/events` | Everyone | Now / Upcoming / Past | 011 |
| `/events/[slug]` | Everyone | Overview, Schedule, Draws and results, Winners, Photos, News (tabs shown only with content) | 011 |
| `/events/[slug]/{schedule,draws,results,winners,photos,news,info}` | Everyone | The event mini-site's sub-pages (each hidden when empty); the Overview is the live hub during the event | 015, 019 |
| `/events/[slug]/tv` | Organizers (opens full screen) | TV mode for the venue | 019 |
| `/events/[slug]/activities/[activity]` | Everyone | An activity's draws and results (was `/events/[slug]/[moduleSlug]`) | 015 |
| `/winners` | Everyone | Winners by event, year, activity, group (linked from Events) | 011 |
| `/stats`, `/stats/[game]`, `/stats/log` | Everyone (logging: members) | Stats & rankings per game (was `/casual`) | 015, 016 |
| `/stats/players/[id]` | Everyone (hidden stats: members) | A player's record per game, medals, ranking, cricket figures | 016, 018 |
| `/teams`, `/teams/[slug]` | Everyone | Teams: squad, manager, results, titles | 017 |
| `/work/teams/[slug]` | Team managers | Squad, team roles, entries, playing lineups | 017 |
| `/events/[slug]/matches/[id]` | Everyone | One match with its score, the full scorecard with a tap, and below it the event goes on | 018, 074, 075 |
| `/gallery`, `/gallery/[slug]` | Everyone (members-only albums need sign-in) | Albums and photos | 014 |
| `/about` | Everyone | About the samaj, contact, address | 015 |
| `/whatsapp` | Everyone | The WhatsApp channel and the group for everybody, to join and to pass on | 053 |
| `/work/events/[slug]/print-whatsapp` | Admins, event admins | A sheet to hang up, with the codes of both | 053 |
| `/members` (was `/directory`) | Members | Find samaj people (opt-in; search by name, village, city) | 015 |
| `/work/members`, `/work/members/import` | Member managers | Member register, Excel import, families | 010 |
| `/work/people` | Admins | People and roles | 010 |
| `/work/events/new`, `/work/events/[slug]` | Organizers | New event helper, event dashboard (replaces `/work/festivals`) | 011 |
| `/work/events/[slug]/control` | Admins, event admins, helpers | Everything during the event: matches, what needs an answer, a message to everybody | 046, 060 |
| `/work/events/[slug]/roles` | Admins, event admins | Give and take roles, answer volunteers (replaces `/volunteers` and `/admins`) | 060 |
| `/work/events/[slug]/draw/[group]` | Organizers | Make the draw (template, placing, lots, lock) | 012 |
| `/work/events/[slug]/news`, `/work/events/[slug]/news/new` | Admins, event admins, journalists | News to look at; write news from ready stories. A match, winners and a photo of a participant have a way there | 013, 080 |
| `/work/news-lines` | Admins | Ready lines for news | 013 |
| `/work/gallery` | Organizers | Manage albums | 014 |
| `/work/settings/front-page` | Admins | When visitors see the coverage: by itself on event days, now, or not at all | 075 |
| `/work/settings/*` | Admins | Site, member details, activities, groups, event types, bracket templates | 010–012, 015 |

**Menu (spec 015, clarified 2026-12-19)**: computer: Home · *current event* · Events · News · Gallery · About, with
Sign in / the member's menu (My profile, My entries, Find samaj people, Workspace for staff, Sign out). Phone bottom
bar: Home · *current event* · Events · Gallery · Me (without a current event: Home · Events · News · Gallery · Me);
☰ holds News, About, Stats & rankings, Find samaj people. The sync badge shows to staff, or when something waits to be sent. Every screen follows the ease rules in [plan 10 § 5](10-community-solution-plan.md).
