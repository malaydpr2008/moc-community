import assert from "node:assert/strict";
import { test } from "node:test";

import {
  dayInWords,
  deskHref,
  deskPlace,
  deskSlug,
  gameHref,
  gamesWithoutDraw,
  gameState,
  oldAddress,
  readDesk,
} from "./event-desk.ts";

const q = (text: string) => new URLSearchParams(text);

test("the menu stands around the pages of one event, and not around Control or papers", () => {
  assert.equal(deskSlug("/work/events/meet"), "meet");
  assert.equal(deskSlug("/work/events/meet/news/new"), "meet");
  assert.equal(deskSlug("/work/events/meet/plan"), "meet");
  for (const path of ["/work/events", "/work/events/new", "/work/events/meet/control", "/work/events/meet/delete", "/work/events/meet/print-checkin", "/events/meet"]) {
    assert.equal(deskSlug(path), null, path);
  }
});

test("the lit line of the menu", () => {
  assert.equal(deskPlace("/work/events/meet", "game"), "games");
  assert.equal(deskPlace("/work/events/meet", "today"), "today");
  assert.equal(deskPlace("/work/events/meet/plan", "today"), "schedule");
  assert.equal(deskPlace("/work/events/meet/news/new", "today"), "news");
});

test("an address and what it shows belong together", () => {
  assert.equal(deskHref("meet"), "/work/events/meet");
  assert.equal(gameHref("meet", "board", "draw", "g1"), "/work/events/meet?tab=game&game=board&group=g1&part=draw");
  const view = readDesk(q("tab=game&game=board&group=g1&part=draw"));
  assert.deepEqual([view.page, view.game, view.group, view.part], ["game", "board", "g1", "draw"]);
  assert.equal(readDesk(q("tab=game")).page, "games");
  assert.equal(readDesk(q("tab=nonsense")).page, "today");
  assert.equal(readDesk(q("tab=entries&part=lists")).entries, "lists");
  assert.equal(readDesk(q("tab=schedule&part=edit")).open, "edit");
  assert.equal(readDesk(q("tab=files")).files, "in");
  assert.deepEqual([readDesk(q("tab=files&part=out&game=board")).files, readDesk(q("tab=files&game=board")).game], ["out", "board"]);
  const all = readDesk(q("tab=files&part=remove&game=board&group=g1"));
  assert.deepEqual([all.page, all.files, all.game, all.group], ["files", "remove", "board", "g1"]);
});

test("addresses from before keep working", () => {
  const modules = [{ slug: "board", categories: [{ id: "g1" }] }];
  assert.equal(oldAddress("meet", q("tab=details"), "", modules), "/work/events/meet?tab=settings");
  assert.equal(oldAddress("meet", q("tab=requests"), "", modules), "/work/events/meet?tab=entries");
  for (const tab of ["lists", "brackets", "winners"]) {
    assert.equal(oldAddress("meet", q(`tab=${tab}`), "", modules), "/work/events/meet?tab=games");
  }
  assert.equal(oldAddress("meet", q("excel=1"), "", null), "/work/events/meet?tab=files");
  assert.equal(oldAddress("meet", q("tab=lists"), "#category-g1", modules), "/work/events/meet?tab=game&game=board&group=g1");
  assert.equal(oldAddress("meet", q("tab=lists"), "#category-g1", null), null);
  assert.equal(oldAddress("meet", q("tab=lists"), "#category-gone", modules), "/work/events/meet?tab=games");
  assert.equal(oldAddress("meet", q("tab=schedule"), "", modules), null);
  assert.equal(oldAddress("meet", q(""), "", modules), null);
});

test("what is missing in a game", () => {
  const group = (entries: number, drawn = false, needs_draw = true) => ({ id: "x", entries, drawn, needs_draw });
  assert.deepEqual(gameState("UPCOMING", [group(4), group(3), group(0)]), { state: "noDraw", missing: 2 });
  assert.equal(gameState("UPCOMING", [group(4, true)]).state, "ready");
  assert.equal(gameState("UPCOMING", [group(0)]).state, "empty");
  assert.equal(gameState("LIVE", [group(4, true)]).state, "live");
  assert.equal(gameState("COMPLETED", [group(4)]).state, "finished");
});

test("games without a draw, the fullest first", () => {
  const g = (module_slug: string, entries: number, drawn = false) => ({ id: module_slug + entries, module_slug, entries, drawn, needs_draw: true });
  const found = gamesWithoutDraw([g("a", 3), g("b", 9), g("a", 4), g("c", 5, true), g("d", 0)]);
  assert.deepEqual(found.map((x) => [x.slug, x.groups.length]), [["b", 1], ["a", 2]]);
});

test("a day in words", () => {
  assert.equal(dayInWords("en", "2026-12-23"), "Wednesday 23 December");
});
