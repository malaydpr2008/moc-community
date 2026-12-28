"use client";

import { Check } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import type { LocalPerformanceRecord } from "@/lib/offline/db";
import { pickField } from "@/lib/pick";

const ON_STAGE = "PERFORMING";
const DONE = "COMPLETED";

/** Is on stage, or was. Who comes next is not known: there is no order (spec 062). */
export const wasOnStage = (p: { status: string }): boolean => p.status === ON_STAGE || p.status === DONE;

interface Props {
  performances: LocalPerformanceRecord[];
  villageByRegId?: Record<string, string>;
}

/** Who is on stage now, and who was. */
export function CulturalLineupView({ performances, villageByRegId = {} }: Props) {
  const t = useTranslations("cultural");
  const locale = useLocale();
  const now = performances.filter((p) => p.status === ON_STAGE);
  const done = performances
    .filter((p) => p.status === DONE)
    .sort((a, b) => (b.updated_at ?? "").localeCompare(a.updated_at ?? ""));
  if (now.length + done.length === 0) return <p className="text-base text-muted-foreground">{t("emptyLineup")}</p>;

  const about = (p: LocalPerformanceRecord) => (
    <span className="min-w-0 flex-1 break-words">
      <strong className="block text-[17px] leading-6">{pickField(locale, p, "performer_name")}</strong>
      {(p.title_or_topic || villageByRegId[p.registration_id]) && (
        <span className="block text-muted-foreground">
          {[p.title_or_topic, villageByRegId[p.registration_id]].filter(Boolean).join(" · ")}
        </span>
      )}
    </span>
  );
  return (
    <div className="space-y-6">
      {now.map((p) => (
        <div key={p.id} className="space-y-1 rounded-xl border-2 border-primary bg-accent p-4">
          <p className="font-bold text-primary">{t("onStageNow")}</p>
          <div className="flex">{about(p)}</div>
        </div>
      ))}
      {done.length > 0 && (
        <section className="space-y-1">
          <h3 className="font-heading text-xl font-bold">{t("wereOnStage", { count: done.length })}</h3>
          <ul className="divide-y divide-border">
            {done.map((p) => (
              <li key={p.id} className="flex items-start gap-3 py-3">
                <Check className="mt-0.5 h-5 w-5 shrink-0 text-emerald-700 dark:text-emerald-300" aria-hidden="true" />
                {about(p)}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
