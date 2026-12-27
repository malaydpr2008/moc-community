export type ActivityTabKey = "participants" | "bracket" | "standings" | "matches";

/**
 * Returns the public activity page tab bar order with Participants always first.
 */
export function orderActivityTabs(format: string | undefined): ActivityTabKey[] {
  const normalized = (format ?? "").toUpperCase();
  if (normalized === "KNOCKOUT" || normalized === "GROUPS_KNOCKOUT") {
    return ["participants", "bracket", "matches"];
  }
  if (normalized === "ROUND_ROBIN") {
    return ["participants", "standings", "matches"];
  }
  return ["participants", "matches"];
}

/**
 * The group a game page opens on: the one that is on now, else the first that somebody entered.
 * A group without entries is a poor first thing to see.
 */
export function firstGroup<T extends { on_now?: boolean; registrations_count?: number }>(groups: readonly T[]): T | undefined {
  return groups.find((g) => g.on_now) ?? groups.find((g) => g.registrations_count) ?? groups[0];
}

/**
 * Chooses the default active tab on a public activity page:
 * - valid `requestedTab` wins
 * - else `participants` before a draw is locked or any match/performance exists
 * - else the competition tab (`bracket`, `standings`, or `matches`)
 */
export function resolveDefaultActivityTab(opts: {
  format?: string;
  requestedTab?: string | null;
  drawLocked: boolean;
  matchesCount: number;
  performancesCount: number;
}): ActivityTabKey {
  const tabs = orderActivityTabs(opts.format);
  const requested = (opts.requestedTab ?? "").trim().toLowerCase();
  if (requested && tabs.includes(requested as ActivityTabKey)) {
    return requested as ActivityTabKey;
  }
  if (!opts.drawLocked && opts.matchesCount === 0 && opts.performancesCount === 0) {
    return "participants";
  }
  if (tabs.includes("bracket")) return "bracket";
  if (tabs.includes("standings")) return "standings";
  return "matches";
}
