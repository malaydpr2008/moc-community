/**
 * The site's menus in one place (spec 015, spec 022, and spec 038: the event decides the menu).
 * No imports, so plain Node can test it.
 * Gallery joins the menus when spec 014 adds it.
 */

export type NavKey =
  | "home"
  | "event"
  | "participants"
  | "schedule"
  | "news"
  | "results"
  | "info"
  | "events"
  | "allEvents"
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
}

/** The event the visitor is looking at: the one in the address, else the current one. */
export interface NavEvent {
  slug: string;
  isCurrent: boolean;
  sections: { schedule?: boolean; news?: boolean; winners?: boolean; info?: boolean } | null;
}

export interface NavInput {
  event: NavEvent | null;
  signedIn: boolean;
  isStaff: boolean;
}

export interface Navigation {
  /** Computer header menu: the same places as the phone bar, without "Me" (it has its own button). */
  main: NavItem[];
  /** Phone bottom bar: at most five places. When the event fills all five, Me is the first in the ☰ menu. */
  bottom: NavItem[];
  /** ☰ menu: everything else. */
  more: NavItem[];
  /** Profile menu of a signed-in member. */
  profile: NavItem[];
}

const BAR_PLACES = 5;

export function eventBase(slug: string): string {
  return `/events/${slug}`;
}

/** The current event lives on the first page of the site; every other event on its own page. */
export function eventHomeHref(event: Pick<NavEvent, "slug" | "isCurrent">): string {
  return event.isCurrent ? "/" : eventBase(event.slug);
}

export function buildNavigation(input: NavInput): Navigation {
  const { event } = input;
  const about: NavItem = { key: "about", href: "/about" };
  const members: NavItem = { key: "members", href: "/members" };
  const me: NavItem = { key: "me", href: input.signedIn ? "/me" : "/auth/login" };

  let main: NavItem[];
  let more: NavItem[];
  if (event) {
    const base = eventBase(event.slug);
    // Schedule, News and Results appear by themselves once there is something in them (spec 038,
    // FR-006). Five places fit on a phone: with all three, Me makes room (spec 079).
    main = [
      { key: "event", href: eventHomeHref(event) },
      ...(event.sections?.schedule ? [{ key: "schedule" as const, href: `${base}/schedule` }] : []),
      ...(event.sections?.news ? [{ key: "news" as const, href: `${base}/news` }] : []),
      { key: "participants", href: `${base}/participants` },
      ...(event.sections?.winners ? [{ key: "results" as const, href: `${base}/winners` }] : []),
    ];
    more = [
      ...(event.isCurrent ? [] : [{ key: "home" as const, href: "/" }]),
      ...(event.sections?.info ? [{ key: "info" as const, href: `${base}/info` }] : []),
      { key: "allEvents", href: "/events" },
      { key: "winners", href: "/winners" },
      about,
      members,
    ];
  } else {
    main = [
      { key: "home", href: "/" },
      { key: "events", href: "/events" },
      { key: "winners", href: "/winners" },
    ];
    more = [about, members];
  }

  const profile: NavItem[] = input.signedIn
    ? [
        { key: "me", href: "/me" },
        { key: "myEntries", href: "/me#my-entries" },
        members,
        ...(input.isStaff ? [{ key: "workspace" as const, href: "/work" }] : []),
      ]
    : [];

  const room = main.length < BAR_PLACES;
  return { main, bottom: room ? [...main, me] : main, more: room ? more : [me, ...more], profile };
}

/** The badge: only without internet, or when a change is left on this phone or was refused (ADR 0022). */
export function showSyncBadge(input: {
  isOnline: boolean;
  leftCount: number;
}): boolean {
  return !input.isOnline || input.leftCount > 0;
}

export function isActivePath(pathname: string, href: string): boolean {
  const path = href.split("#")[0] ?? href;
  if (path === "/") return pathname === "/";
  return pathname === path || pathname.startsWith(`${path}/`);
}

/** The slug in an event page's address, or null anywhere else. */
export function eventSlugOf(pathname: string): string | null {
  const m = /^\/events\/([^/]+)/.exec(pathname);
  if (!m?.[1]) return null;
  try {
    return decodeURIComponent(m[1]);
  } catch {
    return m[1];
  }
}

const EVENT_PLACE: Record<string, NavKey> = {
  participants: "participants",
  people: "participants",
  schedule: "schedule",
  monitor: "schedule",
  matches: "schedule",
  news: "news",
  winners: "results",
  results: "results",
};

/** Which place of the menu the visitor is in. */
export function activeNavKey(pathname: string, event: NavEvent | null): NavKey | null {
  if (pathname === "/me" || pathname.startsWith("/me/") || pathname.startsWith("/auth/")) return "me";
  if (event) {
    if (pathname === "/") return event.isCurrent ? "event" : null;
    if (eventSlugOf(pathname) !== event.slug) return null;
    const rest = pathname.split("/")[3] ?? "";
    return EVENT_PLACE[rest] ?? "event";
  }
  if (pathname === "/") return "home";
  if (isActivePath(pathname, "/events")) return "events";
  if (isActivePath(pathname, "/winners")) return "winners";
  return null;
}

/** Where the back arrow of the phone goes; null on a first page and in the workspace. */
export function backHref(pathname: string, event: NavEvent | null): string | null {
  if (pathname === "/" || isActivePath(pathname, "/work")) return null;
  const slug = eventSlugOf(pathname);
  if (slug) {
    const home = event?.slug === slug ? eventHomeHref(event) : eventBase(slug);
    const [, , , place, sub] = pathname.split("/");
    if (!place) return event?.slug === slug && event.isCurrent ? "/" : "/events";
    if (place === "people" || (place === "participants" && sub)) return `${eventBase(slug)}/participants`;
    if (place === "matches") return `${eventBase(slug)}/schedule`;
    if ((place === "news" || place === "winners") && sub) return `${eventBase(slug)}/${place}`;
    if (place === "digitize" && sub) return `${eventBase(slug)}/digitize`;
    return home;
  }
  const [, top, sub] = pathname.split("/");
  // The page of one member, one game's statistics and so on go back to their list.
  if (sub && (top === "stats" || top === "members" || top === "me")) return `/${top}`;
  return "/";
}
