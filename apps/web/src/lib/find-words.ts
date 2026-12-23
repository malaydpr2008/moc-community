/** Search while typing: every word has to be somewhere, in either script, in any order. */

const plain = (text: string) => text.normalize("NFKC").toLocaleLowerCase().replace(/\s+/g, " ").trim();

export const searchText = (parts: readonly (string | null | undefined)[]): string => plain(parts.filter(Boolean).join(" "));

export const wordsOf = (typed: string): string[] => plain(typed).split(" ").filter(Boolean);

export const hasWords = (text: string, words: readonly string[]): boolean => words.every((w) => text.includes(w));
