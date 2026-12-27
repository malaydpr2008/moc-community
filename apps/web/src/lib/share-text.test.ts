import assert from "node:assert/strict";
import { test } from "node:test";

import { freshPath, shareMessage } from "./share-text.ts";

test("a shared message has the link on a line of its own", () => {
  assert.equal(shareMessage({ title: "Event", text: "2–3 January", url: "https://example.test/e" }), "Event — 2–3 January\nhttps://example.test/e");
  // The phone puts the link after the text by itself.
  assert.equal(shareMessage({ title: " Event ", text: "2–3 January" }), "Event — 2–3 January");
});

test("a repeated title leaves no gap", () => {
  assert.equal(shareMessage({ title: "Event", text: "Event", url: "https://example.test/e" }), "Event\nhttps://example.test/e");
  assert.equal(shareMessage({ title: "Event", text: " ", url: " " }), "Event");
});

test("a page of an event has a new address to send every minute", () => {
  const now = Date.parse("2027-01-02T10:00:30Z");
  const fresh = freshPath("/events/fair/matches/1", now);
  assert.match(fresh, /^\/events\/fair\/matches\/1\?v=[0-9a-z]+$/);
  assert.equal(freshPath("/events/fair/matches/1", now + 29_000), fresh);
  assert.notEqual(freshPath("/events/fair/matches/1", now + 30_000), fresh);
  assert.match(freshPath("/events/fair", now), /^\/events\/fair\?v=/);
  assert.match(freshPath("/events/fair/people/P-1?entry=2", now), /\?entry=2&v=[0-9a-z]+$/);
  for (const path of ["/", "/events", "/winners?year=2026", "/score/1"]) assert.equal(freshPath(path, now), path);
});
