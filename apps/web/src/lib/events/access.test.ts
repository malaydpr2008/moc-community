import assert from "node:assert/strict";
import { test } from "node:test";

import { asksFirst, canSwitch, replaced, RIGHT_GROUPS, shownGroups } from "./access.ts";

const ALL = RIGHT_GROUPS.flatMap((g) => [...g.rights]);
const held = (right: string, lasting = false) => ({ right, lasting });

test("only the whole site asks once more, and only when they are given", () => {
  assert.deepEqual(ALL.filter((r) => asksFirst(r, true)), ["ADMIN"]);
  assert.equal(ALL.some((r) => asksFirst(r, false)), false);
});

test("an event admin sees only the jobs of volunteers", () => {
  const may = ["JOURNALIST", "MATCH_STARTER", "STAGE"];
  assert.deepEqual(shownGroups(may), [{ name: "small", rights: ["MATCH_STARTER", "STAGE", "JOURNALIST"] }]);
  assert.deepEqual(shownGroups(ALL).map((g) => g.name), ["event", "small", "site"]);
});

test("nobody takes the site from themselves, and what the owner gave for always is theirs", () => {
  assert.equal(canSwitch(true, held("ADMIN", true), true), false);
  assert.equal(canSwitch(true, undefined, false), false);
  assert.equal(canSwitch(false, held("ADMIN", true), true), true);
  assert.equal(canSwitch(false, held("STAGE", true), false), false);
  assert.equal(canSwitch(false, held("STAGE", true), true), true);
  assert.equal(canSwitch(false, undefined, false), true);
});

test("a changed person takes their place in the list", () => {
  const list = [{ id: "a", n: 1 }, { id: "b", n: 1 }];
  assert.deepEqual(replaced(list, { id: "b", n: 2 }), [{ id: "a", n: 1 }, { id: "b", n: 2 }]);
});
