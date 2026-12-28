"use client";

import type { ControlGame, ControlItem } from "@moc-community/api-client";
import { Trophy } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { useNames } from "@/components/domain/control/bits";
import { useScoreNeeds } from "@/components/domain/score-needs";
import { BUTTON, DARK, INPUT, LINE, PROBLEM } from "@/components/domain/news/bits";
import { Link } from "@/i18n/routing";
import { setsProblem, setsToAsk, setsWinner, type SetScore } from "@/lib/final-score";
import { cn } from "@/lib/utils";

export interface Finished {
  winner: "A" | "B" | "";
  score?: Record<string, unknown>;
  note?: string;
}

const whole = (text: string) => (/^\d{1,4}$/.test(text.trim()) ? Number(text) : null);

/**
 * Who won, and the score if somebody knows it. A score that cannot be the end of this game is refused
 * here already, also without internet; the server asks the same question (spec 057 FR-021).
 */
export function FinishPanel({
  item,
  game,
  leads,
  adds,
  onFinish,
  onLater,
  onMissing,
  onCancel,
}: {
  item: ControlItem;
  game: ControlGame | undefined;
  /** Event admins and the owner may also finish without a score. */
  leads: boolean;
  /** The match is finished, and its result comes now. */
  adds: boolean;
  onFinish: (result: Finished) => void;
  onLater: () => void;
  onMissing: () => void;
  onCancel: () => void;
}) {
  const t = useTranslations("control");
  const tScore = useTranslations("finalScore");
  const needs = useScoreNeeds();
  const names = useNames();
  const [cells, setCells] = React.useState<Record<string, string>>({});
  const [words, setWords] = React.useState("");
  const [problem, setProblem] = React.useState<string | null>(null);
  const id = React.useId();

  const style = game?.style;
  const counted = item.state === "SCORING";
  const rules = style === "SETS_POINTS" && !counted ? game?.rules : null;
  const goals = style === "GENERIC_SCORE" && !counted;
  const name = (side: "A" | "B") => names.side(side === "A" ? item.side_a : item.side_b);

  const row = (i: number) => {
    const a = whole(cells[`${i}A`] ?? "");
    const b = whole(cells[`${i}B`] ?? "");
    return a === null || b === null ? null : { a, b };
  };
  const asked = rules ? setsToAsk(Array.from({ length: rules.best_of }, (_, i) => row(i)), rules) : goals ? 1 : 0;
  const rows = Array.from({ length: asked }, (_, i) => i);
  const typed = rows.filter((i) => (cells[`${i}A`] ?? "").trim() || (cells[`${i}B`] ?? "").trim());

  /** The score as the server takes it; null: nothing typed; a text: what is wrong with it. */
  const read = (winner: "A" | "B" | ""): Record<string, unknown> | null | string => {
    if (!typed.length) return leads || !rows.length ? null : tScore("score_needed");
    const full = typed.map(row);
    if (full.some((r) => r === null) || typed.some((n, i) => n !== i)) return tScore("score_needed");
    const sets = full as SetScore[];
    if (rules) {
      if (setsProblem(sets, rules)) return `${tScore("score_not_final")} ${needs(rules)}`;
      return setsWinner(sets) === winner ? { sets } : tScore("score_other_winner");
    }
    const [{ a, b }] = sets as [SetScore];
    const won = a === b ? "" : a > b === (game?.higher_wins ?? true) ? "A" : "B";
    return won === winner ? { score_a: a, score_b: b } : tScore("score_other_winner");
  };

  const finish = (winner: "A" | "B" | "") => {
    const note = words.trim();
    if (counted && !note) return setProblem(t("refused.say_why"));
    const score = counted ? null : read(winner);
    if (typeof score === "string") return setProblem(score);
    onFinish({ winner, ...(score ? { score } : {}), ...(note ? { note } : {}) });
  };

  const cell = (i: number, side: "A" | "B") => (
    <input
      key={side}
      type="text"
      inputMode="numeric"
      maxLength={4}
      value={cells[`${i}${side}`] ?? ""}
      onChange={(e) => {
        setProblem(null);
        setCells((old) => ({ ...old, [`${i}${side}`]: e.target.value.replace(/\D/g, "") }));
      }}
      aria-label={
        rows.length > 1 ? t("scoreOf", { unit: game?.unit || "Set", n: i + 1, name: name(side) }) : t("scoreOfOne", { name: name(side) })
      }
      className={cn(INPUT, "min-h-12 min-w-0 text-center font-bold tabular-nums")}
    />
  );
  const inWords = !counted && !rows.length && leads && style !== "WIN_DRAW_LOSS";

  // Two innings do not fit on this card, and without them only an event admin can finish the match.
  if (style === "CRICKET_INNINGS" && !counted && !leads) {
    return (
      <div className="space-y-3 border-t border-border pt-3">
        <p>{t("totalsFirst")}</p>
        <Link href={`/work/score/${item.id}`} className={cn(BUTTON, DARK, "w-full")}>
          {t("writeTotals")}
        </Link>
        <button type="button" onClick={onCancel} className={cn(BUTTON, LINE, "w-full")}>
          {t("cancel")}
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-3 border-t border-border pt-3">
      {rows.length > 0 && (
        <fieldset className="space-y-2">
          <legend className="pb-1 text-muted-foreground">{t(leads ? "scoreIfKnown" : "scoreWanted")}</legend>
          <div aria-hidden="true" className="grid grid-cols-2 gap-2 text-center text-base font-semibold leading-5">
            <span className="break-words">{name("A")}</span>
            <span className="break-words">{name("B")}</span>
          </div>
          {rows.map((i) => (
            <div key={i} className="grid grid-cols-2 gap-2">
              {cell(i, "A")}
              {cell(i, "B")}
            </div>
          ))}
        </fieldset>
      )}
      {(counted || inWords) && (
        <label htmlFor={id} className="block space-y-1.5">
          <span className="block text-muted-foreground">{t(counted ? "whyEarly" : "scoreIfKnown")}</span>
          <input
            id={id}
            value={words}
            maxLength={120}
            onChange={(e) => {
              setProblem(null);
              setWords(e.target.value);
            }}
            placeholder={counted ? t("reasonExample") : undefined}
            className={cn(INPUT, "min-h-12")}
          />
        </label>
      )}
      {problem && (
        <p role="alert" className={PROBLEM}>
          {problem}
        </p>
      )}
      <strong className="block">{t("whoWon")}</strong>
      <div className="grid gap-2 min-[340px]:grid-cols-2">
        {(["A", "B"] as const).map((side) => (
          <button key={side} type="button" onClick={() => finish(side)} className={cn(BUTTON, DARK, "min-w-0 px-2 py-2 leading-6")}>
            <Trophy className="h-5 w-5 shrink-0" aria-hidden="true" />
            <span className="min-w-0 break-words">{name(side)}</span>
          </button>
        ))}
      </div>
      {item.needs_winner ? (
        <p className="text-muted-foreground">{t("levelHint")}</p>
      ) : (
        (game?.may_draw ?? true) && (
          <button type="button" onClick={() => finish("")} className={cn(BUTTON, LINE, "w-full")}>
            {t("level")}
          </button>
        )
      )}
      <div className="grid grid-cols-2 gap-2">
        {leads && !adds && !counted ? (
          <button type="button" onClick={onLater} className={cn(BUTTON, LINE, "px-2 leading-5")}>
            {t("resultLater")}
          </button>
        ) : (
          <span />
        )}
        <button type="button" onClick={onCancel} className={cn(BUTTON, LINE, "px-2 leading-5")}>
          {t("cancel")}
        </button>
      </div>
      {!adds && (
        <button type="button" onClick={onMissing} className="min-h-12 font-semibold text-primary underline underline-offset-4">
          {t("somebodyMissing")}
        </button>
      )}
    </div>
  );
}
