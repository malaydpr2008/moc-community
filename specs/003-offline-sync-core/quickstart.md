# Quickstart & Validation Guide: Slice 02 (Offline-First Engine & Sync Core)

**Feature**: `003-offline-sync-core`  
**Reference Contracts**: [sync-api.openapi.yaml](contracts/sync-api.openapi.yaml) | [data-model.md](data-model.md)

---

## 1. Migrate & Start Stack

```powershell
just dev-up
just db-bootstrap
```
*Expected*: Applies `sync_engine` migrations (`SyncMutationLog`, `SyncConflict`) on `community_db`.

---

## 2. End-to-End Validation Scenarios

### A. Offline Profile Edit & Reload Persistence (US1 & US2, SC-001)
1. Sign in at `http://localhost:8090/auth/login` (e.g., `admin@community.local` via Mailpit `127.0.0.1:8026`).
2. Open DevTools → **Network → Offline**.
3. Edit Work/Occupation and Skills on `/me` and click **Save Profile**.
   - *Expected*: Saves immediately (`< 300ms`), shows *"Saved locally • Pending sync"*, top-bar Sync Pill shows `Offline (1)` / `Pending (1)`.
4. Reload `/me` while still offline.
   - *Expected*: Updated Work/Occupation and Skills persist from IndexedDB (`moc_community_local`), and Sync Drawer lists the queued mutation.

### B. Automatic Reconnect Sync & Offline Guest Creation (US1 & US3, SC-002)
1. While offline on `/work/members`, create a walk-in Guest (`Kiran Walkin`, `UNDER_16`).
   - *Expected*: Immediately generates a shareable `MOC-XXXX` Claim Code locally and appears in the guest list; Sync Pill shows `Pending (2)`.
2. Switch DevTools back to **Online**.
   - *Expected*: Auto-sync pushes both mutations chronologically, empties `sync_outbox`, updates "Last synced", and transitions the Sync Pill to Green `Synced`.

### C. Concurrent Conflict Detection & Admin Review Log (US4, SC-003)
1. Run backend conflict tests (`pytest apps/api/sync_engine/tests/`) or submit a stale-version overlapping edit via `/api/v1/sync/push/`.
2. Open `http://localhost:8090/work/conflicts` as Admin:
   - *Expected*: Rose conflict badge (`▲ 1`) appears in the top bar; `/work/conflicts` shows 3-column desktop diff (`Previous Server`, `Incoming Offline`, `Merged Current`) with working **Accept Merged**, **Revert to Server**, and inline **Edit Manually** buttons.

---

## 3. Automated Verification Gate (SC-006)

```powershell
just ci
```
*Expected*: `ruff`, `pytest` (including sync push/pull, idempotency, LWW merge, overlapping vs. non-overlapping conflicts, RBAC/privacy, and conflict resolution), OpenAPI client generation, `check:i18n`, `eslint`, `tsc`, and `next build` all pass with exit code `0`.
