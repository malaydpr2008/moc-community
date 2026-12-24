import assert from "node:assert/strict";
import { test } from "node:test";

import { canBeLimitedToEvent, manageScope, matchButton, mayAnnounce, onlyScoresMatches, worksInControl } from "./roles.ts";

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
      { role: "JUDGE" },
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

test("the button of a match offers only what this person may do", () => {
  const scorer = [{ role: "MATCH_SCORER", scope_item_id: "m1" }];
  const starter = [{ role: "MATCH_STARTER", scope_festival_id: "e1" }];
  assert.equal(matchButton([], true, "m1", "SCHEDULED"), "startOrResult");
  assert.equal(matchButton(scorer, false, "m1", "SCHEDULED"), "startOrResult");
  assert.equal(matchButton(scorer, false, "m1", "IN_PROGRESS"), "result");
  assert.equal(matchButton(scorer, false, "m2", "SCHEDULED"), null);
  assert.equal(matchButton(starter, false, "m1", "SCHEDULED"), "start");
  assert.equal(matchButton(starter, false, "m1", "IN_PROGRESS"), null);
  assert.equal(matchButton([{ role: "STAGE" }], false, "m1", "SCHEDULED"), null);
  assert.equal(matchButton([], true, "m1", "COMPLETED"), null);
});

test("who gets the way to Control", () => {
  const at = (role: string, event: string | null = null, game: string | null = null) =>
    worksInControl([{ role, scope_festival_id: event, scope_module_id: game }], false, "e1");
  assert.equal(worksInControl([], true, "e1"), true);
  assert.equal(at("ORGANIZER"), true);
  assert.equal(at("ORGANIZER", "e2"), false);
  assert.equal(at("EVENT_ADMIN", "e1"), true);
  assert.equal(at("EVENT_ADMIN", "e2"), false);
  assert.equal(at("MATCH_STARTER", null, "g1"), true);
  assert.equal(at("STAGE"), true);
  for (const role of ["EDITOR", "JOURNALIST", "TRUSTED_WRITER", "JUDGE", "MEMBER_MANAGER", "TEAM_MANAGER"]) assert.equal(at(role, "e1"), false);
  assert.equal(worksInControl([{ role: "EVENT_ADMIN", scope_festival_id: "e2" }], false, null), true);
});

test("whoever only scores matches needs no way to Control", () => {
  const match = { role: "MATCH_SCORER", scope_festival_id: "e1" };
  assert.equal(onlyScoresMatches([match, { role: "MEMBER" }]), true);
  assert.equal(onlyScoresMatches([match, { role: "MATCH_STARTER" }]), false);
  assert.equal(onlyScoresMatches([{ role: "MEMBER" }]), false);
  assert.equal(onlyScoresMatches(undefined), false);
});

test("the scorer of one match does not announce it", () => {
  const match = { role: "MATCH_SCORER", scope_festival_id: "e1" };
  assert.equal(mayAnnounce([match, { role: "JOURNALIST" }], false), false);
  assert.equal(mayAnnounce([match, { role: "MATCH_STARTER" }], false), true);
  assert.equal(mayAnnounce([], true), true);
  assert.equal(mayAnnounce(undefined, false), false);
});
