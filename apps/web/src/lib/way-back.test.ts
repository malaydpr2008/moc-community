import assert from "node:assert/strict";
import { test } from "node:test";

import { cameFromMany, scrollNow, walked } from "./way-back.ts";

test("the way back is the page before, and going back takes it away", () => {
  const there = ["/", "/events/fair/schedule", "/events/fair/matches/1"].reduce<string[]>(walked, []);
  assert.equal(there.at(-2), "/events/fair/schedule");
  assert.deepEqual(walked(there, "/events/fair/schedule"), ["/", "/events/fair/schedule"]);
  assert.deepEqual(walked(there, "/events/fair/matches/1"), there);
});

test("the list does not grow without end", () => {
  let trail: string[] = [];
  for (let i = 0; i < 100; i += 1) trail = walked(trail, `/p${i}`);
  assert.equal(trail.length, 30);
  assert.equal(trail.at(-1), "/p99");
});

test("only pages about one thing go back to where one came from", () => {
  assert.equal(cameFromMany("/events/fair/matches/1"), true);
  assert.equal(cameFromMany("/events/fair/activities/net"), true);
  assert.equal(cameFromMany("/events/fair/photos/1"), true);
  assert.equal(cameFromMany("/events/fair/winners/1"), true);
  for (const path of ["/", "/events/fair/winners", "/events/fair/photos", "/events/fair/schedule", "/events/fair/digitize/status", "/work/events/fair"]) assert.equal(cameFromMany(path), false);
});

test("the old place in a list waits until the list is there", () => {
  assert.equal(scrollNow(1500, 200, false), null);
  assert.equal(scrollNow(1500, 1800, false), 1500);
  assert.equal(scrollNow(1500, 900, true), 900);
});
