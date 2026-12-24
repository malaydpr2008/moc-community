/** Spec 063 FR-012: a side that nobody knows yet says which match it comes from. */

export interface CameFrom {
  /** The loser of a semi-final plays for the third place. */
  who: "winner" | "loser";
  round: string;
  round_hi: string;
  /** "Semi-final 2"; 0 when the round has only one match. */
  number: number;
}

interface Drawn {
  id: string;
  category_id: string;
  stage?: string;
  round_label?: string;
  round_label_hi?: string;
  round_number?: number;
  bracket_position?: number | null;
  next_match_id?: string | null;
  next_match_slot?: string;
}

/** "Semi-final" has a number when there are more of them in the same draw. */
export function roundNumbers(matches: readonly Drawn[]): Map<string, number> {
  const count = new Map<string, number>();
  const key = (m: Drawn) => `${m.category_id}|${m.round_label ?? ""}`;
  // Matches of groups and leagues have no way to a next one, and their rounds are not places in a draw.
  const tree = matches.filter((m) => m.next_match_id && m.bracket_position);
  for (const m of tree) count.set(key(m), (count.get(key(m)) ?? 0) + 1);
  return new Map(tree.filter((m) => (count.get(key(m)) ?? 0) > 1).map((m) => [m.id, m.bracket_position as number]));
}

/** For each match: where its side A and its side B come from, if a match decides it. */
export function cameFrom(matches: readonly Drawn[]): Map<string, [CameFrom | null, CameFrom | null]> {
  const numbers = roundNumbers(matches);
  const byId = new Map(matches.map((m) => [m.id, m]));
  const thirds = new Map(matches.filter((m) => m.stage === "THIRD").map((m) => [m.category_id, m]));
  const out = new Map<string, [CameFrom | null, CameFrom | null]>();
  const put = (id: string, slot: string | undefined, from: CameFrom) => {
    if (slot !== "A" && slot !== "B") return;
    const sides = out.get(id) ?? [null, null];
    sides[slot === "A" ? 0 : 1] = from;
    out.set(id, sides);
  };
  for (const m of matches) {
    const next = m.next_match_id ? byId.get(m.next_match_id) : undefined;
    if (!next) continue;
    const from = { round: m.round_label ?? "", round_hi: m.round_label_hi ?? "", number: numbers.get(m.id) ?? 0 };
    put(next.id, m.next_match_slot, { who: "winner", ...from });
    const third = next.next_match_id ? undefined : thirds.get(m.category_id);
    if (third) put(third.id, m.next_match_slot, { who: "loser", ...from });
  }
  return out;
}
