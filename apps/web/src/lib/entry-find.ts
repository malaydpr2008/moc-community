/** Search in the list of one group (the page of a game in the workspace). Pure: tested in plain Node. */
import { hasWords, searchText, wordsOf } from "./find-words.ts";

interface Player {
  member_id?: string | null;
  display_name?: string;
  village_unit?: string;
}

export interface Findable extends Player {
  team_members?: readonly Player[];
}

export interface Found<T> {
  entry: T;
  /** Its number in the whole list, from 1. */
  number: number;
  /** The players of a team who were meant, by their place in `team_members`. */
  players: ReadonlySet<number>;
}

const NOBODY: ReadonlySet<number> = new Set();

/**
 * Every word has to fit the same person, or the name of the team: "Asha Joshi" does not find a team with an Asha and
 * another Joshi. `known`: what staff can also search by, for each member: the name in the other script, phone and number.
 */
export function findEntries<T extends Findable>(entries: readonly T[], typed: string, known?: (member: string) => string | undefined): Found<T>[] {
  const words = wordsOf(typed);
  const all = entries.map((entry, i) => ({ entry, number: i + 1, players: NOBODY }));
  if (!words.length) return all;
  const fits = (p: Player) => hasWords(searchText([p.display_name, p.village_unit, p.member_id && known?.(p.member_id)]), words);
  return all.flatMap((row) => {
    const players = new Set((row.entry.team_members ?? []).flatMap((p, i) => (fits(p) ? [i] : [])));
    return players.size || fits(row.entry) ? [{ ...row, players }] : [];
  });
}
