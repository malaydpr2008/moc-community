import assert from "node:assert/strict";
import { test } from "node:test";

import type { FileCheck, FileNote, FilePerson, FileQuestion, FileTeam } from "@moc-community/api-client";

import {
  answeredSince,
  answerTo,
  askedOnce,
  asText,
  counted,
  gamesFor,
  leftByReason,
  missingLines,
  nothingToSave,
  openCards,
  openQuestions,
  takeSuggestions,
  toLookAt,
  unchanged,
} from "./files.ts";

const person = (name: string, more: Partial<FilePerson> = {}): FilePerson => ({
  name,
  name_hi: "",
  partner: "",
  partner_hi: "",
  partner_known: false,
  village: "",
  roles: [],
  status: "same",
  known: true,
  fills: [],
  looking: false,
  changes: [],
  sheet: "",
  line: 1,
  notes: [],
  ...more,
});

const team = (name: string, players: FilePerson[], more: Partial<FileTeam> = {}): FileTeam => ({
  id: null,
  name,
  name_hi: "",
  status: "same",
  changes: [],
  notes: [],
  players,
  out: [],
  ...more,
});

const short: FileNote = { code: "team_short", count: 1, limit: 8 };

function made(): Pick<FileCheck, "games" | "left"> {
  const thing = { id: null, name_hi: "", status: "same" as const, changes: [], notes: [], written_as: [] };
  return {
    games: [
      {
        ...thing,
        name: "Rope pull",
        groups: [
          {
            ...thing,
            name: "Men",
            kind: "TEAM",
            entries: [],
            teams: [
              team("Lions", [person("Arun One"), person("Bharat Two", { status: "new" })], { status: "changed", notes: [short] }),
              team("Tigers", [person("Chetan Three")]),
              team("Bears", [person("Dev Four", { notes: [{ code: "written_as", value: "Dev 4" }] })]),
            ],
          },
          { ...thing, name: "Women", kind: "TEAM", entries: [], teams: [] },
        ],
      },
      {
        ...thing,
        name: "Table game",
        groups: [
          {
            ...thing,
            name: "Singles",
            kind: "SOLO",
            teams: [],
            entries: [
              person("Asha Six"),
              person("Bina Seven", { status: "new", notes: [{ code: "not_understood", what: "phone", value: "12" }] }),
            ],
          },
        ],
      },
    ],
    left: [
      { sheet: "", line: 1, text: "Our big list", why: "title" },
      { sheet: "Men", line: 8, text: "Total: 2", why: "total" },
      { sheet: "Men", line: 9, text: "A", why: "stand_in" },
      { sheet: "Men", line: 10, text: "B", why: "stand_in" },
    ],
  };
}

const names = (games: FileCheck["games"]) =>
  games.map((g) => [g.name, ...g.groups.map((r) => [r.name, ...r.teams.map((t) => t.name), ...r.entries.map((e) => e.name)])]);

test("only what changes is shown first, and a team stays whole", () => {
  const games = gamesFor(made(), "changes");
  assert.deepEqual(names(games), [["Rope pull", ["Men", "Lions"]], ["Table game", ["Singles", "Bina Seven"]]]);
  assert.equal(games[0].groups[0].teams[0].players.length, 2);
});

test("a remark that asks for nothing is not something to look at", () => {
  assert.deepEqual(names(gamesFor(made(), "look")), [["Rope pull", ["Men", "Lions"]], ["Table game", ["Singles", "Bina Seven"]]]);
  assert.equal(toLookAt(made()), 2);
});

test("who leaves the list because of the file is something to look at", () => {
  const check = made();
  const [one] = check.games[1].groups[0].entries;
  one.status = "changed";
  one.changes = [{ what: "status", was: "Digitized", will: "Withdrawn" }];
  one.notes = [{ code: "goes_out", value: "Withdrawn" }];
  assert.deepEqual(names(gamesFor(check, "look"))[1], ["Table game", ["Singles", "Asha Six", "Bina Seven"]]);
  // So is who comes back: the list may be older than the withdrawal.
  one.notes = [{ code: "back_again" }];
  assert.deepEqual(names(gamesFor(check, "look"))[1], ["Table game", ["Singles", "Asha Six", "Bina Seven"]]);
  // A typed name that gets its card is only said.
  one.notes = [{ code: "gets_a_card" }];
  assert.deepEqual(names(gamesFor(check, "look"))[1], ["Table game", ["Singles", "Bina Seven"]]);
});

test("everything means everything, and what was left out is no game", () => {
  const check = made();
  assert.equal(gamesFor(check, "all"), check.games);
  assert.deepEqual(gamesFor(check, "left"), []);
});

test("the lines that were left out stand together by reason, titles and sums last", () => {
  assert.deepEqual(
    leftByReason(made().left).map((r) => [r.why, r.lines.length]),
    [
      ["stand_in", 2],
      ["title", 1],
      ["total", 1],
    ],
  );
  assert.equal(missingLines(made().left), 2);
});

test("counts: what is nothing is not said", () => {
  const counts = { teams_new: 2, players_new: 9, games_changed: 1, teams_same: 4, entries_same: 3, entries_new: 0 };
  assert.deepEqual(counted(counts), ["teams_new", "players_new", "games_changed"]);
  assert.equal(unchanged(counts), 7);
  assert.equal(nothingToSave(counts), false);
  assert.equal(nothingToSave({ teams_same: 4, players_same: 30 }), true);
});

const question = (id: string, more: Partial<FileQuestion> = {}): FileQuestion => ({
  id,
  kind: "team",
  about: {},
  choices: [],
  suggest: "",
  answer: "",
  lines: [],
  count: 1,
  needed: true,
  ...more,
});

test("a question that saving does not wait for is never open", () => {
  const all = [question("a", { suggest: "x" }), question("b"), question("c", { needed: false, suggest: "keep" })];
  assert.deepEqual(openQuestions(all, {}).map((q) => q.id), ["a", "b"]);
  assert.deepEqual(takeSuggestions(all, {}), { a: "x", c: "keep" });
  assert.deepEqual(takeSuggestions(all, { a: "own" }), { a: "own", c: "keep" });
  assert.equal(answerTo(all[2], {}), "keep");
});

test("questions that differ only by the name are asked once, a few stay alone", () => {
  const about = (name: string, kind: FileQuestion["kind"], suggest: string, id = `${kind}:${name}`) =>
    question(id, { kind, suggest, about: { name } as FileQuestion["about"] });
  const names = ["Asha", "Bina", "Chaya", "Dev"];
  const several = names.map((n) => about(n, "person", "one"));
  const limits = names.slice(0, 3).map((n) => about(n, "limit", "enter"));
  const known = names.map((n) => ({
    ...about(n, "person", `id-${n}`, `known:${n}`),
    choices: [{ value: `id-${n}`, name: n, name_hi: "", note: "" }],
  }));
  const unclear = about("Esha", "person", "");
  const all = [question("group:a"), ...several, ...limits, ...known, unclear];

  const { many, single } = askedOnce(all);
  assert.deepEqual(many.map((m) => [m.what, m.questions.length]), [["one", 4], ["known", 4]]);
  assert.deepEqual(single.map((q) => q.id), ["group:a", ...limits.map((q) => q.id), "person:Esha"]);
  // One group, three limits, one unclear name, and two cards for the many.
  assert.equal(openCards(all, {}), 7);
  const said = Object.fromEntries(several.map((q) => [q.id, "one"]));
  assert.equal(openCards(all, said), 6);
  assert.equal(openCards(all, { ...said, [several[0].id]: "" }), 7);
});

test("a name about which file and site do not agree is decided alone", () => {
  const known = ["Asha", "Bina", "Chaya", "Dev", "Esha"].map((name) =>
    question(`person:${name}`, {
      kind: "person",
      about: { name, differs: name === "Esha" ? "Sitapur" : undefined },
      choices: [
        { value: "1", name, name_hi: "", note: "Rampur" },
        { value: "new", name: "", name_hi: "", note: "" },
      ],
      suggest: "1",
    }),
  );
  const { many, single } = askedOnce(known);
  assert.deepEqual(many.map((m) => [m.what, m.questions.length]), [["known", 4]]);
  assert.deepEqual(single.map((q) => q.about.name), ["Esha"]);
});

test("the file is read again only when an answer is new", () => {
  const all = [question("a", { answer: "x" }), question("c", { needed: false, suggest: "keep" })];
  assert.equal(answeredSince(all, { a: "x" }), false);
  assert.equal(answeredSince(all, { a: "x", c: "keep" }), false);
  assert.equal(answeredSince(all, { a: "y" }), true);
  assert.equal(answeredSince(all, { a: "x", c: "out" }), true);
});

test("what was unclear becomes text for whoever wrote the file", () => {
  const text = asText(made(), {
    intro: "Please correct:",
    place: (l) => `${l.sheet} ${l.line}`,
    why: (c) => c,
    note: (n) => `${n.code} ${n.what ?? ""} ${n.value ?? ""}`.trim(),
  });
  assert.equal(
    text,
    [
      "Please correct:",
      "",
      "stand_in:",
      "- Men 9: A",
      "- Men 10: B",
      "",
      "- Rope pull, Men, Lions: team_short",
      "- Table game, Singles, Bina Seven: not_understood phone 12",
    ].join("\n"),
  );
  assert.equal(asText({ games: [], left: [] }, { intro: "x", place: () => "", why: () => "", note: () => "" }), "");
});
