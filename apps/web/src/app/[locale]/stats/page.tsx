import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import type { InningsStatsPage, Rankings } from "@moc-community/api-client";

import { SectionTitle } from "@/components/domain/site/event-bits";
import { LogGameButton, RankingTable, YearPicker } from "@/components/domain/site/stats-bits";
import { Link } from "@/i18n/routing";
import { buildPageMetadata } from "@/lib/seo/metadata";
import { fetchPublicJson } from "@/lib/site/server";
import { RecentGamesClient } from "./RecentGamesClient";
import { pickField } from "@/lib/pick";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "site.stats" });
  return buildPageMetadata({
    locale,
    path: "/stats",
    title: t("title"),
    description: t("subtitle"),
  });
}

function yearOf(value: string | string[] | undefined): number | null {
  const n = Number(Array.isArray(value) ? value[0] : value);
  return Number.isInteger(n) && n > 2000 && n < 3000 ? n : null;
}

/** Stats & rankings (spec 015 US6): who leads each game this year, from friendly games. */
export default async function StatsPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const year = yearOf((await searchParams).year);
  const t = await getTranslations("site.stats");
  const [data, innings] = await Promise.all([
    fetchPublicJson<Rankings>(`/api/v1/stats/rankings/${year ? `?year=${year}` : ""}`, 30),
    fetchPublicJson<InningsStatsPage>("/api/v1/innings-stats/", 60),
  ]);
  const ti = await getTranslations("inningsStats");

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-heading text-2xl font-extrabold tracking-tight sm:text-3xl">{t("title")}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{t("subtitle")}</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {data && <YearPicker years={data.years} year={data.year} basePath="/stats" />}
          <LogGameButton />
        </div>
      </div>

      {/* Spec 018 Part D: leaders from full scorecards, when there are any. */}
      {innings && innings.events.length > 0 && (
        <Link
          href="/stats/innings"
          className="flex min-h-14 items-center justify-between gap-3 rounded-xl border border-border bg-card p-4 hover:border-primary"
        >
          <span>
            <span className="block text-base font-bold">{ti("title")}</span>
            <span className="block text-sm text-muted-foreground">{ti("linkHint")}</span>
          </span>
          <span aria-hidden className="text-primary">→</span>
        </Link>
      )}

      {!data || data.games.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border bg-card p-8 text-center text-sm text-muted-foreground">
          {t("empty", { year: data?.year ?? new Date().getFullYear() })}
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          {data.games.map((g) => (
            <section key={g.module_slug}>
              <SectionTitle
                action={
                  <Link
                    href={`/stats/${g.module_slug}${year ? `?year=${year}` : ""}`}
                    className="text-sm font-semibold text-primary hover:underline"
                  >
                    {t("fullTable")}
                  </Link>
                }
              >
                {pickField(locale, g, "module_name")}
              </SectionTitle>
              <RankingTable game={g} limit={10} />
            </section>
          ))}
        </div>
      )}

      <RecentGamesClient />
    </div>
  );
}
