"use client";

import { Lock } from "lucide-react";
import { useTranslations } from "next-intl";

export function PrivacyNoticeBanner() {
  const t = useTranslations("profile");

  return (
    <p className="flex items-start gap-3 text-base text-muted-foreground">
      <Lock className="mt-1 h-5 w-5 shrink-0" aria-hidden="true" />
      {t("privacyBannerBody")}
    </p>
  );
}
