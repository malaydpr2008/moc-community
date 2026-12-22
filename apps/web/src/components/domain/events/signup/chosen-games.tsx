"use client";

import { useLocale, useTranslations } from "next-intl";

import type { IntakeModuleOption } from "@/lib/events/intake-api";
import type { SignupChoice } from "@/lib/events/signup";
import { pickField } from "@/lib/pick";

/** Each chosen game with its group and partner or team, before anything is sent (FR-013). */
export function ChosenGames({
  modules,
  selected,
}: {
  modules: readonly IntakeModuleOption[];
  selected: Record<string, SignupChoice>;
}) {
  const t = useTranslations("signup");
  const ti = useTranslations("intake");
  const locale = useLocale();

  const withWhom = (choice: SignupChoice) =>
    choice.team_mode === "HAVE_TEAM"
      ? choice.team_name
      : choice.team_mode === "FIND_TEAM"
        ? t("findsTeam")
        : choice.partner_mode === "NAMED"
          ? t("withPartner", { name: choice.partner_name })
          : choice.partner_mode === "LOOKING"
            ? ti("lookingForPartner")
            : choice.performance_title;

  return (
    <ul data-testid="chosen-games" className="divide-y divide-border">
      {modules.map((mod) => {
        const groups = mod.categories.filter((c) => c.id in selected);
        if (groups.length === 0) return null;
        return (
          <li key={mod.id} className="py-3">
            <span className="block break-words text-[17px] font-bold">{pickField(locale, mod, "name")}</span>
            {groups.map((group) => (
              <span key={group.id} className="block break-words text-muted-foreground">
                {[pickField(locale, group, "name"), withWhom(selected[group.id]).trim()].filter(Boolean).join(", ")}
              </span>
            ))}
          </li>
        );
      })}
    </ul>
  );
}
