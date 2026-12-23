/** Client-side mirror of the result styles (scoring templates): validation & summaries.
 * The games themselves are library data (spec 011). */

import { inningsAreOver } from "../final-score.ts";

export type GameTemplateType =
  | "SETS_POINTS"
  | "WIN_DRAW_LOSS"
  | "CRICKET_INNINGS"
  | "GENERIC_SCORE";

export type CulturalTemplateType = "JUDGE_RUBRIC" | "PARTICIPATION";

export interface JudgeRubricCriterion {
  key: string;
  label: string;
  max_score: number;
  weight: number;
}

export interface JudgeRubricConfig {
  criteria: JudgeRubricCriterion[];
  show_individual_judge_scores_publicly: boolean;
}

export function parseRubricConfig(raw: Record<string, unknown> | undefined | null): JudgeRubricConfig {
  const cfg = raw || {};
  const rawCriteria = Array.isArray(cfg.criteria) ? cfg.criteria : [];
  const criteria: JudgeRubricCriterion[] = rawCriteria
    .filter((c): c is Record<string, unknown> => Boolean(c && typeof c === "object"))
    .map((c, idx) => ({
      key: String(c.key || `criterion_${idx + 1}`),
      label: String(c.label || `Criterion ${idx + 1}`),
      max_score: Number(c.max_score || 10),
      weight: Number(c.weight || 1),
    }));
  return {
    criteria:
      criteria.length > 0
        ? criteria
        : [{ key: "overall", label: "Overall Performance", max_score: 10, weight: 1 }],
    show_individual_judge_scores_publicly: Boolean(cfg.show_individual_judge_scores_publicly),
  };
}

export function computeJudgeTotal(
  config: JudgeRubricConfig,
  criterionScores: Record<string, number>,
): number {
  let sum = 0;
  for (const crit of config.criteria) {
    const val = criterionScores[crit.key];
    if (typeof val === "number" && Number.isFinite(val)) {
      const clamped = Math.min(Math.max(val, 0), crit.max_score);
      sum += clamped * crit.weight;
    }
  }
  return Math.round(sum * 100) / 100;
}

export function computeRubricMaxTotal(config: JudgeRubricConfig): number {
  let sum = 0;
  for (const crit of config.criteria) {
    sum += crit.max_score * crit.weight;
  }
  return Math.round(sum * 100) / 100;
}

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
