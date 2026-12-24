/** Spec 067: which matches an admin sees when they make one person a scorer. */
import { hasWords, searchText, wordsOf } from "../find-words.ts";

type Text = string | null | undefined;
interface Findable {
  game: string;
  game_hi: Text;
  group: Text;
  group_hi: Text;
  place: Text;
  place_hi: Text;
  side_a: Text;
  side_b: Text;
}

/** More than fits a phone is found by typing, not by scrolling. */
export const MOST = 20;

/** The matches that fit the typed words, in both scripts, and how many more there are. */
export function matchesFor<M extends Findable>(free: readonly M[], typed: string, most = MOST): { shown: M[]; more: number } {
  const words = wordsOf(typed);
  const fits = free.filter((m) =>
    hasWords(searchText([m.game, m.game_hi, m.group, m.group_hi, m.place, m.place_hi, m.side_a, m.side_b]), words),
  );
  return { shown: fits.slice(0, most), more: Math.max(0, fits.length - most) };
}

const KNOWN = ["already_given", "changed", "already_done", "not_found", "scores_other", "request_gone", "must_sign_in_first"];

/** The text for a refusal. */
export function scorerProblem(status: number, code: unknown): string {
  if (status === 0) return "offline";
  if (KNOWN.includes(String(code))) return String(code);
  return status === 401 || status === 403 ? "denied" : "failed";
}
