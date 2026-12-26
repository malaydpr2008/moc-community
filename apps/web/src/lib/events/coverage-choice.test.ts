import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";

import { CHOICES, choiceOf, fieldsOf, goesOn, isFront, outlookOf } from "./coverage-choice.ts";

const PHASES = ["before", "during", "after"] as const;
const event = (phase: string, start_date: string | null = "2027-01-02", end_date: string | null = "2027-01-03") => ({ phase, start_date, end_date });

test("a choice comes back from the server as it was saved", () => {
  for (const choice of CHOICES) assert.equal(choiceOf(fieldsOf(choice)), choice);
  // An answer from before the choices, and the switch of an older page.
  assert.equal(choiceOf({}), "auto");
  assert.equal(choiceOf({ coverage_front_page: false, coverage_always: true }), "hide");
});

test("by itself the coverage is the front page on event days only, and a choice counts on every day", () => {
  const seen = (choice: (typeof CHOICES)[number]) => PHASES.map((phase) => isFront(choice, phase));
  assert.deepEqual(seen("auto"), [false, true, false]);
  assert.deepEqual(seen("show"), [true, true, true]);
  assert.deepEqual(seen("hide"), [false, false, false]);
});

test("below a match the event goes on after its end too, unless somebody hides it", () => {
  const seen = (choice: (typeof CHOICES)[number]) => PHASES.map((phase) => goesOn(choice, phase));
  assert.deepEqual(seen("auto"), [false, true, true]);
  assert.deepEqual(seen("show"), [true, true, true]);
  assert.deepEqual(seen("hide"), [false, false, false]);
});

test("the settings page says what visitors see now and what comes by itself", () => {
  assert.deepEqual(outlookOf("auto", event("before")), { sees: "old", next: "comes", day: "2027-01-02" });
  // The last evening goes on until 4 in the morning.
  assert.deepEqual(outlookOf("auto", event("during")), { sees: "coverage", next: "goes", day: "2027-01-04" });
  assert.deepEqual(outlookOf("auto", event("during", "2026-12-31", null)), { sees: "coverage", next: "goes", day: "2027-01-01" });
  assert.deepEqual(outlookOf("auto", event("after")), { sees: "old", next: "later", day: "" });
  assert.deepEqual(outlookOf("auto", event("undated", null, null)), { sees: "old", next: "undated", day: "" });
  for (const phase of [...PHASES, "undated"]) {
    assert.deepEqual(outlookOf("show", event(phase)), { sees: "coverage", next: "stays", day: "" });
    assert.deepEqual(outlookOf("hide", event(phase)), { sees: "old", next: "stays", day: "" });
  }
  for (const choice of CHOICES) assert.deepEqual(outlookOf(choice, null), { sees: "noEvent", next: "waits", day: "" });
});

test("the address that renews the pages is not taken for a page in a language", () => {
  const src = new URL("../../", import.meta.url);
  const [, matcher = ""] = /matcher: \[("[^\n]+")\]/.exec(readFileSync(new URL("middleware.ts", src), "utf8")) ?? [];
  const isPage = (path: string) => new RegExp(`^${JSON.parse(matcher) as string}$`).test(path);
  const [, path = ""] = /apiFetch<null>\("([^"]+)"/.exec(readFileSync(new URL("lib/events/front-page-api.ts", src), "utf8")) ?? [];
  assert.ok(existsSync(new URL(`app${path}/route.ts`, src)), path);
  assert.equal(isPage(path), false);
  for (const page of ["/", "/hi", "/events", "/work/settings/front-page"]) assert.equal(isPage(page), true, page);
});
