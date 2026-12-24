/** Spec 056: the rules of the bell. The server says what concerns this person; nothing is stored there. */

interface Alert {
  id: string;
  kind: string;
}

const MOST_KEPT = 60;

export const seenKey = (memberId: string) => `moc:alerts-seen:${memberId}`;

export function readSeen(raw: string | null): string[] {
  try {
    const found: unknown = JSON.parse(raw ?? "[]");
    return Array.isArray(found) ? found.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

/** The number on the bell: lines this person has not looked at yet. */
export function unseen(items: readonly Alert[], seen: readonly string[]): number {
  return items.filter((i) => !seen.includes(i.id)).length;
}

/** After the panel was open. The newest stay last; old ones fall out, so the list never grows. */
export function withSeen(seen: readonly string[], items: readonly Alert[]): string[] {
  const now = items.map((i) => i.id);
  return [...seen.filter((id) => !now.includes(id)), ...now].slice(-MOST_KEPT);
}

/** The match that waits for its scorer, for the strip on top of every page. Not where scoring is done. */
export function liveJob<T extends Alert>(items: readonly T[], pathname: string): T | null {
  if (/^\/work\/(score|scorecard|podium)\//.test(pathname) || /\/control$|\/stage\/[^/]+$/.test(pathname)) return null;
  return items.find((i) => i.kind === "SCORE_NOW") ?? null;
}

/** Whole minutes until an announced match, 0 once its time has come. */
export function minutesUntil(at: string, now: number): number {
  return Math.max(0, Math.ceil((Date.parse(at) - now) / 60_000));
}
