"use client";

import { ArrowLeft, Maximize2, WifiOff } from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useEventSchedule } from "@/components/domain/event-site/use-event-schedule";
import { useFestivalBundle } from "@/components/domain/event-site/use-festival-bundle";
import { useLiveFeed, useNow } from "@/components/domain/live/use-live-feed";
import { LoadingBox } from "@/components/ui/loading-box";
import { Link } from "@/i18n/routing";
import { sideName } from "@/lib/draw";
import { timeInWords } from "@/lib/events/event-home";
import { inSections, matchRows, type MatchRow } from "@/lib/events/find-match";
import { dateOfDay } from "@/lib/events/schedule-day";
import { dayLabel, dayOf } from "@/lib/live";
import { pickField } from "@/lib/pick";
import { rallyLiveFrom } from "@/lib/rally";
import { todayIso } from "@/lib/events/dates";

const BUTTON =
  "inline-flex min-h-12 items-center gap-2 rounded-xl border border-stone-600 px-4 text-lg font-semibold text-white hover:border-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white";
const H2 = "font-heading text-2xl font-extrabold lg:text-3xl";
/** What fits on a screen that nobody scrolls. */
const NEXT = 8, LAST = 4;
const NO_ENTRIES = new Map<string, string[]>();

/** What is on now, what comes next and the last results, big enough for a screen in the hall. */
export default function TvPage() {
  const slug = String(useParams<{ slug: string }>()?.slug ?? "");
  const t = useTranslations("schedule");
  const tFind = useTranslations("findMatch");
  const tRally = useTranslations("rally");
  const locale = useLocale();
  const { data, loading, notFound } = useEventSchedule(slug);
  const { bundle, loading: opening } = useFestivalBundle(slug);
  const { feed, offline } = useLiveFeed(slug);
  const now = useNow(10_000);
  const start = bundle?.festival.start_date ?? null;

  const sections = React.useMemo(() => {
    const rows = matchRows(bundle ?? { modules: [], categories: [], matches: [], performances: [] }, data?.tracks ?? [], {
      locale,
      dayOf,
      dateOfDay: (day) => (start ? dateOfDay(start, day) : ""),
      entries: NO_ENTRIES,
    });
    return new Map(inSections(rows).map((s) => [s.state, s.rows]));
  }, [bundle, data, locale, start]);

  if ((loading || opening) && !data && !bundle) return <LoadingBox className="h-[70vh] rounded-3xl bg-stone-900" />;

  const live = feed?.live ?? [];
  // Who is on stage comes with the live matches; a programme between two people only from the schedule.
  const onStage = new Set(live.filter((i) => i.kind === "performance").map((i) => i.category_id));
  const races = (sections.get("live") ?? []).filter((r) => r.kind !== "match" && !onStage.has(r.itemId));
  const next = (sections.get("upcoming") ?? []).filter((r) => r.kind !== "match" || r.names.some(Boolean)).slice(0, NEXT);
  const last = (sections.get("finished") ?? []).filter((r) => r.kind === "match").slice(0, LAST);
  const today = todayIso();
  const what = (r: MatchRow) => [r.game, r.group, r.round].filter(Boolean).join(", ");
  const who = (r: MatchRow) => r.onStage || r.names.filter(Boolean).join(" – ");

  const fullScreen = () => {
    if (document.fullscreenElement) void document.exitFullscreen?.().catch(() => {});
    else void document.getElementById("tv")?.requestFullscreen?.().catch(() => {});
  };

  return (
    <div id="tv" className="min-h-[75vh] space-y-8 overflow-y-auto rounded-3xl bg-stone-950 p-5 text-white sm:p-8">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="min-w-0 break-words font-heading text-3xl font-extrabold lg:text-5xl">
          {pickField(locale, bundle?.festival, "title") || data?.festivalTitle || slug}
        </h1>
        <div className="flex flex-wrap items-center gap-3">
          <strong className="text-3xl tabular-nums lg:text-5xl">{timeInWords(locale, new Date(now).toISOString())}</strong>
          <button type="button" onClick={fullScreen} className={BUTTON}>
            <Maximize2 className="h-5 w-5" aria-hidden="true" />
            {t("tvFull")}
          </button>
          <Link href={`/events/${slug}/schedule`} className={BUTTON}>
            <ArrowLeft className="h-5 w-5" aria-hidden="true" />
            {tFind("title")}
          </Link>
        </div>
      </header>

      {(offline || data?.offline) && (
        <p role="status" className="flex items-center gap-3 rounded-xl bg-stone-800 px-4 py-3 text-lg font-semibold">
          <WifiOff className="h-6 w-6 shrink-0" aria-hidden="true" />
          {tFind("offline")}
        </p>
      )}
      {(feed?.notices ?? []).map((n) => (
        <p key={n.id} className="break-words rounded-xl bg-white px-5 py-4 text-xl font-bold text-stone-950 lg:text-2xl">
          {pickField(locale, n, "text")}
        </p>
      ))}
      {data?.activeBreak && (
        <p className="rounded-xl bg-white px-5 py-4 text-2xl font-bold text-stone-950">
          {tFind("breakNow", {
            title: pickField(locale, data.activeBreak, "title") || t("breakTitleDefault"),
            minutes: data.activeBreak.planned_duration_minutes,
          })}
        </p>
      )}

      {notFound || (!data && !bundle) ? (
        <p className="text-xl">{notFound ? t("notFound") : tFind("loadError")}</p>
      ) : (
        <>
          <section className="space-y-4">
            <h2 className={H2}>{tFind("section.live")}</h2>
            {live.length + races.length === 0 && <p className="text-xl text-stone-300">{t("noLiveNow")}</p>}
            <div className="grid gap-4 lg:grid-cols-2">
              {live.map((item) => {
                const rally = rallyLiveFrom(item.score_payload);
                const names = item.kind === "match" ? [item.side_a_name, item.side_b_name] : [];
                return (
                  <article key={`${item.kind}-${item.id}`} className="space-y-2 rounded-2xl border-2 border-primary bg-stone-900 p-5">
                    <p className="flex flex-wrap justify-between gap-3 text-lg text-stone-300">
                      <span>{[pickField(locale, item, "module_name"), pickField(locale, item, "category_name")].filter(Boolean).join(", ")}</span>
                      <span>{item.place}</span>
                    </p>
                    {item.kind === "performance" && (
                      <p className="break-words text-3xl font-extrabold lg:text-4xl">{item.performer_name || pickField(locale, item, "module_name")}</p>
                    )}
                    {names.map((name, i) => (
                      <p key={i} className="flex items-baseline justify-between gap-4 text-2xl font-extrabold lg:text-4xl">
                        <span className="min-w-0 break-words">{sideName(name, locale) || tFind("notKnown")}</span>
                        {rally && <span className="text-5xl tabular-nums lg:text-6xl">{i ? rally.b : rally.a}</span>}
                      </p>
                    ))}
                    {rally ? (
                      <p className="text-xl text-stone-300">
                        {tRally("setN", { n: rally.set })} · {tRally("setsWon", { a: rally.sets_won_a, b: rally.sets_won_b })}
                      </p>
                    ) : (
                      item.score_summary && <p className="text-3xl font-extrabold tabular-nums">{item.score_summary}</p>
                    )}
                  </article>
                );
              })}
              {races.map((r) => (
                <article key={r.id} className="rounded-2xl border-2 border-primary bg-stone-900 p-5">
                  <p className="break-words text-3xl font-extrabold">{who(r) || what(r)}</p>
                  <p className="text-lg text-stone-300">{[who(r) && what(r), r.place].filter(Boolean).join(", ")}</p>
                </article>
              ))}
            </div>
          </section>

          <div className="grid gap-8 lg:grid-cols-2">
            {next.length > 0 && (
              <section className="space-y-2">
                <h2 className={H2}>{tFind("section.upcoming")}</h2>
                <ol className="divide-y divide-stone-700">
                  {next.map((r) => (
                    <li key={r.id} className="grid grid-cols-[6.5rem_minmax(0,1fr)] gap-4 py-3 text-lg lg:grid-cols-[9rem_minmax(0,1fr)]">
                      <span>
                        {r.day && r.day !== today && <span className="block text-stone-300">{dayLabel(locale, r.day)}</span>}
                        <strong className="text-xl tabular-nums">{r.time ? timeInWords(locale, r.time) : ""}</strong>
                      </span>
                      <span className="min-w-0 break-words">
                        <strong className="block text-xl lg:text-2xl">{who(r) || what(r)}</strong>
                        <span className="text-stone-300">{[who(r) && what(r), r.place].filter(Boolean).join(", ")}</span>
                      </span>
                    </li>
                  ))}
                </ol>
              </section>
            )}
            {last.length > 0 && (
              <section className="space-y-2">
                <h2 className={H2}>{tFind("section.finished")}</h2>
                <ol className="divide-y divide-stone-700">
                  {last.map((r) => (
                    <li key={r.id} className="py-3 text-lg">
                      <strong className="block break-words text-xl lg:text-2xl">{who(r)}</strong>
                      <span className="block font-bold text-emerald-300">
                        {[r.winner && tFind("won", { name: r.winner }), r.score].filter(Boolean).join(", ")}
                      </span>
                      <span className="text-stone-300">{what(r)}</span>
                    </li>
                  ))}
                </ol>
              </section>
            )}
          </div>
        </>
      )}
    </div>
  );
}
