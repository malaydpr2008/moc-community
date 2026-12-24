# 10 — The complete community site: plan (specs 010–015)

> **Changed on 2026-12-24:** the site works online only ([ADR 0022](adr/0022-online-only.md)). Where this page says that something is saved
> on the phone first, works offline or is sent later, that is no longer so.

**Status**: Draft, waiting for the owner's yes (2026-12-19). **Updated the same day**: the community site is the
**parent**, each event a **child mini-site**; the layout (spec 015) is designed and built **first** (see § 1a).
**Owner's request (2026-12-19)**: "analyze the site and develop site workflow for a complete community solution. I dont
want to hardcode event naming, games or anything but want to keep things modular. we also need to develop tournament
bracket templates in which we can place players. we want to make our home page a news feed for community and allow
sharing. we can also have gallery. want to design a great looking home page as well as correct site content and
layout. we want all our members to easily access current events, all event info and winners. I have to feed member
data manually this time and i would like to assign roles to people so they can do it. keep things easy since our
members are not a computer geek."

---

## 1. In short (for the owner)

The site becomes the samaj's own place: **news on the home page, events with their draws and winners, a photo
gallery, and a member register** that you and your helpers fill in. Nothing is fixed in the code: event names, games,
age groups, bracket shapes and member details are all added and changed from the site itself. Every screen is made for
people who are not computer people: big buttons, Hindi everywhere, one job per screen, and a WhatsApp share button
wherever something is worth sharing.

It is built in **ten steps** (specs), each one useful on its own and live as soon as it is done:

| # | Spec | What you get | Needs |
|---|---|---|---|
| 1 | [010 Member register and helpers](../specs/010-member-register/spec.md) | Add members with a simple form or from an Excel sheet; your own member details (village, father's name, …); families; give helpers the "Member manager" or "Editor" role; members find their own card when they sign in | — |
| 2 | [011 Activity library and events](../specs/011-activity-library-and-events/spec.md) | Your own list of games and programmes, age and gender groups, event types; a step-by-step "New event" helper; event pages with Now / Upcoming / Past; members join activities themselves; a Winners page | — |
| 3 | [012 Bracket templates](../specs/012-bracket-templates/spec.md) | Ready bracket shapes (knockout of 8, 16 …, league, groups then knockout) that you can copy and change; place players by tapping a slot, or fill by seeding or by drawing lots | 011 |
| 4 | [013 News feed and sharing](../specs/013-news-feed-and-sharing/spec.md) | News posts with photos, announcements pinned on top, automatic posts when an event opens or winners are out; share to WhatsApp with a good preview | 011 for the automatic posts |
| 5 | [014 Gallery](../specs/014-gallery/spec.md) | Albums for each event or occasion; upload many photos from the phone at once; members-only or public albums | — |
| 6 | [015 The community site's layout](../specs/015-community-site-layout/spec.md) | **Built first.** The parent site: event-first menu, the current event in front, a mini-site per event, Events (upcoming, past), Find samaj people, Rankings, About, site settings, correct texts | — |
| 6a | [019 The event page as the live hub](../specs/019-event-live-hub/spec.md) | **Right after 015.** During an event: Live now with live scores, Up next, Just finished, organizer notices, a pro schedule, follow a player or team, opt-in phone alerts, TV mode for the venue, an Info desk; Events page with Live now / Upcoming / Finished, search and filters | 015 |
| 7 | [016 Stats, rankings and player records](../specs/016-stats-and-rankings/spec.md) | A record page for every player (per game: played, won, lost, medals, ranking); rankings per game with your own points rules; friendly games confirmed by both players; game leaders and records; rankings seed draws | 015, 011 (cricket figures: 018) |
| 8 | [017 Teams and team managers](../specs/017-teams-and-team-managers/spec.md) | Teams that last across events, squads, captain / vice-captain / wicket-keeper, a **team manager** role per team, playing XI per match, team pages | 010, 011 |
| 9 | [018 Cricket scorecards](../specs/018-cricket-scorecards/spec.md) | Full batting and bowling cards, results worked out, points table with net run rate, cricket stats and tournament awards | 017 |

**Order** (updated, § 1a): 015 first, then 019 → 010 → 011 → 017 → 012 → 018 → 016 → 013 → 014.

## 1a. The parent site and its events (owner, 2026-12-19, spec 015 clarified)

- The community site is the **parent**: the samaj's news, photos, people and all its events. Each **event** is a
  child with the same blueprint: its own mini-site at `/events/<name>` with Overview, Schedule, Draws, Results,
  Winners, Photos and News.
- During an event, the **event page is the main page** (spec 019): live scores, up next, results, notices, schedule,
  alerts and a TV mode for the venue.
- The **current event** is in front: on the home page and as a menu item with its own name. An Organizer chooses it;
  if none is chosen, the live event, else the next upcoming one. Past and upcoming events are under **Events**.
- **Main menu**: Home · *current event* · Events · News · Gallery · About; Sign in / My profile on the right;
  Workspace only for staff, inside the profile menu; the "Synced" badge only for staff (or when something waits to be
  sent).
- **Directory → "Find samaj people"** (`/members`, signed-in members). **Casual → Stats & rankings** (`/stats`: player
  records, rankings and stats per game; spec 016). **Cricket** gets lasting teams with team managers (017) and full
  scorecards with stats (018). **About** = About the samaj.
- The earlier idea of many portals under a platform is **replaced** by this parent / event structure.

**New order**: **015 site layout** (spec, plan and tasks ready) → 019 → 010 → 011 → 017 → 012 → 018 → 016 → 013 → 014.

## 2. What I found on the live site (2026-12-19)

| Finding | Effect | Fixed by |
|---|---|---|
| The home page says "Annual Sports & Cultural Meet 2026" and lists 8 games; these are texts in the code, not real events (there are 0 events) | Wrong content; changing it needs a programmer | 015 |
| Games (Carrom, Chess, Badminton, Table Tennis, Cricket, Singing, Poetry, Speech) are written into the API (`MODULE_PRESETS`) and three web pages (`LOCAL_GAME_PRESETS`) | Adding or renaming a game in the quick lists needs code | 011 |
| Age groups are a fixed list (Under 12, Under 16, Under 19, Open, Senior 45+) | Can't make "Under 10", "Women", "Ladies 35+" | 011 |
| Knockout and league draws are made automatically only; no way to place players by hand; no group stage; no 3rd-place match | No real "draw" ceremony; no common formats | 012 |
| Staff can add a person with a name only ("guest"); no full member form, no Excel import, no editing other members, no family | Feeding member data is slow | 010 |
| Only Admins can give roles, and there is no role for "helps with member data" or "writes news" | You can't hand the work over safely | 010 |
| No news, no gallery, no site settings (name, logo, about, contact) | Home page can't be a community feed | 013, 014, 015 |
| The organizer screen is one long page (1,257 lines of code) with technical words ("module", "category", "template") | Hard for non-technical helpers | 011 |
| No Winners page; winners only inside each event | Members can't easily find past winners | 011 |

What is already good and stays: offline scoring and judging, the scoring templates (sets and points, win/draw/loss,
cricket innings, any score, judge rubric, participation), knockout with BYEs and auto-advance, league tables, guest
profiles with claim codes, privacy defaults, English and Hindi, sign-in through the main site.

## 3. The site's workflow

### 3.1 Set up once (Admin)

1. **Site settings**: samaj name (English and Hindi), logo, cover photo, about text, contact number (WhatsApp),
   address (015).
2. **Member details**: which extra details a member card has (for example "Father's / husband's name", "Native
   village", "Gotra", "Blood group"), each with who may see it (010).
3. **Activity library**: the games and programmes the samaj runs, each with its result style (sets and points, win /
   draw / loss, …), its usual rules and an icon (011). A starter list can be loaded once and then edited or deleted.
4. **Groups**: age and gender groups such as "Under 12", "Women", "Open" (011).
5. **Event types**: such as "Sports meet", "Cultural evening", "Meeting", "Puja", "Picnic" (011).
6. **Bracket templates**: the ready shapes are there; copy one to make your own (012).
7. **People and roles**: give helpers their roles (010).

### 3.2 Members (Member managers)

1. Add members one by one (simple form, "Save and add next") or **upload an Excel sheet** (download the sample sheet,
   fill it, upload, check the preview, import).
2. Group members into **families** (optional).
3. When a member later signs in with Google or email, the site finds the card with the same email and asks
   **"Is this you?"**; otherwise they use the card's claim code, or a Member manager links them.
4. Members can then update their own details and choose whether to appear in the member list.

### 3.3 An event, from start to finish (Organizers)

```
 New event helper ──► Announce ──► Entries open ──► The draw ──► Event day ──► Winners ──► Photos ──► Past events
 (name, type, date,   (news post,   (members join,   (bracket     (scorers and  (published, (album,   (Winners page,
  venue, activities,   WhatsApp      staff add        template,    judges, live  news post,  news       member's
  groups, entries)     share)        walk-ins)        place        on home)      share)      post)      medals)
                                                       players)
```

An event can also have **no activities** at all (a meeting, a puja, a picnic): then it is a page with the date, place,
details, news and photos.

### 3.4 Every day (Editors)

- Write **news** (title, text, photos), pin an important announcement on top, share it to WhatsApp.
- Make **albums** and upload photos.

## 4. Roles (who does what)

| Role (plain name) | Can do | Scope |
|---|---|---|
| **Admin** | Everything, including site settings and giving roles | Whole site |
| **Member manager** *(new)* | Add, edit and import members, families, claim codes, link accounts; see private member details | Whole site |
| **Editor** *(new)* | Write and publish news, make albums, upload and remove photos | Whole site |
| **Organizer** | Make and run events: activities, groups, entries, draws, schedule, publish winners | One event or all events |
| **Scorer** | Score the match an admin gave them, until its result ([0021](adr/0021-scoring-is-a-right-for-one-match.md)) | One match |
| **Judge** | Score performances on their own sheet | One activity |
| **Team manager** *(new, spec 017)* | Manage one team: squad, team roles (captain, wicket-keeper…), entries, playing lineups | One team |
| **Member** | Own profile, join activities, see the member list (if they chose to be in it) | Self |
| **Visitor** | See published events, results, winners, public news and public albums | — |

Giving a role is one screen: find the person → tap the role card (each card says in plain words what it allows) →
for Organizer and Judge, choose the event or "all events" → done. Every change to a member or a role is
written to a history that Admins can read.

## 5. Making it easy (rules for every screen)

These rules apply to every spec from 010 on and are checked in each spec's validation:

1. **Plain words**, no technical terms: "Event", "Activity", "Group", "Entry", "Draw", "Winners", never "module",
   "category", "template config", "registration".
2. **Hindi everywhere**, including staff screens; the language choice is remembered.
3. **One job per screen**; longer jobs are step-by-step helpers with a progress line ("Step 2 of 5") and Back / Next.
4. **Big touch targets** (at least 48 px), large text (at least 16 px), high contrast for outdoor use.
5. **No tables on phones**: cards with photo, name and one or two facts.
6. **Ask before deleting**, and offer "Undo" for a few seconds after.
7. **Faces and names**: member photos wherever a person appears.
8. **Share button** on every event, result, winner, news post and album: WhatsApp first, then the phone's own share.
9. **Empty pages explain the next step** ("No news yet. Editors can write the first post." with the button for staff).
10. **Works on a cheap phone on slow internet**: small pages, photos resized, offline for scoring and judging.

## 6. Nothing fixed in the code

| Was fixed in code | Becomes | Spec |
|---|---|---|
| Game list and their default rules | Activity library (data, editable) | 011 |
| Age groups | Groups with age range and gender (data) | 011 |
| Event naming and the "Annual Meet 2026" text | Event types and each event's own name; site settings | 011, 015 |
| Member card fields beyond the basics | Member details defined by the Admin, with privacy per detail | 010 |
| Knockout / league only | Bracket templates (data, copyable) | 012 |
| Round names "Quarter-Final", "Semi-Final", "Final" | Part of the bracket template, in English and Hindi | 012 |
| Site name, tagline, logo, about | Site settings | 015 |

What stays in code on purpose: the result styles (the scoring templates), because each needs its own scoring screen;
the list of roles, because each needs its own permission rules. Both are described in plain words on screen.

## 7. Decisions I made (tell me if you want any changed)

| # | Decision | Why |
|---|---|---|
| D1 | News has **no comments** in the first version; sharing only | Comments need someone to check them every day |
| D2 | A new album is **members-only** unless the Editor makes it public | Photos of children and families; privacy by default |
| D3 | Photos are kept at **phone-screen size** (longest side 2048 px), with location data removed; the original is not kept | Saves space on the home server; no home locations leak |
| D4 | Members added by staff are **not** in the member list until they (or staff, with their consent) switch it on | Privacy by default (constitution II) |
| D5 | When someone signs in, a card with the **same email** is offered with "Is this you?"; no match by name or phone | The main site has checked the email; names repeat in a samaj |
| D6 | Families are **optional** | Some members will be added alone |
| D7 | English stays the default address (`/`), Hindi at `/hi`; the choice is remembered | Same as the main site |
| D8 | Videos are **YouTube links** only | Video files would fill the home server |
| D9 | An Excel export of members is for **Admins only**, and each export is written to the history | It holds private details |

## 8. Open questions for the owner

1. Which extra member details do you want on day one? (Suggested: father's / husband's name, native village, gotra,
   blood group.) You can add more later from the site.
2. Should Hindi be the default language instead of English (D7)?
3. Do you want a "🙏" like button on news later?
4. Should winners' news posts publish by themselves, or wait for an Editor's OK? (Suggested: wait for an OK.)

## 9. Rule changes this plan needs (constitution 2.1.0, proposed)

The constitution names the roles and the templates exactly, so this plan needs a **MINOR** amendment, made in its own
commit with spec 010 once the owner says yes:

- **II**: add the roles `MEMBER_MANAGER`, `EDITOR` and `TEAM_MANAGER` (scoped to one team); add photo privacy (location data removed, albums
  members-only by default, children's photos never public without an Editor's choice); Admin-defined member details
  each carry a visibility (public, members, staff), and phone, email, address and date of birth stay never public.
- **III**: the activity library, groups, event types and bracket templates are data managed from the site; no game,
  event or group name in code (starter lists are data that can be deleted).
- **IV**: the sync badge shows to staff always, and to others only when changes are waiting or the device is offline
  (spec 015).
- **V**: "easy for everyone": plain words, step-by-step helpers, 48 px targets, 16 px text (the rules in § 5).
- **VI** (correction, already true since spec 008): own Docker network, not `shared_data_net`; media on the server's
  HDD folder, not the `moc_community_media` volume; no Mailpit (sign-in emails are the main site's).

## 10. Space and cost

No new service, no new cost. Photos are the only growth: about 0.4 MB each after resizing, so 5,000 photos ≈ 2 GB on
the server's HDD (in the nightly backups). The community stack stays under its memory caps (1.31 GiB; measured
343 MiB at rest); photo resizing runs one photo at a time.
