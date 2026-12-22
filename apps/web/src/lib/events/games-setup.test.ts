import assert from "node:assert/strict";
import { test } from "node:test";

import { changesOf, hasChanges, lastDay, toDraft, type GameChanges } from "./games-setup.ts";

const saved = {
  id: "m",
  kind: "GAME",
  entry_fee_amount: 100,
  entries_close_at: "2026-12-23T23:59:59+05:30",
  on_entry_form: true,
  categories: [
    { id: "a", registration_open: true, max_participants: 16 },
    { id: "b", registration_open: true, max_participants: null },
  ],
};

test("a last date is shown as its day where the community lives", () => {
  assert.equal(lastDay("2026-12-23T18:29:59Z"), "2026-12-23");
  assert.equal(lastDay("2026-12-23T18:31:00Z"), "2026-12-24");
  assert.equal(lastDay(null), "");
});

test("an untouched game sends nothing", () => {
  assert.equal(hasChanges(changesOf(saved, toDraft(saved)) as GameChanges), false);
});

test("only what changed is sent, and a last date goes as a whole day", () => {
  const draft = toDraft(saved);
  draft.kind = "FUN";
  draft.fee = "0";
  draft.lastDate = "2026-12-25";
  draft.groups.a = { open: true, places: "" };
  draft.groups.b = { open: false, places: "" };
  assert.deepEqual(changesOf(saved, draft), {
    game: { kind: "FUN", entry_fee_amount: 0, entries_close_at: "2026-12-25" },
    groups: { a: { max_participants: null }, b: { registration_open: false } },
  });
});

test("a last date in the middle of a day becomes the whole day when saved", () => {
  const early = { ...saved, entries_close_at: "2026-12-31T01:22:00+05:30" };
  assert.deepEqual((changesOf(early, toDraft(early)) as GameChanges).game, {
    entries_close_at: "2026-12-31",
  });
});

test("wrong numbers are named before anything is sent", () => {
  assert.equal(changesOf(saved, { ...toDraft(saved), fee: "-5" }), "fee");
  assert.equal(changesOf(saved, { ...toDraft(saved), fee: "" }), "fee");
  const draft = toDraft(saved);
  draft.groups.a.places = "0";
  assert.equal(changesOf(saved, draft), "places");
});
