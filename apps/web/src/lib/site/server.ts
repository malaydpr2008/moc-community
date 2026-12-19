/**
 * Site settings and the current event, read on the server (spec 015 FR-001, FR-008).
 * Nothing about the samaj is written in the code: names, logo and about text come from the site settings.
 */

import type { CurrentFestival, SiteSettings } from "@moc-community/api-client";

import { DEFAULT_SITE, type SiteInfo, toSiteInfo } from "./shared";

const INTERNAL_API_BASE = (process.env.INTERNAL_API_BASE_URL || "http://api:8000").replace(
  /\/+$/,
  "",
);

export const SITE_URL =
  process.env.NEXT_PUBLIC_SITE_URL?.replace(/\/+$/, "") ||
  "https://community.malayonlineclasses.in";

/** GET a public API path from the server; null on any failure (the page then shows its defaults). */
export async function fetchPublicJson<T>(apiPath: string, revalidate = 60): Promise<T | null> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 3000);
  try {
    const res = await fetch(`${INTERNAL_API_BASE}${apiPath}`, {
      signal: controller.signal,
      headers: { Accept: "application/json" },
      next: { revalidate },
    });
    if (!res.ok) return null;
    return (await res.json()) as T;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

export async function getSite(): Promise<SiteInfo> {
  const data = await fetchPublicJson<SiteSettings>("/api/v1/site/");
  return data ? toSiteInfo(data) : DEFAULT_SITE;
}

export async function getCurrentEvent(): Promise<CurrentFestival | null> {
  return fetchPublicJson<CurrentFestival>("/api/v1/festivals/current/");
}

/** An absolute address on this site for a media path (for share previews). */
export function absoluteUrl(path: string | null | undefined): string | null {
  if (!path) return null;
  if (/^https?:\/\//.test(path)) return path;
  return `${SITE_URL}${path.startsWith("/") ? path : `/${path}`}`;
}
