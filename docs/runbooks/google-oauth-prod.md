# Runbook: Production Google Sign-In Setup (`community.malayonlineclasses.in`)

This runbook configures Google OAuth 2.0 for **Panch Bhattmewara Samaj** by reusing the existing **Malay Online Classes** Google Cloud project with minimal identity scopes (`openid`, `email`, `profile`)—avoiding Google's sensitive-scope verification delay.

---

## 1. Create or Update the Production Web OAuth Client

1. Sign in to [Google Cloud Console](https://console.cloud.google.com/) and select the existing **Malay Online Classes** project.
2. Navigate to **APIs & Services → Credentials**.
3. Click **+ Create Credentials → OAuth client ID** (recommended: create a dedicated client named `Panch Bhattmewara Samaj (Prod)` separate from dev).
4. Set **Application type** to **Web application**.
5. Under **Authorized JavaScript origins**, add:
   - `https://community.malayonlineclasses.in`
6. Under **Authorized redirect URIs**, add:
   - `https://community.malayonlineclasses.in/accounts/google/login/callback/`
7. Click **Create** and copy the generated **Client ID** and **Client Secret**.

> **Local Development Reference** (keep in a separate dev OAuth client or add alongside dev):
> - Origin: `http://localhost:8090`
> - Redirect URI: `http://localhost:8090/accounts/google/login/callback/`

---

## 2. Verify OAuth Consent Screen Scopes

1. Navigate to **APIs & Services → OAuth consent screen**.
2. Confirm the app requests **only** non-sensitive scopes:
   - `openid`
   - `email`
   - `profile`
3. Confirm `malayonlineclasses.in` is listed under **Authorized domains** (this covers the `community.malayonlineclasses.in` subdomain automatically).

---

## 3. Configure Server Secrets

On the home server, edit `/etc/moc-community/prod.env` (never commit to Git):

```bash
GOOGLE_CLIENT_ID=<your-prod-client-id>.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=<your-prod-client-secret>
```

Restart the API container cleanly without affecting `malay-online-classes`:

```bash
docker compose -f infra/docker/compose.prod.yml up -d api
```

---

## 4. Verification

1. Open `https://community.malayonlineclasses.in/auth/login` in an incognito window.
2. Click **Continue with Google**.
3. Confirm the Google consent screen shows `community.malayonlineclasses.in` and redirects back cleanly to `https://community.malayonlineclasses.in/me` with an active HTTPS `HttpOnly; Secure; SameSite=Lax` session cookie.
4. Confirm `django-allauth` created/linked the user's `MemberProfile` with `directory_opt_in = false` by default.
