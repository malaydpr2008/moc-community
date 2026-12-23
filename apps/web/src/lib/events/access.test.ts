import assert from "node:assert/strict";
import { test } from "node:test";

import { asksFirst, canSwitch, replaced, RIGHT_GROUPS, shownRights } from "./access.ts";

test("only large rights ask once more, and only when they are given", () => {
  const all = RIGHT_GROUPS.flatMap((g) => [...g.rights]);
  assert.deepEqual(all.filter((r) => asksFirst(r, true)), ["ORGANIZER", "MEMBER_MANAGER", "ADMIN"]);
  assert.equal(all.some((r) => asksFirst(r, false)), false);
});

test("starting matches is part of the event admin, and shown only to who has it", () => {
  const small = RIGHT_GROUPS[0].rights;
  assert.deepEqual(shownRights(small, () => false), ["JOURNALIST", "TRUSTED_WRITER", "STAGE"]);
  assert.equal(shownRights(small, (r) => r === "MATCH_STARTER").length, 4);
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
