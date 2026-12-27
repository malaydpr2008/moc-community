# 077: Clean up after a wrong file

**Status**: Built 2026-12-27, live since 2026-12-27.
**Decisions**: [decision log](../../docs/14-decision-log.md) of 2026-12-27.

**Input**: owner, 2026-12-27, with a picture of "Earlier uploads" on the live site: "this is some early upload which i cant take back. also we do
not have delete all records option in one click instead of checking every name in lists and deleting. please check our cleanup options in case i
upload wrong files. also wheck why this chess list is stuck".

## Why the file could not be taken back

Before a file is taken back, the server looks through every locked draw of the event for names that are in use. A place in a draw can hold the word for
a bye instead of an entry. The code did not expect that and broke off. So **one locked draw with a bye, in any game, stopped the way back of every file
of the event**. The page said "This could not be taken back. Please try again."

The fault was there from the first version on (22 December), and no test had a locked draw with a bye. The same thought, "a bye is a match that was
played", stood in three more places: taking a game out, letters in a team that wait for the real names, and changing the scoring with a file.

## What the review of the clean-up found

| Way | Before | Now |
|---|---|---|
| Take one file back | Broken by a bye. Only the last ten files were listed. A file whose names were gone already still said "Added 32 entries" | Works. All files are listed, and each says what of it is still there |
| Remove one name | The bin beside the name | The same |
| Remove all names of a group, a game or the event | Not there: name by name | "Remove all" |
| Take a game out | Refused after a locked draw with a bye, with a wrong reason. Winners and photos went without a word. Its lines stayed in the schedule, its roles too, and the history said nothing | The question says how many groups and entries go. Refused only where a match, a result or a photo is, or where somebody's entry waits, and the page says why |
| Remove an empty group | Its lines stayed in the schedule | They go too |
| A wrong list of members | Card by card | Listed under "Uploads" like every other file, and taken back there |
| Delete an event, "Start fresh", practice event | Work, but take everything | The same |

## Requirements

**Taking a file back**

- **FR-001** A bye or an empty place in a draw never stops it. What is in a locked draw stays, and the page says how to open the draw.
- **FR-002** All files of the event are listed, the newest first: ten at once, the rest with one tap. Each says what it did, and what of that is still
  there if names went in another way since.
- **FR-003** A file of which nothing is left holds no older one back.
- **FR-004** A list of members is such a file too. It stands with the event that was chosen on its page, else with the current one, else with the newest. New
  people, their entries and the details it filled in go. Old private details that it replaced are kept nowhere, and the page names whose they are.
- **FR-005** A list of members that names a person twice for the same group makes one entry. Before, the whole import broke off.

**Remove all**

- **FR-010** All names of a group, a game or the whole event go in one step. The games, the groups and their rules stay, so the right list can come in at once.
- **FR-011** The page first says what goes: entries, those that people sent themselves, draws, matches and how many of them have begun, places on the stage,
  winners, photos, lines of the schedule, people and team pages. It also says what stays.
- **FR-012** A copy can be taken first: the staff list in Excel. Brought in again it gives the same entries, teams, roles and details. Draws and results are not in it.
- **FR-013** One question comes before a group or a game goes. The name of the event is typed for the whole event, and where a match has begun, somebody was on
  the stage, or there are winners or photos.
- **FR-014** Only what was shown goes. If somebody changed the lists meanwhile, nothing goes and the page shows the new numbers.
- **FR-015** Only site admins can do it. While the final lists are locked nobody can, they neither: they open the lists first.
- **FR-016** With the names go the cards and team pages that only these lists had made and that are then in no list. A tick turns that off. A card stays
  when it has an account, a parent with an account, a role, points, another entry, a request or a nomination, or was added on the Members page. A team page
  stays when the team plays elsewhere, has a logo or a manager, or somebody worked on it. A removed card can be brought back for 30 days.
- **FR-017** News, notices, requests that people sent, and the points of volunteers stay. The site's history says who removed how much, without names.
- **FR-018** The groups and games are then as before anybody played: no winners, not live, and the draw can be made again. A game or event that a tap had made
  live is at rest again.
- **FR-019** Phones drop the copies they keep.
- **FR-020** When the site gives no answer, the page says that it is not certain, and reads the numbers again.

**Games and groups**

- **FR-030** A game goes out with its groups, names, draw and lines in the schedule, after a question that says how many. The people stay on the site.
- **FR-031** It stays when a match of it has begun, somebody was on the stage, or it has winners or photos. "Remove all" is the way then, because its page
  shows what goes. It also stays while an entry for it waits for an answer.
- **FR-032** Lines of a removed game or group leave the schedule, and so does a place that has no other line.

**Reading lists** (goes on from [076](../076-files-in-and-out/spec.md))

While the way back was tried with random lists, more faults came to light. In all of them the page said nothing or too little.

- **FR-040** The words of one group can stand in two lines: `Men` and below it `Singles`, or `Net - Doubles` and below it `Men`. This counts for headings,
  plain lines, rows of a table and the name of a sheet, in one or both languages. One of the two lines has to say that one person or a pair plays, because
  then no team can stand there; or it stands where only groups can stand. Before, a new event got one group "Doubles" for everybody, or "Men" as a team.
- **FR-041** A line that only has the words of a group is nobody's name, also in the column of the names. Before, a new event got a person called "Men".
- **FR-042** Pairs below the name of a team or a village stay pairs. The name of a team is not kept there, and the page says so. Before, two rows that each named a partner
  became one wrong pair, and the two partners were lost.
- **FR-043** In a list with numbers or dots, a line without one that stands above the words of a group is the next game. Before, a game that the site did
  not know became one more player, and its groups went to the game above.
- **FR-044** When two lines give one person two states, the first counts and the other is named. That somebody does not play any more always counts.
- **FR-045** A team or a village that stands alone in a row or a line above its people is no player. The numbers beside the people tell it: between 3 and 4
  nobody is missing, and nobody stands above a 1. Where nothing tells it, the page asks whether it is a person. Before, it became one more player.
- **FR-046** There is one rule for a village. Above people it is that of everybody below who has no other one. Below or beside somebody it is theirs, and
  beside a pair it is of both. Somebody's own village counts more. It can be written as a column, `Village: Example`, `Example village`, `[Example]`, in
  brackets behind the name, or alone when the site knows it. A village that fits nobody is named. Before, `Arun (Sitapur)` below `Rampura` was from Rampura,
  a village above a pair was dropped without a word, and `Village: Sitapur` could go to the last person above it.
- **FR-047** Details of one person can stand in one line (`Asha One, Village: Example, Mobile: …`) or one below the other, as a form gives them.
- **FR-048** The name of a sheet can be a new game, when nothing else in the sheet names one. Beside other games the page asks. Before, such a workbook
  was left out in an empty event.
- **FR-049** Columns are known by more of the words that people write, in English and Hindi: `Names`, `Contestant`, `Teams`, `Mob. No.`, `Gaon`, `Sr.No.`,
  `Player's village`. That counts for the list of members as well. Before, nobody came in from a list with the column `Names`.

## Which way when

| What was wrong | Way |
|---|---|
| One file | Import and export → Uploads → "Take this file back" |
| The list of a group or a game, or all lists | Import and export → Remove all |
| One name | In the list of its group, the bin beside it |
| A game or a group itself | The game → Game settings |
| The whole event was a trial | Settings of the event → Delete the event |
| Everything | Workspace → Start fresh |

## For whoever changes this

- `events/services/empty_lists.py` works out what goes with reads only, and removes exactly that. A new kind of record that hangs on an entry, a match or a
  group must be added to `WITH_THE_NAMES` there; a test fails until it is.
- What a file did stands in `RegistrationImport`. No table and no migration is new.

## Edge cases

- **A game with several groups**: when one group is emptied, the others go on, also while they are live.
- **A line of the schedule for a whole group** stays, and has not begun. Lines for one match or one name go.
- **An event with entries of its own people**: whoever sent an entry is in no file. The page counts them before they go.
- **A file is taken back after "Remove all"**: that still works, and takes what is left of it, such as its games and groups.
- **Two admins at once**: the second one reads that the lists have changed.

## Measured

An event with 80 groups, 324 entries, 936 players in teams and 80 locked draws, on the development PC: 0.2 seconds until the page knows what goes, half a
second to remove it, and 0.03 for the list of uploads.

## What a list still cannot say

The page asks, or names the line, so nothing goes wrong without a word.

- A village that the site does not know, alone in a line of a text: the page asks which group it is. With `Village:` before it, it is understood.
- A name, and below it a village that the site does not know: that looks like two people.
- `1. Lions` with its players below it in lines without a mark: every line looks like a team, and the page says that there are only names of teams.
- A column with a name that nobody can know: the page says that it is not read.

## Not in this step

- Putting back what "Remove all" took, with one tap. The copy, or the server's nightly backup, is the way back.
- Removing several games at once.
