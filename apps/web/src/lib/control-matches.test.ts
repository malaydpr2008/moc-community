import assert from "node:assert/strict";
import { test } from "node:test";

import type { ControlGame, ControlLastStep, ControlMatch } from "@moc-community/api-client";

import { findMatches, inOrder, inTab, matchesWithWaiting, stepWords } from "./control-matches.ts";
import type { WaitingTap } from "./control.ts";

const T0 = Date.parse("2027-01-02T05:00:00Z");
const iso = (minutes: number) => new Date(T0 + minutes * 60_000).toISOString();

const match = (id: string, more: Partial<ControlMatch> = {}): ControlMatch =>
  ({
    kind: "MATCH",
    id,
    module_id: "net",
    group_name: "Open",
    group_name_hi: "सभी",
    round_label: "",
    round_label_hi: "",
    side_a: `${id} Rao`,
    side_b: `${id} Joshi`,
    place: "Court 1",
    place_hi: "कोर्ट 1",
    status: "READY",
    state: "UPCOMING",
    planned_at: iso(0),
    started_at: null,
    ended_at: null,
    ready_at: null,
    soon_at: null,
    sides_known: true,
    counted: false,
    missing: false,
    winner: "",
    level: false,
    walkover: false,
    score: "",
    reason: "",
    posted: false,
    ...more,
  }) as ControlMatch;

let n = 0;
const tap = (kind: string, id: string, data: Record<string, unknown> = {}, more: Record<string, unknown> = {}): WaitingTap => {
  n += 1;
  return {
    mutation_id: `m${n}`,
    entity_id: `t${n}`,
    summary: "",
    created_at: new Date(T0 + n * 1000).toISOString(),
    payload: { kind, match_id: id, data, made_at: iso(n), ...more },
  };
};
const one = (m: ControlMatch, ...taps: WaitingTap[]) => matchesWithWaiting([m], taps)[0]!;

test("a tap without internet shows on the match at once", () => {
  const started = one(match("a"), tap("START", "a"));
  assert.deepEqual([started.status, started.state, started.waiting], ["LIVE", "LIVE", true]);

  const won = one(match("a"), tap("RESULT", "a", { winner: "B", score: { sets: [{ a: 3, b: 21 }, { a: 19, b: 21 }] } }));
  assert.deepEqual([won.status, won.winner, won.score, won.missing], ["DONE", "B", "3-21, 19-21", false]);

  const later = one(match("a"), tap("RESULT", "a", { later: true }));
  assert.deepEqual([later.status, later.missing, later.winner], ["DONE", true, ""]);
  const added = one(match("a"), tap("RESULT", "a", { later: true }), tap("RESULT", "a", { winner: "A" }));
  assert.deepEqual([added.missing, added.winner], [false, "A"]);

  assert.equal(one(match("a"), tap("NOT_HERE", "a", { side: "A" })).winner, "B");
  assert.equal(one(match("a"), tap("NOT_HERE", "a", { side: "BOTH" })).status, "ASIDE");
  const closed = one(match("a"), tap("NOT_HERE", "a", { side: "BOTH", close: true }));
  assert.deepEqual([closed.status, closed.winner, closed.walkover], ["DONE", "", true]);
});

test("a finished match does not change until it is opened again", () => {
  const over = match("a", { status: "DONE", state: "FINISHED", winner: "A", started_at: iso(-20), ended_at: iso(-1) });
  assert.equal(one(over, tap("RESULT", "a", { winner: "B" })).winner, "A");
  assert.equal(one(over, tap("START", "a")).status, "DONE");
  const open = one(over, tap("REOPEN", "a"));
  assert.deepEqual([open.status, open.winner, open.ended_at], ["LIVE", "", null]);
  assert.equal(one({ ...over, started_at: null }, tap("REOPEN", "a")).status, "READY");
  assert.equal(one({ ...over, counted: true }, tap("REOPEN", "a")).state, "SCORING");
  assert.equal(one(over, tap("REOPEN", "a"), tap("RESULT", "a", { winner: "B" })).winner, "B");
});

test("a tap that was taken back changes nothing", () => {
  const wrong = tap("START", "a");
  const back = { ...tap("START", "a"), entity_id: wrong.entity_id, payload: { undone: true } };
  assert.equal(one(match("a"), wrong, back).status, "READY");
});

test("live first, then the next ones, then what is over with the newest first", () => {
  const list = [
    match("old", { status: "DONE", ended_at: iso(-60) }),
    match("late", { planned_at: iso(30) }),
    match("new", { status: "DONE", ended_at: iso(-5) }),
    match("open", { sides_known: false, planned_at: iso(1) }),
    match("called", { planned_at: iso(90), soon_at: iso(15) }),
    match("no time", { planned_at: null }),
    match("on", { status: "LIVE", started_at: iso(-3) }),
  ];
  assert.deepEqual(inOrder(list).map((m) => m.id), ["on", "called", "late", "no time", "open", "new", "old"]);
  assert.deepEqual(list.filter((m) => inTab(m, "upcoming")).map((m) => m.id), ["late", "open", "called", "no time"]);
  assert.equal(list.filter((m) => inTab(m, "missing")).length, 0);
});

test("words find a match in both languages, in any order", () => {
  const games = [{ id: "net", name: "Net game", name_hi: "जाल" }, { id: "other", name: "Board", name_hi: "" }] as ControlGame[];
  const list = [match("Asha"), match("Dev", { module_id: "other", place: "Table 2" })];
  const ids = (text: string, game = "") => findMatches(list, games, { text, game }).map((m) => m.id);
  assert.deepEqual(ids("rao  ASHA"), ["Asha"]);
  assert.deepEqual(ids("जाल कोर्ट"), ["Asha"]);
  assert.deepEqual(ids("table"), ["Dev"]);
  assert.deepEqual(ids("rao", "other"), ["Dev"]);
  assert.deepEqual(ids("nobody"), []);
});

test("the tiny line names who scored and who finished", () => {
  const who = (id: string) => ({ id, name: id, name_hi: "" });
  const last = (more: Partial<ControlLastStep>): ControlLastStep =>
    ({ kind: "FINISH", who: who("asha"), note: "", made_at: iso(0), came_at: iso(0), scorers: [], ...more }) as ControlLastStep;
  assert.equal(stepWords(last({})).key, "FINISH");
  assert.equal(stepWords(last({ scorers: [who("asha")] })).key, "BOTH");
  assert.deepEqual(stepWords(last({ scorers: [who("dev")] })), { key: "TWO", scorer: who("dev") });
  assert.equal(stepWords(last({ note: "LATER", scorers: [who("dev")] })).key, "NO_SCORE");
  assert.equal(stepWords(last({ note: "WALKOVER" })).key, "WALKOVER");
  assert.equal(stepWords(last({ kind: "REOPEN" })).key, "REOPEN");
});

test("a match that was started by mistake says so, and not that it was opened again", () => {
  const step = { kind: "REOPEN", note: "MISTAKE", who: null, made_at: "", came_at: "" } as unknown as Parameters<typeof stepWords>[0];
  assert.equal(stepWords(step).key, "MISTAKE");
});
