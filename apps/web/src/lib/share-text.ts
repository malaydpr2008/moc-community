/** One shape for everything that is shared. What this website is stands in the picture of the link (spec 078). */

export interface ShareMessage {
  title: string;
  text?: string;
  url?: string;
}

/** Title and text, and the link last, on a line of its own. */
export function shareMessage({ title, text, url }: ShareMessage): string {
  const said = text?.trim() ?? "";
  const head = said && said !== title.trim() ? `${title.trim()} — ${said}` : title.trim();
  return [head, url?.trim()].filter(Boolean).join("\n");
}

/**
 * WhatsApp shows the picture that it got for an address before. What is on, who won and a corrected heading change it,
 * so every minute the pages of an event have a new address to send. The page itself does not read this mark.
 */
export function freshPath(path: string, now: number): string {
  if (!/^\/events\/[^/?]/.test(path)) return path;
  return `${path}${path.includes("?") ? "&" : "?"}v=${Math.floor(now / 60_000).toString(36)}`;
}
