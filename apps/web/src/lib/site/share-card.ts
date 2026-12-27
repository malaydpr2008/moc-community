/** Spec 078: the card of a link (`events/share-card.ts`), made of what a visitor without sign-in gets right now. */
import { createHash } from "node:crypto";

import type { CoverageLink, FestivalDetail, LiveFeed, MatchScorecard, NewsPost, PersonCard, ProgrammeCard } from "@moc-community/api-client";
import { getTranslations } from "next-intl/server";
import { cache } from "react";

import type { ShareCard } from "@/lib/events/card-layout";
import { linkPath, type LinkKind } from "@/lib/events/coverage-api";
import { eventState } from "@/lib/events/dates";
import { newsPostPath } from "@/lib/events/news-api";
import { organizationOf } from "@/lib/events/organization";
import {
  type Around,
  eventCard,
  type LinkCard,
  liveCard,
  matchCard,
  newsCard,
  personCard,
  photoCard,
  programmeCard,
  winnersCard,
} from "@/lib/events/share-card";
import { keep } from "@/lib/kept";
import { pickField } from "@/lib/pick";
import { fetchPicture, fetchPublicJson, getSite, SITE_URL } from "@/lib/site/server";
import { mediaPath, siteName, sitePlatformLine } from "@/lib/site/shared";

export const CARD_KINDS = ["news", "matches", "photos", "winners", "people", "activities", "event"] as const;
export type CardKind = (typeof CARD_KINDS)[number];

/** What the preview of a link shows: `buildPageMetadata` puts it into the head of the page. */
export interface Shared extends Omit<LinkCard, "picture"> {
  /** Its address. */
  picture: string;
}

const api = (slug: string) => `/api/v1/festivals/${encodeURIComponent(slug)}`;

/** Always the newest: a link that somebody sends after the match must have the result. */
export const loadMatch = cache((id: string) => fetchPublicJson<MatchScorecard>(`/api/v1/matches/${encodeURIComponent(id)}/scorecard/`, 0));

/** A message stays as it was sent, so what it says is never older than some seconds. */
const answers = keep<unknown>({ most: 400, ms: 5_000 });
const fresh = <T>(path: string) => answers(path, () => fetchPublicJson<T>(path, 0)) as Promise<T | null>;

export const loadNews = cache((id: string) => fresh<NewsPost>(newsPostPath(id)));

/** One photo, or the winners of one group. */
export const loadLink = cache((slug: string, kind: LinkKind, id: string) => fresh<CoverageLink>(linkPath(slug, kind, id)));

const loadEvent = cache(async (locale: string, slug: string) => {
  const [site, detail, say] = await Promise.all([getSite(), fetchPublicJson<FestivalDetail>(`${api(slug)}/`, 30), getTranslations({ locale })]);
  const organization = organizationOf(detail, site);
  const around: Around = {
    locale,
    say,
    event: pickField(locale, detail, "title"),
    logo: organization.picture,
    foot: [siteName(site, locale), sitePlatformLine(site, locale)],
    now: new Date(),
    over: eventState(detail?.start_date, detail?.end_date).kind === "finished",
  };
  return { detail, organization, around };
});

/** What the link says, or null when there is no such thing (any more). `id` of an event: "live" or "about". */
export const linkCard = cache(async (locale: string, slug: string, kind: CardKind, id: string): Promise<LinkCard | null> => {
  const { detail, organization, around } = await loadEvent(locale, slug);
  if (kind === "matches") {
    const match = await loadMatch(id);
    // A game outside of an event has only the name that comes with it.
    return match && matchCard(match, { ...around, event: around.event || pickField(locale, match, "festival_title") });
  }
  if (!detail || !around.event) return null;
  if (kind === "news") {
    const post = await loadNews(id);
    return post && newsCard(post, around);
  }
  if (kind === "people") {
    const person = await fresh<PersonCard>(`${api(slug)}/people/${encodeURIComponent(id)}/card/`);
    return person && personCard(person, around);
  }
  if (kind === "activities") {
    const programme = await fresh<ProgrammeCard>(`${api(slug)}/modules/${encodeURIComponent(id)}/card/`);
    return programme && programmeCard(programme, around);
  }
  if (kind === "event") {
    const live = id === "live" ? await loadLive(locale, slug) : null;
    return live ?? eventCard(detail, organization, mediaPath(detail.cover_url), around);
  }
  const link = await loadLink(slug, kind, id);
  return link && (kind === "photos" ? photoCard : winnersCard)(link, around);
});

/** What is on in the event right now, for the link to the front page; null when nothing is. */
const loadLive = cache(async (locale: string, slug: string): Promise<LinkCard | null> => {
  const { detail, around } = await loadEvent(locale, slug);
  if (!detail || !around.event || around.over) return null;
  return liveCard(await fresh<LiveFeed>(`${api(slug)}/live/`), around);
});

/** Part of the address, so that nobody who keeps pictures by their address shows an old one. */
const markOf = (what: unknown) => createHash("sha1").update(JSON.stringify(what)).digest("hex").slice(0, 10);

function shared(card: LinkCard | null, ...where: [locale: string, slug: string, kind: CardKind, id: string]): Shared | null {
  return card && { ...card, picture: `${SITE_URL}/cards/${where.map(encodeURIComponent).join("/")}.jpg?v=${markOf(card.picture)}` };
}

/** For the head of a page. The picture itself is drawn only when a phone asks for it. */
export async function sharedOf(locale: string, slug: string, kind: CardKind, id: string): Promise<Shared | null> {
  return shared(await linkCard(locale, slug, kind, id), locale, slug, kind, id);
}

export async function sharedLive(locale: string, slug: string): Promise<Shared | null> {
  return shared(await loadLive(locale, slug), locale, slug, "event", "live");
}

// ---- The pictures ------------------------------------------------------------------------------

/** A photo that somebody takes down must be gone after a minute (docs/adr/0026). */
const pictures = keep<Buffer>({ most: 40, ms: 60_000, atOnce: 2 });

/** Loaded only for a picture: the pages themselves need nothing that draws. */
const drawing = () => import("@/lib/site/card-picture");

export const pictureOf = (card: ShareCard): Promise<Buffer> => pictures(markOf(card), async () => (await drawing()).drawCard(card, fetchPicture));

/** The picture of the site, small enough for WhatsApp. */
export const sitePicture = (path: string): Promise<Buffer> =>
  pictures(path, async () => {
    const picture = await fetchPicture(path);
    if (!picture) throw new Error("The picture of the site did not come.");
    return (await drawing()).smallPicture(picture);
  });
