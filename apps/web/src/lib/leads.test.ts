import assert from "node:assert/strict";
import { test } from "node:test";

import { choosesPhotos, isJournalist, leadsEvent } from "./leads.ts";

const has = (role: string, scope: string | null = null) => ({ profile: { roles: [{ role, scope_festival_id: scope }] } });

test("site admins and event admins run an event, scorers do not", () => {
  assert.equal(leadsEvent({ is_global_admin: true, profile: null }, "f"), true);
  assert.equal(leadsEvent(has("EVENT_ADMIN", "f"), "f"), true);
  assert.equal(leadsEvent(has("EVENT_ADMIN", "other"), "f"), false);
  assert.equal(leadsEvent(has("MATCH_SCORER"), "f"), false);
  assert.equal(leadsEvent({ profile: null }, "f"), false);
});

test("admins and journalists of the event choose the photos of its front page", () => {
  assert.equal(choosesPhotos({ is_global_admin: true, profile: null }, "f"), true);
  assert.equal(choosesPhotos(has("EVENT_ADMIN", "f"), "f"), true);
  assert.equal(choosesPhotos(has("JOURNALIST", "f"), "f"), true);
  assert.equal(choosesPhotos(has("TRUSTED_WRITER"), "f"), true);
  assert.equal(choosesPhotos(has("JOURNALIST", "other"), "f"), false);
  assert.equal(choosesPhotos(has("MATCH_SCORER", "f"), "f"), false);
  assert.equal(choosesPhotos({ profile: null }, "f"), false);
});

test("a journalist is one for their own event, and an admin is not one by that", () => {
  assert.equal(isJournalist(has("JOURNALIST", "f"), "f"), true);
  assert.equal(isJournalist(has("TRUSTED_WRITER"), "f"), true);
  assert.equal(isJournalist(has("JOURNALIST", "other"), "f"), false);
  assert.equal(isJournalist({ is_global_admin: true, ...has("ADMIN") }, "f"), false);
});
