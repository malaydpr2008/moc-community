/** Spec 012 Part B: a knockout's matches grouped into rounds, in the reader's language. */

import { pick } from "./pick.ts";

export type BracketMatch = {
  round_number?: number;
  round_label?: string;
  round_label_hi?: string;
  stage?: string;
  bracket_position?: number | null;
};

export type BracketRound<T> = {
  key: string;
  round: number;
  label: string;
  third: boolean;
  matches: T[];
};

/** Rounds in order; the 3rd-place match is its own last round. Labels fall back to `roundWord(n)`. */
export function bracketRounds<T extends BracketMatch>(
  matches: T[],
  locale: string,
  roundWord: (n: number) => string,
): BracketRound<T>[] {
  const groups = new Map<string, BracketRound<T>>();
  for (const m of matches) {
    const third = m.stage === "THIRD";
    const round = m.round_number || 1;
    const key = third ? "third" : `r${round}`;
    let group = groups.get(key);
    if (!group) {
      const label =
        pick(locale, m.round_label, m.round_label_hi) || roundWord(round);
      group = {
        key,
        round: third ? Number.MAX_SAFE_INTEGER : round,
        label,
        third,
        matches: [],
      };
      groups.set(key, group);
    }
    group.matches.push(m);
  }
  return [...groups.values()]
    .sort((a, b) => a.round - b.round)
    .map((g) => ({
      ...g,
      matches: [...g.matches].sort(
        (a, b) => (a.bracket_position ?? 0) - (b.bracket_position ?? 0),
      ),
    }));
}

/** Print page size: up to 16 places on A4, more on A3 (SC-003). */
export function printSize(firstRoundMatches: number): "A4" | "A3" {
  return firstRoundMatches * 2 <= 16 ? "A4" : "A3";
}
