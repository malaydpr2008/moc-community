/** Client-side mirror of the result styles (scoring templates): validation & summaries.
 * The games themselves are library data (spec 011). */

import { finalRules, inningsAreOver, stillRunning } from "../final-score.ts";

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

export interface CricketInningsEntry {
  side: "A" | "B";
  runs: number;
  wickets: number;
  overs: string;
}

export interface CricketTopPerformer {
  member_id?: string | null;
  name?: string;
  note: string;
}

export function computeClientScoreSummary(
  templateType: string,
  templateConfig: Record<string, unknown>,
  payload: Record<string, unknown>,
  sideAName: string,
  sideBName: string,
  /** The match goes on, so the set that is being played belongs to nobody yet (spec 073). */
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
    const winnerSide = wonA > wonB ? "A" : wonB > wonA ? "B" : "";
    const isDraw = sets.length > 0 && wonA === wonB;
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
    const innings = Array.isArray(payload.innings)
      ? (payload.innings as CricketInningsEntry[])
      : [];
    const innA = innings.find((i) => i.side === "A");
    const innB = innings.find((i) => i.side === "B");
    let winnerSide: "" | "A" | "B" = "";
    let isDraw = false;
    let resultText = String(payload.result_text ?? "").trim();
    const maxWickets = Math.max(1, Number(templateConfig.players_per_team ?? 11) - 1);

    // While they still play, the line shows the score and not who would win by it.
    const over = Boolean(resultText) || inningsAreOver(innings, templateConfig);
    if (innA && innB) {
      if (innA.runs > innB.runs) {
        winnerSide = "A";
        if (!resultText && over) resultText = `${sideAName} won by ${innA.runs - innB.runs} runs`;
      } else if (innB.runs > innA.runs) {
        winnerSide = "B";
        if (!resultText && over) {
          const wktsLeft = Math.max(1, maxWickets - innB.wickets);
          resultText = `${sideBName} won by ${wktsLeft} wickets`;
        }
      } else {
        isDraw = true;
        if (!resultText && over) resultText = "Match Tied";
      }
    }
    const summary =
      resultText ||
      innings
        .map((i) => `${i.side === "A" ? sideAName : sideBName} ${i.runs}/${i.wickets} (${i.overs})`)
        .join(" vs ");
    return {
      summary,
      winnerSide,
      isDraw,
      normalized: { ...payload, result_text: resultText, summary },
    };
  }

  // GENERIC_SCORE
  const a = Number(payload.score_a ?? 0);
  const b = Number(payload.score_b ?? 0);
  const higher = templateConfig.higher_is_better !== false;
  const unit = String(templateConfig.score_unit ?? "Points");
  let winnerSide: "" | "A" | "B" = "";
  let isDraw = false;
  if (a === b) isDraw = true;
  else if ((a > b && higher) || (a < b && !higher)) winnerSide = "A";
  else winnerSide = "B";
  const summary = `${a} – ${b} ${unit}`.trim();
  return {
    summary,
    winnerSide,
    isDraw,
    normalized: { score_a: a, score_b: b, summary },
  };
}
