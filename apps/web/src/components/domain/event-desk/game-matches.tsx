"use client";

import type { CategoryDetail, EventCategory, FestivalDetail } from "@moc-community/api-client";
import { ChevronDown, ChevronUp, ListChecks, Play, SlidersHorizontal } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { AlsoPlaying, ReadyPart, Said, useNames, type ItemDo } from "@/components/domain/control/bits";
import { MatchButtons } from "@/components/domain/control/match-buttons";
import { MatchSteps } from "@/components/domain/control/match-steps";
import { ControlNotes } from "@/components/domain/control/notes";
import { useControl } from "@/components/domain/control/use-control";
import { useItemDo } from "@/components/domain/control/use-item-do";
import { Do, Go, Mark, Nothing, Pick, Waits, type Mood } from "@/components/domain/event-desk/bits";
import { useEventDesk } from "@/components/domain/event-desk/use-event-desk";
import { useRouter } from "@/i18n/routing";
import { inOrder, inTab, placeOf, type MatchTab, type ShownMatch } from "@/lib/control-matches";
import { sideName } from "@/lib/draw";
import { gameHref } from "@/lib/event-desk";
import type { LocalMatchRecord } from "@/lib/offline/db";
import { stageHref } from "@/lib/events/stage";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

type Game = FestivalDetail["modules"][number];
type Detail = CategoryDetail | null;

const FIRST = 25;
const ROW = "grid gap-x-4 gap-y-1.5 py-3 lg:grid-cols-[5.5rem_minmax(0,1.7fr)_minmax(0,1fr)_7.5rem_11rem] lg:items-center";

const playable = (detail: Detail) =>
  ((detail?.matches ?? []) as unknown as LocalMatchRecord[]).filter((m) => !m.score_payload?.bye);

function OneMatch({
  match,
  act,
  innings,
}: {
  match: ShownMatch;
  act: ItemDo;
  innings: boolean;
}) {
  const t = useTranslations("desk.matches");
  const tControl = useTranslations("control");
  const names = useNames();
  const { slug } = useEventDesk();
  const [open, setOpen] = React.useState(false);
  const place = placeOf(match, { games: [...act.games] });
  const about = names.item(match, place);
  const over = match.status === "DONE";
  const live = match.status === "LIVE";
  const time = over ? match.ended_at : live ? match.started_at : (match.soon_at ?? match.planned_at);
  const mood: Mood = live ? "live" : over ? (match.missing ? "warn" : "ok") : "calm";
  const won = match.winner ? tControl("won", { name: names.side(match.winner === "A" ? match.side_a : match.side_b) }) : match.level ? tControl("level") : "";
  const result = over && !match.missing ? [won, match.walkover ? tControl(match.winner ? "notPlayed" : "nobodyCame") : match.score || match.reason].filter(Boolean).join(", ") : live ? match.score : "";
  const toggle = (text: string, look: "dark" | "line") => (
    <Do look={look} icon={open ? ChevronUp : ChevronDown} aria-expanded={open} aria-label={`${text}: ${about}`} onClick={() => setOpen((v) => !v)} className="w-full">
      {text}
    </Do>
  );
  const main = (() => {
    if (open) return toggle(t("close"), "line");
    if (over) return toggle(t(match.missing ? "enter" : "change"), match.missing ? "dark" : "line");
    if (!match.sides_known) return <span className="py-2 text-muted-foreground">{t("waits")}</span>;
    if (live) {
      return match.may_count ? (
        <Go look="dark" href={`/work/score/${match.id}`} label={`${t("score")}: ${about}`} className="w-full">
          {t("score")}
        </Go>
      ) : (
        toggle(t("enter"), "dark")
      );
    }
    if (match.status === "ASIDE") return toggle(t("more"), "line");
    return (
      <Do look="dark" icon={Play} aria-label={`${t("start")}: ${about}`} onClick={() => act.start(match, place)} className="w-full">
        {t("start")}
      </Do>
    );
  })();
  const canOpenMore = !open && !over && match.sides_known && (match.status === "READY" || (live && match.may_count));
  return (
    <li>
      <div className={ROW}>
        <strong className="tabular-nums">{time ? names.time(time) : t("noTime")}</strong>
        <div className="min-w-0">
          <strong className="block break-words text-[17px] leading-6">{about}</strong>
          <span className="block break-words text-muted-foreground">{names.group(match)}</span>
          {result && <span className="block break-words font-bold">{result}</span>}
        </div>
        <span className="min-w-0 break-words text-muted-foreground">{names.place(place)}</span>
        <span>
          <Mark mood={mood}>{over && match.missing ? t("resultMissing") : tControl(`state.${match.status === "ASIDE" ? "ASIDE" : match.state}`)}</Mark>
        </span>
        <div className="flex gap-2">
          {main}
          {canOpenMore && (
            <button
              type="button"
              aria-expanded={false}
              aria-label={`${t("more")}: ${about}`}
              onClick={() => setOpen(true)}
              className="inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-[10px] border border-stone-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring dark:border-stone-600"
            >
              <ChevronDown className="h-5 w-5" aria-hidden="true" />
            </button>
          )}
        </div>
      </div>
      {open && (
        <div className="mb-3 space-y-3 rounded-xl bg-secondary p-3.5 lg:ml-auto lg:max-w-xl">
          {!over && <ReadyPart item={match} place={place} act={act} />}
          {!over && <AlsoPlaying item={match} />}
          <MatchButtons item={match} place={place} act={act} match={match} />
          {over && !match.missing && !innings && !act.change && (
            <Go href={`/work/score/${match.id}`} className="w-full">
              {t("correct")}
            </Go>
          )}
          {innings && match.sides_known && (
            <div className="grid grid-cols-2 gap-2">
              <Go href={`/work/lineup/${match.id}`}>{t("lineup")}</Go>
              <Go href={`/work/scorecard/${match.id}`}>{t("scorecard")}</Go>
            </div>
          )}
          <MatchSteps slug={slug} about={about} last={match.last} steps={match.steps} waiting={match.waiting} />
        </div>
      )}
    </li>
  );
}

const SHOW: readonly MatchTab[] = ["all", "live", "upcoming", "missing", "finished"];

function ShowPick({ show, onChange, count }: { show: MatchTab; onChange: (v: MatchTab) => void; count: (v: MatchTab) => number }) {
  const t = useTranslations("desk.matches");
  return (
    <Pick
      label={t("show")}
      value={show}
      onChange={(v) => onChange(v as MatchTab)}
      className="flex-1 sm:max-w-xs"
      options={SHOW.filter((v) => v === "all" || v === show || count(v) > 0).map((v) => ({ value: v, text: t(`filter.${v}`, { count: count(v) }) }))}
    />
  );
}

/** For whoever may write results but does not run the event: the matches of the group and the page of the score of each. */
function PlainMatches({ detail, innings, writes }: { detail: Detail; innings: boolean; writes: boolean }) {
  const t = useTranslations("desk.matches");
  const locale = useLocale();
  if (!detail) return <Waits />;
  return (
    <ul className="divide-y divide-border border-b border-border">
      {playable(detail).map((m) => {
        const done = m.status === "COMPLETED" || m.status === "WALKOVER";
        return (
          <li key={m.id} className="flex flex-wrap items-center gap-3 py-3">
            <div className="min-w-0 flex-[1_1_240px]">
              <strong className="block break-words text-[17px] leading-6">
                {t("versus", { a: sideName(m.side_a_name, locale), b: sideName(m.side_b_name, locale) })}
              </strong>
              <span className="block break-words text-muted-foreground">
                {[pickField(locale, m, "round_label"), m.court_or_table].filter(Boolean).join(", ")}
              </span>
              {Boolean(m.score_payload?.summary) && <span className="block font-bold">{String(m.score_payload?.summary)}</span>}
            </div>
            {!m.side_a_registration_id || !m.side_b_registration_id ? (
              <span className="text-muted-foreground">{t("waits")}</span>
            ) : innings && writes ? (
              <>
                <Go href={`/work/lineup/${m.id}`}>{t("lineup")}</Go>
                <Go href={`/work/scorecard/${m.id}`} look="dark">
                  {t("scorecard")}
                </Go>
              </>
            ) : (
              writes && (
                <Go href={`/work/score/${m.id}`} look={done ? "line" : "dark"}>
                  {t(done ? "change" : "enter")}
                </Go>
              )
            )}
          </li>
        );
      })}
    </ul>
  );
}

/** The matches of one group with the same buttons as Control, one main button for each (spec 039). */
export function GameMatches({
  game,
  group,
  detail,
  onChanged,
}: {
  game: Game;
  group: EventCategory;
  detail: Detail;
  onChanged: () => void;
}) {
  const t = useTranslations("desk.matches");
  const { slug, may } = useEventDesk();
  const router = useRouter();
  const [show, setShow] = React.useState<MatchTab>("all");
  const [count, setCount] = React.useState(FIRST);
  const control = useControl(slug, true, true);
  const toControl = (view: string) => router.push(`/work/events/${slug}/control#${view}`);
  const { act: taps, last, waits, undoLast, trouble } = useItemDo(control, toControl, () => {});
  const act: ItemDo = { ...taps, change: control.board?.rights.manages ? (item) => toControl(`change/${item.id}`) : undefined };

  const mine = React.useMemo(() => inOrder((control.matches?.matches ?? []).filter((m) => m.category_id === group.id)), [control.matches, group.id]);
  // The draw and the winners follow from the matches.
  const over = mine.filter((m) => m.status === "DONE" && !m.waiting).length;
  const before = React.useRef(over);
  React.useEffect(() => {
    if (before.current === over) return;
    before.current = over;
    onChanged();
  }, [over, onChanged]);

  if (group.stage_state) {
    return (
      <div className="space-y-3">
        <p className="text-muted-foreground">{t(`stageHint.${group.stage_state}`)}</p>
        {may.control && (
          <div className="flex flex-wrap gap-2.5">
            <Go href={stageHref(slug, group.id)} look="dark" icon={ListChecks}>
              {t("stage")}
            </Go>
            <Go href={`/work/events/${slug}/control#scorer/${group.id}`} icon={SlidersHorizontal}>
              {t("stageScorer")}
            </Go>
          </div>
        )}
      </div>
    );
  }

  const innings = game.template_type === "CRICKET_INNINGS";
  const none = (
    <div className="space-y-3">
      <Nothing>{t("noDraw")}</Nothing>
      {may.manage && (
        <Go look="dark" href={gameHref(slug, game.slug ?? "", "draw", group.id)}>
          {t("toDraw")}
        </Go>
      )}
    </div>
  );
  const leads = Boolean(control.board && (control.board.rights.manages || control.board.rights.phase));
  // Control answers only those who run the event; everybody else still gets the matches of this group.
  if (!control.matches && (control.problem || (control.board && !leads))) {
    if (detail && playable(detail).length === 0) return none;
    return (
      <div className="space-y-3">
        {control.problem !== "denied" && <ControlNotes control={control} />}
        <PlainMatches detail={detail} innings={innings} writes={may.results} />
      </div>
    );
  }
  if (!control.matches || !control.board) return <Waits />;
  if (mine.length === 0) return none;

  const shown = mine.filter((m) => inTab(m, show));
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2.5">
        <ShowPick show={show} onChange={(v) => { setShow(v); setCount(FIRST); }} count={(v) => mine.filter((m) => inTab(m, v)).length} />
        {may.control && (
          <Go href={`/work/events/${slug}/control#matches`} icon={SlidersHorizontal}>
            {t("control")}
          </Go>
        )}
      </div>
      <ControlNotes control={control} trouble={trouble} />
      {last && (
        <Said text={last.text} onUndo={last.id ? () => void undoLast() : undefined}>
          {waits && <p className="font-normal">{t("sentLater")}</p>}
        </Said>
      )}
      <div>
        <div aria-hidden="true" className={cn(ROW, "hidden border-b border-border !py-1.5 font-semibold text-muted-foreground lg:grid")}>
          <span>{t("col.time")}</span>
          <span>{t("col.players")}</span>
          <span>{t("col.place")}</span>
          <span>{t("col.state")}</span>
          <span>{t("col.do")}</span>
        </div>
        <ul className="divide-y divide-border border-b border-border">
          {shown.slice(0, count).map((m) => (
            <OneMatch key={m.id} match={m} act={act} innings={innings} />
          ))}
        </ul>
        {shown.length === 0 && <Nothing>{t("noneHere")}</Nothing>}
      </div>
      {shown.length > count && (
        <Do className="w-full" onClick={() => setCount(shown.length)}>
          {t("showAll", { count: shown.length })}
        </Do>
      )}
    </div>
  );
}
