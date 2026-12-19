# Implementation Plan: Fonts kept in the repo

**Branch**: `009-self-hosted-fonts` | **Spec**: [spec.md](spec.md)

## Summary

Copy the variable WOFF2 files that Fontsource publishes (the same Google Fonts files, version-pinned) into
`apps/web/src/fonts` and switch `app/[locale]/layout.tsx` from `next/font/google` to `next/font/local`.

## Technical Context

Next.js 15 App Router; `next/font/local` is built in (no new dependency). Files from npm `@fontsource-variable/inter`
5.3.2, `@fontsource-variable/plus-jakarta-sans` 5.3.1, `@fontsource-variable/noto-sans-devanagari` 5.3.2:
`inter-latin-wght-normal.woff2` (48 KB), `plus-jakarta-sans-latin-wght-normal.woff2` (27 KB),
`noto-sans-devanagari-devanagari-wght-normal.woff2` (120 KB), with their `LICENSE` files.

## Constitution Check

| Principle | Result |
|---|---|
| Simplicity | ✅ fewer moving parts: no network step in the build |
| Bilingual | ✅ the Devanagari font is kept |
| Privacy | ✅ unchanged (visitors never contacted Google; `next/font` already served the files from our site) |

## Decisions

- **Variable fonts** (`weight: "100 900"`, Plus Jakarta `"200 800"`): one file each, every weight the CSS uses.
- **Committed files, not an npm package**: `next/font/local` needs a path next to the source; pnpm's `node_modules`
  layout makes that fragile. 195 KB of fonts in git is acceptable.
