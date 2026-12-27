# 08 — Operations, Server Integration & Deployment

`moc-community` runs on the owner's home server next to `malay-online-classes`, with zero extra domain cost. The
server side is built and run from the `malaydpr2008/home-cloud` repo: slice S23 (`specs/023-host-community`) and the
overall plan `docs/10-community-and-shared-sign-in.md` (decision D26, 2026-12-18).

---

## 1. On the home server

| Component | How it works |
|---|---|
| **Where it runs** | Docker Compose inside the Incus VM `apps`, next to the website (project `moc-prod`). This stack is project `moc-community-prod`, with its own network and memory caps (about 1.4 GiB in all) |
| **Domain** | `community.malayonlineclasses.in`, through the website's Cloudflare Tunnel (`cloudflared` reaches this stack's Caddy over the external Docker network `EDGE_NETWORK`). No port is published |
| **PostgreSQL** | The host's PostgreSQL 17: database `community_db`, its own role, SSL required (`POSTGRES_SSLMODE=require`). Made by `sudo hc-db new community_db` |
| **Redis** | Its own small container, cache only, no persistence |
| **Media** | `/srv/hdd/media/moc-community` on the server's HDD, mounted into the stack (`COMMUNITY_MEDIA_DIR`) |
| **Settings** | `/etc/moc-community/prod.env` in the VM (mode 600), written by `sudo hc-apps --stack community env` from the server's secrets; template `infra/docker/prod.env.example` |
| **Backups** | By the server: point-in-time restore, nightly dump, encrypted copies on the HDD and Google Drive, monthly restore drill; media in the same copies |
| **Alerts** | The server's `hc-watch` (Telegram) checks `/api/v1/health/` and deploys |

---

## 2. CI and deploys

- **CI** (`.github/workflows/ci.yml`) runs on every pull request and every push to `main` on GitHub-hosted Ubuntu
  runners: jobs **API**, **Web**, **Contract**, **Images**. Never add a self-hosted runner.
- **Deploy:** the server deploys a `main` commit only when the push run on `main` passed every job. Steps: code →
  settings → `just build-prod` → database backup → `just migrate-prod <tag>` → `just up-prod <tag>` → health → `just
  setup-site`. A failed health check returns to the previous version by itself.
- **Rollback:** `sudo hc-apps --stack community rollback [tag]` (uses `migration_state --check-runnable`; refused if
  the database is ahead of the older code).
- Production recipes refuse to run anywhere but the server (`scripts/prod/guard-host.sh`).

---

## 3. Local development

`cp .env.example .env`, then `just dev-up` (the site at `http://localhost:8090`, Mailpit at `http://127.0.0.1:8026`).
The dev stack runs its own PostgreSQL 17 and Redis. `just ci` runs the same checks as CI. On Windows, recipes run in
Git Bash.

| Service | `malay-online-classes` | `moc-community` |
|---|---|---|
| Caddy router | `http://localhost:8080` | `http://localhost:8090` |
| Mailpit web UI | `http://127.0.0.1:8025` | `http://127.0.0.1:8026` |

---

## 4. Sign-in

One shared account for all of the owner's sites, kept by `malayonlineclasses.in` (spec 007; main site spec
`026g-shared-sign-in`). The community site is an OpenID Connect client of the main site (allauth
`openid_connect`, provider id `moc`); it holds no Google key, password or email code.

- **Registration** (on the main site, once): `sudo hc-apps manage oidc_site add community --name "Jay
  Ekling Nath" --redirect https://community.malayonlineclasses.in/accounts/oidc/moc/login/callback/
  --logout https://community.malayonlineclasses.in/ --secret-stdin`. The same secret goes into the community's
  secrets as `MOC_OIDC_CLIENT_SECRET` (home-cloud R35). Empty = the sign-in page says "not available".
- **Another name:** the sign-in page says "Sign in to …" with the name from this registration, not with the one in the
  site settings. After a change of the site's name run the same `oidc_site add` again with the new name and without
  `--secret-stdin`; the secret stays. `oidc_site show community` prints the name and the addresses.
- **New secret:** `oidc_site set-secret community --secret-stdin` on the main site, the same value in the
  community's secrets, then redeploy the community site.
- **Blocked accounts:** a member blocked or deleted on the main site loses the community session at the next
  daily account check (refresh token); a network problem never ends a session.
- **Development:** register `community-dev` on the main site's dev stack with the return address
  `http://localhost:8090/accounts/oidc/moc/login/callback/`, and set `MOC_OIDC_ISSUER`, `MOC_OIDC_CLIENT_ID` and
  `MOC_OIDC_CLIENT_SECRET` in `.env`. Tests need none of this (a stand-in provider).
