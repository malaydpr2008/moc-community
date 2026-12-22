"use client";

import { ChevronRight, Mic2, Sparkles, Trophy } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { RegistrationClosed } from "@/components/domain/events/registration-closed";
import { Link } from "@/i18n/routing";
import type { LocalModuleRecord } from "@/lib/offline/db";
import { pickField } from "@/lib/pick";

interface ModuleCardProps {
  festivalSlug: string;
  module: LocalModuleRecord;
  /** When entries close for it: its own time, else the event's. */
  closesAt?: string | null;
}

export function ModuleCard({ festivalSlug, module, closesAt }: ModuleCardProps) {
  const t = useTranslations("events");
  const locale = useLocale();
  const rules = pickField(locale, module, "rules_summary");
  const tCultural = useTranslations("cultural");
  const isCultural = module.kind === "CULTURAL" || module.kind === "OTHER";

  const badgeLabel =
    module.kind === "FUN"
      ? t("funGame")
      : module.template_type === "JUDGE_RUBRIC"
      ? tCultural("rubricBadge")
      : module.template_type === "PARTICIPATION"
        ? tCultural("participationBadge")
        : t(`templateLabels.${module.template_type}`, { defaultValue: module.template_type });

  return (
    <Link
      href={`/events/${festivalSlug}/activities/${module.slug}`}
      className={`group flex flex-col justify-between rounded-xl border bg-card p-5 shadow-xs transition-all hover:shadow-sm ${
        isCultural
          ? "border-indigo-200 hover:border-indigo-400 dark:border-indigo-900/60"
          : "border-border hover:border-orange-400"
      }`}
    >
      <div>
        <div className="mb-3 flex items-center justify-between gap-2">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
              isCultural
                ? "bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300"
                : "bg-orange-50 text-orange-700 dark:bg-orange-950/60 dark:text-orange-300"
            }`}
          >
            {module.template_type === "JUDGE_RUBRIC" ? (
              <Mic2 className="h-3.5 w-3.5" />
            ) : module.template_type === "PARTICIPATION" ? (
              <Sparkles className="h-3.5 w-3.5" />
            ) : (
              <Trophy className="h-3.5 w-3.5" />
            )}
            {badgeLabel}
          </span>
          <span className="text-xs font-medium text-muted-foreground tabular-nums">
            {t("categoriesCount", { count: module.categories_count ?? 0 })}
            {(module.registrations_count ?? 0) > 0
              ? ` · ${t("entriesCount", { count: module.registrations_count ?? 0 })}`
              : ""}
          </span>
        </div>

        <h3 className="font-heading text-lg font-bold text-foreground group-hover:text-primary">
          {pickField(locale, module, "name")}
        </h3>
        {rules && (
          <p className="mt-1.5 line-clamp-2 text-sm text-muted-foreground">
            {rules}
          </p>
        )}
        <RegistrationClosed closesAt={closesAt} />
      </div>

      <div className="mt-4 flex items-center justify-between border-t border-border/60 pt-3 text-xs font-semibold text-primary">
        <span>{t("viewModule")}</span>
        <ChevronRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
      </div>
    </Link>
  );
}
