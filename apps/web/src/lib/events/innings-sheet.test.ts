import assert from "node:assert/strict";
import test from "node:test";

import { inningsGameSettings, inningsLines, inningsSheetSize } from "./innings-sheet.ts";

test("the sheet of an innings follows the overs and the size of a side", () => {
  for (const overs of [6, 8, 10, 20]) assert.deepEqual(inningsSheetSize(overs, 11), { battingRows: 11, bowlingRows: 5 });
  // A short side has fewer batting rows; nonsense falls back to the defaults.
  assert.equal(inningsSheetSize(6, 8).battingRows, 8);
  assert.deepEqual(inningsSheetSize("x", null), inningsSheetSize(10, 11));
});

test("an innings of up to 20 overs stays on one page, with lines as high as fit", () => {
  const lines = (overs: number, playing: number, inBoth: boolean) => inningsLines(overs, inningsSheetSize(overs, playing), inBoth);
  const high = { over: 28, player: 24, close: false };
  assert.deepEqual(lines(10, 11, false), high);
  assert.deepEqual(lines(10, 11, true), high);
  assert.deepEqual(lines(15, 11, false), { over: 24, player: 24, close: false });
  assert.deepEqual(lines(12, 11, true), { over: 20, player: 24, close: false });
  assert.deepEqual(lines(20, 11, false), { over: 20, player: 20, close: true });
  assert.deepEqual(lines(20, 11, true), { over: 18, player: 20, close: true });
  // Two pages in any case: then the lines need not be low.
  assert.deepEqual(lines(50, 11, false), high);
});

test("the settings of the game, or ten overs with eleven players", () => {
  assert.deepEqual(inningsGameSettings({ overs_per_side: 8, players_per_team: 9 }), { overs: 8, playing: 9 });
  assert.deepEqual(inningsGameSettings(undefined), { overs: 10, playing: 11 });
});
