import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import type { InningsStatsPage, Leader } from "@moc-community/api-client";

import { Link } from "@/i18n/routing";
import { pickField } from "@/lib/pick";
import { buildPageMetadata } from "@/lib/seo/metadata";
import { fetchPublicJson } from "@/lib/site/server";
import { cn } from "@/lib/utils";

export const revalidate = 60;

type Search = Promise<Record<string, string | string[] | undefined>>;
const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? "";
const BOARDS = ["most_runs", "most_wickets", "highest_score", "best_bowling", "most_catches", "best_strike_rate"] as const;

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "inningsStats" });
  return buildPageMetadata({ locale, path: "/stats/innings", title: t("title"), description: t("subtitle") });
}

/** Spec 018 Part D: leaders of innings games from full scorecards, by event or year. */
export default async function InningsStatsPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Search;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("inningsStats");
  const sp = await searchParams;
  const event = one(sp.event).slice(0, 80);
  const year = Number(one(sp.year)) || 0;
  const query = event ? `?event=${encodeURIComponent(event)}` : year ? `?year=${year}` : "";
  const data = await fetchPublicJson<InningsStatsPage>(`/api/v1/innings-stats/${query}`, 60);

  const chip = (href: string, label: string, active: boolean) => (
    <Link
      key={href}
      href={href}
      className={cn(
        "inline-flex min-h-12 items-center rounded-full border px-4 text-sm font-semibold",
        active ? "border-primary bg-primary/10 text-primary" : "border-border bg-card hover:border-primary",
      )}
    >
      {label}
    </Link>
  );

  return (
    <div className="space-y-6">
      <div>
        <Link href="/stats" className="inline-flex min-h-11 items-center text-sm font-semibold text-muted-foreground hover:text-foreground">
          ← {t("back")}
        </Link>
        <h1 className="font-heading text-2xl font-extrabold tracking-tight sm:text-3xl">{t("title")}</h1>
        <p className="mt-1 text-base text-muted-foreground">{t("subtitle")}</p>
      </div>

      {!data || data.events.length === 0 ? (
        <p className="rounded-xl border border-dashed border-border bg-card p-8 text-center text-base text-muted-foreground">
          {t("empty")}
        </p>
      ) : (
        <>
          <nav aria-label={t("filter")} className="flex flex-wrap gap-2">
            {chip("/stats/innings", t("allTime"), !event && !year)}
            {data.years.map((y) => chip(`/stats/innings?year=${y}`, String(y), !event && year === y))}
            {data.events.map((e) => chip(`/stats/innings?event=${e.slug}`, pickField(locale, e, "title"), event === e.slug))}
          </nav>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {BOARDS.map((board) => (
              <Board
                key={board}
                title={t(`board.${board}`)}
                hint={board === "best_strike_rate" ? t("minBalls", { count: data.leaders.min_balls }) : ""}
                rows={data.leaders[board]}
                empty={t("noneYet")}
              />
            ))}
          </div>
        </>
      )}
    </div>
  );
}

function Board({ title, hint, rows, empty }: { title: string; hint: string; rows: Leader[]; empty: string }) {
  return (
    <section className="rounded-xl border border-border bg-card p-4">
      <h2 className="font-heading text-lg font-bold">{title}</h2>
      {hint && <p className="text-sm text-muted-foreground">{hint}</p>}
      {rows.length === 0 ? (
        <p className="mt-2 text-sm text-muted-foreground">{empty}</p>
      ) : (
        <ol className="mt-2 divide-y divide-border/70">
          {rows.map((r, i) => (
            <li key={r.member_id} className="flex min-h-12 items-center gap-3 py-2">
              <span className="w-5 text-sm font-bold tabular-nums text-muted-foreground">{i + 1}</span>
              <span className={cn("flex-1 text-base", i === 0 && "font-bold")}>{r.name}</span>
              <span className="text-base font-bold tabular-nums">{r.value}</span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
