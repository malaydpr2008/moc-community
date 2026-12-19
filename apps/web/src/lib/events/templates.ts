/** Client-side mirror of game scoring templates, presets, validation & summaries. */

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

export interface GamePresetDef {
  key: string;
  name: string;
  name_hi: string;
  template_type: GameTemplateType;
  template_config: Record<string, unknown>;
  rules_summary: string;
}

export const LOCAL_GAME_PRESETS: GamePresetDef[] = [
  {
    key: "carrom",
    name: "Carrom",
    name_hi: "कैरम",
    template_type: "SETS_POINTS",
    template_config: {
      unit_label: "Board",
      best_of: 3,
      points_to_win: 25,
      allow_doubles: true,
      track_queen: true,
    },
    rules_summary: "Best of 3 boards to 25 points (Queen tracking enabled).",
  },
  {
    key: "badminton",
    name: "Badminton",
    name_hi: "बैडमिंटन",
    template_type: "SETS_POINTS",
    template_config: {
      unit_label: "Set",
      best_of: 3,
      points_to_win: 21,
      allow_doubles: true,
      track_queen: false,
    },
    rules_summary: "Best of 3 sets to 21 points (Singles & Doubles).",
  },
  {
    key: "table_tennis",
    name: "Table Tennis",
    name_hi: "टेबल टेनिस",
    template_type: "SETS_POINTS",
    template_config: {
      unit_label: "Game",
      best_of: 5,
      points_to_win: 11,
      allow_doubles: true,
      track_queen: false,
    },
    rules_summary: "Best of 5 games to 11 points.",
  },
  {
    key: "chess",
    name: "Chess",
    name_hi: "शतरंज",
    template_type: "WIN_DRAW_LOSS",
    template_config: {
      allow_draw: true,
      points_win: 1.0,
      points_draw: 0.5,
      points_loss: 0.0,
      default_time_control: "10+5",
    },
    rules_summary: "Standard Chess scoring (1 Win, 0.5 Draw, 0 Loss).",
  },
  {
    key: "cricket",
    name: "Cricket",
    name_hi: "क्रिकेट",
    template_type: "CRICKET_INNINGS",
    template_config: {
      overs_per_side: 10,
      players_per_team: 11,
    },
    rules_summary: "10 overs per side community cricket innings summary.",
  },
  {
    key: "generic",
    name: "Custom Game",
    name_hi: "अन्य खेल",
    template_type: "GENERIC_SCORE",
    template_config: {
      score_unit: "Points",
      higher_is_better: true,
      allow_draw: true,
    },
    rules_summary: "Configurable score unit and win direction for any community game.",
  },
];

export interface CulturalPresetDef {
  key: string;
  name: string;
  template_type: CulturalTemplateType;
}

export const LOCAL_CULTURAL_PRESETS: CulturalPresetDef[] = [
  { key: "singing", name: "Singing", template_type: "JUDGE_RUBRIC" },
  { key: "poetry", name: "Poetry", template_type: "JUDGE_RUBRIC" },
  { key: "speech", name: "Speech", template_type: "JUDGE_RUBRIC" },
  { key: "custom_cultural", name: "Cultural Stage", template_type: "JUDGE_RUBRIC" },
  { key: "participation", name: "Community Showcase", template_type: "PARTICIPATION" },
];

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

    if (innA && innB) {
      if (innA.runs > innB.runs) {
        winnerSide = "A";
        if (!resultText) resultText = `${sideAName} won by ${innA.runs - innB.runs} runs`;
      } else if (innB.runs > innA.runs) {
        winnerSide = "B";
        if (!resultText) {
          const wktsLeft = Math.max(1, maxWickets - innB.wickets);
          resultText = `${sideBName} won by ${wktsLeft} wickets`;
        }
      } else {
        isDraw = true;
        if (!resultText) resultText = "Match Tied";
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
