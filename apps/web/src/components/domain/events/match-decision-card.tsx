"use client";

import { Gavel } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import type { Decision, Side } from "@/lib/innings";

export interface SuperOverTotals {
  side: Side;
  runs: number;
  wickets: number;
  overs: string;
}

/**
 * Spec 031: when a match is tied or could not finish. Anyone scoring may type the super over
 * totals (from paper); only an Organizer records a bowl-out, a toss or their own decision. The
 * server refuses a decision from anyone else.
 */
export function MatchDecisionCard({
  sideLabel,
  battedSecond,
  tied,
  superOver,
  decision,
  canDecide,
  saving,
  onSave,
}: {
  sideLabel: (s: Side) => string;
  battedSecond: Side;
  tied: boolean;
  superOver: SuperOverTotals[];
  decision: Decision | null;
  canDecide: boolean;
  saving: boolean;
  onSave: (change: { superOver?: SuperOverTotals[]; decision?: Decision | null }) => void;
}) {
  const t = useTranslations("scorecard.decision");
  const order: Side[] = [battedSecond, battedSecond === "A" ? "B" : "A"];
  const [so, setSo] = useState<Record<Side, { runs: string; wickets: string }>>(() => {
    const init = { A: { runs: "", wickets: "" }, B: { runs: "", wickets: "" } };
    for (const s of superOver) init[s.side] = { runs: String(s.runs), wickets: String(s.wickets) };
    return init;
  });
  const [by, setBy] = useState<Decision["by"]>(decision?.by ?? "BOWL_OUT");
  const [winner, setWinner] = useState<Side | "">(decision?.winner ?? "");
  const [reason, setReason] = useState(decision?.reason ?? "");
  const [confirming, setConfirming] = useState(false);

  const field =
    "min-h-12 w-full rounded-xl border border-border bg-card px-3 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
  const button =
    "inline-flex min-h-12 items-center justify-center rounded-xl border border-border bg-secondary px-4 text-base font-semibold disabled:opacity-60";

  const saveSuperOver = () => {
    const rows = order
      .filter((s) => so[s].runs.trim() !== "")
      .map((s) => ({
        side: s,
        runs: Math.max(0, Math.trunc(Number(so[s].runs) || 0)),
        wickets: Math.min(2, Math.max(0, Math.trunc(Number(so[s].wickets) || 0))),
        overs: "1.0",
      }));
    onSave({ superOver: rows });
  };

  return (
    <section className="space-y-4 rounded-xl border-2 border-amber-400/60 bg-amber-50/60 p-4 dark:bg-amber-950/20">
      <h2 className="flex items-center gap-2 text-lg font-bold">
        <Gavel className="h-5 w-5" aria-hidden />
        {t("title")}
      </h2>

      {tied && (
        <div className="space-y-3">
          <p className="text-base">{t("superOverHint", { side: sideLabel(battedSecond) })}</p>
          {order.map((s) => (
            <div key={s} className="grid grid-cols-[1fr_5rem_5rem] items-end gap-2">
              <span className="pb-3 text-base font-semibold">{sideLabel(s)}</span>
              <label className="text-sm">
                {t("runs")}
                <input
                  inputMode="numeric"
                  className={field}
                  value={so[s].runs}
                  onChange={(e) => setSo((v) => ({ ...v, [s]: { ...v[s], runs: e.target.value } }))}
                />
              </label>
              <label className="text-sm">
                {t("wickets")}
                <input
                  inputMode="numeric"
                  className={field}
                  value={so[s].wickets}
                  onChange={(e) => setSo((v) => ({ ...v, [s]: { ...v[s], wickets: e.target.value } }))}
                />
              </label>
            </div>
          ))}
          <button type="button" className={button} disabled={saving} onClick={saveSuperOver}>
            {t("saveSuperOver")}
          </button>
        </div>
      )}

      {canDecide ? (
        <div className="space-y-3 border-t border-border pt-3">
          <p className="text-base">{t("organizerHint")}</p>
          <label className="block text-base font-semibold">
            {t("how")}
            <select className={field} value={by} onChange={(e) => setBy(e.target.value as Decision["by"])}>
              <option value="BOWL_OUT">{t("by.BOWL_OUT")}</option>
              <option value="TOSS">{t("by.TOSS")}</option>
              <option value="ORGANIZER">{t("by.ORGANIZER")}</option>
            </select>
          </label>
          <fieldset className="space-y-2">
            <legend className="text-base font-semibold">{t("winner")}</legend>
            <div className="grid grid-cols-2 gap-2">
              {(["A", "B"] as Side[]).map((s) => (
                <button
                  key={s}
                  type="button"
                  aria-pressed={winner === s}
                  className={`${button} ${winner === s ? "border-primary bg-primary/10 text-primary" : ""}`}
                  onClick={() => setWinner(s)}
                >
                  {sideLabel(s)}
                </button>
              ))}
            </div>
          </fieldset>
          <label className="block text-base font-semibold">
            {t("reason")}
            <input
              className={field}
              maxLength={200}
              value={reason}
              placeholder={t("reasonPlaceholder")}
              onChange={(e) => setReason(e.target.value)}
            />
          </label>
          {confirming && winner ? (
            <div className="space-y-2 rounded-xl border border-primary/40 bg-card p-3">
              <p className="text-base font-semibold">{t("confirm", { side: sideLabel(winner) })}</p>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  className="inline-flex min-h-12 items-center rounded-xl bg-primary px-4 text-base font-bold text-primary-foreground"
                  disabled={saving}
                  onClick={() => {
                    setConfirming(false);
                    onSave({ decision: { by, winner, reason: reason.trim() } });
                  }}
                >
                  {t("yes")}
                </button>
                <button type="button" className={button} onClick={() => setConfirming(false)}>
                  {t("no")}
                </button>
              </div>
            </div>
          ) : (
            <div className="flex flex-wrap gap-2">
              <button type="button" className={button} disabled={saving || !winner} onClick={() => setConfirming(true)}>
                {t("save")}
              </button>
              {decision && (
                <button type="button" className={button} disabled={saving} onClick={() => onSave({ decision: null })}>
                  {t("clear")}
                </button>
              )}
            </div>
          )}
        </div>
      ) : (
        <p className="text-base text-muted-foreground">{t("askOrganizer")}</p>
      )}
    </section>
  );
}
