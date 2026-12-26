import assert from "node:assert/strict";
import { test } from "node:test";

import type { FestivalList } from "@moc-community/api-client";

import { belowOf } from "./event-below.ts";

const event = {
  id: "1",
  slug: "fair",
  title: "Fair",
  title_hi: "मेला",
  venue: "Ground",
  venue_hi: "",
  start_date: "2027-01-02",
  end_date: "2027-01-03",
  is_published: true,
  description: "Long words that the page does not need",
} as unknown as FestivalList;
/** A time in the time zone of the community. */
const at = (day: string, time: string) => new Date(`${day}T${time}:00+05:30`);

test("the event goes on below from its first morning, and stays after its end", () => {
  assert.equal(belowOf(event, "auto", at("2027-01-01", "20:00")), null);
  // Until 4 in the morning it is still the evening before.
  assert.equal(belowOf(event, "auto", at("2027-01-02", "03:59")), null);
  assert.deepEqual(belowOf(event, "auto", at("2027-01-02", "04:00"))?.plan, { phase: "during", day: 1, of: 2 });
  assert.deepEqual(belowOf(event, "auto", at("2027-01-04", "03:59"))?.plan, { phase: "during", day: 2, of: 2 });
  assert.equal(belowOf(event, "auto", at("2027-01-04", "04:00"))?.plan.phase, "after");
  assert.equal(belowOf({ ...event, start_date: null }, "auto", at("2027-01-02", "12:00")), null);
});

test("a site admin can show it before the event, or hide it", () => {
  assert.equal(belowOf(event, "show", at("2027-01-01", "20:00"))?.plan.phase, "before");
  assert.equal(belowOf({ ...event, start_date: null }, "show", at("2027-01-02", "12:00"))?.plan.phase, "before");
  for (const day of ["2027-01-01", "2027-01-02", "2027-01-05"]) assert.equal(belowOf(event, "hide", at(day, "12:00")), null);
});

test("only what the page needs goes to the phone", () => {
  const facts = belowOf(event, "auto", at("2027-01-02", "12:00"))?.event;
  assert.deepEqual(Object.keys(facts ?? {}).sort(), ["end_date", "id", "is_published", "slug", "start_date", "title", "title_hi", "venue", "venue_hi"]);
});
