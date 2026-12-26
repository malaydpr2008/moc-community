import assert from "node:assert/strict";
import { test } from "node:test";

import { AWAY_MS } from "./coverage.ts";
import { remembered } from "./remembered.ts";

test("a page is remembered for some minutes, each by itself", () => {
  const kept = remembered<string>();
  kept.set("front", "three cards", 0);
  kept.set("match-1", "one card", 1_000);
  assert.equal(kept.get("front", AWAY_MS - 1), "three cards");
  assert.equal(kept.get("match-1", 2_000), "one card");
  assert.equal(kept.get("match-2", 2_000), null);
  assert.equal(kept.get("front", AWAY_MS), null);
});

test("what is too old does not fill the phone", () => {
  const kept = remembered<string>();
  for (let i = 0; i < 50; i += 1) kept.set(`match-${i}`, "cards", i);
  assert.equal(kept.count(), 50);
  kept.set("front", "cards", AWAY_MS + 40);
  assert.equal(kept.count(), 10);
});
