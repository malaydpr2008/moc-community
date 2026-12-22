import {
  apiFetch,
  type NewsDecision,
  type NewsDesk,
  type NewsKind,
  type NewsPage,
  type NewsPost,
  type NewsWriting,
  type PunchLine,
} from "@moc-community/api-client";

const event = (slug: string) => `/api/v1/festivals/${encodeURIComponent(slug)}/news`;
const post = (id: string) => `/api/v1/news/${id}`;

export function newsListPath(slug: string, page = 1, kind: NewsKind | "" = ""): string {
  return `${event(slug)}/?page=${page}${kind ? `&kind=${kind}` : ""}`;
}

export function newsPostPath(id: string): string {
  return `${post(encodeURIComponent(id))}/`;
}

/** Only for those who may see it; everybody else gets "not found". */
export function newsPhotoPath(id: string, small = false): string {
  return `${post(id)}/photo/${small ? "?size=small" : ""}`;
}

export function fetchNews(slug: string, page = 1, kind: NewsKind | "" = "") {
  return apiFetch<NewsPage>(newsListPath(slug, page, kind));
}

export function fetchNewsPost(id: string) {
  return apiFetch<NewsPost>(newsPostPath(id));
}

export function fetchNewsWriting(slug: string) {
  return apiFetch<NewsWriting>(`${event(slug)}/write/`, { cache: "no-store" });
}

export function sendNews(slug: string, form: FormData) {
  return apiFetch<NewsPost>(`${event(slug)}/`, { method: "POST", body: form });
}

/** Organizers: all news of the event. Others: what they sent. */
export function fetchNewsDesk(slug: string) {
  return apiFetch<NewsDesk>(`${event(slug)}/desk/`, { cache: "no-store" });
}

export function decideNews(id: string, decision: NewsDecision, version: number) {
  return apiFetch<NewsDesk>(`${post(id)}/decide/`, {
    method: "POST",
    body: JSON.stringify({ decision, version }),
  });
}

export function changeNews(id: string, version: number, change: { heading?: string; body?: string; photo_public?: boolean }) {
  return apiFetch<NewsDesk>(`${post(id)}/`, { method: "PATCH", body: JSON.stringify({ version, ...change }) });
}

export function fetchPunchLines() {
  return apiFetch<PunchLine[]>("/api/v1/news-lines/", { cache: "no-store" });
}

export function addPunchLine(line: Pick<PunchLine, "kind" | "text" | "text_hi">) {
  return apiFetch<PunchLine>("/api/v1/news-lines/", { method: "POST", body: JSON.stringify(line) });
}

export function changePunchLine(id: string, change: Partial<Pick<PunchLine, "text" | "text_hi" | "in_use">>) {
  return apiFetch<PunchLine>(`/api/v1/news-lines/${id}/`, { method: "PATCH", body: JSON.stringify(change) });
}
