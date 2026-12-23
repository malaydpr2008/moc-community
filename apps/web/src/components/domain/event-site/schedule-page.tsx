"use client";

import * as React from "react";
import { Coffee, Search, WifiOff } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";

import { StaffBar } from "@/components/domain/control/staff-bar";
import { Row } from "@/components/domain/event-site/match-row";
import { useEventSchedule } from "@/components/domain/event-site/use-event-schedule";
import { useFestivalBundle } from "@/components/domain/event-site/use-festival-bundle";
import { useOwnEntries } from "@/components/domain/event-site/use-own-entries";
import { useParticipantList } from "@/components/domain/event-site/use-participant-list";
import { MatchAlertSaid, useMatchAlerts } from "@/components/domain/live/match-bell";
import { EventPageShare } from "@/components/domain/site/invite";
import { PAGE_TITLE, TextLink } from "@/components/domain/site/plain-list";
import { Button } from "@/components/ui/button";
import { Link } from "@/i18n/routing";
import { todayIso } from "@/lib/events/dates";
import {
  findRows,
  fromQuery,
  inSections,
  matchRows,
  NO_FILTER,
  ROW_STATES,
  toQuery,
  whatHelps,
  type RowFilter,
} from "@/lib/events/find-match";
import { dateOfDay, firstDay } from "@/lib/events/schedule-day";
import { dayLabel, dayOf } from "@/lib/live";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

const SELECT =
  "h-12 w-full min-w-0 rounded-[10px] border border-input bg-background px-2 text-base font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
const TOGGLE = "rounded-[10px] border font-bold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
const paint = (on: boolean) =>
  on ? "border-primary bg-primary text-primary-foreground" : "border-input bg-background hover:border-primary";
/** Rows of one section before "Show more": an event has hundreds of matches, and phones are slow. */
const PAGE = 40;

/** The filters live in the address: a shared link or the Back button brings the same list. */
function useFilter() {
  const params = useSearchParams();
  const [filter, setFilter] = React.useState<RowFilter>(() => fromQuery(params.toString()));
  const now = React.useRef(filter);
  React.useEffect(() => {
    const asked = fromQuery(window.location.search);
    if (toQuery(asked) === toQuery(now.current)) return;
    now.current = asked;
    setFilter(asked);
  }, [params]);
  const change = React.useCallback((next: Partial<RowFilter>) => {
    now.current = { ...now.current, ...next };
    setFilter(now.current);
    window.history.replaceState(null, "", window.location.pathname + toQuery(now.current) + window.location.hash);
  }, []);
  return [filter, change] as const;
}

/** Every match of the event, to search and to filter (spec 057, story 1). */
export function SchedulePage({ slug }: { slug: string }) {
  const t = useTranslations("findMatch");
  const tOld = useTranslations("schedule");
  const locale = useLocale();
  const { data, loading, notFound, reload } = useEventSchedule(slug);
  const { bundle, loading: opening } = useFestivalBundle(slug);
  const { people } = useParticipantList(slug);
  const own = useOwnEntries(slug, people);
  const alerts = useMatchAlerts(slug);
  const [filter, change] = useFilter();
  const [more, setMore] = React.useState<Record<string, number>>({});
  const search = React.useDeferredValue(filter);
  const today = todayIso();
  const startDate = bundle?.festival.start_date ?? null;

  const entries = React.useMemo(() => {
    const words = new Map<string, string[]>();
    for (const p of people) {
      for (const e of p.entries) {
        words.set(e.registrationId, [...(words.get(e.registrationId) ?? []), p.name, p.name_hi, p.village, p.village_hi]);
      }
    }
    return words;
  }, [people]);
  const rows = React.useMemo(
    () =>
      matchRows(bundle ?? { modules: [], categories: [], matches: [], performances: [] }, data?.tracks ?? [], {
        locale,
        dayOf,
        dateOfDay: (day) => (startDate ? dateOfDay(startDate, day) : ""),
        entries,
      }),
    [bundle, data, locale, startDate, entries],
  );
  const found = React.useMemo(() => findRows(rows, search, own.ids), [rows, search, own.ids]);
  const shown = search.state ? found.filter((r) => r.state === search.state) : found;
  const sections = inSections(shown);

  const byName = (a: [string, string], b: [string, string]) => a[1].localeCompare(b[1], locale);
  const days = [...new Set(rows.map((r) => r.day).filter(Boolean))].sort();
  const games = [...new Map(rows.filter((r) => r.gameSlug).map((r) => [r.gameSlug, r.game]))].sort(byName);
  const groupsOf = (game: string) =>
    [...new Map(rows.filter((r) => r.groupKey && (!game || r.gameSlug === game)).map((r) => [r.groupKey, r.group]))].sort(byName);
  const groups = groupsOf(filter.game);
  const filtered = toQuery(filter) !== "";
  const choose = (next: Partial<RowFilter>) => {
    setMore({});
    change(next);
  };

  if ((!data && !bundle) || notFound || (loading && !data) || (opening && !bundle)) {
    return (
      <div className="space-y-4">
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        {!notFound && (loading || opening) ? (
          <LoadingBox className="h-80 rounded-xl bg-secondary" />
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

  const breakDays = [...new Set((data?.tracks ?? []).filter((x) => x.blocks.length).map((x) => x.day_number))].sort((a, b) => a - b);
  const breakDay = firstDay(breakDays, startDate, filter.day || today);
  const breaks = (data?.breaks ?? []).filter((b) => b.state === "ACTIVE" || (b.state !== "RESUMED" && b.day_number === breakDay));
  const nothingOwn = filter.mine && own.ids.size === 0;

  const select = (key: "day" | "game" | "group", all: string, options: [string, string][]) => (
    <select
      aria-label={t(key)}
      value={filter[key]}
      onChange={(e) => {
        const value = e.target.value;
        const lost = key === "game" && filter.group && !groupsOf(value).some(([g]) => g === filter.group);
        choose({ [key]: value, ...(lost ? { group: "" } : {}) });
      }}
      className={cn(SELECT, filter[key] && "border-primary text-primary")}
    >
      <option value="">{all}</option>
      {options.map(([value, name]) => (
        <option key={value} value={value}>
          {name}
        </option>
      ))}
      {/* A link may name something that is not in the list any more. */}
      {filter[key] && !options.some(([value]) => value === filter[key]) && (
        <option value={filter[key]}>{key === "day" ? dayLabel(locale, filter[key]) : filter[key]}</option>
      )}
    </select>
  );

  return (
    <div className="space-y-4">
      <h1 className={PAGE_TITLE}>{t("title")}</h1>
      <StaffBar slug={slug} festivalId={bundle?.festival.id} />

      {data?.offline && (
        <p role="status" className="flex items-start gap-3 rounded-xl bg-secondary px-4 py-3 font-medium">
          <WifiOff className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          {t("offline")}
        </p>
      )}

      {rows.length === 0 ? (
        <p className="rounded-xl bg-secondary p-5">{t("notYet")}</p>
      ) : (
        <>
          <div className="space-y-3 lg:space-y-2">
            <label className="flex min-h-14 items-center rounded-[10px] border border-input bg-background focus-within:ring-2 focus-within:ring-ring">
              <Search className="ml-3 h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
              <input
                type="search"
                value={filter.text}
                maxLength={80}
                onChange={(e) => choose({ text: e.target.value })}
                aria-label={t("find")}
                placeholder={t("find")}
                className="min-h-12 min-w-0 flex-1 bg-transparent px-2.5 text-[17px] outline-none placeholder:text-muted-foreground"
              />
            </label>
            <div className="grid gap-3 lg:grid-cols-2 lg:gap-2">
              <div role="group" aria-label={t("state")} className="grid grid-cols-[0.8fr_0.8fr_1.25fr_1.15fr] gap-1.5">
                {(["", ...ROW_STATES] as const).map((state) => (
                  <button
                    key={state || "all"}
                    type="button"
                    aria-pressed={filter.state === state}
                    onClick={() => choose({ state })}
                    className={cn(TOGGLE, "min-h-14 px-0.5 text-base leading-5 lg:min-h-12", paint(filter.state === state))}
                  >
                    {t(`tab.${state || "all"}`)}
                    <span className="block font-medium tabular-nums">
                      {state ? found.filter((r) => r.state === state).length : found.length}
                    </span>
                  </button>
                ))}
              </div>
              <div className="grid grid-cols-2 gap-1.5 lg:grid-cols-4 lg:[&>*]:h-full">
                {days.length > 1 &&
                  select("day", t(days.length === 2 ? "bothDays" : "allDays"), days.map((d) => [d, dayLabel(locale, d)]))}
                {select("game", t("allGames"), games)}
                {select("group", t("allGroups"), groups)}
                <button
                  type="button"
                  aria-pressed={filter.mine}
                  onClick={() => choose({ mine: !filter.mine })}
                  className={cn(TOGGLE, "h-12 px-1 text-base", paint(filter.mine))}
                >
                  {t("mine")}
                </button>
              </div>
            </div>
          </div>

          {filtered && (
            <div className="flex min-h-12 items-center justify-between gap-3">
              <span role="status" className="text-muted-foreground">
                {t("count", { count: shown.length })}
              </span>
              <button
                type="button"
                onClick={() => choose(NO_FILTER)}
                className="min-h-12 rounded-md font-bold text-primary underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                {t("clear")}
              </button>
            </div>
          )}

          {!filtered &&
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

          {shown.length === 0 && (
            <div className="space-y-3 rounded-xl bg-secondary p-4">
              <p>{t(nothingOwn ? (own.signedIn ? "noneOwn" : "signInOwn") : "none")}</p>
              {nothingOwn && !own.signedIn && (
                <Link
                  href={`/auth/login?next=${encodeURIComponent(`/events/${slug}/schedule?mine=1`)}`}
                  className="inline-flex min-h-12 items-center rounded-[10px] bg-primary px-5 font-bold text-primary-foreground"
                >
                  {t("signIn")}
                </Link>
              )}
              {!nothingOwn && (
                <div className="grid gap-2 sm:flex sm:flex-wrap">
                  {whatHelps(rows, search, own.ids).map((x) => (
                    <button
                      key={x.filter}
                      type="button"
                      onClick={() => choose({ [x.filter]: NO_FILTER[x.filter] })}
                      className={cn(TOGGLE, "min-h-12 px-4 py-2 text-left", paint(false))}
                    >
                      {t(`without.${x.filter}`, { count: x.count })}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          {sections.map(({ state, rows: all }) => {
            const limit = more[state] ?? PAGE;
            return (
              <section key={state}>
                <h2 className="pb-2 pt-1 font-heading text-xl font-bold">{t(`section.${state}`)}</h2>
                <ol>
                  {all.slice(0, limit).map((row) => (
                    <Row key={row.id} row={row} slug={slug} today={today} alerts={alerts} />
                  ))}
                </ol>
                {all.length > limit && (
                  <button
                    type="button"
                    onClick={() => setMore({ ...more, [state]: limit + PAGE })}
                    className={cn(TOGGLE, "min-h-12 w-full", paint(false))}
                  >
                    {t("showMore", { count: all.length - limit })}
                  </button>
                )}
              </section>
            );
          })}

          {shown.some((r) => r.state === "upcoming" && r.kind === "match") && <p className="text-muted-foreground">{t("bellHint")}</p>}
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
