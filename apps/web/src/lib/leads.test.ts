import assert from "node:assert/strict";
import { test } from "node:test";

import { leadsEvent } from "./leads.ts";

const has = (role: string, scope: string | null = null) => ({ profile: { roles: [{ role, scope_festival_id: scope }] } });

test("the owner, organizers and event admins run an event, scorers do not", () => {
  assert.equal(leadsEvent({ is_global_admin: true, profile: null }, "f"), true);
  assert.equal(leadsEvent(has("EVENT_ADMIN", "f"), "f"), true);
  assert.equal(leadsEvent(has("EVENT_ADMIN", "other"), "f"), false);
  assert.equal(leadsEvent(has("ORGANIZER"), "f"), true);
  assert.equal(leadsEvent(has("MATCH_SCORER"), "f"), false);
  assert.equal(leadsEvent({ profile: null }, "f"), false);
});
