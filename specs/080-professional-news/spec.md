# 080: News that looks professional, with less work for journalists

**Status**: Built 2026-12-28, and the owner said yes to going live the same day. For whoever works on it: [plan](plan.md), [tasks](tasks.md).
**Decisions**: [0033](../../docs/adr/0033-the-site-writes-the-news.md), and the [decision log](../../docs/14-decision-log.md) of 2026-12-27, from 75.
**Builds on**: [013](../013-news-feed-and-sharing/spec.md), stories 3, 4 and 7.

**Input**: owner, 2026-12-27: "analyze news structure and suggest if its complete or something is missing to make it look professional". After the list of what
is missing: "these are good. i hope our journalists do not feed links manually . make life of journalists easier while we add all features anyway".

## User stories

1. **A journalist** opens "Write news" after a final. On top stands the story of this final with headline and text in English and Hindi. They tap it, take
   a photo and tap "Post". They type nothing.
2. **A reader** opens the story from WhatsApp in Hindi. They read the headline and the text in Hindi, see who played, the score and the place, and get to the match
   or to a player with one tap.
3. **An admin** sees that a photo shows the wrong person. They change the photo, and within a minute nobody sees the old one.

## Requirements

### Less work

- **FR-001** Nobody types a link. A story knows what it is about: a match, winners, a performance, a participant, a game or a day. From that the site makes the names, the score
  and the links.
- **FR-002** "Write news" begins with the ready stories: what has happened, and what comes next. Those that nobody has told yet stand first, and among them the winners.
  They are made when the page opens, so that nothing old or wrong lies around. A search finds a name or a game.
- **FR-003** One tap fills in headline, summary and text in both languages. A person can change every word before sending.
- **FR-004** Words that the site wrote follow a corrected result until the story is posted. Words that a person changed stay as they are.
- **FR-005** When a result is changed after its story was posted, the page of the media team says so, and one tap writes the words again.
- **FR-006** A story with words can go without a photo. The page says that a photo makes it better. A nice moment needs a photo or words of a person, because the site
  cannot know what was nice. A notice needs words of a person.
- **FR-007** From a finished match, from the winners of a group and from a photo of a participant, one tap opens the story with everything filled in. Journalists have the
  black button "Write news" on the front page and on News too.
- **FR-008** A journalist can correct or take back their own story while it waits. A trusted journalist can also correct and take down their own posted story.

### The story

- **FR-009** Two more kinds: "The day in short" with all winners of a day, and "Coming up" for a match or a programme. A day is called "Day 2". Games that were played before
  or after the event have the date.
- **FR-010** Headline and text have English and Hindi. A reader sees their own language, else the other one. Before sending, the page says when one is missing. That is a
  reminder and stops nobody. Hindi that somebody types into the English box goes to its place.
- **FR-011** The order is: game, headline, summary, sender and time, photo, text, more photos, facts, ways to share.
- **FR-012** The sender is "Media team" with the name of the website. No name of a person stands there.
- **FR-013** Under the text stand the facts, as they are at the moment somebody reads: both sides, score, round, place and time; the winners of the group; the participant; when it begins;
  all winners of the day. Names, match and game can be tapped.
- **FR-014** A story has up to five photos, each with a few words if wanted. Whoever picks more reads that the others were left out. After posting, photos can still be changed, added and removed. A removed photo is gone within a minute.
- **FR-015** Photos of the same participant that are on the site already can be used with one tap.

### The list

- **FR-016** The newest story is large. The others stand by day with a small photo. People choose by kind and by game, among those that have news.
- **FR-017** An admin or event admin can keep one story on top, until the night, the next night or the end of the event. It ends by itself. It stands on top of the list
  of news and above the list of the front page.
- **FR-020** On the front page the winners of a group stand in the card of the first story about them. So nobody reads the same twice.

### What stays

- **FR-018** What the site writes has only what everybody may read: names, villages, games, places, times and scores. It praises and never mocks the losing side.
- **FR-019** Whoever may not post at once sends to the admins, as before. Nobody but the admins and event admins decides about the news of others.

## Edge cases

- **A match did not take place**: the site offers no story for it, unless it was the final.
- **A match that comes has begun meanwhile**: the facts show the score of now. A story about it that still waits can no longer be posted.
- **All ready lines of a kind are hidden**: the story goes without a summary.
- **Another person posts about the same match**: it moves to the end of the ready stories, and a sign says that there is news about it already.
- **One of several photos cannot be sent**: the story is posted, and the page offers to send the photo again.
- **Long names**: the headline becomes shorter, it is never cut in the middle of a word.
