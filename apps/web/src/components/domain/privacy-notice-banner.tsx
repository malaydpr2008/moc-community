"use client";

import { Lock } from "lucide-react";
import { useTranslations } from "next-intl";

export function PrivacyNoticeBanner() {
  const t = useTranslations("profile");

  return (
    <div className="flex items-start gap-3 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-950 dark:border-emerald-900/60 dark:bg-emerald-950/30 dark:text-emerald-100">
      <Lock className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700 dark:text-emerald-400" />
      <div className="space-y-1">
        <p className="font-bold">{t("privacyBannerTitle")}</p>
        <p className="text-emerald-900/85 dark:text-emerald-200/85">{t("privacyBannerBody")}</p>
      </div>
    </div>
  );
}
