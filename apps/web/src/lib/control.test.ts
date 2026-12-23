import assert from "node:assert/strict";
import { test } from "node:test";

import type { ControlBoard, ControlItem, ControlPlace } from "@moc-community/api-client";

import {
  canStartNow,
  dayEnds,
  daysUntil,
  hidesControlButton,
  howManyMove,
  minutesLate,
  minutesOver,
  needsFor,
  nowAndNext,
  startsSoon,
  tapPlace,
  withWaiting,
  type WaitingTap,
} from "./control.ts";

const T0 = Date.parse("2027-01-02T05:00:00Z");
const iso = (minutes: number) => new Date(T0 + minutes * 60_000).toISOString();

const item = (id: string, more: Partial<ControlItem> = {}): ControlItem => ({
  kind: "MATCH",
  id,
  category_id: "c",
  group_name: "Open",
  group_name_hi: "",
  round_label: "",
  round_label_hi: "",
  side_a: `${id}-a`,
  side_b: `${id}-b`,
  status: "READY",
  version: 1,
  planned_at: iso(0),
  started_at: null,
  ready_at: null,
  usual_minutes: 30,
  late_after: 5,
  long_after: 40,
  also_playing: [],
  needs_winner: true,
  sides_known: true,
  is_final: false,
  live_points: false,
  entries: [],
  scorer: null,
  asked: 0,
  may_count: false,
  ...more,
});

const place = (key: string, items: ControlItem[], more: Partial<ControlPlace> = {}): ControlPlace => ({
  key,
  kind: "MATCHES",
  module_id: "m",
  module_name: "Net game",
  module_name_hi: "",
  module_slug: "net",
  module_live: "UPCOMING",
  name: key,
  name_hi: "",
  items,
  left: items.length,
  done: 0,
  more_today: { count: 0, finals: 0, ends_at: null, finals_end_at: null },
  winners_ready: false,
  category_id: null,
  ...more,
});

const board = (places: ControlPlace[], more: Partial<ControlBoard> = {}): ControlBoard => ({
  festival_id: "f",
  practice: false,
  limits: { late_minutes: 5, long_percent: 33 },
  scoring: { waiting: 0, no_match: 0 },
  title: "Fair",
  title_hi: "",
  start_date: "2027-01-02",
  event_phase: "during",
  server_now: iso(0),
  rights: { manages: false, phase: "LIVE", area: "GAMES", start: true, times: true, people: true, news: true, call: true },
  places,
  needs: [],
  pause: null,
  live: 0,
  done: 0,
  actions: [],
  ...more,
});

let n = 0;
const tap = (kind: string, target: Record<string, unknown>, data: Record<string, unknown> = {}, at = 1): WaitingTap => {
  n += 1;
  return {
    mutation_id: `m${n}`,
    entity_id: `e${n}`,
    payload: { festival_id: "f", kind, ...target, data, made_at: iso(at) },
    summary: "Net game",
    created_at: new Date(T0 + at * 60_000 + n).toISOString(),
  };
};

test("get ready shows at once, starts nothing, and a late match stays late", () => {
  const late = { key: "LATE:a", kind: "LATE", area: "GAMES", since: iso(5), item_id: "a" } as ControlBoard["needs"][number];
  const out = withWaiting(board([place("Court 1", [item("a")])], { needs: [late] }), [tap("READY", { match_id: "a" }, {}, 6)]);
  const [first] = out.places[0]!.items;
  assert.equal(first?.status, "READY");
  assert.equal(first?.ready_at, iso(6));
  assert.equal(out.live, 0);
  assert.equal(out.needs.length, 1);
});

test("the first page asks to call the next match of each place", () => {
  const soon = (id: string, minutes: number, more: Partial<ControlItem> = {}) => item(id, { planned_at: iso(minutes), ...more });
  const ids = (b: ControlBoard, gives = true) => startsSoon(b, T0, gives).map((s) => s.item.id);
  const called = { ready_at: iso(-1) };
  assert.deepEqual(ids(board([place("1", [soon("a", 14), soon("b", 15)]), place("2", [soon("c", 5)]), place("3", [soon("d", 16)])])), ["c", "a"]);
  // The court is busy: the next one is called all the same. Unknown sides wait.
  assert.deepEqual(ids(board([place("1", [soon("a", -30, { status: "LIVE" }), soon("b", 10)]), place("2", [soon("c", 5, { sides_known: false })])])), ["b"]);
  // Called: it stays until somebody scores it, for those who give scorers.
  assert.deepEqual(ids(board([place("1", [soon("a", 5, called)])])), ["a"]);
  assert.deepEqual(ids(board([place("1", [soon("a", 5, called)])]), false), []);
  const scorer = { name: "Asha" } as unknown as ControlItem["scorer"];
  assert.deepEqual(ids(board([place("1", [soon("a", 5, { ...called, scorer })])])), []);
  // Late already: it is a need.
  const late = { key: "LATE:a", kind: "LATE", area: "GAMES", since: iso(0), item_id: "a" } as ControlBoard["needs"][number];
  assert.deepEqual(ids(board([place("1", [soon("a", -7)])], { needs: [late] })), []);
});

test("late and too long are said only when they are clear", () => {
  assert.equal(minutesLate(item("x"), T0 + 4 * 60_000), 0);
  assert.equal(minutesLate(item("x"), T0 + 6 * 60_000), 6);
  assert.equal(minutesLate(item("x", { sides_known: false }), T0 + 60 * 60_000), 0);
  const live = item("x", { status: "LIVE", started_at: iso(0) });
  assert.equal(minutesOver(live, T0 + 39 * 60_000), 0);
  assert.equal(minutesOver(live, T0 + 41 * 60_000), 11);
});

test("a tap without internet shows at once: start, winner, the next one", () => {
  const b = board([place("Court 1", [item("one"), item("two")])]);
  const start = tap("START", { match_id: "one" });
  const live = withWaiting(b, [start]);
  assert.deepEqual([live.places[0].items[0].status, live.live, live.actions[0].waiting], ["LIVE", 1, true]);
  const result = tap("RESULT", { match_id: "one" }, { winner: "A" }, 20);
  const after = withWaiting(b, [result, start]);
  assert.equal(nowAndNext(after.places[0]).now?.id, "two");
  assert.deepEqual([after.live, after.done, after.places[0].left], [0, 1, 1]);
  // The server's own copy was not touched.
  assert.equal(b.places[0].items.length, 2);
});

test("undo of a tap that still waits shows the board as before", () => {
  const b = board([place("Court 1", [item("one")])]);
  const start = tap("START", { match_id: "one" });
  const undo: WaitingTap = { ...start, mutation_id: "u", payload: { undone: true }, created_at: iso(3) };
  const shown = withWaiting(b, [start, undo]);
  assert.deepEqual(shown.places, b.places);
  assert.equal(shown.actions.length, 0);
});

test("undo of a tap the server knows is marked, and nothing is counted twice", () => {
  const b = board([place("Court 1", [item("one", { status: "LIVE" })])], {
    actions: [{ id: "e", kind: "START", label: "", data: {}, who: "A", at: iso(0), undone: false }],
  });
  const undo: WaitingTap = { mutation_id: "u", entity_id: "e", payload: { undone: true }, summary: "", created_at: iso(3) };
  assert.equal(withWaiting(b, [undo]).actions[0].undone, true);
  const again: WaitingTap = { ...tap("RESULT", { match_id: "one" }, { winner: "A" }), entity_id: "e" };
  assert.equal(withWaiting(b, [again]).done, 0);
});

test("one side missing ends the match, both missing puts it aside", () => {
  const b = board([place("Court 1", [item("one"), item("two")])]);
  assert.equal(withWaiting(b, [tap("NOT_HERE", { match_id: "one" }, { side: "A" })]).done, 1);
  const aside = withWaiting(b, [tap("NOT_HERE", { match_id: "one" }, { side: "BOTH" })]);
  assert.equal(aside.places[0].items[0].status, "ASIDE");
  assert.equal(nowAndNext(aside.places[0]).now?.id, "two");
});

test("done and next on the stage", () => {
  const stage = place(
    "Solo",
    [item("p1", { kind: "PERFORMANCE", status: "LIVE" }), item("p2", { kind: "PERFORMANCE" })],
    { kind: "STAGE" },
  );
  const shown = withWaiting(board([stage]), [tap("DONE", { performance_id: "p1" }, { next: true })]);
  assert.deepEqual(shown.places[0].items.map((i) => [i.id, i.status]), [["p2", "LIVE"]]);
});

test("a race starts with its game", () => {
  const race = place("Kids", [item("kids", { kind: "RACE" })], { kind: "RACE", module_id: "g" });
  const shown = withWaiting(board([race, place("Court 1", [item("one")])]), [tap("START", { module_id: "g" })]);
  assert.deepEqual(shown.places.map((p) => p.items[0].status), ["LIVE", "READY"]);
});

test("running late moves what has not begun, and a final only for the organizer", () => {
  const items = [item("live", { status: "LIVE" }), item("next"), item("final", { is_final: true })];
  const b = board([place("Court 1", items), place("Court 2", [item("other")])]);
  const planned = (x: ReturnType<typeof withWaiting>) => x.places.flatMap((p) => p.items.map((i) => i.planned_at));
  const one = withWaiting(b, [tap("SHIFT", {}, { minutes: 10, place: "Court 1", finals: true })]);
  assert.deepEqual(planned(one), [iso(0), iso(10), iso(0), iso(0)]);
  const boss = { ...b, rights: { ...b.rights, manages: true } };
  assert.equal(planned(withWaiting(boss, [tap("SHIFT", {}, { minutes: 10, finals: true })]))[2], iso(10));
  assert.equal(howManyMove(b.places, null, false, () => true), 2);
  assert.equal(howManyMove(b.places, "Court 1", true, () => true), 2);
  assert.equal(howManyMove(b.places, null, false, () => false), 0);
});

test("starting early can bring the rest forward", () => {
  const b = board([place("Court 1", [item("one", { planned_at: iso(30) }), item("two", { planned_at: iso(60) })])]);
  const shown = withWaiting(b, [tap("START", { match_id: "one" }, { after: "EARLIER" }, 0)]);
  assert.equal(shown.places[0].items[1].planned_at, iso(30));
});

test("a need goes away once somebody acted, and mine are those of my area", () => {
  const need = (kind: "LATE" | "NEWS", area: "GAMES" | "STAGE", id: string | null, since: number) => ({
    key: `${kind}:${id}`,
    kind,
    area,
    since: iso(since),
    place: "",
    item_id: id,
    module_id: null,
    what: "",
    what_hi: "",
    count: 1,
    results: [],
  });
  const b = board([place("Court 1", [item("one")])], {
    needs: [need("NEWS", "STAGE", null, 5), need("LATE", "GAMES", "one", 1)],
  });
  assert.deepEqual(needsFor(b, "mine").map((x) => x.kind), ["LATE"]);
  assert.deepEqual(needsFor(b, "all").map((x) => x.kind), ["LATE", "NEWS"]);
  assert.deepEqual(withWaiting(b, [tap("START", { match_id: "one" })]).needs.map((x) => x.kind), ["NEWS"]);
  assert.equal(withWaiting(b, [tap("CALL_BOTH", { match_id: "one" })]).needs.length, 2);
});

test("only free places can start something", () => {
  const places = [
    place("busy", [item("a", { status: "LIVE" }), item("b")]),
    place("later", [item("c", { planned_at: iso(90) })]),
    place("soon", [item("d", { planned_at: iso(30) })]),
    place("open", [item("e", { sides_known: false })]),
  ];
  assert.deepEqual(canStartNow(places).map((x) => x.item.id), ["d", "c"]);
});

test("the order of taps gives the places", () => {
  assert.deepEqual(tapPlace(tapPlace(tapPlace([], "x"), "y"), "x"), ["y"]);
  assert.deepEqual(tapPlace(["a", "b"], "c", 2), ["a", "b"]);
});

test("days until the event", () => {
  assert.equal(daysUntil("2027-01-02", "2026-12-28"), 5);
  assert.equal(daysUntil(null, "2026-12-28"), null);
});

test("the end of the day follows the matches that move, also those the phone does not have", () => {
  const all = () => true;
  const last = item("f", { is_final: true, planned_at: iso(100) });
  const b = board([place("Court 1", [item("one"), last]), place("Court 2", [item("two", { planned_at: iso(80) })])]);
  assert.equal(dayEnds(b.places, null, false, 0, all), iso(130));
  // The final stays, so the day ends as before until the others reach it.
  assert.equal(dayEnds(b.places, null, false, 15, all), iso(130));
  assert.equal(dayEnds(b.places, null, false, 30, all), iso(140));
  assert.equal(dayEnds(b.places, "Court 1", true, 30, all), iso(160));
  assert.equal(dayEnds(b.places, null, false, 0, () => false), null);
  const long = board([place("Court 1", [item("one")], { more_today: { count: 4, finals: 1, ends_at: iso(300), finals_end_at: iso(310) } })]);
  assert.equal(howManyMove(long.places, null, false, all), 5);
  assert.equal(howManyMove(long.places, null, true, all), 6);
  assert.equal(dayEnds(long.places, null, false, 30, all), iso(330));
  const waiting = withWaiting(long, [tap("SHIFT", {}, { minutes: 20 })]);
  assert.equal(dayEnds(waiting.places, null, false, 0, all), iso(320));
});

test("the limits of the organizer count, and an old copy without them still works", () => {
  assert.equal(minutesLate(item("x", { late_after: 10 }), T0 + 8 * 60_000), 0);
  const live = item("x", { status: "LIVE", started_at: iso(0), long_after: 60 });
  assert.equal(minutesOver(live, T0 + 50 * 60_000), 0);
  const old = { ...item("x"), late_after: undefined } as unknown as ControlItem;
  assert.equal(minutesLate(old, T0 + 6 * 60_000), 6);
});

test("the black button is on every page but where it would be in the way", () => {
  for (const path of ["/", "/events/fair/schedule", "/work", "/me"]) assert.equal(hidesControlButton(path), false);
  for (const path of ["/work/events/fair/control", "/work/score/1/points", "/work/judge/2"]) assert.equal(hidesControlButton(path), true);
});
