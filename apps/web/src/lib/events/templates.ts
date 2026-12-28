/** Client-side mirror of the result styles (scoring templates): validation & summaries.
 * The games themselves are library data (spec 011). */

import { finalRules, inningsAreOver, setsProblem, stillRunning } from "../final-score.ts";
import { deriveResult, ownWords, type InningsEntry } from "../innings.ts";

export type GameTemplateType =
  | "SETS_POINTS"
  | "WIN_DRAW_LOSS"
  | "CRICKET_INNINGS"
  | "GENERIC_SCORE";

export type CulturalTemplateType = "JUDGE_RUBRIC" | "PARTICIPATION";

export interface SetScore {
  a: number;
  b: number;
  queen?: "A" | "B" | "";
}

export function computeClientScoreSummary(
  templateType: string,
  templateConfig: Record<string, unknown>,
  payload: Record<string, unknown>,
  sideAName: string,
  sideBName: string,
  /** The match goes on: the set that is being played belongs to nobody yet (spec 073), and whoever is ahead has not won. */
  goesOn = false,
): {
  summary: string;
  winnerSide: "" | "A" | "B";
  isDraw: boolean;
  normalized: Record<string, unknown>;
} {
  if (payload.bye) {
    return { summary: "BYE", winnerSide: "A", isDraw: false, normalized: { bye: true, summary: "BYE" } };
  }

  if (templateType === "SETS_POINTS") {
    const sets = Array.isArray(payload.sets) ? (payload.sets as SetScore[]) : [];
    let wonA = 0;
    let wonB = 0;
    for (const s of sets) {
      if ((s.a ?? 0) > (s.b ?? 0)) wonA += 1;
      else if ((s.b ?? 0) > (s.a ?? 0)) wonB += 1;
    }
    if (goesOn && stillRunning(sets, finalRules(templateConfig))) {
      const now = sets[sets.length - 1];
      if (now.a > now.b) wonA -= 1;
      else if (now.b > now.a) wonB -= 1;
    }
    const parts = sets.map((s) => `${s.a ?? 0}-${s.b ?? 0}`).join(", ");
    const summary = `${wonA}–${wonB}${parts ? ` (${parts})` : ""}`;
    const over = !goesOn || !setsProblem(sets, finalRules(templateConfig));
    const winnerSide = !over || wonA === wonB ? "" : wonA > wonB ? "A" : "B";
    const isDraw = !goesOn && sets.length > 0 && wonA === wonB;
    return {
      summary,
      winnerSide,
      isDraw,
      normalized: { sets, sets_won_a: wonA, sets_won_b: wonB, summary },
    };
  }

  if (templateType === "WIN_DRAW_LOSS") {
    const result = String(payload.result ?? "");
    const whiteSide = String(payload.white_side ?? "A");
    const termination = String(payload.termination ?? "");
    let winnerSide: "" | "A" | "B" = "";
    let isDraw = false;
    if (result === "1-0") winnerSide = whiteSide === "A" ? "A" : "B";
    else if (result === "0-1") winnerSide = whiteSide === "A" ? "B" : "A";
    else if (result === "0.5-0.5") isDraw = true;
    const pretty = result === "0.5-0.5" ? "½–½" : result.replace("-", "–");
    const summary = termination ? `${pretty} (${termination})` : pretty;
    return {
      summary,
      winnerSide,
      isDraw,
      normalized: { ...payload, summary },
    };
  }

  if (templateType === "CRICKET_INNINGS") {
    const innings = Array.isArray(payload.innings) ? (payload.innings as InningsEntry[]) : [];
    const allOut = Math.max(1, Number(templateConfig.players_per_team ?? 11) - 1);
    // While they still play, nobody has won, whoever has more runs. The server says it in words.
    const result = deriveResult(innings, {
      allOut: { A: allOut, B: allOut },
      completed: !goesOn || inningsAreOver(innings, templateConfig),
    });
    const score = innings.map((i) => `${i.side === "A" ? sideAName : sideBName} ${i.runs}/${i.wickets} (${i.overs})`);
    const summary = ownWords(payload.result_text) || score.join(" vs ");
    return {
      summary,
      winnerSide: "winner" in result ? result.winner : "",
      isDraw: result.kind === "tie",
      normalized: { ...payload, summary },
    };
  }

  // GENERIC_SCORE
  const a = Number(payload.score_a ?? 0);
  const b = Number(payload.score_b ?? 0);
  const higher = templateConfig.higher_is_better !== false;
  const unit = String(templateConfig.score_unit ?? "Points");
  const winnerSide = goesOn || a === b ? "" : a > b === higher ? "A" : "B";
  const isDraw = !goesOn && a === b;
  const summary = `${a} – ${b} ${unit}`.trim();
  return {
    summary,
    winnerSide,
    isDraw,
    normalized: { score_a: a, score_b: b, summary },
  };
}
