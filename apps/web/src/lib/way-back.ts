/** The way back to where somebody came from, not to a fixed page (spec 072). Kept only while the site is open. */

const LONGEST = 30;

/** The pages in the order they were opened. Back to the page before takes the last one away. */
export function walked(trail: readonly string[], path: string): string[] {
  if (trail.at(-1) === path) return [...trail];
  if (trail.at(-2) === path) return trail.slice(0, -1);
  return [...trail, path].slice(-LONGEST);
}

/** Pages about one thing, reached from many places: a match, a game, a person, one photo or piece of news. */
export function cameFromMany(pathname: string): boolean {
  return /^\/events\/[^/]+\/(matches|activities|people|participants|news|photos|winners)\/./.test(pathname);
}

/** Where to scroll now: the old place once the page is long enough again, or its end when time is up. */
export function scrollNow(wanted: number, longest: number, timeIsUp: boolean): number | null {
  if (longest >= wanted) return wanted;
  return timeIsUp ? Math.max(0, longest) : null;
}
