import assert from "node:assert/strict";
import { test } from "node:test";

import { savedKeysToDrop } from "./saved-copies.ts";

test("everything goes except what has an unsent change", () => {
  assert.deepEqual(savedKeysToDrop(["a1", "b2", "m3:r4"], new Set(["b2", "m3"])), ["a1"]);
  assert.deepEqual(savedKeysToDrop(["a1"], new Set()), ["a1"]);
  assert.deepEqual(savedKeysToDrop(["a1"], new Set([""])), ["a1"]);
});
