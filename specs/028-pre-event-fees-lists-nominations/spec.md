# Feature Specification: Per-Game Fee Tracking, Printable Verification Lists, Per-Activity Deadlines & Talent Nominations

**Feature Branch**: `028-pre-event-fees-lists-nominations`

**Created**: 2026-12-21

**Status**: Ready for Planning

**Replaced in part**: Payment status and receipts are replaced by decision [0002](../../docs/adr/0002-invoices-only-no-payment-tracking.md) and [spec 034](../034-invoices-only/spec.md), once that is built.

> **Changed on 2026-12-22 by [spec 032](../032-registration-payment-readiness/spec.md)** (owner decision):
> - The fee is per player per game, in team games too: each player in a team or pair owes it.
> - The organizing samaj collects the fee in cash at the venue. The site gives an invoice, not an online payment.
> - A **fun game** is outside the participation limit. Its fee is set separately and is normally zero.
> - Cultural activities have no limit per person unless an organizer sets one.


**Input**: Derived from real-world pre-event community circulars (`notice.txt`) and organizer policy confirmations: per-game participation fee (₹100 covers one game only, not all games), mandatory festival participation caps (e.g., 2 sports + 1 cultural), pre-event hard-copy participant verification lists for community groups, per-activity deadlines and custom intake declarations (e.g., literary showcase closing later with genre + original-work declaration), talent felicitation nominations, official numbered circulars, and activity-specific coordinators.

## Clarifications

### Session 2026-12-21

- Q: If one participant enters both Singles and Doubles in the same paid game (for example, Badminton Singles and Badminton Doubles), how should the participation fee be charged? → A: Per activity/game by default (playing Singles and Doubles in the same game counts as 1 game fee), with an optional organizer switch to per-category-entry billing.
- Q: How should organizers generate and share the hard-copy Public Verification List and Staff Check-In Clipboard Sheets? → A: Dedicated print-ready web views using browser Print / Save as PDF (with clean Devanagari rendering, offline support for cached public lists, and one-tap share link—no server-side PDF generator).
- Q: When an organizer approves a Talent Felicitation nomination, should the approved honoree stay private on the ceremony list until explicitly published, and should uploaded supporting certificate/proof photos always remain private? → A: Separate explicit publish step (approving adds the honoree to the private ceremony shortlist/calling sheet only until an organizer explicitly publishes public-safe details to the Honors page), and uploaded supporting proof photos stay strictly private to authorized staff forever.
- Q: Should answers participants enter for an activity's custom intake prompts (such as poetry style/genre or performance topic) be kept staff-only by default, or shown publicly on the Participant Sheet? → A: Staff-only by default (visible to authorized staff and the signed-in participant), with an explicit per-prompt organizer opt-in toggle to show safe fields (such as genre or topic) publicly.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Per-Activity Fee Configuration & Per-Entry Payment Verification (Priority: P1)

Organizers configure participation fees directly on each activity (for example, a ₹100 fee on paid sports activities and ₹0 on free cultural or literary sessions) and clearly display the venue/offline payment instructions on the event registration and participant pages. Because the participation fee applies per game rather than covering all games in the event, the system tracks each participant's payment status per activity/entry rather than once for the entire festival. When a player or family uploads a single payment receipt (or has payment verified by staff) covering specific games, only those selected entries are marked **Verified**, while any remaining unpaid games stay **Unverified** with a clear private balance summary for staff and the signed-in participant.

**Why this priority**: Tracking payment only once per person per festival causes a serious accounting flaw when a participant plays two paid games (paying ₹100 for Game 1 would falsely show Game 2 as paid). Fixing payment granularity before pre-event verification and event-day collection prevents fee leakage and disputes.

**Independent Test**: Configure an event with two paid activities (₹100 each) and one free activity (₹0). Register one participant in all three activities. Upload and approve a payment receipt covering only the first paid activity; verify that the first activity shows **Verified (Paid)**, the second paid activity still shows **Unverified (₹100 due)**, the free activity shows **No Fee**, and neither payment statuses nor receipt details appear anywhere publicly.

**Acceptance Scenarios**:

1. **Given** an organizer configures a festival's activities, **When** they set a participation fee amount (including ₹0 for free activities), choose the fee billing basis (**Per activity/game** or **Per category entry**), and enter bilingual payment instructions (such as where to pay at the venue counter), **Then** those fee amounts and instructions display clearly on the registration form and activity details, while the event's participation caps remain enforced.
2. **Given** a participant is registered in two paid activities (₹100 each) and one free activity (₹0), **When** they or a family member open the payment receipt upload flow, **Then** they can tick the exact unpaid game entries (for themselves and/or family members) covered by that transfer, and the drawer shows the expected total for the selected entries.
3. **Given** a staff member approves a payment receipt covering Activity A for Player 1, **When** approval completes, **Then** Player 1's Activity A payment status becomes **Verified**, Player 1's Activity B payment status remains **Unverified**, and no unrelated entry is marked paid.
4. **Given** a signed-in participant views their private **My Entries & Status** strip on the Participant Sheet, **When** they have a mix of paid, unpaid, pending, and free activities, **Then** they see each activity's private payment status alongside a clear personal fee summary (total payable, verified amount, and remaining balance due) with a one-tap option to upload a receipt for unpaid entries.
5. **Given** an unauthenticated visitor or unrelated member views the Participant Sheet or any public page, **When** the page loads, **Then** zero individual payment statuses, balances due, or receipt details are exposed (only general public fee rules/instructions configured by organizers are visible).

---

### User Story 2 - Printable & Shareable Hard-Copy Verification Lists and Staff Clipboard Sheets (Priority: P1)

Ahead of the event (for example, a scheduled pre-event verification date when hard copies and PDF lists are circulated across community messaging groups), organizers need clean, ready-to-share printable rosters so every family can check whether their name is listed correctly. On event days, court and stage volunteers also need structured paper clipboard sheets with blank attendance, receipt number, and signature columns. Organizers generate both views directly from the live official participant list in English, Hindi, or bilingual side-by-side layout.

**Why this priority**: Community groups expect a clean, readable hard-copy / PDF list circulated days before the event to verify registrations, and physical courts/stages still rely on printed clipboard sheets alongside mobile scoring.

**Independent Test**: Open a festival with multiple activities, categories, bilingual names, and unpaired Doubles entries; generate (a) the Public Verification Print View and confirm it groups cleanly by Activity → Category with serial numbers, bilingual names, villages, and zero private personal data; and (b) the Staff Check-In Clipboard Print View (as authorized staff) and confirm it includes private verification details, per-game fee due/status, and blank Receipt # / Attendance / Signature columns, while non-staff users are blocked from accessing the staff print view.

**Acceptance Scenarios**:

1. **Given** a visitor or organizer opens the Participant Sheet (or Event Manager Lists), **When** they select **Print / Save Public Verification List**, **Then** the system renders a clean print-optimized document grouped by Activity and Category (with configurable filter for all activities or a single activity, clean page breaks, festival title/dates/venue header, generation timestamp, serial numbers, display names in the selected language or bilingual EN+HI, village/unit, and partner/team status) containing strictly zero personal contact data, ages, dates of birth, notes, or payment statuses.
2. **Given** an authorized staff member opens the Event Manager Lists or Participant Sheet, **When** they select **Print Staff Check-In Sheet**, **Then** the system renders a print-optimized clipboard sheet grouped by Activity and Category including staff verification details (father/spouse name, mobile number, current payment status/fee due) plus blank columns for **Cash Receipt No.**, **Present / Check-In**, and **Signature**.
3. **Given** an unauthenticated visitor or regular community member attempts to access the Staff Check-In Sheet, **When** they request it, **Then** access is denied and zero staff/private details are rendered.
4. **Given** an organizer shares a verification list with community messaging groups, **When** they tap **Copy Summary / Share Link**, **Then** they receive a plain-language bilingual message containing the event name, verification deadline note, and direct link to the live Participant Sheet so members can also search online and suggest fixes.

---

### User Story 3 - Per-Activity Registration Deadlines, Cap Exemption Control & Custom Intake Declarations (Priority: P1)

Not every program in a multi-day festival closes on the same day or asks the exact same questions. For example, main sports and cultural competitions may close on one date while an evening literary or poetry showcase stays open two days longer, requires participants to specify their presentation style/genre, and requires them to confirm an originality rule (such as presenting only self-written work). Organizers configure per-activity closing dates, optional cap-exemption flags for non-competitive showcases, custom intake prompts, and mandatory rules declarations directly on any activity—without weakening the festival's mandatory participation caps on competitive activities.

**Why this priority**: Real community festivals have staggered deadlines (e.g., 23 Dec for sports/cultural vs. 25 Dec for an evening literary program) and program-specific intake rules that cannot be enforced with a single festival-wide toggle.

**Independent Test**: Configure a festival where Activity A closes yesterday (past deadline), Activity B remains open until a future date with a required custom prompt ("Presentation style/genre") and a mandatory rules confirmation checkbox ("Original self-authored work only"), and Activity C is marked "Does not count toward participation cap". Verify that public registration blocks new entries for Activity A, allows registration for Activity B only when both the custom prompt and rules checkbox are completed, and allows a member who has already reached their competitive cultural cap to still register for cap-exempt Activity C while strictly blocking a second competitive cultural activity.

**Acceptance Scenarios**:

1. **Given** an organizer configures an activity's registration settings, **When** they set an optional per-activity closing date and time, **Then** public registration automatically closes for that specific activity once its closing time passes while other activities with later closing times remain open (and staff/admin overrides remain possible when needed).
2. **Given** a festival has active participation caps (for example, 2 Sports + 1 Cultural), **When** an organizer marks a non-competitive showcase or community discussion activity as **Does not count toward participation cap**, **Then** registering for that activity does not consume a member's competitive cap slot, while all competitive activities continue to enforce the cap strictly.
3. **Given** an organizer adds one or more optional or required custom bilingual intake prompts (e.g., short text or predefined choices such as presentation genre/form, discussion topic, or group name/member list) and/or a mandatory bilingual rules confirmation checkbox to an activity, **When** a visitor or member registers for that activity, **Then** the form displays those exact prompts and rules in the user's language, validates required inputs before submission, stores the responses with the registration, and surfaces them clearly in the organizer review inbox and staff sheet.
4. **Given** a visitor views an activity whose registration deadline has passed, **When** they open the event or registration page, **Then** they see a clear bilingual **Registration Closed** status with the closing date/time so expectations are transparent and disputes are avoided.

---

### User Story 4 - Community Talent Felicitation Nominations & Organizer Shortlist (Priority: P2)

Alongside competitive games and cultural stages, the community honors deserving talents from villages and regions in a dedicated Talent Felicitation Ceremony. Community members can submit a bilingual nomination form either for themselves or on behalf of another deserving person in their village or area, describing the achievement and optionally attaching a supporting certificate or proof photo. Organizers review all nominations privately in the Event Manager Requests inbox, approve and shortlist honorees (linking them to member profiles where appropriate), and print a clean ceremony calling list.

**Why this priority**: Collecting talent nominations via scattered phone calls and forwarded messages causes deserving community members to be missed; a structured nomination form and review queue ensures fair, inclusive coverage across every village.

**Independent Test**: Enable Talent Nominations on a festival, submit one nomination while signed out (nominating another villager with achievement details and a supporting photo containing camera location metadata) and one while signed in; verify that nominations and proof images stay strictly private, location metadata is stripped, staff can inspect and approve/reject nominations in the Event Manager inbox, and approved honorees appear on a printable ceremony shortlist (and optionally on the published Honors/Awards section once organizers choose to publish them).

**Acceptance Scenarios**:

1. **Given** an organizer enables the **Talent Felicitation Nominations** flow for a festival (with optional closing date, bilingual instructions, and configurable recognition categories such as Academics, Public Service, Sports, Arts, or Community Leadership), **When** a visitor or signed-in member opens the nomination form, **Then** they can nominate themselves or another community member by entering nominee name (English and/or Hindi), father/spouse name, village/unit, recognition category, achievement details, optional private nominee contact phone, optional supporting proof photo, and nominator name/phone.
2. **Given** a visitor submits a nomination form, **When** submission succeeds, **Then** any uploaded proof photo is automatically optimized on mobile and stripped of embedded location/camera metadata before private storage, rate limiting prevents spam, a unique reference code is shown to the submitter, and all personal details and proof photos remain strictly private to authorized staff (and the signed-in submitter).
3. **Given** an authorized organizer opens the Event Manager Requests inbox, **When** they select the **Talent Nominations** queue, **Then** they can filter by Pending / Shortlisted / Approved / Rejected, inspect nominee details and the zoomable private proof photo, record a review note, and approve (optionally publishing as a public festival recognition/award with strictly public-safe display name, village/unit, category, and achievement title) or reject the nomination with full audit history.
4. **Given** organizers have finalized approved honorees, **When** they open the ceremony shortlist, **Then** they can order honorees and print/export a clean **Felicitation Ceremony Calling Sheet** (grouped by recognition category) with zero private contact numbers leaked on public printouts.

---

### User Story 5 - Full-Length Numbered Official Circulars & Activity-Linked Coordinators (Priority: P2)

Event committees publish formal numbered bilingual circulars (covering deadline extensions, fee rules, activity lineups, and evening showcase rules) and appoint specific coordinators for different tracks (sports, cultural/literary, talent felicitation, evening showcases). Visitors need a dedicated place on the event page to read official circulars in full and immediately see the right coordinator's name and opt-in contact options on each activity page.

**Why this priority**: Short 500-character live ticker notices truncate real community circulars, and a single flat festival contact list forces participants to guess which coordinator handles their specific activity.

**Independent Test**: Publish a numbered bilingual circular of ~1,200 characters with a circular number and title, assign distinct coordinators to two different activities (one with public phone opt-in enabled, one with phone hidden), and verify that the full circular renders cleanly with one-tap WhatsApp/text sharing, each activity page displays its assigned coordinator, and phone/WhatsApp links appear strictly when explicitly opted in.

**Acceptance Scenarios**:

1. **Given** an organizer or editor creates an official announcement on a festival, **When** they optionally provide a circular number/label, bilingual title, and full bilingual notice text (up to 3,000 characters), **Then** the circular displays cleanly in full on the event notices/info board without truncation, can be pinned as important, and offers a one-tap **Copy / Share** action formatted cleanly for community messaging groups.
2. **Given** an organizer configures contacts for a festival or an individual activity, **When** they assign one or more coordinators (name, role/title, village/unit, optional phone/WhatsApp number, and explicit **Show phone publicly** opt-in toggle) to specific activities, **Then** visitors viewing that activity or its registration screen see the assigned coordinator(s) right in context—displaying one-tap Call / WhatsApp links **only** when the public-phone opt-in is explicitly enabled.
3. **Given** a coordinator's phone opt-in is disabled (the default), **When** any public visitor views the activity or event page, **Then** the coordinator's name and role are shown without exposing their phone number.

---

### Edge Cases

- **Legacy festival-level payment records**: Existing festivals using Spec 027's per-member payment status must migrate smoothly without losing previously verified records or breaking existing payment receipts.
- **Mixed Singles + Doubles in the same paid game**: When a festival sets fee billing to **Per activity/game**, registering in both Singles and Doubles of the same activity counts as one game fee; when set to **Per category entry**, each registration is billed separately. Switching billing basis after payments exist must warn organizers rather than silently erasing verified receipts.
- **Zero-fee (free) activities**: Free activities (`fee = 0`) must never show "Unpaid / Unverified" warnings or ask participants to upload payment receipts; they clearly display as **Free / No Fee**.
- **Family multi-game receipt upload**: One family transfer screenshot (e.g., ₹400 covering 2 family members × 2 games each) must support selecting specific registrations/activities across multiple family members in one upload and marking all covered entries **Verified** upon staff approval.
- **Staggered deadlines and pre-registration**: If a visitor tries to register for both a closed activity (past its per-activity deadline) and an open activity in the same submission, the form disables closed activities upfront and rejects any direct submission targeting a closed activity with a clear bilingual error.
- **Cap enforcement with cap-exempt activities**: A participant with 2 Sports + 1 Competitive Cultural entry is blocked from adding a 2nd Competitive Cultural entry, but may still register for a cap-exempt showcase/discussion activity without overriding caps.
- **Talent nomination privacy & duplicates**: Two villagers may independently nominate the same talented student; staff see potential duplicate nominations side-by-side and can link/merge without exposing either nominator's phone number publicly.
- **Offline access**: Public print views work from cached public data if already loaded; submitting new registrations, receipts, or talent nominations while offline displays a clear bilingual offline notice rather than failing silently.
- **No hardcoded community or activity names**: All fee amounts, deadlines, custom intake prompts, rules declarations, recognition categories, circular numbers, and coordinator titles are 100% organizer-configured data (zero fixed names in code).

## Requirements *(mandatory)*

### Functional Requirements

#### Per-Game Fee Configuration & Per-Entry Payment Tracking

- **FR-001**: Organizers MUST be able to configure a non-negative participation fee amount (defaulting to `0` for free activities) on each activity, a fee billing basis defaulting to **Per activity/game** (so entering both Singles and Doubles in the same activity incurs one game fee) with an optional organizer switch to **Per category entry**, and optional bilingual offline/venue fee instructions displayed on the event registration and Participant Sheet pages.
- **FR-002**: System MUST track payment verification status (`FREE`, `UNVERIFIED`, `PENDING`, `VERIFIED`, `REJECTED`) **per payable unit** for each participant—defaulting to per `(participant, activity)` under **Per activity/game** billing, or per individual category registration when switched to **Per category entry**—so verifying payment for one game NEVER marks other unpaid games as paid.
- **FR-003**: Payment receipt uploads (both visitor and signed-in) MUST allow selecting specific unpaid activity entries (for one player or multiple family members in the same festival), display the expected fee total for selected entries when fees are configured, and upon staff approval mark **only** those covered entries as `VERIFIED`.
- **FR-004**: Signed-in members viewing **My Entries & Status** and authorized staff viewing the Participant Sheet MUST see per-entry payment status and a private fee summary (total payable, amount verified, remaining balance due); public pages, public exports, and offline public caches MUST strictly exclude all individual payment statuses, balances, and receipt data.

#### Printable Verification Lists & Staff Check-In Clipboard Sheets

- **FR-005**: System MUST provide a dedicated browser print-ready **Public Verification List** view (for direct printing or Save as PDF, without server-side PDF generation) grouped by Activity → Category (filterable by activity/category, supporting English, Hindi, or bilingual EN+HI display) displaying event header metadata, generation date/time, serial numbers, player names, villages/units, and partner/team status with clean category page breaks and strictly zero personal contact details, ages, DOBs, staff notes, or payment data.
- **FR-006**: System MUST provide an authorized-staff-only browser print-ready **Staff Check-In Clipboard Sheet** view (for direct printing or Save as PDF) grouped by Activity → Category displaying staff verification context (father/spouse name, mobile number, per-entry fee due & payment status) alongside blank columns for **Receipt No.**, **Present / Check-In**, and **Signature**.
- **FR-007**: Public verification pages MUST include a one-tap **Share / Copy Verification Notice** helper generating a plain-language bilingual summary with a direct link to the live Participant Sheet.

#### Per-Activity Deadlines, Cap Exemption & Custom Intake Fields

- **FR-008**: Each activity MUST support an optional per-activity registration closing date/time that independently closes public registration for that activity once passed, even while other activities in the same festival remain open.
- **FR-009**: Festival participation caps (e.g., max sports and max cultural activities per person) MUST remain strictly enforced by default, while each activity MUST support an organizer-configurable **Counts toward participation cap** flag (default: enabled) so non-competitive showcases or community discussions can optionally be excluded from consuming a competitive cap slot.
- **FR-010**: Each activity MUST support organizer-configured bilingual custom intake prompts (short text or predefined choices, optional or required, defaulting to **staff-only visibility** with an explicit per-prompt organizer opt-in toggle to display safe answers publicly) and an optional mandatory bilingual rules/declaration confirmation checkbox; required prompts and declarations MUST be validated before submission and stored alongside the registration for staff review.

#### Talent Felicitation Nominations

- **FR-011**: Organizers MUST be able to enable a **Talent Felicitation Nominations** workflow per festival with configurable bilingual instructions, optional closing date/time, and data-driven recognition categories (e.g., Academics, Sports, Arts, Public Service).
- **FR-012**: Both visitors (rate-limited) and signed-in members MUST be able to submit self-nominations or third-party nominations capturing nominee name (EN/HI), father/spouse name, village/unit, recognition category, achievement description, optional private nominee phone, optional supporting proof image (mobile-compressed, type/size validated, location/camera metadata stripped, stored privately), and nominator name/phone, returning a unique confirmation reference code.
- **FR-013**: Authorized staff MUST be able to review pending talent nominations in the Event Manager Requests inbox (with private zoomable proof image, duplicate hints, audit history, and Shortlist / Approve / Reject actions) and print a clean **Ceremony Calling Sheet**; approving a nomination MUST keep the honoree private on the ceremony shortlist by default until an organizer explicitly triggers publishing to the public event recognition/awards section (which MUST expose strictly public-safe fields—display name, village/unit, recognition category, and achievement title—and MUST NEVER expose supporting proof photos, which remain strictly private to authorized staff and the signed-in submitter forever).

#### Official Numbered Circulars & Activity Coordinators

- **FR-014**: Event announcements MUST support full-length bilingual official circulars with an optional circular number/label, bilingual title, body text up to 3,000 characters, important/pinned flag, and one-tap plain-text copy/share for messaging groups, while preserving support for short live notices.
- **FR-015**: Organizers MUST be able to link coordinator contacts (name, bilingual role/title, village/unit, optional phone/WhatsApp number, and explicit opt-in public visibility flag defaulting to hidden) to specific activities as well as the overall festival; activity pages and registration screens MUST surface assigned coordinators and render Call / WhatsApp links strictly when public phone visibility is opted in.

#### Bilingual Parity, Accessibility & Privacy Guardrails

- **FR-016**: All new forms, print views, badges, statuses, validation messages, and organizer controls MUST provide 100% English and Hindi parity, plain-language copy for non-technical users, ≥ 48 px touch targets on interactive controls, ≥ 16 px body text, and zero hardcoded community, activity, or recognition category names.
- **FR-017**: All private data introduced by this feature (per-entry payment statuses/balances, receipt images, staff-only custom intake prompt responses, talent nomination contact details, nominee supporting proof photos, and non-opted-in coordinator phones) MUST remain strictly excluded from public pages, public printouts, public exports, and offline public caches, with automated privacy tests verifying zero leakage.

### Key Entities *(include if feature involves data)*

- **Activity Fee & Intake Configuration**: Per-activity settings holding participation fee amount, fee billing basis, per-activity registration closing date/time, participation-cap inclusion flag, custom bilingual intake prompt definitions, and optional mandatory rules/declaration text.
- **Entry Payment Status**: Private per-participant, per-payable-activity/entry payment state (`FREE`, `UNVERIFIED`, `PENDING`, `VERIFIED`, `REJECTED`), fee due amount snapshot, verified receipt reference, last-updated actor/timestamp, and versioned audit metadata.
- **Talent Nomination Submission**: A reviewable nomination for a festival's recognition/felicitation ceremony containing a unique reference code, nominee bilingual identity and village/unit, private nominee/nominator contact details, recognition category, achievement summary, optional sanitized private proof image, status (`PENDING`, `SHORTLISTED`, `APPROVED`, `REJECTED`), optional linked member/award record, and staff review audit fields.
- **Official Circular / Notice**: An enhanced bilingual festival notice supporting optional circular number/label, bilingual title, extended full-circular body text, optional activity link, and pinned/important status.
- **Activity Coordinator Assignment**: A data-driven coordinator entry linked to a festival or specific activity with bilingual name, role, village/unit, optional contact phone, and explicit public-visibility opt-in flag.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of multi-game participants with partial payment (e.g., paid for 1 of 2 paid games) show accurate per-game Verified vs. Unverified status and exact remaining fee balance in staff view and personal status strip, with 0 cross-game false-paid markings.
- **SC-002**: Organizers generate and save/print a clean, grouped Public Verification PDF for 200+ participants across 10+ activities in under 15 seconds with 0 personal contact fields leaked, and a Staff Check-In Clipboard Sheet in one click.
- **SC-003**: Activities with staggered deadlines close public registration automatically at their exact configured closing time without disrupting other open activities, and 100% of required custom prompts and rules declarations are enforced before submission.
- **SC-004**: Community members complete and submit a Talent Felicitation nomination (including optional phone-compressed proof image) on a mobile phone in under 2 minutes; 100% of proof images have location metadata stripped and remain inaccessible to unauthorized callers.
- **SC-005**: Organizers publish full-length numbered bilingual circulars without truncation and link activity-specific coordinators so visitors identify the right coordinator for any activity in under 10 seconds, with 0 non-opted-in phone numbers exposed.
- **SC-006**: 100% of new user-facing controls meet ≥ 48 px touch target height, ≥ 16 px body text, and 100% English/Hindi translation parity.

## Assumptions

- Official verified payment receipt generation, reconciliation, and printable offline fee registers are cleanly separated into **Spec 029** (`specs/029-verified-payment-receipts/spec.md`), and offline tournament paperwork + mass-start direct podium scoring into **Spec 030** (`specs/030-offline-paperwork-podium-and-stage/spec.md`), both building cleanly on the per-entry payment and activity model established here in **Spec 028**.
- Existing Spec 027 payment receipt screenshot upload, location/camera metadata stripping, private media isolation, and Event Manager 4-tab Requests inbox are reused and extended cleanly (adding the Talent Nominations sub-tab).
- Existing festival participation caps (maximum sports and maximum cultural activities per person) remain enforced by default unless an organizer explicitly marks a specific non-competitive activity as cap-exempt or adjusts the festival cap.
- Public coordinator WhatsApp/phone display follows the existing explicit public-phone visibility opt-in model established in Spec 019 (strictly defaulting to hidden per Constitution II).
- Payment handling remains manual offline verification only; online payment gateways and automated ticketing remain strictly out of scope.
