import assert from "node:assert/strict";
import { test } from "node:test";

import { findRows, fromQuery, inSections, matchRows, NO_FILTER, toQuery, whatHelps, type RowSource } from "./find-match.ts";
import type { ScoringNews } from "./scoring.ts";
import type { ProjectedScheduleTrack } from "./schedule";

const D1 = "2027-01-02";
const D2 = "2027-01-03";
const at = (time: string, day = D1) => `${day}T${time}:00Z`;

const source: RowSource = {
  modules: [
    { id: "g1", name: "Game One", name_hi: "खेल एक", slug: "game-one" },
    { id: "g2", name: "Game Two", name_hi: "खेल दो", slug: "game-two" },
    { id: "st", name: "Stage", name_hi: "मंच", slug: "stage", live_status: "SCHEDULED" },
    { id: "ru", name: "Running", slug: "running", live_status: "SCHEDULED" },
  ],
  categories: [
    { id: "g1m", module_id: "g1", name: "Men", name_hi: "पुरुष", format: "KNOCKOUT" },
    { id: "g2m", module_id: "g2", name: "Men", name_hi: "पुरुष", format: "KNOCKOUT" },
    { id: "g2w", module_id: "g2", name: "Women", name_hi: "महिला", format: "KNOCKOUT" },
    { id: "solo", module_id: "st", name: "Solo", format: "STAGE_SEQUENCE", stage_state: "WAITING", registrations_count: 2 },
    { id: "nobody", module_id: "st", name: "Group", format: "STAGE_SEQUENCE", stage_state: "WAITING", registrations_count: 0 },
    { id: "kids", module_id: "ru", name: "Children", format: "DIRECT_PODIUM" },
    { id: "done", module_id: "ru", name: "Women", format: "DIRECT_PODIUM", winners_published: true },
  ],
  matches: [
    { id: "live", category_id: "g1m", status: "IN_PROGRESS", side_a_name: "Asha", side_b_name: "Dev", side_a_registration_id: "ra", side_b_registration_id: "rd", started_at: at("05:10"), score_payload: { summary: "14 - 11" } },
    { id: "next", category_id: "g1m", status: "SCHEDULED", side_a_name: "Asha", side_b_name: "Ravi", side_a_registration_id: "ra", round_label: "Semi-final", round_label_hi: "सेमीफ़ाइनल", soon_at: at("06:30") },
    { id: "later", category_id: "g2w", status: "SCHEDULED", side_a_name: "Meera", side_b_name: "TBD" },
    { id: "blank", category_id: "g2w", status: "SCHEDULED", side_a_name: "TBD", side_b_name: "" },
    { id: "unplanned", category_id: "g2w", status: "SCHEDULED", side_a_name: "Isha", side_b_name: "Pooja" },
    { id: "first", category_id: "g2m", status: "COMPLETED", side_a_name: "Dev", side_b_name: "Ravi", winner_side: "B", ended_at: at("04:00"), score_payload: { summary: "Ravi won", quick: true } },
    { id: "last", category_id: "g2m", status: "COMPLETED", side_a_name: "Dev", side_b_name: "Asha", winner_side: "", ended_at: at("05:00"), score_payload: { missing: true } },
    { id: "bye", category_id: "g2m", status: "COMPLETED", side_a_name: "Dev", side_b_name: "", score_payload: { bye: true } },
    { id: "gone", category_id: "g2m", status: "CANCELLED", side_a_name: "Dev", side_b_name: "Asha" },
  ],
  performances: [
    { id: "p1", category_id: "solo", performer_name: "Meera", status: "COMPLETED" },
    { id: "p2", category_id: "solo", performer_name: "Asha", status: "PERFORMING" },
  ],
};

const block = (id: string, more: object) => ({ id, order_index: 0, duration_minutes: 20, state: "QUEUED", projected_start_at: null, projected_end_at: null, ...more });
const track = (id: string, day_number: number, title: string, blocks: object[], module = "g2") =>
  ({ id, day_number, title, title_hi: "", activity_module_id: module, default_item_minutes: 20, state: "NOT_STARTED", blocks }) as unknown as ProjectedScheduleTrack;
const tracks = [
  track("t1", 1, "Court 1", [
    block("b1", { match_id: "next", projected_start_at: at("07:00") }),
    block("b2", { match_id: "later", projected_start_at: at("08:00") }),
    block("b3", { match_id: "blank", projected_start_at: at("08:00") }),
    block("b4", { title: "Welcome", title_hi: "स्वागत", projected_start_at: at("03:30") }),
    block("b5", { title: "Not held", state: "SKIPPED" }),
  ]),
  track("t2", 2, "Main stage", [block("b6", { category_id: "solo", projected_start_at: at("10:00", D2) })], "st"),
];
const entries = new Map([
  ["ra", ["Asha", "आशा", "Rampura"]],
  ["rd", ["Dev", "देव", "Sagarpur"]],
  ["rm", ["Meera", "मीरा", "Sagarpur"]],
]);
const inGroup = new Map([["solo", ["rm"]]]);
const make = (locale = "en") =>
  matchRows(source, tracks, { locale, dayOf: (iso) => iso.slice(0, 10), dateOfDay: (d) => (d === 1 ? D1 : D2), entries, inGroup });
const rows = make();
const row = (id: string) => rows.find((r) => r.id === id)!;
const ids = (list: readonly { id: string }[]) => list.map((r) => r.id);
const NONE = new Set<string>();

test("every match, race and stage programme is in the list, but no bye and nothing cancelled", () => {
  assert.deepEqual(ids(rows).sort(), ["b4", "blank", "done", "first", "kids", "last", "later", "live", "next", "solo", "unplanned"].sort());
  assert.equal(row("kids").kind, "race");
  assert.equal(row("kids").state, "upcoming");
  assert.equal(row("done").state, "finished");
  assert.equal(row("unplanned").time, null);
  assert.equal(row("b4").names[0], "Welcome");
});

test("the time of an announcement wins over the plan, and the start over both", () => {
  assert.equal(row("next").time, at("06:30"));
  assert.equal(row("next").soon, true);
  assert.equal(row("live").time, at("05:10"));
  assert.equal(row("later").time, at("08:00"));
  assert.equal(row("solo").time, at("10:00", D2));
  assert.equal(row("solo").place, "Main stage");
});

test("a result says who won, and a missing one says nothing", () => {
  assert.deepEqual([row("first").winner, row("first").score], ["Ravi", ""]);
  assert.equal(row("first").sets, null);
  assert.deepEqual([row("last").winner, row("last").score], ["", ""]);
  assert.deepEqual([row("live").winner, row("live").score], ["", "14 - 11"]);
  assert.deepEqual(row("later").names, ["Meera", ""]);
});

test("live comes first, then the next by time, then the newest result", () => {
  const parts = inSections(rows);
  assert.deepEqual(parts.map((p) => p.state), ["live", "upcoming", "finished"]);
  assert.deepEqual(ids(parts[1]!.rows).slice(0, 5), ["b4", "next", "later", "blank", "solo"]);
  assert.deepEqual(ids(parts[2]!.rows), ["last", "first", "done"]);
});

test("search finds both scripts, villages, games, groups, rounds and places", () => {
  const find = (text: string, list = rows) => ids(findRows(list, { ...NO_FILTER, text }, NONE)).sort();
  assert.deepEqual(find("आशा"), ["live", "next"]);
  assert.deepEqual(find("rampura sagar"), ["live"]);
  assert.deepEqual(find("semi asha"), ["next"]);
  assert.deepEqual(find("महिला court"), ["blank", "later"]);
  assert.deepEqual(find("main STAGE"), ["solo"]);
  // A programme is found by everybody who is entered in it.
  assert.deepEqual(find("मीरा", make("hi")), ["solo"]);
  assert.deepEqual(find("nobody at all"), []);
});

test("filters work together, and one group goes over all games", () => {
  const with_ = (by: object, own = NONE) => ids(findRows(rows, { ...NO_FILTER, ...by }, own)).sort();
  assert.deepEqual(with_({ group: "men" }), ["first", "last", "live", "next"]);
  assert.deepEqual(with_({ group: "men", game: "game-one" }), ["live", "next"]);
  assert.deepEqual(with_({ day: D2 }), ["solo"]);
  assert.deepEqual(with_({ mine: true }, new Set(["ra"])), ["live", "next"]);
  assert.deepEqual(with_({ mine: true }, new Set(["rm"])), ["solo"]);
  assert.deepEqual(with_({ mine: true }), []);
});

test("an empty list says which filter to take away", () => {
  const by = { ...NO_FILTER, game: "game-one", group: "women", state: "live" as const };
  assert.deepEqual(whatHelps(rows, by, NONE), [{ filter: "group", count: 1 }]);
});

test("the address keeps the filters and forgets what it does not know", () => {
  const by = { text: "आशा r", state: "live" as const, day: D1, game: "game-one", group: "men", mine: true, scorer: "free" as const };
  assert.deepEqual(fromQuery(toQuery(by)), by);
  assert.equal(toQuery(NO_FILTER), "");
  assert.deepEqual(fromQuery("?show=soon"), NO_FILTER);
});

test("lunch is behind us once the next match has begun, and a race is over with its places", () => {
  const day = (state: string) => [
    track("t9", 1, "Court 1", [
      block("lunch", { title: "Lunch", order_index: 0, projected_start_at: at("07:30") }),
      block("after", { match_id: "next", order_index: 1, state }),
      block("race", { category_id: "done", order_index: 2 }),
    ]),
  ];
  const of = (state: string) => matchRows(source, day(state), { locale: "en", dayOf: (iso) => iso.slice(0, 10), dateOfDay: () => D1, entries });
  assert.ok(of("QUEUED").some((r) => r.id === "lunch"));
  assert.ok(!of("IN_PROGRESS").some((r) => r.id === "lunch"));
  assert.equal(of("QUEUED").find((r) => r.id === "race")?.state, "finished");
});

test("a result entered before its planned time shows when it was entered, and a race without anybody is not listed", () => {
  const more: RowSource = {
    ...source,
    categories: [...source.categories, { id: "empty", module_id: "ru", name: "Nobody", format: "DIRECT_PODIUM", registrations_count: 0 }],
    matches: [{ id: "early", category_id: "g2m", status: "COMPLETED", side_a_name: "Dev", side_b_name: "Ravi", winner_side: "A", ended_at: at("05:00"), scheduled_at: at("09:00") }],
  };
  const list = matchRows(more, [], { locale: "en", dayOf: (iso) => iso.slice(0, 10), dateOfDay: () => D1, entries });
  assert.equal(list.find((r) => r.id === "early")?.time, at("05:00"));
  assert.ok(!list.some((r) => r.id === "empty"));
});

test("a stage programme is one row that says who is on stage", () => {
  const solo = (stage_state: string, blocks: object[] = []) =>
    matchRows(
      { ...source, categories: source.categories.map((c) => (c.id === "solo" ? { ...c, stage_state } : c)) },
      blocks.length ? [track("t2", 2, "Main stage", blocks, "st")] : [],
      { locale: "en", dayOf: (iso) => iso.slice(0, 10), dateOfDay: () => D2, entries, inGroup },
    ).filter((r) => r.game === "Stage");
  const said = (rows: ReturnType<typeof solo>) => rows.map((r) => [r.id, r.kind, r.state, r.onStage]);
  assert.deepEqual(said(solo("WAITING")), [["solo", "stage", "upcoming", ""]]);
  assert.deepEqual(said(solo("LIVE")), [["solo", "stage", "live", "Asha"]]);
  assert.deepEqual(said(solo("OVER")), [["solo", "stage", "finished", ""]]);
  // The schedule comes again and again, the groups only once: its word counts.
  const live = { category_id: "solo", state: "IN_PROGRESS", actual_started_at: at("10:20", D2) };
  assert.deepEqual(said(solo("WAITING", [block("b", { ...live, on_stage: "Meera" })])), [["solo", "stage", "live", "Meera"]]);
  assert.deepEqual(said(solo("LIVE", [block("b", { ...live, on_stage: "" })])), [["solo", "stage", "live", ""]]);
  // A schedule of before has a line for each entry: still one row.
  assert.equal(solo("WAITING", [block("x", { performance_id: "p1", category_id: "solo" }), block("y", { performance_id: "p2", category_id: "solo" })]).length, 1);
});

test("the filter of the scorers finds matches and planned races, and stands in the address", () => {
  const open = { scorer: null, asked: 1, mine: false };
  const free = { ...open, asked: 0 };
  const news: ScoringNews = { items: new Map<string, { scorer: { id: string; name: string; name_hi: string } | null; asked: number; mine: boolean }>([["next", open], ["kids", free], ["live", { ...open, scorer: { id: "r", name: "Ravi", name_hi: "" } }]]), noMatch: 0, mayAsk: false };
  const with_ = (scorer: "asked" | "free") => findRows(rows, { ...NO_FILTER, scorer }, NONE, news).map((r) => r.itemId).sort();
  assert.deepEqual(with_("asked"), ["next"]);
  assert.deepEqual(with_("free"), ["kids", "next"]);
  // A race of the plan is a row of its own, but its scorer belongs to the group.
  const planned = matchRows(source, [track("t9", 1, "Track", [block("run", { category_id: "kids" })], "ru")], { locale: "en", dayOf: (iso) => iso.slice(0, 10), dateOfDay: () => D1, entries });
  assert.equal(planned.find((r) => r.id === "run")?.itemId, "kids");
  assert.equal(toQuery({ ...NO_FILTER, scorer: "asked" }), "?scorer=asked");
  assert.equal(fromQuery("?scorer=asked").scorer, "asked");
  assert.equal(fromQuery("?scorer=x").scorer, "");
  assert.deepEqual(whatHelps(rows, { ...NO_FILTER, scorer: "asked", game: "game-two" }, NONE, news).map((x) => x.filter), ["scorer", "game"]);
});
