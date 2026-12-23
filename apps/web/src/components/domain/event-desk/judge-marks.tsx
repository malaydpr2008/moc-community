"use client";

import type { CategoryCulturalResults } from "@moc-community/api-client";
import { useTranslations } from "next-intl";
import * as React from "react";

import { SOFT } from "@/components/domain/event-desk/bits";
import { QuickPodiumPanel } from "@/components/domain/events/quick-podium-panel";
import { orOffline } from "@/lib/connection";
import { fetchCategoryCulturalResults } from "@/lib/events/api";
import { marksState } from "@/lib/judge-marks";
import { cn } from "@/lib/utils";

/** What the judges gave, best first, and the three names filled in from it. The organizer decides and publishes. */
export function JudgedWinners({ categoryId, listName, onChanged }: { categoryId: string; listName: string; onChanged: () => void | Promise<void> }) {
  const t = useTranslations("desk.game");
  const [data, setData] = React.useState<CategoryCulturalResults | null>(null);
  React.useEffect(() => {
    let here = true;
    void orOffline(fetchCategoryCulturalResults(categoryId)).then((r) => {
      if (here && r.ok && r.data) setData(r.data);
    });
    return () => {
      here = false;
    };
  }, [categoryId]);

  const state = React.useMemo(() => (data ? marksState(data) : null), [data]);
  const marked = data?.entries.filter((e) => e.suggested_rank !== null) ?? [];
  const note = state && !data?.winners_published && marked.length > 0 ? (state.missing > 0 ? t("marksMissing", { n: state.missing }) : state.tied ? t("marksEqual") : t("marksFilled")) : null;

  return (
    <div className="space-y-4">
      {note && <p className={cn(SOFT, "font-semibold")}>{note}</p>}
      <QuickPodiumPanel plain categoryId={categoryId} listName={listName} onChanged={onChanged} suggested={state?.places} />
      {marked.length > 0 && data && (
        <section className="space-y-2">
          <h2 className="font-heading text-lg font-bold">{t("marks")}</h2>
          <ol className="divide-y divide-border border-y border-border">
            {marked.map((e) => (
              <li key={e.performance.id} className="flex items-start gap-3 py-3">
                <span className="w-8 shrink-0 text-lg font-bold tabular-nums">{e.suggested_rank}</span>
                <span className="min-w-0 flex-1">
                  <strong className="block break-words text-[17px] leading-6">{e.performance.performer_name}</strong>
                  <span className="block break-words text-muted-foreground">
                    {e.judge_scores
                      .filter((s) => s.is_submitted)
                      .map((s) => `${s.judge_name} ${s.total_score}`)
                      .join(" · ")}
                  </span>
                </span>
                <strong className="shrink-0 text-lg tabular-nums">{e.computed_total_score}</strong>
              </li>
            ))}
          </ol>
        </section>
      )}
    </div>
  );
}
