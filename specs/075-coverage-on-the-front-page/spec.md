# 075: The coverage comes to the phone

**Status**: Steps 1 and 2 and the three choices of FR-012 are live since 2026-12-26. None of it was tried on real phones yet. Step 3 is
not begun.
**Pictures**: [Design canvas](https://claude.ai/artifact/D1w51qKA6uzTsoLD5vAq9P),
[the finished pages of step 2](https://claude.ai/artifact/4KLDrAmxEzZN5W9Xc3BFQh) and
[the three choices](https://claude.ai/artifact/EaxfzAMc3kVa2VDjcRt7NY), private to the owner.
**Decisions**: [decision log](../../docs/14-decision-log.md) of 2026-12-25, 44 to 71, and of 2026-12-26, and
[0027](../../docs/adr/0027-chosen-photos-and-news-photos-are-public.md).
Builds on [013](../013-news-feed-and-sharing/spec.md) (news), [064](../064-photos-of-participants/spec.md) (photos of participants),
[069](../069-schedule-and-monitor/spec.md) (monitor) and [074](../074-a-score-anybody-can-read/spec.md) (scores).

**Input**: owner, 2026-12-25: "our audiance is mostly all mobile phone watchers. i want you to research and figure out how we can deliver our
coverage better so people can watch easily without searching. right now we have to enter into content but thats not good. our viewers
should not struggle to view content. we should serve them content indeed." Asked whether to build step 1, with the photos chosen by admins
and journalists open to everybody: "yes build". 2026-12-26, asked about step 2: "build step 2 on a new branch, without putting it live yet". The same day: "should we give this
control to me and decide when to see and when to hide ?", and to the three choices of FR-012: "build".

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
| Match opened from WhatsApp | 1.7 screens, then the page ends | The same. Step 2 changes it |

Scores, results, photos and news each had a page of their own, and the viewer had to know which one to open. These pages are still there.

A first visit with a weak phone on a slow network (1.6 Mbit/s): words, scores and the first photo are there after 1.5 seconds, and taps work after
4.9. In the first 26 seconds the phone loads 1.2 MB, before it was 2.7.

What people see who open a link from a message:

| Link to | Before | With step 2 |
|---|---|---|
| A match that is on | The match, then the page ends | The score at the top. What else is on begins 0.5 to 0.6 screens down, and the page goes on for 7 |
| A finished match with three sets | The match, then the page ends | The result at the top. The event begins 0.7 screens down |
| A photo of a participant | "Share" sent the page of the participant, and of several photos only the event | The photo in full width and who it is. The event begins 0.6 to 0.7 screens down |
| The winners of a group | "Share" sent the list of all winners | The winners of this group. The event begins 0.5 screens down |
| News with a photo | The post, then the page ends | The event begins 0.9 screens down |
| A match with typed sets that ends while somebody looks | "The match is on. No points are entered yet.", still a minute later | The result, by itself |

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

**Step 1, live: the front page is the coverage.** From the first to the last day of the event it begins with one board of everything that
is on, with all live scores. Below it stands one list, newest first: large photos, winners, results, news, notices and what starts soon.
On a phone only 640 high the first screen has five of the seven things that are on. It was six until 2026-12-27, when the name of the
organization came to stand above them ([0029](../../docs/adr/0029-the-website-and-the-organization-of-an-event.md)); at 740 it is still all seven.

**Step 2, live: links go on.** A match, a photo, the winners of a group or a news post opened from WhatsApp stands on top, and
the event goes on below: what else is on now, and then the same list as on the front page.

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
- **FR-011** "Become a member" moves below the first cards. Before and after the event the front page stays as it is today, unless a site admin
  chooses something else.
- **FR-012** A site admin decides when visitors see the coverage. "Automatic" is the usual choice: from 4 in the morning of the first event day until
  4 in the morning after the last. "Show now" is at once, also before and after the event. "Hide" is the front page of before, also during the event.
- **FR-013** An important notice stands red above the board for 24 hours. A long one ends after four lines, with "Read more".
- **FR-014** The day of an event ends at 4 in the morning, on every page that says what is on. Until there is something of a new day,
  the list shows the day before.
- **FR-015** While somebody looks, scores are at most about 20 seconds old and the list about 40.
- **FR-016** Without an answer from the server the front page waits and asks again by itself. It never shows a page without the event.

## Requirements for step 2

- **FR-017** Below a match, a photo, the winners of a group and a news post the event goes on, with the board and the list of the front page. What stands
  on top is not shown a second time below. FR-002, FR-005 and FR-006 hold there too.
- **FR-018** A photo of a participant and the winners of a group have a link of their own, and "Share" sends it. These pages are for people who got the
  link, not for search engines.
- **FR-019** A match shows its game, both names, "On now" or when it begins, and the score in the form of 074. After the end the result stands first.
  The full scorecard opens with a tap and is new at that moment.
- **FR-020** While a match is not over, its page asks for the score every 12 seconds, for every kind of score. The start and the result come by themselves.
- **FR-021** (Since 2026-12-27 replaced by [078](../078-link-cards/spec.md).) The preview of a link to a match says the result, the points and the game, in the language of the link. While the match goes on there is no
  score in it, because a message stays as it was sent. A photo of a participant is in a preview only if an admin or a journalist took or chose it.
- **FR-022** The event goes on below during the event and after it, not before. With "Show now" (FR-012) it does so before the event too, and
  with "Hide" never. After the event nothing is "on now".
- **FR-023** Without an answer from the server the last score stays, the page says so, and it asks again by itself.
- **FR-024** The page of a match asks for somebody to score only while no points come in.

## Requirements for the three choices

- **FR-025** The page with the choices says what visitors see now, and on which day that changes by itself. It asks the server, not the clock of the phone.
- **FR-026** One tap saves. The next page that anybody opens follows it. Without an answer the page says that nothing is saved.
- **FR-027** Only site admins see the choices and can change them.
- **FR-028** "Show now" before the event: the title has the dates, "Digitize entry" stands at the top while it is open, or the day on which it opens.
  The list has the news, photos and results of every day until the event begins.

## Edge cases

- Nothing is on: what starts next stands on top, and the list follows directly.
- Nobody chose a photo: results, winners and news stand alone.
- No answer from the server: the last state stays and says how old it is.
- A slow network: words come first, and the place of a photo is kept free, so nothing jumps. A photo that did not load comes with a tap. One that
  failed while the page was still starting is first asked for once more by itself.
- Safari on the iPhone does not keep the place of a reader by itself when something above changes. The page does it there.
- The phone is set to less movement: "Watch" begins paused.
- The photo of a link was reported or deleted: "This photo is no longer here.", and the event goes on below. What WhatsApp shows of it stays there.
- A link to a match of the practice event: staff see it, and there is no "Share". For everybody else the match is not there.
- Nobody ended a match: after the event it is no longer "on now".
- The newest day has only what stands on top already: the day before opens by itself.
- "Show now" before there is any news, photo or match: the title, the dates, "Digitize entry" and the rest of the page. Below a match nothing is added.
- Two admins choose at the same time: the last one counts, and the other sees it when they come back to the page.

## How step 1 works

1. **API**: `GET /festivals/<slug>/coverage/` is public and gives the cards of one day. The answer is kept for 10 seconds, the live scores for 5, and one
   request makes a new answer for all phones (`core/kept.py`).
2. **Choosing**: `/work/events/<slug>/front-photos`, for admins, event admins and journalists. The way there is on the front page when there are new photos,
   and always in the workspace, in Control and on the page "Photos of participants".
3. **The three choices** of FR-012 are at `/work/settings/front-page`. The website keeps its pages for up to a minute. After a choice it lets them go
   at once (`app/site-changed`), and only a site admin can ask for that. If this fails, the choice works within two minutes, and the page says so.
4. **Lighter pages**, on the whole site: the texts are a file that the phone keeps, links do not load their pages ahead, and the installed app keeps only the
   files of its offline page.
5. **Photos**: small copies of 640 px, each only when it comes near the screen.

Tried on a copy like production, with points being scored all the time: 1000 phones that ask every 10 seconds (the page asks every 15) and 3 new visitors a
second. There was no error, and 95 of 100 answers with scores came within 0.09 seconds. With only two processor cores and 5 new visitors a
second it was 0.64 seconds, also without an error.

## How step 2 works

1. **One list for all pages**: `components/domain/coverage/event-day.tsx` is the board and the list. The front page is made of it, and `event-goes-on.tsx`
   puts something on top of it. Each page remembers its own place for the way back.
2. **New addresses**: `/events/<slug>/photos/<photo>` and `/events/<slug>/winners/<group>`. Links in messages cannot be changed any more, so these two stay.
   `GET /festivals/<slug>/coverage/<photos or winners>/<id>/` gives the card. It has the same fields as in the list, so nothing private.
3. **A match**: the scorecard and the live score are made once for each version of the match, for all phones together (`services/match_page.py`). A save makes
   a new version, so nobody waits longer for a new point.
4. **Previews** have the newest state at the moment somebody sends the link.

Tried on a copy like production, with an event of 110 groups: 1000 phones on the pages of matches and 3 that open a link each second. There was no error,
and 99 of 100 answers came within 0.07 seconds, before it was 0.12. With 300 phones and 30 openings a second there was no error either.

## Still open

After 30 December there are only repairs before the event.

1. **How much the home server can send.** All photos come over its internet line. Estimated from the sizes: about 6 Mbit/s with 300 phones and one new
   visitor a second, about 18 with 1000 phones and three. The owner measures the line. If it is too slow, Cloudflare would have to keep chosen photos for a
   minute. That needs its own decision, as today only browsers may keep them.
2. **Live video.** The advice is no for this event. A new YouTube channel waits up to 24 hours before its
   first stream ([YouTube](https://support.google.com/youtube/answer/2474026)), and streaming from a phone needs 50 subscribers
   ([YouTube](https://support.google.com/youtube/answer/9228390)).
