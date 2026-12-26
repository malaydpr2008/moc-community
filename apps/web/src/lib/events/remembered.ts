/** Spec 075: what a page had on the screen when somebody left it. The way back leads to the same place. */
import { AWAY_MS } from "./coverage.ts";

/** A memory for one kind of thing. Every match or photo that somebody opens is a page of its own, with a key of its own. */
export function remembered<T>() {
  const kept = new Map<string, { what: T; at: number }>();
  return {
    get(key: string, now = Date.now()): T | null {
      const found = kept.get(key);
      return found && now - found.at < AWAY_MS ? found.what : null;
    },
    set(key: string, what: T, now = Date.now()) {
      for (const [other, { at }] of kept) if (now - at >= AWAY_MS) kept.delete(other);
      kept.set(key, { what, at: now });
    },
    count: () => kept.size,
  };
}
