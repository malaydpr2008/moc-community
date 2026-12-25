# 0016: Three event admins run the event, the owner keeps the site

**Changed on 2026-12-24** by [spec 060](../../specs/060-roles-first-control/spec.md): nobody moves times, breaks or "running late" in Control any more.

**Changed on 2026-12-25** by [spec 071](../../specs/071-give-scoring-to-anybody/spec.md): the preparation of point 4 begins when the owner chooses the person.

**Status**: Accepted 2026-12-23, with the owner's yes to the pictures. Built in
[spec 054](../../specs/054-event-admins/spec.md).

## Context

The owner is a photographer at the event and wants three trusted people to do most of the admin's work: approve volunteers, give
them tasks, manage the schedule and start things early. They must not create events or drafts, and should have power only around the
live event. The owner stays the only site admin.

The nearest thing today is the role Organizer limited to one event. It does not fit:

| Today, an Organizer of one event | Problem |
|---|---|
| Can approve volunteers but cannot give any role. Only an Admin can | The work comes back to the owner |
| Sees the private details of every member of the community, and can change, import and delete member cards | `member_is_member_staff` ignores the event of the role |
| Can rename the event, change its dates, hide it, close it, delete games not yet played, and change draws | One wrong tap could hurt the whole event |
| Keeps the role forever | No role has an end |

## Proposal

1. A new role, "Event admin", always limited to one event and always with an end. The rights are opened one by one. The other way,
   closing parts of the role Organizer in about 80 places, is easy to get wrong. This changes point 2 of
   [0014](0014-helpers-are-roles-with-a-place-and-an-end.md), which wanted no new role.
2. All three have the same rights, so that each can stand in for another. Each has an own area, only to decide who is alerted first:
   people and volunteers, games and schedule, stage and news.
3. Only the owner names and removes them.
4. The rights open in steps and close by themselves:

| | Preparation, from the day the owner switches it on | Event days | After the end of the last day |
|---|---|---|---|
| Approve volunteers, give and take tasks | Yes | Yes | No |
| Move times and places | Yes | Yes | No |
| Start a game, match or program, also before its time | No | Yes | No |
| Results, corrections, winners | No | Yes | Corrections until the next evening |
| Approve news, post notices | Yes | Yes | Until the next evening |

5. What each may do:

| Event admin | Only the owner |
|---|---|
| Approve or decline volunteers | Name or remove event admins and site admins |
| Make an approved volunteer a scorer, judge or news writer of this event, until the end of the event | Create, copy, rename, publish, hide, close or delete an event |
| Start and finish games, matches and programs, early or late | Add or delete games and groups, change rules |
| Move times and places, breaks, "running late" | Make draws, or draw again once they are locked |
| Enter and correct results, "not here", bring back a match | Delete entries for good, import sheets, join two cards of one person |
| Approve, change and take down news, post notices | Member cards and private details, site settings, WhatsApp channel link, ready lines |
| Mark an entry as not playing, add a late player to a group | Start fresh, and the full history |

6. They never see addresses, birth dates, emails or father's names. They can call a player of this event with a button on the day of
   the match, and each call is in the history.
7. A task is given only to an approved volunteer. An event admin cannot give a task to themselves or make another event admin.
8. An alert goes to the admin of the area, after five minutes to all three, and to the owner only after ten. The owner sees everything the three did in one list. One switch stops all
   three at once.

## Consequences

- The three take the place of the leaders and the deputy of [spec 051](../../specs/051-volunteers-and-duty/spec.md), story 6. That
  part need not be built before the event.
- They need quick control ([spec 046](../../specs/046-quick-control/spec.md)) most, because starting early and entering results
  is their main work.
- Roles need an end time, as 0014 planned already.
- Tests must show that the role opens nothing outside its event, its time and the list above, also through the offline queue.

## Answers of the owner

On 23 December the owner took the suggestions for the pictures: prepare from 28 December, call players with a button, add a late
player while a place is free. On the same day came the yes to the pictures (top row of the
[canvas](https://claude.ai/artifact/LC1v82VPZ57kx16SEs98V8)).

The site shows no phone number, but the phone of the caller does while calling. This cannot be avoided.

## Settled while building

- At most five event admins, so that a stand-in can be named before somebody is taken out. *Changed on 2026-12-23: the owner wants all
  trusted volunteers who schedule and start matches to be event admins, so there is no limit any more (decisions 169 and 180).*
- A volunteer may also become a match starter: someone who only starts matches and enters who won.
- A task is for one game or the whole event, and for a half day or all days. It is not tied to a court, as the picture showed.
- "Mark an entry as not playing" was not built. "Not here" for a match, a performance or both sides covers the day.
- Stopping all event admins also stops what their phones still have to send.
- *Changed on 2026-12-23 by [0020](0020-people-run-the-schedule.md)*: event admins may also open a finished match again, and all event
  admins see who did what on each match.
