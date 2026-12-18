# Feature Specification: Public Showcase, WhatsApp Sharing & Production Deployment (Slice 05)

**Feature Branch**: `006-public-showcase-prod-deploy`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "slice 05 — Public Showcase, Sharing & Production Deployment: polished public community site at community.malayonlineclasses.in with WhatsApp-friendly Open Graph metadata/share links, production deployment and hardened security headers/TLS, production secrets template, backup/restore verification, and production Google Sign-In configuration."

## Clarifications

### Session 2026-12-18

- Q: How will `https://community.malayonlineclasses.in` receive external HTTPS traffic on the home server alongside `malayonlineclasses.in`? → A: Behind the existing host reverse proxy or Cloudflare Tunnel (community proxy listens on an isolated internal port/network and enforces hardened security headers while the existing tunnel/host proxy terminates public TLS, preventing port 80/443 conflicts with `malayonlineclasses.in`).
- Q: What preview image should appear in the WhatsApp link preview card when someone shares a festival or event module link? → A: A static branded **Panch Bhattmewara Samaj** 1200×630 preview image across all public pages, paired with dynamic page-specific titles and descriptions.
- Q: How should the standalone production backup procedure manage retention and verification for the community database and uploaded photos? → A: Timestamped local backups (database + uploaded media) with configurable rolling retention (default 14 days) and automatic non-empty/archive integrity verification.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Share Public Events & Results on WhatsApp and Social Apps (Priority: P1)

A community member, spectator, or festival organizer wants to share a link to the **Panch Bhattmewara Samaj** home page, a published festival, a specific sports or cultural event module, or the casual play board into a family or community WhatsApp group. When pasted into WhatsApp (or shared via a built-in Share button on mobile/desktop), the link displays a clean, recognizable preview card showing the branded title, event or module name, concise context (dates, venue, or activity summary), and a community preview graphic—in the language of the shared link (English or Hindi)—without ever exposing private member details.

**Why this priority**: Community coordination happens primarily on WhatsApp; rich, trustworthy link previews drive attendance, result sharing, and app adoption across families.

**Independent Test**: Share or inspect links to the home page, events listing, a published festival, a sports module, a cultural module, and the casual matches page (in both English and Hindi) and verify that each link exposes accurate page-specific social preview metadata and an accessible Share action, while unpublished drafts and private member fields never appear in previews.

**Acceptance Scenarios**:

1. **Given** a published festival with a title, dates, and venue, **When** a user copies or shares the festival link into WhatsApp or inspects its social preview metadata, **Then** the preview displays the festival title, dates/venue summary, the **Panch Bhattmewara Samaj** brand name, and a valid preview image.
2. **Given** a published sports or cultural event module inside a festival, **When** its link is shared, **Then** the preview displays both the module name and its parent festival name, along with a concise description of the event (never private contact info, judge remarks, or unpublished drafts).
3. **Given** a user viewing any public showcase page in Hindi (`/hi/...`), **When** they share that page link, **Then** the link preserves the Hindi route and exposes Hindi-localized default titles and descriptions while keeping user-entered festival/module names verbatim.
4. **Given** a user on a mobile or desktop browser viewing a festival, module, or casual play page, **When** they tap the **Share** button, **Then** the device's native share sheet opens when supported, or the canonical link is copied to the clipboard with clear visual confirmation (including a direct WhatsApp share option).
5. **Given** an unpublished draft festival or non-existent event link, **When** its preview metadata is requested publicly, **Then** no draft title, draft description, or internal details are revealed; a safe generic community fallback is shown instead.

---

### User Story 2 - Live Public Production Site & Isolated Coexistence (Priority: P1)

Community members, organizers, scorers, and judges need to reach **Panch Bhattmewara Samaj** reliably at its live public address (`https://community.malayonlineclasses.in`), install it as a home-screen app on Android and iOS, and sign in with Google or email verification codes. At the same time, the site administrator needs to deploy, update, or restart the community platform on the shared home server without ever interrupting, slowing, or colliding with the existing sibling educational platform (`malayonlineclasses.in`).

**Why this priority**: Without a hardened, isolated, HTTPS-enabled production deployment and live authentication setup, the community cannot use the platform during real festivals.

**Independent Test**: Verify that the production deployment configuration, security posture, secret template, and live public domain checklist allow deploying the platform independently alongside the sibling site, serving encrypted traffic, passing health checks, supporting Google Sign-In and email OTP, and installing as a mobile/desktop app.

**Acceptance Scenarios**:

1. **Given** the platform is deployed to `https://community.malayonlineclasses.in`, **When** a visitor opens the site over plain HTTP or HTTPS, **Then** traffic is served securely over HTTPS with hardened browser security headers (strict transport security, content security policy, clickjacking protection, and MIME-sniffing protection) without breaking app functionality, offline caching, or Google Sign-In.
2. **Given** the sibling platform is already running on the same server, **When** the community platform is started, upgraded, or restarted, **Then** the sibling platform remains completely unaffected and no database records, cached sessions, or uploaded media files overlap between the two applications.
3. **Given** an administrator preparing the production server, **When** they configure production secrets from the provided template and follow the Google Sign-In setup runbook for `https://community.malayonlineclasses.in`, **Then** all required configuration values are clearly documented, no real credentials exist in source control, and both Google Sign-In and email 6-digit verification codes work end-to-end.
4. **Given** a community member visiting `https://community.malayonlineclasses.in` on an Android or iOS smartphone or desktop browser, **When** they install the app to their home screen and subsequently lose internet connectivity, **Then** previously viewed public pages and offline-downloaded festival bundles remain usable and queued offline actions sync cleanly once connectivity returns.

---

### User Story 3 - Polished Bilingual Public Community Showcase (Priority: P2)

A first-time visitor or returning community member lands on the public home page (`/` or `/hi`) or browses `/events`, `/events/[slug]`, `/events/[slug]/[moduleSlug]`, and `/casual`. They immediately see a welcoming, polished **Panch Bhattmewara Samaj** showcase featuring both sports/games and cultural/community events, active or upcoming festivals, recent match results and published cultural winners, quick navigation to download a festival for offline viewing, and consistent bilingual (`en`/`hi`) labels across desktop and mobile viewports.

**Why this priority**: Slice 03 and Slice 04 built core sports and cultural views; polishing the public showcase unifies both sports and cultural highlights so the public launch feels cohesive and complete.

**Independent Test**: Navigate through the public home page, events hub, festival page, sports and cultural module pages, and casual play page on both desktop and mobile viewports in English and Hindi, confirming that both sports and cultural activities are represented, published results render cleanly, and zero private personal data appears anywhere.

**Acceptance Scenarios**:

1. **Given** published festivals containing both sports/games and cultural/participation modules, **When** a visitor opens the public home page, **Then** they see the featured festival hero, quick activity highlights spanning both sports and cultural events, recent published activity, and clear entry points to browse all festivals or log a casual match.
2. **Given** a published festival page, **When** a visitor views its modules, **Then** sports/game modules and cultural/participation modules are clearly labeled and distinguishable, with a visible Share action alongside the offline-download action.
3. **Given** a visitor browsing any public page without signing in, **When** they inspect rendered content and page metadata, **Then** only published schedules, brackets, standings, leaderboards, published winners, and participant display names, avatars, and age-group context are shown—never phone numbers, emails, home addresses, dates of birth, or private judge remarks.
4. **Given** a visitor switching between English and Hindi on any public showcase page, **When** the language changes, **Then** all interface headings, buttons, badges, share confirmations, and empty states update cleanly with zero untranslated placeholders.

---

### User Story 4 - Production Backup, Restore & Launch Verification (Priority: P2)

The site administrator wants repeatable backup and restore procedures for the community platform's data and uploaded member photos, plus a clear launch smoke-test checklist covering public access, app installation, authentication, offline sync, and privacy verification, so that community festival records and family memories are never lost.

**Why this priority**: Real festivals generate irreplaceable community records and photos; verified backups and a repeatable post-deploy smoke test protect against accidental data loss or misconfiguration.

**Independent Test**: Run the backup and restore verification workflow in a non-destructive or staging/local environment and confirm that community data and uploaded media can be backed up and restored cleanly without touching sibling application data, and that all launch verification checks are documented and passable.

**Acceptance Scenarios**:

1. **Given** the community platform has recorded festivals, matches, cultural scores, and member photos, **When** the administrator runs the community backup procedure, **Then** a timestamped backup of the community database and uploaded media archive is created independently of the sibling platform's backups.
2. **Given** a valid community backup archive, **When** the administrator executes the documented restore procedure, **Then** all community data and uploaded photos are restored intact without modifying or interrupting the sibling platform.
3. **Given** a fresh production deployment, **When** the administrator follows the launch verification checklist (health check, HTTPS/security headers, social preview check, Google & email OTP login, mobile PWA install, and offline-to-online sync smoke test), **Then** every critical user and operational flow can be verified systematically.

---

### Edge Cases

- **Unpublished or missing festival/module shared via link**: Social preview metadata and the page view fall back gracefully to generic community branding and a friendly "not found" state without leaking draft titles, schedules, or internal error details.
- **Very long festival or module titles/descriptions**: Social preview titles and descriptions are cleanly truncated to platform-friendly lengths so WhatsApp and social cards never clip mid-word awkwardly or break layout.
- **Offline visitor tapping Share**: On devices with native share or clipboard access, sharing the current URL still works offline because it uses the page's canonical URL without requiring a live network request.
- **Public preview image accessibility**: Preview images must be publicly reachable over HTTPS without authentication and allowed by security headers so WhatsApp's link preview crawler can fetch them reliably.
- **Security headers vs. PWA & OAuth compatibility**: Strict security headers (such as Content Security Policy) must allow the app's own scripts, styles, offline service worker, uploaded avatars, and Google Sign-In redirects so hardening never breaks login or offline mode.
- **Missing or misconfigured production secrets**: Startup fails fast with a clear operator-facing error when mandatory production secrets (such as secret keys or allowed hosts) are absent, rather than silently booting with insecure development defaults.
- **Partial backup failure**: Backup scripts exit with a non-zero status and clear error message if either the database dump or media archive fails, so scheduled jobs never silently report false success.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Every public showcase route (`/`, `/events`, `/events/[slug]`, `/events/[slug]/[moduleSlug]`, and `/casual`, in both English and Hindi) MUST expose accurate, page-specific Open Graph and social preview metadata (dynamic title, description, canonical URL, locale, and site name) paired with a publicly reachable static branded **Panch Bhattmewara Samaj** 1200×630 preview image so links pasted into WhatsApp and messaging apps render informative preview cards.
- **FR-002**: Dynamic public routes (`/events/[slug]` and `/events/[slug]/[moduleSlug]`) MUST populate their social preview metadata from published event data only; unpublished drafts, private member contact fields (phone, email, address, date of birth), and private judge remarks MUST NEVER appear in page metadata or public markup.
- **FR-003**: Public showcase pages (festival hubs, event modules, and casual play) MUST provide an accessible **Share** control supporting native device sharing when available, one-tap copy-to-clipboard with confirmation feedback, and a direct WhatsApp share option, fully localized in English and Hindi.
- **FR-004**: The public home page and festival hub MUST showcase both sports/game activities and cultural/participation activities (rather than sports alone), highlighting active/upcoming festivals, recent completed activity, and quick navigation in both English and Hindi across desktop (`≥ 1024px`) and mobile (`< 768px`) viewports.
- **FR-005**: The system MUST provide a complete, isolated production deployment configuration for `https://community.malayonlineclasses.in` that listens on an isolated internal port/network behind the existing host reverse proxy or Cloudflare Tunnel so it coexists with sibling services on the shared server without port 80/443, database, cache, or media-volume conflicts, and allows independent restarts and upgrades.
- **FR-006**: The production reverse proxy and web application MUST enforce hardened HTTP security headers (HSTS, Content Security Policy, X-Content-Type-Options, Referrer-Policy, and clickjacking protection) and trust forwarded HTTPS headers from the upstream tunnel/host proxy while preserving full compatibility with offline app installation, service worker caching, uploaded avatars, and Google Sign-In.
- **FR-007**: The production application configuration MUST enforce production-safe defaults (debug mode disabled, strict allowed hosts and trusted origins for `https://community.malayonlineclasses.in`, secure cookies, and mandatory secret validation) and MUST fail fast if required production secrets are missing.
- **FR-008**: The repository MUST include a documented production environment template (`/etc/moc-community/prod.env` format) covering domain, database, cache, email delivery, and Google Sign-In credentials, while ensuring no real secrets or live `.env` files are ever committed to source control.
- **FR-009**: The repository MUST include a production Google Sign-In configuration guide specifying the exact authorized origins and callback URI (`https://community.malayonlineclasses.in/accounts/google/login/callback/`) using minimal identity scopes (`openid`, `email`, `profile`).
- **FR-010**: The repository MUST include repeatable, standalone backup and restore procedures/scripts for the community database and uploaded media storage that create timestamped local archives independently of sibling services, enforce configurable rolling retention (default 14 days), verify archive non-emptiness and integrity automatically, and fail visibly on errors.
- **FR-011**: The repository MUST include a production deployment and post-launch smoke-test runbook covering initial server bootstrap, zero-downtime/isolated deployment, health verification, WhatsApp link preview verification, mobile PWA installation (Android and iOS), authentication checks, and offline-to-online sync verification.
- **FR-012**: All new user-facing copy introduced in the public showcase and sharing controls MUST maintain 100% English (`en`) and Hindi (`hi`) translation parity, while user-entered titles, names, and descriptions render verbatim.

### Key Entities

- **Public Preview Metadata**: Page-level title, description, canonical link, locale, and preview graphic derived strictly from published community content (never drafts or private member attributes).
- **Production Deployment Configuration**: Isolated runtime service definitions, TLS/security-hardened routing rules, environment secret template, and backup/restore operational scripts scoped exclusively to **Panch Bhattmewara Samaj**.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of public showcase routes (`/`, `/events`, `/events/[slug]`, `/events/[slug]/[moduleSlug]`, `/casual`) in both English and Hindi render valid Open Graph title, description, URL, and reachable preview image tags that produce accurate preview cards when shared in WhatsApp.
- **SC-002**: Automated privacy checks confirm 0 private member fields (phone, email, address, date of birth) and 0 unpublished festival/module details appear in any public page response or social preview metadata.
- **SC-003**: A visitor can share any published festival, module, or casual play link in 2 taps/clicks or fewer (with instant clipboard or native share feedback).
- **SC-004**: Production security checks confirm all public responses over HTTPS include hardened security headers with zero console/CSP errors across public browsing, authentication, and offline PWA usage.
- **SC-005**: The production stack can be deployed, updated, or restarted independently with 0 seconds of downtime or interference to the sibling platform on the shared server.
- **SC-006**: A complete backup and restore cycle of the community database and uploaded media completes cleanly and preserves 100% of community records and member avatars without affecting sibling data.
- **SC-007**: All English and Hindi UI strings achieve 100% key parity, and the end-to-end automated quality suite passes with zero errors.

## Assumptions

- **Shared Home Server Readiness**: The target home server already hosts the central database hub, cache hub, and DNS/tunnel routing for `malayonlineclasses.in`, so adding `community.malayonlineclasses.in` requires only subdomain DNS/tunnel mapping and deploying this isolated stack.
- **WhatsApp Preview Graphic**: A clean, branded **Panch Bhattmewara Samaj** Open Graph preview image (1200×630) served statically from the public web origin is sufficient as the default preview card across public pages (and can be enhanced with per-event dynamic graphics later if desired).
- **Email Delivery in Production**: Production email 6-digit OTP delivery reuses the existing Brevo SMTP account configured via environment variables in `/etc/moc-community/prod.env` (sender address configurable via environment variable).
- **Out of Scope**: Native iOS/Android App Store binaries, paid ticketing/payment gateways, live video streaming, and automated PDF certificate generation remain out of scope for v1 per the project constitution.
