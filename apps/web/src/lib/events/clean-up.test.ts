import assert from "node:assert/strict";
import { test } from "node:test";

import type { EmptyListsPreview, PastImport } from "@moc-community/api-client";

import { isNameOf, lessThanCame, notSure, stillThere, whatGoes } from "./clean-up.ts";

const NONE: EmptyListsPreview = {
  entries: 0,
  withdrawn: 0,
  by_themselves: 0,
  draws: 0,
  matches: 0,
  played: 0,
  stage: 0,
  on_stage: 0,
  results: 0,
  photos: 0,
  lines: 0,
  people: 0,
  people_stay: 0,
  teams: [],
  teams_stay: 0,
  type_name: false,
  locked: false,
  seen: "x",
};

test("only what is there is said, and people only when they go too", () => {
  assert.deepEqual(whatGoes(NONE, true), []);
  // Who stays is no reason to say that something goes.
  assert.deepEqual(whatGoes({ ...NONE, people_stay: 4, teams_stay: 1 }, true), []);
  const shown = { ...NONE, entries: 6, matches: 5, draws: 1, people: 6, teams: ["Lions"] };
  assert.deepEqual(whatGoes(shown, false), ["entries", "draws", "matches"]);
  assert.deepEqual(whatGoes(shown, true), ["entries", "draws", "matches", "people", "teams"]);
});

test("the name of the event is typed in one of its languages", () => {
  const event = { title: "Winter  Meet 2027", title_hi: "शीत मेला" };
  for (const typed of ["winter meet 2027", " Winter Meet  2027 ", "शीत मेला"]) assert.ok(isNameOf(typed, event), typed);
  for (const typed of ["", "  ", "winter", "Winter Meet"]) assert.ok(!isNameOf(typed, event), typed);
  assert.ok(!isNameOf("", { title: "", title_hi: "" }));
});

const numbers = { entries: 0, team_players: 0, people: 0, games: 0, groups: 0, pages: 0, squads: 0, changed: 0 };
const upload = (did: Partial<typeof numbers>, still: Partial<typeof numbers>): PastImport => ({
  id: "u1",
  file_name: "list.xlsx",
  about: [],
  made_at: "2026-12-26T07:33:00Z",
  made_by: "",
  undone_at: null,
  waits_for: null,
  ...numbers,
  ...did,
  still: { ...numbers, ...still },
});

test("an upload says what of it is still there", () => {
  const all = upload({ entries: 32, people: 32 }, { entries: 32, people: 32 });
  assert.deepEqual([stillThere(all), lessThanCame(all)], [["entries", "people"], false]);
  const some = upload({ entries: 32, people: 32 }, { entries: 6, people: 32 });
  assert.deepEqual([stillThere(some), lessThanCame(some)], [["entries", "people"], true]);
  const gone = upload({ entries: 32, people: 32 }, {});
  assert.deepEqual([stillThere(gone), lessThanCame(gone)], [[], true]);
});

test("a place in a squad is only named when nothing else is left", () => {
  assert.deepEqual(stillThere(upload({ people: 2, squads: 2 }, { people: 2, squads: 2 })), ["people"]);
  assert.deepEqual(stillThere(upload({ people: 2, squads: 2 }, { squads: 1 })), ["squads"]);
});

test("without an answer nobody knows, but a refusal is certain", () => {
  for (const status of [0, 502, 503, 504]) assert.ok(notSure(status), String(status));
  // At 500 the site took its own work back.
  for (const status of [400, 403, 404, 409, 429, 500]) assert.ok(!notSure(status), String(status));
});
