import type { ControlItem, ControlPlace, MatchToScore } from "@moc-community/api-client";

import { hasWords, searchText, wordsOf } from "../find-words.ts";

/** Spec 055: small rules of the pages about who scores which match. */

type Person = { id: string; name: string; name_hi: string };

/** What the server says instead of "given", and what it knows then. */
export type GiveAnswer =
  | { kind: "taken"; holder: Person; givenBy: Person | null; givenAt: string | null; nextItem: string | null }
  | { kind: "sure"; why: "busy_then" | "plays_then" }
  | { kind: "gone" }
  | { kind: "problem"; code: "offline" | "failed" | "not_a_scorer" | "denied" };

export function giveAnswer(status: number, body: Record<string, unknown> | null | undefined): GiveAnswer {
  const code = String(body?.code ?? "");
  if (status === 0) return { kind: "problem", code: "offline" };
  if ((code === "already_given" || code === "changed") && body?.holder) {
    return {
      kind: "taken",
      holder: body.holder as Person,
      givenBy: (body.given_by as Person | null) ?? null,
      givenAt: (body.given_at as string | null) ?? null,
      nextItem: (body.next_item as string | null) ?? null,
    };
  }
  if (code === "busy_then" || code === "plays_then") return { kind: "sure", why: code };
  if (code === "already_done" || code === "not_found") return { kind: "gone" };
  if (code === "not_a_scorer") return { kind: "problem", code };
  return { kind: "problem", code: status === 403 ? "denied" : "failed" };
}

/** Matches and races can have a scorer once it is known who plays. */
export const canHaveScorer = (item: Pick<ControlItem, "kind" | "sides_known">): boolean =>
  (item.kind === "MATCH" || item.kind === "RACE") && item.sides_known;

/** For the list of the admins: every match that is not over, by place. */
export function forScorers(places: readonly ControlPlace[], show: "asked" | "free" | "all"): { place: ControlPlace; items: ControlItem[] }[] {
  return places
    .map((place) => ({ place, items: place.items.filter((i) => canHaveScorer(i) && (show === "all" || (!i.scorer && (show === "free" || i.asked > 0)))) }))
    .filter((p) => p.items.length > 0);
}

export function withoutScorer(places: readonly ControlPlace[]): number {
  return count(places, "free");
}

/** Matches that somebody wants to score and nobody has. */
export function askedFor(places: readonly ControlPlace[]): number {
  return count(places, "asked");
}

const count = (places: readonly ControlPlace[], show: "asked" | "free") =>
  forScorers(places, show).reduce((n, p) => n + p.items.length, 0);

/** For a volunteer who looks for one match by a name, a game or a place, in either language. */
export function findToScore<T extends MatchToScore>(matches: readonly T[], text: string): T[] {
  const words = wordsOf(text);
  if (!words.length) return [...matches];
  return matches.filter((m) => hasWords(searchText([m.side_a, m.side_b, m.game, m.game_hi, m.place, m.place_hi]), words));
}

/** Whether "the next matches here too" can do anything. */
export function hasNextHere(place: ControlPlace, id: string): boolean {
  const at = place.items.findIndex((i) => i.id === id);
  return at >= 0 && place.items.slice(at + 1).some((i) => i.kind === "MATCH" && i.sides_known && !i.scorer);
}
