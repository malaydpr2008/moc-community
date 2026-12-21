# Phase 0 Research: Public Source-of-Truth Participant Sheet, Edit Suggestions & Member Feedback

**Feature**: `026-public-participant-sheet-feedback`  
**Date**: 2026-12-21  
**Spec**: [spec.md](./spec.md)

## Research Decisions

### 1. Dedicated `RegistrationEditSuggestion` Model vs. Reusing `RegistrationRequest`
- **Decision**: Introduce a focused `events.RegistrationEditSuggestion` model linked via ForeignKey to `EventRegistration` (and optional `target_member` for Doubles/Team rows), with structured `before_snapshot` and `proposed_changes` JSONB payloads, while surfacing pending suggestions inside the existing Event Manager **Requests** review tab (`IntakeRequestsTab` sub-tab + unified waiting badge count).
- **Rationale**: `RegistrationRequest` (Spec 023) is optimized for *new entrant pre-registration* (flat profile fields, multi-category `items`, duplicate-member matching, and guest creation). Row-level edit suggestions operate on an *already existing* `EventRegistration`, need exact field-by-field before/after diffs (supporting name fix, village fix, partner update, division move, withdrawal, and blind private contact/DOB/age/gender/father/district updates), and must atomically validate draw-lock state at both submit and approve time. Keeping a dedicated model avoids overloading `RegistrationRequest` while still giving organizers **one** unified Requests inbox.
- **Alternatives Considered**:
  - *Reusing `RegistrationRequest(request_type="CORRECTION")`*: Rejected — `CORRECTION` in Spec 023 has no `registration` FK, only a free-text `correction_note`, and requires staff to manually search and patch records instead of 1-click structured diff approval.
  - *Direct inline editing on the public sheet*: Rejected — violates source-of-truth governance (stakeholder explicitly requires Staff/Admin approval before updating the official list).

### 2. Privacy-Safe Participant Sheet Architecture (Constitution Principle II)
- **Decision**: Expose `GET /api/v1/festivals/<slug>/participant-sheet/` with strict server-side role projection:
  - **Public visitors & regular members** (`is_staff_view = false`): Receive **strictly the 9 canonical public-safe columns** (`activity`, `play_format`, `group`, `age_tier`, `category`, `player_name`, `partner_team`, `village_unit`, `status`, plus non-PII `seed_number`, `needs_partner`, `is_locked_for_draw`, `pending_edits_count`, and `members` display names/villages for Doubles/Team). Zero private fields (`phone`, `email`, `date_of_birth`, `age`, `gender`, `father_or_spouse_name`, `district`, `notes`) are ever serialized.
  - **Authorized Staff/Admins** (`can_enter_people` / `can_manage_festival` / unscoped `MEMBER_MANAGER`, `is_staff_view = true`): Receive the same 9 public fields plus a `staff_fields` object containing the 8 staff-only fields (matching Spec 025's 17-column Staff Export).
  - **Blind Private Corrections**: In the **Suggest Edit** drawer, any visitor can fill optional private-detail fields (`Mobile No.`, `Date of Birth` / `Age`, `Gender`, `Father's / Husband's Name`, `District`) starting blank — submitting updates into the staff-only review inbox without ever reading or exposing existing private values.
- **Rationale**: 100% compliant with Constitution Principle II (`Q1: A`) while giving both community members and organizers a unified source-of-truth view matching Spec 025's canonical column model.
- **Alternatives Considered**:
  - *Client-side hiding of staff fields from a shared API response*: Rejected — strictly forbidden by Constitution Principle II (never transmit private data to unauthorized clients).

### 3. Mobile-Friendly Dual-Mode Sheet UX (`Card View` + Sticky `Sheet View`) & Tap-Friendly Info (`i`) Helpers
- **Decision**:
  - Build a shared `<ParticipantSheet />` component that defaults to **Card View** on phones (`< 768 px`) and **Sheet View** on desktop (`≥ 1024 px`), with a prominent 1-tap `Cards | Sheet` segmented toggle (`min-h-12`).
  - **Card View** shows Player Name, Village/Unit, Category/Division pill, Partner/Status pill, and a 1-tap **Suggest Edit** button; tapping the card expands all visible fields cleanly with zero horizontal overflow.
  - **Sheet View** renders a clean spreadsheet table with a CSS `sticky left-0` **Player Name** column, clear `"Swipe ↔ for more columns"` cue on touch screens, and instant search + filter chips (Activity, Category, Village/Unit, Looking for partner) with progressive 50-row pagination.
  - Build a reusable `<InfoTip />` component (a `min-h-12 min-w-12` accessible button opening a dismissible popover/sheet on click/tap — never hover-only) so non-technical mobile users can tap `(i)` anywhere to read plain EN/HI explanations.
- **Rationale**: Standard wide HTML tables fail on 360 px–430 px mobile screens, while hover tooltips don't work on touch devices. Combining mobile-default expandable cards + optional sticky-column Sheet View + tap-to-open Info popovers satisfies Constitution Principles IV & V completely.
- **Alternatives Considered**:
  - *Always rendering a horizontal-scrolling spreadsheet on mobile*: Rejected — violates Constitution Principle V ("cards instead of tables on phones") and causes awkward scrolling for elders.
  - *Embedding a read-only Google Sheet iframe*: Rejected — breaks Hindi parity, offline PWA caching, privacy boundaries, and direct row-to-approval integration.

### 4. Participants-First Default Tab Ordering
- **Decision**:
  - On `/events/[slug]/activities/[moduleSlug]` (`ModuleDetailClient.tsx`):
    - Always place **Participants (`N`)** as the **first** tab (`Participants` → `Draw` / `Standings` → `Matches`).
    - Select `"participants"` as the default active tab whenever the category has no locked draw and zero matches/performances yet; once matches exist or the draw is locked, visitors can still see Participants first in the tab bar and default to Draw/Standings/Matches (or stay on Participants if `?tab=participants` is linked).
  - On the Festival Mini-Site (`EventMenu` + new route `/events/[slug]/participants`):
    - Add **`Participants`** as the **first** menu item in `EventMenu` (`/events/[slug]/participants`) alongside `Games & Lists`, `Winners`, and `Info`, and surface a direct **"Official Participant Sheet"** banner on `/events/[slug]` linking straight into it so visitors never have to hunt for the master list.
- **Rationale**: Directly addresses the user's screenshot and feedback (points 1 & 2) while keeping Games, Brackets, and Winners effortless to reach.

### 5. Member-Only Posting / Publicly Readable `EventFeedbackNote` Board
- **Decision**: Create `events.EventFeedbackNote` with 4 plain-language topic choices (`IMPROVEMENT`, `QUESTION`, `CRITIQUE`, `APPRECIATION`), member-only `POST`/`PATCH`/`DELETE` (author-owned), publicly readable `GET` (exposing only author display name + optional `village_unit` + topic + body + organizer reply — zero PII), and organizer `POST /reply/` + `POST /moderate/` (hide/restore with `HistoryEntry` audit).
- **Rationale**: Satisfies `Q3: A`, Constitution Principle II (zero private contact data leaked), and Constitution Principle V (plain EN/HI wording, confirmation before delete).
- **Alternatives Considered**:
  - *Reusing `EventNotice`*: Rejected — `EventNotice` is strictly organizer-to-public announcements without member authorship, topic tags, or organizer reply threading.

### 6. Offline & Sync Compatibility (Constitution Principle I)
- **Decision**:
  - Public `ParticipantSheet` reads cache active registrations locally in IndexedDB (existing `localDb.registrations` / `localDb.categories` / `localDb.modules`) so previously visited participant lists remain readable offline.
  - Submitting a new `RegistrationEditSuggestion` or `EventFeedbackNote` is an online action (displays a plain bilingual *"You are offline — please reconnect to submit"* banner when offline, zero silent failure).
  - When an Organizer approves a `RegistrationEditSuggestion`, the server bumps `version` and `field_updated_at` on the updated `MemberProfile` and/or `EventRegistration` so all offline scorer/organizer PWAs receive the authoritative update on their next `sync/pull`.
- **Rationale**: Preserves Constitution Principle I invariants cleanly without inventing unnecessary offline queues for anonymous public form submissions.
