# 0001: Keep decision records

**Status**: Accepted 2026-12-22 (owner)

## Context

The site has 33 specs. Later specs change rules made in earlier ones: the way to pay changed in specs 027, 028, 029, 032
and 033. To learn why something is the way it is, one has to read all of them in order. Two coding agents work in this
repo and neither remembers earlier conversations.

## Decision

Decisions that cross features, or are hard to undo, get a record in `docs/adr/`. Older decisions are not written up
again; they stay in their specs until one of them changes.

There is no separate product requirements document (PRD). Its content already has a place:

| A PRD would hold | Where it is |
|---|---|
| Purpose, users, what is out of scope | `docs/00-vision.md` |
| Rules that always hold | `.specify/memory/constitution.md` |
| What each feature must do, and how success is measured | `specs/<number>-<name>/spec.md` |
| Order of work | `docs/07-slice-roadmap.md` |
| Why it was decided | `docs/adr/` (new) |

## Consequences

- A spec that overturns an earlier rule names the ADR, and the earlier spec gets a line pointing to it.
- One more thing to keep up to date. A decision that affects one feature only stays in its spec.
