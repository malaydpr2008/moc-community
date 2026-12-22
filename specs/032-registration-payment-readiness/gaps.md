# Registration and management gaps

Checked on 2026-12-22 against `main` at `74e2b63`, the public pages of the live site, and the organizers' notice.
Code findings come from reading the code, except C7 and C8, which a test confirmed. Staff-only screens of the live site were
not checked.

**Level**: *Blocks opening* = fix before sharing the link. *High* = fix in the same release. *Later* = before the event.

## A. Live event settings (no code needed)

| # | Level | Now | Should be |
|---|---|---|---|
| A1 | Blocks opening | Entries close on 31 December, 1:22 am | End of 23 December |
| A2 | Blocks opening | Every fee is 0 | 100 rupees for the main games and tug of war |
| A3 | Blocks opening | Poetry, Singing and Speech have no groups, so nobody can join them | At least one group each |
| A4 | Blocks opening | Volleyball, tug of war, the races, musical chairs, dance, drawing, mehndi, rangoli and discussion are missing | Added; the fun games and tug of war outside the two-game limit |
| A5 | Blocks opening | No payment instructions | "Pay in cash at the venue to the organizing samaj" |
| A6 | High | No coordinator contacts | The coordinators who agree to be shown |
| A7 | High | Badminton and table tennis have 25 groups each, carrom has 30; most are empty | Only the groups being played |
| A8 | High | Cultural limit is one event per person | No limit (FR-013) |
| A9 | High | Talent nominations are closed, though the notice asks for them | Open, with a last date |
| A10 | High | Poetry has no own last date or "my own work" confirmation (both already supported) | 25 December, confirmation on |

## B. Sign-up

| # | Level | Gap | Evidence | Requirement |
|---|---|---|---|---|
| B1 | Blocks opening | No payment step in the sign-up, and the status page shows no fee or payment | `register/page.tsx`, `register/status/page.tsx` | FR-001, FR-002 |
| B2 | Blocks opening | A single player joining a team game becomes a team of one when approved, and the form can't take a team name or players | `intake.py`: `evaluate_intake` clears `partner_name` for teams; `_new_entry_for_item` | FR-014 |
| B3 | Blocks opening | The hidden robot trap answers with a made-up number and saves nothing. If a phone fills it automatically, a real person is lost without knowing | `IntakeSubmitView` returns `REG-000000` | FR-021 |
| B4 | Blocks opening | Only 15 sign-ups a minute per internet address. Many people on one mobile network or Wi-Fi can share an address | `intake_submit` in `base.py` | FR-020 |
| B5 | High | Places and game limits are checked before saving, with no lock, so two people at once can pass both checks | `evaluate_intake`, `submit_intake` | FR-019 |
| B6 | High | The public form ignores the signed-in member and makes a new guest card | `submit_intake` is not given the user | FR-023 |
| B7 | High | The event's opening time is not checked by the public form | `module_is_registration_closed` | FR-029 |
| B8 | High | Only the name is required. Without father's name, village or phone, staff can't tell people apart | `IntakeSubmitSerializer` | FR-022 |
| B9 | High | Everyone already on the list who signs up again waits for staff, which will be many people | `possible_duplicate` in `evaluate_intake` | FR-024 |
| B10 | High | The form does not keep answers and has no offline message | `register/page.tsx` | FR-026 |
| B11 | High | No path for late names after closing | `submit_intake` refuses | FR-029 |
| B12 | High | Nothing warns the organizer before opening with missing groups or fees | `set_festival_registration_state` | FR-028 |

## C. Payment

| # | Level | Gap | Evidence | Requirement |
|---|---|---|---|---|
| C1 | Blocks opening | No invoice | not in the code | FR-002, FR-004 |
| C2 | Blocks opening | The site asks for a payment photo, but the fee is paid in cash | `payment-receipt-sheet.tsx`, `my-sheet-status-strip.tsx` | FR-008 |
| C3 | High | People without an account can't see what they owe or whether they are paid | `can_view_payment_receipt`, status page | FR-005 |
| C4 | High | Only a site admin can mark an entry paid by hand, with no place for the samaj's receipt number | `set_entry_payment_status_direct`, used only by the admin edit | FR-032 |
| C5 | High | Money totals are built from checked photos, so cash would not be counted | `build_payment_reconciliation` | FR-033 |
| C6 | High | Specs 027 to 031 disagreed about cash and team fees | changed on 2026-12-22 | FR-008, FR-009 |
| C7 | None | Per-player fee in teams and pairs already works and is the live setting: 12 players owe 1,200 rupees, and singles plus doubles in one game is one fee | tested on 2026-12-22 | FR-009 |
| C8 | High | A player known only by name owes the fee but is missing from the printed paid and unpaid list | tested: 12 owe, 11 listed; `build_fee_verification_register` | FR-030, FR-033 |

## D. Documents

| # | Level | Gap | Evidence | Requirement |
|---|---|---|---|---|
| D1 | Blocks opening | No printed document shows the samaj's name | site settings are not used in the print screens | FR-016 |
| D2 | High | The site's name differs from the name in the notice | live site settings | FR-016 |
| D3 | High | Seven kinds of paper are missing or cover cricket only | table under FR-030 | FR-030 |

## E. Games and scoring

| # | Level | Gap | Evidence | Requirement |
|---|---|---|---|---|
| E1 | High | The ready-made list lacks the ten kinds of game in FR-010 | `starter/library.json` | FR-010 |
| E2 | Later | Volleyball can use set scoring with plus and minus buttons, but has no serve, two-point lead, last set to 15, undo or live page | `MatchScorerPanel.tsx`, `templates.py` | FR-034 to FR-037 |
| E3 | High | There is no fun game kind. The limit can be switched off per game, but such a game still asks for groups and may be shown as cultural | `caps.py`, `ActivityModule.Kind` | FR-011 |

## Already in place, to be reused

Per-game fees, last dates, the "counts toward the limit" switch, questions and confirmations per game, payment photos
with location data removed, official receipts, the fee register, totals, talent nominations, offline syncing, and the
one-Scorer hold with its live page from cricket.
