# Plan: 076 Files in and out

For whoever checks, repairs or extends it. The [spec](spec.md) says what it does and why.

## The way of a file

```text
core/files.py          any file or text → sheets → lines with cells and their numbers
core/filewords.py      the words above a column, the same for every import
core/names.py          what a name, a date, a sum or a stand-in is

events/services/files/
  words.py             what the words in a cell mean: singles, women, under 18, captain, yes
  fields.py            which fields belong to a game, a group, a person
  cells.py, lines.py   one cell, one line of a list
  ticks.py             columns that hold only ticks, headings in two rows
  reading.py           lines → items: game, group, team, player, entry. Knows nothing about the database
  finding.py           what the event has, and which of it an item means. The questions
  people.py            items → teams with their players, pairs, single people
  games.py             making and changing games and groups
  bring.py             the import itself: plan, questions, result, saving
  undo.py              taking back what `import_undo.py` does not know
  takeout.py           what goes into a file; writing.py how Excel, CSV and Markdown write it
  guide.py             the guide, with the words of words.py and the names of the event
```

`views_files.py` and `serializers_files.py` are the API. The page is `components/domain/event-desk/files/`, its logic `lib/events/files.ts`.

## Decisions that are easy to break

- **A check is a save that stops.** `check_file` and `save_file` run the same code in one transaction. The check stops before the first person is saved and
  takes everything back. Never write a second way that only guesses what a save would do.
- **The seal** is made of the result. Saving compares it, so the answers and the language of the last check must be sent again unchanged.
- **People go through the older engine.** `registration_excel.py` finds and saves people, with all its rules about namesakes, shared numbers and limits.
  The new code gives it clean rows and turns its warnings into questions. It was too large and too well tested to write again a week before the event.
- **Who a line means** is looked for in this order: person number, mobile number, email, village or father, birth date (all in the engine); then the
  same pair, team or group (`_known_people`), where whoever says the most things alike comes first; then `_ask_who`. Before it asks, `_by_person` puts the
  lines of one name into people: lines that contradict each other never go together. The id of a question and the value of a choice come from what tells
  the person apart, not from a number, so that an answer cannot slip to somebody else.
- **`reading.py` never asks the database.** It gets `Known`, the names the site has. So a list can be tried without an event.
- **Tables have one way.** A sheet, a CSV and a Markdown table go through the same function, `_rows`.
- **A new word** goes into `filewords.py` (above a column) or `words.py` (in a cell). The first two words of each row are the ones the site writes.
- **Nothing is dropped silently.** Whoever skips a line calls `_leave` with a reason. A new reason needs its text in both languages, `desk.files.why.*`.
- **An export is an import.** `test_files_out.py` brings every file that goes out in again and expects no change. `test_files_again.py` does it with an
  event that has seen some days: teams that went and came again, somebody who is out, longer texts.
- **Headings are read before they go out.** A group can have the name of a game. So `_make_clear` in `writing.py` gives all headings to the reader, once
  as a site that knows only the library of games and once as one that also has the games of this event. A heading that comes back as something else gets
  its word in front, `## Group: …`. A new rule in `Known.kind_of` therefore needs nothing in the writer.
- **Versions tell who changed an entry last.** `more["steps"]` holds the version of each entry before and after an upload, and undoing adds its own step. So
  `_Steps` in `import_undo.py` can tell a change by hand from one of a later upload. Whoever changes an entry in an upload must raise its version.
- **An upload knows on which earlier ones it builds.** `more["on"]` holds the uploads whose games, groups, teams or entries it names or changes, and
  `undo_import` refuses with `LaterFirst` as long as a newer one builds on this one. Whoever saves something new in an upload adds it to
  `AddedByImport.speaks_of`, also when it changes nothing there.
- **A place in a team keeps its id.** A player who was taken out comes back with the same id when the file is taken back. An older upload finds it by that id.
- **The words in a column can decide what it is.** People write "Format", "Type" and "Category" above very different things: see `setting_of` in
  `words.py`. "Gender" and "Age" say for whom a group is in a table without people, and are about a person in every other one.
- **A list of games and a list of people look alike.** `- Men singles` is a group and `- Asha One` a person. `_place_item` and `_groups_in_line` in
  `reading.py` take a line for a game or a group only when its words say a group, the site knows the game, or "Games" stands above.

## Tests

| File | What it holds |
|---|---|
| `test_files_in.py` | Teams, pairs, single people, questions, saving, two admins at once |
| `test_files_ways.py`, `test_files_chats.py` | More than 100 ways in which people write lists |
| `test_files_ticks.py` | Columns with ticks, headings in two rows, columns without a name |
| `test_files_cases.py` | Limits, matches that have begun, two languages, the lists of before |
| `test_files_games.py` | Games and groups |
| `test_files_game_lists.py` | Everyday lists of games, and settings that do not fit |
| `test_files_out.py` | What goes out, private details, and the way back in |
| `test_files_again.py` | The same for an event that has seen some days, also into another event |
| `test_files_undo.py` | Taking back, also several files that build on each other |
| `test_files_api.py` | Rights, limits of size, answers |
| `core/tests/test_files.py` | Odd Excel, OpenDocument and JSON files |
| `test_files_guide.py` | The examples of the guide are read as the guide says, and `docs/16` is up to date |

After a change of the guide or of the words: `uv run python manage.py files_guide > ../../docs/16-files-for-import.md` in `apps/api`.
