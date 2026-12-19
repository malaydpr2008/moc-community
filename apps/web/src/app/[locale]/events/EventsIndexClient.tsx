"use client";

import * as React from "react";
import { Search } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { EventLiveCount, FestivalList } from "@moc-community/api-client";

import { EventCard, SectionTitle } from "@/components/domain/site/event-bits";
import { eventState } from "@/lib/events/dates";
import { pickField } from "@/lib/pick";

/**
 * Spec 019 US8: live now (with live counts), coming up, and finished by year, with search by name
 * (English or Hindi) and filters by year and activity.
 */
export function EventsIndexClient({
  events,
  liveCounts,
}: {
  events: FestivalList[];
  liveCounts: EventLiveCount[];
}) {
  const t = useTranslations("site.eventsIndex");
  const locale = useLocale();
  const [query, setQuery] = React.useState("");
  const [year, setYear] = React.useState("");
  const [activity, setActivity] = React.useState("");

  const counts = new Map(liveCounts.map((c) => [c.slug, c.matches_live + c.performances_live]));
  const years = Array.from(new Set(events.map((f) => (f.start_date ?? "").slice(0, 4)).filter(Boolean))).sort(
    (a, b) => b.localeCompare(a),
  );
  const activityNames = new Map<string, string>();
  for (const f of events) {
    for (const a of f.activities ?? []) {
      if (!activityNames.has(a.slug)) activityNames.set(a.slug, pickField(locale, a, "name"));
    }
  }

  const q = query.trim().toLowerCase();
  const shown = events.filter((f) => {
    if (q && !`${f.title} ${f.title_hi ?? ""} ${f.short_name ?? ""} ${f.short_name_hi ?? ""}`.toLowerCase().includes(q)) {
      return false;
    }
    if (year && !(f.start_date ?? "").startsWith(year)) return false;
    if (activity && !(f.activities ?? []).some((a) => a.slug === activity)) return false;
    return true;
  });

  const live: FestivalList[] = [];
  const upcoming: FestivalList[] = [];
  const undated: FestivalList[] = [];
  const byYear = new Map<string, FestivalList[]>();
  for (const f of shown) {
    const state = eventState(f.start_date, f.end_date).kind;
    if (state === "live") live.push(f);
    else if (state === "startsIn") upcoming.push(f);
    else if (state === "finished") {
      const y = (f.start_date ?? "").slice(0, 4);
      byYear.set(y, [...(byYear.get(y) ?? []), f]);
    } else undated.push(f);
  }
  live.sort(
    (a, b) =>
      Number(b.is_current) - Number(a.is_current) || (a.start_date ?? "").localeCompare(b.start_date ?? ""),
  );
  upcoming.sort((a, b) => (a.start_date ?? "").localeCompare(b.start_date ?? ""));
  for (const list of byYear.values()) list.sort((a, b) => (b.start_date ?? "").localeCompare(a.start_date ?? ""));
  const finishedYears = Array.from(byYear.keys()).sort((a, b) => b.localeCompare(a));

  const grid = (list: FestivalList[]) => (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {list.map((f) => (
        <EventCard key={f.id} festival={f} liveCount={counts.get(f.slug ?? "")} />
      ))}
    </div>
  );
  const select = "min-h-11 rounded-lg border border-border bg-background px-3 text-sm";

  return (
    <div className="space-y-8">
      {events.length > 1 && (
        <div className="flex flex-wrap gap-2">
          <label className="relative min-w-0 flex-1 basis-56">
            <span className="sr-only">{t("search")}</span>
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t("search")}
              className="min-h-11 w-full rounded-lg border border-border bg-background pl-9 pr-3 text-sm"
            />
          </label>
          {years.length > 1 && (
            <select aria-label={t("year")} value={year} onChange={(e) => setYear(e.target.value)} className={select}>
              <option value="">{t("allYears")}</option>
              {years.map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </select>
          )}
          {activityNames.size > 1 && (
            <select
              aria-label={t("activity")}
              value={activity}
              onChange={(e) => setActivity(e.target.value)}
              className={select}
            >
              <option value="">{t("allActivities")}</option>
              {Array.from(activityNames.entries()).map(([slug, name]) => (
                <option key={slug} value={slug}>
                  {name}
                </option>
              ))}
            </select>
          )}
        </div>
      )}

      {events.length > 0 && shown.length === 0 && (
        <p className="rounded-xl border border-dashed border-border bg-card p-8 text-center text-sm text-muted-foreground">
          {t("noneMatch")}
        </p>
      )}
      {live.length > 0 && (
        <section>
          <SectionTitle>{t("liveNow")}</SectionTitle>
          {grid(live)}
        </section>
      )}
      {upcoming.length > 0 && (
        <section>
          <SectionTitle>{t("upcoming")}</SectionTitle>
          {grid(upcoming)}
        </section>
      )}
      {undated.length > 0 && (
        <section>
          <SectionTitle>{t("undated")}</SectionTitle>
          {grid(undated)}
        </section>
      )}
      {finishedYears.map((y) => (
        <section key={y}>
          <SectionTitle>{t("finishedIn", { year: y })}</SectionTitle>
          {grid(byYear.get(y) ?? [])}
        </section>
      ))}
    </div>
  );
}
