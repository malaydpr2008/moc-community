import assert from "node:assert/strict";
import { test } from "node:test";

import { inLang, rupees } from "./document-lang.ts";

test("a text written in one language still shows in the other", () => {
  assert.equal(inLang("hi", "Name", ""), "Name");
  assert.equal(inLang("both", "Same", "Same"), "Same");
  assert.equal(inLang("both", "Total", "कुल"), "कुल / Total");
});

test("amounts are whole rupees", () => {
  assert.equal(rupees(1100), "₹1,100");
  assert.equal(rupees(-5), "₹0");
});
