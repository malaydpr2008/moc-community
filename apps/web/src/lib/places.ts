/** Spec 081: who came first, second and third in a game that nobody counts. */

export interface PlaceRow {
  id: string;
  rank: number;
  /** A remark from before, such as a time. It stays as it is. */
  note?: string;
}

export const RANKS = [1, 2, 3] as const;

/** So many may share one place. The server says the same. */
export const MOST_SHARED = 4;

const withRank = (rows: readonly PlaceRow[], rank: number) => rows.filter((r) => r.rank === rank);

export const rankIsFull = (rows: readonly PlaceRow[], rank: number): boolean => withRank(rows, rank).length >= MOST_SHARED;

/** A tap on 1, 2 or 3 beside a name. The same number again takes it back, another one moves the name. */
export function tapRank(rows: readonly PlaceRow[], id: string, rank: number): PlaceRow[] {
  const mine = rows.find((r) => r.id === id);
  if (mine?.rank === rank) return rows.filter((r) => r.id !== id);
  if (rankIsFull(rows, rank)) return [...rows];
  return [...rows.filter((r) => r.id !== id), { ...mine, id, rank }];
}

export const hasFirst = (rows: readonly PlaceRow[]): boolean => withRank(rows, 1).length > 0;

export function samePlaces(a: readonly PlaceRow[], b: readonly PlaceRow[]): boolean {
  const key = (rows: readonly PlaceRow[]) => rows.map((r) => `${r.rank}/${r.id}`).sort().join();
  return key(a) === key(b);
}

/** The numbers beside the names of a table. Whoever is level with the one above in everything has the
 * same number, for the order of the names wins nothing. */
export function tablePlaces(rows: readonly { tie_break?: string }[]): number[] {
  const places: number[] = [];
  rows.forEach((_, i) => places.push(i > 0 && rows[i - 1].tie_break === "name" ? places[i - 1] : i + 1));
  return places;
}

/** "Asha, Bela and Chand", as the language says it. */
export const namesTogether = (locale: string, names: readonly string[]): string =>
  new Intl.ListFormat(locale === "hi" ? "hi" : "en-GB", { type: "conjunction" }).format(names);

/** The names by place, for one line under the list. A place that nobody has is left out. */
export function byRank(rows: readonly PlaceRow[], nameOf: (id: string) => string): { rank: number; names: string[] }[] {
  return RANKS.map((rank) => ({ rank, names: withRank(rows, rank).map((r) => nameOf(r.id)).filter(Boolean) })).filter((x) => x.names.length > 0);
}
