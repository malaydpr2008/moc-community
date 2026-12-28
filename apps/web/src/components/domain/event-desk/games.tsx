"use client";

import type { ActivityType } from "@moc-community/api-client";
import { CalendarCog, ChevronRight, FileSpreadsheet, Plus, X } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Do, Go, Mark, Nothing, PageHead, PART, Pick, SOFT, type Mood } from "@/components/domain/event-desk/bits";
import { useEventDesk, type DeskGroupRow } from "@/components/domain/event-desk/use-event-desk";
import { Link, useRouter } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { deskHref, gameHref, gameState, type GameState } from "@/lib/event-desk";
import { createFestivalModule, fetchLibrary } from "@/lib/events/api";
import { formatDate, todayIso } from "@/lib/events/dates";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const FIRST = 10;
const SHOW = ["all", "noDraw", "live", "finished"] as const;
type Show = (typeof SHOW)[number];

/** What still has to happen in a game, as one small tag. `drawn`: it has a draw, so it is no race and no stage. */
export function GameTag({ state, missing, stage, drawn, groups }: { state: GameState; missing: number; stage: boolean; drawn: boolean; groups: number }) {
  const t = useTranslations("desk.games.tag");
  const mood: Record<GameState, Mood> = { empty: "calm", noDraw: "warn", ready: "ok", live: "live", finished: "calm" };
  const text =
    state === "noDraw"
      ? groups > 1
        ? t("drawsMissing", { count: missing })
        : t("drawMissing")
      : state === "ready"
        ? t(stage ? "stageReady" : drawn ? "drawReady" : "raceReady")
        : t(state);
  return <Mark mood={mood[state]}>{text}</Mark>;
}

/** A game from the library of the site comes into this event. */
function AddGame({ onClose }: { onClose: () => void }) {
  const t = useTranslations("desk.games");
  const locale = useLocale();
  const router = useRouter();
  const { slug, festival, reload } = useEventDesk();
  const [library, setLibrary] = React.useState<ActivityType[] | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState<string | null>(null);
  const box = React.useRef<HTMLElement>(null);

  React.useEffect(() => {
    box.current?.scrollIntoView({ block: "nearest" });
    void orOffline(fetchLibrary<ActivityType>("activities")).then((res) => {
      if (res.ok && res.data) setLibrary(res.data);
      else setProblem(res.status === 0 ? "offline" : "failed");
    });
  }, []);

  const here = new Set((festival?.modules ?? []).map((m) => m.activity_type_id));
  const free = (library ?? []).filter((g) => !here.has(g.id));
  const add = async (game: ActivityType) => {
    setBusy(true);
    setProblem(null);
    const res = await orOffline(createFestivalModule(slug, { activity_type_id: game.id }));
    if (!res.ok || !res.data) {
      setBusy(false);
      setProblem(res.status === 0 ? "offline" : "failed");
      return;
    }
    await reload();
    // A new game has no groups yet, so its settings come first.
    router.push(gameHref(slug, res.data.slug ?? "", "settings"));
  };
  return (
    <section ref={box} className={cn(SOFT, "space-y-3")}>
      <div className="flex items-center gap-2">
        <h2 className={cn(PART, "min-w-0 flex-1")}>{t("choose")}</h2>
        <button
          type="button"
          onClick={onClose}
          aria-label={t("addClose")}
          className="inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>
      {problem && (
        <p role="alert" className="font-semibold text-destructive">
          {t(`problem.${problem}`)}
        </p>
      )}
      {library === null && !problem && <div aria-busy="true" className="h-12 animate-pulse rounded-lg bg-border" />}
      {library !== null && free.length === 0 && <p>{t(library.length === 0 ? "libraryEmpty" : "allAdded")}</p>}
      <div className="flex flex-wrap gap-2.5">
        {free.map((g) => (
          <Do key={g.id} disabled={busy} onClick={() => void add(g)}>
            {pickField(locale, g, "name")}
          </Do>
        ))}
      </div>
      <Link href="/work/library" className="inline-flex min-h-12 items-center font-semibold underline underline-offset-4">
        {t("library")}
      </Link>
    </section>
  );
}

const ROW = "lg:grid lg:grid-cols-[minmax(0,2fr)_5rem_5rem_minmax(0,1.3fr)_minmax(0,1.4fr)_1.25rem] lg:items-center lg:gap-4";

/** All games of the event, and what is missing in each. */
export function GamesPage() {
  const t = useTranslations("desk.games");
  const locale = useLocale();
  const search = useSearchParams();
  const { slug, festival, groups, may } = useEventDesk();
  const wanted = search.get("show");
  const [show, setShow] = React.useState<Show>(wanted === "noDraw" ? "noDraw" : "all");
  const [adding, setAdding] = React.useState(wanted === "addGame");
  const [all, setAll] = React.useState(false);
  React.useEffect(() => {
    if (wanted === "noDraw") setShow("noDraw");
  }, [wanted]);

  const rows = React.useMemo(() => {
    const by = new Map<string, DeskGroupRow[]>();
    for (const g of groups) by.set(g.module_slug, [...(by.get(g.module_slug) ?? []), g]);
    return (festival?.modules ?? []).map((m) => {
      const own = by.get(m.slug ?? "") ?? [];
      return { game: m, own, entries: own.reduce((n, g) => n + g.entries, 0), ...gameState(m.live_status, own) };
    });
  }, [festival, groups]);
  if (!festival) return null;

  const fits = (r: (typeof rows)[number], what: Show) => what === "all" || r.state === what || (what === "noDraw" && r.missing > 0);
  const count = (what: Show) => rows.filter((r) => fits(r, what)).length;
  const shown = rows.filter((r) => fits(r, show));
  const forEntry = wanted === "add";
  const today = todayIso();

  return (
    <div className="space-y-4">
      <PageHead title={t("title")} sub={t("sub", { games: rows.length, groups: groups.length })}>
        {rows.length > 0 && (
          <Pick
            label={t("show")}
            value={show}
            onChange={(v) => setShow(v as Show)}
            className="sm:w-56"
            options={SHOW.map((v) => ({ value: v, text: t(`filter.${v}`, { count: count(v) }) }))}
          />
        )}
        {may.manage && (
          <Do look="dark" icon={Plus} aria-expanded={adding} onClick={() => setAdding((v) => !v)} className="max-sm:w-full">
            {t("add")}
          </Do>
        )}
      </PageHead>
      {adding && may.manage && <AddGame onClose={() => setAdding(false)} />}
      {forEntry && (
        <p role="status" className={cn(SOFT, "font-semibold")}>
          {t("chooseForEntry")}
        </p>
      )}
      {shown.length === 0 ? (
        <Nothing>{t(rows.length ? "none" : "noGames")}</Nothing>
      ) : (
        <div>
          <div aria-hidden="true" className={cn(ROW, "hidden border-b border-border pb-1.5 font-semibold text-muted-foreground")}>
            <span>{t("col.game")}</span>
            <span className="text-right">{t("col.groups")}</span>
            <span className="text-right">{t("col.entries")}</span>
            <span>{t("col.last")}</span>
            <span>{t("col.missing")}</span>
            <span />
          </div>
          <ul className="divide-y divide-border border-b border-border">
            {shown.slice(0, all ? undefined : FIRST).map(({ game, own, entries, state, missing }) => {
              const closes = game.entries_close_at ? todayIso(new Date(game.entries_close_at)) : "";
              const last = closes ? (closes < today ? t("over") : formatDate(locale, closes, false)) : t("noLast");
              return (
                <li key={game.id}>
                  <Link
                    href={gameHref(slug, game.slug ?? "")}
                    className={cn(
                      ROW,
                      "flex min-h-16 items-center gap-3 py-2 hover:bg-secondary/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:min-h-14",
                    )}
                  >
                    <span className="min-w-0 flex-1">
                      <span className="block break-words text-[17px] font-bold leading-6">{pickField(locale, game, "name")}</span>
                      <span className="block text-muted-foreground lg:hidden">{t("facts", { groups: own.length, entries })}</span>
                    </span>
                    <span className="hidden text-right tabular-nums lg:block">{own.length}</span>
                    <span className="hidden text-right tabular-nums lg:block">{entries}</span>
                    <span className="hidden text-muted-foreground lg:block">{last}</span>
                    <span className="max-w-[45%] text-right lg:max-w-none lg:text-left">
                      <GameTag state={state} missing={missing} stage={own.some((g) => g.stage)} drawn={own.some((g) => g.drawn)} groups={own.length} />
                    </span>
                    <ChevronRight className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      )}
      <div className="flex flex-wrap gap-2.5">
        {!all && shown.length > FIRST && (
          <Do onClick={() => setAll(true)} className="max-sm:w-full">
            {t("showAll", { count: shown.length })}
          </Do>
        )}
        {may.manage && rows.length > 0 && (
          <Go href={`/work/events/${slug}/games`} icon={CalendarCog} className="max-sm:w-full">
            {t("dates")}
          </Go>
        )}
        {may.manage && (
          <Go href={deskHref(slug, "files")} icon={FileSpreadsheet} className="max-sm:w-full">
            {t(forEntry ? "importInstead" : "fromFile")}
          </Go>
        )}
      </div>
    </div>
  );
}
