"use client";

import { useLocale, useTranslations } from "next-intl";

import type { IntakeModuleOption } from "@/lib/events/intake-api";
import { rupees } from "@/lib/events/invoice-labels";
import type { SignupChoice, SignupFees } from "@/lib/events/signup";
import { pickField } from "@/lib/pick";

/** Each chosen game with its group and fee, and the total, before anything is sent (FR-013). */
export function FeeList({
  modules,
  selected,
  fees,
  alreadyIn,
}: {
  modules: readonly IntakeModuleOption[];
  selected: Record<string, SignupChoice>;
  fees: SignupFees;
  /** Games the person is in already with another group: their fee is on the invoice. */
  alreadyIn: ReadonlySet<string>;
}) {
  const t = useTranslations("signup");
  const ti = useTranslations("intake");
  const locale = useLocale();
  const byId = new Map(modules.map((m) => [m.id, m]));

  const about = (mod: IntakeModuleOption | undefined, id: string) => {
    const cat = mod?.categories.find((c) => c.id === id);
    const choice = selected[id];
    const extra = !choice
      ? ""
      : choice.team_mode === "HAVE_TEAM"
        ? choice.team_name
        : choice.team_mode === "FIND_TEAM"
          ? t("findsTeam")
          : choice.partner_mode === "NAMED"
            ? t("withPartner", { name: choice.partner_name })
            : choice.partner_mode === "LOOKING"
              ? ti("lookingForPartner")
              : choice.performance_title;
    return [pickField(locale, cat, "name"), extra.trim()].filter(Boolean).join(", ");
  };

  return (
    <div data-testid="fee-summary">
      <ul className="divide-y divide-border">
        {fees.lines.map((line) => {
          const mod = byId.get(line.moduleId);
          return (
            <li key={line.moduleId} className="flex justify-between gap-3 py-3">
              <span className="min-w-0">
                <span className="block break-words text-[17px] font-bold">{pickField(locale, mod, "name")}</span>
                {line.categoryIds.map((id) => (
                  <span key={id} className="block break-words text-muted-foreground">
                    {about(mod, id)}
                  </span>
                ))}
                {line.team && (
                  <span className="block text-muted-foreground">
                    {t("teamFee", { players: line.team.players, amount: rupees(line.team.total) })}
                  </span>
                )}
              </span>
              <span className="max-w-[45%] text-right text-[17px] font-semibold tabular-nums">
                {line.amount > 0
                  ? rupees(line.amount)
                  : t(line.noFee ? "noFee" : alreadyIn.has(line.moduleId) ? "feeAlready" : "free")}
              </span>
            </li>
          );
        })}
      </ul>
      <p className="flex items-baseline justify-between gap-3 border-t-2 border-foreground pt-3">
        <strong className="text-lg">{t("total")}</strong>
        <strong className="text-2xl tabular-nums" data-testid="fee-total">
          {fees.total > 0 ? rupees(fees.total) : t(fees.lines.some((l) => l.noFee) ? "noFee" : "free")}
        </strong>
      </p>
    </div>
  );
}
