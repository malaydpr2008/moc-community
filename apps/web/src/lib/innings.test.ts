import assert from "node:assert/strict";
import { test } from "node:test";

import {
  balls,
  batRow,
  bowlRow,
  checkInnings,
  deriveResult,
  emptyExtras,
  inningsFrom,
  inningsPayload,
  inningsToSend,
  ownWords,
  typedScore,
  nrrText,
  strikeRate,
  superOverWinner,
  economy,
  dismissal,
  oversText,
  totals,
  type Innings,
} from "./innings.ts";

function card(): Innings {
  const a = { ...batRow("a1"), runs: 30, balls: 20, how_out: "bowled" as const, bowler_id: "b1" };
  const b = { ...batRow("a2"), runs: 12, balls: 10, how_out: "not_out" as const };
  const bowler = { ...bowlRow("b1"), overs: "5.0", runs: 45, wickets: 1 };
  return {
    side: "A",
    runs: "",
    wickets: "",
    overs: "",
    batting: [a, b, batRow("a3")],
    bowling: [bowler],
    extras: { ...emptyExtras(), wides: 3 },
    fall_of_wickets: [],
  };
}
const lineups = { battingSide: ["a1", "a2", "a3"], fieldingSide: ["b1", "b2"] };

test("balls and overs text go both ways", () => {
  assert.equal(balls("3.4"), 22);
  assert.equal(oversText(22), "3.4");
  assert.equal(balls("3.7"), 0);
});

test("empty totals come from the card, and a good card has no problems", () => {
  const inn = card();
  assert.deepEqual(totals(inn), { runs: 45, wickets: 1, overs: "5.0" });
  assert.deepEqual(checkInnings(inn, { overLimit: 10, ...lineups }), []);
});

test("a typed total that does not match the card is flagged with the numbers", () => {
  const inn = { ...card(), runs: "48", overs: "11.0" };
  const codes = checkInnings(inn, { overLimit: 10, ...lineups });
  assert.deepEqual(codes[0], { code: "total_mismatch", side: "A", card: 45, total: 48 });
  assert.ok(codes.some((p) => p.code === "overs_limit"));
  assert.ok(codes.some((p) => p.code === "bowling_overs"));
});

test("players outside the lineup and missing lineups are flagged", () => {
  const inn = card();
  inn.bowling[0].member_id = "x9";
  const codes = checkInnings(inn, { overLimit: 10, ...lineups }).map((p) => p.code);
  assert.ok(codes.includes("not_in_lineup"));
  assert.deepEqual(
    checkInnings(card(), { overLimit: 10 }).map((p) => p.code),
    ["no_lineup"],
  );
});

test("deriveResult matches the server lines", () => {
  const allOut = { A: 10, B: 10 };
  const first = { side: "A" as const, runs: 120, wickets: 5 };
  assert.deepEqual(deriveResult([first, { side: "B", runs: 121, wickets: 3 }], { allOut, completed: false }), {
    kind: "wickets",
    winner: "B",
    by: 7,
  });
  assert.deepEqual(deriveResult([first, { side: "B", runs: 106, wickets: 9 }], { allOut, completed: true }), {
    kind: "runs",
    winner: "A",
    by: 14,
  });
  assert.deepEqual(deriveResult([first, { side: "B", runs: 120, wickets: 9 }], { allOut, completed: true }).kind, "tie");
  assert.deepEqual(deriveResult([first, { side: "B", runs: 50, wickets: 2 }], { allOut, completed: false }).kind, "none");
  assert.deepEqual(
    deriveResult([first, { side: "B", runs: 66, wickets: 4 }], { allOut, target: 70, completed: true }),
    { kind: "runs", winner: "A", by: 3 },
  );
});

test("payload leaves out batters who did not bat, and a saved card loads back in lineup order", () => {
  const out = inningsPayload(card());
  assert.equal((out.batting as unknown[]).length, 2);
  const back = inningsFrom(out, "A", ["a3", "a1", "a2"]);
  assert.deepEqual(back.batting.map((b) => b.member_id), ["a3", "a1", "a2"]);
  assert.equal(back.batting[1].runs, 30);
  assert.equal(back.runs, "45");
});

test("the net run rate has a sign and three digits", () => {
  assert.equal(nrrText(0.3), "+0.300");
  assert.equal(nrrText(null), "–");
});

test("strike rate, economy and how out read like a scorecard", () => {
  assert.equal(strikeRate(30, 20), "150.0");
  assert.equal(strikeRate(0, 0), "–");
  assert.equal(economy(45, "5.0"), "9.00");
  assert.equal(economy(10, "1.3"), "6.67");
  const names = (id: string) => ({ b1: "Asha", f1: "Ravi" })[id] ?? "?";
  assert.deepEqual(dismissal({ how_out: "caught", bowler_id: "b1", fielder_id: "f1" }, names), {
    key: "caught",
    values: { bowler: "Asha", fielder: "Ravi" },
  });
  assert.equal(dismissal({ how_out: "caught", bowler_id: "b1", fielder_id: "b1" }, names).key, "caught_and_bowled");
});

test("spec 031: a tie goes to the super over, then to an Organizer's decision", () => {
  const tie = [
    { side: "A" as const, runs: 50, wickets: 3 },
    { side: "B" as const, runs: 50, wickets: 5 },
  ];
  const allOut = { A: 10, B: 10 };
  assert.deepEqual(deriveResult(tie, { allOut, completed: true }), { kind: "tie" });
  const so = [
    { side: "B" as const, runs: 6, wickets: 1, overs: "1.0" },
    { side: "A" as const, runs: 7, wickets: 0, overs: "0.2" },
  ];
  assert.deepEqual(deriveResult(tie, { allOut, completed: true, superOver: so }), {
    kind: "super_over",
    winner: "A",
  });
  const level = [so[0], { ...so[1], runs: 6, overs: "1.0" }];
  assert.equal(superOverWinner(level, false), "tie");
  assert.deepEqual(
    deriveResult(tie, {
      allOut,
      completed: true,
      superOver: level,
      decision: { by: "BOWL_OUT", winner: "B" },
    }),
    { kind: "decided", winner: "B", by: "BOWL_OUT" },
  );
  // An unfinished match an Organizer sends through.
  assert.deepEqual(
    deriveResult([tie[0]], { allOut, completed: true, decision: { by: "ORGANIZER", winner: "A" } }),
    { kind: "decided", winner: "A", by: "ORGANIZER" },
  );
});

test("a typed score is sent in the order of batting, and only what has begun", () => {
  const empty = typedScore({});
  assert.equal(empty.first, null);
  assert.deepEqual(inningsToSend(empty), []);
  const row = (runs: string, wickets = "", overs = "", closed = false) => ({ runs, wickets, overs, closed });
  const blues = { first: "B" as const, rows: { A: row(""), B: row("45", "2", "5.3") } };
  assert.deepEqual(inningsToSend(blues), [{ side: "B", runs: 45, wickets: 2, overs: "5.3" }]);
  assert.deepEqual(inningsToSend({ ...blues, rows: { ...blues.rows, A: row("7", "", "1") } }), [
    { side: "B", runs: 45, wickets: 2, overs: "5.3" },
    { side: "A", runs: 7, wickets: 0, overs: "1.0" },
  ]);
  // Nobody came in to bat: the innings is over without a run.
  assert.deepEqual(inningsToSend({ ...blues, rows: { ...blues.rows, A: row("", "", "", true) } })[1], {
    side: "A", runs: 0, wickets: 0, overs: "0.0", closed: true,
  });
});

test("the form shows a saved score again, also with one innings", () => {
  const one = typedScore({ innings: [{ side: "B", runs: 45, wickets: 0, overs: "5.3" }] });
  assert.equal(one.first, "B");
  assert.deepEqual(one.rows.B, { runs: "45", wickets: "0", overs: "5.3", closed: false });
  assert.deepEqual(one.rows.A, { runs: "", wickets: "", overs: "", closed: false });
  // Older saves put side A first, although only side B had runs.
  const old = [{ side: "A", runs: 0, wickets: 0, overs: "0.0" }, { side: "B", runs: 12, wickets: 1, overs: "2.0" }];
  assert.equal(typedScore({ innings: old }).first, "B");
  assert.equal(typedScore({ innings: [old[0], { ...old[1], runs: 0, wickets: 0, overs: "0.0" }] }).first, null);
  const saved = [{ side: "B", runs: 45, wickets: 2, overs: "10.0" }, { side: "A", runs: 40, wickets: 8, overs: "9.2", closed: true }];
  assert.deepEqual(inningsToSend(typedScore({ innings: saved })), saved);
});

test("only words of a person are kept as the result", () => {
  for (const line of ["Reds won by 5 runs", "Blues won by 1 wicket", "Match tied", "Match tied; Reds won the super over", "No result", "Reds won the bowl-out", "Blues go through (Organizer's decision: rain)"]) {
    assert.equal(ownWords(line), "", line);
  }
  assert.equal(ownWords(" Rain stopped play "), "Rain stopped play");
  assert.equal(ownWords(undefined), "");
});
