/** Spec 069: the monitor. What runs at each place, and what comes next there. */
import type { MatchRow } from "./find-match.ts";

/** One court, board or stage; without a planned place it is the whole game. */
export interface Spot {
  key: string;
  gameSlug: string;
  title: string;
  place: string;
  live: MatchRow[];
  next: MatchRow | null;
  /** How many are still to come here, with `next`. */
  left: number;
}

const byName = (a: Spot, b: Spot) =>
  `${a.title} ${a.place}`.localeCompare(`${b.title} ${b.place}`, undefined, { numeric: true });
const FAR = "9";
const begins = (r: MatchRow) => r.time ?? (r.day || FAR);
/** A match whose sides nobody knows yet tells nobody anything. */
const isKnown = (r: MatchRow) => r.kind !== "match" || r.names.some(Boolean);

/**
 * `now`: places where something runs, always in the same order, so that nobody has to look for them again.
 * `next`: places that wait, the earliest first. Places where all is over are in neither.
 */
export function spotsOf(rows: readonly MatchRow[], game = ""): { now: Spot[]; next: Spot[] } {
  const spots = new Map<string, Spot>();
  for (const r of rows) {
    // Lunch or a welcome is shown only while it goes on.
    const alone = !r.gameSlug;
    if (r.state === "finished" || (game && r.gameSlug !== game) || (alone && r.state !== "live")) continue;
    const key = alone ? r.id : `${r.gameSlug}|${r.place}`;
    const spot = spots.get(key) ?? {
      key,
      gameSlug: r.gameSlug,
      title: r.game || r.names[0] || r.place,
      place: r.place,
      live: [],
      next: null,
      left: 0,
    };
    spots.set(key, spot);
    if (r.state === "live") {
      spot.live.push(r);
      continue;
    }
    spot.left += 1;
    if (!isKnown(r)) continue;
    // Whoever was told "starts soon" is at the place already.
    const first = spot.next;
    if (!first || (r.soon && !first.soon) || (r.soon === first.soon && begins(r) < begins(first))) spot.next = r;
  }
  const all = [...spots.values()];
  return {
    now: all.filter((s) => s.live.length > 0).sort(byName),
    next: all
      .filter((s) => s.live.length === 0 && s.next)
      .sort((a, b) => begins(a.next!).localeCompare(begins(b.next!)) || byName(a, b)),
  };
}
