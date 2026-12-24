/** What a member may do, from their role list. Only for showing the way: the server decides. */

export type RoleLike = { role: string; scope_festival_id?: string | null; scope_module_id?: string | null; scope_item_id?: string | null };

const RUNS_GAMES = new Set(["EVENT_ADMIN", "MATCH_STARTER", "MATCH_SCORER", "STAGE"]);

/**
 * Whether this person has work in Control of this event (spec 046). Only for showing the way there:
 * the server decides about every tap. Helpers of one game count for any event, because a role list
 * names the game and not its event. Without `festivalId` any event counts.
 */
export function worksInControl(
  roles: readonly RoleLike[] | null | undefined,
  isAdmin: boolean,
  festivalId: string | null | undefined,
): boolean {
  if (isAdmin) return true;
  return (roles ?? []).some(
    (r) =>
      RUNS_GAMES.has(r.role) &&
      (!festivalId || r.scope_module_id || !r.scope_festival_id || r.scope_festival_id === festivalId),
  );
}

/** Scores single matches and nothing else: the bell leads there, and Control needs no button (056). */
export function onlyScoresMatches(roles: readonly RoleLike[] | null | undefined): boolean {
  const work = (roles ?? []).filter((r) => r.role !== "MEMBER");
  return work.length > 0 && work.every((r) => r.role === "MATCH_SCORER");
}

/** Whether an admin gave this person this one match or race (ADR 0021). */
export function scoresThis(roles: readonly RoleLike[] | null | undefined, itemId: string): boolean {
  return (roles ?? []).some((r) => r.role === "MATCH_SCORER" && r.scope_item_id === itemId);
}

/**
 * The words on the staff button of one match, or nothing. Whoever only starts matches is not offered
 * a result, and the scorer of one match gets no button at the others.
 */
export function matchButton(
  roles: readonly RoleLike[] | null | undefined,
  leads: boolean,
  matchId: string,
  status: string,
): "startOrResult" | "result" | "start" | null {
  if (status !== "SCHEDULED" && status !== "IN_PROGRESS") return null;
  if (leads || scoresThis(roles, matchId)) return status === "IN_PROGRESS" ? "result" : "startOrResult";
  return status === "SCHEDULED" && (roles ?? []).some((r) => r.role === "MATCH_STARTER") ? "start" : null;
}

/**
 * Whether this person may say "Starts soon". The scorer of one match starts, scores and finishes it,
 * and the server refuses more. `leads`: a site admin or event admin of this event.
 */
export function mayAnnounce(roles: readonly RoleLike[] | null | undefined, leads: boolean): boolean {
  return leads || (roles ?? []).some((r) => r.role === "MATCH_STARTER");
}
