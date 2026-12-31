"use client";

import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { AlsoPlaying, CARD, Choice, Head, ReadyPart, SOFT, useNames, type ItemDo } from "@/components/domain/control/bits";
import { SearchBox } from "@/components/domain/search-box";
import { MatchButtons } from "@/components/domain/control/match-buttons";
import { ScorerLine } from "@/components/domain/control/scorer-line";
import { MatchSteps } from "@/components/domain/control/match-steps";
import type { Control } from "@/components/domain/control/use-control";
import { BUTTON, INPUT, LINE } from "@/components/domain/news/bits";
import { findMatches, inOrder, inTab, placeOf, type MatchTab, type ShownMatch } from "@/lib/control-matches";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

/** So many cards at once; a cheap phone stays quick with hundreds of matches. */
const PAGE = 25;
const TABS = ["all", "live", "upcoming", "finished"] as const;

function StateTag({ match }: { match: ShownMatch }) {
  const t = useTranslations("control.state");
  const hot = match.status === "LIVE";
  return (
    <span
      className={cn(
        "shrink-0 rounded-md px-2 py-0.5 text-[15px] font-bold leading-6",
        hot
          ? "bg-primary text-primary-foreground"
          : match.status === "DONE"
            ? "bg-emerald-50 text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-100"
            : "bg-secondary",
      )}
    >
      {t(match.status === "ASIDE" ? "ASIDE" : match.state)}
    </span>
  );
}

/** One match with its state, its button and who moved it (spec 057, stories 2 to 5). */
export function MatchCard({ match, games, slug, act }: { match: ShownMatch; games: ItemDo["games"]; slug: string; act: ItemDo }) {
  const t = useTranslations("control");
  const names = useNames();
  const place = placeOf(match, { games: [...games] });
  const over = match.status === "DONE";
  const about = names.item(match, place);
  const planned = !over && match.status !== "LIVE" && !match.soon_at && match.planned_at ? t("matches.about", { time: names.time(match.planned_at) }) : "";
  const result = match.missing
    ? ""
    : [
        match.winner ? t("won", { name: names.side(match.winner === "A" ? match.side_a : match.side_b) }) : match.level ? t("level") : "",
        match.walkover ? t(match.winner ? "notPlayed" : "nobodyCame") : match.score || match.reason,
      ]
        .filter(Boolean)
        .join(", ");
  return (
    <li className={CARD}>
      <div className="flex items-start justify-between gap-2">
        <span className="min-w-0 break-words text-muted-foreground">
          {[names.place(place), names.group(match), planned].filter(Boolean).join(" · ")}
        </span>
        <StateTag match={match} />
      </div>
      <strong className="block break-words text-lg leading-6">{about}</strong>
      {match.status === "LIVE" && match.score && <p className="break-words text-xl font-bold tabular-nums">{match.score}</p>}
      {over && (match.missing ? <p className="text-muted-foreground">{t("noScoreYet")}</p> : result && (
        <p className="break-words font-bold text-emerald-800 dark:text-emerald-300">{result}</p>
      ))}
      {!over && <ReadyPart item={match} place={place} act={act} />}
      {/* An announced match has this line already. */}
      {!over && !match.ready_at && match.sides_known && act.myself && (match.scorer || match.asked > 0) && (
        <ScorerLine item={match} about={about} onOpen={() => act.open(`scorer/${match.id}`)} />
      )}
      {!over && <AlsoPlaying item={match} />}
      <MatchButtons item={match} place={place} act={act} match={match} />
      <MatchSteps slug={slug} about={about} last={match.last} steps={match.steps} waiting={match.waiting} />
    </li>
  );
}

/** Every match of the event, to find one quickly and to move it. For the event admins and the owner. */
export function MatchesView({
  slug,
  control,
  act,
  first,
  sub,
  onBack,
  children,
}: {
  slug: string;
  control: Control;
  act: ItemDo;
  first: MatchTab;
  sub: string;
  onBack: () => void;
  /** What was said about the last tap. */
  children?: React.ReactNode;
}) {
  const t = useTranslations("control.matches");
  const locale = useLocale();
  const [tab, setTab] = React.useState<MatchTab>(first);
  const [text, setText] = React.useState("");
  const [game, setGame] = React.useState("");
  const [count, setCount] = React.useState(PAGE);
  const data = control.matches;
  const typed = React.useDeferredValue(text);

  const fits = React.useMemo(
    () => (data ? inOrder(findMatches(data.matches, data.games, { text: typed, game })) : []),
    [data, typed, game],
  );
  const shown = fits.filter((m) => inTab(m, tab));
  const asked = data?.matches.filter((m) => inTab(m, "asked")).length ?? 0;
  const missing = data?.matches.filter((m) => m.missing).length ?? 0;
  const look = (change: () => void) => {
    change();
    setCount(PAGE);
  };

  return (
    <div className="space-y-4">
      <Head title={t("title")} sub={sub} onBack={onBack} />
      {children}
      {!data ? (
        control.problem ? (
          <p className={SOFT}>{t("noCopy")}</p>
        ) : (
          <LoadingBox className="h-72 rounded-xl bg-secondary" />
        )
      ) : (
        <>
          <SearchBox label={t("find")} value={text} onChange={(v) => look(() => setText(v))} />
          <div className="[&_button]:min-h-14 [&_button]:px-1 [&_button]:leading-5">
            <Choice
              label={t("show")}
              columns={2}
              value={tab}
              onPick={(v) => look(() => setTab(v))}
              options={TABS.map((v) => ({ value: v as MatchTab, text: `${t(v)} · ${fits.filter((m) => inTab(m, v)).length}` }))}
            />
          </div>
          {(missing > 0 || tab === "missing") && (
            <button
              type="button"
              aria-pressed={tab === "missing"}
              onClick={() => look(() => setTab(tab === "missing" ? "all" : "missing"))}
              className={cn(BUTTON, tab === "missing" ? "border border-foreground bg-foreground text-background" : LINE, "w-full")}
            >
              {t("missing", { count: missing })}
            </button>
          )}
          {(asked > 0 || tab === "asked") && (
            <button
              type="button"
              aria-pressed={tab === "asked"}
              onClick={() => look(() => setTab(tab === "asked" ? "all" : "asked"))}
              className={cn(BUTTON, tab === "asked" ? "border border-foreground bg-foreground text-background" : LINE, "w-full")}
            >
              {t("asked", { count: asked })}
            </button>
          )}
          {data.games.length > 1 && (
            <select
              aria-label={t("game")}
              value={game}
              onChange={(e) => look(() => setGame(e.target.value))}
              className={cn(INPUT, "min-h-12 font-semibold")}
            >
              <option value="">{t("allGames")}</option>
              {data.games.map((g) => (
                <option key={g.id} value={g.id}>
                  {pickField(locale, g, "name")}
                </option>
              ))}
            </select>
          )}
          {shown.length === 0 && (
            <div className={cn(SOFT, "space-y-3")}>
              <p role="status">{t("none")}</p>
              {(text || game || tab !== "all") && (
                <button
                  type="button"
                  onClick={() =>
                    look(() => {
                      setText("");
                      setGame("");
                      setTab("all");
                    })
                  }
                  className={cn(BUTTON, LINE, "w-full")}
                >
                  {t("clear")}
                </button>
              )}
            </div>
          )}
          <ul className="grid gap-3 sm:grid-cols-2 sm:items-start">
            {shown.slice(0, count).map((m) => (
              <MatchCard key={m.id} match={m} games={data.games} slug={slug} act={act} />
            ))}
          </ul>
          {shown.length > count && (
            <button type="button" onClick={() => setCount(count + PAGE)} className={cn(BUTTON, LINE, "w-full")}>
              {t("more", { count: Math.min(PAGE, shown.length - count) })}
            </button>
          )}
        </>
      )}
    </div>
  );
}
