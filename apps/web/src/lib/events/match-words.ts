/** How a match ended, in the language of the reader. Pure: tested in plain Node. */
import type { MatchScorecard } from "@moc-community/api-client";

import { sideName } from "../draw.ts";
import { pick, pickField } from "../pick.ts";
import { scoreDigits } from "../score-view.ts";
import { keepPolling } from "./live-score.ts";

type Side = "A" | "B";
/** `useTranslations()` or `getTranslations()`, for all texts. */
type Say = (key: string, values?: Record<string, string | number>) => string;

/** A side as people read it: a place that is not decided yet has words of its own. */
export function sideOf(data: MatchScorecard, side: Side, locale: string, say: Say): string {
  const { match } = data;
  const name = side === "A" ? pick(locale, match.side_a_name, data.side_a_name_hi) : pick(locale, match.side_b_name, data.side_b_name_hi);
  return sideName(name === "TBD" ? "" : name, locale) || say("live.tbd");
}

/** "X won by 6 wickets". Empty while nobody has won. */
export function resultLine(data: MatchScorecard, locale: string, say: Say): string {
  const { match } = data;
  const p = (match.score_payload ?? {}) as Record<string, unknown>;
  if (p.no_result) return say("scorecard.result.noResult");
  if (match.is_draw) return say("scorecard.result.tie");
  const won = match.winner_side === "A" || match.winner_side === "B" ? match.winner_side : null;
  const over = match.status === "COMPLETED" || match.status === "WALKOVER";
  if (won && match.status === "COMPLETED" && Array.isArray(p.sets) && p.sets.length > 0) {
    const sets = [Number(p.sets_won_a) || 0, Number(p.sets_won_b) || 0];
    const [a, b] = won === "A" ? sets : [sets[1], sets[0]];
    return say("rally.wonSets", { side: sideOf(data, won, locale, say), a, b });
  }
  const text = String(p.result_text ?? "");
  const by = /won by (\d+) (wicket|run)/.exec(text);
  if (by && won) {
    return say(by[2] === "wicket" ? "scorecard.result.byWickets" : "scorecard.result.byRuns", {
      side: sideOf(data, won, locale, say),
      count: Number(by[1]),
    });
  }
  if (text && locale !== "hi") return text;
  return over && won ? say("findMatch.won", { name: sideOf(data, won, locale, say) }) : "";
}

/** What else is known in words: that the match was not played to its end, or what somebody typed. */
export function wordsOf(data: MatchScorecard, say: Say): string {
  return data.match.status === "WALKOVER" ? say("coverage.stopped") : data.words;
}

/**
 * The text under the names in the preview of a link. The preview stays in the message as it was when it was sent, so
 * there is no score in it while the match goes on.
 */
export function previewOf(data: MatchScorecard, locale: string, say: Say): string {
  const { match } = data;
  const end = keepPolling(match.status)
    ? []
    : [
        match.status === "CANCELLED" ? say("events.matchStatus.CANCELLED") : resultLine(data, locale, say),
        match.status === "COMPLETED" ? scoreDigits(match.score_payload, match.winner_side) : "",
        wordsOf(data, say),
      ];
  const game = [pickField(locale, match, "module_name"), pickField(locale, match, "category_name")].filter(Boolean).join(" ");
  const programme = [game, pickField(locale, match, "round_label")].filter(Boolean).join(", ");
  return [...end, programme, pick(locale, data.festival_title, data.festival_title_hi)].filter(Boolean).join(" · ");
}
