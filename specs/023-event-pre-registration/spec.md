# Feature Specification: Event Pre-Registration, Identity Fields, and Review Inbox

**Feature Branch**: `023-event-pre-registration`

**Created**: 2026-12-20

**Status**: Draft (clarified; ready for planning)

**Input**: User description: "Draft Phase 1 specification (`023-event-pre-registration`) based on `D:\\Bhattmewara_event` and the community WhatsApp registration chat: solve pre-tournament registration before the event happens by giving people one central place to submit names, add events, fix missing/wrong details, record father's/husband's name + village/unit + district, handle doubles 'looking for a partner', and let organizers review/merge submissions cleanly before updating official event lists."

## Why

Right now, pre-event registrations arrive through four or more disconnected sources: handwritten paper registers, printed spreadsheets, unit-level typed lists, plain-text cultural lists, and late-night community chat messages. People frequently register children or relatives on someone else's behalf (with a different sender phone than the participant's contact phone), enter multiple sports, cultural items, and fun activities at once, and leave ambiguous partner notes when signing up for pairs events. Organizers then have to post photos of printed lists back into chat groups asking everyone to report missing names, wrong mobile numbers, or extra events — burying corrections inside replies and creating duplicate names, conflicting phone numbers, invalid dates of birth, and age-category mismatches.

This feature solves **pre-management before brackets are ever drawn**: one shareable registration and correction link replaces scattered chat messages, three missing identity fields help distinguish people with similar names, a safe review inbox prevents duplicates and silent overwrites, and a dedicated *Looking for a partner* status eliminates ambiguous pairs entries.

## Clarifications

### Session 2026-12-20

- Q: Should every submission from the public no-login form wait in the organizer's review inbox before appearing on official public participant lists, or should clean non-duplicate submissions be added directly? → A: Auto-add clean non-duplicate submissions directly onto the official participant list; route only duplicates, corrections, additional-event requests, and submissions with warnings (such as missing DOB for an age-restricted list, age/gender mismatch, invalid/incomplete phone, or locked bracket) to the waiting review inbox. Auto-added items stay visible in an **Auto-added** view inside Requests so staff can still undo, merge, or edit them if needed.
- Q: When a visitor wants to check their own existing entry (including confirming whether their phone number is recorded correctly), should they only see public names + submit a blind correction request, verify ownership via matching Name + Mobile number to view only their own non-sensitive status, or enter a reference code? → A: Public list + blind correction form + receipt reference-code status check only (no Name + Mobile lookup), ensuring nobody can probe whether a phone number is registered.
- Q: Should **Village/Unit** (and optionally **Father's/Husband's Name**) be visible alongside a participant's display name on published event lists to help families tell same-name participants apart, or kept visible only to signed-in members and staff? → A: **Village/Unit** is shown publicly alongside the display name on published event lists; **Father's/Husband's Name** and **District** remain visible only to signed-in members and authorized staff (phone, email, home address, and date of birth remain strictly never public). Note: Record this locality allowance explicitly in Constitution Principle II during planning.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Submit a Multi-Event Registration Without Signing In (Priority: P1)

A community member, parent, or relative opens one shareable registration link for a published event on their phone — with **no account or sign-in required**. In a single submission they can:
- Register **themselves** or **someone else** (such as a child, spouse, parent, or relative), optionally entering both the **participant's contact phone** and the **submitter's name and contact phone** when those differ.
- Enter basic identity details: **Full name** (English or Hindi, kept verbatim), optional **Father's/husband's name**, **Gender**, **Date of birth** (or approximate age when the exact date is unknown, rejecting impossible calendar dates), optional **Village/unit**, optional **District**, and optional **Mobile number**.
- Tick **multiple** activities across the event at once (sports, cultural items, and fun activities) — seeing eligible age and gender lists highlighted or filtered automatically based on the entered date of birth/age and gender, so mistakes like picking a senior age tier for a younger person are caught immediately.
- For any **pairs/doubles** activity, choose either **I have a partner** (enter partner's required name and optional phone, where partner phone is kept strictly for staff review and never stored on public pair records) or **Looking for a partner** (no partner yet).
- See a gentle warning before submitting if an existing participant already looks like a match (similar name plus father's/husband's name, village/unit, or mobile), with the option to switch to *Add more events / Update details* instead of creating a duplicate.
- Receive a **confirmation receipt** with a short reference code, the summary of submitted activities, the current status (either *Added to the event list* for a clean non-duplicate new entry, or *Waiting for organizer review* when a duplicate, warning, or correction was detected), and a one-tap share button to send the receipt to family or keep it as proof.

Clean non-duplicate *New entry* submissions (valid identity fields, no matching existing participant, eligible age/gender for every selected list, valid phone if provided, and unlocked target brackets) are **added directly** to the participant list and recorded as **Auto-added** inside the organizer's Requests inbox so staff can review, undo, or merge them later if needed. All *Correction* requests, *Add events* requests, possible duplicates, and submissions with warnings wait in the review inbox until staff act.

**Why this priority**: eliminates late-night chat registrations immediately and gives everyone one simple, shareable link that works for parents, elders, and non-technical members alike.

**Independent Test**: On a phone while signed out, open the published event's registration link, register a clean brand-new child with a different submitter phone, select 2 eligible activities (one solo cultural item and one pairs game marked *Looking for a partner*), submit, and verify: impossible dates are blocked, age-ineligible lists are flagged, the receipt shows a unique reference code, *Added to the event list* status, and a share button, the entries appear cleanly in the public list (with Village/Unit only, zero private contact details) and under **Auto-added** in the organizer's Requests tab; then submit a second request with a duplicate name + village/unit or missing DOB for an age-restricted list and verify it lands in **Waiting** instead of auto-adding.

**Acceptance Scenarios**:

1. **Given** a published event with registration intake turned on, **When** a parent submits a clean, non-duplicate child's registration using the child's name, valid date of birth, village/unit, one contact phone, and their own submitter name/phone for eligible unlocked activities, **Then** the submission is accepted with no sign-in required, adds the child and selected entries directly to the event lists (tagged **Auto-added** in Requests for optional staff review), and displays a confirmation receipt with a reference code.
2. **Given** a submission triggers a possible duplicate match, lacks DOB/age for an age-restricted list, has an age/gender mismatch, has an invalid phone format, or targets a locked bracket, **When** submitted, **Then** it does **not** alter the official participant list; it lands in the **Waiting** review inbox and the receipt displays *Waiting for organizer review*.
3. **Given** a participant enters a date of birth that corresponds to age 51, **When** they view age-restricted lists for an activity, **Then** age-ineligible tiers (such as 60+ or Under 12) are clearly marked as ineligible and disabled so they cannot be selected by mistake (while server-side checks still route any bypassed mismatch to **Waiting**). If neither DOB nor approximate age is entered, age-restricted lists remain selectable with a clear *Needs age check* warning and route the submission to **Waiting**.
4. **Given** a user types an impossible calendar date (such as September 31), **When** they try to continue, **Then** the form blocks submission with a clear plain-language message in English or Hindi.
5. **Given** a user selects a pairs/doubles activity and picks *Looking for a partner*, **When** they submit, **Then** the request saves without forcing a partner name or ambiguous `+` symbol, placing them in the explicit *Looking for a partner* pool (never directly into a bracket).
6. **Given** a registration form is submitted for a name + village/unit or phone matching an existing participant, **When** the user taps Submit, **Then** the form warns about the possible match (without exposing the existing person's private contact details) and offers to switch to *Add events or fix details* instead of blindly submitting a duplicate.
7. **Given** an event has registration intake closed by the organizer, **When** someone opens the registration link, **Then** they see a clear message that registrations are closed along with a link back to the event page.

---

### User Story 2 - Review, Deduplicate, and Merge Submissions in One Inbox (Priority: P1)

Inside the event workspace, an Organizer, event helper, or Participant Manager opens the **Requests** tab and sees every incoming submission grouped by status (**Waiting**, **Auto-added**, **Approved**, **Merged**, **Rejected**) and type (**New entry**, **Add events**, **Correction**). Each waiting card highlights:
- Any potential matching existing participants (name similarity, matching phone, matching father's/husband's name, or matching village/unit).
- Any data warnings (missing date of birth for an age-restricted list, age/gender mismatch, incomplete or invalid phone number, unpaired doubles request, or locked bracket conflict).

For each request, staff take one clear action:
- **Approve as new**: creates a participant record (unlinked, with a claim code if the person later creates an account) and adds all selected activity entries (or *Looking for a partner* entries) in one step.
- **Merge into existing**: shows a side-by-side comparison whenever phone, village/unit, district, father's/husband's name, gender, or date of birth differ so staff explicitly choose which value to keep (never overwriting silently), and adds only the new activity entries without duplicating existing ones.
- **Apply correction**: updates the selected fields or requested event changes (if a requested removal or change touches a locked bracket, warns the organizer instead of breaking the bracket).
- **Reject**: marks the request declined with an optional short note.
- **Undo / Remove auto-added** (on **Auto-added** cards): if staff spot spam, a typo, or a missed duplicate among auto-added entries, they can reverse the auto-added entries (unless already in a locked bracket) or merge that participant into an existing record.

Every decision records who acted and when in the activity history. Staff review decisions work even on weak/offline connections and sync automatically when reconnected.

**Why this priority**: without a safe review and merge inbox, a public form would only move duplicate names, phone conflicts, and wrong categories from chat into the database.

**Independent Test**: Submit two public requests — one brand-new person entering 3 activities and one slight spelling variation of an existing participant with a conflicting phone number and 1 new activity. In Workspace → Requests, approve the first as new (verifying 1 participant + 3 entries are created) and merge the second into the existing record (verifying the organizer explicitly picks which phone number to keep, no duplicate participant is created, and only the 1 new activity is added).

**Acceptance Scenarios**:

1. **Given** a waiting *New entry* request for 3 activities, **When** an organizer taps **Approve as new**, **Then** one participant card is created with all entered identity details and all 3 activity entries appear in the matching event lists immediately.
2. **Given** a waiting request whose mobile number differs from a matched existing participant's mobile number, **When** the organizer chooses **Merge into existing**, **Then** the screen displays both values side-by-side and requires choosing one (or keeping the existing value) before completing the merge.
3. **Given** a waiting *Correction* request asks to remove a participant from an activity whose bracket is already locked, **When** staff try to apply that change, **Then** the system warns that the bracket is locked and guides them to unlock or record a walkover instead of silently corrupting the draw.
4. **Given** two helpers open the same waiting request, **When** the first approves it and the second tries to act on the stale card, **Then** the system prevents double-approval and clearly states it was already handled (with who handled it).
5. **Given** a staff member has a limited role (such as Scorer or Judge without event/participant management access), **When** they open the workspace, **Then** they do not see private contact details from other requests and cannot approve or reject requests outside their permission.

---

### User Story 3 - Self-Service “Missing Name / Fix Details / Add Event” Flow (Priority: P1)

From the published event page, alongside the participant lists, visitors see a prominent **Add Event / Fix Details / Report Missing Name** button. Instead of replying under a photo of a printed sheet in a group chat, visitors can:
- Check whether their name appears on the published list.
- Submit a **Missing name / Add another event** request or a **Fix my details** request (for example: wrong spelling, missing category, wrong age tier, corrected phone number, or added doubles partner) through the same simple mobile form.
- Optionally track the status of a submitted request using the reference code from their confirmation receipt (showing only the request status and non-private summary).

There is intentionally **no public phone-number or personal-record lookup** — visitors verify their name, village/unit, and entered activities on the published list, submit a blind correction or addition request if anything looks wrong or missing (such as a phone number they want updated), and check their own request progress strictly via their receipt reference code.

**Why this priority**: directly replaces the exact correction loop happening in WhatsApp right now ("my name isn't in TT 30+", "put her in Women's Doubles", "fix mobile number").

**Independent Test**: Open a published event's participant list as a signed-out visitor, tap **Add Event / Fix Details**, submit a correction noting a new category and updated phone number, verify the published list does **not** change until reviewed, verify the organizer sees it tagged **Correction** in Requests, approve it, and confirm the change reflects on the list.

**Acceptance Scenarios**:

1. **Given** a visitor sees their name is missing from one activity on the event page, **When** they tap **Add Event / Fix Details**, choose *Add another event / missing name*, fill in the missing activity, and submit, **Then** the request enters the review inbox clearly tagged as an addition rather than a brand-new person.
2. **Given** a visitor submits a phone-number correction request, **When** the request is waiting in review, **Then** neither the old nor the new phone number is ever shown on any public page or public confirmation status check.
3. **Given** a visitor holds their confirmation reference code, **When** they open the status lookup page and enter the code, **Then** they see only whether the request is *Auto-added*, *Waiting*, *Approved*, *Merged*, or *Rejected* (plus the organizer's short note if rejected) — never full phone numbers, emails, addresses, or dates of birth.
4. **Given** a visitor does not have a reference code, **When** they try to look up an existing entry by phone number or email on public pages, **Then** no private lookup exists — they can only browse the public participant list (showing display name, photo, and village/unit) and submit a blind correction request.

---

### User Story 4 - Essential Identity Fields & Upgraded Bulk Import Sheet (Priority: P2)

Participant records support three optional community-identity fields that distinguish same-name participants cleanly:
- **Father's/husband's name**
- **Village/unit**
- **District**

These three fields appear on the staff add/edit participant form, on the public registration/correction form, on duplicate-check and merge comparisons, and in the **Excel/CSV sample sheet and bulk import**. The import preview flags:
- Impossible calendar dates (such as `31-09-2000`)
- Invalid or incomplete mobile numbers
- Possible duplicate participants (same phone, or matching name + father's/husband's name or village/unit)
- Conflicting phone numbers against existing records (requiring explicit confirmation instead of silently overwriting)
- Entries specifying a pairs activity without a partner (imported cleanly as *Looking for a partner* when noted)

The platform deliberately **does not** request, store, or import government ID numbers (such as Aadhaar).

On **published public event lists**, **Village/Unit** appears alongside the participant's display name (and photo, if available) so families can tell same-name participants apart across villages and units. **Father's/husband's name** and **District** remain visible only to signed-in members and authorized staff (while phone, email, home address, and date of birth stay strictly never public).

**Why this priority**: makes the existing registers and spreadsheets importable cleanly without losing village/unit or parentage context — and stops organizers from having to resolve duplicate names by guesswork.

**Independent Test**: Download the sample import sheet for an event, fill rows with Hindi and English names, Father's/husband's name, Village/unit, District, one impossible DOB (`31-09-2000`), one conflicting phone number matching an existing participant, and multiple activities. Preview shows the exact warnings clearly, saves valid rows with the new fields preserved, and keeps private details hidden from public views.

**Acceptance Scenarios**:

1. **Given** an event import sheet contains Father's/husband's name, Village/unit, and District columns, **When** staff upload and preview it, **Then** those values are preserved verbatim in English or Hindi and displayed on the participant card for authorized staff.
2. **Given** two participants share the same full name but have different Father's/husband's names or Villages/units, **When** staff view the import preview or review inbox, **Then** they are distinguishable side-by-side instead of falsely collapsed into one person.
3. **Given** a sheet contains an extra unrecognized column (such as a government ID column), **When** previewed, **Then** the column is ignored and never stored, with a clear note in the preview.
4. **Given** a participant added by staff later signs in and claims their record, **Then** their Father's/husband's name, Village/unit, and District stay attached to their profile.

---

### User Story 5 - “Looking for a Partner” Pool & One-Tap Pairing for Doubles (Priority: P2)

Whenever a person enters a pairs/doubles activity without a named partner (via the public registration form, the staff *Add entry* panel, or the Excel import), they are kept as an explicit **Looking for a partner** entry on that category's list — never shoehorned in with trailing `+` marks or mixed up with complete pairs.

Inside the event workspace **Lists** view, staff see a clear **Looking for a partner** strip showing all unpaired entries for that category. Staff can tap two unpaired entries and choose **Pair these two** to combine them into a single official pair entry in one step (removing both from the unpaired pool and leaving the pair ready for bracket generation). If someone entered via *I have a partner* with an unregistered partner name, staff see the requested partner label clearly on the review card and can link both people cleanly when approving.

On the public category list, unpaired entries appear clearly with a *Looking for a partner* badge (display name and photo only, no phone or private details) so community members can spot who still needs a partner.

**Why this priority**: eliminates every ambiguous unpaired doubles tick (`+` marks and missing-partner notes) before brackets are generated.

**Independent Test**: Add 2 unpaired people to a Doubles category list via the public form (*Looking for a partner*), confirm both appear in the public list badged *Looking for a partner* and in the workspace unpaired strip, select both in Workspace and tap **Pair these two**: exactly 1 combined pair entry remains in the list and appears as 1 slot when building the bracket.

**Acceptance Scenarios**:

1. **Given** two entries marked *Looking for a partner* in the same Doubles category, **When** an organizer selects both and taps **Pair these two**, **Then** one combined pair entry is created showing both names (and photos if available), and the unpaired count drops by 2.
2. **Given** a bracket is generated for a Doubles category while unpaired *Looking for a partner* entries still exist, **When** the organizer taps **Build bracket from list**, **Then** the system warns how many entries are still unpaired and lets them either pair them first or explicitly leave them out of the draw.
3. **Given** a person chooses *I have a partner* and types their partner's name on the public form, **When** the organizer approves the request, **Then** the entry is created as a single pair entry showing both names cleanly (linking any existing participant if matched).

---

### User Story 6 - Clean Shareable Verification Summary Before Brackets (Priority: P3)

Before brackets are drawn, organizers can view and copy/print a clean **Verification Summary** for the event — grouped either **by activity/category** or **by village/unit** — showing:
- Current counts: total approved entries, waiting requests, unpaired doubles entries, and entries missing key info (such as DOB where an age tier requires it).
- A **print-friendly** public list (display names, village/unit, pair names, and activity names only — never father's/husband's name, district, phone, email, address, or date of birth) and a **one-tap WhatsApp summary message** containing the public list link and the public registration/correction link so organizers stop taking photos of notebooks.

**Why this priority**: replaces manual list-photo announcements with one accurate, live summary link and printable check sheet.

**Independent Test**: Open the event's Verification Summary, switch between *By activity* and *By village/unit*, verify zero private contact details appear in the printable view or copied share text, and verify the copied share text includes the live registration/correction link.

**Acceptance Scenarios**:

1. **Given** an event has waiting requests, unpaired doubles entries, and missing-DOB entries, **When** an organizer opens the Verification Summary, **Then** all three counts appear clearly with links straight to fix them.
2. **Given** an organizer taps **Copy WhatsApp message**, **Then** the copied text is in the active language (English or Hindi), lists the event title, activity counts, and direct links to view the lists and register/fix details, and includes zero private phone numbers or dates of birth.

---

### Edge Cases

- **Registering someone else when submitter phone != participant phone:** Both phones are stored separately on the intake request and clearly labeled; the participant record keeps the participant's phone (if provided), while the submitter phone stays on the request for staff follow-up only (never shown publicly).
- **One person submits twice accidentally (double tap or retry):** Submitting the exact same form within a short window or retrying after a network hiccup does not create duplicate requests.
- **Same name across different families/villages:** Duplicate detection compares name alongside father's/husband's name, village/unit, and mobile number, and warns rather than auto-blocking — allowing legitimate namesakes to be approved as separate people.
- **Approximate age vs. exact date of birth:** If a family does not remember an elder's or child's exact birth date, they can enter approximate age (e.g., `62`) and still complete registration; exact DOB is validated strictly whenever provided (catching impossible dates like `31-09-2000`).
- **Missing DOB for an age-restricted category:** If neither DOB nor age is provided, the submission still works for open/all-ages activities, and flags any age-restricted selection as *Needs age check* for the organizer rather than rejecting the whole entry.
- **Cross-category cultural/fun activity notes:** All published activities of the event (sports, cultural performances, judged items, and participation-only fun races) appear together in the multi-event picker so entries never end up scribbled in another game's notes.
- **Event with mixed Hindi & English typing:** Names and village/unit values entered in Devanagari or English are preserved verbatim as typed; duplicate detection flags exact matches and common whitespace/casing differences cleanly without losing original spelling.
- **Spam / abusive public submissions:** The public no-login endpoint enforces sensible submission rate limits and a hidden bot trap field (no frustrating CAPTCHA gate for elders and families), and can be paused immediately by closing registration intake for the event.
- **Bracket already locked when a late request arrives:** Requests can still be submitted (if intake is open) or reviewed; approving into a category with a locked bracket is blocked with a clear warning offering to unlock the draw or place on a waitlist/reject.
- **Offline staff review:** Approving, merging, or rejecting a request while disconnected saves locally and syncs automatically on reconnect; if another helper handled the same request in the meantime, a clear conflict warning appears instead of silently overwriting.
- **Privacy guarantee across all new views:** Phone numbers (participant, partner, and submitter), email addresses, home addresses, dates of birth, father's/husband's names, and districts never appear on public pages, public list views, public status lookups, printable public sheets, or copied WhatsApp share text. Only display name, photo (if set), pair/team name, and **Village/Unit** appear publicly on event lists.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001 (Public No-Login Registration Intake & Smart Routing):** For any published event where public intake is enabled, the system MUST provide a single mobile-first registration link accessible without signing in, allowing visitors to submit a new registration, add activities to an existing entry, or request a correction. Clean non-duplicate *New entry* submissions (no probable duplicate match, eligible DOB/age and gender for every selected list, valid phone format if provided, and unlocked target brackets) MUST be added automatically to the official participant list and logged under **Auto-added** for optional staff review/undo; all *Correction* requests, *Add events* requests, probable duplicates, and submissions with warnings MUST wait in the **Waiting** review inbox until approved by staff. Organizers MUST be able to open or close public intake per event independently of staff-only entry and member self-join settings.
- **FR-002 (On-Behalf Submissions & Separate Submitter Contact):** The registration form and intake request MUST support submitting on behalf of another person (such as a child or relative), recording optional **Submitter name** and **Submitter mobile** separately from the **Participant mobile** and keeping submitter contact details visible solely to authorized staff.
- **FR-003 (Essential Identity Fields & Visibility):** Participant records and intake forms MUST support three optional fields — **Father's/husband's name**, **Village/unit**, and **District** — stored verbatim in English or Hindi, editable by authorized staff, preserved when a participant later claims an account, and included in duplicate matching and merge comparisons. **Village/unit** MUST be displayed publicly alongside a participant's display name on published event lists; **Father's/husband's name** and **District** MUST remain visible only to signed-in members and authorized staff. The system MUST NOT request or store government ID numbers (such as Aadhaar).
- **FR-004 (Date Validation & Age/Gender Eligibility Guidance):** Whenever a date of birth is entered (on the public form, staff form, or bulk import), the system MUST reject impossible calendar dates with a clear bilingual error. The form MUST also accept an optional approximate age when exact DOB is unknown, and MUST highlight/flag age- or gender-ineligible activity lists automatically based on the category's rules.
- **FR-005 (Multi-Event Single Submission):** The public registration form MUST allow selecting multiple activities and categories across the entire event (sports, cultural items, and fun activities — all loaded from event setup, zero hardcoded names) in one submission, optionally collecting a short performance title or topic for cultural entries.
- **FR-006 (Doubles Partner Choice & “Looking for a Partner” Pool):** For pairs/doubles categories, the public form, staff entry flow, and import flow MUST support specifying either (a) a named partner (registered or typed name + optional phone) or (b) **Looking for a partner** (explicit unpaired state, never mixed with solo or finished pair entries). Staff MUST be able to view all unpaired entries in a category and pair any two together in one action, while displaying a warning if unpaired entries remain when generating a bracket.
- **FR-007 (Duplicate Warning Before Submission):** Before saving a public registration request, the system MUST check for probable matches against existing participants using privacy-safe signals (name, father's/husband's name, village/unit, or mobile) and warn the submitter without exposing any existing person's private contact information.
- **FR-008 (Confirmation Receipt & Privacy-Safe Status Check):** Upon submitting a request, the system MUST return a short unique reference code, a summary of the submitted activities, the current status (*Added to the event list* when auto-added, or *Waiting for organizer review*), and a one-tap share action. Visitors entering a reference code MUST see only the request status and non-private summary (never phone, email, address, date of birth, father's/husband's name, or district), and the system MUST NOT provide a public phone-number or email lookup for existing entries.
- **FR-009 (Staff Review Inbox & Side-by-Side Merge):** The event workspace MUST provide a **Requests** tab accessible only to authorized staff (Admins, Organizers scoped to the event, and Participant Managers for identity review) displaying **Waiting**, **Auto-added**, **Approved**, **Merged**, and **Rejected** requests with potential match suggestions and data warnings. Staff MUST be able to **Approve as new**, **Merge into existing** (explicitly selecting values whenever identity fields conflict — never silent overwrites), **Apply correction**, **Undo / Remove** an auto-added entry (respecting locked-bracket guards), or **Reject** (with optional note), while preventing double-processing by two helpers.
- **FR-010 (Offline-Capable Staff Review & Audit Trail):** Every approve, merge, correction, and reject action MUST record the acting staff member and timestamp in the history log, and staff review actions MUST support offline-first saving with conflict detection when reconnected (Constitution I).
- **FR-011 (Upgraded Bulk Excel/CSV Import):** The event bulk import and downloadable sample sheet MUST include optional **Father's/husband's name**, **Village/unit**, **District**, and **Partner / Looking for partner** support, reject impossible dates, flag conflicting phone numbers and possible duplicate names in the preview, and ignore any unrecognized or government-ID columns cleanly.
- **FR-012 (Pre-Event Verification Summary & Share):** Staff MUST be able to view a pre-event readiness summary grouped by activity/category or by village/unit showing pending requests, unpaired doubles entries, and missing-info flags, with a privacy-safe printable view and one-tap bilingual WhatsApp share text linking to the event lists and registration/correction form.
- **FR-013 (Abuse Protection Without Friction):** The public no-login submission endpoint MUST enforce rate limiting and lightweight automated spam protection (without requiring accounts or CAPTCHA challenges for ordinary community members).
- **FR-014 (Privacy, Bilingual & Ease-of-Use Compliance):** All screens MUST expose English and Hindi labels with plain language (no technical jargon), at least 48 px touch targets, at least 16 px body text, cards instead of wide tables on phones, and strict field visibility following the canonical privacy matrix in `data-model.md` §4 (Constitution II & V, with **Village/unit** explicitly approved as public locality context).

### Key Entities

- **Registration Request (Intake Item)**: A submitted public request attached to an event, carrying a short unique reference code, request type (`New entry`, `Add events`, or `Correction`), status (`Waiting`, `Auto-added`, `Approved`, `Merged`, or `Rejected`), participant identity snapshot (name, father's/husband's name, gender, DOB or approximate age, village/unit, district, participant mobile), optional submitter contact (submitter name and mobile), requested activity selections (including partner details, *Looking for a partner* choice, or performance title), optional correction note, matched participant reference (when merged/correcting or auto-added), reviewer identity, review timestamp, and optional rejection note.
- **Participant Profile Extensions**: Three optional community-identity fields added to participant records (**Father's/husband's name**, **Village/unit**, and **District**) plus optional approximate age context when exact birth date is unavailable.
- **Unpaired Doubles Entry (Partner-Needed Entry)**: An entry inside a pairs/doubles category explicitly flagged as *Looking for a partner* until an organizer pairs it with another unpaired entry or assigns a named partner, turning both into one official pair entry.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001 (Fast Public Submission):** A parent or member on a phone with no account can submit a multi-event registration (for themselves or a child across 3 activities, including 1 pairs game marked *Looking for a partner*) in under 2 minutes on the first try.
- **SC-002 (Fast Staff Triage):** One organizer can review, deduplicate, and approve/merge 20 waiting requests (including resolving 3 conflicting phone numbers) in under 5 minutes without opening any separate chat app or spreadsheet.
- **SC-003 (Zero Lost or Ambiguous Corrections):** 100% of *Add event / Fix details / Missing name* submissions made via the link enter the review inbox with an auditable receipt code, replacing untracked WhatsApp replies.
- **SC-004 (Clean Doubles Pool):** Zero unpaired entries are silently lost or dropped with `+` symbols — 100% of unpaired entries surface in the *Looking for a partner* pool and warn the organizer before bracket generation.
- **SC-005 (Zero Identity Leaks):** Automated checks confirm 0 phone numbers (participant, partner, or submitter), 0 email addresses, 0 home addresses, 0 dates of birth, 0 father's/husband's names, and 0 districts appear on any public registration check, participant list, printable verification list, or shared summary text — while **Village/unit** displays cleanly alongside names on published event lists.
- **SC-006 (Zero Impossible Dates or Hardcoded Names):** 100% of impossible calendar dates are rejected on both the public form and Excel import, and zero game, cultural, category, or community names are hardcoded in application logic.

## Assumptions

- **Out of scope for Phase 1 (`023-event-pre-registration`):** Team-captain self-fill roster links (solving missing cricket squads) and unit-coordinator batch upload portals are planned for Phase 2 immediately after Phase 1 ships.
- **No government ID collection:** Collecting or storing Aadhaar or other government ID numbers is intentionally excluded for privacy and simplicity.
- **No automated SMS/WhatsApp bots required:** Confirmation receipts are shown on screen with a one-tap share button so the user or organizer can share them through WhatsApp without paying for external messaging gateways.
- **No new auth system:** Staff still sign in through the existing shared account (Constitution VI); only the public intake submission form and receipt status check work without login.
- **Existing events unaffected:** Turning on public intake is a per-event setting; events created earlier continue working as before until an organizer enables public intake.
- **Starter & event content stays site-managed:** Every sport, cultural item, fun activity, play format, group, and age tier shown on the public registration form comes directly from the event's configured lists (Constitution III).
