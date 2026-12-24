import assert from "node:assert/strict";
import { test } from "node:test";

import { seenValues, withCurrent } from "./seen.ts";

test("a save carries only the shown values of the fields it changes", () => {
  const shown = { id: "m1", notes: "", score_payload: { a: 1 }, phone: "secret" };
  assert.deepEqual(seenValues({ notes: "x", score_payload: {}, override_not_live: true }, shown), {
    notes: "",
    score_payload: { a: 1 },
  });
});

test("a field the page never had is left out, and an empty one is not", () => {
  assert.deepEqual(seenValues({ a: 1, b: 2, c: 3 }, { a: null, b: undefined }), { a: null });
});

test("something new has nothing behind it, or says that nothing was there", () => {
  assert.deepEqual(seenValues({ full_name: "A" }, null), {});
  assert.deepEqual(seenValues({ players: ["p"] }, null, true), { players: null });
});

test("after a refusal the phone shows what counts on the server", () => {
  const before = { id: "mine", score_payload: { a: 1 }, side_a_name: "A", version: 3 };
  assert.deepEqual(withCurrent(before, { score_payload: { a: 2 } }, { id: "theirs", version: 5 }), {
    id: "theirs",
    score_payload: { a: 2 },
    side_a_name: "A",
    version: 5,
  });
  assert.deepEqual(withCurrent({ category_id: "c" }, null, { id: "c" }), { category_id: "c" });
});
