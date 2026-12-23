"use client";

import type { ControlBoard } from "@moc-community/api-client";
import { CalendarCog, Clock, Coffee, Monitor, Pencil, Printer, WifiOff } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Go, Mark, Nothing, PageHead, PART, Pick, useOnPhone, Waits } from "@/components/domain/event-desk/bits";
import { useEventDesk } from "@/components/domain/event-desk/use-event-desk";
import { useEventSchedule } from "@/components/domain/event-site/use-event-schedule";
import { useFestivalBundle } from "@/components/domain/event-site/use-festival-bundle";
import { ScheduleLiveTab } from "@/components/domain/events/schedule-live-tab";
import { orOffline } from "@/lib/connection";
import { deskHref, readDesk } from "@/lib/event-desk";
import { fetchControl } from "@/lib/events/control-api";
import { formatDate, todayIso } from "@/lib/events/dates";
import { timeInWords } from "@/lib/events/event-home";
import { dateOfDay, dayItems, firstDay, isOver, type DayItem } from "@/lib/events/schedule-day";
import type { ProjectedScheduleTrack } from "@/lib/events/schedule";
import { pick } from "@/lib/pick";
import { cn } from "@/lib/utils";

const FIRST = 8;
/** On a phone the places stand below each other. */
const FIRST_PHONE = 4;
const LATE = 5;

function Place({ track, items, live, noScorer }: { track: ProjectedScheduleTrack; items: DayItem[]; live: (i: DayItem) => boolean; noScorer: (i: DayItem) => boolean }) {
  const t = useTranslations("desk.schedule");
  const locale = useLocale();
  const [all, setAll] = React.useState(false);
  const first = useOnPhone() ? FIRST_PHONE : FIRST;
  const over = items.filter((i) => isOver(i) && !live(i));
  const coming = items.filter((i) => !over.includes(i));
  // What is over moves away, so that the next match stands on top; a finished day is shown whole.
  const shown = all ? items : (coming.length ? coming : items).slice(0, first);
  const late = track.active_offset_minutes ?? 0;
  const next = coming.find((i) => !live(i));
  return (
    <section className="min-w-0">
      <div className="flex min-h-10 items-center justify-between gap-2 border-b border-border pb-1.5">
        <h2 className={cn(PART, "min-w-0 break-words")}>{pick(locale, track.title, track.title_hi)}</h2>
        {late >= LATE && coming.length > 0 && <Mark mood="warn">{t("late", { count: late })}</Mark>}
      </div>
      <ul className="divide-y divide-border">
        {shown.map((i) => (
          <li key={i.id} className={cn("py-2.5", isOver(i) && !live(i) && "text-muted-foreground")}>
            <div className="flex items-center justify-between gap-2">
              <strong className="tabular-nums">{i.start ? timeInWords(locale, i.start) : t("noTime")}</strong>
              {live(i) ? <Mark mood="live">{t("live")}</Mark> : i === next && noScorer(i) ? <Mark mood="warn">{t("noScorer")}</Mark> : null}
            </div>
            {i.detail && <span className="block break-words">{i.detail}</span>}
            <span className={cn("block break-words", i.detail && "text-muted-foreground")}>{i.title}</span>
          </li>
        ))}
        {items.length === 0 && <li className="py-2.5 text-muted-foreground">{t("nothingHere")}</li>}
      </ul>
      {items.length > shown.length && (
        <button
          type="button"
          onClick={() => setAll(true)}
          className="min-h-12 font-semibold underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          {t("showAll", { count: items.length })}
        </button>
      )}
    </section>
  );
}

/** The day at a glance, one column for each place. Times are changed in the plan and in Control. */
export function SchedulePage() {
  const t = useTranslations("desk.schedule");
  const locale = useLocale();
  const search = useSearchParams();
  const { slug, festival, may, reload } = useEventDesk();
  const { data, loading } = useEventSchedule(slug);
  const { bundle } = useFestivalBundle(slug);
  const [chosen, setChosen] = React.useState<number | null>(null);
  const [board, setBoard] = React.useState<ControlBoard | null>(null);
  const start = festival?.start_date ?? null;
  const today = todayIso();
  const running = Boolean(start && today >= start && today <= (festival?.end_date ?? start));
  const { control } = may;
  // Only on the days of the event does it matter who scores next.
  React.useEffect(() => {
    if (!control || !running) return;
    let here = true;
    void orOffline(fetchControl(slug)).then((res) => {
      if (here && res.ok && res.data) setBoard(res.data);
    });
    return () => {
      here = false;
    };
  }, [slug, control, running, data]);

  if (!festival) return null;
  if (readDesk(search).open === "edit" && may.manage) {
    return (
      <div className="space-y-4">
        <PageHead title={t("byHand")} back={{ href: deskHref(slug, "schedule"), label: t("title") }} />
        <ScheduleLiveTab
          festivalId={festival.id}
          slug={slug}
          festivalStartDate={start}
          modules={festival.modules}
          onFestivalChanged={reload}
        />
      </div>
    );
  }

  const tracks = data?.tracks ?? [];
  const days = [...new Set(tracks.map((x) => x.day_number))].sort((a, b) => a - b);
  const day = chosen !== null && days.includes(chosen) ? chosen : firstDay(days, start, today);
  const lookup = {
    modules: bundle?.modules ?? festival.modules,
    categories: bundle?.categories ?? festival.modules.flatMap((m) => m.categories.map((c) => ({ ...c, module_id: m.id }))),
    matches: bundle?.matches ?? [],
  };
  const status = new Map(lookup.matches.map((m) => [m.id, m.status]));
  const live = (i: DayItem) => i.state === "IN_PROGRESS" || (i.matchId !== null && status.get(i.matchId) === "IN_PROGRESS");
  const without = new Set(board?.places.flatMap((p) => p.items.filter((x) => x.kind === "MATCH" && !x.scorer).map((x) => x.id)));
  const noScorer = (i: DayItem) => i.matchId !== null && without.has(i.matchId);
  const dayText = (n: number) => (start ? formatDate(locale, dateOfDay(start, n), true) : t("dayN", { n }));
  const breaks = (data?.breaks ?? []).filter((b) => b.day_number === day);
  const here = tracks.filter((x) => x.day_number === day);

  return (
    <div className="space-y-4">
      <PageHead title={t("title")} sub={days.length === 1 ? dayText(day) : undefined}>
        {days.length > 1 && (
          <Pick
            label={t("day")}
            value={String(day)}
            onChange={(v) => setChosen(Number(v))}
            className="sm:w-56"
            options={days.map((n) => ({ value: String(n), text: dayText(n) }))}
          />
        )}
        {may.manage && (
          <Go look="dark" href={`/work/events/${slug}/plan`} icon={CalendarCog} className="max-sm:w-full">
            {t("plan")}
          </Go>
        )}
        <Go href={`/work/events/${slug}/paperwork?doc_type=schedule`} icon={Printer}>
          {t("print")}
        </Go>
        <Go href={`/events/${slug}/tv`} icon={Monitor}>
          {t("screen")}
        </Go>
      </PageHead>
      {data?.offline && (
        <p role="status" className="flex items-center gap-2 text-muted-foreground">
          <WifiOff className="h-5 w-5 shrink-0" aria-hidden="true" />
          {t("offline")}
        </p>
      )}
      {loading && !data ? (
        <Waits />
      ) : here.length === 0 ? (
        <Nothing>{t(may.manage ? "emptyPlan" : "empty")}</Nothing>
      ) : (
        <>
          {breaks.length > 0 && (
            <p className="flex items-start gap-2 text-muted-foreground">
              <Coffee className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              {breaks.map((b) => t("break", { name: pick(locale, b.title, b.title_hi), count: b.planned_duration_minutes })).join(", ")}
            </p>
          )}
          <div className="grid gap-x-6 gap-y-7 sm:grid-cols-2 xl:grid-cols-4">
            {here.map((track) => (
              <Place key={track.id} track={track} items={dayItems(locale, [track], lookup)} live={live} noScorer={noScorer} />
            ))}
          </div>
        </>
      )}
      <div className="flex flex-wrap gap-2.5">
        {may.control && here.length > 0 && (
          <>
            <Go href={`/work/events/${slug}/control#delay`} icon={Clock}>
              {t("move")}
            </Go>
            <Go href={`/work/events/${slug}/control#delay`} icon={Coffee}>
              {t("addBreak")}
            </Go>
          </>
        )}
        {may.control && <Go href={`/work/events/${slug}/control#matches`}>{t("allMatches")}</Go>}
        {may.manage && (
          <Go href={deskHref(slug, "schedule", { part: "edit" })} icon={Pencil}>
            {t("byHand")}
          </Go>
        )}
      </div>
    </div>
  );
}
