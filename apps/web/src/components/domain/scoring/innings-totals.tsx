"use client";

import { useTranslations } from "next-intl";

import { otherSide, validOvers, type Side, type TypedInnings, type TypedScore } from "@/lib/innings";
import { cn } from "@/lib/utils";

const field = "mt-1 min-h-12 w-full rounded-lg border border-border bg-background px-2.5 text-base font-bold tabular-nums";

/** The totals of an innings game, typed by hand: who bats first, then the two innings in that order. */
export function InningsTotals({
  score,
  names,
  maxWickets,
  askOver,
  onChange,
}: {
  score: TypedScore;
  names: Record<Side, string>;
  maxWickets: number;
  /** Nothing in the numbers says that the second innings is over, so the Scorer may say it. */
  askOver: boolean;
  onChange: (next: TypedScore) => void;
}) {
  const t = useTranslations("scorer");
  const tBalls = useTranslations("balls");
  const { first, rows } = score;
  const change = (side: Side, patch: Partial<TypedInnings>) => onChange({ first, rows: { ...rows, [side]: { ...rows[side], ...patch } } });

  return (
    <div className="space-y-4">
      <fieldset className="space-y-2 rounded-xl border border-border bg-card p-4">
        <legend className="sr-only">{tBalls("whoBatsFirst")}</legend>
        <p className="text-base font-bold" aria-hidden="true">
          {tBalls("whoBatsFirst")}
        </p>
        <div className="grid grid-cols-2 gap-2">
          {(["A", "B"] as const).map((side) => (
            <button
              key={side}
              type="button"
              aria-pressed={first === side}
              onClick={() => onChange({ first: side, rows })}
              className={cn(
                "min-h-12 break-words rounded-lg border-2 px-2 text-base font-semibold",
                first === side ? "border-primary bg-primary text-primary-foreground" : "border-border bg-background hover:border-primary",
              )}
            >
              {names[side]}
            </button>
          ))}
        </div>
      </fieldset>

      {first &&
        [first, otherSide(first)].map((side, i) => (
          <div key={side} className="space-y-3 rounded-xl border border-border bg-card p-4">
            <p className="font-heading text-base font-bold">
              {i + 1}. {names[side]}
            </p>
            <div className="grid grid-cols-3 gap-2">
              {(["runs", "wickets", "overs"] as const).map((key) => (
                <label key={key} className="block text-base text-muted-foreground">
                  {t(key)}
                  <input
                    type="text"
                    inputMode={key === "overs" ? "decimal" : "numeric"}
                    autoComplete="off"
                    value={rows[side][key]}
                    placeholder={key === "overs" ? "0.0" : "0"}
                    aria-invalid={key === "overs" && !validOvers(rows[side].overs)}
                    onChange={(e) => {
                      const typed = e.target.value;
                      if (key === "overs") return change(side, { overs: typed.replace(",", ".") });
                      const digits = typed.replace(/\D/g, "").slice(0, 4);
                      change(side, { [key]: key === "wickets" && Number(digits) > maxWickets ? String(maxWickets) : digits });
                    }}
                    className={cn(field, key === "overs" && !validOvers(rows[side].overs) && "border-2 border-destructive")}
                  />
                </label>
              ))}
            </div>
            {!validOvers(rows[side].overs) && (
              <p role="alert" className="text-base font-semibold text-destructive">
                {t("oversHelp")}
              </p>
            )}
            {i === 1 && askOver && (
              <label className="flex min-h-12 items-center gap-3 text-base">
                <input
                  type="checkbox"
                  className="h-6 w-6 shrink-0"
                  checked={rows[side].closed}
                  onChange={(e) => change(side, { closed: e.target.checked })}
                />
                {t("inningsOver")}
              </label>
            )}
          </div>
        ))}
    </div>
  );
}
