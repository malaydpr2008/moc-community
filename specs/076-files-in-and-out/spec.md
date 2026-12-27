# 076: Files in and out

**Status**: Built 2026-12-26. The owner said yes on 2026-12-27; it goes live with the merge of `feat/files-in-and-out`.
**Decisions**: [0028](../../docs/adr/0028-one-layout-for-files.md) and the [decision log](../../docs/14-decision-log.md) of 2026-12-26, from 35.
**For an AI that writes the files**: [docs/16](../../docs/16-files-for-import.md).
**For whoever checks or repairs it**: [plan](plan.md) and [tasks](tasks.md).
Replaces the page for files with entries of [025](../025-category-blocks-excel-import/spec.md) and [027](../027-participant-sheet-workflows/spec.md). Builds on
[066](../066-one-way-to-make-lists/spec.md) (groups) and [0017](../../docs/adr/0017-final-lists-locked.md) (final lists).

**Input**: owner, 2026-12-26: "we need to do a full review for our import export pipeline. it has a lot of issues. we also need to draft a
better layout for games import export pipeline and improve api and ui for that, may be a better data models too that support csv , txt, md .
excel and all convenient format. we can also think about SQLite support later. our player and team import export pipeline has a lot of
issues. also create a guide document so my ai model can know exactly what and how to format files for making it upload friendly."

## The review: what was wrong

Every line was tried with a file on 2026-12-26, against the code that is live.

### Names and teams were damaged

| What somebody did | What came of it |
|---|---|
| Took out the list for everybody and brought it in again | A team called "Asha One, Bina Two, Chaya Three" with a player called "Lions". A pair became one person. Six people became nine |
| Took out the staff list and brought it in again | A team without players got a player with the name of the team |
| Brought in the real names for a team that had the letters A, B, C as players | The names came beside the letters. 312 such one-letter people are on the live site |
| Wrote "Lions," or "Tigers." | Two more teams. "tigers" renamed the saved team |
| Wrote a team without players | Refused |
| Brought the same simple list in twice | Everybody twice |
| Wrote one person in two games | Two people |
| Wrote "A & B" for a pair | One person called "A & B" |
| Filled in Hindi names by the number of the line, after an entry was added | People got the names of others, and it could not be taken back |
| Let Excel lose the Hindi letters | A person called "??? ??" was saved |
| Named no captain | The first player became captain, without a word |
| Marked one player of a team as "Withdrawn" | The whole team was withdrawn |
| Took a file back after one of its people was named as a helper from the next day on | The person was deleted, with the role |

### Files were not understood

| File | What came of it |
|---|---|
| Text, Markdown, OpenDocument, or CSV with semicolons, tabs or as "Unicode text" of Excel | Refused |
| A title above the names of the columns, or a column called "Player", "Captain" or "Shirt No." | "No name column" |
| A second sheet, for example one for each game | Ignored without a word |
| "Gents", "Mens", "18 to 40" | The group "Mix" or "Open", with a small warning. Women came into the men's group |
| Only the year of birth, `1985` | 7 June 1905 |
| "15/08/60" | 2060, and the person was refused |
| Two mobile numbers in one cell, or a number that Excel wrote as 9.87E9 | The person was lost, or got a wrong number |
| A column with values and no name | Ignored without a word |

### Games

There was no way to bring in or take out games and groups.

### The page and the API

- The page asked for four choices before the file, in the words of a programmer. A team of 13 was 13 cards.
- Each "leave out" sent the whole file again. Nothing made sure that what was saved is what was shown.
- The lines had other numbers than in Excel.
- Taking a file back left changed details and new groups behind. The members import could not be taken back at all.
- Two readers, one for entries and one for members, knew different words. A file of one page did not work on the other.
- A new name of a team's page never reached the event.

## The better layout

**One layout for in and out.** What the site gives out can be corrected and brought in again, and nothing else changes. It has two shapes that
say the same.

A list with headings, for teams and names. People and AI models write it without mistakes, and it can be sent as a message:

```text
# Rope pull
## Men
### Lions
- Arun One (C)
- Bharat Two (VC)
### Bears

# Table game
## Doubles
- Arun One (Rampur) & Asha Six (Sitapur)
```

A table, for Excel and CSV. One row is one person in one group:

| Game | Group | Team | Player | Role | Partner | Village | Mobile No. |
|---|---|---|---|---|---|---|---|
| Rope pull | Men | Lions | Arun One | Captain | | Rampur | 98765 43210 |
| Rope pull | Men | Bears | | | | | |
| Table game | Doubles | | Arun One | | Asha Six | Rampur | 98765 43210 |

**Games use the same layout**: settings stand below the heading of a game or group (`Age up to: 14`), or as columns, with one row for each group.
So a whole event with its games, groups, teams and names can be one file. A plain list of games is enough as well: `Rope pull: Men, Women`, one
line for each game below the word "Games", or a table with the columns that people use, such as Event name, Gender, Age group and Type.

Everything else that people write is read as well as possible: chats with numbers and emoji, one column for each team, one column for each
game with ticks, titles, sums, merged cells, headings in two rows. Where that leaves a doubt, the site asks.

## What happens with a file

1. **Read.** Any file becomes lines with cells. The numbers of the lines stay those of the file.
2. **Understand.** Each line becomes a game, a group, a team or a person with the place where it stands. A line that is not understood is kept
   with the reason.
3. **Find.** Games, groups, teams and people of the site are found by their names in both languages, then by the meaning of the words. Only one
   clear answer counts.
4. **Ask.** Everything else is a question with a suggestion. The same question for many names is asked once.
5. **Show.** Game by game and team by team: what is new, what changes, what to look at, what was left out.
6. **Save.** All or nothing, and only what was shown. If somebody changed the event meanwhile, nothing is saved, and the page shows the new state.
7. **Take back.** One tap takes a file back: people, entries, teams, games, groups and changed settings. What is in use stays, and the page names it: a
   team in a draw or in another event, with all its players, and people who got a role, points or a login meanwhile. Files that build on each other go
   from the newest to the oldest, and then nothing of them is left.

## Requirements

**Files**

- **FR-001** Excel (`.xlsx`, `.xlsm`), OpenDocument (`.ods`), CSV with commas, semicolons or tabs in UTF-8 or UTF-16, text, Markdown and JSON are read, JSON
  also with things inside each other. What counts is the content, not the name of the file. Old Excel, PDF and photos get an answer that says what to do.
- **FR-002** Text can be pasted instead of a file.
- **FR-003** All sheets are read. The name of a sheet can name the game or the group, and since
  [077](../077-clean-up-after-a-wrong-file/spec.md) also a new game.
- **FR-004** Titles, empty lines, sums, repeated headings and columns of serial numbers do no harm.
- **FR-005** Nothing goes away without a word. Every line that was not taken is shown with its number and the reason, and so is every column that was
  not used or has no name.
- **FR-006** A table without names for its columns is refused, not guessed.
- **FR-007** Columns with Aadhaar, PAN or passport numbers are never read. The page names them.

**Names**

- **FR-008** Commas, points, stars, numbers and counts at the ends of a name are taken off. A mobile number, email or birth date beside a name never
  becomes part of it.
- **FR-009** Letters, numbers, "TBD" and names with lost letters are nobody.
- **FR-010** A name in both languages fills both fields.
- **FR-011** A year alone gives the age and no birthday. Words of a group that the site does not know are asked, not replaced by "Mix" or "Open".

**Teams and people**

- **FR-012** A team can come without players. Names, captain, other roles and the page of the team are filled from the file.
- **FR-013** When real names come for a team that has single letters, the letters leave, unless they stand in a match that has begun.
- **FR-014** Nobody leaves a team without being asked, and nobody becomes captain without being named. A team has one captain, also on its own page: whoever
  was it there before hands it on.
- **FR-015** One name in several games is one person after one question. Two people with one name stay two. When a file gives somebody another village
  than the person of this name who already plays in the same team or group, the page asks. Anywhere else it says that there is another one of this name.
  A name in a team, or the two names of a pair, mean who plays there now, also when others have the same name. A name that stands twice in one team or
  group counts as one person, and the page names it. So it does when somebody has two partners.
- **FR-037** Lines with one name that contradict each other (village, father, mobile number, sex, birth date) are different people, and a person of the
  site is never taken for two of them. A line that could be about several of them is asked about, with these people as the choices. Ages more than two
  years apart are asked about. When two lines are about one person, the first one counts; what the other says differently is named, never its value.
- **FR-016** Names and details that the site has already stay. The page lists what differs, and the person who uploads decides.
- **FR-017** A new name of a team's page also changes the team in events that are not over. Results of past events keep the old name.
- **FR-029** "Withdrawn" beside one player is about that player. The whole team withdraws only by its own line, or when all its lines say so and nobody
  else plays in it. The two of a pair have one status. "Digitized" never takes a check-in back. Somebody who withdrew and is in the list again plays
  again, and the page shows it.
- **FR-030** A player who is only a typed name gets a card when a file knows more about the person, be it only a mobile number. What a file changes about
  an entry, its status, title or note, is shown before it is saved.
- **FR-033** Who is disqualified stays out until a file says otherwise. When two lines say different things about one person, being out counts, and
  the page names it.
- **FR-034** With whom somebody would like to play has its own column, "Wished partner". It makes no pair.

**Games and groups**

- **FR-018** Kind, way of counting, ages, for whom, who takes part, places, players in a match, last date and rules can come in and go out.
- **FR-019** What was already played, or has entries, is not changed by a file. The page says so.
- **FR-031** The everyday ways to write down games are read. What stands below "Format", "Type" or "Category" decides which setting it is: "Singles",
  "Knockout" or "Cultural". A file without people asks about a new game only when its name is close to a known one.
  Since [077](../077-clean-up-after-a-wrong-file/spec.md) the words of one group can stand in two lines, `Men` and below it `Singles`.
- **FR-032** A setting that this game or group cannot have, or that contradicts another one, is named and not saved. One age alone changes that age only.
- **FR-035** Two lines of a list of games are two groups, and so are two names in a list of people. A new game gets both. When only one of them is on the
  site, the page asks about the other, even if its words fit the first. "Men" is short for "Men singles" only when the file has a list of the games.
  A name with one wrong letter beside the right one is asked about, also when the game is new. The same counts for games: "Ball" and "Small ball" are
  two in a list of the games, and a question without a proposal in a list of people.
- **FR-039** Numbers in the name of a group are ages only when they are meant so. "Class 1 to 5", "Round 1-2" and "100-200 m" are not.

**Checking and saving**

- **FR-020** A check saves nothing. Saving needs every question answered and the result that was shown.
- **FR-021** The same file twice changes nothing the second time. Nor does any file that the site gave out.
- **FR-036** Files taken back from the newest to the oldest leave the event as it was before the first one. An older file waits while a newer one names or
  changes something of it, and the page says for which one. What somebody changed by hand since stays, and the page names it.
- **FR-022** Only site admins bring files in and take them out. Locked lists stay locked for everybody else.
- **FR-023** The whole upload is one line in the history, without private details.

**Taking out**

- **FR-024** Excel, CSV or Markdown, for all games, one game or one group, in English or Hindi.
- **FR-025** The list for everybody has names, villages, teams, roles and person numbers (public since [037](../037-person-number-and-same-person/spec.md)) of
  those who take part, and nothing private. A test proves it. The staff list has the details too, and those who are out. An old entry of somebody who
  takes part in the same group by now does not stand in it. In the text for everybody a person number stands only beside people who share a name.
- **FR-038** Groups, teams and games can have each other's names. Below the heading of a game its own groups come first, and below a known game and a
  group a heading is a team. In the text that goes out, a heading that somebody could take for something else says what it is: `## Group: Rope pull`.
- **FR-026** An empty sheet has lists to choose from, with the games and groups of this event. The sheet of games has them for the settings, so a plan of
  games can be filled in by hand, also in an event that has none.

**The guide**

- **FR-027** The guide for an AI model can be copied with one tap. It has the names of the games and groups of this event, and its words come from
  the reader itself, so the two never disagree.

**Members**

- **FR-028** The import of members reads the same files with the same words. The example row of its sheet is nobody.

## The page

"Import and export" stands in the menu of the event, with three parts: Bring in, Take out, Earlier uploads. "Bring in" begins with the file or the pasted
text. No choice comes before it. The check says in one line what is new, then the questions, then the button "Save". Below it stands what changes,
game by game. Lines that were left out can be copied as text and given to the AI that wrote the file. "Earlier uploads" names the games of each file,
because pasted lists have no name to tell them apart.

## The API

All addresses are below `/api/v1/festivals/<slug>/files/`, for site admins only, and no answer may be kept.

| Address | What it does |
|---|---|
| `POST check/` | Reads a file or a text and answers with what it would do. Saves nothing |
| `POST` | Saves. Needs the answers and the seal of the check. `409` with a new check when something changed |
| `GET entries.xlsx`, `.csv`, `.md` | Teams and names. `?for=staff` with details, `?hindi=1` with both languages, `?game=`, `?group=` |
| `GET games.xlsx`, `.csv`, `.md` | Games and groups with their settings |
| `GET empty.xlsx` | The empty sheet |
| `GET guide.md` | The guide with the names of this event |

The addresses of before still work, for the pages that use them.

## The data model

The review found the tables for games, groups, teams, squads and roles right. The files did not use them: no file could name a captain, a role, a squad
or a setting. So only one field is new, `RegistrationImport.more`. It keeps what a file made and changed besides entries and people, so that it can
be taken back, which version each entry had before and after, and on which earlier files this one builds.

Of a person it keeps which places were empty before, and the old name and village if the file replaced them. Everybody can see those two. An old age,
mobile number or other private detail is never kept there, and of a staff note only a fingerprint. So these cannot be put back when a file replaced
them. For details of a person the page says so before saving, and it names whatever stays when a file is taken back.

## Edge cases

- **An empty event**: games that the library knows are recognized, other names are new games. A lone word above ticks is asked, because it can also be
  "Present".
- **A game that has begun**: its names can be corrected, but no entry, team or group is added.
- **More games than one person may join**: asked once for everybody.
- **A mobile number that a whole house shares**: people are told apart by their names.
- **No answer from the server while saving**: the page does not know what happened. It says so and reads the file again first.
- **Two admins at once**: the second one gets the new state and nothing is saved twice.
- **"Event: …" above a list** is the day itself. Only when nothing else names a game, as in athletics, is it the game.
- **A list with a correction for one player**, such as `Dev Four | Status: Withdrawn` below the team: the page asks whether this player leaves. All
  others stay.

## Measured

1,201 lines with 100 groups, 72 teams and 936 players, on the development PC: check 1.6 to 2.9 seconds, saving 7 to 8, taking back 2 to 4.5, taking out 0.2.
The check of a whole event with 296 places stood on the page after half a second.

## Not in this step

- **SQLite.** The owner wants to think about it later. As a file it needs one more function in `core/files.py` that gives each table as a sheet, and one that
  writes it. The layout stays. A foreign database file must be opened for reading only and without its own code.
- Matches, times and results in a file.
- Taking back an import of members. The check before it shows every row. (Since [077](../077-clean-up-after-a-wrong-file/spec.md) it can be taken back.)
- A list of all members to take out. Entries of an event can be taken out with their details.
- Old Excel (`.xls`), PDF, Word and photos. The guide tells an AI how to turn them into a list.

## Still open for the owner

1. The 17 team names on the live site that end with a comma (34 of 2026-12-26). A file with "Lions" finds the saved team "Lions,", and the saved name stays
   as it is. After "Start fresh" they are gone, and a file no longer makes such names.
2. Whether event admins may bring files in too. Today only site admins may.
