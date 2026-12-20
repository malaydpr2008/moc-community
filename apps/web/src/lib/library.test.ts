import { test } from "node:test";
import assert from "node:assert/strict";

import { casualGames, divisionRule, kindFor, nameClash, readCasualList, saveCasualList } from "./library.ts";

const acts = [
  { id: "1", name: "Ludo", template_type: "GENERIC_SCORE", active: true, display_order: 20 },
  { id: "2", name: "Song", template_type: "JUDGE_RUBRIC", active: true, display_order: 5 },
  { id: "3", name: "Kho kho", template_type: "WIN_DRAW_LOSS", active: false, display_order: 1 },
  { id: "4", name: "Kabaddi", template_type: "SETS_POINTS", active: true, display_order: 10 },
] as never[];

test("casual games are active match games in library order", () => {
  assert.deepEqual(
    casualGames(acts).map((a: { name: string }) => a.name),
    ["Kabaddi", "Ludo"],
  );
});

test("same name only with another result style", () => {
  assert.equal(nameClash(acts, " ludo ", "GENERIC_SCORE"), true);
  assert.equal(nameClash(acts, "Ludo", "SETS_POINTS"), false);
  assert.equal(nameClash(acts, "Ludo", "GENERIC_SCORE", "1"), false);
});

test("who a group is for", () => {
  assert.deepEqual(divisionRule({ age_min: null, age_max: 11, gender: "" }), {
    age: "upTo",
    min: null,
    max: 11,
    gender: "",
  });
  assert.equal(divisionRule({ age_min: 35, age_max: null, gender: "FEMALE" }).age, "from");
  assert.equal(divisionRule({ age_min: 10, age_max: 14, gender: "" }).age, "between");
  assert.equal(divisionRule({ age_min: null, age_max: null, gender: "" }).age, "any");
});

test("result style gives the usual kind", () => {
  assert.equal(kindFor("JUDGE_RUBRIC"), "CULTURAL");
  assert.equal(kindFor("PARTICIPATION"), "OTHER");
  assert.equal(kindFor("SETS_POINTS"), "GAME");
});

test("the casual list is kept for offline use", () => {
  const box = new Map<string, string>();
  const store = { setItem: (k: string, v: string) => void box.set(k, v), getItem: (k: string) => box.get(k) ?? null };
  saveCasualList(acts, store);
  assert.equal(readCasualList(store).length, 4);
  assert.deepEqual(readCasualList({ getItem: () => "not json" }), []);
});
