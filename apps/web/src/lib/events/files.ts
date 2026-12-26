/** Spec 076: what the page "Import and export" makes of a check. Nothing here asks the server. */

import type {
  FileCheck,
  FileGame,
  FileGroup,
  FileLeft,
  FileNote,
  FilePerson,
  FileQuestion,
  FileTeam,
} from "@moc-community/api-client";

/** The id of a question to the chosen answer. */
export type Answers = Record<string, string>;

/** The four ways to look at a check. */
export type FileView = "changes" | "look" | "left" | "all";
export const VIEWS: readonly FileView[] = ["changes", "look", "left", "all"];

/** Said so that everybody knows it. Nobody has to do anything about it: too many games were a question. */
const ONLY_SAID = new Set([
  "written_as",
  "written_otherwise",
  "page_from_before",
  "no_team_pages",
  "letters_go",
  "gets_a_card",
  "over_limit",
]);

export const needsLook = (notes: readonly FileNote[]): boolean => notes.some((n) => !ONLY_SAID.has(n.code));

/** In the order in which they are said. */
const THINGS = ["games", "groups", "teams", "players", "entries"] as const;
export const COUNTED: readonly string[] = ["new", "changed"].flatMap((s) => THINGS.map((t) => `${t}_${s}`));

type Counts = Record<string, number>;

/** What the file adds and changes, without what is nothing. */
export const counted = (counts: Counts): string[] => COUNTED.filter((name) => (counts[name] ?? 0) > 0);

/** Teams and entries that the site has already just like this. */
export const unchanged = (counts: Counts): number => (counts.teams_same ?? 0) + (counts.entries_same ?? 0);

export const nothingToSave = (counts: Counts): boolean => counted(counts).length === 0;

// --- Answers -------------------------------------------------------------------------------------

/** What counts when nothing is answered: only a question that saving does not wait for has it. */
const byItself = (q: FileQuestion): string => (q.needed ? "" : q.suggest);

export const answerTo = (q: FileQuestion, answers: Answers): string => answers[q.id] || byItself(q);

export const openQuestions = (questions: readonly FileQuestion[], answers: Answers): FileQuestion[] =>
  questions.filter((q) => !answerTo(q, answers));

/** An answer that the last check did not know yet: the file has to be read once more. */
export const answeredSince = (questions: readonly FileQuestion[], answers: Answers): boolean =>
  questions.some((q) => answerTo(q, answers) !== (q.answer || byItself(q)));

/** Every open question with a suggestion gets it. What is answered stays. */
export function takeSuggestions(questions: readonly FileQuestion[], answers: Answers): Answers {
  const more = questions.filter((q) => !answers[q.id] && q.suggest).map((q) => [q.id, q.suggest]);
  return { ...answers, ...Object.fromEntries(more) };
}

/** Questions that differ only by the name. "one": it stands in several places of the list. "known":
 * the site has somebody of this name. "limit": more games than the event allows. */
export type SameQuestion = "one" | "known" | "limit";

export interface Asked {
  /** One card for all of them. */
  many: { what: SameQuestion; questions: FileQuestion[] }[];
  single: FileQuestion[];
}

/** From so many on they are asked once: the final list of a whole event has dozens. */
const MANY = 4;

function sameQuestion(q: FileQuestion): SameQuestion | null {
  if (q.kind === "limit") return "limit";
  // The file and the site do not agree about this name: everybody has to be looked at alone.
  if (q.kind !== "person" || !q.suggest || q.about.differs) return null;
  if (q.suggest === "one") return "one";
  return q.choices.some((c) => c.value === q.suggest && (c.name || c.name_hi)) ? "known" : null;
}

export function askedOnce(questions: readonly FileQuestion[]): Asked {
  const many = (["one", "known", "limit"] as const)
    .map((what) => ({ what, questions: questions.filter((q) => sameQuestion(q) === what) }))
    .filter((group) => group.questions.length >= MANY);
  const inside = new Set(many.flatMap((group) => group.questions));
  return { many, single: questions.filter((q) => !inside.has(q)) };
}

/** How many cards still wait for an answer. */
export function openCards(questions: readonly FileQuestion[], answers: Answers): number {
  const { many, single } = askedOnce(questions.filter((q) => q.needed));
  const waits = (some: readonly FileQuestion[]) => openQuestions(some, answers).length;
  return many.filter((group) => waits(group.questions) > 0).length + waits(single);
}

// --- What is shown -------------------------------------------------------------------------------

type Keep = (notes: readonly FileNote[], status: string) => boolean;

const KEEPS: Record<"changes" | "look", Keep> = {
  changes: (_, status) => status !== "same",
  look: (notes) => needsLook(notes),
};

/** A team stays whole when one of its players is meant: a name alone says little. */
const keepsTeam = (team: FileTeam, keep: Keep): boolean =>
  keep(team.notes, team.status) || team.players.some((p) => keep(p.notes, p.status));

function groupFor(group: FileGroup, keep: Keep): FileGroup | null {
  const teams = group.teams.filter((t) => keepsTeam(t, keep));
  const entries = group.entries.filter((e: FilePerson) => keep(e.notes, e.status));
  if (!teams.length && !entries.length && !keep(group.notes, group.status)) return null;
  return { ...group, teams, entries };
}

/** The games of a check with only what belongs to this view. */
export function gamesFor(check: Pick<FileCheck, "games">, view: FileView): FileGame[] {
  if (view === "left") return [];
  if (view === "all") return check.games;
  const keep = KEEPS[view];
  return check.games.flatMap((game) => {
    const groups = game.groups.map((g) => groupFor(g, keep)).filter((g) => g !== null);
    return groups.length || keep(game.notes, game.status) ? [{ ...game, groups }] : [];
  });
}

/** How many games, groups, teams and entries have something to look at. */
export function toLookAt(check: Pick<FileCheck, "games">): number {
  const one = (notes: readonly FileNote[]) => Number(needsLook(notes));
  let n = 0;
  for (const game of check.games) {
    n += one(game.notes);
    for (const group of game.groups) {
      n += one(group.notes) + group.entries.reduce((k, e) => k + one(e.notes), 0);
      n += group.teams.filter((t) => keepsTeam(t, KEEPS.look)).length;
    }
  }
  return n;
}

/** Lines that are rightly left out: nothing is missing without them. The API knows the same three. */
const REMARKS: ReadonlySet<string> = new Set(["title", "total", "same_team"]);

/** How many lines were not taken although they may say something. */
export const missingLines = (left: readonly FileLeft[]): number => left.filter((line) => !REMARKS.has(line.why)).length;

/** Lines that were not taken, by reason. Titles, sums and other remarks come last. */
export function leftByReason(left: readonly FileLeft[]): { why: string; lines: FileLeft[] }[] {
  const by = new Map<string, FileLeft[]>();
  for (const line of left) by.set(line.why, [...(by.get(line.why) ?? []), line]);
  return [...by].map(([why, lines]) => ({ why, lines })).sort((a, b) => Number(REMARKS.has(a.why)) - Number(REMARKS.has(b.why)));
}

// --- For the AI model that wrote the file --------------------------------------------------------

export interface Words {
  intro: string;
  /** "Sheet Men, line 14". */
  place: (line: { sheet: string; line: number }) => string;
  why: (code: string) => string;
  note: (note: FileNote) => string;
}

/** Everything that was unclear, as text: whoever wrote the file can correct it with this. */
export function asText(check: Pick<FileCheck, "games" | "left">, words: Words): string {
  const out: string[] = [];
  for (const { why, lines } of leftByReason(check.left)) {
    if (REMARKS.has(why)) continue;
    out.push("", `${words.why(why)}:`, ...lines.map((l) => `- ${words.place(l)}: ${l.text}`));
  }
  const notes: string[] = [];
  const say = (where: string, list: readonly FileNote[]) => {
    for (const n of list) if (!ONLY_SAID.has(n.code)) notes.push(`- ${where}: ${words.note(n)}`);
  };
  for (const game of gamesFor(check, "look")) {
    say(game.name, game.notes);
    for (const group of game.groups) {
      const here = `${game.name}, ${group.name}`;
      say(here, group.notes);
      for (const team of group.teams) {
        say(`${here}, ${team.name}`, team.notes);
        for (const p of team.players) say(`${here}, ${team.name}, ${p.name}`, p.notes);
      }
      for (const p of group.entries) say(`${here}, ${p.name}`, p.notes);
    }
  }
  if (notes.length) out.push("", ...notes);
  return out.length ? [words.intro, ...out].join("\n") : "";
}
