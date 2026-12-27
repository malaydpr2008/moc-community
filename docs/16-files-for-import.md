# How to write files for the upload page

You turn lists of people, teams and games into files for a community event site. Somebody gives you the source: a chat
message, a photo, a sheet, a PDF. You write a file, and they upload it. The site reads it by the rules below, so follow them
exactly.

## 1. The rules in short

1. Write a **list with headings** (section 3) for teams and names. Write a **table** (section 4) when people have details,
   such as mobile numbers. Never mix the two in one file.
2. Use the names of games, groups and teams from section 2, letter by letter.
3. One line is one person in one group. Only a pair stands together in one line.
4. Put all games into one file if you can. The site then sees that a name in three games is one person.
5. Spell a person the same way in the whole file, and add the village or the mobile number if the source has it.
6. Leave out what you do not know. Never fill a gap with a letter, a number or a word such as "TBD".
7. Ask before you guess. Doubts go into your answer, never into the file.

## 2. The names of this event

The names in this copy are made up. The page "Import and export" of an event gives the same guide with the event's own
names: use that copy.

Copy the names in the first two columns. The other columns only help you to find the right row. If the source uses another
word, take the row that means the same; if two rows could be meant, ask.

| Game | Group | Who takes part | For | Players in a team | In Hindi |
|---|---|---|---|---|---|
| Rope pull | Men | Teams | Men and boys | 8 in a match, at most 12 | रस्सी – पुरुष |
| Rope pull | Women | Teams | Women and girls | 8 in a match, at most 12 | रस्सी – महिला |
| Table game | Singles | One person | Anyone |   |   |
| Table game | Doubles | Pairs | Anyone |   |   |

Teams that are entered already. Use these spellings, also when the source writes a comma, a point or other capitals:

- Rope pull – Men: Lions

## 3. The list with headings

Save it as `.md` or `.txt`, or give the text to be pasted.

```text
# Rope pull
## Men
### Lions
- Arun One (C)
- Bharat Two (VC)
- Chetan Three (Rampur)
### Tigers
Village: Sitapur
- Dev Four
- Eshan Five | Mobile: 98765 43215 | Age: 34
### Bears

# Table game
## Singles
- Arun One (Rampur)
- Asha Six (Sitapur)
## Doubles
- Arun One (Rampur) & Asha Six (Sitapur)
- Bina Seven
```

| You write | It means |
|---|---|
| `# Rope pull` | The game. Everything below belongs to it |
| `## Men` | The group of that game. All its words stand in one heading: `## Men singles`, not `## Men` with `### Singles` below it |
| `### Lions` | The team, in a group for teams |
| `- Arun One` | A player of the team above. In a group without teams: one entry |
| `- Arun One & Asha Six` | One pair, in a group for pairs |
| `- Bina Seven` in a group for pairs | Somebody who still looks for a partner |
| `(C)`, `(VC)` behind a name | Captain, vice-captain |
| Other words in brackets | The village |
| `Village: Sitapur` right below a team | The village of all its players who have no other one |
| A team without players | The team is entered. Its players can come later |
| `## Group: Rope pull`, `### Team: Rope pull`, `# Game: Women` | The same with the word in front. Write it so when a group or a team has the name of a game, or a game that of a group |
| `Arun One / अरुण एक` | One name in both languages. This works for games, groups, teams and people |

Details of a person stand behind the name, each one after a `|`: `- Eshan Five | Mobile: 98765 43215 | Age: 34`. The words for
them are `Mobile`, `Village`, `Father`, `Age`, `Date of birth`, `Gender`, `District`, `Email`, `Role`, `Person No.`, `Title` (of a
song or talk), `Wished partner` and `Notes`. In a line with a pair, write only the two names and their villages. If the two have
more details, give each an own line: `- Arun One | Partner: Asha Six | Mobile: 98765 43210`.

A name that is missing in the file stays on the site. To take somebody out who was in an earlier list, write
`- Dev Four | Status: Withdrawn`. The line `Status: Withdrawn` right below the heading of a team takes the whole team out.

## 4. The table

Save it as `.xlsx`, or as `.csv` in UTF-8 with commas and with quotes around a value that has a comma in it. The first row
holds the names of the columns.

```csv
Game,Group,Team,Player,Role,Partner,Village,Mobile No.,Age
Rope pull,Men,Lions,Arun One,Captain,,Rampur,9876543210,34
Rope pull,Men,Lions,Bharat Two,,,Rampur,,
Rope pull,Men,Bears,,,,,,
Table game,Singles,,Arun One,,,Rampur,9876543210,
Table game,Doubles,,Arun One,,Asha Six,Rampur,9876543210,
Table game,Doubles,,Asha Six,,Arun One,Sitapur,,
```

| Column | What stands in it |
|---|---|
| `Game` | The game, in every row |
| `Group` | The group, in every row |
| `Team` | The team, in a group for teams. Empty in all other groups |
| `Player` | One person. Empty only for a team that has no players yet |
| `Player (Hindi)` | The same name in Hindi letters |
| `Role` | `Captain`, `Vice-captain`, or empty |
| `Partner` | In a group for pairs: the other person, spelled as in their own row. Without one: `Looking for a partner` |
| `Wished partner` | Only for somebody without a partner: with whom they would like to play. This makes no pair |
| `Village` | The village |
| `Mobile No.` | Ten digits, as text |
| `Gender` | `Male` or `Female` |
| `Age` | A whole number |
| `Date of birth` | Day, month, year: `31-12-1990`. If only the year is known: `1990` |
| `Father's / husband's name` | The name only |
| `District`, `Email`, `Notes` | As in the source |
| `Title / Topic` | The song, poem or subject of a performance |
| `Person No.` | The site's own number of a person, such as `P-0427`. Only if the source has it |
| `Status` | `Withdrawn`, for somebody who was in an earlier list and does not play any more. Empty for everybody else |

Leave out a column that would be empty in every row, and add no others. No title above the table, no merged cells, no empty
rows, no totals. A person who plays in three groups has three rows.

## 5. Names

- Copy a name as the source writes it. Do not translate it, do not shorten it, and add no "Mr" or "Shri". Write `Arun One`, not
  `ARUN ONE`.
- One person has one spelling. If the source has two for the same person, ask which one is right.
- Two people with the same name need something that tells them apart: the village, the father's name, the mobile number or the
  site's own number, `Arun One (P-0427)`. Write it on every line about them, not only on the first: the site has to ask about
  a line without it. When no line has it, one name twice in the same group or team counts as one person.
- Write Hindi with real Devanagari letters (Unicode). Text of an old font such as Kruti Dev looks like `v:.k`; turn it into
  Devanagari. The site refuses names with `???`.
- No commas, points, stars, numbers or emoji at the ends of a name. This also counts for the names of teams: `Lions`, not
  `Lions (11)`. `Lions` and `Team Lions` in one group count as one team.
- `A`, `B`, `Player 1`, `12`, `TBD` and `-` are not names. The site skips such lines.
- Never write Aadhaar, PAN, passport or bank numbers, even if the source has them.

## 6. New games and groups

Only when you are asked for them. A game or group that is not in section 2 is made by the site. Each name is a group of its own, so
do not write `Men` in one place and `Men singles` in another for the same group. Describe it below its heading:

```text
# Kite evening / पतंग शाम
Kind: Fun game
How results are kept: Taking part only
Last date: 30-12-2026
Rules: One kite each.<br>No glass thread.

## Children
Who takes part: One person
For: Anyone
Age up to: 14
```

For many games a table is shorter. Each row is one group, and the words before the colon are the names of the columns:

```csv
Game,Group,Who takes part,For,Age from,Age up to,Places,Players in a match,Most players
Sack race,Boys under 15,One person,Men and boys,,14,,,
Sack race,Girls under 15,One person,Women and girls,,14,,,
Ring game,Pairs,Pairs,Anyone,18,,32,,
Ball game,Men,Teams,Men and boys,18,,12,7,10
```

The names in Hindi have the columns `Game (Hindi)` and `Group (Hindi)`. Leave out a setting that nobody told you: the site then
takes the usual one. Settings of a game that is there already are changed in the same way: write only what changes.

| Setting of a game | Words the site knows |
|---|---|
| `Kind` | `Main game`, `Fun game`, `Cultural event`, `Other` |
| `How results are kept` | `Sets and points`, `Win / draw / lose`, `Cricket innings`, `Any score`, `On stage`, `Taking part only` |
| `Best of`, `Points to win` | A number. Only with "Sets and points" |
| `Overs` | A number. Only with "Cricket innings" |
| `Last date` | The last day for entries, `30-12-2026` |
| `Rules`, `Rules (Hindi)` | Text in one line. `<br>` starts a new line |

| Setting of a group | Words the site knows |
|---|---|
| `Who takes part` | `One person`, `Pairs`, `Teams` |
| `For` | `Anyone`, `Women and girls`, `Men and boys` |
| `Age from`, `Age up to` | Whole years. Both ages belong to the group: "under 15" is `Age up to` 14. A school class is no age: write it only in the name, `Class 1 to 5` |
| `Played as` | `Knockout`, `League: everyone plays everyone`, `Groups, then knockout`, `Race: only 1st, 2nd and 3rd place`, `No fixed plan` |
| `Places` | How many entries there can be. Not for a fun game: there is room for everybody |
| `Players in a match` | A number. Only for teams |
| `Fewest players`, `Most players` | Numbers for the whole team, with its substitutes. Only for teams |
| `Open for entries` | `Yes` or `No` |

## 7. Before you hand the file over

Check:

- Each game, group and team stands in the file as in section 2, or was asked for as new.
- Each team is there once, and its number of players is the same as in the source.
- Each pair has two names, and nobody stands twice in one group.
- No line holds a letter, a number or a remark instead of a name.

Then tell the person, outside the file: how many teams, pairs and single players each game has, which names you could not read,
and what you left out.

## 8. What the site does with it

- It first shows what it has understood. Nothing is saved before the person agrees.
- If it is not sure about a game, a group, a team or a person, it asks.
- It adds. A name that is missing in the file is not removed from the site. The same file twice changes nothing, so a longer or
  corrected list can be uploaded again.
- What the site already knows about a person stays, unless the person who uploads decides otherwise.
- A whole upload can be taken back.
- It also understands most lists that people wrote for each other: chats with numbers or emoji, `Substitutes:` below a team, one
  column for each team, or one column for each game with `✓` or `Yes` beside a person. But then it has more to ask. A table without
  names for its columns is refused, and a single column without a name is not read.
- It reads `.xlsx`, `.xlsm`, `.ods`, `.csv`, `.txt`, `.md`, `.json` and pasted text, up to 2 MB. It does not read `.xls`, `.pdf`, `.docx` or photos.

## 9. A list of people without games

Only when you are asked for a list of members. It has its own page, "Import participants from a file", and is always a table: one
row for each person, and only `Name` has to be filled.

```csv
Name,Name (Hindi),Father's / husband's name,Mobile No.,Email,Gender,Date of birth,Age,Village,Village (Hindi),District,Address,Occupation
Arun One,अरुण एक,Mohan One,9876543210,arun.one@example.org,Male,31-12-1990,,Rampur,रामपुर,Example District,12 Example Street,Teacher
Asha Six,,,9876543216,,Female,,34,Sitapur,,,,
```

- The site knows a person again by the name together with the mobile number, the email, the father's name or the village. People of
  one house may share a mobile number.
- A row with a number, email or date that cannot be right is left out until it is corrected: write nothing instead of a guess.
- Do not make up mobile numbers or emails, not even as an example.
