"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ballLabel, waysOut, type Ball, type Extra, type Side } from "@/lib/balls";
import { cn } from "@/lib/utils";

const RUNS = [0, 1, 2, 3, 4, 5, 6];
const EXTRAS: Extra[] = ["", "wide", "no_ball", "bye", "leg_bye"];
const isBye = (extra: Extra) => extra === "bye" || extra === "leg_bye";
/** The runs of such a ball are not off the bat. */
const offTheBody = (extra: Extra) => extra === "wide" || isBye(extra);

const small =
  "inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg border border-border px-3 text-base font-semibold hover:border-primary disabled:opacity-40";
const chosen = "border-primary bg-primary/10 text-primary";

/**
 * Spec 031: all balls of the match, innings by innings, to put the runs or the extra of one of them right.
 * Who was at the crease stays, and so does a wicket.
 */
export function BallList({
  balls,
  first,
  sideLabel,
  disabled,
  onSave,
}: {
  balls: Ball[];
  first: Side;
  sideLabel: (side: Side) => string;
  disabled: boolean;
  onSave: (next: Ball[]) => void;
}) {
  const t = useTranslations("balls");
  const [editing, setEditing] = useState<{ ball: Ball; runs: number; extra: Extra } | null>(null);
  const second: Side = first === "A" ? "B" : "A";
  const played = ([4, 3, 2, 1] as const)
    .map((inn) => ({ inn, rows: balls.filter((b) => b.inn === inn && b.kind === "ball") }))
    .filter((i) => i.rows.length > 0);
  if (played.length === 0) return null;

  const save = () => {
    if (!editing) return;
    const { ball, extra, runs } = editing;
    const changed = { ...ball, extra, runs: offTheBody(extra) ? 0 : runs, extra_runs: offTheBody(extra) ? runs : 0 };
    setEditing(null);
    onSave(balls.map((b) => (b.id === ball.id ? changed : b)));
  };
  const setExtra = (extra: Extra) => editing && setEditing({ ...editing, extra, runs: isBye(extra) ? Math.max(1, editing.runs) : editing.runs });

  return (
    <div className="space-y-2">
      {played.map(({ inn, rows }) => (
        <details key={inn} className="rounded-xl border border-border bg-card p-3">
          <summary className="min-h-12 cursor-pointer content-center text-base font-semibold">
            {t(inn >= 3 ? "superOverBalls" : "ballsOf", { side: sideLabel(inn === 1 || inn === 4 ? first : second), count: rows.length })}
          </summary>
          <p className="py-2 text-base text-muted-foreground">{t("changeHint")}</p>
          <div className="flex flex-wrap gap-1.5">
            {rows.map((b, i) => (
              <button
                key={b.id}
                type="button"
                // Only a run out leaves something that can be another number.
                disabled={disabled || (Boolean(b.out) && b.how !== "run_out")}
                aria-pressed={editing?.ball.id === b.id}
                aria-label={t("ballNumber", { n: i + 1, label: ballLabel(b) })}
                className={cn(
                  "inline-flex min-h-12 min-w-12 items-center justify-center rounded-full border px-2 text-base font-bold tabular-nums disabled:opacity-60",
                  editing?.ball.id === b.id && chosen,
                )}
                onClick={() => setEditing({ ball: b, extra: b.extra, runs: offTheBody(b.extra) ? b.extra_runs : b.runs })}
              >
                {ballLabel(b)}
              </button>
            ))}
          </div>
          {editing?.ball.inn === inn && (
            <div className="mt-3 space-y-2 border-t border-border pt-3">
              <div className="flex flex-wrap gap-1.5">
                {EXTRAS.filter((x) => !editing.ball.out || waysOut(x).includes(editing.ball.how)).map((x) => (
                  <button
                    key={x || "none"}
                    type="button"
                    aria-pressed={editing.extra === x}
                    className={cn(small, editing.extra === x && chosen)}
                    onClick={() => setExtra(x)}
                  >
                    {x ? t(`extra.${x}`) : t("noExtra")}
                  </button>
                ))}
              </div>
              <div className="flex flex-wrap gap-1.5">
                {RUNS.map((r) => (
                  <button
                    key={r}
                    type="button"
                    disabled={isBye(editing.extra) && r === 0}
                    aria-pressed={editing.runs === r}
                    className={cn(small, editing.runs === r && chosen)}
                    onClick={() => setEditing({ ...editing, runs: r })}
                  >
                    {r}
                  </button>
                ))}
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  className="inline-flex min-h-12 items-center rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground disabled:opacity-40"
                  disabled={disabled}
                  onClick={save}
                >
                  {t("saveChange")}
                </button>
                <button type="button" className={small} onClick={() => setEditing(null)}>
                  {t("cancelChange")}
                </button>
              </div>
            </div>
          )}
        </details>
      ))}
    </div>
  );
}
