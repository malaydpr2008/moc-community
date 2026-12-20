import assert from "node:assert/strict";
import { test } from "node:test";

import { medalCounts, winnersHref } from "./winners.ts";

test("the winners address keeps only the filters that are set", () => {
  assert.equal(winnersHref({ year: null, activity: "", group: "" }), "/winners");
  assert.equal(winnersHref({ year: 2027, activity: "chess", group: "" }), "/winners?year=2027&activity=chess");
  assert.equal(winnersHref({ year: null, activity: "", group: "under-16" }), "/winners?group=under-16");
});

test("medal counts", () => {
  assert.deepEqual(medalCounts([1, 3, 3, 2, 1]), { gold: 2, silver: 1, bronze: 2 });
  assert.deepEqual(medalCounts([]), { gold: 0, silver: 0, bronze: 0 });
});
