import assert from "node:assert/strict";
import { test } from "node:test";

import type { ControlBoard, ControlItem, ControlPlace } from "@moc-community/api-client";

import {
  canStartNow,
  daysUntil,
  findOver,
  hidesControlButton,
  needsFor,
  nowAndNext,
  startsSoon,
  withWaiting,
  startWaits,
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
  soon_at: null,
  state: "UPCOMING",
  last: null,
  also_playing: [],
  needs_winner: true,
  sides_known: true,
  live_points: false,
  entries: [],
  scorer: null,
  asked: 0,
  may_count: false,
  may_finish: true,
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
  ...more,
});

const board = (places: ControlPlace[], more: Partial<ControlBoard> = {}): ControlBoard => ({
  festival_id: "f",
  practice: false,
  scoring: { waiting: 0, no_match: 0 },
  title: "Fair",
  title_hi: "",
  start_date: "2027-01-02",
  event_phase: "during",
  server_now: iso(0),
  rights: { owner: false, manages: false, phase: "LIVE", area: "GAMES", start: true, people: true, news: true, call: true },
  games: [],
  places,
  missing: 0,
  needs: [],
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

test("starts soon shows at once and starts nothing", () => {
  const b = board([place("Court 1", [item("a")])]);
  const [first] = withWaiting(b, [tap("READY", { match_id: "a" }, { minutes: 30 }, 6)]).places[0]!.items;
  assert.equal(first?.status, "READY");
  assert.equal(first?.ready_at, iso(6));
  assert.equal(first?.soon_at, iso(36));
  assert.equal(withWaiting(b, [tap("READY", { match_id: "a" }, { minutes: 30 }, 6)]).live, 0);
});

test("the first page asks to call the next match of each place", () => {
  const soon = (id: string, minutes: number, more: Partial<ControlItem> = {}) => item(id, { planned_at: iso(minutes), ...more });
  const ids = (b: ControlBoard, gives = true) => startsSoon(b, T0, gives).map((s) => s.item.id);
  const called = { ready_at: iso(-1), soon_at: iso(14) };
  assert.deepEqual(ids(board([place("1", [soon("a", 14), soon("b", 15)]), place("2", [soon("c", 5)]), place("3", [soon("d", 16)])])), ["c", "a"]);
  // The court is busy: the next one is called all the same. Unknown sides wait.
  assert.deepEqual(ids(board([place("1", [soon("a", -30, { status: "LIVE" }), soon("b", 10)]), place("2", [soon("c", 5, { sides_known: false })])])), ["b"]);
  // Called: it stays until somebody scores it, for those who give scorers.
  assert.deepEqual(ids(board([place("1", [soon("a", 5, called)])])), ["a"]);
  assert.deepEqual(ids(board([place("1", [soon("a", 5, called)])]), false), []);
  const scorer = { name: "Asha" } as unknown as ControlItem["scorer"];
  assert.deepEqual(ids(board([place("1", [soon("a", 5, { ...called, scorer })])])), []);
  // Its time is over: nothing happens by itself, it only stays in the list.
  assert.deepEqual(ids(board([place("1", [soon("a", -7)])])), ["a"]);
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

test("a race starts with its game", () => {
  const race = place("Kids", [item("kids", { kind: "RACE" })], { kind: "RACE", module_id: "g" });
  const shown = withWaiting(board([race, place("Court 1", [item("one")])]), [tap("START", { module_id: "g" })]);
  assert.deepEqual(shown.places.map((p) => p.items[0].status), ["LIVE", "READY"]);
});

test("no tap moves a time, also not one that an older version kept", () => {
  const b = board([place("Court 1", [item("one"), item("two")])]);
  for (const kind of ["SHIFT", "BREAK", "GO_ON"]) {
    assert.deepEqual(withWaiting(b, [tap(kind, {}, { minutes: 10 })]).places, b.places);
  }
});

test("a need goes away once somebody acted, and mine are those of my area", () => {
  const need = (kind: "RESULTS" | "NEWS", area: "GAMES" | "STAGE", id: string | null, since: number) => ({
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
    level: [],
  });
  const b = board([place("Court 1", [item("one")])], {
    needs: [need("NEWS", "STAGE", null, 5), need("RESULTS", "GAMES", "one", 1)],
  });
  assert.deepEqual(needsFor(b, "mine").map((x) => x.kind), ["RESULTS"]);
  assert.deepEqual(needsFor(b, "all").map((x) => x.kind), ["RESULTS", "NEWS"]);
  assert.deepEqual(withWaiting(b, [tap("START", { match_id: "one" })]).needs.map((x) => x.kind), ["NEWS"]);
  assert.equal(withWaiting(b, [tap("CALL_BOTH", { match_id: "one" })]).needs.length, 2);
});

test("only free places can start something", () => {
  const places = [
    place("busy", [item("a", { status: "LIVE" }), item("b")]),
    place("later", [item("c", { planned_at: iso(90) })]),
    place("soon", [item("d", { planned_at: iso(30) })]),
    place("open", [item("e", { sides_known: false })]),
    place("stage", [item("f", { kind: "PROGRAMME", planned_at: iso(10) })]),
  ];
  assert.deepEqual(canStartNow(places).map((x) => x.item.id), ["d", "c"]);
});

test("days until the event", () => {
  assert.equal(daysUntil("2027-01-02", "2026-12-28"), 5);
  assert.equal(daysUntil(null, "2026-12-28"), null);
});

test("the black button is on every page but where it would be in the way", () => {
  for (const path of ["/", "/events/fair", "/work", "/me"]) assert.equal(hidesControlButton(path), false);
  for (const path of ["/work/events/fair/control", "/events/fair/schedule", "/events/fair/monitor", "/work/events/fair/roles", "/work/events/fair/front-photos", "/work/score/1/points", "/work/events/fair/stage/2"]) assert.equal(hidesControlButton(path), true);
});

test("a match started without internet may be scored at once, unless the start was taken back", () => {
  const line = (id: string, payload: Record<string, unknown>, status = "QUEUED") =>
    ({ entity_type: "ControlAction", entity_id: id, status, payload }) as Parameters<typeof startWaits>[0][number];
  const start = line("t1", { kind: "START", match_id: "m1" });
  assert.equal(startWaits([start], "m1"), true);
  assert.equal(startWaits([start], "m2"), false);
  assert.equal(startWaits([line("t1", { kind: "READY", match_id: "m1" })], "m1"), false);
  assert.equal(startWaits([line("t1", start.payload, "REJECTED")], "m1"), false);
  assert.equal(startWaits([start, line("t1", { undone: true })], "m1"), false);
});

test("a programme or race that is over is still found, a running one or a match is not", () => {
  const spot = (kind: ControlPlace["kind"], id: string, done: number) => ({ kind, key: `g:${id}`, module_id: "g", done, items: [] }) as unknown as ControlPlace;
  const places = [spot("STAGE", "song", 1), spot("STAGE", "poem", 0), spot("RACE", "run", 1), spot("MATCHES", "court", 3)];
  assert.equal(findOver(places, "song")?.kind, "STAGE");
  assert.equal(findOver(places, "run")?.kind, "RACE");
  assert.equal(findOver(places, "poem"), null);
  assert.equal(findOver(places, "court"), null);
  assert.equal(findOver(places, ""), null);
});
