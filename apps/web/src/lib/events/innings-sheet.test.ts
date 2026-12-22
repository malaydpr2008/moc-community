import assert from "node:assert/strict";
import test from "node:test";

import { inningsGameSettings, inningsSheetSize, onlyMatch, printableMatches, teamSheetLines } from "./innings-sheet.ts";

test("the scoresheet grid follows the overs: 6, 8 and 10 overs a side", () => {
  assert.deepEqual(inningsSheetSize(6, 11), { overRows: 6, battingRows: 11, bowlingRows: 5, overRowsPerPage: 6 });
  assert.deepEqual(inningsSheetSize(8, 11), { overRows: 8, battingRows: 11, bowlingRows: 5, overRowsPerPage: 8 });
  assert.deepEqual(inningsSheetSize(10, 11), { overRows: 10, battingRows: 11, bowlingRows: 5, overRowsPerPage: 10 });
  assert.equal(inningsSheetSize(20, 11).bowlingRows, 5);
  assert.equal(inningsSheetSize(20, 11).overRowsPerPage, 10);
  // A short side has fewer batting rows; nonsense falls back to the defaults.
  assert.equal(inningsSheetSize(6, 8).battingRows, 8);
  assert.deepEqual(inningsSheetSize("x", null), inningsSheetSize(10, 11));
});

test("a team sheet lists the squad, then blank lines up to the squad maximum", () => {
  assert.equal(teamSheetLines(4, 15, 11), 15);
  assert.equal(teamSheetLines(17, 15, 11), 17);
  assert.equal(teamSheetLines(0, null, 11), 15);
  assert.deepEqual(inningsGameSettings({ overs_per_side: 8, players_per_team: 9 }), { overs: 8, playing: 9 });
  assert.deepEqual(inningsGameSettings(undefined), { overs: 10, playing: 11 });
});

test("one match can be chosen to print, also when two groups both have a match 1", () => {
  const groups = [
    { id: "g1", matches: [{ match_number: 1 }, { match_number: 2, is_bye: true }] },
    { id: "g2", matches: [{ match_number: 1 }, { match_number: 3 }] },
  ];
  assert.deepEqual(printableMatches(groups).map((m) => m.key), ["g1:1", "g2:1", "g2:3"]);
  assert.deepEqual(onlyMatch(groups, "g2:1"), [{ id: "g2", matches: [{ match_number: 1 }] }]);
  assert.deepEqual(onlyMatch(groups, "g1:2"), []);
  assert.deepEqual(onlyMatch(groups, "gone:1"), []);
});
