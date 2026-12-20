/**
 * Pure helper for offline local knockout bracket preview advancement/clearing (Spec 022 FR-005 / Constitution I).
 * Kept dependency-free so plain Node tests can verify it without IndexedDB.
 */

export interface KnockoutMatchLike {
  id: string;
  status: string;
  winner_side?: string;
  side_a_registration_id?: string | null;
  side_b_registration_id?: string | null;
  side_a_name: string;
  side_b_name: string;
  side_a_seed?: number | null;
  side_b_seed?: number | null;
  next_match_id?: string | null;
  next_match_slot?: string;
}

/**
 * Given a decided or cleared knockout match and its linked `nextMatch`, returns an updated
 * copy of `nextMatch` with the winner propagated (or cleared back to TBD), or `null` when
 * no change applies.
 */
export function applyLocalKnockoutAdvance<T extends KnockoutMatchLike>(
  match: KnockoutMatchLike,
  nextMatch: T | undefined,
): T | null {
  if (!nextMatch) return null;
  const slot = match.next_match_slot;
  if (slot !== "A" && slot !== "B") return null;

  if (match.status === "SCHEDULED") {
    // Only clear the next slot if the next match has not been decided yet.
    if (nextMatch.status !== "SCHEDULED") return null;
    if (slot === "A") {
      return {
        ...nextMatch,
        side_a_registration_id: null,
        side_a_name: "TBD",
        side_a_seed: null,
      };
    }
    return {
      ...nextMatch,
      side_b_registration_id: null,
      side_b_name: "TBD",
      side_b_seed: null,
    };
  }

  if (match.status !== "COMPLETED" && match.status !== "WALKOVER") return null;
  if (match.winner_side !== "A" && match.winner_side !== "B") return null;

  const winnerRegId =
    match.winner_side === "A"
      ? (match.side_a_registration_id ?? null)
      : (match.side_b_registration_id ?? null);
  const winnerName = match.winner_side === "A" ? match.side_a_name : match.side_b_name;
  const winnerSeed =
    match.winner_side === "A" ? (match.side_a_seed ?? null) : (match.side_b_seed ?? null);

  if (slot === "A") {
    return {
      ...nextMatch,
      side_a_registration_id: winnerRegId,
      side_a_name: winnerName,
      side_a_seed: winnerSeed,
    };
  }
  return {
    ...nextMatch,
    side_b_registration_id: winnerRegId,
    side_b_name: winnerName,
    side_b_seed: winnerSeed,
  };
}
