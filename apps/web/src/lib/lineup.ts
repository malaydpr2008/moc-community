/** Spec 017 Part C: picking a side's playing players (pure helpers). */

export type Lineup = { players: string[]; captain: string; keeper: string };

/** Tick or untick a player; a new player goes to the end of the order. Refuses past the limit. */
export function togglePlayer(lineup: Lineup, id: string, limit: number | null | undefined): Lineup {
  if (lineup.players.includes(id)) {
    return {
      players: lineup.players.filter((p) => p !== id),
      captain: lineup.captain === id ? "" : lineup.captain,
      keeper: lineup.keeper === id ? "" : lineup.keeper,
    };
  }
  if (limit && lineup.players.length >= limit) return lineup;
  return { ...lineup, players: [...lineup.players, id] };
}

/** Move a picked player one place up (-1) or down (+1) in the batting order. */
export function movePlayer(lineup: Lineup, id: string, step: -1 | 1): Lineup {
  const i = lineup.players.indexOf(id);
  const j = i + step;
  if (i < 0 || j < 0 || j >= lineup.players.length) return lineup;
  const players = [...lineup.players];
  [players[i], players[j]] = [players[j], players[i]];
  return { ...lineup, players };
}

/** Make a picked player the captain or keeper (tap again to clear). */
export function setMark(lineup: Lineup, mark: "captain" | "keeper", id: string): Lineup {
  if (!lineup.players.includes(id)) return lineup;
  return { ...lineup, [mark]: lineup[mark] === id ? "" : id };
}

/** Start an empty XI from the squad's own captain and wicket-keeper roles. */
export function startFromSquad(
  squad: ReadonlyArray<{ member_id?: string | null; roles?: string[] }>,
  limit: number | null | undefined,
): Lineup {
  const ids = squad.map((m) => m.member_id).filter((id): id is string => Boolean(id));
  const players = limit ? ids.slice(0, limit) : ids;
  const holder = (code: string) =>
    squad.find((m) => m.member_id && players.includes(m.member_id) && m.roles?.includes(code))?.member_id ?? "";
  return { players, captain: holder("captain"), keeper: holder("keeper") };
}

/** Which fields changed, for the sync queue. */
export function changedFields(before: Lineup, after: Lineup): Array<keyof Lineup> {
  const out: Array<keyof Lineup> = [];
  if (before.players.join() !== after.players.join()) out.push("players");
  if (before.captain !== after.captain) out.push("captain");
  if (before.keeper !== after.keeper) out.push("keeper");
  return out;
}
