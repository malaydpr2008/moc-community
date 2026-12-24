/** Which events a member may run, from their role list (spec 019 Part D). Pure helpers. */

export type RoleLike = { role: string; scope_festival_id?: string | null; scope_module_id?: string | null; scope_item_id?: string | null };

export const EVENT_SCOPED_ROLES = ["ORGANIZER", "JUDGE", "EDITOR"] as const;

const MANAGERS = new Set(["ADMIN", "ORGANIZER"]);

/** `all` for site-wide Admins and Organizers; otherwise the events they organize (maybe none). */
export function manageScope(roles: readonly RoleLike[] | null | undefined): { all: boolean; eventIds: string[] } {
  const list = (roles ?? []).filter((r) => MANAGERS.has(r.role) && !r.scope_module_id);
  if (list.some((r) => !r.scope_festival_id)) return { all: true, eventIds: [] };
  return { all: false, eventIds: Array.from(new Set(list.map((r) => r.scope_festival_id as string))) };
}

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
  const manages = manageScope(roles);
  if (manages.all || (festivalId ? manages.eventIds.includes(festivalId) : manages.eventIds.length)) return true;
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
 * and the server refuses more. `leads`: an organizer or event admin of this event.
 */
export function mayAnnounce(roles: readonly RoleLike[] | null | undefined, leads: boolean): boolean {
  return leads || (roles ?? []).some((r) => r.role === "MATCH_STARTER");
}

export function canBeLimitedToEvent(role: string): boolean {
  return (EVENT_SCOPED_ROLES as readonly string[]).includes(role);
}

const MEMBER_STAFF = new Set(["ADMIN", "ORGANIZER", "MEMBER_MANAGER"]);

/** Spec 010: Admins, Organizers and Member managers add and edit member cards. */
export function isMemberStaff(roles: readonly RoleLike[] | null | undefined): boolean {
  return (roles ?? []).some((r) => MEMBER_STAFF.has(r.role));
}
