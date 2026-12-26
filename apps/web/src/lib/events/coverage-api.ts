import { apiFetch, type Coverage, type CoverageLink, type FrontPhotoChange, type FrontPhotos } from "@moc-community/api-client";

const event = (slug: string) => `/api/v1/festivals/${encodeURIComponent(slug)}`;

/** `v`: the version this page has. When it is still the newest, the answer is only "unchanged". */
export function coveragePath(slug: string, asked: { day?: string; limit?: number; v?: string } = {}): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(asked)) if (value) query.set(key, String(value));
  const text = query.toString();
  return `${event(slug)}/coverage/${text ? `?${text}` : ""}`;
}

export function fetchCoverage(slug: string, asked: { day?: string; limit?: number; v?: string }) {
  return apiFetch<Coverage>(coveragePath(slug, asked), { cache: "no-store" });
}

/** What has a page of its own to share: one photo of a participant, or the winners of one group. */
export type LinkKind = "photos" | "winners";

export const linkHref = (slug: string, kind: LinkKind, id: string) => `/events/${slug}/${kind}/${id}`;

export const linkPath = (slug: string, kind: LinkKind, id: string) => `${event(slug)}/coverage/${kind}/${encodeURIComponent(id)}/`;

export function fetchLink(slug: string, kind: LinkKind, id: string) {
  return apiFetch<CoverageLink>(linkPath(slug, kind, id), { cache: "no-store" });
}

/** For admins and journalists: the photos they choose from. */
export function fetchFrontPhotos(slug: string) {
  return apiFetch<FrontPhotos>(`${event(slug)}/photos/front/`, { cache: "no-store" });
}

export function chooseFrontPhotos(slug: string, photos: FrontPhotoChange[]) {
  return apiFetch<FrontPhotos>(`${event(slug)}/photos/front/`, { method: "POST", body: JSON.stringify({ photos }) });
}

export function countFrontPhotos(slug: string) {
  return apiFetch<{ new: number }>(`${event(slug)}/photos/front/count/`, { cache: "no-store" });
}
