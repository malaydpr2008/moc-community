"use client";

import type { EventDashboard } from "@moc-community/api-client";
import { ArrowLeft, CheckCircle2, Circle } from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Link } from "@/i18n/routing";
import { fetchEventDashboard } from "@/lib/events/api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** Where each job is done: the existing screens. */
function jobHref(key: string, slug: string): string {
  switch (key) {
    case "entries":
    case "draws":
      return `/work/festivals?event=${slug}`;
    case "staff":
      return "/work/people";
    default:
      return `/events/${slug}/${key}`;
  }
}

/** Spec 011 Part D: the event's jobs in order, each opening the screen where it is done. */
export default function EventDashboardPage() {
  const params = useParams<{ slug: string }>();
  const slug = String(params?.slug ?? "");
  const t = useTranslations("eventHelper");
  const locale = useLocale();
  const [board, setBoard] = useState<EventDashboard | null | undefined>(undefined);

  useEffect(() => {
    void fetchEventDashboard(slug).then((res) => setBoard(res.ok && res.data ? res.data : null));
  }, [slug]);

  if (board === undefined) return <div className="h-40 animate-pulse rounded-xl bg-muted" />;
  if (board === null) return <p className="text-sm text-muted-foreground">{t("noDashboard")}</p>;

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <Link href="/work/events" className="inline-flex min-h-12 items-center gap-1.5 text-sm font-semibold text-muted-foreground">
        <ArrowLeft className="h-4 w-4" />
        {t("backToEvents")}
      </Link>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">{pickField(locale, board, "title")}</h1>
          <p className="text-sm text-muted-foreground">{board.is_published ? t("published") : t("draft")}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            href={`/work/events/${slug}/setup?step=${board.setup_step || 1}`}
            className="inline-flex min-h-12 items-center rounded-lg border border-border bg-card px-4 text-sm font-semibold"
          >
            {board.setup_step ? t("continueSetup", { step: board.setup_step }) : t("changeSetup")}
          </Link>
          <Link
            href={`/events/${slug}`}
            className="inline-flex min-h-12 items-center rounded-lg border border-border bg-card px-4 text-sm font-semibold"
          >
            {t("preview")}
          </Link>
          <Link
            href={`/work/events/${slug}/awards`}
            className="inline-flex min-h-12 items-center rounded-lg border border-border bg-card px-4 text-sm font-semibold"
          >
            {t("awards")}
          </Link>
        </div>
      </div>

      <ol className="space-y-3">
        {board.jobs.map((job, i) => (
          <li key={job.key}>
            <Link
              href={jobHref(job.key, slug)}
              className={cn(
                "flex min-h-16 items-center gap-3 rounded-xl border bg-card p-4 hover:border-primary",
                job.done ? "border-emerald-300 dark:border-emerald-800" : "border-border",
              )}
            >
              {job.done ? (
                <CheckCircle2 className="h-6 w-6 shrink-0 text-emerald-600" />
              ) : (
                <Circle className="h-6 w-6 shrink-0 text-muted-foreground" />
              )}
              <span className="min-w-0">
                <span className="block font-semibold">
                  {i + 1}. {t(`job.${job.key}`)}
                </span>
                <span className="block text-sm text-muted-foreground">
                  {t(`jobState.${job.key}`, { count: job.count, total: job.total })}
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ol>

      {board.groups.length > 0 && (
        <section className="space-y-2">
          <h2 className="font-heading text-lg font-bold">{t("groupsTitle")}</h2>
          {board.groups.map((g) => (
            <div key={g.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-card p-3">
              <span className="min-w-0">
                <span className="block text-sm font-semibold">
                  {pickField(locale, g, "module_name")} · {pickField(locale, g, "name")}
                </span>
                <span className="block text-sm text-muted-foreground">
                  {t("groupEntries", { count: g.entries })}
                  {g.needs_draw ? ` · ${g.drawn ? t("drawn") : t("notDrawn")}` : ""}
                  {g.has_winners ? ` · ${t("hasWinners")}` : ""}
                </span>
              </span>
              {g.needs_draw && (
                <Link
                  href={g.stage ? `/work/festivals?event=${slug}` : `/work/draw/${g.id}`}
                  className="inline-flex min-h-12 items-center rounded-lg border border-primary/40 bg-primary/5 px-4 text-sm font-semibold text-primary"
                >
                  {g.stage ? t("openOrder") : t("openDraw")}
                </Link>
              )}
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
