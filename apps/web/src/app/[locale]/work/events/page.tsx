"use client";

import type { FestivalList } from "@moc-community/api-client";
import { Plus, Trash2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { Go, Mark, PageHead } from "@/components/domain/event-desk/bits";
import { NOTHING_BOX } from "@/components/domain/site/plain-list";
import { useSite } from "@/components/domain/site-provider";
import { LoadingBox } from "@/components/ui/loading-box";
import { fetchFestivals } from "@/lib/events/api";
import { formatDateRange } from "@/lib/events/dates";
import { pickField } from "@/lib/pick";

/** All events, one card each, the main one first (spec 039, T014). The practice event has a page of its own. */
export default function WorkEventsPage() {
  const t = useTranslations("eventHelper");
  const tCleanUp = useTranslations("cleanUp");
  const locale = useLocale();
  const { session, isLoading } = useAuth();
  const main = useSite().current?.festival?.slug;
  const [events, setEvents] = useState<FestivalList[] | null>(null);
  const mine = Boolean(session.is_global_admin);

  useEffect(() => {
    if (!session.authenticated) return;
    void fetchFestivals(true).then((res) => {
      if (!res.ok || !res.data) return; // "No events" would be wrong; the grey box says it takes long.
      setEvents(res.data.filter((f) => !f.is_casual_bucket && !f.is_practice && mine));
    });
  }, [session.authenticated, mine]);

  if (isLoading || !session.authenticated) return null;

  const isMain = (f: FestivalList) => Boolean(main) && f.slug === main;
  const sorted = [...(events ?? [])].sort((a, b) => Number(isMain(b)) - Number(isMain(a)));

  return (
    <div className="space-y-5">
      <PageHead title={t("eventsTitle")} back={{ href: "/work", label: t("backToWorkspace") }}>
        {mine && (
          <Go href="/work/events/new" look="dark" icon={Plus}>
            {t("newEvent")}
          </Go>
        )}
      </PageHead>

      {events === null ? (
        <LoadingBox className="h-24 rounded-xl bg-secondary" />
      ) : sorted.length === 0 ? (
        <p className={NOTHING_BOX}>{t("noEvents")}</p>
      ) : (
        <ul className="space-y-3">
          {sorted.map((f) => {
            const name = pickField(locale, f, "title");
            return (
              <li key={f.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-border bg-card p-4">
                <div className="min-w-0 flex-[1_1_260px]">
                  <h2 className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-lg font-bold leading-6">
                    <span className="min-w-0 break-words">{name}</span>
                    {!f.is_published ? <Mark>{t("draftTag")}</Mark> : isMain(f) && <Mark mood="ok">{t("mainTag")}</Mark>}
                  </h2>
                  <p className="break-words text-muted-foreground">
                    {[f.start_date && formatDateRange(locale, f.start_date, f.end_date), t(f.is_published ? "seen" : "hidden")]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                </div>
                <div className="flex flex-1 gap-2 sm:flex-none">
                  <Go href={`/work/events/${f.slug ?? ""}`} look="dark" label={t("openNamed", { name })} className="flex-1">
                    {t("open")}
                  </Go>
                  <Go
                    href={`/work/events/${f.slug ?? ""}/delete`}
                    icon={Trash2}
                    label={tCleanUp("eventTitle", { name })}
                    className="flex-1"
                  >
                    {tCleanUp("deleteLink")}
                  </Go>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
