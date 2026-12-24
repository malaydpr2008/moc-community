import assert from "node:assert/strict";
import { test } from "node:test";

import { commonListBlocks, doubledLists, isCommonList, type GameList } from "./game-lists.ts";

const list = (id: string, entry_type: string, more: Partial<GameList> = {}): GameList => ({ id, entry_type, ...more });

test("a list for everybody has no gender, age or group", () => {
  assert.ok(isCommonList(list("a", "SOLO")));
  assert.ok(isCommonList(list("a", "SOLO", { module_signature: "age:open|format:singles" })));
  assert.ok(!isCommonList(list("a", "SOLO", { gender_filter: "MALE" })));
  assert.ok(!isCommonList(list("a", "SOLO", { age_max: 17 })));
  assert.ok(!isCommonList(list("a", "DOUBLES", { module_signature: "age:open|format:doubles|group:mix" })));
});

test("only a common list beside special ones of the same kind is doubled", () => {
  const men = list("men", "SOLO", { gender_filter: "MALE" });
  const mixed = list("mixed", "DOUBLES", { module_signature: "format:doubles|group:mix" });
  const open = list("open", "SOLO");
  const duet = list("duet", "DOUBLES");
  const team = list("team", "TEAM");
  assert.deepEqual(doubledLists([open, duet, team, men, mixed]).map((l) => l.id), ["open", "duet"]);
  assert.deepEqual(doubledLists([men, mixed]), []);
  assert.deepEqual(doubledLists([open, team]), []);
});

test("one common list uses the kind of entry of the game", () => {
  const block = (id: string, dimension: string, entry_type = "", is_default_neutral = false) => ({ id, dimension, entry_type, is_default_neutral });
  const blocks = [block("s", "FORMAT", "SOLO"), block("t", "FORMAT", "TEAM"), block("o", "AGE_TIER", "", true), block("m", "GROUP")];
  assert.deepEqual(commonListBlocks(blocks, "TEAM"), { formatId: "t", ageTierId: "o" });
  assert.equal(commonListBlocks(blocks, "DOUBLES"), null);
});
