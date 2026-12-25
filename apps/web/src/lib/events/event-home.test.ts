import assert from "node:assert/strict";
import { test } from "node:test";

import { eventDay, eventState } from "./dates.ts";
import { bigDate, dayAndTime, gameKinds, homePlan, timeInWords } from "./event-home.ts";

test("the big date: two days, one day, a longer one, and over a month's end", () => {
  assert.deepEqual(bigDate("en", "2027-01-02", "2027-01-03"), {
    days: "2–3",
    month: "January 2027",
    weekdays: "Saturday and Sunday",
  });
  assert.deepEqual(bigDate("hi", "2027-01-02", "2027-01-03"), {
    days: "2–3",
    month: "जनवरी 2027",
    weekdays: "शनिवार और रविवार",
  });
  assert.equal(bigDate("en", "2027-01-02", null)?.days, "2");
  assert.equal(bigDate("en", "2027-01-02", "2027-01-05")?.weekdays, "Saturday – Tuesday");
  assert.equal(bigDate("en", "2026-12-31", "2027-01-01")?.month, "December 2026 – January 2027");
  assert.equal(bigDate("en", null, null), null);
});

test("a time is told in the community's time zone", () => {
  assert.equal(dayAndTime("en", "2026-12-23T18:29:00Z"), "23 December, 11:59 pm");
  assert.equal(dayAndTime("hi", "2026-12-23T18:29:00Z"), "23 दिसंबर, रात 11:59 बजे");
  assert.equal(timeInWords("hi", "2027-01-02T03:30:00Z"), "सुबह 9:00 बजे");
  assert.equal(timeInWords("hi", "2027-01-02T06:30:00Z"), "दोपहर 12:00 बजे");
});

const event = {
  start_date: "2027-01-02",
  end_date: "2027-01-03",
  status: "OPEN_FOR_REGISTRATION",
  public_intake_open: true,
};
const before = new Date("2026-12-22T06:00:00Z");
const during = new Date("2027-01-02T06:00:00Z");
const after = new Date("2027-01-09T06:00:00Z");

test("before the event the button registers while entries are open", () => {
  assert.equal(homePlan(event, null, before).action, "register");
  const closed = { ...event, public_intake_open: false, status: "REGISTRATION_CLOSED" };
  assert.deepEqual(
    [homePlan(closed, null, before).action, homePlan(closed, null, before).register],
    ["participants", "late"],
  );
  const soon = { ...event, public_intake_open: false, entries_open_at: "2026-12-25T00:00:00Z" };
  assert.equal(homePlan(soon, null, before).register, "notYet");
});

test("during it: what is on now, only when a schedule is filled in", () => {
  const plan = homePlan(event, { schedule: true }, during);
  assert.deepEqual([plan.phase, plan.day, plan.of, plan.action], ["during", 1, 2, "now"]);
  assert.equal(homePlan(event, { schedule: false }, during).action, "register");
  const closed = { ...event, public_intake_open: false, status: "LIVE" };
  assert.equal(homePlan(closed, { schedule: false }, during).action, "participants");
});

test("until 4 in the morning it is still the evening before", () => {
  // 3:59 and 4:00 in the night after the last day, and the first morning.
  assert.equal(eventDay(new Date("2027-01-03T22:29:00Z")), "2027-01-03");
  assert.equal(eventDay(new Date("2027-01-03T22:30:00Z")), "2027-01-04");
  assert.equal(homePlan(event, null, new Date("2027-01-03T22:29:00Z")).phase, "during");
  assert.equal(homePlan(event, null, new Date("2027-01-03T22:30:00Z")).phase, "after");
  assert.equal(homePlan(event, null, new Date("2027-01-01T19:00:00Z")).phase, "before");
  assert.equal(homePlan(event, null, new Date("2027-01-02T19:00:00Z")).day, 1);
});

test("the list of events says the same in the night", () => {
  const at = (utc: string) => eventState(event.start_date, event.end_date, new Date(utc));
  // Half past midnight on the day before and on the first day: the wait is counted by the calendar.
  assert.deepEqual(at("2026-12-31T19:00:00Z"), { kind: "startsIn", days: 1 });
  assert.deepEqual(at("2027-01-01T19:00:00Z"), { kind: "startsIn", days: 0 });
  assert.deepEqual(at("2027-01-01T22:30:00Z"), { kind: "live", day: 1, of: 2 });
  assert.deepEqual(at("2027-01-02T19:00:00Z"), { kind: "live", day: 1, of: 2 });
  assert.deepEqual(at("2027-01-03T19:00:00Z"), { kind: "live", day: 2, of: 2 });
  assert.deepEqual(at("2027-01-03T22:30:00Z"), { kind: "finished" });
});

test("after it: results when there are any, and no late requests", () => {
  const closed = { ...event, public_intake_open: false, status: "REGISTRATION_CLOSED" };
  assert.equal(homePlan(closed, { winners: true }, after).action, "results");
  assert.equal(homePlan(closed, { winners: false }, after).action, "participants");
  assert.equal(homePlan(closed, null, after).register, "closed");
});

test("judged and taking-part programs are cultural, fun games stand alone", () => {
  const groups = gameKinds([
    { kind: "SPORT", template_type: "SETS_POINTS" },
    { kind: "SPORT", template_type: "JUDGE_RUBRIC" },
    { kind: "FUN", template_type: "PARTICIPATION" },
    { kind: "OTHER", template_type: "GENERIC_SCORE" },
  ]);
  assert.deepEqual([groups.sports.length, groups.cultural.length, groups.fun.length], [1, 2, 1]);
});

test("locked final lists: a person can still send a request, until the event is over", () => {
  const locked = { ...event, public_intake_open: true, lists_locked: true };
  const before = homePlan(locked, null, new Date("2026-12-28T06:00:00Z"));
  assert.equal(before.register, "late");
  assert.equal(before.action, "participants");
  const after = homePlan({ ...locked, public_intake_open: false }, null, new Date("2027-03-01T06:00:00Z"));
  assert.equal(after.register, "closed");
});
