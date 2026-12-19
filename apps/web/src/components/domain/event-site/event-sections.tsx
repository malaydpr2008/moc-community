"use client";

import * as React from "react";
import { GitBranch, ListOrdered, Medal, Radio } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { MatchPublic, PerformanceEntry } from "@moc-community/api-client";

import { Link } from "@/i18n/routing";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import {
  isBye,
  scoreSummary,
  useFestivalBundle,
  type FestivalBundle,
} from "@/components/domain/event-site/use-festival-bundle";

const DONE = new Set(["COMPLETED", "WALKOVER"]);

function Loading() {
  return <div className="h-40 animate-pulse rounded-xl border border-border bg-card" />;
}

function Empty({ text }: { text: string }) {
  return (
    <div className="rounded-xl border border-dashed border-border bg-card p-8 text-center text-sm text-muted-foreground">
      {text}
    </div>
  );
}

function names(bundle: FestivalBundle) {
  const modules = new Map(bundle.modules.map((m) => [m.id, m]));
  const categories = new Map(bundle.categories.map((c) => [c.id, c]));
  return {
    moduleOf(categoryId: string) {
      const cat = categories.get(categoryId);
      return cat ? modules.get(cat.module_id) : undefined;
    },
    category(categoryId: string) {
      return categories.get(categoryId);
    },
  };
}

function timeLabel(locale: string, iso: string | null | undefined): string {
  if (!iso) return "";
  return new Intl.DateTimeFormat(locale === "hi" ? "hi-IN" : "en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(iso));
}

function MatchRow({ match, slug }: { match: MatchPublic; slug: string }) {
  const t = useTranslations("site.schedule");
  const locale = useLocale();
  const live = match.status === "IN_PROGRESS";
  const score = scoreSummary(match.score_payload);
  return (
    <Link
      href={`/events/${slug}/activities/${match.module_slug}`}
      className={cn(
        "flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4 shadow-xs hover:border-orange-300",
        live ? "border-red-300 dark:border-red-900" : "border-border",
      )}
    >
      <div className="min-w-0">
        <p className="text-xs font-semibold text-muted-foreground">
          {pickField(locale, match, "module_name")} · {pickField(locale, match, "category_name")} ·{" "}
          {match.round_label}
        </p>
        <p className="mt-1 font-semibold">
          <span className={match.winner_side === "A" ? "font-extrabold" : undefined}>{match.side_a_name || t("tbd")}</span>
          <span className="mx-2 text-muted-foreground">{t("vs")}</span>
          <span className={match.winner_side === "B" ? "font-extrabold" : undefined}>{match.side_b_name || t("tbd")}</span>
        </p>
      </div>
      <div className="text-right text-sm">
        {live ? (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-red-600 px-2.5 py-0.5 text-xs font-bold text-white">
            <Radio className="h-3 w-3" />
            {t("liveNow")}
          </span>
        ) : DONE.has(match.status ?? "") ? null : (
          <span className="text-xs text-muted-foreground">
            {timeLabel(locale, match.scheduled_at) || t("timeTba")}
            {match.court_or_table ? ` · ${match.court_or_table}` : ""}
          </span>
        )}
        {score && <p className="font-mono font-bold tabular-nums">{score}</p>}
      </div>
    </Link>
  );
}

/** What is on: live first, then the coming matches and performances in time order (spec 015 FR-002). */
export function ScheduleView({ slug }: { slug: string }) {
  const t = useTranslations("site.schedule");
  const locale = useLocale();
  const { bundle, loading } = useFestivalBundle(slug);
  if (!bundle) return loading ? <Loading /> : <Empty text={t("empty")} />;
  const lookup = names(bundle);

  const matches = bundle.matches
    .filter((m) => !isBye(m.score_payload) && !DONE.has(m.status ?? "") && m.status !== "CANCELLED")
    .sort((a, b) => {
      const live = Number(b.status === "IN_PROGRESS") - Number(a.status === "IN_PROGRESS");
      if (live) return live;
      if (a.scheduled_at && b.scheduled_at) return a.scheduled_at.localeCompare(b.scheduled_at);
      if (a.scheduled_at) return -1;
      if (b.scheduled_at) return 1;
      return (a.round_number ?? 0) - (b.round_number ?? 0);
    });
  const performances = bundle.performances
    .filter((p) => p.status === "SCHEDULED" || p.status === "PERFORMING")
    .sort(
      (a, b) =>
        Number(b.status === "PERFORMING") - Number(a.status === "PERFORMING") ||
        (a.order_number ?? 0) - (b.order_number ?? 0),
    );

  if (!matches.length && !performances.length) return <Empty text={t("nothingLeft")} />;

  return (
    <div className="space-y-6">
      {matches.length > 0 && (
        <section className="space-y-3">
          <h2 className="font-heading text-lg font-bold">{t("matches")}</h2>
          {matches.map((m) => (
            <MatchRow key={m.id} match={m} slug={slug} />
          ))}
        </section>
      )}
      {performances.length > 0 && (
        <section className="space-y-3">
          <h2 className="font-heading text-lg font-bold">{t("stage")}</h2>
          {performances.map((p) => {
            const mod = lookup.moduleOf(p.category_id);
            const live = p.status === "PERFORMING";
            return (
              <Link
                key={p.id}
                href={mod ? `/events/${slug}/activities/${mod.slug}` : `/events/${slug}`}
                className={cn(
                  "flex items-center justify-between gap-3 rounded-xl border bg-card p-4 shadow-xs hover:border-orange-300",
                  live ? "border-red-300 dark:border-red-900" : "border-border",
                )}
              >
                <div className="min-w-0">
                  <p className="text-xs font-semibold text-muted-foreground">
                    {pickField(locale, mod, "name")} ·{" "}
                    {pickField(locale, lookup.category(p.category_id), "name")}
                  </p>
                  <p className="mt-1 font-semibold">
                    <span className="mr-2 font-mono text-xs text-muted-foreground">#{p.order_number}</span>
                    {p.performer_name}
                    {p.title_or_topic ? ` — ${p.title_or_topic}` : ""}
                  </p>
                </div>
                {live && (
                  <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-red-600 px-2.5 py-0.5 text-xs font-bold text-white">
                    <Radio className="h-3 w-3" />
                    {t("onStage")}
                  </span>
                )}
              </Link>
            );
          })}
        </section>
      )}
    </div>
  );
}

/** Every bracket and league of the event, each opening its activity page (spec 015 FR-002). */
export function DrawsView({ slug }: { slug: string }) {
  const t = useTranslations("site.draws");
  const locale = useLocale();
  const { bundle, loading } = useFestivalBundle(slug, 60_000);
  if (!bundle) return loading ? <Loading /> : <Empty text={t("empty")} />;
  const lookup = names(bundle);
  const counts = new Map<string, { total: number; done: number }>();
  for (const m of bundle.matches) {
    if (isBye(m.score_payload)) continue;
    const c = counts.get(m.category_id) ?? { total: 0, done: 0 };
    c.total += 1;
    if (DONE.has(m.status ?? "")) c.done += 1;
    counts.set(m.category_id, c);
  }
  const draws = bundle.categories.filter(
    (c) => (c.format === "KNOCKOUT" || c.format === "ROUND_ROBIN") && counts.get(c.id)?.total,
  );
  if (!draws.length) return <Empty text={t("empty")} />;

  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {draws.map((c) => {
        const mod = lookup.moduleOf(c.id);
        const count = counts.get(c.id) ?? { total: 0, done: 0 };
        return (
          <Link
            key={c.id}
            href={mod ? `/events/${slug}/activities/${mod.slug}` : `/events/${slug}`}
            className="rounded-xl border border-border bg-card p-4 shadow-xs hover:border-orange-300"
          >
            <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              {pickField(locale, mod, "name")}
            </p>
            <p className="mt-1 font-heading text-base font-bold">{pickField(locale, c, "name")}</p>
            <p className="mt-2 inline-flex items-center gap-1.5 text-sm text-muted-foreground">
              {c.format === "KNOCKOUT" ? <GitBranch className="h-4 w-4" /> : <ListOrdered className="h-4 w-4" />}
              {c.format === "KNOCKOUT" ? t("knockout") : t("league")}
              {" · "}
              {t("played", { done: count.done, total: count.total })}
            </p>
          </Link>
        );
      })}
    </div>
  );
}

/** Results as they come in: finished matches newest first, and published stage results. */
export function ResultsView({ slug }: { slug: string }) {
  const t = useTranslations("site.results");
  const locale = useLocale();
  const { bundle, loading } = useFestivalBundle(slug);
  if (!bundle) return loading ? <Loading /> : <Empty text={t("empty")} />;
  const lookup = names(bundle);

  const matches = bundle.matches
    .filter((m) => !isBye(m.score_payload) && DONE.has(m.status ?? ""))
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at));

  const staged = new Map<string, PerformanceEntry[]>();
  for (const p of bundle.performances) {
    if (p.final_rank == null || !lookup.category(p.category_id)?.winners_published) continue;
    staged.set(p.category_id, [...(staged.get(p.category_id) ?? []), p]);
  }

  if (!matches.length && !staged.size) return <Empty text={t("empty")} />;

  return (
    <div className="space-y-6">
      {staged.size > 0 && (
        <section className="space-y-3">
          <h2 className="font-heading text-lg font-bold">{t("stage")}</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            {[...staged.entries()].map(([categoryId, entries]) => (
              <div key={categoryId} className="rounded-xl border border-border bg-card p-4 shadow-xs">
                <p className="text-xs font-semibold text-muted-foreground">
                  {pickField(locale, lookup.moduleOf(categoryId), "name")} ·{" "}
                  {pickField(locale, lookup.category(categoryId), "name")}
                </p>
                <ol className="mt-2 space-y-1.5">
                  {entries
                    .sort((a, b) => (a.final_rank ?? 99) - (b.final_rank ?? 99))
                    .map((p) => (
                      <li key={p.id} className="flex items-center gap-2 text-sm">
                        {(p.final_rank ?? 99) <= 3 && <Medal className="h-4 w-4 text-amber-500" aria-hidden="true" />}
                        <span className="font-mono text-xs text-muted-foreground">{p.final_rank}.</span>
                        <span className="font-medium">{p.performer_name}</span>
                        {p.award_label && <span className="text-xs text-muted-foreground">· {p.award_label}</span>}
                      </li>
                    ))}
                </ol>
              </div>
            ))}
          </div>
        </section>
      )}
      {matches.length > 0 && (
        <section className="space-y-3">
          <h2 className="font-heading text-lg font-bold">{t("matches")}</h2>
          {matches.map((m) => (
            <MatchRow key={m.id} match={m} slug={slug} />
          ))}
        </section>
      )}
    </div>
  );
}
