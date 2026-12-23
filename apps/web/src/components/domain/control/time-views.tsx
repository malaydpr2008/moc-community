"use client";

import type { ControlItem, ControlPlace } from "@moc-community/api-client";
import { Bell, Clock, Pause, Play } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Choice, H2, Head, MAIN, SOFT, useNames } from "@/components/domain/control/bits";
import { BUTTON, DARK, LINE } from "@/components/domain/news/bits";
import { canStartNow, dayEnds, howManyMove, type ShownBoard } from "@/lib/control";
import { dayOf } from "@/lib/live";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** Start something before its time; what comes after it can keep its time or come earlier too. */
export function EarlyView({
  board,
  now,
  onBack,
  onStart,
}: {
  board: ShownBoard;
  now: number;
  onBack: () => void;
  onStart: (item: ControlItem, place: ControlPlace, earlier: boolean) => void;
}) {
  const t = useTranslations("control");
  const locale = useLocale();
  const names = useNames();
  const list = canStartNow(board.places);
  const [chosen, setChosen] = React.useState<string | null>(null);
  const [after, setAfter] = React.useState<"KEEP" | "EARLIER">("KEEP");
  const found = list.find((x) => x.item.id === chosen) ?? null;
  const early = found?.item.planned_at ? Date.parse(found.item.planned_at) > now + 60_000 : false;
  // Only matches of one place follow each other by time; a stage list simply goes on.
  const asks = found?.item.kind === "MATCH" && early && board.rights.times;
  return (
    <div className="space-y-5">
      <Head title={t("startEarly")} sub={t("itIs", { time: names.time(new Date(now).toISOString()) })} onBack={onBack} />
      <section className="space-y-2">
        <h2 className={H2}>{t("whatStarts")}</h2>
        {list.length === 0 && <p className={SOFT}>{t("nothingToStart")}</p>}
        <Choice
          label={t("whatStarts")}
          columns={1}
          value={chosen}
          onPick={setChosen}
          options={list.map(({ item, place }) => ({
            value: item.id,
            text: names.item(item, place),
            sub: [
              item.kind === "MATCH" || item.kind === "PERFORMANCE" ? names.place(place) : "",
              item.planned_at ? t("planned", { time: names.time(item.planned_at) }) : t("noTime"),
              ...(item.also_playing ?? []).map((x) => t("alsoPlaying", { name: pickField(locale, x, "name"), place: pickField(locale, x, "place") })),
            ]
              .filter(Boolean)
              .join(" · "),
          }))}
        />
      </section>
      {asks && (
        <section className="space-y-2">
          <h2 className={H2}>{t("whatAfter")}</h2>
          <Choice
            label={t("whatAfter")}
            columns={2}
            value={after}
            onPick={setAfter}
            options={[
              { value: "KEEP", text: t("keepTimes") },
              { value: "EARLIER", text: t("comeEarlier") },
            ]}
          />
          <p className="text-muted-foreground">{t("finalsStay")}</p>
        </section>
      )}
      {found && (
        <>
          <button
            type="button"
            onClick={() => onStart(found.item, found.place, Boolean(asks) && after === "EARLIER")}
            className={cn(BUTTON, MAIN, "min-h-17 w-full text-[19px]")}
          >
            <Play className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t("startNow")}
          </button>
          {found.item.kind === "MATCH" && (
            <p className={cn(SOFT, "flex items-start gap-2.5")}>
              <Bell className="mt-0.5 h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
              {t("startTells")}
            </p>
          )}
        </>
      )}
    </div>
  );
}

const STEPS = [5, 10, 15, 20, 30, 45] as const;
const BREAKS = [15, 30, 45, 60] as const;

export interface Shift {
  minutes: number;
  place: string | null;
  finals: boolean;
  tell: boolean;
}

export function DelayView({
  board,
  now,
  onBack,
  onShift,
  onBreak,
  onGoOn,
}: {
  board: ShownBoard;
  now: number;
  onBack: () => void;
  onShift: (shift: Shift) => void;
  onBreak: (minutes: number, rain: boolean) => void;
  onGoOn: () => void;
}) {
  const t = useTranslations("control");
  const locale = useLocale();
  const names = useNames();
  const [place, setPlace] = React.useState("");
  const [step, setStep] = React.useState<number>(10);
  const [way, setWay] = React.useState<"later" | "earlier">("later");
  const [finals, setFinals] = React.useState(false);
  const [tell, setTell] = React.useState(true);
  const [pause, setPause] = React.useState<number>(30);
  const today = dayOf(new Date(now).toISOString());
  const places = board.places.filter((p) => p.items.some((i) => i.status === "READY" && i.planned_at));
  const count = howManyMove(places, place || null, finals, (iso) => dayOf(iso) === today);
  const ends = (minutes: number) => names.time(dayEnds(board.places, place || null, finals, minutes, (iso) => dayOf(iso) === today));
  const [endNow, endThen] = [ends(0), ends(way === "later" ? step : -step)];
  const box = (checked: boolean, change: (on: boolean) => void, text: string) => (
    <label className="flex min-h-13 cursor-pointer items-center gap-3 py-1.5">
      <input type="checkbox" checked={checked} onChange={(e) => change(e.target.checked)} className="h-6 w-6 shrink-0 accent-foreground" />
      <span className="font-semibold">{text}</span>
    </label>
  );
  return (
    <div className="space-y-5">
      <Head title={t("runningLate")} sub={t("itIs", { time: names.time(new Date(now).toISOString()) })} onBack={onBack} />
      {board.pause && (
        <div className={cn(SOFT, "space-y-3")}>
          <p className="font-bold">
            {t("breakSince", {
              title: pickField(locale, board.pause, "title"),
              time: names.time(board.pause.since),
            })}
          </p>
          <button type="button" onClick={onGoOn} className={cn(BUTTON, MAIN, "w-full")}>
            <Play className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t("goOn")}
          </button>
        </div>
      )}
      <section className="space-y-2">
        <h2 className={H2}>{t("whichPlace")}</h2>
        <Choice
          label={t("whichPlace")}
          value={place}
          onPick={setPlace}
          options={[{ value: "", text: t("allPlaces") }, ...places.map((p) => ({ value: p.key, text: names.place(p) }))]}
        />
      </section>
      <section className="space-y-2">
        <h2 className={H2}>{t("moveBy")}</h2>
        <Choice
          label={t("moveWay")}
          columns={2}
          value={way}
          onPick={setWay}
          options={[
            { value: "later", text: t("later") },
            { value: "earlier", text: t("earlier") },
          ]}
        />
        <Choice
          label={t("moveBy")}
          columns={3}
          value={step}
          onPick={setStep}
          options={STEPS.map((n) => ({ value: n, text: `${way === "later" ? "+" : "−"}${n}` }))}
        />
      </section>
      <p className={cn(SOFT, "font-bold")}>
        {t(way === "later" ? "willMoveLater" : "willMoveEarlier", { count, minutes: step })}
        <span className="block font-normal text-muted-foreground">
          {t(board.rights.manages ? "liveStays" : "finalsStay")}
        </span>
        {count > 0 && endNow && (
          <span className="mt-2 block border-t border-border pt-2">
            {endThen === endNow ? t("endStays", { time: endNow }) : t("endMoves", { then: endThen, now: endNow })}
          </span>
        )}
      </p>
      <div>
        {box(tell, setTell, t("tellPlayers"))}
        {board.rights.manages && box(finals, setFinals, t("moveFinals"))}
      </div>
      <button
        type="button"
        disabled={count === 0}
        onClick={() => onShift({ minutes: way === "later" ? step : -step, place: place || null, finals, tell })}
        className={cn(BUTTON, DARK, "w-full")}
      >
        <Clock className="h-5 w-5 shrink-0" aria-hidden="true" />
        {t("move", { minutes: step })}
      </button>
      {!board.pause && (
        <section className="space-y-2 border-t border-border pt-4">
          <h2 className={H2}>{t("breakTitle")}</h2>
          <p className="text-muted-foreground">{t("breakHint")}</p>
          <div className="grid grid-cols-4 gap-2">
            {BREAKS.map((n) => (
              <button
                key={n}
                type="button"
                aria-pressed={n === pause}
                onClick={() => setPause(n)}
                className={cn(BUTTON, "px-1", n === pause ? "border border-foreground bg-foreground text-background" : LINE)}
              >
                {t("min", { n })}
              </button>
            ))}
          </div>
          <div className="grid grid-cols-2 gap-2">
            <button type="button" onClick={() => onBreak(pause, false)} className={cn(BUTTON, LINE)}>
              <Pause className="h-5 w-5 shrink-0" aria-hidden="true" />
              {t("startBreak")}
            </button>
            <button type="button" onClick={() => onBreak(pause, true)} className={cn(BUTTON, LINE)}>
              {t("rain")}
            </button>
          </div>
        </section>
      )}
    </div>
  );
}
