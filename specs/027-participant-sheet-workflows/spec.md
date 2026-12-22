# Feature Specification: Participant Sheet Bilingual Search, Partner Matching, Identity Claims, Payment Receipts & Direct Admin Edits

**Feature Branch**: `027-participant-sheet-workflows`

**Created**: 2026-12-21

**Status**: Ready for Planning

**Replaced in part**: Receipt upload and payment status are replaced by decision [0002](../../docs/adr/0002-invoices-only-no-payment-tracking.md) and [spec 034](../034-invoices-only/spec.md), once that is built.

> **Changed on 2026-12-22 by [spec 032](../032-registration-payment-readiness/spec.md)**: when an event takes cash at the venue, people are not asked to upload a payment
> photo. The upload in this spec stays only for events set to take payment photos. Photos already sent can still be checked.


**Input**: User description: "those who want partner. do we have correct wrokflow for them ? should we suggest them others who need partners as well and also allow to enter name ? withdrawing person name should not be allowed without a login person. we need to know who is requesting withdrawal. I would like to put english and hindi both version of sheets so a person can serach with both. if one field is missing then we show whatever we have in case of people enter them from outside. we should also allow 'its me' option for a person who signup to our website and want to link player identity with themselves. we can approve if it feels correct. suggest button is not highlighting , should give some saperation with color change. we also should allow payment reciept screenshot upload allowed for players. we'll approve if thats correct. allow admin (me) to edit anything i want without approval. prepare spec for these. you may also suggest improvements if you find any"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Bilingual English & Hindi Participant Sheet with Cross-Language Search and Automatic Fallback (Priority: P1)

Organizers maintain event participant lists in both English and Hindi—either by importing a single combined bilingual spreadsheet with English and Hindi columns side-by-side, or by uploading a second-language spreadsheet (or exported translation sheet) that enriches existing entries without duplicating players. Every community member—whether comfortable in English or Devanagari—can read the list naturally and find any player by typing in either script. When a participant registers from outside the sheet or suggests an edit in only one language, the system automatically displays whichever language is present so no name or village ever appears blank.

**Why this priority**: Many community families read Hindi while younger members or organizers search in English; single-script entries prevent half the community from finding their own names on the live sheet.

**Independent Test**: Import bilingual English and Hindi participant rows (via a combined bilingual sheet and via a second-language translation sheet matched to existing participants), include one Hindi-only row and one English-only row, then switch between English and Hindi site views and search in both scripts to verify display fallback, cross-script search results, and zero duplicate creation.

**Acceptance Scenarios**:

1. **Given** a participant has both an English name and a Hindi name (and English and Hindi village/unit names), **When** a visitor views the Participant Sheet in English, **Then** the English name and village are displayed as primary text; **When** the visitor switches to Hindi, **Then** the Hindi name and village are displayed as primary text.
2. **Given** a participant was added from an external registration or edit suggestion with only a Hindi name (English name missing), **When** a visitor views the Participant Sheet in English, **Then** the system automatically displays the Hindi name rather than leaving the field blank (and vice versa when only English is present on the Hindi site).
3. **Given** a participant has both English and Hindi names stored, **When** a visitor on the English site types the Hindi name into the search box—or a visitor on the Hindi site types the English name—**Then** the matching participant row appears in the search results immediately.
4. **Given** an organizer has a single combined bilingual spreadsheet with English and Hindi columns side-by-side, **When** they import it, **Then** both English and Hindi names, villages, and team/partner labels are stored on each participant record cleanly.
5. **Given** an organizer already imported an English (or Hindi) sheet and later uploads a second-language sheet (or an exported translation workbook containing participant reference identifiers, mobile numbers, or serial numbers), **When** the organizer previews and confirms the import, **Then** matched participants are enriched with their second-language values without creating duplicate player records, and any ambiguous rows are clearly flagged in preview before committing.

---

### User Story 2 - Guided Partner Matching and Partner Name Entry for Doubles (Priority: P1)

A participant registered in a Doubles category without a partner (or wanting to specify/change a partner) gets a clear, guided workflow right from the Participant Sheet. Instead of seeing only an empty text box, they can browse other unpaired participants in the same Doubles category who are also looking for a partner, tap one of them to suggest forming a pair, or type a partner's name manually if their preferred partner is not listed yet. Organizers review and approve the pairing in one step, with mutual requests highlighted.

**Why this priority**: Doubles categories cannot be drawn until unpaired players are matched; surfacing available unpaired partners directly in the flow drastically reduces phone calls and manual coordination.

**Independent Test**: Open a Doubles category with at least three unpaired players ("Looking for a partner"), suggest pairing Player A with Player B from the suggested list (and have Player B also request Player A to verify mutual-match highlighting), submit a custom partner name for Player C, and approve both in the organizer review queue to verify that Player A and Player B are combined into one pair while Player C's requested partner name is recorded.

**Acceptance Scenarios**:

1. **Given** a participant row in an unlocked Doubles category is marked as "Looking for a partner", **When** someone opens the partner/edit flow for that row, **Then** the screen displays a selectable list of other active unpaired participants in that exact same Doubles category (showing only public-safe details: display name and village/unit), alongside a clear option to type a custom partner name instead.
2. **Given** a participant selects another unpaired player from the suggested list and submits the request, **When** an organizer reviews the pending request, **Then** the organizer sees both players clearly (and sees a prominent **"Mutual Match"** highlight when the other player also requested this same person) and can approve in one action to combine both unpaired entries into a single Doubles pair.
3. **Given** a participant types a custom partner name for someone not yet in the unpaired list and submits, **When** an organizer approves the suggestion, **Then** the requested partner name is saved on the entry for organizer follow-up without clearing the entry's "Looking for a partner" status until an actual pair is formed.
4. **Given** a Doubles participant whose partner was previously suggested or paired has changed plans before draw lock, **When** they open the edit flow, **Then** they can explicitly mark themselves as "Looking for a partner" so they appear in the available-partner pool once approved.
5. **Given** one of the two players in a pending pair suggestion is already paired, withdrawn, or in a draw-locked category by the time staff review it, **When** the organizer attempts to approve the pair suggestion, **Then** the system blocks the merge with a clear plain-language explanation rather than creating a broken or duplicate pair.

---

### User Story 3 - Signed-In Withdrawal Guard and Highlighted Suggest Edit Controls (Priority: P1)

To protect the official participant list from anonymous pranks or accidental removals, requesting to withdraw a participant is restricted exclusively to signed-in community members so organizers always know the verified identity of the person asking for withdrawal. At the same time, the "Suggest Edit" button on every editable row is styled with distinct color separation and contrast so non-technical users immediately spot how to report a mistake.

**Why this priority**: Preventing unauthorized anonymous withdrawals protects trust in the source-of-truth list, and making the primary "Suggest Edit" button visually unmistakable directly addresses current user confusion on the live page.

**Independent Test**: Visit the Participant Sheet while signed out to verify that the "Suggest Edit" button stands out with clear color contrast and that the withdrawal option requires sign-in (and rejects direct unauthenticated withdrawal attempts); then sign in and submit a withdrawal request to verify the organizer inbox displays the verified requester's identity.

**Acceptance Scenarios**:

1. **Given** a visitor browses the Participant Sheet in either Card View (mobile) or Sheet View (desktop), **When** they look at an unlocked participant row, **Then** the "Suggest Edit" button uses a distinct, high-contrast accent color treatment visually separated from neutral row badges and surrounding text, while locked rows remain clearly muted with a lock indicator.
2. **Given** an unauthenticated visitor opens the "Suggest Edit" drawer for an unlocked row, **When** they view the withdrawal section, **Then** the withdrawal option is disabled/gated with a plain-language explanation that sign-in is required to withdraw a name, plus a one-tap "Sign in" action that returns them to the same page after signing in.
3. **Given** an unauthenticated user attempts to submit a withdrawal request by any means, **When** the system processes the submission, **Then** the request is rejected with a clear authentication-required message and no pending withdrawal suggestion is created.
4. **Given** a signed-in community member submits a withdrawal request for an unlocked entry, **When** an organizer opens the pending Edit Suggestions queue, **Then** the organizer clearly sees the verified signed-in member's name (and whether they are the linked player themselves or requesting on another player's behalf) before approving or rejecting the withdrawal.

---

### User Story 4 - "It's Me" Player Identity Claim & Personal "My Entries" Status Strip (Priority: P2)

A community member who signs up on the website and sees their own name on the Participant Sheet (originally imported from Excel or entered by staff as an unclaimed guest player) can tap **"It's Me"** on their row to request linking that player identity to their account. Organizers verify the claim side-by-side and approve it so all of that player's entries, matches, scores, and future updates belong to their signed-in account. Once signed in (and especially after claiming their identity), members see a compact **"My Entries & Status"** strip at the top of the Participant Sheet showing their activities, partner status, private payment verification status, and any pending edit or claim requests.

**Why this priority**: Most participants were bulk-imported without accounts; "It's Me" turns passive readers into verified owners of their own entries without requiring organizers to distribute secret claim codes, and the personal status strip saves families from scrolling through hundreds of rows.

**Independent Test**: Sign in as a new member whose account is not linked to an imported guest player, tap "It's Me" on that guest player's row, submit an optional verification note, verify the pending claim appears in the personal strip, approve the claim as an organizer, and verify that all registrations and history transfer to the signed-in member, the row shows **"You"**, and the **"My Entries & Status"** strip displays their linked entries and private payment/partner status.

**Acceptance Scenarios**:

1. **Given** a signed-in member views the Participant Sheet and sees an unclaimed guest player row, **When** they expand the card or look at the row actions, **Then** they see an **"It's Me"** button (with a plain-language info tip explaining that an organizer will verify and link their profile).
2. **Given** a signed-in member taps **"It's Me"**, **When** they review the confirmation drawer and submit (with an optional private verification note such as village, father's name, or mobile confirmation visible only to staff), **Then** a pending identity claim is created with a confirmation reference code and the member sees a "Claim Pending" state on that row and in their top status strip.
3. **Given** an organizer opens the Event Manager Requests inbox, **When** they inspect pending **"It's Me" Identity Claims**, **Then** they see a side-by-side comparison of the signed-in requester's account profile and the imported guest player profile (including the guest's registered activities and private details visible only to authorized staff).
4. **Given** an organizer approves an "It's Me" claim, **When** approval completes, **Then** the guest player profile is merged into the signed-in member's profile—transferring all event registrations, teams, matches, scores, and awards without duplicates—and any other conflicting pending claims for that same guest profile are automatically closed/rejected with an audit record.
5. **Given** a player row is already linked to a signed-in account, **When** another user views that row, **Then** the "It's Me" button is not shown; when the linked owner themselves views that row while signed in, **Then** it displays a clear **"You"** badge instead of "It's Me".
6. **Given** a signed-in member has linked entries or pending claims/receipts in the event, **When** they open the Participant Sheet, **Then** a compact **"My Entries & Status"** strip at the top shows their activities, partner status, private payment receipt status (with one-tap upload or re-upload if rejected), and pending claim/edit items.
7. **Given** an unauthenticated visitor views the Participant Sheet, **When** they see an unclaimed guest row, **Then** tapping an identity link prompt directs them to sign in first rather than allowing an anonymous claim.

---

### User Story 5 - Payment Receipt Screenshot Upload (Single or Family) and Organizer Verification (Priority: P2)

Players or families who have paid their event participation fee offline (for example via UPI, bank transfer, or cash receipt) can upload a screenshot or photo of their payment receipt—without needing to sign in first—for one participant or for multiple family members covered by the same transfer. Large phone screenshots are automatically optimized on the device before upload so submission works reliably even on weak venue mobile networks. Uploaded receipts and payment verification statuses remain strictly private (never shown on the public sheet or exposed via public links). Organizers inspect the private receipt screenshot in the approval inbox and mark it **Approved (Verified)** or **Rejected** with a clear reason; signed-in linked players and uploaders see their private status and can re-upload in one tap if rejected.

**Why this priority**: Collecting and verifying offline participation fee screenshots via scattered WhatsApp chats is error-prone and hard to reconcile against the official participant sheet; allowing frictionless no-login upload while keeping receipts and payment status strictly private respects both non-technical families and community privacy.

**Independent Test**: Upload a payment receipt screenshot both while signed out (selecting two family members covered by one transfer and entering submitter name/phone) and while signed in; verify that large images are optimized before upload, that the receipt image and payment status are strictly hidden from public pages and unrelated users, and that an organizer can inspect, approve (marking all covered participants Verified), or reject with a reason (allowing a signed-in member to re-upload from their status strip).

**Acceptance Scenarios**:

1. **Given** a visitor or signed-in member opens the **"Upload Payment Receipt"** action from a participant row (or from the "My Entries & Status" strip), **When** they select a receipt screenshot/photo from their phone gallery or camera, optionally add amount paid, transaction/UTR note, and optionally pick additional family participants in the same event covered by the same payment (plus optional submitter name/phone if signed out), and submit, **Then** oversized images are automatically resized/compressed on the device, embedded location metadata is stripped before storage, a unique confirmation reference code is displayed, and the receipt enters the organizer review queue as "Pending Verification".
2. **Given** a payment receipt screenshot has been uploaded and/or verified, **When** any unauthenticated visitor or unrelated community member views the Participant Sheet or attempts to open the receipt, **Then** neither the receipt image, nor the transaction note, nor any "Paid / Verified" badge is exposed publicly—receipt details and payment statuses remain strictly private to authorized event staff and the authenticated uploader/linked participant.
3. **Given** an organizer opens the Payment Receipts review queue in the Event Manager, **When** they open a pending receipt, **Then** they see the zoomable/expandable receipt image, all covered participant(s) and their activities, the uploader's details and transaction note, and one-tap **Approve** and **Reject** actions.
4. **Given** an organizer approves a payment receipt covering one or more family participants, **When** approval completes, **Then** every covered participant's private event payment status updates to **Verified**, the organizer's identity and timestamp are recorded in the audit history, and any linked signed-in member sees **Verified** in their private "My Entries & Status" strip.
5. **Given** an organizer rejects a payment receipt (for example, blurry screenshot or mismatched amount) with a short reason, **When** the signed-in linked participant or uploader checks their "My Entries & Status" strip, **Then** they see the rejection reason and a one-tap **Upload New Receipt** action while preserving the audit history of the prior attempt.

---

### User Story 6 - Site Admin Instant Direct Editing Without Approval Queue (Priority: P2)

When a **Site Admin** browses the Participant Sheet and spots a typo, wrong village, missing Hindi/English spelling, wrong category, partner update, phone/age fix, payment verification change, or needed withdrawal, they can edit the row directly right on the sheet and save immediately—bypassing the "Suggest Edit → Approve" two-step queue while preserving a full audit trail and safety confirmations. Non-Admin roles (including Event Organizers, Scorers, Members, and visitors) continue using the approval-gated workflow.

**Why this priority**: Requiring the primary Site Admin to submit edit suggestions to themselves and then switch to another screen to approve them slows down event-day operations and pre-draw cleanup, while limiting direct bypass strictly to Site Admins preserves governance discipline.

**Independent Test**: Sign in as a Site Admin, open the Participant Sheet, use the direct **"Edit"** action on a row to update English and Hindi names, village, phone, category, partner, notes, and payment status in one save, and verify the sheet updates immediately without creating a pending suggestion while recording the change in the audit history; then sign in as a non-Admin (including an Event Organizer) and verify direct editing is unavailable and blocked.

**Acceptance Scenarios**:

1. **Given** a **Site Admin** views the Participant Sheet, **When** they look at any participant row, **Then** they see a clearly labeled direct **"Edit"** action right on the row, giving them access to all public fields, bilingual English/Hindi fields, private staff details, category, partner/needs-partner state, registration status (including withdraw/restore), staff notes, and manual payment verification status.
2. **Given** a Site Admin edits fields on an unlocked row and clicks **Save**, **Then** the changes apply immediately to the official participant list and member profile, no pending edit suggestion is created, and an audit history entry logs the Admin, timestamp, and exact before/after changes (with private fields masked in general logs per privacy rules).
3. **Given** a Site Admin edits a row in a draw-locked or live category, **When** they modify safe descriptive fields (such as spelling in English/Hindi, village, contact info, staff notes, or payment status), **Then** the edit saves directly; **When** they attempt a structural change on a draw-locked entry (such as moving category or withdrawing), **Then** the system displays an explicit confirmation warning explaining the impact on the locked draw before applying the override.
4. **Given** any non-Admin user (including an Event Organizer, Scorer, Member, or unauthenticated visitor) views the Participant Sheet or attempts a direct-edit action, **Then** direct editing is neither shown nor permitted—all their row changes must go through the approval-gated workflow.

---

### Edge Cases

- **Missing one language in bilingual records**: If a participant has only Hindi or only English (e.g., added via public registration or single-language Excel), the sheet never shows a blank primary name or blank village in either locale, and searching in whichever script exists still finds the row.
- **Duplicate creation prevention during bilingual import**: If an organizer uploads an English sheet and later uploads a Hindi sheet for the same festival, matching by participant reference identifier, mobile number, or serial number prevents doubling the participant list; rows that cannot be matched with high confidence are flagged in the import preview for organizer confirmation rather than silently creating duplicates.
- **Partner already paired before approval**: If Player A suggests pairing with Player B, and before staff review it Player B is paired with Player C (or withdrawn, or the category draw is locked), approving Player A's suggestion fails cleanly with a clear conflict explanation rather than corrupting Player B's active pair.
- **Same-person or cross-category pairing**: A player cannot suggest themselves as their own partner, and the suggested unpaired partner picker only lists active unpaired players in the **exact same Doubles category** (never from a different game or incompatible age/gender division).
- **Multiple "It's Me" claims on the same guest profile**: Two different signed-in accounts may mistakenly claim the same common-name guest player; staff inspect both side-by-side, and approving one immediately prevents the other from being approved against the now-claimed profile.
- **Claiming multiple duplicate guest profiles**: A signed-in member who was imported twice under slightly different spellings (e.g., once in Sports and once in Cultural) can submit "It's Me" on another unclaimed guest row so staff can merge both into their single account.
- **Guest payment receipt abuse & privacy**: Because unauthenticated visitors can upload payment receipt screenshots, submissions must be rate-limited to prevent spam, never reveal whether a participant has already paid or show prior receipts, and restrict uploaded receipt viewing exclusively to authorized event staff (plus the signed-in linked owner once claimed/logged in).
- **Oversized, unsupported, or corrupt receipt files**: Large phone screenshots are automatically resized/compressed on the device before upload; non-image files, corrupt images, or files still exceeding the upload limit after compression are rejected with a friendly bilingual message, and all accepted images have GPS/EXIF metadata stripped before storage.
- **Offline connectivity**: Viewing cached public bilingual names/villages works offline (with strictly zero private staff fields, verification notes, or payment receipts cached on shared devices); submitting partner suggestions, withdrawals, "It's Me" claims, payment receipt uploads, or direct Admin edits requires connectivity and displays a clear bilingual offline notice rather than failing silently.
- **Multi-member (Doubles/Team) rows**: For rows representing a pair or team, "It's Me" lets a signed-in user choose which unclaimed team member is them; Site Admin Direct Edit lets the Admin choose which member's details to edit (or edit team/registration fields); payment receipt upload lets the user select one or more specific participants covered by the transfer.
- **Name spelling sync on Doubles/Team labels**: When a Site Admin or approved edit updates a member's English or Hindi name, any auto-derived Doubles pair label stays in sync in both scripts without overwriting custom club/team names.

## Requirements *(mandatory)*

### Functional Requirements

#### Bilingual Participant Sheet, Search & Format Guide

- **FR-001**: System MUST store optional English and Hindi versions of participant-facing text fields—specifically player display name (English & Hindi), village/unit (English & Hindi), and team/pair display label (English & Hindi)—so both scripts coexist on a single participant record.
- **FR-002**: System MUST render participant names, villages, and team/pair labels in the visitor's active site language (English or Hindi) when available, and MUST automatically fall back to the other language whenever the active language's field is empty.
- **FR-003**: Participant Sheet search MUST match across both English and Hindi values (player name, partner/team name, village/unit, activity name, and category name) regardless of which site language the visitor currently has selected.
- **FR-004**: Organizers MUST be able to import and export bilingual English and Hindi participant sheet data using **both**: (a) a single combined bilingual spreadsheet with English and Hindi columns side-by-side, and (b) a second-language spreadsheet upload (or exported translation sheet) matched to existing festival participants by stable participant/registration identifier, mobile number, or serial number without creating duplicate player records; unmatched or ambiguous rows MUST be surfaced in the import preview for confirmation before committing.
- **FR-005**: Participants suggesting an edit and Site Admins editing directly MUST be able to enter or fix either the English value, the Hindi value, or both, without being forced to fill both scripts.
- **FR-006**: The organizer spreadsheet template and bilingual Excel import format documentation MUST be updated to clearly specify both the combined bilingual column layout and the second-language translation-sheet matching workflow.

#### Guided Partner Workflow

- **FR-007**: For any unlocked Doubles category row, the edit/partner flow MUST offer a guided partner workflow allowing the user to: (a) browse and select from other active participants in the **same Doubles category** who are marked "Looking for a partner", (b) enter a custom partner name in text if their preferred partner is not yet listed, or (c) toggle their own status as "Looking for a partner".
- **FR-008**: The suggested unpaired-partner list shown to the public MUST expose only public-safe details (display name with bilingual fallback and village/unit) and MUST exclude the current player themselves and any already-paired or withdrawn entries.
- **FR-009**: When a participant selects another unpaired player from the same Doubles category, the organizer review queue MUST display both players side-by-side and MUST prominently highlight when a **Mutual Match** exists (both players requested each other).
- **FR-010**: Approving a partner suggestion that targets another active unpaired participant in the same unlocked Doubles category MUST atomically combine both entries into a single Doubles pair and record the action in the audit history.
- **FR-011**: Approving a partner suggestion with a free-text custom partner name MUST save the requested partner name on the registration while keeping "Looking for a partner" active until an actual pair is formed by staff.
- **FR-012**: System MUST reject approval of a pair suggestion if either participant is no longer active/unpaired or if the category has been locked for draw, displaying a clear reason to staff.

#### Withdrawal Protection & Visual Highlighting

- **FR-013**: Requesting withdrawal of any participant registration MUST require an authenticated signed-in member account; unauthenticated visitors MUST NOT be able to submit withdrawal requests either through the interface or directly.
- **FR-014**: In the "Suggest Edit" drawer, unauthenticated visitors MUST see the withdrawal option clearly gated with a plain-language sign-in requirement and a convenient sign-in link that returns them to the same event sheet; all other non-withdrawal edit suggestions remain available as before. **Changed 2026-12-22:** the withdrawal option is gone from this drawer and the server refuses it for everyone, because each request made staff a warning to handle. Members still withdraw their own entries from their profile, and staff withdraw entries in the sheet.
- **FR-015**: Every withdrawal request shown in the organizer review queue MUST prominently display the verified signed-in requester's name and clearly indicate whether the requester is the linked participant themselves or another signed-in community member requesting on their behalf.
- **FR-016**: The **"Suggest Edit"** action button on unlocked rows in both Card View and Sheet View MUST use a distinct, high-contrast accent color treatment that visually separates it from neutral card/table backgrounds and read-only badges, meeting accessible contrast standards in both light and dark themes and maintaining at least 48 px touch target height.

#### "It's Me" Identity Claim & Personal "My Entries" Status Strip

- **FR-017**: Signed-in community members viewing the Participant Sheet MUST see an **"It's Me"** action on rows containing an unclaimed guest player record (including individual unclaimed members within a Doubles/Team row), accompanied by a plain-language help tip explaining staff verification.
- **FR-018**: Submitting an "It's Me" claim MUST record the requesting signed-in member, the target unclaimed guest player, an optional private verification note (visible only to staff), and a unique confirmation reference code, while preventing duplicate pending claims by the same user for the same guest player.
- **FR-019**: Rows already linked to the currently signed-in member MUST display a clear **"You"** indicator instead of "It's Me"; rows already linked to another signed-in account MUST NOT expose an "It's Me" button.
- **FR-020**: Signed-in community members who have linked entries, pending "It's Me" claims, pending edit suggestions, or payment receipts for the festival MUST see a compact **"My Entries & Status"** strip at the top of the Participant Sheet displaying their registered activities, partner status, private payment receipt status (Pending / Verified / Rejected with rejection reason and one-tap upload/re-upload), and pending claim/edit items.
- **FR-021**: The organizer Event Manager Requests inbox MUST include a review queue for pending **"It's Me" Identity Claims** showing a side-by-side comparison of the requester's signed-in profile and the unclaimed guest player's profile (including private details and all event entries for authorized staff only).
- **FR-022**: Approving an "It's Me" claim MUST atomically merge the unclaimed guest player into the requester's signed-in member profile—transferring all registrations, teams, matches, scores, and awards without creating duplicates—log the approval in audit history, and automatically close/reject any remaining conflicting pending claims for that same guest player.
- **FR-023**: Rejecting an "It's Me" claim MUST leave the guest player unclaimed, record an optional staff review note and audit log entry, and inform the requester of the decision without exposing private details of the guest player.

#### Payment Receipt Screenshot Upload & Private Verification

- **FR-024**: Both unauthenticated visitors and signed-in members MUST be able to upload an offline payment receipt image for one participant or for multiple family participants in the same event covered by a single transfer, along with an optional amount paid and transaction/UTR reference note (plus optional submitter name and callback phone when signed out). Unauthenticated uploads MUST be rate-limited to prevent spam and MUST return a unique confirmation reference code.
- **FR-025**: Before upload, oversized phone photos/screenshots MUST be automatically resized/compressed on the device so uploads remain fast on weak mobile networks; the system MUST still enforce file type and maximum size validation, strip embedded location/camera metadata before storage, and reject corrupt or unsupported files with a friendly bilingual message.
- **FR-026**: Payment receipt images, transaction notes, and payment verification statuses MUST stay **strictly private**—never appearing on the public Participant Sheet, public activity pages, or public exports—and MUST be accessible exclusively to authorized event staff and (when signed in) the uploader or linked participant themselves.
- **FR-027**: The organizer Event Manager Requests inbox MUST include a **Payment Receipts** review queue showing each receipt's zoomable image preview, all covered participant(s) and their activities, uploader details and transaction note, and one-tap **Approve (Mark Verified)** and **Reject (with reason)** actions.
- **FR-028**: Approving a payment receipt MUST mark every covered participant's private event payment status as **Verified** and record the verifier, timestamp, and reference in the audit history; rejecting a receipt MUST record the staff reason, surface it privately to the signed-in uploader/linked participant with a one-tap re-upload option, and preserve audit history of prior attempts.
- **FR-029**: Payment verification MUST remain purely manual offline proof review (no online payment gateway or automated billing), and MUST NOT automatically block or delete a participant's registration unless staff manually withdraw them.

#### Site Admin Direct Editing Without Approval

- **FR-030**: Direct instant editing on the Participant Sheet without going through the approval queue MUST be restricted strictly to **Site Admins**; Event Organizers, Scorers, Members, and unauthenticated visitors MUST NOT be shown or permitted direct-edit actions on the Participant Sheet.
- **FR-031**: Site Admins MUST see a clearly labeled **"Edit"** action right on each Participant Sheet row allowing immediate updates to English and Hindi names/villages/team labels, private staff member details, category, partner/needs-partner state, registration status (including withdraw or restore), staff notes, and manual payment verification status—saving immediately without creating a pending edit suggestion.
- **FR-032**: Every Site Admin direct edit MUST create an audit history entry recording who edited what and when (masking private personal fields in general audit logs according to privacy rules).
- **FR-033**: Site Admins MUST be able to fix descriptive, bilingual, contact, note, and payment details directly even on draw-locked or live categories; attempting a structural change (category move or withdrawal) on a draw-locked entry MUST require an explicit confirmation warning before applying.

#### Bilingual UI, Accessibility & Privacy Guardrails

- **FR-034**: Every new label, button, status badge, help tip, empty state, validation message, and error message introduced by this feature MUST be provided in both plain English and plain Hindi, with touch targets of at least 48 px, body text of at least 16 px, and mobile-first layouts without horizontal overflow on phones.
- **FR-035**: Public pages, public responses, public exports, and offline public caches MUST continue to strictly exclude all private personal data (phone numbers, emails, addresses, dates of birth, approximate ages, father's/husband's names, districts, staff notes, verification notes, payment statuses, and payment receipt images/transaction notes).

### Key Entities *(include if feature involves data)*

- **Participant Bilingual Identity Fields**: Optional English and Hindi twins for participant display name, village/unit, and pair/team display label, stored alongside existing participant/team records so every display and search operation supports both scripts with automatic fallback.
- **Partner Suggestion / Pairing Link**: An enhancement to participant edit suggestions capturing either a reference to a target unpaired participant in the same Doubles category (enabling one-tap atomic pairing on approval and **Mutual Match** detection) or a free-text requested partner name, plus an explicit "Looking for a partner" toggle.
- **Identity Claim Request ("It's Me")**: A reviewable request linking a signed-in community member to an unclaimed guest player profile within an event, holding a unique reference code, optional private verification note, status (Pending / Approved / Rejected), reviewer, timestamp, and review note.
- **Payment Receipt Submission**: A strictly private offline payment proof covering one or more participants in a festival, holding the sanitized receipt image, optional amount and reference/UTR note, uploader identity (signed-in member or guest submitter name/phone), status (Pending / Verified / Rejected), reviewer, timestamp, and rejection/review note.
- **Participant Event Payment Status**: A private per-participant, per-festival payment verification state (Unverified / Pending / Verified / Rejected) derived from verified or manually updated payment records and visible only to authorized staff and the signed-in linked participant.
- **Direct Edit Audit Entry**: An auditable record of an immediate Site Admin update applied directly from the Participant Sheet without passing through the suggestion queue, capturing actor, timestamp, and privacy-masked field diffs.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Visitors searching in either English or Hindi locate a bilingual participant record in under 2 seconds with 100% match parity across both site languages, and 0% of single-language entries render blank names or villages.
- **SC-002**: Organizers can import either a combined bilingual spreadsheet or a second-language translation spreadsheet for 200+ participants with 0 unintended duplicate player records created on matched rows.
- **SC-003**: Unpaired Doubles participants can browse available unpaired partners in their category and submit a partner suggestion (from the list or by typing a name) in under 45 seconds on a mobile phone; organizers see mutual matches highlighted automatically and can approve a suggested pair in a single action with 0 broken or duplicate pairings.
- **SC-004**: 100% of unauthenticated withdrawal attempts are blocked before entering the review queue, while 100% of pending and approved withdrawal requests display a verified signed-in member's identity to staff.
- **SC-005**: Signed-in members can submit an "It's Me" identity claim in under 30 seconds, organizers can verify and merge a claimed guest player into the member's account in a single approval step with 100% transfer of existing registrations and zero duplicate entries, and linked members immediately see their consolidated entries and statuses in the top "My Entries & Status" strip.
- **SC-006**: Families can upload a payment receipt screenshot covering one or multiple family members from a mobile phone in under 60 seconds (including automatic optimization of large screenshots), 100% of uploaded receipt images and payment statuses remain invisible to public visitors and unrelated members, and organizers can verify or reject receipts directly from the Event Manager inbox.
- **SC-007**: Site Admins can fix any typo, bilingual spelling, category, partner, contact detail, payment status, or withdrawal directly from the Participant Sheet in under 20 seconds without generating a pending approval item, 100% of changes are recorded in the audit history, and 0 non-Admin users can invoke direct edits.
- **SC-008**: In usability review on mobile and desktop viewports, non-technical visitors immediately distinguish the highlighted "Suggest Edit" button from read-only row details, and all new controls meet 48 px minimum touch target height, 16 px minimum body text, and full English/Hindi translation parity.

## Assumptions

- Existing shared-account sign-in (redirecting cleanly back to the current event sheet after sign-in) will be reused for withdrawal protection, "It's Me" claims, and the signed-in "My Entries & Status" strip.
- Existing guest-to-member profile merge behavior (transferring registrations, teams, matches, judge scores, and awards without duplicates) will be reused when approving "It's Me" identity claims.
- Existing organizer review inbox ("Requests" tab in the Event Manager) will host the new review queues ("It's Me" Claims and Payment Receipts alongside Registration Requests and Sheet Edit Suggestions) so staff manage all approvals in one unified place.
- Payment receipt upload covers manual offline fee verification only (UPI/bank transfer/cash receipt screenshot); online payment gateways, automated payment verification, and paid ticketing remain strictly out of scope.
- Existing strict privacy defaults remain unchanged: phone numbers, email addresses, home addresses, dates of birth, approximate ages, father's/husband's names, districts, staff notes, payment statuses, and payment receipt proofs never appear on public pages or public exports.
- Existing bilingual Excel import/export workflows and category/registration draw-lock rules continue to apply without breaking previously imported single-language data.
