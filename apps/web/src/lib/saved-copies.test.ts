import assert from "node:assert/strict";
import { test } from "node:test";

import { savedKeysToDrop, staysWhenLeaving } from "./saved-copies.ts";

test("everything goes except what has an unsent change", () => {
  assert.deepEqual(savedKeysToDrop(["a1", "b2", "m3:r4"], new Set(["b2", "m3"])), ["a1"]);
  assert.deepEqual(savedKeysToDrop(["a1"], new Set()), ["a1"]);
  assert.deepEqual(savedKeysToDrop(["a1"], new Set([""])), ["a1"]);
});

test("at sign-out only the state before a waiting change stays", () => {
  assert.equal(staysWhenLeaving("outbox_prev:1"), true);
  for (const key of ["last_pull_cursor", "own_entries:p1:cup", "control:cup", "news_write:cup", "participant_sheet_public:cup:*:*"]) {
    assert.equal(staysWhenLeaving(key), false, key);
  }
});
