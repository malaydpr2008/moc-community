import type { Metadata } from "next";

const SITE_URL =
  process.env.NEXT_PUBLIC_SITE_URL?.replace(/\/+$/, "") ||
  "https://community.malayonlineclasses.in";

const INTERNAL_API_BASE = (
  process.env.INTERNAL_API_BASE_URL ||
  "http://api:8000"
).replace(/\/+$/, "");

const OG_IMAGE = {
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

export function getBrandStrings(locale: string) {
  const isHindi = locale === "hi";
  return {
    isHindi,
    siteName: isHindi ? "पंच भट्टमेवाड़ा समाज" : "Panch Bhattmewara Samaj",
    ogLocale: isHindi ? "hi_IN" : "en_IN",
    defaultDescription: isHindi
      ? "पंच भट्टमेवाड़ा समाज — खेल एवं सांस्कृतिक उत्सव, ब्रैकेट, स्कोरिंग और परिणाम।"
      : "Panch Bhattmewara Samaj — Festivals, sports brackets, match scoring, and cultural event results.",
  };
}

export function buildPageMetadata(options: {
  locale: string;
  path: string;
  title: string;
  description: string;
}): Metadata {
  const { siteName, ogLocale } = getBrandStrings(options.locale);
  const title = truncateWordSafe(options.title, 70);
  const description = truncateWordSafe(options.description, 160);
  const url = buildCanonicalUrl(options.locale, options.path);

  return {
    title,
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
      siteName,
      locale: ogLocale,
      url,
      title,
      description,
      images: [
        {
          ...OG_IMAGE,
          alt: title,
        },
      ],
    },
    twitter: {
      card: "summary_large_image",
      title,
      description,
      images: [OG_IMAGE.url],
    },
  };
}

interface PublicFestivalSummary {
  title?: string;
  description?: string;
  start_date?: string | null;
  end_date?: string | null;
  venue?: string | null;
  is_published?: boolean;
}

interface PublicModuleSummary {
  name?: string;
  description?: string;
  kind?: string;
  festival_title?: string;
}

async function fetchPublicJson<T>(apiPath: string): Promise<T | null> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 3000);
  try {
    const res = await fetch(`${INTERNAL_API_BASE}${apiPath}`, {
      signal: controller.signal,
      headers: { Accept: "application/json" },
      next: { revalidate: 60 },
    });
    if (!res.ok) return null;
    return (await res.json()) as T;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

export async function buildFestivalMetadata(locale: string, slug: string): Promise<Metadata> {
  const { isHindi, siteName, defaultDescription } = getBrandStrings(locale);
  const path = `/events/${slug}`;
  const data = await fetchPublicJson<PublicFestivalSummary>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/`
  );

  // Strict draft protection: unpublished or missing slugs fall back to generic community metadata
  if (!data || !data.title || data.is_published === false) {
    return buildPageMetadata({
      locale,
      path,
      title: isHindi ? `सामुदायिक उत्सव | ${siteName}` : `Community Festival | ${siteName}`,
      description: defaultDescription,
    });
  }

  const metaParts: string[] = [];
  if (data.start_date) {
    metaParts.push(data.end_date ? `${data.start_date} – ${data.end_date}` : data.start_date);
  }
  if (data.venue) metaParts.push(data.venue);
  const fallbackSummary = metaParts.length > 0 ? metaParts.join(" · ") : defaultDescription;

  return buildPageMetadata({
    locale,
    path,
    title: `${data.title} | ${siteName}`,
    description: data.description?.trim() || fallbackSummary,
  });
}

export async function buildModuleMetadata(
  locale: string,
  slug: string,
  moduleSlug: string
): Promise<Metadata> {
  const { isHindi, siteName, defaultDescription } = getBrandStrings(locale);
  const path = `/events/${slug}/${moduleSlug}`;
  const [fest, mod] = await Promise.all([
    fetchPublicJson<PublicFestivalSummary>(`/api/v1/festivals/${encodeURIComponent(slug)}/`),
    fetchPublicJson<PublicModuleSummary>(
      `/api/v1/festivals/${encodeURIComponent(slug)}/modules/${encodeURIComponent(moduleSlug)}/`
    ),
  ]);

  if (!fest || !fest.title || fest.is_published === false || !mod || !mod.name) {
    return buildPageMetadata({
      locale,
      path,
      title: isHindi ? `उत्सव कार्यक्रम | ${siteName}` : `Festival Event | ${siteName}`,
      description: defaultDescription,
    });
  }

  const kindLabel =
    mod.kind === "CULTURAL" || mod.kind === "PARTICIPATION"
      ? isHindi
        ? "सांस्कृतिक कार्यक्रम और परिणाम"
        : "Cultural Event Lineup & Results"
      : isHindi
        ? "खेल ब्रैकेट, अंक तालिका और लाइव स्कोर"
        : "Sports Brackets, Standings & Live Scores";

  return buildPageMetadata({
    locale,
    path,
    title: `${mod.name} — ${fest.title}`,
    description: mod.description?.trim() || `${mod.name} · ${fest.title} · ${kindLabel}`,
  });
}
