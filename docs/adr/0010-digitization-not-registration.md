# 0010: The site says "digitization", not "registration"

**Status**: Accepted 2026-12-22 (owner)

## Context

People in the community group read "registration" as if this website decided who takes part in the event. The owner:
"we should no longer use 'registration' word and replace it with 'digitization' everywhere on our website … make our
intent clear that we are digitizing records for simulation purpose."

## Decision

- No screen, shared message, printed sheet, Excel file or server message says "register" or "registration", or
  "पंजीकरण" in Hindi. The words are **digitize**, **digitization** and **entry**; in Hindi **डिजिटलीकरण** and
  **प्रविष्टि**.
- The footer, the event's front page, the start and the end of the form say that the site digitizes event records for
  simulation. The footer and the form add that the event organizer decides everything about the event and its fees.
- The page of the form is `/events/<slug>/digitize`. Links to `/register`, which people already shared, lead there.
- "Sign up" stays only for making an account.
- Names in the code, the database and the API stay as they are (`EventRegistration`, `OPEN_FOR_REGISTRATION`): nobody
  reads them on the site, and changing them would break phones with unsent changes.
- Entry numbers begin with `DIG-`. The old `REG-` numbers people already have still open.
- Excel files made before this still import: "Registration ID", "Registered" and the sheet "Registrations" are accepted
  next to the new names.

`apps/web/src/lib/words.test.ts` fails when the old word comes back into the texts.

## Consequences

- Specs and code comments still use the old word. Texts that staff type on the site are theirs; the test cannot see them.
- An entry on this site is a digital record. Whoever explains the event to people should say how to enter it officially,
  if the organizer wants more than this.
