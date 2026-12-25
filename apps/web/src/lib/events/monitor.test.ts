import assert from "node:assert/strict";
import test from "node:test";

import type { MatchRow } from "./find-match.ts";
import { spotsOf } from "./monitor.ts";

const row = (id: string, more: Partial<MatchRow>): MatchRow => ({
  id, itemId: id, kind: "match", state: "upcoming", day: "", time: null, soon: false, ended: "", onStage: "",
  names: ["Asha", "Mina"], from: [], gameId: "g", gameSlug: "net", game: "Net", groupKey: "", group: "", round: "",
  place: "", score: "", sets: null, winner: "", entryIds: [], words: "", ...more,
});

test("each place has what runs there and what comes next", () => {
  const { now, next } = spotsOf([
    row("a", { place: "Court 10", state: "live" }),
    row("b", { place: "Court 2", state: "live" }),
    row("c", { place: "Court 2", time: "2027-01-02T05:00:00Z" }),
    row("d", { place: "Court 2", time: "2027-01-02T04:00:00Z" }),
    row("e", { place: "Court 3", time: "2027-01-02T06:00:00Z" }),
    row("f", { place: "Court 1", time: "2027-01-02T07:00:00Z" }),
    row("g", { place: "Court 9", state: "finished" }),
  ]);
  // Court 2 before Court 10, as people count.
  assert.deepEqual(now.map((s) => [s.place, s.next?.id ?? "", s.left]), [["Court 2", "d", 2], ["Court 10", "", 0]]);
  assert.deepEqual(next.map((s) => s.place), ["Court 3", "Court 1"]);
});

test("without a plan a game is one place, and what starts soon comes first", () => {
  const { next } = spotsOf([
    row("a", { names: ["", ""] }),
    row("b", { time: "2027-01-02T04:00:00Z" }),
    row("c", { time: "2027-01-02T05:00:00Z", soon: true }),
  ]);
  assert.deepEqual(next.map((s) => [s.title, s.next?.id, s.left]), [["Net", "c", 3]]);
  // Nobody knows who plays: there is nothing to show.
  assert.deepEqual(spotsOf([row("a", { names: ["", ""] })]), { now: [], next: [] });
});

test("one game only, and what belongs to no game only while it runs", () => {
  const rows = [
    row("a", { state: "live" }),
    row("b", { state: "live", gameSlug: "stage", game: "Stage", kind: "stage", names: [] }),
    row("c", { state: "live", gameSlug: "", game: "", kind: "program", names: ["Lunch"] }),
    row("d", { gameSlug: "", game: "", kind: "program", names: ["Speech"] }),
  ];
  assert.deepEqual(spotsOf(rows).now.map((s) => s.title), ["Lunch", "Net", "Stage"]);
  assert.deepEqual(spotsOf(rows, "stage").now.map((s) => s.title), ["Stage"]);
});
