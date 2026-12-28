import assert from "node:assert/strict";
import test from "node:test";

import {
  byParts,
  gameKind,
  groupOfCode,
  leagueParts,
  matchChoices,
  mayEndLevel,
  onlyMatches,
  papersHref,
  papersOf,
  readPapers,
  sideWords,
  visitorPath,
} from "./papers.ts";

const game = (template_type: string, ...groups: [string, string][]) => ({
  template_type,
  categories: groups.map(([entry_type, format]) => ({ entry_type, format })),
});

test("a game offers only the papers that it needs", () => {
  assert.deepEqual(papersOf(game("SETS_POINTS", ["SOLO", "KNOCKOUT"])), ["draw", "cards", "points", "winners", "code"]);
  assert.deepEqual(papersOf(game("SETS_POINTS", ["TEAM", "KNOCKOUT"])), ["draw", "cards", "points", "teams", "winners", "code"]);
  assert.deepEqual(papersOf(game("WIN_DRAW_LOSS", ["SOLO", "ROUND_ROBIN"])), ["draw", "cards", "winners", "code"]);
  // With a queen a board is counted at its end, not point by point.
  const boards = { ...game("SETS_POINTS", ["SOLO", "KNOCKOUT"]), template_config: { track_queen: true } };
  assert.deepEqual(papersOf(boards), ["draw", "cards", "winners", "code"]);
  assert.deepEqual(papersOf(game("CRICKET_INNINGS", ["TEAM", "KNOCKOUT"])), [
    "draw",
    "cards",
    "innings",
    "superOver",
    "teams",
    "winners",
    "code",
  ]);
  // Nobody counts in these: a list of names, and the places.
  assert.deepEqual(papersOf(game("PARTICIPATION", ["SOLO", "DIRECT_PODIUM"])), ["places", "winners", "code"]);
  assert.deepEqual(papersOf(game("GENERIC_SCORE", ["TEAM", "DIRECT_PODIUM"])), ["places", "teams", "winners", "code"]);
  assert.deepEqual(papersOf(game("JUDGE_RUBRIC", ["TEAM", "MANUAL"])), ["stage", "winners", "code"]);
  // One game can have both.
  assert.deepEqual(papersOf(game("GENERIC_SCORE", ["TEAM", "KNOCKOUT"], ["SOLO", "DIRECT_PODIUM"])), [
    "draw",
    "cards",
    "places",
    "teams",
    "winners",
    "code",
  ]);
});

test("a game without groups has empty sheets and its code", () => {
  assert.deepEqual(papersOf(game("SETS_POINTS")), ["draw", "cards", "points", "code"]);
  assert.deepEqual(papersOf(game("CRICKET_INNINGS")), ["draw", "cards", "innings", "superOver", "teams", "code"]);
  assert.deepEqual(papersOf(game("JUDGE_RUBRIC")), ["stage", "code"]);
});

test("the page behind a code is about matches, places or the stage", () => {
  assert.equal(gameKind(game("SETS_POINTS", ["SOLO", "KNOCKOUT"])), "matches");
  assert.equal(gameKind(game("SETS_POINTS")), "matches");
  assert.equal(gameKind(game("GENERIC_SCORE", ["TEAM", "DIRECT_PODIUM"])), "race");
  assert.equal(gameKind(game("JUDGE_RUBRIC", ["SOLO", "MANUAL"])), "stage");
});

test("the address keeps what is ticked, and nothing unknown", () => {
  const href = papersHref("the fair", { game: "net", group: "g1", tick: ["draw", "cards"] });
  assert.equal(href, "/work/events/the%20fair/paperwork?game=net&group=g1&tick=draw,cards");
  assert.deepEqual(readPapers(new URLSearchParams(href.split("?")[1])), { paper: "", game: "net", group: "g1", tick: ["draw", "cards"] });
  assert.deepEqual(readPapers(new URLSearchParams("paper=money&tick=cards,all")), { paper: "", game: "", group: "", tick: ["cards"] });
  assert.equal(papersHref("fair", { paper: "schedule" }), "/work/events/fair/paperwork?paper=schedule");
  assert.equal(papersHref("fair"), "/work/events/fair/paperwork");
});

const match = (match_number: number, round_number: number, more = {}) => ({ match_number, round_number, ...more });
const GROUPS = [
  {
    id: "men",
    matches: [
      match(1, 1, { round_label: "Semi-final", status: "COMPLETED", scheduled_at: "2027-01-02T04:00:00Z" }),
      match(2, 1, { round_label: "Semi-final", status: "SCHEDULED", scheduled_at: "2027-01-02T05:00:00Z" }),
      match(3, 2, { round_label: "Final", status: "SCHEDULED", scheduled_at: "2027-01-02T19:00:00Z" }),
    ],
  },
  {
    id: "women",
    matches: [match(1, 1, { is_bye: true }), match(2, 2, { round_label: "Semi-final", status: "WALKOVER" }), match(3, 3, {})],
  },
];

test("the matches can be chosen by state, day and round, and a bye is none", () => {
  const found = matchChoices(GROUPS);
  assert.equal(found.all, 5);
  assert.equal(found.open, 3);
  // The final begins after midnight, so it is on the next day here.
  assert.deepEqual(found.days.map((d) => [d.day, d.count]), [["2027-01-02", 2], ["2027-01-03", 1]]);
  assert.deepEqual(found.rounds.map((r) => [r.value, r.count]), [["round:Semi-final", 3], ["round:Final", 1], ["round:#3", 1]]);
});

test("only the chosen matches are printed", () => {
  const numbers = (choice: string) => onlyMatches(GROUPS, choice).map((g) => g.matches.map((m) => m.match_number));
  assert.deepEqual(numbers("all"), [[1, 2, 3], [2, 3]]);
  assert.deepEqual(numbers("open"), [[2, 3], [3]]);
  assert.deepEqual(numbers("day:2027-01-03"), [[3], []]);
  assert.deepEqual(numbers("round:Semi-final"), [[1, 2], [2]]);
  assert.deepEqual(numbers("round:#3"), [[], [3]]);
  assert.deepEqual(numbers("one:women:3"), [[], [3]]);
  assert.deepEqual(numbers("one:women:1"), [[], []]);
});

test("a side that is open says which match decides it", () => {
  const open = { side_a_name: "Asha", side_a_name_hi: "आशा", side_b_name: "", side_b_from: 3 };
  assert.deepEqual(sideWords("en", open, "a"), { text: "Asha", known: true });
  assert.deepEqual(sideWords("hi", open, "a"), { text: "आशा", known: true });
  assert.deepEqual(sideWords("en", open, "b"), { text: "Winner of match\u00a03", known: false });
  assert.deepEqual(sideWords("hi", { ...open, stage: "THIRD" }, "b"), { text: "मैच\u00a03 में हारने वाला", known: false });
  // The first of a group, before the groups are over.
  assert.deepEqual(sideWords("en", { side_a_name: "A1" }, "a"), { text: "Group A · 1st place", known: false });
  assert.deepEqual(sideWords("en", {}, "a"), { text: "", known: false });
  assert.deepEqual(sideWords("hi", { side_a_name: "Asha" }, "a"), { text: "Asha", known: true });
});

test("only a match that may end level has a place to tick it", () => {
  assert.equal(mayEndLevel({}, "WIN_DRAW_LOSS", { category_format: "ROUND_ROBIN" }), true);
  assert.equal(mayEndLevel({ allow_draw: false }, "GENERIC_SCORE", { category_format: "ROUND_ROBIN" }), false);
  assert.equal(mayEndLevel({}, "CRICKET_INNINGS", { category_format: "KNOCKOUT" }), false);
  assert.equal(mayEndLevel({}, "GENERIC_SCORE", { category_format: "GROUPS_KNOCKOUT", stage: "GROUP" }), true);
  assert.equal(mayEndLevel({}, "SETS_POINTS", { category_format: "ROUND_ROBIN" }), false);
});

test("each part of a league has its own entries", () => {
  const people = ["a", "b", "c", "d"].map((registration_id) => ({ registration_id }));
  const pair = (group_label: string, a: string, b: string) => ({ group_label, side_a_registration_id: a, side_b_registration_id: b });
  const ids = (parts: { letter: string; people: { registration_id: string }[] }[]) =>
    parts.map((p) => [p.letter, p.people.map((x) => x.registration_id).join("")]);
  assert.deepEqual(ids(leagueParts(people, [pair("B", "d", "b"), pair("A", "a", "c"), pair("", "a", "d")])), [["A", "ac"], ["B", "bd"]]);
  assert.deepEqual(ids(leagueParts(people, [pair("", "a", "b")])), [["", "abcd"]]);
  assert.deepEqual(ids(leagueParts([], [])), [["", ""]]);
});

test("four cards on a page", () => {
  assert.deepEqual(byParts([1, 2, 3, 4, 5], 4), [[1, 2, 3, 4], [5]]);
  assert.deepEqual(byParts([], 4), []);
});

test("a code opens the event, a game or a group of it", () => {
  const id = "5f3a9c21-0000-4000-8000-000000000001";
  assert.equal(visitorPath("both", "fair"), "/events/fair");
  assert.equal(visitorPath("en", "fair", "net"), "/events/fair/activities/net");
  assert.equal(visitorPath("hi", "fair", "net", id), "/hi/events/fair/activities/net?group=5f3a9c21");
  assert.equal(groupOfCode([{ id: "aaaaaaaa-1" }, { id }], "5F3A9C21")?.id, id);
  assert.equal(groupOfCode([{ id }], "5f"), undefined);
  assert.equal(groupOfCode([{ id }], null), undefined);
});
