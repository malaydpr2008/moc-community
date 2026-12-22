"use client";

import { useLocale, useTranslations } from "next-intl";

import type { IntakeOptions } from "@/lib/events/intake-api";
import { rupees } from "@/lib/events/invoice-labels";
import { pickField } from "@/lib/pick";
import type { SignupFees } from "@/lib/events/signup";

/** FR-001: each chosen game with its fee, and the total, before anything is sent. */
export function FeeSummary({ options, fees }: { options: IntakeOptions; fees: SignupFees }) {
  const t = useTranslations("signup");
  const locale = useLocale();
  if (fees.lines.length === 0) return null;
  const modules = new Map(options.modules.map((m) => [m.id, m]));
  const mode = options.festival.payment_mode;
  const note = pickField(locale, options.festival, "fee_instructions");

  return (
    <section
      aria-live="polite"
      data-testid="fee-summary"
      className="space-y-3 rounded-2xl border-2 border-primary/40 bg-card p-5"
    >
      <h2 className="font-heading text-lg font-bold">{t("feeHeading")}</h2>
      <ul className="divide-y divide-border">
        {fees.lines.map((line) => {
          const mod = modules.get(line.moduleId);
          return (
            <li key={line.moduleId} className="py-2 text-base">
              <div className="flex items-baseline justify-between gap-4">
                <span className="min-w-0 break-words font-semibold">
                  {pickField(locale, mod, "name")}
                </span>
                <span className="whitespace-nowrap font-bold tabular-nums">
                  {line.amount > 0 ? rupees(line.amount) : t("free")}
                </span>
              </div>
              {line.team && (
                <p className="text-muted-foreground">
                  {t("teamFee", { players: line.team.players, amount: rupees(line.team.total) })}
                </p>
              )}
            </li>
          );
        })}
      </ul>
      <p className="flex items-baseline justify-between gap-4 border-t border-border pt-3 text-lg font-bold">
        <span>{t("yourTotal")}</span>
        <span className="text-2xl tabular-nums" data-testid="fee-total">
          {fees.total > 0 ? rupees(fees.total) : t("free")}
        </span>
      </p>
      {fees.total > 0 && mode !== "PAYMENT_PHOTO" && (
        <p className="text-base font-medium">
          {t(mode === "CASH_OR_PHOTO" ? "cashOrPhotoNote" : "cashNote")}
        </p>
      )}
      {fees.total > 0 && note && (
        <p className="whitespace-pre-line break-words text-base text-muted-foreground">{note}</p>
      )}
    </section>
  );
}
