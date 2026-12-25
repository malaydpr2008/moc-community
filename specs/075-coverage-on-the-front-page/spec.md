# 075: The coverage comes to the phone

**Status**: Step 1 built 2026-12-25, after the owner's yes to the pictures. Not tried on real phones yet. Steps 2 and 3 are not begun.
**Pictures**: [Design canvas](https://claude.ai/artifact/D1w51qKA6uzTsoLD5vAq9P), private to the owner.
**Decisions**: [decision log](../../docs/14-decision-log.md) of 2026-12-25, 44 to 71, and [0027](../../docs/adr/0027-chosen-photos-and-news-photos-are-public.md).
Builds on [013](../013-news-feed-and-sharing/spec.md) (news), [064](../064-photos-of-participants/spec.md) (photos of participants),
[069](../069-schedule-and-monitor/spec.md) (monitor) and [074](../074-a-score-anybody-can-read/spec.md) (scores).

**Input**: owner, 2026-12-25: "our audiance is mostly all mobile phone watchers. i want you to research and figure out how we can deliver our
coverage better so people can watch easily without searching. right now we have to enter into content but thats not good. our viewers
should not struggle to view content. we should serve them content indeed." Asked whether to build step 1, with the photos chosen by admins
and journalists open to everybody: "yes build".

## Before and after, measured

A copy of the site with a made-up event afternoon, seven things on at the same time, on a phone of 360 × 740.

| What | Before | With step 1 |
|---|---|---|
| First screen | No score and no photo | All seven things that are on, with their scores, and the beginning of the first photo |
| First live score | 1.1 screens down | At the top |
| First photo | 3.9 screens down, a small picture beside a news text | 0.8 screens down, in full width |
| Newest result | 4.4 screens down | 1.8 screens down |
| Photo of a participant | Link 3.8 screens down, find a name, page of the participant, tap | In the list, if an admin or a journalist took or chose it |
| News photos | A visitor who is not signed in sees none, unless an admin opened the photo | Everybody sees them |
| Length of the front page | 7.6 screens | 9.6 screens: the whole day first, then everything else of before |
| Match opened from WhatsApp | 1.7 screens, then the page ends | The same. That is step 2 |

Scores, results, photos and news each had a page of their own, and the viewer had to know which one to open. These pages are still there.

A first visit with a weak phone on a slow network (1.6 Mbit/s): words, scores and the first photo are there after 1.5 seconds, and taps work after
4.9. In the first 26 seconds the phone loads 1.2 MB, before it was 2.7.

## What the research says

- **One long list beats menus.** Twenty people in Bangalore without formal schooling looked for things on a phone, ten with each design. The
  long list took 25 seconds on average and the menu in levels 65. With the list every answer was right, with the menu 80 percent
  ([Microsoft Research](https://www.microsoft.com/en-us/research/publication/a-comparison-of-list-vs-hierarchical-uis-on-mobile-phones-for-non-literate-users/),
  a small study of 2013).
- **Large sport sites open with the content.** ESPNcricinfo starts with the [live scores](https://www.espncricinfo.com/story/_/id/20110074/sambit-bal-redesign-espncricinfo).
  BBC Sport lets people start in its [feed of short videos](https://www.broadbandtvnews.com/2026/06/04/bbc-news-and-sport-apps-embrace-short-form-video-as-viewing-habits-evolve/).
- **A long list needs an end and must keep the place** ([Nielsen Norman Group](https://www.nngroup.com/articles/infinite-scrolling-tips/)).
- **Things that change by themselves are hard for slow readers** ([Nielsen Norman Group](https://www.nngroup.com/articles/auto-forwarding/)), and a pause must be
  offered ([WCAG 2.2.2](https://www.w3.org/WAI/WCAG22/Understanding/pause-stop-hide.html)).
- **WhatsApp channels have no official way for a site to post.** A person must do it ([Kanal](https://getkanal.com/blog/whatsapp-channels-feature-guide)). So a link that
  somebody shares must lead into the whole event.

## The three steps

Every card is complete. Nobody has to open anything, and a tap only gives more.

**Step 1, built: the front page is the coverage.** From the first to the last day of the event it begins with one board of everything that
is on, with all live scores. Below it stands one list, newest first: large photos, winners, results, news, notices and what starts soon.
On a phone only 640 high the first screen has six of the seven things that are on.

**Step 2, not begun: links go on.** A match, a news post or a photo opened from WhatsApp stands on top, and the event goes on below.

**Step 3, not begun: "Watch".** Full screen, one thing after the other, by itself, with large buttons for Pause, Back and Next.

**Later**: first what concerns your village; videos as YouTube links.

## Requirements for step 1

- **FR-001** On event days the front page starts with what is on now: each game with its place and score, in the form of 074. Below seven rows, "Show more"
  opens the others in place. Nothing is swiped sideways.
- **FR-002** The order of the board stays while the page is open. Own and followed matches stand first.
- **FR-003** Below it is one list, newest first. Photos of one programme that came within half an hour are one card. A result is not shown twice when there is
  news about it or its winners are there.
- **FR-004** Every card can be read without opening it: the photo in full width, who or what it is, how long ago, "Share".
- **FR-005** The page never moves by itself. A button says "1 new photo", and a tap brings it. Whoever opens something and comes back finds the same place.
- **FR-006** The list ends with "You have seen everything from today", the schedule, the search for a name, and the day before.
- **FR-007** Photos on the front page are only those that an event admin, a site admin or a journalist took or chose with a tap. Nobody has to choose:
  what nobody taps stays on the page of the participant.
- **FR-008** Everybody sees these photos without signing in. New photos of news too, unless the writer or an admin says no.
- **FR-009** "Report" stays on photos of participants. A reported, hidden or deleted photo leaves the front page within a minute.
- **FR-010** Names and villages only. No phone, age, parents, address or district. A test proves it.
- **FR-011** "Become a member" moves below the first cards. Before and after the event the front page stays as it is today.
- **FR-012** A site admin can go back to the front page of before with one switch, if something is wrong during the event.
- **FR-013** An important notice stands red above the board for 24 hours. A long one ends after four lines, with "Read more".
- **FR-014** The day of an event ends at 4 in the morning, on every page that says what is on. Until there is something of a new day,
  the list shows the day before.
- **FR-015** While somebody looks, scores are at most about 20 seconds old and the list about 40.
- **FR-016** Without an answer from the server the front page waits and asks again by itself. It never shows a page without the event.

## Edge cases

- Nothing is on: what starts next stands on top, and the list follows directly.
- Nobody chose a photo: results, winners and news stand alone.
- No answer from the server: the last state stays and says how old it is.
- A slow network: words come first, and the place of a photo is kept free, so nothing jumps. A photo that did not load comes with a tap.
- Safari on the iPhone does not keep the place of a reader by itself when something above changes. The page does it there.
- The phone is set to less movement: "Watch" begins paused.

## How step 1 works

1. **API**: `GET /festivals/<slug>/coverage/` is public and gives the cards of one day. The answer is kept for 10 seconds, the live scores for 5, and one
   request makes a new answer for all phones (`core/kept.py`).
2. **Choosing**: `/work/events/<slug>/front-photos`, for admins, event admins and journalists. The way there is on the front page when there are new photos,
   and always in the workspace, in Control and on the page "Photos of participants".
3. **The switch** of FR-012 is in the settings of the site. The old front page comes back within about a minute.
4. **Lighter pages**, on the whole site: the texts are a file that the phone keeps, links do not load their pages ahead, and the installed app keeps only the
   files of its offline page.
5. **Photos**: small copies of 640 px, each only when it comes near the screen.

Tried on a copy like production, with points being scored all the time: 1000 phones that ask every 10 seconds (the page asks every 15) and 3 new visitors a
second. There was no error, and 95 of 100 answers with scores came within 0.09 seconds. With only two processor cores and 5 new visitors a
second it was 0.64 seconds, also without an error.

## Still open

1. **How much the home server can send.** All photos come over its internet line. Estimated from the sizes: about 6 Mbit/s with 300 phones and one new
   visitor a second, about 18 with 1000 phones and three. The owner measures the line. If it is too slow, Cloudflare would have to keep chosen photos for a
   minute. That needs its own decision, as today only browsers may keep them.
2. **Live video.** The advice is no for this event. A new YouTube channel waits up to 24 hours before its
   first stream ([YouTube](https://support.google.com/youtube/answer/2474026)), and streaming from a phone needs 50 subscribers
   ([YouTube](https://support.google.com/youtube/answer/9228390)).
