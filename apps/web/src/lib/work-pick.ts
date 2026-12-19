/** Spec 021: Workspace → Events remembers the chosen event, game and group on this device. */

export type WorkPick = { event?: string; game?: string; group?: string };

const KEY = "work.events.pick";

export function readPick(): WorkPick {
  try {
    const raw = globalThis.localStorage?.getItem(KEY);
    const value = raw ? (JSON.parse(raw) as unknown) : null;
    return value && typeof value === "object" ? (value as WorkPick) : {};
  } catch {
    return {};
  }
}

export function writePick(pick: WorkPick): void {
  try {
    globalThis.localStorage?.setItem(KEY, JSON.stringify(pick));
  } catch {
    // Private mode or full storage: the page still works, it just forgets.
  }
}

/** Keep the current choice if it still exists, else the saved one, else the fallback. */
export function choose(ids: string[], current: string, saved: string | undefined, fallback: string): string {
  if (current && ids.includes(current)) return current;
  if (saved && ids.includes(saved)) return saved;
  return fallback;
}

/** An existing game made from this preset (same name or slug), so we open it instead of adding it twice. */
export function existingGame<T extends { id: string; name?: string; slug?: string }>(
  games: T[],
  presetKey: string,
  presetName: string,
): T | undefined {
  const name = presetName.trim().toLowerCase();
  return games.find(
    (g) =>
      (g.name ?? "").trim().toLowerCase() === name ||
      new RegExp(`^${presetKey.replace(/[^a-z0-9_-]/gi, "")}(-\\d+)?$`).test(g.slug ?? ""),
  );
}
