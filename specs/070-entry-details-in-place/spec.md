# 070: Correct an entry where it stands

**Status**: Built 2026-12-25.
**Decisions**: [decision log](../../docs/14-decision-log.md) of 2026-12-25, 23 to 25.

**Input**: owner, 2026-12-25: "also prepare on place editing for other games entries, to put village info at least. i am not able to add details
to guest entries right now."

The pencil beside an entry opened only the staff notes. A guest got a name and nothing else.

## Requirements

- **FR-001** The pencil beside an entry opens a form with name and village. "Phone, age and more" also has phone, age, gender and the Hindi
  name and village.
- **FR-002** It works for guests and members, in every game and programme. A pair or team shows each of its people.
- **FR-003** The box of the village offers the villages that are already in use, so that one village keeps one spelling.
- **FR-004** "Add guest" also asks for the village. It may stay empty.
- **FR-005** The village stands under the name in the list.
- **FR-006** Only site admins may do it, as with everything about entries. Private details come from an address of their own that no browser
  keeps.
- **FR-007** If somebody else changed the same person since the form was opened, nothing is replaced and the page says so.
- **FR-008** The staff notes are in the same form.
- **FR-009** A corrected name also changes in the name of a pair or team that is made of its players, in both languages and in whatever order
  they stand. A team with a name of its own keeps it.

## Edge cases

- The person plays several games: the change counts in all of them, because it is one person.
- No answer from the server: the page says that it is not saved and keeps what was typed.
