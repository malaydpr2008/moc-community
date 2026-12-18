# Quickstart · 007

## Tests (no main site needed)

```bash
cd apps/api && uv run pytest accounts/tests/test_sign_in.py accounts/tests/test_account_check.py
just ci
```

## Live check (after the deploy and home-cloud R35)

1. `curl -sI "https://community.malayonlineclasses.in/api/v1/auth/start/?with=google&next=/me&lang=en"` → 302 to
   `/accounts/oidc/moc/login/…`; following it reaches `https://malayonlineclasses.in/identity/o/authorize?client_id=community…provider=google`.
2. The same with `with=email` has no `provider`.
3. On a phone (owner, SC-001): Continue with Google → Google's chooser → back on the community site signed in.
4. Signed in on `malayonlineclasses.in` first → the community "Sign in" button signs in with no screen (SC-002).
5. Sign out → the main site's question → back on the community home page.
