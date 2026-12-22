# Implementation Plan: One number for each person, birth date from a calendar

**Date**: 2026-12-22 | **Spec**: [spec.md](spec.md) | **Decision**: [0008](../../docs/adr/0008-one-person-one-number.md)

## The number

- `PersonNumber` holds every number ever given. Its key is the number, so the database never gives one twice.
  `MemberProfile.person_no` is the current one. It is shown as `P-0427`.
- A card gets its number when it is first saved. The migration numbers everyone who is already there, oldest first.
- Joining two cards moves all numbers to the kept card, so old papers and links still open the right person.
- A card made without internet has no number until it reaches the server.

## The same person

One rule, `surely_same` in `accounts/services/name_match.py`. All of these must hold:

1. The birth date is the same.
2. The name is spelled the same. Another spelling of the same first name counts only when both genders are known and
   equal, because twins are often called Manish and Manisha.
3. The mobile, the email, or both father's name and village are the same.
4. No detail filled in on both cards disagrees.

| Where | What happens on a sure match |
|---|---|
| Public registration | Added to the person without staff. No detail of the card changes, and the sender is not told |
| Bringing in a sheet | The row goes to the person. The preview says so, and the saved spelling stays |
| "It's me" | Approved without staff, but father and village are not enough: neighbors know them |
| People page | Listed first, as "almost certainly one person". Staff still press the button |

A repeated entry or a passed limit always waits for staff. The same birth date with the same mobile or father, but
another first name, is shown to staff as "twins, or the same person?".

**Removed**: the public form asked the server whether "someone with similar details" exists, and showed the answer. That
told strangers which mobile belongs to whom (FR-011). The question and its address are gone.

## The calendar

`BirthDateField`: decade, year, month, day. That is five taps with the one that opens it. It opens inside the page, works
with arrow keys, Enter and Escape, and offers no future dates. "I don't know the date" leads to the age. The logic is in
`lib/birth-date.ts`. All five forms use it: registration, profile, member card, staff correction, suggested correction.

## Sheets

- New column "Person No.". It wins over the name, unless the name in the row is clearly another person's.
- A date such as `05-04-1990` is read as day-month. The preview shows it with the month as a word and marks it.

## Checks

API tests on SQLite, the data migration on PostgreSQL 17 forward and back, web types, lint, texts, unit tests and build,
and a browser run at 360 px in both languages, also with the keyboard.
