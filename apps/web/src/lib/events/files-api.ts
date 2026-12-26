/** Spec 076: the calls of the page "Import and export". */

import { apiFetch, type FileCheck, type FileSaved } from "@moc-community/api-client";

import type { Answers } from "@/lib/events/files";
import { downloadExcelBlob } from "@/lib/events/ops-api";

export type FileKind = "xlsx" | "csv" | "md";

/** A file or pasted text. `game` is the game from whose page it comes. */
export interface Given {
  file: File | null;
  text: string;
  game: string;
}

export const MOST_BYTES = 2 * 1024 * 1024;
/** A long list takes some seconds, and saving it a few more. */
const LIMIT_MS = 90_000;

const base = (slug: string) => `/api/v1/festivals/${encodeURIComponent(slug)}/files`;

function form(given: Given, answers: Answers, lang: string): FormData {
  const out = new FormData();
  if (given.file) out.set("file", given.file);
  else out.set("text", given.text);
  if (given.game) out.set("game", given.game);
  out.set("answers", JSON.stringify(answers));
  out.set("lang", lang);
  return out;
}

/** What the file would do. Nothing is saved. */
export function checkFile(slug: string, given: Given, answers: Answers, lang: string) {
  return apiFetch<FileCheck>(`${base(slug)}/check/`, { method: "POST", body: form(given, answers, lang), limitMs: LIMIT_MS });
}

/** Saves what the check with this seal has shown, and nothing else. */
export function saveFile(slug: string, given: Given, answers: Answers, seal: string, lang: string) {
  const body = form(given, answers, lang);
  body.set("seal", seal);
  return apiFetch<FileSaved>(`${base(slug)}/`, { method: "POST", body, limitMs: LIMIT_MS });
}

/** The content is read at once: a file that is saved again in Excel meanwhile could not be sent any more. */
export async function kept(file: File): Promise<File> {
  return new File([await file.arrayBuffer()], file.name, { type: file.type });
}

const query = (values: Record<string, string>) => new URLSearchParams(Object.entries(values).filter(([, v]) => v)).toString();

export function getEntriesFile(
  slug: string,
  kind: FileKind,
  more: { staff?: boolean; hindi?: boolean; game?: string; group?: string; lang: string },
) {
  const asked = query({
    for: more.staff ? "staff" : "",
    hindi: more.hindi ? "1" : "",
    game: more.game ?? "",
    group: more.group ?? "",
    lang: more.lang,
  });
  return downloadExcelBlob(`${base(slug)}/entries.${kind}?${asked}`, `${slug}-entries.${kind}`);
}

export const getGamesFile = (slug: string, kind: FileKind, game: string, lang: string) =>
  downloadExcelBlob(`${base(slug)}/games.${kind}?${query({ game, lang })}`, `${slug}-games.${kind}`);

export const getEmptySheet = (slug: string, lang: string) =>
  downloadExcelBlob(`${base(slug)}/empty.xlsx?${query({ lang })}`, `${slug}-empty.xlsx`);

export const guidePath = (slug: string): string => `${base(slug)}/guide.md`;

export const getGuide = (slug: string) => downloadExcelBlob(guidePath(slug), `${slug}-guide-for-ai.md`);

/** The guide as text, to be copied. */
export async function guideText(slug: string): Promise<string> {
  const res = await fetch(guidePath(slug), { credentials: "include" });
  if (!res.ok) throw new Error(String(res.status));
  return res.text();
}
