# Roadmap from 22 December 2026

The owner set the order, and changed it on 22 December: the site must first let one person run the event. The idea is in
[docs/13](13-running-an-event-alone.md). The event is on 2 and 3 January 2027. Dates below are a proposal.

| Step | Specs | When | Done when |
|---|---|---|---|
| 1. Entries, public site, no invoices | 036, 037, 038 | Done on 22 December | Live |
| 2. No fees | [045](../specs/045-no-fees/spec.md) | 23 December | No word about money on the site |
| 3. Volunteers can sign up | [051](../specs/051-volunteers-and-duty/spec.md), stories 1 and 2 | Done on 23 December | A member volunteers in 10 seconds, and is approved with one tap |
| 4. Structure of the public site, news from templates, WhatsApp | rest of [038](../specs/038-public-site-redesign/spec.md), [044](../specs/044-community-pages/spec.md), [053](../specs/053-whatsapp/spec.md), small form of [013](../specs/013-news-feed-and-sharing/spec.md) | from 23 December, pictures first | The owner has approved the structure and the pictures |
| 4b. Event admins and quick control | [054](../specs/054-event-admins/spec.md), [046](../specs/046-quick-control/spec.md) | Live since 23 December | 20 results by one person, each under 5 seconds |
| 5. One scorer for each match, permanent controls, the owner's record | [055](../specs/055-volunteer-jobs-and-record/spec.md), [047](../specs/047-helpers/spec.md), rest of 051 ("being played now"; story 6 is replaced by event admins, story 5 is dropped) | 25 to 27 December | Every match has at most one scorer |
| 6. Plan the days | [041](../specs/041-schedule-without-clashes/plan.md) | Built on 23 December, not online yet | The plan of both days is made in 10 minutes |
| 6b. A schedule that people run | [057](../specs/057-schedule-run-by-people/spec.md) | Built on 23 December, not online yet | Every match has a name for start and finish, and a match is found in 10 seconds |
| 7. Alerts and "Start the event" | [048](../specs/048-alerts/spec.md) | 28 December | Three test phones get the alert within a minute |
| 8. Cricket page | [050](../specs/050-cricket-pages/spec.md) | 28 to 29 December | Numbers equal a hand count |
| 9. Monitor | [049](../specs/049-monitor/spec.md) | 29 December, if time is left | 8 places on one laptop screen |
| 10. Freeze and rehearsal | none | 30 December to 3 January | One full practice day with volunteers, in the hidden practice event (spec 054 story 5). Only repairs go live |
| 9b. New Workspace | [039](../specs/039-organizer-workspace-redesign/spec.md) | Drawn on 23 December. Proposed: menu, Today and the page of a game until 29 December, the rest from 4 January | The owner has approved the pictures; ten common jobs take at most two taps |
| 11. After the event | 040, 042 (TV), 043, [044](../specs/044-community-pages/spec.md) | From 4 January | |

**Changed by the owner on 23 December**: first quick control was to wait for the structure of the public site. On the same day the
owner decided on three event admins, who need it most, and both were built together. The new layout of the Workspace was to wait
until after the event; late on 23 December the owner asked for it now (step 9b).

## Checkpoint: before the link is shared

The owner shares the link of the site with everyone only after the redesign (steps 2 to 4). The Volunteer link can go
earlier to people the owner knows. This is the largest check of
the plan. Before it:

- the owner has approved the pictures, and then the finished pages on a phone and a computer;
- three people who do not know the site have found a name, a game and a time without help;
- the site calls itself only a "Digital Event Simulation & Management Platform" (since 2026-12-27 "Media and Broadcasting", with the
  platform in the description), and names the event organizer as the one who decides about the event;
- no private detail is public, and every page works in both languages.

## If time gets short

- Step 10 is not shortened. What is not ready on 29 December waits until after the event.
- Steps 3 to 6 are worth more than all later ones together. They are finished before the next one begins.
- The graphs of the cricket pages are dropped first, then Monitor: the phone does the same work.
- The papers and the existing screens for schedule, scoring and TV stay in use, so each step can fail without harm.

## Dates for the plan of the event

| By | What | Who |
|---|---|---|
| 26 December | Places and hours of both days, minutes for a match of each game | Owner |
| 25 December | "Start fresh" on the live site, then the event with its games and groups | Owner, with the site |
| 26 to 27 December | The final lists arrive, are imported, compared and [locked](adr/0017-final-lists-locked.md) | Owner gives the lists |
| 29 December | Draws are made | Owner, with the site |
| 30 December | "Does it fit?", the plan, clashes of players solved | Owner, with the site |
| 31 December | "Show to everyone" with possible times | Owner |
| 2 and 3 January | Matches are moved by hand ([workflow](15-schedule-workflow.md)) | Event admins and owner |

## Work that needs people, not code

- Bring in the final lists of the organizer.
- Collect mobile numbers and birth dates, village by village.
- Decide the pairs that may be one person.
- Name three event admins (each signs in once first), and one scorer and one second scorer for cricket. Share the Volunteer link for the others:
  about 10 people at least, 24 for comfort.
- Ask people to turn alerts on, best with the message that shares the site.
