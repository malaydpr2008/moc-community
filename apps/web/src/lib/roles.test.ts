import assert from "node:assert/strict";
import { test } from "node:test";

import { canBeLimitedToEvent, manageScope } from "./roles.ts";

test("site-wide managers run every event", () => {
  assert.deepEqual(manageScope([{ role: "ORGANIZER" }]), { all: true, eventIds: [] });
  assert.deepEqual(manageScope([{ role: "ADMIN", scope_festival_id: null }, { role: "ORGANIZER", scope_festival_id: "e1" }]), {
    all: true,
    eventIds: [],
  });
});

test("event-only organizers run their events", () => {
  assert.deepEqual(
    manageScope([
      { role: "ORGANIZER", scope_festival_id: "e1" },
      { role: "ORGANIZER", scope_festival_id: "e1" },
      { role: "ORGANIZER", scope_festival_id: "e2", scope_module_id: "m1" },
      { role: "SCORER" },
      { role: "EDITOR" },
    ]),
    { all: false, eventIds: ["e1"] },
  );
  assert.deepEqual(manageScope(undefined), { all: false, eventIds: [] });
});

test("only some roles can be limited to one event", () => {
  assert.equal(canBeLimitedToEvent("ORGANIZER"), true);
  assert.equal(canBeLimitedToEvent("EDITOR"), true);
  assert.equal(canBeLimitedToEvent("MEMBER_MANAGER"), false);
  assert.equal(canBeLimitedToEvent("ADMIN"), false);
});
