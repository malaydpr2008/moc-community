/** Spec 039: the addresses of the event page in the workspace, and the small rules of its pages. */

export type DeskPage = "today" | "entries" | "games" | "game" | "winners" | "files" | "schedule" | "settings" | "more";
export type EntriesPart = "requests" | "people" | "lists";
export type FilesPart = "in" | "out" | "past" | "remove";
export type GamePart = "entries" | "draw" | "matches" | "winners" | "settings";

const PAGES: readonly DeskPage[] = ["today", "entries", "games", "game", "winners", "files", "schedule", "settings", "more"];
const ENTRIES: readonly EntriesPart[] = ["requests", "people", "lists"];
export const FILES_PARTS: readonly FilesPart[] = ["in", "out", "past", "remove"];
const PARTS: readonly GamePart[] = ["entries", "draw", "matches", "winners", "settings"];

/** The pages beside the event page that stand in the same frame. Control and the papers have their own. */
const FRAMED = new Set(["", "admins", "awards", "games", "news", "news/new", "paperwork", "people", "plan", "volunteers"]);

/** The event whose menu stands around this page, or null. The path comes without the language. */
export function deskSlug(pathname: string): string | null {
  const found = /^\/work\/events\/([^/]+)(?:\/(.*?))?\/?$/.exec(pathname);
  if (!found || found[1] === "new" || !FRAMED.has(found[2] ?? "")) return null;
  return decodeURIComponent(found[1]);
}

const PART_OF_PATH: Record<string, string> = { people: "entries", games: "games", plan: "schedule" };

/** Which line of the menu is lit. */
export function deskPlace(pathname: string, tab: DeskPage): string {
  const rest = /^\/work\/events\/[^/]+\/([^/]+)/.exec(pathname)?.[1];
  if (rest) return PART_OF_PATH[rest] ?? rest;
  return tab === "game" ? "games" : tab;
}

export interface DeskView {
  page: DeskPage;
  entries: EntriesPart;
  files: FilesPart;
  game: string;
  group: string;
  part: GamePart;
  /** The line of the settings that stands open, or "edit" for the old schedule editor. */
  open: string;
}

const known = <T extends string>(list: readonly T[], raw: string | null, other: T): T =>
  list.find((x) => x === raw) ?? other;

export function readDesk(params: { get(name: string): string | null }): DeskView {
  const page = known(PAGES, params.get("tab"), "today");
  const game = params.get("game") ?? "";
  return {
    page: page === "game" && !game ? "games" : page,
    entries: known(ENTRIES, params.get("part"), "requests"),
    files: known(FILES_PARTS, params.get("part"), "in"),
    game,
    group: params.get("group") ?? "",
    part: known(PARTS, params.get("part"), "entries"),
    open: params.get("open") ?? (params.get("part") === "edit" ? "edit" : ""),
  };
}

const base = (slug: string) => `/work/events/${encodeURIComponent(slug)}`;

export function deskHref(slug: string, page: DeskPage = "today", more: Record<string, string | null | undefined> = {}): string {
  const query = new URLSearchParams();
  if (page !== "today") query.set("tab", page);
  for (const [name, value] of Object.entries(more)) if (value) query.set(name, value);
  const text = query.toString();
  return `${base(slug)}${text ? `?${text}` : ""}`;
}

export const gameHref = (slug: string, game: string, part: GamePart = "entries", group?: string | null): string =>
  deskHref(slug, "game", { game, group, part: part === "entries" ? "" : part });

export interface DeskModule {
  slug?: string;
  categories: readonly { id: string }[];
}

/**
 * Where an address of the page before spec 039 leads now. People keep such links in messages, and the
 * browser keeps them on phones. Null: the address is right as it is.
 */
export function oldAddress(
  slug: string,
  params: { get(name: string): string | null },
  hash: string,
  modules: readonly DeskModule[] | null,
): string | null {
  const tab = params.get("tab");
  if (params.get("excel") === "1" || hash === "#registration-excel") return deskHref(slug, "files");
  if (hash.startsWith("#category-")) {
    if (!modules) return null;
    const group = hash.slice("#category-".length);
    const game = modules.find((m) => m.categories.some((c) => c.id === group));
    return game?.slug ? gameHref(slug, game.slug, "entries", group) : deskHref(slug, "games");
  }
  if (tab === "details") return deskHref(slug, "settings");
  if (tab === "requests") return deskHref(slug, "entries");
  if (tab === "lists" || tab === "brackets") return deskHref(slug, "games");
  return null;
}

export interface DeskGroup {
  id: string;
  registrations_count?: number;
  matches_count?: number;
}

export type GameState = "empty" | "noDraw" | "ready" | "live" | "finished";

export interface DrawnGroup {
  id: string;
  entries: number;
  needs_draw: boolean;
  drawn: boolean;
}

export interface PlacesGroup extends DrawnGroup {
  /** One after the other on a stage. */
  stage: boolean;
  has_winners: boolean;
}

/** Nobody counts in this group: it ends with a first, second and third place (spec 081). */
export const onlyPlaces = (g: DrawnGroup): boolean => !g.needs_draw && !g.drawn;

/** These groups, by what is left to do. A stage programme gets places only if its organizers want them. */
export function gamesWithPlaces<T extends PlacesGroup>(groups: readonly T[]): Record<"open" | "done" | "stage" | "empty", T[]> {
  const found = groups.filter(onlyPlaces);
  const open = found.filter((g) => !g.has_winners && g.entries > 0);
  return {
    open: open.filter((g) => !g.stage),
    done: found.filter((g) => g.has_winners),
    stage: open.filter((g) => g.stage),
    empty: found.filter((g) => !g.has_winners && g.entries === 0),
  };
}

/** What is missing in one game, by the groups of the event's overview. */
export function gameState(
  liveStatus: string | undefined,
  groups: readonly DrawnGroup[],
): { state: GameState; missing: number } {
  const missing = groups.filter((g) => g.needs_draw && !g.drawn && g.entries > 0).length;
  if (liveStatus === "COMPLETED") return { state: "finished", missing: 0 };
  if (liveStatus === "LIVE") return { state: "live", missing };
  if (missing) return { state: "noDraw", missing };
  return { state: groups.some((g) => g.entries > 0) ? "ready" : "empty", missing: 0 };
}

/** The groups that wait for a draw, by game, the fullest first. */
export function gamesWithoutDraw<T extends DrawnGroup & { module_slug: string }>(groups: readonly T[]): { slug: string; groups: T[] }[] {
  const by = new Map<string, T[]>();
  for (const g of groups) {
    if (!g.needs_draw || g.drawn || g.entries === 0) continue;
    by.set(g.module_slug, [...(by.get(g.module_slug) ?? []), g]);
  }
  const people = (list: readonly T[]) => list.reduce((n, g) => n + g.entries, 0);
  return [...by].map(([slug, list]) => ({ slug, groups: list })).sort((a, b) => people(b.groups) - people(a.groups));
}

/** The date in full, "Wednesday 23 December", for a day written as YYYY-MM-DD. */
export function dayInWords(locale: string, iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return new Intl.DateTimeFormat(locale === "hi" ? "hi-IN" : "en-IN", {
    weekday: "long",
    day: "numeric",
    month: "long",
    timeZone: "UTC",
  })
    .format(new Date(Date.UTC(y ?? 1970, (m ?? 1) - 1, d ?? 1)))
    .replace(",", "");
}
