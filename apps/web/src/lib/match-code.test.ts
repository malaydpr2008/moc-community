import assert from "node:assert/strict";
import { test } from "node:test";

import { askAgainIn, codeUrl, qrPath, wantedBefore } from "./match-code.ts";

const ID = "0b8f3c1e-7f7d-4a55-9d0e-2f4b1a6c9e11";

test("the address keeps the language", () => {
  assert.equal(codeUrl("https://a.example", "en", ID), `https://a.example/score/${ID}`);
  assert.equal(codeUrl("https://a.example", "hi", ID), `https://a.example/hi/score/${ID}`);
});

test("the picture has a white edge of four and the corner marks", () => {
  const { size, path } = qrPath(codeUrl("https://a.example", "en", ID));
  assert.equal((size - 8 - 17) % 4, 0);
  assert.ok(path.startsWith("M4 4h1"));
  assert.equal(/M[0-3] |M\d+ [0-3]h/.test(path), false);
});

test("a tap before sign-in counts for an hour", () => {
  assert.equal(wantedBefore("1000", 2000), true);
  assert.equal(wantedBefore("1000", 1000 + 3_600_000), false);
  assert.equal(wantedBefore("5000", 1000), false);
  for (const bad of [null, "", "x"]) assert.equal(wantedBefore(bad, 1000), false);
});

test("only somebody who waits asks again", () => {
  assert.equal(askAgainIn("ASKED", false), 3_000);
  assert.equal(askAgainIn("YOURS", false), 8_000);
  assert.equal(askAgainIn("YOURS", true), null);
  assert.equal(askAgainIn("FREE", false), null);
  assert.equal(askAgainIn("TAKEN", true), null);
});
