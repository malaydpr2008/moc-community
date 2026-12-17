# UI Shell, Routing & PWA Contract (Slice 00)

## 1. Bilingual Route Map (`next-intl`, `localePrefix: "as-needed"`)

| Section | English Path (Default) | Hindi Path | Slice 00 Behavior |
|---|---|---|---|
| **Home** | `/` | `/hi` | Branded welcome hero + sample Sports & Cultural cards clearly tagged `"Preview"` / `"प्रीव्यू"` + Install App callout |
| **Events** | `/events` | `/hi/events` | Branded bilingual placeholder shell (Festivals & Modules arriving in Slices 03–04) |
| **Casual** | `/casual` | `/hi/casual` | Branded bilingual placeholder shell (Casual match logging arriving in Slice 03) |
| **Directory** | `/directory` | `/hi/directory` | Branded bilingual placeholder shell (Opt-in directory arriving in Slice 01) |
| **Profile** | `/me` | `/hi/me` | Branded bilingual placeholder shell (Auth & Member Profile arriving in Slice 01) |
| **Offline Fallback** | `/offline` | `/hi/offline` | Cached fallback page if an unvisited route is requested while offline |

> **Scope Rule (Clarified 2026-12-18):** `Workspace` (`/work`) is NOT shown in Slice 00 navigation; it is dynamically revealed in Slice 01 once role assignments exist.

---

## 2. Responsive Navigation Contract

- **Desktop (`≥ 1024px`):**
  - Sticky Top Bar (`h-16`): Brand mark (`Community Hub` / `कम्युनिटी हब`), 5 primary nav links (`Home`, `Events`, `Casual`, `Directory`, `Profile`), `SyncStatusPill`, `LanguageToggle (EN / हिं)`, and Light/Dark `ThemeToggle`.
- **Mobile (`< 768px`):**
  - Compact Sticky Top Bar (`h-14`): Brand mark, `SyncStatusPill`, `LanguageToggle`, and `ThemeToggle`.
  - Sticky Bottom Tab Bar (`h-16` + safe-area bottom padding): 5 equal-width touch-friendly tabs (`min-h-11`, `≥ 44×44px` hit target) for `Home`, `Events`, `Casual`, `Directory`, `Profile`.

---

## 3. PWA Manifest Contract (`manifest.webmanifest`)

| Field | Value |
|---|---|
| `name` | `Community Hub — Malay Online Classes` |
| `short_name` | `Community Hub` |
| `start_url` | `/` |
| `display` | `standalone` |
| `background_color` | `#FAFAF9` |
| `theme_color` | `#EA580C` |
| `icons` | `192×192` PNG, `512×512` PNG, `512×512` maskable PNG |

---

## 4. Translation Catalog Parity Contract

- Message files live at `apps/web/messages/en.json` and `apps/web/messages/hi.json`.
- Both files MUST contain identical key trees (verified automatically in `just ci`).
- No hardcoded user-facing strings in shell components.
