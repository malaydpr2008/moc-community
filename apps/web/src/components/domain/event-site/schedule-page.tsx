"use client";

import * as React from "react";
import { ChevronDown, Coffee, Search, WifiOff } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { StaffBar } from "@/components/domain/control/staff-bar";
import { OnNow } from "@/components/domain/event-site/now-card";
import { useEventSchedule } from "@/components/domain/event-site/use-event-schedule";
import { useFestivalBundle } from "@/components/domain/event-site/use-festival-bundle";
import { useParticipantList } from "@/components/domain/event-site/use-participant-list";
import { MatchAlertSaid, MatchBell, useMatchAlerts } from "@/components/domain/live/match-bell";
import { EventPageShare } from "@/components/domain/site/invite";
import { PAGE_TITLE, TextLink } from "@/components/domain/site/plain-list";
import { Button } from "@/components/ui/button";
import { Link } from "@/i18n/routing";
import { todayIso } from "@/lib/events/dates";
import { timeInWords } from "@/lib/events/event-home";
import { findPeople } from "@/lib/events/participant-people";
import {
  canWaitFor,
  dateOfDay,
  dayItems,
  firstDay,
  groupByTime,
  isOver,
  itemsOfEntries,
  type DayItem,
} from "@/lib/events/schedule-day";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

type MatchAlerts = ReturnType<typeof useMatchAlerts>;

function Item({ item, slug, alerts }: { item: DayItem; slug: string; alerts: MatchAlerts }) {
  const t = useTranslations("schedule038");
  const over = isOver(item);
  const body = (
    <>
      <span className="flex items-baseline justify-between gap-3 lg:contents">
        <span className={cn("min-w-0 break-words text-[17px] font-bold leading-6", item.moduleSlug && "group-hover:text-primary")}>
          {item.title}
        </span>
        {item.state === "IN_PROGRESS" && <OnNow className="lg:order-last" />}
        {over && (
          <span className="shrink-0 text-muted-foreground lg:order-last">
            {item.state === "SKIPPED" ? t("skipped") : t("finished")}
          </span>
        )}
      </span>
      <span className="block break-words text-muted-foreground lg:text-foreground">{item.detail}</span>
      <span className="block break-words text-muted-foreground">{item.place}</span>
    </>
  );
  const shape =
    "group block min-w-0 flex-1 py-1 lg:grid lg:min-h-12 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1.6fr)_minmax(0,1fr)_7rem] lg:items-center lg:gap-4 lg:py-0";
  return (
    <div className="flex items-center gap-2">
      {item.moduleSlug ? (
        <Link href={`/events/${slug}/activities/${item.moduleSlug}`} className={shape}>
          {body}
        </Link>
      ) : (
        <div className={shape}>{body}</div>
      )}
      {canWaitFor(item) ? (
        <MatchBell alerts={alerts} id={item.matchId} name={[item.title, item.detail].filter(Boolean).join(", ")} />
      ) : (
        <span aria-hidden="true" className="hidden w-12 shrink-0 lg:block" />
      )}
    </div>
  );
}

function Times({ items, slug, alerts }: { items: DayItem[]; slug: string; alerts: MatchAlerts }) {
  const t = useTranslations("schedule038");
  const locale = useLocale();
  return (
    <ol>
      {groupByTime(items).map((group) => (
        <li
          key={group.start ?? "none"}
          className="grid grid-cols-[5.25rem_minmax(0,1fr)] gap-3 border-t border-border py-3 lg:grid-cols-[8rem_minmax(0,1fr)] lg:gap-5 lg:py-2"
        >
          <strong className="py-1 tabular-nums leading-6 lg:self-start lg:py-3 lg:text-lg">
            {group.start ? timeInWords(locale, group.start) : t("noTime")}
          </strong>
          <div className="space-y-2 lg:space-y-0">
            {group.items.map((item) => (
              <Item key={item.id} item={item} slug={slug} alerts={alerts} />
            ))}
          </div>
        </li>
      ))}
    </ol>
  );
}

/** When and where, by time and not by court; a name shows that person's games (spec 038, story 3). */
export function SchedulePage({ slug }: { slug: string }) {
  const t = useTranslations("schedule038");
  const tOld = useTranslations("schedule");
  const locale = useLocale();
  const { data, loading, notFound, reload } = useEventSchedule(slug);
  const { bundle } = useFestivalBundle(slug);
  const { people } = useParticipantList(slug);
  const alerts = useMatchAlerts(slug);
  const [chosen, setChosen] = React.useState<number | null>(null);
  const [text, setText] = React.useState("");

  const items = React.useMemo(
    () => (data ? dayItems(locale, data.tracks, bundle ?? { modules: [], categories: [], matches: [] }) : []),
    [data, bundle, locale],
  );
  const startDate = bundle?.festival.start_date ?? null;
  const days = React.useMemo(
    () =>
      [...new Set([...(data?.tracks ?? []).filter((x) => x.blocks.length).map((x) => x.day_number)])].sort(
        (a, b) => a - b,
      ),
    [data],
  );
  const day = chosen !== null && days.includes(chosen) ? chosen : firstDay(days, startDate, todayIso());

  const typed = text.trim();
  const search = React.useMemo(() => {
    if (typed.length < 2) return null;
    const found = findPeople(people, { text: typed });
    const mine = new Set(itemsOfEntries(items, found.flatMap((p) => p.entries)).map((i) => i.id));
    const words = typed.toLocaleLowerCase();
    return {
      people: found,
      items: items.filter(
        (i) => mine.has(i.id) || [i.title, i.detail, i.place].join(" ").toLocaleLowerCase().includes(words),
      ),
    };
  }, [typed, people, items]);

  if (!data) {
    return (
      <div className="space-y-4">
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        {loading ? (
          <div aria-busy="true" className="h-80 animate-pulse rounded-xl bg-secondary" />
        ) : (
          <div className="space-y-3 rounded-xl bg-secondary p-5">
            <p>{notFound ? tOld("notFound") : t("loadError")}</p>
            {!notFound && (
              <Button type="button" variant="outline" onClick={() => void reload()}>
                {t("tryAgain")}
              </Button>
            )}
          </div>
        )}
      </div>
    );
  }

  const dayText = (d: number, part: "weekday" | "date") => {
    if (!startDate) return part === "weekday" ? tOld("dayLabel", { day: d }) : "";
    return new Intl.DateTimeFormat(locale === "hi" ? "hi-IN" : "en-IN", {
      ...(part === "weekday" ? { weekday: "long" } : { day: "numeric", month: "long" }),
      timeZone: "UTC",
    }).format(new Date(`${dateOfDay(startDate, d)}T00:00:00Z`));
  };
  const shown = search ? search.items : items.filter((i) => i.day === day);
  const over = search ? [] : shown.filter(isOver);
  const coming = search ? shown : shown.filter((i) => !isOver(i));
  const breaks = data.breaks.filter((b) => b.state !== "RESUMED" && b.day_number === day);

  return (
    <div className="space-y-5">
      <h1 className={PAGE_TITLE}>{t("title")}</h1>
      <StaffBar slug={slug} festivalId={bundle?.festival.id} />

      {data.offline && (
        <p role="status" className="flex items-start gap-3 rounded-xl bg-secondary px-4 py-3 font-medium">
          <WifiOff className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          {t("offline")}
        </p>
      )}

      {items.length === 0 ? (
        <p className="rounded-xl bg-secondary p-5">{t("notYet")}</p>
      ) : (
        <>
          <div className="flex flex-col gap-4 lg:flex-row lg:gap-3">
            {days.length > 1 && !search && (
              <div role="group" aria-label={t("day")} className="grid auto-cols-fr grid-flow-col gap-2 lg:min-w-80">
                {days.map((d) => (
                  <button
                    key={d}
                    type="button"
                    aria-pressed={d === day}
                    onClick={() => setChosen(d)}
                    className={cn(
                      "min-h-14 rounded-[10px] border px-2 text-[17px] font-bold leading-5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                      d === day
                        ? "border-primary bg-primary text-primary-foreground"
                        : "border-input bg-background hover:border-primary",
                    )}
                  >
                    {dayText(d, "weekday")}
                    <span className="block text-base font-medium">{dayText(d, "date")}</span>
                  </button>
                ))}
              </div>
            )}
            <label className="flex min-h-14 flex-1 items-center rounded-[10px] border border-input bg-background focus-within:ring-2 focus-within:ring-ring">
              <Search className="ml-3 h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
              <input
                type="search"
                value={text}
                onChange={(e) => setText(e.target.value)}
                aria-label={t("findMine")}
                placeholder={t("findMine")}
                className="min-h-12 min-w-0 flex-1 bg-transparent px-2.5 text-[17px] outline-none placeholder:text-muted-foreground"
              />
            </label>
          </div>

          {!search &&
            breaks.map((b) => (
              <p
                key={b.id}
                role={b.state === "ACTIVE" ? "status" : undefined}
                className={cn(
                  "flex items-center gap-3 rounded-xl px-4 py-3 font-semibold",
                  b.state === "ACTIVE" ? "bg-accent text-accent-foreground" : "bg-secondary",
                )}
              >
                <Coffee className="h-5 w-5 shrink-0" aria-hidden="true" />
                {t(b.state === "ACTIVE" ? "breakNow" : "breakLater", {
                  title: pickField(locale, b, "title") || tOld("breakTitleDefault"),
                  minutes: b.planned_duration_minutes,
                })}
              </p>
            ))}

          {search && (
            <p role="status" className="font-semibold">
              {search.items.length === 0
                ? search.people.length
                  ? t("noTimeYet")
                  : t("nothingFound")
                : t("foundFor", { text: typed })}
            </p>
          )}

          {over.length > 0 && (
            <details className="group">
              <summary className="flex min-h-12 cursor-pointer list-none items-center gap-2 font-semibold text-primary [&::-webkit-details-marker]:hidden">
                {t("showFinished", { count: over.length })}
                <ChevronDown className="h-5 w-5 transition-transform group-open:rotate-180" aria-hidden="true" />
              </summary>
              <Times items={over} slug={slug} alerts={alerts} />
            </details>
          )}
          {search
            ? days.map((d) => {
                const some = coming.filter((i) => i.day === d);
                return some.length ? (
                  <section key={d}>
                    {days.length > 1 && (
                      <h2 className="pb-2 font-heading text-lg font-bold">
                        {[dayText(d, "weekday"), dayText(d, "date")].filter(Boolean).join(", ")}
                      </h2>
                    )}
                    <Times items={some} slug={slug} alerts={alerts} />
                  </section>
                ) : null;
              })
            : coming.length > 0
              ? <Times items={coming} slug={slug} alerts={alerts} />
              : <p className="rounded-xl bg-secondary p-5">{t("allOver")}</p>}

          {coming.some(canWaitFor) && <p className="text-muted-foreground">{t("bellHint")}</p>}
          <p className="text-muted-foreground">{t("timesChange")}</p>
          <MatchAlertSaid alerts={alerts} />
          <TextLink href={`/events/${slug}/tv`}>{t("tv")}</TextLink>
          <div>
            <EventPageShare page="schedule" title={t("title")} />
          </div>
        </>
      )}
    </div>
  );
}
