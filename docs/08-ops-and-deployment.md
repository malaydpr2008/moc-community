# 08 — Operations, Server Integration & Deployment

`moc-community` is designed to coexist cleanly alongside `malay-online-classes` on the same home server with zero extra domain cost and zero duplicate database servers.

---

## 1. Shared Home-Server Infrastructure

| Component | How It Is Shared / Isolated |
|---|---|
| **Domain** | Uses subdomain `community.malayonlineclasses.in` under the existing `malayonlineclasses.in` DNS zone (or Cloudflare Tunnel). |
| **PostgreSQL** | Connects to the existing central PostgreSQL hub on Docker network `shared_data_net`. Uses its own isolated database (`community_db`) and database role (`moc_community`). |
| **Redis** | Connects to the existing central Redis hub on `shared_data_net`, using a dedicated Redis DB index (e.g., `/2` for cache, `/3` for Celery broker) so keys never collide with `malay-online-classes`. |
| **Caddy / Reverse Proxy** | Routes `community.malayonlineclasses.in` to the `moc-community` web and API containers. |
| **Email (Brevo / Mailpit)** | Uses Mailpit in local dev (`http://127.0.0.1:8026`) and the existing Brevo SMTP account in production (`no-reply@community.malayonlineclasses.in` or shared verified sender). |
| **Environment Secrets** | Stored on the server only at `/etc/moc-community/prod.env` (never committed to Git). |

---

## 2. Port Allocation (Local Development)

To allow running `malay-online-classes` and `moc-community` simultaneously on the development PC without port conflicts:

| Service | `malay-online-classes` | `moc-community` |
|---|---|---|
| Caddy Router (Main App) | `http://localhost:8080` | `http://localhost:8090` |
| Mailpit Web UI | `http://127.0.0.1:8025` | `http://127.0.0.1:8026` |

---

## 3. Google Sign-In Setup (Reusing Existing Google Cloud Project)

Follows the same runbook as `malay-online-classes/docs/runbooks/social-login-setup.md`:
1. Open the existing **Malay Online Classes** project in Google Cloud Console.
2. Under **APIs & Services → Credentials**, create Web OAuth client credentials (separate dev and prod clients, or add authorized URIs):
   - **Dev Authorized JavaScript origin:** `http://localhost:8090`
   - **Dev Authorized redirect URI:** `http://localhost:8090/accounts/google/login/callback/`
   - **Prod Authorized JavaScript origin:** `https://community.malayonlineclasses.in`
   - **Prod Authorized redirect URI:** `https://community.malayonlineclasses.in/accounts/google/login/callback/`
3. Scopes remain minimal (`openid`, `email`, `profile`) — no Google verification delay required.
4. Put `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` into `.env` (dev) and `/etc/moc-community/prod.env` (prod).

---

## 4. Backups & Safety

- Because `community_db` lives inside the central PostgreSQL hub, add `community_db` to the home server's automated nightly `pg_dump` backup script alongside `malay_online_classes`.
- Uploaded member avatars live in a dedicated Docker volume (`moc_community_media`) included in server backups.
- Independent deployments: updating or restarting `moc-community` never restarts or interrupts `malay-online-classes`.
