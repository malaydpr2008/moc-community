/** The language of a printed paper: one sheet can carry Hindi, English or both. */
export type DocumentLang = "en" | "hi" | "both";

export function inLang(
  lang: DocumentLang,
  en: string | null | undefined,
  hi: string | null | undefined,
): string {
  const english = (en ?? "").trim();
  const hindi = (hi ?? "").trim();
  if (lang === "hi") return hindi || english;
  if (lang === "en") return english || hindi;
  return english && hindi && english !== hindi ? `${hindi} / ${english}` : hindi || english;
}

export function rupees(amount: number): string {
  return `₹${Math.max(0, Math.round(amount || 0)).toLocaleString("en-IN")}`;
}
