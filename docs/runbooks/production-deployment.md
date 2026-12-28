# Runbook: production (`community.malayonlineclasses.in`)

The site is deployed and run by the home server (home-cloud slice S23). Never run `docker compose` by hand on the
server: `hc-apps` keeps the website's tunnel and this stack in step.

## Commands on the server

| Command | What it does |
|---|---|
| `sudo hc-apps --stack community status` | VM, release, every service's health |
| `sudo hc-apps --stack community deploy` | deploy the newest `main` commit that passed CI (automatic every 5 minutes) |
| `sudo hc-apps --stack community rollback [tag]` | back to an earlier version (refused if the database is ahead) |
| `sudo hc-apps --stack community manage promote_admin <email>` | make the first global Admin |
| `sudo hc-apps --stack community manage accounts_without_main_site` | list accounts that have not come through the sign-in of the main site. It only reads |
| `sudo hc-apps --stack community manage clean_pictures` | draw the stored pictures anew that came in before the server did that by itself, and list files that nothing uses. With `--delete-unused` it deletes those files too. It can run again at any time |
| `sudo hc-backup-status` | backup rows for every database, `community_db` included |

## First launch (S23)

1. `sudo hc-db new community_db` (database, role, SSL-only access from the VM, backups).
2. Server secrets in `/etc/home-cloud/apps/community/secrets.env`, then `sudo hc-apps --stack community env`.
3. `sudo hc-apps --stack community deploy`; health checked inside the VM.
4. Tunnel hostname `community.malayonlineclasses.in` (`infra/edge/edge.json`, `sudo hc-edge apply`).

## Smoke test after launch

- [ ] `curl -fsS https://community.malayonlineclasses.in/api/v1/health/` → `"status": "healthy"`.
- [ ] `curl -sI https://community.malayonlineclasses.in/` shows `Strict-Transport-Security`, `Content-Security-Policy`,
      `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`.
- [ ] WhatsApp preview of `/`, `/hi` and a published `/events/<slug>`: title, description, image, no member data.
- [ ] Sign-in (spec 007: "Continue with Google" through `malayonlineclasses.in`); `directory_opt_in` starts off.
- [ ] PWA install on Android Chrome and iOS Safari; `/sw.js` registers with no CSP errors.
- [ ] Offline: make a festival available offline, airplane mode, edit a score, reconnect: the pill returns to Synced.
- [ ] `https://malayonlineclasses.in` unaffected throughout.
