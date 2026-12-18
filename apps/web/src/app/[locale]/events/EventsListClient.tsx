"use client";

import { Calendar, MapPin, Trophy } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Link } from "@/i18n/routing";
import { fetchFestivals } from "@/lib/events/api";
import { localDb, type LocalFestivalRecord } from "@/lib/offline/db";

export function EventsListClient() {
  const t = useTranslations("events");
  const [festivals, setFestivals] = useState<LocalFestivalRecord[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    async function load() {
      const cached = await localDb.festivals
        .filter((f) => !f.is_casual_bucket && f.is_published)
        .toArray();
      if (active && cached.length > 0) {
        setFestivals(cached);
      }
      const res = await fetchFestivals(false);
      if (active && res.ok && res.data) {
        const list = res.data as unknown as LocalFestivalRecord[];
        setFestivals(list);
        await localDb.festivals.bulkPut(list).catch(() => {});
      }
      if (active) setLoading(false);
    }
    void load();
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-heading text-3xl font-extrabold tracking-tight text-foreground">
            {t("title")}
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">{t("subtitle")}</p>
        </div>
        <Link
          href="/casual"
          className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-border bg-card px-4 py-2 text-sm font-semibold text-foreground hover:border-orange-300"
        >
          <Trophy className="h-4 w-4 text-primary" />
          {t("viewCasualMatches")}
        </Link>
      </div>

      {loading && festivals.length === 0 ? (
        <div className="grid gap-4 md:grid-cols-2">
          {[1, 2].map((i) => (
            <div key={i} className="h-44 animate-pulse rounded-xl border border-border bg-card" />
          ))}
        </div>
      ) : festivals.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border bg-card p-10 text-center">
          <Trophy className="mx-auto h-10 w-10 text-muted-foreground/60" />
          <h2 className="mt-3 font-heading text-lg font-bold">{t("emptyTitle")}</h2>
          <p className="mt-1 text-sm text-muted-foreground">{t("emptySubtitle")}</p>
        </div>
      ) : (
        <div className="grid gap-5 md:grid-cols-2">
          {festivals.map((fest) => (
            <Link
              key={fest.id}
              href={`/events/${fest.slug}`}
              className="group flex flex-col justify-between rounded-xl border border-border bg-card p-6 shadow-xs transition-all hover:border-orange-400 hover:shadow-sm"
            >
              <div>
                <div className="mb-3 flex items-center justify-between gap-2">
                  <span className="inline-flex rounded-full bg-orange-50 px-3 py-0.5 text-xs font-bold text-orange-700 dark:bg-orange-950/60 dark:text-orange-300">
                    {t(`festivalStatus.${fest.status}`, { defaultValue: fest.status })}
                  </span>
                  <span className="text-xs font-medium text-muted-foreground tabular-nums">
                    {t("modulesCount", { count: fest.modules_count ?? 0 })}
                  </span>
                </div>
                <h2 className="font-heading text-xl font-bold text-foreground group-hover:text-primary">
                  {fest.title}
                </h2>
                {fest.description && (
                  <p className="mt-2 line-clamp-2 text-sm text-muted-foreground">
                    {fest.description}
                  </p>
                )}
              </div>

              <div className="mt-4 flex flex-wrap items-center gap-4 border-t border-border/60 pt-3 text-xs text-muted-foreground">
                {fest.start_date && (
                  <span className="inline-flex items-center gap-1.5">
                    <Calendar className="h-3.5 w-3.5" />
                    {fest.start_date}
                    {fest.end_date ? ` – ${fest.end_date}` : ""}
                  </span>
                )}
                {fest.venue && (
                  <span className="inline-flex items-center gap-1.5">
                    <MapPin className="h-3.5 w-3.5" />
                    {fest.venue}
                  </span>
                )}
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
