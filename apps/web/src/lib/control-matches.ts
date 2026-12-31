import type { ControlGame, ControlLastStep, ControlMatch, ControlMatches, ControlPlace, ControlStep } from "@moc-community/api-client";

import type { WaitingTap } from "./control.ts";
import { hasWords, searchText, wordsOf } from "./find-words.ts";

/** Spec 057: every match for the event admins, its state, its steps, and what still waits on this phone. */

export type ShownMatch = ControlMatch & { waiting?: boolean };
export type MatchTab = "all" | "live" | "upcoming" | "finished" | "missing" | "asked";

const MATCH_TAPS = new Set(["START", "READY", "RESULT", "NOT_HERE", "BACK", "REOPEN"]);

function tapped(match: ShownMatch, tap: WaitingTap): ShownMatch {
  const { kind, data: raw, made_at } = tap.payload;
  const data = (raw ?? {}) as Record<string, unknown>;
  const at = String(made_at ?? tap.created_at);
  const done = match.status === "DONE";
  // Nobody else sees the tap yet, so the names of the steps stay as the server knows them.
  const with_ = (more: Partial<ShownMatch>): ShownMatch => ({ ...match, ...more, waiting: true });
  const finished = (more: Partial<ShownMatch>) =>
    with_({ status: "DONE", state: "FINISHED", ended_at: at, soon_at: null, ready_at: null, missing: false, reason: "", ...more });

  if (kind === "REOPEN") {
    if (!done) return match;
    const live = match.counted || match.started_at !== null;
    return with_({
      status: live ? "LIVE" : "READY",
      state: match.counted ? "SCORING" : live ? "LIVE" : "UPCOMING",
      winner: "",
      level: false,
      walkover: false,
      missing: false,
      reason: "",
      ended_at: null,
      posted: false,
      score: match.counted ? match.score : "",
    });
  }
  if (kind === "RESULT") {
    if (data.later) return done ? match : finished({ missing: true, winner: "", level: false, score: "" });
    if (done && !match.missing) return match;
    const winner = data.winner === "A" || data.winner === "B" ? data.winner : "";
    return finished({
      winner,
      level: "winner" in data && !winner,
      score: typedScore(data.score) || match.score,
      reason: String(data.note ?? ""),
    });
  }
  if (done) return match;
  if (kind === "NOT_HERE") {
    if (data.side === "BOTH" && data.close) return finished({ winner: "", level: false, walkover: true, score: "" });
    if (data.side === "BOTH") return with_({ status: "ASIDE", state: "UPCOMING", started_at: null, ready_at: null, soon_at: null });
    return finished({ winner: data.side === "A" ? "B" : "A", walkover: true });
  }
  if (kind === "START") return with_({ status: "LIVE", state: "LIVE", started_at: at });
  if (kind === "BACK") return with_({ status: "READY", state: "UPCOMING" });
  return with_({ ready_at: at, soon_at: announcedFor(at, data.minutes) });
}

function typedScore(raw: unknown): string {
  const score = (raw ?? {}) as { sets?: { a: number; b: number }[]; score_a?: number; score_b?: number };
  if (score.sets?.length) return score.sets.map((s) => `${s.a}-${s.b}`).join(", ");
  return score.score_a === undefined ? "" : `${score.score_a} – ${score.score_b}`;
}

/** About when an announced match begins. */
export const announcedFor = (at: string, minutes: unknown): string =>
  new Date(Date.parse(at) + (Number(minutes) || 15) * 60_000).toISOString();

export function matchesWithWaiting(matches: readonly ControlMatch[], taps: readonly WaitingTap[]): ShownMatch[] {
  const undone = new Set(taps.filter((x) => x.payload.undone === true).map((x) => x.entity_id));
  const open = taps
    .filter((x) => x.payload.undone !== true && !undone.has(x.entity_id) && x.payload.match_id && MATCH_TAPS.has(String(x.payload.kind)))
    .sort((a, b) => a.created_at.localeCompare(b.created_at));
  if (!open.length) return [...matches];
  const byMatch = new Map<string, WaitingTap[]>();
  for (const tap of open) byMatch.set(String(tap.payload.match_id), [...(byMatch.get(String(tap.payload.match_id)) ?? []), tap]);
  return matches.map((m) => (byMatch.get(m.id) ?? []).reduce<ShownMatch>(tapped, m));
}

const LAST = "9";
const byPlan = (a: ControlMatch, b: ControlMatch) =>
  (a.soon_at ?? a.planned_at ?? LAST).localeCompare(b.soon_at ?? b.planned_at ?? LAST);

/** Live first, then what comes next, then what is over with the newest first. */
export function inOrder<T extends ControlMatch>(matches: readonly T[]): T[] {
  const live = matches.filter((m) => m.status === "LIVE").sort((a, b) => (a.started_at ?? "").localeCompare(b.started_at ?? ""));
  const coming = matches.filter((m) => m.status === "READY" || m.status === "ASIDE");
  const known = coming.filter((m) => m.sides_known).sort(byPlan);
  const over = matches.filter((m) => m.status === "DONE").sort((a, b) => (b.ended_at ?? "").localeCompare(a.ended_at ?? ""));
  return [...live, ...known, ...coming.filter((m) => !m.sides_known).sort(byPlan), ...over];
}

const TAB_STATUS: Record<Exclude<MatchTab, "all" | "missing" | "asked">, readonly ControlMatch["status"][]> = {
  live: ["LIVE"],
  upcoming: ["READY", "ASIDE"],
  finished: ["DONE"],
};

export const inTab = (m: ControlMatch, tab: MatchTab): boolean =>
  tab === "all" ||
  (tab === "missing" ? m.missing : tab === "asked" ? m.asked > 0 && !m.scorer : TAB_STATUS[tab].includes(m.status));

export function findMatches<T extends ControlMatch>(
  matches: readonly T[],
  games: readonly ControlGame[],
  by: { text: string; game: string },
): T[] {
  const words = wordsOf(by.text);
  const names = new Map(games.map((g) => [g.id, `${g.name} ${g.name_hi}`]));
  return matches.filter(
    (m) =>
      (!by.game || m.module_id === by.game) &&
      (!words.length ||
        hasWords(
          searchText([
            names.get(m.module_id),
            ...[m.side_a, m.side_b, m.group_name, m.group_name_hi, m.round_label, m.round_label_hi, m.place, m.place_hi],
          ]),
          words,
        )),
  );
}

/** A match of the list as the place it belongs to, for the buttons and names that Control uses everywhere. */
export function placeOf(match: ControlMatch, data: Pick<ControlMatches, "games">): ControlPlace {
  const game = data.games.find((g) => g.id === match.module_id);
  return {
    key: match.place_key,
    kind: "MATCHES",
    module_id: match.module_id,
    module_name: game?.name ?? "",
    module_name_hi: game?.name_hi ?? "",
    module_slug: "",
    module_live: "LIVE",
    name: match.place,
    name_hi: match.place_hi,
    items: [match],
    left: 0,
    done: 0,
  };
}

/** Which sentence tells this step, and the names in it. */
export function stepWords(step: ControlStep | ControlLastStep): { key: string; scorer: ControlStep["who"] } {
  const none = { key: step.kind as string, scorer: null };
  // Spec 063: a site admin changed an earlier result, and this match with it.
  if (step.kind === "REOPEN" && step.note === "AGAIN") return { key: "AGAIN", scorer: null };
  // Spec 068: an admin said that it had not begun.
  if (step.kind === "REOPEN" && step.note === "MISTAKE") return { key: "MISTAKE", scorer: null };
  if (step.kind === "CORRECT" && step.note === "NAMES") return { key: "NAMES", scorer: null };
  if (step.kind !== "FINISH") return none;
  if (step.note === "LATER" || step.note === "NO_SCORE") return { key: "NO_SCORE", scorer: null };
  if (step.note === "NOBODY") return { key: "NOBODY", scorer: null };
  if (step.note === "WALKOVER") return { key: "WALKOVER", scorer: null };
  const scorers = "scorers" in step ? step.scorers : [];
  if (!scorers.length) return none;
  if (scorers.some((s) => s.id === step.who?.id)) return { key: "BOTH", scorer: null };
  return { key: "TWO", scorer: scorers[scorers.length - 1] ?? null };
}
