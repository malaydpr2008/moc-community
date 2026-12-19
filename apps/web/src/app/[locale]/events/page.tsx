import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import type { FestivalList } from "@moc-community/api-client";

import { EventCard, SectionTitle } from "@/components/domain/site/event-bits";
import { eventState } from "@/lib/events/dates";
import { buildPageMetadata } from "@/lib/seo/metadata";
import { fetchPublicJson } from "@/lib/site/server";

export const revalidate = 30;

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "site.eventsIndex" });
  return buildPageMetadata({
    locale,
    path: "/events",
    title: t("title"),
    description: t("subtitle"),
  });
}

/** Live now (current first), upcoming (soonest first), finished by year (newest first) — spec 015 FR-003. */
export default async function EventsPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("site.eventsIndex");
  const all = ((await fetchPublicJson<FestivalList[]>("/api/v1/festivals/", 30)) ?? []).filter(
    (f) => f.is_published !== false && !f.is_casual_bucket,
  );

  const live: FestivalList[] = [];
  const upcoming: FestivalList[] = [];
  const finished: FestivalList[] = [];
  const undated: FestivalList[] = [];
  for (const f of all) {
    const state = eventState(f.start_date, f.end_date).kind;
    if (state === "live") live.push(f);
    else if (state === "startsIn") upcoming.push(f);
    else if (state === "finished") finished.push(f);
    else undated.push(f);
  }
  live.sort((a, b) => Number(b.is_current) - Number(a.is_current) || (a.start_date ?? "").localeCompare(b.start_date ?? ""));
  upcoming.sort((a, b) => (a.start_date ?? "").localeCompare(b.start_date ?? ""));
  finished.sort((a, b) => (b.start_date ?? "").localeCompare(a.start_date ?? ""));

  const byYear = new Map<string, FestivalList[]>();
  for (const f of finished) {
    const year = (f.start_date ?? "").slice(0, 4);
    byYear.set(year, [...(byYear.get(year) ?? []), f]);
  }

  const grid = (list: FestivalList[]) => (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {list.map((f) => (
        <EventCard key={f.id} festival={f} />
      ))}
    </div>
  );

  return (
    <div className="space-y-8">
      <div>
        <h1 className="font-heading text-2xl font-extrabold tracking-tight sm:text-3xl">{t("title")}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{t("subtitle")}</p>
      </div>

      {all.length === 0 && (
        <div className="rounded-xl border border-dashed border-border bg-card p-8 text-center">
          <p className="font-semibold">{t("emptyTitle")}</p>
          <p className="mt-1 text-sm text-muted-foreground">{t("emptySubtitle")}</p>
        </div>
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
      {[...byYear.entries()].map(([year, list]) => (
        <section key={year}>
          <SectionTitle>{t("finishedIn", { year })}</SectionTitle>
          {grid(list)}
        </section>
      ))}
    </div>
  );
}
