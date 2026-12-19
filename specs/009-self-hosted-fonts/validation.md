# Validation: 009 fonts kept in the repo

2026-12-19.

| Check | Result |
|---|---|
| SC-001 `just ci-web` with `HTTPS_PROXY`/`HTTP_PROXY` set to a dead address | ✅ exit 0, "Compiled successfully"; three WOFF2 files in `.next/static/media` |
| SC-002 CI on PR #7 (API, Web, Contract, Images) | ✅ pass; merged as `3877bb8` |
| SC-002 live: release `v2026.12.19-4` (`3877bb8`) deployed automatically; the page's CSS loads `/_next/static/media/{f2603c3a…,be6419ff…,b9b69dbf…}.woff2` from the site, the same files as the local build; no Google Fonts address in the page | ✅ |
