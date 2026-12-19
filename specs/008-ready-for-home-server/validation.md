# Validation: 008 ready for the home server

Recorded 2026-12-19 from CI, the server's status and home-cloud S23's validation
(`home-cloud/specs/023-host-community/validation.md`).

| Check | Result |
|---|---|
| SC-001 push run on `main` passes every job on GitHub-hosted runners | ✅ `2a68ea2` (008), and every later merge: `8c9453d`, `38620ab`, `a9b36c8` (this one passed on a re-run, see below) |
| SC-002 `just ci` passes on Linux | ✅ on the owner's Linux PC (2026-12-19, during 007) and in CI |
| SC-003 the stack runs in the VM `apps`, health passes, the website untouched | ✅ S23: only the website's `cloudflared` was recreated (to join `hc_edge`), its other containers kept their start time; today `hc-apps --stack community status`: api, web, caddy, redis healthy, database and cache ok |
| SC-004 under 1.5 GiB at rest | ✅ S23 measured 343 MiB (api 204, web 124, caddy 12, redis 3); caps total 1.31 GiB |
| Automatic deploys from green `main` | ✅ release `v2026.12.19-2` (`38620ab`) deployed automatically |

## Found while checking

- **The web build depends on Google Fonts at build time.** `next/font/google` downloads the fonts during
  `next build`; on 2026-12-19 one CI run (`a9b36c8`, docs only) failed with `An error occurred in next/font`, and passed
  on a re-run. The same failure happened once on a local build. Follow-up: serve the fonts from the repo
  (`next/font/local`), so a build never needs the internet for fonts. **Done in spec 009** (`specs/009-self-hosted-fonts/`, PR #7).
