import assert from "node:assert/strict";
import { test } from "node:test";

import { bracketRounds, printSize } from "./bracket.ts";

const word = (n: number) => `Round ${n}`;

test("rounds in order, 3rd place last, names in the reader's language", () => {
  const matches = [
    {
      round_number: 2,
      round_label: "Final",
      round_label_hi: "फ़ाइनल",
      stage: "KNOCKOUT",
      bracket_position: 1,
    },
    {
      round_number: 1,
      round_label: "Semi-final",
      round_label_hi: "सेमीफ़ाइनल",
      bracket_position: 2,
    },
    {
      round_number: 1,
      round_label: "Semi-final",
      round_label_hi: "सेमीफ़ाइनल",
      bracket_position: 1,
    },
    {
      round_number: 2,
      round_label: "3rd place match",
      round_label_hi: "",
      stage: "THIRD",
      bracket_position: 2,
    },
  ];
  const hi = bracketRounds(matches, "hi", word);
  assert.deepEqual(
    hi.map((r) => [r.key, r.label, r.matches.length]),
    [
      ["r1", "सेमीफ़ाइनल", 2],
      ["r2", "फ़ाइनल", 1],
      ["third", "3rd place match", 1],
    ],
  );
  assert.deepEqual(
    hi[0].matches.map((m) => m.bracket_position),
    [1, 2],
  );
  assert.equal(
    bracketRounds([{ round_number: 3 }], "en", word)[0].label,
    "Round 3",
  );
});

test("print size by places", () => {
  assert.equal(printSize(8), "A4");
  assert.equal(printSize(16), "A3");
});
