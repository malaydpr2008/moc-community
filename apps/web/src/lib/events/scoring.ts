import type { MyScoring, OpenScoring, WhichMatch } from "@moc-community/api-client";

/** Spec 055: small rules of the pages about who scores which match. */

type Person = { id: string; name: string; name_hi: string };

/** What the server says instead of "given", and what it knows then. */
export type GiveAnswer =
  | { kind: "taken"; holder: Person; givenBy: Person | null; givenAt: string | null; nextItem: string | null }
  | { kind: "sure"; why: "plays_then" }
  /** One match at a time: this person scores that one now. */
  | { kind: "busy"; otherId: string; other: WhichMatch | null }
  /** They changed or took back the request while this page was open. */
  | { kind: "left" }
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
  if (code === "plays_then") return { kind: "sure", why: code };
  if (code === "scores_other") {
    return { kind: "busy", otherId: String(body?.other_id ?? ""), other: (body?.other as WhichMatch | null) ?? null };
  }
  if (code === "request_gone") return { kind: "left" };
  if (code === "already_done" || code === "not_found") return { kind: "gone" };
  if (code === "not_a_scorer") return { kind: "problem", code };
  return { kind: "problem", code: status === 403 ? "denied" : "failed" };
}

/** What the schedule knows beside the public data: for an admin who scores, for a volunteer what is free. */
export interface ScoringNews {
  /** Open matches and races that can have a scorer. */
  items: ReadonlyMap<string, { scorer: Person | null; asked: number; mine: boolean }>;
  /** Who wants to score and chose no match yet; only for the admins. */
  noMatch: number;
  /** A volunteer who scores a match or waits for an answer cannot ask for one more. */
  mayAsk: boolean;
}

export function scoringOfAdmin(data: OpenScoring): ScoringNews {
  return {
    items: new Map(data.items.map((i) => [i.id, { scorer: i.scorer, asked: i.asked, mine: false }])),
    noMatch: data.no_match,
    mayAsk: false,
  };
}

/** Matches that somebody has are not in the list: a volunteer never reads who that is. */
export function scoringOfVolunteer(data: MyScoring): ScoringNews {
  return {
    items: new Map(data.free.map((m) => [m.id, { scorer: null, asked: Number(m.asked_by_me) + Number(m.asked_by_others), mine: m.asked_by_me }])),
    noMatch: 0,
    mayAsk: data.may_ask,
  };
}

export type ScorerFilter = "" | "asked" | "free";

/** Does this match fit the filter? "asked": somebody wants to score it and nobody has it yet. */
export function fitsScorer(news: ScoringNews | null, id: string, by: ScorerFilter): boolean {
  if (!by || !news) return true;
  const found = news.items.get(id);
  return Boolean(found && !found.scorer && (by === "free" || found.asked > 0));
}

/** What an admin still has to answer. */
export function askedFor(news: ScoringNews | null): number {
  return news ? [...news.items.keys()].filter((id) => fitsScorer(news, id, "asked")).length : 0;
}
