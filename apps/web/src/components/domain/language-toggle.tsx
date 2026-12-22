"use client";

import * as React from "react";
import { useLocale, useTranslations } from "next-intl";

import { usePathname, useRouter } from "@/i18n/routing";
import { Button } from "@/components/ui/button";

export function LanguageToggle() {
  const locale = useLocale();
  const router = useRouter();
  const pathname = usePathname();
  const t = useTranslations("language");

  const nextLocale = locale === "en" ? "hi" : "en";

  const handleToggle = () => {
    // Keep what is after `#` (a private invoice link) and `?` (a tab): the page is the same one.
    const { search, hash } = window.location;
    router.replace(`${pathname}${search}${hash}`, { locale: nextLocale });
  };

  return (
    <Button
      type="button"
      variant="outline"
      onClick={handleToggle}
      aria-label={t("toggleLabel")}
      className="h-11 min-w-11 shrink-0 px-3 text-xs font-bold"
    >
      {t("switchTo")}
    </Button>
  );
}
