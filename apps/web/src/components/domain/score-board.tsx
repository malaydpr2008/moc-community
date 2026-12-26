"use client";

import { useTranslations } from "next-intl";

import { ahead, type ScoreView, type SetsView } from "@/lib/score-view";
import { cn } from "@/lib/utils";

type Names = readonly [string, string];
const BIG = "font-heading text-[28px] font-extrabold leading-8 tabular-nums";

/** "Team B leads by 1 set to 0. Set 2 is being played." */
function SetWords({ score, names }: { score: SetsView; names: Names }) {
  const t = useTranslations("scoreBoard");
  const [a, b] = score.won;
  const lead = ahead(score);
  const words = lead
    ? t("leads", { name: names[lead === "A" ? 0 : 1], a: Math.max(a, b), b: Math.min(a, b) })
    : a > 0
      ? t("level", { n: a })
      : "";
  return (
    <span className="block text-base">
      {words && <strong className="font-bold">{words} </strong>}
      {t(score.playing ? "playing" : "over", { n: score.set })}
    </span>
  );
}

/** Both sides one below the other, each number beside the side it belongs to (spec 074). */
export function ScoreBoard({ score, names, serving = "" }: { score: ScoreView; names: Names; serving?: string }) {
  const t = useTranslations("scoreBoard");
  const tRally = useTranslations("rally");
  const sets = score.kind === "sets" ? score : null;
  const lead = ahead(score);
  const head = "text-right text-base leading-5 text-muted-foreground";
  return (
    <span className="block space-y-2">
      <span className={cn("grid items-center gap-x-4 gap-y-1.5", sets ? "grid-cols-[minmax(0,1fr)_auto_auto]" : "grid-cols-[minmax(0,1fr)_auto]")}>
        {sets && (
          <>
            <span />
            <span className={head}>{t("setsWon")}</span>
            <span className={cn(head, "min-w-12")}>{t("setN", { n: sets.set })}</span>
          </>
        )}
        {([0, 1] as const).map((i) => {
          const card = score.kind === "innings" ? score.sides[i] : null;
          return (
            <span key={i} className="contents">
              <span className={cn("min-w-0 break-words text-lg leading-6", lead === (i ? "B" : "A") ? "font-bold" : "font-medium")}>
                {names[i]}
                {serving === (i ? "B" : "A") && <span className="block text-base font-normal leading-5 text-muted-foreground">{tRally("serving")}</span>}
              </span>
              {sets && <span className={cn(BIG, "text-right")}>{sets.won[i]}</span>}
              {score.kind !== "innings" ? (
                <span className={cn(BIG, "text-right", sets?.playing && "text-primary")}>{score.points[i]}</span>
              ) : card ? (
                <span className="text-right">
                  <span className={cn(BIG, "block")}>{`${card.runs}/${card.wickets}`}</span>
                  <span className="block text-base text-muted-foreground">{t("overs", { overs: card.overs })}</span>
                </span>
              ) : (
                <span className="text-right text-base text-muted-foreground">{t("notBatted")}</span>
              )}
            </span>
          );
        })}
      </span>
      {sets && <SetWords score={sets} names={names} />}
    </span>
  );
}

/** Every set in a row of its own, with a column for each side: any number of sets fits a phone. */
export function SetTable({ score, names, live = false }: { score: SetsView; names: Names; live?: boolean }) {
  const t = useTranslations("scoreBoard");
  const running = live && score.playing;
  const sets = running && score.sets.length < score.set ? [...score.sets, { a: score.points[0], b: score.points[1] }] : score.sets;
  const cell = "w-[36%] py-2.5 pl-3 text-right align-top";
  return (
    <div className="max-w-2xl space-y-3">
      <table className="w-full table-fixed text-base">
        <thead>
          <tr className="border-b-2 border-border">
            <th scope="col" className="py-2.5 text-left align-top font-normal text-muted-foreground">
              <span className="sr-only">{t("set")}</span>
            </th>
            {names.map((name, i) => (
              <th key={i} scope="col" className={cn(cell, "break-words font-bold leading-5")}>
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sets.map((s, i) => {
            const now = running && i === sets.length - 1;
            return (
              <tr key={i} className={cn("border-b border-border/70", now && "text-primary")}>
                <th scope="row" className="py-2.5 text-left align-top font-semibold">
                  {t("setN", { n: i + 1 })}
                  {now && <span className="block">{t("now")}</span>}
                </th>
                <td className={cn(cell, "text-xl tabular-nums", s.a > s.b && "font-extrabold")}>{s.a}</td>
                <td className={cn(cell, "text-xl tabular-nums", s.b > s.a && "font-extrabold")}>{s.b}</td>
              </tr>
            );
          })}
        </tbody>
        <tfoot>
          <tr>
            <th scope="row" className="py-2.5 text-left font-bold">{t("setsWon")}</th>
            {score.won.map((n, i) => (
              <td key={i} className={cn(cell, BIG)}>{n}</td>
            ))}
          </tr>
        </tfoot>
      </table>
      {live && <SetWords score={score} names={names} />}
    </div>
  );
}
