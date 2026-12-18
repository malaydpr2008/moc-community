# Runbook: Production Deployment & Launch Smoke-Test (`community.malayonlineclasses.in`)

This runbook deploys **Panch Bhattmewara Samaj** (`moc-community`) on the shared home server alongside `malay-online-classes` with **zero downtime or interference** to the sibling application.

---

## 1. Prerequisites on Home Server

- Shared Docker network `shared_data_net` with central `postgres` and `redis` containers already running.
- Isolated PostgreSQL database `community_db` and role `moc_community` created (never sharing credentials or schemas with `malay_online_classes`).
- Subdomain `community.malayonlineclasses.in` pointed via **Cloudflare Tunnel** (or existing host reverse proxy) to `http://127.0.0.1:8091`.

---

## 2. Configure Production Secrets (`/etc/moc-community/prod.env`)

```bash
sudo mkdir -p /etc/moc-community
sudo cp infra/docker/prod.env.example /etc/moc-community/prod.env
sudo chmod 600 /etc/moc-community/prod.env
sudo nano /etc/moc-community/prod.env
```

Fill in:
- `DJANGO_SECRET_KEY`: generate with `python3 -c "import secrets; print(secrets.token_urlsafe(50))"`
- `POSTGRES_PASSWORD`: password for `moc_community` role on `community_db`
- `REDIS_PASSWORD`: central Redis password (uses dedicated DB `/2` cache and `/3` broker)
- `EMAIL_HOST_USER` / `EMAIL_HOST_PASSWORD`: Brevo SMTP credentials
- `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`: from [google-oauth-prod.md](./google-oauth-prod.md)

---

## 3. Build, Migrate & Start Isolated Production Stack

```bash
# Validate compose configuration
docker compose -f infra/docker/compose.prod.yml config -q

# Build and start containers (binds ONLY 127.0.0.1:8091; never touches ports 80/443)
docker compose -f infra/docker/compose.prod.yml up --build -d

# Run database migrations
docker compose -f infra/docker/compose.prod.yml exec -T api uv run python manage.py migrate --noinput

# Promote initial Global Admin (idempotent)
docker compose -f infra/docker/compose.prod.yml exec -T api uv run python manage.py promote_admin your-admin@example.com
```

### Independent Upgrades (Zero Sibling Impact)
```bash
git pull origin main
docker compose -f infra/docker/compose.prod.yml up --build -d
docker compose -f infra/docker/compose.prod.yml exec -T api uv run python manage.py migrate --noinput
```

---

## 4. Automated Nightly Backups (14-Day Rolling Retention)

```bash
sudo mkdir -p /var/backups/moc-community
chmod +x infra/docker/scripts/backup.sh infra/docker/scripts/restore.sh

# Test manual backup first
sudo BACKUP_DIR=/var/backups/moc-community ./infra/docker/scripts/backup.sh
```

Add nightly cron entry (`sudo crontab -e`) at 02:30 AM:
```cron
30 2 * * * BACKUP_DIR=/var/backups/moc-community BACKUP_RETENTION_DAYS=14 /opt/moc-community/infra/docker/scripts/backup.sh >> /var/log/moc-community-backup.log 2>&1
```

To restore a timestamped backup (explicit `--confirm` required):
```bash
sudo BACKUP_DIR=/var/backups/moc-community ./infra/docker/scripts/restore.sh 20261218-023000 --confirm
```

---

## 5. Post-Launch Smoke-Test Checklist

- [ ] **Health Check**: `curl -fsS https://community.malayonlineclasses.in/api/v1/health/` returns `{"status":"ok",...}` with `version: "1.0.0"`.
- [ ] **Security Headers**: `curl -sI https://community.malayonlineclasses.in/` includes `Strict-Transport-Security`, `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy`.
- [ ] **WhatsApp OG Preview**: Paste `https://community.malayonlineclasses.in/`, `/hi`, and a published `/events/<slug>` link into WhatsApp and verify the title, description, and 1200×630 branded image render cleanly with zero member PII.
- [ ] **Auth (Google & Email OTP)**: Sign in via Google (`https://community.malayonlineclasses.in/accounts/google/login/callback/`) and via 6-digit Email OTP; verify `directory_opt_in` defaults to `false`.
- [ ] **PWA Install**: Install on Android Chrome ("Install App") and iOS Safari ("Add to Home Screen"); verify `/sw.js` registers cleanly with zero CSP errors in browser DevTools.
- [ ] **Offline-to-Online Sync**: Open a published festival → tap **Make Available Offline** → enable Airplane Mode → reload the app and edit a profile or match score → reconnect and confirm `SyncStatusPill` returns to **Synced**.
- [ ] **Sibling Isolation**: Verify `https://malayonlineclasses.in` remains up and unaffected during restarts of `moc-community-prod`.
