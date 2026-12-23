"use client";

import { useTranslations } from "next-intl";
import * as React from "react";

import type { FinalRules } from "@/lib/final-score";

/** "Needed: 21 points and 2 more than the other, in 2 sets." for Control and the score pages. */
export function useScoreNeeds(): (rules: Omit<FinalRules, "open_end">) => string {
  const t = useTranslations("finalScore");
  return React.useCallback(
    (rules) => {
      const needs = t("needs", {
        points: rules.points,
        two: rules.win_by_two ? "yes" : "no",
        sets: Math.floor(rules.best_of / 2) + 1,
      });
      return rules.best_of > 1 && rules.last_points !== rules.points ? `${needs} ${t("needsLast", { points: rules.last_points })}` : needs;
    },
    [t],
  );
}
