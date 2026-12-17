# Feature Specification: Foundation & Bilingual Installable App Shell (Slice 00)

**Feature Branch**: `001-foundation-pwa-shell`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "slice 00" (Foundation, infrastructure readiness, and responsive bilingual Web + installable Mobile App Shell for Community Hub)

## Clarifications

### Session 2026-12-18

- Q: Before live event data exists in later slices, what should the Community Hub Home screen display in Slice 00? → A: Branded welcome hero plus sample preview cards clearly tagged "Preview" demonstrating Sports and Cultural card layouts.
- Q: Should the user-selectable Dark Mode toggle ship in Slice 00, or should Slice 00 ship Light Mode only and defer Dark Mode to a later polish slice? → A: Ship both Light Mode (default) and a working Dark Mode toggle persisted on-device in Slice 00.
- Q: Before user accounts and organizer/scorer roles exist in Slice 01, should Slice 00 navigation include a preview link to the Workspace section or show only the five public and member sections? → A: Show only the 5 standard sections (Home, Events, Casual, Directory, Profile) in Slice 00; reveal Workspace in Slice 01 once roles exist.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Responsive Community Hub Navigation Shell (Priority: P1)

A community member or visitor opens Community Hub on either a desktop/laptop computer or a mobile phone and navigates cleanly across the primary areas of the platform (Home, Events, Casual Play, Directory, and Profile) using a vibrant, warm community visual layout tailored to their screen size.

**Why this priority**: Establishes the core visual identity and navigation structure that every subsequent feature slice (profiles, offline sync, sports brackets, and cultural judging) builds upon.

**Independent Test**: Open the application on both a desktop viewport (1280px wide) and a mobile viewport (390px wide), verify the distinct navigation chrome renders cleanly without horizontal overflow, and navigate between all primary shell routes.

**Acceptance Scenarios**:

1. **Given** a visitor opens Community Hub on a desktop screen (width 1024px or greater), **When** the home page finishes loading, **Then** they see a sticky top navigation bar with the Community Hub brand mark, links to primary sections, a connection status pill, a language switcher, and a branded welcome hero accompanied by sample Sports and Cultural preview cards clearly tagged "Preview".
2. **Given** a visitor opens Community Hub on a mobile screen (width under 768px), **When** the home page finishes loading, **Then** they see a compact top bar (brand mark, connection status pill, language switcher) and a sticky bottom navigation bar with five touch-friendly tabs.
3. **Given** a visitor selects any primary section (Home, Events, Casual, Directory, Profile) before later slices are built, **When** the page opens, **Then** they see a clear, branded section shell explaining what will live there rather than an error page or broken link.

---

### User Story 2 - Seamless English & Hindi Language Switching (Priority: P1)

A Hindi- or English-speaking community member switches the interface language at any time using the language toggle in the top bar and sees all navigation items, headings, status labels, and helper messages update immediately while remaining on the same page.

**Why this priority**: Bilingual parity is a core community principle; retrofitting localization after building screens causes layout breakage and untranslated strings.

**Independent Test**: Toggle between English and Hindi on the Home page and at least two secondary shell pages on both desktop and mobile viewports, then reload the page to confirm the chosen language persists.

**Acceptance Scenarios**:

1. **Given** a visitor is viewing any page in English, **When** they tap the language switcher to select Hindi, **Then** the URL updates to the Hindi locale path, all visible interface labels change to Hindi, and the user remains on the equivalent page.
2. **Given** a visitor is viewing the app in Hindi on a narrow mobile screen (360px wide), **When** they inspect the top bar, bottom navigation tabs, and home cards, **Then** all Devanagari labels render crisply without vertical clipping or overlapping controls.
3. **Given** a visitor switches to Hindi and reloads the application, **When** the page loads again, **Then** the interface continues to display in Hindi.

---

### User Story 3 - Installable App Experience with Offline Shell (Priority: P1)

A visitor on a smartphone or desktop browser installs Community Hub to their device home screen as a standalone app and can reopen the app shell even when their device has no internet connection.

**Why this priority**: Community venues frequently have poor or absent internet; verifying installability and offline shell caching in Slice 00 guarantees the foundation supports offline-first scoring and judging in later slices.

**Independent Test**: Visit the app in a supported browser, verify installability metadata and app icon are recognized, install the app to the home screen, disable network connectivity, reopen the app, and confirm the shell loads with an offline notice.

**Acceptance Scenarios**:

1. **Given** a visitor opens Community Hub in a supported mobile or desktop browser while online, **When** the app finishes its initial load, **Then** the browser recognizes Community Hub as an installable standalone app with its brand name, theme color, and app icons, and displays a dismissible install prompt when supported.
2. **Given** a user has loaded or installed Community Hub and subsequently loses internet connectivity, **When** they reopen or refresh the app, **Then** the app shell loads cleanly from local cache instead of showing a browser network error page.

---

### User Story 4 - Persistent Connection & Sync Status Indicator (Priority: P2)

A user always sees a compact status pill in the top bar indicating whether the app is currently online or offline, and can tap it to open a status drawer showing connection details and readiness for upcoming offline features.

**Why this priority**: Establishing the persistent status pill and drawer early ensures users build immediate trust in offline behavior before write-capable offline workflows arrive in Slice 02.

**Independent Test**: Toggle the device between online and offline states while viewing any page, verify the top-bar status pill and offline banner update automatically, and open/close the status drawer via tap or keyboard.

**Acceptance Scenarios**:

1. **Given** the device is connected to the internet, **When** the user views any screen, **Then** the top-bar status pill displays a green "Online / Synced" state.
2. **Given** the device loses internet connectivity, **When** the offline event occurs, **Then** the status pill immediately switches to a neutral gray "Offline" state and a non-blocking offline reassurance banner appears at the top of the viewport.
3. **Given** the user clicks or taps the status pill, **When** the status drawer opens, **Then** it displays the current connection state, local shell cache status, and can be dismissed cleanly without losing scroll position.

---

### User Story 5 - Isolated Service Health & Operator Readiness Verification (Priority: P2)

A platform operator starts the local development environment and checks a single health status endpoint to confirm that the application service and its isolated community data store are running and ready, without affecting any sibling applications on the same machine.

**Why this priority**: Provides a repeatable, automated baseline confirming the web shell, backend service, and isolated community data store communicate reliably before domain features are added.

**Independent Test**: Start the local environment alongside any sibling services, request the service health status, and verify it reports healthy connectivity to the isolated community data store with zero port or data conflicts.

**Acceptance Scenarios**:

1. **Given** the local environment is started with its dedicated community data store initialized, **When** an operator queries the service health status, **Then** the service responds with an overall "healthy" status confirming reachability of its data store and cache.
2. **Given** a sibling application is already running on the same development machine, **When** Community Hub is started, **Then** both applications run simultaneously with zero port conflicts and zero shared user/event data.
3. **Given** the underlying data store is temporarily unavailable, **When** an operator queries the service health status, **Then** the service reports a clear "unhealthy" status identifying the unavailable dependency rather than timing out silently.

---

### Edge Cases

- **First visit while offline**: If a visitor has never opened the app before and has no internet, standard browser offline behavior applies; once loaded at least once while online, subsequent offline opens MUST render the cached app shell.
- **Narrow mobile screens (320px–360px) in Hindi**: Long Hindi navigation labels MUST remain legible without horizontal page scrolling or overlapping icons in the bottom tab bar.
- **Platforms without automatic install banners (e.g., iOS Safari)**: When automatic install prompting is unavailable, the install callout MUST provide concise manual "Add to Home Screen" instructions rather than a non-functional button.
- **Light and dark display preferences**: Users who toggle between the default light theme and optional dark theme MUST retain readable contrast across all navigation bars, cards, and status indicators.
- **Rapid online/offline flapping**: Frequent connectivity changes MUST update the status pill and offline banner cleanly without stacking duplicate banners or notifications.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The application MUST present a responsive layout that adapts automatically between desktop viewports (1024px and wider, featuring a top navigation bar) and mobile viewports (under 768px, featuring a compact top bar and a 5-item sticky bottom navigation bar), exposing only the 5 standard navigation sections (`Home`, `Events`, `Casual`, `Directory`, `Profile`) in Slice 00 until role-gated `Workspace` navigation is introduced in Slice 01.
- **FR-002**: The application MUST apply the defined vibrant community visual system (warm marigold primary accent, emerald sports/online accent, royal indigo cultural accent, warm neutral light canvas, tabular numerals for score displays) and MUST include a working Light/Dark display theme toggle (Light Mode default) whose selection persists locally on the device.
- **FR-003**: All interactive touch targets on mobile viewports MUST meet a minimum size of 44×44 pixels so navigation and controls are easily usable one-handed.
- **FR-004**: The application MUST support full interface localization in English (default routes) and Hindi (`/hi` routes) for all navigation chrome, headings, status indicators, and empty/placeholder states.
- **FR-005**: Users MUST be able to switch between English and Hindi from any screen while staying on the equivalent route, and their selected language MUST persist across page reloads.
- **FR-006**: The application MUST provide installable standalone app metadata (app name, short name, theme color, background color, and icons) so users can install it to mobile and desktop home screens.
- **FR-007**: The application MUST cache its core shell assets locally after initial load so reopening or refreshing the app without internet connectivity displays the branded app shell and an offline reassurance banner.
- **FR-008**: The application MUST display a persistent connection status pill in the top bar across all viewports that dynamically reflects Online/Synced and Offline states, and opens a status drawer when activated.
- **FR-009**: The Home screen MUST display a branded welcome hero and sample Sports and Cultural layout cards clearly tagged "Preview" in both English and Hindi, and all secondary primary navigation routes (Events, Casual, Directory, Profile) MUST render clean, branded placeholder shells so zero links lead to 404 errors.
- **FR-010**: The backend service MUST expose a publicly accessible health check returning overall service readiness and dependency status (data store and cache reachability).
- **FR-011**: The local development and runtime environment MUST run in complete isolation from sibling applications on the same host, using dedicated local ports and a dedicated community data store.
- **FR-012**: An automated verification suite MUST validate code quality, visual/type integrity, health check behavior, and bilingual shell rendering as a single repeatable check.

### Key Entities *(include if feature involves data)*

- **Interface Locale Preference**: Represents the user's active UI language (`English` or `Hindi`) and display theme preference (`Light` or `Dark`), persisted locally on the device.
- **Connection Status State**: Represents the client's real-time connectivity state (`Online` or `Offline`) and local shell cache readiness surfaced in the status pill and drawer.
- **Service Health Status**: Represents the operational readiness snapshot of the backend service, its isolated community data store, and its cache dependency.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Visitors can load the Home screen and navigate across all 5 primary sections on both desktop (1280px) and mobile (390px) viewports with zero horizontal page overflow and zero broken routes.
- **SC-002**: Switching between English and Hindi updates 100% of visible shell labels in under 1 second while keeping the user on the same logical page.
- **SC-003**: After one online visit, 100% of offline app reopens render the branded app shell and offline indicator within 2 seconds instead of a browser connectivity error.
- **SC-004**: The application passes standard installable web app checks (valid manifest, icons, standalone display mode, and active offline shell caching) on both desktop and mobile browsers.
- **SC-005**: All text and interactive elements in both light and dark modes meet WCAG 2.1 AA contrast ratios (at least 4.5:1 for normal text).
- **SC-006**: An operator can bootstrap the isolated community data store, start the full local environment alongside sibling services with zero conflicts, and confirm a healthy status response in under 5 minutes.

## Assumptions

- **No authentication or user data in Slice 00**: Sign-in, member profiles, guest profiles, and privacy directory controls are deferred to Slice 01.
- **No offline data writes or sync queue yet**: Slice 00 establishes the offline app shell and connection status UI; local data mutations, outbox syncing, and conflict resolution are deferred to Slice 02.
- **No live tournament or cultural data yet**: Events, Casual, Directory, and Profile routes display clean, bilingual preview/placeholder states in Slice 00 until populated in Slices 01–04.
- **Shared host, isolated services**: The local development machine and home server already host a central database and cache service alongside the sibling online classes platform; Community Hub connects to them using an isolated database and non-conflicting local ports.
- **Light mode default**: The vibrant light theme is the default experience on first visit, with an optional user-selectable dark mode toggle.
