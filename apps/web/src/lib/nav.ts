/**
 * The site's menus in one place (spec 015 US4, FR-004, FR-005). No imports, so plain Node can test it.
 * News and Gallery join the menus when specs 013 and 014 add them.
 */

export type NavKey =
  | "home"
  | "currentEvent"
  | "events"
  | "winners"
  | "stats"
  | "about"
  | "members"
  | "me"
  | "myEntries"
  | "workspace";

export interface NavItem {
  key: NavKey;
  href: string;
  /** The event's name, for the current-event item; other items use their translated label. */
  label?: string;
}

export interface NavInput {
  currentEvent: { slug: string; title: string; shortName?: string | null } | null;
  signedIn: boolean;
  isStaff: boolean;
}

export interface Navigation {
  /** Computer header menu. */
  main: NavItem[];
  /** Phone bottom bar (five places at most). */
  bottom: NavItem[];
  /** Phone ☰ menu. */
  more: NavItem[];
  /** Profile menu of a signed-in member. */
  profile: NavItem[];
}

const MAX_MENU_LABEL = 24;

export function shortenLabel(text: string, max = MAX_MENU_LABEL): string {
  const clean = text.replace(/\s+/g, " ").trim();
  return clean.length <= max ? clean : `${clean.slice(0, max - 1).trimEnd()}…`;
}

/** The event's short name for the phone bar: its short name, else its first word. */
export function eventShortName(event: { title: string; shortName?: string | null }): string {
  const short = event.shortName?.trim();
  if (short) return shortenLabel(short, 12);
  return shortenLabel(event.title.trim().split(/\s+/)[0] ?? event.title, 12);
}

export function buildNavigation(input: NavInput): Navigation {
  const home: NavItem = { key: "home", href: "/" };
  const events: NavItem = { key: "events", href: "/events" };
  const stats: NavItem = { key: "stats", href: "/stats" };
  const winners: NavItem = { key: "winners", href: "/winners" };
  const about: NavItem = { key: "about", href: "/about" };
  const members: NavItem = { key: "members", href: "/members" };
  const me: NavItem = { key: "me", href: input.signedIn ? "/me" : "/auth/login" };

  const event = input.currentEvent;
  const main: NavItem[] = [home];
  const bottom: NavItem[] = [home];
  if (event) {
    const href = `/events/${event.slug}`;
    main.push({ key: "currentEvent", href, label: shortenLabel(event.title) });
    bottom.push({ key: "currentEvent", href, label: eventShortName(event) });
  }
  main.push(events, winners, stats, about);
  bottom.push(events, stats, me);

  const more: NavItem[] = [winners, about, stats, members];

  const profile: NavItem[] = input.signedIn
    ? [
        { key: "me", href: "/me" },
        { key: "myEntries", href: "/me#my-entries" },
        members,
        ...(input.isStaff ? [{ key: "workspace" as const, href: "/work" }] : []),
      ]
    : [];

  return { main, bottom, more, profile };
}

/** The sync badge: staff always; everyone else only when something waits to be sent or they are offline. */
export function showSyncBadge(input: {
  isStaff: boolean;
  isOnline: boolean;
  pendingCount: number;
}): boolean {
  return input.isStaff || !input.isOnline || input.pendingCount > 0;
}

export function isActivePath(pathname: string, href: string): boolean {
  const path = href.split("#")[0] ?? href;
  if (path === "/") return pathname === "/";
  return pathname === path || pathname.startsWith(`${path}/`);
}
