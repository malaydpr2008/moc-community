import assert from "node:assert/strict";
import { test } from "node:test";

import { reasonsBySheetRow, rowsToHold } from "./import-held.ts";

const row = (
  row_key: string,
  person_key: string,
  registration_action: string,
  warnings: string[] = [],
  problems: string[] = [],
) => ({
  row_key,
  person_key,
  registration_action,
  warnings: warnings.map((code) => ({ code })),
  problems: problems.map((code) => ({ code })),
});

test("all new rows of a person over the limit wait, also those before the warning", () => {
  const held = rowsToHold([
    row("1", "a", "new"),
    row("2", "a", "looking_for_partner"),
    row("3", "a", "new", ["cap_exceeded"]),
    row("4", "b", "new"),
    row("5", "a", "same"),
  ]);
  assert.deepEqual([...held], [["1", "limit"], ["2", "limit"], ["3", "limit"]]);
});

test("rows with a problem or the wrong gender wait; other warnings do not hold a row", () => {
  const held = rowsToHold([
    row("1", "", "problem", [], ["missing_name"]),
    row("2", "b", "new", ["eligibility_gender"]),
    row("3", "c", "new", ["eligibility_age", "maybe_same_person"]),
    row("4", "", "new"),
  ]);
  assert.deepEqual([...held], [["1", "problem"], ["2", "gender"]]);
});

test("rows without a person are never joined together as one person", () => {
  const held = rowsToHold([row("1", "", "new", ["cap_exceeded"]), row("2", "", "new")]);
  assert.deepEqual([...held.keys()], ["1"]);
});

test("one sheet row with several entries gets each reason once", () => {
  assert.deepEqual(
    reasonsBySheetRow([
      { sourceRow: 4, text: "Too many" },
      { sourceRow: 4, text: "Too many" },
      { sourceRow: 4, text: "Wrong group" },
      { sourceRow: 9, text: "No name" },
    ]),
    { "4": "Too many; Wrong group", "9": "No name" },
  );
});
