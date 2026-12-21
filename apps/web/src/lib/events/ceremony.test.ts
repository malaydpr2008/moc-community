import assert from "node:assert/strict";
import test from "node:test";

import { ceremonyPlace, sortForCeremony } from "./ceremony.ts";

test("people without a ceremony order come after those with one", () => {
  const people = [
    { reference_code: "NOM-B", ceremony_order: 0 },
    { reference_code: "NOM-D", ceremony_order: 2 },
    { reference_code: "NOM-A", ceremony_order: null },
    { reference_code: "NOM-C", ceremony_order: 1 },
  ];
  assert.deepEqual(
    sortForCeremony(people).map((p) => p.reference_code),
    ["NOM-C", "NOM-D", "NOM-A", "NOM-B"],
  );
  assert.equal(people[0].reference_code, "NOM-B", "the given list is not changed");
});

test("an order of 0 is shown as not set", () => {
  assert.equal(ceremonyPlace(0), null);
  assert.equal(ceremonyPlace(undefined), null);
  assert.equal(ceremonyPlace(3), 3);
});
