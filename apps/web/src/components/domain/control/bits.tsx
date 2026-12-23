"use client";

import type { ControlItem, ControlNeed, ControlPlace, ControlResult } from "@moc-community/api-client";
import { ArrowLeft, BellRing, Check, Pencil, Play, Search } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { BUTTON, DARK, DONE, INPUT, LINE } from "@/components/domain/news/bits";
import { ScorerLine } from "@/components/domain/control/scorer-line";
import { Link } from "@/i18n/routing";
import { sideName } from "@/lib/draw";
import { AlertTriangle } from "lucide-react";
import { minutesLate, minutesOver, nowAndNext } from "@/lib/control";
import { timeInWords } from "@/lib/events/event-home";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

export const MAIN = "bg-primary text-primary-foreground hover:bg-primary-strong";
export const CARD = "space-y-3 rounded-[14px] border border-border bg-card p-3.5";
export const H2 = "font-heading text-[19px] font-bold leading-7";
export const SOFT = "rounded-xl bg-secondary p-3.5";

/** The black head of every staff page, so that nobody takes it for the public site. */
export function Head({
  title,
  sub,
  back,
  onBack,
  children,
}: {
  title: string;
  sub?: string;
  back?: string;
  onBack?: () => void;
  children?: React.ReactNode;
}) {
  const t = useTranslations("control");
  const arrow = <ArrowLeft className="h-6 w-6" aria-hidden="true" />;
  const shape =
    "-ml-2 inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white";
  return (
    <header className="flex items-center gap-1 rounded-xl bg-stone-900 px-3 py-2 text-white dark:bg-stone-800">
      {onBack ? (
        <button type="button" onClick={onBack} aria-label={t("back")} className={shape}>
          {arrow}
        </button>
      ) : (
        <Link href={back ?? "/work"} aria-label={t("back")} className={shape}>
          {arrow}
        </Link>
      )}
      <div className="min-w-0 flex-1 py-1">
        <h1 className="break-words font-heading text-xl font-bold leading-7">{title}</h1>
        {sub && <p className="break-words leading-5 text-stone-300">{sub}</p>}
      </div>
      {children}
    </header>
  );
}

export function Tag({ children }: { children: React.ReactNode }) {
  return (
    <span className="shrink-0 rounded-lg bg-amber-100 px-2.5 py-1 font-bold text-amber-950 dark:bg-amber-950/60 dark:text-amber-100">
      {children}
    </span>
  );
}

/** Choices as large buttons; the chosen one is black. */
export function Choice<T extends string | number>({
  label,
  options,
  value,
  onPick,
  columns,
}: {
  label: string;
  options: readonly { value: T; text: string; sub?: string }[];
  value: T | null;
  onPick: (value: T) => void;
  columns?: 1 | 2 | 3;
}) {
  return (
    <div
      role="group"
      aria-label={label}
      className={cn(
        "gap-2",
        columns ? "grid" : "flex flex-wrap",
        columns === 1 && "grid-cols-1",
        columns === 2 && "grid-cols-2",
        columns === 3 && "grid-cols-3",
      )}
    >
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={o.value === value}
          onClick={() => onPick(o.value)}
          className={cn(
            BUTTON,
            "min-w-0 py-2",
            columns === 3 && "px-2",
            o.sub && "flex-col items-start gap-0 text-left",
            o.value === value ? "border border-foreground bg-foreground text-background" : LINE,
          )}
        >
          <span className="min-w-0 max-w-full break-words">{o.text}</span>
          {o.sub && <span className="text-base font-normal opacity-80">{o.sub}</span>}
        </button>
      ))}
    </div>
  );
}

export function SearchBox({ label, value, onChange }: { label: string; value: string; onChange: (text: string) => void }) {
  return (
    <label className="relative block">
      <Search className="pointer-events-none absolute left-3.5 top-1/2 h-5 w-5 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
      <input
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-label={label}
        placeholder={label}
        className={cn(INPUT, "min-h-13 pl-11")}
      />
    </label>
  );
}

export function Said({ text, onUndo, children }: { text: string; onUndo?: () => void; children?: React.ReactNode }) {
  const t = useTranslations("control");
  return (
    <div role="status" className={cn(DONE, "space-y-2")}>
      <div className="flex items-center gap-2.5">
        <Check className="h-5 w-5 shrink-0" strokeWidth={3} aria-hidden="true" />
        <span className="min-w-0 flex-1 break-words">{text}</span>
        {onUndo && (
          <button type="button" onClick={onUndo} className={cn(BUTTON, LINE, "min-h-12 text-foreground")}>
            {t("undo")}
          </button>
        )}
      </div>
      {children}
    </div>
  );
}

/** How places, matches and people are called on these pages. */
export function useNames() {
  const t = useTranslations("control");
  const locale = useLocale();
  return React.useMemo(() => {
    const known = (name: string) => Boolean(name) && name !== "TBD";
    const side = (name: string) => (known(name) && sideName(name, locale)) || t("notKnown");
    const place = (p: ControlPlace) =>
      [pickField(locale, p, "module_name"), pickField(locale, p, "name")].filter(Boolean).join(" · ");
    const item = (i: ControlItem, p: ControlPlace) =>
      i.kind === "MATCH"
        ? known(i.side_a) || known(i.side_b)
          ? t("versus", { a: side(i.side_a), b: side(i.side_b) })
          : t("notKnown")
        : i.kind === "PERFORMANCE"
          ? [i.side_a, i.side_b].filter(Boolean).join(", ")
          : place(p);
    const group = (i: ControlItem) =>
      i.kind === "MATCH" ? [pickField(locale, i, "group_name"), pickField(locale, i, "round_label")].filter(Boolean).join(", ") : "";
    const time = (iso: string | null) => (iso ? timeInWords(locale, iso) : "");
    return { side, place, item, group, time };
  }, [t, locale]);
}

export interface ItemDo {
  /** It begins in a few minutes: calls the scorer, or looks for one. */
  ready: (item: ControlItem, place: ControlPlace) => void;
  /** "I will score", for the admins; others have no word in who scores. */
  myself?: (item: ControlItem, place: ControlPlace) => void;
  start: (item: ControlItem, place: ControlPlace) => void;
  done: (item: ControlItem, place: ControlPlace, next: boolean) => void;
  absent: (item: ControlItem, place: ControlPlace) => void;
  back: (item: ControlItem, place: ControlPlace) => void;
  winner: (item: ControlItem, place: ControlPlace, side: "A" | "B") => void;
  publish: (place: ControlPlace) => void;
  /** The groups are done: the best of each go on. This needs the server. */
  groups: (categoryId: string) => void;
  /** Two different results: this one counts. */
  settle: (need: ControlNeed, chosen: ControlResult) => void;
  open: (view: string) => void;
}

/** Somebody of this match is live at another place. Start works all the same. */
function AlsoPlaying({ item }: { item: ControlItem }) {
  const t = useTranslations("control");
  const locale = useLocale();
  if (!item.also_playing?.length) return null;
  return (
    <ul className="space-y-1 rounded-lg bg-amber-100 px-3 py-2 text-amber-950 dark:bg-amber-950/60 dark:text-amber-100">
      {item.also_playing.map((x) => (
        <li key={`${x.name}${x.place}`} className="flex items-start gap-2 break-words">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          {t("alsoPlaying", { name: pickField(locale, x, "name"), place: pickField(locale, x, "place") })}
        </li>
      ))}
    </ul>
  );
}

/** The minutes before a match: call for a scorer, and see who it is. The match is not live yet. */
export function ReadyPart({ item, place, act }: { item: ControlItem; place: ControlPlace; act: ItemDo }) {
  const t = useTranslations("control");
  const names = useNames();
  if (item.kind !== "MATCH" || !item.sides_known || item.status === "ASIDE") return null;
  const about = names.item(item, place);
  const live = item.status === "LIVE";
  if (!item.ready_at) {
    return live ? null : (
      <button type="button" onClick={() => act.ready(item, place)} aria-label={`${t("getReady")}: ${about}`} className={cn(BUTTON, LINE, "w-full")}>
        <BellRing className="h-5 w-5 shrink-0" aria-hidden="true" />
        {t("getReady")}
      </button>
    );
  }
  const alone = act.myself && !item.scorer;
  if (live && !alone) return null;
  return (
    <div className="space-y-2">
      {!live && <p className="text-muted-foreground">{t("readySince", { time: names.time(item.ready_at) })}</p>}
      {act.myself && <ScorerLine item={item} about={about} onOpen={() => act.open(`scorer/${item.id}`)} />}
      {alone && (
        <button type="button" onClick={() => act.myself?.(item, place)} aria-label={`${t("iWillScore")}: ${about}`} className={cn(BUTTON, LINE, "w-full")}>
          <Pencil className="h-5 w-5 shrink-0" aria-hidden="true" />
          {t("iWillScore")}
        </button>
      )}
    </div>
  );
}

/** The buttons that fit to what runs or waits: one large one, and what is needed beside it. */
export function ItemActions(props: { item: ControlItem; place: ControlPlace; act: ItemDo }) {
  return (
    <>
      <AlsoPlaying item={props.item} />
      <Buttons {...props} />
    </>
  );
}

function Buttons({ item, place, act }: { item: ControlItem; place: ControlPlace; act: ItemDo }) {
  const t = useTranslations("control");
  const names = useNames();
  const about = names.item(item, place);
  const button = (text: string, onClick: () => void, look: string, icon?: React.ReactNode) => (
    <button type="button" onClick={onClick} aria-label={`${text}: ${about}`} className={cn(BUTTON, look)}>
      {icon}
      {text}
    </button>
  );
  const play = <Play className="h-5 w-5 shrink-0" aria-hidden="true" />;
  const check = <Check className="h-5 w-5 shrink-0" strokeWidth={3} aria-hidden="true" />;
  const pair = "grid grid-cols-[3fr_2fr] gap-2";

  if (!item.sides_known) return <p className="text-muted-foreground">{t("waitsForMatch")}</p>;
  if (item.status === "ASIDE") {
    return button(t("bothHere"), () => act.back(item, place), cn(LINE, "w-full"));
  }
  if (item.status === "LIVE") {
    if (item.kind === "MATCH") {
      return (
        <>
          {button(t("result"), () => act.open(`result/${item.id}`), cn(DARK, "w-full"), check)}
          {item.may_count && (
            <Link href={`/work/score/${item.id}`} aria-label={`${t("countLive")}: ${about}`} className={cn(BUTTON, LINE, "w-full")}>
              {t("countLive")}
            </Link>
          )}
        </>
      );
    }
    if (item.kind === "RACE") return button(t("enterPlaces"), () => act.open(`places/${item.id}`), cn(DARK, "w-full"), check);
    if (item.kind === "GAME") return button(t("finished"), () => act.done(item, place, false), cn(DARK, "w-full"), check);
    const more = place.items.some((i) => i.status === "READY");
    return more ? (
      <div className={pair}>
        {button(t("doneNext"), () => act.done(item, place, true), DARK, check)}
        {button(t("onlyDone"), () => act.done(item, place, false), LINE)}
      </div>
    ) : (
      button(t("onlyDone"), () => act.done(item, place, false), cn(DARK, "w-full"), check)
    );
  }
  if (item.kind === "GAME") return button(t("start"), () => act.start(item, place), cn(MAIN, "w-full"), play);
  if (item.kind === "PERFORMANCE") {
    return (
      <div className={pair}>
        {button(t("onStage"), () => act.start(item, place), MAIN, play)}
        {button(t("notHere"), () => act.absent(item, place), LINE)}
      </div>
    );
  }
  return (
    <>
      <div className={pair}>
        {button(t("start"), () => act.start(item, place), MAIN, play)}
        {item.kind === "MATCH"
          ? button(t("notHere"), () => act.open(`missing/${item.id}`), LINE)
          : button(t("places"), () => act.open(`places/${item.id}`), LINE)}
      </div>
      {item.kind === "MATCH" && (
        <button
          type="button"
          onClick={() => act.open(`result/${item.id}`)}
          className="min-h-12 font-semibold text-primary underline underline-offset-4"
        >
          {t("alreadyPlayed")}
        </button>
      )}
    </>
  );
}

function LateTag({ item, now }: { item: ControlItem; now: number }) {
  const t = useTranslations("control");
  const late = minutesLate(item, now);
  const over = minutesOver(item, now);
  if (late) return <Tag>{t("minLate", { n: late })}</Tag>;
  if (over) return <Tag>{t("minOver", { n: over })}</Tag>;
  if (item.status === "LIVE") {
    return (
      <span className="inline-flex shrink-0 items-center gap-1.5 font-bold text-primary">
        <span aria-hidden="true" className="h-2.5 w-2.5 rounded-full bg-primary motion-safe:animate-pulse" />
        {t("live")}
      </span>
    );
  }
  return null;
}

export function PlaceCard({
  place,
  now,
  may,
  orders,
  posts,
  act,
}: {
  place: ControlPlace;
  now: number;
  may: boolean;
  /** May change the order on the stage. */
  orders: boolean;
  /** Whoever only keeps the stage list never posts winners. */
  posts: boolean;
  act: ItemDo;
}) {
  const t = useTranslations("control");
  const names = useNames();
  const { now: item, next } = nowAndNext(place);
  const aside = place.items.filter((i) => i.status === "ASIDE");
  return (
    <li className={CARD}>
      <div className="flex items-start justify-between gap-2">
        <h3 className="min-w-0 break-words font-semibold">{names.place(place)}</h3>
        {item && <LateTag item={item} now={now} />}
      </div>
      {item ? (
        <>
          {(item.kind === "MATCH" || item.kind === "PERFORMANCE") && (
            <p>
              <strong className="block break-words text-lg leading-6">{names.item(item, place)}</strong>
              <span className="text-muted-foreground">
                {[names.group(item), item.status === "READY" && item.planned_at ? names.time(item.planned_at) : ""]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
            </p>
          )}
          {may && posts && <ReadyPart item={item} place={place} act={act} />}
          {may && <ItemActions item={item} place={place} act={act} />}
        </>
      ) : (
        aside.length === 0 && <p className="text-muted-foreground">{t(place.done ? "allDoneHere" : "nothingHere")}</p>
      )}
      {orders && place.category_id && place.items.some((i) => i.kind === "PERFORMANCE") && (
        <Link href={`/work/stage/${place.category_id}`} className={cn(BUTTON, LINE, "w-full")}>
          {t("stageOrder")}
        </Link>
      )}
      {place.winners_ready && may && posts && (
        <button type="button" onClick={() => act.publish(place)} className={cn(BUTTON, MAIN, "w-full")}>
          {t("postWinners")}
        </button>
      )}
      {next && next.kind !== "RACE" && (
        <p className="break-words text-muted-foreground">
          {t("next", { what: names.item(next, place) })}
          {place.left > 2 && ` ${t("andMore", { n: place.left - 2 })}`}
        </p>
      )}
      {/* While one match runs, the next one here already gets its scorer. */}
      {next && item?.status === "LIVE" && may && posts && <ReadyPart item={next} place={place} act={act} />}
      {aside.map((i) => (
        <div key={i.id} className="space-y-2 border-t border-border pt-3">
          <p className="break-words">{t("aside", { what: names.item(i, place) })}</p>
          {may && <ItemActions item={i} place={place} act={act} />}
        </div>
      ))}
    </li>
  );
}

/** Two phones sent different results of one match. Both stand here, and an admin decides (spec 055). */
function TwoResults({ results, onChoose }: { results: readonly ControlResult[]; onChoose: (result: ControlResult) => void }) {
  const t = useTranslations("control");
  const names = useNames();
  const locale = useLocale();
  return (
    <ul className="grid gap-2 min-[340px]:grid-cols-2">
      {results.map((r, i) => {
        const won = r.winner ? t("won", { name: r.winner_name }) : t("level");
        const from = pickField(locale, r, "who");
        return (
          <li key={r.id ?? "first"} className={cn("flex min-w-0 flex-col gap-2 rounded-xl border p-3", r.id ? "border-border" : "border-foreground")}>
            <span className="text-muted-foreground">{t(r.id ? "two.other" : "two.shown")}</span>
            <strong className="break-words text-[17px] leading-6">{won}</strong>
            {(r.score || r.walkover) && <span className="break-words">{r.walkover ? t("two.notPlayed") : r.score}</span>}
            <span className="flex-1 break-words text-muted-foreground">{[from, names.time(r.at)].filter(Boolean).join(", ")}</span>
            <button
              type="button"
              aria-label={`${t(r.id ? "two.take" : "two.keep")}: ${won}${results.length > 2 ? ` (${i + 1})` : ""}`}
              onClick={() => onChoose(r)}
              className={cn(BUTTON, r.id ? LINE : DARK, "px-2 leading-5")}
            >
              {t(r.id ? "two.take" : "two.keep")}
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/** One thing that needs somebody now, with the button that settles it. */
export function NeedCard({
  need,
  slug,
  place,
  item,
  now,
  may,
  act,
  onLater,
  children,
}: {
  need: ControlNeed;
  slug: string;
  place: ControlPlace | null;
  item: ControlItem | null;
  now: number;
  may: boolean;
  act: ItemDo;
  onLater: () => void;
  children?: React.ReactNode;
}) {
  const t = useTranslations("control");
  const locale = useLocale();
  const names = useNames();
  const waits = Math.max(0, Math.floor((now - Date.parse(need.since)) / 60_000));
  const what = pickField(locale, need, "what");
  const link = (href: string, text: string) => (
    <Link href={href} className={cn(BUTTON, DARK, "w-full")}>
      {text}
    </Link>
  );
  const base = `/work/events/${slug}`;
  const long = need.kind === "LONG" && item?.kind === "MATCH" && place;

  return (
    <li className={CARD}>
      <div className="flex items-start justify-between gap-2">
        <span className="min-w-0 break-words text-muted-foreground">
          {place ? names.place(place) : t(`need.${need.kind}.where`)}
        </span>
        {item && (need.kind === "LATE" || need.kind === "LONG") ? (
          <LateTag item={item} now={now} />
        ) : (
          waits > 0 && <Tag>{waits < 60 ? t("min", { n: waits }) : t("hours", { n: Math.floor(waits / 60) })}</Tag>
        )}
      </div>
      <strong className="block break-words text-lg leading-6">
        {t(`need.${need.kind}.title`, { what: item && place ? names.item(item, place) : what, count: need.count })}
      </strong>
      {need.kind === "VOLUNTEERS" && link(`${base}/volunteers`, t("need.VOLUNTEERS.go"))}
      {need.kind === "NEWS" && link(`${base}/news`, t("need.NEWS.go"))}
      {need.kind === "RESULTS" && may && <TwoResults results={need.results} onChoose={(r) => act.settle(need, r)} />}
      {need.kind === "GROUPS" && may && need.item_id && (
        <button type="button" onClick={() => act.groups(String(need.item_id))} className={cn(BUTTON, MAIN, "w-full")}>
          {t("need.GROUPS.go")}
        </button>
      )}
      {need.kind === "WINNERS" && place && may && (
        <>
          <button type="button" onClick={() => act.publish(place)} className={cn(BUTTON, MAIN, "w-full")}>
            {t("postWinners")}
          </button>
          <p className="text-muted-foreground">{t("winnersFromMarks")}</p>
        </>
      )}
      {long && may && (
        <>
          <div className="grid gap-2">
            {(["A", "B"] as const).map((side) => (
              <button key={side} type="button" onClick={() => act.winner(item, place, side)} className={cn(BUTTON, LINE, "py-2")}>
                {t("won", { name: names.side(side === "A" ? item.side_a : item.side_b) })}
              </button>
            ))}
          </div>
          <div className="flex flex-wrap gap-x-5">
            <button type="button" onClick={onLater} className="min-h-12 font-semibold text-primary underline underline-offset-4">
              {t("stillOn")}
            </button>
            <button
              type="button"
              onClick={() => act.open(`result/${item.id}`)}
              className="min-h-12 font-semibold text-primary underline underline-offset-4"
            >
              {t("otherResult")}
            </button>
          </div>
        </>
      )}
      {item && place && !long && may && <ItemActions item={item} place={place} act={act} />}
      {children}
    </li>
  );
}
