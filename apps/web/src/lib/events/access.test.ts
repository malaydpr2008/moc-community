import assert from "node:assert/strict";
import { test } from "node:test";

import { asksFirst, canSwitch, gamesOf, replaced, RIGHT_GROUPS, shownGroups } from "./access.ts";

const ALL = RIGHT_GROUPS.flatMap((g) => [...g.rights]);
const held = (right: string, lasting = false, games: string[] = []) => ({ right, lasting, games });

test("only large rights ask once more, and only when they are given", () => {
  assert.deepEqual(ALL.filter((r) => asksFirst(r, true)), ["MEMBER_MANAGER", "ADMIN"]);
  assert.equal(ALL.some((r) => asksFirst(r, false)), false);
});

test("an event admin sees only the jobs of volunteers", () => {
  const may = ["JOURNALIST", "MATCH_STARTER", "STAGE", "JUDGE"];
  assert.deepEqual(shownGroups(may, 2), [{ name: "small", rights: ["MATCH_STARTER", "STAGE", "JOURNALIST", "JUDGE"] }]);
  assert.deepEqual(shownGroups(may, 0)[0].rights, ["MATCH_STARTER", "STAGE", "JOURNALIST"]);
  assert.deepEqual(shownGroups(ALL, 1).map((g) => g.name), ["event", "small", "site"]);
});

test("nobody takes the site from themselves, and what the owner gave for always is theirs", () => {
  assert.equal(canSwitch("ADMIN", true, held("ADMIN", true), true), false);
  assert.equal(canSwitch("STAGE", true, undefined, false), false);
  assert.equal(canSwitch("ADMIN", false, held("ADMIN", true), true), true);
  assert.equal(canSwitch("STAGE", false, held("STAGE", true), false), false);
  assert.equal(canSwitch("STAGE", false, held("STAGE", true), true), true);
  assert.equal(canSwitch("JUDGE", false, held("JUDGE", true), true), false);
  assert.equal(canSwitch("STAGE", false, undefined, false), true);
});

test("a judge of the whole event has every game that is judged", () => {
  assert.deepEqual(gamesOf(undefined, ["a", "b"]), []);
  assert.deepEqual(gamesOf(held("JUDGE"), ["a", "b"]), ["a", "b"]);
  assert.deepEqual(gamesOf(held("JUDGE", false, ["b", "gone"]), ["a", "b"]), ["b"]);
});

test("a changed person takes their place in the list", () => {
  const list = [{ id: "a", n: 1 }, { id: "b", n: 1 }];
  assert.deepEqual(replaced(list, { id: "b", n: 2 }), [{ id: "a", n: 1 }, { id: "b", n: 2 }]);
});
