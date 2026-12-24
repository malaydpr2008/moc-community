import assert from "node:assert/strict";
import { test } from "node:test";

import { matchButton, onlyScoresMatches, worksInControl } from "./roles.ts";

test("the button of a match offers only what this person may do", () => {
  const scorer = [{ role: "MATCH_SCORER", scope_item_id: "m1" }];
  assert.equal(matchButton([], true, "m1", "SCHEDULED"), "startOrResult");
  assert.equal(matchButton(scorer, false, "m1", "SCHEDULED"), "startOrResult");
  assert.equal(matchButton(scorer, false, "m1", "IN_PROGRESS"), "result");
  assert.equal(matchButton(scorer, false, "m2", "SCHEDULED"), null);
  assert.equal(matchButton([{ role: "JOURNALIST" }], false, "m1", "SCHEDULED"), null);
  assert.equal(matchButton([], true, "m1", "COMPLETED"), null);
});

test("who gets the way to Control", () => {
  const at = (role: string, event: string | null = null, game: string | null = null) =>
    worksInControl([{ role, scope_festival_id: event, scope_module_id: game }], false, "e1");
  assert.equal(worksInControl([], true, "e1"), true);
  assert.equal(at("EVENT_ADMIN", "e1"), true);
  assert.equal(at("EVENT_ADMIN", "e2"), false);
  assert.equal(at("MATCH_SCORER", "e1"), true);
  for (const role of ["MATCH_STARTER", "STAGE", "JOURNALIST", "TRUSTED_WRITER", "TEAM_MANAGER"]) assert.equal(at(role, "e1"), false);
  assert.equal(worksInControl([{ role: "EVENT_ADMIN", scope_festival_id: "e2" }], false, null), true);
});

test("whoever only scores matches needs no way to Control", () => {
  const match = { role: "MATCH_SCORER", scope_festival_id: "e1" };
  assert.equal(onlyScoresMatches([match, { role: "MEMBER" }]), true);
  assert.equal(onlyScoresMatches([match, { role: "JOURNALIST" }]), false);
  assert.equal(onlyScoresMatches([{ role: "MEMBER" }]), false);
  assert.equal(onlyScoresMatches(undefined), false);
});
