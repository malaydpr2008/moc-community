import assert from "node:assert/strict";
import { test } from "node:test";

import { asksFirst, canSwitch, replaced, RIGHT_GROUPS } from "./access.ts";

test("only large rights ask once more, and only when they are given", () => {
  const all = RIGHT_GROUPS.flatMap((g) => [...g.rights]);
  assert.deepEqual(all.filter((r) => asksFirst(r, true)), ["ORGANIZER", "MEMBER_MANAGER", "ADMIN"]);
  assert.equal(all.some((r) => asksFirst(r, false)), false);
});

test("nobody takes the site from themselves", () => {
  assert.equal(canSwitch("ADMIN", true), false);
  assert.equal(canSwitch("STAGE", true), false);
  assert.equal(canSwitch("ADMIN", false), true);
});

test("a changed person takes their place in the list", () => {
  const list = [{ id: "a", n: 1 }, { id: "b", n: 1 }];
  assert.deepEqual(replaced(list, { id: "b", n: 2 }), [{ id: "a", n: 1 }, { id: "b", n: 2 }]);
});
