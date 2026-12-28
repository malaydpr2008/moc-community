"use client";

import type { CategoryWinners, EventAwardsPage } from "@moc-community/api-client";
import { Award } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useFresh } from "@/components/domain/fresh";
import { WinnersGrid } from "@/components/domain/site/event-bits";
import { EventPageShare } from "@/components/domain/site/invite";
import { NOTHING_BOX, PAGE_TITLE, SECTION_TITLE } from "@/components/domain/site/plain-list";
import { fetchFestivalWinners } from "@/lib/events/api";
import { pickField } from "@/lib/pick";

const AGAIN_MS = 30_000;

/** The winners and awards of one event. What came with the page may be hours old, so the phone asks at once. */
export function EventWinners({ slug, first, awards }: { slug: string; first: CategoryWinners[] | null; awards: EventAwardsPage["awards"] }) {
  const t = useTranslations("site.winners");
  const ts = useTranslations("site.sections");
  const ta = useTranslations("awards");
  const locale = useLocale();
  const ask = React.useCallback(() => fetchFestivalWinners(slug), [slug]);
  const { data } = useFresh(ask, first, AGAIN_MS);
  const winners = data ?? [];
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className={PAGE_TITLE}>{ts("winners")}</h1>
        {(awards.length > 0 || winners.length > 0) && <EventPageShare page="winners" title={ts("winners")} />}
      </div>
      {/* Spec 018 Part D: the event's awards, once the Organizer publishes them. */}
      {awards.length > 0 && (
        <section className="space-y-2">
          <h2 className={SECTION_TITLE}>{ta("publicTitle")}</h2>
          <ul className="divide-y divide-border sm:grid sm:grid-cols-2 sm:gap-x-8 sm:divide-y-0">
            {awards.map((a) => (
              <li key={a.id} className="flex items-start gap-3 py-3">
                <Award className="mt-0.5 h-6 w-6 shrink-0 text-primary" aria-hidden="true" />
                <div>
                  <p className="text-base text-muted-foreground">{pickField(locale, a, "title")}</p>
                  <p className="text-lg font-bold">{pickField(locale, a, "winner_name")}</p>
                  {pickField(locale, a, "note") && <p className="text-base text-muted-foreground">{pickField(locale, a, "note")}</p>}
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
      {winners.length > 0 ? <WinnersGrid winners={winners} /> : awards.length === 0 && <p className={NOTHING_BOX}>{t("empty")}</p>}
    </>
  );
}
