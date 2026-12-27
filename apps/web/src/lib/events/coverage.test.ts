import assert from "node:assert/strict";
import { test } from "node:test";

import type { Coverage, CoverageCard, EventNotice, LiveFeed, LiveItem } from "@moc-community/api-client";

import {
  agoOf,
  feedWithout,
  frame,
  freshIn,
  leaveOut,
  limitFor,
  namesOf,
  noticeKey,
  olderIn,
  onTop,
  seesPhoto,
  settle,
  shortTime,
  soonOf,
  withExtras,
} from "./coverage.ts";

const at = (minute: number) => new Date(Date.UTC(2027, 0, 2, 6, minute)).toISOString();
const card = (kind: CoverageCard["kind"], key: string, minute: number, more: Partial<CoverageCard> = {}): CoverageCard => ({
  key,
  kind,
  at: at(minute),
  game: "Game",
  game_hi: "",
  group: "",
  group_hi: "",
  photos: [],
  news: null,
  results: [],
  winners: null,
  notice: null,
  ...more,
});
const photo = (id: string, name = id) => ({ id, name, name_hi: "", village: "", village_hi: "", number: id, ratio: null });
const result = (id: string, score = "2–1") => ({
  id, at: at(0), game: "Game", game_hi: "", outcome: "WON" as const, winner: "A", winner_hi: "", loser: "B", loser_hi: "", score, words: "",
});
const photos = (key: string, minute: number, ...ids: string[]) => card("PHOTOS", key, minute, { photos: ids.map((id) => photo(id)) });
const results = (key: string, minute: number, ...ids: string[]) => card("RESULTS", key, minute, { results: ids.map((id) => result(id)) });
const answer = (cards: CoverageCard[], more = false): Coverage => ({ version: "1", unchanged: false, more, cards });
const keys = (cards: readonly CoverageCard[]) => cards.map((c) => c.key);

test("new things are counted and named, and stay out of the screen", () => {
  const shown = [photos("p", 10, "p2", "p1"), card("NEWS", "n", 5)];
  assert.equal(freshIn(shown, answer(shown)), null);
  const one = answer([photos("p", 12, "p3", "p2", "p1"), card("NEWS", "n", 5)]);
  assert.deepEqual(freshIn(shown, one), { kind: "PHOTOS", ids: ["p3"] });
  assert.deepEqual(settle(shown, one), shown);
  const several = answer([results("r", 13, "r1"), ...one.cards!]);
  assert.deepEqual(freshIn(shown, several), { kind: "SEVERAL", ids: ["r1", "p3"] });
  assert.equal(freshIn(shown, null), null);
});

test("an important notice that somebody has seen on top is not new for them in the list", () => {
  const shown = [photos("p", 10, "p1")];
  const key = noticeKey({ id: "7" });
  const now = answer([card("NOTICE", key, 12), photos("p", 11, "p2", "p1")]);
  assert.deepEqual(freshIn(shown, now), { kind: "SEVERAL", ids: [key, "p2"] });
  assert.deepEqual(freshIn(shown, now, key), { kind: "PHOTOS", ids: ["p2"] });
  assert.equal(freshIn(shown, answer([now.cards![0], ...shown]), key), null);
  assert.equal(noticeKey(null), "");
});

test("a card that moves up in the answer keeps its place on the screen", () => {
  const shown = [card("NEWS", "n", 9), photos("p", 5, "p1")];
  const now = answer([photos("p", 12, "p2", "p1"), card("NEWS", "n", 9), card("NOTICE", "old", 1)]);
  assert.deepEqual(keys(settle(shown, now)), ["n", "p"]);
  assert.deepEqual(freshIn(shown, now), { kind: "PHOTOS", ids: ["p2"] });
  assert.deepEqual(keys(olderIn(shown, now)), ["old"]);
});

test("a photo that was reported leaves, also when the card had begun with it", () => {
  const shown = [photos("p-p1", 10, "p3", "p2", "p1"), photos("q", 4, "q1")];
  const now = answer([photos("p-p2", 10, "p3", "p2")]);
  const left = settle(shown, now);
  assert.deepEqual(keys(left), ["p-p1"]);
  assert.deepEqual(left[0].photos.map((p) => p.id), ["p3", "p2"]);
  assert.deepEqual(keys(leaveOut(shown, new Set(["q1"]))), ["p-p1"]);
  assert.deepEqual(leaveOut(shown, new Set(["p2"]))[0].photos.map((p) => p.id), ["p3", "p1"]);
});

test("what stands on top of the page is left out below it", () => {
  const cards = [card("NEWS", "news-1", 12), results("r", 11, "m2", "m1"), card("WINNERS", "winners-1", 9), photos("p", 8, "p2", "p1")];
  assert.deepEqual(leaveOut(cards, new Set()), cards);
  assert.deepEqual(keys(leaveOut(cards, new Set(["news-1"]))), ["r", "winners-1", "p"]);
  // A match: only its own result goes, and with the last one its card.
  assert.deepEqual(leaveOut(cards, new Set(["m2"]))[1].results.map((r) => r.id), ["m1"]);
  assert.deepEqual(keys(leaveOut(cards, new Set(["m1", "m2"]))), ["news-1", "winners-1", "p"]);
  // The others keep being the same things, so nothing on the screen is drawn again.
  assert.equal(leaveOut(cards, new Set(["m2"]))[3], cards[3]);

  const item = (id: string) => ({ id, kind: "match" }) as LiveItem;
  const feed = { version: "7", live: [item("m1"), item("m2")], up_next: [item("m3")], just_finished: [item("m1")], notices: [] } as unknown as LiveFeed;
  const left = feedWithout(feed, new Set(["m1"]));
  assert.deepEqual([left.live, left.up_next, left.just_finished].map((l) => l?.map((i) => i.id)), [["m2"], ["m3"], []]);
  assert.equal(left.version, "7");
});

test("a corrected score changes in its place", () => {
  const shown = [results("r", 10, "r2", "r1")];
  const right = { ...result("r1"), score: "2–0" };
  const now = answer([{ ...shown[0], results: [result("r2"), right] }]);
  assert.deepEqual(settle(shown, now)[0].results[1], right);
});

test("a result stays until the news or the winners that tell it now are on the screen", () => {
  const shown = [results("r", 10, "r2", "r1")];
  const about = (kind: string) => card("NEWS", "n", 12, { news: { id: "n", kind, match_id: "r2" } as CoverageCard["news"] });
  const news = about("WINNER");
  const now = answer([news, results("r", 9, "r1")]);
  assert.deepEqual(settle(shown, now)[0].results.map((r) => r.id), ["r2", "r1"]);
  assert.deepEqual(freshIn(shown, now), { kind: "NEWS", ids: ["n"] });
  // Taken back by staff, it goes.
  assert.deepEqual(settle(shown, answer([results("r", 9, "r1")]))[0].results.map((r) => r.id), ["r1"]);
  // The winners of a group stay too, until the story that has them now is on the screen.
  const prize = { category_id: "c1", places: [], final: null } as unknown as CoverageCard["winners"];
  const winners = [card("WINNERS", "c1", 10, { winners: prize })];
  const story = card("NEWS", "w", 14, { news: { id: "w", kind: "WINNER", match_id: null } as CoverageCard["news"], winners: prize });
  assert.deepEqual(keys(settle(winners, answer([story]))), keys(winners));
  assert.deepEqual(freshIn(winners, answer([story])), { kind: "NEWS", ids: [story.key] });
  assert.deepEqual(settle(winners, answer([about("MOMENT")])), []);
  // News that the match comes does not tell its result, so the result itself still has to come.
  const coming = answer([about("COMING"), results("r", 9, "r1")]);
  assert.deepEqual(settle(shown, coming)[0].results.map((r) => r.id), ["r1"]);
});

test("cards below the end of the answer stay, and more cards are asked for", () => {
  const shown = Array.from({ length: 8 }, (_, i) => card("NEWS", `n${i}`, 40 - i));
  const now = answer([card("NEWS", "new", 50), ...shown.slice(0, 5)], true);
  assert.deepEqual(keys(settle(shown, now)), keys(shown));
  assert.deepEqual(keys(settle(shown, answer(now.cards!))), keys(shown.slice(0, 5)));
  assert.equal(limitFor(shown, null), 16);
  assert.equal(limitFor(shown, now), 24);
  assert.equal(limitFor([], null), 8);
});

test("all is new when the screen has nothing of the answer", () => {
  assert.deepEqual(freshIn([card("NEWS", "old", 1)], answer([card("NEWS", "a", 9), card("NEWS", "b", 8)])), { kind: "NEWS", ids: ["a", "b"] });
  assert.deepEqual(olderIn([card("NEWS", "old", 1)], answer([card("NEWS", "a", 9)])), []);
});

test("the other cards stand after some cards, or at the end of a short day", () => {
  const extras = [{ name: "soon", after: 2 }, { name: "member", after: 5 }] as const;
  assert.deepEqual(withExtras(3, true, extras), [0, 1, "soon", 2]);
  assert.deepEqual(withExtras(3, false, extras), [0, 1, "soon", 2, "member"]);
  assert.deepEqual(withExtras(1, false, extras), [0, "soon", "member"]);
  assert.deepEqual(withExtras(0, false, [{ name: "soon", after: 0 }]), ["soon"]);
});

test("the place of a photo is neither too tall nor too wide", () => {
  assert.equal(frame(null), 4 / 3);
  assert.equal(frame(56), 0.8);
  assert.equal(frame(56, 1), 1);
  assert.equal(frame(300), 1.91);
  assert.equal(frame(120), 1.2);
});

test("each person is named once, and the others are counted", () => {
  const all = [photo("1", "Asha"), photo("1", "Asha"), photo("2", "Leela"), photo("3", "Meera"), photo("4", "Usha")];
  assert.deepEqual(namesOf(all, (p) => p.name), { names: ["Asha", "Leela"], more: 2 });
  assert.deepEqual(namesOf(all.slice(0, 2), (p) => p.name), { names: ["Asha"], more: 0 });
});

test("how long ago, and after some hours the time of the day", () => {
  const now = Date.parse(at(59));
  assert.deepEqual(agoOf(at(59), now), { unit: "now" });
  // A phone or server that is some seconds behind never says "in the future".
  assert.deepEqual(agoOf(at(59), now - 30_000), { unit: "now" });
  assert.deepEqual(agoOf(at(39), now), { unit: "min", n: 20 });
  assert.deepEqual(agoOf(at(0), now + 2 * 60_000), { unit: "h", n: 1 });
  assert.deepEqual(agoOf(at(0), now + 7 * 3_600_000), { unit: "clock" });
});

test("what starts soon: three of the same day, without what is long overdue", () => {
  const now = Date.parse("2027-01-02T09:00:00Z");
  const next = (id: string, iso: string | null) => ({ id, scheduled_at: iso }) as LiveItem;
  const today = ["08:00", "08:45", "09:20", "11:00", "12:00"].map((t) => next(t, `2027-01-02T${t}:00Z`));
  const soon = soonOf(today, now);
  assert.deepEqual([soon?.when, soon?.items.map((i) => i.id)], ["soon", ["08:45", "09:20", "11:00"]]);
  assert.equal(soonOf(today.slice(3), now)?.when, "next");
  const tomorrow = soonOf([next("a", "2027-01-03T04:00:00Z"), next("b", null)], now);
  assert.deepEqual([tomorrow?.when, tomorrow?.day, tomorrow?.items.length], ["day", "2027-01-03", 1]);
  assert.deepEqual(soonOf([next("b", null)], now)?.when, "next");
  assert.equal(soonOf([], now), null);
  assert.deepEqual([shortTime("2027-01-02T09:05:00Z"), shortTime("2027-01-02T07:00:00Z"), shortTime("2027-01-02T03:30:00Z")], ["2:35", "12:30", "9:00"]);
});

test("only an important notice of the last day stands on top", () => {
  const notice = (id: string, important: boolean, iso: string) => ({ id, important, created_at: iso }) as EventNotice;
  const now = Date.parse("2027-01-02T09:00:00Z");
  const all = [notice("a", false, at(0)), notice("b", true, at(0)), notice("c", true, "2026-12-30T09:00:00Z")];
  assert.equal(onTop(all, now)?.id, "b");
  assert.equal(onTop([all[0], all[2]], now), null);
});

test("a photo for members is shown to members only", () => {
  assert.deepEqual([seesPhoto({ photo: "EVERYONE" }, false), seesPhoto({ photo: "MEMBERS" }, false), seesPhoto({ photo: "MEMBERS" }, true), seesPhoto({ photo: "NONE" }, true)], [true, false, true, false]);
});
