import type { Metadata } from "next";
import { ArrowLeft } from "lucide-react";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import type { GameRanking, Rankings } from "@moc-community/api-client";

import { RankingTable, YearPicker } from "@/components/domain/site/stats-bits";
import { Link } from "@/i18n/routing";
import { buildPageMetadata } from "@/lib/seo/metadata";
import { fetchPublicJson } from "@/lib/site/server";
import { pickField } from "@/lib/pick";

function yearOf(value: string | string[] | undefined): number | null {
  const n = Number(Array.isArray(value) ? value[0] : value);
  return Number.isInteger(n) && n > 2000 && n < 3000 ? n : null;
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; activity: string }>;
}): Promise<Metadata> {
  const { locale, activity } = await params;
  const t = await getTranslations({ locale, namespace: "site.stats" });
  const game = await fetchPublicJson<GameRanking>(
    `/api/v1/stats/rankings/${encodeURIComponent(activity)}/`,
  );
  return buildPageMetadata({
    locale,
    path: `/stats/${activity}`,
    title: `${(game && pickField(locale, game, "module_name")) || t("title")} — ${t("title")}`,
    description: t("subtitle"),
  });
}

/** One game's full friendly leaderboard for a year. */
export default async function GameRankingPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string; activity: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { locale, activity } = await params;
  setRequestLocale(locale);
  const year = yearOf((await searchParams).year);
  const t = await getTranslations("site.stats");
  const qs = year ? `?year=${year}` : "";
  const [game, all] = await Promise.all([
    fetchPublicJson<GameRanking>(`/api/v1/stats/rankings/${encodeURIComponent(activity)}/${qs}`, 30),
    fetchPublicJson<Rankings>(`/api/v1/stats/rankings/${qs}`, 60),
  ]);
  if (!game) notFound();

  return (
    <div className="space-y-6">
      <Link
        href="/stats"
        className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("title")}
      </Link>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="font-heading text-2xl font-extrabold tracking-tight sm:text-3xl">
          {pickField(locale, game, "module_name")} · {game.year}
        </h1>
        {all && <YearPicker years={all.years} year={game.year} basePath={`/stats/${activity}`} />}
      </div>
      {game.rows.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border bg-card p-8 text-center text-sm text-muted-foreground">
          {t("empty", { year: game.year })}
        </div>
      ) : (
        <RankingTable game={game} />
      )}
    </div>
  );
}
