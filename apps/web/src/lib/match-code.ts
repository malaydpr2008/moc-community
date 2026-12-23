/** The code of a match (spec 056, story 7): a QR picture with the address of the page that asks for it. */

import { encode } from "uqr";

const HOUR = 60 * 60 * 1000;

/** Short, so that the picture stays coarse and cheap phones can read it. */
export function codeUrl(origin: string, locale: string, itemId: string): string {
  return `${origin}${codePath(locale, itemId)}`;
}

export function codePath(locale: string, itemId: string): string {
  return `${locale === "hi" ? "/hi" : ""}/score/${itemId}`;
}

/** The picture as one SVG path on a grid of `size`, with the white edge every reader needs. */
export function qrPath(text: string): { size: number; path: string } {
  const { data, size } = encode(text, { ecc: "M", border: 4 });
  const path = data
    .flatMap((row, y) => row.map((dark, x) => (dark ? `M${x} ${y}h1v1h-1z` : "")))
    .join("");
  return { size, path };
}

export const askKey = (itemId: string) => `moc:match-code:${itemId}`;

/** Whoever tapped sign-in on this page wants the match; it is asked for once they are back. */
export function wantedBefore(raw: string | null, now: number): boolean {
  const age = now - Number(raw ?? Number.NaN);
  return raw !== null && raw !== "" && age >= 0 && age < HOUR;
}

/** How soon to ask the server again. While somebody waits beside the admin it has to feel immediate. */
export function askAgainIn(state: string, live: boolean): number | null {
  if (state === "ASKED") return 3_000;
  if (state === "YOURS" && !live) return 8_000;
  return null;
}
