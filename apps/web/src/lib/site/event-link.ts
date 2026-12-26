import type { CoverageLink, FestivalList } from "@moc-community/api-client";
import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { cache } from "react";

import { linkHref, linkPath, type LinkKind } from "@/lib/events/coverage-api";
import { entryPhotoPath } from "@/lib/events/entry-photos-api";
import { cardTitle, placesOf } from "@/lib/events/link-words";
import { pickField } from "@/lib/pick";
import { buildPageMetadata } from "@/lib/seo/metadata";
import { absoluteUrl, fetchPublicJson } from "@/lib/site/server";
import { mediaPath } from "@/lib/site/shared";

/** One photo, or the winners of one group, for its own page and for the preview of its link. */
export const loadLink = cache((slug: string, kind: LinkKind, id: string) => fetchPublicJson<CoverageLink>(linkPath(slug, kind, id), 15));

/**
 * What a message with the link shows. The preview stays in WhatsApp also when a photo is taken down, so it has only a
 * photo that somebody chose for everybody. Such a page is for those who have the link, not for search engines.
 */
export async function linkMetadata(locale: string, slug: string, kind: LinkKind, id: string): Promise<Metadata> {
  const [link, event, say] = await Promise.all([
    loadLink(slug, kind, id),
    fetchPublicJson<FestivalList>(`/api/v1/festivals/${encodeURIComponent(slug)}/`),
    getTranslations({ locale }),
  ]);
  const title = event && event.is_published !== false ? pickField(locale, event, "title") : "";
  const about = await buildPageMetadata({
    locale,
    path: linkHref(slug, kind, id),
    title: link ? cardTitle(link.card, locale, say) : title || say(kind === "photos" ? "photos.title" : "coverage.winners"),
    description: [link ? placesOf(link.card, locale, say) : "", link ? title : ""].filter(Boolean).join(" · "),
    image: absoluteUrl(link?.chosen ? entryPhotoPath(id, true) : title ? mediaPath(event?.cover_url) : null),
  });
  return { ...about, robots: { index: false, follow: false } };
}
