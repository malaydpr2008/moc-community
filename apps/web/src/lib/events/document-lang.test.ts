import assert from "node:assert/strict";
import { test } from "node:test";

import { inLang } from "./document-lang.ts";

test("a text written in one language still shows in the other", () => {
  assert.equal(inLang("hi", "Name", ""), "Name");
  assert.equal(inLang("both", "Same", "Same"), "Same");
  assert.equal(inLang("both", "Total", "कुल"), "कुल / Total");
});
