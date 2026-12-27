import {
  apiFetch,
  type NewsDecision,
  type NewsDesk,
  type NewsDeskPost,
  type NewsKind,
  type NewsPage,
  type NewsPin,
  type NewsPost,
  type NewsRead,
  type NewsResult,
  type NewsSubject,
  type NewsWord,
  type NewsWriting,
  type PunchLine,
} from "@moc-community/api-client";

const event = (slug: string) => `/api/v1/festivals/${encodeURIComponent(slug)}/news`;
const post = (id: string) => `/api/v1/news/${encodeURIComponent(id)}`;

/** `key` changes with the photo, so that nobody sees the old one again. */
function picture(path: string, small: boolean, key: string): string {
  const query = [small && "size=small", key && `v=${encodeURIComponent(key)}`].filter(Boolean).join("&");
  return query ? `${path}?${query}` : path;
}

/** One page of the news, or only the news of one kind or about one game. */
export interface NewsAsked {
  page?: number;
  kind?: NewsKind | "";
  game?: string;
}

export function newsListPath(slug: string, { page = 1, kind = "", game = "" }: NewsAsked = {}): string {
  return `${event(slug)}/?page=${page}${kind && `&kind=${kind}`}${game && `&game=${encodeURIComponent(game)}`}`;
}

export function newsPostPath(id: string): string {
  return `${post(id)}/`;
}

/** The first photo. Only for those who may see it; everybody else gets "not found". */
export function newsPhotoPath(id: string, small = false, key = ""): string {
  return picture(`${post(id)}/photo/`, small, key);
}

/** One of the photos after the first one. */
export function newsMorePhotoPath(id: string, photo: string, small = false, key = ""): string {
  return picture(`${post(id)}/photos/${encodeURIComponent(photo)}/`, small, key);
}

export function fetchNews(slug: string, asked: NewsAsked = {}) {
  return apiFetch<NewsPage>(newsListPath(slug, asked));
}

export function fetchNewsPost(id: string) {
  return apiFetch<NewsRead>(newsPostPath(id));
}

// ---- Writing -----------------------------------------------------------------------------------

/** What another page asks for: news about this match, the winners of this group, or this photo of a participant. */
export type NewsAbout = Partial<Record<"match" | "group" | "photo", string>>;

export function fetchNewsWriting(slug: string, about: NewsAbout) {
  const query = new URLSearchParams(about).toString();
  return apiFetch<NewsWriting>(`${event(slug)}/write/${query && `?${query}`}`, { cache: "no-store" });
}

/** Participants by name or village. */
export function findNewsPeople(slug: string, typed: string) {
  return apiFetch<{ subjects: NewsSubject[] }>(`${event(slug)}/write/people/?q=${encodeURIComponent(typed)}`, { cache: "no-store" });
}

export function sendNews(slug: string, form: FormData) {
  return apiFetch<NewsPost>(`${event(slug)}/`, { method: "POST", body: form });
}

// ---- The desk ----------------------------------------------------------------------------------

/** Organizers: all news of the event. Others: what they sent. */
export function fetchNewsDesk(slug: string) {
  return apiFetch<NewsDesk>(`${event(slug)}/desk/`, { cache: "no-store" });
}

const send = <T>(path: string, method: "POST" | "PATCH", body: object) => apiFetch<T>(path, { method, body: JSON.stringify(body) });

export function decideNews(id: string, decision: NewsDecision, version: number) {
  return send<NewsDesk>(`${post(id)}/decide/`, "POST", { decision, version });
}

export type NewsChange = Partial<Record<NewsWord | "caption" | "caption_hi", string>> & { photo_public?: boolean; result?: NewsResult };

/** Only what is another now. `result`: the site writes the story anew, or its words are right. */
export function changeNews(id: string, version: number, change: NewsChange) {
  return send<NewsDesk>(`${post(id)}/`, "PATCH", { version, ...change });
}

export function pinNews(id: string, until: NewsPin, version: number) {
  return send<NewsDesk>(`${post(id)}/pin/`, "POST", { until, version });
}

/** Another first photo; the old one is deleted. */
export function changeNewsPhoto(id: string, form: FormData) {
  return apiFetch<NewsDeskPost>(`${post(id)}/photo/`, { method: "POST", body: form });
}

export function removeNewsPhoto(id: string, version: number) {
  return apiFetch<NewsDeskPost>(`${post(id)}/photo/?version=${version}`, { method: "DELETE" });
}

/** One more photo. Send the same id again when no answer came. */
export function addNewsPhoto(id: string, form: FormData) {
  return apiFetch<NewsDeskPost>(`${post(id)}/photos/`, { method: "POST", body: form });
}

export function changeNewsCaption(id: string, photo: string, caption: { caption: string; caption_hi: string }) {
  return send<NewsDeskPost>(newsMorePhotoPath(id, photo), "PATCH", caption);
}

export function removeNewsMorePhoto(id: string, photo: string) {
  return apiFetch<NewsDeskPost>(newsMorePhotoPath(id, photo), { method: "DELETE" });
}

// ---- Ready lines -------------------------------------------------------------------------------

export function fetchPunchLines() {
  return apiFetch<PunchLine[]>("/api/v1/news-lines/", { cache: "no-store" });
}

export function addPunchLine(line: Pick<PunchLine, "kind" | "text" | "text_hi">) {
  return send<PunchLine>("/api/v1/news-lines/", "POST", line);
}

export function changePunchLine(id: string, change: Partial<Pick<PunchLine, "text" | "text_hi" | "in_use">>) {
  return send<PunchLine>(`/api/v1/news-lines/${id}/`, "PATCH", change);
}
