import type { Metadata } from "next";

import type { FestivalList } from "@moc-community/api-client";

import { formatDateRange } from "@/lib/events/dates";
import { absoluteUrl, fetchPublicJson, getSite, SITE_URL } from "@/lib/site/server";
import { previewDescription } from "@/lib/share-text";
import { mediaPath, siteAbout, siteName, sitePlatformLine, siteTagline } from "@/lib/site/shared";
import { pick, pickField } from "@/lib/pick";

const DEFAULT_OG_IMAGE = {
  url: "/og-default.png",
  width: 1200,
  height: 630,
};

export function truncateWordSafe(text: string, maxLength: number): string {
  const clean = text.replace(/\s+/g, " ").trim();
  if (clean.length <= maxLength) return clean;
  const sliced = clean.slice(0, Math.max(1, maxLength - 1));
  const lastSpace = sliced.lastIndexOf(" ");
  const cut = lastSpace > Math.floor(maxLength * 0.6) ? sliced.slice(0, lastSpace) : sliced;
  return `${cut.replace(/[,;:\-–—]+$/, "").trim()}…`;
}

export function buildCanonicalUrl(locale: string, path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  if (locale === "hi") {
    return normalizedPath === "/" ? `${SITE_URL}/hi` : `${SITE_URL}/hi${normalizedPath}`;
  }
  return normalizedPath === "/" ? SITE_URL : `${SITE_URL}${normalizedPath}`;
}

/** The samaj's name, description and share picture, all from the site settings (spec 015 FR-008). */
export async function getBrand(locale: string) {
  const site = await getSite();
  const isHindi = locale === "hi";
  const name = siteName(site, locale);
  const described = siteTagline(site, locale) || siteAbout(site, locale);
  return {
    site,
    isHindi,
    siteName: name,
    ogLocale: isHindi ? "hi_IN" : "en_IN",
    defaultDescription: truncateWordSafe(
      described ||
        (isHindi ? `${name} — कार्यक्रम, परिणाम और समाचार।` : `${name} — events, results and news.`),
      160,
    ),
    platformLine: sitePlatformLine(site, locale),
    ogImage: absoluteUrl(site.coverUrl),
  };
}

/**
 * A page's title, description, links and share preview. Give the title without the samaj's name: the
 * layout's title template adds it, and share previews get it here. `isHome` uses the name alone.
 */
export async function buildPageMetadata(options: {
  locale: string;
  path: string;
  title: string;
  description?: string;
  image?: string | null;
  isHome?: boolean;
}): Promise<Metadata> {
  const brand = await getBrand(options.locale);
  const pageTitle = truncateWordSafe(options.title, 60);
  const title = options.isHome ? brand.siteName : `${pageTitle} | ${brand.siteName}`;
  const description = truncateWordSafe(options.description || brand.defaultDescription, 160);
  // What a shared link shows in WhatsApp also says what this website is (spec 036 FR-010).
  const shared = previewDescription(description, brand.platformLine, truncateWordSafe);
  const url = buildCanonicalUrl(options.locale, options.path);
  const image = options.image || brand.ogImage;
  const images = image ? [{ url: image, alt: title }] : [{ ...DEFAULT_OG_IMAGE, alt: title }];

  return {
    title: options.isHome ? { absolute: brand.siteName } : pageTitle,
    description,
    alternates: {
      canonical: url,
      languages: {
        en: buildCanonicalUrl("en", options.path),
        hi: buildCanonicalUrl("hi", options.path),
      },
    },
    openGraph: {
      type: "website",
      siteName: brand.siteName,
      locale: brand.ogLocale,
      url,
      title,
      description: shared,
      images,
    },
    twitter: {
      card: "summary_large_image",
      title,
      description: shared,
      images: images.map((i) => i.url),
    },
  };
}

interface PublicModuleSummary {
  name?: string;
  name_hi?: string;
  rules_summary?: string;
  rules_summary_hi?: string;
  description?: string;
  kind?: string;
}

/** The organization that runs the event, then what is said about it, or its days and place. */
function eventSummary(locale: string, data: FestivalList): string {
  const about =
    pickField(locale, data, "description") ||
    [formatDateRange(locale, data.start_date, data.end_date), pickField(locale, data, "venue")]
      .filter(Boolean)
      .join(", ");
  const organization = pick(locale, data.organizer_name, data.organizer_name_hi);
  return [about.includes(organization) ? "" : organization, about].filter(Boolean).join(" · ");
}

/** Share preview of an event page or one of its sub-pages (spec 015 FR-002). */
export async function buildFestivalMetadata(
  locale: string,
  slug: string,
  section?: { path: string; title: string },
): Promise<Metadata> {
  const { isHindi } = await getBrand(locale);
  const path = `/events/${slug}${section ? `/${section.path}` : ""}`;
  const data = await fetchPublicJson<FestivalList>(`/api/v1/festivals/${encodeURIComponent(slug)}/`);

  const eventTitle = pickField(locale, data, "title");
  if (!data || !eventTitle || data.is_published === false) {
    return buildPageMetadata({ locale, path, title: isHindi ? "कार्यक्रम" : "Event" });
  }

  const head = section ? `${section.title} — ${eventTitle}` : eventTitle;
  return buildPageMetadata({
    locale,
    path,
    title: head,
    description: eventSummary(locale, data) || undefined,
    image: absoluteUrl(mediaPath(data.cover_url)),
  });
}

export async function buildModuleMetadata(
  locale: string,
  slug: string,
  moduleSlug: string,
): Promise<Metadata> {
  const { isHindi } = await getBrand(locale);
  const path = `/events/${slug}/activities/${moduleSlug}`;
  const [fest, mod] = await Promise.all([
    fetchPublicJson<FestivalList>(`/api/v1/festivals/${encodeURIComponent(slug)}/`),
    fetchPublicJson<PublicModuleSummary>(
      `/api/v1/festivals/${encodeURIComponent(slug)}/modules/${encodeURIComponent(moduleSlug)}/`,
    ),
  ]);

  const festTitle = pickField(locale, fest, "title");
  const modName = pickField(locale, mod, "name");
  if (!fest || !festTitle || fest.is_published === false || !mod || !modName) {
    return buildPageMetadata({ locale, path, title: isHindi ? "कार्यक्रम" : "Event" });
  }

  const kindLabel =
    mod.kind === "CULTURAL" || mod.kind === "PARTICIPATION"
      ? isHindi
        ? "प्रस्तुतियाँ और परिणाम"
        : "Line-up and results"
      : isHindi
        ? "ड्रॉ, अंक तालिका और लाइव स्कोर"
        : "Draws, tables and live scores";

  return buildPageMetadata({
    locale,
    path,
    title: `${modName} — ${festTitle}`,
    description:
      pickField(locale, mod, "rules_summary") ||
      mod.description?.trim() ||
      `${modName} · ${festTitle} · ${kindLabel}`,
    image: absoluteUrl(mediaPath(fest.cover_url)),
  });
}
