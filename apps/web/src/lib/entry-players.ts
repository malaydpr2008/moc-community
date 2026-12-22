/**
 * Spec 031 FR-005: players added to an entered team by name on a phone, also with no internet.
 * The phone gives the new card its id, so the playing XI and the balls can use it at once; the
 * add waits in the outbox as a `TeamEntryPlayer` item. Pure: tested in plain Node.
 */

export const ENTRY_PLAYER = "TeamEntryPlayer";

export interface QueuedChange {
  entity_type: string;
  entity_id: string;
  payload: Record<string, unknown>;
  created_at: string;
  coalesce_key?: string;
}

interface SquadMember {
  member_id?: string | null;
  display_name: string;
}

/** Why a player can't be added, or null. The server checks the same rules again. */
export function addProblem(x: {
  name: string;
  squadSize: number;
  squadMax?: number | null;
  /** The entry has a team page (a sheet import has none until an Organizer makes one). */
  hasTeamPage: boolean;
  /** Runs the event (Admin or Organizer). */
  organizer: boolean;
  /** Manages this team. */
  manager: boolean;
  /** The group is open, and the first closing time that applies (activity, else event). */
  groupOpen: boolean;
  closesAt?: string | null;
  now: number;
}): "forbidden" | "entries_closed" | "name_needed" | "squad_too_big" | "not_team_entry" | null {
  if (!x.organizer && !x.manager) return "forbidden";
  if (!x.organizer && (!x.groupOpen || (x.closesAt && x.now >= Date.parse(x.closesAt)))) return "entries_closed";
  if (!x.hasTeamPage) return "not_team_entry";
  if (!x.name.trim()) return "name_needed";
  if (x.squadMax && x.squadSize >= x.squadMax) return "squad_too_big";
  return null;
}

/** An entry's squad from the server, plus the players this phone added that still wait to sync. */
export function withWaitingPlayers<T extends SquadMember>(
  registrationId: string,
  members: T[] | undefined,
  waiting: QueuedChange[],
): Array<T | SquadMember> {
  const out: Array<T | SquadMember> = [...(members ?? [])];
  const have = new Set(out.map((m) => m.member_id));
  for (const item of waiting) {
    if (item.entity_type !== ENTRY_PLAYER || item.payload.registration_id !== registrationId) continue;
    if (have.has(item.entity_id)) continue;
    have.add(item.entity_id);
    out.push({ member_id: item.entity_id, display_name: String(item.payload.name ?? "") });
  }
  return out;
}

/**
 * The order to send waiting changes in: oldest first, but a new player goes before everything
 * that may name them, and a match's balls go after the playing XI of that match. (A ball save
 * keeps the time of the first one it replaced, so by time alone it could go too early and be
 * refused for a player the server doesn't know yet.)
 */
export function pushOrder<T extends QueuedChange>(items: T[]): T[] {
  const lastXi = new Map<string, string>();
  for (const i of items) {
    if (i.entity_type !== "MatchLineup") continue;
    const match = String(i.payload.match_id ?? "");
    if (i.created_at > (lastXi.get(match) ?? "")) lastXi.set(match, i.created_at);
  }
  const place = (i: T): [number, string, number] => {
    if (i.entity_type === ENTRY_PLAYER) return [0, i.created_at, 0];
    const xi = i.entity_type === "Match" && i.coalesce_key ? lastXi.get(i.entity_id) : undefined;
    return xi && xi >= i.created_at ? [1, xi, 1] : [1, i.created_at, 0];
  };
  return items
    .map((item) => ({ item, at: place(item) }))
    .sort((a, b) => a.at[0] - b.at[0] || (a.at[1] < b.at[1] ? -1 : a.at[1] > b.at[1] ? 1 : a.at[2] - b.at[2]))
    .map((x) => x.item);
}
