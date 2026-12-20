import assert from "node:assert/strict";
import { test } from "node:test";

import { afterStep, clampStep, eventHref, limitValue } from "./event-helper.ts";

test("a draft opens the helper at its saved step; a set-up event opens its dashboard", () => {
  assert.equal(eventHref({ slug: "meet", setup_step: 3 }), "/work/events/meet/setup?step=3");
  assert.equal(eventHref({ slug: "meet", setup_step: 0 }), "/work/events/meet");
  assert.equal(eventHref({ slug: "meet" }), "/work/events/meet");
});

test("steps stay within 1 to 5, and the last one finishes", () => {
  assert.equal(clampStep("3"), 3);
  assert.equal(clampStep("9"), 1);
  assert.equal(clampStep(undefined), 1);
  assert.equal(afterStep(2), 3);
  assert.equal(afterStep(5), 0);
});

test("a group limit is a whole number above 0, else none", () => {
  assert.equal(limitValue("16"), 16);
  assert.equal(limitValue(""), null);
  assert.equal(limitValue("0"), null);
  assert.equal(limitValue("2.5"), null);
});
