export interface MarkedEntry {
  performance: { status?: string; registration_id: string };
  submitted_judges_count: number;
  suggested_rank: number | null;
  is_tied: boolean;
}

/** The first three places by the judges' marks, once every judge has marked everybody who performed. */
export function marksState(data: { assigned_judges_count: number; entries: readonly MarkedEntry[] }) {
  const shown = data.entries.filter((e) => e.performance.status !== "ABSENT");
  const missing = shown.filter((e) => e.suggested_rank === null || e.submitted_judges_count < data.assigned_judges_count).length;
  const best = shown.filter((e) => e.suggested_rank !== null && e.suggested_rank <= 3);
  return {
    missing,
    tied: best.some((e) => e.is_tied),
    places: missing > 0 ? [] : best.map((e) => ({ rank: e.suggested_rank as number, registration_id: e.performance.registration_id })),
  };
}
