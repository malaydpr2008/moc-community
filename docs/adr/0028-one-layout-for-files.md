# 0028: One layout for files, and nothing by a guess

**Status**: Accepted 2026-12-27, built 2026-12-26. Details: [spec 076](../../specs/076-files-in-and-out/spec.md).

**Changes**: how files with entries were read and written since specs 025 and 027.

## Context

The lists of an event come from many hands: Excel sheets, chats, and texts that an AI model wrote from a photo. The site read only Excel and CSV with
one certain first row, and it guessed. "Gents" became "Mix", the names of a team became the name of a team, and its own list for everybody, brought in
again, made nine people out of six. Games and groups could not come in at all. The owner asked for a full review, a better layout for games, teams
and players, more kinds of files, and a guide for their AI model.

The final lists are expected around 27 December, and they go into an empty event ([0017](0017-final-lists-locked.md)).

## Decision

1. **One layout, for in and out.** A list with headings or a table; both say the same. Games, groups, teams and people can stand in one file. What the
   site gives out can be corrected and brought in again, and nothing else changes.
2. **The content of a file counts, not its kind.** Every file first becomes lines with cells. A new kind of file is only one more way to these lines.
3. **What is not clear is asked.** No person, team or group is put somewhere by a guess. No line and no column is left out without being named.
4. **A check is a save that stops.** Both run the same code. What is saved is what was shown, or nothing.
5. **A file adds.** Nobody leaves a team without a question, saved names and details stay unless somebody chooses otherwise, and one tap takes a whole
   file back. Files that build on each other go back from the newest to the oldest.
6. **The guide is made from the words of the reader.** So the guide and the site never disagree.
7. **The older engine stays behind the new reader for now.** It finds and saves people, with the rules about namesakes, shared mobile numbers and
   limits.

## Consequences

- A new setting of a game or a group needs one word in one list. Import, export, the empty sheet and the guide follow from it.
- A list written by hand needs some taps at its first upload, because doubts are asked and no longer hidden.
- The list for everybody has no details. Two people with the same name in it have their person numbers beside them.
- The older engine still has its own addresses in the API. After the event the parts that no page uses can go.
- SQLite can come later as one more kind of file. The layout does not change for it.

## Alternatives considered

- **Repair the old reader.** It has 5,600 lines, 2,000 of them in one function. Games, groups and teams without players had no place in its rows.
- **Write the part that saves people new as well.** Its rules are right and well tested, and the event is a week away.
- **Accept only the empty sheet of the site.** Simple to build. But the last corrections come as a chat, on the evening before.
- **Let an AI on the server read the lists.** Private details would leave the home server, and the same file could give another result each time.
