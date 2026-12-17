/** Client-side Round-Robin standings calculator (mirrors server standings.py for offline parity). */

import type { LocalMatchRecord, LocalRegistrationRecord } from "@/lib/offline/db";

export interface StandingsRowView {
  registration_id: string;
  display_name: string;
  age_group: string;
  played: number;
  won: number;
  drawn: number;
  lost: number;
  score_for: number;
  score_against: number;
  score_diff: number;
  points: number;
}

function extractMetrics(
  templateType: string,
  config: Record<string, unknown>,
  payload: Record<string, unknown>,
): [number, number] {
  if (!payload || payload.bye) return [0, 0];
  if (templateType === "SETS_POINTS") {
    return [Number(payload.sets_won_a ?? 0), Number(payload.sets_won_b ?? 0)];
  }
  if (templateType === "CRICKET_INNINGS") {
    const innings = Array.isArray(payload.innings)
      ? (payload.innings as Array<{ side?: string; runs?: number }>)
      : [];
    const a = Number(innings.find((i) => i.side === "A")?.runs ?? 0);
    const b = Number(innings.find((i) => i.side === "B")?.runs ?? 0);
    return [a, b];
  }
  if (templateType === "GENERIC_SCORE") {
    const a = Number(payload.score_a ?? 0);
    const b = Number(payload.score_b ?? 0);
    return config.higher_is_better === false ? [b, a] : [a, b];
  }
  return [0, 0];
}

export function computeLocalStandings(
  registrations: LocalRegistrationRecord[],
  matches: LocalMatchRecord[],
  templateType: string,
  templateConfig: Record<string, unknown>,
): StandingsRowView[] {
  const defaultWin = templateType === "WIN_DRAW_LOSS" ? 1 : 2;
  const defaultDraw = templateType === "WIN_DRAW_LOSS" ? 0.5 : 1;
  const ptsWin = Number(templateConfig.points_win ?? defaultWin);
  const ptsDraw = Number(templateConfig.points_draw ?? defaultDraw);
  const ptsLoss = Number(templateConfig.points_loss ?? 0);

  const map = new Map<string, StandingsRowView>();
  for (const reg of registrations) {
    if (reg.status !== "REGISTERED" && reg.status !== "CHECKED_IN") continue;
    map.set(reg.id, {
      registration_id: reg.id,
      display_name: reg.display_name,
      age_group: reg.age_group ?? "",
      played: 0,
      won: 0,
      drawn: 0,
      lost: 0,
      score_for: 0,
      score_against: 0,
      score_diff: 0,
      points: 0,
    });
  }

  for (const m of matches) {
    if (m.status !== "COMPLETED" && m.status !== "WALKOVER") continue;
    if (m.score_payload?.bye) continue;
    if (!m.side_a_registration_id || !m.side_b_registration_id) continue;
    const rowA = map.get(m.side_a_registration_id);
    const rowB = map.get(m.side_b_registration_id);
    if (!rowA || !rowB) continue;

    rowA.played += 1;
    rowB.played += 1;

    const [sfA, sfB] = extractMetrics(templateType, templateConfig, m.score_payload ?? {});
    rowA.score_for += sfA;
    rowA.score_against += sfB;
    rowB.score_for += sfB;
    rowB.score_against += sfA;

    if (m.is_draw) {
      rowA.drawn += 1;
      rowB.drawn += 1;
      rowA.points += ptsDraw;
      rowB.points += ptsDraw;
    } else if (m.winner_side === "A") {
      rowA.won += 1;
      rowB.lost += 1;
      rowA.points += ptsWin;
      rowB.points += ptsLoss;
    } else if (m.winner_side === "B") {
      rowB.won += 1;
      rowA.lost += 1;
      rowB.points += ptsWin;
      rowA.points += ptsLoss;
    }
  }

  const rows = Array.from(map.values()).map((r) => ({
    ...r,
    score_diff: Math.round((r.score_for - r.score_against) * 100) / 100,
    score_for: Math.round(r.score_for * 100) / 100,
    score_against: Math.round(r.score_against * 100) / 100,
    points: Math.round(r.points * 100) / 100,
  }));

  rows.sort(
    (a, b) =>
      b.points - a.points ||
      b.score_diff - a.score_diff ||
      b.won - a.won ||
      a.display_name.toLowerCase().localeCompare(b.display_name.toLowerCase()),
  );
  return rows;
}
