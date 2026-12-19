import assert from "node:assert/strict";
import { test } from "node:test";

import { choose, existingGame } from "./work-pick.ts";

test("keeps the current choice, else the saved one, else the fallback", () => {
  assert.equal(choose(["a", "b"], "b", "a", "a"), "b");
  assert.equal(choose(["a", "b"], "", "b", "a"), "b");
  assert.equal(choose(["a", "b"], "gone", "also-gone", "a"), "a");
  assert.equal(choose([], "", "b", ""), "");
});

test("finds a game already made from a preset", () => {
  const games = [
    { id: "1", name: "Badminton", slug: "badminton" },
    { id: "2", name: "कैरम", slug: "carrom" },
    { id: "3", name: "Chess club", slug: "chess-club" },
  ];
  assert.equal(existingGame(games, "carrom", "Carrom")?.id, "2");
  assert.equal(existingGame(games, "badminton", "Badminton")?.id, "1");
  assert.equal(existingGame(games, "chess", "Chess")?.id, undefined);
  assert.equal(existingGame(games, "cricket", "Cricket"), undefined);
});
