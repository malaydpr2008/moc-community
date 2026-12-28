# Architecture decision records

A decision record (ADR) says **what was decided, why, and what it costs**. It is written when a decision changes how the
site works across several features, or is hard to undo. One decision per file, one or two pages.

| No. | Decision | Status |
|---|---|---|
| [0001](0001-record-decisions.md) | Keep decision records | Accepted 2026-12-22 |
| [0002](0002-invoices-only-no-payment-tracking.md) | The site gives invoices and does not track payments | Invoices replaced by 0012, fees by 0013; no payment tracking stays |
| [0003](0003-invoices-are-for-members.md) | Invoices are a benefit for members | Replaced by 0007 |
| [0004](0004-honored-people-pay-no-fee.md) | People honored for studies or achievements pay no fee | Replaced by 0013 |
| [0005](0005-automatic-approval-needs-phone-and-email.md) | Automatic approval needs both the phone number and the email to match | Accepted 2026-12-22 |
| [0006](0006-we-manage-the-event.md) | The site manages the event; it does not compete for sign-ups | Accepted 2026-12-22; its short line changed on 2026-12-27 |
| [0007](0007-invoices-for-everyone.md) | Everyone can open and print any player's invoice | Replaced by 0012 |
| [0008](0008-one-person-one-number.md) | One permanent number for each person, and when two cards are one person | Accepted 2026-12-22 |
| [0009](0009-calculations-apart-from-data.md) | Calculations live apart from the data they use | Accepted 2026-12-22 |
| [0010](0010-digitization-not-registration.md) | The site says "digitization", not "registration" | Accepted 2026-12-22 |
| [0011](0011-deleting-for-good.md) | Admins can delete an event for good, and start the site fresh | Accepted 2026-12-22; deleting accounts replaced by 0018 |
| [0012](0012-no-invoices.md) | The site gives no invoices | Accepted 2026-12-22; its fee parts replaced by 0013 |
| [0013](0013-no-fees.md) | The site does not mention fees | Accepted 2026-12-22 |
| [0014](0014-helpers-are-roles-with-a-place-and-an-end.md) | A helper is a role with a place and an end | Proposed 2026-12-22; leaders replaced by 0019, scorers by 0021 |
| [0015](0015-whatsapp-channel-and-group.md) | WhatsApp: a channel for everyone, a group only for approved volunteers | Accepted 2026-12-23; a group for everybody added by 0030 |
| [0016](0016-event-admins.md) | Three event admins run the event, the owner keeps the site | Accepted 2026-12-23 |
| [0017](0017-final-lists-locked.md) | Final lists are imported and locked | Accepted 2026-12-23 |
| [0018](0018-signed-up-members-are-never-deleted.md) | Signed-up members are never deleted | Accepted 2026-12-23 |
| [0019](0019-volunteer-jobs-levels-and-record.md) | One scorer for one match, permanent controls, and a record only the owner sees | Accepted 2026-12-23 |
| [0020](0020-people-run-the-schedule.md) | People run the schedule, not the clock | Accepted 2026-12-23; one detail open |
| [0021](0021-scoring-is-a-right-for-one-match.md) | Scoring is a right for one match, and only an admin gives it | Accepted 2026-12-24 |
| [0022](0022-online-only.md) | The site works online only | Accepted 2026-12-24 |
| [0023](0023-fewer-roles.md) | Site admins and event admins replace four older roles | Accepted 2026-12-24 |
| [0024](0024-volunteers-score-admins-start.md) | Event admins start matches, volunteers score | Accepted 2026-12-24; stage programmes may have winners since 0034 |
| [0025](0025-admin-overrides-any-result.md) | Winners go on at once, and a site admin can change any result | Accepted 2026-12-24 |
| [0026](0026-photos-of-participants-are-public.md) | Photos of participants are public, and people add them freely | Accepted 2026-12-24 |
| [0027](0027-chosen-photos-and-news-photos-are-public.md) | Photos that admins and journalists choose are public, news photos too | Accepted 2026-12-25 |
| [0028](0028-one-layout-for-files.md) | One layout for files, in and out, and nothing by a guess | Accepted 2026-12-27 |
| [0029](0029-the-website-and-the-organization-of-an-event.md) | The website and the organization of an event are two things | Accepted 2026-12-27 |
| [0030](0030-a-whatsapp-group-for-everybody.md) | A WhatsApp group for everybody, beside the channel | Accepted 2026-12-27; its point 3 replaced by 0031 |
| [0031](0031-one-group-for-everybody-and-the-volunteers.md) | One WhatsApp group may be for everybody and for the volunteers | Accepted 2026-12-27 |
| [0032](0032-pictures-of-links-are-drawn-here.md) | The picture of a link is drawn on our server, with the score of the moment | Accepted 2026-12-27 |
| [0033](0033-the-site-writes-the-news.md) | The site writes the news, and a person sends it | Accepted 2026-12-28 |
| [0034](0034-simple-results.md) | A game that nobody counts ends with three taps | Accepted 2026-12-28 |

## Rules

- Every decision, also a small one, goes into the [decision log](../14-decision-log.md) first.
- Next free number, short name: `docs/adr/0013-short-name.md`. Copy the headings of an existing one.
- The owner decides. Write "Proposed" until the owner has said yes, then "Accepted" with the date.
- Never rewrite an accepted decision. Write a new one, and set the old one to "Replaced by 00NN".
- A spec says what to build; an ADR says why this way. Link them to each other.
- If an ADR and the constitution disagree, the constitution wins until it is amended.
