# Implementation Plan: News from ready lines (story 7, and the first part of stories 2, 5 and 6)

**Created**: 2026-12-23 | **Spec**: [spec.md](spec.md)

The small form for the event of 2 and 3 January: one photo, a ready line, own words if wanted, an organizer's OK, a page to read
and share. Drafts written by the results, alerts, albums, pins and the preview picture are not part of it.

## Who may do what

| | Who |
|---|---|
| Send news that waits for an OK | Scorer, Judge or Editor of the event (or of one of its games) |
| Send news that appears at once; decide about others' news; correct words; open a photo to everyone | Admin, Organizer of the event, Editor of the whole site |
| Change the ready lines | Admin, and Organizers and Editors of the whole site |

An approved volunteer has no rights by that alone ([ADR 0014](../../docs/adr/0014-helpers-are-roles-with-a-place-and-an-end.md)).
The organizer gives them the role Editor for this event, under Workspace → People and roles. The server refuses everybody else.

## Data (events/0046 and 0047)

- `PunchLine`: kind, English, Hindi, in use, order. The first 16 come with the migration; after that they are changed on the site.
- `NewsPost`: the id is made by the phone, so sending twice makes one post. The chosen line is kept with its places
  (`{winner}`), and also with the names filled in. While news waits, its words follow a corrected result. Posted words stay.
- Five kinds are fixed in the code (winner, close match, on the stage, a nice moment, notice). Only the lines are data.
- A line whose names are not known is not offered. "Champion" is offered only for the final.

## Photos

- Made smaller on the phone (1600 px). The server writes the picture anew, without place and other hidden data, and keeps a
  640 px copy for lists.
- They lie under `private/` and go only through a view that asks who is looking, with `private, no-store`.
- For members only, unless a person who decides switches "Everyone may see the photo" on. Only then is it in the link preview.
- A refused photo is deleted. News that is taken down is gone for visitors at once, and can be shown again.
- Visitors never get the name of the writer.

## Without internet

News is always saved on the phone first, in its own table (`news_outbox`, Dexie version 8), because the ordinary queue sends JSON
and a photo is a file. It is sent at once if possible, else with the ordinary sync. Only its writer can send it, and signing out
does not delete it. What the server refuses stays in "On this phone" with the reason. The ready lines and results of the last visit
are kept too, so the page can be used at a court without a signal. Sign-out deletes these.

## Pages

| Address | What |
|---|---|
| `/work/events/[slug]/news/new` | Writing, on one page |
| `/work/events/[slug]/news` | News to look at and earlier news; for a writer, what became of theirs |
| `/work/news-lines` | Ready lines |
| `/events/[slug]/news`, `/events/[slug]/news/[id]` | Reading and sharing |

"News" enters the menu when the first news is posted. Results then moves to the ☰ menu, because five places fit on a phone.

## Alert when news waits

- `news.tell_waiting` sends one alert at once, then at most one every ten minutes for everything that waits. Admins, organizers of
  the event and site-wide Editors get it, if they turned alerts on. The card for that is on `/work/events/[slug]/news`.
- The alert shows the ready line and opens the page where the news is approved.
- There is no timer on the server. News that came within the ten minutes is told when the live feed of the event is next asked for.
- Volunteers use the same helpers in `services/push.py`.

## News on the front page

The newest three, with "More news". Without news the whole block is left out.

| When | Place |
|---|---|
| Before the event | After the name search |
| During | After the name search, before "Just finished" |
| After | Before the results, with the newest one large |
| Between events | Before the latest winners, newest of all public events (`latest_news` of `/api/v1/home/`) |

- A visitor does not see a members' photo here. The text is shown without it.
- The block of an event is asked for again when the page opens, when it is looked at again, and every minute during the event, so
  news that was taken down goes away. Between events the page can be half a minute old.
