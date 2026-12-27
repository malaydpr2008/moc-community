# Running an event alone: the idea behind specs 045 to 052

Written 22 December 2026 for the owner and for everyone who builds these parts. Pictures:
[design canvas](https://claude.ai/artifact/LC1v82VPZ57kx16SEs98V8) (private to the owner).

## The problem in one calculation

Every match needs two actions: start it, and enter its result. With 8 places in use and matches of about 25 minutes,
that is 16 actions in 25 minutes, **one every 94 seconds, all day, in 8 different spots**. Late players, wrong names,
lunch, rain and questions come on top.

So faster buttons are needed, but they are not enough. One person can tap in one second and still not know who won on
Court 5. The site has to do three things:

1. make each action very short;
2. let other people do most of them, safely and without training;
3. show the organizer only what needs them.

If 6 of the 8 places have a helper, the organizer has 4 actions in 25 minutes instead of 16. That is one every 6 minutes.

## What goes wrong on the day, and the answer

| It happens | Today | The answer | Spec |
|---|---|---|---|
| A match ends and nobody enters it | The site shows it as live for an hour | The place turns yellow when it runs longer than usual | 046, 049 |
| A player does not come | The court waits | "Not here": call again, or give the match to the other side | 046 |
| Everything runs late | Times on the site are wrong | Move one place or all by some minutes, and tell only the people concerned | 046, 048 |
| A wrong tap | Search for the right screen | Undo on the same screen | 046 |
| A helper is found on the spot | Search, open the person, give a role for a whole game, with no end | Tap the name and Allow, or let them scan. One place, until the evening | 047 |
| A helper leaves or their phone dies | The match is stuck | The place goes back to the organizer. Someone else continues where they stopped | 047 |
| Nobody can count points | The screen looks unfinished | Only the winner is entered. Everything else is optional | 046, 047 |
| The internet or the home server is gone | Nothing can be saved | Pages say so at once. Go on with the [paper lists](runbooks/event-on-paper.md) and type the results in afterwards | [0022](adr/0022-online-only.md) |
| The scores and photos on the front page show something wrong | A switch in the site settings, and up to two minutes | One photo: "Take off the front page". Everything: "Front page" in the workspace, then "Hide". Whoever opens the site next sees the old front page. Only site admins can do it | 075 |
| People do not know that it started | WhatsApp messages by hand | "Start the event" sends one alert, with a WhatsApp text ready | 048 |
| News is written days later | No news | The site has the story of each result ready, in both languages. Tap it, add a photo, send | 013, 080 |

## Six rules

1. **Do it, then undo it.** No "Are you sure?" for starting, results, moving times or helpers. Undo is always there.
   Only what cannot be taken back is different: an alert waits 10 seconds first, and deleting still asks.
2. **The winner is enough.** Score, points, photo and words can come later or never.
3. **Nothing jumps.** A card stays where it is while it is on the screen, so that a second tap never hits another match.
4. **Black is only for you.** On public pages, everything black is a control that visitors do not see.
5. **The site proposes, a person decides.** It says "Isha is at two places at 11:20" and offers a way out. It never moves
   a match, picks a winner or posts news by itself, unless the organizer has allowed exactly that.
6. **Every level works without the one above it** (next part).

## The ladder of a place

Each court, table, board, ground or stage stands on one of these steps. It can change at any time, also during a match.

| Step | Who | What people see | What the organizer does |
|---|---|---|---|
| 1. Result only | The organizer | Live, then the winner | 2 taps for each match |
| 2. Helper enters results | One helper | The same | Nothing, but sees it and can undo |
| 3. Helper scores live | One helper | Every point or ball | Nothing |

If a live scorer stops, the place falls back to step 1. The points so far stay, marked "not complete", and the winner can
still be entered. A match can never be blocked because somebody stopped counting.

## Helpers

Since 23 December they are called volunteers. Scoring is given for one match to one person
([spec 055](../specs/055-volunteer-jobs-and-record/spec.md)).

**Getting a helper must be faster than doing the work yourself**, otherwise a busy organizer never does it. Three ways,
from fastest to slowest:

1. **They stand next to you.** You show a code on your phone, they scan it. You need no name. The code works once, for 10
   minutes, so showing it is already your yes.
2. **You know the name.** People who helped before are offered first. Tap the name, tap Allow.
3. **They volunteer.** They tap "Volunteer" and a task on the site, days before or on the spot, and you approve. A printed card at the
   court leads to the same request. It never gives rights by itself, because it can be photographed and passed on.

**What is given** is always three things: what they may do, where, and until when. All three are filled in already: enter
results, this place, until this evening.

**What a helper can never do**: see phone numbers, birth dates or addresses; make other helpers; change another place;
change the draw. A helper can offer their place to the next person, and the organizer says yes.

**Trust grows.** Photos and news wait for the organizer's OK at first. One tick, "from now on without asking me", ends that
for one person. Results go live at once, because waiting would bring the work back to the organizer.

**When the time ends.** A phone may be without internet at that moment. Results that were entered in time are taken when
they arrive. Results entered after the end, or after the helper was stopped, are kept aside for the organizer. Nothing is
lost, and nothing slips in unseen.

## When you do not know what is going on

> Changed on 2026-12-23 by [decision 0020](adr/0020-people-run-the-schedule.md): points 1, 2 and 4 below no longer hold where the site acts by the
> clock (forecast, next match, silence). Event admins do this by hand, see [the workflow](15-schedule-workflow.md).

The organizer cannot know everything, and does not have to. Six things replace being everywhere.

**1. A plan before, a forecast on the day.** By 31 December everyone sees possible times. On the day, the site calculates from what
really happens, and shows plan and forecast side by side. The plan is a wish, the forecast is honest.

**2. An order, not a timetable.** Fixed times break with the first late match. Each game gets one line, like at a bank
counter: the court that is free takes the next match. Players see "third in line, about 11:20". Only finals, the opening and
stage programs have fixed times. Before the day, the site calculates whether everything fits (spec 052).

**3. Every place has a person, every area a leader.** The organizer speaks with four leaders, not with twenty helpers.

**4. Silence raises the hand.** The site knows how long a match usually takes. When nothing is heard, it asks the helper, then
the leader, then both sides of the match, and the organizer last, with all answers so far. So no news really is good news.

**5. Everybody is an eye.** Anyone in the hall taps "It is being played now". The organizer makes it live with one tap, and it counts
from the moment it was first seen. So the forecast stays right, although the organizer stood somewhere else.

| Who | Taps "It is being played now" | Result |
|---|---|---|
| Any signed-in person | A message to the organizer or leader | Nothing changes until they say yes |
| A person the organizer trusts | The match is live at once | Nothing. This right ends in the evening |
| Helper, leader | The match is live at once, at their place or in their area | Yes, there |

**6. Somebody else can be you.** A deputy gets everything while the organizer eats, drives or is with guests.

**Can volunteers be relied on?** Not each of them, so the plan does not depend on any single one:

- small duties: one place, half a day, at most two for each person;
- a question the evening before, and "I am here" at the place;
- spares who are asked by themselves when somebody is missing;
- one practice match at home, so that the first tap is not on the day;
- anyone can join in the middle: the running match is handed over with its score;
- and if nobody comes, the place still works with "winner only", or on paper.

**Weakest points.** People who turn off alerts are not reached: the plan shows them as "not reached", so that somebody calls. And
none of this helps if nobody volunteers. So the Volunteer button has to be online first, before all other parts.

## Cricket

A cricket match lasts for hours, and one number says little about it. So it gets its own pages, while the Monitor shows
one line and a button. Each ball is already recorded today with batter, bowler, runs, extras and wicket. From this, without
any extra tap, the site can work out:

- **now**: score, overs, both batters, bowler, this over, runs needed, runs per over now and needed, last wicket;
- **the story**: runs after each over for both teams, runs in each over, pairs, where wickets fell, ahead or behind the
  other team at the same ball;
- **the players**: batting, bowling and catches, for the match and for the whole event;
- **the tournament**: next matches, results, table with run rate, best players.

**Not possible from this**: where a shot went, and how fast or where the ball was bowled. Each needs one more tap for every
ball. The scorer would fall behind, so it is left out.

**A chance of winning** is tempting. A number that looks exact but is not tested does harm, and spec 043 asks for a test
with many matches first. It waits until after the event.

Cricket has two people on the scoring side: the scorer, and a second one who can take over at any ball. That covers an
empty battery, the most likely accident.

## Volleyball and the rest

They stay in the normal Monitor. With a helper, the points of sets are counted live. Without one, only the winner is
entered. Chess, carrom, races and stage programs need no points: winner, order of finish, or "done, next one".

## News

A result already holds the words: who won, what, against whom. So the site has the story ready in both languages, and a person
adds a photo and posts it ([0033](adr/0033-the-site-writes-the-news.md)). Helpers with this right send photos from where they stand. The site knows the
place and the match, so nobody types them, and nobody types a link. Everybody sees the photo, unless the writer or an admin keeps it for members
([0027](adr/0027-chosen-photos-and-news-photos-are-public.md)). Children are in many photos, so the writer asks first, and
everyone can ask to have a photo taken down.

## Order, and what is left out before the event

The owner changed the order on 23 December; the [roadmap](12-roadmap-from-december-2026.md) has the current one.

| Step | Spec | Before 2 January |
|---|---|---|
| 1 | [045](../specs/045-no-fees/spec.md) Fees leave the site | Yes |
| 2 | [051](../specs/051-volunteers-and-duty/spec.md) Volunteer and approve first; duties, leaders and silent places after 047 | Yes |
| 3 | [046](../specs/046-quick-control/spec.md) Quick control, results, undo ("running late" removed by [060](../specs/060-roles-first-control/spec.md)) | Yes, the most important |
| 4 | [047](../specs/047-helpers/spec.md) Helpers | Yes: name and Allow, scan, place, end time |
| 5 | [052](../specs/052-one-line-for-each-game/spec.md) One line for each game, "Does it fit?" | Only "Does it fit?"; the rest is dropped (0020) |
| 6 | [048](../specs/048-alerts/spec.md) Alerts and "Start the event" | Yes |
| 7 | [050](../specs/050-cricket-pages/spec.md) Cricket pages | Match page and "get ready" first, best players next |
| 8 | [049](../specs/049-monitor/spec.md) Monitor | Yes, without "coming trouble" |
| 9 | [013](../specs/013-news-feed-and-sharing/spec.md) News | Yes, with ready stories from results ([080](../specs/080-professional-news/spec.md)) |

The site freezes on 30 December. A step that is not finished and tested by then waits until after the event. Steps 2 to 5
are worth more than all the others together, so they are not cut short for a later one.

After the event: moving matches by hand on the laptop, warnings about coming trouble, chance of winning, printed helper
cards, and the hall TV of spec 042.
