/**
 * Spec 020: texts staff type have an English field (`x`) and a Hindi twin (`x_hi`). Readers see their
 * language, else the other one, so a text written in only one language still shows everywhere.
 */

type Text = string | null | undefined;

export function pick(locale: string, en: Text, hi: Text): string {
  const english = (en ?? "").trim();
  const hindi = (hi ?? "").trim();
  return locale === "hi" ? hindi || english : english || hindi;
}

/** `pickField(locale, festival, "title")` reads `title` and `title_hi`. */
export function pickField<T extends object>(
  locale: string,
  obj: T | null | undefined,
  key: Extract<keyof T, string>,
): string {
  if (!obj) return "";
  const record = obj as Record<string, unknown>;
  return pick(locale, record[key] as Text, record[`${key}_hi`] as Text);
}

/**
 * The short name for menus: the reader's own short name; else nothing when the reader's own full
 * name exists (the menu shortens that); else the other language's short name.
 */
export function pickShortName(
  locale: string,
  item: {
    short_name?: Text;
    short_name_hi?: Text;
    title?: Text;
    title_hi?: Text;
  },
): string {
  const hindi = locale === "hi";
  const ownShort = ((hindi ? item.short_name_hi : item.short_name) ?? "").trim();
  if (ownShort) return ownShort;
  const ownTitle = ((hindi ? item.title_hi : item.title) ?? "").trim();
  if (ownTitle) return "";
  return ((hindi ? item.short_name : item.short_name_hi) ?? "").trim();
}
