# Data model · 007

| Entity | Change |
|---|---|
| `accounts.User` | Unchanged. `email` is a copy of the shared account's verified email, updated at each sign-in (unless another user holds it) |
| allauth `SocialAccount` | New rows: `provider = "moc"`, `uid = sub` (the shared account number; unique with provider, never changed), `extra_data` = the claims |
| allauth `SocialToken` | Access token (`token`), refresh token (`token_secret`), `expires_at`; replaced at every sign-in and 24-hour check |
| `accounts.MemberProfile` | Unchanged fields. Made on the first sign-in by `ensure_member_profile_for_user` (privacy defaults as slice 01); `full_name`, `email`, `avatar` filled only when empty |
| `accounts.EmailOTPCode` | **Removed** (migration `0002_remove_emailotpcode`; no data exists) |
| Session | `moc_checked_at` (ISO time of the last good account check), `moc_retry_at` (after a network failure) |
