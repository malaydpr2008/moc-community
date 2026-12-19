# Feature Specification: Fonts kept in the repo

**Feature Branch**: `009-self-hosted-fonts`

**Created**: 2026-12-19

**Status**: Accepted by the owner 2026-12-19 ("lets do recommendations").

**Input**: found while validating spec 008: a docs-only CI run on `main` (`a9b36c8`) failed with
`An error occurred in next/font` and passed on a re-run; the same failure happened once on a local build.

## Why

`next/font/google` downloads Inter, Plus Jakarta Sans and Noto Sans Devanagari from Google Fonts during `next build`.
When that download fails, the build fails, CI turns red and the server does not deploy (it deploys only green `main`
commits). Visitors already get the fonts from our own site; only the build depends on Google.

## User Scenarios & Testing

### User Story 1 - A build never needs Google Fonts (Priority: P1)

**Independent Test**: build the web app with web requests sent to a dead proxy: it passes.

**Acceptance Scenarios**:

1. **Given** no access to Google Fonts, **When** `next build` runs, **Then** it passes.
2. **Given** a visitor, **When** a page loads, **Then** English and Hindi text use the same three fonts as before,
   served from the site itself.

## Requirements

- **FR-001**: The three fonts MUST be stored in `apps/web/src/fonts` as WOFF2 files with their SIL Open Font
  License texts, and loaded with `next/font/local`, keeping the CSS variables `--font-inter`, `--font-jakarta`,
  `--font-devanagari`.
- **FR-002**: Only the subsets in use are kept: Latin for Inter and Plus Jakarta Sans, Devanagari for Noto Sans
  Devanagari (as before); variable weights cover every weight the site uses.
- **FR-003**: No other change to the look, the CSP (`font-src 'self'` already) or dependencies.

## Success Criteria

- **SC-001**: `just ci-web` passes with web requests blocked.
- **SC-002**: CI passes on the PR and on `main`; the live site serves the fonts from its own address.
