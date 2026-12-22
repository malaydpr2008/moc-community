# What the site does today: limits, repeat people and sheets

This is the state before the work of this spec. Checked on 2026-12-22 on `main` (`c217830`), by reading the code and by running the real template, preview, import and export in a test with made-up people. Live event facts come from its public pages. Requirement numbers are from [spec.md](spec.md).

## Test results: cultural and fun game sheets

| Case | Result today | Requirement |
|---|---|---|
| Drawing, Poetry or tug of war with only the game and the person's details | Works: the game has one group, so it is chosen | Keep |
| Singing or Dance with only the game and the person's details | **Refused**, "missing format", because there are two groups | FR-020 |
| Singing with format "Duet" | **Refused**; only "Doubles" or the category name works | FR-020 |
| Solo row with "Singles", or with category "Open to all" | Works | Keep |
| Duet with the partner only in the partner column | Imported as "looking for a partner". **The partner gets no record**, so no fee and no limit | FR-013 |
| "Asha Devi", "Aasha Devi" and "आशा देवी" on one phone, with the same father and village | **Three separate people, no warning** between the spellings | FR-014 |
| Same name with a different father, village and phone | Kept separate, with a "possible duplicate" warning | Keep |
| Same person on several rows with the same spelling | One person | Keep |
| Two players with the same tug of war team name | One team | Keep |
| Man in a women-only game | Warning only; imported | FR-022 |
| Cultural limit 1, three cultural rows | Warning on each extra row; import refused until those rows are skipped or an organizer allows them all at once | FR-022 |
| Games limit 1, one fun game and one main game | **Wrong warning, "2 of 1"**: the import counts the fun game | FR-008 |
| Staff export uploaded again without changes | 12 rows, nothing added | Keep |

The test did not check invoices after an import, a sheet of 500 rows, or PostgreSQL. The build must cover them.

## Template and exports

| # | Gap | Evidence | Requirement |
|---|---|---|---|
| S1 | The examples take the first game by name and show "Doubles, Mix" even if that game has only one women's solo group | `export_registration_template_xlsx` | FR-019 |
| S2 | The Reference sheet lists all category names together, not by game. "Open to all" appears once for seven events | same | FR-019 |
| S3 | No column for the title of a song, poem or speech, although an entry can store one | `EventRegistration.performance_title` | FR-021 |
| S4 | No number that ties a row to a person, except in the translation sheet | staff export columns | FR-025 |
| S5 | The preview lists rows, not people | `registration-excel-panel.tsx` | FR-022 |
| S6 | Rows with problems can't be downloaded to be corrected | same | FR-023 |

## Limits

| # | Gap | Evidence | Requirement |
|---|---|---|---|
| L1 | Two separate limits, for games and for cultural events, that don't know about each other | `caps.py` | FR-007 |
| L2 | The sheet import has its own copy of the rule, and it differs from the main one | `registration_excel.py`, near line 2957 | FR-009 |
| L3 | On the public form, someone who only looks like a known person gets a warning for staff. This is right, but the staff decision is not remembered | `intake.py` | FR-015 |
| L4 | A duet partner typed as a name is stored as text, so the limit never sees them | `intake.py`, `guest_name` | FR-013 |

## Repeat people

| # | Gap | Evidence | Requirement |
|---|---|---|---|
| P1 | Names must be spelled exactly the same to match | `_same_identity_with_namesake_isolation`, `find_member_matches` | FR-014 |
| P2 | Two people without accounts can't be joined. The present tool only joins a person without an account into one with an account, and nearly everyone imported has none | `merge_guest_into_profile` | FR-016 |
| P3 | No list of possible repeats, and no "different people" answer | not in the code | FR-015 |
| P4 | A join can't be undone | `merge_guest_into_profile` | FR-017 |

## Payment

| # | Gap | Evidence | Requirement |
|---|---|---|---|
| M1 | The event offers cash at the venue or a receipt photo, not both | `Festival.PaymentMode` | FR-002 |
| M2 | Receipt uploads are refused while the event is set to cash | `submit_payment_receipt` | FR-002 |

## Live event on 2026-12-22, before the fee and limit were set

- All seven cultural events (Poetry, Singing, Speech, Dance, Drawing, Mehndi, Rangoli) charge 0 rupees. The cultural limit is empty and the games limit is 2.
- Payment is set to cash at the venue.
- The cultural events and fun games had 1 entry in total, in Mehndi. Few people are affected if the fee is set now.
- All fun game groups are for one gender: tug of war for men, the other three for women.
