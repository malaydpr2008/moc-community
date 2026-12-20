/** Client-side Round-Robin standings calculator (mirrors server standings.py for offline parity). */

import { netRunRate, oversText, runRateParts, type Side } from "@/lib/innings";
import { localDb, type LocalMatchRecord, type LocalRegistrationRecord } from "@/lib/offline/db";

/** Playing players per match and side from the phone's saved lineups (offline "all out"). */
export async function localLineupSizes(matchIds: string[]): Promise<Record<string, Partial<Record<Side, number>>>> {
  if (!matchIds.length) return {};
  const rows = await localDb.lineups.where("match_id").anyOf(matchIds).toArray();
  const out: Record<string, Partial<Record<Side, number>>> = {};
  for (const r of rows) if (r.players.length) (out[r.match_id] ??= {})[r.side] = r.players.length;
  return out;
}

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
  /** Spec 018 Part B: innings games only. */
  no_result?: number;
  nrr?: number | null;
  overs_faced?: string;
  overs_bowled?: string;
  tie_break?: string;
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
  /** Playing players per match and side, for "all out" (spec 017 lineups). */
  lineupSizes: Record<string, Partial<Record<Side, number>>> = {},
): StandingsRowView[] {
  const innings = templateType === "CRICKET_INNINGS";
  const ptsNoResult = Number(templateConfig.points_no_result ?? templateConfig.points_draw ?? 1);
  const rr = new Map<string, { rf: number; bf: number; ra: number; bb: number }>();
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
      no_result: 0,
      nrr: null,
    });
    rr.set(reg.id, { rf: 0, bf: 0, ra: 0, bb: 0 });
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

    if (innings && m.score_payload?.no_result) {
      for (const row of [rowA, rowB]) {
        row.no_result = (row.no_result ?? 0) + 1;
        row.points += ptsNoResult;
      }
      continue;
    }
    if (innings) {
      const parts = runRateParts(m.score_payload ?? {}, templateConfig, lineupSizes[m.id]);
      if (parts) {
        for (const [id, mine, theirs] of [
          [rowA.registration_id, "A", "B"],
          [rowB.registration_id, "B", "A"],
        ] as const) {
          const r = rr.get(id)!;
          r.rf += parts[mine][0];
          r.bf += parts[mine][1];
          r.ra += parts[theirs][0];
          r.bb += parts[theirs][1];
        }
      }
    }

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
    ...(() => {
      const x = rr.get(r.registration_id)!;
      return { nrr: netRunRate(x.rf, x.bf, x.ra, x.bb), overs_faced: oversText(x.bf), overs_bowled: oversText(x.bb) };
    })(),
  }));

  rows.sort(
    (a, b) =>
      b.points - a.points ||
      (innings ? (b.nrr ?? 0) - (a.nrr ?? 0) : b.score_diff - a.score_diff) ||
      b.won - a.won ||
      a.display_name.toLowerCase().localeCompare(b.display_name.toLowerCase()),
  );
  return rows;
}
