/** Spec 036 (FR-010): one shape for everything shared, so the platform line is never forgotten. */

export interface ShareMessage {
  title: string;
  text?: string;
  /** What this website is, from the site settings. */
  line?: string;
  url?: string;
}

/** Title and text, the platform line, and the link last, each on its own line. */
export function shareMessage({ title, text, line, url }: ShareMessage): string {
  const said = text?.trim() ?? "";
  const head = said && said !== title.trim() ? `${title.trim()} — ${said}` : title.trim();
  return [head, line?.trim(), url?.trim()].filter(Boolean).join("\n");
}

/** A link preview has one short description: it ends with the line, and the text is cut for it. */
export function previewDescription(
  text: string,
  line: string,
  cut: (text: string, max: number) => string,
  max = 160,
): string {
  const end = line.trim();
  if (!end || text.includes(end)) return cut(text, max);
  if (!text.trim()) return cut(end, max);
  return `${cut(text, Math.max(40, max - end.length - 3))} · ${end}`;
}
