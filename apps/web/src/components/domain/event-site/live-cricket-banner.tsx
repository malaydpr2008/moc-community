"use client";

import type { LiveItem } from "@moc-community/api-client";
import { ArrowRight, Radio } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { Link } from "@/i18n/routing";
import { sideName } from "@/lib/draw";
import { fetchLiveFeed } from "@/lib/events/api";
import { chaseFrom } from "@/lib/events/live-score";
import { pickField } from "@/lib/pick";
import { rallyLiveFrom } from "@/lib/rally";

const POLL_MS = 20_000;

/**
 * Spec 022 FR-007 / SC-005: lightweight Live Scoreboard banner shown ONLY when
 * the event has an innings-style game or one scored point by point (`hasInnings`) AND a match is currently live.
 * Performs zero network requests when `hasInnings` is false, and renders null when idle.
 */
export function LiveCricketBanner({
  slug,
  hasInnings,
}: {
  slug: string;
  hasInnings: boolean;
}) {
  const t = useTranslations("liveScoreboard");
  const tRally = useTranslations("rally");
  const locale = useLocale();
  const [liveMatches, setLiveMatches] = useState<LiveItem[]>([]);
  const versionRef = useRef<string | undefined>(undefined);

  useEffect(() => {
    if (!hasInnings || !slug) {
      setLiveMatches([]);
      return;
    }
    let active = true;

    async function poll() {
      if (typeof document !== "undefined" && document.visibilityState === "hidden") return;
      const res = await fetchLiveFeed(slug, versionRef.current).catch(() => null);
      if (!active || !res || !res.ok || !res.data) return;
      if (res.data.unchanged) return;
      versionRef.current = res.data.version;
      const items = (res.data.live ?? []).filter(
        (item) => item.kind === "match" && (item.template_type === "CRICKET_INNINGS" || rallyLiveFrom(item.score_payload)),
      );
      setLiveMatches(items);
    }

    void poll();
    const id = window.setInterval(() => void poll(), POLL_MS);
    const onVisible = () => {
      if (document.visibilityState === "visible") void poll();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      active = false;
      window.clearInterval(id);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [slug, hasInnings]);

  if (!hasInnings || liveMatches.length === 0) return null;

  return (
    <section aria-label={t("title")} className="space-y-3">
      {liveMatches.map((m) => {
        const a = sideName(m.side_a_name, locale);
        const b = sideName(m.side_b_name, locale);
        const chase = chaseFrom(m.score_payload);
        const rally = rallyLiveFrom(m.score_payload);
        return (
          <Link
            key={m.id}
            href={`/events/${slug}/matches/${m.id}`}
            className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 border-red-500/70 bg-red-50/70 p-4 shadow-xs transition-colors hover:border-red-600 dark:bg-red-950/30"
          >
            <div className="min-w-0 space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-full bg-red-600 px-2.5 py-0.5 text-xs font-bold text-white">
                  <Radio className="h-3.5 w-3.5 animate-pulse" />
                  {t("liveBadge")}
                </span>
                <span className="truncate text-xs font-semibold text-muted-foreground">
                  {pickField(locale, m, "module_name")} · {pickField(locale, m, "category_name")}
                </span>
              </div>
              <p className="text-base font-extrabold text-foreground sm:text-lg">
                {a} <span className="font-semibold text-muted-foreground">vs</span> {b}
              </p>
              {rally && (
                <p className="text-2xl font-extrabold text-red-700 tabular-nums dark:text-red-300">
                  {rally.a}–{rally.b} <span className="text-base font-semibold">· {tRally("setN", { n: rally.set })}</span>
                  <span className="block text-base font-semibold">{tRally("setsWon", { a: rally.sets_won_a, b: rally.sets_won_b })}</span>
                </p>
              )}
              {m.score_summary && !rally && (
                <p className="font-mono text-base font-bold text-red-700 tabular-nums dark:text-red-300">
                  {m.score_summary}
                </p>
              )}
              {chase && <p className="text-sm font-semibold">{t("need", { runs: chase.need, balls: chase.balls })}</p>}
            </div>
            <span className="inline-flex min-h-11 items-center gap-1.5 rounded-lg bg-red-600 px-4 text-sm font-bold text-white">
              {t("openScorecard")}
              <ArrowRight className="h-4 w-4" />
            </span>
          </Link>
        );
      })}
    </section>
  );
}
