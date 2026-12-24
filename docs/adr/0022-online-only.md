# 0022: The site works online only

**Status**: Accepted 2026-12-24 (owner). Details: [spec 059](../../specs/059-online-only/spec.md).

**Changes**: principle I of the constitution (now 3.0.0), and every earlier sentence that says something works without internet.

## Context

Until now each score, judge sheet or tap was saved on the phone first and sent when there was internet. That needed a second database on every
phone, a queue, a page for comparing changes, and a second way of doing the same thing on many pages. It also hid problems: a volunteer saw
"saved" while nobody else could see the score. The owner: "we'll not do offline work anymore. we are preparing for online work which use home
serve's postgresql database during event." The purpose, in the owner's words: "make postgresql database at homeserver is source of truth so we can
avoid info conflicts".

## Decision

1. **The PostgreSQL database on the home server is the only place where data counts.** "Saved" on a screen means that the server has it.
2. **Every save goes to the server at once and gets an answer.** Without an answer the phone asks again for a moment, with the same id, so nothing is
   counted twice. After that it says that it is not saved, and takes the change back on the screen.
3. **Nothing waits on a phone, and nothing goes out later by itself.** An old score must not arrive in the middle of a later match.
4. **The app keeps no pages and no answers for use without internet.** It can still be added to the home screen.
5. **What an older version of the app left on a phone is still sent and never thrown away.**
6. **Nobody overwrites a change they have not seen.** Every save also carries the values the person saw. If the server has another value by then, it saves
   nothing, says "somebody changed this meanwhile" and shows the value that counts. Changes to different things both count. A score, its state and its
   winner are one thing, and so are the places of a group, the marks of one judge, and a playing side.
7. **The clock of a phone decides nothing.** Time and rights of a save are judged by the clock of the server.
8. **It is done in two steps.** Before the event the behaviour changes. After the event the parts that are then unused are deleted.

## Consequences

- **Without the home server, its electricity or its internet, nobody can score.** Then the event goes on with the
  [paper lists](../runbooks/event-on-paper.md), and results are typed in afterwards.
- A phone without signal cannot score either. The places of play need tested mobile data or Wi-Fi.
- For a save the web still calls `sync/push`, because the checks of rights and rules for these saves are there. It is an ordinary online request now.
  Its name and the comparing of changes stay until step two.
- When two people change the same thing, the first save counts and the second person has to look and save again. The page for comparing changes gets new
  lines only from an older app, which does not say what the person saw.
- A scorer who adds points to the ones the server already has is never refused, so a lost answer does not stop a match.
- Forms with their own address (for example event settings, notices, the plan of the days) do not send what was seen yet. Some of them compare a version.
  They get this rule in step two.

## Alternatives considered

- **Delete the queue, the phone database and the server part now.** About 60 files and all scoring pages would change nine days before the event.
- **New addresses on the server for every save, now.** The same checks would exist twice, or move untested.
- **Keep the queue as a silent safety net.** That is the offline work the owner ended, and "saved" would again not mean saved.
