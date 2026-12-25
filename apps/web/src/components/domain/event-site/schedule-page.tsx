"use client";

import * as React from "react";
import { ChevronDown, Coffee, HandHeart, Megaphone, MonitorPlay, Play, Search, SlidersHorizontal, WifiOff } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";

import { useAuth } from "@/components/domain/auth-provider";
import { PageDesk } from "@/components/domain/control/page-desk";
import { StaffBar } from "@/components/domain/control/staff-bar";
import { LiveNow, liveOf } from "@/components/domain/event-site/live-spot";
import { Row, type RowJob } from "@/components/domain/event-site/match-row";
import { useScoring } from "@/components/domain/event-site/use-scoring";
import { useEventSchedule } from "@/components/domain/event-site/use-event-schedule";
import { useFestivalBundle } from "@/components/domain/event-site/use-festival-bundle";
import { useMatchRows } from "@/components/domain/event-site/use-match-rows";
import { useOwnEntries } from "@/components/domain/event-site/use-own-entries";
import { useParticipantList } from "@/components/domain/event-site/use-participant-list";
import { MatchAlertSaid, useMatchAlerts } from "@/components/domain/live/match-bell";
import { useLiveFeed } from "@/components/domain/live/use-live-feed";
import { EventPageShare } from "@/components/domain/site/invite";
import { PAGE_TITLE } from "@/components/domain/site/plain-list";
import { Button } from "@/components/ui/button";
import { Link } from "@/i18n/routing";
import { todayIso } from "@/lib/events/dates";
import {
  findRows,
  fromQuery,
  inSections,
  NO_FILTER,
  ROW_STATES,
  toQuery,
  whatHelps,
  type MatchRow,
  type RowFilter,
} from "@/lib/events/find-match";
import { askedFor } from "@/lib/events/scoring";
import { askHref, manageHref, scorerHref } from "@/lib/events/desk-links";
import { firstDay } from "@/lib/events/schedule-day";
import { dayLabel } from "@/lib/live";
import { pickField } from "@/lib/pick";
import { scoresThis } from "@/lib/roles";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

const SELECT =
  "h-12 w-full min-w-0 rounded-[10px] border border-input bg-background px-2 text-base font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
const TOGGLE = "rounded-[10px] border font-bold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
const paint = (on: boolean) =>
  on ? "border-primary bg-primary text-primary-foreground" : "border-input bg-background hover:border-primary";
const STAFF =
  "flex min-h-13 items-center justify-center gap-2 rounded-lg border border-stone-500 px-2 text-center font-bold leading-5 hover:border-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white";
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

/** How far each list was opened, for whoever comes back from a match. */
const longer = new Map<string, Record<string, number>>();

/** Every match of the event, to search and to filter (spec 057, story 1). */
export function SchedulePage({ slug }: { slug: string }) {
  const t = useTranslations("findMatch");
  const tOld = useTranslations("schedule");
  const locale = useLocale();
  const { data, loading, notFound, reload } = useEventSchedule(slug);
  const { bundle, loading: opening, reload: reloadBundle } = useFestivalBundle(slug);
  const { feed, refresh } = useLiveFeed(slug);
  const { people } = useParticipantList(slug);
  const own = useOwnEntries(slug, people);
  const alerts = useMatchAlerts(slug);
  const [asked, change] = useFilter();
  const { news, admin, signedIn, isLoading, reload: reloadScoring } = useScoring(slug, bundle?.festival.id, asked.scorer !== "");
  // "Needs approval" is a list for admins only. Everybody may look for a match to score.
  const filter = React.useMemo(() => (admin || asked.scorer !== "asked" ? asked : { ...asked, scorer: "" as const }), [admin, asked]);
  const helps = !admin && filter.scorer === "free";
  const [filtersOpen, setFiltersOpen] = React.useState(false);
  const [more, setMoreHere] = React.useState<Record<string, number>>(() => longer.get(slug) ?? {});
  const setMore = (next: Record<string, number>) => {
    longer.set(slug, next);
    setMoreHere(next);
  };
  const search = React.useDeferredValue(filter);
  const today = todayIso();
  const startDate = bundle?.festival.start_date ?? null;
  // Event admins choose scorers at any time and start games from the first day; the server decides.
  const { session } = useAuth();
  const mayStart = Boolean(session.is_global_admin) || !startDate || today >= startDate;
  const opens = startDate ? dayLabel(locale, startDate) : "";

  const entries = React.useMemo(() => {
    const words = new Map<string, string[]>();
    const groups = new Map<string, string[]>();
    for (const p of people) {
      for (const e of p.entries) {
        words.set(e.registrationId, [...(words.get(e.registrationId) ?? []), p.name, p.name_hi, p.village, p.village_hi]);
        groups.set(e.categoryId, [...(groups.get(e.categoryId) ?? []), e.registrationId]);
      }
    }
    return { words, groups };
  }, [people]);
  const rows = useMatchRows(bundle, data, entries.words, entries.groups);
  const found = React.useMemo(() => findRows(rows, search, own.ids, news), [rows, search, own.ids, news]);
  const byState = search.state ? found.filter((r) => r.state === search.state) : found;
  // Somebody who wants to score needs no match that is over, and none without players.
  const shown = helps ? byState.filter((r) => r.state !== "finished" && r.itemId && (r.kind !== "match" || r.names.every(Boolean))) : byState;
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
  // After a tap in the sheet the page shows it at once.
  const reloadAll = () => {
    void reload();
    reloadBundle();
    reloadScoring();
    void refresh();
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

  const toAnswer = admin ? askedFor(news) : 0;
  const manageOf = (r: MatchRow) => (admin && r.itemId ? manageHref(r.itemId) : undefined);
  const jobOf = ({ itemId: id, state, kind }: MatchRow): RowJob | null => {
    if (!id || state === "finished") return null;
    if (state === "live" && kind === "match" && scoresThis(session.profile?.roles, id)) return { href: `/work/score/${id}`, text: t("enterPoints"), strong: true };
    const about = news?.items.get(id);
    if (!admin) {
      if (about?.mine) return { href: askHref(id), text: t("youAsked"), strong: false };
      // One match at a time. Whoever is not a volunteer yet becomes one with the same tap.
      return helps && (!news || news.mayAsk) ? { href: askHref(id), text: t("iCan"), strong: true } : null;
    }
    if (!about) return null;
    // Without the filter only what needs an answer, and what runs without a scorer.
    if (!filter.scorer && (about.scorer || (!about.asked && state !== "live"))) return null;
    return { href: scorerHref(id), text: about.asked ? t("wantToScore", { count: about.asked }) : t("chooseScorer"), strong: about.asked > 0 };
  };
  const inFilters = [filter.day, filter.game, filter.group, filter.mine].filter(Boolean).length;
  const openFilters = filtersOpen || inFilters > 0;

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
      <div className="flex items-center justify-between gap-3">
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        <Link
          href={`/events/${slug}/monitor`}
          className="inline-flex min-h-12 shrink-0 items-center gap-2 rounded-[10px] border border-input bg-background px-3 font-bold hover:border-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <MonitorPlay className="h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
          {t("monitor")}
        </Link>
      </div>
      <PageDesk slug={slug} festivalId={bundle?.festival.id} onChanged={reloadAll} />
      {!admin && <StaffBar slug={slug} festivalId={bundle?.festival.id} />}
      {admin && (
        <section aria-label={t("staff.title")} className="space-y-2 rounded-xl bg-stone-900 p-2.5 text-white dark:bg-stone-800">
          <p className="px-1 text-stone-200">{t(mayStart ? "staff.hint" : "staff.before", { day: opens })}</p>
          <div className="grid grid-cols-2 gap-2">
            {(["asked", "free"] as const).map((by) => (
              <button
                key={by}
                type="button"
                aria-pressed={filter.scorer === by}
                onClick={() => choose({ scorer: filter.scorer === by ? "" : by })}
                className={cn(STAFF, filter.scorer === by ? "bg-white text-stone-950" : by === "asked" && toAnswer > 0 && "border-amber-300 bg-amber-300 text-stone-950")}
              >
                <span>{by === "asked" ? `${t("scorerFilter.asked")} (${toAnswer})` : t("scorerFilter.free")}</span>
              </button>
            ))}
            {mayStart && (
              <a href="#early" className={STAFF}>
                <Play className="h-5 w-5 shrink-0" aria-hidden="true" />
                {t("staff.early")}
              </a>
            )}
            <a href="#message" className={cn(STAFF, !mayStart && "col-span-2")}>
              <Megaphone className="h-5 w-5 shrink-0" aria-hidden="true" />
              {t("staff.message")}
            </a>
          </div>
          <Link href={`/work/events/${slug}/control`} className="flex min-h-12 items-center justify-center rounded-lg font-semibold underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white">
            {t("staff.all")}
          </Link>
        </section>
      )}

      {/* The link of an admin, and nobody is signed in on this phone. */}
      {asked.scorer === "asked" && !signedIn && !isLoading && (
        <div className="flex flex-wrap items-center gap-3 rounded-xl bg-secondary p-4">
          <p className="min-w-0 flex-1 basis-56">{t("signInScorer")}</p>
          <Link
            href={`/auth/login?next=${encodeURIComponent(`/events/${slug}/schedule?scorer=${asked.scorer}`)}`}
            className="inline-flex min-h-12 items-center rounded-[10px] bg-primary px-5 font-bold text-primary-foreground"
          >
            {t("signIn")}
          </Link>
        </div>
      )}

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
            <div className="flex gap-2">
            <label className="flex min-h-14 min-w-0 flex-1 items-center rounded-[10px] border border-input bg-background focus-within:ring-2 focus-within:ring-ring">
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
              <button
                type="button"
                aria-expanded={openFilters}
                aria-controls="schedule-filters"
                onClick={() => (openFilters ? (setFiltersOpen(false), inFilters > 0 && choose({ day: "", game: "", group: "", mine: false })) : setFiltersOpen(true))}
                className={cn(TOGGLE, "flex min-h-14 shrink-0 items-center gap-1.5 px-3 text-base lg:hidden", paint(inFilters > 0))}
              >
                <SlidersHorizontal className="h-5 w-5" aria-hidden="true" />
                {t(openFilters && inFilters > 0 ? "clearShort" : "filters")}
                {!(openFilters && inFilters > 0) && <ChevronDown className={cn("h-4 w-4 transition-transform", openFilters && "rotate-180")} aria-hidden="true" />}
              </button>
            </div>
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
              <div id="schedule-filters" className={cn("grid-cols-2 gap-1.5 max-lg:[&>*:last-child:nth-child(odd)]:col-span-2 lg:grid lg:grid-cols-4 lg:[&>*]:h-full", openFilters ? "grid" : "hidden")}>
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

          {/* The way in for volunteers, for everybody: whoever is not signed in does it on the way. */}
          {!admin && !isLoading && (
            <button
              type="button"
              aria-pressed={helps}
              onClick={() => choose({ scorer: helps ? "" : "free" })}
              className={cn(TOGGLE, "flex min-h-13 w-full items-center justify-center gap-2 px-3 py-1.5 text-base leading-5", helps ? "border-foreground bg-foreground text-background" : paint(false))}
            >
              <HandHeart className="h-5 w-5 shrink-0" aria-hidden="true" />
              {t(helps ? "helpClose" : "help")}
            </button>
          )}
          {helps && <p className="rounded-xl bg-secondary p-3.5">{t(news && !news.mayAsk ? "oneAtATime" : "helpHow")}</p>}

          {admin && news && filter.scorer && (
            <div className="space-y-2 rounded-xl bg-secondary p-3.5">
              {news.noMatch > 0 && <p>{t("noMatchYet", { count: news.noMatch })}</p>}
              <div className="grid gap-2 sm:grid-cols-2">
                {news.noMatch > 0 && (
                  <Link href={`/work/events/${slug}/roles`} className={cn(TOGGLE, "flex min-h-12 items-center justify-center px-3", paint(false))}>
                    {t("seeThem")}
                  </Link>
                )}
                <Link href={`/work/events/${slug}/print-match-codes`} className={cn(TOGGLE, "flex min-h-12 items-center justify-center px-3 text-center", paint(false))}>
                  {t("printCodes")}
                </Link>
              </div>
            </div>
          )}

          {filtered && !helps && (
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
                  {whatHelps(rows, search, own.ids, news).map((x) => (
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
                {state === "live" ? (
                  <ul className="grid gap-3 lg:grid-cols-2">
                    {all.slice(0, limit).map((row) => (
                      <li key={row.id}>
                        <LiveNow row={row} item={liveOf(row, feed?.live)} slug={slug} today={today} manage={manageOf(row)} job={jobOf(row)} />
                      </li>
                    ))}
                  </ul>
                ) : (
                  <ol>
                    {all.slice(0, limit).map((row) => (
                      <Row key={row.id} row={row} slug={slug} today={today} alerts={alerts} manage={manageOf(row)} {...jobOf(row)} />
                    ))}
                  </ol>
                )}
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

          {!admin && shown.some((r) => r.state === "upcoming" && r.kind === "match") && <p className="text-muted-foreground">{t("bellHint")}</p>}
          <p className="text-muted-foreground">{t("timesChange")}</p>
          <MatchAlertSaid alerts={alerts} />
          <div>
            <EventPageShare page="schedule" title={t("title")} />
          </div>
        </>
      )}
    </div>
  );
}
