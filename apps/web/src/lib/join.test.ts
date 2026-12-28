import assert from "node:assert/strict";
import { test } from "node:test";

import { missingFields, safePath, signInHref, welcomePath } from "./join.ts";

test("only what is missing is asked", () => {
  assert.deepEqual(missingFields({ full_name: "Asha Verma", email: "asha@example.test", phone: "+919800000001" }), []);
  assert.deepEqual(missingFields({ full_name: "Asha Verma", email: "asha@example.test", phone: "" }), ["phone"]);
  assert.deepEqual(missingFields({ full_name: "asha", email: "Asha@example.test", phone: null }), ["name", "phone"]);
  assert.deepEqual(missingFields({ full_name: "Asha Verma98", email: "asha.verma98@example.test", phone: "+919800000001" }), ["name"]);
  assert.deepEqual(missingFields({ full_name: "Asha Verma", email: "asha.verma@example.test", phone: "+919800000001" }), []);
  assert.deepEqual(missingFields({ full_name: " ", email: "", phone: "+919800000001" }), ["name"]);
});

test("a name they wrote themselves is not asked for again", () => {
  const asha = { full_name: "Asha", email: "asha@example.test", phone: "+919800000001" };
  assert.deepEqual(missingFields({ ...asha, name_given: false }), ["name"]);
  assert.deepEqual(missingFields({ ...asha, name_given: true }), []);
  assert.deepEqual(missingFields({ ...asha, full_name: " ", name_given: true }), ["name"]);
});

test("the way back stays on this site", () => {
  assert.equal(safePath("/hi/me?a=1"), "/hi/me?a=1");
  const away = ["https://bad.test", "//bad.test", "/\\bad.test", "/\t/bad.test", "/\n/bad.test", "\t//bad.test", "//:0"];
  for (const bad of [null, "", "me", ...away]) assert.equal(safePath(bad), "/", JSON.stringify(bad));
  assert.equal(safePath("//bad.test", "/hi"), "/hi");
});

test("Google opens at once and comes back to the short page", () => {
  const url = new URL(signInHref("google", welcomePath("/hi", "hi"), "hi"), "https://example.test");
  assert.equal(url.searchParams.get("with"), "google");
  assert.equal(url.searchParams.get("next"), "/hi/welcome?next=%2Fhi");
  assert.equal(url.searchParams.get("lang"), "hi");
});
