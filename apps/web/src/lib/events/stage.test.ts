import assert from "node:assert/strict";
import { test } from "node:test";

import type { StageEntry } from "@moc-community/api-client";

import { isStageGroup, stageHref, stageLists, stageProblem } from "./stage.ts";

const entry = (id: string, state: StageEntry["state"], more: Partial<StageEntry> = {}): StageEntry => ({
  id,
  name: id,
  name_hi: "",
  village_unit: "",
  village_unit_hi: "",
  title: "",
  state,
  ...more,
});

test("the list has who is on stage, who still comes and who is done", () => {
  const all = [entry("Asha", "DONE"), entry("Bela", "LIVE"), entry("Chand", "WAITING"), entry("Dev", "WAITING")];
  const lists = stageLists(all);
  assert.equal(lists.live?.id, "Bela");
  assert.deepEqual(lists.waiting.map((e) => e.id), ["Chand", "Dev"]);
  assert.deepEqual(lists.done.map((e) => e.id), ["Asha"]);
  assert.equal(stageLists([]).live, null);
});

test("a name, a village or the title finds somebody, and who is on stage stays", () => {
  const all = [
    entry("Asha", "WAITING", { village_unit: "Rampur" }),
    entry("Chand", "WAITING", { name_hi: "चंद", title: "Evening song" }),
    entry("Bela", "LIVE"),
  ];
  const found = (text: string) => stageLists(all, text).waiting.map((e) => e.id);
  assert.deepEqual(found("ramp"), ["Asha"]);
  assert.deepEqual(found("चंद"), ["Chand"]);
  assert.deepEqual(found("evening"), ["Chand"]);
  assert.deepEqual(found("nobody"), []);
  assert.equal(stageLists(all, "nobody").live?.id, "Bela");
});

test("every refusal has its own sentence", () => {
  assert.equal(stageProblem(0, undefined), "offline");
  assert.equal(stageProblem(403, "not_yet"), "not_yet");
  assert.equal(stageProblem(403, "something"), "forbidden");
  assert.equal(stageProblem(409, "programme_over"), "programme_over");
  assert.equal(stageProblem(404, "entry_gone"), "entry_gone");
  assert.equal(stageProblem(404, "not_found"), "not_found");
  assert.equal(stageProblem(500, undefined), "failed");
  assert.equal(stageHref("fair", "g1"), "/work/events/fair/stage/g1");
});

test("a group that ends with three places is no stage programme", () => {
  assert.equal(isStageGroup("PARTICIPATION", "KNOCKOUT"), true);
  assert.equal(isStageGroup("JUDGE_RUBRIC", undefined), true);
  assert.equal(isStageGroup("PARTICIPATION", "DIRECT_PODIUM"), false);
  assert.equal(isStageGroup("RALLY_POINT", "KNOCKOUT"), false);
  assert.equal(isStageGroup(undefined, undefined), false);
});
