import {
  apiFetch,
  type GalleryPhoto,
  type PersonPhotos,
  type PhotoChoice,
  type PhotoDecision,
  type PhotoDesk,
  type PhotoStopKind,
} from "@moc-community/api-client";

const event = (slug: string) => `/api/v1/festivals/${encodeURIComponent(slug)}`;
const one = (id: string) => `/api/v1/entry-photos/${id}/`;

/** The address of the picture. The large one is loaded only when somebody opens it. */
export const entryPhotoPath = (id: string, small = false) => `${one(id)}${small ? "?size=small" : ""}`;

export function fetchPersonPhotos(slug: string, number: string) {
  return apiFetch<PersonPhotos>(`${event(slug)}/people/${encodeURIComponent(number)}/photos/`, { cache: "no-store" });
}

/** `id` is made on the phone: the same photo sent again is there once. */
export function addEntryPhoto(slug: string, id: string, entry: string, file: File) {
  const form = new FormData();
  form.set("id", id);
  form.set("entry", entry);
  form.set("photo", file, "photo.jpg");
  return apiFetch<{ id: string }>(`${event(slug)}/photos/`, { method: "POST", body: form });
}

export function reportEntryPhoto(id: string) {
  return apiFetch<void>(`${one(id)}report/`, { method: "POST" });
}

export function removeEntryPhoto(id: string) {
  return apiFetch<void>(one(id), { method: "DELETE" });
}

export function decideEntryPhoto(id: string, decision: PhotoDecision, entry?: string) {
  return apiFetch<PhotoDesk>(`${one(id)}decide/`, { method: "POST", body: JSON.stringify({ decision, entry }) });
}

export function fetchPhotoDesk(slug: string) {
  return apiFetch<PhotoDesk>(`${event(slug)}/photos/desk/`, { cache: "no-store" });
}

export function stopPhotos(slug: string, kind: PhotoStopKind, on: boolean, target?: string) {
  return apiFetch<PhotoDesk>(`${event(slug)}/photos/stops/`, { method: "POST", body: JSON.stringify({ kind, on, target }) });
}

/** The photos that an admin or a journalist took or chose, newest first. */
export function fetchGallery(slug: string) {
  return apiFetch<GalleryPhoto[]>(`${event(slug)}/photos/gallery/`, { cache: "no-store" });
}

export function fetchPhotoChoices(slug: string) {
  return apiFetch<PhotoChoice[]>(`${event(slug)}/photos/choices/`, { cache: "no-store" });
}
