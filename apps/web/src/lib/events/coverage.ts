/**
 * Spec 075: the list of the front page on event days. New things come only with a tap, so that nothing moves
 * under the eyes of the reader. What is gone leaves at once, and what was corrected changes in its place.
 * Pure: tested in plain Node.
 */
import type {
  Coverage,
  CoverageCard,
  CoverageKind,
  CoveragePhoto,
  CoverageResult,
  EventNotice,
  LiveFeed,
  LiveItem,
  NewsPost,
} from "@moc-community/api-client";

import { dayOf } from "../live.ts";
import { COMMUNITY_TIME_ZONE } from "./dates.ts";

/** So many cards come at a time. */
export const CARDS = 8;
const MOST = 500;
const MIN = 60_000;
/** After so long away nobody reads on where they stopped. */
export const AWAY_MS = 10 * MIN;

/** What can come and go by itself: one photo, one result, or the whole card. */
const thingsOf = (card: CoverageCard): string[] =>
  card.kind === "PHOTOS" ? card.photos.map((p) => p.id) : card.kind === "RESULTS" ? card.results.map((r) => r.id) : [card.key];

const knownIn = (shown: readonly CoverageCard[]) => new Set(shown.flatMap(thingsOf));

/** Where the last card of the screen is in the answer; -1 when the answer has nothing of the screen. */
function lastKnown(cards: readonly CoverageCard[], known: ReadonlySet<string>): number {
  let last = -1;
  cards.forEach((card, i) => {
    if (thingsOf(card).some((id) => known.has(id))) last = i;
  });
  return last;
}

/** The cards on the screen as the server knows them now. Nothing new comes in, and nothing changes its place. */
export function settle(shown: readonly CoverageCard[], answer: Coverage): CoverageCard[] {
  const cards = answer.cards ?? [];
  const same = new Map(cards.map((card) => [card.key, card]));
  const photos = new Map<string, CoveragePhoto>();
  const results = new Map<string, CoverageResult>();
  // A result is not told twice. It stays here until the card that tells it now is on the screen too. So do the winners of
  // a group, which stand in the story about them.
  const told = new Set<string>();
  for (const card of cards) {
    for (const p of card.photos) photos.set(p.id, p);
    for (const r of card.results) results.set(r.id, r);
    // News that announced a match does not tell how it ended.
    const news = card.news?.kind === "WINNER" || card.news?.kind === "CLOSE" ? card.news : null;
    for (const id of [news?.match_id, card.winners?.final?.id, card.winners?.category_id]) if (id) told.add(id);
  }
  const named = knownIn(cards);
  const reach = answer.more ? Date.parse(cards[cards.length - 1]?.at ?? "") : 0;
  return shown.flatMap((card) => {
    // Below the last card of the answer nobody knows.
    if (Date.parse(card.at) < reach && !thingsOf(card).some((id) => named.has(id))) return [card];
    if (card.kind === "PHOTOS") {
      const left = card.photos.flatMap((p) => photos.get(p.id) ?? []);
      return left.length ? [{ ...card, photos: left }] : [];
    }
    if (card.kind === "RESULTS") {
      const left = card.results.flatMap((r) => results.get(r.id) ?? (told.has(r.id) ? [r] : []));
      return left.length ? [{ ...card, results: left }] : [];
    }
    return same.get(card.key) ?? (card.winners && told.has(card.winners.category_id) && card.kind === "WINNERS" ? [card] : []);
  });
}

export interface Fresh {
  /** One kind, so that the button can name it, or several. */
  kind: CoverageKind | "SEVERAL";
  /** What is new: photos and results by their own id, the others by the key of their card. */
  ids: string[];
}

/** What the server has and the screen has not, above the last card of the screen. `seen` stands elsewhere on the page. */
export function freshIn(shown: readonly CoverageCard[], answer: Coverage | null, seen = ""): Fresh | null {
  const known = knownIn(shown);
  const cards = answer?.cards ?? [];
  const last = lastKnown(cards, known);
  const above = last < 0 ? cards : cards.slice(0, last + 1);
  const things = above.flatMap((card) =>
    thingsOf(card)
      .filter((id) => !known.has(id) && id !== seen)
      .map((id) => ({ id, kind: card.kind })),
  );
  if (!things.length) return null;
  const { kind } = things[0];
  return { kind: things.every((one) => one.kind === kind) ? kind : "SEVERAL", ids: things.map((one) => one.id) };
}

/** What stands below the last card of the screen: it comes by itself while somebody scrolls. */
export function olderIn(shown: readonly CoverageCard[], answer: Coverage | null): CoverageCard[] {
  const cards = answer?.cards ?? [];
  const last = lastKnown(cards, knownIn(shown));
  return last < 0 ? [] : cards.slice(last + 1);
}

/** How many cards to ask for: everything on the screen, what is new above it, and the next ones below. */
export function limitFor(shown: readonly CoverageCard[], answer: Coverage | null): number {
  const known = knownIn(shown);
  const cards = answer?.cards ?? [];
  const above = cards.slice(0, Math.max(0, lastKnown(cards, known))).filter((card) => !thingsOf(card).some((id) => known.has(id)));
  return Math.min(MOST, Math.ceil((shown.length + above.length + CARDS) / CARDS) * CARDS);
}

/**
 * Without some photos, results or whole cards: what stands on top of the page already, and photos that this person has
 * just reported or taken off. The server may still name those for some seconds.
 */
export function leaveOut(cards: readonly CoverageCard[], ids: ReadonlySet<string>): CoverageCard[] {
  if (!ids.size) return [...cards];
  return cards.flatMap((card) => {
    if (ids.has(card.key)) return [];
    const photos = card.photos.filter((p) => !ids.has(p.id));
    const results = card.results.filter((r) => !ids.has(r.id));
    if (photos.length === card.photos.length && results.length === card.results.length) return [card];
    return photos.length || results.length ? [{ ...card, photos, results }] : [];
  });
}

/** The key of its card in the list. */
export const newsKey = (post: Pick<NewsPost, "id">): string => `news-${post.id}`;

/** One story as a card of its own. */
export const newsAsCard = (post: NewsPost): CoverageCard => ({
  key: newsKey(post),
  kind: "NEWS",
  at: post.posted_at ?? "",
  game: post.game,
  game_hi: post.game_hi,
  group: "",
  group_hi: "",
  photos: [],
  results: [],
  winners: null,
  news: post,
  notice: null,
});

/** What is on and comes next, without the match that stands on top of the page. */
export function feedWithout(feed: LiveFeed, ids: ReadonlySet<string>): LiveFeed {
  const others = (items: LiveItem[] | undefined) => (items ?? []).filter((item) => !ids.has(item.id));
  return { ...feed, live: others(feed.live), up_next: others(feed.up_next), just_finished: others(feed.just_finished) };
}

export type Extra = "soon" | "member" | "whatsapp";

/** Where the other cards stand between those of the day: after so many of them, or at the end of a short day. */
export function withExtras(count: number, more: boolean, extras: readonly { name: Extra; after: number }[]): (number | Extra)[] {
  const row: (number | Extra)[] = [];
  for (let i = 0; i <= count; i += 1) {
    for (const extra of extras) if (extra.after === i || (i === count && !more && extra.after > i)) row.push(extra.name);
    if (i < count) row.push(i);
  }
  return row;
}

/**
 * Width over height of the place of a photo. It is kept free before the photo is there, so that nothing jumps.
 * Very tall and very wide ones are cut. An old photo whose size nobody wrote down gets the usual one.
 */
export function frame(ratio: number | null | undefined, least = 0.8): number {
  return Math.min(1.91, Math.max(least, ratio ? ratio / 100 : 4 / 3));
}

/** The people of a card by name, each once: two names, and how many more there are. */
export function namesOf<P extends { number: string }>(photos: readonly P[], name: (photo: P) => string): { names: string[]; more: number } {
  const people = [...new Map(photos.map((p) => [p.number || name(p), name(p)])).values()].filter(Boolean);
  return { names: people.slice(0, 2), more: Math.max(0, people.length - 2) };
}

export type Ago = { unit: "now" } | { unit: "min" | "h"; n: number } | { unit: "clock" };

/** "just now", "5 min ago", "2 h ago", and later the time of the day. */
export function agoOf(iso: string, now: number): Ago {
  const minutes = Math.floor((now - Date.parse(iso)) / MIN);
  if (minutes < 1) return { unit: "now" };
  if (minutes < 60) return { unit: "min", n: minutes };
  return minutes < 6 * 60 ? { unit: "h", n: Math.floor(minutes / 60) } : { unit: "clock" };
}

const LATE = 30 * MIN;
const SOON = 60 * MIN;

export interface Soon {
  /** Within the hour, later today or without a time, or on another day. */
  when: "soon" | "next" | "day";
  day: string;
  items: LiveItem[];
}

/** The next three of one day. A game that is half an hour late and still not on is not coming "soon". */
export function soonOf(next: readonly LiveItem[], now: number): Soon | null {
  const timed = next.filter((i) => i.scheduled_at && Date.parse(i.scheduled_at) > now - LATE);
  if (!timed.length) {
    const items = next.filter((i) => !i.scheduled_at).slice(0, 3);
    return items.length ? { when: "next", day: "", items } : null;
  }
  const first = timed[0].scheduled_at ?? "";
  const day = dayOf(first);
  const when = Date.parse(first) - now < SOON ? "soon" : day === dayOf(new Date(now).toISOString()) ? "next" : "day";
  return { when, day, items: timed.filter((i) => dayOf(i.scheduled_at ?? "") === day).slice(0, 3) };
}

/** An important notice stands red on top for a day. The others are cards of the list. */
export function onTop(notices: readonly EventNotice[], now: number): EventNotice | null {
  return notices.find((n) => n.important && now - Date.parse(n.created_at) < 24 * 60 * MIN) ?? null;
}

/** The key of the card of a notice, as the server writes it. */
export const noticeKey = (notice: Pick<EventNotice, "id"> | null): string => (notice ? `notice-${notice.id}` : "");

/** A visitor reads the words of news whose photo is for members. */
export const seesPhoto = (post: Pick<NewsPost, "photo">, signedIn: boolean): boolean =>
  post.photo === "EVERYONE" || (post.photo === "MEMBERS" && signedIn);

/** "8:20", as the numbers stand on the paper of the day. The part of the day is clear from what is around it. */
export function shortTime(iso: string): string {
  const parts = new Intl.DateTimeFormat("en-GB", { hour: "numeric", minute: "2-digit", hour12: true, timeZone: COMMUNITY_TIME_ZONE }).formatToParts(new Date(iso));
  const of = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  return `${of("hour")}:${of("minute")}`;
}
