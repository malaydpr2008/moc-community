import assert from "node:assert/strict";
import { test } from "node:test";

import {
  canSeeGroup,
  controlsFor,
  forApproveAll,
  halfDays,
  keepTask,
  keptTask,
  switchState,
  taskState,
  mayScore,
  toggled,
  withControl,
} from "./volunteers.ts";

test("half days follow the days of the event", () => {
  const list = halfDays("2027-01-02", 2, "en");
  assert.deepEqual(list.map((h) => h.key), ["1M", "1A", "2M", "2A"]);
  assert.deepEqual(list.map((h) => h.day), ["Sat", "Sat", "Sun", "Sun"]);
  assert.deepEqual(halfDays(null, 2, "en"), []);
  assert.equal(new Set(halfDays("2027-01-02", 9, "hi").map((h) => h.day)).size, 9);
});

test("a tap chooses, a second tap takes back", () => {
  assert.deepEqual(toggled(["A"], "B"), ["A", "B"]);
  assert.deepEqual(toggled(["A", "B"], "A"), ["B"]);
});

test("each task says how it stands", () => {
  const mine = { status: "WAITING", tasks: ["SCORER", "STAGE"], approved_tasks: ["SCORER"] };
  assert.equal(taskState("SCORER", mine), "approved");
  assert.equal(taskState("STAGE", mine), "asked");
  assert.equal(taskState("HELP", mine), "free");
  assert.equal(taskState("STAGE", { ...mine, status: "APPROVED" }), "notNeeded");
});

test("approve all leaves out people under 18 and people already answered", () => {
  const people = [
    { id: 1, status: "WAITING", under_18: false },
    { id: 2, status: "WAITING", under_18: true },
    { id: 3, status: "DECLINED", under_18: false },
  ];
  assert.deepEqual(forApproveAll(people).map((p) => p.id), [1]);
});

test("a task tapped before signing in is kept for an hour", () => {
  const kept = keepTask("MEDIA", 1_000);
  assert.equal(keptTask(kept, 2_000), "MEDIA");
  assert.equal(keptTask(kept, 1_000 + 60 * 60 * 1000), null);
  assert.equal(keptTask("COOK|1000", 2_000), null);
  assert.equal(keptTask(null, 2_000), null);
});

test("the group is for approved adults, also while a new task waits", () => {
  const person = { status: "APPROVED", approved_tasks: ["HELP"], under_18: false };
  assert.equal(canSeeGroup(person), true);
  assert.equal(canSeeGroup({ ...person, status: "WAITING" }), true);
  assert.equal(canSeeGroup({ ...person, status: "WAITING", approved_tasks: [] }), false);
  assert.equal(canSeeGroup({ ...person, status: "DECLINED" }), false);
  assert.equal(canSeeGroup({ ...person, under_18: true }), false);
});

test("the offered work suggests the switches", () => {
  assert.deepEqual(controlsFor(["STAGE", "SCORER", "MEDIA"]), ["JOURNALIST", "STAGE"]);
  assert.deepEqual(controlsFor(["PLACE"]), ["MATCH_STARTER"]);
  assert.deepEqual(controlsFor(["SCORER", "HELP"]), []);
});

test("posting news at once needs writing news", () => {
  assert.deepEqual(withControl([], "TRUSTED_WRITER", true), ["JOURNALIST", "TRUSTED_WRITER"]);
  assert.deepEqual(withControl(["JOURNALIST", "TRUSTED_WRITER", "STAGE"], "JOURNALIST", false), ["STAGE"]);
  assert.deepEqual(withControl(["JOURNALIST", "TRUSTED_WRITER"], "TRUSTED_WRITER", false), ["JOURNALIST"]);
});

test("only the owner moves the trusted switches and what stays for later events", () => {
  const person = { controls: [] as { control: string; lasting: boolean }[] };
  assert.equal(switchState("TRUSTED_WRITER", person, true), "open");
  assert.equal(switchState("TRUSTED_WRITER", person, false), "hidden");
  assert.equal(switchState("JOURNALIST", person, false), "open");
  const given = { ...person, controls: [{ control: "JOURNALIST", lasting: false }, { control: "TRUSTED_WRITER", lasting: false }] };
  assert.equal(switchState("TRUSTED_WRITER", given, false), "locked");
  assert.equal(switchState("JOURNALIST", given, false), "locked");
  const lasting = { ...person, controls: [{ control: "STAGE", lasting: true }] };
  assert.equal(switchState("STAGE", lasting, false), "locked");
  assert.equal(switchState("STAGE", lasting, true), "open");
});

test("matches can be chosen by who is approved for scoring or waits for the answer", () => {
  const mine = { status: "WAITING", tasks: ["SCORER"], approved_tasks: [] };
  assert.equal(mayScore(mine), true);
  assert.equal(mayScore({ ...mine, tasks: ["HELP"] }), false);
  assert.equal(mayScore({ ...mine, status: "DECLINED", approved_tasks: ["SCORER"] }), false);
  assert.equal(mayScore({ ...mine, status: "APPROVED", tasks: ["SCORER", "HELP"], approved_tasks: ["HELP"] }), false);
  assert.equal(mayScore({ ...mine, status: "APPROVED", approved_tasks: ["SCORER"] }), true);
});
