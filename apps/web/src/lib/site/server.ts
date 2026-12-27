/**
 * Site settings and the current event, read on the server (spec 015 FR-001, FR-008).
 * Nothing about the samaj is written in the code: names, logo and about text come from the site settings.
 */

import type { AuthSession, CurrentFestival, SiteSettings } from "@moc-community/api-client";

import { DEFAULT_SITE, type SiteInfo, toSiteInfo } from "./shared";

const INTERNAL_API_BASE = (process.env.INTERNAL_API_BASE_URL || "http://api:8000").replace(
  /\/+$/,
  "",
);
/** Who has the uploaded files: in production not the API, but Caddy. */
const INTERNAL_MEDIA_BASE = (process.env.INTERNAL_MEDIA_BASE_URL || INTERNAL_API_BASE).replace(/\/+$/, "");

export const SITE_URL =
  process.env.NEXT_PUBLIC_SITE_URL?.replace(/\/+$/, "") ||
  "https://community.malayonlineclasses.in";

/** The mark of the site settings, and so of every page: `app/site-changed` lets the kept ones go. */
export const SITE_TAG = "site";

/** GET a public API path from the server; null on any failure (the page then shows its defaults). */
export async function fetchPublicJson<T>(apiPath: string, revalidate = 60, tags: string[] = []): Promise<T | null> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 3000);
  try {
    const res = await fetch(`${INTERNAL_API_BASE}${apiPath}`, {
      signal: controller.signal,
      headers: { Accept: "application/json" },
      next: { revalidate, tags },
    });
    if (!res.ok) return null;
    return (await res.json()) as T;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

/** A photo as a visitor gets it, or a file of the site such as a logo; null when it is not there (any more). */
export async function fetchPicture(path: string): Promise<Buffer | null> {
  try {
    const base = path.startsWith("/media/") ? INTERNAL_MEDIA_BASE : INTERNAL_API_BASE;
    const res = await fetch(`${base}${path}`, { cache: "no-store", signal: AbortSignal.timeout(4000) });
    const picture = /^image\/(jpeg|png|webp)/.test(res.headers.get("content-type") ?? "");
    return res.ok && picture ? Buffer.from(await res.arrayBuffer()) : null;
  } catch {
    return null;
  }
}

export async function getSite(): Promise<SiteInfo> {
  const data = await fetchPublicJson<SiteSettings>("/api/v1/site/", 60, [SITE_TAG]);
  return data ? toSiteInfo(data) : DEFAULT_SITE;
}

/** Whether a site admin sent this cookie. The API decides it. */
export async function isSiteAdmin(cookie: string | null): Promise<boolean> {
  if (!cookie) return false;
  try {
    const res = await fetch(`${INTERNAL_API_BASE}/api/v1/auth/session/`, {
      headers: { Accept: "application/json", Cookie: cookie },
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    return res.ok && ((await res.json()) as AuthSession).is_global_admin === true;
  } catch {
    return false;
  }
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
