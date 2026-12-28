# AGENTS.md

Instructions for coding agents working in this repo. Antigravity reads this file directly; Claude Code reads it
through `CLAUDE.md`.

## What this is

A community event management website: sports and cultural events, entries, draws, scoring, results and member
profiles. It is one Next.js app (website and installable PWA) on a Django REST API, in English and Hindi.
Many users are not computer people. Everything works online only, on the PostgreSQL database of the home
server (`docs/adr/0022`). It runs in production on a home server.

## Where the rules live

Read the ones that touch your task. If they disagree, the higher one wins.

1. `.specify/memory/constitution.md`: the six non-negotiable principles.
2. `specs/<number>-<name>/`: spec, plan and tasks for each feature. The checkboxes in `tasks.md` show progress.
3. `docs/00` to `docs/11`: architecture, domain model, sync, roles, UI, operations. Some parts are older than the code:
   status lines in `README.md` and `docs/07`, and the 44 px touch target in `docs/09` (the constitution says 48 px).
4. `docs/adr/`: why larger decisions were made. Write a new record when a decision crosses features or is hard to undo;
   `docs/adr/README.md` has the rules.
5. `docs/14-decision-log.md`: every design and architecture decision in short. Add each new one on the day it is made, in the
   same change as the work, and also what the owner has not decided yet.

## Layout

| Path | Contents |
|---|---|
| `apps/api/accounts` | Users, `MemberProfile`, `RoleAssignment`, sign-in, guests, member import |
| `apps/api/events` | Events, activities, entries, draws, matches, judging, schedule, nominations |
| `apps/api/sync_engine` | Saves and downloads of the web app, conflicts, handler registry (`handlers.py`). Goes away in steps (`docs/adr/0022`) |
| `apps/api/core` | Site settings, change history, health check, the reader for every file that people bring in |
| `apps/web/src/app/[locale]` | Pages. `/work/*` is the staff workspace |
| `apps/web/src/components` | `ui/` primitives, `domain/` feature components |
| `apps/web/src/lib` | Logic and API wrappers. `offline/` holds the Dexie copy and the sending of saves |
| `apps/web/messages` | `en.json`, `hi.json` |
| `packages/api-client` | Types generated from the API's OpenAPI schema |
| `infra/docker`, `scripts` | Compose files, Caddy, check and production scripts |

Code names differ from the words users see:

| In code | On screen |
|---|---|
| `Festival` | Event |
| `ActivityModule` | Game or activity |
| `EventCategory` | Group or list within a game |
| `EventRegistration` | Entry |
| `RegistrationRequest` | An entry sent for digitization, waiting for staff review |

On screen, never write "register" or "registration" ("पंजीकरण"): say "digitize", "digitization" or "entry"
(`docs/adr/0010`).

## Commands

Recipes run in Git Bash, including on Windows. Dependencies: `uv` for the API, `pnpm` for the web.

```bash
just dev-up          # local stack: http://localhost:8090, Mailpit http://127.0.0.1:8026
just migrate         # apply migrations in the dev stack
just seed            # demo event with made-up people in the dev stack
just api-schema      # regenerate packages/api-client after any API change
just test-db         # PostgreSQL for the server tests (in memory, port 55432)
just ci-api          # ruff, format, migration check, pytest
just ci-web          # types, i18n parity, lint, tests, production build
just ci              # everything GitHub CI checks, except the image builds
```

Narrower runs while working:

```bash
cd apps/api && uv run pytest events/tests/test_draws.py -k name
cd apps/api && uv run ruff check . && uv run ruff format .
pnpm --filter web test
pnpm --filter web typecheck
pnpm --filter web check:i18n
```

- `just ci` ends with a `git diff` on `packages/api-client`, so it fails while regenerated client files are uncommitted.
- API tests run on PostgreSQL 17, like dev and production; nothing uses SQLite. `just test-db` starts their database
  (Docker must be running), and `just ci-api` does that by itself. Two runs at the same time need different names:
  `TEST_POSTGRES_DB=test_two uv run pytest`.
- A `select_for_update()` together with `select_related()` over an empty link fails: write
  `select_for_update(of=("self",))`.
- Tests must pass at every hour: the home server takes only what CI passes, also in the night of an event. Build events from
  `today()`, and set the clock where "an hour ago" has to be the same day (`_apart` in `events/tests/test_coverage.py`). To try it,
  run them in a time zone where it is just after midnight now, for example `COMMUNITY_TIME_ZONE=Asia/Tokyo uv run pytest`.
- Without `order_by` the database gives rows in any order, on GitHub sometimes in another one than here. To try it:
  `PGOPTIONS="-c jit=off -c enable_nestloop=off -c enable_mergejoin=off" uv run pytest`.
- Test saves in the same moment with `django_db(transaction=True)` and threads, as in
  `events/tests/test_control_and_scoring_together.py`.
- `scripts/check-fixed-names.sh` searches tracked files only, so it misses new files until they are added to git.

## Rules that are easy to break

**Privacy.** Phone, email, address, date of birth, approximate age, father's or husband's name and district never
appear in public pages, public API responses, public printouts or public offline caches. Village/unit may.
- Any change near personal data needs a test proving that private fields don't leak.
- Private uploads (nomination proofs) go under `private/` in media. Strip photo metadata, serve them only
  through a permission-checked view, and send `Cache-Control: private, no-store`. Only public photos, those of participants
  (`docs/adr/0026`) and of news for everybody (`docs/adr/0027`), may stay in a browser, for at most a minute.
- Every picture that comes in is drawn anew with `core/private_images.py` (`drawn_anew` in a serializer), under a name of ours. Never store
  the file or the file name that somebody sent.
- What the app keeps on a phone about people goes at sign-out: `forgetThePerson` in
  `apps/web/src/components/domain/auth-provider.tsx`.
- Add new private field names to `PRIVATE_FIELDS` in `apps/api/core/history.py`, so history never stores their values.

**Permissions.** They come only from `RoleAssignment`, with optional event, activity or team scope. Roles can begin and end by time
(`docs/adr/0016`): `RoleAssignment.objects` gives only those that hold now, `.everything` all. Use the helpers in
`accounts/permissions.py`, `accounts/services/roles.py` and `events/permissions.py`. Never set `is_staff` or
`is_superuser` by hand. Hiding a button is not a permission check; the API must refuse too.

**Money.** The site says nothing about fees, payments or cash, not even "free" (`docs/adr/0013`), and gives no invoices
(`docs/adr/0012`). `apps/web/src/lib/words.test.ts` guards the texts.

**Automatic approval.** Anything approved without staff goes through `accounts/services/auto_approval.py`: phone number and
email must both match (`docs/adr/0005`).

**No fixed names.** Code must not contain the community's name, or the name of any game, programme, group or event.
Those are data managed from the site. Two checks enforce this: `just names` and
`events/tests/test_no_names_in_code.py`.

**Two languages.** Every UI text goes in both `en.json` and `hi.json` with the same keys. Content that staff type has an
English field and a `_hi` twin; show it with `pick` or `pickField` from `src/lib/pick.ts`.

**Online only** (`docs/adr/0022`). A save goes to the server at once, and a page says "saved" only after the server has it.
Nothing waits on the phone and nothing is sent later by itself. When there is no answer, say that it is not saved and keep
what was typed. Pages that save through `offline/sync-client.ts` await `syncNow()` and then ask `saveAnswer(id)`.
They pass `shown`, the copy the form was filled from: the server refuses a save (`changed_meanwhile`) if somebody changed that since.
Never decide by the clock of a phone. Do not add
new uses of the Dexie database or of `sync/push`. Never drop changes that an older app left on a phone (they have no
`direct_at`), even at sign-out or when a session expires.

**Sign-in** belongs to the main site through OpenID Connect. This repo never handles passwords, email codes or Google
keys.

## API conventions

- Put business rules in `events/services/*` or `accounts/services/*`, and keep views thin. Services raise a domain error
  with a `code` and `http_status`; views return `{"code", "detail", ...}`, and the web translates the code.
- Entities that sync use UUID primary keys, an integer `version` and a `field_updated_at` map.
- Annotate views with `extend_schema`. Give a new choice enum a stable name in `ENUM_NAME_OVERRIDES`
  (`config/settings/base.py`).
- Record staff changes to people, entries or roles with `core.history.record`.
- Public write endpoints need a throttle scope (`DEFAULT_THROTTLE_RATES`).
- Event dates are local dates in `COMMUNITY_TIME_ZONE`. `today()` in `events/services/current.py` is the event day: until 4 in the
  morning it is still the evening before, as `eventDay()` on the web. `community_today()` is the calendar day, for ages and last dates.
- Escape Excel cells that start like a formula (`_safe_excel_cell` in `events/services/excel_io.py`).
- Files (`docs/adr/0028`, `specs/076-files-in-and-out/plan.md`): read them with `core/files.py`, and write the words above columns only in
  `core/filewords.py`. What the site gives out must come in again without a change. Never drop a line or a column without naming it. After a
  change of these words or of `events/starter/files_guide.md`, write `docs/16-files-for-import.md` again: `manage.py files_guide`.
- `Draw.slots` holds the ids of entries as text, but also `"BYE"` or `None`. The match of a bye is `COMPLETED` from the start, and nobody played
  it: ask `begun` in `events/services/draws.py`.
- Avoid a query per row on lists; events can have thousands of entries. Also none per group: the real event has 110 groups,
  far more than `just seed` makes. Try the speed of public lists with an event of that size.
- An answer that many phones ask for at the same time goes through `kept` in `apps/api/core/kept.py`: one request makes it for all.
- Migrations: prefer additive changes, take the next free number, and never edit one that is already on `main`.

## Web conventions

- Call the API with `apiFetch` and generated types, through the wrappers in `src/lib/events/*-api.ts` and `api.ts`.
  Never edit `schema.yaml` or `schema.d.ts` by hand. Export new types from `packages/api-client/src/index.ts`.
- Import `Link`, `useRouter`, `usePathname` and `redirect` from `@/i18n/routing`, so links keep the language.
- Put testable logic in `src/lib` with a `*.test.ts` beside it. Tests run in plain Node: use relative imports ending in
  `.ts`, and no runtime `@/` imports in the tested file. Only `src/lib/` and `src/lib/events/` are picked up.
- To change the offline database, add a new `this.version(n)` in `offline/db.ts`; never edit an existing version.
- Design for a 360 px phone first: touch targets at least 48 px, body text at least 16 px, cards instead of tables,
  plain words, and a confirmation before deleting.
- Printing uses browser print styles. There is no server-side PDF generator.

### Adding something that is saved

Give it its own address in the API, with the checks in a service, and call it with `apiFetch`. Do not add a handler to
`sync_engine`. Send an id made on the phone for new rows, so that a repeated request does not make a second one.

## Feature workflow

Features follow Spec Kit: `/speckit-specify` → `/speckit-clarify` → `/speckit-plan` → `/speckit-tasks` →
`/speckit-implement`, then `/speckit-converge` to find gaps. Small fixes don't need a spec.

- `.specify/feature.json` names the active feature. It is local to each checkout; check it before running a speckit step.
- Tick a task in `tasks.md` only when it is built and its checks pass.
- `.agents/skills` (Antigravity) and `.claude/skills` (Claude Code) hold the same skills. Change both together. The
  Claude copies carry a few extra header lines (`argument-hint`, `user-invocable`, `disable-model-invocation`).

## Git, safety and finishing

- Another agent may be working in the same checkout. Run `git status` first, and don't revert, reformat or commit
  changes you didn't make.
- Work on a branch and open a pull request. Commit style: `feat(spec-027): short summary`, `fix(sync): ...`,
  `docs(specs): ...`.
- Commit, push, merge or deploy only when the owner asks. The home server deploys from `main` once CI passes.
- Never commit `.env` files, secrets or real member data. Use made-up people in tests.
- Production recipes (`*-prod`, `rollback`, `setup-site`) run only on the home server. CI uses GitHub-hosted runners
  only, and its job names must stay the same because the server checks them.
- A deploy does not reload `infra/docker/Caddyfile.prod`: `just up-prod` leaves the running Caddy on its old settings.
  After a deploy that changed that file, the owner must run this in the `apps` VM on the home server:
  `docker restart moc-community-prod-caddy-1` (the site is down for a few seconds; `docker ps` shows the name if it
  differs). Say so in the pull request and in the final report. As of 2026-12-21, the owner's Windows PC has no
  connection to that server, so agents there cannot run it.
- Before saying work is done, run `just ci`, or the parts that cover your change, and report what ran and what didn't.
