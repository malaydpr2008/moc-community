# Feature Specification: Verified Online Payment Receipts, Reconciliation & Offline Fee Verification Register

**Feature Branch**: `029-verified-payment-receipts`

**Created**: 2026-12-21

**Status**: Ready for Planning

**Replaced**: by decision [0002](../../docs/adr/0002-invoices-only-no-payment-tracking.md) and [spec 034](../034-invoices-only/spec.md), once that is built.

> **Changed on 2026-12-22 by [spec 032](../032-registration-payment-readiness/spec.md)** (owner decision, replaces "no on-site cash collection" of 2026-12-21): the
> organizing samaj collects the fee in cash at the venue and gives its own paper receipt. The site gives the invoice, the
> printed cash sheet and the paid/unpaid list. Everything here about payment photos and the official receipt made from them
> applies only to events set to take payment photos.


**Input**: User decision: no on-site cash collection at the venue; participants submit online payment screenshots (covered by Spec 027 & per-game fee tracking in Spec 028) and once organizers verify a payment, the system generates an official ready-to-use printable/saveable Payment Receipt, provides organizer payment reconciliation and void/correction controls, and prints an offline-ready Paid/Unpaid Fee Verification Register for venue staff in case of server power outages.

## Clarifications

### Session 2026-12-21

- Q: When an organizer verifies an uploaded payment screenshot, how should the numeric verified amount on the Official Payment Receipt and Reconciliation Dashboard be determined? → A: Auto-prefill the exact deduplicated sum of covered payable game fees on approval, with an editable numeric input so the organizer can confirm or adjust the verified amount before approving.
- Q: Should signed-out visitors who uploaded a payment screenshot be able to look up and print their Official Payment Receipt without signing in, or should receipt viewing remain strictly limited to authorized staff and signed-in linked owners? → A: Staff and signed-in linked owners/uploaders only (no anonymous receipt lookup); staff can print/forward receipts for guest families, and guest players automatically unlock their receipts in My Entries & Status once they sign in and claim their profile via "It's Me".
- Q: Which staff roles should be allowed to revoke a verified payment receipt, export the Payment Reconciliation spreadsheet, and print the offline Fee Verification Register? → A: Festival Organizers and Site Admins exclusively for Payment Reconciliation, Revoking/Voiding verified receipts, and Exporting reconciliation spreadsheets; festival intake review staff (Festival Organizers, Site Admins, and Member Managers) may view/print individual Official Payment Receipts and the offline Fee Verification Register.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Official Printable & Saveable Receipt for Verified Online Payments (Priority: P1)

When an organizer verifies an uploaded online payment screenshot covering one or more paid games (for an individual participant or multiple family members), the system automatically generates an official, clean bilingual **Payment Receipt** linked to that verified transaction. Both authorized organizers and the signed-in linked participant or uploader can open, print, or save this receipt as PDF/image directly from the site—showing the official receipt number, festival header and dates, covered participant(s) and village/unit in English and Hindi, exact paid game(s), verified fee amount, verification date, and verifier name—without exposing any private phone numbers, bank/UPI details, or raw screenshot to unrelated users.

**Why this priority**: Because the event does not collect cash on site and relies on online payment screenshots verified ahead of time, participants and families need an official, verifiable receipt they can show on their phone or bring printed to the venue—especially if the home server loses power on event day.

**Independent Test**: Verify a multi-game family payment screenshot in Event Manager (covering 2 paid games for 1 or 2 family members); open the generated official Payment Receipt as staff and as the signed-in linked participant from **My Entries & Status**; verify clean print/Save-as-PDF layout with bilingual names, covered games, verified amount, receipt code, and verifier metadata; and confirm that unauthenticated visitors and unrelated community members receive an access-denied response when attempting to view the receipt.

**Acceptance Scenarios**:

1. **Given** an organizer approves a pending online payment screenshot covering one or more paid game entries (from Spec 027/028), **When** verification completes, **Then** an official bilingual **Payment Receipt** record is immediately available containing a unique receipt number (matching the verified payment reference code), festival title/dates/venue, covered participant display name(s) (EN/HI), village/unit, itemized covered activity/game names and per-game fee amounts, verified total amount, verification timestamp, and verifying organizer's name.
2. **Given** a signed-in participant or uploader has a verified payment receipt in the event, **When** they open their **My Entries & Status** strip on the Participant Sheet, **Then** they see a clear **View / Print Receipt** action for each verified receipt that opens a clean, print-ready receipt view they can print or save to their phone for venue entry.
3. **Given** an organizer opens the Payment Receipts inbox or participant staff view for a verified payment, **When** they select **Print / Save Receipt**, **Then** they can print or save an individual receipt slip (or batch-print verified receipts for a group/village) with crisp English and Hindi typography.
4. **Given** an unauthenticated visitor or an unrelated signed-in community member attempts to view or print someone else's Payment Receipt, **When** they request it, **Then** access is strictly denied and zero receipt or payment information is exposed.

---

### User Story 2 - Organizer Payment Reconciliation Dashboard, Auditable Revocation & Accounting Export (Priority: P1)

Before the event begins (and during post-event accounting), the organizing committee needs a reliable financial summary of all verified online payments across activities and verifiers—without manually adding up screenshots in chat groups. Organizers and Site Admins view a live **Payment Reconciliation** summary showing total verified amount, verified vs. pending vs. unpaid game entries per activity, breakdown by verifying organizer, and a searchable register of all verified receipts. If a screenshot was approved by mistake (for example, duplicate screenshot or wrong player selected), an Organizer or Site Admin can **Revoke / Void** that verification with a required reason and confirmation, reverting the affected game entries cleanly while keeping a permanent audit trail.

**Why this priority**: Transparent accounting across dozens of verified screenshots prevents duplicate approvals, helps committee treasurers reconcile bank/UPI inflows against official entries, and safely handles organizer mistakes without silent deletion.

**Independent Test**: Approve three payment screenshots across two activities and two organizers; verify reconciliation totals match verified entries by activity and verifier; revoke one erroneously verified receipt with a reason and confirm totals update, the receipt is clearly marked **Revoked / Voided** (never deleted), the covered game entry reverts to **Unverified** (unless covered by another verified receipt), and an audit entry is recorded; then export the private **Payment Reconciliation Sheet** and confirm non-staff users are blocked.

**Acceptance Scenarios**:

1. **Given** a festival has configured per-game fees and uploaded/verified payment screenshots, **When** an Organizer or Site Admin opens the **Payment Reconciliation** view in Event Manager, **Then** they see live totals for **Total Verified Amount**, **Total Expected Fee (All Paid Entries)**, **Pending Verification Count**, **Unpaid Entries Count**, breakdown by **Activity**, breakdown by **Verifying Organizer**, and a searchable register of all receipts by receipt code, participant name, village, or status.
2. **Given** a previously verified payment receipt was approved in error, **When** a Festival Organizer or Site Admin selects **Revoke Verification**, enters a short mandatory reason, and confirms, **Then** the receipt transitions to **Voided / Revoked** (preserving its history and audit log—never silently deleted), its generated official receipt is clearly stamped **VOID / REVOKED** if opened, any covered game entry not backed by another verified receipt reverts to **Unverified**, and reconciliation totals recalculate immediately.
3. **Given** the committee treasurer needs an offline accounting record, **When** an authorized Organizer or Site Admin clicks **Export Payment Reconciliation Sheet**, **Then** the system downloads a strictly staff-only spreadsheet listing receipt codes, statuses, covered participants and games, verified amounts, transaction notes, verifier names, timestamps, and per-activity summary totals.
4. **Given** a non-staff user or unauthorized role attempts to access the reconciliation dashboard, revoke a receipt, or download the reconciliation export, **When** they attempt access, **Then** access is strictly denied.

---

### User Story 3 - Offline-Ready Printable Entry-Desk Fee Verification Register (Priority: P2)

Because the home server may experience power outages during the 2-day event, venue entry volunteers and court coordinators need a ready-to-print **Paid / Unpaid Fee Verification Register** printed before leaving for the venue. Grouped cleanly by Village/Unit or Activity (or alphabetical player list), the staff-only printout shows every participant's name (EN/HI), father/spouse name, village, registered paid games, exact status (`Paid` with receipt code `PAY-XXXXXX`, `Pending`, `Unpaid`, or `Free`), and a blank check-in box—so venue staff can confirm paid participants in seconds on paper even with zero server power.

**Why this priority**: Gives organizers 100% confidence at the venue gate even during a power cut, bridging online pre-event screenshot verification with offline paper operations.

**Independent Test**: Generate the staff-only **Fee Verification Register** print view filtered by Activity and by Alphabetical/Village order; confirm every paid entry displays its verified receipt code (`PAY-XXXXXX`), unpaid entries clearly show remaining fee due, free activities show `Free`, clean page breaks render cleanly in EN/HI, and non-staff callers are blocked from opening the register.

**Acceptance Scenarios**:

1. **Given** an authorized staff member opens Event Manager before the event, **When** they open **Print Fee Verification Register**, **Then** they can choose grouping (**By Player A–Z**, **By Village / Unit**, or **By Activity**) and language (`EN`, `HI`, or `EN + HI`), previewing a crisp A4 print-ready register showing participant name, father/spouse name, village, each paid activity's status + verified receipt code (`PAY-XXXXXX`) or amount due, and a blank **Entry Verified** tick box.
2. **Given** an unauthenticated visitor or regular community member tries to open the Fee Verification Register print view, **When** they navigate to it, **Then** access is denied and zero payment or personal details are rendered.

---

### Edge Cases

- **Partial multi-game payments**: If Player A paid for Game 1 (`PAY-1001`) and later uploads a second screenshot for Game 2 (`PAY-2045`), each verified payment generates its own distinct official receipt listing only the games covered by that receipt, and the Fee Verification Register lists both receipt codes next to their respective games.
- **Family multi-member receipt**: One online transfer covering multiple family members generates a single itemized official receipt listing every covered family member and their covered games; each signed-in linked family member covered by that receipt can view and print it from their own **My Entries & Status** strip.
- **Voided / revoked receipt**: If a receipt is revoked after being generated, opening its receipt view displays an unmistakable **VOID / REVOKED** banner with the revocation date and reason so an outdated receipt can never be mistaken for valid proof; if the participant had a second valid receipt for the same game, that game stays **Verified**.
- **Guest (unclaimed) participant**: When a receipt is uploaded for an unclaimed guest player, staff can still view and print the official receipt (or hand/forward it via messaging); if the player later claims their identity via **"It's Me"** (Spec 027), all their verified receipts automatically appear in their **My Entries & Status** strip.
- **Zero-fee (free) activities**: Free activities (`fee = 0`) never generate payment receipts, never inflate expected fee totals, and clearly show **Free** on the Fee Verification Register.
- **No payment gateway** (on-site cash: changed on 2026-12-22, see the top of this spec): This feature covers manual offline verification of uploaded online payment screenshots, official receipt generation, and reconciliation—it introduces no online payment gateway. Cash at the venue is covered by spec 032.

## Requirements *(mandatory)*

### Functional Requirements

#### Generated Official Payment Receipts

- **FR-001**: Upon staff verification of any uploaded payment receipt (Spec 027/028), the approval step MUST auto-prefill the deduplicated sum of covered payable game fees as an editable numeric **verified amount** (confirmed or adjusted by the verifying organizer), and MUST generate a clean, browser print-ready / Save-as-PDF **Official Payment Receipt** view containing: unique receipt number (`PAY-XXXXXX`), receipt status (`VERIFIED` or `VOID / REVOKED`), festival title/dates/venue, covered participant name(s) in English and Hindi, village/unit, itemized covered activity/game names and per-game fee amounts, confirmed verified total amount, verification timestamp, and verifying organizer's name.
- **FR-002**: Access to view or print an Official Payment Receipt MUST be strictly restricted to authorized festival staff and (when signed in) the receipt's uploader or any linked participant covered by that receipt (no unauthenticated/anonymous lookup endpoints); unauthenticated visitors and unrelated members MUST be denied access.
- **FR-003**: Signed-in linked participants and uploaders MUST see a one-tap **View / Print Receipt** button next to each verified receipt in their **My Entries & Status** strip, and authorized staff MUST be able to open and print individual receipts or batch-print verified receipts from Event Manager.
- **FR-004**: Official Payment Receipts MUST NOT expose private contact details of unrelated people or raw uploaded screenshot URLs to unauthorized viewers, and MUST render cleanly in English, Hindi, or bilingual EN+HI without requiring a server-side PDF generator.

#### Payment Reconciliation & Auditable Revocation

- **FR-005**: Strictly Festival Organizers and Site Admins (excluding Member Managers and lower roles) MUST have a live **Payment Reconciliation** view in Event Manager displaying: total verified amount, total expected fee across all active paid entries, counts of verified / pending / unpaid entries, breakdown by activity, breakdown by verifying organizer, and a searchable register of all receipts (Pending, Verified, Rejected, and Voided/Revoked).
- **FR-006**: Strictly Festival Organizers and Site Admins MUST be able to **Revoke / Void** a previously verified payment receipt with a mandatory short reason and explicit confirmation dialog; revocation MUST retain the receipt record permanently (never hard-deleting it), stamp the receipt view as **VOID / REVOKED**, revert covered game entries to `UNVERIFIED` (unless covered by another active verified receipt), update reconciliation totals immediately, and log a privacy-masked audit entry.
- **FR-007**: Strictly Festival Organizers and Site Admins MUST be able to export a strictly private **Payment Reconciliation** spreadsheet summarizing all receipts, covered participants/games, verified amounts, verifier identities, timestamps, statuses, and per-activity totals.

#### Offline-Ready Printable Fee Verification Register

- **FR-008**: Authorized festival intake review staff (Festival Organizers, Site Admins, and Member Managers) MUST be able to open a dedicated browser print-ready / Save-as-PDF **Fee Verification Register** supporting grouping by **Player (A–Z)**, **Village / Unit**, or **Activity** and language modes (`EN`, `HI`, `EN + HI`), displaying participant name, father/spouse name, village, per-game paid status with verified receipt code (`PAY-XXXXXX`) or remaining amount due, and a blank entry-verification tick column for offline venue use.
- **FR-009**: The Fee Verification Register MUST fail closed for unauthenticated visitors and non-staff members and MUST never be cached in public offline views.

#### Bilingual Parity, Accessibility & Privacy Guardrails

- **FR-010**: All receipt views, reconciliation screens, revocation confirmations, and printable registers MUST provide 100% English and Hindi translation parity, plain-language labels, ≥ 48 px interactive touch targets, ≥ 16 px body text, and zero hardcoded community or activity names.
- **FR-011**: Automated tests MUST verify strict privacy and RBAC isolation across generated receipts, revocation permissions (Organizers & Admins only), reconciliation views, private exports, and the Fee Verification Register.

### Key Entities *(include if feature involves data)*

- **Official Payment Receipt Record**: Extension of the verified payment receipt holding official receipt status (`PENDING`, `VERIFIED`, `REJECTED`, `VOIDED`), verified numeric amount (derived from covered payable units or staff-confirmed amount), itemized covered participant/game snapshots preserved even if registrations later change, verifier identity/timestamp, and revocation audit fields (`voided_by`, `voided_at`, `void_reason`).
- **Payment Reconciliation Summary**: Aggregated staff-only financial projection per festival computing expected fees, verified collections, pending/unpaid counts, per-activity totals, and per-verifier totals from active (non-voided) verified receipts and per-entry payment statuses.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Within 5 seconds of an organizer verifying an online payment screenshot, both the organizer and any signed-in covered participant can open and print/save a formatted bilingual Official Payment Receipt showing exact covered games and receipt code.
- **SC-002**: 100% of unauthorized attempts (anonymous or unrelated signed-in members) to view a Payment Receipt, Reconciliation Dashboard, Revocation action, or Fee Verification Register are blocked.
- **SC-003**: Committee treasurers reconcile total verified online payments against per-activity paid entries and download the accounting spreadsheet in under 2 minutes with 100% mathematical consistency between active receipts and entry payment statuses.
- **SC-004**: Organizers print or save a complete offline **Fee Verification Register** for 200+ participants in under 15 seconds so venue entry desks operate smoothly with zero server power.
- **SC-005**: 100% of new controls meet ≥ 48 px touch target height, ≥ 16 px body text, and full English/Hindi translation parity.

## Assumptions

- **Dependency on Spec 028**: Per-activity fee configuration (`entry_fee_amount`, `fee_billing_basis`) and per-entry payment tracking (`EntryPaymentStatus`) from **Spec 028** (`specs/028-pre-event-fees-lists-nominations/spec.md`) are prerequisites.
- **On-site cash**: the 2026-12-21 rule (online payments only) was replaced on 2026-12-22. The fee is paid in cash at the venue; see spec 032. There is still no online payment gateway.
- **Browser Print / Save as PDF**: Follows Spec 028's print-ready web view approach (zero server-side PDF generator on the 1.4 GiB home server, crisp native Devanagari rendering).
- **Tournament offline paperwork** (brackets, match scorecards, judge rubric sheets, stage calling sheets, and mass-start direct podium scoring) is cleanly separated into **Spec 030** (`specs/030-offline-paperwork-podium-and-stage/spec.md`).
